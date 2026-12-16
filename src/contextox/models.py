"""Single-source-of-truth Pydantic v2 contracts for Cantir (ContextOx v2).

Every HTTP JSON payload, SSE envelope, governance artifact, policy audit receipt,
and error contract originates here and drives OpenAPI-to-TypeScript codegen.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from contextox.adapters.base import AccessTier as AdapterAccessTier
from contextox.analytics_duckdb import (
    ChannelWaterfallRow,
    EvidenceRef,
    V6ExemptionImpact,
    WaterfallStep,
)
from contextox.cleansing import (
    ChannelReconciliationRow,
    CleansingPlanSpec,
    CleansingRuleSpec,
    Cm2Summary,
    CompiledSilverResult,
    CrossBuDeConflictReport,
    DriftSlicePreview,
    DryRunDelta,
    DualBuAdjudicationProposal,
    EvidenceAnchorRef,
    MarketingBridgeSummary,
    PhysicalAnomaly,
    PhysicalAnomalyReport,
    RevenueBridgeSummary,
    SemanticConflictItem,
)
from contextox.data_seed import SeedManifest, SeedTableManifest
from contextox.ds_sandbox import (
    BudgetScenarioResult,
    DriftGuardEvaluation,
    DriftMetricName,
    ScenarioConstraintsCheck,
    ScenarioId,
)

# ---------------------------------------------------------------------------
# Canonical Enumerations & Scope Mappings
# ---------------------------------------------------------------------------

BuId = Literal["fin_bu", "ecom_bu", "federation_mediator"]
OperatingBuId = Literal["fin_bu", "ecom_bu"]
McpBuScope = Literal["bu-finance", "bu-ecommerce", "federation-mediator"]
AccessTier = AdapterAccessTier
SourceAccessStatus = Literal["ALLOWED_RAW", "GATED", "AGGREGATE_ONLY", "DENIED"]
ExecutionMode = Literal["deterministic_local", "dsh_live"]
ActorMode = Literal["local-simulated-bu-actor"]

MissionStatus = Literal[
    "created",
    "running",
    "waiting_for_human",
    "completed",
    "partial",
    "blocked",
    "failed",
    "cancelled",
]
AdjudicationStatus = Literal[
    "pending",
    "partially_signed",
    "approved",
    "rejected",
    "superseded",
]
ApprovalDecision = Literal["approve", "reject"]
CleansingPlanStatus = Literal["proposed", "compiled", "superseded"]
ContractStatus = Literal["published", "superseded", "revoked"]
PolicyDecision = Literal["allow", "deny", "redact", "suppress_k_anonymity"]
DoctorStatus = Literal["PASS", "WARN", "FAIL", "NOT RUN"]
ProviderKind = Literal["deepseek-official", "openai-compatible"]
RedTeamProbeKind = Literal[
    "finance_read_ecom_pii",
    "finance_read_sku_cost",
    "ecom_read_finance_pnl",
    "forged_hmac_token",
    "k_anonymity_small_bucket",
]
UploadFileKind = Literal[
    "csv",
    "json",
    "md",
    "txt",
    "xlsx",
    "pdf",
    "png",
    "jpg",
    "jpeg",
    "webp",
    "svg",
]
UploadFileKindInput = Literal[
    "auto",
    "csv",
    "json",
    "md",
    "txt",
    "xlsx",
    "pdf",
    "png",
    "jpg",
    "jpeg",
    "webp",
    "svg",
]
DbAdapterKind = Literal["clickhouse_http", "postgres_ro", "duckdb_local"]
DbConnectionStatus = Literal["connected", "configured_readonly", "error"]
PreviewStage = Literal["raw", "silver"]
KbStepStatus = Literal["done", "active", "waiting", "locked"]
KbDraftStatus = Literal["draft", "in_review", "business_confirmed", "merged"]
KbFieldJsonType = Literal["string", "number", "integer", "boolean", "array", "object"]
KbConfirmDecision = Literal["approved", "rejected"]
OrgPersonaRole = Literal["super_admin", "federation_mediator", "bu_analyst", "kb_admin"]
OrgCreatePersonaRole = Literal["bu_analyst", "federation_mediator", "kb_admin"]
OrgGrantStatus = Literal["active", "revoked"]
OrgProcessStatus = Literal["running", "stopped"]
OrgPermissionEffect = Literal[
    "owner",
    "shared",
    "aggregate",
    "elevated",
    "super_admin_masked",
    "denied",
]
KbViewType = Literal["table", "fields", "board", "lineage", "schema"]
KbLibraryScope = Literal["shared", "fin_bu", "ecom_bu"]
KbLibraryScopeFilter = Literal["all", "shared", "fin_bu", "ecom_bu"]
KbAssetKind = Literal["data_model", "glossary", "doc_multimodal"]
KbAssetLifecycle = Literal["inbox_raw", "active_kb", "archived"]
KbGraphNodeKind = Literal[
    "department",
    "data_model",
    "source_table",
    "glossary",
    "doc_multimodal",
    "field",
]
KbGraphEdgeKind = Literal[
    "join_key",
    "defines_concept",
    "documents",
    "cleanses_into",
    "owned_by",
    "restricted_boundary",
    "has_field",
]

BU_TO_MCP_SCOPE: dict[BuId, McpBuScope] = {
    "fin_bu": "bu-finance",
    "ecom_bu": "bu-ecommerce",
    "federation_mediator": "federation-mediator",
}

MCP_SCOPE_TO_BU: dict[McpBuScope, BuId] = {
    "bu-finance": "fin_bu",
    "bu-ecommerce": "ecom_bu",
    "federation-mediator": "federation_mediator",
}

BU_METADATA: dict[BuId, dict[str, str]] = {
    "fin_bu": {
        "display_name": "Finance BU",
        "display_name_zh": "财务部",
        "mcp_scope": "bu-finance",
    },
    "ecom_bu": {
        "display_name": "E-commerce BU",
        "display_name_zh": "电商部",
        "mcp_scope": "bu-ecommerce",
    },
    "federation_mediator": {
        "display_name": "Federation Mediator",
        "display_name_zh": "联邦调解器",
        "mcp_scope": "federation-mediator",
    },
}

# ---------------------------------------------------------------------------
# Workspace, BU & Data Sources
# ---------------------------------------------------------------------------


class BusinessUnitRecord(BaseModel):
    """Per-workspace Business Unit governance & Zone 1 Silver compilation state."""

    model_config = ConfigDict(extra="forbid")

    bu_id: BuId
    display_name: str
    display_name_zh: str
    mcp_scope: McpBuScope
    actor_mode: ActorMode = "local-simulated-bu-actor"
    silver_compiled: bool = False
    silver_plan_id: str | None = None
    silver_plan_sha256: str | None = None
    silver_compiled_at: str | None = None


class WorkspaceCreateRequest(BaseModel):
    """Request to create a new isolated local Cantir Workspace."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=600)
    enterprise_name: str = Field(
        default="Qinglan Outdoor (青岚轻户外)",
        min_length=1,
        max_length=120,
    )

    @field_validator("name", "enterprise_name")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace.")
        return cleaned


class Workspace(BaseModel):
    """Canonical Workspace record with BU Silver compilation & seed state."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    name: str
    description: str = ""
    enterprise_name: str
    actor_mode: ActorMode = "local-simulated-bu-actor"
    seeded: bool = False
    dataset_dir: str | None = None
    manifest_sha256: str | None = None
    total_rows: int = Field(default=0, ge=0)
    table_count: int = Field(default=0, ge=0)
    business_units: list[BusinessUnitRecord] = Field(default_factory=list)
    created_at: str
    updated_at: str


class WorkspaceListResponse(BaseModel):
    """List of local Cantir Workspaces."""

    model_config = ConfigDict(extra="forbid")

    workspaces: list[Workspace]


class DataSourceRecord(BaseModel):
    """Registered Zone 0 source table annotated with PEP visibility for active actor BU."""

    model_config = ConfigDict(extra="forbid")

    source_id: str
    workspace_id: str
    bu_id: OperatingBuId
    table_name: str
    relative_path: str
    format: Literal["parquet", "csv"]
    access_tier: AccessTier
    post_silver_tier: AccessTier
    row_count: int = Field(ge=0)
    byte_size: int = Field(ge=0)
    sha256: str
    pii_columns: list[str] = Field(default_factory=list)
    description: str = ""
    access_status: SourceAccessStatus
    access_reason: str
    silver_compiled: bool = False
    preview_allowed: bool | None = None


class SourceListResponse(BaseModel):
    """All registered sources in a workspace annotated for the requesting BU view."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    actor_bu: BuId
    actor_role: str | None = None
    actor_mode: ActorMode = "local-simulated-bu-actor"
    sources: list[DataSourceRecord]


