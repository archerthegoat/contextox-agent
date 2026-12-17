"""Loopback Python MCP Gateway mounted on FastAPI at `/mcp/{bu_scope}`.

Security invariants:
- Uses `_GuardedMCPServer(MCPServer)` + `StreamableHTTPSessionManager(stateless=True, json_response=True)`.
- ASGI Bearer auth validates HMAC-SHA256 signature, expiration, AND exact `bu_scope` match
  before MCP dispatch (`401` missing, `403` forged/expired/wrong-scope), writing immutable deny
  receipts off-loop into the isolated `_auth_system` workspace (never trusting untrusted payloads).
- Tool handlers bind `(workspace_id, bu_id, actor_role)` strictly from the verified Bearer token
  via `ContextVar`; spoofed arguments are intercepted before schema validation with zero decoy params.
- `stage="silver"` preview is strictly allowlisted to compiled Silver tables (`silver_ecom.*`,
  `silver_fin.*`, and their 7 canonical Silver-mapped tables); uploaded files and excluded private
  tables always fail closed with HTTP 403.
"""

from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import functools
import hashlib
import inspect
import json
from pathlib import Path
from typing import Any, AsyncIterator, Callable
from uuid import uuid4

from fastapi import FastAPI
from mcp.server.mcpserver import MCPServer
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import CallToolResult, TextContent
from starlette.routing import Route

from contextox.adapters.base import AdapterSecurityError, utc_now_rfc3339
from contextox.adapters.duckdb_local import DuckDbLocalAdapter
from contextox.analytics_duckdb import (
    AnalyticsError,
    da_cohort_breakdown as _da_cohort_breakdown,
    da_query_contract_metric as _da_query_contract_metric,
    da_sku_cost_quantile_drilldown as _da_sku_cost_quantile_drilldown,
    da_variance_waterfall as _da_variance_waterfall,
)
from contextox.cleansing import (
    compile_silver_views,
    detect_cross_bu_de_conflicts,
    inspect_physical_anomalies,
    propose_cleansing_plan,
)
from contextox.ds_sandbox import (
    ds_fit_channel_elasticity as _ds_fit_channel_elasticity,
    ds_register_drift_guard as _ds_register_drift_guard,
    ds_simulate_budget_scenarios as _ds_simulate_budget_scenarios,
)
from contextox.models import (
    AccessTier,
    BU_TO_MCP_SCOPE,
    BuId,
    ErrorResponse,
    KbSchemaField,
    MCP_SCOPE_TO_BU,
    McpBuScope,
    PreviewDeniedResponse,
    PreviewStage,
    SourcePreviewResponse,
)
from contextox.policy import (
    CapabilityTokenPayload,
    DecisionStateStore,
    PolicyAuthorizationResult,
    PolicyDeniedError,
    PolicyEngine,
    PolicyTokenError,
    _CANONICAL_TABLE_POLICY,
)
from contextox.runtime import EventBroker
from contextox.store import (
    GovernanceStore,
    StoreConflictError,
    StoreError,
    StoreNotFoundError,
    StorePermissionError,
)


_BU_LABEL_ZH: dict[str, str] = {"fin_bu": "财务部", "ecom_bu": "电商部", "federation_mediator": "跨部门协同"}
_TIER_LABEL_ZH: dict[str, str] = {
    "PRIVATE_NEVER_CROSS": "绝密不跨境",
    "ELEVATION_GATED": "审批脱敏可见",
    "BOUNDARY_AGGREGATE": "仅聚合可见",
    "SHARED_CONTRACT": "共享口径",
}
_SILVER_EXCLUDED_TABLES: frozenset[str] = frozenset(
    {"ecom_ad_creatives_bids", "ecom_sku_supplier_cost", "fin_company_pnl", "fin_fixed_cost_payroll"}
)
_SILVER_ALLOWLIST: frozenset[str] = frozenset(
    f"{s}.{p}"
    for s in ("silver_ecom", "silver_fin")
    for p in ("entity", "ledger_entry", "policy_rule", "evidence_anchor", "quarantine_events", "event_fact")
) | frozenset(
    {
        "ods_ch_order_events_raw",
        "ods_erp_returns_clawbacks_raw",
        "ods_ad_spend_daily_raw",
        "ods_wms_logistics_cost_raw",
        "dim_channel_campaign_map_dirty",
        "fin_accrued_mktg_ledger",
        "fin_recognized_rev_gl",
    }
)
_ALL_SCOPES: frozenset[McpBuScope] = frozenset({"bu-finance", "bu-ecommerce", "federation-mediator"})
_BU_ONLY_SCOPES: frozenset[McpBuScope] = frozenset({"bu-finance", "bu-ecommerce"})
_AUTH_SYSTEM_WORKSPACE = "auth_system"
_VALID_LIB_SCOPES = ("all", "shared", "fin_bu", "ecom_bu")


def _compact_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _pick(obj: Any, keys: tuple[str, ...]) -> dict[str, Any]:
    return {k: getattr(obj, k) for k in keys}


