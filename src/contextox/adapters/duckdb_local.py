"""Slim read-only local DuckDB / Parquet / CSV SourceAdapter with path sandboxing."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import time

import duckdb

from contextox.adapters.base import (
    AccessTier, AdapterHealth, AdapterQueryError, AdapterSecurityError,
    ColumnMeta, ColumnProfile, PhysicalTableMeta, SourceKind, TableProfile,
    canonical_sha256, utc_now_rfc3339,
)

_SAFE_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")

DEFAULT_PII_OR_SECRET_COLUMNS: frozenset[str] = frozenset({
    "user_phone", "user_address", "supplier_unit_cost_cny", "supplier_name_confidential",
    "bid_floor_cny", "creative_script", "kol_base_fee_contract", "agency_rebate_secret_pct",
    "ad_account_secret_token", "internal_bid_strategy_note", "cash_runway_months",
    "cfo_ebitda_floor_wan", "company_net_income_wan", "board_margin_mandate_note",
    "hq_fixed_overhead_cny", "exec_payroll", "vendor_rebate_cny", "cost_center_secret_code",
})


@dataclass(frozen=True)
class LocalTableBinding:
    workspace_id: str
    bu_id: str
    table_name: str
    file_path: Path
    source_kind: SourceKind
    access_tier: AccessTier
    post_silver_tier: AccessTier | None = None
    pii_columns: tuple[str, ...] = ()
    description: str = ""
    source_table_name: str | None = None


def _q_lit(val: str) -> str:
    return "'" + val.replace("'", "''") + "'"


def _q_ident(ident: str) -> str:
    if not _SAFE_IDENT_RE.fullmatch(ident):
        raise AdapterSecurityError("invalid_identifier", f"Unsafe SQL identifier rejected: {ident!r}")
    return f'"{ident}"'


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(65536):
            digest.update(chunk)
    return digest.hexdigest()


class DuckDbLocalAdapter:
    """Read-only SourceAdapter for local Parquet, CSV, and read-only DuckDB files."""

    def __init__(self, *, adapter_id: str = "duckdb-local-ro", bindings: list[LocalTableBinding] | None = None) -> None:
        self.adapter_id = adapter_id
        self._bindings: dict[tuple[str, str, str], LocalTableBinding] = {}
        self._closed = False
        for b in bindings or []:
            self.register_table(b)

    @classmethod
    def from_manifest(
        cls, *, workspace_id: str, data_dir: Path | str, adapter_id: str = "duckdb-local-manifest-ro"
    ) -> DuckDbLocalAdapter:
        base = Path(data_dir).resolve()
        mp = base / "manifest.json"
        if not mp.is_file():
            raise AdapterSecurityError("manifest_not_found", "Dataset manifest.json not found.")
        bindings: list[LocalTableBinding] = []
        for entry in json.loads(mp.read_text(encoding="utf-8")).get("tables", []):
            resolved = (base / entry["relative_path"]).resolve()
            if base not in resolved.parents:
                raise AdapterSecurityError("path_traversal_rejected", "Manifest file escapes data_dir.")
            fmt = entry["format"]
            if fmt not in {"parquet", "csv", "duckdb"}:
                raise AdapterSecurityError("unsupported_format", f"Unsupported local format: {fmt!r}")
            bindings.append(LocalTableBinding(
                workspace_id=workspace_id, bu_id=entry["bu_id"], table_name=entry["table_name"],
                file_path=resolved, source_kind=fmt, access_tier=entry["access_tier"],
                post_silver_tier=entry.get("post_silver_tier"),
                pii_columns=tuple(entry.get("pii_columns", [])), description=entry.get("description", ""),
            ))
        return cls(adapter_id=adapter_id, bindings=bindings)

    def register_table(self, b: LocalTableBinding) -> None:
        if self._closed:
            raise AdapterQueryError("adapter_closed", "Adapter has been closed.")
        if not _SAFE_IDENT_RE.fullmatch(b.table_name):
            raise AdapterSecurityError("invalid_table_name", f"Invalid table name: {b.table_name!r}")
        resolved = b.file_path.resolve()
        if not resolved.is_file():
            raise AdapterSecurityError("source_file_missing", f"Source file missing for {b.table_name}.")
        if b.source_kind not in {"parquet", "csv", "duckdb"}:
            raise AdapterSecurityError("unsupported_source_kind", f"Unsupported source kind: {b.source_kind!r}")
        self._bindings[(b.workspace_id, b.bu_id, b.table_name)] = LocalTableBinding(
            b.workspace_id, b.bu_id, b.table_name, resolved, b.source_kind, b.access_tier,
            b.post_silver_tier, b.pii_columns, b.description, b.source_table_name,
        )

    def _scope_bindings(self, workspace_id: str, bu_id: str) -> dict[str, LocalTableBinding]:
        return {t: b for (ws, bu, t), b in self._bindings.items() if ws == workspace_id and bu == bu_id}

    def _open_scoped_connection(self, bindings: list[LocalTableBinding]) -> duckdb.DuckDBPyConnection:
        con = duckdb.connect(":memory:")
        try:
            con.execute("SET threads = 1")
            allowed = sorted({str(b.file_path) for b in bindings})
            if allowed:
                con.execute(f"SET allowed_paths = [{', '.join(_q_lit(p) for p in allowed)}]")
            attached: dict[str, str] = {}
            for idx, b in enumerate(bindings):
                qv, fp = _q_ident(b.table_name), _q_lit(str(b.file_path))
                if b.source_kind == "parquet":
                    con.execute(f"CREATE VIEW {qv} AS SELECT * FROM read_parquet({fp})")
                elif b.source_kind == "csv":
                    con.execute(f"CREATE VIEW {qv} AS SELECT * FROM read_csv_auto({fp}, header=true)")
                else:
                    p = str(b.file_path)
                    if p not in attached:
                        attached[p] = f"ro_db_{idx}"
                        con.execute(f"ATTACH {fp} AS {attached[p]} (READ_ONLY)")
                    con.execute(f"CREATE VIEW {qv} AS SELECT * FROM {attached[p]}.{_q_ident(b.source_table_name or b.table_name)}")
            con.execute("SET enable_external_access = false")
            return con
        except Exception:
            con.close()
            raise

    def healthcheck(self) -> AdapterHealth:
        t0 = time.perf_counter()
        if self._closed:
            return AdapterHealth(adapter_id=self.adapter_id, ok=False, read_only_verified=False, readonly_mode="unknown", latency_ms=0.0, error_code="adapter_closed", message="Adapter is closed.")
        try:
            con = duckdb.connect(":memory:")
            try:
                ver = str((con.execute("SELECT version()").fetchone() or [duckdb.__version__])[0])
            finally:
                con.close()
            return AdapterHealth(adapter_id=self.adapter_id, ok=True, read_only_verified=True, readonly_mode="local_ro", latency_ms=round((time.perf_counter() - t0) * 1000.0, 3), server_version=ver, message=f"Local RO DuckDB {ver} ({len(self._bindings)} tables).")
        except Exception as exc:
            return AdapterHealth(adapter_id=self.adapter_id, ok=False, read_only_verified=False, readonly_mode="unknown", latency_ms=round((time.perf_counter() - t0) * 1000.0, 3), error_code="duckdb_healthcheck_failed", message=str(exc))

    def list_tables(self, *, workspace_id: str, bu_id: str) -> list[PhysicalTableMeta]:
        if self._closed:
            raise AdapterQueryError("adapter_closed", "Adapter is closed.")
        scoped = self._scope_bindings(workspace_id, bu_id)
        if not scoped:
            return []
        ordered = [scoped[n] for n in sorted(scoped)]
        con = self._open_scoped_connection(ordered)
        try:
            out: list[PhysicalTableMeta] = []
            for b in ordered:
                q = _q_ident(b.table_name)
                rc = int(con.execute(f"SELECT COUNT(*) FROM {q}").fetchone()[0])
                pii_set = set(b.pii_columns) | DEFAULT_PII_OR_SECRET_COLUMNS
                cols, detected_pii = [], []
                for cname, ctype, null_flag, *_ in con.execute(f"DESCRIBE SELECT * FROM {q}").fetchall():
                    ns = str(cname)
                    is_pii = ns in pii_set
                    if is_pii:
                        detected_pii.append(ns)
                    cols.append(ColumnMeta(name=ns, data_type=str(ctype), nullable=(str(null_flag).upper() != "NO"), is_pii_or_secret=is_pii, access_tier=("PRIVATE_NEVER_CROSS" if is_pii else b.access_tier)))
                out.append(PhysicalTableMeta(workspace_id=workspace_id, bu_id=bu_id, table_name=b.table_name, source_kind=b.source_kind, access_tier=b.access_tier, post_silver_tier=b.post_silver_tier, row_count=rc, file_sha256=_sha256_file(b.file_path), byte_size=b.file_path.stat().st_size, columns=cols, pii_columns=detected_pii, description=b.description))
            return out
        finally:
            con.close()

    def profile_table(self, *, workspace_id: str, bu_id: str, table_name: str, sample_limit: int = 5) -> TableProfile:
        if self._closed:
            raise AdapterQueryError("adapter_closed", "Adapter is closed.")
        if not 0 <= sample_limit <= 20:
            raise AdapterQueryError("invalid_sample_limit", "sample_limit must be between 0 and 20.")
        b = self._scope_bindings(workspace_id, bu_id).get(table_name)
        if b is None:
            raise AdapterSecurityError("table_not_allowlisted", f"Table {table_name!r} is not allowlisted for BU {bu_id!r}.")
        con = self._open_scoped_connection([b])
        try:
            q = _q_ident(b.table_name)
            rc = int(con.execute(f"SELECT COUNT(*) FROM {q}").fetchone()[0])
            pii_set = set(b.pii_columns) | DEFAULT_PII_OR_SECRET_COLUMNS
            profiles: list[ColumnProfile] = []
            for cname, ctype, *_ in con.execute(f"DESCRIBE SELECT * FROM {q}").fetchall():
                ns, ci = str(cname), _q_ident(str(cname))
                nc, dc = con.execute(f"SELECT COUNT(*) - COUNT({ci}), COUNT(DISTINCT {ci}) FROM {q}").fetchone()
                nr = round(int(nc) / rc, 6) if rc > 0 else 0.0
                if ns in pii_set:
                    profiles.append(ColumnProfile(name=ns, data_type=str(ctype), null_count=int(nc), null_ratio=nr, distinct_count=int(dc), redacted=True))
                else:
                    mn, mx = con.execute(f"SELECT CAST(MIN({ci}) AS VARCHAR), CAST(MAX({ci}) AS VARCHAR) FROM {q}").fetchone()
                    samples = [str(r[0]) for r in con.execute(
                        f"SELECT DISTINCT CAST({ci} AS VARCHAR) AS v FROM {q} WHERE {ci} IS NOT NULL ORDER BY v LIMIT {int(sample_limit)}"
                    ).fetchall()] if sample_limit > 0 else []
                    profiles.append(ColumnProfile(
                        name=ns, data_type=str(ctype), null_count=int(nc), null_ratio=nr, distinct_count=int(dc),
                        min_value=(str(mn) if mn is not None else None), max_value=(str(mx) if mx is not None else None),
                        sample_values=samples, redacted=False,
                    ))
            fsha = _sha256_file(b.file_path)
            digest = canonical_sha256({"workspace_id": workspace_id, "bu_id": bu_id, "table_name": table_name,
                                       "file_sha256": fsha, "row_count": rc, "columns": [c.model_dump() for c in profiles]})
            return TableProfile(
                workspace_id=workspace_id, bu_id=bu_id, table_name=table_name, access_tier=b.access_tier,
                row_count=rc, column_count=len(profiles), file_sha256=fsha,
                columns=profiles, profiled_at=utc_now_rfc3339(), profile_sha256=digest,
            )
        finally:
            con.close()

    def close(self) -> None:
        self._closed = True