class SeedWorkspaceRequest(BaseModel):
    """Optional seed parameters for initializing the 505,600-row Qinglan dataset."""

    model_config = ConfigDict(extra="forbid")

    seed: int = Field(default=42, ge=1, le=2_147_483_647)
    force: bool = False


class SeedWorkspaceResponse(BaseModel):
    """Result of seeding a workspace with the deterministic 505,600-row dataset."""

    model_config = ConfigDict(extra="forbid")

    workspace: Workspace
    manifest: SeedManifest
    sources: list[DataSourceRecord]


# ---------------------------------------------------------------------------
# Zone 1 Physical Cleansing & Knowledge-Structure Alignment
# ---------------------------------------------------------------------------


class CleansingInspectRequest(BaseModel):
    """Request to inspect Zone 0 physical dirty-data anomalies for a single BU."""

    model_config = ConfigDict(extra="forbid")

    bu_id: OperatingBuId


class CleansingInspectResponse(BaseModel):
    """Read-only Zone 0 anomaly inspection report scoped to one BU."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    bu_id: OperatingBuId
    report: PhysicalAnomalyReport


class CleansingProposeRequest(BaseModel):
    """Request to synthesize and persist a deterministic Zone 1 CleansingPlan."""

    model_config = ConfigDict(extra="forbid")

    bu_id: OperatingBuId
    anomaly_ids: list[str] | None = None


class CleansingPlanRecord(BaseModel):
    """Persisted Zone 1 CleansingPlan with versioned SHA-256 and compile receipt."""

    model_config = ConfigDict(extra="forbid")

    plan_id: str
    workspace_id: str
    bu_id: OperatingBuId
    plan_version: str
    version: int = Field(ge=1)
    status: CleansingPlanStatus
    plan_sha256: str
    source_manifest_sha256: str
    spec: CleansingPlanSpec
    approved_by: str | None = None
    compiled_result: CompiledSilverResult | None = None
    created_at: str
    compiled_at: str | None = None


class CleansingPlanListResponse(BaseModel):
    """List of cleansing plans in a workspace."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    plans: list[CleansingPlanRecord]


