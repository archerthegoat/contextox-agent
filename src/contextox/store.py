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
import threading
from typing import Any, Callable, Iterator
from uuid import uuid4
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
    KbBusinessConfirmResponse,
    KbBusinessReviewState,
    KbCanvasTablesResponse,
    KbCloneDraftResponse,
    KbConfirmDecision,
    KbConfirmationRecord,
    KbFinalApprovalState,
    KbFinalApproveResponse,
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

CREATE TRIGGER IF NOT EXISTS trg_kb_entries_no_update
BEFORE UPDATE ON knowledge_base_entries
BEGIN
    SELECT RAISE(ABORT, 'knowledge_base_entries are immutable');
END;

CREATE TRIGGER IF NOT EXISTS trg_kb_entries_no_delete
BEFORE DELETE ON knowledge_base_entries
BEGIN
    SELECT RAISE(ABORT, 'knowledge_base_entries are immutable');
END;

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
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.db_path), timeout=10.0, isolation_level=None)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode = WAL")
        con.execute("PRAGMA synchronous = NORMAL")
        con.execute("PRAGMA foreign_keys = ON")
        con.execute("PRAGMA busy_timeout = 5000")
        return con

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
        """No persistent connections held open; exists for clean lifecycle parity."""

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
        with self._lock:
            con = self._connect()
            try:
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
            finally:
                con.close()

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
            row = con.execute("SELECT * FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
            assert row is not None
            return self._hydrate_workspace(con, row)

    def list_workspaces(self) -> list[Workspace]:
        with self._lock:
            con = self._connect()
            try:
                rows = con.execute(
                    "SELECT * FROM workspaces ORDER BY created_at DESC, workspace_id ASC"
                ).fetchall()
                return [self._hydrate_workspace(con, r) for r in rows]
            finally:
                con.close()

    def get_workspace(self, workspace_id: str) -> Workspace:
        ws_id = _validate_id(workspace_id, "workspace_id")
        with self._lock:
            con = self._connect()
            try:
                row = con.execute("SELECT * FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
                if row is None:
                    raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
                return self._hydrate_workspace(con, row)
            finally:
                con.close()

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
            row = con.execute("SELECT * FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
            assert row is not None
            return self._hydrate_workspace(con, row)

    # -----------------------------------------------------------------------
    # Source Tables & BU Access Annotation
    # -----------------------------------------------------------------------

    def list_source_tables_raw(self, workspace_id: str) -> list[dict[str, Any]]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        with self._lock:
            con = self._connect()
            try:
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
            finally:
                con.close()

    def get_source_table(self, workspace_id: str, table_name: str) -> dict[str, Any] | None:
        ws_id = _validate_id(workspace_id, "workspace_id")
        with self._lock:
            con = self._connect()
            try:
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
            finally:
                con.close()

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
        records: list[DataSourceRecord] = []
        for src in raw_sources:
            owner_bu: OperatingBuId = src["bu_id"]
            tier: AccessTier = src["access_tier"]
            post_tier: AccessTier = src["post_silver_tier"]
            silver_compiled = bool(src["silver_compiled"])
            table_name = str(src["table_name"])

            status: SourceAccessStatus
            reason: str
            elevated_preview = False
            if actor_bu == owner_bu:
                status = "ALLOWED_RAW"
                reason = f"Owner BU ({owner_bu}) has local read-only Zone 0 access."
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
                    reason = f"PRIVATE_NEVER_CROSS owned by {owner_bu}; hard-blocked for {actor_bu}."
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
                    reason = f"ELEVATION_GATED owned by {owner_bu}; requires unexpired CrossBuGrant."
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
                    bu_id=owner_bu,
                    table_name=table_name,
                    relative_path=src["relative_path"],
                    format=src["format"],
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
            row = con.execute("SELECT * FROM cleansing_plans WHERE plan_id = ?", (plan_id,)).fetchone()
            assert row is not None
            return self._row_to_plan(row)

    def get_cleansing_plan(self, workspace_id: str, plan_id: str) -> CleansingPlanRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        with self._lock:
            con = self._connect()
            try:
                row = con.execute(
                    "SELECT * FROM cleansing_plans WHERE workspace_id = ? AND plan_id = ?",
                    (ws_id, plan_id),
                ).fetchone()
                if row is None:
                    raise StoreNotFoundError("cleansing_plan_not_found", f"Plan {plan_id!r} not found.")
                return self._row_to_plan(row)
            finally:
                con.close()

    def list_cleansing_plans(
        self, workspace_id: str, bu_id: OperatingBuId | None = None
    ) -> list[CleansingPlanRecord]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        with self._lock:
            con = self._connect()
            try:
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
            finally:
                con.close()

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
            con.execute(
                "UPDATE workspaces SET updated_at = ? WHERE workspace_id = ?",
                (now, ws_id),
            )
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
            row = con.execute(
                "SELECT * FROM dual_bu_adjudications WHERE workspace_id = ? AND ticket_id = ?",
                (ws_id, ticket_id),
            ).fetchone()
            assert row is not None
            return self._hydrate_adjudication(con, row)

    def list_missions(self, workspace_id: str) -> list[DeMissionRecord]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        with self._lock:
            con = self._connect()
            try:
                ws = con.execute("SELECT workspace_id FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
                if ws is None:
                    raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
                rows = con.execute(
                    "SELECT * FROM missions WHERE workspace_id = ? ORDER BY created_at DESC, mission_id DESC",
                    (ws_id,),
                ).fetchall()
                return [self._hydrate_mission(con, r) for r in rows]
            finally:
                con.close()

    def get_mission(self, workspace_id: str, mission_id: str) -> DeMissionRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        with self._lock:
            con = self._connect()
            try:
                row = con.execute(
                    "SELECT * FROM missions WHERE workspace_id = ? AND mission_id = ?",
                    (ws_id, mission_id),
                ).fetchone()
                if row is None:
                    raise StoreNotFoundError("mission_not_found", f"Mission {mission_id!r} not found.")
                return self._hydrate_mission(con, row)
            finally:
                con.close()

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
        with self._lock:
            con = self._connect()
            try:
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
            finally:
                con.close()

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
        with self._lock:
            con = self._connect()
            try:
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
            finally:
                con.close()

    def revoke_cross_bu_grant(self, workspace_id: str, grant_id: str) -> None:
        ws_id = _validate_id(workspace_id, "workspace_id")
        with self._tx(immediate=True) as con:
            cur = con.execute(
                "UPDATE cross_bu_grants SET revoked = 1 WHERE workspace_id = ? AND grant_id = ?",
                (ws_id, grant_id),
            )
            if cur.rowcount == 0:
                raise StoreNotFoundError("grant_not_found", f"Grant {grant_id!r} not found.")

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
        with self._lock:
            con = self._connect()
            try:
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
            finally:
                con.close()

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
        with self._lock:
            con = self._connect()
            try:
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
            finally:
                con.close()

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
        row_count, columns, snippet = _profile_uploaded_bytes(raw_bytes, resolved_kind)
        file_sha = hashlib.sha256(raw_bytes).hexdigest()
        upload_id = f"upl_{uuid4().hex[:12]}"
        uploads_dir = self.workspace_uploads_dir(ws_id)
        stored_name = f"{upload_id}_{safe_filename}"
        dest_path = (uploads_dir / stored_name).resolve()
        if uploads_dir.resolve() != dest_path.parent:
            raise StoreValidationError(
                "invalid_filename_path_traversal",
                "检测到非法路径跳转，上传已拦截。",
            )

        dest_path.write_bytes(raw_bytes)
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
                    len(raw_bytes),
                    row_count,
                    len(columns),
                    json.dumps(columns, ensure_ascii=False),
                    snippet,
                    file_sha,
                    description.strip() or f"用户上传的 {resolved_kind.upper()} 知识文件（{safe_filename}）",
                    now,
                ),
            )
            # Also register uploaded tabular CSVs owned by an operating BU in source_tables
            # so `/sources` includes them seamlessly without altering DataSourceRecord schema.
            if resolved_kind == "csv" and bu_id in ("fin_bu", "ecom_bu"):
                con.execute(
                    """
                    INSERT INTO source_tables
                        (source_id, workspace_id, bu_id, table_name, relative_path, format,
                         access_tier, post_silver_tier, row_count, byte_size, sha256,
                         pii_columns_json, description, registered_at)
                    VALUES (?, ?, ?, ?, ?, 'csv', ?, ?, ?, ?, ?, '[]', ?, ?)
                    """,
                    (
                        f"upl_{upload_id}",
                        ws_id,
                        bu_id,
                        table_name,
                        rel_path,
                        effective_tier,
                        effective_tier,
                        row_count,
                        len(raw_bytes),
                        file_sha,
                        description.strip() or f"上传 CSV 文件：{safe_filename}",
                        now,
                    ),
                )

            row = con.execute(
                "SELECT * FROM uploaded_files WHERE workspace_id = ? AND upload_id = ?",
                (ws_id, upload_id),
            ).fetchone()
            assert row is not None
            return self._row_to_uploaded_file(row)

    def list_uploaded_files(self, workspace_id: str) -> list[UploadedFileRecord]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)
        with self._lock:
            con = self._connect()
            try:
                rows = con.execute(
                    """
                    SELECT * FROM uploaded_files
                    WHERE workspace_id = ?
                    ORDER BY created_at DESC, upload_id DESC
                    """,
                    (ws_id,),
                ).fetchall()
                return [self._row_to_uploaded_file(r) for r in rows]
            finally:
                con.close()

    def get_uploaded_file(self, workspace_id: str, identifier: str) -> UploadedFileRecord | None:
        ws_id = _validate_id(workspace_id, "workspace_id")
        with self._lock:
            con = self._connect()
            try:
                row = con.execute(
                    """
                    SELECT * FROM uploaded_files
                    WHERE workspace_id = ? AND (table_name = ? OR upload_id = ? OR filename = ?)
                    LIMIT 1
                    """,
                    (ws_id, identifier, identifier, identifier),
                ).fetchone()
                return self._row_to_uploaded_file(row) if row is not None else None
            finally:
                con.close()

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
            row = con.execute(
                "SELECT * FROM db_connections WHERE workspace_id = ? AND connection_id = ?",
                (ws_id, conn_id),
            ).fetchone()
            assert row is not None
            return self._row_to_db_connection(row)

    def list_db_connections(self, workspace_id: str) -> list[DbConnectionRecord]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)
        with self._lock:
            con = self._connect()
            try:
                rows = con.execute(
                    """
                    SELECT * FROM db_connections
                    WHERE workspace_id = ?
                    ORDER BY created_at DESC, connection_id DESC
                    """,
                    (ws_id,),
                ).fetchall()
                return [self._row_to_db_connection(r) for r in rows]
            finally:
                con.close()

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

    def _ensure_baseline_kb_entries_in_tx(self, con: sqlite3.Connection, ws_id: str) -> None:
        ws_row = con.execute(
            "SELECT seeded FROM workspaces WHERE workspace_id = ?",
            (ws_id,),
        ).fetchone()
        if ws_row is None or not bool(ws_row["seeded"]):
            return
        cnt_row = con.execute(
            "SELECT COUNT(*) AS cnt FROM knowledge_base_entries WHERE workspace_id = ?",
            (ws_id,),
        ).fetchone()
        if cnt_row is not None and int(cnt_row["cnt"]) > 0:
            return

        draft_row = self._ensure_draft_row_in_tx(con, ws_id)
        draft_id = str(draft_row["draft_id"])
        approver_name = "陈明（企业超管）"

        for spec in _baseline_kb_entry_specs():
            base_entry_id = str(spec["entry_id"])
            # Preserve exact canonical ID for primary workspace; disambiguate if another workspace in the same DB holds it.
            clash = con.execute(
                "SELECT workspace_id FROM knowledge_base_entries WHERE entry_id = ?",
                (base_entry_id,),
            ).fetchone()
            entry_id = (
                base_entry_id
                if clash is None
                else f"{base_entry_id}_{ws_id[-6:]}"
            )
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
        self.get_workspace(ws_id)
        with self._tx(immediate=True) as con:
            row = self._ensure_draft_row_in_tx(con, ws_id)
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

            existing_cnt_row = con.execute(
                """
                SELECT COUNT(*) AS cnt FROM knowledge_base_entries
                WHERE workspace_id = ? AND entry_id NOT LIKE 'kbe_baseline_%'
                """,
                (ws_id,),
            ).fetchone()
            minor_idx = int(existing_cnt_row["cnt"]) if existing_cnt_row is not None else 0
            semver = f"v1.{minor_idx}.0"
            entry_id = f"kbe_{uuid4().hex[:12]}"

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

            draft_obj = self._row_to_kb_schema_draft(cur)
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
            return KbFinalApproveResponse(
                entry=self._row_to_kb_entry(entry_row),
                schema_draft=self._row_to_kb_schema_draft(updated_draft),
                audit_receipt=audit_receipt,
                idempotent_replay=False,
            )

    def list_kb_entries(self, workspace_id: str) -> list[KnowledgeBaseEntryRecord]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        ws = self.get_workspace(ws_id)
        if ws.seeded:
            with self._tx(immediate=True) as con:
                self._ensure_baseline_kb_entries_in_tx(con, ws_id)
        with self._lock:
            con = self._connect()
            try:
                rows = con.execute(
                    """
                    SELECT * FROM knowledge_base_entries
                    WHERE workspace_id = ?
                    ORDER BY merged_at DESC, rowid DESC
                    """,
                    (ws_id,),
                ).fetchall()
                return [self._row_to_kb_entry(r) for r in rows]
            finally:
                con.close()

    def get_workspace_canvas_tables(self, workspace_id: str) -> list[str]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)
        with self._tx(immediate=True) as con:
            return self._ensure_seeded_canvas_in_tx(con, ws_id)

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
        with self._tx(immediate=True) as con:
            if ws.seeded:
                self._ensure_baseline_kb_entries_in_tx(con, ws_id)
            selected_tables = self._ensure_seeded_canvas_in_tx(con, ws_id)
            draft_row = self._ensure_draft_row_in_tx(con, ws_id)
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
        with self._tx(immediate=True) as con:
            ws_row = con.execute(
                "SELECT workspace_id, enterprise_name, seeded FROM workspaces WHERE workspace_id = ?",
                (ws_id,),
            ).fetchone()
            if ws_row is None:
                raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
            self._ensure_org_baseline_in_tx(con, ws_id)
            if bool(ws_row["seeded"]):
                self._ensure_baseline_kb_entries_in_tx(con, ws_id)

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
        with self._lock:
            con = self._connect()
            try:
                row = con.execute(
                    """
                    SELECT * FROM org_access_grants
                    WHERE workspace_id = ? AND target_table = ? AND grantee_bu = ? AND status = 'active'
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    (ws_id, target_table, grantee_bu),
                ).fetchone()
                return self._row_to_org_grant(row) if row is not None else None
            finally:
                con.close()

    def list_org_grants(
        self,
        workspace_id: str,
        *,
        grantee_bu: BuId | None = None,
        active_only: bool = False,
    ) -> list[OrgAccessGrantRecord]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        with self._lock:
            con = self._connect()
            try:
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
            finally:
                con.close()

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
        with self._tx(immediate=True) as con:
            ws_row = con.execute(
                "SELECT workspace_id, seeded FROM workspaces WHERE workspace_id = ?",
                (ws_id,),
            ).fetchone()
            if ws_row is None:
                raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
            if bool(ws_row["seeded"]):
                self._ensure_baseline_kb_entries_in_tx(con, ws_id)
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
        with self._lock:
            con = self._connect()
            try:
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
            finally:
                con.close()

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

        # Build 4-column Enterprise Lineage Graph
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

        plans = self.list_cleansing_plans(ws_id)
        rules_count = sum(len(p.spec.rules) for p in plans if p.status == "compiled")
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

        # Derive consumer nodes from workspace org_departments
        overview = self.build_org_overview(ws_id)
        consumer_nodes: list[KbLineageConsumerNode] = []
        for dept in overview.departments:
            cid = f"bu:{dept.dept_id}"
            if dept.dsh_bu_scope == "federation_mediator":
                acc_label = "共享口径 + k≥10 聚合总览"
            elif dept.dsh_bu_scope == "fin_bu":
                acc_label = "财务口径对账 + 聚合只读"
            else:
                acc_label = "电商运营问数 + 聚合只读"
            consumer_nodes.append(
                KbLineageConsumerNode(
                    id=cid,
                    label_zh=dept.name_zh,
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
        """Run deterministic read-only DuckDB queries producing PII-free, k>=10 rows for a KB entry."""
        field_meta_by_key: dict[str, KbSchemaField] = {f.key: f for f in entry.fields if f.selected}
        if not field_meta_by_key:
            field_meta_by_key = {f.key: f for f in entry.fields}

        if not ws.seeded or not ws.dataset_dir:
            cols = [
                KbViewDataColumn(
                    key=f.key,
                    label_zh=f.label_zh,
                    dtype=f.json_type,
                    access_tier=f.access_tier,
                )
                for f in field_meta_by_key.values()
            ]
            return cols, []

        dataset_root = Path(ws.dataset_dir).resolve()
        p_dim = dataset_root / "dim_channel_campaign_map_dirty.csv"
        p_orders = dataset_root / "ods_ch_order_events_raw.parquet"
        p_returns = dataset_root / "ods_erp_returns_clawbacks_raw.parquet"
        p_fin_rev = dataset_root / "fin_recognized_rev_gl.csv"
        p_fin_mktg = dataset_root / "fin_accrued_mktg_ledger.csv"

        is_channel_sku = entry.entry_id == "kbe_baseline_channel_sku" or (
            "sku_key" in field_meta_by_key and "campaign_id" in field_meta_by_key
        )
        is_rev_or_mktg = (
            entry.entry_id == "kbe_baseline_rev_recognition"
            or any(
                k in field_meta_by_key
                for k in (
                    "gmv_paid_wan",
                    "valid_order_wan",
                    "t21_return_wan",
                    "fin_net_revenue_wan",
                    "fin_accrued_mktg_wan",
                    "ecom_ad_spend_wan",
                    "accrued_roi",
                )
            )
            or any(
                t in entry.source_tables
                for t in ("fin_recognized_rev_gl", "fin_accrued_mktg_ledger")
            )
        )

        # Case 1: Channel & SKU Master Data KB
        if is_channel_sku and p_dim.is_file() and p_orders.is_file():
            dim_sql = str(p_dim).replace("'", "''")
            ord_sql = str(p_orders).replace("'", "''")
            con = duckdb.connect(":memory:")
            try:
                sql = f"""
                    WITH clean_dim AS (
                        SELECT
                            UPPER(TRIM(raw_campaign_id)) AS campaign_id,
                            ANY_VALUE(TRIM(channel_id)) AS channel_id,
                            ANY_VALUE(TRIM(channel_name_zh)) AS channel_name_zh
                        FROM read_csv_auto('{dim_sql}', header=true)
                        WHERE campaign_tier != 'LEGACY_STALE'
                          AND TRIM(channel_id) IN ('CH1', 'CH2', 'CH3', 'CH4')
                        GROUP BY UPPER(TRIM(raw_campaign_id))
                    ),
                    orders_mapped AS (
                        SELECT
                            COALESCE(
                                d.channel_id,
                                CASE
                                    WHEN UPPER(o.campaign_id) LIKE '%DY%' OR UPPER(o.campaign_id) LIKE '%CH1%' THEN 'CH1'
                                    WHEN UPPER(o.campaign_id) LIKE '%XHS%' OR UPPER(o.campaign_id) LIKE '%CH2%' THEN 'CH2'
                                    WHEN UPPER(o.campaign_id) LIKE '%TM%' OR UPPER(o.campaign_id) LIKE '%CH3%' THEN 'CH3'
                                    ELSE 'CH4'
                                END
                            ) AS channel_id,
                            COALESCE(
                                d.channel_name_zh,
                                CASE
                                    WHEN UPPER(o.campaign_id) LIKE '%DY%' OR UPPER(o.campaign_id) LIKE '%CH1%' THEN '抖音直播'
                                    WHEN UPPER(o.campaign_id) LIKE '%XHS%' OR UPPER(o.campaign_id) LIKE '%CH2%' THEN '小红书'
                                    WHEN UPPER(o.campaign_id) LIKE '%TM%' OR UPPER(o.campaign_id) LIKE '%CH3%' THEN '天猫旗舰'
                                    ELSE '私域小程序'
                                END
                            ) AS channel_name_zh,
                            UPPER(TRIM(o.campaign_id)) AS campaign_id,
                            o.sku_id AS sku_key
                        FROM read_parquet('{ord_sql}') o
                        LEFT JOIN clean_dim d
                          ON d.campaign_id = UPPER(TRIM(o.campaign_id))
                        WHERE NOT COALESCE(o.is_deleted, FALSE)
                          AND o.raw_status != 'QA_STRESS'
                    )
                    SELECT
                        channel_id,
                        ANY_VALUE(channel_name_zh) AS channel_name_zh,
                        MIN(campaign_id) AS campaign_id,
                        sku_key,
                        CASE (TRY_CAST(RIGHT(sku_key, 5) AS INTEGER) % 3)
                            WHEN 0 THEN '轻量冲锋衣'
                            WHEN 1 THEN '露营装备'
                            ELSE '徒步背包'
                        END AS sku_category,
                        TRUE AS is_active_channel,
                        CAST(COUNT(*) AS BIGINT) AS order_count
                    FROM orders_mapped
                    GROUP BY channel_id, sku_key
                    HAVING COUNT(*) >= 10
                    ORDER BY order_count DESC, channel_id ASC, sku_key ASC
                    LIMIT {limit}
                """
                fetched = con.execute(sql).fetchall()
            finally:
                con.close()

            cols = [
                KbViewDataColumn(key="channel_id", label_zh="标准渠道编码", dtype="string", access_tier="SHARED_CONTRACT"),
                KbViewDataColumn(key="channel_name_zh", label_zh="渠道中文名称", dtype="string", access_tier="SHARED_CONTRACT"),
                KbViewDataColumn(key="campaign_id", label_zh="标准投放活动ID", dtype="string", access_tier="SHARED_CONTRACT"),
                KbViewDataColumn(key="sku_key", label_zh="商品标准 SKU 编码", dtype="string", access_tier="SHARED_CONTRACT"),
                KbViewDataColumn(key="sku_category", label_zh="商品核心品类", dtype="string", access_tier="SHARED_CONTRACT"),
                KbViewDataColumn(key="is_active_channel", label_zh="是否活跃在投渠道", dtype="boolean", access_tier="SHARED_CONTRACT"),
                KbViewDataColumn(key="order_count", label_zh="聚合有效订单数 (k≥10)", dtype="integer", access_tier="BOUNDARY_AGGREGATE"),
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

        # Case 2: Revenue Recognition / Cross-BU Revenue & Marketing Bridge KB
        if is_rev_or_mktg and p_fin_rev.is_file():
            rev_sql = str(p_fin_rev).replace("'", "''")
            ret_sql = str(p_returns).replace("'", "''") if p_returns.is_file() else None
            mktg_sql = str(p_fin_mktg).replace("'", "''") if p_fin_mktg.is_file() else None
            con = duckdb.connect(":memory:")
            try:
                ret_cte = (
                    f"""
                    ret_agg AS (
                        SELECT
                            order_fiscal_month AS fiscal_month,
                            channel_id,
                            ROUND(SUM(CASE WHEN refund_stage = 'PRE_SHIP_7D' THEN refund_amt_cny ELSE 0 END) / 10000.0, 2) AS pre_ship_cancel_wan,
                            ROUND(SUM(CASE WHEN refund_stage = 'POST_DELIVERY_T8_T21' THEN refund_amt_cny ELSE 0 END) / 10000.0, 2) AS post_t21_return_wan
                        FROM read_parquet('{ret_sql}')
                        WHERE webhook_retry_seq = 1
                        GROUP BY order_fiscal_month, channel_id
                        HAVING COUNT(*) >= 10
                    )
                    """
                    if ret_sql
                    else """
                    ret_agg AS (
                        SELECT '' AS fiscal_month, '' AS channel_id, 0.0 AS pre_ship_cancel_wan, 0.0 AS post_t21_return_wan WHERE FALSE
                    )
                    """
                )
                mktg_cte = (
                    f"""
                    mktg_parsed AS (
                        SELECT
                            fiscal_month,
                            channel_id,
                            entry_type,
                            CASE
                                WHEN CONTAINS(raw_amount_text, '万') THEN
                                    TRY_CAST(REPLACE(REPLACE(REPLACE(TRIM(raw_amount_text), '¥', ''), ',', ''), '万', '') AS DOUBLE) * 10000.0
                                ELSE
                                    TRY_CAST(REPLACE(REPLACE(TRIM(raw_amount_text), '¥', ''), ',', '') AS DOUBLE)
                            END AS amt_cny
                        FROM read_csv_auto('{mktg_sql}', header=true)
                    ),
                    mktg_agg AS (
                        SELECT
                            fiscal_month,
                            channel_id,
                            ROUND(SUM(CASE WHEN entry_type = 'DIRECT_AD_BILLING' THEN COALESCE(amt_cny, 0) ELSE 0 END) / 10000.0, 2) AS ecom_ad_spend_wan,
                            ROUND(SUM(COALESCE(amt_cny, 0)) / 10000.0, 2) AS fin_accrued_mktg_wan
                        FROM mktg_parsed
                        GROUP BY fiscal_month, channel_id
                        HAVING COUNT(*) >= 10
                    )
                    """
                    if mktg_sql
                    else """
                    mktg_agg AS (
                        SELECT '' AS fiscal_month, '' AS channel_id, 0.0 AS ecom_ad_spend_wan, 0.0 AS fin_accrued_mktg_wan WHERE FALSE
                    )
                    """
                )
                sql = f"""
                    WITH rev_agg AS (
                        SELECT
                            fiscal_month,
                            channel_id,
                            COUNT(*) AS gl_row_cnt,
                            ROUND(SUM(CASE WHEN account_category = 'GROSS_GMV_BILLING' THEN recognized_amt_cny ELSE 0 END) / 10000.0, 2) AS gmv_paid_wan,
                            ROUND(ABS(SUM(CASE WHEN account_category = 'PLATFORM_COUPON_CONTRA' THEN recognized_amt_cny ELSE 0 END)) / 10000.0, 2) AS coupon_contra_wan,
                            ROUND(ABS(SUM(CASE WHEN account_category = 'RETURN_RESERVE_T21' THEN recognized_amt_cny ELSE 0 END)) / 10000.0, 2) AS return_reserve_wan,
                            ROUND(SUM(CASE WHEN gl_group = 'REVENUE' THEN recognized_amt_cny ELSE 0 END) / 10000.0, 2) AS fin_net_revenue_wan,
                            ROUND(SUM(CASE WHEN gl_group = 'COST_OF_SALES' THEN recognized_amt_cny ELSE 0 END) / 10000.0, 2) AS cogs_neg_wan
                        FROM read_csv_auto('{rev_sql}', header=true)
                        GROUP BY fiscal_month, channel_id
                        HAVING COUNT(*) >= 10
                    ),
                    {ret_cte},
                    {mktg_cte}
                    SELECT
                        r.fiscal_month,
                        r.channel_id,
                        r.gmv_paid_wan,
                        ROUND(r.gmv_paid_wan - r.coupon_contra_wan - COALESCE(ret.pre_ship_cancel_wan, 0.0), 2) AS valid_order_wan,
                        COALESCE(ret.post_t21_return_wan, r.return_reserve_wan) AS t21_return_wan,
                        r.fin_net_revenue_wan,
                        COALESCE(m.ecom_ad_spend_wan, 0.0) AS ecom_ad_spend_wan,
                        COALESCE(m.fin_accrued_mktg_wan, 0.0) AS fin_accrued_mktg_wan,
                        CASE
                            WHEN COALESCE(m.fin_accrued_mktg_wan, 0.0) > 0
                            THEN ROUND(r.fin_net_revenue_wan / m.fin_accrued_mktg_wan, 2)
                            ELSE 0.0
                        END AS accrued_roi,
                        ROUND(r.fin_net_revenue_wan + r.cogs_neg_wan - COALESCE(m.fin_accrued_mktg_wan, 0.0), 2) AS cm2_margin_wan
                    FROM rev_agg r
                    LEFT JOIN ret_agg ret
                      ON ret.fiscal_month = r.fiscal_month AND ret.channel_id = r.channel_id
                    LEFT JOIN mktg_agg m
                      ON m.fiscal_month = r.fiscal_month AND m.channel_id = r.channel_id
                    ORDER BY
                        CASE WHEN r.fiscal_month = '2026-10' THEN 0 ELSE 1 END,
                        r.fiscal_month DESC,
                        r.channel_id ASC
                    LIMIT {limit}
                """
                fetched = con.execute(sql).fetchall()
            finally:
                con.close()

            all_metrics: dict[str, tuple[str, str, AccessTier]] = {
                "fiscal_month": ("财报归属月份", "string", "SHARED_CONTRACT"),
                "channel_id": ("标准渠道编码", "string", "SHARED_CONTRACT"),
                "gmv_paid_wan": ("电商支付 GMV (万元)", "number", "BOUNDARY_AGGREGATE"),
                "valid_order_wan": ("电商有效成交额 (万元)", "number", "BOUNDARY_AGGREGATE"),
                "t21_return_wan": ("T+21 跨期退货扣减 (万元)", "number", "BOUNDARY_AGGREGATE"),
                "fin_net_revenue_wan": ("财务净确收收入 (万元)", "number", "BOUNDARY_AGGREGATE"),
                "ecom_ad_spend_wan": ("电商直投广告费 (万元)", "number", "BOUNDARY_AGGREGATE"),
                "fin_accrued_mktg_wan": ("财务权责营销总计 (万元)", "number", "BOUNDARY_AGGREGATE"),
                "accrued_roi": ("财务口径综合 ROI", "number", "BOUNDARY_AGGREGATE"),
                "cm2_margin_wan": ("渠道贡献毛利 CM2 (万元)", "number", "BOUNDARY_AGGREGATE"),
            }
            ordered_keys = ["fiscal_month", "channel_id"]
            for fkey in field_meta_by_key:
                if fkey in all_metrics and fkey not in ordered_keys:
                    ordered_keys.append(fkey)
            if len(ordered_keys) <= 2:
                ordered_keys = [
                    "fiscal_month",
                    "channel_id",
                    "gmv_paid_wan",
                    "valid_order_wan",
                    "t21_return_wan",
                    "fin_net_revenue_wan",
                ]

            cols = []
            for k in ordered_keys:
                f = field_meta_by_key.get(k)
                lbl, dt, tr = all_metrics[k]
                cols.append(
                    KbViewDataColumn(
                        key=k,
                        label_zh=f.label_zh if f else lbl,
                        dtype=f.json_type if f else dt,
                        access_tier=f.access_tier if f else tr,
                    )
                )
            raw_key_idx = {
                "fiscal_month": 0,
                "channel_id": 1,
                "gmv_paid_wan": 2,
                "valid_order_wan": 3,
                "t21_return_wan": 4,
                "fin_net_revenue_wan": 5,
                "ecom_ad_spend_wan": 6,
                "fin_accrued_mktg_wan": 7,
                "accrued_roi": 8,
                "cm2_margin_wan": 9,
            }
            rows = []
            for tup in fetched:
                row_obj: dict[str, Any] = {}
                for k in ordered_keys:
                    row_obj[k] = _json_safe_value(tup[raw_key_idx[k]])
                rows.append(row_obj)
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
                            key=c.name,
                            label_zh=c.name,
                            dtype=c.dtype,
                            access_tier=upl.access_tier,
                        )
                        for c in pcols
                    ],
                    prows,
                )

        # Fallback: safe k-anonymous channel summary from fin_recognized_rev_gl.csv
        if p_fin_rev.is_file():
            rev_sql = str(p_fin_rev).replace("'", "''")
            con = duckdb.connect(":memory:")
            try:
                fetched = con.execute(
                    f"""
                    SELECT
                        fiscal_month,
                        channel_id,
                        ROUND(SUM(CASE WHEN gl_group = 'REVENUE' THEN recognized_amt_cny ELSE 0 END) / 10000.0, 2) AS fin_net_revenue_wan
                    FROM read_csv_auto('{rev_sql}', header=true)
                    GROUP BY fiscal_month, channel_id
                    HAVING COUNT(*) >= 10
                    ORDER BY CASE WHEN fiscal_month = '2026-10' THEN 0 ELSE 1 END, fiscal_month DESC, channel_id ASC
                    LIMIT {limit}
                    """
                ).fetchall()
            finally:
                con.close()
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
        return [], []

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
            else f"read_csv_auto('{escaped_path}', all_varchar=true)"
        )

        sensitive_cols = set(DEFAULT_PII_OR_SECRET_COLUMNS) | set(src.get("pii_columns", []))
        con = duckdb.connect(":memory:")
        try:
            desc_rows = con.execute(f"DESCRIBE SELECT * FROM {reader_expr}").fetchall()
            col_names = [str(r[0]) for r in desc_rows]
            col_types = {str(r[0]): str(r[1]) for r in desc_rows}
            total_row = con.execute(f"SELECT COUNT(*) FROM {reader_expr}").fetchone()
            total_rows = int(total_row[0]) if total_row else int(src["row_count"])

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

            fetched = con.execute(sample_sql).fetchall()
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

        if table_name in direct_views:
            req_bu, owner_only, base_sql = direct_views[table_name]
            if req_bu == "ecom_bu" and not ecom_ready:
                raise StoreConflictError(
                    "silver_views_not_compiled",
                    "电商部清洗视图尚未编译，请先在第 3 步完成电商部只读清洗。",
                )
            if req_bu == "fin_bu" and not fin_ready:
                raise StoreConflictError(
                    "silver_views_not_compiled",
                    "财务部清洗视图尚未编译，请先在第 3 步完成财务部只读清洗。",
                )
            if owner_only and actor_bu != req_bu:
                # Cross-BU callers automatically receive k-anonymous ledger aggregates instead of event-level rows!
                agg_view = "silver_ecom.ledger_entry" if req_bu == "ecom_bu" else "silver_fin.ledger_entry"
                target_view = agg_view
                base_sql = f"SELECT * FROM {agg_view} WHERE row_count >= 10 ORDER BY fiscal_month DESC, channel_id ASC"
            else:
                target_view = table_name
            count_sql = f"SELECT COUNT(*) FROM ({base_sql}) _sub"
            select_sql = f"{base_sql} LIMIT {bounded}"
        elif table_name == "ods_ch_order_events_raw":
            if not ecom_ready:
                raise StoreConflictError("silver_views_not_compiled", "电商部清洗视图尚未编译，请先在第 3 步执行物理清洗。")
            if actor_bu == "ecom_bu":
                target_view = "silver_ecom.event_fact"
                base_sql = "SELECT * FROM silver_ecom.event_fact WHERE event_type = 'ORDER' ORDER BY fiscal_month DESC"
            else:
                target_view = "silver_ecom.ledger_entry"
                base_sql = (
                    "SELECT * FROM silver_ecom.ledger_entry "
                    "WHERE source_table = 'ods_ch_order_events_raw' AND row_count >= 10 "
                    "ORDER BY fiscal_month DESC, channel_id ASC"
                )
            count_sql = f"SELECT COUNT(*) FROM ({base_sql}) _sub"
            select_sql = f"{base_sql} LIMIT {bounded}"
        elif table_name == "ods_erp_returns_clawbacks_raw":
            if not ecom_ready:
                raise StoreConflictError("silver_views_not_compiled", "电商部清洗视图尚未编译，请先在第 3 步执行物理清洗。")
            if actor_bu == "ecom_bu":
                target_view = "silver_ecom.event_fact"
                base_sql = "SELECT * FROM silver_ecom.event_fact WHERE event_type = 'RETURN' ORDER BY fiscal_month DESC"
            else:
                target_view = "silver_ecom.ledger_entry"
                base_sql = (
                    "SELECT * FROM silver_ecom.ledger_entry "
                    "WHERE source_table = 'ods_erp_returns_clawbacks_raw' AND row_count >= 10 "
                    "ORDER BY fiscal_month DESC, channel_id ASC"
                )
            count_sql = f"SELECT COUNT(*) FROM ({base_sql}) _sub"
            select_sql = f"{base_sql} LIMIT {bounded}"
        elif table_name == "ods_ad_spend_daily_raw":
            if not ecom_ready:
                raise StoreConflictError("silver_views_not_compiled", "电商部清洗视图尚未编译，请先在第 3 步执行物理清洗。")
            if actor_bu == "ecom_bu":
                target_view = "silver_ecom.event_fact"
                base_sql = "SELECT * FROM silver_ecom.event_fact WHERE event_type = 'AD_SPEND' ORDER BY fiscal_month DESC"
            else:
                target_view = "silver_ecom.ledger_entry"
                base_sql = (
                    "SELECT * FROM silver_ecom.ledger_entry "
                    "WHERE source_table = 'ods_ad_spend_daily_raw' AND row_count >= 10 "
                    "ORDER BY fiscal_month DESC, channel_id ASC"
                )
            count_sql = f"SELECT COUNT(*) FROM ({base_sql}) _sub"
            select_sql = f"{base_sql} LIMIT {bounded}"
        elif table_name == "ods_wms_logistics_cost_raw":
            if not ecom_ready:
                raise StoreConflictError("silver_views_not_compiled", "电商部清洗视图尚未编译，请先在第 3 步执行物理清洗。")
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
            count_sql = f"SELECT COUNT(*) FROM ({base_sql}) _sub"
            select_sql = f"{base_sql} LIMIT {bounded}"
        elif table_name == "dim_channel_campaign_map_dirty":
            if not ecom_ready:
                raise StoreConflictError("silver_views_not_compiled", "电商部清洗视图尚未编译，请先在第 3 步执行物理清洗。")
            target_view = "silver_ecom.entity"
            base_sql = "SELECT * FROM silver_ecom.entity"
            count_sql = f"SELECT COUNT(*) FROM ({base_sql}) _sub"
            select_sql = f"{base_sql} LIMIT {bounded}"
        elif table_name == "fin_accrued_mktg_ledger":
            if not fin_ready:
                raise StoreConflictError("silver_views_not_compiled", "财务部清洗视图尚未编译，请先在第 3 步执行物理清洗。")
            if actor_bu == "fin_bu":
                target_view = "silver_fin.event_fact"
                base_sql = "SELECT * FROM silver_fin.event_fact WHERE event_type = 'MKTG_ACCRUAL' ORDER BY fiscal_month DESC"
            else:
                target_view = "silver_fin.ledger_entry"
                base_sql = (
                    "SELECT * FROM silver_fin.ledger_entry "
                    "WHERE source_table = 'fin_accrued_mktg_ledger' AND row_count >= 10 "
                    "ORDER BY fiscal_month DESC, channel_id ASC"
                )
            count_sql = f"SELECT COUNT(*) FROM ({base_sql}) _sub"
            select_sql = f"{base_sql} LIMIT {bounded}"
        elif table_name == "fin_recognized_rev_gl":
            if not fin_ready:
                raise StoreConflictError("silver_views_not_compiled", "财务部清洗视图尚未编译，请先在第 3 步执行物理清洗。")
            if actor_bu == "fin_bu":
                target_view = "silver_fin.event_fact"
                base_sql = "SELECT * FROM silver_fin.event_fact WHERE event_type = 'GL_RECOGNITION' ORDER BY fiscal_month DESC"
            else:
                target_view = "silver_fin.ledger_entry"
                base_sql = (
                    "SELECT * FROM silver_fin.ledger_entry "
                    "WHERE source_table = 'fin_recognized_rev_gl' AND row_count >= 10 "
                    "ORDER BY fiscal_month DESC, channel_id ASC"
                )
            count_sql = f"SELECT COUNT(*) FROM ({base_sql}) _sub"
            select_sql = f"{base_sql} LIMIT {bounded}"
        else:
            raise StoreNotFoundError(
                "silver_view_not_found",
                f"数据表 {table_name!r} 没有对应的只读清洗视图。",
            )

        con = duckdb.connect(str(analytics_db), read_only=True)
        try:
            total_row = con.execute(count_sql, params).fetchone()
            total_rows = int(total_row[0]) if total_row else 0
            desc_rows = con.execute(f"DESCRIBE {select_sql}", params).fetchall()
            col_names = [str(r[0]) for r in desc_rows]
            col_types = {str(r[0]): str(r[1]) for r in desc_rows}
            fetched = con.execute(select_sql, params).fetchall()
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
            f"不支持的文件格式 {ext or '(无后缀)'}，仅支持 .csv / .json / .md / .txt / .xlsx。",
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
        "name_zh": "跨部门总控",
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
