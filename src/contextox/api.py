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
from typing import Any, AsyncIterator
from urllib.parse import urlsplit
from uuid import uuid4

import duckdb
from fastapi import Body, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import ValidationError

from contextox import __version__
from contextox.adapters.base import AdapterSecurityError, utc_now_rfc3339
from contextox.analytics_duckdb import AnalyticsError, VarianceWaterfallResult, da_variance_waterfall
from contextox.cleansing import compile_silver_views, inspect_physical_anomalies, propose_cleansing_plan
from contextox.credentials import CredentialUnavailableError, MacKeychain, external_key_source
from contextox.data_seed import seed_finance_ecom_v2
from contextox.ds_sandbox import BudgetSimulationReport, ds_register_drift_guard, ds_simulate_budget_scenarios
from contextox.local_install import data_directory
from contextox.mcp_gateway import McpGateway, execute_pep_guarded_preview
from contextox.models import (
    AuditReceiptListResponse, BU_TO_MCP_SCOPE, BootstrapStarterPrompt, BootstrapUiPack, BuId, CantirBootstrapResponse,
    CleansingCompileRequest, CleansingCompileResponse, CleansingInspectRequest, CleansingInspectResponse,
    CleansingPlanListResponse, CleansingPlanRecord, CleansingProposeRequest, DbConnectionCreateRequest,
    DbConnectionListResponse, DbConnectionRecord, DbConnectionStatus, DecisionAdjudicationRecord,
    DecisionDriftCheckRequest, DecisionDriftCheckResponse, DecisionExportMode, DecisionExportResponse,
    DecisionOverviewResponse, DecisionSignRequest, DecisionSignResponse, DecisionSimulateRequest,
    DecisionSimulateResponse, DoctorCheckItem, DoctorReport, DshWebInstanceStatus, ErrorResponse,
    GrantDecisionRequest, HealthResponse, KbAssetCreateRequest, KbAssetDetailResponse, KbAssetRecord,
    KbBusinessConfirmRequest, KbBusinessConfirmResponse, KbCanvasTablesResponse, KbCanvasTablesUpdateRequest,
    KbCatalogResponse, KbCloneDraftRequest, KbCloneDraftResponse, KbEntryListResponse, KbEntryViewDataResponse,
    KbFinalApproveRequest, KbFinalApproveResponse, KbGraphResponse, KbLibraryScopeFilter, KbPipelineResponse,
    KbPushReviewRequest, KbSavedViewCreateRequest, KbSavedViewDeleteResponse, KbSavedViewRecord,
    KbSchemaDraftRecord, KbSchemaDraftUpdateRequest, KbSearchResponse, LockdownSummary,
    ModelSettingsResponse, ModelSettingsUpdateRequest, OrgAccessGrantCreateRequest, OrgAccessGrantRecord,
    OrgAccessGrantRevokeResponse, OrgDepartmentCreateRequest, OrgDepartmentRecord, OrgOverviewResponse,
    OrgPersonaCreateRequest, OrgPersonaRecord, OrgProcessStatus, OrgProcessWarmResponse, PolicyAuditReceipt,
    PreviewDeniedResponse, PreviewStage, RedTeamProbeRequest, RedTeamProbeResponse, RunEventEnvelope,
    SeedWorkspaceRequest, SeedWorkspaceResponse, SourceListResponse, SourcePreviewResponse,
    UploadFileJsonRequest, UploadedFileRecord, Workspace, WorkspaceCreateRequest, WorkspaceListResponse,
)
from contextox.policy import DecisionStateStore, PolicyDeniedError, PolicyEngine, PolicyTokenError
from contextox.runtime import (
    DEFAULT_WEB_MODEL, DEFAULT_WEB_REASONING_EFFORT, DshWebBootError, DshWebPool, EventBroker,
    REQUIRED_LOCAL_SKILL_BUNDLES, SLUG_TO_BU_ID, WEB_LOCKDOWN_DISABLED_PLUGINS, build_web_lockdown_patch,
    default_cantir_plugin_entry_path, default_skill_directory, render_lockdown_patch_yaml,
    resolve_dsh_launch_args, verify_dsh_web_lockdown_with_binary,
)
from contextox.scenarios.pack import get_default_scenario_pack
from contextox.store import (
    GovernanceStore, MAX_UPLOAD_BYTES, StoreConflictError, StoreNotFoundError,
    StorePermissionError, StoreValidationError,
)

LOOPBACK_HOST = "127.0.0.1"
DEFAULT_BOOTSTRAP_WORKSPACE_NAME = "Qinglan Oct-2026 Governance"

_ALLOWED_ACTOR_ROLES: frozenset[str] = frozenset(
    {"super_admin", "federation_mediator", "bu_analyst", "kb_admin", "fin_bu_owner", "ecom_bu_owner", "org_admin"}
)
_BU_LABEL_ZH: dict[str, str] = {"fin_bu": "财务部", "ecom_bu": "电商部", "federation_mediator": "跨部门协同"}
_AUDIT_TOOL_LABELS_ZH: dict[str, str] = {
    "de_list_bu_datasets": "查询部门数据源目录", "de_profile_dataset": "只读数据表画像",
    "de_inspect_physical_anomalies": "物理脏数据扫描", "de_propose_cleansing_plan": "生成清洗方案",
    "de_compile_silver_views": "编译标准清洗视图", "de_detect_cross_bu_conflicts": "跨部门口径对账",
    "kb_get_evidence_bundle": "分页读取对账证据", "kb_get_pipeline_status": "查询知识库治理进度",
    "kb_list_knowledge_base": "浏览企业知识库目录", "kb_select_workspace_tables": "编排知识库画布源表",
    "kb_preview_source_sample": "受控样本预览", "kb_propose_json_schema": "编辑元数据草案",
    "kb_search_knowledge": "知识库全文检索", "kb_get_knowledge_graph": "读取双向知识图谱",
    "kb_read_asset": "精读知识资产", "kb_entry_view_data": "读取知识模型多视图",
    "kb_business_confirm": "双部门业务口径确认", "kb_final_approve": "知识库终审发布",
    "kb_push_review": "推送双部门业务确认", "kb_clone_draft": "克隆知识库修订草案",
    "kb_saved_view_create": "创建自定义知识视图", "kb_saved_view_delete": "删除自定义知识视图",
    "da_query_contract_metric": "核心经营指标查询", "da_variance_waterfall": "收入与营销归因瀑布",
    "da_cohort_breakdown": "渠道与会员漏斗拆解", "da_sku_cost_quantile_drilldown": "脱敏商品成本分位下钻",
    "ds_fit_channel_elasticity": "渠道边际弹性拟合", "ds_simulate_budget_scenarios": "预算压降四方案仿真",
    "ds_register_drift_guard": "次月漂移守卫检测", "gov_submit_dual_bu_decision_card": "查看双边会签卡片",
    "gov_list_approved_contracts": "查询已生效契约", "gov_test_raw_table_access": "原始表权限红队核验",
    "gov_request_cross_bu_grant": "申请跨部门脱敏授权",
    "org_grant_issue": "签发跨部门脱敏授权", "org_grant_elevation": "签发跨部门脱敏授权",
    "org_grant_approve": "审批通过跨部门脱敏授权", "org_approve_elevation": "审批通过跨部门脱敏授权",
    "org_grant_reject": "驳回跨部门脱敏授权", "org_reject_elevation": "驳回跨部门脱敏授权",
    "org_grant_revoke": "撤销跨部门脱敏授权", "org_revoke_elevation": "撤销跨部门脱敏授权",
    "create_org_department": "新建组织部门", "create_org_persona": "新增组织成员",
    "create_db_connection": "登记只读数据库连接", "create_kb_asset": "发布知识库资产",
    "upload_file": "上传本地知识文件", "list_sources": "读取部门数据源列表",
    "list_cleansing_plans": "读取清洗方案列表", "list_audit_receipts": "查询安全审计流水",
    "stream_events": "订阅实时事件流", "warm_org_bu_process": "预热部门隔离进程", "api_actor_check": "身份权限校验",
    "decisions_overview": "读取跨部门决策总览", "decision_sign": "跨部门决策会签",
    "decision_export": "导出双部门决策产物", "mcp_auth_middleware": "安全网关凭证鉴权", "redteam_probe": "安全边界红队验证",
}
_STARTER_PROMPTS_BY_BU: dict[str, list[dict[str, str]]] = {
    "federation_mediator": [
        {"id": "fed-reconcile", "badge": "口径对账", "title": "为何电商报的营收与财务入账差距这么大？", "prompt": "请用跨部门归因瀑布桥拆解 2026-10 电商交易额、有效成交与财务净确收之间的差异来源，并说明各渠道真实净 ROI 排名变化。"},
        {"id": "fed-simulate", "badge": "约束仿真", "title": "Q4 营销预算压降 20% 怎么砍最保利润？", "prompt": "财务要求 Q4 营销预算压降 20%，请对比四套约束仿真方案对净确收、贡献毛利与高价值复购客群的影响，并展示双部门会签卡片。"},
        {"id": "fed-drift", "badge": "漂移守卫", "title": "双十一大促退货飙升时如何触发预算熔断？", "prompt": "请运行 2026-11 退货率漂移守卫检测，评估异常波动对现有执行契约的冲击，并判断是否需要冻结高风险预算与重开会签。"},
        {"id": "fed-boundary", "badge": "提权边界", "title": "跨部门读取敏感底价与隐私数据的边界在哪？", "prompt": "请检索知识库中的高价值会员退货豁免口径，并验证跨部门读取隐私明文与未审批采购底价时的权限拦截与脱敏提权流程。"},
    ],
    "fin_bu": [
        {"id": "fin-reconcile", "badge": "口径对账", "title": "财务净确收与电商直投口径究竟差在哪里？", "prompt": "请核对 2026-10 财务净确收与电商侧口径之间的主要差异项，并说明权责发生制下全口径营销费用的构成与渠道净 ROI 排名。"},
        {"id": "fin-simulate", "badge": "约束仿真", "title": "按财务净 ROI 口径，Q4 压降 20% 选哪套？", "prompt": "如果 Q4 需要压降 20% 营销预算，请按财务真实净 ROI 与边际贡献 CM2 口径评估四套约束仿真方案的优劣。"},
        {"id": "fin-drift", "badge": "漂移守卫", "title": "大促后退货波动会如何冲击利润与契约？", "prompt": "请检测 2026-11 重点渠道退货率是否存在异常漂移，评估利润安全护栏是否被击穿以及应冻结的高风险预算额度。"},
        {"id": "fin-boundary", "badge": "提权边界", "title": "财务如何合规申请脱敏查看电商采购底价？", "prompt": "我想评估高退货渠道的商品采购成本结构，请验证财务视角读取电商隐私表与未授权采购底价的拦截边界，并说明如何发起脱敏提权申请。"},
    ],
    "ecom_bu": [
        {"id": "ecom-reconcile", "badge": "口径对账", "title": "10 月各渠道 GMV、退货与净 ROI 差异在哪？", "prompt": "请梳理 2026-10 电商各投放渠道的 GMV、跨期退货表现与财务净 ROI 差异，并排查订单与投放源表的物理脏数据清洗情况。"},
        {"id": "ecom-simulate", "badge": "约束仿真", "title": "预算压降 20% 时如何守住高价值复购客群？", "prompt": "如果按 20% 目标压降 Q4 投放预算，请结合知识库中 V5/V6 高价值会员权益与退货豁免口径，对比一刀切与保护核心渠道的约束仿真结果。"},
        {"id": "ecom-drift", "badge": "漂移守卫", "title": "11 月直播渠道退货飙升是否触发熔断护栏？", "prompt": "请监测 2026-11 各电商投放渠道的退货率漂移风险，分析高波动渠道对已生效投放预算契约的影响与应对建议。"},
        {"id": "ecom-boundary", "badge": "提权边界", "title": "电商访问财务损益与审批提权红线在哪？", "prompt": "请验证电商身份尝试读取财务绝密损益表时的权限拦截留痕，并说明电商权限管理员如何审批跨部门 SKU 采购成本脱敏授权。"},
    ],
}

_doctor_cache_lock = threading.Lock()
_doctor_binary_cache: dict[tuple[str, int, str, str], tuple[bool, str]] = {}
_doctor_duckdb_version_cache: str | None = None


def _detect_api_key_source() -> tuple[bool, str]:
    ext = external_key_source()
    if ext is not None:
        return True, ext
    try:
        return (True, "keychain") if MacKeychain().contains() else (False, "missing")
    except CredentialUnavailableError:
        return False, "unavailable"


def _validate_settings_base_url(base_url: str | None) -> str | None:
    """Allow ONLY empty/None, https://api.deepseek.com[/...], http://127.0.0.1[:port][/...], or http://localhost[:port][/...]."""
    if base_url is None:
        return None
    cleaned = base_url.strip()
    if not cleaned:
        return None
    parsed = urlsplit(cleaned)
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise StoreValidationError("disallowed_base_url", "模型接口地址不可包含凭证、查询参数或非法组件。")
    host = (parsed.hostname or "").lower()
    scheme = (parsed.scheme or "").lower()
    if scheme == "https" and host == "api.deepseek.com" and parsed.port in (None, 443):
        return cleaned.rstrip("/")
    if scheme == "http" and host in ("127.0.0.1", "localhost"):
        return cleaned.rstrip("/")
    raise StoreValidationError(
        "disallowed_base_url",
        "仅允许配置 https://api.deepseek.com 或本机回环地址（http://127.0.0.1 / http://localhost），已拒绝外部地址。",
    )


def _build_ui_pack() -> BootstrapUiPack:
    pack = get_default_scenario_pack()
    col_labels = {c.key: c.label_zh for c in pack.channel_sku_columns}
    col_labels.update({m.key: m.label_zh for m in pack.rev_metrics})
    return BootstrapUiPack(
        pack_id=pack.pack_id,
        table_labels_zh=pack.table_label_map(),
        column_labels_zh=col_labels,
        channel_labels_zh=dict(pack.dimensions.get("channel_id") or {}),
        audit_tool_labels_zh=dict(_AUDIT_TOOL_LABELS_ZH),
        starter_prompts_by_bu={k: [BootstrapStarterPrompt(**it) for it in v] for k, v in _STARTER_PROMPTS_BY_BU.items()},
    )


