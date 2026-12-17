"""Core SQLite/DuckDB persistence, connection pooling, migrations, and workspace CRUD."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import threading
from typing import Any, Callable, Iterator
from uuid import uuid4
import weakref

import duckdb

from contextox.adapters.base import utc_now_rfc3339
from contextox.cleansing import register_pre_compile_hook, unregister_pre_compile_hook
from contextox.models import BU_METADATA, BuId, BusinessUnitRecord, ExecutionMode, ProviderKind, RunEventEnvelope, Workspace
from contextox.scenarios import get_default_scenario_pack, load_scenario_pack

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,80}$")
_LIVE_STORES_LOCK = threading.Lock()
_LIVE_STORES: weakref.WeakValueDictionary[Path, GovernanceDb] = weakref.WeakValueDictionary()


class StoreError(Exception):
    def __init__(self, code: str, message: str) -> None:
        self.code, self.message = code, message
        super().__init__(f"[{code}] {message}")


class StoreNotFoundError(StoreError): ...
class StoreConflictError(StoreError): ...
class StoreValidationError(StoreError, ValueError): ...
class StorePermissionError(StoreError): ...


def _validate_id(value: str, label: str = "id") -> str:
    if not isinstance(value, str) or not _SAFE_ID_RE.fullmatch(value):
        raise StoreValidationError(f"invalid_{label}", f"Invalid {label}: {value!r}")
    return value


def _parse_iso_utc(raw: str) -> datetime:
    parsed = datetime.fromisoformat(raw[:-1] + "+00:00" if raw.endswith("Z") else raw)
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)


def _json_safe_value(val: Any) -> Any:
    if val is None or isinstance(val, (str, int, float, bool)):
        return val
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, (datetime, date)):
        return val.isoformat(sep=" ") if isinstance(val, datetime) else val.isoformat()
    return f"<{len(val)} bytes>" if isinstance(val, bytes) else str(val)


def _mask_sensitive_value(col_name: str, val: Any, *, super_admin: bool = False, elevation_mask: bool = False) -> str:
    if elevation_mask:
        return "[审批脱敏展示]"
    if super_admin:
        return "[绝密列 · 超管脱敏展示]"
    text = str(val or "")
    return f"{text[:3]}****{text[-4:]}" if ("phone" in col_name and len(text) >= 7) else "[绝密列 · 本部门脱敏展示]"


def _safe_close(obj: Any) -> None:
    if obj is not None:
        try:
            obj.close()
        except Exception:
            pass


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS workspaces (
    workspace_id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
    enterprise_name TEXT NOT NULL, actor_mode TEXT NOT NULL DEFAULT 'local-simulated-bu-actor',
    seeded INTEGER NOT NULL DEFAULT 0, dataset_dir TEXT, manifest_sha256 TEXT,
    total_rows INTEGER NOT NULL DEFAULT 0, table_count INTEGER NOT NULL DEFAULT 0,
    revision INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS business_units (
    workspace_id TEXT NOT NULL, bu_id TEXT NOT NULL, display_name TEXT NOT NULL, display_name_zh TEXT NOT NULL,
    mcp_scope TEXT NOT NULL, actor_mode TEXT NOT NULL DEFAULT 'local-simulated-bu-actor',
    silver_compiled INTEGER NOT NULL DEFAULT 0, silver_plan_id TEXT, silver_plan_sha256 TEXT, silver_compiled_at TEXT,
    PRIMARY KEY (workspace_id, bu_id), FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS source_tables (
    source_id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, bu_id TEXT NOT NULL, table_name TEXT NOT NULL,
    relative_path TEXT NOT NULL, format TEXT NOT NULL, access_tier TEXT NOT NULL, post_silver_tier TEXT NOT NULL,
    row_count INTEGER NOT NULL, byte_size INTEGER NOT NULL, sha256 TEXT NOT NULL,
    pii_columns_json TEXT NOT NULL DEFAULT '[]', description TEXT NOT NULL DEFAULT '', registered_at TEXT NOT NULL,
    UNIQUE (workspace_id, table_name), FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS cleansing_plans (
    plan_id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, bu_id TEXT NOT NULL, plan_version TEXT NOT NULL,
    version INTEGER NOT NULL, status TEXT NOT NULL, plan_sha256 TEXT NOT NULL, source_manifest_sha256 TEXT NOT NULL,
    spec_json TEXT NOT NULL, approved_by TEXT, compiled_result_json TEXT, created_at TEXT NOT NULL, compiled_at TEXT,
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_cleansing_plans_ws_bu ON cleansing_plans (workspace_id, bu_id, version DESC);
CREATE TABLE IF NOT EXISTS access_grants (
    grant_id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, owner_bu TEXT NOT NULL, grantee_bu TEXT NOT NULL,
    target_resource TEXT NOT NULL, allowed_tier TEXT NOT NULL DEFAULT 'ELEVATION_GATED',
    status TEXT NOT NULL CHECK (status IN ('PENDING', 'ACTIVE', 'REVOKED', 'EXPIRED')),
    aggregation_only INTEGER NOT NULL DEFAULT 1, k_anonymity_min INTEGER NOT NULL DEFAULT 10,
    duration_hours INTEGER NOT NULL DEFAULT 24, expires_at TEXT, requested_by TEXT NOT NULL DEFAULT '',
    approver_bu TEXT, approver_role TEXT, approver_name TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL DEFAULT '', audit_receipt_id TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL, approved_at TEXT, revoked_at TEXT,
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_access_grants_ws_lookup ON access_grants (workspace_id, target_resource, grantee_bu, status);
CREATE TABLE IF NOT EXISTS decision_workspaces (
    workspace_id TEXT PRIMARY KEY, revision INTEGER NOT NULL DEFAULT 0,
    last_simulation_params_json TEXT NOT NULL, latest_drift_guard_json TEXT, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decision_adjudications (
    workspace_id TEXT NOT NULL, adjudication_id TEXT NOT NULL, record_json TEXT NOT NULL, updated_at TEXT NOT NULL,
    PRIMARY KEY (workspace_id, adjudication_id)
);
CREATE TABLE IF NOT EXISTS policy_audit_receipts (
    receipt_id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, bu_id TEXT NOT NULL, actor_role TEXT NOT NULL,
    tool_name TEXT NOT NULL, target_resource TEXT NOT NULL, requested_tier TEXT NOT NULL, decision TEXT NOT NULL,
    reason_code TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', dataset_sha256 TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_receipts_ws_created ON policy_audit_receipts (workspace_id, created_at DESC);
CREATE TRIGGER IF NOT EXISTS trg_policy_audit_receipts_no_update BEFORE UPDATE ON policy_audit_receipts
BEGIN SELECT RAISE(ABORT, 'policy_audit_receipts are append-only and immutable'); END;
CREATE TRIGGER IF NOT EXISTS trg_policy_audit_receipts_no_delete BEFORE DELETE ON policy_audit_receipts
BEGIN SELECT RAISE(ABORT, 'policy_audit_receipts are append-only and immutable'); END;
CREATE TABLE IF NOT EXISTS public_run_events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT NOT NULL UNIQUE, workspace_id TEXT NOT NULL,
    mission_id TEXT, bu_id TEXT, execution_mode TEXT, event_type TEXT NOT NULL, phase TEXT NOT NULL,
    title TEXT NOT NULL, detail TEXT NOT NULL, payload_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_run_events_ws_seq ON public_run_events (workspace_id, seq ASC);
CREATE TABLE IF NOT EXISTS local_model_settings (
    singleton_id INTEGER PRIMARY KEY CHECK (singleton_id = 1), provider TEXT NOT NULL DEFAULT 'deepseek-official',
    model TEXT NOT NULL DEFAULT 'deepseek-chat', base_url TEXT,
    default_execution_mode TEXT NOT NULL DEFAULT 'deterministic_local', updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS uploaded_files (
    upload_id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, bu_id TEXT NOT NULL, filename TEXT NOT NULL,
    table_name TEXT NOT NULL, kind TEXT NOT NULL, relative_path TEXT NOT NULL,
    access_tier TEXT NOT NULL DEFAULT 'SHARED_CONTRACT', byte_size INTEGER NOT NULL,
    row_count INTEGER NOT NULL DEFAULT 0, column_count INTEGER NOT NULL DEFAULT 0,
    columns_json TEXT NOT NULL DEFAULT '[]', snippet TEXT NOT NULL DEFAULT '', sha256 TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL,
    UNIQUE (workspace_id, table_name), FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_uploaded_files_ws ON uploaded_files (workspace_id, created_at DESC);
CREATE TABLE IF NOT EXISTS db_connections (
    connection_id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, bu_id TEXT NOT NULL, name TEXT NOT NULL,
    adapter_kind TEXT NOT NULL, host TEXT NOT NULL, port INTEGER, database_name TEXT NOT NULL, username TEXT NOT NULL,
    readonly_mode INTEGER NOT NULL DEFAULT 1, status TEXT NOT NULL, status_zh TEXT NOT NULL,
    health_message_zh TEXT NOT NULL, created_at TEXT NOT NULL,
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_db_connections_ws ON db_connections (workspace_id, created_at DESC);
CREATE TABLE IF NOT EXISTS kb_schema_drafts (
    draft_id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL UNIQUE, version INTEGER NOT NULL DEFAULT 1,
    schema_sha256 TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'draft', entity_name_zh TEXT NOT NULL,
    fields_json TEXT NOT NULL, compiled_json_schema_json TEXT NOT NULL, pushed_sha256 TEXT,
    pushed_note TEXT NOT NULL DEFAULT '', pushed_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS kb_confirmations (
    confirmation_id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, draft_id TEXT NOT NULL, actor_bu TEXT NOT NULL,
    actor_mode TEXT NOT NULL DEFAULT 'local-simulated-bu-actor', decision TEXT NOT NULL,
    signed_version INTEGER NOT NULL, signed_schema_sha256 TEXT NOT NULL, note TEXT NOT NULL DEFAULT '',
    receipt_hmac_sha256 TEXT NOT NULL, confirmed_at TEXT NOT NULL,
    UNIQUE (workspace_id, draft_id, actor_bu, signed_version, signed_schema_sha256),
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    FOREIGN KEY (draft_id) REFERENCES kb_schema_drafts(draft_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_kb_confirmations_ws_draft ON kb_confirmations (workspace_id, draft_id, confirmed_at DESC);
CREATE TRIGGER IF NOT EXISTS trg_kb_confirmations_no_update BEFORE UPDATE ON kb_confirmations
BEGIN SELECT RAISE(ABORT, 'kb_confirmations are immutable'); END;
CREATE TRIGGER IF NOT EXISTS trg_kb_confirmations_no_delete BEFORE DELETE ON kb_confirmations
BEGIN SELECT RAISE(ABORT, 'kb_confirmations are immutable'); END;
CREATE TABLE IF NOT EXISTS knowledge_base_entries (
    entry_id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, draft_id TEXT NOT NULL, version TEXT NOT NULL,
    title_zh TEXT NOT NULL, summary_zh TEXT NOT NULL DEFAULT '', source_tables_json TEXT NOT NULL DEFAULT '[]',
    fields_json TEXT NOT NULL DEFAULT '[]', status TEXT NOT NULL DEFAULT 'active', schema_version INTEGER NOT NULL,
    schema_sha256 TEXT NOT NULL, contract_sha256 TEXT, compiled_json_schema_json TEXT NOT NULL,
    fields_count INTEGER NOT NULL, business_confirmers_json TEXT NOT NULL, approved_by TEXT NOT NULL,
    approver_role TEXT NOT NULL, approval_note TEXT NOT NULL DEFAULT '', audit_receipt_id TEXT NOT NULL, merged_at TEXT NOT NULL,
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    FOREIGN KEY (draft_id) REFERENCES kb_schema_drafts(draft_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_kb_entries_ws_merged ON knowledge_base_entries (workspace_id, merged_at DESC);
CREATE TRIGGER IF NOT EXISTS trg_kb_entries_no_delete BEFORE DELETE ON knowledge_base_entries
BEGIN SELECT RAISE(ABORT, 'knowledge_base_entries are immutable'); END;
CREATE TABLE IF NOT EXISTS kb_workspace_canvas (
    workspace_id TEXT PRIMARY KEY, tables_json TEXT NOT NULL DEFAULT '[]',
    updated_source TEXT NOT NULL DEFAULT 'system_seed', updated_at TEXT NOT NULL,
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS kb_assets (
    asset_id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, library_scope TEXT NOT NULL DEFAULT 'shared',
    asset_kind TEXT NOT NULL, lifecycle TEXT NOT NULL DEFAULT 'active_kb', title_zh TEXT NOT NULL,
    summary_zh TEXT NOT NULL DEFAULT '', content_md TEXT NOT NULL DEFAULT '',
    mime_type TEXT NOT NULL DEFAULT 'text/markdown', media_svg TEXT NOT NULL DEFAULT '',
    access_tier TEXT NOT NULL DEFAULT 'SHARED_CONTRACT', owner_bu TEXT NOT NULL DEFAULT 'federation_mediator',
    bound_tables_json TEXT NOT NULL DEFAULT '[]', bound_fields_json TEXT NOT NULL DEFAULT '[]',
    keywords_json TEXT NOT NULL DEFAULT '[]', metadata_json TEXT NOT NULL DEFAULT '{}',
    version TEXT NOT NULL DEFAULT 'v1.0.0', source_ref TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_kb_assets_ws_scope ON kb_assets (workspace_id, library_scope, asset_kind, lifecycle);
CREATE TABLE IF NOT EXISTS org_departments (
    workspace_id TEXT NOT NULL, dept_id TEXT NOT NULL, slug TEXT NOT NULL, name_zh TEXT NOT NULL,
    owner_name TEXT NOT NULL, dsh_bu_scope TEXT NOT NULL, accent_color TEXT NOT NULL DEFAULT '#14B8A6',
    description_zh TEXT NOT NULL DEFAULT '', is_builtin INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL,
    PRIMARY KEY (workspace_id, dept_id), UNIQUE (workspace_id, slug),
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS org_personas (
    workspace_id TEXT NOT NULL, persona_id TEXT NOT NULL, display_name TEXT NOT NULL, title_zh TEXT NOT NULL,
    dept_id TEXT NOT NULL, actor_bu TEXT NOT NULL, actor_role TEXT NOT NULL,
    scope_summary_zh TEXT NOT NULL DEFAULT '', is_default INTEGER NOT NULL DEFAULT 0,
    is_builtin INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL,
    PRIMARY KEY (workspace_id, persona_id),
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    FOREIGN KEY (workspace_id, dept_id) REFERENCES org_departments(workspace_id, dept_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS kb_saved_views (
    workspace_id TEXT NOT NULL, entry_id TEXT NOT NULL, view_id TEXT NOT NULL, name_zh TEXT NOT NULL,
    view_type TEXT NOT NULL, group_by TEXT, filter_tier TEXT, visible_columns_json TEXT NOT NULL DEFAULT '[]',
    is_builtin INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL,
    PRIMARY KEY (workspace_id, entry_id, view_id),
    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_kb_saved_views_ws_entry ON kb_saved_views (workspace_id, entry_id, created_at ASC);
"""

