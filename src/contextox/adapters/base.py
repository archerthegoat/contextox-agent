"""Database-agnostic read-only SourceAdapter protocol, Pydantic contracts, and SQL guards."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import re
from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, field_validator


AccessTier = Literal[
    "PRIVATE_NEVER_CROSS",
    "ELEVATION_GATED",
    "BOUNDARY_AGGREGATE",
    "SHARED_CONTRACT",
]

AdapterKind = Literal["duckdb_local", "clickhouse_ro", "postgres_ro"]
SourceKind = Literal["parquet", "csv", "duckdb", "clickhouse", "postgres"]
ReadOnlyMode = Literal["local_ro", "readonly_1", "readonly_2", "unknown"]

_SAFE_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]{0,127}$")
_SAFE_SCOPE_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")

# Strict fail-closed forbidden SQL keywords/tokens outside string literals.
_FORBIDDEN_SQL_KEYWORDS: frozenset[str] = frozenset(
    {
        "INSERT",
        "UPDATE",
        "DELETE",
        "DROP",
        "CREATE",
        "ALTER",
        "TRUNCATE",
        "ATTACH",
        "DETACH",
        "COPY",
        "EXPORT",
        "IMPORT",
        "INSTALL",
        "LOAD",
        "PRAGMA",
        "SET",
        "RESET",
        "CALL",
        "GRANT",
        "REVOKE",
        "MERGE",
        "REPLACE",
        "OPTIMIZE",
        "SYSTEM",
        "KILL",
        "EXCHANGE",
        "RENAME",
        "USE",
        "EXEC",
        "EXECUTE",
        "VACUUM",
        "CHECKPOINT",
        "OUTFILE",
        "INFILE",
        "READ_PARQUET",
        "READ_CSV",
        "READ_CSV_AUTO",
        "READ_JSON",
        "READ_JSON_AUTO",
        "READ_NDJSON",
        "READ_TEXT",
        "READ_BLOB",
        "GLOB",
        "PARQUET_SCAN",
        "CSV_SCAN",
        "HTTPFS",
        "ICEBERG_SCAN",
        "DELTA_SCAN",
        "POSTGRES_SCAN",
        "SQLITE_SCAN",
        "MYSQL_SCAN",
        "DUCKDB_SETTINGS",
        "DUCKDB_SECRETS",
        "ENV",
        "GETENV",
        "CURRENT_SETTING",
    }
)


class AdapterError(Exception):
    """Base error for SourceAdapter failures without leaking raw secrets or paths."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"[{code}] {message}")


class AdapterSecurityError(AdapterError):
    """Raised when a query or table access violates read-only or BU/workspace boundaries."""


class AdapterDependencyError(AdapterError):
    """Raised when an optional adapter driver (e.g. clickhouse-connect) is unavailable."""


class AdapterQueryError(AdapterError):
    """Raised when a bounded read query fails execution or exceeds limits."""