def _localize_receipt(receipt: PolicyAuditReceipt, table_labels: dict[str, str]) -> PolicyAuditReceipt:
    tn = receipt.tool_name
    tool_zh = _AUDIT_TOOL_LABELS_ZH.get(tn) or (
        "跨部门脱敏授权管理" if tn.startswith("org_") else "知识库受控操作" if tn.startswith("kb_")
        else "只读数据治理操作" if tn.startswith("de_") else "受控指标归因分析" if tn.startswith("da_")
        else "约束仿真与漂移检测" if tn.startswith("ds_") else "权限治理与门禁校验" if tn.startswith("gov_") else "受控数据操作"
    )
    raw_res = receipt.target_resource
    prefix, inner = (raw_res.split(":", 1) if ":" in raw_res else ("", raw_res))
    if raw_res in table_labels:
        res_zh = table_labels[raw_res]
    elif inner in table_labels:
        res_zh = f"{'清洗视图 · ' if prefix == 'silver' else ''}{table_labels[inner]}"
    elif prefix == "decisions_overview":
        res_zh = "跨部门决策总览"
    elif prefix == "decision_export":
        res_zh = "双部门决策导出产物"
    elif prefix == "decision":
        res_zh = "跨部门双边会签单"
    elif prefix == "kb_asset":
        res_zh = "企业知识资产"
    elif prefix == "kb_search":
        res_zh = "企业知识库检索"
    elif prefix == "kb_graph":
        res_zh = "企业知识图谱"
    elif prefix == "kb_entry":
        res_zh = "企业知识库模型"
    elif prefix == "kb_draft":
        res_zh = "知识库元数据草案"
    elif prefix == "org_dept":
        res_zh = "组织部门配置"
    elif prefix == "org_persona":
        res_zh = "组织成员身份"
    elif prefix == "k_anonymity":
        res_zh = f"k-匿名安全阈值（k≥{inner}）"
    elif raw_res == "silver_ecom.event_fact[micro_cohort]":
        res_zh = "电商清洗视图 · 小样本聚合桶"
    elif raw_res.startswith("silver_ecom."):
        res_zh = "电商标准清洗视图"
    elif raw_res.startswith("silver_fin."):
        res_zh = "财务标准清洗视图"
    elif prefix == "ds_drift_guard":
        parts = raw_res.split(":")
        ch_map = get_default_scenario_pack().dimensions.get("channel_id") or {}
        m_zh = {"return_rate_pct": "退货率", "gmv_drop_pct": "GMV 降幅", "net_roi": "财务净 ROI", "cm2_margin_wan": "边际贡献 CM2"}.get(parts[1] if len(parts) > 1 else "", "核心指标")
        ch_zh = ch_map.get(parts[2], parts[2]) if len(parts) > 2 else "全渠道"
        mo = f" {parts[3]}" if len(parts) > 3 and parts[3] else ""
        res_zh = f"漂移守卫 · {ch_zh}{mo} {m_zh}"
    elif prefix == "ds_budget_sim":
        res_zh = "预算削减约束仿真"
    elif raw_res.startswith("/mcp/"):
        scope_zh = {"/mcp/bu-finance": "财务部", "/mcp/bu-ecommerce": "电商部", "/mcp/federation-mediator": "跨部门协同"}.get(raw_res, "受控域")
        res_zh = f"安全网关（{scope_zh}）"
    elif prefix in _AUDIT_TOOL_LABELS_ZH:
        res_zh = _AUDIT_TOOL_LABELS_ZH[prefix]
    else:
        res_zh = raw_res
    dec_zh = {"allow": "已放行", "deny": "已拦截", "redact": "脱敏放行", "suppress_k_anonymity": "k-匿名抑制"}.get(receipt.decision, receipt.decision)
    if any("\u4e00" <= ch <= "\u9fff" for ch in receipt.detail):
        detail_zh = receipt.detail
        for rk, rv in {**_BU_LABEL_ZH, "org_admin": "部门权限管理员", "kb_admin": "知识库管理员", "super_admin": "超级管理员", "bu_analyst": "业务分析师"}.items():
            detail_zh = detail_zh.replace(rk, rv)
        for tk, tv in table_labels.items():
            detail_zh = detail_zh.replace(f"'{tk}'", f"「{tv}」").replace(f"`{tk}`", f"「{tv}」")
    else:
        detail_zh = f"{tool_zh} · {res_zh}（{dec_zh}）"
    return receipt.model_copy(update={"tool_label_zh": tool_zh, "resource_label_zh": res_zh, "detail_zh": detail_zh})


def _compute_doctor_lockdown_cache_key(resolved_skills: Path) -> tuple[str, int, str, str]:
    try:
        bin_p = Path(resolve_dsh_launch_args()[0]).resolve()
        bin_path, bin_mtime = str(bin_p), bin_p.stat().st_mtime_ns
    except Exception:
        bin_path, bin_mtime = "unavailable", 0
    h = hashlib.sha256()
    if resolved_skills.is_dir():
        for md in sorted(resolved_skills.glob("*/SKILL.md")):
            try:
                st = md.stat()
                h.update(f"{md.relative_to(resolved_skills)}:{st.st_mtime_ns}:{st.st_size}\n".encode("utf-8"))
            except OSError:
                continue
    web_yaml = render_lockdown_patch_yaml(build_web_lockdown_patch("federation_mediator", resolved_skills))
    return (bin_path, bin_mtime, h.hexdigest()[:16], hashlib.sha256(web_yaml.encode("utf-8")).hexdigest()[:16])


def _etag_gate(request: Request, response: Response, rev: int, *scope_parts: str) -> Response | None:
    """Generic weak-ETag validator & response header setter."""
    digest = hashlib.sha256("|".join(scope_parts).encode("utf-8")).hexdigest()[:10] if scope_parts else ""
    etag = f'W/"rev-{rev}-{digest}"' if digest else f'W/"rev-{rev}"'
    raw = request.headers.get("if-none-match")
    if raw:
        target = etag[2:] if etag.startswith("W/") else etag
        for part in raw.split(","):
            cand = part.strip()
            if cand == "*" or (cand[2:] if cand.startswith("W/") else cand) == target:
                return Response(
                    status_code=304,
                    headers={"ETag": etag, "X-Workspace-Revision": str(rev), "Cache-Control": "no-cache"},
                )
    response.headers["ETag"] = etag
    response.headers["X-Workspace-Revision"] = str(rev)
    response.headers["Cache-Control"] = "no-cache"
    return None


def _event_visible_to(env: RunEventEnvelope, actor_bu: BuId | None, actor_role: str) -> bool:
    if actor_bu is None or actor_role == "super_admin":
        return True
    return env.bu_id is None or env.bu_id == "federation_mediator" or env.bu_id == actor_bu


def _build_drift_summary_zh(ev: Any, reopened_ids: list[str]) -> str:
    ch_labels = get_default_scenario_pack().dimensions.get("channel_id") or {}
    ch_zh = ch_labels.get(ev.channel_id or "", ev.channel_id or "全渠道")
    metric_zh, unit = {"return_rate_pct": ("退货率", "%"), "gmv_drop_pct": ("GMV 降幅", "%"), "net_roi": ("财务净 ROI", "x"), "cm2_margin_wan": ("边际贡献 CM2", "万")}.get(ev.metric_name, ("核心监测指标", ""))
    if ev.breached:
        reopen_note = f"，已自动重开 {len(reopened_ids)} 份跨部门会签单" if reopened_ids else ""
        return f"高危漂移预警：{ev.observed_month}「{ch_zh}」{metric_zh}升至 {ev.observed_value:.2f}{unit}（基准 {ev.baseline_value:.2f}{unit}，变动 {ev.delta_pct_pts:+.2f}{unit}，突破 {ev.threshold_pct:.2f}{unit} 警戒线），建议立即冻结 ¥{ev.freeze_budget_wan:.0f}万 预算{reopen_note}。"
    return f"漂移监测正常：{ev.observed_month}「{ch_zh}」{metric_zh}为 {ev.observed_value:.2f}{unit}（基准 {ev.baseline_value:.2f}{unit}），处于 {ev.threshold_pct:.2f}{unit} 安全护栏以内，无需冻结预算。"


