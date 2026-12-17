"""Slim read-only SourceAdapter protocol, error hierarchy, and canonical helpers."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

AccessTier = Literal["PRIVATE_NEVER_CROSS", "ELEVATION_GATED", "BOUNDARY_AGGREGATE", "SHARED_CONTRACT"]
SourceKind = Literal["parquet", "csv", "duckdb"]


class AdapterError(Exception):
    def __init__(self, code: str, message: str) -> None:
        self.code, self.message = code, message
        super().__init__(f"[{code}] {message}")


class AdapterSecurityError(AdapterError):
    """Raised on read-only or BU/workspace boundary violations."""


class AdapterQueryError(AdapterError):
    """Raised when a bounded profile/metadata read fails."""


def utc_now_rfc3339() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def canonical_sha256(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AdapterHealth(_StrictModel):
    adapter_id: str
    ok: bool
    read_only_verified: bool
    readonly_mode: Literal["local_ro", "unknown"] = "local_ro"
    latency_ms: float = Field(ge=0.0)
    server_version: str | None = None
    error_code: str | None = None
    message: str = ""


class ColumnMeta(_StrictModel):
    name: str
    data_type: str
    nullable: bool = True
    is_pii_or_secret: bool = False
    access_tier: AccessTier | None = None


class PhysicalTableMeta(_StrictModel):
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


class ColumnProfile(_StrictModel):
    name: str
    data_type: str
    null_count: int = Field(ge=0)
    null_ratio: float = Field(ge=0.0, le=1.0)
    distinct_count: int = Field(ge=0)
    min_value: str | None = None
    max_value: str | None = None
    sample_values: list[str] = Field(default_factory=list)
    redacted: bool = False


class TableProfile(_StrictModel):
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


@runtime_checkable
class SourceAdapter(Protocol):
    adapter_id: str
    def healthcheck(self) -> AdapterHealth: ...
    def list_tables(self, *, workspace_id: str, bu_id: str) -> list[PhysicalTableMeta]: ...
    def profile_table(self, *, workspace_id: str, bu_id: str, table_name: str, sample_limit: int = 5) -> TableProfile: ...
    def close(self) -> None: ...
