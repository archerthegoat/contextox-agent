"""Slim GovernanceStore facade delegating to db.py, governance.py, and kb.py."""

from __future__ import annotations

import sqlite3

from contextox.db import (
    StoreConflictError,
    StoreError,
    StoreNotFoundError,
    StorePermissionError,
    StoreValidationError,
    _parse_iso_utc,
    _validate_id,
)
from contextox.governance import (
    MAX_UPLOAD_BYTES,
    AccessGrantRecord,
    _parse_xlsx_rows,
    _profile_uploaded_bytes,
    _sanitize_svg_text,
    visible_to,
)
from contextox.kb import KbMixin


class GovernanceStore(KbMixin):
    """Thread-safe SQLite & DuckDB governance store facade for Cantir v2."""

    def _bootstrap_workspace_in_tx(self, con: sqlite3.Connection, ws_id: str, *, seeded: bool) -> None:
        self._ensure_org_baseline_in_tx(con, ws_id)
        self._ensure_draft_row_in_tx(con, ws_id)
        self._ensure_baseline_kb_assets_in_tx(con, ws_id)
        if seeded:
            self._ensure_seeded_canvas_in_tx(con, ws_id)
            self._ensure_baseline_kb_entries_in_tx(con, ws_id)
        else:
            self._ensure_single_active_kb_versions_in_tx(con, ws_id)
        self._ensure_fts_index_synced_in_tx(con, ws_id)


__all__ = [
    "AccessGrantRecord",
    "GovernanceStore",
    "MAX_UPLOAD_BYTES",
    "StoreConflictError",
    "StoreError",
    "StoreNotFoundError",
    "StorePermissionError",
    "StoreValidationError",
    "_parse_iso_utc",
    "_parse_xlsx_rows",
    "_profile_uploaded_bytes",
    "_sanitize_svg_text",
    "_validate_id",
    "visible_to",
]
