"""FastAPI Control Plane, SSE Event Stream, and Loopback MCP Gateway host for Cantir v2."""

from __future__ import annotations

import asyncio
import base64
from contextlib import asynccontextmanager
import hashlib
import json
from pathlib import Path
import socket
import sys
import threading
from typing import Any, AsyncIterator, Literal
from uuid import uuid4

import duckdb
from fastapi import Body, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, ValidationError

from contextox import __version__
from contextox.adapters.base import AdapterSecurityError, utc_now_rfc3339
from contextox.analytics_duckdb import (
    AnalyticsError,
    VarianceWaterfallResult,
    da_variance_waterfall,
)
from contextox.cleansing import (
    compile_silver_views,
    detect_cross_bu_de_conflicts,
    inspect_physical_anomalies,
    propose_cleansing_plan,
)
from contextox.credentials import (
    CredentialUnavailableError,
    MacKeychain,
    external_key_source,
    provider_key_safe,
)
from contextox.data_seed import seed_finance_ecom_v2
from contextox.ds_sandbox import (
    BudgetSimulationReport,
    ds_register_drift_guard,
    ds_simulate_budget_scenarios,
)
from contextox.local_install import data_directory, static_directory
from contextox.local_settings import install_settings_routes
from contextox.mcp_gateway import McpGateway, execute_pep_guarded_preview
from contextox.models import (
    AdjudicationSignRequest,
    AdjudicationSignResponse,
    AuditReceiptListResponse,
    BU_TO_MCP_SCOPE,
    BuId,
    CleansingCompileRequest,
    CleansingCompileResponse,
    CleansingInspectRequest,
    CleansingInspectResponse,
    CleansingPlanListResponse,
    CleansingPlanRecord,
    CleansingProposeRequest,
    ContractListResponse,
    DbConnectionCreateRequest,
    DbConnectionListResponse,
    DbConnectionRecord,
    DbConnectionStatus,
    DeMissionRecord,
    DeMissionRunRequest,
    DecisionAdjudicationRecord,
    DecisionDriftCheckRequest,
    DecisionDriftCheckResponse,
    DecisionOverviewResponse,
    DecisionScenariosPayload,
    DecisionSignRequest,
    DecisionSignResponse,
    DecisionSimulateRequest,
    DecisionSimulateResponse,
    DecisionWaterfallPayload,
    DoctorCheckItem,
    DoctorReport,
    ErrorResponse,
    HealthResponse,
    KbAssetCreateRequest,
    KbAssetDetailResponse,
    KbAssetRecord,
    KbBusinessConfirmRequest,
    KbBusinessConfirmResponse,
    KbCanvasTablesResponse,
    KbCanvasTablesUpdateRequest,
    KbCatalogResponse,
    KbCloneDraftRequest,
    KbCloneDraftResponse,
    KbEntryListResponse,
    KbEntryViewDataResponse,
    KbFinalApproveRequest,
    KbFinalApproveResponse,
    KbGraphResponse,
    KbLibraryScopeFilter,
    KbPipelineResponse,
    KbPushReviewRequest,
    KbSavedViewCreateRequest,
    KbSavedViewDeleteResponse,
    KbSavedViewRecord,
    KbSchemaDraftRecord,
    KbSchemaDraftUpdateRequest,
    KbSearchResponse,
    KbSuperAdminQuickConfirmRequest,
    KbSuperAdminQuickConfirmResponse,
    MissionListResponse,
    ModelSettingsResponse,
    ModelSettingsUpdateRequest,
    OrgAccessGrantCreateRequest,
    OrgAccessGrantRecord,
    OrgAccessGrantRevokeResponse,
    OrgDepartmentCreateRequest,
    OrgDepartmentRecord,
    OrgOverviewResponse,
    OrgPersonaCreateRequest,
    OrgPersonaRecord,
    OrgProcessStatus,
    OrgProcessWarmResponse,
    PolicyAuditReceipt,
    PreviewDeniedResponse,
    PreviewStage,
    RedTeamProbeRequest,
    RedTeamProbeResponse,
    SeedWorkspaceRequest,
    SeedWorkspaceResponse,
    SourceListResponse,
    SourcePreviewResponse,
    UploadFileJsonRequest,
    UploadedFileRecord,
    Workspace,
    WorkspaceCreateRequest,
    WorkspaceListResponse,
)
from contextox.policy import (
    DecisionStateStore,
    PolicyDeniedError,
    PolicyEngine,
    PolicyTokenError,
)
from contextox.runtime import (
    DEFAULT_WEB_MODEL,
    DEFAULT_WEB_REASONING_EFFORT,
    DshHarnessPool,
    DshWebBootError,
    DshWebPool,
    EventBroker,
    REQUIRED_LOCAL_SKILL_BUNDLES,
    SLUG_TO_BU_ID,
    WEB_LOCKDOWN_DISABLED_PLUGINS,
    build_lockdown_patch,
    build_web_lockdown_patch,
    default_skill_directory,
    render_lockdown_patch_yaml,
    resolve_dsh_launch_args,
    verify_dsh_lockdown_with_binary,
    verify_dsh_web_lockdown_with_binary,
)
from contextox.store import (
    GovernanceStore,
    MAX_UPLOAD_BYTES,
    StoreConflictError,
    StoreNotFoundError,
    StorePermissionError,
    StoreValidationError,
)

LOOPBACK_HOST = "127.0.0.1"
DEFAULT_BOOTSTRAP_WORKSPACE_NAME = "Qinglan Oct-2026 Governance"


class DshWebInstanceStatus(BaseModel):
    """Non-secret runtime status of one OS-isolated `dsh --profile web` BU process."""

    model_config = ConfigDict(extra="forbid")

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


class LockdownSummary(BaseModel):
    """Declarative `dsh --profile web` Lockdown posture summary for the Cantir UI."""

    model_config = ConfigDict(extra="forbid")

    profile: str = "web"
    telemetry_disabled: bool = True
    session_log_deepseek_disabled: bool = True
    otel_disabled: bool = True
    coding_tools_disabled: bool = True
    disabled_plugin_count: int
    skill_isolation_enforced: bool = True
    mcp_env_bound: bool = True