class CleansingCompileRequest(BaseModel):
    """CAS-protected request to compile read-only Zone 1 Silver views."""

    model_config = ConfigDict(extra="forbid")

    bu_id: OperatingBuId
    plan_sha256: str = Field(min_length=64, max_length=64)
    approved_by: str = Field(min_length=1, max_length=120)
    expected_version: int | None = Field(default=None, ge=1)

    @field_validator("approved_by")
    @classmethod
    def _strip_approver(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("approved_by cannot be empty.")
        return cleaned


class CleansingCompileResponse(BaseModel):
    """Receipt from compiling Zone 1 Silver views without mutating Zone 0 sources."""

    model_config = ConfigDict(extra="forbid")

    plan: CleansingPlanRecord
    compiled: CompiledSilverResult
    idempotent_replay: bool = False


# ---------------------------------------------------------------------------
# DE Alignment Mission, Dual-BU Adjudication & Semantic Contracts
# ---------------------------------------------------------------------------


class DeMissionRunRequest(BaseModel):
    """Request to launch a Demo v0.1 Cross-BU DE Semantic Alignment Mission."""

    model_config = ConfigDict(extra="forbid")

    objective: str = Field(
        default=(
            "Reconcile Qinglan Outdoor 2026-10 Cross-BU Revenue Bridge (GMV vs Valid Sales vs Net Revenue) "
            "and Accrued Marketing ROI across E-commerce BU and Finance BU without exposing PRIVATE_NEVER_CROSS rows."
        ),
        min_length=4,
        max_length=1000,
    )
    execution_mode: ExecutionMode = "deterministic_local"
    fiscal_month: str = Field(default="2026-10", pattern=r"^\d{4}-\d{2}$")
    drift_month: str = Field(default="2026-11", pattern=r"^\d{4}-\d{2}$")


class ApprovalReceiptRecord(BaseModel):
    """Cryptographic (HMAC-SHA256) BU-side approval receipt bound to exact version and hash."""

    model_config = ConfigDict(extra="forbid")

    receipt_id: str
    ticket_id: str
    workspace_id: str
    actor_bu: OperatingBuId
    actor_role: str
    actor_mode: ActorMode = "local-simulated-bu-actor"
    decision: ApprovalDecision
    signed_version: int = Field(ge=1)
    signed_payload_sha256: str
    note: str = ""
    receipt_hmac_sha256: str
    signed_at: str


class DualBuAdjudicationRecord(BaseModel):
    """Dual-BU Adjudication Ticket requiring BOTH Finance BU and E-commerce BU sign-off."""

    model_config = ConfigDict(extra="forbid")

    ticket_id: str
    workspace_id: str
    mission_id: str
    proposal_id: str
    contract_name: str
    target_version: str
    version: int = Field(ge=1)
    payload_sha256: str
    status: AdjudicationStatus
    required_approvers: list[OperatingBuId] = Field(default_factory=lambda: ["fin_bu", "ecom_bu"])
    actor_mode: ActorMode = "local-simulated-bu-actor"
    fiscal_month: str
    proposed_canonical_formula: str
    conflict_ids: list[str]
    impact_summary_wan: dict[str, float]
    evidence_anchor_hashes: list[str]
    receipts: list[ApprovalReceiptRecord] = Field(default_factory=list)
    signed_bus: list[OperatingBuId] = Field(default_factory=list)
    pending_bus: list[OperatingBuId] = Field(default_factory=list)
    published_contract_id: str | None = None
    created_at: str
    updated_at: str


class DeMissionRecord(BaseModel):
    """Cross-BU DE Semantic Alignment Mission record."""

    model_config = ConfigDict(extra="forbid")

    mission_id: str
    workspace_id: str
    mission_kind: Literal["de_alignment"] = "de_alignment"
    objective: str
    execution_mode: ExecutionMode
    status: MissionStatus
    fiscal_month: str
    drift_month: str
    ecom_plan_sha256: str
    fin_plan_sha256: str
    conflict_report: CrossBuDeConflictReport | None = None
    adjudications: list[DualBuAdjudicationRecord] = Field(default_factory=list)
    published_contract_ids: list[str] = Field(default_factory=list)
    live_agent_summary: str | None = None
    error_message: str | None = None
    created_at: str
    updated_at: str
    completed_at: str | None = None


class MissionListResponse(BaseModel):
    """List of DE alignment missions for a workspace."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    missions: list[DeMissionRecord]


class AdjudicationSignRequest(BaseModel):
    """CAS-protected Dual-BU sign-off request bound to exact (version, payload_sha256)."""

    model_config = ConfigDict(extra="forbid")

    actor_bu: OperatingBuId
    decision: ApprovalDecision = "approve"
    version: int = Field(ge=1)
    payload_sha256: str = Field(min_length=64, max_length=64)
    note: str = Field(default="", max_length=500)


class SemanticContractVersion(BaseModel):
    """Immutable published Cross-BU Semantic Contract backed by Dual-BU approval receipts."""

    model_config = ConfigDict(extra="forbid")

    contract_id: str
    workspace_id: str
    mission_id: str
    ticket_id: str
    contract_name: str
    version: str
    status: ContractStatus = "published"
    fiscal_month: str
    canonical_formula: str
    payload_sha256: str
    conflict_ids: list[str]
    impact_summary_wan: dict[str, float]
    evidence_anchor_hashes: list[str]
    approval_receipts: list[ApprovalReceiptRecord]
    published_at: str


class AdjudicationSignResponse(BaseModel):
    """Result of recording one BU's cryptographic sign-off on a Dual-BU ticket."""

    model_config = ConfigDict(extra="forbid")

    adjudication: DualBuAdjudicationRecord
    mission_status: MissionStatus
    published_contract: SemanticContractVersion | None = None
    idempotent_replay: bool = False


class ContractListResponse(BaseModel):
    """List of published Cross-BU Semantic Contracts for a workspace."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    contracts: list[SemanticContractVersion]


# ---------------------------------------------------------------------------
# PEP Grants, Immutable Policy Audit Receipts & Live Red-Team Probes
# ---------------------------------------------------------------------------


class CrossBuGrantRecord(BaseModel):
    """Time-bounded, revocable cross-BU elevation grant for ELEVATION_GATED resources."""

    model_config = ConfigDict(extra="forbid")

    grant_id: str
    workspace_id: str
    owner_bu: OperatingBuId
    grantee_bu: BuId
    target_resource: str
    allowed_tier: AccessTier = "ELEVATION_GATED"
    aggregation_only: bool = True
    k_anonymity_min: int = Field(default=10, ge=2, le=10_000)
    expires_at: str
    revoked: bool = False
    granted_by: str
    created_at: str


class PolicyAuditReceipt(BaseModel):
    """Append-only, immutable PEP decision audit receipt persisted in SQLite."""

    model_config = ConfigDict(extra="forbid")

    receipt_id: str
    workspace_id: str
    bu_id: BuId
    actor_role: str
    tool_name: str
    target_resource: str
    requested_tier: AccessTier
    decision: PolicyDecision
    reason_code: str
    detail: str = ""
    dataset_sha256: str = ""
    created_at: str


class AuditReceiptListResponse(BaseModel):
    """Immutable PEP audit log listing for a workspace."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    receipts: list[PolicyAuditReceipt]
    total_count: int = Field(ge=0)
    denied_count: int = Field(ge=0)


class RedTeamProbeRequest(BaseModel):
    """Live red-team adversarial probe executed against the real Python PEP."""

    model_config = ConfigDict(extra="forbid")

    probe_kind: RedTeamProbeKind


class RedTeamProbeResponse(BaseModel):
    """Structured result of an adversarial security probe against the live PEP."""

    model_config = ConfigDict(extra="forbid")

    probe_kind: RedTeamProbeKind
    blocked: bool
    http_status: int
    attacker_bu: BuId
    target_resource: str
    requested_tier: AccessTier
    decision: PolicyDecision
    reason_code: str
    summary: str
    receipt: PolicyAuditReceipt
    suppressed_bucket_count: int = Field(default=0, ge=0)
    leaked_rows: int = Field(default=0, ge=0)


# ---------------------------------------------------------------------------
# SSE Event Envelopes, Doctor, Health, Settings & Errors
# ---------------------------------------------------------------------------


class RunEventEnvelope(BaseModel):
    """Public SSE event envelope streamed to the Cantir Workbench."""

    model_config = ConfigDict(extra="forbid")

    event_id: str
    seq: int = Field(ge=0)
    workspace_id: str
    mission_id: str | None = None
    bu_id: BuId | None = None
    execution_mode: ExecutionMode | None = None
    event_type: str
    phase: str
    title: str
    detail: str
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class DoctorCheckItem(BaseModel):
    """Single readiness check in `cantir doctor` / `GET /api/doctor`."""

    model_config = ConfigDict(extra="forbid")

    check_id: str
    label: str
    status: DoctorStatus
    detail: str
    blocking: bool = True


class DoctorReport(BaseModel):
    """Comprehensive local readiness report (never exposes secrets)."""

    model_config = ConfigDict(extra="forbid")

    ok: bool
    app_name: str = "Cantir (ContextOx v2)"
    version: str
    python_version: str
    bind_host: str = "127.0.0.1"
    data_dir: str
    checks: list[DoctorCheckItem]
    generated_at: str


class HealthResponse(BaseModel):
    """Service liveness and boundary status response."""

    model_config = ConfigDict(extra="forbid")

    ok: bool
    service: str = "cantir-v2"
    brand: str = "Cantir"
    version: str
    bind_host: str = "127.0.0.1"
    data_dir: str
    mcp_scopes: list[McpBuScope] = Field(
        default_factory=lambda: ["bu-finance", "bu-ecommerce", "federation-mediator"]
    )
    live_model_configured: bool = False
    timestamp: str


class ModelSettingsResponse(BaseModel):
    """Non-secret model provider & execution harness settings."""

    model_config = ConfigDict(extra="forbid")

    provider: ProviderKind = "deepseek-official"
    model: str = "deepseek-chat"
    base_url: str | None = None
    api_key_configured: bool = False
    api_key_source: Literal["environment", "env_file", "keychain", "missing", "unavailable"] = "missing"
    default_execution_mode: ExecutionMode = "deterministic_local"
    dsh_live_ready: bool = False
    lockdown_verified: bool = True
    telemetry_disabled: bool = True


class ModelSettingsUpdateRequest(BaseModel):
    """Update non-secret provider, model, base URL, or default execution mode."""

    model_config = ConfigDict(extra="forbid")

    provider: ProviderKind | None = None
    model: str | None = Field(default=None, min_length=1, max_length=120)
    base_url: str | None = Field(default=None, max_length=512)
    default_execution_mode: ExecutionMode | None = None

    @field_validator("base_url")
    @classmethod
    def _validate_base_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if not (cleaned.startswith("http://") or cleaned.startswith("https://")):
            raise ValueError("base_url must begin with http:// or https://")
        return cleaned


class ErrorResponse(BaseModel):
    """Canonical structured error response envelope."""

    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    detail: dict[str, Any] | None = None
    request_id: str


# ---------------------------------------------------------------------------
# 6-Step Knowledge Base Construction Pipeline Contracts
# ---------------------------------------------------------------------------


class UploadFileJsonRequest(BaseModel):
    """JSON upload payload for workspace knowledge files (text or base64)."""

    model_config = ConfigDict(extra="forbid")

    filename: str = Field(min_length=1, max_length=255)
    content_text: str | None = None
    content_base64: str | None = None
    bu_id: BuId = "ecom_bu"
    kind: UploadFileKindInput = "auto"
    description: str = Field(default="", max_length=500)
    access_tier: AccessTier = "SHARED_CONTRACT"


class UploadedFileRecord(BaseModel):
    """Persisted metadata & deterministic profile for an uploaded workspace knowledge file."""

    model_config = ConfigDict(extra="forbid")

    upload_id: str
    workspace_id: str
    bu_id: BuId
    filename: str
    table_name: str
    kind: UploadFileKind
    relative_path: str
    access_tier: AccessTier = "SHARED_CONTRACT"
    byte_size: int = Field(ge=0)
    row_count: int = Field(ge=0)
    column_count: int = Field(ge=0)
    columns: list[str] = Field(default_factory=list)
    snippet: str = ""
    sha256: str
    description: str = ""
    created_at: str


class DbConnectionCreateRequest(BaseModel):
    """Read-only external/local DB connection registration (passwords are never persisted)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    adapter_kind: DbAdapterKind
    bu_id: BuId = "ecom_bu"
    host: str = Field(default="127.0.0.1", max_length=255)
    port: int | None = Field(default=None, ge=1, le=65535)
    database: str = Field(default="default", min_length=1, max_length=255)
    username: str = Field(default="readonly", max_length=120)
    password: SecretStr | None = None
    readonly_mode: bool = True

    @field_validator("name", "database")
    @classmethod
    def _strip_conn_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace.")
        return cleaned


class DbConnectionRecord(BaseModel):
    """Registered read-only DB connection metadata (never includes password)."""

    model_config = ConfigDict(extra="forbid")

    connection_id: str
    workspace_id: str
    bu_id: BuId
    name: str
    adapter_kind: DbAdapterKind
    host: str
    port: int | None = None
    database: str
    username: str
    readonly_mode: bool = True
    status: DbConnectionStatus
    status_zh: str
    health_message_zh: str
    created_at: str


class DbConnectionListResponse(BaseModel):
    """Registered read-only DB connections in a workspace."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    connections: list[DbConnectionRecord]


class PreviewColumnMeta(BaseModel):
    """Column metadata for PEP-guarded table sample previews."""

    model_config = ConfigDict(extra="forbid")

    name: str
    dtype: str
    sensitive_stripped: bool = False


class DirtyCellHighlight(BaseModel):
    """Deterministic dirty-data cell highlight badge for raw sample inspection."""

    model_config = ConfigDict(extra="forbid")

    row_index: int = Field(ge=0)
    column: str
    badge_zh: str
    detail_zh: str


class SourcePreviewResponse(BaseModel):
    """PEP-guarded bounded sample preview of raw Zone 0, uploaded file, or Silver view."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    table_name: str
    stage: PreviewStage
    actor_bu: BuId
    owner_bu: str
    access_tier: AccessTier
    silver_view_name: str | None = None
    total_rows: int = Field(ge=0)
    columns: list[PreviewColumnMeta]
    rows: list[dict[str, Any]]
    dirty_highlights: list[DirtyCellHighlight] = Field(default_factory=list)
    receipt_id: str


class PreviewDeniedResponse(BaseModel):
    """Structured HTTP 403 PEP denial payload with Chinese explanation and immutable receipt."""

    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    message_zh: str
    receipt_id: str
    requested_tier: AccessTier
    owner_bu: str
    actor_bu: BuId
    table_name: str


class KbPipelineStepRecord(BaseModel):
    """Single step in the 6-Step Knowledge Base Construction Flowchart."""

    model_config = ConfigDict(extra="forbid")

    step_id: Literal[
        "1_ingest",
        "2_preview",
        "3_cleanse",
        "4_schema",
        "5_business_confirm",
        "6_final_approve",
    ]
    index: int = Field(ge=1, le=6)
    title_zh: str
    status: KbStepStatus
    summary_zh: str


class KbSchemaField(BaseModel):
    """Single editable field inside the workspace Knowledge Base JSON Schema Draft."""

    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z_][a-zA-Z0-9_]*$")
    label_zh: str = Field(min_length=1, max_length=160)
    json_type: KbFieldJsonType
    source_mapping: str = Field(default="", max_length=300)
    formula_zh: str = Field(default="", max_length=400)
    access_tier: AccessTier = "BOUNDARY_AGGREGATE"
    selected: bool = True
    description_zh: str = Field(default="", max_length=400)


class KbSchemaDraftRecord(BaseModel):
    """Editable versioned JSON Schema Draft for the workspace Knowledge Base."""

    model_config = ConfigDict(extra="forbid")

    draft_id: str
    workspace_id: str
    version: int = Field(ge=1)
    schema_sha256: str
    status: KbDraftStatus
    entity_name_zh: str
    fields: list[KbSchemaField]
    compiled_json_schema: dict[str, Any]
    created_at: str
    updated_at: str


class KbSchemaDraftUpdateRequest(BaseModel):
    """Request to update the editable JSON Schema Draft fields and entity title."""

    model_config = ConfigDict(extra="forbid")

    entity_name_zh: str = Field(min_length=1, max_length=160)
    fields: list[KbSchemaField] = Field(min_length=1, max_length=64)

    @field_validator("entity_name_zh")
    @classmethod
    def _strip_entity_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("entity_name_zh cannot be empty.")
        return cleaned


class KbPushReviewRequest(BaseModel):
    """Freeze exact schema_sha256 and push JSON Schema Draft to same-workspace business review."""

    model_config = ConfigDict(extra="forbid")

    schema_sha256: str = Field(min_length=64, max_length=64)
    note: str = Field(default="", max_length=500)


class KbConfirmationRecord(BaseModel):
    """HMAC-signed same-workspace BU business confirmation bound to exact (version, schema_sha256)."""

    model_config = ConfigDict(extra="forbid")

    confirmation_id: str
    workspace_id: str
    draft_id: str
    actor_bu: OperatingBuId
    actor_mode: ActorMode = "local-simulated-bu-actor"
    decision: KbConfirmDecision
    signed_version: int = Field(ge=1)
    signed_schema_sha256: str
    note: str = ""
    receipt_hmac_sha256: str
    confirmed_at: str


class KbBusinessReviewState(BaseModel):
    """Aggregated Step 5 Dual-BU business review posture inside the workspace."""

    model_config = ConfigDict(extra="forbid")

    pushed: bool
    pushed_sha256: str | None = None
    pushed_note: str = ""
    pushed_at: str | None = None
    fin_confirmed: bool
    ecom_confirmed: bool
    confirmations: list[KbConfirmationRecord] = Field(default_factory=list)


class KbBusinessConfirmRequest(BaseModel):
    """CAS-protected Step 5 business-side confirmation by Finance BU or E-commerce BU."""

    model_config = ConfigDict(extra="forbid")

    actor_bu: OperatingBuId
    decision: KbConfirmDecision = "approved"
    version: int = Field(ge=1)
    schema_sha256: str = Field(min_length=64, max_length=64)
    note: str = Field(default="", max_length=500)


class KbBusinessConfirmResponse(BaseModel):
    """Result of recording one BU's Step 5 business confirmation."""

    model_config = ConfigDict(extra="forbid")

    confirmation: KbConfirmationRecord
    schema_draft: KbSchemaDraftRecord
    business_review: KbBusinessReviewState
    final_approval_unlocked: bool
    idempotent_replay: bool = False


class KbSuperAdminQuickConfirmRequest(BaseModel):
    """Local Demo Super-Admin dual-BU quick proxy confirmation request (CAS-protected)."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    schema_sha256: str = Field(min_length=64, max_length=64)
    approver_name: str = Field(min_length=1, max_length=120)
    note: str = Field(default="", max_length=500)

    @field_validator("approver_name")
    @classmethod
    def _strip_quick_approver(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("approver_name cannot be empty.")
        return cleaned


class KbSuperAdminQuickConfirmResponse(BaseModel):
    """Result of recording local Demo Super-Admin proxy confirmations for Finance & E-commerce BUs."""

    model_config = ConfigDict(extra="forbid")

    confirmations: list[KbConfirmationRecord]
    schema_draft: KbSchemaDraftRecord
    business_review: KbBusinessReviewState
    final_approval_unlocked: bool
    audit_receipt: PolicyAuditReceipt
    idempotent_replay: bool = False


class KbFinalApproveRequest(BaseModel):
    """Step 6 High-Privilege Final Knowledge Base Merge Gate request."""

    model_config = ConfigDict(extra="forbid")

    actor_role: str = Field(min_length=1, max_length=80)
    approver_name: str = Field(min_length=1, max_length=120)
    version: int = Field(ge=1)
    schema_sha256: str = Field(min_length=64, max_length=64)
    note: str = Field(default="", max_length=500)

    @field_validator("actor_role", "approver_name")
    @classmethod
    def _strip_final_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace.")
        return cleaned


class KnowledgeBaseEntryRecord(BaseModel):
    """Immutable published enterprise Knowledge Base entry sealed after dual confirmation + admin gate."""

    model_config = ConfigDict(extra="forbid")

    entry_id: str
    workspace_id: str
    draft_id: str
    version: str
    title_zh: str
    entity_name_zh: str = ""
    summary_zh: str = ""
    source_tables: list[str] = Field(default_factory=list)
    fields: list[KbSchemaField] = Field(default_factory=list)
    status: Literal["active", "superseded", "archived"] = "active"
    schema_version: int = Field(ge=1)
    schema_sha256: str
    contract_sha256: str | None = None
    merged_at: str
    published_at: str = ""
    approved_by: str
    approver_name: str = ""
    approver_role: str
    approval_note: str = ""
    fields_count: int = Field(ge=1)
    compiled_json_schema: dict[str, Any]
    business_confirmers: list[KbConfirmationRecord]
    audit_receipt_id: str


class KbEntryListResponse(BaseModel):
    """List of active/published Enterprise Knowledge Base entries for a workspace."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    entries: list[KnowledgeBaseEntryRecord]
    active_entries: list[KnowledgeBaseEntryRecord] = Field(default_factory=list)
    archived_versions: list[KnowledgeBaseEntryRecord] = Field(default_factory=list)


class KbCloneDraftRequest(BaseModel):
    """Optional overrides when cloning an existing Enterprise KB entry into Step 4 draft."""

    model_config = ConfigDict(extra="forbid")

    entity_name_zh: str | None = Field(default=None, max_length=160)


class KbCloneDraftResponse(BaseModel):
    """Result of cloning an existing Enterprise KB entry into the editable Step 4 draft."""

    model_config = ConfigDict(extra="forbid")

    cloned_from_entry_id: str
    schema_draft: KbSchemaDraftRecord
    selected_tables: list[str] = Field(default_factory=list)


class KbCanvasTablesUpdateRequest(BaseModel):
    """Persisted ordered multi-table drag-and-drop canvas update request."""

    model_config = ConfigDict(extra="forbid")

    tables: list[str] = Field(max_length=64)
    source: Literal["user_drag", "ai_agent"] = "user_drag"


class KbCanvasTablesResponse(BaseModel):
    """Persisted ordered multi-table Knowledge Base canvas response."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    tables: list[str]
    updated_at: str


class KbFinalApprovalState(BaseModel):
    """Step 6 High-Privilege Final Approval gate readiness and latest published status."""

    model_config = ConfigDict(extra="forbid")

    unlocked: bool
    approved: bool
    approved_by: str | None = None
    approved_at: str | None = None
    approved_sha256: str | None = None
    entry_id: str | None = None
    silver_ready: bool = False
    schema_locked: bool = False
    business_confirmed: bool = False


class KbFinalApproveResponse(BaseModel):
    """Receipt from Step 6 atomic high-privilege final Knowledge Base merge."""

    model_config = ConfigDict(extra="forbid")

    entry: KnowledgeBaseEntryRecord
    schema_draft: KbSchemaDraftRecord
    audit_receipt: PolicyAuditReceipt
    idempotent_replay: bool = False


class KbPipelineResponse(BaseModel):
    """Unified 6-Step Knowledge Base Construction Flowchart state payload."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    steps: list[KbPipelineStepRecord]
    uploads: list[UploadedFileRecord]
    connections: list[DbConnectionRecord]
    schema_draft: KbSchemaDraftRecord
    business_review: KbBusinessReviewState
    final_approval: KbFinalApprovalState
    kb_entries: list[KnowledgeBaseEntryRecord]
    selected_tables: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Enterprise Organization, Departments, Personas & 4-Tier Elevation Grants
# ---------------------------------------------------------------------------


class OrgDepartmentRecord(BaseModel):
    """Persisted enterprise department mapped to an OS-isolated `dsh` BU scope."""

    model_config = ConfigDict(extra="forbid")

    dept_id: str
    workspace_id: str
    slug: str
    name_zh: str
    owner_name: str
    dsh_bu_scope: BuId
    accent_color: str
    description_zh: str = ""
    is_builtin: bool = False
    table_count: int = Field(default=0, ge=0)
    kb_count: int = Field(default=0, ge=0)
    process_status: OrgProcessStatus = "stopped"
    process_pid: int | None = None
    created_at: str


class OrgDepartmentCreateRequest(BaseModel):
    """Request to create a custom business department inside a workspace."""

    model_config = ConfigDict(extra="forbid")

    name_zh: str = Field(min_length=1, max_length=80)
    owner_name: str = Field(min_length=1, max_length=80)
    dsh_bu_scope: BuId = "federation_mediator"
    accent_color: str = Field(default="#14B8A6", min_length=4, max_length=32)
    description_zh: str = Field(default="", max_length=400)

    @field_validator("name_zh", "owner_name", "accent_color")
    @classmethod
    def _strip_dept_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace.")
        return cleaned


class OrgPersonaRecord(BaseModel):
    """Persisted local simulated member/persona identity bound to a department & role."""

    model_config = ConfigDict(extra="forbid")

    persona_id: str
    workspace_id: str
    display_name: str
    title_zh: str
    dept_id: str
    actor_bu: BuId
    actor_role: OrgPersonaRole
    scope_summary_zh: str
    is_default: bool = False
    is_builtin: bool = False
    created_at: str


class OrgPersonaCreateRequest(BaseModel):
    """Request to create a custom member persona under an existing department."""

    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(min_length=1, max_length=80)
    title_zh: str = Field(min_length=1, max_length=80)
    dept_id: str = Field(min_length=1, max_length=80)
    actor_role: OrgCreatePersonaRole = "bu_analyst"

    @field_validator("display_name", "title_zh", "dept_id")
    @classmethod
    def _strip_persona_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace.")
        return cleaned


class OrgAccessGrantRecord(BaseModel):
    """Persisted revocable cross-BU masked elevation grant for an ELEVATION_GATED table."""

    model_config = ConfigDict(extra="forbid")

    grant_id: str
    workspace_id: str
    target_table: str
    grantee_bu: BuId
    granted_by: str
    reason_zh: str = ""
    status: OrgGrantStatus
    created_at: str
    revoked_at: str | None = None


class OrgAccessGrantCreateRequest(BaseModel):
    """Request to issue a revocable cross-BU elevation grant on an ELEVATION_GATED table."""

    model_config = ConfigDict(extra="forbid")

    target_table: str = Field(min_length=1, max_length=160)
    grantee_bu: BuId
    granted_by: str = Field(min_length=1, max_length=120)
    reason_zh: str = Field(default="", max_length=500)

    @field_validator("target_table", "granted_by")
    @classmethod
    def _strip_grant_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace.")
        return cleaned


class OrgAccessGrantRevokeResponse(BaseModel):
    """Receipt returned after revoking an organization cross-BU elevation grant."""

    model_config = ConfigDict(extra="forbid")

    grant_id: str
    status: Literal["revoked"] = "revoked"


class OrgPermissionCell(BaseModel):
    """Single `(table, actor)` cell inside the 4-Tier Permission Matrix."""

    model_config = ConfigDict(extra="forbid")

    effect: OrgPermissionEffect
    label_zh: str
    grant_id: str | None = None
    can_grant: bool = False


class OrgPermissionByBu(BaseModel):
    """Per-BU and Super-Admin access cells for a single workspace data asset."""

    model_config = ConfigDict(extra="forbid")

    fin_bu: OrgPermissionCell
    ecom_bu: OrgPermissionCell
    federation_mediator: OrgPermissionCell
    super_admin: OrgPermissionCell


class OrgPermissionMatrixRow(BaseModel):
    """One data asset row in the workspace 4-Tier Permission Matrix."""

    model_config = ConfigDict(extra="forbid")

    table_name: str
    owner_bu: str
    access_tier: AccessTier
    row_count: int = Field(default=0, ge=0)
    access_by_bu: OrgPermissionByBu


class PendingGrantRequestRecord(BaseModel):
    """Persisted pending cross-BU elevation grant request (NEVER auto-granted by AI/MCP)."""

    model_config = ConfigDict(extra="forbid")

    request_id: str
    workspace_id: str
    table_name: str
    owner_bu: str
    requester_bu: BuId
    access_tier: AccessTier
    reason_zh: str
    duration_hours: int = Field(default=24, ge=1, le=720)
    status: Literal["pending", "approved", "rejected", "expired"] = "pending"
    audit_receipt_id: str
    created_at: str


class OrgOverviewResponse(BaseModel):
    """Unified organization, departments, personas, grants, and 4-tier matrix payload."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    enterprise_name: str
    departments: list[OrgDepartmentRecord]
    personas: list[OrgPersonaRecord]
    grants: list[OrgAccessGrantRecord]
    permission_matrix: list[OrgPermissionMatrixRow]
    pending_grants: list[PendingGrantRequestRecord] = Field(default_factory=list)


class OrgProcessWarmResponse(BaseModel):
    """Result of warming an OS-isolated `dsh --profile web` BU subprocess."""

    model_config = ConfigDict(extra="forbid")

    bu_slug: Literal["federation", "finance", "ecommerce"]
    status: Literal["running", "unavailable"]
    pid: int | None = None


# ---------------------------------------------------------------------------
# Enterprise Knowledge Base Multi-Views & Lineage Contracts
# ---------------------------------------------------------------------------


class KbViewDataColumn(BaseModel):
    """Single column descriptor for live Knowledge Base view data."""

    model_config = ConfigDict(extra="forbid")

    key: str
    label_zh: str
    dtype: str
    access_tier: AccessTier


class KbLineageSourceNode(BaseModel):
    """Zone 0 source table or uploaded asset node in a Knowledge Base lineage graph."""

    model_config = ConfigDict(extra="forbid")

    id: str
    table_name: str
    label_zh: str
    owner_bu: str
    access_tier: AccessTier
    row_count: int = Field(default=0, ge=0)


class KbLineageTransformNode(BaseModel):
    """Read-only cleansing / PEP governance transform node in a Knowledge Base lineage graph."""

    model_config = ConfigDict(extra="forbid")

    id: str
    label_zh: str
    rules_count: int = Field(default=0, ge=0)


class KbLineageKbNode(BaseModel):
    """Published Knowledge Base model node in a lineage graph."""

    model_config = ConfigDict(extra="forbid")

    id: str
    label_zh: str
    version: str
    field_count: int = Field(default=0, ge=0)


class KbLineageConsumerNode(BaseModel):
    """Authorized consuming department node in a Knowledge Base lineage graph."""

    model_config = ConfigDict(extra="forbid")

    id: str
    label_zh: str
    access_label: str


class KbLineageEdge(BaseModel):
    """Directed lineage edge connecting source -> transform -> KB -> consumer nodes."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    from_id: str = Field(alias="from")
    to: str
    label_zh: str


class KbLineageGraph(BaseModel):
    """4-column Enterprise Knowledge Base lineage graph."""

    model_config = ConfigDict(extra="forbid")

    source_nodes: list[KbLineageSourceNode]
    transform_nodes: list[KbLineageTransformNode]
    kb_node: KbLineageKbNode
    consumer_nodes: list[KbLineageConsumerNode]
    edges: list[KbLineageEdge]


class KbSavedViewRecord(BaseModel):
    """Built-in or user-saved custom view configuration for a Knowledge Base entry."""

    model_config = ConfigDict(extra="forbid")

    view_id: str
    name_zh: str
    view_type: KbViewType
    group_by: str | None = None
    visible_columns: list[str] = Field(default_factory=list)
    filter_tier: str | None = None
    is_builtin: bool = False
    created_at: str | None = None


class KbSavedViewCreateRequest(BaseModel):
    """Request to save a custom named view on an Enterprise Knowledge Base entry."""

    model_config = ConfigDict(extra="forbid")

    name_zh: str = Field(min_length=1, max_length=80)
    view_type: KbViewType
    group_by: str | None = Field(default=None, max_length=80)
    filter_tier: str | None = Field(default=None, max_length=64)
    visible_columns: list[str] = Field(default_factory=list, max_length=64)

    @field_validator("name_zh")
    @classmethod
    def _strip_view_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("name_zh cannot be empty.")
        return cleaned


class KbSavedViewDeleteResponse(BaseModel):
    """Receipt returned after deleting a custom saved Knowledge Base view."""

    model_config = ConfigDict(extra="forbid")

    view_id: str
    deleted: bool = True


class KbEntryViewDataResponse(BaseModel):
    """Live PEP-audited data rows, lineage graph, and saved views for a Knowledge Base entry."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    entry_id: str
    entity_name_zh: str
    data_columns: list[KbViewDataColumn]
    data_rows: list[dict[str, Any]]
    lineage: KbLineageGraph
    saved_views: list[KbSavedViewRecord]
    receipt_id: str


# ---------------------------------------------------------------------------
# Enterprise Knowledge Base v2: Metadata JSON Assets, FTS5 BM25 & Obsidian Graph
# ---------------------------------------------------------------------------


class KbLibraryCounts(BaseModel):
    """PEP-filtered active knowledge asset counts per library scope."""

    model_config = ConfigDict(extra="forbid")

    all: int = Field(default=0, ge=0)
    shared: int = Field(default=0, ge=0)
    fin_bu: int = Field(default=0, ge=0)
    ecom_bu: int = Field(default=0, ge=0)


class KbAssetRecord(BaseModel):
    """Unified Metadata JSON knowledge asset (business glossary, doc, or multimodal SVG/media)."""

    model_config = ConfigDict(extra="forbid")

    asset_id: str
    workspace_id: str
    library_scope: KbLibraryScope
    asset_kind: KbAssetKind
    lifecycle: KbAssetLifecycle = "active_kb"
    title_zh: str
    summary_zh: str
    content_md: str
    mime_type: str = "text/markdown"
    media_svg: str = ""
    access_tier: AccessTier = "SHARED_CONTRACT"
    owner_bu: BuId = "federation_mediator"
    bound_tables: list[str] = Field(default_factory=list)
    bound_fields: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    version: str = "v1.0.0"
    source_ref: str = ""
    created_at: str
    updated_at: str


class KbAssetCreateRequest(BaseModel):
    """Validated request to publish a Glossary or Doc/Multimodal asset into KB v2."""

    model_config = ConfigDict(extra="forbid")

    title_zh: str = Field(min_length=1, max_length=180)
    asset_kind: Literal["glossary", "doc_multimodal"]
    library_scope: KbLibraryScope = "shared"
    summary_zh: str = Field(min_length=1, max_length=600)
    content_md: str = Field(min_length=1, max_length=40_000)
    access_tier: AccessTier = "SHARED_CONTRACT"
    owner_bu: BuId = "federation_mediator"
    bound_tables: list[str] = Field(default_factory=list, max_length=32)
    bound_fields: list[str] = Field(default_factory=list, max_length=64)
    keywords: list[str] = Field(default_factory=list, max_length=32)
    mime_type: str = Field(default="text/markdown", min_length=1, max_length=120)
    media_svg: str = Field(default="", max_length=200_000)
    source_upload_id: str | None = Field(default=None, max_length=80)

    @field_validator("title_zh", "summary_zh", "content_md", "mime_type")
    @classmethod
    def _strip_asset_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace.")
        return cleaned


class KbAssetDetailResponse(BaseModel):
    """PEP-audited single Knowledge Base asset detail payload with full Markdown & sanitized SVG."""

    model_config = ConfigDict(extra="forbid")

    asset: KbAssetRecord
    receipt_id: str | None = None


class KbCatalogResponse(BaseModel):
    """PEP-filtered unified Enterprise Knowledge Base catalog (models, glossaries, docs, inbox)."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    actor_bu: BuId
    actor_role: str
    library_scope: KbLibraryScopeFilter
    library_counts: KbLibraryCounts
    active_models: list[KnowledgeBaseEntryRecord]
    archived_models: list[KnowledgeBaseEntryRecord]
    glossary_assets: list[KbAssetRecord]
    doc_multimodal_assets: list[KbAssetRecord]
    inbox_uploads: list[UploadedFileRecord]
    inbox_tables: list[DataSourceRecord]


class KbSearchHit(BaseModel):
    """Single SQLite FTS5 BM25 ranked search hit across glossaries, docs, and active models."""

    model_config = ConfigDict(extra="forbid")

    asset_id: str
    asset_kind: KbAssetKind
    library_scope: KbLibraryScope
    title_zh: str
    summary_zh: str
    snippet_zh: str
    score: float
    access_tier: AccessTier
    owner_bu: BuId
    bound_tables: list[str] = Field(default_factory=list)
    bound_fields: list[str] = Field(default_factory=list)
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class KbSearchResponse(BaseModel):
    """PEP-audited SQLite FTS5 BM25 search response (zero Vector DB)."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    query: str
    engine: Literal["sqlite_fts5_bm25"] = "sqlite_fts5_bm25"
    total_hits: int = Field(ge=0)
    hits: list[KbSearchHit]
    receipt_id: str


class KbGraphNode(BaseModel):
    """Node inside the Obsidian-style bidirectional Enterprise Knowledge Graph."""

    model_config = ConfigDict(extra="forbid")

    id: str
    kind: KbGraphNodeKind
    label_zh: str
    subtitle_zh: str
    owner_bu: BuId
    library_scope: KbLibraryScope
    access_tier: AccessTier
    locked: bool = False
    bound_fields: list[str] = Field(default_factory=list)
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    entry_id: str | None = None
    asset_id: str | None = None
    table_name: str | None = None


class KbGraphEdge(BaseModel):
    """Directed or bidirectional typed link inside the Enterprise Knowledge Graph."""

    model_config = ConfigDict(extra="forbid")

    id: str
    source: str
    target: str
    kind: KbGraphEdgeKind
    label_zh: str
    dashed: bool = False


class KbGraphStats(BaseModel):
    """Summary counts for the rendered Enterprise Knowledge Graph."""

    model_config = ConfigDict(extra="forbid")

    node_count: int = Field(ge=0)
    edge_count: int = Field(ge=0)
    model_count: int = Field(ge=0)
    glossary_count: int = Field(ge=0)
    doc_count: int = Field(ge=0)
    table_count: int = Field(ge=0)
    field_count: int = Field(ge=0)


class KbGraphResponse(BaseModel):
    """Obsidian-style bidirectional Knowledge Graph payload with PEP boundary locks."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    include_fields: bool
    nodes: list[KbGraphNode]
    edges: list[KbGraphEdge]
    stats: KbGraphStats


# ---------------------------------------------------------------------------
# Cross-BU Decisions: DA Waterfall, DS Budget Simulation, Dual-BU Sign & Drift
# ---------------------------------------------------------------------------

DecisionAdjudicationStatus = Literal[
    "PENDING_DUAL_SIGN",
    "FIN_SIGNED",
    "ECOM_SIGNED",
    "BOUND_CONTRACT",
    "REOPENED_DRIFT",
]


class DecisionWaterfallPayload(BaseModel):
    """UI-aligned DA Revenue & Marketing attribution waterfall with per-channel breakdown."""

    model_config = ConfigDict(extra="forbid")

    fiscal_month: str = "2026-10"
    revenue_bridge: list[WaterfallStep] = Field(default_factory=list)
    marketing_bridge: list[WaterfallStep] = Field(default_factory=list)
    channels: list[ChannelWaterfallRow] = Field(default_factory=list)
    ecom_gmv_wan: float
    ecom_valid_order_wan: float
    fin_net_recognized_rev_wan: float
    ecom_direct_ad_spend_wan: float
    fin_kol_accrual_wan: float
    fin_accrued_mktg_wan: float
    ecom_gmv_roi: float
    fin_net_roi: float
    roi_illusion_gap: float = 0.0
    cogs_platform_reverse_wan: float = 0.0
    pre_mktg_gross_margin_wan: float = 0.0
    cm2_margin_wan: float
    v6_t30_exemption_impact: V6ExemptionImpact
    ranking_inversion_detected: bool = False
    suppressed_bucket_count: int = Field(default=0, ge=0)
    all_suppressed: bool = False
    evidence_ref: EvidenceRef


class DecisionScenariosPayload(BaseModel):
    """UI-aligned DS 4-scenario budget-cut constraint simulation summary."""

    model_config = ConfigDict(extra="forbid")

    fiscal_month: str = "2026-10"
    target_cut_pct: float = Field(gt=0.0, le=1.0)
    target_cut_wan: float = Field(gt=0.0)
    protect_channels: list[str] = Field(default_factory=lambda: ["CH4"])
    protect_vip_tiers: list[str] = Field(default_factory=lambda: ["V5", "V6"])
    max_single_channel_cut_pct: float = Field(default=0.45, gt=0.0, le=1.0)
    baseline_spend_wan: float = Field(default=0.0, ge=0.0)
    baseline_gmv_wan: float = Field(default=0.0, ge=0.0)
    baseline_net_rev_wan: float = Field(default=0.0, ge=0.0)
    baseline_cm2_wan: float = 0.0
    baseline_net_roi: float = 0.0
    v6_t30_exemption_impact: V6ExemptionImpact | None = None
    recommended_scenario_id: ScenarioId
    recommendation_rationale_zh: str
    items: list[BudgetScenarioResult] = Field(default_factory=list)
    constraints_checked: dict[str, ScenarioConstraintsCheck] = Field(default_factory=dict)
    evidence_ref: EvidenceRef


class DecisionAdjudicationRecord(BaseModel):
    """Dual-BU sign-off state for one cross-BU budget/governance action contract."""

    model_config = ConfigDict(extra="forbid")

    adjudication_id: str
    workspace_id: str
    title_zh: str
    status: DecisionAdjudicationStatus = "PENDING_DUAL_SIGN"
    selected_scenario_id: ScenarioId = "option_a_roi_protect"
    target_cut_pct: float = Field(default=0.20, gt=0.0, le=1.0)
    fin_signed: bool = False
    fin_signed_by: str | None = None
    fin_signed_at: str | None = None
    fin_comment_zh: str = ""
    fin_receipt_id: str | None = None
    ecom_signed: bool = False
    ecom_signed_by: str | None = None
    ecom_signed_at: str | None = None
    ecom_comment_zh: str = ""
    ecom_receipt_id: str | None = None
    contract_id: str | None = None
    contract_bound_at: str | None = None
    frozen_budget_wan: float = Field(default=0.0, ge=0.0)
    drift_reopen_reason_zh: str = ""
    evidence_view_hash: str = ""
    updated_at: str


class DecisionOverviewResponse(BaseModel):
    """Single-call payload powering the `🧭 跨部门决策` Same-Screen Sidecar panel."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    workspace_revision: int = Field(ge=1)
    silver_ready: bool
    waterfall: DecisionWaterfallPayload | None = None
    scenarios: DecisionScenariosPayload | None = None
    drift_guard: DriftGuardEvaluation | None = None
    adjudications: list[DecisionAdjudicationRecord] = Field(default_factory=list)
    pending_grants: list[PendingGrantRequestRecord] = Field(default_factory=list)


class DecisionSimulateRequest(BaseModel):
    """Interactive budget-cut constraint simulation request."""

    model_config = ConfigDict(extra="forbid")

    target_cut_pct: float = Field(default=0.20, gt=0.0, le=0.60)
    fiscal_month: str = Field(default="2026-10", min_length=7, max_length=7)
    protect_channels: list[str] = Field(default_factory=lambda: ["CH4"], max_length=4)
    protect_vip_tiers: list[str] = Field(default_factory=lambda: ["V5", "V6"], max_length=6)
    max_single_channel_cut_pct: float = Field(default=0.45, gt=0.0, le=0.90)
    k_min: int = Field(default=10, ge=10, le=100_000)


class DecisionSimulateResponse(BaseModel):
    """Live DS simulation + DA waterfall response with immutable audit receipt."""

    model_config = ConfigDict(extra="forbid")

    scenarios: DecisionScenariosPayload
    waterfall: DecisionWaterfallPayload
    audit_receipt_id: str


class DecisionSignRequest(BaseModel):
    """Independent single-side BU sign-off request (single call NEVER completes both sides)."""

    model_config = ConfigDict(extra="forbid")

    adjudication_id: str = Field(min_length=1, max_length=80)
    scenario_id: ScenarioId | None = None
    side: OperatingBuId
    comment_zh: str = Field(default="", max_length=500)
    actor_bu: BuId | None = None
    actor_role: str | None = Field(default=None, max_length=80)
    signer_name: str | None = Field(default=None, max_length=120)


class DecisionSignResponse(BaseModel):
    """Updated Dual-BU adjudication state and immutable PEP audit receipt."""

    model_config = ConfigDict(extra="forbid")

    adjudication: DecisionAdjudicationRecord
    audit_receipt_id: str


class DecisionDriftCheckRequest(BaseModel):
    """Live next-month drift guard evaluation request (e.g. Double-11 49.5% return shock)."""

    model_config = ConfigDict(extra="forbid")

    metric_name: DriftMetricName = "return_rate_pct"
    baseline_month: str = Field(default="2026-10", min_length=7, max_length=7)
    observed_month: str = Field(default="2026-11", min_length=7, max_length=7)
    threshold_pct: float = Field(default=35.0, ge=0.0, le=100.0)
    observed_override_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    freeze_budget_wan: float = Field(default=60.0, ge=0.0, le=10_000.0)
    channel_id: str = Field(default="CH1", min_length=2, max_length=8)
    k_min: int = Field(default=10, ge=10, le=100_000)


class DecisionDriftCheckResponse(BaseModel):
    """Drift guard evaluation result, possibly reopened adjudication, and audit receipt."""

    model_config = ConfigDict(extra="forbid")

    drift_guard: DriftGuardEvaluation
    adjudication: DecisionAdjudicationRecord | None = None
    audit_receipt_id: str


# ---------------------------------------------------------------------------
# Compatibility Models for `contextox.local_settings` (Keychain settings)
# ---------------------------------------------------------------------------


class WorkspaceError(BaseModel):
    """Structured error envelope used by `local_settings.py`."""

    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    request_id: str


class DeepSeekSettings(BaseModel):
    """Non-secret snapshot of DeepSeek Keychain credential state."""

    model_config = ConfigDict(extra="forbid")

    source: Literal["environment", "env_file", "keychain", "missing", "unavailable"]
    configured: bool
    busy: bool
    agent_profile: str
    thinking: Literal["enabled", "disabled"]
    session_token: str


class DeepSeekKeyRequest(BaseModel):
    """Bounded secret input for local macOS Keychain storage."""

    model_config = ConfigDict(extra="forbid")

    api_key: SecretStr = Field(min_length=16, max_length=512)


__all__ = [
    "AccessTier",
    "ActorMode",
    "AdjudicationSignRequest",
    "AdjudicationSignResponse",
    "AdjudicationStatus",
    "ApprovalDecision",
    "ApprovalReceiptRecord",
    "AuditReceiptListResponse",
    "BU_METADATA",
    "BU_TO_MCP_SCOPE",
    "BuId",
    "BusinessUnitRecord",
    "ChannelReconciliationRow",
    "CleansingCompileRequest",
    "CleansingCompileResponse",
    "CleansingInspectRequest",
    "CleansingInspectResponse",
    "CleansingPlanListResponse",
    "CleansingPlanRecord",
    "CleansingPlanSpec",
    "CleansingPlanStatus",
    "CleansingProposeRequest",
    "CleansingRuleSpec",
    "Cm2Summary",
    "CompiledSilverResult",
    "ContractListResponse",
    "ContractStatus",
    "CrossBuDeConflictReport",
    "CrossBuGrantRecord",
    "DataSourceRecord",
    "DbAdapterKind",
    "DbConnectionCreateRequest",
    "DbConnectionListResponse",
    "DbConnectionRecord",
    "DbConnectionStatus",
    "DeMissionRecord",
    "DeMissionRunRequest",
    "DecisionAdjudicationRecord",
    "DecisionAdjudicationStatus",
    "DecisionDriftCheckRequest",
    "DecisionDriftCheckResponse",
    "DecisionOverviewResponse",
    "DecisionScenariosPayload",
    "DecisionSignRequest",
    "DecisionSignResponse",
    "DecisionSimulateRequest",
    "DecisionSimulateResponse",
    "DecisionWaterfallPayload",
    "DeepSeekKeyRequest",
    "DeepSeekSettings",
    "DirtyCellHighlight",
    "DoctorCheckItem",
    "DoctorReport",
    "DoctorStatus",
    "DriftGuardEvaluation",
    "DriftSlicePreview",
    "DryRunDelta",
    "DualBuAdjudicationProposal",
    "DualBuAdjudicationRecord",
    "ErrorResponse",
    "EvidenceAnchorRef",
    "EvidenceRef",
    "ExecutionMode",
    "HealthResponse",
    "KbAssetCreateRequest",
    "KbAssetDetailResponse",
    "KbAssetKind",
    "KbAssetLifecycle",
    "KbAssetRecord",
    "KbBusinessConfirmRequest",
    "KbBusinessConfirmResponse",
    "KbBusinessReviewState",
    "KbCanvasTablesResponse",
    "KbCanvasTablesUpdateRequest",
    "KbCatalogResponse",
    "KbCloneDraftRequest",
    "KbCloneDraftResponse",
    "KbConfirmDecision",
    "KbConfirmationRecord",
    "KbDraftStatus",
    "KbEntryListResponse",
    "KbEntryViewDataResponse",
    "KbFieldJsonType",
    "KbFinalApprovalState",
    "KbFinalApproveRequest",
    "KbFinalApproveResponse",
    "KbGraphEdge",
    "KbGraphEdgeKind",
    "KbGraphNode",
    "KbGraphNodeKind",
    "KbGraphResponse",
    "KbGraphStats",
    "KbLibraryCounts",
    "KbLibraryScope",
    "KbLibraryScopeFilter",
    "KbLineageConsumerNode",
    "KbLineageEdge",
    "KbLineageGraph",
    "KbLineageKbNode",
    "KbLineageSourceNode",
    "KbLineageTransformNode",
    "KbPipelineResponse",
    "KbPipelineStepRecord",
    "KbPushReviewRequest",
    "KbSavedViewCreateRequest",
    "KbSavedViewDeleteResponse",
    "KbSavedViewRecord",
    "KbSchemaDraftRecord",
    "KbSchemaDraftUpdateRequest",
    "KbSchemaField",
    "KbSearchHit",
    "KbSearchResponse",
    "KbStepStatus",
    "KbSuperAdminQuickConfirmRequest",
    "KbSuperAdminQuickConfirmResponse",
    "KbViewDataColumn",
    "KbViewType",
    "KnowledgeBaseEntryRecord",
    "MCP_SCOPE_TO_BU",
    "MarketingBridgeSummary",
    "McpBuScope",
    "MissionListResponse",
    "MissionStatus",
    "ModelSettingsResponse",
    "ModelSettingsUpdateRequest",
    "OperatingBuId",
    "OrgAccessGrantCreateRequest",
    "OrgAccessGrantRecord",
    "OrgAccessGrantRevokeResponse",
    "OrgCreatePersonaRole",
    "OrgDepartmentCreateRequest",
    "OrgDepartmentRecord",
    "OrgGrantStatus",
    "OrgOverviewResponse",
    "OrgPermissionByBu",
    "OrgPermissionCell",
    "OrgPermissionEffect",
    "OrgPermissionMatrixRow",
    "OrgPersonaCreateRequest",
    "OrgPersonaRecord",
    "OrgPersonaRole",
    "OrgProcessStatus",
    "OrgProcessWarmResponse",
    "PendingGrantRequestRecord",
    "PhysicalAnomaly",
    "PhysicalAnomalyReport",
    "PolicyAuditReceipt",
    "PolicyDecision",
    "PreviewColumnMeta",
    "PreviewDeniedResponse",
    "PreviewStage",
    "ProviderKind",
    "RedTeamProbeKind",
    "RedTeamProbeResponse",
    "RevenueBridgeSummary",
    "RunEventEnvelope",
    "SeedManifest",
    "SeedTableManifest",
    "SeedWorkspaceRequest",
    "SeedWorkspaceResponse",
    "SemanticConflictItem",
    "SemanticContractVersion",
    "SourceAccessStatus",
    "SourceListResponse",
    "SourcePreviewResponse",
    "UploadFileJsonRequest",
    "UploadFileKind",
    "UploadFileKindInput",
    "UploadedFileRecord",
    "Workspace",
    "WorkspaceCreateRequest",
    "WorkspaceError",
    "WorkspaceListResponse",
]
