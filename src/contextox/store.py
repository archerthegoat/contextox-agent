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
from datetime import datetime, timezone
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
import sqlite3
import threading
from typing import Any, Callable, Iterator
from uuid import uuid4

from contextox.adapters.base import canonical_sha256, utc_now_rfc3339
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
    DeMissionRecord,
    DualBuAdjudicationRecord,
    ExecutionMode,
    MissionStatus,
    OperatingBuId,
    PolicyAuditReceipt,
    PolicyDecision,
    ProviderKind,
    RunEventEnvelope,
    SemanticContractVersion,
    SourceAccessStatus,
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
            con.execute("DELETE FROM source_tables WHERE workspace_id = ?", (ws_id,))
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
                if row is None:
                    return None
                item = dict(row)
                item["pii_columns"] = json.loads(item.pop("pii_columns_json", "[]"))
                item["silver_compiled"] = bool(item.get("silver_compiled", 0))
                return item
            finally:
                con.close()

    def annotate_sources_for_bu(
        self,
        workspace_id: str,
        actor_bu: BuId,
        active_grant_resources: set[str] | None = None,
    ) -> list[DataSourceRecord]:
        raw_sources = self.list_source_tables_raw(workspace_id)
        grants = active_grant_resources or set()
        records: list[DataSourceRecord] = []
        for src in raw_sources:
            owner_bu: OperatingBuId = src["bu_id"]
            tier: AccessTier = src["access_tier"]
            post_tier: AccessTier = src["post_silver_tier"]
            silver_compiled = bool(src["silver_compiled"])
            table_name = str(src["table_name"])

            status: SourceAccessStatus
            reason: str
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
                if table_name in grants:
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