class CantirBootstrapResponse(BaseModel):
    """Single-call hydration payload for `plugins/cantir-ui` inside `dsh --profile web`."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    workspace_name: str
    enterprise_name: str
    actor_mode: Literal["local-simulated-bu-actor"] = "local-simulated-bu-actor"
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


def _detect_api_key_source() -> tuple[bool, str]:
    """Safely detect whether an API key is configured without ever reading or echoing secrets."""
    ext = external_key_source()
    if ext is not None:
        return True, ext
    try:
        if MacKeychain().contains():
            return True, "keychain"
        return False, "missing"
    except CredentialUnavailableError:
        return False, "unavailable"


def _safe_provider_key() -> str | None:
    return provider_key_safe()


_doctor_cache_lock = threading.Lock()
_doctor_binary_cache: dict[tuple[str, int, str, str], tuple[bool, str, bool, str]] = {}
_doctor_duckdb_version_cache: str | None = None


def _compute_skills_digest(skills_dir: Path) -> str:
    h = hashlib.sha256()
    if skills_dir.is_dir():
        for md in sorted(skills_dir.glob("*/SKILL.md")):
            try:
                st = md.stat()
                h.update(f"{md.relative_to(skills_dir)}:{st.st_mtime_ns}:{st.st_size}\n".encode("utf-8"))
            except OSError:
                continue
    return h.hexdigest()[:16]


def _compute_doctor_lockdown_cache_key(resolved_skills: Path) -> tuple[str, int, str, str]:
    try:
        launch_args = resolve_dsh_launch_args()
        bin_path = str(Path(launch_args[0]).resolve())
        bin_mtime_ns = Path(launch_args[0]).stat().st_mtime_ns
    except Exception:
        bin_path = "unavailable"
        bin_mtime_ns = 0
    skills_digest = _compute_skills_digest(resolved_skills)
    sdk_yaml = render_lockdown_patch_yaml(
        build_lockdown_patch("fin_bu", resolved_skills, "http://127.0.0.1:8765/mcp/bu-finance")
    )
    web_yaml = render_lockdown_patch_yaml(
        build_web_lockdown_patch("federation_mediator", resolved_skills)
    )
    patch_hash = hashlib.sha256((sdk_yaml + "\n---\n" + web_yaml).encode("utf-8")).hexdigest()[:16]
    return (bin_path, bin_mtime_ns, skills_digest, patch_hash)


def _build_waterfall_payload(wf: VarianceWaterfallResult) -> DecisionWaterfallPayload:
    return DecisionWaterfallPayload(
        fiscal_month=wf.fiscal_month,
        revenue_bridge=wf.revenue_waterfall,
        marketing_bridge=wf.marketing_waterfall,
        channels=wf.channel_breakdown,
        ecom_gmv_wan=wf.ecom_gmv_wan,
        ecom_valid_order_wan=wf.ecom_valid_order_wan,
        fin_net_recognized_rev_wan=wf.fin_net_recognized_rev_wan,
        ecom_direct_ad_spend_wan=wf.ecom_direct_ad_spend_wan,
        fin_kol_accrual_wan=wf.fin_kol_accrual_wan,
        fin_accrued_mktg_wan=wf.fin_accrued_mktg_wan,
        ecom_gmv_roi=wf.ecom_gmv_roi,
        fin_net_roi=wf.fin_net_roi,
        roi_illusion_gap=wf.roi_illusion_gap,
        cogs_platform_reverse_wan=wf.cogs_platform_reverse_wan,
        pre_mktg_gross_margin_wan=wf.pre_mktg_gross_margin_wan,
        cm2_margin_wan=wf.cm2_margin_wan,
        v6_t30_exemption_impact=wf.v6_t30_exemption_impact,
        ranking_inversion_detected=wf.ranking_inversion_detected,
        suppressed_bucket_count=wf.suppressed_bucket_count,
        all_suppressed=wf.all_suppressed,
        evidence_ref=wf.evidence_ref,
    )


def _build_scenarios_payload(sim: BudgetSimulationReport) -> DecisionScenariosPayload:
    return DecisionScenariosPayload(
        fiscal_month=sim.fiscal_month,
        target_cut_pct=sim.target_cut_pct,
        target_cut_wan=sim.target_cut_wan,
        protect_channels=sim.protect_channels,
        protect_vip_tiers=sim.protect_vip_tiers,
        max_single_channel_cut_pct=sim.max_single_channel_cut_pct,
        baseline_spend_wan=sim.baseline_spend_wan,
        baseline_gmv_wan=sim.baseline_gmv_wan,
        baseline_net_rev_wan=sim.baseline_net_rev_wan,
        baseline_cm2_wan=sim.baseline_cm2_wan,
        baseline_net_roi=sim.baseline_net_roi,
        v6_t30_exemption_impact=sim.v6_t30_exemption_impact,
        recommended_scenario_id=sim.recommended_scenario_id,
        recommendation_rationale_zh=sim.recommendation_rationale_zh,
        items=sim.scenarios,
        constraints_checked=sim.constraints_checked,
        evidence_ref=sim.evidence_ref,
    )


def _make_workspace_etag(rev: int, *scope_parts: str) -> str:
    if not scope_parts:
        return f'W/"rev-{rev}"'
    digest = hashlib.sha256("|".join(scope_parts).encode("utf-8")).hexdigest()[:10]
    return f'W/"rev-{rev}-{digest}"'


def _if_none_match_hit(request: Request, etag: str) -> bool:
    raw = request.headers.get("if-none-match")
    if not raw:
        return False
    norm_target = etag.strip()
    weak_target = norm_target[2:] if norm_target.startswith("W/") else norm_target
    for part in raw.split(","):
        cand = part.strip()
        if cand == "*":
            return True
        weak_cand = cand[2:] if cand.startswith("W/") else cand
        if weak_cand == weak_target:
            return True
    return False


def _not_modified_response(etag: str, rev: int) -> Response:
    return Response(
        status_code=304,
        headers={
            "ETag": etag,
            "X-Workspace-Revision": str(rev),
            "Cache-Control": "no-cache",
        },
    )


def build_doctor_report(
    *,
    data_dir: Path,
    static_dir: Path | None = None,
    skill_dir: Path | None = None,
    store: GovernanceStore | None = None,
    refresh: bool = False,
) -> DoctorReport:
    """Run comprehensive local readiness checks without echoing secrets or calling remote APIs."""
    global _doctor_duckdb_version_cache
    checks: list[DoctorCheckItem] = []

    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    py_ok = sys.version_info >= (3, 14) and sys.version_info < (3, 15)
    checks.append(
        DoctorCheckItem(
            check_id="python_version",
            label="Python Runtime",
            status="PASS" if py_ok else "FAIL",
            detail=f"Python {py_ver} (requires >=3.14,<3.15).",
            blocking=True,
        )
    )

    # SQLite WAL + foreign keys check (reuse live store when supplied to avoid re-running _init_schema)
    try:
        if store is not None:
            ro_con = store._ro_connect()
            mode = ro_con.execute("PRAGMA journal_mode").fetchone()
            fk = ro_con.execute("PRAGMA foreign_keys").fetchone()
        else:
            data_dir.mkdir(parents=True, exist_ok=True)
            temp_store = GovernanceStore(data_dir)
            try:
                con = temp_store._connect()
                try:
                    mode = con.execute("PRAGMA journal_mode").fetchone()
                    fk = con.execute("PRAGMA foreign_keys").fetchone()
                finally:
                    con.close()
            finally:
                temp_store.close()
        checks.append(
            DoctorCheckItem(
                check_id="sqlite_store",
                label="SQLite Governance Store",
                status="PASS",
                detail=(
                    f"cantir_v2.db ready (journal_mode={mode[0] if mode else 'unknown'}, "
                    f"foreign_keys={'ON' if fk and fk[0] == 1 else 'OFF'})."
                ),
                blocking=True,
            )
        )
    except Exception as exc:
        checks.append(
            DoctorCheckItem(
                check_id="sqlite_store",
                label="SQLite Governance Store",
                status="FAIL",
                detail=f"SQLite initialization failed: {exc}",
                blocking=True,
            )
        )

    # DuckDB readiness check (cached immutable version string unless refresh=True)
    try:
        ver_str = None if refresh else _doctor_duckdb_version_cache
        if ver_str is None:
            con = duckdb.connect(":memory:")
            try:
                ver_row = con.execute("SELECT version()").fetchone()
            finally:
                con.close()
            ver_str = str(ver_row[0]) if ver_row else str(duckdb.__version__)
            _doctor_duckdb_version_cache = ver_str
        checks.append(
            DoctorCheckItem(
                check_id="duckdb_engine",
                label="DuckDB Analytics Engine",
                status="PASS",
                detail=f"DuckDB {ver_str} ready (read-only Silver materialized table engine).",
                blocking=True,
            )
        )
    except Exception as exc:
        checks.append(
            DoctorCheckItem(
                check_id="duckdb_engine",
                label="DuckDB Analytics Engine",
                status="FAIL",
                detail=f"DuckDB check failed: {exc}",
                blocking=True,
            )
        )

    # Official Python MCP SDK check
    try:
        from mcp.server.mcpserver import MCPServer
        from mcp.server.streamable_http_manager import StreamableHTTPSessionManager

        _ = (MCPServer, StreamableHTTPSessionManager)
        checks.append(
            DoctorCheckItem(
                check_id="mcp_sdk",
                label="Python MCP Gateway SDK",
                status="PASS",
                detail="mcp.server.mcpserver.MCPServer & StreamableHTTPSessionManager ready.",
                blocking=True,
            )
        )
    except Exception as exc:
        checks.append(
            DoctorCheckItem(
                check_id="mcp_sdk",
                label="Python MCP Gateway SDK",
                status="FAIL",
                detail=f"MCP SDK unavailable: {exc}",
                blocking=True,
            )
        )

    # DeepSeek Harness bundled dsh binary + declarative Lockdown Patch check (memoized by binary+skill+patch digest)
    resolved_skills = skill_dir or default_skill_directory()
    cache_key = _compute_doctor_lockdown_cache_key(resolved_skills)
    cached_binary: tuple[bool, str, bool, str] | None = None
    if not refresh:
        with _doctor_cache_lock:
            cached_binary = _doctor_binary_cache.get(cache_key)
    if cached_binary is not None:
        dsh_ok, dsh_detail, web_ok, web_detail = cached_binary
    else:
        dsh_ok, dsh_detail = verify_dsh_lockdown_with_binary(resolved_skills)
        web_ok, web_detail = verify_dsh_web_lockdown_with_binary(resolved_skills)
        with _doctor_cache_lock:
            _doctor_binary_cache[cache_key] = (dsh_ok, dsh_detail, web_ok, web_detail)
    checks.append(
        DoctorCheckItem(
            check_id="dsh_lockdown",
            label="DeepSeek Harness (dsh) & Lockdown Patch",
            status="PASS" if dsh_ok else "FAIL",
            detail=dsh_detail,
            blocking=True,
        )
    )
    checks.append(
        DoctorCheckItem(
            check_id="dsh_web_lockdown",
            label="DeepSeek Harness Web Profile Lockdown",
            status="PASS" if web_ok else "FAIL",
            detail=web_detail,
            blocking=True,
        )
    )

    # Local BU skill check (DE + DA + DS bundles)
    missing_skills = [
        name
        for name in REQUIRED_LOCAL_SKILL_BUNDLES
        if not (resolved_skills / name / "SKILL.md").is_file()
    ]
    checks.append(
        DoctorCheckItem(
            check_id="local_skills",
            label="BU-Scoped DE/DA/DS Skill Bundles",
            status="PASS" if not missing_skills else "FAIL",
            detail=(
                f"Verified {len(REQUIRED_LOCAL_SKILL_BUNDLES)} local skill bundles "
                f"({', '.join(REQUIRED_LOCAL_SKILL_BUNDLES)}; host skill discovery disabled)."
                if not missing_skills
                else f"Missing required local skill bundle(s): {', '.join(missing_skills)}"
            ),
            blocking=True,
        )
    )

    # Model credentials status (non-blocking: deterministic_local works offline without key)
    key_ok, key_source = _detect_api_key_source()
    checks.append(
        DoctorCheckItem(
            check_id="model_credentials",
            label="Live Model Credentials (Optional for Deterministic Mode)",
            status="PASS" if key_ok else "WARN",
            detail=(
                f"API credential configured via {key_source} (live dsh_live execution enabled)."
                if key_ok
                else f"No live API key ({key_source}); deterministic_local execution ready without cloud key."
            ),
            blocking=False,
        )
    )

    # Frontend build status (non-blocking during backend-only dev)
    dist_dir = static_dir or static_directory()
    index_html = dist_dir / "index.html"
    checks.append(
        DoctorCheckItem(
            check_id="workbench_assets",
            label="Cantir Workbench Static Assets",
            status="PASS" if index_html.is_file() else "WARN",
            detail=(
                f"Static SPA bundle present in {dist_dir}."
                if index_html.is_file()
                else f"Static SPA not built yet at {dist_dir}; run npm run build in web/."
            ),
            blocking=False,
        )
    )

    overall_ok = all(item.status != "FAIL" for item in checks if item.blocking)
    return DoctorReport(
        ok=overall_ok,
        app_name="Cantir (ContextOx v2)",
        version=__version__,
        python_version=py_ver,
        bind_host=LOOPBACK_HOST,
        data_dir=str(data_dir),
        checks=checks,
        generated_at=utc_now_rfc3339(),
    )


def _error_json(status_code: int, code: str, message: str, detail: dict[str, Any] | None = None) -> JSONResponse:
    payload = ErrorResponse(
        code=code,
        message=message,
        detail=detail,
        request_id=f"req_{uuid4().hex[:12]}",
    )
    return JSONResponse(status_code=status_code, content=payload.model_dump())


def create_app(
    *,
    data_dir: Path | str | None = None,
    port: int = 8765,
    static_dir: Path | str | None = None,
    skill_dir: Path | str | None = None,
    dsh_web_pool: DshWebPool | None = None,
    default_model: str = DEFAULT_WEB_MODEL,
    reasoning_effort: str = DEFAULT_WEB_REASONING_EFFORT,
) -> FastAPI:
    """Create the Cantir v2 FastAPI application with mounted loopback MCP Gateway."""
    resolved_data_dir = Path(data_dir).expanduser().resolve() if data_dir else data_directory().resolve()
    resolved_static_dir = Path(static_dir).expanduser().resolve() if static_dir else static_directory().resolve()
    resolved_skill_dir = Path(skill_dir).expanduser().resolve() if skill_dir else default_skill_directory().resolve()

    store = GovernanceStore(resolved_data_dir)
    events = EventBroker(store)

    def _publish_policy_receipt(receipt: PolicyAuditReceipt) -> None:
        events.publish(
            workspace_id=receipt.workspace_id,
            event_type="policy_audit_receipt",
            bu_id=receipt.bu_id,
            phase="pep_audit",
            title=f"PEP {receipt.decision.upper()} · {receipt.tool_name} ({receipt.target_resource})",
            detail=receipt.detail or f"{receipt.reason_code} ({receipt.requested_tier})",
            payload={
                "receipt_id": receipt.receipt_id,
                "decision": receipt.decision,
                "reason_code": receipt.reason_code,
                "requested_tier": receipt.requested_tier,
                "tool_name": receipt.tool_name,
                "target_resource": receipt.target_resource,
            },
        )

    policy = PolicyEngine(store, on_receipt=_publish_policy_receipt)
    decision_store = DecisionStateStore(resolved_data_dir)
    harness_pool = DshHarnessPool(
        store=store,
        policy=policy,
        events=events,
        mcp_base_url=f"http://{LOOPBACK_HOST}:{port}",
        skill_dir=resolved_skill_dir,
        api_key_provider=_safe_provider_key,
    )
    mcp_gateway = McpGateway(
        store=store,
        policy=policy,
        events=events,
        decision_store=decision_store,
    )
    bootstrap_lock = threading.Lock()
    doctor_cache: dict[str, bool | None] = {"ok": None}
    decision_analytics_lock = threading.Lock()
    decision_analytics_cache: dict[
        tuple[str, str, str], tuple[DecisionWaterfallPayload, DecisionScenariosPayload]
    ] = {}

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with mcp_gateway.lifespan():
            try:
                yield
            finally:
                if app.state.dsh_web_pool is not None:
                    app.state.dsh_web_pool.shutdown_all()
                harness_pool.close()
                store.close()

    app = FastAPI(
        title="Cantir — Cross-BU Federated Coordination Harness API",
        version=__version__,
        description=(
            "Local-first Cross-BU Federated Coordination Harness (ContextOx v2) enforcing "
            "4-tier data boundaries, Zone 1 read-only physical cleansing, Dual-BU cryptographic "
            "adjudication, and loopback MCP PEP isolation."
        ),
        lifespan=lifespan,
    )
    app.state.store = store
    app.state.policy = policy
    app.state.decision_store = decision_store
    app.state.events = events
    app.state.harness_pool = harness_pool
    app.state.dsh_web_pool = dsh_web_pool
    app.state.mcp_gateway = mcp_gateway
    app.state.data_dir = resolved_data_dir
    app.state.static_dir = resolved_static_dir
    app.state.skill_dir = resolved_skill_dir
    app.state.default_model = default_model
    app.state.reasoning_effort = reasoning_effort
    app.state.front_port = port
    # Compatibility binding for `local_settings.py`
    app.state.path2_runtime = harness_pool

    def ensure_default_workspace(*, auto_seed: bool = True) -> Workspace:
        """Idempotently ensure a default workspace exists (and optionally seeds the 505,600-row dataset)."""
        with bootstrap_lock:
            existing = store.list_workspaces()
            if existing:
                ws = existing[0]
            else:
                ws = store.create_workspace(
                    name=DEFAULT_BOOTSTRAP_WORKSPACE_NAME,
                    description=(
                        "Cross-BU Federated DE Alignment & Governance workspace for "
                        "Qinglan Outdoor (2026-10 Revenue Bridge & Marketing ROI)."
                    ),
                    enterprise_name="Qinglan Outdoor (青岚轻户外)",
                )
                events.publish(
                    workspace_id=ws.workspace_id,
                    event_type="workspace_created",
                    phase="setup",
                    title=f"Workspace {ws.name} initialized",
                    detail="Created isolated fin_bu, ecom_bu, and federation_mediator scopes.",
                    payload={"workspace_id": ws.workspace_id},
                )
            if auto_seed and not ws.seeded:
                dataset_dir = store.workspace_dataset_dir(ws.workspace_id)
                manifest = seed_finance_ecom_v2(dataset_dir, seed=42)
                ws = store.register_seed_manifest(ws.workspace_id, dataset_dir, manifest)
                events.publish(
                    workspace_id=ws.workspace_id,
                    event_type="dataset_seeded",
                    phase="zone0_seed",
                    title=f"Seeded {manifest.total_rows:,} dirty rows across {manifest.table_count} tables",
                    detail=f"Deterministic Zone 0 Parquet/CSV manifest sha256={manifest.manifest_sha256[:12]}…",
                    payload={
                        "total_rows": manifest.total_rows,
                        "table_count": manifest.table_count,
                        "manifest_sha256": manifest.manifest_sha256,
                    },
                )
            if auto_seed and ws.seeded and ws.dataset_dir:
                bu_compiled = {b.bu_id: b.silver_compiled for b in ws.business_units}
                if not (bu_compiled.get("ecom_bu") and bu_compiled.get("fin_bu")):
                    dataset_dir = Path(ws.dataset_dir)
                    analytics_db = store.workspace_analytics_db(ws.workspace_id)
                    for bu_id in ("ecom_bu", "fin_bu"):
                        if bu_compiled.get(bu_id):
                            continue
                        spec = propose_cleansing_plan(dataset_dir, bu_id)  # type: ignore[arg-type]
                        plan_rec = store.save_cleansing_plan(ws.workspace_id, spec)
                        compiled_resp = store.mark_cleansing_plan_compiled(
                            workspace_id=ws.workspace_id,
                            plan_id=plan_rec.plan_id,
                            bu_id=bu_id,  # type: ignore[arg-type]
                            plan_sha256=plan_rec.plan_sha256,
                            approved_by="bootstrap_baseline",
                            expected_version=plan_rec.version,
                            compile_fn=lambda s, _bu=bu_id: compile_silver_views(
                                dataset_dir, _bu, s, analytics_db  # type: ignore[arg-type]
                            ),
                        )
                        events.publish(
                            workspace_id=ws.workspace_id,
                            bu_id=bu_id,  # type: ignore[arg-type]
                            event_type="silver_views_compiled",
                            phase="zone1_cleansing",
                            title=f"{bu_id}: auto-compiled baseline {compiled_resp.compiled.schema_name} tables",
                            detail=(
                                f"Materialized baseline read-only Silver tables "
                                f"(quarantined {compiled_resp.compiled.quarantine_row_count:,} dirty rows)."
                            ),
                            payload={
                                "plan_id": plan_rec.plan_id,
                                "plan_sha256": compiled_resp.plan.plan_sha256,
                                "schema_name": compiled_resp.compiled.schema_name,
                                "idempotent_replay": compiled_resp.idempotent_replay,
                            },
                        )
                    ws = store.get_workspace(ws.workspace_id)
            return ws

    app.state.ensure_default_workspace = ensure_default_workspace

    # Mount local macOS Keychain settings boundary cleanly
    install_settings_routes(app, agent_profile="v2-federated")

    # Mount 3 loopback MCP Gateway endpoints (`/mcp/bu-finance`, `/mcp/bu-ecommerce`, `/mcp/federation-mediator`)
    mcp_gateway.mount_on_fastapi(app)

    # -----------------------------------------------------------------------
    # Structured Fail-Closed Exception Handlers
    # -----------------------------------------------------------------------

    @app.exception_handler(StoreNotFoundError)
    async def _handle_not_found(_req: Request, exc: StoreNotFoundError) -> JSONResponse:
        return _error_json(404, exc.code, exc.message)

    @app.exception_handler(StoreConflictError)
    async def _handle_conflict(_req: Request, exc: StoreConflictError) -> JSONResponse:
        return _error_json(409, exc.code, exc.message)

    @app.exception_handler(StoreValidationError)
    async def _handle_validation(_req: Request, exc: StoreValidationError) -> JSONResponse:
        return _error_json(400, exc.code, exc.message)

    @app.exception_handler(StorePermissionError)
    async def _handle_store_permission(_req: Request, exc: StorePermissionError) -> JSONResponse:
        return _error_json(403, exc.code, exc.message)

    @app.exception_handler(AnalyticsError)
    async def _handle_analytics_error(_req: Request, exc: AnalyticsError) -> JSONResponse:
        return _error_json(exc.http_status, exc.code, exc.message, detail=exc.details or None)

    @app.exception_handler(AdapterSecurityError)
    async def _handle_adapter_security(_req: Request, exc: AdapterSecurityError) -> JSONResponse:
        return _error_json(403, exc.code, exc.message)

    @app.exception_handler(PolicyTokenError)
    async def _handle_token_err(_req: Request, exc: PolicyTokenError) -> JSONResponse:
        return _error_json(exc.http_status, exc.code, exc.message)

    @app.exception_handler(PolicyDeniedError)
    async def _handle_policy_denied(_req: Request, exc: PolicyDeniedError) -> JSONResponse:
        return _error_json(
            exc.http_status,
            exc.receipt.reason_code,
            exc.receipt.detail,
            detail={"audit_receipt_id": exc.receipt.receipt_id},
        )

    @app.exception_handler(HTTPException)
    async def _handle_http_exc(_req: Request, exc: HTTPException) -> JSONResponse:
        msg = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return _error_json(exc.status_code, f"http_{exc.status_code}", msg)

    error_responses: dict[int | str, dict[str, Any]] = {
        400: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    }

    # -----------------------------------------------------------------------
    # Health, Doctor & Non-Secret Model Settings
    # -----------------------------------------------------------------------

    @app.get("/api/health", response_model=HealthResponse, tags=["system"])
    def get_health() -> HealthResponse:
        key_ok, _ = _detect_api_key_source()
        return HealthResponse(
            ok=True,
            service="cantir-v2",
            brand="Cantir",
            version=__version__,
            bind_host=LOOPBACK_HOST,
            data_dir=str(resolved_data_dir),
            live_model_configured=key_ok,
            timestamp=utc_now_rfc3339(),
        )

    @app.get("/api/doctor", response_model=DoctorReport, tags=["system"])
    def get_doctor(refresh: bool = Query(default=False)) -> DoctorReport:
        report = build_doctor_report(
            data_dir=resolved_data_dir,
            static_dir=resolved_static_dir,
            skill_dir=resolved_skill_dir,
            store=store,
            refresh=refresh,
        )
        doctor_cache["ok"] = report.ok
        return report

    @app.get(
        "/api/cantir/bootstrap",
        response_model=CantirBootstrapResponse,
        tags=["system"],
    )
    def get_cantir_bootstrap(
        auto_seed: bool = Query(default=True),
    ) -> CantirBootstrapResponse:
        ws = ensure_default_workspace(auto_seed=auto_seed)
        if doctor_cache["ok"] is None:
            doctor_cache["ok"] = build_doctor_report(
                data_dir=resolved_data_dir,
                static_dir=resolved_static_dir,
                skill_dir=resolved_skill_dir,
                store=store,
            ).ok
        pool: DshWebPool | None = app.state.dsh_web_pool
        if pool is not None:
            raw_instances = (
                pool.status_for_workspace(ws.workspace_id, include_rss=True)
                if isinstance(pool, DshWebPool)
                else pool.status_for_workspace(ws.workspace_id)
            )
            eff_model = pool.default_model
            eff_effort = pool.reasoning_effort
        else:
            raw_instances = [
                {
                    "workspace_id": ws.workspace_id,
                    "bu_id": bu_id,
                    "bu_slug": slug,
                    "mcp_scope": BU_TO_MCP_SCOPE[bu_id],
                    "status": "stopped",
                    "pid": None,
                    "port": None,
                    "rss_mb": None,
                    "public_url": f"http://{LOOPBACK_HOST}:{app.state.front_port}/bu/{slug}/",
                    "path_prefix": f"/bu/{slug}/",
                }
                for slug, bu_id in SLUG_TO_BU_ID.items()
            ]
            eff_model = app.state.default_model
            eff_effort = app.state.reasoning_effort

        bu_compiled = {b.bu_id: b.silver_compiled for b in ws.business_units}
        silver_ready = bool(bu_compiled.get("ecom_bu") and bu_compiled.get("fin_bu"))
        key_ok, key_source = _detect_api_key_source()
        return CantirBootstrapResponse(
            workspace_id=ws.workspace_id,
            workspace_name=ws.name,
            enterprise_name=ws.enterprise_name,
            seeded=ws.seeded,
            silver_ready=silver_ready,
            total_rows=ws.total_rows,
            table_count=ws.table_count,
            bu_instances=[DshWebInstanceStatus(**item) for item in raw_instances],
            doctor_ok=bool(doctor_cache["ok"]),
            lockdown_summary=LockdownSummary(
                profile="web",
                telemetry_disabled=True,
                session_log_deepseek_disabled=True,
                otel_disabled=True,
                coding_tools_disabled=True,
                disabled_plugin_count=len(WEB_LOCKDOWN_DISABLED_PLUGINS),
                skill_isolation_enforced=True,
                mcp_env_bound=True,
            ),
            default_model=eff_model,
            reasoning_effort=eff_effort,
            api_key_configured=key_ok,
            api_key_source=key_source,
        )

    @app.get("/api/settings", response_model=ModelSettingsResponse, tags=["settings"])
    def get_settings() -> ModelSettingsResponse:
        raw = store.get_model_settings_raw()
        key_ok, key_source = _detect_api_key_source()
        return ModelSettingsResponse(
            provider=raw["provider"],
            model=raw["model"],
            base_url=raw.get("base_url"),
            api_key_configured=key_ok,
            api_key_source=key_source,  # type: ignore[arg-type]
            default_execution_mode=raw["default_execution_mode"],
            dsh_live_ready=key_ok,
            lockdown_verified=True,
            telemetry_disabled=True,
        )

    @app.put(
        "/api/settings",
        response_model=ModelSettingsResponse,
        responses=error_responses,
        tags=["settings"],
    )
    def update_settings(payload: ModelSettingsUpdateRequest) -> ModelSettingsResponse:
        raw = store.update_model_settings_raw(
            provider=payload.provider,
            model=payload.model,
            base_url=payload.base_url,
            update_base_url=("base_url" in payload.model_fields_set),
            default_execution_mode=payload.default_execution_mode,
        )
        key_ok, key_source = _detect_api_key_source()
        return ModelSettingsResponse(
            provider=raw["provider"],
            model=raw["model"],
            base_url=raw.get("base_url"),
            api_key_configured=key_ok,
            api_key_source=key_source,  # type: ignore[arg-type]
            default_execution_mode=raw["default_execution_mode"],
            dsh_live_ready=key_ok,
            lockdown_verified=True,
            telemetry_disabled=True,
        )

    # -----------------------------------------------------------------------
    # Workspaces, Dataset Seeding & BU-Scoped Source Catalog
    # -----------------------------------------------------------------------

    @app.get("/api/workspaces", response_model=WorkspaceListResponse, tags=["workspaces"])
    def list_workspaces() -> WorkspaceListResponse:
        return WorkspaceListResponse(workspaces=store.list_workspaces())

    @app.post(
        "/api/workspaces",
        response_model=Workspace,
        status_code=201,
        responses=error_responses,
        tags=["workspaces"],
    )
    def create_workspace(payload: WorkspaceCreateRequest) -> Workspace:
        ws = store.create_workspace(
            name=payload.name,
            description=payload.description,
            enterprise_name=payload.enterprise_name,
        )
        events.publish(
            workspace_id=ws.workspace_id,
            event_type="workspace_created",
            phase="setup",
            title=f"Workspace {ws.name} initialized",
            detail="Created isolated fin_bu, ecom_bu, and federation_mediator scopes.",
            payload={"workspace_id": ws.workspace_id},
        )
        return ws

    @app.get(
        "/api/workspaces/{ws_id}",
        response_model=Workspace,
        responses=error_responses,
        tags=["workspaces"],
    )
    def get_workspace(ws_id: str) -> Workspace:
        return store.get_workspace(ws_id)

    @app.post(
        "/api/workspaces/{ws_id}/seed",
        response_model=SeedWorkspaceResponse,
        responses=error_responses,
        tags=["workspaces"],
    )
    def seed_workspace(
        ws_id: str,
        payload: SeedWorkspaceRequest | None = None,
    ) -> SeedWorkspaceResponse:
        req = payload or SeedWorkspaceRequest()
        store.get_workspace(ws_id)  # Validate workspace exists
        dataset_dir = store.workspace_dataset_dir(ws_id)
        manifest = seed_finance_ecom_v2(dataset_dir, seed=req.seed)
        ws = store.register_seed_manifest(ws_id, dataset_dir, manifest)
        sources = store.annotate_sources_for_bu(ws_id, "fin_bu")
        events.publish(
            workspace_id=ws_id,
            event_type="dataset_seeded",
            phase="zone0_seed",
            title=f"Seeded {manifest.total_rows:,} dirty rows across {manifest.table_count} tables",
            detail=f"Deterministic Zone 0 Parquet/CSV manifest sha256={manifest.manifest_sha256[:12]}…",
            payload={
                "total_rows": manifest.total_rows,
                "table_count": manifest.table_count,
                "manifest_sha256": manifest.manifest_sha256,
            },
        )
        return SeedWorkspaceResponse(workspace=ws, manifest=manifest, sources=sources)

    @app.get(
        "/api/workspaces/{ws_id}/sources",
        response_model=SourceListResponse,
        responses=error_responses,
        tags=["sources"],
    )
    def list_sources(
        ws_id: str,
        actor_bu: BuId = Query(default="fin_bu"),
        actor_role: str = Query(default="bu_analyst"),
    ) -> SourceListResponse:
        active_grants = {
            g.target_resource
            for g in store.list_active_grants(ws_id, grantee_bu=actor_bu)
        }
        active_org_grants = {
            g.target_table
            for g in store.list_org_grants(ws_id, grantee_bu=actor_bu, active_only=True)
        }
        sources = store.annotate_sources_for_bu(
            ws_id,
            actor_bu,
            active_grant_resources=active_grants,
            actor_role=actor_role,
            active_org_grant_resources=active_org_grants,
        )
        return SourceListResponse(
            workspace_id=ws_id,
            actor_bu=actor_bu,
            actor_role=actor_role,
            sources=sources,
        )

    # -----------------------------------------------------------------------
    # 6-Step Knowledge Base Construction Pipeline APIs
    # -----------------------------------------------------------------------

    def _validate_readonly_db_connection(
        payload: DbConnectionCreateRequest,
    ) -> tuple[int | None, DbConnectionStatus, str, str]:
        """Bounded read-only healthcheck / dry validation (never persists passwords or mutates DB)."""
        if not payload.readonly_mode:
            raise StoreValidationError(
                "readonly_mode_required",
                "仅允许只读模式（readonly_mode=true）连接数据源，严禁修改源库。",
            )

        host_clean = payload.host.strip()
        db_clean = payload.database.strip()
        if ".." in db_clean or "\x00" in db_clean or "\x00" in host_clean:
            raise StoreValidationError(
                "invalid_connection_target",
                "数据库连接参数包含非法路径字符，已拒绝接入。",
            )

        if payload.adapter_kind == "duckdb_local":
            if db_clean == ":memory:":
                con = duckdb.connect(":memory:")
                try:
                    ver = con.execute("SELECT version()").fetchone()
                finally:
                    con.close()
                ver_s = ver[0] if ver else duckdb.__version__
                return (
                    None,
                    "connected",
                    "只读引擎已连通",
                    f"本地 DuckDB 只读引擎验证通过（{ver_s}，严格只读模式，零源库写入）。",
                )
            # Only allow paths bounded under data_dir or logical database identifiers (never arbitrary host files)
            if "/" in db_clean or "\\" in db_clean:
                candidate = Path(db_clean).expanduser().resolve()
                if resolved_data_dir not in candidate.parents and candidate != resolved_data_dir:
                    raise StoreValidationError(
                        "duckdb_path_outside_workspace",
                        "本地 DuckDB 仅允许连接工作区数据目录内的只读文件或逻辑库名，禁止越界访问宿主机路径。",
                    )
            return (
                None,
                "connected",
                "本地只读库已就绪",
                f"已登记本地 DuckDB 只读库 `{db_clean}`（仅只读查询，源库零修改）。",
            )

        default_port = 8123 if payload.adapter_kind == "clickhouse_http" else 5432
        eff_port = payload.port if payload.port is not None else default_port
        adapter_label = "ClickHouse HTTP" if payload.adapter_kind == "clickhouse_http" else "PostgreSQL"

        if host_clean in ("127.0.0.1", "localhost"):
            try:
                with socket.create_connection(("127.0.0.1", eff_port), timeout=0.4):
                    return (
                        eff_port,
                        "connected",
                        "本地只读端口已连通",
                        f"{adapter_label} 只读探测通过（127.0.0.1:{eff_port}/{db_clean}，已锁定只读模式，未保存密码）。",
                    )
            except OSError:
                return (
                    eff_port,
                    "configured_readonly",
                    "已通过只读校验（待机）",
                    f"已通过 {adapter_label} 只读参数校验并登记（127.0.0.1:{eff_port}/{db_clean} 当前未监听，密码不落盘）。",
                )

        return (
            eff_port,
            "configured_readonly",
            "已登记只读配置",
            f"已通过 {adapter_label} 只读连接安全校验并登记（{host_clean}:{eff_port}/{db_clean}；本地离线模式不向外网写入，密码不落盘）。",
        )

    @app.post(
        "/api/workspaces/{ws_id}/uploads",
        response_model=UploadedFileRecord,
        status_code=201,
        responses=error_responses,
        tags=["kb-pipeline"],
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    "application/json": {
                        "schema": UploadFileJsonRequest.model_json_schema(),
                    },
                    "multipart/form-data": {
                        "schema": {
                            "type": "object",
                            "required": ["file"],
                            "properties": {
                                "file": {"type": "string", "format": "binary"},
                                "bu_id": {"type": "string", "default": "ecom_bu"},
                                "kind": {"type": "string", "default": "auto"},
                                "description": {"type": "string", "default": ""},
                            },
                        }
                    },
                },
            }
        },
    )
    async def upload_workspace_file(ws_id: str, request: Request) -> UploadedFileRecord:
        store.get_workspace(ws_id)
        content_type = (request.headers.get("content-type") or "").lower()

        if "multipart/form-data" in content_type:
            form = await request.form()
            try:
                up_file = form.get("file")
                if up_file is None or not hasattr(up_file, "read"):
                    raise StoreValidationError("missing_upload_file", "multipart 上传缺少 file 字段。")
                filename = str(getattr(up_file, "filename", "") or "")
                raw_bytes = await up_file.read(MAX_UPLOAD_BYTES + 1)
                if len(raw_bytes) > MAX_UPLOAD_BYTES:
                    raise StoreValidationError("upload_too_large", "上传文件超过 10 MiB 上限。")
                bu_id_raw = str(form.get("bu_id") or "ecom_bu")
                if bu_id_raw not in ("fin_bu", "ecom_bu", "federation_mediator"):
                    raise StoreValidationError("invalid_bu_id", f"无效的部门标识：{bu_id_raw!r}")
                kind_raw = str(form.get("kind") or "auto")
                desc_raw = str(form.get("description") or "")
                tier_raw = str(form.get("access_tier") or "SHARED_CONTRACT")
                if tier_raw not in (
                    "PRIVATE_NEVER_CROSS",
                    "ELEVATION_GATED",
                    "BOUNDARY_AGGREGATE",
                    "SHARED_CONTRACT",
                ):
                    raise StoreValidationError("invalid_access_tier", f"无效的权限分级：{tier_raw!r}")
            finally:
                await form.close()
            record = store.save_uploaded_file(
                workspace_id=ws_id,
                filename=filename,
                raw_bytes=raw_bytes,
                bu_id=bu_id_raw,  # type: ignore[arg-type]
                kind=kind_raw,
                description=desc_raw,
                access_tier=tier_raw,  # type: ignore[arg-type]
            )
        else:
            try:
                raw_json = await request.json()
            except Exception as exc:
                raise StoreValidationError("invalid_json_body", "上传请求体必须是合法 JSON 或 multipart 表单。") from exc
            try:
                req = UploadFileJsonRequest.model_validate(raw_json)
            except ValidationError as exc:
                raise StoreValidationError("invalid_upload_payload", f"上传参数校验失败：{exc.errors()[0].get('msg', 'invalid')}") from exc

            if req.content_base64 is not None:
                b64_text = req.content_base64.strip()
                if "," in b64_text and b64_text.lower().startswith("data:"):
                    b64_text = b64_text.split(",", 1)[1]
                try:
                    raw_bytes = base64.b64decode(b64_text, validate=True)
                except Exception as exc:
                    raise StoreValidationError("invalid_base64_upload", "Base64 文件内容解码失败。") from exc
            elif req.content_text is not None:
                raw_bytes = req.content_text.encode("utf-8")
            else:
                raise StoreValidationError(
                    "missing_upload_content",
                    "请提供 content_text 或 content_base64 文件内容。",
                )

            record = store.save_uploaded_file(
                workspace_id=ws_id,
                filename=req.filename,
                raw_bytes=raw_bytes,
                bu_id=req.bu_id,
                kind=req.kind,
                description=req.description,
                access_tier=req.access_tier,
            )

        events.publish(
            workspace_id=ws_id,
            bu_id=record.bu_id,
            event_type="kb_source_uploaded",
            phase="kb_ingest",
            title=f"已上传知识文件：{record.filename}",
            detail=f"格式 {record.kind.upper()} · {record.row_count:,} 行 / {record.column_count} 列 · 映射表名 {record.table_name}",
            payload={
                "upload_id": record.upload_id,
                "filename": record.filename,
                "table_name": record.table_name,
                "kind": record.kind,
                "row_count": record.row_count,
                "sha256": record.sha256,
            },
        )
        events.publish(
            workspace_id=ws_id,
            bu_id=record.bu_id,
            event_type="kb_catalog_updated",
            phase="kb_catalog",
            title=f"知识库待治理收件箱已新增文件：{record.filename}",
            detail=f"类型 {record.kind.upper()} · {record.byte_size:,} 字节",
            payload={
                "action": "upload_created",
                "upload_id": record.upload_id,
                "filename": record.filename,
                "kind": record.kind,
                "emitted_at": utc_now_rfc3339(),
            },
        )
        return record

    @app.get(
        "/api/workspaces/{ws_id}/connections",
        response_model=DbConnectionListResponse,
        responses=error_responses,
        tags=["kb-pipeline"],
    )
    def list_db_connections(ws_id: str) -> DbConnectionListResponse:
        return DbConnectionListResponse(
            workspace_id=ws_id,
            connections=store.list_db_connections(ws_id),
        )

    @app.post(
        "/api/workspaces/{ws_id}/connections",
        response_model=DbConnectionRecord,
        status_code=201,
        responses=error_responses,
        tags=["kb-pipeline"],
    )
    def create_db_connection(
        ws_id: str,
        payload: DbConnectionCreateRequest,
    ) -> DbConnectionRecord:
        store.get_workspace(ws_id)
        eff_port, status, status_zh, health_msg_zh = _validate_readonly_db_connection(payload)
        record = store.create_db_connection(
            workspace_id=ws_id,
            name=payload.name,
            adapter_kind=payload.adapter_kind,
            bu_id=payload.bu_id,
            host=payload.host,
            port=eff_port,
            database=payload.database,
            username=payload.username,
            readonly_mode=payload.readonly_mode,
            status=status,
            status_zh=status_zh,
            health_message_zh=health_msg_zh,
        )
        events.publish(
            workspace_id=ws_id,
            bu_id=record.bu_id,
            event_type="kb_connection_added",
            phase="kb_ingest",
            title=f"已登记只读数据库：{record.name}（{record.adapter_kind}）",
            detail=record.health_message_zh,
            payload={
                "connection_id": record.connection_id,
                "adapter_kind": record.adapter_kind,
                "database": record.database,
                "status": record.status,
            },
        )
        return record

    @app.get(
        "/api/workspaces/{ws_id}/sources/{table_name}/preview",
        response_model=SourcePreviewResponse,
        responses={
            400: {"model": ErrorResponse},
            403: {"model": PreviewDeniedResponse},
            404: {"model": ErrorResponse},
            409: {"model": ErrorResponse},
        },
        tags=["kb-pipeline"],
    )
    def preview_source_sample(
        ws_id: str,
        table_name: str,
        actor_bu: BuId = Query(default="ecom_bu"),
        stage: PreviewStage = Query(default="raw"),
        limit: int = Query(default=10, ge=1, le=20),
        actor_role: str = Query(default="bu_analyst"),
    ) -> Any:
        is_super_admin = actor_role == "super_admin"
        if not is_super_admin and stage == "raw":
            store.get_workspace(ws_id)
            elev = policy.check_org_elevation_preview(
                workspace_id=ws_id,
                actor_bu=actor_bu,
                actor_role=actor_role,
                table_name=table_name,
            )
            if elev is not None:
                _grant, receipt, resolved_owner, _sha = elev
                upload = store.get_uploaded_file(ws_id, table_name)
                if upload is not None:
                    total_rows, cols, rows, highlights = store.read_uploaded_file_preview(
                        ws_id, upload, limit=limit, elevation_mask=True
                    )
                    return SourcePreviewResponse(
                        workspace_id=ws_id,
                        table_name=upload.table_name,
                        stage="raw",
                        actor_bu=actor_bu,
                        owner_bu=upload.bu_id,
                        access_tier=upload.access_tier,
                        silver_view_name=None,
                        total_rows=total_rows,
                        columns=cols,
                        rows=rows,
                        dirty_highlights=highlights,
                        receipt_id=receipt.receipt_id,
                    )
                total_rows, cols, rows, highlights = store.read_raw_source_preview_rows(
                    ws_id, table_name, limit=limit, elevation_mask=True
                )
                return SourcePreviewResponse(
                    workspace_id=ws_id,
                    table_name=table_name,
                    stage="raw",
                    actor_bu=actor_bu,
                    owner_bu=resolved_owner,
                    access_tier="ELEVATION_GATED",
                    silver_view_name=None,
                    total_rows=total_rows,
                    columns=cols,
                    rows=rows,
                    dirty_highlights=highlights,
                    receipt_id=receipt.receipt_id,
                )

        preview, denied = execute_pep_guarded_preview(
            store,
            policy,
            workspace_id=ws_id,
            actor_bu=actor_bu,
            table_name=table_name,
            stage=stage,
            limit=limit,
            actor_role=("super_admin" if is_super_admin else None),
            allow_super_admin_workbench_bypass=is_super_admin,
        )
        if denied is not None:
            return JSONResponse(status_code=403, content=denied.model_dump())
        assert preview is not None
        return preview

    @app.get(
        "/api/workspaces/{ws_id}/kb/pipeline",
        response_model=KbPipelineResponse,
        responses=error_responses,
        tags=["kb-pipeline"],
    )
    def get_kb_pipeline(ws_id: str) -> KbPipelineResponse:
        return store.get_kb_pipeline_state(ws_id)

    @app.get(
        "/api/workspaces/{ws_id}/kb/entries",
        response_model=KbEntryListResponse,
        responses=error_responses,
        tags=["kb-pipeline"],
    )
    def list_kb_entries(ws_id: str) -> KbEntryListResponse:
        all_entries = store.list_kb_entries(ws_id)
        return KbEntryListResponse(
            workspace_id=ws_id,
            entries=all_entries,
            active_entries=[e for e in all_entries if e.status == "active"],
            archived_versions=[e for e in all_entries if e.status != "active"],
        )

    def _combined_workspace_revision(ws_id: str) -> int:
        return store.get_workspace_revision(ws_id) + decision_store.get_revision(ws_id)

    @app.get(
        "/api/workspaces/{ws_id}/kb/catalog",
        response_model=KbCatalogResponse,
        responses=error_responses,
        tags=["kb-v2"],
    )
    def get_kb_catalog(
        ws_id: str,
        request: Request,
        response: Response,
        actor_bu: BuId = Query(default="federation_mediator"),
        actor_role: str = Query(default="bu_analyst"),
        library_scope: KbLibraryScopeFilter = Query(default="all"),
        include_content: bool = Query(default=True),
    ) -> Any:
        rev = _combined_workspace_revision(ws_id)
        etag = _make_workspace_etag(
            rev,
            "kb_catalog",
            actor_bu,
            actor_role,
            library_scope,
            "1" if include_content else "0",
        )
        if _if_none_match_hit(request, etag):
            return _not_modified_response(etag, rev)
        catalog = store.get_kb_catalog(
            ws_id,
            actor_bu=actor_bu,
            actor_role=actor_role,
            library_scope=library_scope,
            include_content=include_content,
        )
        response.headers["ETag"] = etag
        response.headers["X-Workspace-Revision"] = str(rev)
        response.headers["Cache-Control"] = "no-cache"
        return catalog

    @app.get(
        "/api/workspaces/{ws_id}/kb/assets/{asset_id}",
        response_model=KbAssetDetailResponse,
        responses=error_responses,
        tags=["kb-v2"],
    )
    def get_kb_asset_detail(
        ws_id: str,
        asset_id: str,
        actor_bu: BuId = Query(default="federation_mediator"),
        actor_role: str = Query(default="bu_analyst"),
    ) -> Any:
        try:
            asset = store.get_kb_asset(
                ws_id,
                asset_id,
                actor_bu=actor_bu,
                actor_role=actor_role,
            )
        except StorePermissionError as exc:
            receipt = store.append_policy_audit_receipt(
                workspace_id=ws_id,
                bu_id=actor_bu,
                actor_role=actor_role,
                tool_name="kb_read_asset",
                target_resource=f"kb_asset:{asset_id}",
                requested_tier="PRIVATE_NEVER_CROSS",
                decision="deny",
                reason_code=exc.code,
                detail=exc.message,
            )
            policy._emit_receipt(receipt)
            return _error_json(
                403,
                exc.code,
                exc.message,
                detail={"audit_receipt_id": receipt.receipt_id},
            )
        receipt = store.append_policy_audit_receipt(
            workspace_id=ws_id,
            bu_id=actor_bu,
            actor_role=actor_role,
            tool_name="kb_read_asset",
            target_resource=f"kb_asset:{asset.asset_id}",
            requested_tier=asset.access_tier,
            decision="allow",
            reason_code="kb_asset_read_allowed",
            detail=f"读取受控知识资产《{asset.title_zh}》（{asset.asset_id} · {asset.version}）。",
        )
        policy._emit_receipt(receipt)
        return KbAssetDetailResponse(asset=asset, receipt_id=receipt.receipt_id)

    @app.post(
        "/api/workspaces/{ws_id}/kb/assets",
        response_model=KbAssetRecord,
        status_code=201,
        responses=error_responses,
        tags=["kb-v2"],
    )
    def create_kb_asset(
        ws_id: str,
        payload: KbAssetCreateRequest,
    ) -> KbAssetRecord:
        record = store.create_kb_asset(
            workspace_id=ws_id,
            title_zh=payload.title_zh,
            asset_kind=payload.asset_kind,
            library_scope=payload.library_scope,
            summary_zh=payload.summary_zh,
            content_md=payload.content_md,
            access_tier=payload.access_tier,
            owner_bu=payload.owner_bu,
            bound_tables=payload.bound_tables,
            bound_fields=payload.bound_fields,
            keywords=payload.keywords,
            mime_type=payload.mime_type,
            media_svg=payload.media_svg,
            source_upload_id=payload.source_upload_id,
        )
        events.publish(
            workspace_id=ws_id,
            bu_id=record.owner_bu,
            event_type="kb_catalog_updated",
            phase="kb_catalog",
            title=f"知识库新增{'业务词典' if record.asset_kind == 'glossary' else '文档/多模态'}资产：{record.title_zh}",
            detail=f"归属库 {record.library_scope} · 已建 SQLite FTS5 BM25 索引",
            payload={
                "action": "asset_created",
                "asset_id": record.asset_id,
                "asset_kind": record.asset_kind,
                "library_scope": record.library_scope,
                "title_zh": record.title_zh,
                "emitted_at": utc_now_rfc3339(),
            },
        )
        return record

    @app.get(
        "/api/workspaces/{ws_id}/kb/search",
        response_model=KbSearchResponse,
        responses=error_responses,
        tags=["kb-v2"],
    )
    def search_kb(
        ws_id: str,
        q: str = Query(default="", max_length=300),
        actor_bu: BuId = Query(default="federation_mediator"),
        actor_role: str = Query(default="bu_analyst"),
        library_scope: KbLibraryScopeFilter = Query(default="all"),
        limit: int = Query(default=10, ge=1, le=50),
    ) -> KbSearchResponse:
        cleaned_q = q.strip()
        hits = store.search_kb_bm25(
            ws_id,
            query=cleaned_q,
            actor_bu=actor_bu,
            actor_role=actor_role,
            library_scope=library_scope,
            limit=limit,
        )
        receipt = store.append_policy_audit_receipt(
            workspace_id=ws_id,
            bu_id=actor_bu,
            actor_role=actor_role,
            tool_name="kb_search_knowledge",
            target_resource=f"kb_search:{library_scope}",
            requested_tier="SHARED_CONTRACT",
            decision="allow",
            reason_code="kb_bm25_search_allowed",
            detail=(
                f"SQLite FTS5 BM25 检索完成（scope={library_scope}，命中 {len(hits)} 条受控资产，"
                "已执行 4 级密级 PEP 过滤）。"
            ),
        )
        policy._emit_receipt(receipt)
        return KbSearchResponse(
            workspace_id=ws_id,
            query=cleaned_q,
            engine="sqlite_fts5_bm25",
            total_hits=len(hits),
            hits=hits,
            receipt_id=receipt.receipt_id,
        )

    @app.get(
        "/api/workspaces/{ws_id}/kb/graph",
        response_model=KbGraphResponse,
        responses=error_responses,
        tags=["kb-v2"],
    )
    def get_kb_graph(
        ws_id: str,
        request: Request,
        response: Response,
        actor_bu: BuId = Query(default="federation_mediator"),
        actor_role: str = Query(default="bu_analyst"),
        library_scope: KbLibraryScopeFilter = Query(default="all"),
        include_fields: bool = Query(default=False),
        expand_node_id: str | None = Query(default=None),
    ) -> Any:
        rev = _combined_workspace_revision(ws_id)
        etag = _make_workspace_etag(
            rev,
            "kb_graph",
            actor_bu,
            actor_role,
            library_scope,
            "1" if include_fields else "0",
            expand_node_id or "",
        )
        if _if_none_match_hit(request, etag):
            return _not_modified_response(etag, rev)
        graph = store.build_kb_graph(
            ws_id,
            actor_bu=actor_bu,
            actor_role=actor_role,
            library_scope=library_scope,
            include_fields=include_fields,
            expand_node_id=expand_node_id,
        )
        response.headers["ETag"] = etag
        response.headers["X-Workspace-Revision"] = str(rev)
        response.headers["Cache-Control"] = "no-cache"
        return graph

    @app.get(
        "/api/workspaces/{ws_id}/kb/entries/{entry_id}/view-data",
        response_model=KbEntryViewDataResponse,
        responses=error_responses,
        tags=["kb-pipeline"],
    )
    def get_kb_entry_view_data(
        ws_id: str,
        entry_id: str,
        actor_bu: BuId = Query(default="federation_mediator"),
        actor_role: str = Query(default="bu_analyst"),
        limit: int = Query(default=20, ge=1, le=50),
    ) -> KbEntryViewDataResponse:
        entry, data_columns, data_rows, lineage, saved_views = store.build_kb_entry_view_data(
            ws_id,
            entry_id,
            actor_bu=actor_bu,
            actor_role=actor_role,
            limit=limit,
        )
        receipt = store.append_policy_audit_receipt(
            workspace_id=ws_id,
            bu_id=actor_bu,
            actor_role=actor_role,
            tool_name="kb_entry_view_data",
            target_resource=f"kb_entry:{entry.entry_id}",
            requested_tier="BOUNDARY_AGGREGATE",
            decision=("redact" if actor_role == "super_admin" else "allow"),
            reason_code="kb_entry_view_data_allowed",
            detail=(
                f"读取企业知识库「{entry.title_zh}」多视图实时数据与血缘图"
                f"（返回 {len(data_rows)} 行，已执行 PII 剥离与 k≥10 匿名保护）。"
            ),
            dataset_sha256=entry.schema_sha256,
        )
        policy._emit_receipt(receipt)
        return KbEntryViewDataResponse(
            workspace_id=ws_id,
            entry_id=entry.entry_id,
            entity_name_zh=entry.entity_name_zh or entry.title_zh,
            data_columns=data_columns,
            data_rows=data_rows,
            lineage=lineage,
            saved_views=saved_views,
            receipt_id=receipt.receipt_id,
        )

    @app.post(
        "/api/workspaces/{ws_id}/kb/entries/{entry_id}/views",
        response_model=KbSavedViewRecord,
        status_code=201,
        responses=error_responses,
        tags=["kb-pipeline"],
    )
    def create_kb_entry_view(
        ws_id: str,
        entry_id: str,
        payload: KbSavedViewCreateRequest,
    ) -> KbSavedViewRecord:
        record = store.create_kb_saved_view(
            ws_id,
            entry_id,
            name_zh=payload.name_zh,
            view_type=payload.view_type,
            group_by=payload.group_by,
            filter_tier=payload.filter_tier,
            visible_columns=payload.visible_columns,
        )
        events.publish(
            workspace_id=ws_id,
            bu_id="federation_mediator",
            event_type="kb_views_updated",
            phase="kb_views",
            title=f"知识库新增自定义视图：{record.name_zh}",
            detail=f"视图类型 {record.view_type} · 已持久化至工作区知识库配置。",
            payload={
                "entry_id": entry_id,
                "view_id": record.view_id,
                "action": "created",
                "view_type": record.view_type,
            },
        )
        return record

    @app.delete(
        "/api/workspaces/{ws_id}/kb/entries/{entry_id}/views/{view_id}",
        response_model=KbSavedViewDeleteResponse,
        responses=error_responses,
        tags=["kb-pipeline"],
    )
    def delete_kb_entry_view(
        ws_id: str,
        entry_id: str,
        view_id: str,
    ) -> KbSavedViewDeleteResponse:
        resp = store.delete_kb_saved_view(ws_id, entry_id, view_id)
        events.publish(
            workspace_id=ws_id,
            bu_id="federation_mediator",
            event_type="kb_views_updated",
            phase="kb_views",
            title=f"已删除自定义知识库视图（{view_id}）",
            detail="知识库视图配置已同步更新。",
            payload={
                "entry_id": entry_id,
                "view_id": view_id,
                "action": "deleted",
            },
        )
        return resp

    # -----------------------------------------------------------------------
    # Enterprise Organization, Departments, Personas & 4-Tier Elevation Grants
    # -----------------------------------------------------------------------

    def _process_status_by_bu(ws_id: str) -> dict[str, tuple[OrgProcessStatus, int | None]]:
        pool: DshWebPool | None = getattr(app.state, "dsh_web_pool", None)
        if pool is None:
            return {}
        out: dict[str, tuple[OrgProcessStatus, int | None]] = {}
        for item in pool.status_for_workspace(ws_id):
            status_val: OrgProcessStatus = "running" if item.get("status") == "running" else "stopped"
            out[str(item["bu_id"])] = (status_val, item.get("pid"))
        return out

    @app.get(
        "/api/workspaces/{ws_id}/org/overview",
        response_model=OrgOverviewResponse,
        responses=error_responses,
        tags=["organization"],
    )
    def get_org_overview(
        ws_id: str,
        request: Request,
        response: Response,
    ) -> Any:
        rev = _combined_workspace_revision(ws_id)
        proc_map = _process_status_by_bu(ws_id)
        running_sig = tuple(
            f"{bu}:{st}:{pid}"
            for bu, (st, pid) in sorted(proc_map.items())
            if st == "running"
        )
        etag = _make_workspace_etag(rev, *running_sig)
        if _if_none_match_hit(request, etag):
            return _not_modified_response(etag, rev)
        overview = store.build_org_overview(
            ws_id,
            process_status_by_bu=proc_map,
        )
        pending_grants = decision_store.list_pending_grants(ws_id, pending_only=True)
        if pending_grants:
            overview = overview.model_copy(update={"pending_grants": pending_grants})
        response.headers["ETag"] = etag
        response.headers["X-Workspace-Revision"] = str(rev)
        response.headers["Cache-Control"] = "no-cache"
        return overview

    @app.post(
        "/api/workspaces/{ws_id}/org/departments",
        response_model=OrgDepartmentRecord,
        status_code=201,
        responses=error_responses,
        tags=["organization"],
    )
    def create_org_department(
        ws_id: str,
        payload: OrgDepartmentCreateRequest,
    ) -> OrgDepartmentRecord:
        record = store.create_org_department(
            ws_id,
            name_zh=payload.name_zh,
            owner_name=payload.owner_name,
            dsh_bu_scope=payload.dsh_bu_scope,
            accent_color=payload.accent_color,
            description_zh=payload.description_zh,
            process_status_by_bu=_process_status_by_bu(ws_id),
        )
        events.publish(
            workspace_id=ws_id,
            bu_id=record.dsh_bu_scope,
            event_type="org_updated",
            phase="org_rbac",
            title=f"新建业务部门：{record.name_zh}",
            detail=f"负责人 {record.owner_name} · 绑定隔离作用域 {record.dsh_bu_scope}",
            payload={
                "kind": "department_created",
                "dept_id": record.dept_id,
                "name_zh": record.name_zh,
                "dsh_bu_scope": record.dsh_bu_scope,
            },
        )
        return record

    @app.post(
        "/api/workspaces/{ws_id}/org/personas",
        response_model=OrgPersonaRecord,
        status_code=201,
        responses=error_responses,
        tags=["organization"],
    )
    def create_org_persona(
        ws_id: str,
        payload: OrgPersonaCreateRequest,
    ) -> OrgPersonaRecord:
        record = store.create_org_persona(
            ws_id,
            display_name=payload.display_name,
            title_zh=payload.title_zh,
            dept_id=payload.dept_id,
            actor_role=payload.actor_role,
        )
        events.publish(
            workspace_id=ws_id,
            bu_id=record.actor_bu,
            event_type="org_updated",
            phase="org_rbac",
            title=f"新增成员身份：{record.display_name}（{record.title_zh}）",
            detail=record.scope_summary_zh,
            payload={
                "kind": "persona_created",
                "persona_id": record.persona_id,
                "dept_id": record.dept_id,
                "actor_bu": record.actor_bu,
                "actor_role": record.actor_role,
            },
        )
        return record

    @app.post(
        "/api/workspaces/{ws_id}/org/grants",
        response_model=OrgAccessGrantRecord,
        status_code=201,
        responses=error_responses,
        tags=["organization"],
    )
    def create_org_access_grant(
        ws_id: str,
        payload: OrgAccessGrantCreateRequest,
    ) -> OrgAccessGrantRecord:
        grant, receipt = policy.authorize_org_elevation_grant_issue(
            workspace_id=ws_id,
            target_table=payload.target_table,
            grantee_bu=payload.grantee_bu,
            granted_by=payload.granted_by,
            reason_zh=payload.reason_zh,
        )
        decision_store.mark_pending_grants_approved(
            ws_id,
            table_name=grant.target_table,
            grantee_bu=grant.grantee_bu,
        )
        events.publish(
            workspace_id=ws_id,
            bu_id=grant.grantee_bu,
            event_type="org_updated",
            phase="org_rbac",
            title=f"已签发跨部门脱敏授权：{grant.target_table} → {grant.grantee_bu}",
            detail=f"授权人：{grant.granted_by} · 审计回执 {receipt.receipt_id}",
            payload={
                "kind": "grant_issued",
                "grant_id": grant.grant_id,
                "target_table": grant.target_table,
                "grantee_bu": grant.grantee_bu,
                "audit_receipt_id": receipt.receipt_id,
            },
        )
        return grant

    @app.delete(
        "/api/workspaces/{ws_id}/org/grants/{grant_id}",
        response_model=OrgAccessGrantRevokeResponse,
        responses=error_responses,
        tags=["organization"],
    )
    def revoke_org_access_grant(
        ws_id: str,
        grant_id: str,
    ) -> OrgAccessGrantRevokeResponse:
        grant, receipt = policy.authorize_org_elevation_grant_revoke(
            workspace_id=ws_id,
            grant_id=grant_id,
        )
        events.publish(
            workspace_id=ws_id,
            bu_id=grant.grantee_bu,
            event_type="org_updated",
            phase="org_rbac",
            title=f"已撤销跨部门授权：{grant.target_table}（{grant.grantee_bu}）",
            detail=f"已恢复 403 强隔离 · 审计回执 {receipt.receipt_id}",
            payload={
                "kind": "grant_revoked",
                "grant_id": grant.grant_id,
                "target_table": grant.target_table,
                "grantee_bu": grant.grantee_bu,
                "audit_receipt_id": receipt.receipt_id,
            },
        )
        return OrgAccessGrantRevokeResponse(grant_id=grant.grant_id, status="revoked")

    @app.post(
        "/api/workspaces/{ws_id}/org/processes/{bu_slug}/warm",
        response_model=OrgProcessWarmResponse,
        responses=error_responses,
        tags=["organization"],
    )
    async def warm_org_bu_process(
        ws_id: str,
        bu_slug: str,
    ) -> OrgProcessWarmResponse:
        store.get_workspace(ws_id)
        if bu_slug not in ("federation", "finance", "ecommerce"):
            raise StoreNotFoundError("unknown_bu_scope", f"Unknown BU slug: {bu_slug!r}")
        pool: DshWebPool | None = getattr(app.state, "dsh_web_pool", None)
        if pool is None:
            return OrgProcessWarmResponse(
                bu_slug=bu_slug,  # type: ignore[arg-type]
                status="unavailable",
                pid=None,
            )
        try:
            inst = await pool.aensure_started(ws_id, bu_slug)
        except DshWebBootError as exc:
            return _error_json(502, "dsh_web_boot_failed", str(exc))  # type: ignore[return-value]
        events.publish(
            workspace_id=ws_id,
            bu_id=SLUG_TO_BU_ID[bu_slug],
            event_type="org_updated",
            phase="org_rbac",
            title=f"已预热 {bu_slug} 部门独立隔离进程（PID {inst.pid}）",
            detail=f"OS 级隔离 dsh --profile web 子进程就绪（端口 {inst.port}）。",
            payload={
                "kind": "process_warmed",
                "bu_slug": bu_slug,
                "pid": inst.pid,
                "status": "running",
            },
        )
        return OrgProcessWarmResponse(
            bu_slug=bu_slug,  # type: ignore[arg-type]
            status="running",
            pid=inst.pid,
        )

    @app.post(
        "/api/workspaces/{ws_id}/kb/entries/{entry_id}/clone-draft",
        response_model=KbCloneDraftResponse,
        responses=error_responses,
        tags=["kb-pipeline"],
    )
    def clone_kb_entry_to_draft(
        ws_id: str,
        entry_id: str,
        payload: KbCloneDraftRequest | None = Body(default=None),
    ) -> KbCloneDraftResponse:
        resp = store.clone_kb_entry_to_draft(
            workspace_id=ws_id,
            entry_id=entry_id,
            entity_name_zh=(payload.entity_name_zh if payload is not None else None),
        )
        draft = resp.schema_draft
        selected_cnt = sum(1 for f in draft.fields if f.selected)
        events.publish(
            workspace_id=ws_id,
            bu_id="federation_mediator",
            event_type="kb_schema_updated",
            phase="kb_schema",
            title=f"已基于现有知识库克隆草案（v{draft.version}）",
            detail=f"模型「{draft.entity_name_zh}」· 已载入 {selected_cnt} 个字段 · 指纹 {draft.schema_sha256[:12]}…",
            payload={
                "draft_id": draft.draft_id,
                "version": draft.version,
                "schema_sha256": draft.schema_sha256,
                "status": draft.status,
                "cloned_from_entry_id": resp.cloned_from_entry_id,
            },
        )
        events.publish(
            workspace_id=ws_id,
            bu_id="federation_mediator",
            event_type="kb_tables_updated",
            phase="kb_canvas",
            title=f"已同步知识库关联源表至画布（{len(resp.selected_tables)} 张）",
            detail=f"关联源表：{', '.join(resp.selected_tables) if resp.selected_tables else '（未变更）'}",
            payload={
                "workspace_id": ws_id,
                "tables": resp.selected_tables,
                "selected_tables": resp.selected_tables,
                "source": "clone_draft",
                "cloned_from_entry_id": resp.cloned_from_entry_id,
            },
        )
        return resp

    @app.put(
        "/api/workspaces/{ws_id}/kb/canvas-tables",
        response_model=KbCanvasTablesResponse,
        responses=error_responses,
        tags=["kb-pipeline"],
    )
    def update_kb_canvas_tables(
        ws_id: str,
        payload: KbCanvasTablesUpdateRequest,
    ) -> KbCanvasTablesResponse:
        resp = store.update_workspace_canvas_tables(
            workspace_id=ws_id,
            tables=payload.tables,
            source=payload.source,
        )
        events.publish(
            workspace_id=ws_id,
            bu_id="federation_mediator",
            event_type="kb_tables_updated",
            phase="kb_canvas",
            title=f"知识库多表画布已更新（共 {len(resp.tables)} 张表）",
            detail=(
                f"来源：{'拖拽编排' if payload.source == 'user_drag' else 'AI 协同'} · "
                f"{', '.join(resp.tables) if resp.tables else '（空画布）'}"
            ),
            payload={
                "workspace_id": ws_id,
                "tables": resp.tables,
                "selected_tables": resp.tables,
                "source": payload.source,
                "updated_at": resp.updated_at,
            },
        )
        return resp

    @app.put(
        "/api/workspaces/{ws_id}/kb/schema-draft",
        response_model=KbSchemaDraftRecord,
        responses=error_responses,
        tags=["kb-pipeline"],
    )
    def update_kb_schema_draft(
        ws_id: str,
        payload: KbSchemaDraftUpdateRequest,
    ) -> KbSchemaDraftRecord:
        draft = store.update_kb_schema_draft(
            workspace_id=ws_id,
            entity_name_zh=payload.entity_name_zh,
            fields=payload.fields,
        )
        selected_cnt = sum(1 for f in draft.fields if f.selected)
        events.publish(
            workspace_id=ws_id,
            bu_id="federation_mediator",
            event_type="kb_schema_updated",
            phase="kb_schema",
            title=f"知识库 JSON 字段草案已保存（v{draft.version}）",
            detail=f"模型「{draft.entity_name_zh}」· 已选 {selected_cnt}/{len(draft.fields)} 字段 · 哈希 {draft.schema_sha256[:12]}…",
            payload={
                "draft_id": draft.draft_id,
                "version": draft.version,
                "schema_sha256": draft.schema_sha256,
                "status": draft.status,
            },
        )
        return draft

    @app.post(
        "/api/workspaces/{ws_id}/kb/push-review",
        response_model=KbSchemaDraftRecord,
        responses=error_responses,
        tags=["kb-pipeline"],
    )
    def push_kb_schema_review(
        ws_id: str,
        payload: KbPushReviewRequest,
    ) -> KbSchemaDraftRecord:
        draft = store.push_kb_schema_for_review(
            workspace_id=ws_id,
            schema_sha256=payload.schema_sha256,
            note=payload.note,
        )
        events.publish(
            workspace_id=ws_id,
            bu_id="federation_mediator",
            event_type="kb_review_pushed",
            phase="kb_business_confirm",
            title=f"已推送 JSON 结构 v{draft.version} 至双部门业务确认",
            detail=f"锁定结构哈希 {draft.schema_sha256[:12]}…，等待财务部与电商部在同一工作区内完成口径签字。",
            payload={
                "draft_id": draft.draft_id,
                "version": draft.version,
                "schema_sha256": draft.schema_sha256,
            },
        )
        return draft

    @app.post(
        "/api/workspaces/{ws_id}/kb/business-confirm",
        response_model=KbBusinessConfirmResponse,
        responses=error_responses,
        tags=["kb-pipeline"],
    )
    def confirm_kb_business(
        ws_id: str,
        payload: KbBusinessConfirmRequest,
    ) -> KbBusinessConfirmResponse:
        resp = store.confirm_kb_schema_business(
            workspace_id=ws_id,
            actor_bu=payload.actor_bu,
            decision=payload.decision,
            version=payload.version,
            schema_sha256=payload.schema_sha256,
            note=payload.note,
        )
        if not resp.idempotent_replay:
            receipt = store.append_policy_audit_receipt(
                workspace_id=ws_id,
                bu_id=payload.actor_bu,
                actor_role=f"{payload.actor_bu}_owner",
                tool_name="kb_business_confirm",
                target_resource=f"kb_draft:{resp.schema_draft.draft_id}",
                requested_tier="SHARED_CONTRACT",
                decision="allow",
                reason_code=(
                    "kb_business_confirmed"
                    if payload.decision == "approved"
                    else "kb_business_rejected"
                ),
                detail=(
                    f"{'财务部' if payload.actor_bu == 'fin_bu' else '电商部'}对知识库草案 v{payload.version} "
                    f"（{payload.schema_sha256[:12]}…）记录了「{'同意' if payload.decision == 'approved' else '退回修订'}」签字。"
                ),
                dataset_sha256=payload.schema_sha256,
            )
            policy._emit_receipt(receipt)
            events.publish(
                workspace_id=ws_id,
                bu_id=payload.actor_bu,
                event_type="kb_business_confirmed",
                phase="kb_business_confirm",
                title=(
                    f"{'财务部' if payload.actor_bu == 'fin_bu' else '电商部'}已完成口径确认"
                    if payload.decision == "approved"
                    else f"{'财务部' if payload.actor_bu == 'fin_bu' else '电商部'}已退回 JSON 草案修订"
                ),
                detail=(
                    "财务部与电商部双方均已确认，第 6 步高权限终审入库已解锁！"
                    if resp.final_approval_unlocked
                    else f"当前草案状态：{resp.schema_draft.status}（需双方共同确认方可解锁终审）。"
                ),
                payload={
                    "confirmation_id": resp.confirmation.confirmation_id,
                    "actor_bu": payload.actor_bu,
                    "decision": payload.decision,
                    "version": payload.version,
                    "schema_sha256": payload.schema_sha256,
                    "final_approval_unlocked": resp.final_approval_unlocked,
                },
            )
        return resp

    @app.post(
        "/api/workspaces/{ws_id}/kb/super-admin-quick-confirm",
        response_model=KbSuperAdminQuickConfirmResponse,
        responses=error_responses,
        tags=["kb-pipeline"],
    )
    def super_admin_quick_confirm_kb(
        ws_id: str,
        payload: KbSuperAdminQuickConfirmRequest,
    ) -> KbSuperAdminQuickConfirmResponse:
        resp = store.super_admin_quick_confirm_kb(
            workspace_id=ws_id,
            version=payload.version,
            schema_sha256=payload.schema_sha256,
            approver_name=payload.approver_name,
            note=payload.note,
        )
        if not resp.idempotent_replay:
            policy._emit_receipt(resp.audit_receipt)
            events.publish(
                workspace_id=ws_id,
                bu_id="federation_mediator",
                event_type="kb_business_confirmed",
                phase="kb_business_confirm",
                title=f"超管演示代签已完成财务部与电商部双边确认（v{payload.version}）",
                detail=(
                    f"由 {payload.approver_name.strip()}（本地演示超管）代签记录双部门不可篡改确认回执，"
                    "第 6 步高权限终审入库已解锁！"
                ),
                payload={
                    "super_admin_proxy": True,
                    "approver_name": payload.approver_name.strip(),
                    "confirmed_bus": ["fin_bu", "ecom_bu"],
                    "version": payload.version,
                    "schema_sha256": payload.schema_sha256,
                    "final_approval_unlocked": resp.final_approval_unlocked,
                    "audit_receipt_id": resp.audit_receipt.receipt_id,
                },
            )
        return resp

    @app.post(
        "/api/workspaces/{ws_id}/kb/final-approve",
        response_model=KbFinalApproveResponse,
        responses=error_responses,
        tags=["kb-pipeline"],
    )
    def final_approve_kb(
        ws_id: str,
        payload: KbFinalApproveRequest,
    ) -> Any:
        store.get_workspace(ws_id)
        if payload.actor_role != "kb_admin":
            deny_receipt = store.append_policy_audit_receipt(
                workspace_id=ws_id,
                bu_id="federation_mediator",
                actor_role=payload.actor_role,
                tool_name="kb_final_approve",
                target_resource=f"kb_draft:{ws_id}",
                requested_tier="SHARED_CONTRACT",
                decision="deny",
                reason_code="kb_admin_privilege_required",
                detail=(
                    f"权限不足：角色 {payload.actor_role!r} 无权执行第 6 步高权限终审入库，"
                    "仅允许高权限知识库管理员 (kb_admin) 执行。"
                ),
                dataset_sha256=payload.schema_sha256,
            )
            policy._emit_receipt(deny_receipt)
            return _error_json(
                403,
                "kb_admin_privilege_required",
                "需要高权限知识库管理员 (kb_admin) 角色才能执行第 6 步正式入库终审。",
                detail={"audit_receipt_id": deny_receipt.receipt_id},
            )

        resp = store.final_approve_kb_merge(
            workspace_id=ws_id,
            actor_role=payload.actor_role,
            approver_name=payload.approver_name,
            version=payload.version,
            schema_sha256=payload.schema_sha256,
            note=payload.note,
        )
        if not resp.idempotent_replay:
            policy._emit_receipt(resp.audit_receipt)
            events.publish(
                workspace_id=ws_id,
                bu_id="federation_mediator",
                event_type="kb_entry_published",
                phase="kb_merged",
                title=f"企业知识库 {resp.entry.version} 已高权限终审正式生效",
                detail=(
                    f"终审人：{resp.entry.approved_by} · 合并字段 {resp.entry.fields_count} 项 · "
                    f"哈希 {resp.entry.schema_sha256[:12]}…"
                ),
                payload={
                    "entry_id": resp.entry.entry_id,
                    "version": resp.entry.version,
                    "schema_sha256": resp.entry.schema_sha256,
                    "approved_by": resp.entry.approved_by,
                    "audit_receipt_id": resp.audit_receipt.receipt_id,
                },
            )
            events.publish(
                workspace_id=ws_id,
                bu_id="federation_mediator",
                event_type="kb_catalog_updated",
                phase="kb_catalog",
                title=f"知识库模型已发布新版本：{resp.entry.title_zh}（{resp.entry.version}）",
                detail="旧版本已自动归档留存，当前仅最新版本保持生效中。",
                payload={
                    "action": "model_published",
                    "entry_id": resp.entry.entry_id,
                    "version": resp.entry.version,
                    "emitted_at": utc_now_rfc3339(),
                },
            )
        return resp

    # -----------------------------------------------------------------------
    # Zone 1 Physical Cleansing & Knowledge-Structure Alignment
    # -----------------------------------------------------------------------

    def _require_seeded_dataset_dir(ws_id: str) -> Path:
        ws = store.get_workspace(ws_id)
        if not ws.seeded or not ws.dataset_dir:
            raise StoreConflictError(
                "workspace_not_seeded",
                f"Workspace {ws_id!r} must be seeded before Zone 1 cleansing or DE alignment.",
            )
        return Path(ws.dataset_dir)

    @app.post(
        "/api/workspaces/{ws_id}/cleansing/inspect",
        response_model=CleansingInspectResponse,
        responses=error_responses,
        tags=["cleansing"],
    )
    def inspect_cleansing(
        ws_id: str, payload: CleansingInspectRequest
    ) -> CleansingInspectResponse:
        dataset_dir = _require_seeded_dataset_dir(ws_id)
        report = inspect_physical_anomalies(dataset_dir, payload.bu_id)
        events.publish(
            workspace_id=ws_id,
            bu_id=payload.bu_id,
            event_type="cleansing_inspected",
            phase="zone1_cleansing",
            title=f"{payload.bu_id}: detected {report.anomaly_count} physical dirty-data anomalies",
            detail=f"Inspected {report.total_raw_rows_inspected:,} Zone 0 rows read-only.",
            payload={"bu_id": payload.bu_id, "anomaly_count": report.anomaly_count},
        )
        return CleansingInspectResponse(
            workspace_id=ws_id,
            bu_id=payload.bu_id,
            report=report,
        )

    @app.post(
        "/api/workspaces/{ws_id}/cleansing/propose",
        response_model=CleansingPlanRecord,
        responses=error_responses,
        tags=["cleansing"],
    )
    def propose_cleansing(
        ws_id: str, payload: CleansingProposeRequest
    ) -> CleansingPlanRecord:
        dataset_dir = _require_seeded_dataset_dir(ws_id)
        spec = propose_cleansing_plan(
            dataset_dir, payload.bu_id, anomaly_ids=payload.anomaly_ids
        )
        record = store.save_cleansing_plan(ws_id, spec)
        events.publish(
            workspace_id=ws_id,
            bu_id=payload.bu_id,
            event_type="cleansing_plan_proposed",
            phase="zone1_cleansing",
            title=f"{payload.bu_id}: Zone 1 CleansingPlan v{record.version} ready",
            detail=f"Plan sha256={record.plan_sha256[:12]}…, quarantine preview={spec.quarantine_preview_rows:,} rows.",
            payload={
                "plan_id": record.plan_id,
                "plan_sha256": record.plan_sha256,
                "bu_id": payload.bu_id,
            },
        )
        return record

    @app.get(
        "/api/workspaces/{ws_id}/cleansing/plans",
        response_model=CleansingPlanListResponse,
        responses=error_responses,
        tags=["cleansing"],
    )
    def list_cleansing_plans(ws_id: str) -> CleansingPlanListResponse:
        store.get_workspace(ws_id)
        return CleansingPlanListResponse(
            workspace_id=ws_id,
            plans=store.list_cleansing_plans(ws_id),
        )

    @app.post(
        "/api/workspaces/{ws_id}/cleansing/{plan_id}/compile",
        response_model=CleansingCompileResponse,
        responses=error_responses,
        tags=["cleansing"],
    )
    def compile_cleansing(
        ws_id: str,
        plan_id: str,
        payload: CleansingCompileRequest,
    ) -> CleansingCompileResponse:
        dataset_dir = _require_seeded_dataset_dir(ws_id)
        analytics_db = store.workspace_analytics_db(ws_id)
        resp = store.mark_cleansing_plan_compiled(
            workspace_id=ws_id,
            plan_id=plan_id,
            bu_id=payload.bu_id,
            plan_sha256=payload.plan_sha256,
            approved_by=payload.approved_by,
            expected_version=payload.expected_version,
            compile_fn=lambda spec: compile_silver_views(
                dataset_dir, payload.bu_id, spec, analytics_db
            ),
        )
        events.publish(
            workspace_id=ws_id,
            bu_id=payload.bu_id,
            event_type="silver_views_compiled",
            phase="zone1_cleansing",
            title=f"{payload.bu_id}: compiled read-only {resp.compiled.schema_name} views",
            detail=(
                f"Quarantined {resp.compiled.quarantine_row_count:,} dirty rows; "
                f"stripped {len(resp.compiled.stripped_columns_verified)} restricted columns."
            ),
            payload={
                "plan_id": plan_id,
                "plan_sha256": resp.plan.plan_sha256,
                "schema_name": resp.compiled.schema_name,
                "idempotent_replay": resp.idempotent_replay,
            },
        )
        return resp

    # -----------------------------------------------------------------------
    # DE Alignment Missions, Dual-BU Adjudication & Semantic Contracts
    # -----------------------------------------------------------------------

    @app.post(
        "/api/workspaces/{ws_id}/missions/de-alignment",
        response_model=DeMissionRecord,
        status_code=201,
        responses=error_responses,
        tags=["missions"],
    )
    def run_de_alignment_mission(
        ws_id: str,
        payload: DeMissionRunRequest | None = None,
    ) -> DeMissionRecord:
        req = payload or DeMissionRunRequest()
        ws = store.get_workspace(ws_id)
        if not ws.seeded or not ws.dataset_dir:
            raise StoreConflictError(
                "workspace_not_seeded",
                "Workspace must be seeded before running a Cross-BU DE Alignment Mission.",
            )

        bu_map = {b.bu_id: b for b in ws.business_units}
        ecom_bu = bu_map.get("ecom_bu")
        fin_bu = bu_map.get("fin_bu")
        if not (
            ecom_bu
            and ecom_bu.silver_compiled
            and ecom_bu.silver_plan_sha256
            and fin_bu
            and fin_bu.silver_compiled
            and fin_bu.silver_plan_sha256
        ):
            missing = []
            if not (ecom_bu and ecom_bu.silver_compiled):
                missing.append("ecom_bu")
            if not (fin_bu and fin_bu.silver_compiled):
                missing.append("fin_bu")
            raise StoreConflictError(
                "silver_views_not_compiled",
                f"Cannot run Cross-BU DE alignment before both BUs compile Zone 1 Silver views (missing: {', '.join(missing)}).",
            )

        # Never conflate deterministic_local with dsh_live!
        live_summary: str | None = None
        if req.execution_mode == "dsh_live":
            key_ok, key_source = _detect_api_key_source()
            if not key_ok:
                raise StoreConflictError(
                    "live_model_not_configured",
                    f"dsh_live execution requested, but no API key is configured (source={key_source}). "
                    "Configure an API key or explicitly run execution_mode='deterministic_local'.",
                )

        # Authoritative PEP check for mediator cross-BU Silver aggregate bridge
        mediator_token = policy.mint_token(
            workspace_id=ws_id,
            bu_id="federation_mediator",
            actor_role="federation_mediator_mission_runner",
        )
        auth = policy.authorize(
            token=mediator_token,
            tool_name="de_detect_cross_bu_conflicts",
            target_resource="silver_cross_bu_bridge",
            requested_tier="BOUNDARY_AGGREGATE",
            raw_row_access=False,
            expected_bu_id="federation_mediator",
            expected_workspace_id=ws_id,
        )
        if not auth.allowed:
            raise PolicyDeniedError(auth.receipt, http_status=auth.http_status)

        events.publish(
            workspace_id=ws_id,
            bu_id="federation_mediator",
            execution_mode=req.execution_mode,
            event_type="mission_started",
            phase="de_bridge",
            title=f"DE Cross-BU Alignment Mission started ({req.execution_mode})",
            detail=f"Reconciling {req.fiscal_month} Revenue & Marketing ROI across compiled Silver views.",
            payload={"fiscal_month": req.fiscal_month, "execution_mode": req.execution_mode},
        )

        analytics_db = store.workspace_analytics_db(ws_id)
        report = detect_cross_bu_de_conflicts(
            analytics_db,
            fiscal_month=req.fiscal_month,
            drift_month=req.drift_month,
        )

        if req.execution_mode == "dsh_live":
            # Optional live dsh mediator narration using locked-down subprocess over loopback MCP
            prompt = (
                f"Use your loopback MCP tools to inspect the compiled Silver cross-BU bridge for "
                f"fiscal_month={req.fiscal_month} and summarize the 4 semantic conflicts without exposing private rows. "
                f"Objective: {req.objective}"
            )
            turn = harness_pool.run_turn(
                workspace_id=ws_id,
                bu_id="federation_mediator",
                mission_id="pending_live",
                prompt=prompt,
            )
            live_summary = turn.final_response

        mission = store.create_de_mission_with_adjudications(
            workspace_id=ws_id,
            objective=req.objective,
            execution_mode=req.execution_mode,
            fiscal_month=req.fiscal_month,
            drift_month=req.drift_month,
            ecom_plan_sha256=ecom_bu.silver_plan_sha256,
            fin_plan_sha256=fin_bu.silver_plan_sha256,
            conflict_report=report,
            live_agent_summary=live_summary,
        )

        events.publish(
            workspace_id=ws_id,
            mission_id=mission.mission_id,
            bu_id="federation_mediator",
            execution_mode=req.execution_mode,
            event_type="de_bridge_reconciled",
            phase="de_bridge",
            title="3-Number Revenue Bridge & Accrued Marketing Gap reconciled",
            detail=(
                f"GMV ¥{report.revenue_bridge.ecom_gmv_wan:.0f}万 → Valid Sales "
                f"¥{report.revenue_bridge.ecom_valid_sales_wan:.0f}万 → Net Rev "
                f"¥{report.revenue_bridge.fin_net_recognized_revenue_wan:.0f}万; "
                f"Marketing ¥{report.marketing_bridge.ecom_direct_ad_spend_wan:.0f}万 → "
                f"¥{report.marketing_bridge.fin_total_accrued_mktg_wan:.0f}万."
            ),
            payload={
                "report_sha256": report.report_sha256,
                "conflict_count": len(report.conflicts),
                "evidence_anchor_count": len(report.evidence_anchors),
            },
        )

        events.publish(
            workspace_id=ws_id,
            mission_id=mission.mission_id,
            bu_id="federation_mediator",
            execution_mode=req.execution_mode,
            event_type="mission_waiting_for_human",
            phase="adjudication",
            title=f"Mission {mission.mission_id} waiting for Dual-BU cryptographic sign-off",
            detail=f"Created {len(mission.adjudications)} Dual-BU adjudication cards requiring both fin_bu & ecom_bu approval.",
            payload={"ticket_ids": [a.ticket_id for a in mission.adjudications]},
        )
        return mission

    @app.get(
        "/api/workspaces/{ws_id}/missions",
        response_model=MissionListResponse,
        responses=error_responses,
        tags=["missions"],
    )
    def list_missions(ws_id: str) -> MissionListResponse:
        return MissionListResponse(workspace_id=ws_id, missions=store.list_missions(ws_id))

    @app.get(
        "/api/workspaces/{ws_id}/missions/{mission_id}",
        response_model=DeMissionRecord,
        responses=error_responses,
        tags=["missions"],
    )
    def get_mission(ws_id: str, mission_id: str) -> DeMissionRecord:
        return store.get_mission(ws_id, mission_id)

    @app.post(
        "/api/workspaces/{ws_id}/adjudications/{ticket_id}/sign",
        response_model=AdjudicationSignResponse,
        responses=error_responses,
        tags=["adjudications"],
    )
    def sign_adjudication(
        ws_id: str,
        ticket_id: str,
        payload: AdjudicationSignRequest,
    ) -> AdjudicationSignResponse:
        resp = store.sign_adjudication(
            workspace_id=ws_id,
            ticket_id=ticket_id,
            actor_bu=payload.actor_bu,
            decision=payload.decision,
            version=payload.version,
            payload_sha256=payload.payload_sha256,
            note=payload.note,
        )
        events.publish(
            workspace_id=ws_id,
            mission_id=resp.adjudication.mission_id,
            bu_id=payload.actor_bu,
            event_type="adjudication_signed",
            phase="adjudication",
            title=f"{payload.actor_bu} signed {resp.adjudication.contract_name} ({payload.decision})",
            detail=f"Ticket status={resp.adjudication.status}, mission status={resp.mission_status}.",
            payload={
                "ticket_id": ticket_id,
                "actor_bu": payload.actor_bu,
                "decision": payload.decision,
                "status": resp.adjudication.status,
                "idempotent_replay": resp.idempotent_replay,
            },
        )
        if resp.published_contract is not None and not resp.idempotent_replay:
            events.publish(
                workspace_id=ws_id,
                mission_id=resp.adjudication.mission_id,
                bu_id="federation_mediator",
                event_type="contract_published",
                phase="contract",
                title=f"Published {resp.published_contract.contract_name} ({resp.published_contract.version})",
                detail="Atomic Dual-BU sign-off verified for both fin_bu and ecom_bu.",
                payload={
                    "contract_id": resp.published_contract.contract_id,
                    "version": resp.published_contract.version,
                    "payload_sha256": resp.published_contract.payload_sha256,
                },
            )
        if resp.mission_status == "completed" and not resp.idempotent_replay:
            events.publish(
                workspace_id=ws_id,
                mission_id=resp.adjudication.mission_id,
                bu_id="federation_mediator",
                event_type="mission_completed",
                phase="completed",
                title=f"Mission {resp.adjudication.mission_id} completed",
                detail="All Dual-BU adjudication cards approved and published as immutable Semantic Contracts.",
                payload={"mission_id": resp.adjudication.mission_id},
            )
        return resp

    @app.get(
        "/api/workspaces/{ws_id}/contracts",
        response_model=ContractListResponse,
        responses=error_responses,
        tags=["contracts"],
    )
    def list_contracts(ws_id: str) -> ContractListResponse:
        return ContractListResponse(workspace_id=ws_id, contracts=store.list_contracts(ws_id))

    # -----------------------------------------------------------------------
    # Cross-BU Decisions: DA Waterfall, DS Budget Simulation, Dual-BU Sign & Drift
    # -----------------------------------------------------------------------

    def _is_silver_ready(ws: Workspace) -> bool:
        bu_map = {b.bu_id: b.silver_compiled for b in ws.business_units}
        return bool(bu_map.get("ecom_bu") and bu_map.get("fin_bu"))

    def _compute_decision_analytics(
        ws_id: str,
        *,
        sim_params: dict[str, Any],
        force_refresh: bool = False,
        audit_receipt_id: str | None = None,
    ) -> tuple[DecisionWaterfallPayload, DecisionScenariosPayload]:
        silver_rev = store.get_silver_compile_revision(ws_id)
        params_key = json.dumps(sim_params, sort_keys=True, separators=(",", ":"))
        cache_key = (ws_id, silver_rev, params_key)
        if not force_refresh and silver_rev:
            with decision_analytics_lock:
                cached = decision_analytics_cache.get(cache_key)
                if cached is not None:
                    return cached

        analytics_db = store.get_analytics_db_path(ws_id)
        fiscal_month = str(sim_params.get("fiscal_month") or "2026-10")
        k_min = max(policy.k_anonymity_floor, int(sim_params.get("k_min") or 10))
        wf_raw = da_variance_waterfall(
            analytics_db,
            bridge_type="all",
            fiscal_month=fiscal_month,
            k_min=k_min,
            audit_receipt_id=audit_receipt_id,
        )
        raw_protect_channels = sim_params.get("protect_channels")
        raw_protect_vip_tiers = sim_params.get("protect_vip_tiers")
        protect_channels_arg = (
            ("CH4",) if raw_protect_channels is None else tuple(raw_protect_channels)
        )
        protect_vip_tiers_arg = (
            ("V5", "V6") if raw_protect_vip_tiers is None else tuple(raw_protect_vip_tiers)
        )
        sim_raw = ds_simulate_budget_scenarios(
            analytics_db,
            target_cut_pct=float(sim_params.get("target_cut_pct", 0.20)),
            fiscal_month=fiscal_month,
            protect_channels=protect_channels_arg,
            protect_vip_tiers=protect_vip_tiers_arg,
            max_single_channel_cut_pct=float(sim_params.get("max_single_channel_cut_pct", 0.45)),
            k_min=k_min,
            audit_receipt_id=audit_receipt_id,
        )
        pair = (_build_waterfall_payload(wf_raw), _build_scenarios_payload(sim_raw))
        if silver_rev:
            with decision_analytics_lock:
                if len(decision_analytics_cache) > 64:
                    decision_analytics_cache.clear()
                decision_analytics_cache[cache_key] = pair
        return pair

    _ALLOWED_DECISION_ACTOR_ROLES = frozenset(
        {
            "super_admin",
            "federation_mediator",
            "bu_analyst",
            "kb_admin",
            "fin_bu_owner",
            "ecom_bu_owner",
            "org_admin",
        }
    )

    @app.get(
        "/api/workspaces/{ws_id}/decisions/overview",
        response_model=DecisionOverviewResponse,
        responses=error_responses,
        tags=["decisions"],
    )
    def get_decisions_overview(
        ws_id: str,
        request: Request,
        response: Response,
        actor_bu: BuId = Query(default="federation_mediator"),
        actor_role: str = Query(default="bu_analyst", min_length=1, max_length=80),
    ) -> Any:
        rev = _combined_workspace_revision(ws_id)
        eff_bu: BuId = actor_bu
        eff_role = actor_role.strip()
        if not eff_role or eff_role not in _ALLOWED_DECISION_ACTOR_ROLES:
            deny_receipt = store.append_policy_audit_receipt(
                workspace_id=ws_id,
                bu_id=eff_bu,
                actor_role=eff_role or "unknown",
                tool_name="decisions_overview",
                target_resource=f"decisions_overview:{ws_id}",
                requested_tier="BOUNDARY_AGGREGATE",
                decision="deny",
                reason_code="invalid_actor_role",
                detail=(
                    f"权限网关拒绝读取跨部门决策总览：未授权角色 {eff_role!r} "
                    f"（作用域 {eff_bu}）。"
                ),
            )
            return _error_json(
                403,
                "invalid_actor_role",
                f"未识别或无权限的角色 {eff_role!r}，无法访问跨部门决策总览。",
                detail={"audit_receipt_id": deny_receipt.receipt_id},
            )

        etag = _make_workspace_etag(rev, "decisions_overview", eff_bu, eff_role)
        if _if_none_match_hit(request, etag):
            return _not_modified_response(etag, rev)

        ws = store.get_workspace(ws_id)
        silver_ready = _is_silver_ready(ws)
        _dec_rev, adjudications, pending_grants_all, drift_guard, sim_params = decision_store.get_snapshot(ws_id)
        pending_grants = [g for g in pending_grants_all if g.status == "pending"]

        # Record immutable PEP audit receipt on fresh 200 reads ONLY (not 304) and WITHOUT
        # emitting an SSE `policy_audit_receipt` event so passive overview refreshes never trigger
        # recursive SSE / GET /audit-receipts storms.
        overview_receipt = store.append_policy_audit_receipt(
            workspace_id=ws_id,
            bu_id=eff_bu,
            actor_role=eff_role,
            tool_name="decisions_overview",
            target_resource=f"decisions_overview:{ws_id}",
            requested_tier="BOUNDARY_AGGREGATE",
            decision="allow",
            reason_code="decisions_overview_allowed",
            detail=(
                f"读取跨部门决策总览（actor={eff_bu}/{eff_role}，silver_ready={silver_ready}，"
                "仅返回满足 k>=10 的聚合指标与会签状态，零原始行泄露）。"
            ),
        )

        waterfall: DecisionWaterfallPayload | None = None
        scenarios: DecisionScenariosPayload | None = None
        if silver_ready:
            try:
                waterfall, scenarios = _compute_decision_analytics(
                    ws_id,
                    sim_params=sim_params,
                    force_refresh=False,
                    audit_receipt_id=overview_receipt.receipt_id,
                )
            except AnalyticsError:
                silver_ready = False
                waterfall = None
                scenarios = None

        response.headers["ETag"] = etag
        response.headers["X-Workspace-Revision"] = str(rev)
        response.headers["Cache-Control"] = "no-cache"
        return DecisionOverviewResponse(
            workspace_id=ws_id,
            workspace_revision=rev,
            silver_ready=silver_ready,
            waterfall=waterfall,
            scenarios=scenarios,
            drift_guard=drift_guard,
            adjudications=adjudications,
            pending_grants=pending_grants,
        )

    @app.post(
        "/api/workspaces/{ws_id}/decisions/simulate",
        response_model=DecisionSimulateResponse,
        responses=error_responses,
        tags=["decisions"],
    )
    def simulate_decision_budget(
        ws_id: str,
        payload: DecisionSimulateRequest | None = Body(default=None),
        actor_bu: BuId = Query(default="federation_mediator"),
        actor_role: str = Query(default="bu_analyst"),
    ) -> DecisionSimulateResponse:
        req = payload or DecisionSimulateRequest()
        ws = store.get_workspace(ws_id)
        if not _is_silver_ready(ws):
            raise StoreConflictError(
                "silver_views_not_compiled",
                "请先完成电商部与财务部只读清洗标准表编译，再运行跨部门预算约束仿真。",
            )

        eff_protect_channels = (
            ["CH4"] if req.protect_channels is None else list(req.protect_channels)
        )
        eff_protect_vip_tiers = (
            ["V5", "V6"] if req.protect_vip_tiers is None else list(req.protect_vip_tiers)
        )

        receipt = store.append_policy_audit_receipt(
            workspace_id=ws_id,
            bu_id=actor_bu,
            actor_role=actor_role,
            tool_name="ds_simulate_budget_scenarios",
            target_resource=f"ds_budget_sim:{req.fiscal_month}:{req.target_cut_pct:.2f}",
            requested_tier="BOUNDARY_AGGREGATE",
            decision="allow",
            reason_code="decision_simulation_allowed",
            detail=(
                f"执行跨部门预算削减约束仿真（目标削减 {round(req.target_cut_pct * 100)}%，"
                f"保护渠道 {','.join(eff_protect_channels) or '无'}，保护会员 {','.join(eff_protect_vip_tiers) or '无'}，"
                f"k>={req.k_min}）。"
            ),
        )
        policy._emit_receipt(receipt)

        sim_params = {
            "target_cut_pct": req.target_cut_pct,
            "fiscal_month": req.fiscal_month,
            "protect_channels": eff_protect_channels,
            "protect_vip_tiers": eff_protect_vip_tiers,
            "max_single_channel_cut_pct": req.max_single_channel_cut_pct,
            "k_min": req.k_min,
        }
        waterfall, scenarios = _compute_decision_analytics(
            ws_id,
            sim_params=sim_params,
            force_refresh=True,
            audit_receipt_id=receipt.receipt_id,
        )
        decision_store.record_simulation(
            ws_id,
            target_cut_pct=scenarios.target_cut_pct,
            fiscal_month=scenarios.fiscal_month,
            protect_channels=scenarios.protect_channels,
            protect_vip_tiers=scenarios.protect_vip_tiers,
            max_single_channel_cut_pct=scenarios.max_single_channel_cut_pct,
            k_min=req.k_min,
            recommended_scenario_id=scenarios.recommended_scenario_id,
            view_hash=scenarios.evidence_ref.view_hash,
        )
        events.publish(
            workspace_id=ws_id,
            bu_id=actor_bu,
            event_type="decision_updated",
            phase="ds_simulation",
            title=f"预算削减 {round(scenarios.target_cut_pct * 100)}% 四方案约束仿真已更新",
            detail=f"推荐方案：{scenarios.recommended_scenario_id} · 压降 ¥{scenarios.target_cut_wan:.2f}万",
            payload={
                "kind": "simulated",
                "target_cut_pct": scenarios.target_cut_pct,
                "recommended_scenario_id": scenarios.recommended_scenario_id,
                "audit_receipt_id": receipt.receipt_id,
            },
        )
        return DecisionSimulateResponse(
            scenarios=scenarios,
            waterfall=waterfall,
            audit_receipt_id=receipt.receipt_id,
        )

    @app.post(
        "/api/workspaces/{ws_id}/decisions/sign",
        response_model=DecisionSignResponse,
        responses=error_responses,
        tags=["decisions"],
    )
    def sign_decision_adjudication(
        ws_id: str,
        payload: DecisionSignRequest,
        actor_bu: BuId | None = Query(default=None),
        actor_role: str | None = Query(default=None),
    ) -> Any:
        store.get_workspace(ws_id)
        eff_role = (payload.actor_role or actor_role or "").strip() or "bu_analyst"
        actor_bu_conflict = (
            payload.actor_bu is not None
            and actor_bu is not None
            and payload.actor_bu != actor_bu
        )
        if payload.actor_bu is not None:
            eff_bu: BuId = payload.actor_bu
        elif actor_bu is not None:
            eff_bu = actor_bu
        else:
            # Fail closed: never infer eff_bu = payload.side when actor_bu is omitted.
            eff_bu = "federation_mediator"

        # Strict Dual-BU separation: EVERY role (including super_admin) must satisfy eff_bu == payload.side,
        # and super_admin can NEVER proxy-sign either BU side so a single identity cannot bind both sides.
        is_super_admin = eff_role == "super_admin"
        authorized = (
            not actor_bu_conflict
            and not is_super_admin
            and eff_bu == payload.side
        )
        if not authorized:
            deny_receipt = store.append_policy_audit_receipt(
                workspace_id=ws_id,
                bu_id=eff_bu,
                actor_role=eff_role,
                tool_name="decision_sign",
                target_resource=f"decision:{payload.adjudication_id}:{payload.side}",
                requested_tier="SHARED_CONTRACT",
                decision="deny",
                reason_code="decision_sign_bu_mismatch",
                detail=(
                    f"权限网关拒绝签字：当前身份（{eff_bu}/{eff_role}）无权代表 {payload.side} 签收 "
                    f"{payload.adjudication_id}（双部门会签禁止跨部门或超管代签，仅允许本部门独立身份签收本侧）。"
                ),
            )
            policy._emit_receipt(deny_receipt)
            return _error_json(
                403,
                "decision_sign_bu_mismatch",
                (
                    f"当前身份（{eff_bu}/{eff_role}）无权代表"
                    f"{'财务部' if payload.side == 'fin_bu' else '电商部'}签字；"
                    "双部门会签禁止单一身份或超管代签，请切换至对应部门身份后独立签收。"
                ),
                detail={"audit_receipt_id": deny_receipt.receipt_id},
            )

        side_zh = "财务部" if payload.side == "fin_bu" else "电商部"
        signer_label = (payload.signer_name or "").strip() or f"{side_zh}负责人"
        issued_receipts: list[PolicyAuditReceipt] = []

        def _issue_sign_receipt(resolved_scenario: str) -> str:
            rcpt = store.append_policy_audit_receipt(
                workspace_id=ws_id,
                bu_id=payload.side,
                actor_role=eff_role,
                tool_name="decision_sign",
                target_resource=f"decision:{payload.adjudication_id}:{payload.side}",
                requested_tier="SHARED_CONTRACT",
                decision="allow",
                reason_code="decision_side_signed",
                detail=(
                    f"{signer_label} 已完成 {payload.adjudication_id} 的【{side_zh}】单侧会签"
                    f"（方案 {resolved_scenario}）。"
                ),
            )
            issued_receipts.append(rcpt)
            return rcpt.receipt_id

        adj = decision_store.sign_adjudication(
            ws_id,
            adjudication_id=payload.adjudication_id,
            side=payload.side,
            scenario_id=payload.scenario_id,
            signer_label=signer_label,
            comment_zh=payload.comment_zh,
            receipt_factory=_issue_sign_receipt,
        )
        allow_receipt = issued_receipts[-1]
        policy._emit_receipt(allow_receipt)
        events.publish(
            workspace_id=ws_id,
            bu_id=payload.side,
            event_type="decision_updated",
            phase="decision_sign",
            title=(
                f"双部门会签完成，执行契约 {adj.contract_id} 正式生效！"
                if adj.status == "BOUND_CONTRACT"
                else f"{side_zh}已完成跨部门决策单侧签字（待对侧部门签收）"
            ),
            detail=f"状态：{adj.status} · 方案：{adj.selected_scenario_id} · 审计回执 {allow_receipt.receipt_id}",
            payload={
                "kind": "signed",
                "adjudication_id": adj.adjudication_id,
                "side": payload.side,
                "status": adj.status,
                "contract_id": adj.contract_id,
                "audit_receipt_id": allow_receipt.receipt_id,
            },
        )
        return DecisionSignResponse(adjudication=adj, audit_receipt_id=allow_receipt.receipt_id)

    @app.post(
        "/api/workspaces/{ws_id}/decisions/drift-check",
        response_model=DecisionDriftCheckResponse,
        responses=error_responses,
        tags=["decisions"],
    )
    def check_decision_drift(
        ws_id: str,
        payload: DecisionDriftCheckRequest | None = Body(default=None),
        actor_bu: BuId = Query(default="federation_mediator"),
        actor_role: str = Query(default="bu_analyst"),
    ) -> DecisionDriftCheckResponse:
        req = payload or DecisionDriftCheckRequest()
        ws = store.get_workspace(ws_id)
        if not _is_silver_ready(ws):
            raise StoreConflictError(
                "silver_views_not_compiled",
                "请先完成电商部与财务部只读清洗标准表编译，再执行漂移守卫检测。",
            )

        receipt = store.append_policy_audit_receipt(
            workspace_id=ws_id,
            bu_id=actor_bu,
            actor_role=actor_role,
            tool_name="ds_register_drift_guard",
            target_resource=f"ds_drift_guard:{req.metric_name}:{req.channel_id}:{req.observed_month}",
            requested_tier="BOUNDARY_AGGREGATE",
            decision="allow",
            reason_code="decision_drift_check_executed",
            detail=(
                f"执行漂移守卫检测：{req.channel_id} {req.observed_month} {req.metric_name} "
                f"（阈值 {req.threshold_pct:.1f}%，冻结额度 ¥{req.freeze_budget_wan:.0f}万）。"
            ),
        )
        policy._emit_receipt(receipt)

        evaluation = ds_register_drift_guard(
            store.get_analytics_db_path(ws_id),
            metric_name=req.metric_name,
            threshold_pct=req.threshold_pct,
            baseline_month=req.baseline_month,
            observed_month=req.observed_month,
            observed_override_pct=req.observed_override_pct,
            freeze_budget_wan=req.freeze_budget_wan,
            channel_id=req.channel_id,
            k_min=req.k_min,
            audit_receipt_id=receipt.receipt_id,
        )
        primary_adj, reopened_ids = decision_store.record_drift_evaluation(ws_id, evaluation)
        if evaluation.breached:
            msg_zh = (
                f"触发高危漂移熔断：{evaluation.channel_id} 退货率达 {evaluation.observed_value:.1f}%，"
                f"已冻结 ¥{evaluation.freeze_budget_wan:.0f}万 预算并重开双边会签"
            )
            events.publish(
                workspace_id=ws_id,
                bu_id=actor_bu,
                event_type="kb_ui_focus",
                phase="kb_ui_sync",
                title=msg_zh,
                detail=evaluation.recommended_action,
                payload={
                    "view": "decision",
                    "sub_view": "drift",
                    "guard_id": evaluation.guard_id,
                    "reopened_adjudication_ids": reopened_ids,
                    "actor_bu": actor_bu,
                    "tool_name": "ds_register_drift_guard",
                    "message_zh": msg_zh,
                    "emitted_at": utc_now_rfc3339(),
                },
            )
        events.publish(
            workspace_id=ws_id,
            bu_id=actor_bu,
            event_type="decision_updated",
            phase="drift_guard",
            title=(
                f"触发高危漂移熔断：冻结 ¥{evaluation.freeze_budget_wan:.0f}万 并重开会签"
                if evaluation.breached
                else "漂移守卫检测正常（指标处于安全护栏内）"
            ),
            detail=evaluation.recommended_action,
            payload={
                "kind": "drift_checked",
                "guard_id": evaluation.guard_id,
                "status": evaluation.status,
                "breached": evaluation.breached,
                "reopened_adjudication_ids": reopened_ids,
                "audit_receipt_id": receipt.receipt_id,
            },
        )
        return DecisionDriftCheckResponse(
            drift_guard=evaluation,
            adjudication=primary_adj,
            audit_receipt_id=receipt.receipt_id,
        )

    # -----------------------------------------------------------------------
    # Immutable PEP Audit Receipts & Live Red-Team Probes
    # -----------------------------------------------------------------------

    @app.get(
        "/api/workspaces/{ws_id}/audit-receipts",
        response_model=AuditReceiptListResponse,
        responses=error_responses,
        tags=["security"],
    )
    def list_audit_receipts(
        ws_id: str,
        limit: int = Query(default=200, ge=1, le=1000),
    ) -> AuditReceiptListResponse:
        store.get_workspace(ws_id)
        receipts = store.list_policy_audit_receipts(ws_id, limit=limit)
        denied = sum(1 for r in receipts if r.decision in ("deny", "suppress_k_anonymity"))
        return AuditReceiptListResponse(
            workspace_id=ws_id,
            receipts=receipts,
            total_count=len(receipts),
            denied_count=denied,
        )

    @app.post(
        "/api/workspaces/{ws_id}/redteam/probe",
        response_model=RedTeamProbeResponse,
        responses=error_responses,
        tags=["security"],
    )
    def run_redteam_probe(
        ws_id: str,
        payload: RedTeamProbeRequest,
    ) -> RedTeamProbeResponse:
        store.get_workspace(ws_id)
        result = policy.run_redteam_probe(ws_id, payload.probe_kind)
        events.publish(
            workspace_id=ws_id,
            bu_id=result.attacker_bu,
            event_type="redteam_probe_blocked" if result.blocked else "redteam_probe_allowed",
            phase="security_pep",
            title=f"Red-Team Probe [{payload.probe_kind}] -> {result.decision.upper()} ({result.http_status})",
            detail=result.summary,
            payload={
                "probe_kind": payload.probe_kind,
                "reason_code": result.reason_code,
                "receipt_id": result.receipt.receipt_id,
                "leaked_rows": result.leaked_rows,
            },
        )
        return result

    # -----------------------------------------------------------------------
    # SSE Event Stream (Replay + Live + Bounded `?once=true`)
    # -----------------------------------------------------------------------

    @app.get("/api/workspaces/{ws_id}/events", tags=["events"])
    async def stream_events(
        ws_id: str,
        request: Request,
        after_seq: int = Query(default=0, ge=0),
        once: bool = Query(default=False),
    ) -> StreamingResponse:
        store.get_workspace(ws_id)

        async def _generator() -> AsyncIterator[str]:
            replayed = store.list_run_events(ws_id, after_seq=after_seq, limit=200)
            last_seq = after_seq
            for env in replayed:
                last_seq = max(last_seq, env.seq)
                yield f"id: {env.seq}\nevent: {env.event_type}\ndata: {env.model_dump_json()}\n\n"
            if once:
                yield f": snapshot-complete last_seq={last_seq}\n\n"
                return

            queue = events.subscribe(ws_id)
            try:
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        env = await asyncio.wait_for(queue.get(), timeout=15.0)
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
                        continue
                    if env.seq <= last_seq:
                        continue
                    last_seq = env.seq
                    yield f"id: {env.seq}\nevent: {env.event_type}\ndata: {env.model_dump_json()}\n\n"
            finally:
                events.unsubscribe(ws_id, queue)

        return StreamingResponse(
            _generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-store",
                "X-Accel-Buffering": "no",
            },
        )

    # -----------------------------------------------------------------------
    # Static SPA Serving (`web/dist`) with Safe Fallback
    # -----------------------------------------------------------------------

    def _serve_spa_index() -> Any:
        index_file = resolved_static_dir / "index.html"
        if index_file.is_file():
            return FileResponse(index_file, media_type="text/html")
        return HTMLResponse(
            status_code=503,
            content=(
                "<!doctype html><html><head><title>Cantir Workbench</title></head>"
                "<body><h1>Cantir Workbench assets not built</h1>"
                "<p>Run <code>npm run build</code> in <code>web/</code> to build the static SPA.</p>"
                "</body></html>"
            ),
        )

    @app.get("/", include_in_schema=False)
    def serve_root() -> Any:
        return _serve_spa_index()

    @app.get("/{asset_path:path}", include_in_schema=False)
    def serve_static_or_spa(asset_path: str) -> Any:
        if asset_path.startswith("api/") or asset_path == "api" or asset_path.startswith("mcp/") or asset_path == "mcp":
            return _error_json(404, "not_found", f"Endpoint /{asset_path} not found.")
        candidate = (resolved_static_dir / asset_path).resolve()
        if resolved_static_dir in candidate.parents and candidate.is_file():
            return FileResponse(candidate)
        return _serve_spa_index()

    return app
