"""Strictly read-only local DuckDB / Parquet / CSV SourceAdapter with path sandboxing."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import threading
import time
from typing import Any
from uuid import uuid4

import duckdb

from contextox.adapters.base import (
    AccessTier,
    AdapterExecutionReceipt,
    AdapterHealth,
    AdapterKind,
    AdapterQueryError,
    AdapterSecurityError,
    BoundedArrowResult,
    ColumnMeta,
    ColumnProfile,
    ParameterizedReadQuery,
    PhysicalTableMeta,
    SourceKind,
    TableProfile,
    canonical_sha256,
    strip_sql_comments_and_strings,
    utc_now_rfc3339,
    validate_readonly_sql,
)

_SAFE_TABLE_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
_SAFE_PARAM_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")

# Columns always flagged as PII / secret when not explicitly overridden.
DEFAULT_PII_OR_SECRET_COLUMNS: frozenset[str] = frozenset(
    {
        "user_phone",
        "user_address",
        "supplier_unit_cost_cny",
        "supplier_name_confidential",
        "bid_floor_cny",
        "creative_script",
        "kol_base_fee_contract",
        "agency_rebate_secret_pct",
        "ad_account_secret_token",
        "internal_bid_strategy_note",
        "cash_runway_months",
        "cfo_ebitda_floor_wan",
        "board_margin_mandate_note",
        "hq_fixed_overhead_cny",
        "exec_payroll",
        "vendor_rebate_cny",
        "cost_center_secret_code",
    }
)


@dataclass(frozen=True)
class LocalTableBinding:
    """Explicit allowlisted binding for a single BU-scoped local source file or DuckDB table."""

    workspace_id: str
    bu_id: str
    table_name: str
    file_path: Path
    source_kind: SourceKind
    access_tier: AccessTier
    post_silver_tier: AccessTier | None = None
    pii_columns: tuple[str, ...] = ()
    description: str = ""
    source_table_name: str | None = None  # For .duckdb files, table/view inside that DB


def _sql_quote_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _sql_quote_ident(ident: str) -> str:
    if not _SAFE_TABLE_NAME_RE.fullmatch(ident):
        raise AdapterSecurityError("invalid_identifier", f"Unsafe SQL identifier rejected: {ident!r}")
    return '"' + ident + '"'


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(65536):
            digest.update(chunk)
    return digest.hexdigest()


def _normalize_cell(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


class DuckDbLocalAdapter:
    """Read-only SourceAdapter for local Parquet, CSV, and read-only DuckDB files.

    Enforces:
    - Explicit (workspace_id, bu_id) table allowlist (never enumerates directories)
    - DuckDB C++ engine `allowed_paths` + `enable_external_access = false` sandboxing
    - `access_mode = 'READ_ONLY'` for `.duckdb` database files
    - Strict read-only SQL validation + AST table allowlist check (`con.get_table_names`)
    - Hard row/byte/timeout bounds and immutable AdapterExecutionReceipt
    """

    adapter_kind: AdapterKind = "duckdb_local"

    def __init__(
        self,
        *,
        adapter_id: str = "duckdb-local-ro",
        bindings: list[LocalTableBinding] | None = None,
    ) -> None:
        self.adapter_id = adapter_id
        self._bindings: dict[tuple[str, str, str], LocalTableBinding] = {}
        self._closed = False
        for binding in bindings or []:
            self.register_table(binding)

    @classmethod
    def from_manifest(
        cls,
        *,
        workspace_id: str,
        data_dir: Path | str,
        adapter_id: str = "duckdb-local-manifest-ro",
    ) -> DuckDbLocalAdapter:
        """Build an allowlisted read-only adapter directly from a SeedManifest `manifest.json`."""
        base = Path(data_dir).resolve()
        manifest_path = base / "manifest.json"
        if not manifest_path.is_file():
            raise AdapterSecurityError("manifest_not_found", "Dataset manifest.json not found.")
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        bindings: list[LocalTableBinding] = []
        for entry in payload.get("tables", []):
            rel = entry["relative_path"]
            resolved = (base / rel).resolve()
            if base not in resolved.parents:
                raise AdapterSecurityError("path_traversal_rejected", "Manifest file escapes data_dir.")
            fmt = entry["format"]
            if fmt not in {"parquet", "csv", "duckdb"}:
                raise AdapterSecurityError("unsupported_format", f"Unsupported local format: {fmt!r}")
            bindings.append(
                LocalTableBinding(
                    workspace_id=workspace_id,
                    bu_id=entry["bu_id"],
                    table_name=entry["table_name"],
                    file_path=resolved,
                    source_kind=fmt,
                    access_tier=entry["access_tier"],
                    post_silver_tier=entry.get("post_silver_tier"),
                    pii_columns=tuple(entry.get("pii_columns", [])),
                    description=entry.get("description", ""),
                )
            )
        return cls(adapter_id=adapter_id, bindings=bindings)

    def register_table(self, binding: LocalTableBinding) -> None:
        """Register an explicitly allowlisted (workspace_id, bu_id, table_name) source."""
        if self._closed:
            raise AdapterQueryError("adapter_closed", "Adapter has been closed.")
        if not _SAFE_TABLE_NAME_RE.fullmatch(binding.table_name):
            raise AdapterSecurityError("invalid_table_name", f"Invalid table name: {binding.table_name!r}")
        resolved = binding.file_path.resolve()
        if not resolved.is_file():
            raise AdapterSecurityError("source_file_missing", f"Allowlisted source file missing for {binding.table_name}.")
        if binding.source_kind not in {"parquet", "csv", "duckdb"}:
            raise AdapterSecurityError("unsupported_source_kind", f"Unsupported source kind: {binding.source_kind!r}")
        normalized = LocalTableBinding(
            workspace_id=binding.workspace_id,
            bu_id=binding.bu_id,
            table_name=binding.table_name,
            file_path=resolved,
            source_kind=binding.source_kind,
            access_tier=binding.access_tier,
            post_silver_tier=binding.post_silver_tier,
            pii_columns=binding.pii_columns,
            description=binding.description,
            source_table_name=binding.source_table_name,
        )
        key = (normalized.workspace_id, normalized.bu_id, normalized.table_name)
        self._bindings[key] = normalized

    def _scope_bindings(self, workspace_id: str, bu_id: str) -> dict[str, LocalTableBinding]:
        return {
            table_name: binding
            for (ws, bu, table_name), binding in self._bindings.items()
            if ws == workspace_id and bu == bu_id
        }

    def _open_scoped_connection(self, bindings: list[LocalTableBinding]) -> duckdb.DuckDBPyConnection:
        """Open an isolated in-memory DuckDB connection sandboxed to the exact allowlisted files."""
        con = duckdb.connect(":memory:")
        try:
            con.execute("SET threads = 1")
            allowed_files = sorted({str(b.file_path) for b in bindings})
            if allowed_files:
                paths_sql = ", ".join(_sql_quote_literal(p) for p in allowed_files)
                con.execute(f"SET allowed_paths = [{paths_sql}]")

            attached_aliases: dict[str, str] = {}
            for idx, b in enumerate(bindings):
                quoted_view = _sql_quote_ident(b.table_name)
                if b.source_kind == "parquet":
                    con.execute(
                        f"CREATE VIEW {quoted_view} AS SELECT * FROM read_parquet({_sql_quote_literal(str(b.file_path))})"
                    )
                elif b.source_kind == "csv":
                    con.execute(
                        f"CREATE VIEW {quoted_view} AS SELECT * FROM read_csv_auto({_sql_quote_literal(str(b.file_path))}, header=true, all_varchar=false)"
                    )
                elif b.source_kind == "duckdb":
                    path_str = str(b.file_path)
                    if path_str not in attached_aliases:
                        alias = f"ro_db_{idx}"
                        con.execute(f"ATTACH {_sql_quote_literal(path_str)} AS {alias} (READ_ONLY)")
                        attached_aliases[path_str] = alias
                    alias = attached_aliases[path_str]
                    src_tbl = _sql_quote_ident(b.source_table_name or b.table_name)
                    con.execute(f"CREATE VIEW {quoted_view} AS SELECT * FROM {alias}.{src_tbl}")

            # Lock down filesystem access inside DuckDB C++ engine after creating scoped views.
            con.execute("SET enable_external_access = false")
            return con
        except Exception:
            con.close()
            raise

    def healthcheck(self) -> AdapterHealth:
        started = time.perf_counter()
        if self._closed:
            return AdapterHealth(
                adapter_kind=self.adapter_kind,
                adapter_id=self.adapter_id,
                ok=False,
                read_only_verified=False,
                readonly_mode="unknown",
                allows_query_settings=False,
                latency_ms=0.0,
                error_code="adapter_closed",
                message="Adapter is closed.",
            )
        try:
            con = duckdb.connect(":memory:")
            try:
                version_row = con.execute("SELECT version()").fetchone()
                version = str(version_row[0]) if version_row else duckdb.__version__
            finally:
                con.close()
            elapsed = (time.perf_counter() - started) * 1000.0
            return AdapterHealth(
                adapter_kind=self.adapter_kind,
                adapter_id=self.adapter_id,
                ok=True,
                read_only_verified=True,
                readonly_mode="local_ro",
                allows_query_settings=True,
                latency_ms=round(elapsed, 3),
                server_version=version,
                message=f"Local read-only DuckDB {version} ready with {len(self._bindings)} allowlisted table(s).",
            )
        except Exception as exc:
            elapsed = (time.perf_counter() - started) * 1000.0
            return AdapterHealth(
                adapter_kind=self.adapter_kind,
                adapter_id=self.adapter_id,
                ok=False,
                read_only_verified=False,
                readonly_mode="unknown",
                allows_query_settings=False,
                latency_ms=round(elapsed, 3),
                error_code="duckdb_healthcheck_failed",
                message=str(exc),
            )

    def list_tables(self, *, workspace_id: str, bu_id: str) -> list[PhysicalTableMeta]:
        if self._closed:
            raise AdapterQueryError("adapter_closed", "Adapter is closed.")
        scoped = self._scope_bindings(workspace_id, bu_id)
        if not scoped:
            return []
        ordered = [scoped[name] for name in sorted(scoped)]
        con = self._open_scoped_connection(ordered)
        try:
            results: list[PhysicalTableMeta] = []
            for binding in ordered:
                quoted = _sql_quote_ident(binding.table_name)
                row_count = int(con.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0])
                desc_rows = con.execute(f"DESCRIBE SELECT * FROM {quoted}").fetchall()
                pii_set = set(binding.pii_columns) | DEFAULT_PII_OR_SECRET_COLUMNS
                cols: list[ColumnMeta] = []
                detected_pii: list[str] = []
                for col_name, col_type, null_flag, *_ in desc_rows:
                    is_pii = str(col_name) in pii_set
                    if is_pii:
                        detected_pii.append(str(col_name))
                    cols.append(
                        ColumnMeta(
                            name=str(col_name),
                            data_type=str(col_type),
                            nullable=(str(null_flag).upper() != "NO"),
                            is_pii_or_secret=is_pii,
                            access_tier="PRIVATE_NEVER_CROSS" if is_pii else binding.access_tier,
                        )
                    )
                results.append(
                    PhysicalTableMeta(
                        workspace_id=workspace_id,
                        bu_id=bu_id,
                        table_name=binding.table_name,
                        source_kind=binding.source_kind,
                        access_tier=binding.access_tier,
                        post_silver_tier=binding.post_silver_tier,
                        row_count=row_count,
                        file_sha256=_sha256_file(binding.file_path),
                        byte_size=binding.file_path.stat().st_size,
                        columns=cols,
                        pii_columns=detected_pii,
                        description=binding.description,
                    )
                )
            return results
        finally:
            con.close()

    def profile_table(
        self,
        *,
        workspace_id: str,
        bu_id: str,
        table_name: str,
        sample_limit: int = 5,
    ) -> TableProfile:
        if self._closed:
            raise AdapterQueryError("adapter_closed", "Adapter is closed.")
        if not 0 <= sample_limit <= 20:
            raise AdapterQueryError("invalid_sample_limit", "sample_limit must be between 0 and 20.")
        scoped = self._scope_bindings(workspace_id, bu_id)
        binding = scoped.get(table_name)
        if binding is None:
            raise AdapterSecurityError(
                "table_not_allowlisted",
                f"Table {table_name!r} is not allowlisted for workspace={workspace_id!r}, bu={bu_id!r}.",
            )
        con = self._open_scoped_connection([binding])
        try:
            quoted = _sql_quote_ident(binding.table_name)
            row_count = int(con.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0])
            desc_rows = con.execute(f"DESCRIBE SELECT * FROM {quoted}").fetchall()
            pii_set = set(binding.pii_columns) | DEFAULT_PII_OR_SECRET_COLUMNS
            profiles: list[ColumnProfile] = []

            for col_name, col_type, *_ in desc_rows:
                name_str = str(col_name)
                col_ident = _sql_quote_ident(name_str)
                is_pii = name_str in pii_set
                stats = con.execute(
                    f"SELECT COUNT(*) - COUNT({col_ident}), COUNT(DISTINCT {col_ident}) FROM {quoted}"
                ).fetchone()
                null_count = int(stats[0])
                distinct_count = int(stats[1])
                null_ratio = round(null_count / row_count, 6) if row_count > 0 else 0.0

                if is_pii:
                    profiles.append(
                        ColumnProfile(
                            name=name_str,
                            data_type=str(col_type),
                            null_count=null_count,
                            null_ratio=null_ratio,
                            distinct_count=distinct_count,
                            min_value=None,
                            max_value=None,
                            sample_values=[],
                            redacted=True,
                        )
                    )
                else:
                    bounds = con.execute(
                        f"SELECT CAST(MIN({col_ident}) AS VARCHAR), CAST(MAX({col_ident}) AS VARCHAR) FROM {quoted}"
                    ).fetchone()
                    samples: list[str] = []
                    if sample_limit > 0:
                        sample_rows = con.execute(
                            f"SELECT DISTINCT CAST({col_ident} AS VARCHAR) AS v "
                            f"FROM {quoted} WHERE {col_ident} IS NOT NULL ORDER BY v LIMIT {int(sample_limit)}"
                        ).fetchall()
                        samples = [str(r[0]) for r in sample_rows]
                    profiles.append(
                        ColumnProfile(
                            name=name_str,
                            data_type=str(col_type),
                            null_count=null_count,
                            null_ratio=null_ratio,
                            distinct_count=distinct_count,
                            min_value=str(bounds[0]) if bounds[0] is not None else None,
                            max_value=str(bounds[1]) if bounds[1] is not None else None,
                            sample_values=samples,
                            redacted=False,
                        )
                    )

            file_sha = _sha256_file(binding.file_path)
            digest = canonical_sha256(
                {
                    "workspace_id": workspace_id,
                    "bu_id": bu_id,
                    "table_name": table_name,
                    "file_sha256": file_sha,
                    "row_count": row_count,
                    "columns": [c.model_dump() for c in profiles],
                }
            )
            return TableProfile(
                workspace_id=workspace_id,
                bu_id=bu_id,
                table_name=table_name,
                access_tier=binding.access_tier,
                row_count=row_count,
                column_count=len(profiles),
                file_sha256=file_sha,
                columns=profiles,
                profiled_at=utc_now_rfc3339(),
                profile_sha256=digest,
            )
        finally:
            con.close()

    def execute_read_query(self, query: ParameterizedReadQuery) -> BoundedArrowResult:
        if self._closed:
            raise AdapterQueryError("adapter_closed", "Adapter is closed.")
        started = time.perf_counter()

        # 1. Fail-closed read-only SQL check.
        cleaned_sql = validate_readonly_sql(query.sql)

        # 2. Validate parameter identifiers.
        for key in query.params:
            if not _SAFE_PARAM_NAME_RE.fullmatch(key):
                raise AdapterSecurityError("invalid_param_name", f"Invalid parameter name: {key!r}")

        # 3. Verify explicit allowlist against (workspace_id, bu_id).
        scoped = self._scope_bindings(query.workspace_id, query.bu_id)
        if not scoped:
            raise AdapterSecurityError(
                "scope_has_no_tables",
                f"No allowlisted tables exist for workspace={query.workspace_id!r}, bu={query.bu_id!r}.",
            )

        # Verify declared referenced_tables first.
        for tbl in query.referenced_tables:
            if tbl not in scoped:
                raise AdapterSecurityError(
                    "table_not_allowlisted",
                    f"Referenced table {tbl!r} is not allowlisted for BU {query.bu_id!r}.",
                )

        # Extract actual table references via DuckDB's C++ SQL parser (fail-closed!).
        # Replace `$param` placeholders with `NULL` on the literal-blanked copy so DuckDB's
        # table-name extractor does not reject prepared parameters.
        _, blanked_sql = strip_sql_comments_and_strings(cleaned_sql)
        parseable_sql = re.sub(r"\$[A-Za-z_][A-Za-z0-9_]*", "NULL", blanked_sql)
        parser_con = duckdb.connect(":memory:")
        try:
            extracted_tables = sorted(parser_con.get_table_names(parseable_sql))
        except Exception as exc:
            raise AdapterQueryError("sql_parse_failed", f"Failed to parse read-only SQL: {exc}") from None
        finally:
            parser_con.close()

        for tbl in extracted_tables:
            if tbl not in scoped:
                raise AdapterSecurityError(
                    "table_not_allowlisted",
                    f"SQL references unauthorized table {tbl!r} for BU {query.bu_id!r}.",
                )

        used_tables = sorted(set(extracted_tables) | set(query.referenced_tables))
        active_bindings = [scoped[t] for t in used_tables] if used_tables else list(scoped.values())

        # 4. Execute inside isolated, path-sandboxed connection with hard timeout & row/byte caps.
        con = self._open_scoped_connection(active_bindings)
        timed_out = False

        def _interrupt() -> None:
            nonlocal timed_out
            timed_out = True
            try:
                con.interrupt()
            except Exception:
                pass

        timer = threading.Timer(query.limits.timeout_ms / 1000.0, _interrupt)
        timer.daemon = True
        timer.start()
        try:
            bounded_sql = f"SELECT * FROM ({cleaned_sql}) AS _ctx_bounded LIMIT {int(query.limits.max_rows) + 1}"
            cursor = con.execute(bounded_sql, query.params) if query.params else con.execute(bounded_sql)
            description = cursor.description or []
            raw_rows = cursor.fetchmany(query.limits.max_rows + 1)
        except duckdb.InterruptException:
            raise AdapterQueryError(
                "query_timeout",
                f"Read query exceeded timeout of {query.limits.timeout_ms} ms.",
            ) from None
        except Exception as exc:
            if timed_out:
                raise AdapterQueryError(
                    "query_timeout",
                    f"Read query exceeded timeout of {query.limits.timeout_ms} ms.",
                ) from None
            raise AdapterQueryError("duckdb_query_failed", str(exc)) from None
        finally:
            timer.cancel()
            con.close()

        truncated = len(raw_rows) > query.limits.max_rows
        if truncated:
            raw_rows = raw_rows[: query.limits.max_rows]

        col_metas = [
            ColumnMeta(
                name=str(col[0]),
                data_type=str(col[1]) if len(col) > 1 and col[1] is not None else "UNKNOWN",
                nullable=True,
                is_pii_or_secret=(str(col[0]) in DEFAULT_PII_OR_SECRET_COLUMNS),
            )
            for col in description
        ]
        col_names = [c.name for c in col_metas]
        rows = [{col_names[idx]: _normalize_cell(val) for idx, val in enumerate(row)} for row in raw_rows]

        serialized = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        result_bytes = len(serialized)
        if result_bytes > query.limits.max_result_bytes:
            raise AdapterQueryError(
                "result_bytes_exceeded",
                f"Query result ({result_bytes} bytes) exceeded max_result_bytes ({query.limits.max_result_bytes}).",
            )

        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
        receipt = AdapterExecutionReceipt(
            receipt_id=f"rcpt_{uuid4().hex[:16]}",
            adapter_kind=self.adapter_kind,
            adapter_id=self.adapter_id,
            workspace_id=query.workspace_id,
            bu_id=query.bu_id,
            query_name=query.query_name,
            sql_sha256=hashlib.sha256(cleaned_sql.encode("utf-8")).hexdigest(),
            params_sha256=canonical_sha256(query.params),
            referenced_tables=used_tables,
            row_count=len(rows),
            truncated=truncated,
            result_bytes=result_bytes,
            elapsed_ms=elapsed_ms,
            read_only_enforced=True,
            readonly_mode="local_ro",
            settings_applied={
                "max_rows": query.limits.max_rows,
                "timeout_ms": query.limits.timeout_ms,
                "max_result_bytes": query.limits.max_result_bytes,
            },
            executed_at=utc_now_rfc3339(),
        )
        return BoundedArrowResult(
            columns=col_metas,
            rows=rows,
            row_count=len(rows),
            truncated=truncated,
            result_bytes=result_bytes,
            receipt=receipt,
            result_sha256=hashlib.sha256(serialized).hexdigest(),
        )

    def close(self) -> None:
        self._closed = True
