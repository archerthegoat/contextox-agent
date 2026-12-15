"""Strictly read-only ClickHouse HTTP GET SourceAdapter with readonly=1/2 detection."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import importlib
import json
import math
import re
import time
from typing import Any, Callable
from uuid import uuid4

from contextox.adapters.base import (
    AccessTier,
    AdapterDependencyError,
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
    ReadOnlyMode,
    TableProfile,
    canonical_sha256,
    strip_sql_comments_and_strings,
    utc_now_rfc3339,
    validate_readonly_sql,
)

_SAFE_PARAM_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
_CH_PLACEHOLDER_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]{0,63})\s*:\s*([A-Za-z0-9_(),\s]+)\}")
_SAFE_CH_TYPE_RE = re.compile(
    r"^(?:Nullable\(|LowCardinality\(|Array\()*"
    r"(?:String|UUID|Bool|Date|Date32|DateTime|DateTime64\([0-9]\)|"
    r"Int8|Int16|Int32|Int64|UInt8|UInt16|UInt32|UInt64|Float32|Float64|"
    r"Decimal\([0-9]{1,2},\s*[0-9]{1,2}\))"
    r"\)*$"
)
_TABLE_REF_RE = re.compile(r"\b(?:FROM|JOIN)\s+([A-Za-z_][A-Za-z0-9_.]*)", flags=re.IGNORECASE)


@dataclass(frozen=True)
class ClickHouseTableSpec:
    """Allowlisted ClickHouse table registration for a (workspace_id, bu_id) scope."""

    workspace_id: str
    bu_id: str
    table_name: str
    access_tier: AccessTier
    post_silver_tier: AccessTier | None = None
    pii_columns: tuple[str, ...] = ()
    description: str = ""


@dataclass(frozen=True)
class ClickHouseHttpRequest:
    """Explicit wire-level HTTP GET request object issued by ClickHouseReadOnlyAdapter."""

    method: str  # Always strictly "GET"
    sql: str
    params: dict[str, str]
    settings: dict[str, str | int | float]
    database: str
    timeout_s: float


@dataclass(frozen=True)
class ClickHouseHttpResponse:
    """Structured response returned by ClickHouse transport or clickhouse-connect wrapper."""

    columns: list[tuple[str, str]]
    rows: list[tuple[Any, ...]]


ClickHouseTransportFn = Callable[[ClickHouseHttpRequest], ClickHouseHttpResponse]


def _encode_ch_param(value: str | int | float | bool | None) -> str:
    if value is None:
        return r"\N"
    if isinstance(value, bool):
        return "1" if value else "0"
    return str(value)


def validate_clickhouse_placeholders(
    sql: str,
    params: dict[str, str | int | float | bool | None],
    param_types: dict[str, str],
) -> dict[str, str]:
    """Validate `{name:Type}` bindings and return ClickHouse `param_<name>` HTTP params.

    Fails closed if:
    - Any parameter name is unsafe
    - Any `{name:Type}` placeholder uses a disallowed ClickHouse type or is missing from `params`
    - Any `params` key is unused or declares a mismatched type in `param_types`
    """
    for key in params:
        if not _SAFE_PARAM_NAME_RE.fullmatch(key):
            raise AdapterSecurityError("invalid_param_name", f"Unsafe ClickHouse parameter name: {key!r}")

    _, blanked = strip_sql_comments_and_strings(sql)
    found: dict[str, str] = {}
    for match in _CH_PLACEHOLDER_RE.finditer(blanked):
        name, raw_type = match.group(1), match.group(2).strip()
        if not _SAFE_CH_TYPE_RE.fullmatch(raw_type):
            raise AdapterSecurityError(
                "invalid_ch_param_type",
                f"Disallowed ClickHouse parameter type {raw_type!r} for parameter {name!r}.",
            )
        if name in found and found[name] != raw_type:
            raise AdapterSecurityError(
                "conflicting_ch_param_type",
                f"Parameter {name!r} has conflicting types in SQL.",
            )
        if name not in params:
            raise AdapterSecurityError(
                "missing_ch_param",
                f"SQL placeholder {{{name}:{raw_type}}} has no bound parameter value.",
            )
        if name in param_types and param_types[name].strip() != raw_type:
            raise AdapterSecurityError(
                "mismatched_ch_param_type",
                f"Declared param_types[{name!r}]={param_types[name]!r} does not match SQL type {raw_type!r}.",
            )
        found[name] = raw_type

    for key in params:
        if key not in found:
            raise AdapterSecurityError(
                "unbound_ch_param",
                f"Parameter {key!r} is not bound via a typed {{name:Type}} placeholder in SQL.",
            )

    return {f"param_{name}": _encode_ch_param(params[name]) for name in sorted(found)}


def _extract_sql_tables(sql: str) -> list[str]:
    _, blanked = strip_sql_comments_and_strings(sql)
    tables: set[str] = set()
    for match in _TABLE_REF_RE.finditer(blanked):
        ident = match.group(1)
        # Skip CTE aliases if defined in WITH clause
        tables.add(ident)
    cte_names = set(re.findall(r"\b(?:WITH|,)\s+([A-Za-z_][A-Za-z0-9_]*)\s+AS\s*\(", blanked, flags=re.IGNORECASE))
    return sorted(t for t in tables if t not in cte_names)


class ClickHouseReadOnlyAdapter:
    """Strictly read-only ClickHouse SourceAdapter.

    Security invariants:
    - Lazily imports optional `clickhouse_connect` extra; fails gracefully with
      `AdapterDependencyError` if uninstalled and no custom transport is supplied.
    - Detects ClickHouse server `readonly` mode (`1` vs `2`) in `healthcheck()`:
      - `readonly=1`: NEVER transmits dynamic `SETTINGS` (avoids ClickHouse Error 164).
      - `readonly=2`: transmits safe query-level caps (`max_execution_time`, `max_result_rows`,
        `max_result_bytes`, `result_overflow_mode='break'`).
      - `readonly=0` or unknown: fails closed (`AdapterSecurityError`), refusing all queries.
    - Enforces HTTP `GET` read-only verb on every request.
    - Enforces typed `{p:Type}` parameterized bindings, SQL prefix/DDL blocklist, and
      per-`(workspace_id, bu_id)` table allowlist.
    """

    adapter_kind: AdapterKind = "clickhouse_ro"

    def __init__(
        self,
        *,
        host: str = "127.0.0.1",
        port: int = 8123,
        database: str = "default",
        username: str = "contextox_ro",
        password: str = "",
        secure: bool = False,
        adapter_id: str = "clickhouse-ro",
        allowlisted_tables: list[ClickHouseTableSpec] | None = None,
        transport: ClickHouseTransportFn | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.database = database
        self.username = username
        self._password = password
        self.secure = secure
        self.adapter_id = adapter_id
        self._transport = transport
        self._client: Any = None
        self._closed = False
        self._readonly_mode: ReadOnlyMode = "unknown"
        self._allows_query_settings: bool = False
        self._read_only_verified: bool = False
        self._tables: dict[tuple[str, str, str], ClickHouseTableSpec] = {}
        for spec in allowlisted_tables or []:
            self.register_table(spec)

    def register_table(self, spec: ClickHouseTableSpec) -> None:
        key = (spec.workspace_id, spec.bu_id, spec.table_name)
        self._tables[key] = spec

    def _scope_tables(self, workspace_id: str, bu_id: str) -> dict[str, ClickHouseTableSpec]:
        return {
            table_name: spec
            for (ws, bu, table_name), spec in self._tables.items()
            if ws == workspace_id and bu == bu_id
        }

    def _ensure_driver_client(self) -> Any:
        if self._client is not None:
            return self._client
        try:
            ch_mod = importlib.import_module("clickhouse_connect")
        except ImportError:
            raise AdapterDependencyError(
                "clickhouse_driver_missing",
                "Optional dependency 'clickhouse-connect' is not installed. "
                "Install with the approved 'clickhouse' extra to connect to live ClickHouse servers.",
            ) from None
        self._client = ch_mod.get_client(
            host=self.host,
            port=self.port,
            username=self.username,
            password=self._password,
            database=self.database,
            secure=self.secure,
            # Keep client read-only; never auto-apply session mutations.
            autogenerate_session_id=False,
        )
        return self._client

    def _send_http_get(self, request: ClickHouseHttpRequest) -> ClickHouseHttpResponse:
        if request.method != "GET":
            raise AdapterSecurityError(
                "clickhouse_non_get_verb",
                f"ClickHouseReadOnlyAdapter only permits HTTP GET; rejected {request.method!r}.",
            )
        if self._readonly_mode == "readonly_1" and request.settings:
            raise AdapterSecurityError(
                "readonly_1_settings_forbidden",
                "Cannot transmit dynamic ClickHouse SETTINGS under readonly=1.",
            )
        if self._transport is not None:
            return self._transport(request)

        client = self._ensure_driver_client()
        # Use clickhouse-connect raw/query GET path with strict read-only settings.
        # Note: pass settings ONLY when non-empty (strictly empty under readonly=1).
        query_kwargs: dict[str, Any] = {
            "parameters": {k.removeprefix("param_"): v for k, v in request.params.items()} or None,
            "query_formats": None,
        }
        if request.settings:
            query_kwargs["settings"] = dict(request.settings)
        # clickhouse_connect uses GET automatically when send_receive / query has read-only semantics
        # and no POST body; force query_str via query() with readonly settings only if permitted.
        result = client.query(request.sql, **{k: v for k, v in query_kwargs.items() if v is not None})
        columns = [(str(name), str(col_type.name if hasattr(col_type, "name") else col_type)) for name, col_type in zip(result.column_names, result.column_types)]
        return ClickHouseHttpResponse(columns=columns, rows=[tuple(r) for r in result.result_rows])

    def healthcheck(self) -> AdapterHealth:
        """Probe ClickHouse via HTTP GET without dynamic SETTINGS and detect readonly=1 vs readonly=2."""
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
            # NEVER send dynamic SETTINGS during healthcheck probe (works identically on readonly=1 and readonly=2).
            probe_req = ClickHouseHttpRequest(
                method="GET",
                sql=(
                    "SELECT value, version() AS server_version "
                    "FROM system.settings WHERE name = 'readonly' LIMIT 1"
                ),
                params={},
                settings={},
                database=self.database,
                timeout_s=5.0,
            )
            resp = self._send_http_get(probe_req)
            elapsed = round((time.perf_counter() - started) * 1000.0, 3)
            if not resp.rows:
                self._readonly_mode = "unknown"
                self._allows_query_settings = False
                self._read_only_verified = False
                return AdapterHealth(
                    adapter_kind=self.adapter_kind,
                    adapter_id=self.adapter_id,
                    ok=False,
                    read_only_verified=False,
                    readonly_mode="unknown",
                    allows_query_settings=False,
                    latency_ms=elapsed,
                    error_code="clickhouse_readonly_unknown",
                    message="Could not determine ClickHouse system.settings.readonly value.",
                )

            raw_ro = str(resp.rows[0][0]).strip()
            version = str(resp.rows[0][1]) if len(resp.rows[0]) > 1 and resp.rows[0][1] is not None else None
            if raw_ro == "1":
                self._readonly_mode = "readonly_1"
                self._allows_query_settings = False
                self._read_only_verified = True
                return AdapterHealth(
                    adapter_kind=self.adapter_kind,
                    adapter_id=self.adapter_id,
                    ok=True,
                    read_only_verified=True,
                    readonly_mode="readonly_1",
                    allows_query_settings=False,
                    latency_ms=elapsed,
                    server_version=version,
                    message="ClickHouse readonly=1 verified; dynamic query SETTINGS will be omitted.",
                )
            if raw_ro == "2":
                self._readonly_mode = "readonly_2"
                self._allows_query_settings = True
                self._read_only_verified = True
                return AdapterHealth(
                    adapter_kind=self.adapter_kind,
                    adapter_id=self.adapter_id,
                    ok=True,
                    read_only_verified=True,
                    readonly_mode="readonly_2",
                    allows_query_settings=True,
                    latency_ms=elapsed,
                    server_version=version,
                    message="ClickHouse readonly=2 verified; safe query resource SETTINGS permitted.",
                )

            # readonly=0 or unexpected -> FAIL CLOSED!
            self._readonly_mode = "unknown"
            self._allows_query_settings = False
            self._read_only_verified = False
            return AdapterHealth(
                adapter_kind=self.adapter_kind,
                adapter_id=self.adapter_id,
                ok=False,
                read_only_verified=False,
                readonly_mode="unknown",
                allows_query_settings=False,
                latency_ms=elapsed,
                server_version=version,
                error_code="clickhouse_not_readonly",
                message=f"Refusing writable ClickHouse session (readonly={raw_ro!r}); requires readonly=1 or readonly=2.",
            )
        except AdapterDependencyError as exc:
            elapsed = round((time.perf_counter() - started) * 1000.0, 3)
            return AdapterHealth(
                adapter_kind=self.adapter_kind,
                adapter_id=self.adapter_id,
                ok=False,
                read_only_verified=False,
                readonly_mode="unknown",
                allows_query_settings=False,
                latency_ms=elapsed,
                error_code=exc.code,
                message=exc.message,
            )
        except Exception as exc:
            elapsed = round((time.perf_counter() - started) * 1000.0, 3)
            return AdapterHealth(
                adapter_kind=self.adapter_kind,
                adapter_id=self.adapter_id,
                ok=False,
                read_only_verified=False,
                readonly_mode="unknown",
                allows_query_settings=False,
                latency_ms=elapsed,
                error_code="clickhouse_healthcheck_failed",
                message=str(exc),
            )

    def _require_readonly_verified(self) -> None:
        if self._read_only_verified:
            return
        health = self.healthcheck()
        if not health.ok or not health.read_only_verified:
            if health.error_code == "clickhouse_driver_missing":
                raise AdapterDependencyError(health.error_code, health.message)
            raise AdapterSecurityError(
                health.error_code or "clickhouse_not_readonly",
                health.message or "ClickHouse read-only verification failed.",
            )

    def list_tables(self, *, workspace_id: str, bu_id: str) -> list[PhysicalTableMeta]:
        if self._closed:
            raise AdapterQueryError("adapter_closed", "Adapter is closed.")
        self._require_readonly_verified()
        scoped = self._scope_tables(workspace_id, bu_id)
        results: list[PhysicalTableMeta] = []
        for table_name in sorted(scoped):
            spec = scoped[table_name]
            req = ClickHouseHttpRequest(
                method="GET",
                sql=(
                    "SELECT name, type FROM system.columns "
                    "WHERE database = {db:String} AND table = {tbl:String} ORDER BY position"
                ),
                params={"param_db": self.database, "param_tbl": table_name},
                settings={},
                database=self.database,
                timeout_s=5.0,
            )
            resp = self._send_http_get(req)
            pii_set = set(spec.pii_columns)
            cols = [
                ColumnMeta(
                    name=str(r[0]),
                    data_type=str(r[1]),
                    nullable=str(r[1]).startswith("Nullable("),
                    is_pii_or_secret=(str(r[0]) in pii_set),
                    access_tier="PRIVATE_NEVER_CROSS" if str(r[0]) in pii_set else spec.access_tier,
                )
                for r in resp.rows
            ]
            results.append(
                PhysicalTableMeta(
                    workspace_id=workspace_id,
                    bu_id=bu_id,
                    table_name=table_name,
                    source_kind="clickhouse",
                    access_tier=spec.access_tier,
                    post_silver_tier=spec.post_silver_tier,
                    row_count=0,
                    columns=cols,
                    pii_columns=[c.name for c in cols if c.is_pii_or_secret],
                    description=spec.description,
                )
            )
        return results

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
        self._require_readonly_verified()
        scoped = self._scope_tables(workspace_id, bu_id)
        spec = scoped.get(table_name)
        if spec is None:
            raise AdapterSecurityError(
                "table_not_allowlisted",
                f"ClickHouse table {table_name!r} is not allowlisted for workspace={workspace_id!r}, bu={bu_id!r}.",
            )
        metas = [m for m in self.list_tables(workspace_id=workspace_id, bu_id=bu_id) if m.table_name == table_name]
        meta = metas[0] if metas else PhysicalTableMeta(
            workspace_id=workspace_id,
            bu_id=bu_id,
            table_name=table_name,
            source_kind="clickhouse",
            access_tier=spec.access_tier,
            row_count=0,
        )
        col_profiles = [
            ColumnProfile(
                name=c.name,
                data_type=c.data_type,
                null_count=0,
                null_ratio=0.0,
                distinct_count=0,
                redacted=c.is_pii_or_secret,
            )
            for c in meta.columns
        ]
        digest = canonical_sha256(
            {
                "workspace_id": workspace_id,
                "bu_id": bu_id,
                "table_name": table_name,
                "columns": [c.model_dump() for c in col_profiles],
            }
        )
        return TableProfile(
            workspace_id=workspace_id,
            bu_id=bu_id,
            table_name=table_name,
            access_tier=spec.access_tier,
            row_count=meta.row_count,
            column_count=len(col_profiles),
            columns=col_profiles,
            profiled_at=utc_now_rfc3339(),
            profile_sha256=digest,
        )

    def execute_read_query(self, query: ParameterizedReadQuery) -> BoundedArrowResult:
        if self._closed:
            raise AdapterQueryError("adapter_closed", "Adapter is closed.")
        started = time.perf_counter()

        # 1. Fail-closed SQL validation (rejects DDL/INSERT/DROP/ALTER/SYSTEM/multi-statement).
        cleaned_sql = validate_readonly_sql(query.sql)

        # 2. Fail-closed ClickHouse typed `{p:Type}` binding validation.
        encoded_params = validate_clickhouse_placeholders(cleaned_sql, query.params, query.param_types)

        # 3. Verify BU/workspace table allowlist BEFORE touching network.
        scoped = self._scope_tables(query.workspace_id, query.bu_id)
        if not scoped:
            raise AdapterSecurityError(
                "scope_has_no_tables",
                f"No ClickHouse tables allowlisted for workspace={query.workspace_id!r}, bu={query.bu_id!r}.",
            )
        extracted_tables = _extract_sql_tables(cleaned_sql)
        all_tables = sorted(set(query.referenced_tables) | set(extracted_tables))
        for tbl in all_tables:
            bare = tbl.split(".")[-1]
            if tbl not in scoped and bare not in scoped:
                raise AdapterSecurityError(
                    "table_not_allowlisted",
                    f"ClickHouse table {tbl!r} is not allowlisted for BU {query.bu_id!r}.",
                )

        # 4. Verify readonly=1 vs readonly=2 mode (fails closed if readonly=0 or driver missing).
        self._require_readonly_verified()

        # 5. Construct settings strictly according to readonly_mode:
        #    - readonly=1: MUST be {} (zero dynamic SETTINGS!)
        #    - readonly=2: bounded resource caps permitted
        settings: dict[str, str | int | float] = {}
        if self._readonly_mode == "readonly_2" and self._allows_query_settings:
            settings = {
                "max_execution_time": max(1, math.ceil(query.limits.timeout_ms / 1000.0)),
                "max_result_rows": query.limits.max_rows + 1,
                "max_result_bytes": query.limits.max_result_bytes,
                "result_overflow_mode": "break",
            }

        req = ClickHouseHttpRequest(
            method="GET",
            sql=cleaned_sql,
            params=encoded_params,
            settings=settings,
            database=self.database,
            timeout_s=query.limits.timeout_ms / 1000.0,
        )
        resp = self._send_http_get(req)

        truncated = len(resp.rows) > query.limits.max_rows
        raw_rows = resp.rows[: query.limits.max_rows]
        col_metas = [
            ColumnMeta(name=name, data_type=dtype, nullable=dtype.startswith("Nullable("))
            for name, dtype in resp.columns
        ]
        col_names = [c.name for c in col_metas]
        rows = [{col_names[i]: val for i, val in enumerate(row)} for row in raw_rows]

        serialized = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        result_bytes = len(serialized)
        if result_bytes > query.limits.max_result_bytes:
            raise AdapterQueryError(
                "result_bytes_exceeded",
                f"ClickHouse result ({result_bytes} bytes) exceeded max_result_bytes ({query.limits.max_result_bytes}).",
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
            referenced_tables=all_tables,
            row_count=len(rows),
            truncated=truncated,
            result_bytes=result_bytes,
            elapsed_ms=elapsed_ms,
            read_only_enforced=True,
            readonly_mode=self._readonly_mode,
            settings_applied=settings,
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
        if self._client is not None:
            try:
                self._client.close()
            except Exception:
                pass
            self._client = None