def utc_now_rfc3339() -> str:
    """Return canonical UTC RFC3339 timestamp."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def canonical_sha256(payload: Any) -> str:
    """Compute deterministic SHA-256 over canonical JSON."""
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def strip_sql_comments_and_strings(sql: str) -> tuple[str, str]:
    """Return (sql_without_comments, sql_with_literals_blanked) respecting SQL quotes.

    Rejects unterminated string literals or block comments fail-closed.
    """
    no_comments: list[str] = []
    blanked: list[str] = []
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        nxt = sql[i + 1] if i + 1 < n else ""
        # Line comment --
        if ch == "-" and nxt == "-":
            i += 2
            while i < n and sql[i] != "\n":
                i += 1
            no_comments.append(" ")
            blanked.append(" ")
            continue
        # Block comment /* ... */
        if ch == "/" and nxt == "*":
            end = sql.find("*/", i + 2)
            if end == -1:
                raise AdapterSecurityError("sql_unterminated_comment", "Unterminated SQL block comment rejected.")
            i = end + 2
            no_comments.append(" ")
            blanked.append(" ")
            continue
        # Single-quoted string literal
        if ch == "'":
            j = i + 1
            while j < n:
                if sql[j] == "'":
                    if j + 1 < n and sql[j + 1] == "'":
                        j += 2
                        continue
                    break
                j += 1
            if j >= n:
                raise AdapterSecurityError("sql_unterminated_string", "Unterminated SQL string literal rejected.")
            literal = sql[i : j + 1]
            no_comments.append(literal)
            blanked.append(" '' ")
            i = j + 1
            continue
        # Double-quoted identifier
        if ch == '"':
            j = i + 1
            while j < n:
                if sql[j] == '"':
                    if j + 1 < n and sql[j + 1] == '"':
                        j += 2
                        continue
                    break
                j += 1
            if j >= n:
                raise AdapterSecurityError("sql_unterminated_identifier", "Unterminated SQL identifier rejected.")
            ident = sql[i : j + 1]
            no_comments.append(ident)
            blanked.append(ident)
            i = j + 1
            continue
        no_comments.append(ch)
        blanked.append(ch)
        i += 1
    return "".join(no_comments).strip(), "".join(blanked).strip()


def validate_readonly_sql(sql: str) -> str:
    """Validate that SQL is a single strictly read-only SELECT / WITH query.

    Returns cleaned SQL (comments stripped, optional trailing semicolon stripped).
    Raises AdapterSecurityError on any DDL/DML, multi-statement, or file-escape token.
    """
    if not isinstance(sql, str) or not sql.strip():
        raise AdapterSecurityError("sql_empty", "Empty SQL statement rejected.")

    cleaned, blanked = strip_sql_comments_and_strings(sql)
    if not cleaned:
        raise AdapterSecurityError("sql_empty", "SQL containing only comments rejected.")

    # Reject multi-statement queries (any semicolon other than a single trailing one).
    stripped_blanked = blanked.rstrip()
    if stripped_blanked.endswith(";"):
        stripped_blanked = stripped_blanked[:-1].rstrip()
        cleaned = cleaned.rstrip()
        if cleaned.endswith(";"):
            cleaned = cleaned[:-1].rstrip()
    if ";" in stripped_blanked:
        raise AdapterSecurityError("sql_multistatement_rejected", "Multiple SQL statements are forbidden.")

    # Extract uppercase word tokens outside string literals.
    tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", stripped_blanked)
    if not tokens:
        raise AdapterSecurityError("sql_invalid", "No valid SQL tokens found.")

    first = tokens[0].upper()
    if first not in {"SELECT", "WITH"}:
        raise AdapterSecurityError(
            "sql_non_readonly_prefix",
            f"Only read-only SELECT/WITH statements are permitted; rejected prefix '{first}'.",
        )

    for tok in tokens:
        upper = tok.upper()
        if upper in _FORBIDDEN_SQL_KEYWORDS:
            raise AdapterSecurityError(
                "sql_forbidden_keyword",
                f"Forbidden write/DDL/external-access keyword '{upper}' rejected.",
            )

    # Also block trailing INTO clause (e.g. SELECT ... INTO ...)
    if re.search(r"\bINTO\b", stripped_blanked, flags=re.IGNORECASE):
        raise AdapterSecurityError("sql_forbidden_into", "SELECT INTO is forbidden in read-only mode.")

    return cleaned


class AdapterHealth(BaseModel):
    """Health and read-only capability status of a SourceAdapter."""

    model_config = ConfigDict(extra="forbid")

    adapter_kind: AdapterKind
    adapter_id: str
    ok: bool
    read_only_verified: bool
    readonly_mode: ReadOnlyMode
    allows_query_settings: bool
    latency_ms: float = Field(ge=0.0)
    server_version: str | None = None
    error_code: str | None = None
    message: str = ""


class ColumnMeta(BaseModel):
    """Metadata for a single physical or virtual table column."""

    model_config = ConfigDict(extra="forbid")

    name: str
    data_type: str
    nullable: bool = True
    is_pii_or_secret: bool = False
    access_tier: AccessTier | None = None


class PhysicalTableMeta(BaseModel):
    """Metadata describing an allowlisted BU-scoped physical table."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    bu_id: str
    table_name: str
    source_kind: SourceKind
    access_tier: AccessTier
    post_silver_tier: AccessTier | None = None
    row_count: int = Field(ge=0)
    file_sha256: str | None = None
    byte_size: int | None = Field(default=None, ge=0)
    columns: list[ColumnMeta] = Field(default_factory=list)
    pii_columns: list[str] = Field(default_factory=list)
    description: str = ""


class ColumnProfile(BaseModel):
    """Bounded deterministic column profile (PII/secret samples always redacted)."""

    model_config = ConfigDict(extra="forbid")

    name: str
    data_type: str
    null_count: int = Field(ge=0)
    null_ratio: float = Field(ge=0.0, le=1.0)
    distinct_count: int = Field(ge=0)
    min_value: str | None = None
    max_value: str | None = None
    sample_values: list[str] = Field(default_factory=list)
    redacted: bool = False