_FTS5_SCHEMA_SQL = """
CREATE VIRTUAL TABLE IF NOT EXISTS kb_assets_fts USING fts5(
    doc_id UNINDEXED, workspace_id UNINDEXED, doc_type UNINDEXED,
    library_scope UNINDEXED, owner_bu UNINDEXED, access_tier UNINDEXED,
    title_tokens, keywords_tokens, body_tokens, tokenize = 'unicode61 remove_diacritics 2'
);
"""

_KB_ENTRIES_TRIGGER_SQL = """
CREATE TRIGGER trg_kb_entries_no_update BEFORE UPDATE ON knowledge_base_entries
WHEN NOT (
    OLD.status = 'active' AND NEW.status IN ('archived', 'superseded')
    AND OLD.entry_id IS NEW.entry_id AND OLD.workspace_id IS NEW.workspace_id
    AND OLD.draft_id IS NEW.draft_id AND OLD.version IS NEW.version
    AND OLD.title_zh IS NEW.title_zh AND OLD.summary_zh IS NEW.summary_zh
    AND OLD.source_tables_json IS NEW.source_tables_json AND OLD.fields_json IS NEW.fields_json
    AND OLD.schema_version IS NEW.schema_version AND OLD.schema_sha256 IS NEW.schema_sha256
    AND OLD.contract_sha256 IS NEW.contract_sha256 AND OLD.compiled_json_schema_json IS NEW.compiled_json_schema_json
    AND OLD.fields_count IS NEW.fields_count AND OLD.business_confirmers_json IS NEW.business_confirmers_json
    AND OLD.approved_by IS NEW.approved_by AND OLD.approver_role IS NEW.approver_role
    AND OLD.approval_note IS NEW.approval_note AND OLD.audit_receipt_id IS NEW.audit_receipt_id
    AND OLD.merged_at IS NEW.merged_at
)
BEGIN SELECT RAISE(ABORT, 'knowledge_base_entries are immutable'); END;
"""


