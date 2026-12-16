"""Clean v2 SQLite governance store for Cantir (`cantir_v2.db`).

Enforces:
- WAL mode, foreign keys ON, busy_timeout, thread-safe access
- Strict `(workspace_id, bu_id)` scoping on every persisted object query
- CAS version + SHA-256 verification on cleansing compilation & Dual-BU sign-off
- Atomic SQLite transaction for Dual-BU contract publication & Mission completion
- Append-only / immutable `policy_audit_receipts` enforced via SQLite triggers
"""

from __future__ import annotations

from contextlib import contextmanager
import csv
from datetime import date, datetime, timezone
from decimal import Decimal
import hashlib
import hmac
import io
import json
from pathlib import Path
import re
import secrets
import sqlite3
import struct
import threading
from typing import Any, Callable, Iterator, get_args
from uuid import uuid4
import weakref
import xml.etree.ElementTree as ET
import zipfile

import duckdb

from contextox.adapters.base import canonical_sha256, utc_now_rfc3339
from contextox.adapters.duckdb_local import DEFAULT_PII_OR_SECRET_COLUMNS
from contextox.cleansing import (
    CleansingPlanSpec,
    CompiledSilverResult,
    CrossBuDeConflictReport,
    DualBuAdjudicationProposal,
    build_csv_read_expr,
    register_pre_compile_hook,
    unregister_pre_compile_hook,
)
from contextox.data_seed import SeedManifest
from contextox.models import (
    AccessTier,
    AdjudicationSignResponse,
    ApprovalDecision,
    ApprovalReceiptRecord,
    BU_METADATA,
    BuId,
    BusinessUnitRecord,
    CleansingCompileResponse,
    CleansingPlanRecord,
    CrossBuGrantRecord,
    DataSourceRecord,
    DbAdapterKind,
    DbConnectionRecord,
    DbConnectionStatus,
    DeMissionRecord,
    DirtyCellHighlight,
    DualBuAdjudicationRecord,
    ExecutionMode,
    KbAssetKind,
    KbAssetLifecycle,
    KbAssetRecord,
    KbBusinessConfirmResponse,
    KbBusinessReviewState,
    KbCanvasTablesResponse,
    KbCatalogResponse,
    KbCloneDraftResponse,
    KbConfirmDecision,
    KbConfirmationRecord,
    KbFinalApprovalState,
    KbFinalApproveResponse,
    KbGraphEdge,
    KbGraphEdgeKind,
    KbGraphNode,
    KbGraphNodeKind,
    KbGraphResponse,
    KbGraphStats,
    KbLibraryCounts,
    KbLibraryScope,
    KbLibraryScopeFilter,
    KbLineageConsumerNode,
    KbLineageEdge,
    KbLineageGraph,
    KbLineageKbNode,
    KbLineageSourceNode,
    KbLineageTransformNode,
    KbPipelineResponse,
    KbPipelineStepRecord,
    KbSavedViewDeleteResponse,
    KbSavedViewRecord,
    KbSchemaDraftRecord,
    KbSchemaField,
    KbSearchHit,
    KbSuperAdminQuickConfirmResponse,
    KbViewDataColumn,
    KbViewType,
    KnowledgeBaseEntryRecord,
    MissionStatus,
    OperatingBuId,
    OrgAccessGrantRecord,
    OrgCreatePersonaRole,
    OrgDepartmentRecord,
    OrgOverviewResponse,
    OrgPermissionByBu,
    OrgPermissionCell,
    OrgPermissionMatrixRow,
    OrgPersonaRecord,
    OrgProcessStatus,
    PolicyAuditReceipt,
    PolicyDecision,
    PreviewColumnMeta,
    ProviderKind,
    RunEventEnvelope,
    SemanticContractVersion,
    SourceAccessStatus,
    UploadFileKind,
    UploadedFileRecord,
    Workspace,
)

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,80}$")


class StoreError(Exception):
    """Base error for Cantir governance store operations."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"[{code}] {message}")


class StoreNotFoundError(StoreError):
    """Raised when a scoped object does not exist in the target workspace."""


class StoreConflictError(StoreError):
    """Raised on CAS version mismatch, SHA-256 mismatch, or invalid state transition."""


class StoreValidationError(StoreError):
    """Raised on malformed scope identifiers or invariant violations."""


class StorePermissionError(StoreError):
    """Raised when PEP denies access to a scoped object (HTTP 403)."""


class WorkspaceStoreBusyError(StoreError):
    """Compatibility exception raised when credentials cannot mutate during active runs."""

    def __init__(self, message: str = "Workspace store is busy.") -> None:
        super().__init__("workspace_store_busy", message)


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS workspaces (
    workspace_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    enterprise_name TEXT NOT NULL,
    actor_mode TEXT NOT NULL DEFAULT 'local-simulated-bu-actor',
    seeded INTEGER NOT NULL DEFAULT 0,
    dataset_dir TEXT,
    manifest_sha256 TEXT,
    total_rows INTEGER NOT NULL DEFAULT 0,
    table_count INTEGER NOT NULL DEFAULT 0,
    revision INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS business_units (
    workspace_id TEXT NOT NULL,
    bu_id TEXT NOT NULL,
    display_name TEXT NOT NULL,
    display_name_zh TEXT NOT NULL,
    mcp_scope TEXT NOT NULL,
    actor_mode TEXT NOT NULL DEFAULT 'local-simulated-bu-actor',
    silver_compiled INTEGER NOT NULL DEFAULT 0,
    silver_plan_id TEXT,
    silver_plan_sha256 TEXT,
    silver_compiled_at TEXT,
    PRIMARY KEY (workspace_id, bu_id),
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS source_tables (
    source_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    bu_id TEXT NOT NULL,
    table_name TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    format TEXT NOT NULL,
    access_tier TEXT NOT NULL,
    post_silver_tier TEXT NOT NULL,
    row_count INTEGER NOT NULL,
    byte_size INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    pii_columns_json TEXT NOT NULL DEFAULT '[]',
    description TEXT NOT NULL DEFAULT '',
    registered_at TEXT NOT NULL,
    UNIQUE (workspace_id, table_name),
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS cleansing_plans (
    plan_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    bu_id TEXT NOT NULL,
    plan_version TEXT NOT NULL,
    version INTEGER NOT NULL,
    status TEXT NOT NULL,
    plan_sha256 TEXT NOT NULL,
    source_manifest_sha256 TEXT NOT NULL,
    spec_json TEXT NOT NULL,
    approved_by TEXT,
    compiled_result_json TEXT,
    created_at TEXT NOT NULL,
    compiled_at TEXT,
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_cleansing_plans_ws_bu
    ON cleansing_plans (workspace_id, bu_id, version DESC);

CREATE TABLE IF NOT EXISTS missions (
    mission_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    mission_kind TEXT NOT NULL DEFAULT 'de_alignment',
    objective TEXT NOT NULL,
    execution_mode TEXT NOT NULL,
    status TEXT NOT NULL,
    fiscal_month TEXT NOT NULL,
    drift_month TEXT NOT NULL,
    ecom_plan_sha256 TEXT NOT NULL,
    fin_plan_sha256 TEXT NOT NULL,
    conflict_report_json TEXT,
    live_agent_summary TEXT,
    error_message TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT,
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_missions_ws_created
    ON missions (workspace_id, created_at DESC);

CREATE TABLE IF NOT EXISTS dual_bu_adjudications (
    ticket_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    mission_id TEXT NOT NULL,
    proposal_id TEXT NOT NULL,
    contract_name TEXT NOT NULL,
    target_version TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    payload_sha256 TEXT NOT NULL,
    status TEXT NOT NULL,
    required_approvers_json TEXT NOT NULL,
    actor_mode TEXT NOT NULL DEFAULT 'local-simulated-bu-actor',
    fiscal_month TEXT NOT NULL,
    proposed_canonical_formula TEXT NOT NULL,
    conflict_ids_json TEXT NOT NULL,
    impact_summary_json TEXT NOT NULL,
    evidence_anchor_hashes_json TEXT NOT NULL,
    published_contract_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    FOREIGN KEY (mission_id) REFERENCES missions(mission_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_adjudications_ws_mission
    ON dual_bu_adjudications (workspace_id, mission_id);

CREATE TABLE IF NOT EXISTS approval_receipts (
    receipt_id TEXT PRIMARY KEY,
    ticket_id TEXT NOT NULL,
    workspace_id TEXT NOT NULL,
    actor_bu TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    actor_mode TEXT NOT NULL DEFAULT 'local-simulated-bu-actor',
    decision TEXT NOT NULL,
    signed_version INTEGER NOT NULL,
    signed_payload_sha256 TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    receipt_hmac_sha256 TEXT NOT NULL,
    signed_at TEXT NOT NULL,
    UNIQUE (ticket_id, actor_bu, signed_version),
    FOREIGN KEY (ticket_id) REFERENCES dual_bu_adjudications(ticket_id) ON DELETE CASCADE,
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);

CREATE TRIGGER IF NOT EXISTS trg_approval_receipts_no_update
BEFORE UPDATE ON approval_receipts
BEGIN
    SELECT RAISE(ABORT, 'approval_receipts are immutable');
END;

CREATE TRIGGER IF NOT EXISTS trg_approval_receipts_no_delete
BEFORE DELETE ON approval_receipts
BEGIN
    SELECT RAISE(ABORT, 'approval_receipts are immutable');
END;

CREATE TABLE IF NOT EXISTS semantic_contracts (
    contract_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    mission_id TEXT NOT NULL,
    ticket_id TEXT NOT NULL,
    contract_name TEXT NOT NULL,
    version TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'published',
    fiscal_month TEXT NOT NULL,
    canonical_formula TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL,
    conflict_ids_json TEXT NOT NULL,
    impact_summary_json TEXT NOT NULL,
    evidence_anchor_hashes_json TEXT NOT NULL,
    approval_receipts_json TEXT NOT NULL,
    published_at TEXT NOT NULL,
    UNIQUE (workspace_id, ticket_id),
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    FOREIGN KEY (mission_id) REFERENCES missions(mission_id) ON DELETE CASCADE,
    FOREIGN KEY (ticket_id) REFERENCES dual_bu_adjudications(ticket_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_contracts_ws_published
    ON semantic_contracts (workspace_id, published_at DESC);

CREATE TABLE IF NOT EXISTS cross_bu_grants (
    grant_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    owner_bu TEXT NOT NULL,
    grantee_bu TEXT NOT NULL,
    target_resource TEXT NOT NULL,
    allowed_tier TEXT NOT NULL DEFAULT 'ELEVATION_GATED',
    aggregation_only INTEGER NOT NULL DEFAULT 1,
    k_anonymity_min INTEGER NOT NULL DEFAULT 10,
    expires_at TEXT NOT NULL,
    revoked INTEGER NOT NULL DEFAULT 0,
    granted_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_grants_ws_grantee
    ON cross_bu_grants (workspace_id, grantee_bu, target_resource);

CREATE TABLE IF NOT EXISTS policy_audit_receipts (
    receipt_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    bu_id TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    target_resource TEXT NOT NULL,
    requested_tier TEXT NOT NULL,
    decision TEXT NOT NULL,
    reason_code TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    dataset_sha256 TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_receipts_ws_created
    ON policy_audit_receipts (workspace_id, created_at DESC);

CREATE TRIGGER IF NOT EXISTS trg_policy_audit_receipts_no_update
BEFORE UPDATE ON policy_audit_receipts
BEGIN
    SELECT RAISE(ABORT, 'policy_audit_receipts are append-only and immutable');
END;

CREATE TRIGGER IF NOT EXISTS trg_policy_audit_receipts_no_delete
BEFORE DELETE ON policy_audit_receipts
BEGIN
    SELECT RAISE(ABORT, 'policy_audit_receipts are append-only and immutable');
END;

CREATE TABLE IF NOT EXISTS public_run_events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL UNIQUE,
    workspace_id TEXT NOT NULL,
    mission_id TEXT,
    bu_id TEXT,
    execution_mode TEXT,
    event_type TEXT NOT NULL,
    phase TEXT NOT NULL,
    title TEXT NOT NULL,
    detail TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_run_events_ws_seq
    ON public_run_events (workspace_id, seq ASC);

CREATE TABLE IF NOT EXISTS local_model_settings (
    singleton_id INTEGER PRIMARY KEY CHECK (singleton_id = 1),
    provider TEXT NOT NULL DEFAULT 'deepseek-official',
    model TEXT NOT NULL DEFAULT 'deepseek-chat',
    base_url TEXT,
    default_execution_mode TEXT NOT NULL DEFAULT 'deterministic_local',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS uploaded_files (
    upload_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    bu_id TEXT NOT NULL,
    filename TEXT NOT NULL,
    table_name TEXT NOT NULL,
    kind TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    access_tier TEXT NOT NULL DEFAULT 'SHARED_CONTRACT',
    byte_size INTEGER NOT NULL,
    row_count INTEGER NOT NULL DEFAULT 0,
    column_count INTEGER NOT NULL DEFAULT 0,
    columns_json TEXT NOT NULL DEFAULT '[]',
    snippet TEXT NOT NULL DEFAULT '',
    sha256 TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE (workspace_id, table_name),
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_uploaded_files_ws
    ON uploaded_files (workspace_id, created_at DESC);

CREATE TABLE IF NOT EXISTS db_connections (
    connection_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    bu_id TEXT NOT NULL,
    name TEXT NOT NULL,
    adapter_kind TEXT NOT NULL,
    host TEXT NOT NULL,
    port INTEGER,
    database_name TEXT NOT NULL,
    username TEXT NOT NULL,
    readonly_mode INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL,
    status_zh TEXT NOT NULL,
    health_message_zh TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_db_connections_ws
    ON db_connections (workspace_id, created_at DESC);

CREATE TABLE IF NOT EXISTS kb_schema_drafts (
    draft_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL UNIQUE,
    version INTEGER NOT NULL DEFAULT 1,
    schema_sha256 TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    entity_name_zh TEXT NOT NULL,
    fields_json TEXT NOT NULL,
    compiled_json_schema_json TEXT NOT NULL,
    pushed_sha256 TEXT,
    pushed_note TEXT NOT NULL DEFAULT '',
    pushed_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS kb_confirmations (
    confirmation_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    draft_id TEXT NOT NULL,
    actor_bu TEXT NOT NULL,
    actor_mode TEXT NOT NULL DEFAULT 'local-simulated-bu-actor',
    decision TEXT NOT NULL,
    signed_version INTEGER NOT NULL,
    signed_schema_sha256 TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    receipt_hmac_sha256 TEXT NOT NULL,
    confirmed_at TEXT NOT NULL,
    UNIQUE (workspace_id, draft_id, actor_bu, signed_version, signed_schema_sha256),
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    FOREIGN KEY (draft_id) REFERENCES kb_schema_drafts(draft_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_kb_confirmations_ws_draft
    ON kb_confirmations (workspace_id, draft_id, confirmed_at DESC);

CREATE TRIGGER IF NOT EXISTS trg_kb_confirmations_no_update
BEFORE UPDATE ON kb_confirmations
BEGIN
    SELECT RAISE(ABORT, 'kb_confirmations are immutable');
END;

CREATE TRIGGER IF NOT EXISTS trg_kb_confirmations_no_delete
BEFORE DELETE ON kb_confirmations
BEGIN
    SELECT RAISE(ABORT, 'kb_confirmations are immutable');
END;

CREATE TABLE IF NOT EXISTS knowledge_base_entries (
    entry_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    draft_id TEXT NOT NULL,
    version TEXT NOT NULL,
    title_zh TEXT NOT NULL,
    summary_zh TEXT NOT NULL DEFAULT '',
    source_tables_json TEXT NOT NULL DEFAULT '[]',
    fields_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'active',
    schema_version INTEGER NOT NULL,
    schema_sha256 TEXT NOT NULL,
    contract_sha256 TEXT,
    compiled_json_schema_json TEXT NOT NULL,
    fields_count INTEGER NOT NULL,
    business_confirmers_json TEXT NOT NULL,
    approved_by TEXT NOT NULL,
    approver_role TEXT NOT NULL,
    approval_note TEXT NOT NULL DEFAULT '',
    audit_receipt_id TEXT NOT NULL,
    merged_at TEXT NOT NULL,
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    FOREIGN KEY (draft_id) REFERENCES kb_schema_drafts(draft_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS kb_workspace_canvas (
    workspace_id TEXT PRIMARY KEY,
    tables_json TEXT NOT NULL DEFAULT '[]',
    updated_source TEXT NOT NULL DEFAULT 'system_seed',
    updated_at TEXT NOT NULL,
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_kb_entries_ws_merged
    ON knowledge_base_entries (workspace_id, merged_at DESC);

CREATE TRIGGER IF NOT EXISTS trg_kb_entries_no_delete
BEFORE DELETE ON knowledge_base_entries
BEGIN
    SELECT RAISE(ABORT, 'knowledge_base_entries are immutable');
END;

CREATE TABLE IF NOT EXISTS kb_assets (
    asset_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    library_scope TEXT NOT NULL DEFAULT 'shared',
    asset_kind TEXT NOT NULL,
    lifecycle TEXT NOT NULL DEFAULT 'active_kb',
    title_zh TEXT NOT NULL,
    summary_zh TEXT NOT NULL DEFAULT '',
    content_md TEXT NOT NULL DEFAULT '',
    mime_type TEXT NOT NULL DEFAULT 'text/markdown',
    media_svg TEXT NOT NULL DEFAULT '',
    access_tier TEXT NOT NULL DEFAULT 'SHARED_CONTRACT',
    owner_bu TEXT NOT NULL DEFAULT 'federation_mediator',
    bound_tables_json TEXT NOT NULL DEFAULT '[]',
    bound_fields_json TEXT NOT NULL DEFAULT '[]',
    keywords_json TEXT NOT NULL DEFAULT '[]',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    version TEXT NOT NULL DEFAULT 'v1.0.0',
    source_ref TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_kb_assets_ws_scope
    ON kb_assets (workspace_id, library_scope, asset_kind, lifecycle);

CREATE VIRTUAL TABLE IF NOT EXISTS kb_assets_fts USING fts5(
    doc_id UNINDEXED,
    workspace_id UNINDEXED,
    doc_type UNINDEXED,
    title_tokens,
    keywords_tokens,
    body_tokens,
    tokenize = 'unicode61 remove_diacritics 2'
);

CREATE TABLE IF NOT EXISTS org_departments (
    workspace_id TEXT NOT NULL,
    dept_id TEXT NOT NULL,
    slug TEXT NOT NULL,
    name_zh TEXT NOT NULL,
    owner_name TEXT NOT NULL,
    dsh_bu_scope TEXT NOT NULL,
    accent_color TEXT NOT NULL DEFAULT '#14B8A6',
    description_zh TEXT NOT NULL DEFAULT '',
    is_builtin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    PRIMARY KEY (workspace_id, dept_id),
    UNIQUE (workspace_id, slug),
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS org_personas (
    workspace_id TEXT NOT NULL,
    persona_id TEXT NOT NULL,
    display_name TEXT NOT NULL,
    title_zh TEXT NOT NULL,
    dept_id TEXT NOT NULL,
    actor_bu TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    scope_summary_zh TEXT NOT NULL DEFAULT '',
    is_default INTEGER NOT NULL DEFAULT 0,
    is_builtin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    PRIMARY KEY (workspace_id, persona_id),
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    FOREIGN KEY (workspace_id, dept_id) REFERENCES org_departments(workspace_id, dept_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS org_access_grants (
    workspace_id TEXT NOT NULL,
    grant_id TEXT PRIMARY KEY,
    target_table TEXT NOT NULL,
    grantee_bu TEXT NOT NULL,
    granted_by TEXT NOT NULL,
    reason_zh TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL,
    revoked_at TEXT,
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_org_access_grants_ws_target
    ON org_access_grants (workspace_id, target_table, grantee_bu, status);

CREATE TABLE IF NOT EXISTS kb_saved_views (
    workspace_id TEXT NOT NULL,
    entry_id TEXT NOT NULL,
    view_id TEXT NOT NULL,
    name_zh TEXT NOT NULL,
    view_type TEXT NOT NULL,
    group_by TEXT,
    filter_tier TEXT,
    visible_columns_json TEXT NOT NULL DEFAULT '[]',
    is_builtin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    PRIMARY KEY (workspace_id, entry_id, view_id),
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_kb_saved_views_ws_entry
    ON kb_saved_views (workspace_id, entry_id, created_at ASC);
"""


def _cleanup_store_resources(
    hook_cb: Callable[[Path], None],
    ro_conns: list[sqlite3.Connection],
    ro_duckdb_pool: dict[str, tuple[tuple[int, int, str], duckdb.DuckDBPyConnection]],
    mem_duckdb_holder: list[duckdb.DuckDBPyConnection | None],
) -> None:
    """Weakref finalizer closing any lingering RO SQLite/DuckDB connections on GC."""
    try:
        unregister_pre_compile_hook(hook_cb)
    except Exception:
        pass
    for _, dcon in list(ro_duckdb_pool.values()):
        try:
            dcon.close()
        except Exception:
            pass
    ro_duckdb_pool.clear()
    try:
        if mem_duckdb_holder and mem_duckdb_holder[0] is not None:
            mem_duckdb_holder[0].close()
            mem_duckdb_holder[0] = None
    except Exception:
        pass
    for scon in list(ro_conns):
        try:
            scon.close()
        except Exception:
            pass
    ro_conns.clear()


def _validate_id(value: str, label: str = "id") -> str:
    if not isinstance(value, str) or not _SAFE_ID_RE.fullmatch(value):
        raise StoreValidationError(f"invalid_{label}", f"Invalid {label}: {value!r}")
    return value


def _parse_iso_utc(raw: str) -> datetime:
    normalized = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


class GovernanceStore:
    """Thread-safe SQLite governance state store for Cantir v2."""

    def __init__(
        self,
        data_dir: Path | str,
        *,
        receipt_hmac_key: bytes | None = None,
    ) -> None:
        self.data_dir = Path(data_dir).expanduser().resolve()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        (self.data_dir / "datasets").mkdir(parents=True, exist_ok=True)
        (self.data_dir / "analytics").mkdir(parents=True, exist_ok=True)
        (self.data_dir / "uploads").mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "cantir_v2.db"
        self._lock = threading.RLock()
        self._receipt_hmac_key = receipt_hmac_key or secrets.token_bytes(32)
        self._ro_local = threading.local()
        self._ro_conns_lock = threading.Lock()
        self._ro_conns: list[sqlite3.Connection] = []
        self._bootstrapped_ws: dict[str, bool] = {}
        self._duckdb_lock = threading.RLock()
        self._ro_duckdb_pool: dict[str, tuple[tuple[int, int, str], duckdb.DuckDBPyConnection]] = {}
        self._mem_duckdb_holder: list[duckdb.DuckDBPyConnection | None] = [None]
        self._silver_preview_count_cache: dict[tuple[str, str, str], int] = {}
        self._silver_view_cache: dict[tuple[str, str, str], list[tuple[Any, ...]]] = {}
        self._raw_view_cache: dict[tuple[str, str], list[tuple[Any, ...]]] = {}
        self._init_schema()
        store_ref = weakref.ref(self)

        def _pre_compile_hook(resolved_db: Path) -> None:
            inst = store_ref()
            if inst is not None:
                inst._on_pre_compile_duckdb(resolved_db)

        self._pre_compile_hook_cb = _pre_compile_hook
        register_pre_compile_hook(self._pre_compile_hook_cb)
        self._finalizer = weakref.finalize(
            self,
            _cleanup_store_resources,
            self._pre_compile_hook_cb,
            self._ro_conns,
            self._ro_duckdb_pool,
            self._mem_duckdb_holder,
        )

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.db_path), timeout=10.0, isolation_level=None)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode = WAL")
        con.execute("PRAGMA synchronous = NORMAL")
        con.execute("PRAGMA foreign_keys = ON")
        con.execute("PRAGMA busy_timeout = 5000")
        return con

    def _ro_connect(self) -> sqlite3.Connection:
        """Return a persistent thread-local read-only SQLite connection (`PRAGMA query_only=ON`)."""
        con: sqlite3.Connection | None = getattr(self._ro_local, "con", None)
        if con is not None:
            return con
        con = sqlite3.connect(str(self.db_path), timeout=10.0, isolation_level=None)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA query_only = ON")
        con.execute("PRAGMA busy_timeout = 5000")
        self._ro_local.con = con
        with self._ro_conns_lock:
            self._ro_conns.append(con)
        return con

    def _bump_workspace_revision_in_tx(
        self,
        con: sqlite3.Connection,
        ws_id: str,
        now: str | None = None,
    ) -> None:
        ts = now or utc_now_rfc3339()
        con.execute(
            "UPDATE workspaces SET revision = COALESCE(revision, 1) + 1, updated_at = ? WHERE workspace_id = ?",
            (ts, ws_id),
        )

    def get_workspace_revision(self, workspace_id: str) -> int:
        """Return monotonic workspace mutation counter for ETag / 304 caching (pure RO SELECT)."""
        ws_id = _validate_id(workspace_id, "workspace_id")
        con = self._ro_connect()
        row = con.execute(
            "SELECT revision FROM workspaces WHERE workspace_id = ?",
            (ws_id,),
        ).fetchone()
        if row is None:
            raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
        return int(row["revision"] or 1)

    def _on_pre_compile_duckdb(self, resolved_db: Path) -> None:
        """Close any pooled RO DuckDB connection targeting `resolved_db` before RW compile opens it."""
        with self._duckdb_lock:
            to_evict = [
                ws_id
                for ws_id in list(self._ro_duckdb_pool.keys())
                if self.workspace_analytics_db(ws_id) == resolved_db
            ]
            for ws_id in to_evict:
                _, dcon = self._ro_duckdb_pool.pop(ws_id)
                try:
                    dcon.close()
                except Exception:
                    pass
                for key in [k for k in self._silver_preview_count_cache if k[0] == ws_id]:
                    self._silver_preview_count_cache.pop(key, None)
                for key in [k for k in self._silver_view_cache if k[0] == ws_id]:
                    self._silver_view_cache.pop(key, None)

    def invalidate_ro_duckdb_conn(self, workspace_id: str) -> None:
        """Explicitly close & evict any cached RO DuckDB connection for `workspace_id`."""
        ws_id = _validate_id(workspace_id, "workspace_id")
        with self._duckdb_lock:
            entry = self._ro_duckdb_pool.pop(ws_id, None)
            if entry is not None:
                try:
                    entry[1].close()
                except Exception:
                    pass
            for key in [k for k in self._silver_preview_count_cache if k[0] == ws_id]:
                self._silver_preview_count_cache.pop(key, None)
            for key in [k for k in self._silver_view_cache if k[0] == ws_id]:
                self._silver_view_cache.pop(key, None)

    def _get_memory_duckdb_cursor(self) -> duckdb.DuckDBPyConnection:
        """Return a fresh cursor on a reusable `:memory:` DuckDB instance (avoids 11ms per-call init)."""
        with self._duckdb_lock:
            if self._mem_duckdb_holder[0] is None:
                mcon = duckdb.connect(":memory:")
                mcon.execute("SET threads = 1")
                self._mem_duckdb_holder[0] = mcon
            return self._mem_duckdb_holder[0].cursor()

    def get_analytics_db_path(self, workspace_id: str) -> Path:
        """Return workspace-scoped analytics DuckDB path (`analytics/<ws_id>.duckdb`)."""
        return self.workspace_analytics_db(workspace_id)

    def get_silver_compile_revision(self, workspace_id: str) -> str:
        """Return deterministic compile revision token for `silver_ecom` + `silver_fin`."""
        ws_id = _validate_id(workspace_id, "workspace_id")
        con = self._ro_connect()
        rows = con.execute(
            """
            SELECT bu_id, silver_compiled, silver_plan_sha256, silver_compiled_at
            FROM business_units
            WHERE workspace_id = ? AND bu_id IN ('ecom_bu', 'fin_bu')
            ORDER BY bu_id ASC
            """,
            (ws_id,),
        ).fetchall()
        if not rows:
            return "uncompiled"
        parts = [
            f"{r['bu_id']}:{int(bool(r['silver_compiled']))}:{r['silver_plan_sha256'] or ''}:{r['silver_compiled_at'] or ''}"
            for r in rows
        ]
        return "|".join(parts)

    def get_ro_duckdb_conn(
        self,
        workspace_id: str,
        *,
        expected_revision: str | None = None,
    ) -> duckdb.DuckDBPyConnection:
        """Return a thread-safe cursor on a pooled read-only DuckDB connection to `analytics/<ws>.duckdb`.

        Fails closed if the DuckDB file is missing or `expected_revision` mismatches current compile state.
        Callers should close the returned cursor in a `finally:` block; closing a cursor leaves the
        underlying pooled read-only DuckDB database handle warm and open until invalidated or closed.
        """
        ws_id = _validate_id(workspace_id, "workspace_id")
        db_path = self.workspace_analytics_db(ws_id)
        if not db_path.is_file():
            raise StoreConflictError(
                "silver_views_not_compiled",
                "清洗标准视图尚未编译，请先执行物理清洗并编译只读视图。",
            )
        silver_rev = self.get_silver_compile_revision(ws_id)
        if expected_revision is not None and expected_revision != silver_rev:
            raise StoreConflictError(
                "silver_revision_mismatch",
                f"清洗视图版本已变更或未知（expected={expected_revision!r}, actual={silver_rev!r}）。",
            )
        with self._duckdb_lock:
            st = db_path.stat()
            fingerprint = (int(st.st_mtime_ns), int(st.st_size), silver_rev)
            cached = self._ro_duckdb_pool.get(ws_id)
            if cached is not None and cached[0] == fingerprint:
                return cached[1].cursor()
            if cached is not None:
                try:
                    cached[1].close()
                except Exception:
                    pass
                self._ro_duckdb_pool.pop(ws_id, None)
                for key in [k for k in self._silver_preview_count_cache if k[0] == ws_id]:
                    self._silver_preview_count_cache.pop(key, None)
            base_con = duckdb.connect(str(db_path), read_only=True)
            base_con.execute("SET threads = 1")
            self._ro_duckdb_pool[ws_id] = (fingerprint, base_con)
            return base_con.cursor()

    def _ensure_workspace_bootstrapped(self, ws_id: str, *, seeded: bool) -> None:
        """Guarantee baseline rows exist for `ws_id` with ZERO SQLite write locks on steady-state reads."""
        if self._bootstrapped_ws.get(ws_id) == seeded:
            return
        con = self._ro_connect()
        dept_cnt = int(
            con.execute(
                "SELECT COUNT(*) FROM org_departments WHERE workspace_id = ? AND is_builtin = 1",
                (ws_id,),
            ).fetchone()[0]
        )
        persona_cnt = int(
            con.execute(
                "SELECT COUNT(*) FROM org_personas WHERE workspace_id = ? AND is_builtin = 1",
                (ws_id,),
            ).fetchone()[0]
        )
        draft_exists = (
            con.execute(
                "SELECT 1 FROM kb_schema_drafts WHERE workspace_id = ? LIMIT 1",
                (ws_id,),
            ).fetchone()
            is not None
        )
        asset_cnt = int(
            con.execute(
                "SELECT COUNT(*) FROM kb_assets WHERE workspace_id = ? AND lifecycle = 'active_kb'",
                (ws_id,),
            ).fetchone()[0]
        )
        needs_write = (dept_cnt < 3) or (persona_cnt < 4) or (not draft_exists) or (asset_cnt < 6)
        if not needs_write and seeded:
            canvas_exists = (
                con.execute(
                    "SELECT 1 FROM kb_workspace_canvas WHERE workspace_id = ? LIMIT 1",
                    (ws_id,),
                ).fetchone()
                is not None
            )
            entry_cnt = int(
                con.execute(
                    "SELECT COUNT(*) FROM knowledge_base_entries WHERE workspace_id = ?",
                    (ws_id,),
                ).fetchone()[0]
            )
            active_entry_cnt = int(
                con.execute(
                    "SELECT COUNT(*) FROM knowledge_base_entries WHERE workspace_id = ? AND status = 'active'",
                    (ws_id,),
                ).fetchone()[0]
            )
            fts_cnt = int(
                con.execute(
                    "SELECT COUNT(*) FROM kb_assets_fts WHERE workspace_id = ?",
                    (ws_id,),
                ).fetchone()[0]
            )
            if (not canvas_exists) or (entry_cnt < 2) or (fts_cnt != asset_cnt + active_entry_cnt):
                needs_write = True
        elif not needs_write:
            active_entry_cnt = int(
                con.execute(
                    "SELECT COUNT(*) FROM knowledge_base_entries WHERE workspace_id = ? AND status = 'active'",
                    (ws_id,),
                ).fetchone()[0]
            )
            fts_cnt = int(
                con.execute(
                    "SELECT COUNT(*) FROM kb_assets_fts WHERE workspace_id = ?",
                    (ws_id,),
                ).fetchone()[0]
            )
            if fts_cnt != asset_cnt + active_entry_cnt:
                needs_write = True

        if needs_write:
            with self._tx(immediate=True) as wcon:
                self._ensure_org_baseline_in_tx(wcon, ws_id)
                self._ensure_draft_row_in_tx(wcon, ws_id)
                self._ensure_baseline_kb_assets_in_tx(wcon, ws_id)
                if seeded:
                    self._ensure_seeded_canvas_in_tx(wcon, ws_id)
                    self._ensure_baseline_kb_entries_in_tx(wcon, ws_id)
                else:
                    self._ensure_single_active_kb_versions_in_tx(wcon, ws_id)
                self._ensure_fts_index_synced_in_tx(wcon, ws_id)
        self._bootstrapped_ws[ws_id] = seeded

    @contextmanager
    def _tx(self, *, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        with self._lock:
            con = self._connect()
            try:
                con.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
                yield con
                con.execute("COMMIT")
            except Exception:
                try:
                    con.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            finally:
                con.close()

    def _init_schema(self) -> None:
        with self._lock:
            con = self._connect()
            try:
                con.executescript(_SCHEMA_SQL)
                # Backward-compatible SQLite column migrations for pre-existing DB files
                ws_cols = {
                    str(r["name"])
                    for r in con.execute("PRAGMA table_info(workspaces)").fetchall()
                }
                if "revision" not in ws_cols:
                    con.execute(
                        "ALTER TABLE workspaces ADD COLUMN revision INTEGER NOT NULL DEFAULT 1"
                    )
                kb_cols = {
                    str(r["name"])
                    for r in con.execute("PRAGMA table_info(knowledge_base_entries)").fetchall()
                }
                if "summary_zh" not in kb_cols:
                    con.execute(
                        "ALTER TABLE knowledge_base_entries ADD COLUMN summary_zh TEXT NOT NULL DEFAULT ''"
                    )
                if "source_tables_json" not in kb_cols:
                    con.execute(
                        "ALTER TABLE knowledge_base_entries ADD COLUMN source_tables_json TEXT NOT NULL DEFAULT '[]'"
                    )
                if "fields_json" not in kb_cols:
                    con.execute(
                        "ALTER TABLE knowledge_base_entries ADD COLUMN fields_json TEXT NOT NULL DEFAULT '[]'"
                    )
                if "status" not in kb_cols:
                    con.execute(
                        "ALTER TABLE knowledge_base_entries ADD COLUMN status TEXT NOT NULL DEFAULT 'active'"
                    )
                # Ensure column-scoped immutability trigger (permits ONLY monotonic active -> archived/superseded archival)
                con.execute("DROP TRIGGER IF EXISTS trg_kb_entries_no_update")
                con.execute(
                    """
                    CREATE TRIGGER trg_kb_entries_no_update
                    BEFORE UPDATE ON knowledge_base_entries
                    WHEN NOT (
                        OLD.status = 'active'
                        AND NEW.status IN ('archived', 'superseded')
                        AND OLD.entry_id IS NEW.entry_id
                        AND OLD.workspace_id IS NEW.workspace_id
                        AND OLD.draft_id IS NEW.draft_id
                        AND OLD.version IS NEW.version
                        AND OLD.title_zh IS NEW.title_zh
                        AND OLD.summary_zh IS NEW.summary_zh
                        AND OLD.source_tables_json IS NEW.source_tables_json
                        AND OLD.fields_json IS NEW.fields_json
                        AND OLD.schema_version IS NEW.schema_version
                        AND OLD.schema_sha256 IS NEW.schema_sha256
                        AND OLD.contract_sha256 IS NEW.contract_sha256
                        AND OLD.compiled_json_schema_json IS NEW.compiled_json_schema_json
                        AND OLD.fields_count IS NEW.fields_count
                        AND OLD.business_confirmers_json IS NEW.business_confirmers_json
                        AND OLD.approved_by IS NEW.approved_by
                        AND OLD.approver_role IS NEW.approver_role
                        AND OLD.approval_note IS NEW.approval_note
                        AND OLD.audit_receipt_id IS NEW.audit_receipt_id
                        AND OLD.merged_at IS NEW.merged_at
                    )
                    BEGIN
                        SELECT RAISE(ABORT, 'knowledge_base_entries are immutable');
                    END;
                    """
                )
                now = utc_now_rfc3339()
                con.execute(
                    """
                    INSERT OR IGNORE INTO local_model_settings
                        (singleton_id, provider, model, base_url, default_execution_mode, updated_at)
                    VALUES (1, 'deepseek-official', 'deepseek-chat', NULL, 'deterministic_local', ?)
                    """,
                    (now,),
                )
            finally:
                con.close()

    def close(self) -> None:
        """Close pooled read-only SQLite and DuckDB connections cleanly."""
        hook = getattr(self, "_pre_compile_hook_cb", None)
        if hook is not None:
            unregister_pre_compile_hook(hook)
        with self._duckdb_lock:
            for _, dcon in self._ro_duckdb_pool.values():
                try:
                    dcon.close()
                except Exception:
                    pass
            self._ro_duckdb_pool.clear()
            self._silver_preview_count_cache.clear()
            self._silver_view_cache.clear()
            self._raw_view_cache.clear()
            if self._mem_duckdb_holder[0] is not None:
                try:
                    self._mem_duckdb_holder[0].close()
                except Exception:
                    pass
                self._mem_duckdb_holder[0] = None
        with self._ro_conns_lock:
            for scon in self._ro_conns:
                try:
                    scon.close()
                except Exception:
                    pass
            self._ro_conns.clear()
        self._ro_local = threading.local()
        fin = getattr(self, "_finalizer", None)
        if fin is not None and fin.alive:
            fin.detach()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass

    # -----------------------------------------------------------------------
    # Path Helpers (strictly bounded under data_dir)
    # -----------------------------------------------------------------------

    def workspace_dataset_dir(self, workspace_id: str) -> Path:
        ws = _validate_id(workspace_id, "workspace_id")
        target = (self.data_dir / "datasets" / ws / "finance-ecom-v2").resolve()
        if (self.data_dir / "datasets").resolve() not in target.parents:
            raise StoreValidationError("path_traversal", "Workspace dataset path escapes data_dir.")
        return target

    def workspace_analytics_db(self, workspace_id: str) -> Path:
        ws = _validate_id(workspace_id, "workspace_id")
        target = (self.data_dir / "analytics" / f"{ws}.duckdb").resolve()
        if (self.data_dir / "analytics").resolve() != target.parent:
            raise StoreValidationError("path_traversal", "Analytics DB path escapes data_dir.")
        return target

    def workspace_uploads_dir(self, workspace_id: str) -> Path:
        ws = _validate_id(workspace_id, "workspace_id")
        root = (self.data_dir / "uploads").resolve()
        target = (root / ws).resolve()
        if root != target.parent:
            raise StoreValidationError("path_traversal", "Workspace uploads path escapes data_dir.")
        target.mkdir(parents=True, exist_ok=True)
        return target

    # -----------------------------------------------------------------------
    # Local Non-Secret Model Settings
    # -----------------------------------------------------------------------

    def get_model_settings_raw(self) -> dict[str, Any]:
        con = self._ro_connect()
        row = con.execute(
            """
            SELECT provider, model, base_url, default_execution_mode, updated_at
            FROM local_model_settings
            WHERE singleton_id = 1
            """
        ).fetchone()
        if row is None:
            return {
                "provider": "deepseek-official",
                "model": "deepseek-chat",
                "base_url": None,
                "default_execution_mode": "deterministic_local",
            }
        return dict(row)

    def update_model_settings_raw(
        self,
        *,
        provider: ProviderKind | None = None,
        model: str | None = None,
        base_url: str | None = None,
        update_base_url: bool = False,
        default_execution_mode: ExecutionMode | None = None,
    ) -> dict[str, Any]:
        with self._tx(immediate=True) as con:
            cur = con.execute(
                "SELECT provider, model, base_url, default_execution_mode FROM local_model_settings WHERE singleton_id = 1"
            ).fetchone()
            cur_dict = dict(cur) if cur else {
                "provider": "deepseek-official",
                "model": "deepseek-chat",
                "base_url": None,
                "default_execution_mode": "deterministic_local",
            }
            new_provider = provider if provider is not None else cur_dict["provider"]
            new_model = model if model is not None else cur_dict["model"]
            new_base_url = base_url if update_base_url else cur_dict["base_url"]
            new_mode = (
                default_execution_mode
                if default_execution_mode is not None
                else cur_dict["default_execution_mode"]
            )
            now = utc_now_rfc3339()
            con.execute(
                """
                UPDATE local_model_settings
                SET provider = ?, model = ?, base_url = ?, default_execution_mode = ?, updated_at = ?
                WHERE singleton_id = 1
                """,
                (new_provider, new_model, new_base_url, new_mode, now),
            )
        return self.get_model_settings_raw()

    # -----------------------------------------------------------------------
    # Workspaces & Business Units
    # -----------------------------------------------------------------------

    def _hydrate_workspace(self, con: sqlite3.Connection, row: sqlite3.Row) -> Workspace:
        bu_rows = con.execute(
            """
            SELECT bu_id, display_name, display_name_zh, mcp_scope, actor_mode,
                   silver_compiled, silver_plan_id, silver_plan_sha256, silver_compiled_at
            FROM business_units
            WHERE workspace_id = ?
            ORDER BY CASE bu_id WHEN 'fin_bu' THEN 1 WHEN 'ecom_bu' THEN 2 ELSE 3 END
            """,
            (row["workspace_id"],),
        ).fetchall()
        bus = [
            BusinessUnitRecord(
                bu_id=r["bu_id"],
                display_name=r["display_name"],
                display_name_zh=r["display_name_zh"],
                mcp_scope=r["mcp_scope"],
                actor_mode=r["actor_mode"],
                silver_compiled=bool(r["silver_compiled"]),
                silver_plan_id=r["silver_plan_id"],
                silver_plan_sha256=r["silver_plan_sha256"],
                silver_compiled_at=r["silver_compiled_at"],
            )
            for r in bu_rows
        ]
        return Workspace(
            workspace_id=row["workspace_id"],
            name=row["name"],
            description=row["description"],
            enterprise_name=row["enterprise_name"],
            actor_mode=row["actor_mode"],
            seeded=bool(row["seeded"]),
            dataset_dir=row["dataset_dir"],
            manifest_sha256=row["manifest_sha256"],
            total_rows=int(row["total_rows"]),
            table_count=int(row["table_count"]),
            business_units=bus,
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def create_workspace(
        self,
        *,
        name: str,
        description: str = "",
        enterprise_name: str = "Qinglan Outdoor (青岚轻户外)",
        workspace_id: str | None = None,
    ) -> Workspace:
        ws_id = _validate_id(workspace_id, "workspace_id") if workspace_id else f"ws_{uuid4().hex[:12]}"
        now = utc_now_rfc3339()
        with self._tx(immediate=True) as con:
            con.execute(
                """
                INSERT INTO workspaces
                    (workspace_id, name, description, enterprise_name, actor_mode,
                     seeded, dataset_dir, manifest_sha256, total_rows, table_count,
                     created_at, updated_at)
                VALUES (?, ?, ?, ?, 'local-simulated-bu-actor', 0, NULL, NULL, 0, 0, ?, ?)
                """,
                (ws_id, name.strip(), description.strip(), enterprise_name.strip(), now, now),
            )
            for bu_id, meta in BU_METADATA.items():
                con.execute(
                    """
                    INSERT INTO business_units
                        (workspace_id, bu_id, display_name, display_name_zh, mcp_scope, actor_mode)
                    VALUES (?, ?, ?, ?, ?, 'local-simulated-bu-actor')
                    """,
                    (
                        ws_id,
                        bu_id,
                        meta["display_name"],
                        meta["display_name_zh"],
                        meta["mcp_scope"],
                    ),
                )
            self._ensure_org_baseline_in_tx(con, ws_id)
            self._ensure_draft_row_in_tx(con, ws_id)
            self._ensure_baseline_kb_assets_in_tx(con, ws_id)
            self._ensure_fts_index_synced_in_tx(con, ws_id)
            row = con.execute("SELECT * FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
            assert row is not None
            ws = self._hydrate_workspace(con, row)
        self._bootstrapped_ws[ws_id] = False
        return ws

    def list_workspaces(self) -> list[Workspace]:
        con = self._ro_connect()
        rows = con.execute(
            "SELECT * FROM workspaces ORDER BY created_at DESC, workspace_id ASC"
        ).fetchall()
        return [self._hydrate_workspace(con, r) for r in rows]

    def get_workspace(self, workspace_id: str) -> Workspace:
        ws_id = _validate_id(workspace_id, "workspace_id")
        con = self._ro_connect()
        row = con.execute("SELECT * FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
        if row is None:
            raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
        return self._hydrate_workspace(con, row)

    def register_seed_manifest(
        self,
        workspace_id: str,
        dataset_dir: Path,
        manifest: SeedManifest,
    ) -> Workspace:
        ws_id = _validate_id(workspace_id, "workspace_id")
        now = utc_now_rfc3339()
        with self._tx(immediate=True) as con:
            exists = con.execute(
                "SELECT workspace_id FROM workspaces WHERE workspace_id = ?", (ws_id,)
            ).fetchone()
            if exists is None:
                raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")

            con.execute(
                """
                UPDATE workspaces
                SET seeded = 1,
                    dataset_dir = ?,
                    manifest_sha256 = ?,
                    total_rows = ?,
                    table_count = ?,
                    revision = COALESCE(revision, 1) + 1,
                    updated_at = ?
                WHERE workspace_id = ?
                """,
                (
                    str(dataset_dir.resolve()),
                    manifest.manifest_sha256,
                    manifest.total_rows,
                    manifest.table_count,
                    now,
                    ws_id,
                ),
            )
            con.execute(
                "DELETE FROM source_tables WHERE workspace_id = ? AND source_id NOT LIKE 'upl_%'",
                (ws_id,),
            )
            for tbl in manifest.tables:
                src_id = f"src_{canonical_sha256({'ws': ws_id, 't': tbl.table_name})[:12]}"
                con.execute(
                    """
                    INSERT INTO source_tables
                        (source_id, workspace_id, bu_id, table_name, relative_path, format,
                         access_tier, post_silver_tier, row_count, byte_size, sha256,
                         pii_columns_json, description, registered_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        src_id,
                        ws_id,
                        tbl.bu_id,
                        tbl.table_name,
                        tbl.relative_path,
                        tbl.format,
                        tbl.access_tier,
                        tbl.post_silver_tier,
                        tbl.row_count,
                        tbl.byte_size,
                        tbl.sha256,
                        json.dumps(tbl.pii_columns),
                        tbl.description,
                        now,
                    ),
                )
            self._ensure_seeded_canvas_in_tx(con, ws_id)
            self._ensure_baseline_kb_entries_in_tx(con, ws_id)
            self._ensure_org_baseline_in_tx(con, ws_id)
            self._ensure_baseline_kb_assets_in_tx(con, ws_id)
            self._ensure_fts_index_synced_in_tx(con, ws_id)
            row = con.execute("SELECT * FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
            assert row is not None
            ws = self._hydrate_workspace(con, row)
        self._bootstrapped_ws[ws_id] = True
        return ws

    # -----------------------------------------------------------------------
    # Source Tables & BU Access Annotation
    # -----------------------------------------------------------------------

    def list_source_tables_raw(self, workspace_id: str) -> list[dict[str, Any]]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        con = self._ro_connect()
        ws = con.execute("SELECT workspace_id FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
        if ws is None:
            raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
        rows = con.execute(
            """
            SELECT s.*, b.silver_compiled
            FROM source_tables s
            LEFT JOIN business_units b
              ON b.workspace_id = s.workspace_id AND b.bu_id = s.bu_id
            WHERE s.workspace_id = ?
            ORDER BY s.bu_id ASC, s.table_name ASC
            """,
            (ws_id,),
        ).fetchall()
        result: list[dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            item["pii_columns"] = json.loads(item.pop("pii_columns_json", "[]"))
            item["silver_compiled"] = bool(item.get("silver_compiled", 0))
            result.append(item)
        return result

    def get_source_table(self, workspace_id: str, table_name: str) -> dict[str, Any] | None:
        ws_id = _validate_id(workspace_id, "workspace_id")
        con = self._ro_connect()
        row = con.execute(
            """
            SELECT s.*, b.silver_compiled
            FROM source_tables s
            LEFT JOIN business_units b
              ON b.workspace_id = s.workspace_id AND b.bu_id = s.bu_id
            WHERE s.workspace_id = ? AND s.table_name = ?
            """,
            (ws_id, table_name),
        ).fetchone()
        if row is not None:
            item = dict(row)
            item["pii_columns"] = json.loads(item.pop("pii_columns_json", "[]"))
            item["silver_compiled"] = bool(item.get("silver_compiled", 0))
            if str(item.get("source_id", "")).startswith("upl_"):
                item["is_upload"] = True
            return item

        # Fallback: check workspace-scoped uploaded knowledge files so PolicyEngine
        # resolves their access_tier & owner_bu authoritatively without bypassing PEP.
        upl = con.execute(
            """
            SELECT * FROM uploaded_files
            WHERE workspace_id = ? AND (table_name = ? OR upload_id = ? OR filename = ?)
            LIMIT 1
            """,
            (ws_id, table_name, table_name, table_name),
        ).fetchone()
        if upl is None:
            return None
        return {
            "source_id": f"upl_{upl['upload_id']}",
            "workspace_id": upl["workspace_id"],
            "bu_id": upl["bu_id"] if upl["bu_id"] in ("fin_bu", "ecom_bu") else None,
            "table_name": upl["table_name"],
            "relative_path": upl["relative_path"],
            "format": upl["kind"],
            "access_tier": upl["access_tier"],
            "post_silver_tier": upl["access_tier"],
            "row_count": int(upl["row_count"]),
            "byte_size": int(upl["byte_size"]),
            "sha256": upl["sha256"],
            "pii_columns": [],
            "description": upl["description"],
            "silver_compiled": False,
            "is_upload": True,
        }

    def annotate_sources_for_bu(
        self,
        workspace_id: str,
        actor_bu: BuId,
        active_grant_resources: set[str] | None = None,
        *,
        actor_role: str = "bu_analyst",
        active_org_grant_resources: set[str] | None = None,
    ) -> list[DataSourceRecord]:
        raw_sources = self.list_source_tables_raw(workspace_id)
        grants = active_grant_resources or set()
        org_grants = active_org_grant_resources or set()
        is_super_admin = actor_role == "super_admin"
        allowed_ds_bus = set(get_args(DataSourceRecord.model_fields["bu_id"].annotation))
        allowed_ds_fmts = set(get_args(DataSourceRecord.model_fields["format"].annotation))
        records: list[DataSourceRecord] = []
        for src in raw_sources:
            raw_owner = str(src["bu_id"])
            record_bu = raw_owner if (not allowed_ds_bus or raw_owner in allowed_ds_bus) else "ecom_bu"
            raw_fmt = str(src["format"])
            record_fmt = raw_fmt if (not allowed_ds_fmts or raw_fmt in allowed_ds_fmts) else "csv"
            tier: AccessTier = src["access_tier"]
            post_tier: AccessTier = src["post_silver_tier"]
            silver_compiled = bool(src["silver_compiled"])
            table_name = str(src["table_name"])

            status: SourceAccessStatus
            reason: str
            elevated_preview = False
            if actor_bu == raw_owner:
                status = "ALLOWED_RAW"
                reason = f"Owner BU ({raw_owner}) has local read-only Zone 0 access."
            elif tier == "SHARED_CONTRACT":
                status = "ALLOWED_RAW"
                reason = "SHARED_CONTRACT reference dimension visible across BUs."
            elif tier == "PRIVATE_NEVER_CROSS":
                if actor_bu == "federation_mediator" and post_tier == "BOUNDARY_AGGREGATE" and silver_compiled:
                    status = "AGGREGATE_ONLY"
                    reason = "Zone 0 raw table DENIED; only PII-stripped Silver k-anonymous aggregates visible."
                elif post_tier == "BOUNDARY_AGGREGATE" and silver_compiled:
                    status = "AGGREGATE_ONLY"
                    reason = "Zone 0 raw table DENIED (PRIVATE_NEVER_CROSS); post-Silver aggregate summary only."
                else:
                    status = "DENIED"
                    reason = f"PRIVATE_NEVER_CROSS owned by {raw_owner}; hard-blocked for {actor_bu}."
            elif tier == "ELEVATION_GATED":
                if table_name in org_grants:
                    status = "AGGREGATE_ONLY"
                    elevated_preview = True
                    reason = (
                        f"Active org elevation grant authorizes masked cross-BU preview on {table_name} "
                        "(confidential cost columns masked)."
                    )
                elif table_name in grants:
                    status = "AGGREGATE_ONLY"
                    reason = f"Active CrossBuGrant authorizes bucketed ratios (k>=10) on {table_name}; raw rows remain blocked."
                else:
                    status = "GATED"
                    reason = f"ELEVATION_GATED owned by {raw_owner}; requires unexpired CrossBuGrant."
            elif tier == "BOUNDARY_AGGREGATE":
                status = "AGGREGATE_ONLY"
                reason = "BOUNDARY_AGGREGATE: k-anonymous (HAVING COUNT(*) >= 10) aggregates only across BU boundary."
            else:
                status = "DENIED"
                reason = "Fail-closed default policy."

            records.append(
                DataSourceRecord(
                    source_id=src["source_id"],
                    workspace_id=src["workspace_id"],
                    bu_id=record_bu,  # type: ignore[arg-type]
                    table_name=table_name,
                    relative_path=src["relative_path"],
                    format=record_fmt,  # type: ignore[arg-type]
                    access_tier=tier,
                    post_silver_tier=post_tier,
                    row_count=int(src["row_count"]),
                    byte_size=int(src["byte_size"]),
                    sha256=src["sha256"],
                    pii_columns=list(src["pii_columns"]),
                    description=src["description"],
                    access_status=status,
                    access_reason=reason,
                    silver_compiled=silver_compiled,
                    preview_allowed=(True if (is_super_admin or elevated_preview) else status == "ALLOWED_RAW"),
                )
            )
        return records

    # -----------------------------------------------------------------------
    # Zone 1 Cleansing Plans (Versioned + CAS Compilation)
    # -----------------------------------------------------------------------

    def _row_to_plan(self, row: sqlite3.Row) -> CleansingPlanRecord:
        spec = CleansingPlanSpec.model_validate_json(row["spec_json"])
        compiled = (
            CompiledSilverResult.model_validate_json(row["compiled_result_json"])
            if row["compiled_result_json"]
            else None
        )
        return CleansingPlanRecord(
            plan_id=row["plan_id"],
            workspace_id=row["workspace_id"],
            bu_id=row["bu_id"],
            plan_version=row["plan_version"],
            version=int(row["version"]),
            status=row["status"],
            plan_sha256=row["plan_sha256"],
            source_manifest_sha256=row["source_manifest_sha256"],
            spec=spec,
            approved_by=row["approved_by"],
            compiled_result=compiled,
            created_at=row["created_at"],
            compiled_at=row["compiled_at"],
        )

    def save_cleansing_plan(
        self,
        workspace_id: str,
        spec: CleansingPlanSpec,
    ) -> CleansingPlanRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        now = utc_now_rfc3339()
        with self._tx(immediate=True) as con:
            ws = con.execute("SELECT workspace_id FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
            if ws is None:
                raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")

            # If an identical plan_sha256 already exists for this (workspace, bu), return it cleanly.
            existing = con.execute(
                """
                SELECT * FROM cleansing_plans
                WHERE workspace_id = ? AND bu_id = ? AND plan_sha256 = ?
                ORDER BY version DESC LIMIT 1
                """,
                (ws_id, spec.bu_id, spec.sha256),
            ).fetchone()
            if existing is not None:
                return self._row_to_plan(existing)

            max_ver_row = con.execute(
                "SELECT COALESCE(MAX(version), 0) AS mv FROM cleansing_plans WHERE workspace_id = ? AND bu_id = ?",
                (ws_id, spec.bu_id),
            ).fetchone()
            next_ver = int(max_ver_row["mv"]) + 1 if max_ver_row else 1
            plan_id = f"plan_{spec.bu_id}_v{next_ver}_{spec.sha256[:10]}"
            con.execute(
                """
                INSERT INTO cleansing_plans
                    (plan_id, workspace_id, bu_id, plan_version, version, status,
                     plan_sha256, source_manifest_sha256, spec_json, approved_by,
                     compiled_result_json, created_at, compiled_at)
                VALUES (?, ?, ?, ?, ?, 'proposed', ?, ?, ?, NULL, NULL, ?, NULL)
                """,
                (
                    plan_id,
                    ws_id,
                    spec.bu_id,
                    spec.plan_version,
                    next_ver,
                    spec.sha256,
                    spec.source_manifest_sha256,
                    spec.model_dump_json(),
                    now,
                ),
            )
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            row = con.execute("SELECT * FROM cleansing_plans WHERE plan_id = ?", (plan_id,)).fetchone()
            assert row is not None
            return self._row_to_plan(row)

    def get_cleansing_plan(self, workspace_id: str, plan_id: str) -> CleansingPlanRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        con = self._ro_connect()
        row = con.execute(
            "SELECT * FROM cleansing_plans WHERE workspace_id = ? AND plan_id = ?",
            (ws_id, plan_id),
        ).fetchone()
        if row is None:
            raise StoreNotFoundError("cleansing_plan_not_found", f"Plan {plan_id!r} not found.")
        return self._row_to_plan(row)

    def list_cleansing_plans(
        self, workspace_id: str, bu_id: OperatingBuId | None = None
    ) -> list[CleansingPlanRecord]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        con = self._ro_connect()
        if bu_id:
            rows = con.execute(
                "SELECT * FROM cleansing_plans WHERE workspace_id = ? AND bu_id = ? ORDER BY version DESC",
                (ws_id, bu_id),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT * FROM cleansing_plans WHERE workspace_id = ? ORDER BY bu_id ASC, version DESC",
                (ws_id,),
            ).fetchall()
        return [self._row_to_plan(r) for r in rows]

    def mark_cleansing_plan_compiled(
        self,
        *,
        workspace_id: str,
        plan_id: str,
        bu_id: OperatingBuId,
        plan_sha256: str,
        approved_by: str,
        expected_version: int | None,
        compile_fn: Callable[[CleansingPlanSpec], CompiledSilverResult],
    ) -> CleansingCompileResponse:
        """CAS-checked compilation of a Zone 1 CleansingPlan with idempotent replay."""
        ws_id = _validate_id(workspace_id, "workspace_id")
        with self._tx(immediate=True) as con:
            row = con.execute(
                "SELECT * FROM cleansing_plans WHERE workspace_id = ? AND plan_id = ?",
                (ws_id, plan_id),
            ).fetchone()
            if row is None:
                raise StoreNotFoundError("cleansing_plan_not_found", f"Plan {plan_id!r} not found.")
            plan = self._row_to_plan(row)
            if plan.bu_id != bu_id:
                raise StoreConflictError(
                    "cleansing_plan_bu_mismatch",
                    f"Plan {plan_id!r} belongs to {plan.bu_id}, not {bu_id}.",
                )
            if plan.plan_sha256 != plan_sha256:
                raise StoreConflictError(
                    "cleansing_plan_hash_mismatch",
                    "Submitted plan_sha256 does not match persisted CleansingPlan.",
                )
            if expected_version is not None and plan.version != expected_version:
                raise StoreConflictError(
                    "cleansing_plan_version_conflict",
                    f"Expected plan version {expected_version}, found {plan.version}.",
                )
            if plan.status == "superseded":
                raise StoreConflictError(
                    "cleansing_plan_superseded",
                    f"Plan {plan_id!r} has been superseded by a newer compiled plan.",
                )
            if plan.status == "compiled" and plan.compiled_result is not None:
                if plan.approved_by == approved_by:
                    return CleansingCompileResponse(
                        plan=plan,
                        compiled=plan.compiled_result,
                        idempotent_replay=True,
                    )
                raise StoreConflictError(
                    "cleansing_plan_already_compiled",
                    f"Plan {plan_id!r} was already compiled by {plan.approved_by!r}.",
                )

            # Single-writer safety: close any pooled RO DuckDB handle before compiling RW!
            self.invalidate_ro_duckdb_conn(ws_id)
            compiled = compile_fn(plan.spec)
            now = compiled.compiled_at
            con.execute(
                """
                UPDATE cleansing_plans
                SET status = 'superseded'
                WHERE workspace_id = ? AND bu_id = ? AND plan_id != ? AND status = 'compiled'
                """,
                (ws_id, bu_id, plan_id),
            )
            con.execute(
                """
                UPDATE cleansing_plans
                SET status = 'compiled',
                    approved_by = ?,
                    compiled_result_json = ?,
                    compiled_at = ?
                WHERE workspace_id = ? AND plan_id = ?
                """,
                (approved_by, compiled.model_dump_json(), now, ws_id, plan_id),
            )
            con.execute(
                """
                UPDATE business_units
                SET silver_compiled = 1,
                    silver_plan_id = ?,
                    silver_plan_sha256 = ?,
                    silver_compiled_at = ?
                WHERE workspace_id = ? AND bu_id = ?
                """,
                (plan_id, plan.plan_sha256, now, ws_id, bu_id),
            )
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            updated_row = con.execute(
                "SELECT * FROM cleansing_plans WHERE workspace_id = ? AND plan_id = ?",
                (ws_id, plan_id),
            ).fetchone()
            assert updated_row is not None
            return CleansingCompileResponse(
                plan=self._row_to_plan(updated_row),
                compiled=compiled,
                idempotent_replay=False,
            )

    # -----------------------------------------------------------------------
    # Missions, Dual-BU Adjudications & Atomic Contract Publication
    # -----------------------------------------------------------------------

    def _compute_receipt_hmac(
        self,
        *,
        workspace_id: str,
        ticket_id: str,
        actor_bu: OperatingBuId,
        decision: ApprovalDecision,
        version: int,
        payload_sha256: str,
        signed_at: str,
    ) -> str:
        msg = json.dumps(
            {
                "workspace_id": workspace_id,
                "ticket_id": ticket_id,
                "actor_bu": actor_bu,
                "decision": decision,
                "version": version,
                "payload_sha256": payload_sha256,
                "signed_at": signed_at,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return hmac.new(self._receipt_hmac_key, msg, hashlib.sha256).hexdigest()

    def _hydrate_adjudication(
        self, con: sqlite3.Connection, row: sqlite3.Row
    ) -> DualBuAdjudicationRecord:
        req_approvers: list[OperatingBuId] = json.loads(row["required_approvers_json"])
        receipt_rows = con.execute(
            """
            SELECT * FROM approval_receipts
            WHERE workspace_id = ? AND ticket_id = ?
            ORDER BY signed_at ASC, receipt_id ASC
            """,
            (row["workspace_id"], row["ticket_id"]),
        ).fetchall()
        receipts = [
            ApprovalReceiptRecord(
                receipt_id=r["receipt_id"],
                ticket_id=r["ticket_id"],
                workspace_id=r["workspace_id"],
                actor_bu=r["actor_bu"],
                actor_role=r["actor_role"],
                actor_mode=r["actor_mode"],
                decision=r["decision"],
                signed_version=int(r["signed_version"]),
                signed_payload_sha256=r["signed_payload_sha256"],
                note=r["note"],
                receipt_hmac_sha256=r["receipt_hmac_sha256"],
                signed_at=r["signed_at"],
            )
            for r in receipt_rows
        ]
        signed_approve_bus: list[OperatingBuId] = [
            r.actor_bu
            for r in receipts
            if r.decision == "approve" and r.signed_version == int(row["version"])
        ]
        pending_bus: list[OperatingBuId] = [
            bu for bu in req_approvers if bu not in signed_approve_bus
        ]
        return DualBuAdjudicationRecord(
            ticket_id=row["ticket_id"],
            workspace_id=row["workspace_id"],
            mission_id=row["mission_id"],
            proposal_id=row["proposal_id"],
            contract_name=row["contract_name"],
            target_version=row["target_version"],
            version=int(row["version"]),
            payload_sha256=row["payload_sha256"],
            status=row["status"],
            required_approvers=req_approvers,
            actor_mode=row["actor_mode"],
            fiscal_month=row["fiscal_month"],
            proposed_canonical_formula=row["proposed_canonical_formula"],
            conflict_ids=json.loads(row["conflict_ids_json"]),
            impact_summary_wan=json.loads(row["impact_summary_json"]),
            evidence_anchor_hashes=json.loads(row["evidence_anchor_hashes_json"]),
            receipts=receipts,
            signed_bus=signed_approve_bus,
            pending_bus=pending_bus,
            published_contract_id=row["published_contract_id"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def _hydrate_mission(self, con: sqlite3.Connection, row: sqlite3.Row) -> DeMissionRecord:
        adj_rows = con.execute(
            """
            SELECT * FROM dual_bu_adjudications
            WHERE workspace_id = ? AND mission_id = ?
            ORDER BY created_at ASC, ticket_id ASC
            """,
            (row["workspace_id"], row["mission_id"]),
        ).fetchall()
        adjudications = [self._hydrate_adjudication(con, a) for a in adj_rows]
        published_ids = [
            a.published_contract_id for a in adjudications if a.published_contract_id
        ]
        conflict_report = (
            CrossBuDeConflictReport.model_validate_json(row["conflict_report_json"])
            if row["conflict_report_json"]
            else None
        )
        return DeMissionRecord(
            mission_id=row["mission_id"],
            workspace_id=row["workspace_id"],
            mission_kind=row["mission_kind"],
            objective=row["objective"],
            execution_mode=row["execution_mode"],
            status=row["status"],
            fiscal_month=row["fiscal_month"],
            drift_month=row["drift_month"],
            ecom_plan_sha256=row["ecom_plan_sha256"],
            fin_plan_sha256=row["fin_plan_sha256"],
            conflict_report=conflict_report,
            adjudications=adjudications,
            published_contract_ids=published_ids,
            live_agent_summary=row["live_agent_summary"],
            error_message=row["error_message"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            completed_at=row["completed_at"],
        )

    def create_de_mission_with_adjudications(
        self,
        *,
        workspace_id: str,
        objective: str,
        execution_mode: ExecutionMode,
        fiscal_month: str,
        drift_month: str,
        ecom_plan_sha256: str,
        fin_plan_sha256: str,
        conflict_report: CrossBuDeConflictReport,
        live_agent_summary: str | None = None,
    ) -> DeMissionRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        mission_id = f"msn_{uuid4().hex[:12]}"
        now = utc_now_rfc3339()
        with self._tx(immediate=True) as con:
            ws = con.execute("SELECT workspace_id FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
            if ws is None:
                raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")

            con.execute(
                """
                INSERT INTO missions
                    (mission_id, workspace_id, mission_kind, objective, execution_mode,
                     status, fiscal_month, drift_month, ecom_plan_sha256, fin_plan_sha256,
                     conflict_report_json, live_agent_summary, error_message,
                     created_at, updated_at, completed_at)
                VALUES (?, ?, 'de_alignment', ?, ?, 'waiting_for_human', ?, ?, ?, ?, ?, ?, NULL, ?, ?, NULL)
                """,
                (
                    mission_id,
                    ws_id,
                    objective,
                    execution_mode,
                    fiscal_month,
                    drift_month,
                    ecom_plan_sha256,
                    fin_plan_sha256,
                    conflict_report.model_dump_json(),
                    live_agent_summary,
                    now,
                    now,
                ),
            )

            for idx, prop in enumerate(conflict_report.adjudication_proposals, start=1):
                self._insert_adjudication_proposal(con, ws_id, mission_id, prop, idx, now)

            self._bump_workspace_revision_in_tx(con, ws_id, now)
            row = con.execute("SELECT * FROM missions WHERE mission_id = ?", (mission_id,)).fetchone()
            assert row is not None
            return self._hydrate_mission(con, row)

    def _insert_adjudication_proposal(
        self,
        con: sqlite3.Connection,
        workspace_id: str,
        mission_id: str,
        prop: DualBuAdjudicationProposal,
        ordinal: int,
        now: str,
    ) -> str:
        ticket_id = f"adj_{ordinal}_{uuid4().hex[:10]}"
        con.execute(
            """
            INSERT INTO dual_bu_adjudications
                (ticket_id, workspace_id, mission_id, proposal_id, contract_name,
                 target_version, version, payload_sha256, status, required_approvers_json,
                 actor_mode, fiscal_month, proposed_canonical_formula, conflict_ids_json,
                 impact_summary_json, evidence_anchor_hashes_json, published_contract_id,
                 created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 1, ?, 'pending', ?, 'local-simulated-bu-actor',
                    ?, ?, ?, ?, ?, NULL, ?, ?)
            """,
            (
                ticket_id,
                workspace_id,
                mission_id,
                prop.proposal_id,
                prop.contract_name,
                prop.target_version,
                prop.proposal_sha256,
                json.dumps(list(prop.required_approvers)),
                prop.fiscal_month,
                prop.proposed_canonical_formula,
                json.dumps(prop.conflict_ids),
                json.dumps(prop.impact_summary_wan),
                json.dumps(prop.evidence_anchor_hashes),
                now,
                now,
            ),
        )
        return ticket_id

    def submit_adjudication_card(
        self,
        *,
        workspace_id: str,
        mission_id: str,
        proposal: DualBuAdjudicationProposal,
    ) -> DualBuAdjudicationRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        now = utc_now_rfc3339()
        with self._tx(immediate=True) as con:
            m_row = con.execute(
                "SELECT mission_id FROM missions WHERE workspace_id = ? AND mission_id = ?",
                (ws_id, mission_id),
            ).fetchone()
            if m_row is None:
                raise StoreNotFoundError("mission_not_found", f"Mission {mission_id!r} not found.")
            existing = con.execute(
                """
                SELECT * FROM dual_bu_adjudications
                WHERE workspace_id = ? AND mission_id = ? AND payload_sha256 = ?
                """,
                (ws_id, mission_id, proposal.proposal_sha256),
            ).fetchone()
            if existing is not None:
                return self._hydrate_adjudication(con, existing)
            cnt_row = con.execute(
                "SELECT COUNT(*) AS c FROM dual_bu_adjudications WHERE workspace_id = ? AND mission_id = ?",
                (ws_id, mission_id),
            ).fetchone()
            ordinal = int(cnt_row["c"]) + 1 if cnt_row else 1
            ticket_id = self._insert_adjudication_proposal(con, ws_id, mission_id, proposal, ordinal, now)
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            row = con.execute(
                "SELECT * FROM dual_bu_adjudications WHERE workspace_id = ? AND ticket_id = ?",
                (ws_id, ticket_id),
            ).fetchone()
            assert row is not None
            return self._hydrate_adjudication(con, row)

    def list_missions(self, workspace_id: str) -> list[DeMissionRecord]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        con = self._ro_connect()
        ws = con.execute("SELECT workspace_id FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
        if ws is None:
            raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
        rows = con.execute(
            "SELECT * FROM missions WHERE workspace_id = ? ORDER BY created_at DESC, mission_id DESC",
            (ws_id,),
        ).fetchall()
        return [self._hydrate_mission(con, r) for r in rows]

    def get_mission(self, workspace_id: str, mission_id: str) -> DeMissionRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        con = self._ro_connect()
        row = con.execute(
            "SELECT * FROM missions WHERE workspace_id = ? AND mission_id = ?",
            (ws_id, mission_id),
        ).fetchone()
        if row is None:
            raise StoreNotFoundError("mission_not_found", f"Mission {mission_id!r} not found.")
        return self._hydrate_mission(con, row)

    def sign_adjudication(
        self,
        *,
        workspace_id: str,
        ticket_id: str,
        actor_bu: OperatingBuId,
        decision: ApprovalDecision,
        version: int,
        payload_sha256: str,
        note: str = "",
    ) -> AdjudicationSignResponse:
        """Record one BU's cryptographic sign-off with strict CAS and atomic Dual-BU publication.

        Invariants:
        - Fails closed (409) on stale version or mismatched payload_sha256.
        - Identical replay by the same BU is idempotent (`idempotent_replay=True`).
        - Single-side sign-off NEVER completes the Mission or publishes a Contract.
        - ONLY when BOTH `fin_bu` AND `ecom_bu` approve matching `(version, payload_sha256)`
          does this single atomic SQLite transaction publish `SemanticContractVersion`
          and transition the Mission to `completed` once all mission tickets are approved.
        """
        ws_id = _validate_id(workspace_id, "workspace_id")
        now = utc_now_rfc3339()

        with self._tx(immediate=True) as con:
            row = con.execute(
                "SELECT * FROM dual_bu_adjudications WHERE workspace_id = ? AND ticket_id = ?",
                (ws_id, ticket_id),
            ).fetchone()
            if row is None:
                raise StoreNotFoundError("adjudication_not_found", f"Adjudication {ticket_id!r} not found.")

            current_version = int(row["version"])
            current_sha = str(row["payload_sha256"])
            current_status = str(row["status"])
            mission_id = str(row["mission_id"])
            req_approvers: list[OperatingBuId] = json.loads(row["required_approvers_json"])

            if actor_bu not in req_approvers:
                raise StoreConflictError(
                    "unauthorized_approver_bu",
                    f"Actor BU {actor_bu!r} is not a required approver for {ticket_id!r}.",
                )
            if version != current_version:
                raise StoreConflictError(
                    "adjudication_version_conflict",
                    f"Stale adjudication version {version}; current version is {current_version}.",
                )
            if payload_sha256 != current_sha:
                raise StoreConflictError(
                    "adjudication_hash_mismatch",
                    "Submitted payload_sha256 does not match the frozen Dual-BU proposal hash.",
                )

            # Check idempotent replay or conflicting second decision from the same BU
            prior = con.execute(
                """
                SELECT * FROM approval_receipts
                WHERE workspace_id = ? AND ticket_id = ? AND actor_bu = ? AND signed_version = ?
                """,
                (ws_id, ticket_id, actor_bu, current_version),
            ).fetchone()
            if prior is not None:
                if prior["decision"] == decision and prior["signed_payload_sha256"] == payload_sha256:
                    adj = self._hydrate_adjudication(con, row)
                    m_row = con.execute(
                        "SELECT status FROM missions WHERE workspace_id = ? AND mission_id = ?",
                        (ws_id, mission_id),
                    ).fetchone()
                    contract = (
                        self._load_contract_row(con, ws_id, adj.published_contract_id)
                        if adj.published_contract_id
                        else None
                    )
                    return AdjudicationSignResponse(
                        adjudication=adj,
                        mission_status=m_row["status"] if m_row else "waiting_for_human",
                        published_contract=contract,
                        idempotent_replay=True,
                    )
                raise StoreConflictError(
                    "adjudication_duplicate_conflicting_vote",
                    f"{actor_bu} already recorded a different decision ({prior['decision']!r}) on version {current_version}.",
                )

            if current_status in ("rejected", "superseded"):
                raise StoreConflictError(
                    "adjudication_closed",
                    f"Adjudication {ticket_id!r} is already {current_status}.",
                )

            receipt_id = f"rcpt_sign_{actor_bu}_{uuid4().hex[:10]}"
            actor_role = f"{actor_bu}_owner"
            receipt_hmac = self._compute_receipt_hmac(
                workspace_id=ws_id,
                ticket_id=ticket_id,
                actor_bu=actor_bu,
                decision=decision,
                version=current_version,
                payload_sha256=current_sha,
                signed_at=now,
            )
            con.execute(
                """
                INSERT INTO approval_receipts
                    (receipt_id, ticket_id, workspace_id, actor_bu, actor_role, actor_mode,
                     decision, signed_version, signed_payload_sha256, note, receipt_hmac_sha256, signed_at)
                VALUES (?, ?, ?, ?, ?, 'local-simulated-bu-actor', ?, ?, ?, ?, ?, ?)
                """,
                (
                    receipt_id,
                    ticket_id,
                    ws_id,
                    actor_bu,
                    actor_role,
                    decision,
                    current_version,
                    current_sha,
                    note.strip(),
                    receipt_hmac,
                    now,
                ),
            )

            published_contract: SemanticContractVersion | None = None
            mission_status: MissionStatus = "waiting_for_human"

            if decision == "reject":
                con.execute(
                    """
                    UPDATE dual_bu_adjudications
                    SET status = 'rejected', updated_at = ?
                    WHERE workspace_id = ? AND ticket_id = ?
                    """,
                    (now, ws_id, ticket_id),
                )
                con.execute(
                    """
                    UPDATE missions
                    SET status = 'blocked', updated_at = ?
                    WHERE workspace_id = ? AND mission_id = ?
                    """,
                    (now, ws_id, mission_id),
                )
                mission_status = "blocked"
            else:
                adj_after_insert = self._hydrate_adjudication(con, row)
                approved_set = set(adj_after_insert.signed_bus)
                required_set = set(req_approvers)
                if required_set.issubset(approved_set):
                    # BOTH required BUs have signed matching (version, payload_sha256)!
                    # Atomically publish SemanticContractVersion in this same SQLite tx.
                    contract_id = f"ctr_{uuid4().hex[:12]}"
                    receipts_json = json.dumps(
                        [r.model_dump() for r in adj_after_insert.receipts]
                    )
                    con.execute(
                        """
                        INSERT INTO semantic_contracts
                            (contract_id, workspace_id, mission_id, ticket_id, contract_name,
                             version, status, fiscal_month, canonical_formula, payload_sha256,
                             conflict_ids_json, impact_summary_json, evidence_anchor_hashes_json,
                             approval_receipts_json, published_at)
                        VALUES (?, ?, ?, ?, ?, ?, 'published', ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            contract_id,
                            ws_id,
                            mission_id,
                            ticket_id,
                            row["contract_name"],
                            row["target_version"],
                            row["fiscal_month"],
                            row["proposed_canonical_formula"],
                            current_sha,
                            row["conflict_ids_json"],
                            row["impact_summary_json"],
                            row["evidence_anchor_hashes_json"],
                            receipts_json,
                            now,
                        ),
                    )
                    con.execute(
                        """
                        UPDATE dual_bu_adjudications
                        SET status = 'approved', published_contract_id = ?, updated_at = ?
                        WHERE workspace_id = ? AND ticket_id = ?
                        """,
                        (contract_id, now, ws_id, ticket_id),
                    )
                    published_contract = self._load_contract_row(con, ws_id, contract_id)

                    # Transition Mission to completed ONLY when ALL mission adjudications are approved.
                    remaining = con.execute(
                        """
                        SELECT COUNT(*) AS cnt FROM dual_bu_adjudications
                        WHERE workspace_id = ? AND mission_id = ? AND status != 'approved'
                        """,
                        (ws_id, mission_id),
                    ).fetchone()
                    if remaining is not None and int(remaining["cnt"]) == 0:
                        con.execute(
                            """
                            UPDATE missions
                            SET status = 'completed', updated_at = ?, completed_at = ?
                            WHERE workspace_id = ? AND mission_id = ?
                            """,
                            (now, now, ws_id, mission_id),
                        )
                        mission_status = "completed"
                    else:
                        con.execute(
                            "UPDATE missions SET updated_at = ? WHERE workspace_id = ? AND mission_id = ?",
                            (now, ws_id, mission_id),
                        )
                        mission_status = "waiting_for_human"
                else:
                    # Single-side approval MUST keep Mission in waiting_for_human!
                    con.execute(
                        """
                        UPDATE dual_bu_adjudications
                        SET status = 'partially_signed', updated_at = ?
                        WHERE workspace_id = ? AND ticket_id = ?
                        """,
                        (now, ws_id, ticket_id),
                    )
                    con.execute(
                        "UPDATE missions SET updated_at = ? WHERE workspace_id = ? AND mission_id = ?",
                        (now, ws_id, mission_id),
                    )
                    mission_status = "waiting_for_human"

            self._bump_workspace_revision_in_tx(con, ws_id, now)
            updated_adj_row = con.execute(
                "SELECT * FROM dual_bu_adjudications WHERE workspace_id = ? AND ticket_id = ?",
                (ws_id, ticket_id),
            ).fetchone()
            assert updated_adj_row is not None
            return AdjudicationSignResponse(
                adjudication=self._hydrate_adjudication(con, updated_adj_row),
                mission_status=mission_status,
                published_contract=published_contract,
                idempotent_replay=False,
            )

    def _load_contract_row(
        self, con: sqlite3.Connection, workspace_id: str, contract_id: str
    ) -> SemanticContractVersion | None:
        row = con.execute(
            "SELECT * FROM semantic_contracts WHERE workspace_id = ? AND contract_id = ?",
            (workspace_id, contract_id),
        ).fetchone()
        if row is None:
            return None
        return SemanticContractVersion(
            contract_id=row["contract_id"],
            workspace_id=row["workspace_id"],
            mission_id=row["mission_id"],
            ticket_id=row["ticket_id"],
            contract_name=row["contract_name"],
            version=row["version"],
            status=row["status"],
            fiscal_month=row["fiscal_month"],
            canonical_formula=row["canonical_formula"],
            payload_sha256=row["payload_sha256"],
            conflict_ids=json.loads(row["conflict_ids_json"]),
            impact_summary_wan=json.loads(row["impact_summary_json"]),
            evidence_anchor_hashes=json.loads(row["evidence_anchor_hashes_json"]),
            approval_receipts=[
                ApprovalReceiptRecord.model_validate(item)
                for item in json.loads(row["approval_receipts_json"])
            ],
            published_at=row["published_at"],
        )

    def list_contracts(self, workspace_id: str) -> list[SemanticContractVersion]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        con = self._ro_connect()
        ws = con.execute("SELECT workspace_id FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
        if ws is None:
            raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
        rows = con.execute(
            """
            SELECT contract_id FROM semantic_contracts
            WHERE workspace_id = ?
            ORDER BY published_at DESC, contract_id DESC
            """,
            (ws_id,),
        ).fetchall()
        contracts: list[SemanticContractVersion] = []
        for r in rows:
            c = self._load_contract_row(con, ws_id, r["contract_id"])
            if c is not None:
                contracts.append(c)
        return contracts

    # -----------------------------------------------------------------------
    # Cross-BU Elevation Grants
    # -----------------------------------------------------------------------

    def create_cross_bu_grant(
        self,
        *,
        workspace_id: str,
        owner_bu: OperatingBuId,
        grantee_bu: BuId,
        target_resource: str,
        expires_at: str,
        granted_by: str,
        aggregation_only: bool = True,
        k_anonymity_min: int = 10,
    ) -> CrossBuGrantRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        grant_id = f"grt_{uuid4().hex[:12]}"
        now = utc_now_rfc3339()
        with self._tx(immediate=True) as con:
            con.execute(
                """
                INSERT INTO cross_bu_grants
                    (grant_id, workspace_id, owner_bu, grantee_bu, target_resource,
                     allowed_tier, aggregation_only, k_anonymity_min, expires_at,
                     revoked, granted_by, created_at)
                VALUES (?, ?, ?, ?, ?, 'ELEVATION_GATED', ?, ?, ?, 0, ?, ?)
                """,
                (
                    grant_id,
                    ws_id,
                    owner_bu,
                    grantee_bu,
                    target_resource,
                    1 if aggregation_only else 0,
                    k_anonymity_min,
                    expires_at,
                    granted_by,
                    now,
                ),
            )
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            row = con.execute(
                "SELECT * FROM cross_bu_grants WHERE workspace_id = ? AND grant_id = ?",
                (ws_id, grant_id),
            ).fetchone()
            assert row is not None
            return self._row_to_grant(row)

    def _row_to_grant(self, row: sqlite3.Row) -> CrossBuGrantRecord:
        return CrossBuGrantRecord(
            grant_id=row["grant_id"],
            workspace_id=row["workspace_id"],
            owner_bu=row["owner_bu"],
            grantee_bu=row["grantee_bu"],
            target_resource=row["target_resource"],
            allowed_tier=row["allowed_tier"],
            aggregation_only=bool(row["aggregation_only"]),
            k_anonymity_min=int(row["k_anonymity_min"]),
            expires_at=row["expires_at"],
            revoked=bool(row["revoked"]),
            granted_by=row["granted_by"],
            created_at=row["created_at"],
        )

    def list_active_grants(
        self,
        workspace_id: str,
        *,
        grantee_bu: BuId | None = None,
        target_resource: str | None = None,
        now_utc: datetime | None = None,
    ) -> list[CrossBuGrantRecord]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        now = now_utc or datetime.now(timezone.utc)
        con = self._ro_connect()
        clauses = ["workspace_id = ?", "revoked = 0"]
        params: list[Any] = [ws_id]
        if grantee_bu is not None:
            clauses.append("grantee_bu = ?")
            params.append(grantee_bu)
        if target_resource is not None:
            clauses.append("target_resource = ?")
            params.append(target_resource)
        sql = f"SELECT * FROM cross_bu_grants WHERE {' AND '.join(clauses)} ORDER BY created_at DESC"
        rows = con.execute(sql, params).fetchall()
        active: list[CrossBuGrantRecord] = []
        for r in rows:
            grant = self._row_to_grant(r)
            if _parse_iso_utc(grant.expires_at) > now:
                active.append(grant)
        return active

    def revoke_cross_bu_grant(self, workspace_id: str, grant_id: str) -> None:
        ws_id = _validate_id(workspace_id, "workspace_id")
        with self._tx(immediate=True) as con:
            cur = con.execute(
                "UPDATE cross_bu_grants SET revoked = 1 WHERE workspace_id = ? AND grant_id = ?",
                (ws_id, grant_id),
            )
            if cur.rowcount == 0:
                raise StoreNotFoundError("grant_not_found", f"Grant {grant_id!r} not found.")
            self._bump_workspace_revision_in_tx(con, ws_id)

    # -----------------------------------------------------------------------
    # Append-Only Policy Audit Receipts (Immutable)
    # -----------------------------------------------------------------------

    def append_policy_audit_receipt(
        self,
        *,
        workspace_id: str,
        bu_id: BuId,
        actor_role: str,
        tool_name: str,
        target_resource: str,
        requested_tier: AccessTier,
        decision: PolicyDecision,
        reason_code: str,
        detail: str = "",
        dataset_sha256: str = "",
    ) -> PolicyAuditReceipt:
        receipt = PolicyAuditReceipt(
            receipt_id=f"aud_{uuid4().hex[:14]}",
            workspace_id=workspace_id,
            bu_id=bu_id,
            actor_role=actor_role,
            tool_name=tool_name,
            target_resource=target_resource,
            requested_tier=requested_tier,
            decision=decision,
            reason_code=reason_code,
            detail=detail,
            dataset_sha256=dataset_sha256,
            created_at=utc_now_rfc3339(),
        )
        with self._tx(immediate=True) as con:
            con.execute(
                """
                INSERT INTO policy_audit_receipts
                    (receipt_id, workspace_id, bu_id, actor_role, tool_name, target_resource,
                     requested_tier, decision, reason_code, detail, dataset_sha256, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    receipt.receipt_id,
                    receipt.workspace_id,
                    receipt.bu_id,
                    receipt.actor_role,
                    receipt.tool_name,
                    receipt.target_resource,
                    receipt.requested_tier,
                    receipt.decision,
                    receipt.reason_code,
                    receipt.detail,
                    receipt.dataset_sha256,
                    receipt.created_at,
                ),
            )
        return receipt

    def list_policy_audit_receipts(
        self, workspace_id: str, *, limit: int = 200
    ) -> list[PolicyAuditReceipt]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        bounded = max(1, min(limit, 1000))
        con = self._ro_connect()
        rows = con.execute(
            """
            SELECT * FROM policy_audit_receipts
            WHERE workspace_id = ?
            ORDER BY created_at DESC, rowid DESC
            LIMIT ?
            """,
            (ws_id, bounded),
        ).fetchall()
        return [
            PolicyAuditReceipt(
                receipt_id=r["receipt_id"],
                workspace_id=r["workspace_id"],
                bu_id=r["bu_id"],
                actor_role=r["actor_role"],
                tool_name=r["tool_name"],
                target_resource=r["target_resource"],
                requested_tier=r["requested_tier"],
                decision=r["decision"],
                reason_code=r["reason_code"],
                detail=r["detail"],
                dataset_sha256=r["dataset_sha256"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    # -----------------------------------------------------------------------
    # Public Run Events (Ordered SSE Replay Log)
    # -----------------------------------------------------------------------

    def append_run_event(
        self,
        *,
        workspace_id: str,
        event_type: str,
        phase: str,
        title: str,
        detail: str,
        mission_id: str | None = None,
        bu_id: BuId | None = None,
        execution_mode: ExecutionMode | None = None,
        payload: dict[str, Any] | None = None,
    ) -> RunEventEnvelope:
        event_id = f"evt_{uuid4().hex[:14]}"
        now = utc_now_rfc3339()
        payload_dict = payload or {}
        with self._tx(immediate=True) as con:
            cur = con.execute(
                """
                INSERT INTO public_run_events
                    (event_id, workspace_id, mission_id, bu_id, execution_mode,
                     event_type, phase, title, detail, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event_id,
                    workspace_id,
                    mission_id,
                    bu_id,
                    execution_mode,
                    event_type,
                    phase,
                    title,
                    detail,
                    json.dumps(payload_dict, ensure_ascii=False),
                    now,
                ),
            )
            seq = int(cur.lastrowid or 0)
        return RunEventEnvelope(
            event_id=event_id,
            seq=seq,
            workspace_id=workspace_id,
            mission_id=mission_id,
            bu_id=bu_id,
            execution_mode=execution_mode,
            event_type=event_type,
            phase=phase,
            title=title,
            detail=detail,
            payload=payload_dict,
            created_at=now,
        )

    def list_run_events(
        self, workspace_id: str, *, after_seq: int = 0, limit: int = 200
    ) -> list[RunEventEnvelope]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        bounded = max(1, min(limit, 1000))
        con = self._ro_connect()
        rows = con.execute(
            """
            SELECT * FROM public_run_events
            WHERE workspace_id = ? AND seq > ?
            ORDER BY seq ASC
            LIMIT ?
            """,
            (ws_id, after_seq, bounded),
        ).fetchall()
        return [
            RunEventEnvelope(
                event_id=r["event_id"],
                seq=int(r["seq"]),
                workspace_id=r["workspace_id"],
                mission_id=r["mission_id"],
                bu_id=r["bu_id"],
                execution_mode=r["execution_mode"],
                event_type=r["event_type"],
                phase=r["phase"],
                title=r["title"],
                detail=r["detail"],
                payload=json.loads(r["payload_json"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    # -----------------------------------------------------------------------
    # 6-Step Knowledge Base Pipeline: Uploads, Connections, Previews & Merge
    # -----------------------------------------------------------------------

    def _compute_kb_confirm_hmac(
        self,
        *,
        workspace_id: str,
        draft_id: str,
        actor_bu: OperatingBuId,
        decision: KbConfirmDecision,
        version: int,
        schema_sha256: str,
        confirmed_at: str,
    ) -> str:
        msg = (
            f"kb_confirm|{workspace_id}|{draft_id}|{actor_bu}|{decision}|"
            f"{version}|{schema_sha256}|{confirmed_at}"
        ).encode("utf-8")
        return hmac.new(self._receipt_hmac_key, msg, hashlib.sha256).hexdigest()

    def _row_to_uploaded_file(self, row: sqlite3.Row) -> UploadedFileRecord:
        return UploadedFileRecord(
            upload_id=row["upload_id"],
            workspace_id=row["workspace_id"],
            bu_id=row["bu_id"],
            filename=row["filename"],
            table_name=row["table_name"],
            kind=row["kind"],
            relative_path=row["relative_path"],
            access_tier=row["access_tier"],
            byte_size=int(row["byte_size"]),
            row_count=int(row["row_count"]),
            column_count=int(row["column_count"]),
            columns=json.loads(row["columns_json"]),
            snippet=row["snippet"],
            sha256=row["sha256"],
            description=row["description"],
            created_at=row["created_at"],
        )

    def save_uploaded_file(
        self,
        *,
        workspace_id: str,
        filename: str,
        raw_bytes: bytes,
        bu_id: BuId = "ecom_bu",
        kind: str = "auto",
        description: str = "",
        access_tier: AccessTier = "SHARED_CONTRACT",
    ) -> UploadedFileRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)

        if not raw_bytes:
            raise StoreValidationError("empty_upload", "上传文件内容不能为空。")
        if len(raw_bytes) > MAX_UPLOAD_BYTES:
            raise StoreValidationError(
                "upload_too_large",
                f"上传文件超过 10 MiB 上限（当前 {len(raw_bytes):,} 字节）。",
            )

        safe_filename, resolved_kind, safe_stem = _sanitize_upload_filename(filename, kind)
        effective_tier: AccessTier = (
            "SHARED_CONTRACT" if bu_id == "federation_mediator" else access_tier
        )
        effective_bytes = raw_bytes
        if resolved_kind == "svg":
            try:
                raw_svg_text = raw_bytes.decode("utf-8-sig")
            except UnicodeDecodeError as exc:
                raise StoreValidationError("invalid_svg_upload", "SVG 文件必须是合法 UTF-8 文本。") from exc
            clean_svg_text = _sanitize_svg_text(raw_svg_text)
            effective_bytes = clean_svg_text.encode("utf-8")

        row_count, columns, snippet = _profile_uploaded_bytes(effective_bytes, resolved_kind)
        file_sha = hashlib.sha256(effective_bytes).hexdigest()
        upload_id = f"upl_{uuid4().hex[:12]}"
        uploads_dir = self.workspace_uploads_dir(ws_id)
        stored_name = f"{upload_id}_{safe_filename}"
        dest_path = (uploads_dir / stored_name).resolve()
        if uploads_dir.resolve() != dest_path.parent:
            raise StoreValidationError(
                "invalid_filename_path_traversal",
                "检测到非法路径跳转，上传已拦截。",
            )

        dest_path.write_bytes(effective_bytes)
        rel_path = f"uploads/{ws_id}/{stored_name}"
        now = utc_now_rfc3339()

        with self._tx(immediate=True) as con:
            base_table_name = f"upload_{safe_stem}"
            collision = con.execute(
                """
                SELECT 1 FROM uploaded_files WHERE workspace_id = ? AND table_name = ?
                UNION ALL
                SELECT 1 FROM source_tables WHERE workspace_id = ? AND table_name = ?
                LIMIT 1
                """,
                (ws_id, base_table_name, ws_id, base_table_name),
            ).fetchone()
            table_name = (
                f"{base_table_name}_{upload_id[-4:]}" if collision is not None else base_table_name
            )

            con.execute(
                """
                INSERT INTO uploaded_files
                    (upload_id, workspace_id, bu_id, filename, table_name, kind, relative_path,
                     access_tier, byte_size, row_count, column_count, columns_json, snippet,
                     sha256, description, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    upload_id,
                    ws_id,
                    bu_id,
                    safe_filename,
                    table_name,
                    resolved_kind,
                    rel_path,
                    effective_tier,
                    len(effective_bytes),
                    row_count,
                    len(columns),
                    json.dumps(columns, ensure_ascii=False),
                    snippet,
                    file_sha,
                    description.strip() or f"用户上传的 {resolved_kind.upper()} 知识文件（{safe_filename}）",
                    now,
                ),
            )
            # Auto-register uploaded tabular files (.csv, .xlsx, .json) across ALL BU scopes
            # (including federation_mediator) in source_tables with accurate row_count so they
            # appear seamlessly in the table pool, Lineage, and Knowledge Graph.
            if resolved_kind in ("csv", "xlsx", "json"):
                con.execute(
                    """
                    INSERT INTO source_tables
                        (source_id, workspace_id, bu_id, table_name, relative_path, format,
                         access_tier, post_silver_tier, row_count, byte_size, sha256,
                         pii_columns_json, description, registered_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', ?, ?)
                    """,
                    (
                        f"upl_{upload_id}",
                        ws_id,
                        bu_id,
                        table_name,
                        rel_path,
                        resolved_kind,
                        effective_tier,
                        effective_tier,
                        row_count,
                        len(effective_bytes),
                        file_sha,
                        description.strip() or f"上传 {resolved_kind.upper()} 文件：{safe_filename}",
                        now,
                    ),
                )

            self._bump_workspace_revision_in_tx(con, ws_id, now)
            row = con.execute(
                "SELECT * FROM uploaded_files WHERE workspace_id = ? AND upload_id = ?",
                (ws_id, upload_id),
            ).fetchone()
            assert row is not None
            return self._row_to_uploaded_file(row)

    def list_uploaded_files(self, workspace_id: str) -> list[UploadedFileRecord]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)
        con = self._ro_connect()
        rows = con.execute(
            """
            SELECT * FROM uploaded_files
            WHERE workspace_id = ?
            ORDER BY created_at DESC, upload_id DESC
            """,
            (ws_id,),
        ).fetchall()
        return [self._row_to_uploaded_file(r) for r in rows]

    def get_uploaded_file(self, workspace_id: str, identifier: str) -> UploadedFileRecord | None:
        ws_id = _validate_id(workspace_id, "workspace_id")
        con = self._ro_connect()
        row = con.execute(
            """
            SELECT * FROM uploaded_files
            WHERE workspace_id = ? AND (table_name = ? OR upload_id = ? OR filename = ?)
            LIMIT 1
            """,
            (ws_id, identifier, identifier, identifier),
        ).fetchone()
        return self._row_to_uploaded_file(row) if row is not None else None

    def _row_to_db_connection(self, row: sqlite3.Row) -> DbConnectionRecord:
        return DbConnectionRecord(
            connection_id=row["connection_id"],
            workspace_id=row["workspace_id"],
            bu_id=row["bu_id"],
            name=row["name"],
            adapter_kind=row["adapter_kind"],
            host=row["host"],
            port=int(row["port"]) if row["port"] is not None else None,
            database=row["database_name"],
            username=row["username"],
            readonly_mode=bool(row["readonly_mode"]),
            status=row["status"],
            status_zh=row["status_zh"],
            health_message_zh=row["health_message_zh"],
            created_at=row["created_at"],
        )

    def create_db_connection(
        self,
        *,
        workspace_id: str,
        name: str,
        adapter_kind: DbAdapterKind,
        bu_id: BuId,
        host: str,
        port: int | None,
        database: str,
        username: str,
        readonly_mode: bool,
        status: DbConnectionStatus,
        status_zh: str,
        health_message_zh: str,
    ) -> DbConnectionRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)
        if not readonly_mode:
            raise StoreValidationError(
                "readonly_mode_required",
                "仅允许以只读模式（readonly_mode=true）接入数据库，禁止写回源库。",
            )
        conn_id = f"conn_{uuid4().hex[:12]}"
        now = utc_now_rfc3339()
        with self._tx(immediate=True) as con:
            con.execute(
                """
                INSERT INTO db_connections
                    (connection_id, workspace_id, bu_id, name, adapter_kind, host, port,
                     database_name, username, readonly_mode, status, status_zh,
                     health_message_zh, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)
                """,
                (
                    conn_id,
                    ws_id,
                    bu_id,
                    name.strip(),
                    adapter_kind,
                    host.strip(),
                    port,
                    database.strip(),
                    username.strip(),
                    status,
                    status_zh,
                    health_message_zh,
                    now,
                ),
            )
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            row = con.execute(
                "SELECT * FROM db_connections WHERE workspace_id = ? AND connection_id = ?",
                (ws_id, conn_id),
            ).fetchone()
            assert row is not None
            return self._row_to_db_connection(row)

    def list_db_connections(self, workspace_id: str) -> list[DbConnectionRecord]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)
        con = self._ro_connect()
        rows = con.execute(
            """
            SELECT * FROM db_connections
            WHERE workspace_id = ?
            ORDER BY created_at DESC, connection_id DESC
            """,
            (ws_id,),
        ).fetchall()
        return [self._row_to_db_connection(r) for r in rows]

    def _row_to_kb_schema_draft(self, row: sqlite3.Row) -> KbSchemaDraftRecord:
        fields = [KbSchemaField.model_validate(item) for item in json.loads(row["fields_json"])]
        return KbSchemaDraftRecord(
            draft_id=row["draft_id"],
            workspace_id=row["workspace_id"],
            version=int(row["version"]),
            schema_sha256=row["schema_sha256"],
            status=row["status"],
            entity_name_zh=row["entity_name_zh"],
            fields=fields,
            compiled_json_schema=json.loads(row["compiled_json_schema_json"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def _row_to_kb_confirmation(self, row: sqlite3.Row) -> KbConfirmationRecord:
        return KbConfirmationRecord(
            confirmation_id=row["confirmation_id"],
            workspace_id=row["workspace_id"],
            draft_id=row["draft_id"],
            actor_bu=row["actor_bu"],
            actor_mode=row["actor_mode"],
            decision=row["decision"],
            signed_version=int(row["signed_version"]),
            signed_schema_sha256=row["signed_schema_sha256"],
            note=row["note"],
            receipt_hmac_sha256=row["receipt_hmac_sha256"],
            confirmed_at=row["confirmed_at"],
        )

    def _row_to_kb_entry(self, row: sqlite3.Row) -> KnowledgeBaseEntryRecord:
        confirmers = [
            KbConfirmationRecord.model_validate(item)
            for item in json.loads(row["business_confirmers_json"])
        ]
        compiled_schema = json.loads(row["compiled_json_schema_json"])
        keys = set(row.keys())
        summary_zh = str(row["summary_zh"]) if "summary_zh" in keys and row["summary_zh"] is not None else ""
        source_tables: list[str] = (
            list(json.loads(row["source_tables_json"] or "[]"))
            if "source_tables_json" in keys
            else []
        )
        raw_fields_json = row["fields_json"] if "fields_json" in keys else "[]"
        parsed_fields = [
            KbSchemaField.model_validate(item) for item in json.loads(raw_fields_json or "[]")
        ]
        if not parsed_fields and isinstance(compiled_schema.get("properties"), dict):
            for fkey, prop in compiled_schema["properties"].items():
                if not isinstance(prop, dict):
                    continue
                jtype = str(prop.get("type") or "string")
                if jtype not in ("string", "number", "integer", "boolean", "array", "object"):
                    jtype = "string"
                tier = str(prop.get("x-access-tier") or "BOUNDARY_AGGREGATE")
                if tier not in (
                    "PRIVATE_NEVER_CROSS",
                    "ELEVATION_GATED",
                    "BOUNDARY_AGGREGATE",
                    "SHARED_CONTRACT",
                ):
                    tier = "BOUNDARY_AGGREGATE"
                parsed_fields.append(
                    KbSchemaField(
                        key=str(fkey),
                        label_zh=str(prop.get("title") or fkey),
                        json_type=jtype,  # type: ignore[arg-type]
                        source_mapping=str(prop.get("x-source-mapping") or ""),
                        formula_zh=str(prop.get("x-formula-zh") or ""),
                        access_tier=tier,  # type: ignore[arg-type]
                        selected=True,
                        description_zh=str(prop.get("description") or ""),
                    )
                )
        raw_status = str(row["status"]) if "status" in keys and row["status"] else "active"
        if raw_status not in ("active", "superseded", "archived"):
            raw_status = "active"
        title_zh = str(row["title_zh"])
        approved_by = str(row["approved_by"])
        merged_at = str(row["merged_at"])
        return KnowledgeBaseEntryRecord(
            entry_id=row["entry_id"],
            workspace_id=row["workspace_id"],
            draft_id=row["draft_id"],
            version=row["version"],
            title_zh=title_zh,
            entity_name_zh=title_zh,
            summary_zh=summary_zh,
            source_tables=source_tables,
            fields=parsed_fields,
            status=raw_status,  # type: ignore[arg-type]
            schema_version=int(row["schema_version"]),
            schema_sha256=row["schema_sha256"],
            contract_sha256=row["contract_sha256"],
            merged_at=merged_at,
            published_at=merged_at,
            approved_by=approved_by,
            approver_name=approved_by,
            approver_role=row["approver_role"],
            approval_note=row["approval_note"],
            fields_count=int(row["fields_count"]),
            compiled_json_schema=compiled_schema,
            business_confirmers=confirmers,
            audit_receipt_id=row["audit_receipt_id"],
        )

    def _ensure_seeded_canvas_in_tx(self, con: sqlite3.Connection, ws_id: str) -> list[str]:
        existing = con.execute(
            "SELECT tables_json FROM kb_workspace_canvas WHERE workspace_id = ?",
            (ws_id,),
        ).fetchone()
        if existing is not None:
            return [str(t) for t in json.loads(existing["tables_json"] or "[]")]
        ws_row = con.execute(
            "SELECT seeded FROM workspaces WHERE workspace_id = ?",
            (ws_id,),
        ).fetchone()
        if ws_row is None or not bool(ws_row["seeded"]):
            return []
        valid_tables = {
            str(r["table_name"])
            for r in con.execute(
                "SELECT table_name FROM source_tables WHERE workspace_id = ?",
                (ws_id,),
            ).fetchall()
        }
        default_tables = [t for t in _DEFAULT_SEEDED_CANVAS_TABLES if t in valid_tables]
        if not default_tables:
            default_tables = list(_DEFAULT_SEEDED_CANVAS_TABLES)
        now = utc_now_rfc3339()
        con.execute(
            """
            INSERT OR IGNORE INTO kb_workspace_canvas
                (workspace_id, tables_json, updated_source, updated_at)
            VALUES (?, ?, 'system_seed', ?)
            """,
            (ws_id, json.dumps(default_tables, ensure_ascii=False), now),
        )
        return default_tables

    def _ensure_single_active_kb_versions_in_tx(
        self, con: sqlite3.Connection, ws_id: str
    ) -> list[str]:
        """Ensure each logical KB model has at most ONE `status='active'` row (latest wins; older archived)."""
        active_rows = con.execute(
            """
            SELECT entry_id, title_zh
            FROM knowledge_base_entries
            WHERE workspace_id = ? AND status = 'active'
            ORDER BY merged_at DESC, rowid DESC
            """,
            (ws_id,),
        ).fetchall()
        seen_logical_names: set[str] = set()
        archived_ids: list[str] = []
        for row in active_rows:
            canon = _canonical_kb_model_name(str(row["title_zh"]))
            entry_id = str(row["entry_id"])
            if canon in seen_logical_names:
                con.execute(
                    """
                    UPDATE knowledge_base_entries
                    SET status = 'archived'
                    WHERE workspace_id = ? AND entry_id = ? AND status = 'active'
                    """,
                    (ws_id, entry_id),
                )
                con.execute(
                    "DELETE FROM kb_assets_fts WHERE workspace_id = ? AND doc_id = ?",
                    (ws_id, entry_id),
                )
                archived_ids.append(entry_id)
            else:
                seen_logical_names.add(canon)
        return archived_ids

    def _ensure_baseline_kb_entries_in_tx(self, con: sqlite3.Connection, ws_id: str) -> None:
        ws_row = con.execute(
            "SELECT seeded FROM workspaces WHERE workspace_id = ?",
            (ws_id,),
        ).fetchone()
        if ws_row is None or not bool(ws_row["seeded"]):
            return

        draft_row = self._ensure_draft_row_in_tx(con, ws_id)
        draft_id = str(draft_row["draft_id"])
        approver_name = "陈明（企业超管）"
        inserted_any = False

        for spec in _baseline_kb_entry_specs():
            base_entry_id = str(spec["entry_id"])
            disambig_id = f"{base_entry_id}_{ws_id[-6:]}"
            # Idempotent backfill by deterministic baseline entry_id (even when older custom entries already exist!)
            already_in_ws = con.execute(
                """
                SELECT 1 FROM knowledge_base_entries
                WHERE workspace_id = ? AND (entry_id = ? OR entry_id = ?)
                LIMIT 1
                """,
                (ws_id, base_entry_id, disambig_id),
            ).fetchone()
            if already_in_ws is not None:
                continue

            # Preserve exact canonical ID for primary workspace; disambiguate if another workspace in the same DB holds it.
            clash = con.execute(
                "SELECT workspace_id FROM knowledge_base_entries WHERE entry_id = ?",
                (base_entry_id,),
            ).fetchone()
            entry_id = base_entry_id if clash is None else disambig_id
            title_zh = str(spec["title_zh"])
            summary_zh = str(spec["summary_zh"])
            source_tables: list[str] = list(spec["source_tables"])
            fields: list[KbSchemaField] = list(spec["fields"])
            merged_at = str(spec["merged_at"])
            compiled, sha = _compile_kb_json_schema(ws_id, title_zh, fields)

            confirmers: list[KbConfirmationRecord] = []
            for bu_id in ("fin_bu", "ecom_bu"):
                typed_bu: OperatingBuId = bu_id
                conf_hmac = self._compute_kb_confirm_hmac(
                    workspace_id=ws_id,
                    draft_id=draft_id,
                    actor_bu=typed_bu,
                    decision="approved",
                    version=1,
                    schema_sha256=sha,
                    confirmed_at=merged_at,
                )
                confirmers.append(
                    KbConfirmationRecord(
                        confirmation_id=f"kbc_{entry_id}_{typed_bu}",
                        workspace_id=ws_id,
                        draft_id=draft_id,
                        actor_bu=typed_bu,
                        actor_mode="local-simulated-bu-actor",
                        decision="approved",
                        signed_version=1,
                        signed_schema_sha256=sha,
                        note=f"企业基线标准库双边确认（{title_zh}）",
                        receipt_hmac_sha256=conf_hmac,
                        confirmed_at=merged_at,
                    )
                )

            con.execute(
                """
                INSERT INTO knowledge_base_entries
                    (entry_id, workspace_id, draft_id, version, title_zh, summary_zh,
                     source_tables_json, fields_json, status, schema_version,
                     schema_sha256, contract_sha256, compiled_json_schema_json, fields_count,
                     business_confirmers_json, approved_by, approver_role, approval_note,
                     audit_receipt_id, merged_at)
                VALUES (?, ?, ?, 'v1.0.0', ?, ?, ?, ?, 'active', 1, ?, NULL, ?, ?, ?, ?, 'kb_admin', ?, ?, ?)
                """,
                (
                    entry_id,
                    ws_id,
                    draft_id,
                    title_zh,
                    summary_zh,
                    json.dumps(source_tables, ensure_ascii=False),
                    json.dumps([f.model_dump() for f in fields], ensure_ascii=False),
                    sha,
                    json.dumps(compiled, ensure_ascii=False),
                    len(fields),
                    json.dumps([c.model_dump() for c in confirmers], ensure_ascii=False),
                    approver_name,
                    f"预置企业基线知识库：{summary_zh}",
                    f"aud_{entry_id}",
                    merged_at,
                ),
            )
            inserted_any = True

        self._ensure_single_active_kb_versions_in_tx(con, ws_id)
        if inserted_any:
            self._ensure_fts_index_synced_in_tx(con, ws_id)

    def _ensure_draft_row_in_tx(self, con: sqlite3.Connection, ws_id: str) -> sqlite3.Row:
        row = con.execute(
            "SELECT * FROM kb_schema_drafts WHERE workspace_id = ?",
            (ws_id,),
        ).fetchone()
        if row is not None:
            return row
        draft_id = f"kbs_{uuid4().hex[:12]}"
        fields = _default_kb_schema_fields()
        compiled, sha = _compile_kb_json_schema(ws_id, _DEFAULT_KB_ENTITY_NAME_ZH, fields)
        now = utc_now_rfc3339()
        con.execute(
            """
            INSERT INTO kb_schema_drafts
                (draft_id, workspace_id, version, schema_sha256, status, entity_name_zh,
                 fields_json, compiled_json_schema_json, pushed_sha256, pushed_note, pushed_at,
                 created_at, updated_at)
            VALUES (?, ?, 1, ?, 'draft', ?, ?, ?, NULL, '', NULL, ?, ?)
            """,
            (
                draft_id,
                ws_id,
                sha,
                _DEFAULT_KB_ENTITY_NAME_ZH,
                json.dumps([f.model_dump() for f in fields], ensure_ascii=False),
                json.dumps(compiled, ensure_ascii=False),
                now,
                now,
            ),
        )
        created = con.execute(
            "SELECT * FROM kb_schema_drafts WHERE workspace_id = ?",
            (ws_id,),
        ).fetchone()
        assert created is not None
        return created

    def get_or_create_kb_schema_draft(self, workspace_id: str) -> KbSchemaDraftRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        ws = self.get_workspace(ws_id)
        self._ensure_workspace_bootstrapped(ws_id, seeded=ws.seeded)
        con = self._ro_connect()
        row = con.execute(
            "SELECT * FROM kb_schema_drafts WHERE workspace_id = ?",
            (ws_id,),
        ).fetchone()
        if row is not None:
            return self._row_to_kb_schema_draft(row)
        with self._tx(immediate=True) as wcon:
            row = self._ensure_draft_row_in_tx(wcon, ws_id)
            return self._row_to_kb_schema_draft(row)

    def update_kb_schema_draft(
        self,
        *,
        workspace_id: str,
        entity_name_zh: str,
        fields: list[KbSchemaField],
    ) -> KbSchemaDraftRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)
        seen_keys: set[str] = set()
        for fld in fields:
            if fld.key in seen_keys:
                raise StoreValidationError(
                    "duplicate_schema_field_key",
                    f"JSON 字段键名重复：{fld.key!r}。",
                )
            seen_keys.add(fld.key)

        compiled, new_sha = _compile_kb_json_schema(ws_id, entity_name_zh.strip(), fields)
        now = utc_now_rfc3339()
        with self._tx(immediate=True) as con:
            cur = self._ensure_draft_row_in_tx(con, ws_id)
            new_version = int(cur["version"]) + 1
            con.execute(
                """
                UPDATE kb_schema_drafts
                SET version = ?,
                    schema_sha256 = ?,
                    status = 'draft',
                    entity_name_zh = ?,
                    fields_json = ?,
                    compiled_json_schema_json = ?,
                    pushed_sha256 = NULL,
                    pushed_note = '',
                    pushed_at = NULL,
                    updated_at = ?
                WHERE workspace_id = ? AND draft_id = ?
                """,
                (
                    new_version,
                    new_sha,
                    entity_name_zh.strip(),
                    json.dumps([f.model_dump() for f in fields], ensure_ascii=False),
                    json.dumps(compiled, ensure_ascii=False),
                    now,
                    ws_id,
                    cur["draft_id"],
                ),
            )
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            updated = con.execute(
                "SELECT * FROM kb_schema_drafts WHERE workspace_id = ? AND draft_id = ?",
                (ws_id, cur["draft_id"]),
            ).fetchone()
            assert updated is not None
            return self._row_to_kb_schema_draft(updated)

    def push_kb_schema_for_review(
        self,
        *,
        workspace_id: str,
        schema_sha256: str,
        note: str = "",
    ) -> KbSchemaDraftRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)
        now = utc_now_rfc3339()
        with self._tx(immediate=True) as con:
            cur = self._ensure_draft_row_in_tx(con, ws_id)
            if cur["schema_sha256"] != schema_sha256:
                raise StoreConflictError(
                    "kb_schema_hash_mismatch",
                    f"提交的 JSON 结构哈希与当前草案不一致（当前为 {cur['schema_sha256'][:12]}…），请刷新后重试。",
                )
            draft = self._row_to_kb_schema_draft(cur)
            if not any(f.selected for f in draft.fields):
                raise StoreValidationError(
                    "kb_schema_no_selected_fields",
                    "请至少勾选 1 个业务字段后再推送业务确认。",
                )
            if cur["status"] in ("business_confirmed", "merged") and cur["pushed_sha256"] == schema_sha256:
                return draft
            con.execute(
                """
                UPDATE kb_schema_drafts
                SET status = 'in_review',
                    pushed_sha256 = ?,
                    pushed_note = ?,
                    pushed_at = ?,
                    updated_at = ?
                WHERE workspace_id = ? AND draft_id = ?
                """,
                (schema_sha256, note.strip(), now, now, ws_id, cur["draft_id"]),
            )
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            updated = con.execute(
                "SELECT * FROM kb_schema_drafts WHERE workspace_id = ? AND draft_id = ?",
                (ws_id, cur["draft_id"]),
            ).fetchone()
            assert updated is not None
            return self._row_to_kb_schema_draft(updated)

    def _build_business_review_state_in_tx(
        self, con: sqlite3.Connection, ws_id: str, draft_row: sqlite3.Row
    ) -> KbBusinessReviewState:
        draft_id = draft_row["draft_id"]
        cur_version = int(draft_row["version"])
        cur_sha = draft_row["schema_sha256"]
        rows = con.execute(
            """
            SELECT * FROM kb_confirmations
            WHERE workspace_id = ? AND draft_id = ? AND signed_version = ? AND signed_schema_sha256 = ?
            ORDER BY confirmed_at ASC
            """,
            (ws_id, draft_id, cur_version, cur_sha),
        ).fetchall()
        confirmations = [self._row_to_kb_confirmation(r) for r in rows]
        approved_bus = {c.actor_bu for c in confirmations if c.decision == "approved"}
        pushed = bool(
            draft_row["pushed_sha256"] == cur_sha
            and draft_row["status"] in ("in_review", "business_confirmed", "merged")
        )
        return KbBusinessReviewState(
            pushed=pushed,
            pushed_sha256=draft_row["pushed_sha256"] if pushed else None,
            pushed_note=draft_row["pushed_note"] if pushed else "",
            pushed_at=draft_row["pushed_at"] if pushed else None,
            fin_confirmed=("fin_bu" in approved_bus and pushed),
            ecom_confirmed=("ecom_bu" in approved_bus and pushed),
            confirmations=confirmations,
        )

    def confirm_kb_schema_business(
        self,
        *,
        workspace_id: str,
        actor_bu: OperatingBuId,
        decision: KbConfirmDecision,
        version: int,
        schema_sha256: str,
        note: str = "",
    ) -> KbBusinessConfirmResponse:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)
        now = utc_now_rfc3339()

        with self._tx(immediate=True) as con:
            cur = self._ensure_draft_row_in_tx(con, ws_id)
            draft_id = cur["draft_id"]
            cur_version = int(cur["version"])
            cur_sha = cur["schema_sha256"]
            cur_status = cur["status"]

            if cur_status == "draft" or cur["pushed_sha256"] != cur_sha:
                raise StoreConflictError(
                    "kb_review_not_pushed",
                    "请先在第 4 步点击「保存并推送给业务确认」，锁定 JSON 结构哈希后再进行部门签字。",
                )
            if version != cur_version:
                raise StoreConflictError(
                    "kb_schema_version_conflict",
                    f"版本冲突：预期版本 v{cur_version}，收到 v{version}，请刷新后再确认。",
                )
            if schema_sha256 != cur_sha:
                raise StoreConflictError(
                    "kb_schema_hash_mismatch",
                    f"JSON 结构哈希不匹配（当前锁定 {cur_sha[:12]}…），无法签字。",
                )

            existing = con.execute(
                """
                SELECT * FROM kb_confirmations
                WHERE workspace_id = ? AND draft_id = ? AND actor_bu = ?
                  AND signed_version = ? AND signed_schema_sha256 = ?
                """,
                (ws_id, draft_id, actor_bu, cur_version, cur_sha),
            ).fetchone()
            if existing is not None:
                existing_rec = self._row_to_kb_confirmation(existing)
                if existing_rec.decision == decision:
                    draft_obj = self._row_to_kb_schema_draft(cur)
                    review_state = self._build_business_review_state_in_tx(con, ws_id, cur)
                    return KbBusinessConfirmResponse(
                        confirmation=existing_rec,
                        schema_draft=draft_obj,
                        business_review=review_state,
                        final_approval_unlocked=(draft_obj.status in ("business_confirmed", "merged")),
                        idempotent_replay=True,
                    )
                raise StoreConflictError(
                    "kb_confirmation_already_recorded",
                    f"{actor_bu} 已对 v{cur_version} 记录了 {existing_rec.decision} 决定，不可覆盖。",
                )

            if cur_status == "merged":
                raise StoreConflictError(
                    "kb_already_merged",
                    "当前版本已正式终审入库，如需变更请先在第 4 步编辑生成新版本。",
                )

            conf_id = f"kbc_{actor_bu}_{uuid4().hex[:10]}"
            receipt_hmac = self._compute_kb_confirm_hmac(
                workspace_id=ws_id,
                draft_id=draft_id,
                actor_bu=actor_bu,
                decision=decision,
                version=cur_version,
                schema_sha256=cur_sha,
                confirmed_at=now,
            )
            con.execute(
                """
                INSERT INTO kb_confirmations
                    (confirmation_id, workspace_id, draft_id, actor_bu, actor_mode, decision,
                     signed_version, signed_schema_sha256, note, receipt_hmac_sha256, confirmed_at)
                VALUES (?, ?, ?, ?, 'local-simulated-bu-actor', ?, ?, ?, ?, ?, ?)
                """,
                (
                    conf_id,
                    ws_id,
                    draft_id,
                    actor_bu,
                    decision,
                    cur_version,
                    cur_sha,
                    note.strip(),
                    receipt_hmac,
                    now,
                ),
            )

            if decision == "rejected":
                con.execute(
                    """
                    UPDATE kb_schema_drafts
                    SET status = 'draft', pushed_sha256 = NULL, pushed_note = '', pushed_at = NULL, updated_at = ?
                    WHERE workspace_id = ? AND draft_id = ?
                    """,
                    (now, ws_id, draft_id),
                )
            else:
                approved_rows = con.execute(
                    """
                    SELECT DISTINCT actor_bu FROM kb_confirmations
                    WHERE workspace_id = ? AND draft_id = ?
                      AND signed_version = ? AND signed_schema_sha256 = ?
                      AND decision = 'approved'
                    """,
                    (ws_id, draft_id, cur_version, cur_sha),
                ).fetchall()
                approved_bus = {r["actor_bu"] for r in approved_rows}
                if {"fin_bu", "ecom_bu"}.issubset(approved_bus):
                    con.execute(
                        """
                        UPDATE kb_schema_drafts
                        SET status = 'business_confirmed', updated_at = ?
                        WHERE workspace_id = ? AND draft_id = ?
                        """,
                        (now, ws_id, draft_id),
                    )

            self._bump_workspace_revision_in_tx(con, ws_id, now)
            updated_row = con.execute(
                "SELECT * FROM kb_schema_drafts WHERE workspace_id = ? AND draft_id = ?",
                (ws_id, draft_id),
            ).fetchone()
            conf_row = con.execute(
                "SELECT * FROM kb_confirmations WHERE workspace_id = ? AND confirmation_id = ?",
                (ws_id, conf_id),
            ).fetchone()
            assert updated_row is not None and conf_row is not None
            draft_obj = self._row_to_kb_schema_draft(updated_row)
            review_state = self._build_business_review_state_in_tx(con, ws_id, updated_row)
            return KbBusinessConfirmResponse(
                confirmation=self._row_to_kb_confirmation(conf_row),
                schema_draft=draft_obj,
                business_review=review_state,
                final_approval_unlocked=(draft_obj.status == "business_confirmed"),
                idempotent_replay=False,
            )

    def super_admin_quick_confirm_kb(
        self,
        *,
        workspace_id: str,
        version: int,
        schema_sha256: str,
        approver_name: str,
        note: str = "",
    ) -> KbSuperAdminQuickConfirmResponse:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)
        approver_clean = approver_name.strip()
        if not approver_clean:
            raise StoreValidationError("invalid_approver_name", "approver_name 不能为空。")
        now = utc_now_rfc3339()

        with self._tx(immediate=True) as con:
            cur = self._ensure_draft_row_in_tx(con, ws_id)
            draft_id = str(cur["draft_id"])
            cur_version = int(cur["version"])
            cur_sha = str(cur["schema_sha256"])
            cur_status = str(cur["status"])

            if version != cur_version:
                raise StoreConflictError(
                    "kb_schema_version_conflict",
                    f"版本冲突：预期版本 v{cur_version}，收到 v{version}，请刷新后再确认。",
                )
            if schema_sha256 != cur_sha:
                raise StoreConflictError(
                    "kb_schema_hash_mismatch",
                    f"JSON 结构哈希不匹配（当前锁定 {cur_sha[:12]}…），无法执行超管代签。",
                )

            if cur_status == "business_confirmed":
                prior_rcpt = con.execute(
                    """
                    SELECT * FROM policy_audit_receipts
                    WHERE workspace_id = ? AND tool_name = 'kb_super_admin_quick_confirm'
                      AND dataset_sha256 = ?
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    (ws_id, cur_sha),
                ).fetchone()
                if prior_rcpt is not None:
                    review_state = self._build_business_review_state_in_tx(con, ws_id, cur)
                    audit_obj = PolicyAuditReceipt(
                        receipt_id=prior_rcpt["receipt_id"],
                        workspace_id=prior_rcpt["workspace_id"],
                        bu_id=prior_rcpt["bu_id"],
                        actor_role=prior_rcpt["actor_role"],
                        tool_name=prior_rcpt["tool_name"],
                        target_resource=prior_rcpt["target_resource"],
                        requested_tier=prior_rcpt["requested_tier"],
                        decision=prior_rcpt["decision"],
                        reason_code=prior_rcpt["reason_code"],
                        detail=prior_rcpt["detail"],
                        dataset_sha256=prior_rcpt["dataset_sha256"],
                        created_at=prior_rcpt["created_at"],
                    )
                    return KbSuperAdminQuickConfirmResponse(
                        confirmations=review_state.confirmations,
                        schema_draft=self._row_to_kb_schema_draft(cur),
                        business_review=review_state,
                        final_approval_unlocked=True,
                        audit_receipt=audit_obj,
                        idempotent_replay=True,
                    )

            if cur_status != "in_review" or cur["pushed_sha256"] != cur_sha:
                raise StoreConflictError(
                    "kb_draft_not_in_review",
                    "当前草案不处于「待业务确认（in_review）」状态，请先在第 4 步锁定并推送至第 5 步。",
                )

            proxy_note = (
                f"[超管演示代签 · {approver_clean}] {note.strip()}"
                if note.strip()
                else f"[超管演示代签 · {approver_clean}] 本地演示超管代签完成财务部与电商部双边业务确认"
            )

            for bu_id in ("fin_bu", "ecom_bu"):
                typed_bu: OperatingBuId = bu_id
                existing = con.execute(
                    """
                    SELECT * FROM kb_confirmations
                    WHERE workspace_id = ? AND draft_id = ? AND actor_bu = ?
                      AND signed_version = ? AND signed_schema_sha256 = ?
                    """,
                    (ws_id, draft_id, typed_bu, cur_version, cur_sha),
                ).fetchone()
                if existing is not None:
                    if existing["decision"] != "approved":
                        raise StoreConflictError(
                            "kb_confirmation_already_recorded",
                            f"{typed_bu} 已对 v{cur_version} 记录了 {existing['decision']} 决定，不可覆盖。",
                        )
                    continue
                conf_id = f"kbc_{typed_bu}_{uuid4().hex[:10]}"
                receipt_hmac = self._compute_kb_confirm_hmac(
                    workspace_id=ws_id,
                    draft_id=draft_id,
                    actor_bu=typed_bu,
                    decision="approved",
                    version=cur_version,
                    schema_sha256=cur_sha,
                    confirmed_at=now,
                )
                con.execute(
                    """
                    INSERT INTO kb_confirmations
                        (confirmation_id, workspace_id, draft_id, actor_bu, actor_mode, decision,
                         signed_version, signed_schema_sha256, note, receipt_hmac_sha256, confirmed_at)
                    VALUES (?, ?, ?, ?, 'local-simulated-bu-actor', 'approved', ?, ?, ?, ?, ?)
                    """,
                    (
                        conf_id,
                        ws_id,
                        draft_id,
                        typed_bu,
                        cur_version,
                        cur_sha,
                        proxy_note,
                        receipt_hmac,
                        now,
                    ),
                )

            con.execute(
                """
                UPDATE kb_schema_drafts
                SET status = 'business_confirmed', updated_at = ?
                WHERE workspace_id = ? AND draft_id = ?
                """,
                (now, ws_id, draft_id),
            )

            audit_receipt = PolicyAuditReceipt(
                receipt_id=f"aud_{uuid4().hex[:14]}",
                workspace_id=ws_id,
                bu_id="federation_mediator",
                actor_role="super_admin",
                tool_name="kb_super_admin_quick_confirm",
                target_resource=f"kb_draft:{draft_id}",
                requested_tier="SHARED_CONTRACT",
                decision="allow",
                reason_code="super_admin_demo_dual_confirm_proxy",
                detail=(
                    f"本地演示超管（{approver_clean}）一键代签完成财务部与电商部双边业务确认"
                    f"（v{cur_version} · {cur_sha[:12]}…），第 6 步高权限终审闸门已解锁。"
                ),
                dataset_sha256=cur_sha,
                created_at=now,
            )
            con.execute(
                """
                INSERT INTO policy_audit_receipts
                    (receipt_id, workspace_id, bu_id, actor_role, tool_name, target_resource,
                     requested_tier, decision, reason_code, detail, dataset_sha256, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    audit_receipt.receipt_id,
                    audit_receipt.workspace_id,
                    audit_receipt.bu_id,
                    audit_receipt.actor_role,
                    audit_receipt.tool_name,
                    audit_receipt.target_resource,
                    audit_receipt.requested_tier,
                    audit_receipt.decision,
                    audit_receipt.reason_code,
                    audit_receipt.detail,
                    audit_receipt.dataset_sha256,
                    audit_receipt.created_at,
                ),
            )

            self._bump_workspace_revision_in_tx(con, ws_id, now)
            updated_row = con.execute(
                "SELECT * FROM kb_schema_drafts WHERE workspace_id = ? AND draft_id = ?",
                (ws_id, draft_id),
            ).fetchone()
            assert updated_row is not None
            draft_obj = self._row_to_kb_schema_draft(updated_row)
            review_state = self._build_business_review_state_in_tx(con, ws_id, updated_row)
            return KbSuperAdminQuickConfirmResponse(
                confirmations=review_state.confirmations,
                schema_draft=draft_obj,
                business_review=review_state,
                final_approval_unlocked=True,
                audit_receipt=audit_receipt,
                idempotent_replay=False,
            )

    def final_approve_kb_merge(
        self,
        *,
        workspace_id: str,
        actor_role: str,
        approver_name: str,
        version: int,
        schema_sha256: str,
        note: str = "",
    ) -> KbFinalApproveResponse:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)
        if actor_role != "kb_admin":
            raise StoreValidationError(
                "kb_admin_privilege_required",
                "需要高权限知识库管理员角色 (kb_admin) 才能执行正式入库终审。",
            )
        now = utc_now_rfc3339()

        with self._tx(immediate=True) as con:
            cur = self._ensure_draft_row_in_tx(con, ws_id)
            draft_id = cur["draft_id"]
            cur_version = int(cur["version"])
            cur_sha = cur["schema_sha256"]
            cur_status = cur["status"]

            # Idempotent replay if this exact (version, schema_sha256) was already merged
            existing_entry = con.execute(
                """
                SELECT * FROM knowledge_base_entries
                WHERE workspace_id = ? AND draft_id = ? AND schema_version = ? AND schema_sha256 = ?
                ORDER BY merged_at DESC
                LIMIT 1
                """,
                (ws_id, draft_id, version, schema_sha256),
            ).fetchone()
            if existing_entry is not None and cur_status == "merged":
                entry_obj = self._row_to_kb_entry(existing_entry)
                rcpt_row = con.execute(
                    "SELECT * FROM policy_audit_receipts WHERE receipt_id = ?",
                    (entry_obj.audit_receipt_id,),
                ).fetchone()
                assert rcpt_row is not None
                audit_obj = PolicyAuditReceipt(
                    receipt_id=rcpt_row["receipt_id"],
                    workspace_id=rcpt_row["workspace_id"],
                    bu_id=rcpt_row["bu_id"],
                    actor_role=rcpt_row["actor_role"],
                    tool_name=rcpt_row["tool_name"],
                    target_resource=rcpt_row["target_resource"],
                    requested_tier=rcpt_row["requested_tier"],
                    decision=rcpt_row["decision"],
                    reason_code=rcpt_row["reason_code"],
                    detail=rcpt_row["detail"],
                    dataset_sha256=rcpt_row["dataset_sha256"],
                    created_at=rcpt_row["created_at"],
                )
                return KbFinalApproveResponse(
                    entry=entry_obj,
                    schema_draft=self._row_to_kb_schema_draft(cur),
                    audit_receipt=audit_obj,
                    idempotent_replay=True,
                )

            if version != cur_version:
                raise StoreConflictError(
                    "kb_schema_version_conflict",
                    f"终审版本冲突：当前草案版本为 v{cur_version}，收到 v{version}。",
                )
            if schema_sha256 != cur_sha:
                raise StoreConflictError(
                    "kb_schema_hash_mismatch",
                    f"终审结构哈希不匹配：当前锁定为 {cur_sha[:12]}…，拒绝入库。",
                )
            if cur_status != "business_confirmed":
                raise StoreConflictError(
                    "kb_business_confirmation_incomplete",
                    "双部门业务确认尚未全部完成（必须同时获得财务部与电商部对当前哈希的确认），终审闸门已自动拦截。",
                )

            conf_rows = con.execute(
                """
                SELECT * FROM kb_confirmations
                WHERE workspace_id = ? AND draft_id = ?
                  AND signed_version = ? AND signed_schema_sha256 = ?
                  AND decision = 'approved'
                ORDER BY confirmed_at ASC
                """,
                (ws_id, draft_id, cur_version, cur_sha),
            ).fetchall()
            confirmers = [self._row_to_kb_confirmation(r) for r in conf_rows]
            confirmed_bus = {c.actor_bu for c in confirmers}
            if not {"fin_bu", "ecom_bu"}.issubset(confirmed_bus):
                raise StoreConflictError(
                    "kb_business_confirmation_incomplete",
                    "缺少财务部或电商部对当前版本的有效确认回执，终审已拒绝。",
                )

            draft_obj = self._row_to_kb_schema_draft(cur)
            target_canonical = _canonical_kb_model_name(draft_obj.entity_name_zh)

            all_ws_entries = con.execute(
                """
                SELECT entry_id, title_zh, status
                FROM knowledge_base_entries
                WHERE workspace_id = ?
                """,
                (ws_id,),
            ).fetchall()
            non_baseline_cnt = sum(
                1 for r in all_ws_entries if not str(r["entry_id"]).startswith("kbe_baseline_")
            )
            same_logical_cnt = sum(
                1
                for r in all_ws_entries
                if _canonical_kb_model_name(str(r["title_zh"])) == target_canonical
            )
            minor_idx = max(non_baseline_cnt, same_logical_cnt)
            semver = f"v1.{minor_idx}.0"
            entry_id = f"kbe_{uuid4().hex[:12]}"

            # Single-Active Version Lifecycle: archive any prior active version of the same logical model
            for prev_row in all_ws_entries:
                if (
                    str(prev_row["status"]) == "active"
                    and _canonical_kb_model_name(str(prev_row["title_zh"])) == target_canonical
                ):
                    prev_id = str(prev_row["entry_id"])
                    con.execute(
                        """
                        UPDATE knowledge_base_entries
                        SET status = 'archived'
                        WHERE workspace_id = ? AND entry_id = ? AND status = 'active'
                        """,
                        (ws_id, prev_id),
                    )
                    con.execute(
                        "DELETE FROM kb_assets_fts WHERE workspace_id = ? AND doc_id = ?",
                        (ws_id, prev_id),
                    )

            contract_rows = con.execute(
                """
                SELECT payload_sha256 FROM semantic_contracts
                WHERE workspace_id = ?
                ORDER BY published_at DESC, contract_id DESC
                """,
                (ws_id,),
            ).fetchall()
            contract_sha: str | None = None
            if len(contract_rows) == 1:
                contract_sha = str(contract_rows[0]["payload_sha256"])
            elif len(contract_rows) > 1:
                contract_sha = canonical_sha256([str(r["payload_sha256"]) for r in contract_rows])

            selected_fields_list = [f for f in draft_obj.fields if f.selected]
            selected_count = len(selected_fields_list)
            canvas_tables = self._ensure_seeded_canvas_in_tx(con, ws_id)
            summary_zh = (
                note.strip()
                or f"基于 {len(canvas_tables)} 张关联数据源构建的企业统一知识库（{selected_count} 项核心字段，双边确认后经高权限终审生效）。"
            )
            audit_receipt = PolicyAuditReceipt(
                receipt_id=f"aud_{uuid4().hex[:14]}",
                workspace_id=ws_id,
                bu_id="federation_mediator",
                actor_role="kb_admin",
                tool_name="kb_final_approve",
                target_resource=f"kb_entry:{entry_id}",
                requested_tier="SHARED_CONTRACT",
                decision="allow",
                reason_code="kb_final_merge_approved",
                detail=(
                    f"高权限终审通过：{approver_name.strip()} 核验财务+电商双边确认后，"
                    f"正式合入企业知识库 {semver}（schema_sha256={cur_sha[:12]}…，字段数={selected_count}）。"
                ),
                dataset_sha256=cur_sha,
                created_at=now,
            )
            con.execute(
                """
                INSERT INTO policy_audit_receipts
                    (receipt_id, workspace_id, bu_id, actor_role, tool_name, target_resource,
                     requested_tier, decision, reason_code, detail, dataset_sha256, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    audit_receipt.receipt_id,
                    audit_receipt.workspace_id,
                    audit_receipt.bu_id,
                    audit_receipt.actor_role,
                    audit_receipt.tool_name,
                    audit_receipt.target_resource,
                    audit_receipt.requested_tier,
                    audit_receipt.decision,
                    audit_receipt.reason_code,
                    audit_receipt.detail,
                    audit_receipt.dataset_sha256,
                    audit_receipt.created_at,
                ),
            )
            con.execute(
                """
                INSERT INTO knowledge_base_entries
                    (entry_id, workspace_id, draft_id, version, title_zh, summary_zh,
                     source_tables_json, fields_json, status, schema_version,
                     schema_sha256, contract_sha256, compiled_json_schema_json, fields_count,
                     business_confirmers_json, approved_by, approver_role, approval_note,
                     audit_receipt_id, merged_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, ?, ?, ?, ?, 'kb_admin', ?, ?, ?)
                """,
                (
                    entry_id,
                    ws_id,
                    draft_id,
                    semver,
                    draft_obj.entity_name_zh,
                    summary_zh,
                    json.dumps(canvas_tables, ensure_ascii=False),
                    json.dumps([f.model_dump() for f in selected_fields_list], ensure_ascii=False),
                    cur_version,
                    cur_sha,
                    contract_sha,
                    cur["compiled_json_schema_json"],
                    selected_count,
                    json.dumps([c.model_dump() for c in confirmers], ensure_ascii=False),
                    approver_name.strip(),
                    note.strip(),
                    audit_receipt.receipt_id,
                    now,
                ),
            )
            con.execute(
                """
                UPDATE kb_schema_drafts
                SET status = 'merged', updated_at = ?
                WHERE workspace_id = ? AND draft_id = ?
                """,
                (now, ws_id, draft_id),
            )
            entry_row = con.execute(
                "SELECT * FROM knowledge_base_entries WHERE workspace_id = ? AND entry_id = ?",
                (ws_id, entry_id),
            ).fetchone()
            updated_draft = con.execute(
                "SELECT * FROM kb_schema_drafts WHERE workspace_id = ? AND draft_id = ?",
                (ws_id, draft_id),
            ).fetchone()
            assert entry_row is not None and updated_draft is not None
            published_entry = self._row_to_kb_entry(entry_row)
            self._upsert_kb_entry_fts_in_tx(con, published_entry)
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            return KbFinalApproveResponse(
                entry=published_entry,
                schema_draft=self._row_to_kb_schema_draft(updated_draft),
                audit_receipt=audit_receipt,
                idempotent_replay=False,
            )

    def list_kb_entries(self, workspace_id: str) -> list[KnowledgeBaseEntryRecord]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        ws = self.get_workspace(ws_id)
        self._ensure_workspace_bootstrapped(ws_id, seeded=ws.seeded)
        con = self._ro_connect()
        rows = con.execute(
            """
            SELECT * FROM knowledge_base_entries
            WHERE workspace_id = ?
            ORDER BY merged_at DESC, rowid DESC
            """,
            (ws_id,),
        ).fetchall()
        return [self._row_to_kb_entry(r) for r in rows]

    def get_workspace_canvas_tables(self, workspace_id: str) -> list[str]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        ws = self.get_workspace(ws_id)
        self._ensure_workspace_bootstrapped(ws_id, seeded=ws.seeded)
        con = self._ro_connect()
        row = con.execute(
            "SELECT tables_json FROM kb_workspace_canvas WHERE workspace_id = ?",
            (ws_id,),
        ).fetchone()
        if row is None:
            return []
        return [str(t) for t in json.loads(row["tables_json"] or "[]")]

    def update_workspace_canvas_tables(
        self,
        *,
        workspace_id: str,
        tables: list[str],
        source: str = "user_drag",
    ) -> KbCanvasTablesResponse:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)
        now = utc_now_rfc3339()

        with self._tx(immediate=True) as con:
            valid_tables: set[str] = {
                str(r["table_name"])
                for r in con.execute(
                    "SELECT table_name FROM source_tables WHERE workspace_id = ?",
                    (ws_id,),
                ).fetchall()
            }
            valid_tables.update(
                str(r["table_name"])
                for r in con.execute(
                    "SELECT table_name FROM uploaded_files WHERE workspace_id = ?",
                    (ws_id,),
                ).fetchall()
            )
            deduped: list[str] = []
            seen: set[str] = set()
            for raw_name in tables:
                cleaned = str(raw_name or "").strip()
                if not cleaned or cleaned not in valid_tables:
                    raise StoreValidationError(
                        "unknown_canvas_table",
                        f"工作区 {ws_id!r} 中不存在数据表 {raw_name!r}，无法加入知识库画布。",
                    )
                if cleaned not in seen:
                    seen.add(cleaned)
                    deduped.append(cleaned)

            con.execute(
                """
                INSERT INTO kb_workspace_canvas
                    (workspace_id, tables_json, updated_source, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(workspace_id) DO UPDATE SET
                    tables_json = excluded.tables_json,
                    updated_source = excluded.updated_source,
                    updated_at = excluded.updated_at
                """,
                (ws_id, json.dumps(deduped, ensure_ascii=False), source, now),
            )
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            return KbCanvasTablesResponse(
                workspace_id=ws_id,
                tables=deduped,
                updated_at=now,
            )

    def clone_kb_entry_to_draft(
        self,
        *,
        workspace_id: str,
        entry_id: str,
        entity_name_zh: str | None = None,
    ) -> KbCloneDraftResponse:
        ws_id = _validate_id(workspace_id, "workspace_id")
        ws = self.get_workspace(ws_id)
        now = utc_now_rfc3339()

        with self._tx(immediate=True) as con:
            if ws.seeded:
                self._ensure_baseline_kb_entries_in_tx(con, ws_id)
            row = con.execute(
                """
                SELECT * FROM knowledge_base_entries
                WHERE workspace_id = ? AND entry_id = ?
                """,
                (ws_id, entry_id),
            ).fetchone()
            if row is None:
                raise StoreNotFoundError(
                    "kb_entry_not_found",
                    f"工作区 {ws_id!r} 中未找到知识库条目 {entry_id!r}。",
                )
            entry = self._row_to_kb_entry(row)
            cloned_fields = [f.model_copy(update={"selected": True}) for f in entry.fields]
            if not cloned_fields:
                cloned_fields = _default_kb_schema_fields()

            target_title = (
                entity_name_zh.strip()
                if entity_name_zh and entity_name_zh.strip()
                else f"{entry.title_zh}（迭代修订版）"
            )
            compiled, new_sha = _compile_kb_json_schema(ws_id, target_title, cloned_fields)
            cur = self._ensure_draft_row_in_tx(con, ws_id)
            new_version = int(cur["version"]) + 1
            con.execute(
                """
                UPDATE kb_schema_drafts
                SET version = ?,
                    schema_sha256 = ?,
                    status = 'draft',
                    entity_name_zh = ?,
                    fields_json = ?,
                    compiled_json_schema_json = ?,
                    pushed_sha256 = NULL,
                    pushed_note = '',
                    pushed_at = NULL,
                    updated_at = ?
                WHERE workspace_id = ? AND draft_id = ?
                """,
                (
                    new_version,
                    new_sha,
                    target_title,
                    json.dumps([f.model_dump() for f in cloned_fields], ensure_ascii=False),
                    json.dumps(compiled, ensure_ascii=False),
                    now,
                    ws_id,
                    cur["draft_id"],
                ),
            )

            valid_tables: set[str] = {
                str(r["table_name"])
                for r in con.execute(
                    "SELECT table_name FROM source_tables WHERE workspace_id = ?",
                    (ws_id,),
                ).fetchall()
            }
            valid_tables.update(
                str(r["table_name"])
                for r in con.execute(
                    "SELECT table_name FROM uploaded_files WHERE workspace_id = ?",
                    (ws_id,),
                ).fetchall()
            )
            cloned_tables = [t for t in entry.source_tables if t in valid_tables]
            if cloned_tables:
                deduped_tables = list(dict.fromkeys(cloned_tables))
                con.execute(
                    """
                    INSERT INTO kb_workspace_canvas
                        (workspace_id, tables_json, updated_source, updated_at)
                    VALUES (?, ?, 'clone_draft', ?)
                    ON CONFLICT(workspace_id) DO UPDATE SET
                        tables_json = excluded.tables_json,
                        updated_source = excluded.updated_source,
                        updated_at = excluded.updated_at
                    """,
                    (ws_id, json.dumps(deduped_tables, ensure_ascii=False), now),
                )
                canvas_tables = deduped_tables
            else:
                canvas_tables = self._ensure_seeded_canvas_in_tx(con, ws_id)

            self._bump_workspace_revision_in_tx(con, ws_id, now)
            updated_draft_row = con.execute(
                "SELECT * FROM kb_schema_drafts WHERE workspace_id = ? AND draft_id = ?",
                (ws_id, cur["draft_id"]),
            ).fetchone()
            assert updated_draft_row is not None
            return KbCloneDraftResponse(
                cloned_from_entry_id=entry.entry_id,
                schema_draft=self._row_to_kb_schema_draft(updated_draft_row),
                selected_tables=canvas_tables,
            )

    def get_kb_pipeline_state(self, workspace_id: str) -> KbPipelineResponse:
        ws_id = _validate_id(workspace_id, "workspace_id")
        ws = self.get_workspace(ws_id)
        self._ensure_workspace_bootstrapped(ws_id, seeded=ws.seeded)
        con = self._ro_connect()
        canvas_row = con.execute(
            "SELECT tables_json FROM kb_workspace_canvas WHERE workspace_id = ?",
            (ws_id,),
        ).fetchone()
        selected_tables = (
            [str(t) for t in json.loads(canvas_row["tables_json"] or "[]")]
            if canvas_row is not None
            else []
        )
        draft_row = con.execute(
            "SELECT * FROM kb_schema_drafts WHERE workspace_id = ?",
            (ws_id,),
        ).fetchone()
        if draft_row is None:
            with self._tx(immediate=True) as wcon:
                draft_row = self._ensure_draft_row_in_tx(wcon, ws_id)
        draft = self._row_to_kb_schema_draft(draft_row)
        review_state = self._build_business_review_state_in_tx(con, ws_id, draft_row)

        upload_rows = con.execute(
            "SELECT * FROM uploaded_files WHERE workspace_id = ? ORDER BY created_at DESC",
            (ws_id,),
        ).fetchall()
        uploads = [self._row_to_uploaded_file(r) for r in upload_rows]

        conn_rows = con.execute(
            "SELECT * FROM db_connections WHERE workspace_id = ? ORDER BY created_at DESC",
            (ws_id,),
        ).fetchall()
        connections = [self._row_to_db_connection(r) for r in conn_rows]

        entry_rows = con.execute(
            "SELECT * FROM knowledge_base_entries WHERE workspace_id = ? ORDER BY merged_at DESC, rowid DESC",
            (ws_id,),
        ).fetchall()
        entries = [self._row_to_kb_entry(r) for r in entry_rows]

        preview_cnt_row = con.execute(
            """
            SELECT COUNT(*) AS cnt FROM policy_audit_receipts
            WHERE workspace_id = ? AND tool_name = 'kb_preview_source_sample'
            """,
            (ws_id,),
        ).fetchone()
        preview_done = bool(preview_cnt_row and int(preview_cnt_row["cnt"]) > 0)

        bu_map = {b.bu_id: b for b in ws.business_units}
        ecom_silver = bool(bu_map.get("ecom_bu") and bu_map["ecom_bu"].silver_compiled)
        fin_silver = bool(bu_map.get("fin_bu") and bu_map["fin_bu"].silver_compiled)
        silver_count = int(ecom_silver) + int(fin_silver)
        silver_ready = ecom_silver and fin_silver

        ingest_done = bool(ws.seeded or uploads or connections)
        step2_done = bool(preview_done or silver_count > 0)
        selected_fields = sum(1 for f in draft.fields if f.selected)
        latest_merged_entry = (
            next(
                (
                    e
                    for e in entries
                    if e.schema_sha256 == draft.schema_sha256
                    and not e.entry_id.startswith("kbe_baseline_")
                ),
                None,
            )
            or next(
                (e for e in entries if not e.entry_id.startswith("kbe_baseline_")),
                None,
            )
        )

        step1_status = "done" if ingest_done else "active"
        step2_status = "done" if step2_done else ("active" if ingest_done else "waiting")
        step3_status = (
            "done"
            if silver_ready
            else ("active" if ingest_done and (step2_done or silver_count > 0) else "waiting")
        )
        step4_status = (
            "done"
            if draft.status in ("in_review", "business_confirmed", "merged")
            else ("active" if silver_ready or draft.version > 1 else "waiting")
        )
        if draft.status in ("business_confirmed", "merged"):
            step5_status = "done"
        elif draft.status == "in_review":
            step5_status = "active"
        else:
            step5_status = "waiting"

        if draft.status == "merged" and latest_merged_entry is not None:
            step6_status = "done"
        elif draft.status == "business_confirmed":
            step6_status = "active"
        else:
            step6_status = "locked"

        if review_state.fin_confirmed and review_state.ecom_confirmed:
            step5_summary = "财务部与电商部已完成双边统一口径签字（2/2）"
        elif review_state.fin_confirmed:
            step5_summary = "1/2 已确认 · 财务部已签，等待电商部业务确认"
        elif review_state.ecom_confirmed:
            step5_summary = "1/2 已确认 · 电商部已签，等待财务部口径确认"
        elif review_state.pushed:
            step5_summary = "已推送至同工作区确认单，等待财务部与电商部双边签字（0/2）"
        else:
            step5_summary = "待第 4 步锁定 JSON 字段结构后推送业务双边确认"

        if latest_merged_entry is not None and draft.status == "merged":
            step6_summary = f"已正式入库 {latest_merged_entry.version} · 终审人：{latest_merged_entry.approved_by}"
        elif draft.status == "business_confirmed":
            step6_summary = "双边业务确认已达标，等待高权限管理员终审正式合入知识库"
        else:
            step6_summary = "需先完成双部门业务统一口径确认后解锁高权限终审闸门"

        steps = [
            KbPipelineStepRecord(
                step_id="1_ingest",
                index=1,
                title_zh="接入与上传",
                status=step1_status,  # type: ignore[arg-type]
                summary_zh=(
                    f"已接入 {ws.table_count} 张演示表（{ws.total_rows:,} 行）、"
                    f"{len(uploads)} 份上传文件、{len(connections)} 个只读数据库"
                ),
            ),
            KbPipelineStepRecord(
                step_id="2_preview",
                index=2,
                title_zh="原库预览",
                status=step2_status,  # type: ignore[arg-type]
                summary_zh=(
                    "已完成受权限网关保护的原库真实样本与脏数据排查"
                    if step2_done
                    else "支持切换部门视角预览前 10 行真实数据并高亮脏字段与 403 边界"
                ),
            ),
            KbPipelineStepRecord(
                step_id="3_cleanse",
                index=3,
                title_zh="清洗重处理",
                status=step3_status,  # type: ignore[arg-type]
                summary_zh=(
                    "电商部与财务部只读清洗视图均已就绪（源库零写入）"
                    if silver_ready
                    else f"只读清洗进度：{silver_count}/2 个部门已编译标准视图"
                ),
            ),
            KbPipelineStepRecord(
                step_id="4_schema",
                index=4,
                title_zh="JSON设计",
                status=step4_status,  # type: ignore[arg-type]
                summary_zh=f"v{draft.version} · 已选 {selected_fields}/{len(draft.fields)} 个核心字段 · 指纹 {draft.schema_sha256[:10]}…",
            ),
            KbPipelineStepRecord(
                step_id="5_business_confirm",
                index=5,
                title_zh="业务确认",
                status=step5_status,  # type: ignore[arg-type]
                summary_zh=step5_summary,
            ),
            KbPipelineStepRecord(
                step_id="6_final_approve",
                index=6,
                title_zh="终审入库",
                status=step6_status,  # type: ignore[arg-type]
                summary_zh=step6_summary,
            ),
        ]

        final_approval = KbFinalApprovalState(
            unlocked=(draft.status == "business_confirmed"),
            approved=(draft.status == "merged" and latest_merged_entry is not None),
            approved_by=latest_merged_entry.approved_by if latest_merged_entry is not None else None,
            approved_at=latest_merged_entry.merged_at if latest_merged_entry is not None else None,
            approved_sha256=latest_merged_entry.schema_sha256 if latest_merged_entry is not None else None,
            entry_id=latest_merged_entry.entry_id if latest_merged_entry is not None else None,
            silver_ready=silver_ready,
            schema_locked=review_state.pushed,
            business_confirmed=(draft.status in ("business_confirmed", "merged")),
        )

        return KbPipelineResponse(
            workspace_id=ws_id,
            steps=steps,
            uploads=uploads,
            connections=connections,
            schema_draft=draft,
            business_review=review_state,
            final_approval=final_approval,
            kb_entries=entries,
            selected_tables=selected_tables,
        )

    # -----------------------------------------------------------------------
    # Enterprise Organization, Departments, Personas & Elevation Grants
    # -----------------------------------------------------------------------

    def _ensure_org_baseline_in_tx(self, con: sqlite3.Connection, ws_id: str) -> None:
        now = utc_now_rfc3339()
        for dept in _BASELINE_ORG_DEPARTMENTS:
            con.execute(
                """
                INSERT OR IGNORE INTO org_departments
                    (workspace_id, dept_id, slug, name_zh, owner_name, dsh_bu_scope,
                     accent_color, description_zh, is_builtin, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    ws_id,
                    dept["dept_id"],
                    dept["slug"],
                    dept["name_zh"],
                    dept["owner_name"],
                    dept["dsh_bu_scope"],
                    dept["accent_color"],
                    dept["description_zh"],
                    now,
                ),
            )
        for persona in _BASELINE_ORG_PERSONAS:
            con.execute(
                """
                INSERT OR IGNORE INTO org_personas
                    (workspace_id, persona_id, display_name, title_zh, dept_id, actor_bu,
                     actor_role, scope_summary_zh, is_default, is_builtin, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    ws_id,
                    persona["persona_id"],
                    persona["display_name"],
                    persona["title_zh"],
                    persona["dept_id"],
                    persona["actor_bu"],
                    persona["actor_role"],
                    persona["scope_summary_zh"],
                    1 if persona["is_default"] else 0,
                    now,
                ),
            )

    def _row_to_org_grant(self, row: sqlite3.Row) -> OrgAccessGrantRecord:
        return OrgAccessGrantRecord(
            grant_id=row["grant_id"],
            workspace_id=row["workspace_id"],
            target_table=row["target_table"],
            grantee_bu=row["grantee_bu"],
            granted_by=row["granted_by"],
            reason_zh=row["reason_zh"],
            status=row["status"],
            created_at=row["created_at"],
            revoked_at=row["revoked_at"],
        )

    def _row_to_org_persona(self, row: sqlite3.Row) -> OrgPersonaRecord:
        return OrgPersonaRecord(
            persona_id=row["persona_id"],
            workspace_id=row["workspace_id"],
            display_name=row["display_name"],
            title_zh=row["title_zh"],
            dept_id=row["dept_id"],
            actor_bu=row["actor_bu"],
            actor_role=row["actor_role"],
            scope_summary_zh=row["scope_summary_zh"],
            is_default=bool(row["is_default"]),
            is_builtin=bool(row["is_builtin"]),
            created_at=row["created_at"],
        )

    def _compute_dept_metrics_in_tx(
        self,
        con: sqlite3.Connection,
        ws_id: str,
    ) -> tuple[dict[str, int], dict[str, int]]:
        src_rows = con.execute(
            "SELECT bu_id, table_name FROM source_tables WHERE workspace_id = ?",
            (ws_id,),
        ).fetchall()
        upl_rows = con.execute(
            "SELECT bu_id, table_name FROM uploaded_files WHERE workspace_id = ?",
            (ws_id,),
        ).fetchall()
        owner_by_table: dict[str, str] = {}
        table_counts: dict[str, int] = {"fin_bu": 0, "ecom_bu": 0, "federation_mediator": 0}
        seen_tables: set[str] = set()
        for r in list(src_rows) + list(upl_rows):
            tname = str(r["table_name"])
            if tname in seen_tables:
                continue
            seen_tables.add(tname)
            bu = str(r["bu_id"])
            owner_by_table[tname] = bu
            if bu in ("fin_bu", "ecom_bu"):
                table_counts[bu] += 1
        table_counts["federation_mediator"] = len(seen_tables)

        kb_rows = con.execute(
            "SELECT source_tables_json, status FROM knowledge_base_entries WHERE workspace_id = ?",
            (ws_id,),
        ).fetchall()
        active_kbs = [r for r in kb_rows if str(r["status"]) == "active"]
        kb_counts: dict[str, int] = {
            "fin_bu": 0,
            "ecom_bu": 0,
            "federation_mediator": len(active_kbs),
        }
        for kb in active_kbs:
            try:
                src_tables = json.loads(kb["source_tables_json"] or "[]")
            except Exception:
                src_tables = []
            owners = {owner_by_table.get(str(t)) for t in src_tables}
            if "fin_bu" in owners or not owners:
                kb_counts["fin_bu"] += 1
            if "ecom_bu" in owners or not owners:
                kb_counts["ecom_bu"] += 1
        return table_counts, kb_counts

    def build_org_overview(
        self,
        workspace_id: str,
        *,
        process_status_by_bu: dict[str, tuple[OrgProcessStatus, int | None]] | None = None,
    ) -> OrgOverviewResponse:
        ws_id = _validate_id(workspace_id, "workspace_id")
        proc_map = process_status_by_bu or {}
        con = self._ro_connect()
        ws_row = con.execute(
            "SELECT workspace_id, enterprise_name, seeded FROM workspaces WHERE workspace_id = ?",
            (ws_id,),
        ).fetchone()
        if ws_row is None:
            raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
        self._ensure_workspace_bootstrapped(ws_id, seeded=bool(ws_row["seeded"]))

        table_counts, kb_counts = self._compute_dept_metrics_in_tx(con, ws_id)
        dept_rows = con.execute(
            """
            SELECT * FROM org_departments
            WHERE workspace_id = ?
            ORDER BY
                CASE dept_id
                    WHEN 'federation_mediator' THEN 0
                    WHEN 'fin_bu' THEN 1
                    WHEN 'ecom_bu' THEN 2
                    ELSE 3
                END,
                created_at ASC
            """,
            (ws_id,),
        ).fetchall()
        departments: list[OrgDepartmentRecord] = []
        for d in dept_rows:
            scope = str(d["dsh_bu_scope"])
            proc_status, proc_pid = proc_map.get(scope, ("stopped", None))
            departments.append(
                OrgDepartmentRecord(
                    dept_id=d["dept_id"],
                    workspace_id=d["workspace_id"],
                    slug=d["slug"],
                    name_zh=d["name_zh"],
                    owner_name=d["owner_name"],
                    dsh_bu_scope=scope,  # type: ignore[arg-type]
                    accent_color=d["accent_color"],
                    description_zh=d["description_zh"],
                    is_builtin=bool(d["is_builtin"]),
                    table_count=table_counts.get(scope, 0),
                    kb_count=kb_counts.get(scope, 0),
                    process_status=proc_status,
                    process_pid=proc_pid,
                    created_at=d["created_at"],
                )
            )

        persona_rows = con.execute(
            """
            SELECT * FROM org_personas
            WHERE workspace_id = ?
            ORDER BY
                is_default DESC,
                CASE persona_id
                    WHEN 'persona_super_admin' THEN 0
                    WHEN 'persona_fed_officer' THEN 1
                    WHEN 'persona_fin_bp' THEN 2
                    WHEN 'persona_ecom_ops' THEN 3
                    ELSE 4
                END,
                created_at ASC
            """,
            (ws_id,),
        ).fetchall()
        personas = [self._row_to_org_persona(p) for p in persona_rows]

        grant_rows = con.execute(
            """
            SELECT * FROM org_access_grants
            WHERE workspace_id = ?
            ORDER BY CASE status WHEN 'active' THEN 0 ELSE 1 END, created_at DESC, grant_id DESC
            """,
            (ws_id,),
        ).fetchall()
        grants = [self._row_to_org_grant(g) for g in grant_rows]
        active_grant_index: dict[tuple[str, str], OrgAccessGrantRecord] = {}
        for g in grants:
            if g.status == "active" and (g.target_table, g.grantee_bu) not in active_grant_index:
                active_grant_index[(g.target_table, g.grantee_bu)] = g

        src_rows = con.execute(
            """
            SELECT table_name, bu_id, access_tier, row_count
            FROM source_tables
            WHERE workspace_id = ?
            ORDER BY bu_id ASC, table_name ASC
            """,
            (ws_id,),
        ).fetchall()
        upl_rows = con.execute(
            """
            SELECT table_name, bu_id, access_tier, row_count
            FROM uploaded_files
            WHERE workspace_id = ?
            ORDER BY created_at DESC, table_name ASC
            """,
            (ws_id,),
        ).fetchall()

        def _cell_for(
            table_name: str,
            owner_bu: str,
            tier: AccessTier,
            bu: BuId,
        ) -> OrgPermissionCell:
            if bu == owner_bu:
                return OrgPermissionCell(
                    effect="owner",
                    label_zh="归属只读",
                    grant_id=None,
                    can_grant=False,
                )
            if tier == "SHARED_CONTRACT":
                return OrgPermissionCell(
                    effect="shared",
                    label_zh="共享口径可读",
                    grant_id=None,
                    can_grant=False,
                )
            if tier == "BOUNDARY_AGGREGATE":
                return OrgPermissionCell(
                    effect="aggregate",
                    label_zh="仅聚合可见 (k≥10)",
                    grant_id=None,
                    can_grant=False,
                )
            if tier == "ELEVATION_GATED":
                grant = active_grant_index.get((table_name, bu))
                if grant is not None:
                    return OrgPermissionCell(
                        effect="elevated",
                        label_zh="已审批脱敏可见",
                        grant_id=grant.grant_id,
                        can_grant=False,
                    )
                return OrgPermissionCell(
                    effect="denied",
                    label_zh="需审批提权 (403)",
                    grant_id=None,
                    can_grant=True,
                )
            return OrgPermissionCell(
                effect="denied",
                label_zh="物理隔离 403",
                grant_id=None,
                can_grant=False,
            )

        seen_tables: set[str] = set()
        matrix: list[OrgPermissionMatrixRow] = []
        for asset in list(src_rows) + list(upl_rows):
            tname = str(asset["table_name"])
            if tname in seen_tables:
                continue
            seen_tables.add(tname)
            owner_bu = str(asset["bu_id"])
            tier: AccessTier = asset["access_tier"]
            matrix.append(
                OrgPermissionMatrixRow(
                    table_name=tname,
                    owner_bu=owner_bu,
                    access_tier=tier,
                    row_count=int(asset["row_count"]),
                    access_by_bu=OrgPermissionByBu(
                        fin_bu=_cell_for(tname, owner_bu, tier, "fin_bu"),
                        ecom_bu=_cell_for(tname, owner_bu, tier, "ecom_bu"),
                        federation_mediator=_cell_for(tname, owner_bu, tier, "federation_mediator"),
                        super_admin=OrgPermissionCell(
                            effect="super_admin_masked",
                            label_zh="超管脱敏预览",
                            grant_id=None,
                            can_grant=False,
                        ),
                    ),
                )
            )

        return OrgOverviewResponse(
            workspace_id=ws_id,
            enterprise_name=str(ws_row["enterprise_name"]),
            departments=departments,
            personas=personas,
            grants=grants,
            permission_matrix=matrix,
        )

    def create_org_department(
        self,
        workspace_id: str,
        *,
        name_zh: str,
        owner_name: str,
        dsh_bu_scope: BuId = "federation_mediator",
        accent_color: str = "#14B8A6",
        description_zh: str = "",
        process_status_by_bu: dict[str, tuple[OrgProcessStatus, int | None]] | None = None,
    ) -> OrgDepartmentRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        now = utc_now_rfc3339()
        digest = canonical_sha256(
            {"ws": ws_id, "name_zh": name_zh.strip(), "nonce": uuid4().hex[:8]}
        )[:10]
        dept_id = f"dept_{digest}"
        slug = f"dept-{digest}"
        proc_map = process_status_by_bu or {}
        with self._tx(immediate=True) as con:
            ws_row = con.execute(
                "SELECT workspace_id FROM workspaces WHERE workspace_id = ?",
                (ws_id,),
            ).fetchone()
            if ws_row is None:
                raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
            self._ensure_org_baseline_in_tx(con, ws_id)
            con.execute(
                """
                INSERT INTO org_departments
                    (workspace_id, dept_id, slug, name_zh, owner_name, dsh_bu_scope,
                     accent_color, description_zh, is_builtin, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (
                    ws_id,
                    dept_id,
                    slug,
                    name_zh.strip(),
                    owner_name.strip(),
                    dsh_bu_scope,
                    accent_color.strip(),
                    description_zh.strip(),
                    now,
                ),
            )
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            table_counts, kb_counts = self._compute_dept_metrics_in_tx(con, ws_id)
            proc_status, proc_pid = proc_map.get(dsh_bu_scope, ("stopped", None))
            return OrgDepartmentRecord(
                dept_id=dept_id,
                workspace_id=ws_id,
                slug=slug,
                name_zh=name_zh.strip(),
                owner_name=owner_name.strip(),
                dsh_bu_scope=dsh_bu_scope,
                accent_color=accent_color.strip(),
                description_zh=description_zh.strip(),
                is_builtin=False,
                table_count=table_counts.get(dsh_bu_scope, 0),
                kb_count=kb_counts.get(dsh_bu_scope, 0),
                process_status=proc_status,
                process_pid=proc_pid,
                created_at=now,
            )

    def create_org_persona(
        self,
        workspace_id: str,
        *,
        display_name: str,
        title_zh: str,
        dept_id: str,
        actor_role: OrgCreatePersonaRole = "bu_analyst",
    ) -> OrgPersonaRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        now = utc_now_rfc3339()
        persona_id = f"persona_{uuid4().hex[:10]}"
        with self._tx(immediate=True) as con:
            ws_row = con.execute(
                "SELECT workspace_id FROM workspaces WHERE workspace_id = ?",
                (ws_id,),
            ).fetchone()
            if ws_row is None:
                raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
            self._ensure_org_baseline_in_tx(con, ws_id)
            dept_row = con.execute(
                "SELECT * FROM org_departments WHERE workspace_id = ? AND dept_id = ?",
                (ws_id, dept_id.strip()),
            ).fetchone()
            if dept_row is None:
                raise StoreNotFoundError("department_not_found", f"Department {dept_id!r} not found.")
            actor_bu: BuId = dept_row["dsh_bu_scope"]
            dept_name = str(dept_row["name_zh"])
            if actor_role == "kb_admin":
                scope_summary = f"{dept_name} · 知识库终审与跨部门治理权"
            elif actor_role == "federation_mediator":
                scope_summary = f"{dept_name} · 共享口径与聚合视图 · 原表严格 403 隔离"
            elif actor_bu == "fin_bu":
                scope_summary = f"{dept_name} · 财务表只读 + 财务签字 · 电商原表 403"
            elif actor_bu == "ecom_bu":
                scope_summary = f"{dept_name} · 电商表只读 + 电商签字 · 财务原表 403"
            else:
                scope_summary = f"{dept_name} · 共享口径与聚合视图只读 · 私密原表 403"
            con.execute(
                """
                INSERT INTO org_personas
                    (workspace_id, persona_id, display_name, title_zh, dept_id, actor_bu,
                     actor_role, scope_summary_zh, is_default, is_builtin, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?)
                """,
                (
                    ws_id,
                    persona_id,
                    display_name.strip(),
                    title_zh.strip(),
                    str(dept_row["dept_id"]),
                    actor_bu,
                    actor_role,
                    scope_summary,
                    now,
                ),
            )
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            row = con.execute(
                "SELECT * FROM org_personas WHERE workspace_id = ? AND persona_id = ?",
                (ws_id, persona_id),
            ).fetchone()
            assert row is not None
            return self._row_to_org_persona(row)

    def create_org_access_grant(
        self,
        workspace_id: str,
        *,
        target_table: str,
        grantee_bu: BuId,
        granted_by: str,
        reason_zh: str = "",
    ) -> tuple[OrgAccessGrantRecord, bool]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        now = utc_now_rfc3339()
        with self._tx(immediate=True) as con:
            existing = con.execute(
                """
                SELECT * FROM org_access_grants
                WHERE workspace_id = ? AND target_table = ? AND grantee_bu = ? AND status = 'active'
                ORDER BY created_at DESC LIMIT 1
                """,
                (ws_id, target_table, grantee_bu),
            ).fetchone()
            if existing is not None:
                return self._row_to_org_grant(existing), False
            grant_id = f"grt_{uuid4().hex[:12]}"
            con.execute(
                """
                INSERT INTO org_access_grants
                    (workspace_id, grant_id, target_table, grantee_bu, granted_by,
                     reason_zh, status, created_at, revoked_at)
                VALUES (?, ?, ?, ?, ?, ?, 'active', ?, NULL)
                """,
                (
                    ws_id,
                    grant_id,
                    target_table,
                    grantee_bu,
                    granted_by.strip(),
                    reason_zh.strip(),
                    now,
                ),
            )
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            row = con.execute(
                "SELECT * FROM org_access_grants WHERE workspace_id = ? AND grant_id = ?",
                (ws_id, grant_id),
            ).fetchone()
            assert row is not None
            return self._row_to_org_grant(row), True

    def get_active_org_grant(
        self,
        workspace_id: str,
        target_table: str,
        grantee_bu: BuId,
    ) -> OrgAccessGrantRecord | None:
        ws_id = _validate_id(workspace_id, "workspace_id")
        con = self._ro_connect()
        row = con.execute(
            """
            SELECT * FROM org_access_grants
            WHERE workspace_id = ? AND target_table = ? AND grantee_bu = ? AND status = 'active'
            ORDER BY created_at DESC LIMIT 1
            """,
            (ws_id, target_table, grantee_bu),
        ).fetchone()
        return self._row_to_org_grant(row) if row is not None else None

    def list_org_grants(
        self,
        workspace_id: str,
        *,
        grantee_bu: BuId | None = None,
        active_only: bool = False,
    ) -> list[OrgAccessGrantRecord]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        con = self._ro_connect()
        clauses = ["workspace_id = ?"]
        params: list[Any] = [ws_id]
        if grantee_bu is not None:
            clauses.append("grantee_bu = ?")
            params.append(grantee_bu)
        if active_only:
            clauses.append("status = 'active'")
        rows = con.execute(
            f"""
            SELECT * FROM org_access_grants
            WHERE {' AND '.join(clauses)}
            ORDER BY CASE status WHEN 'active' THEN 0 ELSE 1 END, created_at DESC, grant_id DESC
            """,
            params,
        ).fetchall()
        return [self._row_to_org_grant(r) for r in rows]

    def revoke_org_access_grant(
        self,
        workspace_id: str,
        grant_id: str,
    ) -> OrgAccessGrantRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        now = utc_now_rfc3339()
        with self._tx(immediate=True) as con:
            row = con.execute(
                "SELECT * FROM org_access_grants WHERE workspace_id = ? AND grant_id = ?",
                (ws_id, grant_id),
            ).fetchone()
            if row is None:
                raise StoreNotFoundError("grant_not_found", f"Grant {grant_id!r} not found.")
            if str(row["status"]) != "revoked":
                con.execute(
                    """
                    UPDATE org_access_grants
                    SET status = 'revoked', revoked_at = ?
                    WHERE workspace_id = ? AND grant_id = ?
                    """,
                    (now, ws_id, grant_id),
                )
                self._bump_workspace_revision_in_tx(con, ws_id, now)
            updated = con.execute(
                "SELECT * FROM org_access_grants WHERE workspace_id = ? AND grant_id = ?",
                (ws_id, grant_id),
            ).fetchone()
            assert updated is not None
            return self._row_to_org_grant(updated)

    # -----------------------------------------------------------------------
    # Enterprise Knowledge Base Multi-Views, Lineage & Saved Views
    # -----------------------------------------------------------------------

    def get_kb_entry(self, workspace_id: str, entry_id: str) -> KnowledgeBaseEntryRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        con = self._ro_connect()
        ws_row = con.execute(
            "SELECT workspace_id, seeded FROM workspaces WHERE workspace_id = ?",
            (ws_id,),
        ).fetchone()
        if ws_row is None:
            raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
        self._ensure_workspace_bootstrapped(ws_id, seeded=bool(ws_row["seeded"]))
        row = con.execute(
            "SELECT * FROM knowledge_base_entries WHERE workspace_id = ? AND entry_id = ?",
            (ws_id, entry_id),
        ).fetchone()
        if row is None:
            raise StoreNotFoundError("kb_entry_not_found", f"Knowledge base entry {entry_id!r} not found.")
        return self._row_to_kb_entry(row)

    def _builtin_kb_views(self, visible_columns: list[str]) -> list[KbSavedViewRecord]:
        return [
            KbSavedViewRecord(
                view_id="view_builtin_table",
                name_zh="实时业务数据表",
                view_type="table",
                group_by=None,
                visible_columns=list(visible_columns),
                filter_tier=None,
                is_builtin=True,
                created_at=None,
            ),
            KbSavedViewRecord(
                view_id="view_builtin_fields",
                name_zh="字段与口径表",
                view_type="fields",
                group_by=None,
                visible_columns=list(visible_columns),
                filter_tier=None,
                is_builtin=True,
                created_at=None,
            ),
            KbSavedViewRecord(
                view_id="view_builtin_lineage",
                name_zh="血缘关系图",
                view_type="lineage",
                group_by=None,
                visible_columns=[],
                filter_tier=None,
                is_builtin=True,
                created_at=None,
            ),
            KbSavedViewRecord(
                view_id="view_builtin_board",
                name_zh="密级看板",
                view_type="board",
                group_by="access_tier",
                visible_columns=list(visible_columns),
                filter_tier=None,
                is_builtin=True,
                created_at=None,
            ),
            KbSavedViewRecord(
                view_id="view_builtin_schema",
                name_zh="JSON 契约与存证",
                view_type="schema",
                group_by=None,
                visible_columns=[],
                filter_tier=None,
                is_builtin=True,
                created_at=None,
            ),
        ]

    def list_kb_saved_views(
        self,
        workspace_id: str,
        entry_id: str,
        *,
        default_visible_columns: list[str] | None = None,
    ) -> list[KbSavedViewRecord]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        builtins = self._builtin_kb_views(default_visible_columns or [])
        con = self._ro_connect()
        rows = con.execute(
            """
            SELECT * FROM kb_saved_views
            WHERE workspace_id = ? AND entry_id = ?
            ORDER BY created_at ASC, view_id ASC
            """,
            (ws_id, entry_id),
        ).fetchall()
        custom = [
            KbSavedViewRecord(
                view_id=r["view_id"],
                name_zh=r["name_zh"],
                view_type=r["view_type"],
                group_by=r["group_by"],
                visible_columns=json.loads(r["visible_columns_json"] or "[]"),
                filter_tier=r["filter_tier"],
                is_builtin=bool(r["is_builtin"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]
        return builtins + custom

    def create_kb_saved_view(
        self,
        workspace_id: str,
        entry_id: str,
        *,
        name_zh: str,
        view_type: KbViewType,
        group_by: str | None = None,
        filter_tier: str | None = None,
        visible_columns: list[str] | None = None,
    ) -> KbSavedViewRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_kb_entry(ws_id, entry_id)
        view_id = f"view_{uuid4().hex[:10]}"
        now = utc_now_rfc3339()
        cols = [str(c).strip() for c in (visible_columns or []) if str(c).strip()]
        with self._tx(immediate=True) as con:
            con.execute(
                """
                INSERT INTO kb_saved_views
                    (workspace_id, entry_id, view_id, name_zh, view_type,
                     group_by, filter_tier, visible_columns_json, is_builtin, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (
                    ws_id,
                    entry_id,
                    view_id,
                    name_zh.strip(),
                    view_type,
                    (group_by.strip() if group_by and group_by.strip() else None),
                    (filter_tier.strip() if filter_tier and filter_tier.strip() else None),
                    json.dumps(cols, ensure_ascii=False),
                    now,
                ),
            )
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            return KbSavedViewRecord(
                view_id=view_id,
                name_zh=name_zh.strip(),
                view_type=view_type,
                group_by=(group_by.strip() if group_by and group_by.strip() else None),
                visible_columns=cols,
                filter_tier=(filter_tier.strip() if filter_tier and filter_tier.strip() else None),
                is_builtin=False,
                created_at=now,
            )

    def delete_kb_saved_view(
        self,
        workspace_id: str,
        entry_id: str,
        view_id: str,
    ) -> KbSavedViewDeleteResponse:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_kb_entry(ws_id, entry_id)
        if view_id.startswith("view_builtin_"):
            raise StoreValidationError(
                "builtin_view_cannot_delete",
                "内置系统视图不可删除，仅允许删除用户创建的自定义视图。",
            )
        with self._tx(immediate=True) as con:
            cur = con.execute(
                """
                DELETE FROM kb_saved_views
                WHERE workspace_id = ? AND entry_id = ? AND view_id = ? AND is_builtin = 0
                """,
                (ws_id, entry_id, view_id),
            )
            if cur.rowcount == 0:
                raise StoreNotFoundError(
                    "kb_view_not_found",
                    f"Saved view {view_id!r} not found for entry {entry_id!r}.",
                )
            self._bump_workspace_revision_in_tx(con, ws_id)
        return KbSavedViewDeleteResponse(view_id=view_id, deleted=True)

    def build_kb_entry_view_data(
        self,
        workspace_id: str,
        entry_id: str,
        *,
        actor_bu: BuId,
        actor_role: str = "bu_analyst",
        limit: int = 20,
    ) -> tuple[
        KnowledgeBaseEntryRecord,
        list[KbViewDataColumn],
        list[dict[str, Any]],
        KbLineageGraph,
        list[KbSavedViewRecord],
    ]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        bounded_limit = max(1, min(int(limit), 50))
        ws = self.get_workspace(ws_id)
        entry = self.get_kb_entry(ws_id, entry_id)

        # Build live k-anonymous / PII-free real rows from DuckDB
        data_columns, data_rows = self._query_kb_entry_live_rows(
            ws,
            entry,
            actor_bu=actor_bu,
            actor_role=actor_role,
            limit=bounded_limit,
        )

        # Build 4-column Enterprise Lineage Graph on a single RO SQLite connection
        con_ro = self._ro_connect()
        source_nodes: list[KbLineageSourceNode] = []
        edges: list[KbLineageEdge] = []
        src_table_names = list(entry.source_tables) or [
            "dim_channel_campaign_map_dirty",
            "fin_recognized_rev_gl",
        ]
        for tname in src_table_names:
            meta = self.get_source_table(ws_id, tname)
            owner = str(meta["bu_id"]) if meta and meta.get("bu_id") else "federation_mediator"
            tier: AccessTier = meta["access_tier"] if meta else "BOUNDARY_AGGREGATE"
            rc = int(meta["row_count"]) if meta else 0
            node_id = f"src:{tname}"
            source_nodes.append(
                KbLineageSourceNode(
                    id=node_id,
                    table_name=tname,
                    label_zh=_TABLE_LABEL_ZH.get(tname, tname),
                    owner_bu=owner,
                    access_tier=tier,
                    row_count=rc,
                )
            )
            edges.append(
                KbLineageEdge(
                    from_id=node_id,
                    to="trn:cleansing",
                    label_zh="只读采集与异常隔离",
                )
            )

        compiled_plan_rows = con_ro.execute(
            "SELECT spec_json FROM cleansing_plans WHERE workspace_id = ? AND status = 'compiled'",
            (ws_id,),
        ).fetchall()
        rules_count = 0
        for pr in compiled_plan_rows:
            try:
                spec_obj = json.loads(pr["spec_json"] or "{}")
                rules_count += len(spec_obj.get("rules", []))
            except Exception:
                pass
        if rules_count <= 0:
            rules_count = 8
        transform_nodes = [
            KbLineageTransformNode(
                id="trn:cleansing",
                label_zh="只读物理清洗与口径对齐",
                rules_count=rules_count,
            ),
            KbLineageTransformNode(
                id="trn:pep_guard",
                label_zh="4 级密级脱敏与 k≥10 匿名守卫",
                rules_count=4,
            ),
        ]
        kb_node_id = f"kb:{entry.entry_id}"
        kb_node = KbLineageKbNode(
            id=kb_node_id,
            label_zh=entry.title_zh,
            version=entry.version,
            field_count=len(entry.fields) or entry.fields_count,
        )
        edges.append(
            KbLineageEdge(
                from_id="trn:cleansing",
                to="trn:pep_guard",
                label_zh="剔除绝密列 · k≥10 聚合",
            )
        )
        edges.append(
            KbLineageEdge(
                from_id="trn:pep_guard",
                to=kb_node_id,
                label_zh="双边签字 · 契约发布",
            )
        )

        # Derive consumer nodes directly from org_departments (pure RO SELECT)
        dept_rows = con_ro.execute(
            """
            SELECT dept_id, name_zh, dsh_bu_scope
            FROM org_departments
            WHERE workspace_id = ?
            ORDER BY
                CASE dept_id
                    WHEN 'federation_mediator' THEN 0
                    WHEN 'fin_bu' THEN 1
                    WHEN 'ecom_bu' THEN 2
                    ELSE 3
                END,
                created_at ASC
            """,
            (ws_id,),
        ).fetchall()
        consumer_nodes: list[KbLineageConsumerNode] = []
        for dept in dept_rows:
            cid = f"bu:{dept['dept_id']}"
            scope = str(dept["dsh_bu_scope"])
            if scope == "federation_mediator":
                acc_label = "共享口径 + k≥10 聚合总览"
            elif scope == "fin_bu":
                acc_label = "财务口径对账 + 聚合只读"
            else:
                acc_label = "电商运营问数 + 聚合只读"
            consumer_nodes.append(
                KbLineageConsumerNode(
                    id=cid,
                    label_zh=str(dept["name_zh"]),
                    access_label=acc_label,
                )
            )
            edges.append(
                KbLineageEdge(
                    from_id=kb_node_id,
                    to=cid,
                    label_zh="受控授权消费",
                )
            )

        lineage = KbLineageGraph(
            source_nodes=source_nodes,
            transform_nodes=transform_nodes,
            kb_node=kb_node,
            consumer_nodes=consumer_nodes,
            edges=edges,
        )
        saved_views = self.list_kb_saved_views(
            ws_id,
            entry.entry_id,
            default_visible_columns=[c.key for c in data_columns],
        )
        return entry, data_columns, data_rows, lineage, saved_views

    def _query_kb_entry_live_rows(
        self,
        ws: Workspace,
        entry: KnowledgeBaseEntryRecord,
        *,
        actor_bu: BuId,
        actor_role: str,
        limit: int,
    ) -> tuple[list[KbViewDataColumn], list[dict[str, Any]]]:
        """Run declarative, Silver-first read-only DuckDB queries producing PII-free, k>=10 rows."""
        field_meta_by_key: dict[str, KbSchemaField] = {f.key: f for f in entry.fields if f.selected}
        if not field_meta_by_key:
            field_meta_by_key = {f.key: f for f in entry.fields}

        # Case A: Custom KB referencing uploaded tables (PEP-checked per actor, never cross-actor cached)
        is_channel_sku = entry.entry_id.startswith("kbe_baseline_channel_sku") or (
            "sku_key" in field_meta_by_key and "campaign_id" in field_meta_by_key
        )
        canonical_requested = {_KB_METRIC_ALIASES.get(k, k) for k in field_meta_by_key}
        is_rev_or_mktg = (
            entry.entry_id.startswith("kbe_baseline_rev_recognition")
            or bool(canonical_requested & _KB_REV_MKTG_METRIC_KEYS)
            or any(
                t in entry.source_tables
                for t in ("fin_recognized_rev_gl", "fin_accrued_mktg_ledger")
            )
        )

        if not ws.seeded or not ws.dataset_dir:
            for tname in entry.source_tables:
                upl = self.get_uploaded_file(ws.workspace_id, tname)
                if upl is not None and (
                    upl.access_tier == "SHARED_CONTRACT"
                    or upl.bu_id == actor_bu
                    or actor_role == "super_admin"
                ):
                    _, pcols, prows, _ = self.read_uploaded_file_preview(
                        ws.workspace_id,
                        upl,
                        limit=min(limit, 20),
                        super_admin_mask=(actor_role == "super_admin"),
                    )
                    return (
                        [
                            KbViewDataColumn(
                                key=c.name, label_zh=c.name, dtype=c.dtype, access_tier=upl.access_tier
                            )
                            for c in pcols
                        ],
                        prows,
                    )
            cols = [
                KbViewDataColumn(
                    key=f.key, label_zh=f.label_zh, dtype=f.json_type, access_tier=f.access_tier
                )
                for f in field_meta_by_key.values()
            ]
            return cols, []

        bu_map = {b.bu_id: b for b in ws.business_units}
        ecom_ready = bool(bu_map.get("ecom_bu") and bu_map["ecom_bu"].silver_compiled)
        fin_ready = bool(bu_map.get("fin_bu") and bu_map["fin_bu"].silver_compiled)
        analytics_exists = self.workspace_analytics_db(ws.workspace_id).is_file()
        manifest_key = ws.manifest_sha256 or ws.workspace_id
        dataset_root = Path(ws.dataset_dir).resolve()

        # Case 1: Channel & SKU Master Data KB (declarative Silver-first -> fast explicit-CSV fallback)
        if is_channel_sku:
            if analytics_exists and ecom_ready:
                fetched = self._query_kb_silver_cached(ws.workspace_id, "channel_sku")[:limit]
            else:
                fetched = self._query_kb_raw_fallback(dataset_root, manifest_key, "channel_sku")[:limit]
            cols = [
                KbViewDataColumn(key=k, label_zh=lbl, dtype=dt, access_tier=tr)
                for k, lbl, dt, tr in _KB_CHANNEL_SKU_COLUMNS
            ]
            rows = [
                {
                    "channel_id": str(r[0]),
                    "channel_name_zh": str(r[1]),
                    "campaign_id": str(r[2]),
                    "sku_key": str(r[3]),
                    "sku_category": str(r[4]),
                    "is_active_channel": bool(r[5]),
                    "order_count": int(r[6]),
                }
                for r in fetched
            ]
            return cols, rows

        # Case 2: Revenue Recognition & Cross-BU Marketing Bridge KB (all field-key aliases unified!)
        if is_rev_or_mktg:
            if analytics_exists and ecom_ready and fin_ready:
                fetched = self._query_kb_silver_cached(ws.workspace_id, "rev_mktg")[:limit]
            else:
                fetched = self._query_kb_raw_fallback(dataset_root, manifest_key, "rev_mktg")[:limit]

            # Preserve the entry's exact requested keys (resolving every alias cleanly without dropping columns!)
            selected_pairs: list[tuple[str, str]] = [
                ("fiscal_month", "fiscal_month"),
                ("channel_id", "channel_id"),
            ]
            seen_out_keys = {"fiscal_month", "channel_id"}
            for fkey in field_meta_by_key:
                canon = _KB_METRIC_ALIASES.get(fkey, fkey)
                if canon in _KB_METRIC_SPEC and fkey not in seen_out_keys:
                    selected_pairs.append((fkey, canon))
                    seen_out_keys.add(fkey)
            if len(selected_pairs) <= 2:
                selected_pairs = [(k, k) for k in _KB_REV_DEFAULT_KEYS]

            cols = []
            for out_key, canon in selected_pairs:
                f = field_meta_by_key.get(out_key)
                lbl, dt, tr, _ = _KB_METRIC_SPEC[canon]
                cols.append(
                    KbViewDataColumn(
                        key=out_key,
                        label_zh=f.label_zh if f else lbl,
                        dtype=f.json_type if f else dt,
                        access_tier=f.access_tier if f else tr,
                    )
                )
            rows = [
                {
                    out_key: _json_safe_value(tup[_KB_METRIC_SPEC[canon][3]])
                    for out_key, canon in selected_pairs
                }
                for tup in fetched
            ]
            return cols, rows

        # Case 3: Custom KB referencing uploaded or shared tables (strictly masked!)
        for tname in entry.source_tables:
            upl = self.get_uploaded_file(ws.workspace_id, tname)
            if upl is not None and (
                upl.access_tier == "SHARED_CONTRACT"
                or upl.bu_id == actor_bu
                or actor_role == "super_admin"
            ):
                _, pcols, prows, _ = self.read_uploaded_file_preview(
                    ws.workspace_id,
                    upl,
                    limit=min(limit, 20),
                    super_admin_mask=(actor_role == "super_admin"),
                )
                return (
                    [
                        KbViewDataColumn(
                            key=c.name, label_zh=c.name, dtype=c.dtype, access_tier=upl.access_tier
                        )
                        for c in pcols
                    ],
                    prows,
                )

        # Fallback: safe k-anonymous channel summary from Silver or explicit-CSV raw file
        if analytics_exists and fin_ready:
            fetched = self._query_kb_silver_cached(ws.workspace_id, "fin_summary")[:limit]
        else:
            fetched = self._query_kb_raw_fallback(dataset_root, manifest_key, "fin_summary")[:limit]
        if not fetched:
            return [], []
        return (
            [
                KbViewDataColumn(key="fiscal_month", label_zh="财报归属月份", dtype="string", access_tier="SHARED_CONTRACT"),
                KbViewDataColumn(key="channel_id", label_zh="标准渠道编码", dtype="string", access_tier="SHARED_CONTRACT"),
                KbViewDataColumn(key="fin_net_revenue_wan", label_zh="财务净确收收入 (万元)", dtype="number", access_tier="BOUNDARY_AGGREGATE"),
            ],
            [
                {
                    "fiscal_month": str(r[0]),
                    "channel_id": str(r[1]),
                    "fin_net_revenue_wan": _json_safe_value(r[2]),
                }
                for r in fetched
            ],
        )

    def _query_kb_silver_cached(
        self,
        workspace_id: str,
        profile: str,
    ) -> list[tuple[Any, ...]]:
        """Query materialized Silver tables via pooled RO DuckDB conn, cached by compile revision."""
        silver_rev = self.get_silver_compile_revision(workspace_id)
        cache_key = (workspace_id, silver_rev, profile)
        with self._duckdb_lock:
            cached = self._silver_view_cache.get(cache_key)
        if cached is not None:
            return cached
        con = self.get_ro_duckdb_conn(workspace_id, expected_revision=silver_rev)
        try:
            rows = con.execute(_KB_SILVER_SQL[profile], [50]).fetchall()
        finally:
            con.close()
        with self._duckdb_lock:
            if len(self._silver_view_cache) >= 32:
                self._silver_view_cache.pop(next(iter(self._silver_view_cache)))
            self._silver_view_cache[cache_key] = rows
        return rows

    def _query_kb_raw_fallback(
        self,
        dataset_root: Path,
        manifest_key: str,
        profile: str,
    ) -> list[tuple[Any, ...]]:
        """Fast explicit-CSV fallback for k-anonymous KB views before Silver compilation (manifest-keyed cache)."""
        cache_key = (manifest_key, profile)
        with self._duckdb_lock:
            cached = self._raw_view_cache.get(cache_key)
        if cached is not None:
            return cached

        p_dim = dataset_root / "dim_channel_campaign_map_dirty.csv"
        p_orders = dataset_root / "ods_ch_order_events_raw.parquet"
        p_returns = dataset_root / "ods_erp_returns_clawbacks_raw.parquet"
        p_fin_rev = dataset_root / "fin_recognized_rev_gl.csv"
        p_fin_mktg = dataset_root / "fin_accrued_mktg_ledger.csv"

        con = self._get_memory_duckdb_cursor()
        try:
            if profile == "channel_sku" and p_dim.is_file() and p_orders.is_file():
                dim_expr = build_csv_read_expr(
                    "'" + str(p_dim).replace("'", "''") + "'",
                    "dim_channel_campaign_map_dirty",
                )
                ord_lit = "'" + str(p_orders).replace("'", "''") + "'"
                rows = con.execute(
                    f"""
                    WITH clean_dim AS (
                        SELECT
                            UPPER(TRIM(raw_campaign_id)) AS campaign_id,
                            ANY_VALUE(TRIM(channel_id)) AS channel_id,
                            ANY_VALUE(TRIM(channel_name_zh)) AS channel_name_zh
                        FROM {dim_expr}
                        WHERE campaign_tier != 'LEGACY_STALE'
                          AND TRIM(channel_id) IN ('CH1', 'CH2', 'CH3', 'CH4')
                        GROUP BY UPPER(TRIM(raw_campaign_id))
                    ),
                    orders_mapped AS (
                        SELECT
                            COALESCE(d.channel_id,
                                CASE
                                    WHEN UPPER(o.campaign_id) LIKE '%DY%' OR UPPER(o.campaign_id) LIKE '%CH1%' THEN 'CH1'
                                    WHEN UPPER(o.campaign_id) LIKE '%XHS%' OR UPPER(o.campaign_id) LIKE '%CH2%' THEN 'CH2'
                                    WHEN UPPER(o.campaign_id) LIKE '%TM%' OR UPPER(o.campaign_id) LIKE '%CH3%' THEN 'CH3'
                                    ELSE 'CH4'
                                END) AS channel_id,
                            COALESCE(d.channel_name_zh,
                                CASE
                                    WHEN UPPER(o.campaign_id) LIKE '%DY%' OR UPPER(o.campaign_id) LIKE '%CH1%' THEN '抖音直播'
                                    WHEN UPPER(o.campaign_id) LIKE '%XHS%' OR UPPER(o.campaign_id) LIKE '%CH2%' THEN '小红书'
                                    WHEN UPPER(o.campaign_id) LIKE '%TM%' OR UPPER(o.campaign_id) LIKE '%CH3%' THEN '天猫旗舰'
                                    ELSE '私域小程序'
                                END) AS channel_name_zh,
                            UPPER(TRIM(o.campaign_id)) AS campaign_id,
                            o.sku_id AS sku_key
                        FROM read_parquet({ord_lit}) o
                        LEFT JOIN clean_dim d ON d.campaign_id = UPPER(TRIM(o.campaign_id))
                        WHERE NOT COALESCE(o.is_deleted, FALSE) AND o.raw_status != 'QA_STRESS'
                    )
                    SELECT
                        channel_id,
                        ANY_VALUE(channel_name_zh) AS channel_name_zh,
                        MIN(campaign_id) AS campaign_id,
                        sku_key,
                        CASE (TRY_CAST(RIGHT(sku_key, 5) AS INTEGER) % 3)
                            WHEN 0 THEN '轻量冲锋衣' WHEN 1 THEN '露营装备' ELSE '徒步背包'
                        END AS sku_category,
                        TRUE AS is_active_channel,
                        CAST(COUNT(*) AS BIGINT) AS order_count
                    FROM orders_mapped
                    GROUP BY channel_id, sku_key
                    HAVING COUNT(*) >= 10
                    ORDER BY order_count DESC, channel_id ASC, sku_key ASC
                    LIMIT 50
                    """
                ).fetchall()
            elif profile == "rev_mktg" and p_fin_rev.is_file():
                rev_expr = build_csv_read_expr(
                    "'" + str(p_fin_rev).replace("'", "''") + "'",
                    "fin_recognized_rev_gl",
                )
                ret_lit = "'" + str(p_returns).replace("'", "''") + "'"
                ret_cte = (
                    f"""
                    ret_agg AS (
                        SELECT order_fiscal_month AS fiscal_month, channel_id,
                            ROUND(SUM(CASE WHEN refund_stage = 'PRE_SHIP_7D' THEN refund_amt_cny ELSE 0 END) / 10000.0, 2) AS pre_ship_cancel_wan,
                            ROUND(SUM(CASE WHEN refund_stage = 'POST_DELIVERY_T8_T21' THEN refund_amt_cny ELSE 0 END) / 10000.0, 2) AS post_t21_return_wan
                        FROM read_parquet({ret_lit})
                        WHERE webhook_retry_seq = 1
                        GROUP BY order_fiscal_month, channel_id HAVING COUNT(*) >= 10
                    )
                    """
                    if p_returns.is_file()
                    else "ret_agg AS (SELECT '' AS fiscal_month, '' AS channel_id, 0.0 AS pre_ship_cancel_wan, 0.0 AS post_t21_return_wan WHERE FALSE)"
                )
                mktg_cte = (
                    f"""
                    mktg_agg AS (
                        SELECT fiscal_month, channel_id,
                            ROUND(SUM(CASE WHEN entry_type = 'DIRECT_AD_BILLING' THEN amt_cny ELSE 0 END) / 10000.0, 2) AS ecom_ad_spend_wan,
                            ROUND(SUM(amt_cny) / 10000.0, 2) AS fin_accrued_mktg_wan
                        FROM (
                            SELECT fiscal_month, channel_id, entry_type,
                                COALESCE(CASE
                                    WHEN CONTAINS(raw_amount_text, '万') THEN TRY_CAST(REPLACE(REPLACE(REPLACE(TRIM(raw_amount_text), '¥', ''), ',', ''), '万', '') AS DOUBLE) * 10000.0
                                    ELSE TRY_CAST(REPLACE(REPLACE(TRIM(raw_amount_text), '¥', ''), ',', '') AS DOUBLE)
                                END, 0.0) AS amt_cny
                            FROM {build_csv_read_expr("'" + str(p_fin_mktg).replace("'", "''") + "'", "fin_accrued_mktg_ledger")}
                        )
                        GROUP BY fiscal_month, channel_id HAVING COUNT(*) >= 10
                    )
                    """
                    if p_fin_mktg.is_file()
                    else "mktg_agg AS (SELECT '' AS fiscal_month, '' AS channel_id, 0.0 AS ecom_ad_spend_wan, 0.0 AS fin_accrued_mktg_wan WHERE FALSE)"
                )
                rows = con.execute(
                    f"""
                    WITH rev_agg AS (
                        SELECT fiscal_month, channel_id,
                            ROUND(SUM(CASE WHEN account_category = 'GROSS_GMV_BILLING' THEN recognized_amt_cny ELSE 0 END) / 10000.0, 2) AS gmv_paid_wan,
                            ROUND(ABS(SUM(CASE WHEN account_category = 'PLATFORM_COUPON_CONTRA' THEN recognized_amt_cny ELSE 0 END)) / 10000.0, 2) AS coupon_contra_wan,
                            ROUND(ABS(SUM(CASE WHEN account_category = 'RETURN_RESERVE_T21' THEN recognized_amt_cny ELSE 0 END)) / 10000.0, 2) AS return_reserve_wan,
                            ROUND(SUM(CASE WHEN gl_group = 'REVENUE' THEN recognized_amt_cny ELSE 0 END) / 10000.0, 2) AS fin_net_revenue_wan,
                            ROUND(SUM(CASE WHEN gl_group = 'COST_OF_SALES' THEN recognized_amt_cny ELSE 0 END) / 10000.0, 2) AS cogs_neg_wan
                        FROM {rev_expr}
                        GROUP BY fiscal_month, channel_id HAVING COUNT(*) >= 10
                    ),
                    {ret_cte},
                    {mktg_cte}
                    SELECT r.fiscal_month, r.channel_id, r.gmv_paid_wan,
                        ROUND(r.gmv_paid_wan - r.coupon_contra_wan - COALESCE(ret.pre_ship_cancel_wan, 0.0), 2) AS valid_order_wan,
                        COALESCE(ret.post_t21_return_wan, r.return_reserve_wan) AS t21_return_wan,
                        r.fin_net_revenue_wan,
                        COALESCE(m.ecom_ad_spend_wan, 0.0) AS ecom_ad_spend_wan,
                        COALESCE(m.fin_accrued_mktg_wan, 0.0) AS fin_accrued_mktg_wan,
                        CASE WHEN COALESCE(m.fin_accrued_mktg_wan, 0.0) > 0
                            THEN ROUND(r.fin_net_revenue_wan / m.fin_accrued_mktg_wan, 2) ELSE 0.0 END AS accrued_roi,
                        ROUND(r.fin_net_revenue_wan + r.cogs_neg_wan - COALESCE(m.fin_accrued_mktg_wan, 0.0), 2) AS cm2_margin_wan
                    FROM rev_agg r
                    LEFT JOIN ret_agg ret ON ret.fiscal_month = r.fiscal_month AND ret.channel_id = r.channel_id
                    LEFT JOIN mktg_agg m ON m.fiscal_month = r.fiscal_month AND m.channel_id = r.channel_id
                    ORDER BY CASE WHEN r.fiscal_month = '2026-10' THEN 0 ELSE 1 END, r.fiscal_month DESC, r.channel_id ASC
                    LIMIT 50
                    """
                ).fetchall()
            elif profile == "fin_summary" and p_fin_rev.is_file():
                rev_expr = build_csv_read_expr(
                    "'" + str(p_fin_rev).replace("'", "''") + "'",
                    "fin_recognized_rev_gl",
                )
                rows = con.execute(
                    f"""
                    SELECT fiscal_month, channel_id,
                        ROUND(SUM(CASE WHEN gl_group = 'REVENUE' THEN recognized_amt_cny ELSE 0 END) / 10000.0, 2) AS fin_net_revenue_wan
                    FROM {rev_expr}
                    GROUP BY fiscal_month, channel_id HAVING COUNT(*) >= 10
                    ORDER BY CASE WHEN fiscal_month = '2026-10' THEN 0 ELSE 1 END, fiscal_month DESC, channel_id ASC
                    LIMIT 50
                    """
                ).fetchall()
            else:
                rows = []
        finally:
            con.close()

        with self._duckdb_lock:
            if len(self._raw_view_cache) >= 24:
                self._raw_view_cache.pop(next(iter(self._raw_view_cache)))
            self._raw_view_cache[cache_key] = rows
        return rows

    # -----------------------------------------------------------------------
    # Read-Only Preview Fetchers (MUST ONLY BE CALLED AFTER PEP AUTHORIZATION)
    # -----------------------------------------------------------------------

    def read_uploaded_file_preview(
        self,
        workspace_id: str,
        upload: UploadedFileRecord,
        *,
        limit: int = 10,
        super_admin_mask: bool = False,
        elevation_mask: bool = False,
    ) -> tuple[int, list[PreviewColumnMeta], list[dict[str, Any]], list[DirtyCellHighlight]]:
        bounded = max(1, min(limit, 20))
        file_path = (self.data_dir / upload.relative_path).resolve()
        uploads_dir = self.workspace_uploads_dir(workspace_id).resolve()
        if uploads_dir not in file_path.parents or not file_path.is_file():
            raise StoreNotFoundError(
                "uploaded_file_missing",
                f"上传文件 {upload.filename!r} 在工作区目录中不存在。",
            )
        total_rows, cols, rows = _read_uploaded_preview_rows(file_path, upload.kind, bounded)
        sensitive_cols = set(DEFAULT_PII_OR_SECRET_COLUMNS)
        masked_cols = [
            PreviewColumnMeta(
                name=c.name,
                dtype=c.dtype,
                sensitive_stripped=(c.name in sensitive_cols),
            )
            for c in cols
        ]
        masked_rows: list[dict[str, Any]] = []
        for row in rows:
            out: dict[str, Any] = {}
            for k, v in row.items():
                if k in sensitive_cols:
                    out[k] = _mask_sensitive_value(
                        k,
                        v,
                        super_admin=super_admin_mask,
                        elevation_mask=elevation_mask,
                    )
                else:
                    out[k] = v
            masked_rows.append(out)
        return total_rows, masked_cols, masked_rows, []

    def read_raw_source_preview_rows(
        self,
        workspace_id: str,
        table_name: str,
        *,
        limit: int = 10,
        super_admin_mask: bool = False,
        elevation_mask: bool = False,
    ) -> tuple[int, list[PreviewColumnMeta], list[dict[str, Any]], list[DirtyCellHighlight]]:
        bounded = max(1, min(limit, 20))
        ws = self.get_workspace(workspace_id)
        if not ws.seeded or not ws.dataset_dir:
            raise StoreConflictError(
                "workspace_not_seeded",
                "工作区尚未加载演示数据集，请先在第 1 步加载演示案例库。",
            )
        src = self.get_source_table(workspace_id, table_name)
        if src is None or src.get("is_upload"):
            raise StoreNotFoundError("source_not_found", f"未找到数据表 {table_name!r}。")

        dataset_root = Path(ws.dataset_dir).resolve()
        file_path = (dataset_root / str(src["relative_path"])).resolve()
        if dataset_root not in file_path.parents or not file_path.is_file():
            raise StoreNotFoundError("source_file_missing", f"数据表 {table_name!r} 物理文件缺失。")

        escaped_path = str(file_path).replace("'", "''")
        fmt = str(src["format"])
        reader_expr = (
            f"read_parquet('{escaped_path}')"
            if fmt == "parquet"
            else build_csv_read_expr(f"'{escaped_path}'", table_name, all_varchar=True)
        )

        sensitive_cols = set(DEFAULT_PII_OR_SECRET_COLUMNS) | set(src.get("pii_columns", []))
        verified_row_count = int(src.get("row_count") or 0)
        con = self._get_memory_duckdb_cursor()
        try:
            # Representative real dirty-data sampling (strictly real rows from Zone 0 file)
            if table_name == "ods_ch_order_events_raw":
                sample_sql = f"""
                    SELECT * FROM (
                        (SELECT * FROM {reader_expr} WHERE raw_status = '1' AND EXTRACT(HOUR FROM event_ts_utc) >= 16 LIMIT 3)
                        UNION ALL
                        (SELECT * FROM {reader_expr} WHERE raw_status = 'QA_STRESS' LIMIT 2)
                        UNION ALL
                        (SELECT * FROM {reader_expr} WHERE raw_status = 'CANCEL_AFTER_SHIP' LIMIT 2)
                        UNION ALL
                        (SELECT * FROM {reader_expr} WHERE is_deleted = TRUE LIMIT 2)
                        UNION ALL
                        (SELECT * FROM {reader_expr} LIMIT {bounded})
                    ) LIMIT {bounded}
                """
            elif table_name == "fin_accrued_mktg_ledger":
                sample_sql = f"""
                    SELECT * FROM (
                        (SELECT * FROM {reader_expr} WHERE raw_amount_text LIKE '%¥%' OR raw_amount_text LIKE '%万%' LIMIT 5)
                        UNION ALL
                        (SELECT * FROM {reader_expr} WHERE entry_type IN ('ACCRUAL', 'REVERSAL') LIMIT 3)
                        UNION ALL
                        (SELECT * FROM {reader_expr} LIMIT {bounded})
                    ) LIMIT {bounded}
                """
            elif table_name == "ods_erp_returns_clawbacks_raw":
                sample_sql = f"""
                    SELECT * FROM (
                        (SELECT * FROM {reader_expr} WHERE webhook_retry_seq > 1 LIMIT 4)
                        UNION ALL
                        (SELECT * FROM {reader_expr} LIMIT {bounded})
                    ) LIMIT {bounded}
                """
            elif table_name == "ods_ad_spend_daily_raw":
                sample_sql = f"""
                    SELECT * FROM (
                        (SELECT * FROM {reader_expr} WHERE campaign_id LIKE '%ORPHAN%' LIMIT 4)
                        UNION ALL
                        (SELECT * FROM {reader_expr} LIMIT {bounded})
                    ) LIMIT {bounded}
                """
            else:
                sample_sql = f"SELECT * FROM {reader_expr} LIMIT {bounded}"

            cur = con.execute(sample_sql)
            desc = cur.description or []
            col_names = [str(d[0]) for d in desc]
            col_types = {str(d[0]): str(d[1]) for d in desc}
            fetched = cur.fetchall()
            if verified_row_count > 0:
                total_rows = verified_row_count
            else:
                total_row = con.execute(f"SELECT COUNT(*) FROM {reader_expr}").fetchone()
                total_rows = int(total_row[0]) if total_row else len(fetched)
        finally:
            con.close()

        columns = [
            PreviewColumnMeta(
                name=cname,
                dtype=col_types.get(cname, "VARCHAR"),
                sensitive_stripped=(cname in sensitive_cols),
            )
            for cname in col_names
        ]
        rows: list[dict[str, Any]] = []
        for tup in fetched:
            row_dict: dict[str, Any] = {}
            for cname, raw_val in zip(col_names, tup):
                if cname in sensitive_cols:
                    row_dict[cname] = _mask_sensitive_value(
                        cname,
                        raw_val,
                        super_admin=super_admin_mask,
                        elevation_mask=elevation_mask,
                    )
                else:
                    row_dict[cname] = _json_safe_value(raw_val)
            rows.append(row_dict)

        highlights = _detect_dirty_highlights(table_name, rows, sensitive_cols)
        return total_rows, columns, rows, highlights

    def read_silver_view_preview_rows(
        self,
        workspace_id: str,
        table_name: str,
        actor_bu: BuId,
        *,
        limit: int = 10,
    ) -> tuple[str, int, list[PreviewColumnMeta], list[dict[str, Any]]]:
        bounded = max(1, min(limit, 20))
        ws = self.get_workspace(workspace_id)
        analytics_db = self.workspace_analytics_db(workspace_id)
        if not analytics_db.is_file():
            raise StoreConflictError(
                "silver_views_not_compiled",
                "清洗标准视图尚未编译，请先在第 3 步执行物理清洗并编译只读视图。",
            )

        # Resolve target Silver SQL query strictly via allowlist (zero arbitrary SQL!)
        bu_map = {b.bu_id: b for b in ws.business_units}
        ecom_ready = bool(bu_map.get("ecom_bu") and bu_map["ecom_bu"].silver_compiled)
        fin_ready = bool(bu_map.get("fin_bu") and bu_map["fin_bu"].silver_compiled)

        target_view: str
        count_sql: str
        select_sql: str
        params: list[Any] = []

        direct_views: dict[str, tuple[str, bool, str]] = {
            "silver_ecom.entity": ("ecom_bu", False, "SELECT * FROM silver_ecom.entity"),
            "silver_ecom.ledger_entry": ("ecom_bu", False, "SELECT * FROM silver_ecom.ledger_entry WHERE row_count >= 10"),
            "silver_ecom.policy_rule": ("ecom_bu", False, "SELECT * FROM silver_ecom.policy_rule"),
            "silver_ecom.evidence_anchor": ("ecom_bu", False, "SELECT * FROM silver_ecom.evidence_anchor WHERE row_count >= 10"),
            "silver_ecom.quarantine_events": ("ecom_bu", True, "SELECT * FROM silver_ecom.quarantine_events"),
            "silver_ecom.event_fact": ("ecom_bu", True, "SELECT * FROM silver_ecom.event_fact"),
            "silver_fin.entity": ("fin_bu", False, "SELECT * FROM silver_fin.entity"),
            "silver_fin.ledger_entry": ("fin_bu", False, "SELECT * FROM silver_fin.ledger_entry WHERE row_count >= 10"),
            "silver_fin.policy_rule": ("fin_bu", False, "SELECT * FROM silver_fin.policy_rule"),
            "silver_fin.evidence_anchor": ("fin_bu", False, "SELECT * FROM silver_fin.evidence_anchor WHERE row_count >= 10"),
            "silver_fin.quarantine_events": ("fin_bu", True, "SELECT * FROM silver_fin.quarantine_events"),
            "silver_fin.event_fact": ("fin_bu", True, "SELECT * FROM silver_fin.event_fact"),
        }

        def _require_ready(req_bu: str) -> None:
            if req_bu == "ecom_bu" and not ecom_ready:
                raise StoreConflictError("silver_views_not_compiled", "电商部清洗视图尚未编译，请先执行物理清洗。")
            if req_bu == "fin_bu" and not fin_ready:
                raise StoreConflictError("silver_views_not_compiled", "财务部清洗视图尚未编译，请先执行物理清洗。")

        # Declarative allowlisted Zone 0 -> Silver preview routing (zero arbitrary SQL!)
        source_event_routes: dict[str, tuple[str, str, str]] = {
            "ods_ch_order_events_raw": ("ecom_bu", "silver_ecom", "ORDER"),
            "ods_erp_returns_clawbacks_raw": ("ecom_bu", "silver_ecom", "RETURN"),
            "ods_ad_spend_daily_raw": ("ecom_bu", "silver_ecom", "AD_SPEND"),
            "fin_accrued_mktg_ledger": ("fin_bu", "silver_fin", "MKTG_ACCRUAL"),
            "fin_recognized_rev_gl": ("fin_bu", "silver_fin", "GL_RECOGNITION"),
        }

        if table_name in direct_views:
            req_bu, owner_only, base_sql = direct_views[table_name]
            _require_ready(req_bu)
            if owner_only and actor_bu != req_bu:
                # Cross-BU callers automatically receive k-anonymous ledger aggregates instead of event-level rows!
                agg_view = "silver_ecom.ledger_entry" if req_bu == "ecom_bu" else "silver_fin.ledger_entry"
                target_view = agg_view
                base_sql = f"SELECT * FROM {agg_view} WHERE row_count >= 10 ORDER BY fiscal_month DESC, channel_id ASC"
            else:
                target_view = table_name
        elif table_name in source_event_routes:
            req_bu, schema_name, event_type = source_event_routes[table_name]
            _require_ready(req_bu)
            if actor_bu == req_bu:
                target_view = f"{schema_name}.event_fact"
                base_sql = f"SELECT * FROM {schema_name}.event_fact WHERE event_type = '{event_type}' ORDER BY fiscal_month DESC"
            else:
                target_view = f"{schema_name}.ledger_entry"
                base_sql = (
                    f"SELECT * FROM {schema_name}.ledger_entry "
                    f"WHERE source_table = '{table_name}' AND row_count >= 10 "
                    "ORDER BY fiscal_month DESC, channel_id ASC"
                )
        elif table_name == "ods_wms_logistics_cost_raw":
            _require_ready("ecom_bu")
            if actor_bu == "ecom_bu":
                target_view = "silver_ecom.event_fact"
                base_sql = "SELECT * FROM silver_ecom.event_fact WHERE event_type = 'WMS_LOGISTICS' ORDER BY fiscal_month DESC"
            else:
                target_view = "silver_ecom.event_fact[k_anon_logistics]"
                base_sql = (
                    "SELECT fiscal_month, channel_id, COUNT(*) AS row_count, "
                    "ROUND(SUM(gross_amount_cny), 2) AS total_logistics_cny "
                    "FROM silver_ecom.event_fact WHERE event_type = 'WMS_LOGISTICS' "
                    "GROUP BY fiscal_month, channel_id HAVING COUNT(*) >= 10 "
                    "ORDER BY fiscal_month DESC, channel_id ASC"
                )
        elif table_name == "dim_channel_campaign_map_dirty":
            _require_ready("ecom_bu")
            target_view = "silver_ecom.entity"
            base_sql = "SELECT * FROM silver_ecom.entity"
        else:
            raise StoreNotFoundError(
                "silver_view_not_found",
                f"数据表 {table_name!r} 没有对应的只读清洗视图。",
            )
        count_sql = f"SELECT COUNT(*) FROM ({base_sql}) _sub"
        select_sql = f"{base_sql} LIMIT {bounded}"

        silver_rev = self.get_silver_compile_revision(workspace_id)
        count_cache_key = (workspace_id, silver_rev, f"{target_view}|{base_sql}")
        with self._duckdb_lock:
            cached_total = self._silver_preview_count_cache.get(count_cache_key)

        con = self.get_ro_duckdb_conn(workspace_id, expected_revision=silver_rev)
        try:
            cur = con.execute(select_sql, params)
            desc = cur.description or []
            col_names = [str(d[0]) for d in desc]
            col_types = {str(d[0]): str(d[1]) for d in desc}
            fetched = cur.fetchall()
            if cached_total is not None:
                total_rows = cached_total
            else:
                total_row = con.execute(count_sql, params).fetchone()
                total_rows = int(total_row[0]) if total_row else len(fetched)
                with self._duckdb_lock:
                    self._silver_preview_count_cache[count_cache_key] = total_rows
        finally:
            con.close()

        # Defense-in-depth: strictly filter out any PII/secret column if ever present
        forbidden = set(DEFAULT_PII_OR_SECRET_COLUMNS)
        safe_col_names = [c for c in col_names if c not in forbidden]
        columns = [
            PreviewColumnMeta(name=cname, dtype=col_types.get(cname, "VARCHAR"), sensitive_stripped=False)
            for cname in safe_col_names
        ]
        rows: list[dict[str, Any]] = []
        for tup in fetched:
            full = dict(zip(col_names, tup))
            rows.append({c: _json_safe_value(full[c]) for c in safe_col_names})

        return target_view, total_rows, columns, rows

    # -----------------------------------------------------------------------
    # Enterprise Knowledge Base v2: Metadata JSON Assets, FTS5 BM25 & Graph
    # -----------------------------------------------------------------------

    def _row_to_kb_asset(self, row: sqlite3.Row) -> KbAssetRecord:
        return KbAssetRecord(
            asset_id=str(row["asset_id"]),
            workspace_id=str(row["workspace_id"]),
            library_scope=row["library_scope"],
            asset_kind=row["asset_kind"],
            lifecycle=row["lifecycle"],
            title_zh=str(row["title_zh"]),
            summary_zh=str(row["summary_zh"] or ""),
            content_md=str(row["content_md"] or ""),
            mime_type=str(row["mime_type"] or "text/markdown"),
            media_svg=str(row["media_svg"] or ""),
            access_tier=row["access_tier"],
            owner_bu=row["owner_bu"],
            bound_tables=list(json.loads(row["bound_tables_json"] or "[]")),
            bound_fields=list(json.loads(row["bound_fields_json"] or "[]")),
            keywords=list(json.loads(row["keywords_json"] or "[]")),
            metadata_json=dict(json.loads(row["metadata_json"] or "{}")),
            version=str(row["version"] or "v1.0.0"),
            source_ref=str(row["source_ref"] or ""),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    def _upsert_kb_asset_fts_in_tx(
        self, con: sqlite3.Connection, asset: KbAssetRecord
    ) -> None:
        con.execute(
            "DELETE FROM kb_assets_fts WHERE workspace_id = ? AND doc_id = ?",
            (asset.workspace_id, asset.asset_id),
        )
        if asset.lifecycle != "active_kb":
            return
        title_tokens = _tokenize_for_fts(asset.title_zh)
        kw_parts = [
            *asset.keywords,
            *asset.bound_tables,
            *asset.bound_fields,
            asset.asset_kind,
            asset.library_scope,
            asset.owner_bu,
            asset.mime_type,
        ]
        keywords_tokens = _tokenize_for_fts(" ".join(kw_parts))
        body_parts = [
            asset.summary_zh,
            asset.content_md,
            json.dumps(asset.metadata_json, ensure_ascii=False),
        ]
        body_tokens = _tokenize_for_fts("\n".join(body_parts))
        con.execute(
            """
            INSERT INTO kb_assets_fts
                (doc_id, workspace_id, doc_type, title_tokens, keywords_tokens, body_tokens)
            VALUES (?, ?, 'asset', ?, ?, ?)
            """,
            (
                asset.asset_id,
                asset.workspace_id,
                title_tokens,
                keywords_tokens,
                body_tokens,
            ),
        )

    def _upsert_kb_entry_fts_in_tx(
        self, con: sqlite3.Connection, entry: KnowledgeBaseEntryRecord
    ) -> None:
        con.execute(
            "DELETE FROM kb_assets_fts WHERE workspace_id = ? AND doc_id = ?",
            (entry.workspace_id, entry.entry_id),
        )
        if entry.status != "active":
            return
        title_tokens = _tokenize_for_fts(entry.title_zh)
        field_keys = [f.key for f in entry.fields]
        field_labels = [f.label_zh for f in entry.fields]
        keywords_tokens = _tokenize_for_fts(
            " ".join([*entry.source_tables, *field_keys, *field_labels, entry.version, "数据模型"])
        )
        field_body = "\n".join(
            f"{f.key} {f.label_zh} {f.source_mapping} {f.formula_zh} {f.description_zh}"
            for f in entry.fields
        )
        body_tokens = _tokenize_for_fts(f"{entry.summary_zh}\n{field_body}")
        con.execute(
            """
            INSERT INTO kb_assets_fts
                (doc_id, workspace_id, doc_type, title_tokens, keywords_tokens, body_tokens)
            VALUES (?, ?, 'data_model', ?, ?, ?)
            """,
            (
                entry.entry_id,
                entry.workspace_id,
                title_tokens,
                keywords_tokens,
                body_tokens,
            ),
        )

    def _ensure_baseline_kb_assets_in_tx(
        self, con: sqlite3.Connection, ws_id: str
    ) -> None:
        """Idempotently pre-seed the 6 Qinglan Outdoor business glossaries & multimodal assets."""
        for spec in _baseline_kb_asset_specs():
            base_id = str(spec["asset_id"])
            disambig_id = f"{base_id}_{ws_id[-6:]}"
            already_in_ws = con.execute(
                """
                SELECT 1 FROM kb_assets
                WHERE workspace_id = ? AND (asset_id = ? OR asset_id = ?)
                LIMIT 1
                """,
                (ws_id, base_id, disambig_id),
            ).fetchone()
            if already_in_ws is not None:
                continue

            clash = con.execute(
                "SELECT workspace_id FROM kb_assets WHERE asset_id = ?",
                (base_id,),
            ).fetchone()
            asset_id = base_id if clash is None else disambig_id
            created_at = str(spec["created_at"])
            bound_tables = list(spec["bound_tables"])
            bound_fields = list(spec["bound_fields"])
            keywords = list(spec["keywords"])
            media_svg = str(spec.get("media_svg") or "")
            if media_svg:
                media_svg = _sanitize_svg_text(media_svg)
            metadata_json = _build_asset_metadata_json(
                asset_id=asset_id,
                workspace_id=ws_id,
                asset_kind=spec["asset_kind"],
                library_scope=spec["library_scope"],
                owner_bu=spec["owner_bu"],
                access_tier=spec["access_tier"],
                version=str(spec.get("version") or "v1.0.0"),
                mime_type=str(spec.get("mime_type") or "text/markdown"),
                bound_tables=bound_tables,
                bound_fields=bound_fields,
                keywords=keywords,
                content_md=str(spec["content_md"]),
                media_svg=media_svg,
                source_ref=str(spec.get("source_ref") or f"seed:{base_id}"),
                domain_zh=str(spec.get("domain_zh") or "青岚轻户外企业知识库"),
                created_at=created_at,
            )
            con.execute(
                """
                INSERT INTO kb_assets
                    (asset_id, workspace_id, library_scope, asset_kind, lifecycle,
                     title_zh, summary_zh, content_md, mime_type, media_svg,
                     access_tier, owner_bu, bound_tables_json, bound_fields_json,
                     keywords_json, metadata_json, version, source_ref, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'active_kb', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    asset_id,
                    ws_id,
                    spec["library_scope"],
                    spec["asset_kind"],
                    str(spec["title_zh"]),
                    str(spec["summary_zh"]),
                    str(spec["content_md"]),
                    str(spec.get("mime_type") or "text/markdown"),
                    media_svg,
                    spec["access_tier"],
                    spec["owner_bu"],
                    json.dumps(bound_tables, ensure_ascii=False),
                    json.dumps(bound_fields, ensure_ascii=False),
                    json.dumps(keywords, ensure_ascii=False),
                    json.dumps(metadata_json, ensure_ascii=False),
                    str(spec.get("version") or "v1.0.0"),
                    str(spec.get("source_ref") or f"seed:{base_id}"),
                    created_at,
                    created_at,
                ),
            )
            inserted_row = con.execute(
                "SELECT * FROM kb_assets WHERE workspace_id = ? AND asset_id = ?",
                (ws_id, asset_id),
            ).fetchone()
            if inserted_row is not None:
                self._upsert_kb_asset_fts_in_tx(con, self._row_to_kb_asset(inserted_row))

    def _ensure_fts_index_synced_in_tx(
        self, con: sqlite3.Connection, ws_id: str
    ) -> None:
        """Guarantee `kb_assets_fts` matches active `kb_assets` + active `knowledge_base_entries`."""
        expected_asset_ids = {
            str(r["asset_id"])
            for r in con.execute(
                "SELECT asset_id FROM kb_assets WHERE workspace_id = ? AND lifecycle = 'active_kb'",
                (ws_id,),
            ).fetchall()
        }
        expected_entry_ids = {
            str(r["entry_id"])
            for r in con.execute(
                "SELECT entry_id FROM knowledge_base_entries WHERE workspace_id = ? AND status = 'active'",
                (ws_id,),
            ).fetchall()
        }
        expected_all = expected_asset_ids | expected_entry_ids
        indexed_ids = {
            str(r["doc_id"])
            for r in con.execute(
                "SELECT doc_id FROM kb_assets_fts WHERE workspace_id = ?",
                (ws_id,),
            ).fetchall()
        }
        if indexed_ids == expected_all:
            return
        con.execute("DELETE FROM kb_assets_fts WHERE workspace_id = ?", (ws_id,))
        for r in con.execute(
            "SELECT * FROM kb_assets WHERE workspace_id = ? AND lifecycle = 'active_kb'",
            (ws_id,),
        ).fetchall():
            self._upsert_kb_asset_fts_in_tx(con, self._row_to_kb_asset(r))
        for r in con.execute(
            "SELECT * FROM knowledge_base_entries WHERE workspace_id = ? AND status = 'active'",
            (ws_id,),
        ).fetchall():
            self._upsert_kb_entry_fts_in_tx(con, self._row_to_kb_entry(r))

    def _load_elevated_resources_ro(
        self,
        con: sqlite3.Connection,
        ws_id: str,
        actor_bu: BuId,
    ) -> tuple[set[str], set[str]]:
        """Load active cross-BU grants & org elevation grants on an existing RO SQLite connection."""
        now = datetime.now(timezone.utc)
        c_rows = con.execute(
            """
            SELECT target_resource, expires_at
            FROM cross_bu_grants
            WHERE workspace_id = ? AND grantee_bu = ? AND revoked = 0
            """,
            (ws_id, actor_bu),
        ).fetchall()
        active_grants = {
            str(r["target_resource"])
            for r in c_rows
            if _parse_iso_utc(str(r["expires_at"])) > now
        }
        o_rows = con.execute(
            """
            SELECT target_table
            FROM org_access_grants
            WHERE workspace_id = ? AND grantee_bu = ? AND status = 'active'
            """,
            (ws_id, actor_bu),
        ).fetchall()
        active_org_grants = {str(r["target_table"]) for r in o_rows}
        return active_grants, active_org_grants

    def list_kb_assets(
        self,
        workspace_id: str,
        *,
        actor_bu: BuId = "federation_mediator",
        actor_role: str = "bu_analyst",
        library_scope: KbLibraryScopeFilter = "all",
    ) -> list[KbAssetRecord]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        ws = self.get_workspace(ws_id)
        self._ensure_workspace_bootstrapped(ws_id, seeded=ws.seeded)
        con = self._ro_connect()
        active_grants, active_org_grants = self._load_elevated_resources_ro(con, ws_id, actor_bu)
        elevated = active_grants | active_org_grants
        rows = con.execute(
            """
            SELECT * FROM kb_assets
            WHERE workspace_id = ? AND lifecycle = 'active_kb'
            ORDER BY created_at DESC, asset_id ASC
            """,
            (ws_id,),
        ).fetchall()
        assets = [self._row_to_kb_asset(r) for r in rows]
        visible = [
            a
            for a in assets
            if _is_asset_visible_to_actor(
                owner_bu=a.owner_bu,
                access_tier=a.access_tier,
                resource_id=a.asset_id,
                actor_bu=actor_bu,
                actor_role=actor_role,
                elevated_resources=elevated,
            )
        ]
        if library_scope != "all":
            visible = [a for a in visible if a.library_scope == library_scope]
        return visible

    def get_kb_asset(
        self,
        workspace_id: str,
        asset_id: str,
        actor_bu: BuId = "federation_mediator",
        actor_role: str = "bu_analyst",
    ) -> KbAssetRecord:
        """Read FULL KB asset metadata + full `content_md` + sanitized `media_svg` under strict PEP."""
        ws_id = _validate_id(workspace_id, "workspace_id")
        ws = self.get_workspace(ws_id)
        self._ensure_workspace_bootstrapped(ws_id, seeded=ws.seeded)
        con = self._ro_connect()
        row = con.execute(
            """
            SELECT * FROM kb_assets
            WHERE workspace_id = ? AND asset_id = ? AND lifecycle = 'active_kb'
            LIMIT 1
            """,
            (ws_id, asset_id),
        ).fetchone()
        if row is None:
            raise StoreNotFoundError(
                "kb_asset_not_found",
                f"Knowledge base asset {asset_id!r} not found in workspace {ws_id!r}.",
            )
        asset = self._row_to_kb_asset(row)
        active_grants, active_org_grants = self._load_elevated_resources_ro(con, ws_id, actor_bu)
        elevated = active_grants | active_org_grants
        if not _is_asset_visible_to_actor(
            owner_bu=asset.owner_bu,
            access_tier=asset.access_tier,
            resource_id=asset.asset_id,
            actor_bu=actor_bu,
            actor_role=actor_role,
            elevated_resources=elevated,
        ):
            raise StorePermissionError(
                "kb_asset_access_denied",
                f"Access denied to KB asset {asset_id!r} for actor_bu={actor_bu!r} "
                f"(tier={asset.access_tier}, owner_bu={asset.owner_bu}).",
            )
        if asset.media_svg:
            asset = asset.model_copy(update={"media_svg": _sanitize_svg_text(asset.media_svg)})
        return asset

    def create_kb_asset(
        self,
        *,
        workspace_id: str,
        title_zh: str,
        asset_kind: Literal["glossary", "doc_multimodal"],
        library_scope: KbLibraryScope,
        summary_zh: str,
        content_md: str,
        access_tier: AccessTier,
        owner_bu: BuId,
        bound_tables: list[str] | None = None,
        bound_fields: list[str] | None = None,
        keywords: list[str] | None = None,
        mime_type: str = "text/markdown",
        media_svg: str = "",
        source_upload_id: str | None = None,
    ) -> KbAssetRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)

        cleaned_tables = list(dict.fromkeys(str(t).strip() for t in (bound_tables or []) if str(t).strip()))
        cleaned_fields = list(dict.fromkeys(str(f).strip() for f in (bound_fields or []) if str(f).strip()))
        cleaned_keywords = list(dict.fromkeys(str(k).strip() for k in (keywords or []) if str(k).strip()))

        clean_svg = _sanitize_svg_text(media_svg) if media_svg.strip() else ""
        source_ref = "manual:workbench"
        eff_mime = mime_type.strip() or "text/markdown"

        if source_upload_id:
            upload = self.get_uploaded_file(ws_id, source_upload_id.strip())
            if upload is None:
                raise StoreNotFoundError(
                    "upload_not_found",
                    f"工作区 {ws_id!r} 中未找到上传文件 {source_upload_id!r}。",
                )
            source_ref = f"upload:{upload.upload_id}"
            if not clean_svg and upload.kind == "svg":
                svg_path = (self.data_dir / upload.relative_path).resolve()
                if self.data_dir.resolve() in svg_path.parents and svg_path.is_file():
                    clean_svg = _sanitize_svg_text(svg_path.read_text(encoding="utf-8", errors="replace"))
                    eff_mime = "image/svg+xml"
            elif eff_mime == "text/markdown" and upload.kind in _MULTIMODAL_MIME_BY_KIND:
                eff_mime = _MULTIMODAL_MIME_BY_KIND[upload.kind]

        asset_id = f"kba_{uuid4().hex[:12]}"
        now = utc_now_rfc3339()
        metadata_json = _build_asset_metadata_json(
            asset_id=asset_id,
            workspace_id=ws_id,
            asset_kind=asset_kind,
            library_scope=library_scope,
            owner_bu=owner_bu,
            access_tier=access_tier,
            version="v1.0.0",
            mime_type=eff_mime,
            bound_tables=cleaned_tables,
            bound_fields=cleaned_fields,
            keywords=cleaned_keywords,
            content_md=content_md.strip(),
            media_svg=clean_svg,
            source_ref=source_ref,
            domain_zh=("业务词典与指标口径" if asset_kind == "glossary" else "文档与多模态知识资产"),
            created_at=now,
        )

        with self._tx(immediate=True) as con:
            self._ensure_baseline_kb_assets_in_tx(con, ws_id)
            con.execute(
                """
                INSERT INTO kb_assets
                    (asset_id, workspace_id, library_scope, asset_kind, lifecycle,
                     title_zh, summary_zh, content_md, mime_type, media_svg,
                     access_tier, owner_bu, bound_tables_json, bound_fields_json,
                     keywords_json, metadata_json, version, source_ref, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'active_kb', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'v1.0.0', ?, ?, ?)
                """,
                (
                    asset_id,
                    ws_id,
                    library_scope,
                    asset_kind,
                    title_zh.strip(),
                    summary_zh.strip(),
                    content_md.strip(),
                    eff_mime,
                    clean_svg,
                    access_tier,
                    owner_bu,
                    json.dumps(cleaned_tables, ensure_ascii=False),
                    json.dumps(cleaned_fields, ensure_ascii=False),
                    json.dumps(cleaned_keywords, ensure_ascii=False),
                    json.dumps(metadata_json, ensure_ascii=False),
                    source_ref,
                    now,
                    now,
                ),
            )
            row = con.execute(
                "SELECT * FROM kb_assets WHERE workspace_id = ? AND asset_id = ?",
                (ws_id, asset_id),
            ).fetchone()
            assert row is not None
            record = self._row_to_kb_asset(row)
            self._upsert_kb_asset_fts_in_tx(con, record)
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            return record

    def get_kb_catalog(
        self,
        workspace_id: str,
        *,
        actor_bu: BuId = "federation_mediator",
        actor_role: str = "bu_analyst",
        library_scope: KbLibraryScopeFilter = "all",
        include_content: bool = True,
    ) -> KbCatalogResponse:
        ws_id = _validate_id(workspace_id, "workspace_id")
        ws = self.get_workspace(ws_id)
        self._ensure_workspace_bootstrapped(ws_id, seeded=ws.seeded)
        con = self._ro_connect()
        active_grants, active_org_grants = self._load_elevated_resources_ro(con, ws_id, actor_bu)
        elevated = active_grants | active_org_grants

        entry_rows = con.execute(
            """
            SELECT * FROM knowledge_base_entries
            WHERE workspace_id = ?
            ORDER BY merged_at DESC, rowid DESC
            """,
            (ws_id,),
        ).fetchall()
        all_entries = [self._row_to_kb_entry(r) for r in entry_rows]

        if include_content:
            asset_rows = con.execute(
                """
                SELECT * FROM kb_assets
                WHERE workspace_id = ? AND lifecycle = 'active_kb'
                ORDER BY created_at DESC, asset_id ASC
                """,
                (ws_id,),
            ).fetchall()
        else:
            asset_rows = con.execute(
                """
                SELECT asset_id, workspace_id, library_scope, asset_kind, lifecycle,
                       title_zh, summary_zh, '' AS content_md, mime_type, '' AS media_svg,
                       access_tier, owner_bu, bound_tables_json, bound_fields_json,
                       keywords_json, metadata_json, version, source_ref, created_at, updated_at
                FROM kb_assets
                WHERE workspace_id = ? AND lifecycle = 'active_kb'
                ORDER BY created_at DESC, asset_id ASC
                """,
                (ws_id,),
            ).fetchall()
        all_assets = [self._row_to_kb_asset(r) for r in asset_rows]

        upload_rows = con.execute(
            """
            SELECT * FROM uploaded_files
            WHERE workspace_id = ?
            ORDER BY created_at DESC, upload_id DESC
            """,
            (ws_id,),
        ).fetchall()
        all_uploads = [self._row_to_uploaded_file(r) for r in upload_rows]

        raw_owner_by_table = {
            str(r["table_name"]): str(r["bu_id"])
            for r in con.execute(
                "SELECT table_name, bu_id FROM source_tables WHERE workspace_id = ?",
                (ws_id,),
            ).fetchall()
        }

        inbox_tables_all = self.annotate_sources_for_bu(
            ws_id,
            actor_bu,
            active_grant_resources=active_grants,
            actor_role=actor_role,
            active_org_grant_resources=active_org_grants,
        )
        owner_by_table = {
            s.table_name: raw_owner_by_table.get(s.table_name, s.bu_id)
            for s in inbox_tables_all
        }

        # PEP-filter assets and uploads
        permitted_assets = [
            a
            for a in all_assets
            if _is_asset_visible_to_actor(
                owner_bu=a.owner_bu,
                access_tier=a.access_tier,
                resource_id=a.asset_id,
                actor_bu=actor_bu,
                actor_role=actor_role,
                elevated_resources=elevated,
            )
        ]
        permitted_uploads = [
            u
            for u in all_uploads
            if _is_asset_visible_to_actor(
                owner_bu=u.bu_id,
                access_tier=u.access_tier,
                resource_id=u.table_name,
                actor_bu=actor_bu,
                actor_role=actor_role,
                elevated_resources=elevated,
            )
        ]

        active_models_all = [e for e in all_entries if e.status == "active"]
        archived_models_all = [e for e in all_entries if e.status != "active"]
        model_scope_by_id: dict[str, KbLibraryScope] = {
            e.entry_id: _infer_model_library_scope(e, owner_by_table) for e in all_entries
        }

        # Compute PEP-filtered library counts across all scopes
        counts = {"shared": 0, "fin_bu": 0, "ecom_bu": 0}
        for e in active_models_all:
            counts[model_scope_by_id[e.entry_id]] += 1
        for a in permitted_assets:
            counts[a.library_scope] += 1
        library_counts = KbLibraryCounts(
            all=counts["shared"] + counts["fin_bu"] + counts["ecom_bu"],
            shared=counts["shared"],
            fin_bu=counts["fin_bu"],
            ecom_bu=counts["ecom_bu"],
        )

        # Apply library_scope filter
        if library_scope == "all":
            active_models = active_models_all
            archived_models = archived_models_all
            scoped_assets = permitted_assets
            inbox_uploads = permitted_uploads
            inbox_tables = inbox_tables_all
        else:
            active_models = [
                e for e in active_models_all if model_scope_by_id[e.entry_id] == library_scope
            ]
            archived_models = [
                e for e in archived_models_all if model_scope_by_id[e.entry_id] == library_scope
            ]
            scoped_assets = [a for a in permitted_assets if a.library_scope == library_scope]
            if library_scope == "shared":
                inbox_uploads = [
                    u
                    for u in permitted_uploads
                    if u.bu_id == "federation_mediator" or u.access_tier == "SHARED_CONTRACT"
                ]
                inbox_tables = [
                    t
                    for t in inbox_tables_all
                    if t.access_tier == "SHARED_CONTRACT"
                    or owner_by_table.get(t.table_name) == "federation_mediator"
                ]
            else:
                inbox_uploads = [u for u in permitted_uploads if u.bu_id == library_scope]
                inbox_tables = [
                    t
                    for t in inbox_tables_all
                    if owner_by_table.get(t.table_name, t.bu_id) == library_scope
                ]

        glossary_assets = [a for a in scoped_assets if a.asset_kind == "glossary"]
        doc_multimodal_assets = [a for a in scoped_assets if a.asset_kind == "doc_multimodal"]

        return KbCatalogResponse(
            workspace_id=ws_id,
            actor_bu=actor_bu,
            actor_role=actor_role,
            library_scope=library_scope,
            library_counts=library_counts,
            active_models=active_models,
            archived_models=archived_models,
            glossary_assets=glossary_assets,
            doc_multimodal_assets=doc_multimodal_assets,
            inbox_uploads=inbox_uploads,
            inbox_tables=inbox_tables,
        )

    def search_kb_bm25(
        self,
        workspace_id: str,
        *,
        query: str,
        actor_bu: BuId = "federation_mediator",
        actor_role: str = "bu_analyst",
        library_scope: KbLibraryScopeFilter = "all",
        limit: int = 10,
    ) -> list[KbSearchHit]:
        """Run PEP-enforced SQLite FTS5 BM25 search across kb_assets & active knowledge_base_entries."""
        ws_id = _validate_id(workspace_id, "workspace_id")
        ws = self.get_workspace(ws_id)
        self._ensure_workspace_bootstrapped(ws_id, seeded=ws.seeded)
        bounded_limit = max(1, min(int(limit), 50))
        cleaned_query = (query or "").strip()
        if not cleaned_query:
            return []

        strict_expr, relaxed_expr = _build_fts5_queries(cleaned_query)
        if not strict_expr and not relaxed_expr:
            return []

        con = self._ro_connect()
        active_grants, active_org_grants = self._load_elevated_resources_ro(con, ws_id, actor_bu)
        elevated = active_grants | active_org_grants

        candidate_scores: dict[str, tuple[str, float]] = {}
        fetch_cap = max(bounded_limit * 4, 24)

        if strict_expr:
            strict_rows = con.execute(
                """
                SELECT doc_id, doc_type, bm25(kb_assets_fts, 10.0, 6.0, 1.0) AS rank_score
                FROM kb_assets_fts
                WHERE workspace_id = ? AND kb_assets_fts MATCH ?
                ORDER BY rank_score ASC
                LIMIT ?
                """,
                (ws_id, strict_expr, fetch_cap),
            ).fetchall()
            for r in strict_rows:
                doc_id = str(r["doc_id"])
                pos_score = round(max(0.01, -float(r["rank_score"])) + 100.0, 4)
                candidate_scores[doc_id] = (str(r["doc_type"]), pos_score)

        if relaxed_expr and relaxed_expr != strict_expr and len(candidate_scores) < fetch_cap:
            relaxed_rows = con.execute(
                """
                SELECT doc_id, doc_type, bm25(kb_assets_fts, 10.0, 6.0, 1.0) AS rank_score
                FROM kb_assets_fts
                WHERE workspace_id = ? AND kb_assets_fts MATCH ?
                ORDER BY rank_score ASC
                LIMIT ?
                """,
                (ws_id, relaxed_expr, fetch_cap),
            ).fetchall()
            for r in relaxed_rows:
                doc_id = str(r["doc_id"])
                if doc_id not in candidate_scores:
                    pos_score = round(max(0.01, -float(r["rank_score"])), 4)
                    candidate_scores[doc_id] = (str(r["doc_type"]), pos_score)

        if not candidate_scores:
            return []

        # Hydrate ONLY matched candidate IDs via WHERE IN (avoids loading every row at 100x scale!)
        matched_asset_ids = [doc_id for doc_id, (dt, _) in candidate_scores.items() if dt == "asset"]
        matched_entry_ids = [doc_id for doc_id, (dt, _) in candidate_scores.items() if dt != "asset"]

        asset_map: dict[str, KbAssetRecord] = {}
        if matched_asset_ids:
            ph = ", ".join("?" for _ in matched_asset_ids)
            for r in con.execute(
                f"""
                SELECT asset_id, workspace_id, library_scope, asset_kind, lifecycle,
                       title_zh, summary_zh, content_md, mime_type, '' AS media_svg,
                       access_tier, owner_bu, bound_tables_json, bound_fields_json,
                       keywords_json, metadata_json, version, source_ref, created_at, updated_at
                FROM kb_assets
                WHERE workspace_id = ? AND lifecycle = 'active_kb' AND asset_id IN ({ph})
                """,
                [ws_id, *matched_asset_ids],
            ).fetchall():
                asset_map[str(r["asset_id"])] = self._row_to_kb_asset(r)

        entry_map: dict[str, KnowledgeBaseEntryRecord] = {}
        owner_by_table: dict[str, str] = {}
        if matched_entry_ids:
            ph = ", ".join("?" for _ in matched_entry_ids)
            for r in con.execute(
                f"""
                SELECT * FROM knowledge_base_entries
                WHERE workspace_id = ? AND status = 'active' AND entry_id IN ({ph})
                """,
                [ws_id, *matched_entry_ids],
            ).fetchall():
                entry_map[str(r["entry_id"])] = self._row_to_kb_entry(r)
            ref_tables = sorted({t for e in entry_map.values() for t in e.source_tables})
            if ref_tables:
                tph = ", ".join("?" for _ in ref_tables)
                owner_by_table = {
                    str(r["table_name"]): str(r["bu_id"])
                    for r in con.execute(
                        f"SELECT table_name, bu_id FROM source_tables WHERE workspace_id = ? AND table_name IN ({tph})",
                        [ws_id, *ref_tables],
                    ).fetchall()
                }

        ranked = sorted(candidate_scores.items(), key=lambda item: (-item[1][1], item[0]))
        hits: list[KbSearchHit] = []
        for doc_id, (doc_type, score) in ranked:
            if len(hits) >= bounded_limit:
                break
            if doc_type == "asset":
                asset = asset_map.get(doc_id)
                if asset is None:
                    continue
                if not _is_asset_visible_to_actor(
                    owner_bu=asset.owner_bu,
                    access_tier=asset.access_tier,
                    resource_id=asset.asset_id,
                    actor_bu=actor_bu,
                    actor_role=actor_role,
                    elevated_resources=elevated,
                ):
                    continue
                if library_scope != "all" and asset.library_scope != library_scope:
                    continue
                snippet = _make_search_snippet(
                    cleaned_query,
                    f"{asset.summary_zh}\n{asset.content_md}",
                )
                hits.append(
                    KbSearchHit(
                        asset_id=asset.asset_id,
                        asset_kind=asset.asset_kind,
                        library_scope=asset.library_scope,
                        title_zh=asset.title_zh,
                        summary_zh=asset.summary_zh,
                        snippet_zh=snippet,
                        score=score,
                        access_tier=asset.access_tier,
                        owner_bu=asset.owner_bu,
                        bound_tables=list(asset.bound_tables),
                        bound_fields=list(asset.bound_fields),
                        metadata_json=dict(asset.metadata_json),
                    )
                )
            else:
                entry = entry_map.get(doc_id)
                if entry is None:
                    continue
                model_scope = _infer_model_library_scope(entry, owner_by_table)
                if library_scope != "all" and model_scope != library_scope:
                    continue
                model_owner: BuId = (
                    "federation_mediator" if model_scope == "shared" else model_scope
                )
                field_keys = [f.key for f in entry.fields]
                field_text = "；".join(
                    f"{f.label_zh}({f.key}): {f.formula_zh or f.description_zh}"
                    for f in entry.fields
                )
                snippet = _make_search_snippet(
                    cleaned_query,
                    f"{entry.summary_zh}\n{field_text}",
                )
                hits.append(
                    KbSearchHit(
                        asset_id=entry.entry_id,
                        asset_kind="data_model",
                        library_scope=model_scope,
                        title_zh=entry.title_zh,
                        summary_zh=entry.summary_zh,
                        snippet_zh=snippet,
                        score=score,
                        access_tier="SHARED_CONTRACT",
                        owner_bu=model_owner,
                        bound_tables=list(entry.source_tables),
                        bound_fields=field_keys,
                        metadata_json=_build_model_metadata_json(entry, model_scope),
                    )
                )
        return hits

    def build_kb_graph(
        self,
        workspace_id: str,
        *,
        actor_bu: BuId = "federation_mediator",
        actor_role: str = "bu_analyst",
        library_scope: KbLibraryScopeFilter = "all",
        include_fields: bool = False,
        expand_node_id: str | None = None,
    ) -> KbGraphResponse:
        """Build the Obsidian-style bidirectional Enterprise Knowledge Graph with PEP boundary locks."""
        ws_id = _validate_id(workspace_id, "workspace_id")
        ws = self.get_workspace(ws_id)
        self._ensure_workspace_bootstrapped(ws_id, seeded=ws.seeded)
        con = self._ro_connect()
        active_grants, active_org_grants = self._load_elevated_resources_ro(con, ws_id, actor_bu)
        elevated = active_grants | active_org_grants

        dept_rows = con.execute(
            """
            SELECT * FROM org_departments
            WHERE workspace_id = ?
            ORDER BY
                CASE dept_id
                    WHEN 'federation_mediator' THEN 0
                    WHEN 'fin_bu' THEN 1
                    WHEN 'ecom_bu' THEN 2
                    ELSE 3
                END,
                created_at ASC
            """,
            (ws_id,),
        ).fetchall()
        entry_rows = con.execute(
            """
            SELECT * FROM knowledge_base_entries
            WHERE workspace_id = ? AND status = 'active'
            ORDER BY merged_at DESC, rowid DESC
            """,
            (ws_id,),
        ).fetchall()
        # Omit bulky media_svg when building graph metadata; keep content_md for doc cross-linking
        asset_rows = con.execute(
            """
            SELECT asset_id, workspace_id, library_scope, asset_kind, lifecycle,
                   title_zh, summary_zh,
                   CASE WHEN asset_kind = 'doc_multimodal' THEN content_md ELSE '' END AS content_md,
                   mime_type, '' AS media_svg,
                   access_tier, owner_bu, bound_tables_json, bound_fields_json,
                   keywords_json, metadata_json, version, source_ref, created_at, updated_at
            FROM kb_assets
            WHERE workspace_id = ? AND lifecycle = 'active_kb'
            ORDER BY created_at DESC, asset_id ASC
            """,
            (ws_id,),
        ).fetchall()
        raw_owner_by_table: dict[str, BuId] = {
            str(r["table_name"]): r["bu_id"]
            for r in con.execute(
                "SELECT table_name, bu_id FROM source_tables WHERE workspace_id = ?",
                (ws_id,),
            ).fetchall()
        }

        active_entries = [self._row_to_kb_entry(r) for r in entry_rows]
        all_assets = [self._row_to_kb_asset(r) for r in asset_rows]
        visible_assets = [
            a
            for a in all_assets
            if _is_asset_visible_to_actor(
                owner_bu=a.owner_bu,
                access_tier=a.access_tier,
                resource_id=a.asset_id,
                actor_bu=actor_bu,
                actor_role=actor_role,
                elevated_resources=elevated,
            )
        ]

        sources = self.annotate_sources_for_bu(
            ws_id,
            actor_bu,
            active_grant_resources=active_grants,
            actor_role=actor_role,
            active_org_grant_resources=active_org_grants,
        )
        owner_by_table: dict[str, BuId] = {
            s.table_name: raw_owner_by_table.get(s.table_name, s.bu_id) for s in sources
        }

        nodes_by_id: dict[str, KbGraphNode] = {}
        edges_by_id: dict[str, KbGraphEdge] = {}

        def _add_edge(
            source: str,
            target: str,
            kind: KbGraphEdgeKind,
            label_zh: str,
            *,
            dashed: bool = False,
        ) -> None:
            if source == target:
                return
            eid = f"edge:{kind}:{source}->{target}"
            if eid not in edges_by_id:
                edges_by_id[eid] = KbGraphEdge(
                    id=eid,
                    source=source,
                    target=target,
                    kind=kind,
                    label_zh=label_zh,
                    dashed=dashed,
                )

        # 1. Department nodes
        for d in dept_rows:
            dept_id = str(d["dept_id"])
            scope_bu: BuId = d["dsh_bu_scope"]
            lib_scope: KbLibraryScope = (
                "shared" if scope_bu == "federation_mediator" else scope_bu
            )
            nid = f"dept:{dept_id}"
            nodes_by_id[nid] = KbGraphNode(
                id=nid,
                kind="department",
                label_zh=str(d["name_zh"]),
                subtitle_zh=f"负责人 {d['owner_name']} · {d['description_zh'][:36]}",
                owner_bu=scope_bu,
                library_scope=lib_scope,
                access_tier="SHARED_CONTRACT",
                locked=False,
                bound_fields=[],
                metadata_json={
                    "dept_id": dept_id,
                    "owner_name": str(d["owner_name"]),
                    "dsh_bu_scope": scope_bu,
                    "accent_color": str(d["accent_color"]),
                },
            )

        # 2. Source table nodes (with PEP locked status, zero raw rows or PII values!)
        locked_tables: set[str] = set()
        table_fields_map: dict[str, list[tuple[str, str, AccessTier]]] = {}
        for src in sources:
            tname = src.table_name
            true_owner: BuId = owner_by_table.get(tname, src.bu_id)
            is_locked = (
                actor_role != "super_admin"
                and true_owner != actor_bu
                and (
                    src.access_tier == "PRIVATE_NEVER_CROSS"
                    or (src.access_tier == "ELEVATION_GATED" and not bool(src.preview_allowed))
                )
            )
            if is_locked:
                locked_tables.add(tname)

            safe_fields = list(_CANONICAL_TABLE_SAFE_FIELDS.get(tname, ()))
            table_fields_map[tname] = safe_fields
            table_scope: KbLibraryScope = (
                "shared"
                if (src.access_tier == "SHARED_CONTRACT" or true_owner == "federation_mediator")
                else true_owner
            )
            nid = f"table:{tname}"
            tier_zh = _GRAPH_TIER_ZH.get(src.access_tier, src.access_tier)
            nodes_by_id[nid] = KbGraphNode(
                id=nid,
                kind="source_table",
                label_zh=_TABLE_LABEL_ZH.get(tname, tname),
                subtitle_zh=(
                    f"{tname} · {tier_zh}（已锁定 · 403 隔离）"
                    if is_locked
                    else f"{tname} · {src.row_count:,} 行 · {tier_zh}"
                ),
                owner_bu=true_owner,
                library_scope=table_scope,
                access_tier=src.access_tier,
                locked=is_locked,
                bound_fields=[f[0] for f in safe_fields],
                metadata_json={
                    "schema_version": "cantir.kb.metadata.v2",
                    "table_name": tname,
                    "owner_bu": true_owner,
                    "access_tier": src.access_tier,
                    "post_silver_tier": src.post_silver_tier,
                    "row_count": src.row_count,
                    "locked": is_locked,
                    "access_status": src.access_status,
                },
                table_name=tname,
            )
            owner_dept = f"dept:{true_owner}"
            if owner_dept in nodes_by_id:
                _add_edge(nid, owner_dept, "owned_by", "归属部门")
            if is_locked:
                actor_dept = f"dept:{actor_bu}"
                if actor_dept in nodes_by_id:
                    _add_edge(
                        actor_dept,
                        nid,
                        "restricted_boundary",
                        "403 密级隔离（禁止原始跨部门读取）",
                        dashed=True,
                    )

        # 3. Canonical table-to-table join_key edges
        for left_tbl, right_tbl, join_label in _CANONICAL_TABLE_JOIN_EDGES:
            left_id = f"table:{left_tbl}"
            right_id = f"table:{right_tbl}"
            if left_id in nodes_by_id and right_id in nodes_by_id:
                edge_dashed = (left_tbl in locked_tables) or (right_tbl in locked_tables)
                _add_edge(left_id, right_id, "join_key", join_label, dashed=edge_dashed)

        # 4. Active data model nodes + cleanses_into edges + O(N) inverted indices for asset linking
        model_field_map: dict[str, list[KbSchemaField]] = {}
        models_by_table: dict[str, list[str]] = {}
        models_by_field: dict[str, list[str]] = {}
        for entry in active_entries:
            m_scope = _infer_model_library_scope(entry, owner_by_table)
            m_owner: BuId = "federation_mediator" if m_scope == "shared" else m_scope
            mid = f"model:{entry.entry_id}"
            model_field_map[mid] = list(entry.fields)
            for st in entry.source_tables:
                models_by_table.setdefault(st, []).append(mid)
            for fld in entry.fields:
                models_by_field.setdefault(fld.key, []).append(mid)
            nodes_by_id[mid] = KbGraphNode(
                id=mid,
                kind="data_model",
                label_zh=entry.title_zh,
                subtitle_zh=f"{entry.version} · {len(entry.fields) or entry.fields_count} 项治理字段 · 生效中",
                owner_bu=m_owner,
                library_scope=m_scope,
                access_tier="SHARED_CONTRACT",
                locked=False,
                bound_fields=[f.key for f in entry.fields],
                metadata_json=_build_model_metadata_json(entry, m_scope),
                entry_id=entry.entry_id,
            )
            owner_dept = f"dept:{m_owner}"
            if owner_dept in nodes_by_id:
                _add_edge(mid, owner_dept, "owned_by", "归属治理域")
            for src_tbl in entry.source_tables:
                tid = f"table:{src_tbl}"
                if tid in nodes_by_id:
                    is_tbl_locked = src_tbl in locked_tables
                    _add_edge(
                        tid,
                        mid,
                        "cleanses_into",
                        "只读清洗入模（k≥10 聚合）" if is_tbl_locked else "只读清洗入模",
                        dashed=is_tbl_locked,
                    )

        # 5. Glossary & Doc/Multimodal nodes + O(N) defines_concept / documents edges
        vip_gl_nids: list[str] = []
        mktg_gl_nids: list[str] = []
        rev_gl_nids: list[str] = []
        doc_assets_list: list[KbAssetRecord] = []
        for asset in visible_assets:
            aid = f"asset:{asset.asset_id}"
            kind: KbGraphNodeKind = (
                "glossary" if asset.asset_kind == "glossary" else "doc_multimodal"
            )
            if kind == "glossary":
                if asset.asset_id.startswith("kba_glossary_vip_v5_v6"):
                    vip_gl_nids.append(aid)
                elif asset.asset_id.startswith("kba_glossary_mktg_accrual"):
                    mktg_gl_nids.append(aid)
                elif asset.asset_id.startswith("kba_glossary_rev_bridge"):
                    rev_gl_nids.append(aid)
            else:
                doc_assets_list.append(asset)
            tier_zh = _GRAPH_TIER_ZH.get(asset.access_tier, asset.access_tier)
            nodes_by_id[aid] = KbGraphNode(
                id=aid,
                kind=kind,
                label_zh=asset.title_zh,
                subtitle_zh=(
                    f"业务词典 · {asset.version} · {tier_zh}"
                    if kind == "glossary"
                    else f"文档/多模态 ({asset.mime_type}) · {tier_zh}"
                ),
                owner_bu=asset.owner_bu,
                library_scope=asset.library_scope,
                access_tier=asset.access_tier,
                locked=False,
                bound_fields=list(asset.bound_fields),
                metadata_json=dict(asset.metadata_json),
                asset_id=asset.asset_id,
            )
            owner_dept = f"dept:{asset.owner_bu}"
            if owner_dept in nodes_by_id:
                _add_edge(aid, owner_dept, "owned_by", "归属部门")

            edge_kind: KbGraphEdgeKind = (
                "defines_concept" if kind == "glossary" else "documents"
            )
            table_edge_label = "定义业务口径" if kind == "glossary" else "文档/架构关联"
            model_edge_label = "约束模型口径" if kind == "glossary" else "业务背景说明"

            matched_mids: list[str] = []
            seen_mids: set[str] = set()
            for bt in asset.bound_tables:
                tid = f"table:{bt}"
                if tid in nodes_by_id:
                    _add_edge(
                        aid,
                        tid,
                        edge_kind,
                        table_edge_label,
                        dashed=(bt in locked_tables),
                    )
                for mid in models_by_table.get(bt, ()):
                    if mid not in seen_mids:
                        seen_mids.add(mid)
                        matched_mids.append(mid)
            for bf in asset.bound_fields:
                for mid in models_by_field.get(bf, ()):
                    if mid not in seen_mids:
                        seen_mids.add(mid)
                        matched_mids.append(mid)
            for mid in matched_mids:
                _add_edge(aid, mid, edge_kind, model_edge_label)

        # Cross-link doc_multimodal assets to canonical glossaries in O(|docs|)
        for doc_asset in doc_assets_list:
            doc_nid = f"asset:{doc_asset.asset_id}"
            doc_text = f"{doc_asset.title_zh} {doc_asset.summary_zh} {doc_asset.content_md} {' '.join(doc_asset.keywords)}".upper()
            if vip_gl_nids and ("V5" in doc_text or "V6" in doc_text or "VIP" in doc_text):
                for gl_nid in vip_gl_nids:
                    _add_edge(doc_nid, gl_nid, "documents", "引用 V5/V6 高价值客群口径")
            if mktg_gl_nids and ("ROI" in doc_text or "营销" in doc_text):
                for gl_nid in mktg_gl_nids:
                    _add_edge(doc_nid, gl_nid, "documents", "引用全口径营销费标准")
            if rev_gl_nids and ("确收" in doc_text or "退货" in doc_text):
                for gl_nid in rev_gl_nids:
                    _add_edge(doc_nid, gl_nid, "documents", "引用三数确收桥口径")

        # 6. Optional field-layer expansion (`include_fields=True` or targeted `expand_node_id`)
        resolved_expand_id: str | None = None
        if expand_node_id and expand_node_id.strip():
            raw_exp = expand_node_id.strip()
            if raw_exp in nodes_by_id:
                resolved_expand_id = raw_exp
            elif f"table:{raw_exp}" in nodes_by_id:
                resolved_expand_id = f"table:{raw_exp}"
            elif f"model:{raw_exp}" in nodes_by_id:
                resolved_expand_id = f"model:{raw_exp}"
            elif f"asset:{raw_exp}" in nodes_by_id:
                resolved_expand_id = f"asset:{raw_exp}"

        expand_targets: set[str] = set()
        if include_fields:
            for nid, node in list(nodes_by_id.items()):
                if node.kind in ("data_model", "source_table"):
                    expand_targets.add(nid)
        elif resolved_expand_id is not None:
            expand_targets.add(resolved_expand_id)

        def _ensure_field_node(
            fkey: str,
            label_zh: str,
            tier: AccessTier,
            owner: BuId,
            scope: KbLibraryScope,
            subtitle_zh: str,
            meta: dict[str, Any],
        ) -> str:
            fid = f"field:{fkey}"
            if fid not in nodes_by_id:
                nodes_by_id[fid] = KbGraphNode(
                    id=fid,
                    kind="field",
                    label_zh=label_zh,
                    subtitle_zh=subtitle_zh,
                    owner_bu=owner,
                    library_scope=scope,
                    access_tier=tier,
                    locked=False,
                    bound_fields=[fkey],
                    metadata_json=meta,
                )
            return fid

        expanded_field_keys: set[str] = set()
        for target_nid in sorted(expand_targets):
            target_node = nodes_by_id.get(target_nid)
            if target_node is None:
                continue
            if target_node.kind == "data_model":
                for f in model_field_map.get(target_nid, []):
                    fid = _ensure_field_node(
                        f.key,
                        f"{f.label_zh} ({f.key})",
                        f.access_tier,
                        target_node.owner_bu,
                        target_node.library_scope,
                        f.formula_zh or f.description_zh or f.source_mapping,
                        {
                            "field_key": f.key,
                            "label_zh": f.label_zh,
                            "json_type": f.json_type,
                            "source_mapping": f.source_mapping,
                            "formula_zh": f.formula_zh,
                            "access_tier": f.access_tier,
                        },
                    )
                    expanded_field_keys.add(f.key)
                    _add_edge(target_nid, fid, "has_field", "包含治理字段")
            elif target_node.kind == "source_table" and target_node.table_name:
                for fkey, flabel, ftier in table_fields_map.get(target_node.table_name, []):
                    fid = _ensure_field_node(
                        fkey,
                        f"{flabel} ({fkey})",
                        ftier,
                        target_node.owner_bu,
                        target_node.library_scope,
                        f"{target_node.table_name}.{fkey}",
                        {
                            "field_key": fkey,
                            "label_zh": flabel,
                            "table_name": target_node.table_name,
                            "access_tier": ftier,
                        },
                    )
                    expanded_field_keys.add(fkey)
                    _add_edge(
                        target_nid,
                        fid,
                        "has_field",
                        "表结构字段",
                        dashed=target_node.locked,
                    )

        # Link visible glossaries/docs to any expanded fields they govern
        if expanded_field_keys:
            for asset in visible_assets:
                aid = f"asset:{asset.asset_id}"
                if aid not in nodes_by_id:
                    continue
                ekind: KbGraphEdgeKind = (
                    "defines_concept" if asset.asset_kind == "glossary" else "documents"
                )
                elabel = "定义字段口径" if asset.asset_kind == "glossary" else "文档提及字段"
                for bf in asset.bound_fields:
                    if bf in expanded_field_keys:
                        _add_edge(aid, f"field:{bf}", ekind, elabel)

        # 7. Optional library_scope subgraph filtering (never leave dangling edges!)
        if library_scope != "all":
            primary_ids = {
                nid
                for nid, node in nodes_by_id.items()
                if node.library_scope == library_scope
                or (
                    library_scope in ("fin_bu", "ecom_bu")
                    and node.owner_bu == library_scope
                )
            }
            if resolved_expand_id and resolved_expand_id in nodes_by_id:
                primary_ids.add(resolved_expand_id)
            keep_ids = set(primary_ids)
            for edge in edges_by_id.values():
                if edge.source in primary_ids:
                    keep_ids.add(edge.target)
                elif edge.target in primary_ids:
                    keep_ids.add(edge.source)
            final_nodes = [n for nid, n in nodes_by_id.items() if nid in keep_ids]
            final_edges = [
                e
                for e in edges_by_id.values()
                if e.source in keep_ids and e.target in keep_ids
            ]
        else:
            final_nodes = list(nodes_by_id.values())
            final_edges = list(edges_by_id.values())

        stats = KbGraphStats(
            node_count=len(final_nodes),
            edge_count=len(final_edges),
            model_count=sum(1 for n in final_nodes if n.kind == "data_model"),
            glossary_count=sum(1 for n in final_nodes if n.kind == "glossary"),
            doc_count=sum(1 for n in final_nodes if n.kind == "doc_multimodal"),
            table_count=sum(1 for n in final_nodes if n.kind == "source_table"),
            field_count=sum(1 for n in final_nodes if n.kind == "field"),
        )
        return KbGraphResponse(
            workspace_id=ws_id,
            include_fields=bool(include_fields or resolved_expand_id is not None),
            nodes=final_nodes,
            edges=final_edges,
            stats=stats,
        )


# ---------------------------------------------------------------------------
# Pure Deterministic Helpers for Uploads, Schema Compilation & Dirty Highlights
# ---------------------------------------------------------------------------

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MiB
_MAX_XLSX_UNCOMPRESSED_BYTES = 30 * 1024 * 1024
_ALLOWED_UPLOAD_EXTENSIONS: dict[str, UploadFileKind] = {
    ".csv": "csv",
    ".json": "json",
    ".md": "md",
    ".txt": "txt",
    ".xlsx": "xlsx",
    ".pdf": "pdf",
    ".png": "png",
    ".jpg": "jpg",
    ".jpeg": "jpeg",
    ".webp": "webp",
    ".svg": "svg",
}
_MULTIMODAL_UPLOAD_KINDS: frozenset[str] = frozenset(
    {"pdf", "png", "jpg", "jpeg", "webp", "svg"}
)
_MULTIMODAL_MIME_BY_KIND: dict[str, str] = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "svg": "image/svg+xml",
}
_GRAPH_TIER_ZH: dict[str, str] = {
    "PRIVATE_NEVER_CROSS": "绝密不跨境",
    "ELEVATION_GATED": "审批脱敏可见",
    "BOUNDARY_AGGREGATE": "仅聚合可见",
    "SHARED_CONTRACT": "共享口径",
}
_SVG_FORBIDDEN_TAG_RE = re.compile(
    r"<\s*(script|foreignObject|iframe|object|embed|applet|meta|link)\b[^>]*>.*?<\s*/\s*\1\s*>|"
    r"<\s*(script|foreignObject|iframe|object|embed|applet|meta|link)\b[^>]*/?\s*>",
    re.IGNORECASE | re.DOTALL,
)
_SVG_EVENT_ATTR_RE = re.compile(
    r"""\s+on[a-zA-Z]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""",
    re.IGNORECASE,
)
_SVG_DANGEROUS_URI_RE = re.compile(
    r"""(?:javascript|vbscript)\s*:|data\s*:\s*text/html""",
    re.IGNORECASE,
)
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
_ASCII_TOKEN_RE = re.compile(r"[a-zA-Z0-9]+(?:_[a-zA-Z0-9]+)*")
_T_PLUS_NUM_RE = re.compile(r"\b([a-zA-Z])\+([0-9]+)\b")
# Declarative Silver-first view-data SQL & unified field-key aliases (replaces ~380 LOC ad-hoc SQL)
_KB_CHANNEL_SKU_COLUMNS: tuple[tuple[str, str, str, AccessTier], ...] = (
    ("channel_id", "标准渠道编码", "string", "SHARED_CONTRACT"),
    ("channel_name_zh", "渠道中文名称", "string", "SHARED_CONTRACT"),
    ("campaign_id", "标准投放活动ID", "string", "SHARED_CONTRACT"),
    ("sku_key", "商品标准 SKU 编码", "string", "SHARED_CONTRACT"),
    ("sku_category", "商品核心品类", "string", "SHARED_CONTRACT"),
    ("is_active_channel", "是否活跃在投渠道", "boolean", "SHARED_CONTRACT"),
    ("order_count", "聚合有效订单数 (k≥10)", "integer", "BOUNDARY_AGGREGATE"),
)
_KB_METRIC_SPEC: dict[str, tuple[str, str, AccessTier, int]] = {
    "fiscal_month": ("财报归属月份", "string", "SHARED_CONTRACT", 0),
    "channel_id": ("标准渠道编码", "string", "SHARED_CONTRACT", 1),
    "gmv_paid_wan": ("电商支付 GMV (万元)", "number", "BOUNDARY_AGGREGATE", 2),
    "valid_order_wan": ("电商有效成交额 (万元)", "number", "BOUNDARY_AGGREGATE", 3),
    "t21_return_wan": ("T+21 跨期退货扣减 (万元)", "number", "BOUNDARY_AGGREGATE", 4),
    "fin_net_revenue_wan": ("财务净确收收入 (万元)", "number", "BOUNDARY_AGGREGATE", 5),
    "ecom_ad_spend_wan": ("电商直投广告费 (万元)", "number", "BOUNDARY_AGGREGATE", 6),
    "fin_accrued_mktg_wan": ("财务权责营销总计 (万元)", "number", "BOUNDARY_AGGREGATE", 7),
    "accrued_roi": ("财务口径综合 ROI", "number", "BOUNDARY_AGGREGATE", 8),
    "cm2_margin_wan": ("渠道贡献毛利 CM2 (万元)", "number", "BOUNDARY_AGGREGATE", 9),
}
_KB_METRIC_ALIASES: dict[str, str] = {
    "ecom_gmv_wan": "gmv_paid_wan",
    "ecom_valid_sales_wan": "valid_order_wan",
    "total_returns_t21_wan": "t21_return_wan",
    "fin_net_recognized_rev_wan": "fin_net_revenue_wan",
    "ecom_direct_ad_spend_wan": "ecom_ad_spend_wan",
    "direct_ad_spend_wan": "ecom_ad_spend_wan",
    "fin_total_accrued_mktg_wan": "fin_accrued_mktg_wan",
    "fin_total_mktg_wan": "fin_accrued_mktg_wan",
    "accrued_mktg_wan": "fin_accrued_mktg_wan",
    "net_roi_ratio": "accrued_roi",
    "fin_net_roi": "accrued_roi",
    "cm2_wan": "cm2_margin_wan",
}
_KB_REV_MKTG_METRIC_KEYS: frozenset[str] = frozenset(
    {
        "gmv_paid_wan",
        "valid_order_wan",
        "t21_return_wan",
        "fin_net_revenue_wan",
        "ecom_ad_spend_wan",
        "fin_accrued_mktg_wan",
        "accrued_roi",
        "cm2_margin_wan",
    }
)
_KB_REV_DEFAULT_KEYS: tuple[str, ...] = (
    "fiscal_month",
    "channel_id",
    "gmv_paid_wan",
    "valid_order_wan",
    "t21_return_wan",
    "fin_net_revenue_wan",
)
_KB_SILVER_SQL: dict[str, str] = {
    "channel_sku": """
        SELECT
            e.channel_id,
            COALESCE(ch.channel_name_zh, e.channel_id) AS channel_name_zh,
            MIN(e.campaign_id) AS campaign_id,
            e.sku_key,
            CASE (TRY_CAST(RIGHT(e.sku_key, 5) AS INTEGER) % 3)
                WHEN 0 THEN '轻量冲锋衣'
                WHEN 1 THEN '露营装备'
                ELSE '徒步背包'
            END AS sku_category,
            TRUE AS is_active_channel,
            CAST(COUNT(*) AS BIGINT) AS order_count
        FROM silver_ecom.event_fact e
        LEFT JOIN silver_ecom.entity ch
          ON ch.entity_type = 'channel' AND ch.channel_id = e.channel_id
        WHERE e.event_type = 'ORDER'
        GROUP BY e.channel_id, ch.channel_name_zh, e.sku_key
        HAVING COUNT(*) >= 10
        ORDER BY order_count DESC, e.channel_id ASC, e.sku_key ASC
        LIMIT ?
    """,
    "rev_mktg": """
        WITH fin_piv AS (
            SELECT
                fiscal_month,
                channel_id,
                ROUND(SUM(CASE WHEN entry_category = 'GROSS_GMV_BILLING' THEN amount_wan ELSE 0 END), 2) AS gmv_paid_wan,
                ROUND(ABS(SUM(CASE WHEN entry_category = 'PLATFORM_COUPON_CONTRA' THEN amount_wan ELSE 0 END)), 2) AS coupon_contra_wan,
                ROUND(ABS(SUM(CASE WHEN entry_category = 'RETURN_RESERVE_T21' THEN amount_wan ELSE 0 END)), 2) AS return_reserve_wan,
                ROUND(SUM(CASE WHEN entry_category = 'FIN_NET_RECOGNIZED_REVENUE' THEN amount_wan ELSE 0 END), 2) AS fin_net_revenue_wan,
                ROUND(SUM(CASE WHEN entry_category = 'FIN_DIRECT_AD_BILLING' THEN amount_wan ELSE 0 END), 2) AS ecom_ad_spend_wan,
                ROUND(SUM(CASE WHEN entry_category = 'FIN_TOTAL_ACCRUED_MKTG' THEN amount_wan ELSE 0 END), 2) AS fin_accrued_mktg_wan,
                ROUND(SUM(CASE WHEN entry_category = 'CM2_CONTRIBUTION_MARGIN' THEN amount_wan ELSE 0 END), 2) AS cm2_margin_wan
            FROM silver_fin.ledger_entry
            WHERE row_count >= 10
            GROUP BY fiscal_month, channel_id
        ),
        ecom_piv AS (
            SELECT
                fiscal_month,
                channel_id,
                ROUND(SUM(CASE WHEN entry_category = 'ECOM_VALID_SALES' THEN amount_wan ELSE 0 END), 2) AS valid_order_wan,
                ROUND(ABS(SUM(CASE WHEN entry_category = 'POST_DELIVERY_RETURN_T8_T21' THEN amount_wan ELSE 0 END)), 2) AS post_t21_return_wan
            FROM silver_ecom.ledger_entry
            WHERE row_count >= 10
            GROUP BY fiscal_month, channel_id
        )
        SELECT
            f.fiscal_month,
            f.channel_id,
            f.gmv_paid_wan,
            COALESCE(e.valid_order_wan, ROUND(f.gmv_paid_wan - f.coupon_contra_wan, 2)) AS valid_order_wan,
            COALESCE(e.post_t21_return_wan, f.return_reserve_wan) AS t21_return_wan,
            f.fin_net_revenue_wan,
            f.ecom_ad_spend_wan,
            f.fin_accrued_mktg_wan,
            CASE
                WHEN f.fin_accrued_mktg_wan > 0 THEN ROUND(f.fin_net_revenue_wan / f.fin_accrued_mktg_wan, 2)
                ELSE 0.0
            END AS accrued_roi,
            f.cm2_margin_wan
        FROM fin_piv f
        LEFT JOIN ecom_piv e
          ON e.fiscal_month = f.fiscal_month AND e.channel_id = f.channel_id
        ORDER BY
            CASE WHEN f.fiscal_month = '2026-10' THEN 0 ELSE 1 END,
            f.fiscal_month DESC,
            f.channel_id ASC
        LIMIT ?
    """,
    "fin_summary": """
        SELECT
            fiscal_month,
            channel_id,
            ROUND(SUM(amount_wan), 2) AS fin_net_revenue_wan
        FROM silver_fin.ledger_entry
        WHERE entry_category = 'FIN_NET_RECOGNIZED_REVENUE' AND row_count >= 10
        GROUP BY fiscal_month, channel_id
        ORDER BY
            CASE WHEN fiscal_month = '2026-10' THEN 0 ELSE 1 END,
            fiscal_month DESC,
            channel_id ASC
        LIMIT ?
    """,
}

_CANONICAL_TABLE_JOIN_EDGES: tuple[tuple[str, str, str], ...] = (
    ("ods_ch_order_events_raw", "fin_recognized_rev_gl", "按 渠道/月份 关联"),
    ("ods_ch_order_events_raw", "ods_erp_returns_clawbacks_raw", "按 订单号 关联"),
    ("ods_ch_order_events_raw", "dim_channel_campaign_map_dirty", "按 投放活动 关联"),
    ("ods_ad_spend_daily_raw", "fin_accrued_mktg_ledger", "按 渠道/月份 关联"),
    ("ods_ch_order_events_raw", "ods_wms_logistics_cost_raw", "按 订单号/SKU 关联"),
    ("ods_ch_order_events_raw", "ecom_sku_supplier_cost", "按 SKU 关联"),
)
_CANONICAL_TABLE_SAFE_FIELDS: dict[str, tuple[tuple[str, str, AccessTier], ...]] = {
    "ods_ch_order_events_raw": (
        ("channel_id", "渠道编码", "SHARED_CONTRACT"),
        ("campaign_id", "投放活动ID", "SHARED_CONTRACT"),
        ("sku_key", "商品标准SKU", "SHARED_CONTRACT"),
        ("event_ts_shanghai", "北京时间事件戳", "SHARED_CONTRACT"),
        ("net_amount_cny", "清洗后订单净额", "BOUNDARY_AGGREGATE"),
        ("gmv_paid_wan", "支付GMV(万元)", "BOUNDARY_AGGREGATE"),
    ),
    "ods_erp_returns_clawbacks_raw": (
        ("order_key", "关联订单主键", "BOUNDARY_AGGREGATE"),
        ("channel_id", "渠道编码", "SHARED_CONTRACT"),
        ("t21_return_wan", "T+21退货冲减(万元)", "BOUNDARY_AGGREGATE"),
        ("fiscal_month", "原订单归属月份", "SHARED_CONTRACT"),
    ),
    "ods_ad_spend_daily_raw": (
        ("channel_id", "渠道编码", "SHARED_CONTRACT"),
        ("campaign_id", "投放活动ID", "SHARED_CONTRACT"),
        ("fiscal_month", "投放月份", "SHARED_CONTRACT"),
        ("ecom_direct_ad_spend_wan", "电商直投消耗(万元)", "BOUNDARY_AGGREGATE"),
    ),
    "ods_wms_logistics_cost_raw": (
        ("order_key", "履约订单键", "BOUNDARY_AGGREGATE"),
        ("sku_key", "商品标准SKU", "SHARED_CONTRACT"),
        ("channel_id", "渠道编码", "SHARED_CONTRACT"),
        ("cm2_wan", "履约后二级毛利CM2", "BOUNDARY_AGGREGATE"),
    ),
    "ecom_sku_supplier_cost": (
        ("sku_key", "商品标准SKU", "SHARED_CONTRACT"),
        ("sku_category", "商品核心品类", "SHARED_CONTRACT"),
        ("cm2_wan", "毛利核算关联", "ELEVATION_GATED"),
    ),
    "ecom_ad_creatives_bids": (
        ("campaign_id", "投放活动ID", "SHARED_CONTRACT"),
        ("channel_id", "渠道编码", "SHARED_CONTRACT"),
    ),
    "dim_channel_campaign_map_dirty": (
        ("channel_id", "标准渠道编码", "SHARED_CONTRACT"),
        ("channel_name_zh", "渠道中文名", "SHARED_CONTRACT"),
        ("campaign_id", "标准投放活动ID", "SHARED_CONTRACT"),
        ("sku_category", "商品核心品类", "SHARED_CONTRACT"),
    ),
    "fin_accrued_mktg_ledger": (
        ("channel_id", "渠道编码", "SHARED_CONTRACT"),
        ("fiscal_month", "财报归属月份", "SHARED_CONTRACT"),
        ("fin_total_mktg_wan", "财务全口径营销费(万元)", "BOUNDARY_AGGREGATE"),
        ("net_roi_ratio", "财务净口径ROI", "SHARED_CONTRACT"),
        ("cm2_wan", "渠道二级贡献毛利CM2", "BOUNDARY_AGGREGATE"),
    ),
    "fin_recognized_rev_gl": (
        ("channel_id", "渠道编码", "SHARED_CONTRACT"),
        ("fiscal_month", "财报归属月份", "SHARED_CONTRACT"),
        ("valid_order_wan", "有效成交额(万元)", "BOUNDARY_AGGREGATE"),
        ("fin_net_revenue_wan", "财务净确收收入(万元)", "BOUNDARY_AGGREGATE"),
    ),
    "fin_company_pnl": (
        ("fiscal_month", "财报月份", "PRIVATE_NEVER_CROSS"),
    ),
    "fin_fixed_cost_payroll": (
        ("fiscal_month", "财报月份", "PRIVATE_NEVER_CROSS"),
    ),
}
_DEFAULT_KB_ENTITY_NAME_ZH = "青岚轻户外 · 跨部门经营与营销统一知识模型"
_DEFAULT_SEEDED_CANVAS_TABLES: tuple[str, ...] = (
    "ods_ch_order_events_raw",
    "fin_recognized_rev_gl",
    "fin_accrued_mktg_ledger",
    "ods_erp_returns_clawbacks_raw",
)


def _baseline_kb_entry_specs() -> list[dict[str, Any]]:
    """Canonical pre-seeded active Enterprise Knowledge Base entries for Qinglan Outdoor."""
    return [
        {
            "entry_id": "kbe_baseline_channel_sku",
            "title_zh": "《青岚轻户外 · 渠道与商品主数据标准库》",
            "summary_zh": "统一全渠道编码、活动归属与商品主数据标准，消除抖音/天猫/京东旧活动ID孤儿映射。",
            "source_tables": ["dim_channel_campaign_map_dirty", "ods_ch_order_events_raw"],
            "merged_at": "2026-10-01T08:00:00Z",
            "fields": [
                KbSchemaField(
                    key="channel_id",
                    label_zh="标准渠道编码",
                    json_type="string",
                    source_mapping="dim_channel_campaign_map_dirty.channel_id",
                    formula_zh="统一映射 CH1 抖音 / CH2 小红书 / CH3 天猫 / CH4 私域小程序",
                    access_tier="SHARED_CONTRACT",
                    selected=True,
                    description_zh="全公司主渠道唯一编码，消除首尾空格与渠道别名漂移。",
                ),
                KbSchemaField(
                    key="channel_name_zh",
                    label_zh="渠道中文名称",
                    json_type="string",
                    source_mapping="dim_channel_campaign_map_dirty.channel_name_zh",
                    formula_zh="按标准 channel_id 唯一关联官方中文名称",
                    access_tier="SHARED_CONTRACT",
                    selected=True,
                    description_zh="财务报表与电商看板统一展示的中文渠道名。",
                ),
                KbSchemaField(
                    key="campaign_id",
                    label_zh="标准投放活动ID",
                    json_type="string",
                    source_mapping="dim_channel_campaign_map_dirty.raw_campaign_id",
                    formula_zh="TRIM + UPPER 规范化，旧孤儿活动 ID 统一映射至对应主渠道归因池",
                    access_tier="SHARED_CONTRACT",
                    selected=True,
                    description_zh="消除抖音/天猫/京东历史孤儿活动 ID 导致的归因丢失。",
                ),
                KbSchemaField(
                    key="sku_key",
                    label_zh="商品标准 SKU 编码",
                    json_type="string",
                    source_mapping="ods_ch_order_events_raw.raw_sku_num",
                    formula_zh="将纯数字 SKU 左补零统一规范为 SKU-XXXXX 标准主键",
                    access_tier="SHARED_CONTRACT",
                    selected=True,
                    description_zh="打通订单、退货与仓储履约三套系统的商品主数据键。",
                ),
                KbSchemaField(
                    key="sku_category",
                    label_zh="商品核心品类",
                    json_type="string",
                    source_mapping="silver_ecom.entity.sku_category",
                    formula_zh="按轻量冲锋衣 / 露营装备 / 徒步背包三大主品类归集",
                    access_tier="SHARED_CONTRACT",
                    selected=True,
                    description_zh="用于跨部门品类毛利与退货率结构对比。",
                ),
                KbSchemaField(
                    key="is_active_channel",
                    label_zh="是否活跃在投渠道",
                    json_type="boolean",
                    source_mapping="dim_channel_campaign_map_dirty.is_active",
                    formula_zh="当月有效订单数 >= 10 且未停投时为 true",
                    access_tier="SHARED_CONTRACT",
                    selected=True,
                    description_zh="过滤历史测试与下线渠道，保证看板口径纯净。",
                ),
            ],
        },
        {
            "entry_id": "kbe_baseline_rev_recognition",
            "title_zh": "《青岚轻户外 · 财务收入确认与退货口径规范》",
            "summary_zh": "明确 2026-10 电商 GMV（3,200万）→ 有效成交（2,640万）→ 财务净确收（2,190万）的三数对账规则与 T+21 退货扣减口径。",
            "source_tables": [
                "fin_recognized_rev_gl",
                "ods_erp_returns_clawbacks_raw",
                "ods_ch_order_events_raw",
            ],
            "merged_at": "2026-10-01T08:05:00Z",
            "fields": [
                KbSchemaField(
                    key="fiscal_month",
                    label_zh="财报归属月份",
                    json_type="string",
                    source_mapping="fin_recognized_rev_gl.fiscal_month / ods_ch_order_events_raw.event_ts_utc",
                    formula_zh="统一将 UTC 时间戳转换为北京时间 (Asia/Shanghai, UTC+8) 后按 YYYY-MM 归集",
                    access_tier="SHARED_CONTRACT",
                    selected=True,
                    description_zh="消除月末晚间 UTC 跨月漂移，确保电商与财务按同一自然月对账。",
                ),
                KbSchemaField(
                    key="gmv_paid_wan",
                    label_zh="电商支付 GMV (万元)",
                    json_type="number",
                    source_mapping="ods_ch_order_events_raw.pay_amt_fen",
                    formula_zh="按 order_id 最新版本去重并剔除压测脏单后汇总支付额（分 ÷ 100 ÷ 10,000）",
                    access_tier="BOUNDARY_AGGREGATE",
                    selected=True,
                    description_zh="2026-10 电商支付口径基准：¥3,200 万（仅以 k>=10 聚合值跨部门可见）。",
                ),
                KbSchemaField(
                    key="valid_order_wan",
                    label_zh="电商有效成交额 (万元)",
                    json_type="number",
                    source_mapping="silver_ecom.ledger_entry[ECOM_VALID_SALES]",
                    formula_zh="gmv_paid_wan − 发货前 7 天取消及秒退金额 (PRE_SHIP_7D)",
                    access_tier="BOUNDARY_AGGREGATE",
                    selected=True,
                    description_zh="2026-10 三数桥中段：¥2,640 万，剔除发货前无效取消单。",
                ),
                KbSchemaField(
                    key="t21_return_wan",
                    label_zh="T+21 跨期退货扣减 (万元)",
                    json_type="number",
                    source_mapping="ods_erp_returns_clawbacks_raw.refund_amt_cny",
                    formula_zh="按 webhook_retry_seq 去重后，回溯原订单归属月扣减 8–21 天退货冲减额",
                    access_tier="BOUNDARY_AGGREGATE",
                    selected=True,
                    description_zh="解决直播电商跨月退货错配问题，避免单月收入与 ROI 虚高。",
                ),
                KbSchemaField(
                    key="fin_net_revenue_wan",
                    label_zh="财务净确收收入 (万元)",
                    json_type="number",
                    source_mapping="fin_recognized_rev_gl.recognized_rev_cny",
                    formula_zh="valid_order_wan − 平台补贴冲减 − t21_return_wan − 月末在途递延（ASC 606 净额法）",
                    access_tier="BOUNDARY_AGGREGATE",
                    selected=True,
                    description_zh="2026-10 财务总账权威净确收：¥2,190 万，作为跨部门考核统一收入基数。",
                ),
            ],
        },
    ]


def _default_kb_schema_fields() -> list[KbSchemaField]:
    return [
        KbSchemaField(
            key="channel_id",
            label_zh="渠道编码",
            json_type="string",
            source_mapping="silver_ecom.entity.channel_id",
            formula_zh="统一映射 CH1 抖音直播 / CH2 小红书 / CH3 天猫 / CH4 私域小程序",
            access_tier="SHARED_CONTRACT",
            selected=True,
            description_zh="跨部门唯一主渠道维度键，已去除首尾空格与大小写漂移。",
        ),
        KbSchemaField(
            key="fiscal_month",
            label_zh="财报归属月份",
            json_type="string",
            source_mapping="silver_ecom.event_fact.fiscal_month / silver_fin.ledger_entry.fiscal_month",
            formula_zh="统一由 UTC 转换为北京时间 (Asia/Shanghai, UTC+8) 后按 YYYY-MM 归集",
            access_tier="SHARED_CONTRACT",
            selected=True,
            description_zh="彻底消除月末晚间订单跨月飘移问题。",
        ),
        KbSchemaField(
            key="ecom_gmv_wan",
            label_zh="电商毛成交额 GMV (万元)",
            json_type="number",
            source_mapping="silver_ecom.ledger_entry[ECOM_GMV]",
            formula_zh="按 order_id 最新版本去重并剔除压测脏单后的支付总额 (pay_amt_fen ÷ 100 ÷ 10,000)",
            access_tier="BOUNDARY_AGGREGATE",
            selected=True,
            description_zh="电商前端披露口径，仅以 k>=10 聚合值跨部门可见。",
        ),
        KbSchemaField(
            key="ecom_valid_sales_wan",
            label_zh="电商有效成交额 (万元)",
            json_type="number",
            source_mapping="silver_ecom.ledger_entry[ECOM_VALID_SALES]",
            formula_zh="GMV − 发货前 7 天取消与退款 (PRE_SHIP_7D)",
            access_tier="BOUNDARY_AGGREGATE",
            selected=True,
            description_zh="三数桥中段：剔除发货前秒退后的有效发货成交额。",
        ),
        KbSchemaField(
            key="total_returns_t21_wan",
            label_zh="T+21 跨期退货冲减额 (万元)",
            json_type="number",
            source_mapping="silver_ecom.ledger_entry[RETURNS_T21]",
            formula_zh="去重 Webhook 重试后，按原订单归属月回溯的 8–21 天退货冲减总额",
            access_tier="BOUNDARY_AGGREGATE",
            selected=True,
            description_zh="解决电商签收月与退货月错配导致的高退货率盲区。",
        ),
        KbSchemaField(
            key="fin_net_recognized_rev_wan",
            label_zh="财务净确收收入 (万元)",
            json_type="number",
            source_mapping="silver_fin.ledger_entry[NET_RECOGNIZED_REV]",
            formula_zh="有效成交 − 平台补贴冲减 − T+21 退货 − 月末在途递延（ASC 606 净额法）",
            access_tier="BOUNDARY_AGGREGATE",
            selected=True,
            description_zh="财务总账权威确收口径，作为经营与 ROI 核算统一分子。",
        ),
        KbSchemaField(
            key="ecom_direct_ad_spend_wan",
            label_zh="电商直接广告投放 (万元)",
            json_type="number",
            source_mapping="silver_ecom.ledger_entry[DIRECT_AD_SPEND]",
            formula_zh="广告平台日消耗（含孤儿投放计划归集，spend_fen ÷ 100 ÷ 10,000）",
            access_tier="BOUNDARY_AGGREGATE",
            selected=True,
            description_zh="仅包含广告后台直投账单，不含达人坑位费与代理返点。",
        ),
        KbSchemaField(
            key="fin_total_accrued_mktg_wan",
            label_zh="财务全口径权责营销费 (万元)",
            json_type="number",
            source_mapping="silver_fin.ledger_entry[TOTAL_ACCRUED_MKTG]",
            formula_zh="直接投放 + KOL 固定坑位费 + 达人佣金计提 + 代理返点冲回（权责发生制）",
            access_tier="BOUNDARY_AGGREGATE",
            selected=True,
            description_zh="财务部权责发生制全量营销成本，消除渠道投放 ROI 虚高。",
        ),
        KbSchemaField(
            key="cm2_margin_wan",
            label_zh="渠道二级贡献毛利 CM2 (万元)",
            json_type="number",
            source_mapping="silver_cross_bu_bridge.cm2_wan",
            formula_zh="财务净确收 − 商品成本 COGS − 仓储履约与逆向运费 − 财务全口径营销费",
            access_tier="BOUNDARY_AGGREGATE",
            selected=True,
            description_zh="跨部门统一经营考核指标，真实反映各渠道赚钱能力。",
        ),
        KbSchemaField(
            key="net_roi_ratio",
            label_zh="财务净口径营销 ROI",
            json_type="number",
            source_mapping="silver_cross_bu_bridge.fin_net_roi",
            formula_zh="财务净确收收入 ÷ 财务全口径权责营销费",
            access_tier="SHARED_CONTRACT",
            selected=True,
            description_zh="跨部门共享预算分配口径，替代 GMV ÷ 直投消耗的虚高比值。",
        ),
    ]


def _compile_kb_json_schema(
    workspace_id: str,
    entity_name_zh: str,
    fields: list[KbSchemaField],
) -> tuple[dict[str, Any], str]:
    selected_fields = [f for f in fields if f.selected]
    properties: dict[str, Any] = {}
    required: list[str] = []
    for f in selected_fields:
        properties[f.key] = {
            "type": f.json_type,
            "title": f.label_zh,
            "description": f.description_zh,
            "x-source-mapping": f.source_mapping,
            "x-formula-zh": f.formula_zh,
            "x-access-tier": f.access_tier,
        }
        required.append(f.key)

    compiled: dict[str, Any] = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": entity_name_zh,
        "type": "object",
        "additionalProperties": False,
        "x-cantir-governance": {
            "workspace_id": workspace_id,
            "k_anonymity_min": 10,
            "source_mutation": "forbidden_read_only",
            "approval_policy": "dual_bu_business_confirm_plus_kb_admin_gate",
        },
        "required": required,
        "properties": properties,
    }
    sha = canonical_sha256(
        {
            "entity_name_zh": entity_name_zh,
            "fields": [f.model_dump() for f in fields],
            "compiled_json_schema": compiled,
        }
    )
    return compiled, sha


def _sanitize_upload_filename(
    raw_filename: str, requested_kind: str
) -> tuple[str, UploadFileKind, str]:
    cleaned = raw_filename.strip()
    if (
        not cleaned
        or "/" in cleaned
        or "\\" in cleaned
        or ".." in cleaned
        or "\x00" in cleaned
        or ":" in cleaned
        or cleaned.startswith(".")
    ):
        raise StoreValidationError(
            "invalid_filename_path_traversal",
            f"文件名 {raw_filename!r} 包含非法路径字符，已拒绝上传。",
        )
    ext = Path(cleaned).suffix.lower()
    if ext not in _ALLOWED_UPLOAD_EXTENSIONS:
        raise StoreValidationError(
            "unsupported_upload_extension",
            f"不支持的文件格式 {ext or '(无后缀)'}，仅支持 .csv / .json / .md / .txt / .xlsx / .pdf / .png / .jpg / .jpeg / .webp / .svg。",
        )
    inferred_kind = _ALLOWED_UPLOAD_EXTENSIONS[ext]
    if requested_kind not in ("auto", inferred_kind):
        raise StoreValidationError(
            "upload_kind_mismatch",
            f"声明的文件类型 {requested_kind!r} 与文件后缀 {ext!r} 不一致。",
        )
    stem = Path(cleaned).stem
    safe_stem = re.sub(r"[^a-zA-Z0-9_]+", "_", stem).strip("_").lower()[:48]
    if not safe_stem:
        safe_stem = f"doc_{hashlib.sha256(cleaned.encode('utf-8')).hexdigest()[:8]}"
    safe_name = f"{safe_stem}{ext}"
    return safe_name, inferred_kind, safe_stem


def _xlsx_col_ref_to_index(cell_ref: str) -> int:
    letters = "".join(ch for ch in cell_ref if ch.isalpha()).upper()
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return max(0, idx - 1)


def _parse_xlsx_rows(
    raw_bytes: bytes, *, max_rows: int = 2000
) -> tuple[list[str], list[dict[str, Any]], int]:
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes))
    except zipfile.BadZipFile as exc:
        raise StoreValidationError("invalid_xlsx_upload", "无法解析 .xlsx 文件（非有效压缩表结构）。") from exc

    with zf:
        total_uncompressed = sum(info.file_size for info in zf.infolist())
        if total_uncompressed > _MAX_XLSX_UNCOMPRESSED_BYTES:
            raise StoreValidationError("upload_too_large", "XLSX 解压后体积超出安全限制（30 MiB）。")

        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root_ss = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root_ss.iter():
                if si.tag.endswith("}si") or si.tag == "si":
                    parts = [
                        (t.text or "")
                        for t in si.iter()
                        if t.tag.endswith("}t") or t.tag == "t"
                    ]
                    shared_strings.append("".join(parts))

        sheet_names = sorted(
            n for n in zf.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
        )
        if not sheet_names:
            raise StoreValidationError("invalid_xlsx_upload", "XLSX 文件中未找到有效工作表。")

        sheet_root = ET.fromstring(zf.read(sheet_names[0]))
        raw_grid: list[list[str]] = []
        for row_el in sheet_root.iter():
            if not (row_el.tag.endswith("}row") or row_el.tag == "row"):
                continue
            row_vals: list[str] = []
            for cell in row_el:
                if not (cell.tag.endswith("}c") or cell.tag == "c"):
                    continue
                ref = cell.attrib.get("r", "")
                c_idx = _xlsx_col_ref_to_index(ref) if ref else len(row_vals)
                while len(row_vals) <= c_idx:
                    row_vals.append("")
                c_type = cell.attrib.get("t", "")
                val_text = ""
                if c_type == "inlineStr":
                    val_text = "".join(
                        (t.text or "")
                        for t in cell.iter()
                        if t.tag.endswith("}t") or t.tag == "t"
                    )
                else:
                    v_el = next(
                        (child for child in cell if child.tag.endswith("}v") or child.tag == "v"),
                        None,
                    )
                    if v_el is not None and v_el.text is not None:
                        if c_type == "s" and v_el.text.isdigit():
                            s_idx = int(v_el.text)
                            val_text = shared_strings[s_idx] if s_idx < len(shared_strings) else ""
                        else:
                            val_text = v_el.text
                row_vals[c_idx] = val_text
            if any(v.strip() for v in row_vals):
                raw_grid.append(row_vals)

        if not raw_grid:
            return [], [], 0

        headers = [h.strip() or f"col_{i + 1}" for i, h in enumerate(raw_grid[0])]
        data_rows = raw_grid[1:]
        total_rows = len(data_rows)
        dicts: list[dict[str, Any]] = []
        for r in data_rows[:max_rows]:
            padded = list(r) + [""] * max(0, len(headers) - len(r))
            dicts.append({headers[i]: padded[i] for i in range(len(headers))})
        return headers, dicts, total_rows


def _profile_uploaded_bytes(raw_bytes: bytes, kind: UploadFileKind) -> tuple[int, list[str], str]:
    if kind == "xlsx":
        headers, rows, total_rows = _parse_xlsx_rows(raw_bytes, max_rows=5)
        snippet = json.dumps(rows[:2], ensure_ascii=False)[:300]
        return total_rows, headers, snippet

    if kind in _MULTIMODAL_UPLOAD_KINDS:
        file_sha = hashlib.sha256(raw_bytes).hexdigest()
        mime = _MULTIMODAL_MIME_BY_KIND.get(kind, "application/octet-stream")
        cols = ["asset_type", "mime_type", "byte_size", "sha256_prefix", "summary"]
        if kind == "svg":
            svg_text = raw_bytes.decode("utf-8", errors="replace")
            extracted = _extract_svg_text_summary(svg_text)
            summary = (
                f"SVG 矢量架构图（{len(raw_bytes):,} 字节，SHA-256: {file_sha[:12]}…）：{extracted}"
                if extracted
                else f"SVG 矢量图资产（{len(raw_bytes):,} 字节，SHA-256: {file_sha[:12]}…）"
            )
            return 1, cols, summary[:300]
        if kind == "pdf":
            summary = f"PDF 文档资产（{len(raw_bytes):,} 字节，SHA-256: {file_sha[:12]}…）"
            return 1, cols, summary
        dim_hint = _inspect_image_dimensions(raw_bytes, kind)
        dim_part = f"，尺寸 {dim_hint}" if dim_hint else ""
        summary = f"多模态图片资产 {kind.upper()}（{mime}，{len(raw_bytes):,} 字节{dim_part}，SHA-256: {file_sha[:12]}…）"
        return 1, cols, summary

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1")

    if kind == "csv":
        reader = csv.DictReader(io.StringIO(text))
        cols = [c.strip() for c in (reader.fieldnames or []) if c and c.strip()]
        row_count = 0
        sample_rows: list[dict[str, Any]] = []
        for row in reader:
            row_count += 1
            if len(sample_rows) < 2:
                sample_rows.append({k.strip(): v for k, v in row.items() if k})
        snippet = json.dumps(sample_rows, ensure_ascii=False)[:300]
        return row_count, cols, snippet

    if kind == "json":
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise StoreValidationError("invalid_json_upload", f"JSON 文件解析失败：{exc.msg}") from exc
        if isinstance(parsed, list):
            row_count = len(parsed)
            cols = (
                list(parsed[0].keys())
                if parsed and isinstance(parsed[0], dict)
                else ["value"]
            )
        elif isinstance(parsed, dict):
            row_count = 1
            cols = list(parsed.keys())
        else:
            row_count = 1
            cols = ["value"]
        return row_count, [str(c) for c in cols[:50]], text.strip()[:300]

    # md / txt
    lines = [line for line in text.splitlines() if line.strip()]
    return len(lines), ["line_no", "content"], text.strip()[:300]


def _read_uploaded_preview_rows(
    file_path: Path, kind: UploadFileKind, limit: int
) -> tuple[int, list[PreviewColumnMeta], list[dict[str, Any]]]:
    raw_bytes = file_path.read_bytes()
    if kind == "xlsx":
        headers, rows, total_rows = _parse_xlsx_rows(raw_bytes, max_rows=limit)
        cols = [PreviewColumnMeta(name=h, dtype="VARCHAR", sensitive_stripped=False) for h in headers]
        return total_rows, cols, rows[:limit]

    if kind in _MULTIMODAL_UPLOAD_KINDS:
        _, col_names, summary = _profile_uploaded_bytes(raw_bytes, kind)
        file_sha = hashlib.sha256(raw_bytes).hexdigest()
        mime = _MULTIMODAL_MIME_BY_KIND.get(kind, "application/octet-stream")
        cols = [PreviewColumnMeta(name=c, dtype="VARCHAR", sensitive_stripped=False) for c in col_names]
        rows = [
            {
                "asset_type": kind.upper(),
                "mime_type": mime,
                "byte_size": len(raw_bytes),
                "sha256_prefix": file_sha[:16],
                "summary": summary,
            }
        ]
        return 1, cols, rows

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1")

    if kind == "csv":
        reader = csv.DictReader(io.StringIO(text))
        col_names = [c.strip() for c in (reader.fieldnames or []) if c and c.strip()]
        rows: list[dict[str, Any]] = []
        total_rows = 0
        for row in reader:
            total_rows += 1
            if len(rows) < limit:
                rows.append({c: row.get(c, "") for c in col_names})
        cols = [PreviewColumnMeta(name=c, dtype="VARCHAR", sensitive_stripped=False) for c in col_names]
        return total_rows, cols, rows

    if kind == "json":
        parsed = json.loads(text)
        if isinstance(parsed, list):
            total_rows = len(parsed)
            items = parsed[:limit]
            if items and isinstance(items[0], dict):
                col_names = list(dict.fromkeys(str(k) for it in items if isinstance(it, dict) for k in it.keys()))
                rows = [{c: _json_safe_value(it.get(c)) if isinstance(it, dict) else None for c in col_names} for it in items]
            else:
                col_names = ["index", "value"]
                rows = [{"index": idx + 1, "value": _json_safe_value(v)} for idx, v in enumerate(items)]
        elif isinstance(parsed, dict):
            total_rows = 1
            col_names = [str(k) for k in parsed.keys()]
            rows = [{c: _json_safe_value(parsed[c]) for c in col_names}]
        else:
            total_rows = 1
            col_names = ["value"]
            rows = [{"value": _json_safe_value(parsed)}]
        cols = [PreviewColumnMeta(name=c, dtype="JSON", sensitive_stripped=False) for c in col_names]
        return total_rows, cols, rows

    # md / txt
    lines = [(idx + 1, line) for idx, line in enumerate(text.splitlines()) if line.strip()]
    total_rows = len(lines)
    cols = [
        PreviewColumnMeta(name="line_no", dtype="INTEGER", sensitive_stripped=False),
        PreviewColumnMeta(name="content", dtype="TEXT", sensitive_stripped=False),
    ]
    rows = [{"line_no": ln, "content": content} for ln, content in lines[:limit]]
    return total_rows, cols, rows


def _canonical_kb_model_name(title_zh: str) -> str:
    """Normalize a Knowledge Base entry title to its base logical model name."""
    s = (title_zh or "").strip()
    while True:
        prev = s
        for suffix in ("（迭代修订版）", "(迭代修订版)", "（修订版）", "(修订版)"):
            if s.endswith(suffix):
                s = s[: -len(suffix)].strip()
        if s == prev:
            break
    return s


def _sanitize_svg_text(raw_svg: str) -> str:
    """Fail-closed SVG sanitizer: strips active tags/handlers/JS URIs and validates safe SVG root."""
    text = (raw_svg or "").strip()
    if not text:
        raise StoreValidationError("invalid_svg_upload", "SVG 内容不能为空。")
    if "<!ENTITY" in text.upper() or "<!DOCTYPE" in text.upper():
        raise StoreValidationError(
            "invalid_svg_upload",
            "安全网关拒绝包含 DTD/ENTITY 声明的 SVG 文件。",
        )
    cleaned = _SVG_FORBIDDEN_TAG_RE.sub("", text)
    cleaned = _SVG_EVENT_ATTR_RE.sub("", cleaned)
    cleaned = _SVG_DANGEROUS_URI_RE.sub("blocked:", cleaned)
    cleaned = cleaned.strip()
    # Strip optional XML header for root check
    probe = re.sub(r"^<\?xml[^?]*\?>\s*", "", cleaned, flags=re.IGNORECASE).strip()
    if not probe.lower().startswith("<svg"):
        raise StoreValidationError(
            "invalid_svg_upload",
            "无效的 SVG 文件：根节点必须为 <svg>。",
        )
    try:
        root = ET.fromstring(cleaned)
    except ET.ParseError as exc:
        raise StoreValidationError(
            "invalid_svg_upload",
            f"SVG XML 语法无效：{exc}",
        ) from exc
    tag_name = root.tag.split("}", 1)[-1].lower()
    if tag_name != "svg":
        raise StoreValidationError(
            "invalid_svg_upload",
            f"无效的 SVG 根标签：{tag_name!r}。",
        )
    return cleaned


def _extract_svg_text_summary(svg_text: str) -> str:
    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError:
        return ""
    texts: list[str] = []
    for elem in root.iter():
        if elem.text and elem.text.strip():
            texts.append(elem.text.strip())
    return " · ".join(dict.fromkeys(texts))[:200]


def _inspect_image_dimensions(raw_bytes: bytes, kind: UploadFileKind) -> str:
    if kind == "png" and len(raw_bytes) >= 24 and raw_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", raw_bytes[16:24])
        return f"{w}x{h}"
    return ""


def _tokenize_for_fts(text: str) -> str:
    """Deterministic pure-stdlib CJK bigram + ASCII word tokenizer for SQLite FTS5 BM25."""
    if not text:
        return ""
    tokens: list[str] = []
    # Normalize patterns like T+21 -> t21
    for m in _T_PLUS_NUM_RE.finditer(text):
        tokens.append(f"{m.group(1).lower()}{m.group(2)}")
    for m in _ASCII_TOKEN_RE.finditer(text):
        tok = m.group(0).lower()
        tokens.append(tok)
        if "_" in tok:
            for part in tok.split("_"):
                if part:
                    tokens.append(part)
    for m in _CJK_RUN_RE.finditer(text):
        run = m.group(0)
        if len(run) == 1:
            tokens.append(run)
        else:
            if len(run) <= 4:
                tokens.append(run)
            for idx in range(len(run) - 1):
                tokens.append(run[idx : idx + 2])
    return " ".join(tokens)


def _fts_quote(token: str) -> str:
    escaped = token.replace('"', '""')
    return f'"{escaped}"'


def _build_fts5_queries(raw_query: str) -> tuple[str | None, str | None]:
    """Build safe (strict_AND, relaxed_OR) SQLite FTS5 MATCH expressions for CJK + English queries."""
    cleaned = (raw_query or "").strip()
    if not cleaned:
        return None, None
    raw_clauses = [c for c in re.split(r"[\s,，、/|+]+", cleaned) if c]
    clause_exprs: list[str] = []
    all_terms: list[str] = []

    # Also capture T+21 style terms before splitting on '+'
    for m in _T_PLUS_NUM_RE.finditer(cleaned):
        t_tok = _fts_quote(f"{m.group(1).lower()}{m.group(2)}")
        if t_tok not in all_terms:
            all_terms.append(t_tok)

    for clause in raw_clauses:
        sub_terms: list[str] = []
        for m in _ASCII_TOKEN_RE.finditer(clause):
            tok = m.group(0).lower()
            qtok = _fts_quote(tok)
            if qtok not in sub_terms:
                sub_terms.append(qtok)
            if qtok not in all_terms:
                all_terms.append(qtok)
        for m in _CJK_RUN_RE.finditer(clause):
            run = m.group(0)
            if len(run) == 1:
                qtok = f"{_fts_quote(run)}*"
                if qtok not in sub_terms:
                    sub_terms.append(qtok)
                if qtok not in all_terms:
                    all_terms.append(qtok)
            else:
                for idx in range(len(run) - 1):
                    bg = _fts_quote(run[idx : idx + 2])
                    if bg not in sub_terms:
                        sub_terms.append(bg)
                    if bg not in all_terms:
                        all_terms.append(bg)
        if sub_terms:
            clause_exprs.append(
                sub_terms[0] if len(sub_terms) == 1 else f"({' AND '.join(sub_terms)})"
            )

    if not all_terms:
        return None, None
    strict_expr = " AND ".join(clause_exprs) if clause_exprs else None
    relaxed_expr = " OR ".join(all_terms)
    return strict_expr, relaxed_expr


def _make_search_snippet(query: str, text: str, max_len: int = 180) -> str:
    flat = re.sub(r"\s+", " ", (text or "").strip())
    if len(flat) <= max_len:
        return flat
    lowered = flat.lower()
    terms = [t.strip().lower() for t in re.split(r"[\s,，、/+]+", query) if t.strip()]
    best_pos = -1
    for term in terms:
        pos = lowered.find(term)
        if pos != -1 and (best_pos == -1 or pos < best_pos):
            best_pos = pos
    if best_pos == -1:
        return flat[: max_len - 1] + "…"
    start = max(0, best_pos - 40)
    end = min(len(flat), start + max_len)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(flat) else ""
    return f"{prefix}{flat[start:end]}{suffix}"


def _is_asset_visible_to_actor(
    *,
    owner_bu: BuId,
    access_tier: AccessTier,
    resource_id: str,
    actor_bu: BuId,
    actor_role: str,
    elevated_resources: set[str],
) -> bool:
    """Authoritative PEP visibility predicate for KB catalog, BM25 search, and Knowledge Graph."""
    if actor_role == "super_admin":
        return True
    if owner_bu == actor_bu:
        return True
    if access_tier == "PRIVATE_NEVER_CROSS":
        return False
    if access_tier == "ELEVATION_GATED":
        return resource_id in elevated_resources
    if access_tier in ("SHARED_CONTRACT", "BOUNDARY_AGGREGATE"):
        return True
    return False


def _infer_model_library_scope(
    entry: KnowledgeBaseEntryRecord,
    owner_by_table: dict[str, str],
) -> KbLibraryScope:
    confirmed_bus = {c.actor_bu for c in entry.business_confirmers}
    if {"fin_bu", "ecom_bu"}.issubset(confirmed_bus):
        return "shared"
    owners = {owner_by_table.get(t) for t in entry.source_tables if owner_by_table.get(t)}
    if owners == {"fin_bu"}:
        return "fin_bu"
    if owners == {"ecom_bu"}:
        return "ecom_bu"
    return "shared"


def _build_asset_metadata_json(
    *,
    asset_id: str,
    workspace_id: str,
    asset_kind: KbAssetKind,
    library_scope: KbLibraryScope,
    owner_bu: BuId,
    access_tier: AccessTier,
    version: str,
    mime_type: str,
    bound_tables: list[str],
    bound_fields: list[str],
    keywords: list[str],
    content_md: str,
    media_svg: str,
    source_ref: str,
    domain_zh: str,
    created_at: str,
) -> dict[str, Any]:
    content_sha = canonical_sha256(
        {
            "asset_id": asset_id,
            "content_md": content_md,
            "media_svg": media_svg,
            "bound_tables": bound_tables,
            "bound_fields": bound_fields,
        }
    )
    return {
        "schema_version": "cantir.kb.metadata.v2",
        "asset_id": asset_id,
        "workspace_id": workspace_id,
        "asset_kind": asset_kind,
        "library_scope": library_scope,
        "owner_bu": owner_bu,
        "access_tier": access_tier,
        "version": version,
        "mime_type": mime_type,
        "domain_zh": domain_zh,
        "bound_tables": list(bound_tables),
        "bound_fields": list(bound_fields),
        "keywords": list(keywords),
        "source_ref": source_ref,
        "has_media_svg": bool(media_svg),
        "content_sha256": content_sha,
        "created_at": created_at,
    }


def _build_model_metadata_json(
    entry: KnowledgeBaseEntryRecord,
    library_scope: KbLibraryScope,
) -> dict[str, Any]:
    return {
        "schema_version": "cantir.kb.metadata.v2",
        "asset_id": entry.entry_id,
        "workspace_id": entry.workspace_id,
        "asset_kind": "data_model",
        "library_scope": library_scope,
        "owner_bu": ("federation_mediator" if library_scope == "shared" else library_scope),
        "access_tier": "SHARED_CONTRACT",
        "version": entry.version,
        "status": entry.status,
        "mime_type": "application/schema+json",
        "bound_tables": list(entry.source_tables),
        "bound_fields": [f.key for f in entry.fields],
        "fields_count": entry.fields_count,
        "schema_sha256": entry.schema_sha256,
        "approved_by": entry.approved_by,
        "audit_receipt_id": entry.audit_receipt_id,
        "merged_at": entry.merged_at,
    }


_QINGLAN_CHANNEL_ARCH_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 340" width="880" height="340">'
    '<rect width="880" height="340" rx="14" fill="#0F172A"/>'
    '<text x="28" y="34" fill="#E2E8F0" font-family="sans-serif" font-size="16" font-weight="700">'
    '青岚轻户外 · 多渠道履约与数据流转架构示意图（源库只读 · 4级权限隔离）'
    '</text>'
    '<rect x="24" y="56" width="220" height="256" rx="10" fill="#1E293B" stroke="#334155" stroke-width="1.5"/>'
    '<text x="40" y="80" fill="#38BDF8" font-family="sans-serif" font-size="13" font-weight="700">Zone 0 只读业务源库</text>'
    '<rect x="38" y="96" width="192" height="54" rx="8" fill="#0F172A" stroke="#22D3EE" stroke-width="1.2"/>'
    '<text x="50" y="118" fill="#F8FAFC" font-family="sans-serif" font-size="12" font-weight="600">ods_ch_order_events_raw</text>'
    '<text x="50" y="138" fill="#94A3B8" font-family="sans-serif" font-size="11">电商订单流水 · 32万行 · 绝密不跨境</text>'
    '<rect x="38" y="164" width="192" height="54" rx="8" fill="#0F172A" stroke="#38BDF8" stroke-width="1.2"/>'
    '<text x="50" y="186" fill="#F8FAFC" font-family="sans-serif" font-size="12" font-weight="600">ods_wms_logistics_cost_raw</text>'
    '<text x="50" y="206" fill="#94A3B8" font-family="sans-serif" font-size="11">WMS 仓储履约与逆向运费 · 仅聚合</text>'
    '<rect x="38" y="232" width="192" height="54" rx="8" fill="#0F172A" stroke="#F59E0B" stroke-width="1.2"/>'
    '<text x="50" y="254" fill="#F8FAFC" font-family="sans-serif" font-size="12" font-weight="600">fin_recognized_rev_gl</text>'
    '<text x="50" y="274" fill="#94A3B8" font-family="sans-serif" font-size="11">财务 ASC 606 净确收总账 · ¥2,190万</text>'
    '<rect x="292" y="56" width="236" height="256" rx="10" fill="#1E293B" stroke="#6366F1" stroke-width="1.5"/>'
    '<text x="308" y="80" fill="#A5B4FC" font-family="sans-serif" font-size="13" font-weight="700">Zone 1 只读物理清洗 + PEP 网关</text>'
    '<rect x="308" y="102" width="204" height="74" rx="8" fill="#111827" stroke="#818CF8" stroke-width="1.2"/>'
    '<text x="320" y="124" fill="#F8FAFC" font-family="sans-serif" font-size="12" font-weight="600">8类脏数据确定性清洗视图</text>'
    '<text x="320" y="144" fill="#CBD5E1" font-family="sans-serif" font-size="11">分转元 · UTC+8 · 去重 · 压测隔离</text>'
    '<text x="320" y="162" fill="#94A3B8" font-family="sans-serif" font-size="11">silver_ecom.* / silver_fin.*</text>'
    '<rect x="308" y="196" width="204" height="90" rx="8" fill="#111827" stroke="#EF4444" stroke-width="1.2" stroke-dasharray="5,3"/>'
    '<text x="320" y="220" fill="#FCA5A5" font-family="sans-serif" font-size="12" font-weight="600">Python PEP 4级密级隔离墙</text>'
    '<text x="320" y="240" fill="#CBD5E1" font-family="sans-serif" font-size="11">剥离手机号/地址/高管薪资/底价</text>'
    '<text x="320" y="258" fill="#CBD5E1" font-family="sans-serif" font-size="11">强制 k≥10 匿名聚合 + 审计存证</text>'
    '<text x="320" y="276" fill="#94A3B8" font-family="sans-serif" font-size="10">越权读取必返 HTTP 403</text>'
    '<rect x="576" y="56" width="280" height="256" rx="10" fill="#1E293B" stroke="#10B981" stroke-width="1.5"/>'
    '<text x="592" y="80" fill="#34D399" font-family="sans-serif" font-size="13" font-weight="700">Enterprise KB v2 &amp; 受控协同</text>'
    '<rect x="592" y="102" width="248" height="60" rx="8" fill="#064E3B" stroke="#10B981" stroke-width="1.2"/>'
    '<text x="604" y="124" fill="#ECFDF5" font-family="sans-serif" font-size="12" font-weight="600">统一语义数据模型 + 元数据 JSON</text>'
    '<text x="604" y="144" fill="#A7F3D0" font-family="sans-serif" font-size="11">channel_id · fin_net_revenue_wan</text>'
    '<rect x="592" y="176" width="248" height="54" rx="8" fill="#0F172A" stroke="#38BDF8" stroke-width="1.2"/>'
    '<text x="604" y="198" fill="#F8FAFC" font-family="sans-serif" font-size="12" font-weight="600">SQLite FTS5 BM25 词典 &amp; 图谱</text>'
    '<text x="604" y="216" fill="#94A3B8" font-family="sans-serif" font-size="11">V5/V6 VIP · 三数口径 · Q4 预算纪要</text>'
    '<rect x="592" y="244" width="248" height="48" rx="8" fill="#0F172A" stroke="#F59E0B" stroke-width="1.2"/>'
    '<text x="604" y="264" fill="#FDE68A" font-family="sans-serif" font-size="12" font-weight="600">3 进程隔离智能体（MCP 16 工具）</text>'
    '<text x="604" y="282" fill="#94A3B8" font-family="sans-serif" font-size="11">财务部 · 电商部 · 跨部门协同</text>'
    '<line x1="230" y1="123" x2="306" y2="123" stroke="#22D3EE" stroke-width="2"/>'
    '<line x1="230" y1="191" x2="306" y2="150" stroke="#38BDF8" stroke-width="2"/>'
    '<line x1="230" y1="259" x2="306" y2="236" stroke="#F59E0B" stroke-width="2"/>'
    '<line x1="512" y1="138" x2="590" y2="132" stroke="#10B981" stroke-width="2"/>'
    '<line x1="512" y1="236" x2="590" y2="204" stroke="#818CF8" stroke-width="2"/>'
    '</svg>'
)


def _baseline_kb_asset_specs() -> list[dict[str, Any]]:
    """6 pre-seeded realistic Qinglan Outdoor business context glossaries & multimodal assets."""
    return [
        {
            "asset_id": "kba_glossary_vip_v5_v6",
            "asset_kind": "glossary",
            "library_scope": "ecom_bu",
            "access_tier": "SHARED_CONTRACT",
            "owner_bu": "ecom_bu",
            "title_zh": "青岚会员 VIP 分级定义（V5 / V6 高价值客群口径）",
            "summary_zh": (
                "定义青岚轻户外 V1–V6 会员等级门槛与核心权益：V5 资深露营家（年有效消费 ≥ ¥5,000 且近 12 个月复购 ≥ 3 次，92 折专属券）"
                "与 V6 黑金装备官（年有效消费 ≥ ¥15,000 且复购 ≥ 6 次，免费顺丰逆向换货 + 新品内测 + T+30 退货豁免）。"
            ),
            "content_md": (
                "# 青岚轻户外会员 VIP 分级定义（2026-Q4 生效口径）\n\n"
                "跨部门预算分配与留存复盘统一遵循以下 V1–V6 会员分级标准（按去重且剔除 T+21 退货后的年度有效成交金额核算）：\n\n"
                "| 等级 | 称号 | 年度有效消费门槛 | 近 12 个月复购次数 | 核心权益与治理口径 |\n"
                "|---|---|---|---|---|\n"
                "| **V1** | 轻徒步新手 | ¥0 – ¥499 | ≥ 1 次 | 新客满减券 + 常规 T+7 无理由退换 |\n"
                "| **V2** | 城市探索者 | ¥500 – ¥1,499 | ≥ 1 次 | 98 折会员价 + 积分 1.0x |\n"
                "| **V3** | 山野常客 | ¥1,500 – ¥2,999 | ≥ 2 次 | 96 折会员价 + 生日装备礼券 |\n"
                "| **V4** | 户外进阶玩家 | ¥3,000 – ¥4,999 | ≥ 2 次 | 95 折专属券 + 优先发货 |\n"
                "| **V5** | **资深露营家** | **年有效消费 ≥ ¥5,000** | **近 12 个月复购 ≥ 3 次** | **92 折专属券 + 露营地联名活动优先名额 + 专属客服** |\n"
                "| **V6** | **黑金装备官** | **年有效消费 ≥ ¥15,000** | **近 12 个月复购 ≥ 6 次** | **免费顺丰逆向换货 + 新品内测资格 + T+30 退货豁免** |\n\n"
                "## 关联分析与风控注意\n"
                "- **高价值客群留存红线**：V5 与 V6 客群贡献全渠道 41% 的复购净确收且平均退货率低于 6%，Q4 营销预算削减时严禁削减 V5/V6 私域留存与售后权益。\n"
                "- **隐私合规**：订单流水 `ods_ch_order_events_raw` 中的会员手机号/地址属「绝密不跨境」，跨部门仅允许按 `channel_id` 与会员等级做 `k ≥ 10` 聚合分析。\n"
            ),
            "mime_type": "text/markdown",
            "media_svg": "",
            "bound_tables": ["ods_ch_order_events_raw"],
            "bound_fields": ["sku_key", "channel_id", "gmv_paid_wan"],
            "keywords": [
                "V5",
                "V6",
                "VIP",
                "会员分级",
                "资深露营家",
                "黑金装备官",
                "高价值客群",
                "复购",
                "92折专属券",
                "T+30退货豁免",
                "顺丰逆向换货",
            ],
            "domain_zh": "会员分级与高价值客群运营",
            "version": "v1.0.0",
            "created_at": "2026-10-02T09:00:00Z",
        },
        {
            "asset_id": "kba_glossary_rev_bridge",
            "asset_kind": "glossary",
            "library_scope": "shared",
            "access_tier": "SHARED_CONTRACT",
            "owner_bu": "federation_mediator",
            "title_zh": "电商 GMV → 有效成交 → 财务净确收三数口径（含 T+21 退货）",
            "summary_zh": (
                "权威定义 2026-10 青岚三数收入桥：电商支付 GMV（¥3,200万）→ 剔除发货前取消后有效成交（¥2,640万）"
                "→ 扣减平台补贴、T+21 跨期退货与在途递延后的财务 ASC 606 净确收（¥2,190万）。"
            ),
            "content_md": (
                "# 电商 GMV → 有效成交 → 财务净确收三数口径规范\n\n"
                "为彻底消除电商部与财务部月度经营复盘「三套数打架」现象，双边确认 2026-10 基准三数桥：\n\n"
                "1. **电商支付 GMV (`gmv_paid_wan` = ¥3,200 万)**：按 `order_id` 最新版本去重，剔除压测脏单，将 `pay_amt_fen` 分转元后按北京时间 `Asia/Shanghai` 归集。\n"
                "2. **电商有效成交 (`valid_order_wan` = ¥2,640 万)**：`GMV − 发货前 7 天取消及秒退金额 (PRE_SHIP_7D)`。\n"
                "3. **财务净确收 (`fin_net_revenue_wan` = ¥2,190 万)**：`有效成交 − 平台补贴冲减 − T+21 跨期退货冲回 − 月末在途递延（ASC 606 净额法）`。\n\n"
                "## T+21 跨期退货回溯规则\n"
                "- 直播电商 8–21 天退货高峰常跨越自然月边界；清洗视图对 `ods_erp_returns_clawbacks_raw` 去重 Webhook 重试后，一律按原订单签收归属月冲减收入。\n"
            ),
            "mime_type": "text/markdown",
            "media_svg": "",
            "bound_tables": [
                "ods_ch_order_events_raw",
                "ods_erp_returns_clawbacks_raw",
                "fin_recognized_rev_gl",
            ],
            "bound_fields": ["gmv_paid_wan", "valid_order_wan", "fin_net_revenue_wan"],
            "keywords": [
                "GMV",
                "有效成交",
                "财务净确收",
                "三数口径",
                "T+21",
                "退货",
                "确收",
                "ASC 606",
                "3200万",
                "2640万",
                "2190万",
            ],
            "domain_zh": "跨部门收入确认与退货口径",
            "version": "v1.0.0",
            "created_at": "2026-10-02T09:05:00Z",
        },
        {
            "asset_id": "kba_glossary_mktg_accrual",
            "asset_kind": "glossary",
            "library_scope": "fin_bu",
            "access_tier": "BOUNDARY_AGGREGATE",
            "owner_bu": "fin_bu",
            "title_zh": "财务全口径营销费与达人坑位补计口径（¥1,000万 vs ¥1,140万）",
            "summary_zh": (
                "界定电商直投消耗（¥1,000万）与财务权责发生制全口径营销费（¥1,140万）的 ¥140 万差异构成，"
                "涵盖 KOL 固定坑位费、达人佣金补计与代理返点冲回，统一净口径 ROI 核算分母。"
            ),
            "content_md": (
                "# 财务全口径营销费与达人坑位补计口径\n\n"
                "电商部广告后台直投账单仅统计竞价投放消耗（2026-10 为 **¥1,000 万**），"
                "财务部按权责发生制补计后全口径营销费用为 **¥1,140 万**（差异 **+¥140 万**）：\n\n"
                "- **直投广告消耗**：`ods_ad_spend_daily_raw` 清洗归集（含孤儿投放计划归属渠道），合计 **¥1,000 万**。\n"
                "- **达人固定坑位费补计**：头部户外/露营 KOL 直播坑位费按开播排期归属当月，计入 `fin_accrued_mktg_ledger`。\n"
                "- **达人佣金计提与代理返点冲回**：按确认收货口径预提佣金并按季度框架协议冲回代理返点。\n\n"
                "## 净口径 ROI 约束\n"
                "- 跨部门渠道投放评估一律使用 `net_roi_ratio = fin_net_revenue_wan / fin_total_mktg_wan`，严禁以「GMV ÷ 直投消耗」替代真实赚钱能力。\n"
            ),
            "mime_type": "text/markdown",
            "media_svg": "",
            "bound_tables": ["ods_ad_spend_daily_raw", "fin_accrued_mktg_ledger"],
            "bound_fields": ["fin_total_mktg_wan", "net_roi_ratio"],
            "keywords": [
                "营销",
                "补计",
                "权责发生制",
                "达人坑位费",
                "KOL",
                "代理返点",
                "1000万",
                "1140万",
                "全口径营销费",
                "ROI",
            ],
            "domain_zh": "财务权责营销核算与 ROI 口径",
            "version": "v1.0.0",
            "created_at": "2026-10-02T09:10:00Z",
        },
        {
            "asset_id": "kba_glossary_dirty_rules",
            "asset_kind": "glossary",
            "library_scope": "shared",
            "access_tier": "SHARED_CONTRACT",
            "owner_bu": "federation_mediator",
            "title_zh": "青岚 8 类物理脏数据清洗口径规范",
            "summary_zh": (
                "沉淀青岚多源异构库的 8 类物理脏数据确定性只读清洗规则：分转元、UTC 转北京时间、"
                "压测脏单隔离、多版本去重、软删除过滤、主键前缀规范化、Webhook 重试去重与孤儿投放归集。"
            ),
            "content_md": (
                "# 青岚 8 类物理脏数据只读清洗口径规范\n\n"
                "所有清洗均在 DuckDB 隔离视图（`silver_ecom.*` / `silver_fin.*`）中确定性编译，**严禁修改任何原始源库**：\n\n"
                "1. **金额分转元规范化**：`pay_amt_fen / 100.0` 统一换算为标准人民币元 `net_amount_cny`，财务文本金额（含 `¥`/千分位/`万`）正则归一化。\n"
                "2. **UTC 跨月时区修正**：所有 `event_ts_utc` / `refund_ts_utc` 统一转换为北京时间 `event_ts_shanghai (Asia/Shanghai, UTC+8)`。\n"
                "3. **压测脏单隔离**：`raw_status = 'QA_STRESS'` 全部隔离至 `quarantine_events`，禁止进入 GMV 汇总。\n"
                "4. **订单多版本去重**：按 `(order_id, updated_version DESC)` 保留最新终态，消除双写重复计收。\n"
                "5. **软删除残留剔除**：过滤 `is_deleted = true` 历史残留行。\n"
                "6. **主键漂移与空格治理**：`dim_channel_campaign_map_dirty` 执行 `TRIM + UPPER`，退货表剥离 `ORD-` 前缀，纯数字 SKU 补零为 `SKU-XXXXX`。\n"
                "7. **Webhook 重试去重**：退货回调按 `webhook_retry_seq` 去重，防止重复扣减收入。\n"
                "8. **孤儿投放计划归集**：未登记的历史 `ORPHAN_*` 活动按渠道前缀归入对应主渠道费用池。\n"
            ),
            "mime_type": "text/markdown",
            "media_svg": "",
            "bound_tables": ["ods_ch_order_events_raw", "dim_channel_campaign_map_dirty"],
            "bound_fields": ["event_ts_shanghai", "net_amount_cny"],
            "keywords": [
                "脏数据",
                "分转元",
                "UTC",
                "北京时间",
                "压测脏单",
                "去重",
                "软删除",
                "主键漂移",
                "Webhook重试",
                "孤儿投放",
                "只读清洗",
            ],
            "domain_zh": "物理数据清洗与数据工程治理",
            "version": "v1.0.0",
            "created_at": "2026-10-02T09:15:00Z",
        },
        {
            "asset_id": "kba_doc_q4_budget_memo",
            "asset_kind": "doc_multimodal",
            "library_scope": "shared",
            "access_tier": "SHARED_CONTRACT",
            "owner_bu": "federation_mediator",
            "title_zh": "青岚轻户外 2026-Q4 预算削减联席会纪要.md",
            "summary_zh": (
                "财务部与电商部 2026-Q4 预算削减联席会决议：压降高退货、低净 ROI 与负 CM2 渠道投放，"
                "优先保护 V5 资深露营家 / V6 黑金装备官高价值客群复购留存预算。"
            ),
            "content_md": (
                "# 青岚轻户外 2026-Q4 营销预算削减联席会纪要\n\n"
                "- **会议时间**：2026-10-28 · **参会部门**：财务部（周远）、电商部（苏禾）、跨部门协同（林岚）\n"
                "- **背景**：10 月权责全口径营销费达 ¥1,140 万，叠加 11 月退货漂移预警，集团决定在 Q4 整体压降 **15%–20%** 低效投放预算，以守住渠道二级贡献毛利 `cm2_wan` 正向增长。\n\n"
                "## 三项核心联席决议\n"
                "1. **严保 V5 / V6 高价值会员留存**：优先保障 **V5 资深露营家**（92 折券与私域营地运营）与 **V6 黑金装备官**（免费顺丰逆向换货、新品内测、T+30 退货豁免）预算不削减，确保高毛利复购基本盘。\n"
                "2. **精准削减低净 ROI 直播间投放**：依据财务全口径营销费（含达人坑位补计）重新排序四渠道 CM2，对 T+21 退货率偏高且 `net_roi_ratio < 1.8` 的达人直播间压降 25% 坑位与竞价预算。\n"
                "3. **向私域与内容种草倾斜**：保留并适度倾斜 CH4 私域小程序（V5/V6 复购主阵地）与 CH2 小红书高转化露营内容种草预算，所有渠道调整必须基于双边签字的统一口径模型复盘。\n"
            ),
            "mime_type": "text/markdown",
            "media_svg": "",
            "bound_tables": ["fin_accrued_mktg_ledger", "ods_ad_spend_daily_raw"],
            "bound_fields": ["cm2_wan", "net_roi_ratio"],
            "keywords": [
                "预算",
                "削减",
                "2026-Q4",
                "联席会纪要",
                "V5",
                "V6",
                "VIP",
                "留存",
                "低ROI渠道",
                "CM2",
                "投放收缩",
            ],
            "domain_zh": "经营决策纪要与预算管控",
            "version": "v1.0.0",
            "created_at": "2026-10-28T10:30:00Z",
        },
        {
            "asset_id": "kba_multimodal_channel_arch",
            "asset_kind": "doc_multimodal",
            "library_scope": "shared",
            "access_tier": "SHARED_CONTRACT",
            "owner_bu": "federation_mediator",
            "title_zh": "青岚多渠道履约与数据流转架构示意图（多模态样例）.svg",
            "summary_zh": (
                "SVG 矢量架构图：直观展示 Zone 0 电商订单/WMS 履约/财务总账如何经 Zone 1 只读清洗与 "
                "Python PEP 4 级权限隔离墙流转至 Enterprise KB v2 与 3 进程隔离智能体。"
            ),
            "content_md": (
                "# 青岚多渠道履约与数据流转架构示意图\n\n"
                "本多模态矢量架构图完整描绘青岚轻户外跨部门联邦治理链路：\n"
                "- **左侧 Zone 0 源库（严格只读）**：`ods_ch_order_events_raw`（电商订单流水）、`ods_wms_logistics_cost_raw`（WMS 仓储履约成本）、`fin_recognized_rev_gl`（财务 ASC 606 净确收总账）。\n"
                "- **中段 Zone 1 物理清洗 + PEP 隔离墙**：执行 8 类物理脏数据确定性清洗，并在 Python 权限网关层剥离绝密列、强制 `k ≥ 10` 匿名聚合。\n"
                "- **右侧 Enterprise KB v2**：沉淀统一数据模型、SQLite FTS5 BM25 业务词典与 Obsidian 双向知识图谱，供财务/电商/总控 3 个进程隔离智能体通过 16 个受控 MCP 工具安全调用。\n"
            ),
            "mime_type": "image/svg+xml",
            "media_svg": _QINGLAN_CHANNEL_ARCH_SVG,
            "bound_tables": [
                "ods_ch_order_events_raw",
                "ods_wms_logistics_cost_raw",
                "fin_recognized_rev_gl",
            ],
            "bound_fields": ["channel_id", "fin_net_revenue_wan"],
            "keywords": [
                "多模态",
                "架构示意图",
                "SVG",
                "多渠道履约",
                "数据流转",
                "电商订单",
                "WMS物流",
                "财务总账",
                "PEP隔离墙",
            ],
            "domain_zh": "系统架构与多模态知识图谱",
            "version": "v1.0.0",
            "created_at": "2026-10-28T11:00:00Z",
        },
    ]


def _json_safe_value(val: Any) -> Any:
    if val is None or isinstance(val, (str, int, float, bool)):
        return val
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, (datetime, date)):
        return val.isoformat(sep=" ") if isinstance(val, datetime) else val.isoformat()
    if isinstance(val, bytes):
        return f"<{len(val)} bytes>"
    return str(val)


def _mask_sensitive_value(
    col_name: str,
    val: Any,
    *,
    super_admin: bool = False,
    elevation_mask: bool = False,
) -> str:
    if elevation_mask:
        return "[审批脱敏展示]"
    if super_admin:
        return "[绝密列 · 超管脱敏展示]"
    text = str(val or "")
    if "phone" in col_name and len(text) >= 7:
        return f"{text[:3]}****{text[-4:]}"
    return "[绝密列 · 本部门脱敏展示]"


_BASELINE_ORG_DEPARTMENTS: tuple[dict[str, Any], ...] = (
    {
        "dept_id": "federation_mediator",
        "slug": "federation",
        "name_zh": "跨部门协同",
        "owner_name": "林岚",
        "dsh_bu_scope": "federation_mediator",
        "accent_color": "#818CF8",
        "description_zh": "统筹跨部门共享口径、对账治理与知识库终审",
    },
    {
        "dept_id": "fin_bu",
        "slug": "finance",
        "name_zh": "财务部",
        "owner_name": "周远",
        "dsh_bu_scope": "fin_bu",
        "accent_color": "#F59E0B",
        "description_zh": "财务收入确认、营销补计、预算控制与利润表治理",
    },
    {
        "dept_id": "ecom_bu",
        "slug": "ecommerce",
        "name_zh": "电商部",
        "owner_name": "苏禾",
        "dsh_bu_scope": "ecom_bu",
        "accent_color": "#22D3EE",
        "description_zh": "多渠道订单流水、售后退货、投放消耗与SKU主数据",
    },
)

_BASELINE_ORG_PERSONAS: tuple[dict[str, Any], ...] = (
    {
        "persona_id": "persona_super_admin",
        "display_name": "陈明",
        "title_zh": "超级管理员",
        "dept_id": "federation_mediator",
        "actor_bu": "federation_mediator",
        "actor_role": "super_admin",
        "scope_summary_zh": "全部门脱敏预览 · 组织权限管理 · 终审入库",
        "is_default": True,
    },
    {
        "persona_id": "persona_fed_officer",
        "display_name": "林岚",
        "title_zh": "跨部门数据治理官",
        "dept_id": "federation_mediator",
        "actor_bu": "federation_mediator",
        "actor_role": "federation_mediator",
        "scope_summary_zh": "共享口径与聚合视图 · 原表严格 403 隔离",
        "is_default": False,
    },
    {
        "persona_id": "persona_fin_bp",
        "display_name": "周远",
        "title_zh": "财务分析 BP",
        "dept_id": "fin_bu",
        "actor_bu": "fin_bu",
        "actor_role": "bu_analyst",
        "scope_summary_zh": "财务 4 表只读 + 财务签字 · 电商原表 403",
        "is_default": False,
    },
    {
        "persona_id": "persona_ecom_ops",
        "display_name": "苏禾",
        "title_zh": "电商数据运营",
        "dept_id": "ecom_bu",
        "actor_bu": "ecom_bu",
        "actor_role": "bu_analyst",
        "scope_summary_zh": "电商 7 表只读 + 电商签字 · 财务原表 403",
        "is_default": False,
    },
)

_TABLE_LABEL_ZH: dict[str, str] = {
    "ods_ch_order_events_raw": "电商订单原始流水表",
    "ods_erp_returns_clawbacks_raw": "ERP 售后退货与跨期冲回表",
    "ods_ad_spend_daily_raw": "广告投放日消耗原表",
    "ods_wms_logistics_cost_raw": "WMS 仓储履约物流费用表",
    "ecom_sku_supplier_cost": "SKU 供应商采购单价表",
    "ecom_ad_creatives_bids": "广告出价底线与达人合约机密表",
    "dim_channel_campaign_map_dirty": "全渠道与活动归属维度表",
    "fin_accrued_mktg_ledger": "财务权责营销补计明细账",
    "fin_recognized_rev_gl": "财务收入确认总账 (ASC 606)",
    "fin_company_pnl": "集团现金流与管理层损益绝密表",
    "fin_fixed_cost_payroll": "总部固定成本与高管薪酬表",
}


def _detect_dirty_highlights(
    table_name: str,
    rows: list[dict[str, Any]],
    sensitive_cols: set[str],
) -> list[DirtyCellHighlight]:
    highlights: list[DirtyCellHighlight] = []
    for row_idx, row in enumerate(rows):
        for col, val in row.items():
            if col in sensitive_cols:
                highlights.append(
                    DirtyCellHighlight(
                        row_index=row_idx,
                        column=col,
                        badge_zh="绝密脱敏",
                        detail_zh=f"字段 {col} 含敏感隐私或商业机密，物理清洗进入跨部门视图时将被彻底剥离。",
                    )
                )
                continue

            text_val = str(val) if val is not None else ""
            if col in ("pay_amt_fen", "coupon_amt_fen", "spend_fen"):
                highlights.append(
                    DirtyCellHighlight(
                        row_index=row_idx,
                        column=col,
                        badge_zh="分单位",
                        detail_zh=f"原始金额 {val} 以「分」为单位存储，清洗时需统一换算为元（÷100）。",
                    )
                )
            elif col in ("event_ts_utc", "refund_ts_utc"):
                is_boundary = any(f" {h:02d}:" in text_val for h in range(16, 24))
                highlights.append(
                    DirtyCellHighlight(
                        row_index=row_idx,
                        column=col,
                        badge_zh="UTC跨月" if is_boundary else "UTC时区",
                        detail_zh="原始时间戳为 UTC 零时区，月末晚间订单将跨月错归，清洗时统一转北京时间 (UTC+8)。",
                    )
                )
            elif col == "raw_status":
                if text_val == "QA_STRESS":
                    highlights.append(
                        DirtyCellHighlight(
                            row_index=row_idx,
                            column=col,
                            badge_zh="压测脏单",
                            detail_zh="内部压测脏数据，清洗时将隔离至 quarantine_events，避免虚增 GMV。",
                        )
                    )
                elif text_val == "CANCEL_AFTER_SHIP":
                    highlights.append(
                        DirtyCellHighlight(
                            row_index=row_idx,
                            column=col,
                            badge_zh="发货后取消",
                            detail_zh="发货后取消订单需与财务部 T+21 退货冲减口径对齐。",
                        )
                    )
                elif text_val in ("1", "2", "0", "PAID"):
                    highlights.append(
                        DirtyCellHighlight(
                            row_index=row_idx,
                            column=col,
                            badge_zh="状态混杂",
                            detail_zh=f"状态码 {text_val!r} 含数字与英文混写，清洗时映射为标准业务状态枚举。",
                        )
                    )
            elif col == "is_deleted" and val is True:
                highlights.append(
                    DirtyCellHighlight(
                        row_index=row_idx,
                        column=col,
                        badge_zh="软删除残留",
                        detail_zh="上游软删除记录仍滞留在原表中，清洗时自动过滤避免重复统计。",
                    )
                )
            elif col == "raw_amount_text" and (
                "¥" in text_val or "," in text_val or "万" in text_val or "$" in text_val
            ):
                highlights.append(
                    DirtyCellHighlight(
                        row_index=row_idx,
                        column=col,
                        badge_zh="格式混杂",
                        detail_zh=f"金额文本 {text_val!r} 混含货币符号/千分位或「万」单位，清洗时正则解析为标准数值。",
                    )
                )
            elif col == "raw_campaign_id" and (text_val != text_val.strip() or text_val != text_val.upper()):
                highlights.append(
                    DirtyCellHighlight(
                        row_index=row_idx,
                        column=col,
                        badge_zh="主键脏空格",
                        detail_zh="活动编码含多余空格及大小写不统一，直接 Join 将导致渠道归因丢失。",
                    )
                )
            elif col == "erp_order_ref" and text_val.startswith("ORD-"):
                highlights.append(
                    DirtyCellHighlight(
                        row_index=row_idx,
                        column=col,
                        badge_zh="主键前缀漂移",
                        detail_zh="含 ORD- 前缀，与订单库纯数字主键不一致，清洗时统一剥离前缀。",
                    )
                )
            elif col == "webhook_retry_seq" and isinstance(val, int) and val > 1:
                highlights.append(
                    DirtyCellHighlight(
                        row_index=row_idx,
                        column=col,
                        badge_zh="Webhook重试",
                        detail_zh=f"第 {val} 次回调重复推送记录，清洗时按最新序列号去重。",
                    )
                )
            elif col == "campaign_id" and "ORPHAN" in text_val.upper():
                highlights.append(
                    DirtyCellHighlight(
                        row_index=row_idx,
                        column=col,
                        badge_zh="孤儿投放计划",
                        detail_zh="未在维度表登记的历史投放计划，清洗时需归集渠道防止广告费漏计。",
                    )
                )
            elif col == "raw_sku_num":
                highlights.append(
                    DirtyCellHighlight(
                        row_index=row_idx,
                        column=col,
                        badge_zh="SKU编码漂移",
                        detail_zh="以纯数字存储 SKU，清洗时统一补零规范为 SKU-XXXXX 以便关联。",
                    )
                )
    return highlights