class TableProfile(BaseModel):
    """Deterministic profile of an allowlisted BU-scoped table."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    bu_id: str
    table_name: str
    access_tier: AccessTier
    row_count: int = Field(ge=0)
    column_count: int = Field(ge=0)
    file_sha256: str | None = None
    columns: list[ColumnProfile]
    profiled_at: str
    profile_sha256: str


class QueryLimits(BaseModel):
    """Hard resource bounds enforced on every adapter read query."""

    model_config = ConfigDict(extra="forbid")

    max_rows: int = Field(default=1000, ge=1, le=50_000)
    timeout_ms: int = Field(default=5000, ge=100, le=60_000)
    max_result_bytes: int = Field(default=2 * 1024 * 1024, ge=1024, le=16 * 1024 * 1024)
    k_anonymity_min: int | None = Field(default=None, ge=2, le=10_000)


class ParameterizedReadQuery(BaseModel):
    """Strictly scoped, parameterized, bounded read-only query request."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    bu_id: str
    query_name: str = Field(min_length=1, max_length=128)
    sql: str = Field(min_length=6, max_length=32_768)
    params: dict[str, str | int | float | bool | None] = Field(default_factory=dict)
    param_types: dict[str, str] = Field(default_factory=dict)
    referenced_tables: list[str] = Field(default_factory=list)
    limits: QueryLimits = Field(default_factory=QueryLimits)

    @field_validator("workspace_id", "bu_id")
    @classmethod
    def _validate_scope(cls, value: str) -> str:
        if not _SAFE_SCOPE_RE.fullmatch(value):
            raise ValueError("Invalid workspace_id or bu_id identifier.")
        return value

    @field_validator("referenced_tables")
    @classmethod
    def _validate_tables(cls, tables: list[str]) -> list[str]:
        for table in tables:
            if not _SAFE_IDENT_RE.fullmatch(table):
                raise ValueError(f"Invalid table identifier: {table!r}")
        return tables


class AdapterExecutionReceipt(BaseModel):
    """Immutable audit receipt recorded for every adapter query execution."""

    model_config = ConfigDict(extra="forbid")

    receipt_id: str
    adapter_kind: AdapterKind
    adapter_id: str
    workspace_id: str
    bu_id: str
    query_name: str
    sql_sha256: str
    params_sha256: str
    referenced_tables: list[str]
    row_count: int = Field(ge=0)
    truncated: bool
    result_bytes: int = Field(ge=0)
    elapsed_ms: float = Field(ge=0.0)
    read_only_enforced: bool = True
    readonly_mode: ReadOnlyMode
    settings_applied: dict[str, str | int | float] = Field(default_factory=dict)
    executed_at: str


class BoundedArrowResult(BaseModel):
    """Bounded columnar/row query result with execution receipt and digest.

    Provides Arrow-compatible columnar orientation (`to_columnar_dict()`) without
    requiring pyarrow as a mandatory runtime dependency.
    """

    model_config = ConfigDict(extra="forbid")

    columns: list[ColumnMeta]
    rows: list[dict[str, Any]]
    row_count: int = Field(ge=0)
    truncated: bool
    result_bytes: int = Field(ge=0)
    receipt: AdapterExecutionReceipt
    result_sha256: str

    def to_columnar_dict(self) -> dict[str, list[Any]]:
        """Return Arrow-style column-oriented dictionary {col_name: [values...]}."""
        return {col.name: [row.get(col.name) for row in self.rows] for col in self.columns}


@runtime_checkable
class SourceAdapter(Protocol):
    """Database-agnostic read-only SourceAdapter protocol (Zone 0 -> Zone 1/2)."""

    adapter_id: str
    adapter_kind: AdapterKind

    def healthcheck(self) -> AdapterHealth:
        """Verify connectivity and read-only enforcement mode."""
        ...

    def list_tables(self, *, workspace_id: str, bu_id: str) -> list[PhysicalTableMeta]:
        """List explicitly allowlisted tables for (workspace_id, bu_id)."""
        ...

    def profile_table(
        self,
        *,
        workspace_id: str,
        bu_id: str,
        table_name: str,
        sample_limit: int = 5,
    ) -> TableProfile:
        """Compute deterministic, PII-redacted schema and summary profile."""
        ...

    def execute_read_query(self, query: ParameterizedReadQuery) -> BoundedArrowResult:
        """Execute a strictly read-only, bounded, parameterized query."""
        ...

    def close(self) -> None:
        """Release any open handles cleanly."""
        ...