def _cleanup_store_resources(
    hook_cb: Callable[[Path], None],
    writer_holder: list[sqlite3.Connection | None],
    ro_conns: list[sqlite3.Connection],
    ro_duckdb_pool: dict[str, tuple[tuple[int, int, str], duckdb.DuckDBPyConnection]],
    mem_duckdb_holder: list[duckdb.DuckDBPyConnection | None],
) -> None:
    try:
        unregister_pre_compile_hook(hook_cb)
    except Exception:
        pass
    for _, dcon in list(ro_duckdb_pool.values()):
        _safe_close(dcon)
    ro_duckdb_pool.clear()
    if mem_duckdb_holder:
        _safe_close(mem_duckdb_holder[0])
        mem_duckdb_holder[0] = None
    if writer_holder:
        _safe_close(writer_holder[0])
        writer_holder[0] = None
    for scon in list(ro_conns):
        _safe_close(scon)
    ro_conns.clear()


def get_live_store_for_db(db_path: Path) -> GovernanceDb | None:
    resolved = db_path.expanduser().resolve()
    with _LIVE_STORES_LOCK:
        inst = _LIVE_STORES.get(resolved)
        return inst if (inst is not None and not inst._closed) else None


class GovernanceDb:
    """Core SQLite/DuckDB connection manager, migrations, and workspace persistence."""

    def __init__(self, data_dir: Path | str, *, receipt_hmac_key: bytes | None = None, scenario_pack_name: str = "qinglan") -> None:
        self.data_dir = Path(data_dir).expanduser().resolve()
        for sub in ("", "datasets", "analytics", "uploads"):
            (self.data_dir / sub if sub else self.data_dir).mkdir(parents=True, exist_ok=True)
        self.db_path = (self.data_dir / "cantir_v2.db").resolve()
        self.scenario_pack = get_default_scenario_pack() if scenario_pack_name == "qinglan" else load_scenario_pack(scenario_pack_name)
        self._lock, self._tx_depth, self._closed = threading.RLock(), 0, False
        self._receipt_hmac_key = receipt_hmac_key or secrets.token_bytes(32)
        self._writer_holder: list[sqlite3.Connection | None] = [None]
        self._ro_local, self._ro_conns_lock = threading.local(), threading.Lock()
        self._ro_conns: list[sqlite3.Connection] = []
        self._bootstrapped_ws: dict[str, bool] = {}
        self._duckdb_lock = threading.RLock()
        self._ro_duckdb_pool: dict[str, tuple[tuple[int, int, str], duckdb.DuckDBPyConnection]] = {}
        self._mem_duckdb_holder: list[duckdb.DuckDBPyConnection | None] = [None]
        self._silver_preview_count_cache: dict[tuple[str, str, str], int] = {}
        self._silver_view_cache: dict[tuple[str, str, str], list[tuple[Any, ...]]] = {}
        self._init_schema()
        store_ref = weakref.ref(self)
        self._pre_compile_hook_cb = lambda p: (inst := store_ref()) and inst._on_pre_compile_duckdb(p)
        register_pre_compile_hook(self._pre_compile_hook_cb)
        self._finalizer = weakref.finalize(
            self, _cleanup_store_resources, self._pre_compile_hook_cb,
            self._writer_holder, self._ro_conns, self._ro_duckdb_pool, self._mem_duckdb_holder,
        )
        with _LIVE_STORES_LOCK:
            _LIVE_STORES[self.db_path] = self

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.db_path), timeout=10.0, isolation_level=None, check_same_thread=False)
        con.row_factory = sqlite3.Row
        for pragma in ("journal_mode = WAL", "synchronous = NORMAL", "foreign_keys = ON", "busy_timeout = 5000"):
            con.execute(f"PRAGMA {pragma}")
        return con

    def _get_writer_conn(self) -> sqlite3.Connection:
        if self._writer_holder[0] is None:
            self._writer_holder[0] = self._connect()
        return self._writer_holder[0]

    def _ro_connect(self) -> sqlite3.Connection:
        con: sqlite3.Connection | None = getattr(self._ro_local, "con", None)
        if con is not None:
            return con
        con = sqlite3.connect(str(self.db_path), timeout=10.0, isolation_level=None, check_same_thread=False)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA query_only = ON")
        con.execute("PRAGMA busy_timeout = 5000")
        self._ro_local.con = con
        with self._ro_conns_lock:
            self._ro_conns.append(con)
        return con

    @contextmanager
    def _tx(self, *, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        with self._lock:
            con, depth = self._get_writer_conn(), self._tx_depth
            self._tx_depth = depth + 1
            sp = f"sp_{depth}"
            try:
                con.execute(f"SAVEPOINT {sp}" if depth > 0 else ("BEGIN IMMEDIATE" if immediate else "BEGIN"))
                yield con
                con.execute(f"RELEASE SAVEPOINT {sp}" if depth > 0 else "COMMIT")
            except Exception:
                try:
                    con.execute(f"ROLLBACK TO SAVEPOINT {sp}; RELEASE SAVEPOINT {sp}" if depth > 0 else "ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            finally:
                self._tx_depth = depth

    def _init_schema(self) -> None:
        with self._lock:
            con = self._get_writer_conn()
            con.executescript(_SCHEMA_SQL)
            if "revision" not in {str(r["name"]) for r in con.execute("PRAGMA table_info(workspaces)").fetchall()}:
                con.execute("ALTER TABLE workspaces ADD COLUMN revision INTEGER NOT NULL DEFAULT 1")
            kb_cols = {str(r["name"]) for r in con.execute("PRAGMA table_info(knowledge_base_entries)").fetchall()}
            for col, ddl in (("summary_zh", "TEXT NOT NULL DEFAULT ''"), ("source_tables_json", "TEXT NOT NULL DEFAULT '[]'"), ("fields_json", "TEXT NOT NULL DEFAULT '[]'"), ("status", "TEXT NOT NULL DEFAULT 'active'")):
                if col not in kb_cols:
                    con.execute(f"ALTER TABLE knowledge_base_entries ADD COLUMN {col} {ddl}")
            fts_cols = {str(r["name"]) for r in con.execute("PRAGMA table_info(kb_assets_fts)").fetchall()}
            if fts_cols and not {"library_scope", "owner_bu", "access_tier"}.issubset(fts_cols):
                con.execute("DROP TABLE kb_assets_fts")
            con.executescript(_FTS5_SCHEMA_SQL)
            con.execute("DROP TRIGGER IF EXISTS trg_kb_entries_no_update")
            con.execute(_KB_ENTRIES_TRIGGER_SQL)
            con.execute("INSERT OR IGNORE INTO local_model_settings (singleton_id, provider, model, base_url, default_execution_mode, updated_at) VALUES (1, 'deepseek-official', 'deepseek-chat', NULL, 'deterministic_local', ?)", (utc_now_rfc3339(),))
            self._migrate_legacy_grants(con)

    def _migrate_legacy_grants(self, con: sqlite3.Connection) -> None:
        tables = {str(r["name"]) for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        now_dt, now_iso = datetime.now(timezone.utc), utc_now_rfc3339()
        pol_map = self.scenario_pack.canonical_table_policy()
        ins_sql = """
            INSERT OR IGNORE INTO access_grants
                (grant_id, workspace_id, owner_bu, grantee_bu, target_resource, allowed_tier, status,
                 aggregation_only, k_anonymity_min, duration_hours, expires_at, requested_by,
                 approver_bu, approver_role, approver_name, reason, audit_receipt_id, created_at, approved_at, revoked_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 24, ?, ?, ?, 'org_admin', ?, ?, '', ?, ?, ?)
        """
        if "cross_bu_grants" in tables:
            for r in con.execute("SELECT * FROM cross_bu_grants").fetchall():
                exp = str(r["expires_at"])
                st = "REVOKED" if int(r["revoked"]) else ("EXPIRED" if _parse_iso_utc(exp) <= now_dt else "ACTIVE")
                con.execute(ins_sql, (r["grant_id"], r["workspace_id"], r["owner_bu"], r["grantee_bu"], r["target_resource"], r["allowed_tier"], st, int(r["aggregation_only"]), int(r["k_anonymity_min"]), exp, r["grantee_bu"], r["owner_bu"], r["granted_by"], "", r["created_at"], r["created_at"], (now_iso if st == "REVOKED" else None)))
        if "org_access_grants" in tables:
            for r in con.execute("SELECT * FROM org_access_grants").fetchall():
                tn = str(r["target_table"])
                src = con.execute("SELECT bu_id FROM source_tables WHERE workspace_id = ? AND table_name = ?", (r["workspace_id"], tn)).fetchone()
                owner = str(src["bu_id"]) if src else (pol_map[tn][0] if tn in pol_map else "ecom_bu")
                cr = str(r["created_at"])
                exp = (_parse_iso_utc(cr) + timedelta(hours=24)).isoformat().replace("+00:00", "Z")
                st = "REVOKED" if str(r["status"]).lower() == "revoked" else "ACTIVE"
                con.execute(ins_sql, (r["grant_id"], r["workspace_id"], owner, r["grantee_bu"], tn, "ELEVATION_GATED", st, 1, 10, exp, r["grantee_bu"], owner, r["granted_by"], r["reason_zh"] or "", cr, cr, r["revoked_at"]))

    def _bump_workspace_revision_in_tx(self, con: sqlite3.Connection, ws_id: str, now: str | None = None) -> None:
        con.execute("UPDATE workspaces SET revision = COALESCE(revision, 1) + 1, updated_at = ? WHERE workspace_id = ?", (now or utc_now_rfc3339(), ws_id))

    def get_workspace_revision(self, workspace_id: str) -> int:
        ws_id = _validate_id(workspace_id, "workspace_id")
        row = self._ro_connect().execute("SELECT revision FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
        if row is None:
            raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
        return int(row["revision"] or 1)

    def _evict_duckdb_ws_locked(self, ws_id: str) -> None:
        entry = self._ro_duckdb_pool.pop(ws_id, None)
        if entry is not None:
            _safe_close(entry[1])
        for cache in (self._silver_preview_count_cache, self._silver_view_cache):
            for k in [k for k in cache if k[0] == ws_id]:
                cache.pop(k, None)

    def _on_pre_compile_duckdb(self, resolved_db: Path) -> None:
        with self._duckdb_lock:
            for ws_id in [w for w in list(self._ro_duckdb_pool) if self.workspace_analytics_db(w) == resolved_db]:
                self._evict_duckdb_ws_locked(ws_id)

    def invalidate_ro_duckdb_conn(self, workspace_id: str) -> None:
        ws_id = _validate_id(workspace_id, "workspace_id")
        with self._duckdb_lock:
            self._evict_duckdb_ws_locked(ws_id)

    def swap_duckdb_file(self, workspace_id: str, staged_path: Path | str) -> Path:
        ws_id = _validate_id(workspace_id, "workspace_id")
        target, staged = self.workspace_analytics_db(ws_id), Path(staged_path).resolve()
        if target.parent != staged.parent:
            raise StoreValidationError("path_traversal", "Staged DuckDB file must reside in analytics directory.")
        with self._duckdb_lock:
            self._evict_duckdb_ws_locked(ws_id)
            os.replace(staged, target)
            return target

    def _get_memory_duckdb_cursor(self) -> duckdb.DuckDBPyConnection:
        with self._duckdb_lock:
            if self._mem_duckdb_holder[0] is None:
                mcon = duckdb.connect(":memory:")
                mcon.execute(f"SET threads = {min(4, os.cpu_count() or 1)}")
                self._mem_duckdb_holder[0] = mcon
            return self._mem_duckdb_holder[0].cursor()

    def get_analytics_db_path(self, workspace_id: str) -> Path:
        return self.workspace_analytics_db(workspace_id)

    def get_silver_compile_revision(self, workspace_id: str) -> str:
        ws_id = _validate_id(workspace_id, "workspace_id")
        rows = self._ro_connect().execute(
            "SELECT bu_id, silver_compiled, silver_plan_sha256, silver_compiled_at FROM business_units WHERE workspace_id = ? AND bu_id IN ('ecom_bu', 'fin_bu') ORDER BY bu_id ASC",
            (ws_id,),
        ).fetchall()
        return "|".join(f"{r['bu_id']}:{int(bool(r['silver_compiled']))}:{r['silver_plan_sha256'] or ''}:{r['silver_compiled_at'] or ''}" for r in rows) if rows else "uncompiled"

    def get_ro_duckdb_conn(self, workspace_id: str, *, expected_revision: str | None = None) -> duckdb.DuckDBPyConnection:
        ws_id = _validate_id(workspace_id, "workspace_id")
        db_path = self.workspace_analytics_db(ws_id)
        if not db_path.is_file():
            raise StoreConflictError("silver_views_not_compiled", "清洗标准视图尚未编译，请先执行物理清洗。")
        silver_rev = self.get_silver_compile_revision(ws_id)
        if expected_revision is not None and expected_revision != silver_rev:
            raise StoreConflictError("silver_revision_mismatch", f"清洗视图版本不匹配（expected={expected_revision!r}, actual={silver_rev!r}）。")
        with self._duckdb_lock:
            st = db_path.stat()
            fp = (int(st.st_mtime_ns), int(st.st_size), silver_rev)
            cached = self._ro_duckdb_pool.get(ws_id)
            if cached is not None and cached[0] == fp:
                return cached[1].cursor()
            if cached is not None:
                self._evict_duckdb_ws_locked(ws_id)
            base_con = duckdb.connect(str(db_path), read_only=True)
            base_con.execute(f"SET threads = {min(4, os.cpu_count() or 1)}")
            self._ro_duckdb_pool[ws_id] = (fp, base_con)
            return base_con.cursor()

    def close(self) -> None:
        self._closed = True
        with _LIVE_STORES_LOCK:
            if _LIVE_STORES.get(self.db_path) is self:
                _LIVE_STORES.pop(self.db_path, None)
        if getattr(self, "_pre_compile_hook_cb", None) is not None:
            unregister_pre_compile_hook(self._pre_compile_hook_cb)
        with self._duckdb_lock:
            for _, dcon in list(self._ro_duckdb_pool.values()):
                _safe_close(dcon)
            self._ro_duckdb_pool.clear()
            self._silver_preview_count_cache.clear()
            self._silver_view_cache.clear()
            _safe_close(self._mem_duckdb_holder[0])
            self._mem_duckdb_holder[0] = None
        with self._lock:
            _safe_close(self._writer_holder[0])
            self._writer_holder[0] = None
        with self._ro_conns_lock:
            for scon in self._ro_conns:
                _safe_close(scon)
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

    def _bounded_path(self, subdir: str, *parts: str, create: bool = False) -> Path:
        root = (self.data_dir / subdir).resolve()
        target = root.joinpath(*parts).resolve()
        if root != target.parent and root not in target.parents:
            raise StoreValidationError("path_traversal", f"Path escapes {subdir} directory.")
        if create:
            target.mkdir(parents=True, exist_ok=True)
        return target

    def workspace_dataset_dir(self, workspace_id: str) -> Path:
        return self._bounded_path("datasets", _validate_id(workspace_id, "workspace_id"), "finance-ecom-v2")

    def workspace_analytics_db(self, workspace_id: str) -> Path:
        return self._bounded_path("analytics", f"{_validate_id(workspace_id, 'workspace_id')}.duckdb")

    def workspace_uploads_dir(self, workspace_id: str) -> Path:
        return self._bounded_path("uploads", _validate_id(workspace_id, "workspace_id"), create=True)

    def get_model_settings_raw(self) -> dict[str, Any]:
        row = self._ro_connect().execute("SELECT provider, model, base_url, default_execution_mode, updated_at FROM local_model_settings WHERE singleton_id = 1").fetchone()
        return dict(row) if row is not None else {"provider": "deepseek-official", "model": "deepseek-chat", "base_url": None, "default_execution_mode": "deterministic_local"}

    def update_model_settings_raw(
        self, *, provider: ProviderKind | None = None, model: str | None = None, base_url: str | None = None,
        update_base_url: bool = False, default_execution_mode: ExecutionMode | None = None,
    ) -> dict[str, Any]:
        with self._tx(immediate=True) as con:
            cur = con.execute("SELECT provider, model, base_url, default_execution_mode FROM local_model_settings WHERE singleton_id = 1").fetchone()
            c = dict(cur) if cur else {"provider": "deepseek-official", "model": "deepseek-chat", "base_url": None, "default_execution_mode": "deterministic_local"}
            con.execute(
                "UPDATE local_model_settings SET provider = ?, model = ?, base_url = ?, default_execution_mode = ?, updated_at = ? WHERE singleton_id = 1",
                (provider if provider is not None else c["provider"], model if model is not None else c["model"], base_url if update_base_url else c["base_url"], default_execution_mode if default_execution_mode is not None else c["default_execution_mode"], utc_now_rfc3339()),
            )
        return self.get_model_settings_raw()

    def _hydrate_workspace(self, con: sqlite3.Connection, row: sqlite3.Row) -> Workspace:
        bu_rows = con.execute("SELECT bu_id, display_name, display_name_zh, mcp_scope, actor_mode, silver_compiled, silver_plan_id, silver_plan_sha256, silver_compiled_at FROM business_units WHERE workspace_id = ? ORDER BY CASE bu_id WHEN 'fin_bu' THEN 1 WHEN 'ecom_bu' THEN 2 ELSE 3 END", (row["workspace_id"],)).fetchall()
        return Workspace(
            workspace_id=row["workspace_id"], name=row["name"], description=row["description"], enterprise_name=row["enterprise_name"],
            actor_mode=row["actor_mode"], seeded=bool(row["seeded"]), dataset_dir=row["dataset_dir"], manifest_sha256=row["manifest_sha256"],
            total_rows=int(row["total_rows"]), table_count=int(row["table_count"]),
            business_units=[BusinessUnitRecord(bu_id=r["bu_id"], display_name=r["display_name"], display_name_zh=r["display_name_zh"], mcp_scope=r["mcp_scope"], actor_mode=r["actor_mode"], silver_compiled=bool(r["silver_compiled"]), silver_plan_id=r["silver_plan_id"], silver_plan_sha256=r["silver_plan_sha256"], silver_compiled_at=r["silver_compiled_at"]) for r in bu_rows],
            created_at=row["created_at"], updated_at=row["updated_at"],
        )

    def create_workspace(self, *, name: str, description: str = "", enterprise_name: str = "Qinglan Outdoor (青岚轻户外)", workspace_id: str | None = None) -> Workspace:
        ws_id = _validate_id(workspace_id, "workspace_id") if workspace_id else f"ws_{uuid4().hex[:12]}"
        now = utc_now_rfc3339()
        with self._tx(immediate=True) as con:
            con.execute("INSERT INTO workspaces (workspace_id, name, description, enterprise_name, actor_mode, seeded, dataset_dir, manifest_sha256, total_rows, table_count, created_at, updated_at) VALUES (?, ?, ?, ?, 'local-simulated-bu-actor', 0, NULL, NULL, 0, 0, ?, ?)", (ws_id, name.strip(), description.strip(), enterprise_name.strip(), now, now))
            for bu_id, meta in BU_METADATA.items():
                con.execute("INSERT INTO business_units (workspace_id, bu_id, display_name, display_name_zh, mcp_scope, actor_mode) VALUES (?, ?, ?, ?, ?, 'local-simulated-bu-actor')", (ws_id, bu_id, meta["display_name"], meta["display_name_zh"], meta["mcp_scope"]))
            self._bootstrap_workspace_in_tx(con, ws_id, seeded=False)
            row = con.execute("SELECT * FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
            assert row is not None
            ws = self._hydrate_workspace(con, row)
        self._bootstrapped_ws[ws_id] = False
        return ws

    def _bootstrap_workspace_in_tx(self, con: sqlite3.Connection, ws_id: str, *, seeded: bool) -> None: ...

    def _ensure_workspace_bootstrapped(self, ws_id: str, *, seeded: bool) -> None:
        if self._bootstrapped_ws.get(ws_id) == seeded:
            return
        con = self._ro_connect()
        cnt = lambda sql: int(con.execute(sql, (ws_id,)).fetchone()[0])
        asset_cnt = cnt("SELECT COUNT(*) FROM kb_assets WHERE workspace_id = ? AND lifecycle = 'active_kb'")
        active_entry_cnt = cnt("SELECT COUNT(*) FROM knowledge_base_entries WHERE workspace_id = ? AND status = 'active'")
        needs = (
            cnt("SELECT COUNT(*) FROM org_departments WHERE workspace_id = ? AND is_builtin = 1") < len(self.scenario_pack.departments)
            or cnt("SELECT COUNT(*) FROM org_personas WHERE workspace_id = ? AND is_builtin = 1") < len(self.scenario_pack.personas)
            or cnt("SELECT COUNT(*) FROM kb_schema_drafts WHERE workspace_id = ?") == 0
            or asset_cnt < len(self.scenario_pack.baseline_kb_assets)
            or cnt("SELECT COUNT(*) FROM kb_assets_fts WHERE workspace_id = ?") != asset_cnt + active_entry_cnt
            or (seeded and (cnt("SELECT COUNT(*) FROM kb_workspace_canvas WHERE workspace_id = ?") == 0 or cnt("SELECT COUNT(*) FROM knowledge_base_entries WHERE workspace_id = ?") < len(self.scenario_pack.baseline_kb_entries)))
        )
        if needs:
            with self._tx(immediate=True) as wcon:
                self._bootstrap_workspace_in_tx(wcon, ws_id, seeded=seeded)
        self._bootstrapped_ws[ws_id] = seeded

    def list_workspaces(self) -> list[Workspace]:
        con = self._ro_connect()
        return [self._hydrate_workspace(con, r) for r in con.execute("SELECT * FROM workspaces ORDER BY created_at DESC, workspace_id ASC").fetchall()]

    def get_workspace(self, workspace_id: str) -> Workspace:
        ws_id = _validate_id(workspace_id, "workspace_id")
        con = self._ro_connect()
        row = con.execute("SELECT * FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
        if row is None:
            raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
        return self._hydrate_workspace(con, row)

    def append_run_event(
        self, *, workspace_id: str, event_type: str, phase: str, title: str, detail: str,
        mission_id: str | None = None, bu_id: BuId | None = None, execution_mode: ExecutionMode | None = None, payload: dict[str, Any] | None = None,
    ) -> RunEventEnvelope:
        event_id, now, pd = f"evt_{uuid4().hex[:14]}", utc_now_rfc3339(), payload or {}
        with self._tx(immediate=True) as con:
            cur = con.execute("INSERT INTO public_run_events (event_id, workspace_id, mission_id, bu_id, execution_mode, event_type, phase, title, detail, payload_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (event_id, workspace_id, mission_id, bu_id, execution_mode, event_type, phase, title, detail, json.dumps(pd, ensure_ascii=False), now))
            seq = int(cur.lastrowid or 0)
        return RunEventEnvelope(event_id=event_id, seq=seq, workspace_id=workspace_id, mission_id=mission_id, bu_id=bu_id, execution_mode=execution_mode, event_type=event_type, phase=phase, title=title, detail=detail, payload=pd, created_at=now)

    def list_run_events(self, workspace_id: str, *, after_seq: int = 0, limit: int = 200, actor_bu: BuId | None = None, actor_role: str = "bu_analyst") -> list[RunEventEnvelope]:
        ws_id, bounded = _validate_id(workspace_id, "workspace_id"), max(1, min(limit, 1000))
        clauses, params = ["workspace_id = ?", "seq > ?"], [ws_id, after_seq]
        if actor_bu is not None and (actor_role or "").strip().lower() != "super_admin":
            clauses.append("(bu_id IS NULL OR bu_id = 'federation_mediator' OR bu_id = ?)")
            params.append(actor_bu)
        rows = self._ro_connect().execute(f"SELECT * FROM public_run_events WHERE {' AND '.join(clauses)} ORDER BY seq ASC LIMIT ?", [*params, bounded]).fetchall()
        return [RunEventEnvelope(event_id=r["event_id"], seq=int(r["seq"]), workspace_id=r["workspace_id"], mission_id=r["mission_id"], bu_id=r["bu_id"], execution_mode=r["execution_mode"], event_type=r["event_type"], phase=r["phase"], title=r["title"], detail=r["detail"], payload=json.loads(r["payload_json"]), created_at=r["created_at"]) for r in rows]
