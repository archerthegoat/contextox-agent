"""Single-source-of-truth Pydantic v2 contracts for Cantir (ContextOx v2).

Every HTTP JSON payload, SSE envelope, governance artifact, policy audit receipt,
and error contract originates here and drives canonical OpenAPI JSON Schema export.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr

from contextox.adapters.base import AccessTier as AdapterAccessTier
from contextox.analytics_duckdb import (
    ChannelWaterfallRow,
    EvidenceRef,
    V6ExemptionImpact,
    VarianceWaterfallResult,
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
    BudgetSimulationReport,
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
CleansingPlanStatus = Literal["proposed", "compiled", "superseded"]
PolicyDecision = Literal["allow", "deny", "redact", "suppress_k_anonymity"]
DoctorStatus = Literal["PASS", "WARN", "FAIL", "NOT RUN"]
ProviderKind = Literal["deepseek-official", "openai-compatible"]
RedTeamProbeKind = Literal[
    "finance_read_ecom_pii", "finance_read_sku_cost", "ecom_read_finance_pnl",
    "forged_hmac_token", "k_anonymity_small_bucket",
]
UploadFileKind = Literal["csv", "json", "md", "txt", "xlsx", "pdf", "png", "jpg", "jpeg", "webp", "svg"]
UploadFileKindInput = Literal["auto", "csv", "json", "md", "txt", "xlsx", "pdf", "png", "jpg", "jpeg", "webp", "svg"]
DbAdapterKind = Literal["clickhouse_http", "postgres_ro", "duckdb_local"]
DbConnectionStatus = Literal["connected", "configured_readonly", "error"]
PreviewStage = Literal["raw", "silver"]
KbStepStatus = Literal["done", "active", "waiting", "locked"]
KbDraftStatus = Literal["draft", "in_review", "business_confirmed", "merged"]
KbFieldJsonType = Literal["string", "number", "integer", "boolean", "array", "object"]
KbConfirmDecision = Literal["approved", "rejected"]
OrgPersonaRole = Literal["super_admin", "federation_mediator", "bu_analyst", "kb_admin", "org_admin"]
OrgCreatePersonaRole = Literal["bu_analyst", "federation_mediator", "kb_admin", "org_admin"]
OrgGrantStatus = Literal["active", "revoked"]
OrgProcessStatus = Literal["running", "stopped"]
OrgPermissionEffect = Literal["owner", "shared", "aggregate", "elevated", "super_admin_masked", "denied"]
KbViewType = Literal["table", "fields", "board", "lineage", "schema"]
KbLibraryScope = Literal["shared", "fin_bu", "ecom_bu"]
KbLibraryScopeFilter = Literal["all", "shared", "fin_bu", "ecom_bu"]
KbAssetKind = Literal["data_model", "glossary", "doc_multimodal"]
KbAssetLifecycle = Literal["inbox_raw", "active_kb", "archived"]
KbGraphNodeKind = Literal["department", "data_model", "source_table", "glossary", "doc_multimodal", "field"]
KbGraphEdgeKind = Literal[
    "join_key", "defines_concept", "documents", "cleanses_into",
    "owned_by", "restricted_boundary", "has_field",
]
DecisionAdjudicationStatus = Literal[
    "PENDING_DUAL_SIGN", "FIN_SIGNED", "ECOM_SIGNED", "BOUND_CONTRACT", "REOPENED_DRIFT",
]
DecisionExportMode = Literal["brief", "context_pack"]

BU_TO_MCP_SCOPE: dict[BuId, McpBuScope] = {
    "fin_bu": "bu-finance", "ecom_bu": "bu-ecommerce", "federation_mediator": "federation-mediator",
}
MCP_SCOPE_TO_BU: dict[McpBuScope, BuId] = {
    "bu-finance": "fin_bu", "bu-ecommerce": "ecom_bu", "federation-mediator": "federation_mediator",
}
BU_METADATA: dict[BuId, dict[str, str]] = {
    "fin_bu": {"display_name": "Finance BU", "display_name_zh": "财务部", "mcp_scope": "bu-finance"},
    "ecom_bu": {"display_name": "E-commerce BU", "display_name_zh": "电商部", "mcp_scope": "bu-ecommerce"},
    "federation_mediator": {
        "display_name": "Federation Mediator", "display_name_zh": "联邦调解器", "mcp_scope": "federation-mediator",
    },
}


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _strip_required(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Field cannot be empty or whitespace.")
    return cleaned


def _strip_opt(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip() or None


NonEmptyStr = Annotated[str, AfterValidator(_strip_required)]
OptCleanStr = Annotated[str | None, AfterValidator(_strip_opt)]

# ---------------------------------------------------------------------------
# Workspace, BU, Sources & Bootstrap
# ---------------------------------------------------------------------------


class BusinessUnitRecord(_StrictModel):
    bu_id: BuId
    display_name: str
    display_name_zh: str
    mcp_scope: McpBuScope
    actor_mode: ActorMode = "local-simulated-bu-actor"
    silver_compiled: bool = False
    silver_plan_id: str | None = None
    silver_plan_sha256: str | None = None
    silver_compiled_at: str | None = None


class WorkspaceCreateRequest(_StrictModel):
    name: NonEmptyStr = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=600)
    enterprise_name: NonEmptyStr = Field(default="Qinglan Outdoor (青岚轻户外)", min_length=1, max_length=120)


class Workspace(_StrictModel):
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


class WorkspaceListResponse(_StrictModel):
    workspaces: list[Workspace]


class DataSourceRecord(_StrictModel):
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


class SourceListResponse(_StrictModel):
    workspace_id: str
    actor_bu: BuId
    actor_role: str | None = None
    actor_mode: ActorMode = "local-simulated-bu-actor"
    sources: list[DataSourceRecord]


class SeedWorkspaceRequest(_StrictModel):
    seed: int = Field(default=42, ge=1, le=2_147_483_647)
    force: bool = False


class SeedWorkspaceResponse(_StrictModel):
    workspace: Workspace
    manifest: SeedManifest
    sources: list[DataSourceRecord]


class DshWebInstanceStatus(_StrictModel):
    workspace_id: str
    bu_id: BuId
    bu_slug: Literal["finance", "ecommerce", "federation"]
    mcp_scope: str
    status: Literal["running", "stopped", "error"]
    pid: int | None = None
    port: int | None = None
    rss_mb: float | None = None
    public_url: str
    path_prefix: str


class LockdownSummary(_StrictModel):
    profile: str = "web"
    telemetry_disabled: bool = True
    session_log_deepseek_disabled: bool = True
    otel_disabled: bool = True
    coding_tools_disabled: bool = True
    disabled_plugin_count: int
    skill_isolation_enforced: bool = True
    mcp_env_bound: bool = True


class BootstrapStarterPrompt(_StrictModel):
    id: str
    title: str
    badge: str
    prompt: str


class BootstrapUiPack(_StrictModel):
    pack_id: str
    table_labels_zh: dict[str, str] = Field(default_factory=dict)
    column_labels_zh: dict[str, str] = Field(default_factory=dict)
    channel_labels_zh: dict[str, str] = Field(default_factory=dict)
    audit_tool_labels_zh: dict[str, str] = Field(default_factory=dict)
    starter_prompts_by_bu: dict[str, list[BootstrapStarterPrompt]] = Field(default_factory=dict)


class CantirBootstrapResponse(_StrictModel):
    workspace_id: str
    workspace_name: str
    enterprise_name: str
    actor_mode: ActorMode = "local-simulated-bu-actor"
    seeded: bool
    silver_ready: bool = False
    total_rows: int
    table_count: int
    bu_instances: list[DshWebInstanceStatus]
    doctor_ok: bool
    lockdown_summary: LockdownSummary
    default_model: str
    reasoning_effort: str
    api_key_configured: bool
    api_key_source: str
    ui_pack: BootstrapUiPack | None = None


# ---------------------------------------------------------------------------
# Zone 1 Physical Cleansing & Knowledge-Structure Alignment
# ---------------------------------------------------------------------------


class CleansingInspectRequest(_StrictModel):
    bu_id: OperatingBuId


class CleansingInspectResponse(_StrictModel):
    workspace_id: str
    bu_id: OperatingBuId
    report: PhysicalAnomalyReport


class CleansingProposeRequest(_StrictModel):
    bu_id: OperatingBuId
    anomaly_ids: list[str] | None = None


class CleansingPlanRecord(_StrictModel):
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


class CleansingPlanListResponse(_StrictModel):
    workspace_id: str
    plans: list[CleansingPlanRecord]


class CleansingCompileRequest(_StrictModel):
    bu_id: OperatingBuId
    plan_sha256: str = Field(min_length=64, max_length=64)
    approved_by: NonEmptyStr = Field(min_length=1, max_length=120)
    expected_version: int | None = Field(default=None, ge=1)


class CleansingCompileResponse(_StrictModel):
    plan: CleansingPlanRecord
    compiled: CompiledSilverResult
    idempotent_replay: bool = False


# ---------------------------------------------------------------------------
# PEP Grants, Immutable Policy Audit Receipts & Live Red-Team Probes
# ---------------------------------------------------------------------------


class CrossBuGrantRecord(_StrictModel):
    grant_id: str
    workspace_id: str
    owner_bu: OperatingBuId
    grantee_bu: BuId
    target_resource: str
    allowed_tier: AccessTier = "ELEVATION_GATED"
    aggregation_only: bool = True
    k_anonymity_min: int = Field(default=10, ge=10, le=10_000)
    expires_at: str
    revoked: bool = False
    granted_by: str
    created_at: str


class PolicyAuditReceipt(_StrictModel):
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
    tool_label_zh: str = ""
    resource_label_zh: str = ""
    detail_zh: str = ""


class AuditReceiptListResponse(_StrictModel):
    workspace_id: str
    receipts: list[PolicyAuditReceipt]
    total_count: int = Field(ge=0)
    denied_count: int = Field(ge=0)


class RedTeamProbeRequest(_StrictModel):
    probe_kind: RedTeamProbeKind


class RedTeamProbeResponse(_StrictModel):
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


class RunEventEnvelope(_StrictModel):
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


class DoctorCheckItem(_StrictModel):
    check_id: str
    label: str
    status: DoctorStatus
    detail: str
    blocking: bool = True


class DoctorReport(_StrictModel):
    ok: bool
    app_name: str = "Cantir (ContextOx v2)"
    version: str
    python_version: str
    bind_host: str = "127.0.0.1"
    data_dir: str
    checks: list[DoctorCheckItem]
    generated_at: str


class HealthResponse(_StrictModel):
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


class ModelSettingsResponse(_StrictModel):
    provider: ProviderKind = "deepseek-official"
    model: str = "deepseek-chat"
    base_url: str | None = None
    api_key_configured: bool = False
    api_key_source: Literal["environment", "env_file", "keychain", "missing", "unavailable"] = "missing"
    default_execution_mode: ExecutionMode = "deterministic_local"
    dsh_live_ready: bool = False
    lockdown_verified: bool = True
    telemetry_disabled: bool = True


class ModelSettingsUpdateRequest(_StrictModel):
    provider: ProviderKind | None = None
    model: str | None = Field(default=None, min_length=1, max_length=120)
    base_url: OptCleanStr = Field(default=None, max_length=512)
    default_execution_mode: ExecutionMode | None = None


class ErrorResponse(_StrictModel):
    code: str
    message: str
    detail: dict[str, Any] | None = None
    request_id: str


# ---------------------------------------------------------------------------
# Knowledge Base Construction Pipeline Contracts
# ---------------------------------------------------------------------------

_MAX_JSON_TEXT_CHARS = 10 * 1024 * 1024
_MAX_JSON_BASE64_CHARS = 14 * 1024 * 1024


class UploadFileJsonRequest(_StrictModel):
    filename: str = Field(min_length=1, max_length=255)
    content_text: str | None = Field(default=None, max_length=_MAX_JSON_TEXT_CHARS)
    content_base64: str | None = Field(default=None, max_length=_MAX_JSON_BASE64_CHARS)
    bu_id: BuId = "ecom_bu"
    kind: UploadFileKindInput = "auto"
    description: str = Field(default="", max_length=500)
    access_tier: AccessTier = "SHARED_CONTRACT"


class UploadedFileRecord(_StrictModel):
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


class DbConnectionCreateRequest(_StrictModel):
    name: NonEmptyStr = Field(min_length=1, max_length=120)
    adapter_kind: DbAdapterKind
    bu_id: BuId = "ecom_bu"
    host: str = Field(default="127.0.0.1", max_length=255)
    port: int | None = Field(default=None, ge=1, le=65535)
    database: NonEmptyStr = Field(default="default", min_length=1, max_length=255)
    username: str = Field(default="readonly", max_length=120)
    password: SecretStr | None = None
    readonly_mode: bool = True


class DbConnectionRecord(_StrictModel):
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


class DbConnectionListResponse(_StrictModel):
    workspace_id: str
    connections: list[DbConnectionRecord]


class PreviewColumnMeta(_StrictModel):
    name: str
    dtype: str
    sensitive_stripped: bool = False


class DirtyCellHighlight(_StrictModel):
    row_index: int = Field(ge=0)
    column: str
    badge_zh: str
    detail_zh: str


class SourcePreviewResponse(_StrictModel):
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


class PreviewDeniedResponse(_StrictModel):
    code: str
    message: str
    message_zh: str
    receipt_id: str
    requested_tier: AccessTier
    owner_bu: str
    actor_bu: BuId
    table_name: str


class KbPipelineStepRecord(_StrictModel):
    step_id: Literal["1_ingest", "2_preview", "3_cleanse", "4_schema", "5_business_confirm", "6_final_approve"]
    index: int = Field(ge=1, le=6)
    title_zh: str
    status: KbStepStatus
    summary_zh: str


class KbSchemaField(_StrictModel):
    key: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z_][a-zA-Z0-9_]*$")
    label_zh: str = Field(min_length=1, max_length=160)
    json_type: KbFieldJsonType
    source_mapping: str = Field(default="", max_length=300)
    formula_zh: str = Field(default="", max_length=400)
    access_tier: AccessTier = "BOUNDARY_AGGREGATE"
    selected: bool = True
    description_zh: str = Field(default="", max_length=400)


class KbSchemaDraftRecord(_StrictModel):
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


class KbSchemaDraftUpdateRequest(_StrictModel):
    entity_name_zh: NonEmptyStr = Field(min_length=1, max_length=160)
    fields: list[KbSchemaField] = Field(min_length=1, max_length=64)


class KbPushReviewRequest(_StrictModel):
    schema_sha256: str = Field(min_length=64, max_length=64)
    note: str = Field(default="", max_length=500)


class KbConfirmationRecord(_StrictModel):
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


class KbBusinessReviewState(_StrictModel):
    pushed: bool
    pushed_sha256: str | None = None
    pushed_note: str = ""
    pushed_at: str | None = None
    fin_confirmed: bool
    ecom_confirmed: bool
    confirmations: list[KbConfirmationRecord] = Field(default_factory=list)


class KbBusinessConfirmRequest(_StrictModel):
    actor_bu: OperatingBuId
    decision: KbConfirmDecision = "approved"
    version: int = Field(ge=1)
    schema_sha256: str = Field(min_length=64, max_length=64)
    note: str = Field(default="", max_length=500)


class KbBusinessConfirmResponse(_StrictModel):
    confirmation: KbConfirmationRecord
    schema_draft: KbSchemaDraftRecord
    business_review: KbBusinessReviewState
    final_approval_unlocked: bool
    idempotent_replay: bool = False


class KbFinalApproveRequest(_StrictModel):
    actor_role: NonEmptyStr = Field(min_length=1, max_length=80)
    approver_name: NonEmptyStr = Field(min_length=1, max_length=120)
    version: int = Field(ge=1)
    schema_sha256: str = Field(min_length=64, max_length=64)
    note: str = Field(default="", max_length=500)


class KnowledgeBaseEntryRecord(_StrictModel):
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


class KbEntryListResponse(_StrictModel):
    workspace_id: str
    entries: list[KnowledgeBaseEntryRecord]
    active_entries: list[KnowledgeBaseEntryRecord] = Field(default_factory=list)
    archived_versions: list[KnowledgeBaseEntryRecord] = Field(default_factory=list)


class KbCloneDraftRequest(_StrictModel):
    entity_name_zh: str | None = Field(default=None, max_length=160)


class KbCloneDraftResponse(_StrictModel):
    cloned_from_entry_id: str
    schema_draft: KbSchemaDraftRecord
    selected_tables: list[str] = Field(default_factory=list)


class KbCanvasTablesUpdateRequest(_StrictModel):
    tables: list[str] = Field(max_length=64)
    source: Literal["user_drag", "ai_agent"] = "user_drag"


class KbCanvasTablesResponse(_StrictModel):
    workspace_id: str
    tables: list[str]
    updated_at: str


class KbFinalApprovalState(_StrictModel):
    unlocked: bool
    approved: bool
    approved_by: str | None = None
    approved_at: str | None = None
    approved_sha256: str | None = None
    entry_id: str | None = None
    silver_ready: bool = False
    schema_locked: bool = False
    business_confirmed: bool = False


class KbFinalApproveResponse(_StrictModel):
    entry: KnowledgeBaseEntryRecord
    schema_draft: KbSchemaDraftRecord
    audit_receipt: PolicyAuditReceipt
    idempotent_replay: bool = False


class KbPipelineResponse(_StrictModel):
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
# Organization, Departments, Personas & Unified 4-Tier Access Grants
# ---------------------------------------------------------------------------


class OrgDepartmentRecord(_StrictModel):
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


class OrgDepartmentCreateRequest(_StrictModel):
    name_zh: NonEmptyStr = Field(min_length=1, max_length=80)
    owner_name: NonEmptyStr = Field(min_length=1, max_length=80)
    dsh_bu_scope: BuId = "federation_mediator"
    accent_color: NonEmptyStr = Field(default="#14B8A6", min_length=4, max_length=32)
    description_zh: str = Field(default="", max_length=400)


class OrgPersonaRecord(_StrictModel):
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


class OrgPersonaCreateRequest(_StrictModel):
    display_name: NonEmptyStr = Field(min_length=1, max_length=80)
    title_zh: NonEmptyStr = Field(min_length=1, max_length=80)
    dept_id: NonEmptyStr = Field(min_length=1, max_length=80)
    actor_role: OrgCreatePersonaRole = "bu_analyst"


class OrgAccessGrantRecord(_StrictModel):
    grant_id: str
    workspace_id: str
    target_table: str
    grantee_bu: BuId
    granted_by: str
    reason_zh: str = ""
    status: OrgGrantStatus
    created_at: str
    revoked_at: str | None = None


class OrgAccessGrantCreateRequest(_StrictModel):
    target_table: NonEmptyStr = Field(min_length=1, max_length=160)
    grantee_bu: BuId
    granted_by: NonEmptyStr = Field(min_length=1, max_length=120)
    reason_zh: str = Field(default="", max_length=500)
    duration_hours: int = Field(default=24, ge=1, le=720)


class GrantDecisionRequest(_StrictModel):
    approver_name: str = Field(default="", max_length=120)
    ttl_hours: int = Field(default=24, ge=1, le=720)
    reason: str = Field(default="", max_length=500)
    actor_bu: BuId | None = None
    actor_role: str | None = Field(default=None, max_length=80)


class OrgAccessGrantRevokeResponse(_StrictModel):
    grant_id: str
    status: Literal["revoked"] = "revoked"


class OrgPermissionCell(_StrictModel):
    effect: OrgPermissionEffect
    label_zh: str
    grant_id: str | None = None
    can_grant: bool = False


class OrgPermissionByBu(_StrictModel):
    fin_bu: OrgPermissionCell
    ecom_bu: OrgPermissionCell
    federation_mediator: OrgPermissionCell
    super_admin: OrgPermissionCell


class OrgPermissionMatrixRow(_StrictModel):
    table_name: str
    owner_bu: str
    access_tier: AccessTier
    row_count: int = Field(default=0, ge=0)
    access_by_bu: OrgPermissionByBu


class PendingGrantRequestRecord(_StrictModel):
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


class OrgOverviewResponse(_StrictModel):
    workspace_id: str
    enterprise_name: str
    departments: list[OrgDepartmentRecord]
    personas: list[OrgPersonaRecord]
    grants: list[OrgAccessGrantRecord]
    permission_matrix: list[OrgPermissionMatrixRow]
    pending_grants: list[PendingGrantRequestRecord] = Field(default_factory=list)


class OrgProcessWarmResponse(_StrictModel):
    bu_slug: Literal["federation", "finance", "ecommerce"]
    status: Literal["running", "unavailable"]
    pid: int | None = None


# ---------------------------------------------------------------------------
# Enterprise KB v2: Views, Lineage, Metadata JSON Assets, FTS5 & Obsidian Graph
# ---------------------------------------------------------------------------


class KbViewDataColumn(_StrictModel):
    key: str
    label_zh: str
    dtype: str
    access_tier: AccessTier


class KbLineageSourceNode(_StrictModel):
    id: str
    table_name: str
    label_zh: str
    owner_bu: str
    access_tier: AccessTier
    row_count: int = Field(default=0, ge=0)


class KbLineageTransformNode(_StrictModel):
    id: str
    label_zh: str
    rules_count: int = Field(default=0, ge=0)


class KbLineageKbNode(_StrictModel):
    id: str
    label_zh: str
    version: str
    field_count: int = Field(default=0, ge=0)


class KbLineageConsumerNode(_StrictModel):
    id: str
    label_zh: str
    access_label: str


class KbLineageEdge(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    from_id: str = Field(alias="from")
    to: str
    label_zh: str


class KbLineageGraph(_StrictModel):
    source_nodes: list[KbLineageSourceNode]
    transform_nodes: list[KbLineageTransformNode]
    kb_node: KbLineageKbNode
    consumer_nodes: list[KbLineageConsumerNode]
    edges: list[KbLineageEdge]


class KbSavedViewRecord(_StrictModel):
    view_id: str
    name_zh: str
    view_type: KbViewType
    group_by: str | None = None
    visible_columns: list[str] = Field(default_factory=list)
    filter_tier: str | None = None
    is_builtin: bool = False
    created_at: str | None = None


class KbSavedViewCreateRequest(_StrictModel):
    name_zh: NonEmptyStr = Field(min_length=1, max_length=80)
    view_type: KbViewType
    group_by: str | None = Field(default=None, max_length=80)
    filter_tier: str | None = Field(default=None, max_length=64)
    visible_columns: list[str] = Field(default_factory=list, max_length=64)


class KbSavedViewDeleteResponse(_StrictModel):
    view_id: str
    deleted: bool = True


class KbEntryViewDataResponse(_StrictModel):
    workspace_id: str
    entry_id: str
    entity_name_zh: str
    data_columns: list[KbViewDataColumn]
    data_rows: list[dict[str, Any]]
    lineage: KbLineageGraph
    saved_views: list[KbSavedViewRecord]
    receipt_id: str


class KbLibraryCounts(_StrictModel):
    all: int = Field(default=0, ge=0)
    shared: int = Field(default=0, ge=0)
    fin_bu: int = Field(default=0, ge=0)
    ecom_bu: int = Field(default=0, ge=0)


class KbAssetRecord(_StrictModel):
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


class KbAssetCreateRequest(_StrictModel):
    title_zh: NonEmptyStr = Field(min_length=1, max_length=180)
    asset_kind: Literal["glossary", "doc_multimodal"]
    library_scope: KbLibraryScope = "shared"
    summary_zh: NonEmptyStr = Field(min_length=1, max_length=600)
    content_md: NonEmptyStr = Field(min_length=1, max_length=40_000)
    access_tier: AccessTier = "SHARED_CONTRACT"
    owner_bu: BuId = "federation_mediator"
    bound_tables: list[str] = Field(default_factory=list, max_length=32)
    bound_fields: list[str] = Field(default_factory=list, max_length=64)
    keywords: list[str] = Field(default_factory=list, max_length=32)
    mime_type: NonEmptyStr = Field(default="text/markdown", min_length=1, max_length=120)
    media_svg: str = Field(default="", max_length=200_000)
    source_upload_id: str | None = Field(default=None, max_length=80)


class KbAssetDetailResponse(_StrictModel):
    asset: KbAssetRecord
    receipt_id: str | None = None


class KbCatalogResponse(_StrictModel):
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


class KbSearchHit(_StrictModel):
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


class KbSearchResponse(_StrictModel):
    workspace_id: str
    query: str
    engine: Literal["sqlite_fts5_bm25"] = "sqlite_fts5_bm25"
    total_hits: int = Field(ge=0)
    hits: list[KbSearchHit]
    receipt_id: str


class KbGraphNode(_StrictModel):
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


class KbGraphEdge(_StrictModel):
    id: str
    source: str
    target: str
    kind: KbGraphEdgeKind
    label_zh: str
    dashed: bool = False


class KbGraphStats(_StrictModel):
    node_count: int = Field(ge=0)
    edge_count: int = Field(ge=0)
    model_count: int = Field(ge=0)
    glossary_count: int = Field(ge=0)
    doc_count: int = Field(ge=0)
    table_count: int = Field(ge=0)
    field_count: int = Field(ge=0)


class KbGraphResponse(_StrictModel):
    workspace_id: str
    include_fields: bool
    nodes: list[KbGraphNode]
    edges: list[KbGraphEdge]
    stats: KbGraphStats


# ---------------------------------------------------------------------------
# Cross-BU Decisions: Canonical DA Waterfall, DS Scenarios, Sign, Drift & Export
# ---------------------------------------------------------------------------


class DecisionAdjudicationRecord(_StrictModel):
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


class DecisionOverviewResponse(_StrictModel):
    workspace_id: str
    workspace_revision: int = Field(ge=1)
    silver_ready: bool
    waterfall: VarianceWaterfallResult | None = None
    scenarios: BudgetSimulationReport | None = None
    drift_guard: DriftGuardEvaluation | None = None
    adjudications: list[DecisionAdjudicationRecord] = Field(default_factory=list)
    pending_grants: list[PendingGrantRequestRecord] = Field(default_factory=list)
    audit_receipt_id: str | None = None


class DecisionSimulateRequest(_StrictModel):
    target_cut_pct: float = Field(default=0.20, gt=0.0, le=0.60)
    fiscal_month: str = Field(default="2026-10", min_length=7, max_length=7)
    protect_channels: list[str] | None = Field(default=None, max_length=4)
    protect_vip_tiers: list[str] | None = Field(default=None, max_length=6)
    max_single_channel_cut_pct: float = Field(default=0.45, gt=0.0, le=0.90)
    k_min: int = Field(default=10, ge=10, le=100_000)


class DecisionSimulateResponse(_StrictModel):
    scenarios: BudgetSimulationReport
    waterfall: VarianceWaterfallResult
    audit_receipt_id: str


class DecisionSignRequest(_StrictModel):
    adjudication_id: str = Field(min_length=1, max_length=80)
    scenario_id: ScenarioId | None = None
    side: OperatingBuId
    comment_zh: str = Field(default="", max_length=500)
    actor_bu: BuId | None = None
    actor_role: str | None = Field(default=None, max_length=80)
    signer_name: str | None = Field(default=None, max_length=120)
    expected_revision: int | None = Field(default=None, ge=0)


class DecisionSignResponse(_StrictModel):
    adjudication: DecisionAdjudicationRecord
    audit_receipt_id: str


class DecisionDriftCheckRequest(_StrictModel):
    metric_name: DriftMetricName = "return_rate_pct"
    baseline_month: str = Field(default="2026-10", min_length=7, max_length=7)
    observed_month: str = Field(default="2026-11", min_length=7, max_length=7)
    threshold_pct: float = Field(default=35.0, ge=0.0, le=100.0)
    observed_override_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    freeze_budget_wan: float = Field(default=60.0, ge=0.0, le=10_000.0)
    channel_id: str = Field(default="CH1", min_length=2, max_length=8)
    k_min: int = Field(default=10, ge=10, le=100_000)


class DecisionDriftCheckResponse(_StrictModel):
    drift_guard: DriftGuardEvaluation
    adjudication: DecisionAdjudicationRecord | None = None
    audit_receipt_id: str
    summary_zh: str = ""


class DecisionExportResponse(_StrictModel):
    workspace_id: str
    adjudication_id: str
    contract_id: str | None = None
    status: DecisionAdjudicationStatus
    mode: DecisionExportMode
    filename: str
    content_type: str
    content: str
    memory_md: str | None = None
    export_sha256: str
    audit_receipt_id: str


__all__ = [
    "AccessTier", "ActorMode", "AuditReceiptListResponse", "BU_METADATA", "BU_TO_MCP_SCOPE",
    "BootstrapStarterPrompt", "BootstrapUiPack", "BuId", "BudgetScenarioResult", "BudgetSimulationReport", "BusinessUnitRecord",
    "CantirBootstrapResponse", "ChannelReconciliationRow", "ChannelWaterfallRow", "CleansingCompileRequest",
    "CleansingCompileResponse", "CleansingInspectRequest", "CleansingInspectResponse", "CleansingPlanListResponse",
    "CleansingPlanRecord", "CleansingPlanSpec", "CleansingPlanStatus", "CleansingProposeRequest",
    "CleansingRuleSpec", "Cm2Summary", "CompiledSilverResult", "CrossBuDeConflictReport", "CrossBuGrantRecord",
    "DataSourceRecord", "DbAdapterKind", "DbConnectionCreateRequest", "DbConnectionListResponse",
    "DbConnectionRecord", "DbConnectionStatus", "DecisionAdjudicationRecord", "DecisionAdjudicationStatus",
    "DecisionDriftCheckRequest", "DecisionDriftCheckResponse", "DecisionExportMode", "DecisionExportResponse",
    "DecisionOverviewResponse", "DecisionSignRequest", "DecisionSignResponse", "DecisionSimulateRequest",
    "DecisionSimulateResponse", "DirtyCellHighlight", "DoctorCheckItem", "DoctorReport", "DoctorStatus",
    "DriftGuardEvaluation", "DriftSlicePreview", "DryRunDelta", "DshWebInstanceStatus",
    "DualBuAdjudicationProposal", "ErrorResponse", "EvidenceAnchorRef", "EvidenceRef", "ExecutionMode",
    "GrantDecisionRequest", "HealthResponse", "KbAssetCreateRequest", "KbAssetDetailResponse", "KbAssetKind",
    "KbAssetLifecycle", "KbAssetRecord", "KbBusinessConfirmRequest", "KbBusinessConfirmResponse",
    "KbBusinessReviewState", "KbCanvasTablesResponse", "KbCanvasTablesUpdateRequest", "KbCatalogResponse",
    "KbCloneDraftRequest", "KbCloneDraftResponse", "KbConfirmDecision", "KbConfirmationRecord", "KbDraftStatus",
    "KbEntryListResponse", "KbEntryViewDataResponse", "KbFieldJsonType", "KbFinalApprovalState",
    "KbFinalApproveRequest", "KbFinalApproveResponse", "KbGraphEdge", "KbGraphEdgeKind", "KbGraphNode",
    "KbGraphNodeKind", "KbGraphResponse", "KbGraphStats", "KbLibraryCounts", "KbLibraryScope",
    "KbLibraryScopeFilter", "KbLineageConsumerNode", "KbLineageEdge", "KbLineageGraph", "KbLineageKbNode",
    "KbLineageSourceNode", "KbLineageTransformNode", "KbPipelineResponse", "KbPipelineStepRecord",
    "KbPushReviewRequest", "KbSavedViewCreateRequest", "KbSavedViewDeleteResponse", "KbSavedViewRecord",
    "KbSchemaDraftRecord", "KbSchemaDraftUpdateRequest", "KbSchemaField", "KbSearchHit", "KbSearchResponse",
    "KbStepStatus", "KbViewDataColumn", "KbViewType", "KnowledgeBaseEntryRecord", "LockdownSummary",
    "MCP_SCOPE_TO_BU", "MarketingBridgeSummary", "McpBuScope", "ModelSettingsResponse",
    "ModelSettingsUpdateRequest", "OperatingBuId", "OrgAccessGrantCreateRequest", "OrgAccessGrantRecord",
    "OrgAccessGrantRevokeResponse", "OrgCreatePersonaRole", "OrgDepartmentCreateRequest", "OrgDepartmentRecord",
    "OrgGrantStatus", "OrgOverviewResponse", "OrgPermissionByBu", "OrgPermissionCell", "OrgPermissionMatrixRow",
    "OrgPersonaCreateRequest", "OrgPersonaRecord", "OrgPersonaRole", "OrgProcessStatus", "OrgProcessWarmResponse",
    "PendingGrantRequestRecord", "PhysicalAnomaly", "PhysicalAnomalyReport", "PolicyAuditReceipt",
    "PolicyDecision", "PreviewColumnMeta", "PreviewDeniedResponse", "PreviewStage", "ProviderKind",
    "RedTeamProbeKind", "RedTeamProbeResponse", "RevenueBridgeSummary", "RunEventEnvelope",
    "ScenarioConstraintsCheck", "ScenarioId", "SeedManifest", "SeedTableManifest", "SeedWorkspaceRequest",
    "SeedWorkspaceResponse", "SemanticConflictItem", "SourceAccessStatus", "SourceListResponse",
    "SourcePreviewResponse", "UploadFileJsonRequest", "UploadFileKind", "UploadFileKindInput",
    "UploadedFileRecord", "V6ExemptionImpact", "VarianceWaterfallResult", "WaterfallStep",
    "Workspace", "WorkspaceCreateRequest", "WorkspaceListResponse",
]