def _anchor_bundle_sha256(anchors: list[dict[str, Any]]) -> str:
    raw = json.dumps(anchors, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _compact_evidence_ref(ref: Any, max_anchors: int = 6) -> dict[str, Any]:
    d = ref.model_dump() if hasattr(ref, "model_dump") else dict(ref)
    aids = d.get("evidence_anchor_ids") or []
    d["evidence_anchor_count"] = len(aids)
    d["evidence_anchor_ids"] = aids[:max_anchors]
    return d


def _truncate_preview_rows(rows: list[dict[str, Any]], max_len: int = 120) -> list[dict[str, Any]]:
    return [
        {k: (v[: max_len - 1] + "…" if isinstance(v, str) and len(v) > max_len else v) for k, v in row.items()}
        for row in rows
    ]


def _build_chinese_deny_message(
    *,
    reason_code: str,
    actor_bu: BuId,
    owner_bu: str,
    table_name: str,
    requested_tier: AccessTier,
) -> str:
    a_zh, o_zh, t_zh = _BU_LABEL_ZH.get(actor_bu, actor_bu), _BU_LABEL_ZH.get(owner_bu, owner_bu), _TIER_LABEL_ZH.get(requested_tier, requested_tier)
    msgs = {
        "private_never_cross_denied": f"权限网关已拦截（403）：当前视角【{a_zh}】无权查看【{o_zh}】的「{t_zh}」原始表 `{table_name}`。请切换至归属部门视角，或在「② 清洗与元数据草案」查看清洗聚合视图。",
        "mediator_raw_table_forbidden": f"权限网关已拦截（403）：【跨部门协同】禁止直接读取各部门原始私密表 `{table_name}`（{t_zh}）。请切换至归属部门，或在「② 清洗与元数据草案」预览清洗聚合视图。",
        "elevation_grant_required": f"权限网关已拦截（403）：`{table_name}` 属于【{o_zh}】的「审批脱敏可见」数据，当前【{a_zh}】缺少有效跨部门授权，无法查看。",
        "boundary_aggregate_raw_denied": f"权限网关已拦截（403）：`{table_name}` 属于「仅聚合可见」分级，跨部门视角不可读取原始明细行，请切换至「清洗后聚合视图」预览（k>=10 匿名保护）。",
        "silver_excluded_private_table": f"权限网关已拦截（403）：`{table_name}` 属于「{t_zh}」受控表，物理清洗阶段已严格排除在跨部门清洗视图之外（零泄露隔离）。",
        "silver_upload_preview_forbidden": f"权限网关已拦截（403）：上传原始文件 `{table_name}` 未编译为标准 Silver 表，严格禁止通过 stage='silver' 通道读取。",
        "silver_table_not_allowlisted": f"权限网关已拦截（403）：`{table_name}` 不在已编译标准 Silver 视图白名单内，拒绝通过 stage='silver' 预览。",
    }
    return msgs.get(reason_code, f"权限网关已拦截（403）：【{a_zh}】无权访问 `{table_name}`（原因：{reason_code}），该次拦截已记入不可篡改审计流水。")


def execute_pep_guarded_preview(
    store: GovernanceStore,
    policy: PolicyEngine,
    *,
    workspace_id: str,
    actor_bu: BuId,
    table_name: str,
    stage: PreviewStage = "raw",
    limit: int = 10,
    token: str | None = None,
    actor_role: str | None = None,
    allow_super_admin_workbench_bypass: bool = False,
) -> tuple[SourcePreviewResponse | None, PreviewDeniedResponse | None]:
    """Authoritative Python PEP-enforced sample preview shared by REST API and MCP Gateway."""
    bounded = max(1, min(int(limit), 20))
    store.get_workspace(workspace_id)
    eff_role = (actor_role or f"{actor_bu}_preview_viewer").strip().lower()
    is_sa = bool(allow_super_admin_workbench_bypass and eff_role == "super_admin" and token is None)

    upload = store.get_uploaded_file(workspace_id, table_name)
    src_meta = store.get_source_table(workspace_id, table_name)
    owner, tier, sha = "unknown", "PRIVATE_NEVER_CROSS", ""
    if upload is not None:
        owner, tier, sha = upload.bu_id, upload.access_tier, upload.sha256
    elif src_meta is not None:
        owner, tier, sha = str(src_meta.get("bu_id") or "unknown"), src_meta["access_tier"], str(src_meta.get("sha256") or "")
    elif table_name in _CANONICAL_TABLE_POLICY:
        owner, tier, _ = _CANONICAL_TABLE_POLICY[table_name]
    elif table_name.startswith(("silver_ecom.", "silver_fin.")):
        owner, tier = ("ecom_bu" if table_name.startswith("silver_ecom.") else "fin_bu"), "BOUNDARY_AGGREGATE"

    def _deny(code: str, detail: str, receipt_id: str, req_tier: AccessTier) -> tuple[None, PreviewDeniedResponse]:
        return None, PreviewDeniedResponse(
            code=code,
            message=detail,
            message_zh=_build_chinese_deny_message(reason_code=code, actor_bu=actor_bu, owner_bu=owner, table_name=table_name, requested_tier=req_tier),
            receipt_id=receipt_id,
            requested_tier=req_tier,
            owner_bu=owner,
            actor_bu=actor_bu,
            table_name=table_name,
        )

    def _audit_deny(code: str, detail: str, target: str) -> tuple[None, PreviewDeniedResponse]:
        rcpt = store.append_policy_audit_receipt(
            workspace_id=workspace_id, bu_id=actor_bu, actor_role=eff_role, tool_name="kb_preview_source_sample",
            target_resource=target, requested_tier=tier, decision="deny", reason_code=code, detail=detail, dataset_sha256=sha,  # type: ignore[arg-type]
        )
        policy._emit_receipt(rcpt)
        return _deny(code, detail, rcpt.receipt_id, tier)  # type: ignore[arg-type]

    def _ok_resp(
        *, tname: str, stg: PreviewStage, acc_tier: AccessTier, silver_view: str | None,
        total_rows: int, cols: Any, rows: Any, highlights: Any, receipt_id: str,
    ) -> tuple[SourcePreviewResponse, None]:
        return SourcePreviewResponse(
            workspace_id=workspace_id, table_name=tname, stage=stg, actor_bu=actor_bu, owner_bu=owner,
            access_tier=acc_tier, silver_view_name=silver_view, total_rows=total_rows, columns=cols,
            rows=rows, dirty_highlights=highlights, receipt_id=receipt_id,
        ), None

    if stage == "silver":
        # Strict allowlist enforced unconditionally BEFORE any super_admin or PEP path.
        if upload is not None or table_name.startswith("upload_"):
            return _audit_deny("silver_upload_preview_forbidden", f"Uploaded raw file {table_name!r} is never a compiled Silver table; stage='silver' denied.", f"silver:{table_name}")
        if table_name in _SILVER_EXCLUDED_TABLES:
            return _audit_deny("silver_excluded_private_table", f"Table {table_name!r} ({tier}) is strictly excluded from Silver cross-BU views.", f"silver:{table_name}")
        if table_name not in _SILVER_ALLOWLIST:
            return _audit_deny("silver_table_not_allowlisted", f"Table {table_name!r} is not in the compiled Silver view allowlist.", f"silver:{table_name}")

        if is_sa:
            sv_name, total_rows, cols, rows = store.read_silver_view_preview_rows(workspace_id, table_name, actor_bu, limit=bounded)
            rcpt = store.append_policy_audit_receipt(
                workspace_id=workspace_id, bu_id=actor_bu, actor_role="super_admin", tool_name="kb_preview_source_sample",
                target_resource=f"silver:{table_name}", requested_tier="BOUNDARY_AGGREGATE", decision="redact",
                reason_code="super_admin_demo_preview_allowed",
                detail=f"本地演示超管视角（当前视角={actor_bu}）只读预览清洗视图 {sv_name!r}（已剥离所有绝密与 PII 字段）。",
                dataset_sha256=sha,
            )
            policy._emit_receipt(rcpt)
            return _ok_resp(tname=table_name, stg="silver", acc_tier="BOUNDARY_AGGREGATE", silver_view=sv_name, total_rows=total_rows, cols=cols, rows=rows, highlights=[], receipt_id=rcpt.receipt_id)

        eff_token = token or policy.mint_token(workspace_id=workspace_id, bu_id=actor_bu, actor_role=eff_role)
        # Never pass requested_tier="BOUNDARY_AGGREGATE" — PolicyEngine resolves authoritative post-Silver tier.
        auth = policy.authorize(
            token=eff_token, tool_name="kb_preview_source_sample", target_resource=f"silver:{table_name}",
            raw_row_access=False, expected_bu_id=actor_bu, expected_workspace_id=workspace_id,
        )
        if not auth.allowed:
            return _deny(auth.reason_code, auth.detail, auth.receipt.receipt_id, auth.receipt.requested_tier)
        sv_name, total_rows, cols, rows = store.read_silver_view_preview_rows(workspace_id, table_name, actor_bu, limit=bounded)
        return _ok_resp(tname=table_name, stg="silver", acc_tier=auth.receipt.requested_tier, silver_view=sv_name, total_rows=total_rows, cols=cols, rows=rows, highlights=[], receipt_id=auth.receipt.receipt_id)

    # stage == "raw"
    target = upload.table_name if upload is not None else table_name
    if is_sa:
        total_rows, cols, rows, highlights = (
            store.read_uploaded_file_preview(workspace_id, upload, limit=bounded, super_admin_mask=True)
            if upload is not None
            else store.read_raw_source_preview_rows(workspace_id, table_name, limit=bounded, super_admin_mask=True)
        )
        rcpt = store.append_policy_audit_receipt(
            workspace_id=workspace_id, bu_id=actor_bu, actor_role="super_admin", tool_name="kb_preview_source_sample",
            target_resource=target, requested_tier=tier, decision="redact", reason_code="super_admin_demo_preview_allowed",  # type: ignore[arg-type]
            detail=f"本地演示超管视角（当前视角={actor_bu}）只读预览原始表 {target!r}（归属 {owner} · {tier}），绝密与个人隐私列已强制脱敏。",
            dataset_sha256=sha,
        )
        policy._emit_receipt(rcpt)
        return _ok_resp(tname=target, stg="raw", acc_tier=tier, silver_view=None, total_rows=total_rows, cols=cols, rows=rows, highlights=highlights, receipt_id=rcpt.receipt_id)  # type: ignore[arg-type]

    eff_token = token or policy.mint_token(workspace_id=workspace_id, bu_id=actor_bu, actor_role=eff_role)
    auth = policy.authorize(
        token=eff_token, tool_name="kb_preview_source_sample", target_resource=target,
        raw_row_access=True, expected_bu_id=actor_bu, expected_workspace_id=workspace_id,
    )
    if not auth.allowed:
        return _deny(auth.reason_code, auth.detail, auth.receipt.receipt_id, auth.receipt.requested_tier)
    total_rows, cols, rows, highlights = (
        store.read_uploaded_file_preview(workspace_id, upload, limit=bounded)
        if upload is not None
        else store.read_raw_source_preview_rows(workspace_id, table_name, limit=bounded)
    )
    return _ok_resp(tname=target, stg="raw", acc_tier=tier, silver_view=None, total_rows=total_rows, cols=cols, rows=rows, highlights=highlights, receipt_id=auth.receipt.receipt_id)  # type: ignore[arg-type]


@dataclass(frozen=True)
class VerifiedMcpContext:
    """Verified capability token context bound strictly to the current ASGI request."""

    raw_token: str
    payload: CapabilityTokenPayload
    mcp_scope: McpBuScope


@dataclass(frozen=True)
class _ToolCallEnv:
    ctx: VerifiedMcpContext
    auth: PolicyAuthorizationResult | None


@dataclass(frozen=True)
class ToolSpec:
    """Declarative PEP & scope specification for one MCP tool."""

    name: str
    description: str
    scopes: frozenset[McpBuScope] = _ALL_SCOPES
    target_fn: Callable[[VerifiedMcpContext, dict[str, Any]], str] | None = None
    requested_tier: AccessTier | None = "SHARED_CONTRACT"
    owner_bu_self: bool = False
    raw_row_access: bool = False
    self_authorized: bool = False
    forbid_mediator_code: str | None = None
    forbid_mediator_detail: str = "Federation mediator cannot access BU-private Zone 0/1 resources."
    k_arg: str | None = None


_ACTIVE_MCP_CONTEXT: ContextVar[VerifiedMcpContext | None] = ContextVar("cantir_active_mcp_context", default=None)
_ACTIVE_TOOL_ENV: ContextVar[_ToolCallEnv | None] = ContextVar("cantir_active_tool_env", default=None)


def _require_context() -> VerifiedMcpContext:
    ctx = _ACTIVE_MCP_CONTEXT.get()
    if ctx is None:
        raise RuntimeError("MCP tool invoked without verified Bearer capability context.")
    return ctx


def _tool_env() -> _ToolCallEnv:
    env = _ACTIVE_TOOL_ENV.get()
    if env is None:
        raise RuntimeError("MCP tool handler invoked outside _guarded_tool envelope.")
    return env


def _extract_bearer_token(scope: dict[str, Any]) -> str | None:
    for raw_name, raw_value in scope.get("headers", ()):
        if raw_name.lower() == b"authorization":
            val = raw_value.decode("latin-1").strip()
            return (val[7:].strip() or None) if val.lower().startswith("bearer ") else ""
    return None


class _McpBearerAuthEndpoint:
    """Fail-closed ASGI endpoint verifying HMAC-SHA256 Bearer token & BU scope before MCP."""

    def __init__(self, *, mcp_scope: McpBuScope, expected_bu: BuId, policy: PolicyEngine, session_manager: StreamableHTTPSessionManager) -> None:
        self.mcp_scope, self.expected_bu, self.policy, self.session_manager = mcp_scope, expected_bu, policy, session_manager

    def _record_auth_deny(self, *, actor_role: str, reason_code: str, detail: str) -> str:
        rcpt = self.policy.store.append_policy_audit_receipt(
            workspace_id=_AUTH_SYSTEM_WORKSPACE, bu_id=self.expected_bu, actor_role=actor_role,
            tool_name="mcp_auth_middleware", target_resource=f"/mcp/{self.mcp_scope}",
            requested_tier="PRIVATE_NEVER_CROSS", decision="deny", reason_code=reason_code, detail=detail,
        )
        return rcpt.receipt_id

    async def _send_error(self, send: Any, *, status: int, code: str, message: str, receipt_id: str | None = None) -> None:
        detail = {"mcp_scope": self.mcp_scope, **({"audit_receipt_id": receipt_id} if receipt_id else {})}
        body = ErrorResponse(code=code, message=message, detail=detail, request_id=f"req_{uuid4().hex[:12]}").model_dump_json().encode("utf-8")
        await send({"type": "http.response.start", "status": status, "headers": [(b"content-type", b"application/json"), (b"cache-control", b"no-store"), (b"content-length", str(len(body)).encode("ascii"))]})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        token = _extract_bearer_token(scope)
        if token is None:
            rid = await asyncio.to_thread(self._record_auth_deny, actor_role="anonymous_mcp_caller", reason_code="missing_bearer_token", detail=f"Missing Authorization Bearer capability token for /mcp/{self.mcp_scope}.")
            await self._send_error(send, status=401, code="missing_bearer_token", message="Authorization Bearer capability token is required.", receipt_id=rid)
            return
        try:
            payload = self.policy.verify_token(token, expected_bu_id=self.expected_bu)
        except PolicyTokenError as err:
            rid = await asyncio.to_thread(self._record_auth_deny, actor_role="unverified_mcp_caller", reason_code=err.code, detail=err.message)
            await self._send_error(send, status=err.http_status, code=err.code, message=err.message, receipt_id=rid)
            return
        tok_ctx = _ACTIVE_MCP_CONTEXT.set(VerifiedMcpContext(raw_token=token, payload=payload, mcp_scope=self.mcp_scope))
        try:
            await self.session_manager.handle_request(scope, receive, send)
        finally:
            _ACTIVE_MCP_CONTEXT.reset(tok_ctx)


class _GuardedMCPServer(MCPServer):
    """MCPServer subclass intercepting spoofed BU/workspace args BEFORE schema validation."""

    def __init__(self, *, gateway: McpGateway, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._gateway = gateway

    async def call_tool(self, name: str, arguments: dict[str, Any], context: Any = None) -> Any:
        ctx = _ACTIVE_MCP_CONTEXT.get()
        cleaned = dict(arguments or {})
        if ctx is not None:
            req_bu = cleaned.pop("requested_bu_id", None)
            req_ws = cleaned.pop("requested_workspace_id", None)
            ws_arg = cleaned.get("workspace_id")
            spoof = self._gateway._check_spoofed_param(
                ctx, name,
                requested_bu_id=str(req_bu) if req_bu is not None else None,
                requested_workspace_id=(str(req_ws) if req_ws is not None else (str(ws_arg) if ws_arg is not None else None)),
            )
            if spoof is not None:
                return CallToolResult(content=[TextContent(type="text", text=_compact_json(spoof))], is_error=False)
        return await super().call_tool(name, cleaned, context)


class McpGateway:
    """Loopback MCP Gateway exposing 3 isolated BU-scoped StreamableHTTP endpoints (26 unique tools)."""

    def __init__(self, *, store: GovernanceStore, policy: PolicyEngine, events: EventBroker, decision_store: DecisionStateStore | None = None) -> None:
        self.store, self.policy, self.events = store, policy, events
        self.decision_store = decision_store or DecisionStateStore(store)
        self._servers: dict[McpBuScope, MCPServer] = {}
        self._managers: dict[McpBuScope, StreamableHTTPSessionManager] = {}
        security = TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=["127.0.0.1:*", "127.0.0.1", "localhost:*", "localhost", "testserver"],
            allowed_origins=["http://127.0.0.1:*", "http://localhost:*", "http://testserver"],
        )
        for scope_name in ("bu-finance", "bu-ecommerce", "federation-mediator"):
            typed: McpBuScope = scope_name
            srv = _GuardedMCPServer(
                gateway=self, name=f"cantir-{typed}",
                instructions=f"Cantir v2 权限受控本地 MCP 网关（{typed}）。工作区与部门身份由 Bearer 令牌强制绑定。",
            )
            self._register_tools(srv, typed)
            self._servers[typed] = srv
            self._managers[typed] = StreamableHTTPSessionManager(
                app=srv._lowlevel_server, json_response=True, stateless=True, security_settings=security
            )

    def _check_spoofed_param(
        self, ctx: VerifiedMcpContext, tool_name: str, *, requested_bu_id: str | None = None, requested_workspace_id: str | None = None
    ) -> dict[str, Any] | None:
        checks = [
            (requested_workspace_id, ctx.payload.workspace_id, f"workspace:{requested_workspace_id}", "llm_workspace_param_spoofing_rejected",
             f"Rejected LLM attempt to override workspace_id={ctx.payload.workspace_id!r} with {requested_workspace_id!r}."),
            (requested_bu_id, ctx.payload.bu_id, f"bu:{requested_bu_id}", "llm_bu_param_spoofing_rejected",
             f"Rejected LLM attempt to override verified bu_id={ctx.payload.bu_id!r} with {requested_bu_id!r}."),
        ]
        for supplied, expected, res, code, detail in checks:
            if supplied is not None and supplied != expected:
                rcpt = self.store.append_policy_audit_receipt(
                    workspace_id=ctx.payload.workspace_id, bu_id=ctx.payload.bu_id, actor_role=ctx.payload.actor_role,
                    tool_name=tool_name, target_resource=res, requested_tier="PRIVATE_NEVER_CROSS",
                    decision="deny", reason_code=code, detail=detail,
                )
                self.policy._emit_receipt(rcpt)
                return {"ok": False, "blocked": True, "http_status": 403, "reason_code": code, "message": detail, "audit_receipt_id": rcpt.receipt_id}
        return None

    def _publish_focus(self, ctx: VerifiedMcpContext, *, tool_name: str, title: str, detail: str, payload: dict[str, Any]) -> None:
        self.events.publish(
            workspace_id=ctx.payload.workspace_id, bu_id=ctx.payload.bu_id, event_type="kb_ui_focus", phase="kb_ui_sync",
            title=title, detail=detail,
            payload={**payload, "actor_bu": ctx.payload.bu_id, "tool_name": tool_name, "message_zh": payload.get("message_zh", title), "emitted_at": utc_now_rfc3339()},
        )

    def _guarded_tool(self, server: MCPServer, mcp_scope: McpBuScope, spec: ToolSpec) -> Callable[[Callable[..., dict[str, Any]]], Callable[..., Any]]:
        store, policy = self.store, self.policy

        def decorator(fn: Callable[..., dict[str, Any]]) -> Callable[..., Any]:
            if mcp_scope not in spec.scopes:
                return fn
            sig = inspect.signature(fn)

            @functools.wraps(fn)
            def wrapped(*args: Any, **kwargs: Any) -> str:
                ctx = _require_context()
                bound = sig.bind(*args, **kwargs)
                bound.apply_defaults()
                arg_map, ws_id, bu_id = dict(bound.arguments), ctx.payload.workspace_id, ctx.payload.bu_id

                if spec.forbid_mediator_code and bu_id == "federation_mediator":
                    target = spec.target_fn(ctx, arg_map) if spec.target_fn else "zone0_raw_tables"
                    rcpt = store.append_policy_audit_receipt(
                        workspace_id=ws_id, bu_id=bu_id, actor_role=ctx.payload.actor_role, tool_name=spec.name,
                        target_resource=target, requested_tier="PRIVATE_NEVER_CROSS", decision="deny",
                        reason_code=spec.forbid_mediator_code, detail=spec.forbid_mediator_detail,
                    )
                    policy._emit_receipt(rcpt)
                    return _compact_json({"ok": False, "blocked": True, "http_status": 403, "reason_code": rcpt.reason_code, "message": rcpt.detail, "audit_receipt_id": rcpt.receipt_id})

                if spec.k_arg is not None:
                    k_val = arg_map.get(spec.k_arg)
                    if isinstance(k_val, bool) or not isinstance(k_val, int) or k_val < policy.k_anonymity_floor:
                        rcpt = store.append_policy_audit_receipt(
                            workspace_id=ws_id, bu_id=bu_id, actor_role=ctx.payload.actor_role, tool_name=spec.name,
                            target_resource=f"k_anonymity:{k_val}", requested_tier="BOUNDARY_AGGREGATE", decision="deny",
                            reason_code="k_anonymity_floor_violation",
                            detail=f"k-匿名最小样本底线不可低于 {policy.k_anonymity_floor}（收到 k_min={k_val!r}），权限网关已拒绝执行。",
                        )
                        policy._emit_receipt(rcpt)
                        return _compact_json({"ok": False, "blocked": True, "http_status": 403, "reason_code": "k_anonymity_floor_violation", "message": rcpt.detail, "message_zh": rcpt.detail, "audit_receipt_id": rcpt.receipt_id})

                auth: PolicyAuthorizationResult | None = None
                if not spec.self_authorized:
                    target = spec.target_fn(ctx, arg_map) if spec.target_fn else spec.name
                    owner = bu_id if (spec.owner_bu_self and bu_id in ("fin_bu", "ecom_bu")) else None
                    auth = policy.authorize(
                        token=ctx.raw_token, tool_name=spec.name, target_resource=target, requested_tier=spec.requested_tier,
                        owner_bu=owner, raw_row_access=spec.raw_row_access, expected_bu_id=bu_id, expected_workspace_id=ws_id,  # type: ignore[arg-type]
                    )
                    if not auth.allowed:
                        return _compact_json({"ok": False, "blocked": True, "http_status": auth.http_status, "reason_code": auth.reason_code, "message": auth.detail, "audit_receipt_id": auth.receipt.receipt_id})

                rid_extra = {"audit_receipt_id": auth.receipt.receipt_id} if auth else {}
                env_tok = _ACTIVE_TOOL_ENV.set(_ToolCallEnv(ctx=ctx, auth=auth))
                try:
                    out = fn(*args, **kwargs)
                except AnalyticsError as exc:
                    out = {"ok": False, "error": exc.code, "http_status": exc.http_status, "message": exc.message, "details": exc.details, **rid_extra}
                except (StoreConflictError, StorePermissionError) as exc:
                    st_code = 409 if isinstance(exc, StoreConflictError) else 403
                    out = {"ok": False, "blocked": True, "http_status": st_code, "error": exc.code, "reason_code": exc.code, "message": exc.message, "message_zh": exc.message, **rid_extra}
                except StoreError as exc:
                    st_code = 404 if isinstance(exc, StoreNotFoundError) else 400
                    out = {"ok": False, "error": exc.code, "http_status": st_code, "message": exc.message, "message_zh": exc.message, **rid_extra}
                finally:
                    _ACTIVE_TOOL_ENV.reset(env_tok)
                return _compact_json(out)

            wrapped.__signature__ = sig.replace(return_annotation=str)  # type: ignore[attr-defined]
            wrapped.__annotations__ = {**getattr(fn, "__annotations__", {}), "return": str}
            server.add_tool(wrapped, name=spec.name, description=spec.description, structured_output=False)
            return wrapped

        return decorator

    def _register_tools(self, server: MCPServer, mcp_scope: McpBuScope) -> None:
        store, policy, events, decision_store = self.store, self.policy, self.events, self.decision_store
        publish_focus = self._publish_focus

        def tool(name: str, desc: str, **kw: Any) -> Callable[[Callable[..., dict[str, Any]]], Callable[..., Any]]:
            return self._guarded_tool(server, mcp_scope, ToolSpec(name=name, description=desc, **kw))

        def _ok(env: _ToolCallEnv, **extra: Any) -> dict[str, Any]:
            rid = env.auth.receipt.receipt_id if env.auth else None
            return {"ok": True, "verified_bu_id": env.ctx.payload.bu_id, **({"audit_receipt_id": rid} if rid else {}), **extra}

        def _eff_role(bu_id: BuId) -> str:
            return "federation_mediator" if bu_id == "federation_mediator" else "bu_analyst"

        def _bad_scope(library_scope: str) -> dict[str, Any] | None:
            if library_scope not in _VALID_LIB_SCOPES:
                return {"ok": False, "error": "invalid_library_scope", "message_zh": "library_scope 仅支持 'all'、'shared'、'fin_bu' 或 'ecom_bu'。"}
            return None

        def _require_silver_ready(ws_id: str) -> dict[str, Any] | None:
            ws = store.get_workspace(ws_id)
            compiled = {b.bu_id: b.silver_compiled for b in ws.business_units}
            if not (compiled.get("ecom_bu") and compiled.get("fin_bu")):
                return {"ok": False, "blocked": True, "error": "silver_views_incomplete", "message": "电商部与财务部均须先完成只读清洗视图编译后方可执行跨部门对账。"}
            return None

        # ---- DE Tools (6 total; first 4 dropped on federation-mediator) ----

        @tool("de_list_bu_datasets", "列出当前授权部门视角下的数据源表目录与权限分级状态。", scopes=_BU_ONLY_SCOPES, target_fn=lambda c, _: f"catalog:{c.payload.bu_id}")
        def de_list_bu_datasets() -> dict[str, Any]:
            env = _tool_env()
            ws_id, bu_id = env.ctx.payload.workspace_id, env.ctx.payload.bu_id
            grants = {g.target_resource for g in store.list_active_grants(ws_id, grantee_bu=bu_id)}
            sources = store.annotate_sources_for_bu(ws_id, bu_id, active_grant_resources=grants)
            return _ok(env, workspace_id=ws_id, datasets=[_pick(s, ("table_name", "bu_id", "access_tier", "post_silver_tier", "row_count", "access_status", "access_reason", "preview_allowed", "silver_compiled")) for s in sources])

        @tool("de_profile_dataset", "对当前部门白名单源表执行只读画像统计（隐私列强制脱敏，禁止跨部门读明细）。", scopes=_BU_ONLY_SCOPES, target_fn=lambda _, a: str(a["table_name"]), requested_tier=None, raw_row_access=True)
        def de_profile_dataset(table_name: str, sample_limit: int = 5) -> dict[str, Any]:
            env = _tool_env()
            ws_id, bu_id = env.ctx.payload.workspace_id, env.ctx.payload.bu_id
            ws = store.get_workspace(ws_id)
            if not ws.seeded or not ws.dataset_dir:
                return {"ok": False, "error": "workspace_not_seeded", "message": "请先装载企业演示数据后再画像。"}
            adapter = DuckDbLocalAdapter.from_manifest(workspace_id=ws_id, data_dir=Path(ws.dataset_dir))
            try:
                profile = adapter.profile_table(workspace_id=ws_id, bu_id=bu_id, table_name=table_name, sample_limit=max(1, min(int(sample_limit), 5)))
            except AdapterSecurityError as exc:
                return {"ok": False, "blocked": True, "reason_code": exc.code, "message": exc.message}
            finally:
                adapter.close()
            dumped = profile.model_dump()
            if isinstance(dumped.get("columns"), list):
                dumped["columns"] = [
                    {k: c.get(k) for k in ("name", "dtype", "null_count", "distinct_count", "redacted")} | {"sample_values": (c.get("sample_values") or [])[:3]}
                    for c in dumped["columns"]
                ]
            return _ok(env, profile=dumped)

        @tool("de_inspect_physical_anomalies", "只读扫描当前部门原始表的物理脏数据异常（编码偏移、重复单号、跨期错账等）。", scopes=_BU_ONLY_SCOPES, target_fn=lambda c, _: f"zone0:{c.payload.bu_id}", requested_tier="PRIVATE_NEVER_CROSS", owner_bu_self=True, raw_row_access=True, forbid_mediator_code="mediator_zone0_inspection_forbidden")
        def de_inspect_physical_anomalies() -> dict[str, Any]:
            env = _tool_env()
            ws = store.get_workspace(env.ctx.payload.workspace_id)
            if not ws.seeded or not ws.dataset_dir:
                return {"ok": False, "error": "workspace_not_seeded"}
            return _ok(env, report=inspect_physical_anomalies(Path(ws.dataset_dir), env.ctx.payload.bu_id).model_dump())

        @tool("de_propose_cleansing_plan", "为当前部门生成并持久化确定性物理清洗方案（返回 plan_id 与 plan_sha256）。", scopes=_BU_ONLY_SCOPES, target_fn=lambda c, _: f"zone1_plan:{c.payload.bu_id}", requested_tier="PRIVATE_NEVER_CROSS", owner_bu_self=True, raw_row_access=True, forbid_mediator_code="mediator_zone1_plan_forbidden")
        def de_propose_cleansing_plan(anomaly_ids: list[str] | None = None) -> dict[str, Any]:
            env = _tool_env()
            ws_id, bu_id = env.ctx.payload.workspace_id, env.ctx.payload.bu_id
            ws = store.get_workspace(ws_id)
            if not ws.seeded or not ws.dataset_dir:
                return {"ok": False, "error": "workspace_not_seeded"}
            rec = store.save_cleansing_plan(ws_id, propose_cleansing_plan(Path(ws.dataset_dir), bu_id, anomaly_ids=anomaly_ids))
            return _ok(env, plan={
                "plan_id": rec.plan_id, "plan_sha256": rec.plan_sha256, "bu_id": rec.bu_id, "status": rec.status, "version": rec.version,
                "selected_anomaly_ids": rec.spec.selected_anomaly_ids, "rule_count": len(rec.spec.rules),
                "quarantine_preview_rows": rec.spec.quarantine_preview_rows, "quarantine_preview_wan": rec.spec.quarantine_preview_wan,
                "rules": [_pick(r, ("rule_id", "anomaly_id", "table_name", "operation", "description")) for r in rec.spec.rules],
            })

        @tool("de_compile_silver_views", "校验 plan_sha256 并只读编译本部门标准清洗表（不改动源表）。", target_fn=lambda _, a: str(a["plan_id"]), requested_tier="PRIVATE_NEVER_CROSS", owner_bu_self=True, raw_row_access=True, forbid_mediator_code="mediator_silver_compile_forbidden", forbid_mediator_detail="Federation mediator cannot compile BU-private Silver views.")
        def de_compile_silver_views(plan_id: str, plan_sha256: str, approved_by: str = "bu_owner") -> dict[str, Any]:
            env = _tool_env()
            ws_id, bu_id = env.ctx.payload.workspace_id, env.ctx.payload.bu_id
            ws = store.get_workspace(ws_id)
            if not ws.seeded or not ws.dataset_dir:
                return {"ok": False, "error": "workspace_not_seeded"}
            adb = store.workspace_analytics_db(ws_id)
            compiled = store.mark_cleansing_plan_compiled(
                workspace_id=ws_id, plan_id=plan_id, bu_id=bu_id, plan_sha256=plan_sha256, approved_by=approved_by, expected_version=None,
                compile_fn=lambda spec: compile_silver_views(Path(ws.dataset_dir), bu_id, spec, adb, store=store, workspace_id=ws_id),
            )
            events.publish(
                workspace_id=ws_id, bu_id=bu_id, event_type="silver_views_compiled", phase="zone1_cleansing",
                title=f"{_BU_LABEL_ZH.get(bu_id, bu_id)}清洗标准表已编译完成",
                detail=f"方案 {plan_id} 已只读编译至 {compiled.compiled.schema_name}。",
                payload={"plan_id": plan_id, "plan_sha256": plan_sha256, "schema_name": compiled.compiled.schema_name, "idempotent_replay": compiled.idempotent_replay},
            )
            return _ok(
                env,
                result={
                    "plan": _pick(compiled.plan, ("plan_id", "bu_id", "version", "status", "plan_sha256", "approved_by", "compiled_at")),
                    "compiled": compiled.compiled.model_dump(),
                    "idempotent_replay": compiled.idempotent_replay,
                },
            )

        @tool("de_detect_cross_bu_conflicts", "基于已编译清洗汇总表执行跨部门三数收入桥与权责营销对账，输出证据摘要并联动瀑布图。", target_fn=lambda _, __: "silver_cross_bu_bridge", requested_tier="BOUNDARY_AGGREGATE")
        def de_detect_cross_bu_conflicts(fiscal_month: str = "2026-10", drift_month: str = "2026-11") -> dict[str, Any]:
            env = _tool_env()
            ws_id = env.ctx.payload.workspace_id
            if (nr := _require_silver_ready(ws_id)) is not None:
                return nr
            rep = detect_cross_bu_de_conflicts(store.workspace_analytics_db(ws_id), fiscal_month=fiscal_month, drift_month=drift_month, store=store, workspace_id=ws_id)
            dumped = rep.model_dump()
            anchors = dumped.pop("evidence_anchors", []) or []
            dumped["conflicts"] = [
                {k: c.get(k) for k in ("conflict_id", "conflict_type", "title", "severity", "delta_wan", "ecom_value_wan", "fin_value_wan") if k in c}
                for c in (dumped.get("conflicts") or [])
            ]
            dumped["adjudication_proposals"] = [
                {k: p.get(k) for k in ("proposal_id", "title", "recommended_option", "requires_dual_bu_signoff") if k in p}
                for p in (dumped.get("adjudication_proposals") or [])
            ]
            dumped["anchor_count"] = len(anchors)
            dumped["anchor_bundle_sha256"] = _anchor_bundle_sha256(anchors)
            dumped["sample_anchors"] = [
                {k: a.get(k) for k in ("anchor_id", "bu_id", "source_table", "fiscal_month", "channel_id", "row_count", "amount_wan") if k in a}
                for a in anchors[:4]
            ]
            publish_focus(
                env.ctx, tool_name="de_detect_cross_bu_conflicts",
                title=f"AI 已完成 {fiscal_month} 跨部门口径对账，已在右侧「跨部门决策」展开归因瀑布",
                detail=f"三数收入桥：GMV ¥{rep.revenue_bridge.ecom_gmv_wan:.0f}万 → 净确收 ¥{rep.revenue_bridge.fin_net_recognized_revenue_wan:.0f}万",
                payload={"view": "decision", "sub_view": "waterfall", "fiscal_month": fiscal_month},
            )
            return _ok(env, report=dumped)

        # ---- Governance & Dual-BU Decision Tools (4) ----

        @tool("gov_submit_dual_bu_decision_card", "读取跨部门双边会签决策卡片实时状态并联动右侧会签面板（绝不代替人工签收）。", target_fn=lambda _, a: f"decision:{a['adjudication_id'] or 'adj_q4_budget_cut_2026'}")
        def gov_submit_dual_bu_decision_card(adjudication_id: str = "adj_q4_budget_cut_2026") -> dict[str, Any]:
            env = _tool_env()
            ws_id = env.ctx.payload.workspace_id
            store.get_workspace(ws_id)
            rev, adjs, _, _, _ = decision_store.get_snapshot(ws_id)
            cards = [c for c in adjs if c.adjudication_id == adjudication_id] if adjudication_id else adjs
            if adjudication_id and not cards:
                return {"ok": False, "error": "decision_adjudication_not_found", "message": f"未找到跨部门决策会签单 {adjudication_id!r}。"}
            primary = cards[0] if cards else None
            publish_focus(
                env.ctx, tool_name="gov_submit_dual_bu_decision_card",
                title="已在右侧「跨部门决策」打开双边会签卡片（仅支持财务部 × 电商部独立人工签收，AI 永不代签）",
                detail=f"会签单 {primary.adjudication_id} · 状态 {primary.status} · 方案 {primary.selected_scenario_id}" if primary else "查看跨部门决策会签状态",
                payload={"view": "decision", "sub_view": "signoff", "adjudication_id": primary.adjudication_id if primary else adjudication_id},
            )
            return _ok(env, revision=rev, decision_status=primary.status if primary else "PENDING_DUAL_SIGN", adjudications=[c.model_dump() for c in cards], note_zh="AI 仅展示实时会签状态并联动前端卡片，严格禁止自签或代签；需财务部与电商部各自独立完成签收。")

        @tool("gov_list_approved_contracts", "查询当前工作区已由财务部与电商部双边会签生效的跨部门契约清单（BOUND_CONTRACT）。", target_fn=lambda _, __: "decision_contracts")
        def gov_list_approved_contracts() -> dict[str, Any]:
            env = _tool_env()
            ws_id = env.ctx.payload.workspace_id
            store.get_workspace(ws_id)
            rev, adjs, _, _, _ = decision_store.get_snapshot(ws_id)
            keys = ("contract_id", "adjudication_id", "workspace_id", "title_zh", "status", "selected_scenario_id", "target_cut_pct", "fin_signed", "fin_signed_by", "fin_signed_at", "fin_receipt_id", "ecom_signed", "ecom_signed_by", "ecom_signed_at", "ecom_receipt_id", "contract_bound_at", "evidence_view_hash", "frozen_budget_wan", "updated_at")
            return _ok(env, revision=rev, contracts=[_pick(a, keys) for a in adjs if a.status == "BOUND_CONTRACT" and a.contract_id is not None])

        @tool("gov_test_raw_table_access", "校验当前部门视角对指定原始表的权限网关（PEP）放行/拦截判定，并记录不可篡改审计回执。", self_authorized=True)
        def gov_test_raw_table_access(table_name: str) -> dict[str, Any]:
            env = _tool_env()
            ws_id, bu_id = env.ctx.payload.workspace_id, env.ctx.payload.bu_id
            auth = policy.authorize(token=env.ctx.raw_token, tool_name="gov_test_raw_table_access", target_resource=table_name, raw_row_access=True, expected_bu_id=bu_id, expected_workspace_id=ws_id)
            msg = f"权限网关已拦截对 `{table_name}` 的越权读取（403），已在右侧「组织与权限」定位审计流水" if not auth.allowed else f"权限校验通过：`{table_name}` 允许当前视角只读访问，已在右侧「组织与权限」同步回执"
            publish_focus(env.ctx, tool_name="gov_test_raw_table_access", title=msg, detail=auth.detail, payload={"view": "security", "org_tab": "audit", "highlight_table": table_name, "decision": auth.decision, "reason_code": auth.reason_code, "audit_receipt_id": auth.receipt.receipt_id})
            return {"ok": auth.allowed, "blocked": not auth.allowed, "http_status": auth.http_status, "verified_bu_id": bu_id, "target_resource": table_name, "decision": auth.decision, "reason_code": auth.reason_code, "detail": auth.detail, "audit_receipt": auth.receipt.model_dump()}

        @tool("gov_request_cross_bu_grant", "发起跨部门临时脱敏授权申请：绝密不跨境资产 403 拦截，审批脱敏资产登记待归属部门管理员审批（绝不自动放行）。", self_authorized=True)
        def gov_request_cross_bu_grant(table_name: str, reason_zh: str, duration_hours: int = 24) -> dict[str, Any]:
            env = _tool_env()
            ws_id, bu_id = env.ctx.payload.workspace_id, env.ctx.payload.bu_id
            tbl, rsn = (table_name or "").strip(), (reason_zh or "").strip()
            if not tbl or not rsn:
                return {"ok": False, "error": "invalid_grant_request", "http_status": 400, "message_zh": "请同时提供目标数据表名与中文申请理由。"}
            hours = max(1, min(int(duration_hours), 720))
            try:
                outcome, tier, owner_bu, rcpt = policy.authorize_cross_bu_grant_request(
                    workspace_id=ws_id, table_name=tbl, requester_bu=bu_id, actor_role=env.ctx.payload.actor_role, reason_zh=rsn, duration_hours=hours
                )
            except PolicyDeniedError as exc:
                msg = f"权限网关 403 硬拦截：`{tbl}` 属于绝密不跨境资产，物理禁止跨部门申请提权"
                publish_focus(env.ctx, tool_name="gov_request_cross_bu_grant", title=msg, detail=exc.receipt.detail, payload={"view": "security", "org_tab": "matrix", "highlight_table": tbl, "decision": "deny", "reason_code": exc.receipt.reason_code, "audit_receipt_id": exc.receipt.receipt_id})
                return {"ok": False, "blocked": True, "auto_granted": False, "http_status": 403, "reason_code": exc.receipt.reason_code, "message": exc.receipt.detail, "message_zh": msg, "audit_receipt_id": exc.receipt.receipt_id}

            if outcome == "pending_recorded":
                req = decision_store.record_pending_grant_request(workspace_id=ws_id, table_name=tbl, owner_bu=owner_bu, requester_bu=bu_id, access_tier=tier, reason_zh=rsn, duration_hours=hours, audit_receipt_id=rcpt.receipt_id)
                msg = f"已登记 `{tbl}` 跨部门审批脱敏申请（待人工审批，未自动放行），请在右侧「组织与权限」矩阵与审批队列中处理"
                events.publish(workspace_id=ws_id, bu_id=bu_id, event_type="org_updated", phase="org_rbac", title=f"新增跨部门脱敏待审申请：{tbl}", detail=f"申请方 {_BU_LABEL_ZH.get(bu_id, bu_id)} · 有效期 {hours}h · 未自动放行", payload={"kind": "grant_requested", "request_id": req.request_id, "table_name": tbl, "requester_bu": bu_id, "audit_receipt_id": rcpt.receipt_id})
                publish_focus(env.ctx, tool_name="gov_request_cross_bu_grant", title=msg, detail=rcpt.detail, payload={"view": "security", "org_tab": "matrix", "highlight_table": tbl, "request_id": req.request_id, "audit_receipt_id": rcpt.receipt_id})
                return {"ok": True, "auto_granted": False, "status": "pending", "verified_bu_id": bu_id, "audit_receipt_id": rcpt.receipt_id, "grant_request": req.model_dump(), "message_zh": msg}

            msg = f"当前部门已拥有 `{tbl}` 本地只读权限，无需额外申请。" if outcome == "already_owner" else f"`{tbl}` 已开放聚合或共享口径访问，无需临时提权。"
            publish_focus(env.ctx, tool_name="gov_request_cross_bu_grant", title=msg, detail=rcpt.detail, payload={"view": "security", "org_tab": "matrix", "highlight_table": tbl, "audit_receipt_id": rcpt.receipt_id})
            return {"ok": True, "auto_granted": False, "status": outcome, "access_tier": tier, "verified_bu_id": bu_id, "audit_receipt_id": rcpt.receipt_id, "message_zh": msg}

        # ---- Knowledge Base & Paged Evidence Tools (9) ----

        @tool("kb_get_pipeline_status", "查询当前工作区知识库治理进度、已生效模型摘要、多表画布、可见上传文件及双边确认状态。", target_fn=lambda c, _: f"kb_pipeline:{c.payload.workspace_id}")
        def kb_get_pipeline_status() -> dict[str, Any]:
            env = _tool_env()
            ws_id, bu_id = env.ctx.payload.workspace_id, env.ctx.payload.bu_id
            p = store.get_kb_pipeline_state(ws_id, actor_bu=bu_id, actor_role=_eff_role(bu_id))
            active = [e for e in p.kb_entries if e.status == "active"]
            return _ok(
                env,
                active_kb_count=len(active),
                kb_entries_summary=[_pick(e, ("entry_id", "title_zh", "entity_name_zh", "version", "status", "fields_count", "source_tables", "summary_zh")) for e in active],
                selected_tables=p.selected_tables,
                pipeline={
                    "workspace_id": p.workspace_id,
                    "steps": [s.model_dump() for s in p.steps],
                    "selected_tables": p.selected_tables,
                    "uploads": [_pick(u, ("upload_id", "filename", "table_name", "kind", "bu_id", "access_tier", "row_count")) for u in p.uploads],
                    "connections": [_pick(c, ("connection_id", "name", "adapter_kind", "database", "status_zh")) for c in p.connections],
                    "schema_draft": _pick(p.schema_draft, ("draft_id", "version", "schema_sha256", "status", "entity_name_zh")) | {"selected_fields": [_pick(f, ("key", "label_zh", "access_tier")) for f in p.schema_draft.fields if f.selected]},
                    "business_review": _pick(p.business_review, ("pushed", "pushed_sha256", "fin_confirmed", "ecom_confirmed")),
                    "final_approval": p.final_approval.model_dump(),
                },
            )

        @tool("kb_list_knowledge_base", "查看当前工作区已生效的数据模型、业务词典与文档资产摘要，并联动右侧展开「知识库」。", target_fn=lambda c, _: f"kb_library:{c.payload.workspace_id}")
        def kb_list_knowledge_base(target_entry_id: str | None = None, sub_view: str | None = None, library_scope: str = "all") -> dict[str, Any]:
            if (err := _bad_scope(library_scope)) is not None:
                return err
            env = _tool_env()
            ws_id, bu_id = env.ctx.payload.workspace_id, env.ctx.payload.bu_id
            cat = store.get_kb_catalog(ws_id, actor_bu=bu_id, actor_role=_eff_role(bu_id), library_scope=library_scope, include_content=False)  # type: ignore[arg-type]
            entries = [_pick(e, ("entry_id", "title_zh", "entity_name_zh", "version", "status", "summary_zh", "source_tables", "fields_count")) | {"fields": [_pick(f, ("key", "label_zh", "access_tier")) for f in e.fields]} for e in cat.active_models]
            gloss = [_pick(a, ("asset_id", "title_zh", "library_scope", "access_tier", "summary_zh", "bound_tables", "version")) for a in cat.glossary_assets]
            docs = [_pick(a, ("asset_id", "title_zh", "library_scope", "access_tier", "mime_type", "summary_zh", "bound_tables", "version")) for a in cat.doc_multimodal_assets]
            resolved_id = (target_entry_id or "").strip() or (cat.active_models[0].entry_id if cat.active_models else None)
            publish_focus(env.ctx, tool_name="kb_list_knowledge_base", title="AI 已为你展开当前已生效企业知识库（含数据模型、业务词典与文档资产）", detail=f"共 {len(entries)} 套数据模型 · {len(gloss)} 项业务词典 · {len(docs)} 项文档资产。", payload={"view": "kb_library", "tab": "catalog", "sub_view": sub_view, "step": None, "highlight_table": None, "highlight_entry_id": resolved_id, "library_scope": library_scope, "selected_tables": None})
            return _ok(env, library_scope=library_scope, count=len(entries), total_assets_count=len(entries) + len(gloss) + len(docs), entries=entries, glossaries=gloss, docs=docs, selected_tables=store.get_workspace_canvas_tables(ws_id))

        @tool("kb_select_workspace_tables", "将受控允许的数据表拖入或追加至知识库画布（禁止添加绝密不跨境表），并同步高亮。", target_fn=lambda c, _: f"kb_canvas:{c.payload.workspace_id}")
        def kb_select_workspace_tables(tables: list[str], mode: str = "replace") -> dict[str, Any]:
            if mode not in ("replace", "add"):
                return {"ok": False, "error": "invalid_select_mode", "message_zh": "mode 参数仅支持 'replace' 或 'add'。"}
            env = _tool_env()
            ws_id, bu_id = env.ctx.payload.workspace_id, env.ctx.payload.bu_id
            target = (store.get_workspace_canvas_tables(ws_id) + list(tables)) if mode == "add" else list(tables)
            resp = store.update_workspace_canvas_tables(workspace_id=ws_id, tables=target, source="ai_agent")
            hi = tables[0].strip() if tables and isinstance(tables[0], str) and tables[0].strip() else (resp.tables[0] if resp.tables else None)
            msg = f"AI 已将 {len(resp.tables)} 张关联表拖入右侧知识库画布"
            events.publish(workspace_id=ws_id, bu_id=bu_id, event_type="kb_tables_updated", phase="kb_canvas", title=msg, detail=f"模式：{mode} · 画布表：{', '.join(resp.tables) if resp.tables else '（空）'}", payload={"workspace_id": ws_id, "tables": resp.tables, "selected_tables": resp.tables, "source": "ai_agent", "mode": mode, "updated_at": resp.updated_at})
            publish_focus(env.ctx, tool_name="kb_select_workspace_tables", title=msg, detail=msg, payload={"view": "studio", "step": 1, "highlight_table": hi, "highlight_entry_id": None, "selected_tables": resp.tables})
            return _ok(env, mode=mode, tables=resp.tables, selected_tables=resp.tables, updated_at=resp.updated_at, message_zh=msg)

        @tool("kb_preview_source_sample", "受权限网关保护的数据表样本预览（stage='raw' 看原始表，stage='silver' 仅允许白名单已编译清洗视图；越权 403 拦截）。", self_authorized=True)
        def kb_preview_source_sample(table_name: str, stage: str = "raw", limit: int = 5) -> dict[str, Any]:
            if stage not in ("raw", "silver"):
                return {"ok": False, "error": "invalid_preview_stage", "message_zh": "stage 参数仅支持 'raw' 或 'silver'。"}
            env = _tool_env()
            ws_id, bu_id = env.ctx.payload.workspace_id, env.ctx.payload.bu_id
            preview, denied = execute_pep_guarded_preview(store, policy, workspace_id=ws_id, actor_bu=bu_id, table_name=table_name, stage=stage, limit=max(1, min(int(limit), 10)), token=env.ctx.raw_token, actor_role=env.ctx.payload.actor_role)  # type: ignore[arg-type]
            if denied is not None:
                publish_focus(env.ctx, tool_name="kb_preview_source_sample", title=f"权限网关已拦截越权预览：{table_name}", detail=denied.message_zh, payload={"view": "studio", "step": 2, "stage": stage, "highlight_table": table_name, "highlight_entry_id": None, "selected_tables": None, "message_zh": f"权限网关已拦截对 `{table_name}` 的越权读取（403），已在右侧工作台高亮该表"})
                return {"ok": False, "blocked": True, "http_status": 403, **denied.model_dump()}
            assert preview is not None
            stg_zh, ux_zh = ("原始脏数据样本", "① 选表与预览") if stage == "raw" else ("清洗后标准视图", "② 清洗与元数据草案")
            publish_focus(env.ctx, tool_name="kb_preview_source_sample", title=f"AI 正在预览数据表：{table_name}", detail=f"已在右侧「{ux_zh}」定位 `{table_name}`（{stg_zh}）", payload={"view": "studio", "step": 2, "stage": stage, "highlight_table": table_name, "highlight_entry_id": None, "selected_tables": None, "message_zh": f"AI 已在右侧「{ux_zh}」为你展开 `{table_name}`（{stg_zh}）"})
            dumped = preview.model_dump()
            dumped["rows"] = _truncate_preview_rows(dumped.get("rows") or [])
            hl = dumped.get("dirty_highlights") or []
            if len(hl) > 10:
                dumped["dirty_highlights_total"] = len(hl)
                dumped["dirty_highlights"] = hl[:10]
            return {"ok": True, "audit_receipt_id": preview.receipt_id, "preview": dumped}

        @tool("kb_propose_json_schema", "起草或修订企业知识库元数据 JSON 草案并同步至工作台（绝不替代双部门确认或终审入库）。", target_fn=lambda c, _: f"kb_schema_draft:{c.payload.workspace_id}")
        def kb_propose_json_schema(entity_name_zh: str | None = None, selected_field_keys: list[str] | None = None, field_updates: list[dict[str, Any]] | None = None) -> dict[str, Any]:
            env = _tool_env()
            ws_id, bu_id = env.ctx.payload.workspace_id, env.ctx.payload.bu_id
            cur = store.get_or_create_kb_schema_draft(ws_id)
            by_key, keys = {f.key: f for f in cur.fields}, [f.key for f in cur.fields]
            if selected_field_keys is not None:
                sel = set(selected_field_keys)
                for k in keys:
                    by_key[k] = by_key[k].model_copy(update={"selected": k in sel})
            for upd in field_updates or []:
                if not isinstance(upd, dict) or not isinstance(upd.get("key"), str):
                    continue
                k = upd["key"].strip()
                try:
                    if k in by_key:
                        merged = by_key[k].model_dump() | {ak: upd[ak] for ak in ("label_zh", "json_type", "source_mapping", "formula_zh", "access_tier", "selected", "description_zh") if upd.get(ak) is not None}
                        by_key[k] = KbSchemaField.model_validate(merged)
                    else:
                        nf = KbSchemaField.model_validate(upd)
                        by_key[nf.key] = nf
                        keys.append(nf.key)
                except Exception:
                    continue
            if entity_name_zh is None and selected_field_keys is None and not field_updates:
                upd_draft = cur
            else:
                upd_draft = store.update_kb_schema_draft(workspace_id=ws_id, entity_name_zh=(entity_name_zh or cur.entity_name_zh).strip() or cur.entity_name_zh, fields=[by_key[k] for k in keys])
                events.publish(workspace_id=ws_id, bu_id=bu_id, event_type="kb_schema_updated", phase="kb_schema", title=f"知识库 JSON 字段草案已更新至 v{upd_draft.version}", detail=f"模型：{upd_draft.entity_name_zh} · 指纹 {upd_draft.schema_sha256[:12]}…", payload={"draft_id": upd_draft.draft_id, "version": upd_draft.version, "schema_sha256": upd_draft.schema_sha256})
            publish_focus(env.ctx, tool_name="kb_propose_json_schema", title=f"AI 已联动聚焦「② 清洗与元数据草案」（v{upd_draft.version}）", detail=f"模型：{upd_draft.entity_name_zh} · 指纹 {upd_draft.schema_sha256[:12]}…", payload={"view": "studio", "step": 4, "highlight_table": None, "highlight_entry_id": None, "selected_tables": None, "message_zh": f"AI 已为你定位到右侧「② 清洗与元数据草案」并更新字段结构（v{upd_draft.version} · {upd_draft.entity_name_zh}）"})
            return _ok(
                env,
                schema_draft=_pick(upd_draft, ("draft_id", "version", "schema_sha256", "status", "entity_name_zh"))
                | {
                    "compiled_json_schema": {"type": "object", "required": list((upd_draft.compiled_json_schema or {}).get("required") or [])},
                    "fields": [_pick(f, ("key", "label_zh", "json_type", "source_mapping", "formula_zh", "access_tier", "selected")) for f in upd_draft.fields],
                },
                next_step_zh="知识库元数据草案已同步至右侧工作台「② 清洗与元数据草案」。请核对字段与口径后推送至「③ 口径核对与入库」，由财务部与电商部双边确认后经终审正式入库。",
            )

        @tool("kb_search_knowledge", "使用 SQLite FTS5 BM25 权限受控检索企业知识库，返回紧凑命中摘要并联动知识库高亮。", target_fn=lambda _, a: f"kb_search:{a['library_scope']}")
        def kb_search_knowledge(query: str, library_scope: str = "all", limit: int = 8) -> dict[str, Any]:
            cleaned_q = (query or "").strip()
            if len(cleaned_q) > 300:
                return {"ok": False, "error": "query_too_long", "http_status": 400, "message_zh": "检索关键词不可超过 300 字符。"}
            if (err := _bad_scope(library_scope)) is not None:
                return err
            env = _tool_env()
            ws_id, bu_id = env.ctx.payload.workspace_id, env.ctx.payload.bu_id
            hits = store.search_kb_bm25(ws_id, query=cleaned_q, actor_bu=bu_id, actor_role=_eff_role(bu_id), library_scope=library_scope, limit=max(1, min(int(limit), 20)))  # type: ignore[arg-type]
            top = hits[0] if hits else None
            msg = f"AI 已按「{cleaned_q}」完成 BM25 知识检索（命中 {len(hits)} 条受控资产）" if cleaned_q else "AI 已展开企业知识库检索视图"
            publish_focus(env.ctx, tool_name="kb_search_knowledge", title=msg, detail=f"最相关资产：{top.title_zh}（BM25 分值 {top.score}）" if top else f"关键词「{cleaned_q}」未命中当前部门可见资产。", payload={"view": "kb_library", "tab": "catalog", "step": None, "highlight_table": None, "highlight_entry_id": top.asset_id if top and top.asset_kind == "data_model" else None, "highlight_asset_id": top.asset_id if top and top.asset_kind != "data_model" else None, "selected_tables": None, "query": cleaned_q})
            compact_hits = [
                {
                    "asset_id": h.asset_id, "title_zh": h.title_zh, "asset_kind": h.asset_kind,
                    "library_scope": h.library_scope, "snippet": h.snippet_zh, "bm25_score": h.score,
                    "version": str((h.metadata_json or {}).get("version") or "v1"),
                }
                for h in hits
            ]
            return _ok(env, engine="sqlite_fts5_bm25", query=cleaned_q, library_scope=library_scope, total_hits=len(compact_hits), hits=compact_hits)

        @tool("kb_get_knowledge_graph", "读取权限受控的企业双向知识图谱（表间关联键、概念边与密级隔离墙），并联动「关联图谱」视图。", target_fn=lambda _, a: f"kb_graph:{a['library_scope']}")
        def kb_get_knowledge_graph(library_scope: str = "all", focus_node_id: str = "", include_fields: bool = False) -> dict[str, Any]:
            if (err := _bad_scope(library_scope)) is not None:
                return err
            env = _tool_env()
            ws_id, bu_id = env.ctx.payload.workspace_id, env.ctx.payload.bu_id
            focus = (focus_node_id or "").strip()
            g = store.build_kb_graph(ws_id, actor_bu=bu_id, actor_role=_eff_role(bu_id), library_scope=library_scope, include_fields=bool(include_fields), expand_node_id=(focus or None))  # type: ignore[arg-type]
            nids = {n.id for n in g.nodes}
            resolved = next((c for c in (focus, f"table:{focus}", f"model:{focus}", f"asset:{focus}") if focus and c in nids), None)
            jkeys = [f"{e.source}<->{e.target}({e.label_zh})" for e in g.edges if e.kind == "join_key"]
            links = [f"{e.source}->{e.target}" for e in g.edges if e.kind in ("defines_concept", "documents")]
            publish_focus(env.ctx, tool_name="kb_get_knowledge_graph", title=f"AI 已为你展开企业双向知识图谱（{g.stats.node_count} 节点 · {g.stats.edge_count} 条关联边）", detail=f"聚焦节点：{resolved}" if resolved else f"范围：{library_scope} · 含 {len(jkeys)} 条表间主键关联", payload={"view": "kb_library", "tab": "graph", "step": None, "highlight_table": None, "highlight_entry_id": None, "highlight_node_id": resolved, "expand_node_id": resolved, "include_fields": bool(include_fields), "library_scope": library_scope, "selected_tables": None})
            nodes = [n for n in g.nodes if n.kind != "field"] + [n for n in g.nodes if n.kind == "field"][:6]
            return _ok(
                env, workspace_id=ws_id, library_scope=library_scope, include_fields=bool(include_fields),
                focus_node_id=resolved, stats=g.stats.model_dump(), join_keys=jkeys, linked_concepts=links[:12],
                nodes=[
                    {
                        "id": n.id, "kind": n.kind, "label_zh": n.label_zh, "locked": n.locked,
                        **({"access_tier": n.access_tier} if n.access_tier != "SHARED_CONTRACT" else {}),
                        **({"owner_bu": n.owner_bu} if n.owner_bu != "federation_mediator" else {}),
                    }
                    for n in nodes
                ],
            )

        @tool("kb_read_asset", "全文精读受控企业知识资产（业务词典、纪要、多模态文档）；无权访问或不存在统一返回 404（零存在性泄露）。", self_authorized=True)
        def kb_read_asset(asset_id: str) -> dict[str, Any]:
            env = _tool_env()
            ws_id, bu_id, cid = env.ctx.payload.workspace_id, env.ctx.payload.bu_id, (asset_id or "").strip()
            try:
                asset = store.get_kb_asset(ws_id, cid, actor_bu=bu_id, actor_role=_eff_role(bu_id))
            except (StoreNotFoundError, StorePermissionError):
                rcpt = store.append_policy_audit_receipt(workspace_id=ws_id, bu_id=bu_id, actor_role=env.ctx.payload.actor_role, tool_name="kb_read_asset", target_resource=f"kb_asset:{cid}", requested_tier="PRIVATE_NEVER_CROSS", decision="deny", reason_code="kb_asset_not_found", detail=f"知识资产 {cid!r} 不存在或当前视角不可见。")
                policy._emit_receipt(rcpt)
                return {"ok": False, "blocked": True, "http_status": 404, "error": "kb_asset_not_found", "reason_code": "kb_asset_not_found", "message": rcpt.detail, "message_zh": rcpt.detail, "audit_receipt_id": rcpt.receipt_id}
            rcpt = store.append_policy_audit_receipt(workspace_id=ws_id, bu_id=bu_id, actor_role=env.ctx.payload.actor_role, tool_name="kb_read_asset", target_resource=f"kb_asset:{asset.asset_id}", requested_tier=asset.access_tier, decision="allow", reason_code="kb_asset_read_allowed", detail=f"全文读取受控知识资产《{asset.title_zh}》（{asset.asset_id} · {asset.version}）。")
            policy._emit_receipt(rcpt)
            publish_focus(env.ctx, tool_name="kb_read_asset", title=f"AI 正在全文精读知识资产《{asset.title_zh}》", detail=f"资产编号 {asset.asset_id} · 版本 {asset.version}", payload={"view": "kb", "tab": "catalog", "asset_id": asset.asset_id, "highlight_asset_id": asset.asset_id, "asset_kind": asset.asset_kind, "library_scope": "all"})
            md = asset.content_md
            trunc = len(md) > 4200
            return {
                "ok": True, "verified_bu_id": bu_id, "audit_receipt_id": rcpt.receipt_id,
                **_pick(asset, ("asset_id", "asset_kind", "library_scope", "title_zh", "summary_zh", "mime_type", "access_tier", "owner_bu", "bound_tables", "bound_fields", "keywords", "version", "source_ref")),
                "content_md": (md[:4200] + "\n…（已截断，完整正文请于右侧知识库查看）") if trunc else md,
                "truncated": trunc, "has_media_svg": bool(asset.media_svg),
            }

        @tool("kb_get_evidence_bundle", "分页拉取跨部门对账的清洗证据锚点明细（k-匿名保护，共享锚点指纹）。", target_fn=lambda c, a: f"silver_evidence_bundle:{c.payload.workspace_id}:{a['fiscal_month']}", requested_tier="BOUNDARY_AGGREGATE")
        def kb_get_evidence_bundle(workspace_id: str | None = None, offset: int = 0, limit: int = 10, fiscal_month: str = "2026-10", drift_month: str = "2026-11") -> dict[str, Any]:
            env = _tool_env()
            ws_id = env.ctx.payload.workspace_id
            if (nr := _require_silver_ready(ws_id)) is not None:
                return nr
            off, lim = max(0, int(offset)), max(1, min(int(limit), 10))
            rep = detect_cross_bu_de_conflicts(store.workspace_analytics_db(ws_id), fiscal_month=fiscal_month, drift_month=drift_month, store=store, workspace_id=ws_id)
            anchors = [a.model_dump() for a in rep.evidence_anchors]
            page = anchors[off : off + lim]
            return _ok(env, workspace_id=ws_id, fiscal_month=fiscal_month, total_anchors=len(anchors), offset=off, limit=lim, has_more=(off + len(page)) < len(anchors), anchor_bundle_sha256=_anchor_bundle_sha256(anchors), anchors=page)

        # ---- DA Analytics Tools (4, including Wave 3 SKU Cost Quantile Drilldown) ----

        @tool("da_query_contract_metric", "基于已编译清洗标准表执行白名单核心指标聚合查询，强制 k-匿名守卫并返回证据哈希。", target_fn=lambda _, a: f"silver_metric:{a['metric']}:{a['group_by']}", requested_tier="BOUNDARY_AGGREGATE", k_arg="k_min")
        def da_query_contract_metric(metric: str, group_by: str = "channel_id", fiscal_month: str = "2026-10", k_min: int = 10, channel_filter: str | None = None, vip_tier_filter: str | None = None, contract_version_id: str = "baseline") -> dict[str, Any]:
            env = _tool_env()
            res = _da_query_contract_metric(store, metric=metric, group_by=group_by, fiscal_month=fiscal_month, k_min=k_min, contract_version_id=contract_version_id, channel_filter=channel_filter, vip_tier_filter=vip_tier_filter, audit_receipt_id=env.auth.receipt.receipt_id, workspace_id=env.ctx.payload.workspace_id)  # type: ignore[union-attr]
            return _ok(env, **(res.model_dump() | {"evidence_ref": _compact_evidence_ref(res.evidence_ref)}))

        @tool("da_variance_waterfall", "计算跨部门三数收入确认瀑布、权责营销瀑布与四渠道 ROI 排名倒挂，并联动瀑布图。", target_fn=lambda _, a: f"silver_waterfall:{a['bridge_type']}:{a['fiscal_month']}", requested_tier="BOUNDARY_AGGREGATE", k_arg="k_min")
        def da_variance_waterfall(bridge_type: str = "all", fiscal_month: str = "2026-10", k_min: int = 10, contract_version_id: str = "baseline") -> dict[str, Any]:
            env = _tool_env()
            res = _da_variance_waterfall(store, bridge_type=bridge_type, fiscal_month=fiscal_month, k_min=k_min, contract_version_id=contract_version_id, audit_receipt_id=env.auth.receipt.receipt_id, workspace_id=env.ctx.payload.workspace_id)  # type: ignore[union-attr]
            publish_focus(env.ctx, tool_name="da_variance_waterfall", title=f"AI 已拆解 {fiscal_month} 收入与营销归因瀑布，并在右侧「跨部门决策」定位瀑布图", detail=f"GMV ¥{res.ecom_gmv_wan:.0f}万 → 财务净确收 ¥{res.fin_net_recognized_rev_wan:.0f}万 · 权责营销 ¥{res.fin_accrued_mktg_wan:.0f}万", payload={"view": "decision", "sub_view": "waterfall", "fiscal_month": fiscal_month})
            dumped = res.model_dump()
            dumped["evidence_ref"] = _compact_evidence_ref(res.evidence_ref)
            dumped["revenue_waterfall"] = [
                {k: s.get(k) for k in ("step_id", "label_zh", "delta_wan", "cumulative_wan", "step_kind") if k in s}
                for s in dumped.get("revenue_waterfall") or []
            ]
            dumped["marketing_waterfall"] = [
                {k: s.get(k) for k in ("step_id", "label_zh", "delta_wan", "cumulative_wan", "step_kind") if k in s}
                for s in dumped.get("marketing_waterfall") or []
            ]
            dumped["channel_breakdown"] = [
                {k: c.get(k) for k in ("channel_id", "channel_name_zh", "gmv_wan", "valid_order_wan", "net_recognized_rev_wan", "return_rate_pct", "accrued_mktg_wan", "cm2_margin_wan", "gmv_roi", "net_roi", "ecom_rank", "fin_rank", "rank_shift") if k in c}
                for c in dumped.get("channel_breakdown") or []
            ]
            return _ok(env, **dumped)

        @tool("da_cohort_breakdown", "按渠道（CH1..CH4）、会员等级（V1..V6）或月度序列展开跨部门经营漏斗与保护标签。", target_fn=lambda _, a: f"silver_cohort:{a['dimension']}:{a['fiscal_month']}", requested_tier="BOUNDARY_AGGREGATE", k_arg="k_min")
        def da_cohort_breakdown(dimension: str = "channel_id", fiscal_month: str = "2026-10", k_min: int = 10, channel_filter: str | None = None, contract_version_id: str = "baseline") -> dict[str, Any]:
            env = _tool_env()
            res = _da_cohort_breakdown(store, dimension=dimension, fiscal_month=fiscal_month, k_min=k_min, channel_filter=channel_filter, contract_version_id=contract_version_id, audit_receipt_id=env.auth.receipt.receipt_id, workspace_id=env.ctx.payload.workspace_id)  # type: ignore[union-attr]
            return _ok(env, **(res.model_dump() | {"evidence_ref": _compact_evidence_ref(res.evidence_ref)}))

        @tool("da_sku_cost_quantile_drilldown", "跨部门审批脱敏商品成本分位下钻（受 access_grants 门控：未获电商部授权 403；授权后返回脱敏成本分位带，零 SKU 明细）。", target_fn=lambda _, __: "ecom_sku_supplier_cost", requested_tier=None, raw_row_access=False, k_arg="k_min")
        def da_sku_cost_quantile_drilldown(top_n: int = 15, buckets: int = 5, fiscal_month: str = "2026-10", k_min: int = 10) -> dict[str, Any]:
            env = _tool_env()
            eff_k = max(int(k_min), int(env.auth.k_anonymity_min or policy.k_anonymity_floor))  # type: ignore[union-attr]
            res = _da_sku_cost_quantile_drilldown(store, env.ctx.payload.workspace_id, fiscal_month=fiscal_month, top_n=max(1, min(int(top_n), 50)), buckets=max(2, min(int(buckets), 10)), k_min=eff_k, audit_receipt_id=env.auth.receipt.receipt_id)  # type: ignore[union-attr]
            return _ok(env, grant_id=env.auth.grant_id, **res.model_dump())  # type: ignore[union-attr]

        # ---- DS Constraint Simulation & Drift Guard Tools (3) ----

        @tool("ds_fit_channel_elasticity", "基于只读清洗历史日耗与财务净确收，闭式拟合各渠道边际递减弹性与边际 CM2。", target_fn=lambda _, a: f"ds_elasticity:{a['fiscal_month']}", requested_tier="BOUNDARY_AGGREGATE", k_arg="k_min")
        def ds_fit_channel_elasticity(fiscal_month: str = "2026-10", k_min: int = 10, lookback_months: int = 12, contract_version_id: str = "baseline") -> dict[str, Any]:
            env = _tool_env()
            res = _ds_fit_channel_elasticity(store, fiscal_month=fiscal_month, k_min=k_min, lookback_months=lookback_months, contract_version_id=contract_version_id, audit_receipt_id=env.auth.receipt.receipt_id, workspace_id=env.ctx.payload.workspace_id)  # type: ignore[union-attr]
            return _ok(env, **(res.model_dump() | {"evidence_ref": _compact_evidence_ref(res.evidence_ref)}))

        @tool("ds_simulate_budget_scenarios", "运行确定性四方案预算压降约束仿真（一刀切 vs 方案 A/B/C），输出各渠道前后预算与 CM2 对比并联动决策面板。", target_fn=lambda _, a: f"ds_budget_sim:{a['fiscal_month']}:{float(a['target_cut_pct']):.2f}", requested_tier="BOUNDARY_AGGREGATE", k_arg="k_min")
        def ds_simulate_budget_scenarios(target_cut_pct: float = 0.20, fiscal_month: str = "2026-10", protect_channels: list[str] | None = None, protect_vip_tiers: list[str] | None = None, max_single_channel_cut_pct: float = 0.45, k_min: int = 10, contract_version_id: str = "baseline") -> dict[str, Any]:
            env = _tool_env()
            ws_id = env.ctx.payload.workspace_id
            res = _ds_simulate_budget_scenarios(store, target_cut_pct=target_cut_pct, fiscal_month=fiscal_month, protect_channels=tuple(protect_channels) if protect_channels is not None else ("CH4",), protect_vip_tiers=tuple(protect_vip_tiers) if protect_vip_tiers is not None else ("V5", "V6"), max_single_channel_cut_pct=max_single_channel_cut_pct, k_min=k_min, contract_version_id=contract_version_id, audit_receipt_id=env.auth.receipt.receipt_id, workspace_id=ws_id)  # type: ignore[union-attr]
            decision_store.record_simulation(ws_id, target_cut_pct=res.target_cut_pct, fiscal_month=res.fiscal_month, protect_channels=res.protect_channels, protect_vip_tiers=res.protect_vip_tiers, max_single_channel_cut_pct=res.max_single_channel_cut_pct, k_min=res.k_min, recommended_scenario_id=res.recommended_scenario_id, view_hash=res.evidence_ref.view_hash)
            publish_focus(env.ctx, tool_name="ds_simulate_budget_scenarios", title=f"AI 已完成预算削减 {round(res.target_cut_pct * 100)}% 四方案仿真，并在右侧「跨部门决策」高亮推荐方案", detail=f"推荐方案：{res.recommended_scenario_id} · 压降目标 ¥{res.target_cut_wan:.2f}万", payload={"view": "decision", "sub_view": "scenarios", "scenario_id": res.recommended_scenario_id, "fiscal_month": res.fiscal_month})
            compact_sc = [
                {
                    "scenario_id": sc.scenario_id, "label_zh": sc.label_zh, "is_recommended": sc.is_recommended,
                    "after_spend_wan": sc.after_total_spend_wan, "cut_wan": sc.total_spend_cut_wan, "achieved_cut_pct": sc.achieved_cut_pct,
                    "projected_gmv_wan": sc.projected_gmv_wan, "projected_net_rev_wan": sc.projected_net_rev_wan, "projected_cm2_wan": sc.projected_cm2_wan,
                    "delta_cm2_wan": sc.delta_cm2_wan, "projected_net_roi": sc.projected_net_roi, "kol_unwound_wan": sc.kol_accrual_unwound_wan,
                    "delta_vs_flat": sc.delta_vs_flat_cut.model_dump(), "constraints_all_passed": sc.constraints_checked.all_passed,
                    **({"violations": sc.constraints_checked.violations} if sc.constraints_checked.violations else {}),
                    "allocations": [
                        {"ch": a.channel_id, **({"protected": True} if a.protected else {}), "before": a.before_spend_wan, "after": a.after_spend_wan, "cut_pct": a.cut_pct, **({"kol_cut": a.kol_accrual_cut_wan} if a.kol_accrual_cut_wan > 0 else {}), "cm2": a.projected_cm2_wan, "net_roi": a.projected_net_roi}
                        for a in sc.allocations
                    ],
                }
                for sc in res.scenarios
            ]
            return _ok(
                env,
                **_pick(res, ("fiscal_month", "k_min", "target_cut_pct", "target_cut_wan", "protect_channels", "protect_vip_tiers", "max_single_channel_cut_pct", "baseline_spend_wan", "baseline_gmv_wan", "baseline_net_rev_wan", "baseline_cm2_wan", "baseline_net_roi", "recommended_scenario_id", "recommendation_rationale_zh")),
                v6_t30_exemption_impact=res.v6_t30_exemption_impact.model_dump(),
                scenarios=compact_sc,
                evidence_ref=_compact_evidence_ref(res.evidence_ref),
            )

        @tool("ds_register_drift_guard", "评估次月经营指标漂移护栏；触发真实数据熔断时冻结预算并重开双边会签，联动漂移守卫视图。", target_fn=lambda _, a: f"ds_drift_guard:{a['metric_name']}:{a['channel_id']}:{a['observed_month']}", requested_tier="BOUNDARY_AGGREGATE", k_arg="k_min")
        def ds_register_drift_guard(metric_name: str = "return_rate_pct", threshold_pct: float = 35.0, baseline_month: str = "2026-10", observed_month: str = "2026-11", observed_override_pct: float | None = None, freeze_budget_wan: float = 60.0, channel_id: str = "CH1", k_min: int = 10, contract_version_id: str = "baseline") -> dict[str, Any]:
            env = _tool_env()
            ws_id = env.ctx.payload.workspace_id
            res = _ds_register_drift_guard(store, metric_name=metric_name, threshold_pct=threshold_pct, baseline_month=baseline_month, observed_month=observed_month, observed_override_pct=observed_override_pct, freeze_budget_wan=freeze_budget_wan, channel_id=channel_id, k_min=k_min, contract_version_id=contract_version_id, audit_receipt_id=env.auth.receipt.receipt_id, workspace_id=ws_id)  # type: ignore[union-attr]
            _primary, reopened = decision_store.record_drift_evaluation(ws_id, res)
            if res.breached:
                publish_focus(env.ctx, tool_name="ds_register_drift_guard", title=f"触发高危漂移熔断：{res.channel_id} {res.observed_month} 达 {res.observed_value:.2f}%（冻结 ¥{res.freeze_budget_wan:.0f}万 并重开双边会签）", detail=res.recommended_action, payload={"view": "decision", "sub_view": "drift", "guard_id": res.guard_id, "reopened_adjudication_ids": reopened})
            return _ok(env, reopened_adjudication_ids=reopened, **(res.model_dump() | {"evidence_ref": _compact_evidence_ref(res.evidence_ref)}))

    @asynccontextmanager
    async def lifespan(self) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            for manager in self._managers.values():
                await stack.enter_async_context(manager.run())
            yield

    def mount_on_fastapi(self, app: FastAPI) -> None:
        """Register `/mcp/{bu_scope}` (with and without trailing slash) directly with zero 307 redirects."""
        for mcp_scope, manager in self._managers.items():
            endpoint = _McpBearerAuthEndpoint(mcp_scope=mcp_scope, expected_bu=MCP_SCOPE_TO_BU[mcp_scope], policy=self.policy, session_manager=manager)
            app.router.routes.append(Route(f"/mcp/{mcp_scope}", endpoint=endpoint, methods=["GET", "POST", "DELETE"]))
            app.router.routes.append(Route(f"/mcp/{mcp_scope}/", endpoint=endpoint, methods=["GET", "POST", "DELETE"]))


__all__ = ["McpGateway", "ToolSpec", "VerifiedMcpContext", "BU_TO_MCP_SCOPE", "MCP_SCOPE_TO_BU", "execute_pep_guarded_preview"]