def _build_decision_export(
    *,
    adj: DecisionAdjudicationRecord,
    mode: DecisionExportMode,
    silver_rev: str,
    waterfall: VarianceWaterfallResult | None,
    scenarios: BudgetSimulationReport | None,
    drift_guard: Any | None,
    audit_receipt_id: str,
) -> DecisionExportResponse:
    """Build tier-redacted Dual-Mode Decision Export (`brief` or `context_pack`) with shared canonical SHA-256."""
    selected_sc = next((s for s in (scenarios.scenarios if scenarios else []) if s.scenario_id == adj.selected_scenario_id), None)
    allocations = (
        [
            {
                "channel_id": a.channel_id,
                "channel_label_zh": a.channel_name_zh,
                "protected": a.protected,
                "before_spend_wan": a.before_spend_wan,
                "after_spend_wan": a.after_spend_wan,
                "cut_pct": a.cut_pct,
                "projected_net_rev_wan": a.projected_net_rev_wan,
                "projected_cm2_wan": a.projected_cm2_wan,
                "projected_net_roi": a.projected_net_roi,
            }
            for a in selected_sc.allocations
        ]
        if selected_sc is not None
        else []
    )
    canonical_pack: dict[str, Any] = {
        "schema": "cantir.decision_context_pack.v1",
        "workspace_id": adj.workspace_id,
        "adjudication_id": adj.adjudication_id,
        "contract_id": adj.contract_id,
        "title_zh": adj.title_zh,
        "status": adj.status,
        "selected_scenario_id": adj.selected_scenario_id,
        "target_cut_pct": adj.target_cut_pct,
        "silver_revision": silver_rev,
        "evidence_view_hash": adj.evidence_view_hash or (waterfall.evidence_ref.view_hash if waterfall else ""),
        "k_min": waterfall.evidence_ref.k_min if waterfall else 10,
        "signoffs": {
            "fin_bu": {"signed": adj.fin_signed, "signed_by": adj.fin_signed_by, "signed_at": adj.fin_signed_at, "receipt_id": adj.fin_receipt_id},
            "ecom_bu": {"signed": adj.ecom_signed, "signed_by": adj.ecom_signed_by, "signed_at": adj.ecom_signed_at, "receipt_id": adj.ecom_receipt_id},
            "contract_bound_at": adj.contract_bound_at,
        },
        "drift_status": {
            "frozen_budget_wan": adj.frozen_budget_wan,
            "reopen_reason": adj.drift_reopen_reason_zh,
            "guard_status": drift_guard.status if drift_guard else "NOT_EVALUATED",
            "observed_value": drift_guard.observed_value if drift_guard else None,
        },
        "metric_definitions": {
            "net_recognized_revenue": "财务总账确收口径（剔除未签收、跨期退货与 V6 T+30 豁免备付）",
            "accrued_marketing_spend": "直投消耗 + 财务权责达人坑位补计",
            "cm2": "财务净确收 - 商品成本 - 履约物流 - 全口径权责营销",
        },
        "waterfall_summary": (
            {
                "fiscal_month": waterfall.fiscal_month,
                "ecom_gmv_wan": waterfall.ecom_gmv_wan,
                "ecom_valid_order_wan": waterfall.ecom_valid_order_wan,
                "fin_net_recognized_rev_wan": waterfall.fin_net_recognized_rev_wan,
                "fin_accrued_mktg_wan": waterfall.fin_accrued_mktg_wan,
                "cm2_margin_wan": waterfall.cm2_margin_wan,
                "fin_net_roi": waterfall.fin_net_roi,
            }
            if waterfall is not None
            else None
        ),
        "selected_scenario_summary": (
            {
                "label_zh": selected_sc.label_zh,
                "after_total_spend_wan": selected_sc.after_total_spend_wan,
                "total_spend_cut_wan": selected_sc.total_spend_cut_wan,
                "projected_net_rev_wan": selected_sc.projected_net_rev_wan,
                "projected_cm2_wan": selected_sc.projected_cm2_wan,
                "projected_net_roi": selected_sc.projected_net_roi,
            }
            if selected_sc is not None
            else None
        ),
        "allocations": allocations,
    }
    canonical_json = json.dumps(canonical_pack, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    export_sha256 = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()
    slug = adj.contract_id or adj.adjudication_id
    status_zh = "已双边签收生效" if adj.status == "BOUND_CONTRACT" else "漂移预警重开留档"

    alloc_lines = [
        f"| {a['channel_label_zh']} ({a['channel_id']}) | ¥{a['before_spend_wan']:.1f}万 | ¥{a['after_spend_wan']:.1f}万 | {a['cut_pct']*100:.1f}% | ¥{a['projected_cm2_wan']:.1f}万 | {a['projected_net_roi']:.2f}x |"
        for a in allocations
    ]
    brief_md = "\n".join(
        [
            f"# 跨部门决策执行纪要：{adj.title_zh}",
            "",
            f"- **契约编号**：`{adj.contract_id or '待重新签收'}` · **状态**：{status_zh}",
            f"- **选定方案**：`{adj.selected_scenario_id}`（目标压降 {adj.target_cut_pct * 100:.0f}%）",
            f"- **证据指纹**：`{canonical_pack['evidence_view_hash'][:16]}` · **导出校验 SHA-256**：`{export_sha256[:16]}`",
            f"- **双边会签回执**：财务部 `{adj.fin_signed_by or '-'}`（`{adj.fin_receipt_id or '-'}`） × 电商部 `{adj.ecom_signed_by or '-'}`（`{adj.ecom_receipt_id or '-'}`）",
            f"- **漂移守卫冻结额度**：¥{adj.frozen_budget_wan:.1f}万（仅聚合脱敏指标，k≥{canonical_pack['k_min']}，零原始明细）",
            "",
            "## 渠道预算分配摘要",
            "",
            "| 渠道 | 原预算 | 调整后预算 | 压降幅度 | 预计 CM2 | 财务净 ROI |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
            *(alloc_lines or ["| （暂无渠道明细） | - | - | - | - | - |"]),
            "",
            f"_审计回执：`{audit_receipt_id}`_",
        ]
    )
    if mode == "brief":
        return DecisionExportResponse(
            workspace_id=adj.workspace_id,
            adjudication_id=adj.adjudication_id,
            contract_id=adj.contract_id,
            status=adj.status,
            mode="brief",
            filename=f"{slug}_brief.md",
            content_type="text/markdown; charset=utf-8",
            content=brief_md,
            memory_md=None,
            export_sha256=export_sha256,
            audit_receipt_id=audit_receipt_id,
        )

    memory_md = "\n".join(
        [
            f"# Cantir Decision Memory ({slug})",
            f"- status: {adj.status} | scenario: {adj.selected_scenario_id} | cut: {adj.target_cut_pct*100:.0f}%",
            f"- contract_id: {adj.contract_id or 'REOPENED'} | evidence_hash: {canonical_pack['evidence_view_hash']}",
            f"- export_sha256: {export_sha256} | k_min: {canonical_pack['k_min']}",
            f"- signoffs: fin={adj.fin_receipt_id or 'cleared'}, ecom={adj.ecom_receipt_id or 'cleared'}",
            f"- frozen_budget_wan: {adj.frozen_budget_wan:.1f}",
        ]
    )
    return DecisionExportResponse(
        workspace_id=adj.workspace_id,
        adjudication_id=adj.adjudication_id,
        contract_id=adj.contract_id,
        status=adj.status,
        mode="context_pack",
        filename=f"{slug}_context_pack.json",
        content_type="application/json; charset=utf-8",
        content=canonical_json,
        memory_md=memory_md,
        export_sha256=export_sha256,
        audit_receipt_id=audit_receipt_id,
    )


def build_doctor_report(
    *,
    data_dir: Path,
    skill_dir: Path | None = None,
    store: GovernanceStore | None = None,
    refresh: bool = False,
) -> DoctorReport:
    """Run comprehensive local readiness checks without echoing secrets or calling remote APIs."""
    global _doctor_duckdb_version_cache
    checks: list[DoctorCheckItem] = []

    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    py_ok = (3, 14) <= sys.version_info[:2] < (3, 15)
    checks.append(DoctorCheckItem(check_id="python_version", label="Python Runtime", status="PASS" if py_ok else "FAIL", detail=f"Python {py_ver} (requires >=3.14,<3.15).", blocking=True))

    try:
        if store is not None:
            ro = store._ro_connect()
            mode, fk = ro.execute("PRAGMA journal_mode").fetchone(), ro.execute("PRAGMA foreign_keys").fetchone()
        else:
            data_dir.mkdir(parents=True, exist_ok=True)
            tmp = GovernanceStore(data_dir)
            try:
                con = tmp._connect()
                try:
                    mode, fk = con.execute("PRAGMA journal_mode").fetchone(), con.execute("PRAGMA foreign_keys").fetchone()
                finally:
                    con.close()
            finally:
                tmp.close()
        checks.append(DoctorCheckItem(check_id="sqlite_store", label="SQLite Governance Store", status="PASS", detail=f"cantir_v2.db ready (journal_mode={mode[0] if mode else 'unknown'}, foreign_keys={'ON' if fk and fk[0] == 1 else 'OFF'}).", blocking=True))
    except Exception as exc:
        checks.append(DoctorCheckItem(check_id="sqlite_store", label="SQLite Governance Store", status="FAIL", detail=f"SQLite initialization failed: {exc}", blocking=True))

    try:
        ver_str = None if refresh else _doctor_duckdb_version_cache
        if ver_str is None:
            con = duckdb.connect(":memory:")
            try:
                vr = con.execute("SELECT version()").fetchone()
            finally:
                con.close()
            ver_str = str(vr[0]) if vr else str(duckdb.__version__)
            _doctor_duckdb_version_cache = ver_str
        checks.append(DoctorCheckItem(check_id="duckdb_engine", label="DuckDB Analytics Engine", status="PASS", detail=f"DuckDB {ver_str} ready (read-only Silver materialized table engine).", blocking=True))
    except Exception as exc:
        checks.append(DoctorCheckItem(check_id="duckdb_engine", label="DuckDB Analytics Engine", status="FAIL", detail=f"DuckDB check failed: {exc}", blocking=True))

    try:
        from mcp.server.mcpserver import MCPServer
        from mcp.server.streamable_http_manager import StreamableHTTPSessionManager

        _ = (MCPServer, StreamableHTTPSessionManager)
        checks.append(DoctorCheckItem(check_id="mcp_sdk", label="Python MCP Gateway SDK", status="PASS", detail="mcp.server.mcpserver.MCPServer & StreamableHTTPSessionManager ready.", blocking=True))
    except Exception as exc:
        checks.append(DoctorCheckItem(check_id="mcp_sdk", label="Python MCP Gateway SDK", status="FAIL", detail=f"MCP SDK unavailable: {exc}", blocking=True))

    resolved_skills = skill_dir or default_skill_directory()
    cache_key = _compute_doctor_lockdown_cache_key(resolved_skills)
    cached_bin: tuple[bool, str] | None = None
    if not refresh:
        with _doctor_cache_lock:
            cached_bin = _doctor_binary_cache.get(cache_key)
    if cached_bin is not None:
        web_ok, web_detail = cached_bin
    else:
        web_ok, web_detail = verify_dsh_web_lockdown_with_binary(resolved_skills)
        with _doctor_cache_lock:
            _doctor_binary_cache[cache_key] = (web_ok, web_detail)
    checks.append(DoctorCheckItem(check_id="dsh_web_lockdown", label="DeepSeek Harness Web Profile Lockdown", status="PASS" if web_ok else "FAIL", detail=web_detail, blocking=True))

    missing = [n for n in REQUIRED_LOCAL_SKILL_BUNDLES if not (resolved_skills / n / "SKILL.md").is_file()]
    checks.append(DoctorCheckItem(check_id="local_skills", label="BU-Scoped DE/DA/DS Skill Bundles", status="PASS" if not missing else "FAIL", detail=f"Verified {len(REQUIRED_LOCAL_SKILL_BUNDLES)} local skill bundles ({', '.join(REQUIRED_LOCAL_SKILL_BUNDLES)}; host skill discovery disabled)." if not missing else f"Missing required local skill bundle(s): {', '.join(missing)}", blocking=True))

    key_ok, key_src = _detect_api_key_source()
    checks.append(DoctorCheckItem(check_id="model_credentials", label="Live Model Credentials (Optional for Deterministic Mode)", status="PASS" if key_ok else "WARN", detail=f"API credential configured via {key_src} (live dsh_live execution enabled)." if key_ok else f"No live API key ({key_src}); deterministic_local execution ready without cloud key.", blocking=False))

    p_idx = default_cantir_plugin_entry_path().resolve()
    p_ready = p_idx.is_file() and (p_idx.parent / "client.js").is_file()
    checks.append(DoctorCheckItem(check_id="cantir_ui_plugin", label="Cantir Native Cordis UI Plugin", status="PASS" if p_ready else "FAIL", detail=f"Native Cordis UI plugin ready at {p_idx.parent} (index.js & client.js present)." if p_ready else f"Missing native Cordis UI plugin assets under {p_idx.parent}.", blocking=True))

    return DoctorReport(
        ok=all(c.status != "FAIL" for c in checks if c.blocking),
        app_name="Cantir (ContextOx v2)",
        version=__version__,
        python_version=py_ver,
        bind_host=LOOPBACK_HOST,
        data_dir=str(data_dir),
        checks=checks,
        generated_at=utc_now_rfc3339(),
    )


def _error_json(status_code: int, code: str, message: str, detail: dict[str, Any] | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=ErrorResponse(code=code, message=message, detail=detail, request_id=f"req_{uuid4().hex[:12]}").model_dump(),
    )


def create_app(
    *,
    data_dir: Path | str | None = None,
    port: int = 8765,
    skill_dir: Path | str | None = None,
    dsh_web_pool: DshWebPool | None = None,
    default_model: str = DEFAULT_WEB_MODEL,
    reasoning_effort: str = DEFAULT_WEB_REASONING_EFFORT,
) -> FastAPI:
    """Create the Cantir v2 FastAPI application with mounted loopback MCP Gateway."""
    resolved_data_dir = Path(data_dir).expanduser().resolve() if data_dir else data_directory().resolve()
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
            payload={"receipt_id": receipt.receipt_id, "decision": receipt.decision, "reason_code": receipt.reason_code, "requested_tier": receipt.requested_tier, "tool_name": receipt.tool_name, "target_resource": receipt.target_resource},
        )

    policy = PolicyEngine(store, on_receipt=_publish_policy_receipt)
    decision_store = DecisionStateStore(store)
    mcp_gateway = McpGateway(store=store, policy=policy, events=events, decision_store=decision_store)
    bootstrap_lock = threading.Lock()
    doctor_cache: dict[str, bool | None] = {"ok": None}
    decision_analytics_lock = threading.Lock()
    decision_analytics_cache: dict[tuple[str, str, str], tuple[VarianceWaterfallResult, BudgetSimulationReport]] = {}

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with mcp_gateway.lifespan():
            try:
                yield
            finally:
                if app.state.dsh_web_pool is not None:
                    app.state.dsh_web_pool.shutdown_all()
                store.close()

    app = FastAPI(
        title="Cantir — Cross-BU Federated Coordination Harness API",
        version=__version__,
        description="Local-first Cross-BU Federated Coordination Harness (ContextOx v2) enforcing 4-tier data boundaries, Zone 1 read-only physical cleansing, Dual-BU adjudication, and loopback MCP PEP isolation.",
        lifespan=lifespan,
    )
    app.state.store, app.state.policy, app.state.decision_store, app.state.events = store, policy, decision_store, events
    app.state.dsh_web_pool, app.state.mcp_gateway = dsh_web_pool, mcp_gateway
    app.state.data_dir, app.state.skill_dir = resolved_data_dir, resolved_skill_dir
    app.state.default_model, app.state.reasoning_effort, app.state.front_port = default_model, reasoning_effort, port

    def _combined_rev(ws_id: str) -> int:
        return store.get_workspace_revision(ws_id) + decision_store.get_revision(ws_id)

    def _is_silver_ready(ws: Workspace) -> bool:
        m = {b.bu_id: b.silver_compiled for b in ws.business_units}
        return bool(m.get("ecom_bu") and m.get("fin_bu"))

    def _resolve_actor(
        ws_id: str,
        *,
        query_bu: BuId | None = None,
        query_role: str | None = None,
        body_bu: BuId | None = None,
        body_role: str | None = None,
        default_bu: BuId = "federation_mediator",
        default_role: str = "bu_analyst",
        tool_name: str = "api_actor_check",
    ) -> tuple[BuId, str]:
        """ONE unified actor resolver: lowercases role, rejects query/body conflicts (400) & unknown roles (403)."""
        if query_bu is not None and body_bu is not None and query_bu != body_bu:
            raise StoreValidationError("actor_bu_conflict", "请求中的部门身份标识不一致，安全网关已拒绝执行。")
        q_role = query_role.strip().lower() if query_role is not None else None
        b_role = body_role.strip().lower() if body_role is not None else None
        if q_role is not None and b_role is not None and q_role != b_role:
            raise StoreValidationError("actor_role_conflict", "请求中的角色身份标识不一致，安全网关已拒绝执行。")
        eff_bu: BuId = body_bu if body_bu is not None else (query_bu if query_bu is not None else default_bu)
        eff_role = b_role if b_role is not None else (q_role if q_role is not None else default_role)
        if not eff_role or eff_role not in _ALLOWED_ACTOR_ROLES:
            rcpt = store.append_policy_audit_receipt(
                workspace_id=ws_id,
                bu_id=eff_bu,
                actor_role=eff_role or "unknown",
                tool_name=tool_name,
                target_resource=f"{tool_name}:{ws_id}",
                requested_tier="BOUNDARY_AGGREGATE",
                decision="deny",
                reason_code="invalid_actor_role",
                detail=f"权限网关拒绝请求：当前身份角色未授权访问{_BU_LABEL_ZH.get(eff_bu, '目标部门')}作用域。",
            )
            raise PolicyDeniedError(rcpt, http_status=403)
        return eff_bu, eff_role

    def ensure_default_workspace(*, auto_seed: bool = True) -> Workspace:
        with bootstrap_lock:
            existing = store.list_workspaces()
            if existing:
                ws = existing[0]
            else:
                ws = store.create_workspace(
                    name=DEFAULT_BOOTSTRAP_WORKSPACE_NAME,
                    description="Cross-BU Federated DE Alignment & Governance workspace for Qinglan Outdoor (2026-10 Revenue Bridge & Marketing ROI).",
                    enterprise_name="Qinglan Outdoor (青岚轻户外)",
                )
                events.publish(workspace_id=ws.workspace_id, event_type="workspace_created", phase="setup", title=f"Workspace {ws.name} initialized", detail="Created isolated fin_bu, ecom_bu, and federation_mediator scopes.", payload={"workspace_id": ws.workspace_id})
            if auto_seed and not ws.seeded:
                ds_dir = store.workspace_dataset_dir(ws.workspace_id)
                manifest = seed_finance_ecom_v2(ds_dir, seed=42)
                ws = store.register_seed_manifest(ws.workspace_id, ds_dir, manifest)
                events.publish(workspace_id=ws.workspace_id, event_type="dataset_seeded", phase="zone0_seed", title=f"Seeded {manifest.total_rows:,} dirty rows across {manifest.table_count} tables", detail=f"Deterministic Zone 0 manifest sha256={manifest.manifest_sha256[:12]}…", payload={"total_rows": manifest.total_rows, "table_count": manifest.table_count, "manifest_sha256": manifest.manifest_sha256})
            if auto_seed and ws.seeded and ws.dataset_dir and not _is_silver_ready(ws):
                ds_dir, adb = Path(ws.dataset_dir), store.workspace_analytics_db(ws.workspace_id)
                compiled = {b.bu_id: b.silver_compiled for b in ws.business_units}
                for bu_id in ("ecom_bu", "fin_bu"):
                    if compiled.get(bu_id):
                        continue
                    rec = store.save_cleansing_plan(ws.workspace_id, propose_cleansing_plan(ds_dir, bu_id))  # type: ignore[arg-type]
                    c_resp = store.mark_cleansing_plan_compiled(
                        workspace_id=ws.workspace_id, plan_id=rec.plan_id, bu_id=bu_id, plan_sha256=rec.plan_sha256,  # type: ignore[arg-type]
                        approved_by="bootstrap_baseline", expected_version=rec.version,
                        compile_fn=lambda s, _bu=bu_id: compile_silver_views(ds_dir, _bu, s, adb, store=store, workspace_id=ws.workspace_id),  # type: ignore[arg-type]
                    )
                    events.publish(workspace_id=ws.workspace_id, bu_id=bu_id, event_type="silver_views_compiled", phase="zone1_cleansing", title=f"{bu_id}: auto-compiled baseline {c_resp.compiled.schema_name} tables", detail=f"Materialized baseline read-only Silver tables (quarantined {c_resp.compiled.quarantine_row_count:,} dirty rows).", payload={"plan_id": rec.plan_id, "plan_sha256": c_resp.plan.plan_sha256, "schema_name": c_resp.compiled.schema_name, "idempotent_replay": c_resp.idempotent_replay})  # type: ignore[arg-type]
                ws = store.get_workspace(ws.workspace_id)
            return ws

    app.state.ensure_default_workspace = ensure_default_workspace
    mcp_gateway.mount_on_fastapi(app)

    # ---- Structured Fail-Closed Exception Handlers ----
    for exc_cls, st_code in (
        (StoreNotFoundError, 404), (StoreConflictError, 409), (StoreValidationError, 400),
        (StorePermissionError, 403), (AdapterSecurityError, 403),
    ):
        app.add_exception_handler(exc_cls, lambda _r, exc, s=st_code: _error_json(s, exc.code, exc.message))  # type: ignore[misc]
    app.add_exception_handler(AnalyticsError, lambda _r, exc: _error_json(exc.http_status, exc.code, exc.message, detail=exc.details or None))  # type: ignore[arg-type]
    app.add_exception_handler(PolicyTokenError, lambda _r, exc: _error_json(exc.http_status, exc.code, exc.message))  # type: ignore[arg-type]
    app.add_exception_handler(PolicyDeniedError, lambda _r, exc: _error_json(exc.http_status, exc.receipt.reason_code, exc.receipt.detail, detail={"audit_receipt_id": exc.receipt.receipt_id}))  # type: ignore[arg-type]
    app.add_exception_handler(HTTPException, lambda _r, exc: _error_json(exc.status_code, f"http_{exc.status_code}", exc.detail if isinstance(exc.detail, str) else "Request failed."))  # type: ignore[arg-type]

    err_resp: dict[int | str, dict[str, Any]] = {s: {"model": ErrorResponse} for s in (400, 403, 404, 409)}

    # -----------------------------------------------------------------------
    # 1. System, Bootstrap & Model Settings
    # -----------------------------------------------------------------------

    @app.get("/api/health", response_model=HealthResponse, tags=["system"])
    def get_health() -> HealthResponse:
        key_ok, _ = _detect_api_key_source()
        return HealthResponse(ok=True, service="cantir-v2", brand="Cantir", version=__version__, bind_host=LOOPBACK_HOST, data_dir=str(resolved_data_dir), live_model_configured=key_ok, timestamp=utc_now_rfc3339())

    @app.get("/api/doctor", response_model=DoctorReport, tags=["system"])
    def get_doctor(refresh: bool = Query(default=False)) -> DoctorReport:
        rep = build_doctor_report(data_dir=resolved_data_dir, skill_dir=resolved_skill_dir, store=store, refresh=refresh)
        doctor_cache["ok"] = rep.ok
        return rep

    @app.get("/api/cantir/bootstrap", response_model=CantirBootstrapResponse, tags=["system"])
    def get_cantir_bootstrap(auto_seed: bool = Query(default=True)) -> CantirBootstrapResponse:
        ws = ensure_default_workspace(auto_seed=auto_seed)
        if doctor_cache["ok"] is None:
            doctor_cache["ok"] = build_doctor_report(data_dir=resolved_data_dir, skill_dir=resolved_skill_dir, store=store).ok
        pool: DshWebPool | None = app.state.dsh_web_pool
        if pool is not None:
            raw_insts = pool.status_for_workspace(ws.workspace_id, include_rss=True) if isinstance(pool, DshWebPool) else pool.status_for_workspace(ws.workspace_id)
            eff_model, eff_effort = pool.default_model, pool.reasoning_effort
        else:
            raw_insts = [
                {"workspace_id": ws.workspace_id, "bu_id": bu_id, "bu_slug": slug, "mcp_scope": BU_TO_MCP_SCOPE[bu_id], "status": "stopped", "pid": None, "port": None, "rss_mb": None, "public_url": f"http://{LOOPBACK_HOST}:{app.state.front_port}/bu/{slug}/", "path_prefix": f"/bu/{slug}/"}
                for slug, bu_id in SLUG_TO_BU_ID.items()
            ]
            eff_model, eff_effort = app.state.default_model, app.state.reasoning_effort
        key_ok, key_src = _detect_api_key_source()
        return CantirBootstrapResponse(
            workspace_id=ws.workspace_id, workspace_name=ws.name, enterprise_name=ws.enterprise_name,
            seeded=ws.seeded, silver_ready=_is_silver_ready(ws), total_rows=ws.total_rows, table_count=ws.table_count,
            bu_instances=[DshWebInstanceStatus(**i) for i in raw_insts], doctor_ok=bool(doctor_cache["ok"]),
            lockdown_summary=LockdownSummary(disabled_plugin_count=len(WEB_LOCKDOWN_DISABLED_PLUGINS)),
            default_model=eff_model, reasoning_effort=eff_effort, api_key_configured=key_ok, api_key_source=key_src,
            ui_pack=_build_ui_pack(),
        )

    def _settings_response(raw: dict[str, Any]) -> ModelSettingsResponse:
        key_ok, key_src = _detect_api_key_source()
        return ModelSettingsResponse(
            provider=raw["provider"], model=raw["model"], base_url=raw.get("base_url"),
            api_key_configured=key_ok, api_key_source=key_src, default_execution_mode=raw["default_execution_mode"],  # type: ignore[arg-type]
            dsh_live_ready=key_ok, lockdown_verified=True, telemetry_disabled=True,
        )

    @app.get("/api/settings", response_model=ModelSettingsResponse, tags=["settings"])
    def get_settings() -> ModelSettingsResponse:
        return _settings_response(store.get_model_settings_raw())

    @app.put("/api/settings", response_model=ModelSettingsResponse, responses=err_resp, tags=["settings"])
    def update_settings(payload: ModelSettingsUpdateRequest) -> ModelSettingsResponse:
        upd_url = "base_url" in payload.model_fields_set
        clean_url = _validate_settings_base_url(payload.base_url) if upd_url else None
        raw = store.update_model_settings_raw(
            provider=payload.provider, model=payload.model, base_url=clean_url,
            update_base_url=upd_url, default_execution_mode=payload.default_execution_mode,
        )
        return _settings_response(raw)

    # -----------------------------------------------------------------------
    # 2. Workspaces, Seeding, Sources, Uploads & Read-Only DB Connections
    # -----------------------------------------------------------------------

    @app.get("/api/workspaces", response_model=WorkspaceListResponse, tags=["workspaces"])
    def list_workspaces() -> WorkspaceListResponse:
        return WorkspaceListResponse(workspaces=store.list_workspaces())

    @app.post("/api/workspaces", response_model=Workspace, status_code=201, responses=err_resp, tags=["workspaces"])
    def create_workspace(payload: WorkspaceCreateRequest) -> Workspace:
        ws = store.create_workspace(name=payload.name, description=payload.description, enterprise_name=payload.enterprise_name)
        events.publish(workspace_id=ws.workspace_id, event_type="workspace_created", phase="setup", title=f"Workspace {ws.name} initialized", detail="Created isolated fin_bu, ecom_bu, and federation_mediator scopes.", payload={"workspace_id": ws.workspace_id})
        return ws

    @app.get("/api/workspaces/{ws_id}", response_model=Workspace, responses=err_resp, tags=["workspaces"])
    def get_workspace(ws_id: str) -> Workspace:
        return store.get_workspace(ws_id)

    @app.post("/api/workspaces/{ws_id}/seed", response_model=SeedWorkspaceResponse, responses=err_resp, tags=["workspaces"])
    def seed_workspace(ws_id: str, payload: SeedWorkspaceRequest | None = None) -> SeedWorkspaceResponse:
        req = payload or SeedWorkspaceRequest()
        store.get_workspace(ws_id)
        ds_dir = store.workspace_dataset_dir(ws_id)
        manifest = seed_finance_ecom_v2(ds_dir, seed=req.seed)
        ws = store.register_seed_manifest(ws_id, ds_dir, manifest)
        events.publish(workspace_id=ws_id, event_type="dataset_seeded", phase="zone0_seed", title=f"Seeded {manifest.total_rows:,} dirty rows across {manifest.table_count} tables", detail=f"Deterministic Zone 0 manifest sha256={manifest.manifest_sha256[:12]}…", payload={"total_rows": manifest.total_rows, "table_count": manifest.table_count, "manifest_sha256": manifest.manifest_sha256})
        return SeedWorkspaceResponse(workspace=ws, manifest=manifest, sources=store.annotate_sources_for_bu(ws_id, "fin_bu"))

    @app.get("/api/workspaces/{ws_id}/sources", response_model=SourceListResponse, responses=err_resp, tags=["sources"])
    def list_sources(ws_id: str, actor_bu: BuId = Query(default="fin_bu"), actor_role: str = Query(default="bu_analyst")) -> SourceListResponse:
        store.get_workspace(ws_id)
        eff_bu, eff_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, default_bu="fin_bu", tool_name="list_sources")
        active = {g.target_resource for g in store.list_active_grants(ws_id, grantee_bu=eff_bu)}
        org_active = {g.target_table for g in store.list_org_grants(ws_id, grantee_bu=eff_bu, active_only=True)}
        sources = store.annotate_sources_for_bu(ws_id, eff_bu, active_grant_resources=active, actor_role=eff_role, active_org_grant_resources=org_active)
        return SourceListResponse(workspace_id=ws_id, actor_bu=eff_bu, actor_role=eff_role, sources=sources)

    def _validate_readonly_db_connection(payload: DbConnectionCreateRequest) -> tuple[int | None, DbConnectionStatus, str, str]:
        if not payload.readonly_mode:
            raise StoreValidationError("readonly_mode_required", "仅允许只读模式（readonly_mode=true）连接数据源，严禁修改源库。")
        host_c, db_c = payload.host.strip(), payload.database.strip()
        if ".." in db_c or "\x00" in db_c or "\x00" in host_c:
            raise StoreValidationError("invalid_connection_target", "数据库连接参数包含非法路径字符，已拒绝接入。")
        if payload.adapter_kind == "duckdb_local":
            if db_c == ":memory:":
                con = duckdb.connect(":memory:")
                try:
                    ver = con.execute("SELECT version()").fetchone()
                finally:
                    con.close()
                return None, "connected", "只读引擎已连通", f"本地 DuckDB 只读引擎验证通过（{ver[0] if ver else duckdb.__version__}，零源库写入）。"
            if "/" in db_c or "\\" in db_c:
                cand = Path(db_c).expanduser().resolve()
                if resolved_data_dir not in cand.parents and cand != resolved_data_dir:
                    raise StoreValidationError("duckdb_path_outside_workspace", "本地 DuckDB 仅允许连接工作区数据目录内的只读文件或逻辑库名。")
            return None, "connected", "本地只读库已就绪", f"已登记本地 DuckDB 只读库 `{db_c}`（仅只读查询，源库零修改）。"
        eff_port = payload.port if payload.port is not None else (8123 if payload.adapter_kind == "clickhouse_http" else 5432)
        lbl = "ClickHouse HTTP" if payload.adapter_kind == "clickhouse_http" else "PostgreSQL"
        if host_c in ("127.0.0.1", "localhost"):
            try:
                with socket.create_connection(("127.0.0.1", eff_port), timeout=0.4):
                    return eff_port, "connected", "本地只读端口已连通", f"{lbl} 只读探测通过（127.0.0.1:{eff_port}/{db_c}，密码不落盘）。"
            except OSError:
                return eff_port, "configured_readonly", "已通过只读校验（待机）", f"已通过 {lbl} 只读参数校验并登记（127.0.0.1:{eff_port}/{db_c} 当前未监听）。"
        return eff_port, "configured_readonly", "已登记只读配置", f"已通过 {lbl} 只读连接安全校验并登记（{host_c}:{eff_port}/{db_c}，密码不落盘）。"

    @app.post(
        "/api/workspaces/{ws_id}/uploads",
        response_model=UploadedFileRecord,
        status_code=201,
        responses=err_resp,
        tags=["kb-pipeline"],
        openapi_extra={"requestBody": {"required": True, "content": {"application/json": {"schema": UploadFileJsonRequest.model_json_schema()}, "multipart/form-data": {"schema": {"type": "object", "required": ["file"], "properties": {"file": {"type": "string", "format": "binary"}, "bu_id": {"type": "string", "default": "ecom_bu"}, "kind": {"type": "string", "default": "auto"}, "description": {"type": "string", "default": ""}}}}}}},
    )
    async def upload_workspace_file(
        ws_id: str,
        request: Request,
        actor_bu: BuId | None = Query(default=None),
        actor_role: str | None = Query(default=None),
    ) -> UploadedFileRecord:
        await asyncio.to_thread(store.get_workspace, ws_id)
        ctype = (request.headers.get("content-type") or "").lower()
        if "multipart/form-data" in ctype:
            form = await request.form()
            try:
                up = form.get("file")
                if up is None or not hasattr(up, "read"):
                    raise StoreValidationError("missing_upload_file", "multipart 上传缺少 file 字段。")
                filename = str(getattr(up, "filename", "") or "")
                raw_bytes = await up.read(MAX_UPLOAD_BYTES + 1)
                if len(raw_bytes) > MAX_UPLOAD_BYTES:
                    raise StoreValidationError("upload_too_large", "上传文件超过 10 MiB 上限。")
                bu_raw, kind_raw, desc_raw, tier_raw = str(form.get("bu_id") or "ecom_bu"), str(form.get("kind") or "auto"), str(form.get("description") or ""), str(form.get("access_tier") or "SHARED_CONTRACT")
                if bu_raw not in ("fin_bu", "ecom_bu", "federation_mediator"):
                    raise StoreValidationError("invalid_bu_id", f"无效的部门标识：{bu_raw!r}")
                if tier_raw not in ("PRIVATE_NEVER_CROSS", "ELEVATION_GATED", "BOUNDARY_AGGREGATE", "SHARED_CONTRACT"):
                    raise StoreValidationError("invalid_access_tier", f"无效的权限分级：{tier_raw!r}")
            finally:
                await form.close()
            _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, body_bu=bu_raw, tool_name="upload_file")  # type: ignore[arg-type]
            rec = await asyncio.to_thread(store.save_uploaded_file, workspace_id=ws_id, filename=filename, raw_bytes=raw_bytes, bu_id=bu_raw, kind=kind_raw, description=desc_raw, access_tier=tier_raw)  # type: ignore[arg-type]
        else:
            try:
                raw_json = await request.json()
            except Exception as exc:
                raise StoreValidationError("invalid_json_body", "上传请求体必须是合法 JSON 或 multipart 表单。") from exc
            try:
                req = UploadFileJsonRequest.model_validate(raw_json)
            except ValidationError as exc:
                raise StoreValidationError("invalid_upload_payload", f"上传参数校验失败：{exc.errors()[0].get('msg', 'invalid')}") from exc
            _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, body_bu=req.bu_id, tool_name="upload_file")

            def _decode_and_save() -> UploadedFileRecord:
                if req.content_base64 is not None:
                    b64 = req.content_base64.strip()
                    if "," in b64 and b64.lower().startswith("data:"):
                        b64 = b64.split(",", 1)[1]
                    try:
                        data = base64.b64decode(b64, validate=True)
                    except Exception as exc:
                        raise StoreValidationError("invalid_base64_upload", "Base64 文件内容解码失败。") from exc
                elif req.content_text is not None:
                    data = req.content_text.encode("utf-8")
                else:
                    raise StoreValidationError("missing_upload_content", "请提供 content_text 或 content_base64 文件内容。")
                return store.save_uploaded_file(workspace_id=ws_id, filename=req.filename, raw_bytes=data, bu_id=req.bu_id, kind=req.kind, description=req.description, access_tier=req.access_tier)

            rec = await asyncio.to_thread(_decode_and_save)

        await asyncio.to_thread(events.publish, workspace_id=ws_id, bu_id=rec.bu_id, event_type="kb_source_uploaded", phase="kb_ingest", title=f"已上传知识文件：{rec.filename}", detail=f"格式 {rec.kind.upper()} · {rec.row_count:,} 行 / {rec.column_count} 列 · 映射表名 {rec.table_name}", payload={"upload_id": rec.upload_id, "filename": rec.filename, "table_name": rec.table_name, "kind": rec.kind, "row_count": rec.row_count, "sha256": rec.sha256})
        await asyncio.to_thread(events.publish, workspace_id=ws_id, bu_id=rec.bu_id, event_type="kb_catalog_updated", phase="kb_catalog", title=f"知识库待治理收件箱已新增文件：{rec.filename}", detail=f"类型 {rec.kind.upper()} · {rec.byte_size:,} 字节", payload={"action": "upload_created", "upload_id": rec.upload_id, "filename": rec.filename, "kind": rec.kind, "emitted_at": utc_now_rfc3339()})
        return rec

    @app.get("/api/workspaces/{ws_id}/connections", response_model=DbConnectionListResponse, responses=err_resp, tags=["kb-pipeline"])
    def list_db_connections(ws_id: str) -> DbConnectionListResponse:
        return DbConnectionListResponse(workspace_id=ws_id, connections=store.list_db_connections(ws_id))

    @app.post("/api/workspaces/{ws_id}/connections", response_model=DbConnectionRecord, status_code=201, responses=err_resp, tags=["kb-pipeline"])
    def create_db_connection(ws_id: str, payload: DbConnectionCreateRequest, actor_bu: BuId | None = Query(default=None), actor_role: str | None = Query(default=None)) -> DbConnectionRecord:
        store.get_workspace(ws_id)
        _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, body_bu=payload.bu_id, tool_name="create_db_connection")
        eff_port, status, status_zh, health_msg = _validate_readonly_db_connection(payload)
        rec = store.create_db_connection(workspace_id=ws_id, name=payload.name, adapter_kind=payload.adapter_kind, bu_id=payload.bu_id, host=payload.host, port=eff_port, database=payload.database, username=payload.username, readonly_mode=payload.readonly_mode, status=status, status_zh=status_zh, health_message_zh=health_msg)
        events.publish(workspace_id=ws_id, bu_id=rec.bu_id, event_type="kb_connection_added", phase="kb_ingest", title=f"已登记只读数据库：{rec.name}（{rec.adapter_kind}）", detail=rec.health_message_zh, payload={"connection_id": rec.connection_id, "adapter_kind": rec.adapter_kind, "database": rec.database, "status": rec.status})
        return rec

    @app.get(
        "/api/workspaces/{ws_id}/sources/{table_name}/preview",
        response_model=SourcePreviewResponse,
        responses={400: {"model": ErrorResponse}, 403: {"model": PreviewDeniedResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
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
        store.get_workspace(ws_id)
        eff_bu, eff_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, default_bu="ecom_bu", tool_name="kb_preview_source_sample")
        is_sa = eff_role == "super_admin"
        if not is_sa and stage == "raw":
            elev = policy.check_org_elevation_preview(workspace_id=ws_id, actor_bu=eff_bu, actor_role=eff_role, table_name=table_name)
            if elev is not None:
                _grant, rcpt, owner, _sha = elev
                up = store.get_uploaded_file(ws_id, table_name)
                if up is not None:
                    tr, cols, rows, hl = store.read_uploaded_file_preview(ws_id, up, limit=limit, elevation_mask=True)
                    return SourcePreviewResponse(workspace_id=ws_id, table_name=up.table_name, stage="raw", actor_bu=eff_bu, owner_bu=up.bu_id, access_tier=up.access_tier, total_rows=tr, columns=cols, rows=rows, dirty_highlights=hl, receipt_id=rcpt.receipt_id)
                tr, cols, rows, hl = store.read_raw_source_preview_rows(ws_id, table_name, limit=limit, elevation_mask=True)
                return SourcePreviewResponse(workspace_id=ws_id, table_name=table_name, stage="raw", actor_bu=eff_bu, owner_bu=owner, access_tier="ELEVATION_GATED", total_rows=tr, columns=cols, rows=rows, dirty_highlights=hl, receipt_id=rcpt.receipt_id)

        preview, denied = execute_pep_guarded_preview(
            store, policy, workspace_id=ws_id, actor_bu=eff_bu, table_name=table_name, stage=stage,
            limit=limit, actor_role=eff_role, allow_super_admin_workbench_bypass=is_sa,
        )
        return JSONResponse(status_code=403, content=denied.model_dump()) if denied is not None else preview

    # -----------------------------------------------------------------------
    # 3. Knowledge Base v2 & Governed Construction Pipeline
    # -----------------------------------------------------------------------

    @app.get("/api/workspaces/{ws_id}/kb/pipeline", response_model=KbPipelineResponse, responses=err_resp, tags=["kb-pipeline"])
    def get_kb_pipeline(ws_id: str, actor_bu: BuId = Query(default="federation_mediator"), actor_role: str = Query(default="bu_analyst")) -> KbPipelineResponse:
        store.get_workspace(ws_id)
        eff_bu, eff_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="kb_get_pipeline_status")
        return store.get_kb_pipeline_state(ws_id, actor_bu=eff_bu, actor_role=eff_role)

    @app.get("/api/workspaces/{ws_id}/kb/entries", response_model=KbEntryListResponse, responses=err_resp, tags=["kb-pipeline"])
    def list_kb_entries(ws_id: str) -> KbEntryListResponse:
        all_e = store.list_kb_entries(ws_id)
        return KbEntryListResponse(workspace_id=ws_id, entries=all_e, active_entries=[e for e in all_e if e.status == "active"], archived_versions=[e for e in all_e if e.status != "active"])

    @app.get("/api/workspaces/{ws_id}/kb/catalog", response_model=KbCatalogResponse, responses=err_resp, tags=["kb-v2"])
    def get_kb_catalog(
        ws_id: str, request: Request, response: Response,
        actor_bu: BuId = Query(default="federation_mediator"), actor_role: str = Query(default="bu_analyst"),
        library_scope: KbLibraryScopeFilter = Query(default="all"), include_content: bool = Query(default=True),
        limit: int | None = Query(default=None, ge=1, le=200), cursor: str | None = Query(default=None),
    ) -> Any:
        store.get_workspace(ws_id)
        eff_bu, eff_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="kb_list_knowledge_base")
        if (nm := _etag_gate(request, response, _combined_rev(ws_id), "kb_catalog", eff_bu, eff_role, library_scope, "1" if include_content else "0", str(limit or ""), cursor or "")) is not None:
            return nm
        return store.get_kb_catalog(ws_id, actor_bu=eff_bu, actor_role=eff_role, library_scope=library_scope, include_content=include_content, limit=limit, cursor=cursor)

    @app.get("/api/workspaces/{ws_id}/kb/assets/{asset_id}", response_model=KbAssetDetailResponse, responses=err_resp, tags=["kb-v2"])
    def get_kb_asset_detail(ws_id: str, asset_id: str, actor_bu: BuId = Query(default="federation_mediator"), actor_role: str = Query(default="bu_analyst")) -> KbAssetDetailResponse:
        store.get_workspace(ws_id)
        eff_bu, eff_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="kb_read_asset")
        asset = store.get_kb_asset(ws_id, asset_id, actor_bu=eff_bu, actor_role=eff_role)
        rcpt = store.append_policy_audit_receipt(workspace_id=ws_id, bu_id=eff_bu, actor_role=eff_role, tool_name="kb_read_asset", target_resource=f"kb_asset:{asset.asset_id}", requested_tier=asset.access_tier, decision="allow", reason_code="kb_asset_read_allowed", detail=f"读取受控知识资产《{asset.title_zh}》（{asset.asset_id} · {asset.version}）。")
        policy._emit_receipt(rcpt)
        return KbAssetDetailResponse(asset=asset, receipt_id=rcpt.receipt_id)

    @app.post("/api/workspaces/{ws_id}/kb/assets", response_model=KbAssetRecord, status_code=201, responses=err_resp, tags=["kb-v2"])
    def create_kb_asset(ws_id: str, payload: KbAssetCreateRequest, actor_bu: BuId | None = Query(default=None), actor_role: str | None = Query(default=None)) -> KbAssetRecord:
        store.get_workspace(ws_id)
        caller_bu: BuId | None = None
        caller_role = "bu_analyst"
        if actor_bu is not None or actor_role is not None:
            caller_bu, caller_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, default_bu=payload.owner_bu, tool_name="create_kb_asset")
        rec = store.create_kb_asset(
            workspace_id=ws_id, title_zh=payload.title_zh, asset_kind=payload.asset_kind, library_scope=payload.library_scope,
            summary_zh=payload.summary_zh, content_md=payload.content_md, access_tier=payload.access_tier, owner_bu=payload.owner_bu,
            bound_tables=payload.bound_tables, bound_fields=payload.bound_fields, keywords=payload.keywords,
            mime_type=payload.mime_type, media_svg=payload.media_svg, source_upload_id=payload.source_upload_id,
            caller_bu=caller_bu, caller_role=caller_role,
        )
        events.publish(workspace_id=ws_id, bu_id=rec.owner_bu, event_type="kb_catalog_updated", phase="kb_catalog", title=f"知识库新增{'业务词典' if rec.asset_kind == 'glossary' else '文档/多模态'}资产：{rec.title_zh}", detail=f"归属库 {rec.library_scope} · 已建 SQLite FTS5 BM25 索引", payload={"action": "asset_created", "asset_id": rec.asset_id, "asset_kind": rec.asset_kind, "library_scope": rec.library_scope, "title_zh": rec.title_zh, "emitted_at": utc_now_rfc3339()})
        return rec

    @app.get("/api/workspaces/{ws_id}/kb/search", response_model=KbSearchResponse, responses=err_resp, tags=["kb-v2"])
    def search_kb(
        ws_id: str, q: str = Query(default="", max_length=300),
        actor_bu: BuId = Query(default="federation_mediator"), actor_role: str = Query(default="bu_analyst"),
        library_scope: KbLibraryScopeFilter = Query(default="all"), limit: int = Query(default=10, ge=1, le=50),
    ) -> KbSearchResponse:
        store.get_workspace(ws_id)
        eff_bu, eff_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="kb_search_knowledge")
        cleaned_q = q.strip()
        hits = store.search_kb_bm25(ws_id, query=cleaned_q, actor_bu=eff_bu, actor_role=eff_role, library_scope=library_scope, limit=limit)
        rcpt = store.append_policy_audit_receipt(workspace_id=ws_id, bu_id=eff_bu, actor_role=eff_role, tool_name="kb_search_knowledge", target_resource=f"kb_search:{library_scope}", requested_tier="SHARED_CONTRACT", decision="allow", reason_code="kb_bm25_search_allowed", detail=f"SQLite FTS5 BM25 检索完成（scope={library_scope}，命中 {len(hits)} 条受控资产）。")
        policy._emit_receipt(rcpt)
        return KbSearchResponse(workspace_id=ws_id, query=cleaned_q, engine="sqlite_fts5_bm25", total_hits=len(hits), hits=hits, receipt_id=rcpt.receipt_id)

    @app.get("/api/workspaces/{ws_id}/kb/graph", response_model=KbGraphResponse, responses=err_resp, tags=["kb-v2"])
    def get_kb_graph(
        ws_id: str, request: Request, response: Response,
        actor_bu: BuId = Query(default="federation_mediator"), actor_role: str = Query(default="bu_analyst"),
        library_scope: KbLibraryScopeFilter = Query(default="all"), include_fields: bool = Query(default=False),
        expand_node_id: str | None = Query(default=None), focus_node_id: str | None = Query(default=None),
        max_nodes: int = Query(default=120, ge=10, le=300),
    ) -> Any:
        store.get_workspace(ws_id)
        eff_bu, eff_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="kb_get_knowledge_graph")
        if (nm := _etag_gate(request, response, _combined_rev(ws_id), "kb_graph", eff_bu, eff_role, library_scope, "1" if include_fields else "0", expand_node_id or "", focus_node_id or "", str(max_nodes))) is not None:
            return nm
        return store.build_kb_graph(ws_id, actor_bu=eff_bu, actor_role=eff_role, library_scope=library_scope, include_fields=include_fields, expand_node_id=expand_node_id, max_nodes=max_nodes, focus_node_id=focus_node_id)

    @app.get("/api/workspaces/{ws_id}/kb/entries/{entry_id}/view-data", response_model=KbEntryViewDataResponse, responses=err_resp, tags=["kb-pipeline"])
    def get_kb_entry_view_data(ws_id: str, entry_id: str, actor_bu: BuId = Query(default="federation_mediator"), actor_role: str = Query(default="bu_analyst"), limit: int = Query(default=20, ge=1, le=50)) -> KbEntryViewDataResponse:
        store.get_workspace(ws_id)
        eff_bu, eff_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="kb_entry_view_data")
        entry, cols, rows, lineage, views = store.build_kb_entry_view_data(ws_id, entry_id, actor_bu=eff_bu, actor_role=eff_role, limit=limit)
        rcpt = store.append_policy_audit_receipt(workspace_id=ws_id, bu_id=eff_bu, actor_role=eff_role, tool_name="kb_entry_view_data", target_resource=f"kb_entry:{entry.entry_id}", requested_tier="BOUNDARY_AGGREGATE", decision=("redact" if eff_role == "super_admin" else "allow"), reason_code="kb_entry_view_data_allowed", detail=f"读取企业知识库「{entry.title_zh}」多视图实时数据与血缘图（返回 {len(rows)} 行，k≥10 匿名保护）。", dataset_sha256=entry.schema_sha256)
        policy._emit_receipt(rcpt)
        return KbEntryViewDataResponse(workspace_id=ws_id, entry_id=entry.entry_id, entity_name_zh=entry.entity_name_zh or entry.title_zh, data_columns=cols, data_rows=rows, lineage=lineage, saved_views=views, receipt_id=rcpt.receipt_id)

    @app.post("/api/workspaces/{ws_id}/kb/entries/{entry_id}/views", response_model=KbSavedViewRecord, status_code=201, responses=err_resp, tags=["kb-pipeline"])
    def create_kb_entry_view(ws_id: str, entry_id: str, payload: KbSavedViewCreateRequest, actor_bu: BuId = Query(default="federation_mediator"), actor_role: str = Query(default="bu_analyst")) -> KbSavedViewRecord:
        store.get_workspace(ws_id)
        eff_bu, _ = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="kb_saved_view_create")
        rec = store.create_kb_saved_view(ws_id, entry_id, name_zh=payload.name_zh, view_type=payload.view_type, group_by=payload.group_by, filter_tier=payload.filter_tier, visible_columns=payload.visible_columns)
        events.publish(workspace_id=ws_id, bu_id=eff_bu, event_type="kb_views_updated", phase="kb_views", title=f"知识库新增自定义视图：{rec.name_zh}", detail=f"视图类型 {rec.view_type} · 已持久化至工作区知识库配置。", payload={"entry_id": entry_id, "view_id": rec.view_id, "action": "created", "view_type": rec.view_type})
        return rec

    @app.delete("/api/workspaces/{ws_id}/kb/entries/{entry_id}/views/{view_id}", response_model=KbSavedViewDeleteResponse, responses=err_resp, tags=["kb-pipeline"])
    def delete_kb_entry_view(ws_id: str, entry_id: str, view_id: str, actor_bu: BuId = Query(default="federation_mediator"), actor_role: str = Query(default="bu_analyst")) -> KbSavedViewDeleteResponse:
        store.get_workspace(ws_id)
        eff_bu, _ = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="kb_saved_view_delete")
        resp = store.delete_kb_saved_view(ws_id, entry_id, view_id)
        events.publish(workspace_id=ws_id, bu_id=eff_bu, event_type="kb_views_updated", phase="kb_views", title=f"已删除自定义知识库视图（{view_id}）", detail="知识库视图配置已同步更新。", payload={"entry_id": entry_id, "view_id": view_id, "action": "deleted"})
        return resp

    @app.post("/api/workspaces/{ws_id}/kb/entries/{entry_id}/clone-draft", response_model=KbCloneDraftResponse, responses=err_resp, tags=["kb-pipeline"])
    def clone_kb_entry_to_draft(ws_id: str, entry_id: str, payload: KbCloneDraftRequest | None = Body(default=None), actor_bu: BuId = Query(default="federation_mediator"), actor_role: str = Query(default="bu_analyst")) -> KbCloneDraftResponse:
        store.get_workspace(ws_id)
        eff_bu, _ = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="kb_clone_draft")
        resp = store.clone_kb_entry_to_draft(workspace_id=ws_id, entry_id=entry_id, entity_name_zh=(payload.entity_name_zh if payload else None))
        d = resp.schema_draft
        events.publish(workspace_id=ws_id, bu_id=eff_bu, event_type="kb_schema_updated", phase="kb_schema", title=f"已基于现有知识库克隆草案（v{d.version}）", detail=f"模型「{d.entity_name_zh}」· 已载入 {sum(1 for f in d.fields if f.selected)} 个字段 · 指纹 {d.schema_sha256[:12]}…", payload={"draft_id": d.draft_id, "version": d.version, "schema_sha256": d.schema_sha256, "status": d.status, "cloned_from_entry_id": resp.cloned_from_entry_id})
        events.publish(workspace_id=ws_id, bu_id=eff_bu, event_type="kb_tables_updated", phase="kb_canvas", title=f"已同步知识库关联源表至画布（{len(resp.selected_tables)} 张）", detail=f"关联源表：{', '.join(resp.selected_tables) if resp.selected_tables else '（未变更）'}", payload={"workspace_id": ws_id, "tables": resp.selected_tables, "selected_tables": resp.selected_tables, "source": "clone_draft", "cloned_from_entry_id": resp.cloned_from_entry_id})
        return resp

    @app.put("/api/workspaces/{ws_id}/kb/canvas-tables", response_model=KbCanvasTablesResponse, responses=err_resp, tags=["kb-pipeline"])
    def update_kb_canvas_tables(ws_id: str, payload: KbCanvasTablesUpdateRequest, actor_bu: BuId = Query(default="federation_mediator"), actor_role: str = Query(default="bu_analyst")) -> KbCanvasTablesResponse:
        store.get_workspace(ws_id)
        eff_bu, _ = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="kb_select_workspace_tables")
        resp = store.update_workspace_canvas_tables(workspace_id=ws_id, tables=payload.tables, source=payload.source)
        events.publish(workspace_id=ws_id, bu_id=eff_bu, event_type="kb_tables_updated", phase="kb_canvas", title=f"知识库多表画布已更新（共 {len(resp.tables)} 张表）", detail=f"来源：{'拖拽编排' if payload.source == 'user_drag' else 'AI 协同'} · {', '.join(resp.tables) if resp.tables else '（空画布）'}", payload={"workspace_id": ws_id, "tables": resp.tables, "selected_tables": resp.tables, "source": payload.source, "updated_at": resp.updated_at})
        return resp

    @app.put("/api/workspaces/{ws_id}/kb/schema-draft", response_model=KbSchemaDraftRecord, responses=err_resp, tags=["kb-pipeline"])
    def update_kb_schema_draft(ws_id: str, payload: KbSchemaDraftUpdateRequest, actor_bu: BuId = Query(default="federation_mediator"), actor_role: str = Query(default="bu_analyst")) -> KbSchemaDraftRecord:
        store.get_workspace(ws_id)
        eff_bu, _ = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="kb_propose_json_schema")
        draft = store.update_kb_schema_draft(workspace_id=ws_id, entity_name_zh=payload.entity_name_zh, fields=payload.fields)
        events.publish(workspace_id=ws_id, bu_id=eff_bu, event_type="kb_schema_updated", phase="kb_schema", title=f"知识库 JSON 字段草案已保存（v{draft.version}）", detail=f"模型「{draft.entity_name_zh}」· 已选 {sum(1 for f in draft.fields if f.selected)}/{len(draft.fields)} 字段 · 哈希 {draft.schema_sha256[:12]}…", payload={"draft_id": draft.draft_id, "version": draft.version, "schema_sha256": draft.schema_sha256, "status": draft.status})
        return draft

    @app.post("/api/workspaces/{ws_id}/kb/push-review", response_model=KbSchemaDraftRecord, responses=err_resp, tags=["kb-pipeline"])
    def push_kb_schema_review(ws_id: str, payload: KbPushReviewRequest, actor_bu: BuId = Query(default="federation_mediator"), actor_role: str = Query(default="bu_analyst")) -> KbSchemaDraftRecord:
        store.get_workspace(ws_id)
        eff_bu, _ = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="kb_push_review")
        draft = store.push_kb_schema_for_review(workspace_id=ws_id, schema_sha256=payload.schema_sha256, note=payload.note)
        events.publish(workspace_id=ws_id, bu_id=eff_bu, event_type="kb_review_pushed", phase="kb_business_confirm", title=f"已推送 JSON 结构 v{draft.version} 至双部门业务确认", detail=f"锁定结构哈希 {draft.schema_sha256[:12]}…，等待财务部与电商部在同一工作区内完成口径签字。", payload={"draft_id": draft.draft_id, "version": draft.version, "schema_sha256": draft.schema_sha256})
        return draft

    @app.post("/api/workspaces/{ws_id}/kb/business-confirm", response_model=KbBusinessConfirmResponse, responses=err_resp, tags=["kb-pipeline"])
    def confirm_kb_business(
        ws_id: str,
        payload: KbBusinessConfirmRequest,
        actor_bu: BuId | None = Query(default=None),
        actor_role: str | None = Query(default=None),
    ) -> KbBusinessConfirmResponse:
        store.get_workspace(ws_id)
        eff_bu, eff_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, body_bu=payload.actor_bu, tool_name="kb_business_confirm")
        if eff_role == "super_admin" or eff_bu != payload.actor_bu:
            rcpt = store.append_policy_audit_receipt(workspace_id=ws_id, bu_id=eff_bu, actor_role=eff_role, tool_name="kb_business_confirm", target_resource=f"kb_draft:{ws_id}", requested_tier="SHARED_CONTRACT", decision="deny", reason_code="kb_business_confirm_forbidden", detail=f"双部门口径确认禁止跨部门或超级管理员代签，请切换至{_BU_LABEL_ZH.get(payload.actor_bu, payload.actor_bu)}业务身份后独立确认。", dataset_sha256=payload.schema_sha256)
            policy._emit_receipt(rcpt)
            raise PolicyDeniedError(rcpt, http_status=403)
        resp = store.confirm_kb_schema_business(workspace_id=ws_id, actor_bu=payload.actor_bu, decision=payload.decision, version=payload.version, schema_sha256=payload.schema_sha256, note=payload.note, caller_bu=eff_bu, caller_role=eff_role)
        if not resp.idempotent_replay:
            bu_zh = _BU_LABEL_ZH.get(payload.actor_bu, payload.actor_bu)
            rcpt = store.append_policy_audit_receipt(workspace_id=ws_id, bu_id=payload.actor_bu, actor_role=eff_role, tool_name="kb_business_confirm", target_resource=f"kb_draft:{resp.schema_draft.draft_id}", requested_tier="SHARED_CONTRACT", decision="allow", reason_code="kb_business_confirmed" if payload.decision == "approved" else "kb_business_rejected", detail=f"{bu_zh}对知识库草案 v{payload.version}（{payload.schema_sha256[:12]}…）记录了「{'同意' if payload.decision == 'approved' else '退回修订'}」签字。", dataset_sha256=payload.schema_sha256)
            policy._emit_receipt(rcpt)
            events.publish(workspace_id=ws_id, bu_id=payload.actor_bu, event_type="kb_business_confirmed", phase="kb_business_confirm", title=f"{bu_zh}已完成口径确认" if payload.decision == "approved" else f"{bu_zh}已退回 JSON 草案修订", detail="财务部与电商部双方均已确认，高权限终审入库已解锁！" if resp.final_approval_unlocked else f"当前草案状态：{resp.schema_draft.status}（需双方共同确认方可解锁终审）。", payload={"confirmation_id": resp.confirmation.confirmation_id, "actor_bu": payload.actor_bu, "decision": payload.decision, "version": payload.version, "schema_sha256": payload.schema_sha256, "final_approval_unlocked": resp.final_approval_unlocked})
        return resp

    @app.post("/api/workspaces/{ws_id}/kb/final-approve", response_model=KbFinalApproveResponse, responses=err_resp, tags=["kb-pipeline"])
    def final_approve_kb(
        ws_id: str,
        payload: KbFinalApproveRequest,
        actor_bu: BuId | None = Query(default=None),
        actor_role: str | None = Query(default=None),
    ) -> Any:
        store.get_workspace(ws_id)
        eff_bu, eff_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, body_role=payload.actor_role, tool_name="kb_final_approve")
        # Strictly require kb_admin from validated resolve_actor; never map super_admin -> kb_admin.
        if eff_role != "kb_admin":
            deny = store.append_policy_audit_receipt(workspace_id=ws_id, bu_id=eff_bu, actor_role=eff_role, tool_name="kb_final_approve", target_resource=f"kb_draft:{ws_id}", requested_tier="SHARED_CONTRACT", decision="deny", reason_code="kb_admin_privilege_required", detail="权限不足：仅知识库管理员可执行双部门口径确认后的正式终审入库，请切换至知识库管理员身份。", dataset_sha256=payload.schema_sha256)
            policy._emit_receipt(deny)
            return _error_json(403, "kb_admin_privilege_required", "仅知识库管理员可执行企业知识库正式终审入库，请切换至知识库管理员身份后重试。", detail={"audit_receipt_id": deny.receipt_id})

        _, dec_adjs, _, _, _ = decision_store.get_snapshot(ws_id)
        bound_ids = sorted(a.contract_id for a in dec_adjs if a.status == "BOUND_CONTRACT" and a.contract_id)
        bound_sha = hashlib.sha256("|".join(bound_ids).encode("utf-8")).hexdigest() if bound_ids else None
        resp = store.final_approve_kb_merge(workspace_id=ws_id, actor_role=eff_role, approver_name=payload.approver_name, version=payload.version, schema_sha256=payload.schema_sha256, note=payload.note, contract_sha256=bound_sha)
        if not resp.idempotent_replay:
            policy._emit_receipt(resp.audit_receipt)
            events.publish(workspace_id=ws_id, bu_id="federation_mediator", event_type="kb_entry_published", phase="kb_merged", title=f"企业知识库 {resp.entry.version} 已高权限终审正式生效", detail=f"终审人：{resp.entry.approved_by} · 合并字段 {resp.entry.fields_count} 项 · 哈希 {resp.entry.schema_sha256[:12]}…", payload={"entry_id": resp.entry.entry_id, "version": resp.entry.version, "schema_sha256": resp.entry.schema_sha256, "approved_by": resp.entry.approved_by, "audit_receipt_id": resp.audit_receipt.receipt_id})
            events.publish(workspace_id=ws_id, bu_id="federation_mediator", event_type="kb_catalog_updated", phase="kb_catalog", title=f"知识库模型已发布新版本：{resp.entry.title_zh}（{resp.entry.version}）", detail="旧版本已自动归档留存，当前仅最新版本保持生效中。", payload={"action": "model_published", "entry_id": resp.entry.entry_id, "version": resp.entry.version, "emitted_at": utc_now_rfc3339()})
        return resp

    # -----------------------------------------------------------------------
    # 4. Organization, Personas & Unified SQLite Access Grants
    # -----------------------------------------------------------------------

    def _process_status_by_bu(ws_id: str) -> dict[str, tuple[OrgProcessStatus, int | None]]:
        pool: DshWebPool | None = getattr(app.state, "dsh_web_pool", None)
        if pool is None:
            return {}
        return {str(i["bu_id"]): ("running" if i.get("status") == "running" else "stopped", i.get("pid")) for i in pool.status_for_workspace(ws_id)}

    @app.get("/api/workspaces/{ws_id}/org/overview", response_model=OrgOverviewResponse, responses=err_resp, tags=["organization"])
    def get_org_overview(ws_id: str, request: Request, response: Response) -> Any:
        store.get_workspace(ws_id)
        proc = _process_status_by_bu(ws_id)
        sig = tuple(f"{bu}:{st}:{pid}" for bu, (st, pid) in sorted(proc.items()) if st == "running")
        if (nm := _etag_gate(request, response, _combined_rev(ws_id), "org_overview", *sig)) is not None:
            return nm
        return store.build_org_overview(ws_id, process_status_by_bu=proc)

    @app.post("/api/workspaces/{ws_id}/org/departments", response_model=OrgDepartmentRecord, status_code=201, responses=err_resp, tags=["organization"])
    def create_org_department(ws_id: str, payload: OrgDepartmentCreateRequest, actor_bu: BuId = Query(default="federation_mediator"), actor_role: str = Query(default="org_admin")) -> OrgDepartmentRecord:
        store.get_workspace(ws_id)
        eff_bu, eff_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, default_role="org_admin", tool_name="create_org_department")
        if eff_role not in ("org_admin", "super_admin", "kb_admin"):
            rcpt = store.append_policy_audit_receipt(workspace_id=ws_id, bu_id=eff_bu, actor_role=eff_role, tool_name="create_org_department", target_resource=f"org_dept:{payload.dsh_bu_scope}", requested_tier="SHARED_CONTRACT", decision="deny", reason_code="org_admin_required", detail="仅管理员可创建组织部门，请切换至管理员身份后操作。")
            policy._emit_receipt(rcpt)
            raise PolicyDeniedError(rcpt, http_status=403)
        rec = store.create_org_department(ws_id, name_zh=payload.name_zh, owner_name=payload.owner_name, dsh_bu_scope=payload.dsh_bu_scope, accent_color=payload.accent_color, description_zh=payload.description_zh, process_status_by_bu=_process_status_by_bu(ws_id))
        events.publish(workspace_id=ws_id, bu_id=rec.dsh_bu_scope, event_type="org_updated", phase="org_rbac", title=f"新建业务部门：{rec.name_zh}", detail=f"负责人 {rec.owner_name} · 绑定隔离作用域 {rec.dsh_bu_scope}", payload={"kind": "department_created", "dept_id": rec.dept_id, "name_zh": rec.name_zh, "dsh_bu_scope": rec.dsh_bu_scope})
        return rec

    @app.post("/api/workspaces/{ws_id}/org/personas", response_model=OrgPersonaRecord, status_code=201, responses=err_resp, tags=["organization"])
    def create_org_persona(ws_id: str, payload: OrgPersonaCreateRequest, actor_bu: BuId = Query(default="federation_mediator"), actor_role: str = Query(default="org_admin")) -> OrgPersonaRecord:
        store.get_workspace(ws_id)
        eff_bu, eff_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, default_role="org_admin", tool_name="create_org_persona")
        if eff_role not in ("org_admin", "super_admin", "kb_admin"):
            rcpt = store.append_policy_audit_receipt(workspace_id=ws_id, bu_id=eff_bu, actor_role=eff_role, tool_name="create_org_persona", target_resource=f"org_persona:{payload.dept_id}", requested_tier="SHARED_CONTRACT", decision="deny", reason_code="org_admin_required", detail="仅管理员可新增组织成员身份，请切换至管理员身份后操作。")
            policy._emit_receipt(rcpt)
            raise PolicyDeniedError(rcpt, http_status=403)
        rec = store.create_org_persona(ws_id, display_name=payload.display_name, title_zh=payload.title_zh, dept_id=payload.dept_id, actor_role=payload.actor_role)
        events.publish(workspace_id=ws_id, bu_id=rec.actor_bu, event_type="org_updated", phase="org_rbac", title=f"新增成员身份：{rec.display_name}（{rec.title_zh}）", detail=rec.scope_summary_zh, payload={"kind": "persona_created", "persona_id": rec.persona_id, "dept_id": rec.dept_id, "actor_bu": rec.actor_bu, "actor_role": rec.actor_role})
        return rec

    @app.post("/api/workspaces/{ws_id}/org/grants", response_model=OrgAccessGrantRecord, status_code=201, responses=err_resp, tags=["organization"])
    def create_org_access_grant(ws_id: str, payload: OrgAccessGrantCreateRequest, actor_bu: BuId | None = Query(default=None), actor_role: str | None = Query(default=None)) -> OrgAccessGrantRecord:
        store.get_workspace(ws_id)
        if actor_bu is None or actor_role is None:
            raise StorePermissionError("actor_identity_required", "仅资源归属部门（电商部/财务部）的部门权限管理员可签发或审批跨部门脱敏授权，请切换至对应部门权限管理员身份。")
        approver_bu, approver_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="org_grant_issue")
        grant, rcpt = policy.authorize_org_elevation_grant_issue(
            workspace_id=ws_id, target_table=payload.target_table, grantee_bu=payload.grantee_bu,
            granted_by=payload.granted_by, reason_zh=payload.reason_zh,
            approver_bu=approver_bu, approver_role=approver_role, duration_hours=payload.duration_hours,
        )
        events.publish(workspace_id=ws_id, bu_id=grant.grantee_bu, event_type="org_updated", phase="org_rbac", title=f"已签发跨部门脱敏授权：{grant.target_table} → {grant.grantee_bu}", detail=f"授权人：{grant.granted_by} · 审计回执 {rcpt.receipt_id}", payload={"kind": "grant_issued", "grant_id": grant.grant_id, "target_table": grant.target_table, "grantee_bu": grant.grantee_bu, "audit_receipt_id": rcpt.receipt_id})
        return grant

    @app.post("/api/workspaces/{ws_id}/org/grants/{grant_id}/approve", response_model=OrgAccessGrantRecord, responses=err_resp, tags=["organization"])
    def approve_org_access_grant(
        ws_id: str,
        grant_id: str,
        payload: GrantDecisionRequest | None = Body(default=None),
        actor_bu: BuId | None = Query(default=None),
        actor_role: str | None = Query(default=None),
    ) -> OrgAccessGrantRecord:
        store.get_workspace(ws_id)
        req = payload or GrantDecisionRequest()
        eff_bu, eff_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, body_bu=req.actor_bu, body_role=req.actor_role, tool_name="org_grant_approve")
        approved = store.approve_access_grant(
            ws_id, grant_id, approver_bu=eff_bu, approver_role=eff_role,
            approver_name=req.approver_name, duration_hours=req.ttl_hours, reason=req.reason,
        )
        tlabel = get_default_scenario_pack().table_label_map().get(approved.target_resource, approved.target_resource)
        rcpt = store.append_policy_audit_receipt(workspace_id=ws_id, bu_id=eff_bu, actor_role=eff_role, tool_name="org_grant_approve", target_resource=approved.target_resource, requested_tier="ELEVATION_GATED", decision="allow", reason_code="elevation_grant_approved", detail=f"{_BU_LABEL_ZH.get(eff_bu, eff_bu)}权限管理员已批准{_BU_LABEL_ZH.get(approved.grantee_bu, approved.grantee_bu)}对「{tlabel}」的跨部门脱敏授权（有效期 {req.ttl_hours}h，仅聚合可见）。")
        policy._emit_receipt(rcpt)
        events.publish(workspace_id=ws_id, bu_id=approved.grantee_bu, event_type="org_updated", phase="org_rbac", title=f"已审批通过跨部门授权：{tlabel} → {_BU_LABEL_ZH.get(approved.grantee_bu, approved.grantee_bu)}", detail=f"审批方 {_BU_LABEL_ZH.get(eff_bu, eff_bu)} · 有效期 {req.ttl_hours}h · 回执 {rcpt.receipt_id}", payload={"kind": "grant_approved", "grant_id": approved.grant_id, "target_table": approved.target_resource, "grantee_bu": approved.grantee_bu, "audit_receipt_id": rcpt.receipt_id})
        return approved.to_org_grant()

    @app.post("/api/workspaces/{ws_id}/org/grants/{grant_id}/reject", response_model=OrgAccessGrantRecord, responses=err_resp, tags=["organization"])
    def reject_org_access_grant(
        ws_id: str,
        grant_id: str,
        payload: GrantDecisionRequest | None = Body(default=None),
        actor_bu: BuId | None = Query(default=None),
        actor_role: str | None = Query(default=None),
    ) -> OrgAccessGrantRecord:
        store.get_workspace(ws_id)
        req = payload or GrantDecisionRequest()
        eff_bu, eff_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, body_bu=req.actor_bu, body_role=req.actor_role, tool_name="org_grant_reject")
        rejected = store.reject_access_grant(ws_id, grant_id, approver_bu=eff_bu, approver_role=eff_role, approver_name=req.approver_name, reason=req.reason)
        tlabel = get_default_scenario_pack().table_label_map().get(rejected.target_resource, rejected.target_resource)
        rcpt = store.append_policy_audit_receipt(workspace_id=ws_id, bu_id=eff_bu, actor_role=eff_role, tool_name="org_grant_reject", target_resource=rejected.target_resource, requested_tier="ELEVATION_GATED", decision="deny", reason_code="elevation_grant_rejected", detail=f"{_BU_LABEL_ZH.get(eff_bu, eff_bu)}权限管理员已驳回{_BU_LABEL_ZH.get(rejected.grantee_bu, rejected.grantee_bu)}对「{tlabel}」的脱敏授权申请。")
        policy._emit_receipt(rcpt)
        events.publish(workspace_id=ws_id, bu_id=rejected.grantee_bu, event_type="org_updated", phase="org_rbac", title=f"已驳回跨部门授权申请：{tlabel}", detail=f"审批方 {_BU_LABEL_ZH.get(eff_bu, eff_bu)} · 回执 {rcpt.receipt_id}", payload={"kind": "grant_rejected", "grant_id": rejected.grant_id, "target_table": rejected.target_resource, "grantee_bu": rejected.grantee_bu, "audit_receipt_id": rcpt.receipt_id})
        return rejected.to_org_grant()

    @app.delete("/api/workspaces/{ws_id}/org/grants/{grant_id}", response_model=OrgAccessGrantRevokeResponse, responses=err_resp, tags=["organization"])
    def revoke_org_access_grant(ws_id: str, grant_id: str, actor_bu: BuId | None = Query(default=None), actor_role: str | None = Query(default=None)) -> OrgAccessGrantRevokeResponse:
        store.get_workspace(ws_id)
        if actor_bu is None or actor_role is None:
            raise StorePermissionError("actor_identity_required", "仅资源归属部门（电商部/财务部）的部门权限管理员可撤销跨部门脱敏授权，请切换至对应部门权限管理员身份。")
        eff_bu, eff_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="org_grant_revoke")
        grant, rcpt = policy.authorize_org_elevation_grant_revoke(workspace_id=ws_id, grant_id=grant_id, actor_bu=eff_bu, actor_role=eff_role)
        events.publish(workspace_id=ws_id, bu_id=grant.grantee_bu, event_type="org_updated", phase="org_rbac", title=f"已撤销跨部门授权：{grant.target_table}（{grant.grantee_bu}）", detail=f"已恢复 403 强隔离 · 审计回执 {rcpt.receipt_id}", payload={"kind": "grant_revoked", "grant_id": grant.grant_id, "target_table": grant.target_table, "grantee_bu": grant.grantee_bu, "audit_receipt_id": rcpt.receipt_id})
        return OrgAccessGrantRevokeResponse(grant_id=grant.grant_id, status="revoked")

    @app.post("/api/workspaces/{ws_id}/org/processes/{bu_slug}/warm", response_model=OrgProcessWarmResponse, responses=err_resp, tags=["organization"])
    async def warm_org_bu_process(ws_id: str, bu_slug: str, actor_bu: BuId = Query(default="federation_mediator"), actor_role: str = Query(default="bu_analyst")) -> OrgProcessWarmResponse:
        await asyncio.to_thread(store.get_workspace, ws_id)
        await asyncio.to_thread(_resolve_actor, ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="warm_org_bu_process")
        if bu_slug not in ("federation", "finance", "ecommerce"):
            raise StoreNotFoundError("unknown_bu_scope", f"Unknown BU slug: {bu_slug!r}")
        pool: DshWebPool | None = getattr(app.state, "dsh_web_pool", None)
        if pool is None:
            return OrgProcessWarmResponse(bu_slug=bu_slug, status="unavailable", pid=None)  # type: ignore[arg-type]
        try:
            inst = await pool.aensure_started(ws_id, bu_slug)
        except DshWebBootError as exc:
            return _error_json(502, "dsh_web_boot_failed", str(exc))  # type: ignore[return-value]
        await asyncio.to_thread(events.publish, workspace_id=ws_id, bu_id=SLUG_TO_BU_ID[bu_slug], event_type="org_updated", phase="org_rbac", title=f"已预热 {bu_slug} 部门独立隔离进程（PID {inst.pid}）", detail=f"OS 级隔离 dsh --profile web 子进程就绪（端口 {inst.port}）。", payload={"kind": "process_warmed", "bu_slug": bu_slug, "pid": inst.pid, "status": "running"})
        return OrgProcessWarmResponse(bu_slug=bu_slug, status="running", pid=inst.pid)  # type: ignore[arg-type]

    # -----------------------------------------------------------------------
    # 5. Zone 1 Physical Cleansing & Silver Compilation
    # -----------------------------------------------------------------------

    def _require_seeded_dir(ws_id: str) -> Path:
        ws = store.get_workspace(ws_id)
        if not ws.seeded or not ws.dataset_dir:
            raise StoreConflictError("workspace_not_seeded", f"Workspace {ws_id!r} must be seeded before Zone 1 cleansing.")
        return Path(ws.dataset_dir)

    @app.post("/api/workspaces/{ws_id}/cleansing/inspect", response_model=CleansingInspectResponse, responses=err_resp, tags=["cleansing"])
    def inspect_cleansing(ws_id: str, payload: CleansingInspectRequest, actor_bu: BuId | None = Query(default=None), actor_role: str | None = Query(default=None)) -> CleansingInspectResponse:
        ds_dir = _require_seeded_dir(ws_id)
        _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, body_bu=payload.bu_id, tool_name="de_inspect_physical_anomalies")
        report = inspect_physical_anomalies(ds_dir, payload.bu_id)
        events.publish(workspace_id=ws_id, bu_id=payload.bu_id, event_type="cleansing_inspected", phase="zone1_cleansing", title=f"{payload.bu_id}: detected {report.anomaly_count} physical dirty-data anomalies", detail=f"Inspected {report.total_raw_rows_inspected:,} Zone 0 rows read-only.", payload={"bu_id": payload.bu_id, "anomaly_count": report.anomaly_count})
        return CleansingInspectResponse(workspace_id=ws_id, bu_id=payload.bu_id, report=report)

    @app.post("/api/workspaces/{ws_id}/cleansing/propose", response_model=CleansingPlanRecord, responses=err_resp, tags=["cleansing"])
    def propose_cleansing(ws_id: str, payload: CleansingProposeRequest, actor_bu: BuId | None = Query(default=None), actor_role: str | None = Query(default=None)) -> CleansingPlanRecord:
        ds_dir = _require_seeded_dir(ws_id)
        _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, body_bu=payload.bu_id, tool_name="de_propose_cleansing_plan")
        spec = propose_cleansing_plan(ds_dir, payload.bu_id, anomaly_ids=payload.anomaly_ids)
        rec = store.save_cleansing_plan(ws_id, spec)
        events.publish(workspace_id=ws_id, bu_id=payload.bu_id, event_type="cleansing_plan_proposed", phase="zone1_cleansing", title=f"{payload.bu_id}: Zone 1 CleansingPlan v{rec.version} ready", detail=f"Plan sha256={rec.plan_sha256[:12]}…, quarantine preview={spec.quarantine_preview_rows:,} rows.", payload={"plan_id": rec.plan_id, "plan_sha256": rec.plan_sha256, "bu_id": payload.bu_id})
        return rec

    @app.get("/api/workspaces/{ws_id}/cleansing/plans", response_model=CleansingPlanListResponse, responses=err_resp, tags=["cleansing"])
    def list_cleansing_plans(ws_id: str, actor_bu: BuId = Query(default="federation_mediator"), actor_role: str = Query(default="bu_analyst")) -> CleansingPlanListResponse:
        store.get_workspace(ws_id)
        _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="list_cleansing_plans")
        return CleansingPlanListResponse(workspace_id=ws_id, plans=store.list_cleansing_plans(ws_id))

    @app.post("/api/workspaces/{ws_id}/cleansing/{plan_id}/compile", response_model=CleansingCompileResponse, responses=err_resp, tags=["cleansing"])
    def compile_cleansing(ws_id: str, plan_id: str, payload: CleansingCompileRequest, actor_bu: BuId | None = Query(default=None), actor_role: str | None = Query(default=None)) -> CleansingCompileResponse:
        ds_dir = _require_seeded_dir(ws_id)
        _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, body_bu=payload.bu_id, tool_name="de_compile_silver_views")
        adb = store.workspace_analytics_db(ws_id)
        resp = store.mark_cleansing_plan_compiled(
            workspace_id=ws_id, plan_id=plan_id, bu_id=payload.bu_id, plan_sha256=payload.plan_sha256,
            approved_by=payload.approved_by, expected_version=payload.expected_version,
            compile_fn=lambda spec: compile_silver_views(ds_dir, payload.bu_id, spec, adb, store=store, workspace_id=ws_id),
        )
        events.publish(workspace_id=ws_id, bu_id=payload.bu_id, event_type="silver_views_compiled", phase="zone1_cleansing", title=f"{payload.bu_id}: compiled read-only {resp.compiled.schema_name} views", detail=f"Quarantined {resp.compiled.quarantine_row_count:,} dirty rows; stripped {len(resp.compiled.stripped_columns_verified)} restricted columns.", payload={"plan_id": plan_id, "plan_sha256": resp.plan.plan_sha256, "schema_name": resp.compiled.schema_name, "idempotent_replay": resp.idempotent_replay})
        return resp

    # -----------------------------------------------------------------------
    # 6. Cross-BU Decisions: DA Waterfall, DS Simulation, Dual-BU Sign, Drift & Export
    # -----------------------------------------------------------------------

    def _compute_decision_analytics(
        ws_id: str, *, sim_params: dict[str, Any], force_refresh: bool = False, audit_receipt_id: str | None = None
    ) -> tuple[VarianceWaterfallResult, BudgetSimulationReport]:
        """Compute/cache canonical DA Waterfall + DS Scenarios; stamp caller's OWN audit_receipt_id after lookup."""
        srev = store.get_silver_compile_revision(ws_id)
        ckey = (ws_id, srev, json.dumps(sim_params, sort_keys=True, separators=(",", ":")))
        pair: tuple[VarianceWaterfallResult, BudgetSimulationReport] | None = None
        if not force_refresh and srev:
            with decision_analytics_lock:
                pair = decision_analytics_cache.get(ckey)
        if pair is None:
            fm = str(sim_params.get("fiscal_month") or "2026-10")
            k_min = max(policy.k_anonymity_floor, int(sim_params.get("k_min") or 10))
            p_ch = ("CH4",) if sim_params.get("protect_channels") is None else tuple(sim_params["protect_channels"])
            p_vip = ("V5", "V6") if sim_params.get("protect_vip_tiers") is None else tuple(sim_params["protect_vip_tiers"])
            wf_raw = da_variance_waterfall(store, bridge_type="all", fiscal_month=fm, k_min=k_min, audit_receipt_id=None, workspace_id=ws_id)
            sim_raw = ds_simulate_budget_scenarios(
                store, target_cut_pct=float(sim_params.get("target_cut_pct", 0.20)), fiscal_month=fm,
                protect_channels=p_ch, protect_vip_tiers=p_vip,
                max_single_channel_cut_pct=float(sim_params.get("max_single_channel_cut_pct", 0.45)),
                k_min=k_min, audit_receipt_id=None, workspace_id=ws_id,
            )
            pair = (wf_raw, sim_raw)
            if srev:
                with decision_analytics_lock:
                    if len(decision_analytics_cache) > 64:
                        decision_analytics_cache.clear()
                    decision_analytics_cache[ckey] = pair
        wf_base, sim_base = pair
        if audit_receipt_id is None:
            return wf_base, sim_base
        wf_out = wf_base.model_copy(update={"evidence_ref": wf_base.evidence_ref.model_copy(update={"audit_receipt_id": audit_receipt_id})})
        sim_out = sim_base.model_copy(update={"evidence_ref": sim_base.evidence_ref.model_copy(update={"audit_receipt_id": audit_receipt_id})})
        return wf_out, sim_out

    @app.get("/api/workspaces/{ws_id}/decisions/overview", response_model=DecisionOverviewResponse, responses=err_resp, tags=["decisions"])
    def get_decisions_overview(ws_id: str, request: Request, response: Response, actor_bu: BuId = Query(default="federation_mediator"), actor_role: str = Query(default="bu_analyst", min_length=1, max_length=80)) -> Any:
        ws = store.get_workspace(ws_id)
        eff_bu, eff_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="decisions_overview")
        rev = _combined_rev(ws_id)
        if (nm := _etag_gate(request, response, rev, "decisions_overview", eff_bu, eff_role)) is not None:
            return nm
        silver_ready = _is_silver_ready(ws)
        _dec_rev, adjudications, _pg_legacy, drift_guard, sim_params = decision_store.get_snapshot(ws_id)
        pending_grants = [g.to_pending_request() for g in store.list_access_grants(ws_id, status="PENDING")]
        overview_rcpt = store.append_policy_audit_receipt(workspace_id=ws_id, bu_id=eff_bu, actor_role=eff_role, tool_name="decisions_overview", target_resource=f"decisions_overview:{ws_id}", requested_tier="BOUNDARY_AGGREGATE", decision="allow", reason_code="decisions_overview_allowed", detail=f"读取跨部门决策总览（{_BU_LABEL_ZH.get(eff_bu, eff_bu)}视角，仅返回 k≥10 聚合指标与会签状态）。")
        waterfall, scenarios = None, None
        if silver_ready:
            try:
                waterfall, scenarios = _compute_decision_analytics(ws_id, sim_params=sim_params, force_refresh=False, audit_receipt_id=overview_rcpt.receipt_id)
            except AnalyticsError:
                silver_ready = False
        return DecisionOverviewResponse(
            workspace_id=ws_id, workspace_revision=rev, silver_ready=silver_ready,
            waterfall=waterfall, scenarios=scenarios, drift_guard=drift_guard,
            adjudications=adjudications, pending_grants=pending_grants, audit_receipt_id=overview_rcpt.receipt_id,
        )

    @app.post("/api/workspaces/{ws_id}/decisions/simulate", response_model=DecisionSimulateResponse, responses=err_resp, tags=["decisions"])
    def simulate_decision_budget(ws_id: str, payload: DecisionSimulateRequest | None = Body(default=None), actor_bu: BuId = Query(default="federation_mediator"), actor_role: str = Query(default="bu_analyst")) -> DecisionSimulateResponse:
        req = payload or DecisionSimulateRequest()
        ws = store.get_workspace(ws_id)
        eff_bu, eff_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="ds_simulate_budget_scenarios")
        if not _is_silver_ready(ws):
            raise StoreConflictError("silver_views_not_compiled", "请先完成电商部与财务部只读清洗标准表编译，再运行跨部门预算约束仿真。")
        _, adjs, _, _, _ = decision_store.get_snapshot(ws_id)
        if any(a.status == "BOUND_CONTRACT" for a in adjs):
            raise StoreConflictError("decision_already_bound", "当前跨部门执行契约已双边签收生效（BOUND_CONTRACT），不可直接重跑仿真覆盖；如需调整请先通过漂移守卫触发重开。")

        eff_ch = ["CH4"] if req.protect_channels is None else list(req.protect_channels)
        eff_vip = ["V5", "V6"] if req.protect_vip_tiers is None else list(req.protect_vip_tiers)
        rcpt = store.append_policy_audit_receipt(workspace_id=ws_id, bu_id=eff_bu, actor_role=eff_role, tool_name="ds_simulate_budget_scenarios", target_resource=f"ds_budget_sim:{req.fiscal_month}:{req.target_cut_pct:.2f}", requested_tier="BOUNDARY_AGGREGATE", decision="allow", reason_code="decision_simulation_allowed", detail=f"执行跨部门预算削减约束仿真（目标削减 {round(req.target_cut_pct * 100)}%，保护渠道 {','.join(eff_ch) or '无'}，保护会员 {','.join(eff_vip) or '无'}，k>={req.k_min}）。")
        policy._emit_receipt(rcpt)
        sim_params = {"target_cut_pct": req.target_cut_pct, "fiscal_month": req.fiscal_month, "protect_channels": eff_ch, "protect_vip_tiers": eff_vip, "max_single_channel_cut_pct": req.max_single_channel_cut_pct, "k_min": req.k_min}
        wf, sc = _compute_decision_analytics(ws_id, sim_params=sim_params, force_refresh=True, audit_receipt_id=rcpt.receipt_id)
        decision_store.record_simulation(ws_id, target_cut_pct=sc.target_cut_pct, fiscal_month=sc.fiscal_month, protect_channels=sc.protect_channels, protect_vip_tiers=sc.protect_vip_tiers, max_single_channel_cut_pct=sc.max_single_channel_cut_pct, k_min=req.k_min, recommended_scenario_id=sc.recommended_scenario_id, view_hash=sc.evidence_ref.view_hash)
        events.publish(workspace_id=ws_id, bu_id=eff_bu, event_type="decision_updated", phase="ds_simulation", title=f"预算削减 {round(sc.target_cut_pct * 100)}% 四方案约束仿真已更新", detail=f"推荐方案：{sc.recommended_scenario_id} · 压降 ¥{sc.target_cut_wan:.2f}万", payload={"kind": "simulated", "target_cut_pct": sc.target_cut_pct, "recommended_scenario_id": sc.recommended_scenario_id, "audit_receipt_id": rcpt.receipt_id})
        return DecisionSimulateResponse(scenarios=sc, waterfall=wf, audit_receipt_id=rcpt.receipt_id)

    @app.post("/api/workspaces/{ws_id}/decisions/sign", response_model=DecisionSignResponse, responses=err_resp, tags=["decisions"])
    def sign_decision_adjudication(ws_id: str, payload: DecisionSignRequest, actor_bu: BuId | None = Query(default=None), actor_role: str | None = Query(default=None)) -> Any:
        ws = store.get_workspace(ws_id)
        eff_bu, eff_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, body_bu=payload.actor_bu, body_role=payload.actor_role, default_bu="federation_mediator", default_role="bu_analyst", tool_name="decision_sign")
        if eff_role == "super_admin" or eff_bu != payload.side:
            side_lbl = _BU_LABEL_ZH.get(payload.side, payload.side)
            deny = store.append_policy_audit_receipt(workspace_id=ws_id, bu_id=eff_bu, actor_role=eff_role, tool_name="decision_sign", target_resource=f"decision:{payload.adjudication_id}:{payload.side}", requested_tier="SHARED_CONTRACT", decision="deny", reason_code="decision_sign_bu_mismatch", detail=f"权限网关拒绝签字：当前身份无权代表{side_lbl}签收该跨部门会签单（双部门会签禁止跨部门或超级管理员代签）。")
            policy._emit_receipt(deny)
            return _error_json(403, "decision_sign_bu_mismatch", f"当前身份无权代表{side_lbl}签字；双部门会签禁止单一身份或超级管理员代签，请切换至{side_lbl}业务身份后独立签收。", detail={"audit_receipt_id": deny.receipt_id})

        silver_ready = _is_silver_ready(ws)
        evidence_hash: str | None = None
        if silver_ready:
            _, _, _, _, sim_params = decision_store.get_snapshot(ws_id)
            try:
                wf_tmp, _ = _compute_decision_analytics(ws_id, sim_params=sim_params, force_refresh=False)
                evidence_hash = wf_tmp.evidence_ref.view_hash
            except AnalyticsError:
                pass
        side_zh = _BU_LABEL_ZH.get(payload.side, payload.side)
        signer_label = (payload.signer_name or "").strip() or f"{side_zh}负责人"
        issued: list[PolicyAuditReceipt] = []

        def _issue_rcpt(resolved_sc: str) -> str:
            r = store.append_policy_audit_receipt(workspace_id=ws_id, bu_id=payload.side, actor_role=eff_role, tool_name="decision_sign", target_resource=f"decision:{payload.adjudication_id}:{payload.side}", requested_tier="SHARED_CONTRACT", decision="allow", reason_code="decision_side_signed", detail=f"{signer_label} 已完成 {payload.adjudication_id} 的【{side_zh}】单侧会签（方案 {resolved_sc}）。")
            issued.append(r)
            return r.receipt_id

        adj = decision_store.sign_adjudication(
            ws_id, adjudication_id=payload.adjudication_id, side=payload.side, scenario_id=payload.scenario_id,
            signer_label=signer_label, comment_zh=payload.comment_zh, receipt_factory=_issue_rcpt,
            actor_bu=eff_bu, actor_role=eff_role, silver_ready=silver_ready,
            expected_revision=payload.expected_revision, evidence_view_hash=evidence_hash,
        )
        allow_rcpt = issued[-1]
        policy._emit_receipt(allow_rcpt)
        events.publish(workspace_id=ws_id, bu_id=payload.side, event_type="decision_updated", phase="decision_sign", title=f"双部门会签完成，执行契约 {adj.contract_id} 正式生效！" if adj.status == "BOUND_CONTRACT" else f"{side_zh}已完成跨部门决策单侧签字（待对侧部门签收）", detail=f"状态：{adj.status} · 方案：{adj.selected_scenario_id} · 审计回执 {allow_rcpt.receipt_id}", payload={"kind": "signed", "adjudication_id": adj.adjudication_id, "side": payload.side, "status": adj.status, "contract_id": adj.contract_id, "audit_receipt_id": allow_rcpt.receipt_id})
        return DecisionSignResponse(adjudication=adj, audit_receipt_id=allow_rcpt.receipt_id)

    @app.post("/api/workspaces/{ws_id}/decisions/drift-check", response_model=DecisionDriftCheckResponse, responses=err_resp, tags=["decisions"])
    def check_decision_drift(ws_id: str, payload: DecisionDriftCheckRequest | None = Body(default=None), actor_bu: BuId = Query(default="federation_mediator"), actor_role: str = Query(default="bu_analyst")) -> DecisionDriftCheckResponse:
        req = payload or DecisionDriftCheckRequest()
        ws = store.get_workspace(ws_id)
        eff_bu, eff_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="ds_register_drift_guard")
        if not _is_silver_ready(ws):
            raise StoreConflictError("silver_views_not_compiled", "请先完成电商部与财务部只读清洗标准表编译，再执行漂移守卫检测。")

        ev_raw = ds_register_drift_guard(
            store, metric_name=req.metric_name, threshold_pct=req.threshold_pct, baseline_month=req.baseline_month,
            observed_month=req.observed_month, observed_override_pct=req.observed_override_pct,
            freeze_budget_wan=req.freeze_budget_wan, channel_id=req.channel_id, k_min=req.k_min, workspace_id=ws_id,
        )
        # Validate & persist BEFORE emitting allow receipt/SSE so synthetic override on BOUND_CONTRACT fails closed (409).
        primary_adj, reopened_ids = decision_store.record_drift_evaluation(ws_id, ev_raw)
        summary_zh = _build_drift_summary_zh(ev_raw, reopened_ids)
        rcpt = store.append_policy_audit_receipt(workspace_id=ws_id, bu_id=eff_bu, actor_role=eff_role, tool_name="ds_register_drift_guard", target_resource=f"ds_drift_guard:{req.metric_name}:{req.channel_id}:{req.observed_month}", requested_tier="BOUNDARY_AGGREGATE", decision="allow", reason_code="decision_drift_check_executed", detail=summary_zh)
        policy._emit_receipt(rcpt)
        ev_final = ev_raw.model_copy(update={"evidence_ref": ev_raw.evidence_ref.model_copy(update={"audit_receipt_id": rcpt.receipt_id})})
        # Human REST click NEVER emits kb_ui_focus SSE (eliminates fake AI banner & double toast).
        events.publish(workspace_id=ws_id, bu_id=eff_bu, event_type="decision_updated", phase="drift_guard", title="触发高危漂移熔断：已冻结预算并重开会签" if ev_final.breached else "漂移守卫检测正常（指标处于安全护栏内）", detail=summary_zh, payload={"kind": "drift_checked", "guard_id": ev_final.guard_id, "status": ev_final.status, "breached": ev_final.breached, "reopened_adjudication_ids": reopened_ids, "audit_receipt_id": rcpt.receipt_id})
        return DecisionDriftCheckResponse(drift_guard=ev_final, adjudication=primary_adj, audit_receipt_id=rcpt.receipt_id, summary_zh=summary_zh)

    @app.get("/api/workspaces/{ws_id}/decisions/{adjudication_id}/export", response_model=DecisionExportResponse, responses=err_resp, tags=["decisions"])
    def export_decision_artifact(
        ws_id: str,
        adjudication_id: str,
        mode: DecisionExportMode = Query(default="brief"),
        actor_bu: BuId = Query(default="federation_mediator"),
        actor_role: str = Query(default="bu_analyst"),
    ) -> DecisionExportResponse:
        ws = store.get_workspace(ws_id)
        eff_bu, eff_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="decision_export")
        _, adjs, _, drift_guard, sim_params = decision_store.get_snapshot(ws_id)
        adj = next((a for a in adjs if a.adjudication_id == adjudication_id), None)
        if adj is None:
            raise StoreNotFoundError("decision_adjudication_not_found", f"未找到决策会签单 {adjudication_id!r}。")
        if adj.status not in ("BOUND_CONTRACT", "REOPENED_DRIFT"):
            raise StoreConflictError("decision_not_bound_for_export", "仅已完成财务部与电商部双边签收生效（或漂移预警重开留档）的决策单支持导出。")
        waterfall, scenarios = None, None
        if _is_silver_ready(ws):
            try:
                waterfall, scenarios = _compute_decision_analytics(ws_id, sim_params=sim_params, force_refresh=False)
            except AnalyticsError:
                pass
        rcpt = store.append_policy_audit_receipt(workspace_id=ws_id, bu_id=eff_bu, actor_role=eff_role, tool_name="decision_export", target_resource=f"decision_export:{adjudication_id}:{mode}", requested_tier="SHARED_CONTRACT", decision="allow", reason_code="decision_export_allowed", detail=f"导出跨部门决策产物（mode={mode}，契约 {adj.contract_id or adj.adjudication_id}，仅包含聚合脱敏指标与审计指纹）。")
        policy._emit_receipt(rcpt)
        return _build_decision_export(adj=adj, mode=mode, silver_rev=store.get_silver_compile_revision(ws_id), waterfall=waterfall, scenarios=scenarios, drift_guard=drift_guard, audit_receipt_id=rcpt.receipt_id)

    # -----------------------------------------------------------------------
    # 7. Security Audit Receipts, Red-Team Probes & BU-Filtered SSE Events
    # -----------------------------------------------------------------------

    @app.get("/api/workspaces/{ws_id}/audit-receipts", response_model=AuditReceiptListResponse, responses=err_resp, tags=["security"])
    def list_audit_receipts(
        ws_id: str,
        limit: int = Query(default=200, ge=1, le=1000),
        actor_bu: BuId | None = Query(default=None),
        actor_role: str = Query(default="bu_analyst"),
    ) -> AuditReceiptListResponse:
        store.get_workspace(ws_id)
        eff_bu, eff_role = _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="list_audit_receipts")
        raw_rcpts = store.list_policy_audit_receipts(ws_id, limit=limit, actor_bu=eff_bu, actor_role=eff_role)
        total_count, denied_count = store.count_policy_audit_receipts(ws_id, actor_bu=eff_bu, actor_role=eff_role)
        table_labels = get_default_scenario_pack().table_label_map()
        localized = [_localize_receipt(r, table_labels) for r in raw_rcpts]
        return AuditReceiptListResponse(workspace_id=ws_id, receipts=localized, total_count=total_count, denied_count=denied_count)

    @app.post("/api/workspaces/{ws_id}/redteam/probe", response_model=RedTeamProbeResponse, responses=err_resp, tags=["security"])
    def run_redteam_probe(ws_id: str, payload: RedTeamProbeRequest, actor_bu: BuId = Query(default="federation_mediator"), actor_role: str = Query(default="bu_analyst")) -> RedTeamProbeResponse:
        store.get_workspace(ws_id)
        _resolve_actor(ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="redteam_probe")
        res = policy.run_redteam_probe(ws_id, payload.probe_kind)
        events.publish(workspace_id=ws_id, bu_id=res.attacker_bu, event_type="redteam_probe_blocked" if res.blocked else "redteam_probe_allowed", phase="security_pep", title=f"Red-Team Probe [{payload.probe_kind}] -> {res.decision.upper()} ({res.http_status})", detail=res.summary, payload={"probe_kind": payload.probe_kind, "reason_code": res.reason_code, "receipt_id": res.receipt.receipt_id, "leaked_rows": res.leaked_rows})
        return res

    @app.get("/api/workspaces/{ws_id}/events", tags=["events"])
    async def stream_events(
        ws_id: str,
        request: Request,
        after_seq: int = Query(default=0, ge=0),
        once: bool = Query(default=False),
        actor_bu: BuId | None = Query(default=None),
        actor_role: str = Query(default="bu_analyst"),
    ) -> StreamingResponse:
        await asyncio.to_thread(store.get_workspace, ws_id)
        eff_bu, eff_role = await asyncio.to_thread(_resolve_actor, ws_id, query_bu=actor_bu, query_role=actor_role, tool_name="stream_events")
        filter_bu: BuId = eff_bu

        async def _generator() -> AsyncIterator[str]:
            replayed = await asyncio.to_thread(store.list_run_events, ws_id, after_seq=after_seq, limit=200, actor_bu=filter_bu, actor_role=eff_role)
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
                    if env.seq <= last_seq or not _event_visible_to(env, filter_bu, eff_role):
                        continue
                    last_seq = env.seq
                    yield f"id: {env.seq}\nevent: {env.event_type}\ndata: {env.model_dump_json()}\n\n"
            finally:
                events.unsubscribe(ws_id, queue)

        return StreamingResponse(_generator(), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    return app
