"""Slim read-only SourceAdapters for ContextOx v2."""

from contextox.adapters.base import (
    AccessTier, AdapterError, AdapterHealth, AdapterQueryError, AdapterSecurityError,
    ColumnMeta, ColumnProfile, PhysicalTableMeta, SourceAdapter, SourceKind, TableProfile,
    canonical_sha256, utc_now_rfc3339,
)
from contextox.adapters.duckdb_local import DEFAULT_PII_OR_SECRET_COLUMNS, DuckDbLocalAdapter, LocalTableBinding

__all__ = [
    "AccessTier", "AdapterError", "AdapterHealth", "AdapterQueryError", "AdapterSecurityError",
    "ColumnMeta", "ColumnProfile", "DEFAULT_PII_OR_SECRET_COLUMNS", "DuckDbLocalAdapter",
    "LocalTableBinding", "PhysicalTableMeta", "SourceAdapter", "SourceKind", "TableProfile",
    "canonical_sha256", "utc_now_rfc3339",
]
