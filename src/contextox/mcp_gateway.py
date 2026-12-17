"""Loopback Python MCP Gateway mounted on FastAPI at `/mcp/{bu_scope}`.

Security invariants:
- Uses `mcp.server.mcpserver.MCPServer` + `StreamableHTTPSessionManager(stateless=True, json_response=True)`.
- ASGI Bearer auth wrapper validates HMAC-SHA256 signature, expiration, AND exact `bu_scope` match
  BEFORE handing any request to MCP (`401` missing, `403` forged/expired/wrong-scope, fail closed
  with an immutable `PolicyAuditReceipt`).
- Tool handlers read `(workspace_id, bu_id, actor_role)` strictly from the verified Bearer token
  via `ContextVar` — LLM tool arguments can NEVER override `workspace_id` or `bu_id`.
"""

from __future__ import annotations

from contextlib import AsyncExitStack, asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, AsyncIterator
from uuid import uuid4

from fastapi import FastAPI
from mcp.server.mcpserver import MCPServer
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from starlette.routing import Route

from contextox.adapters.base import AdapterSecurityError, utc_now_rfc3339
from contextox.adapters.duckdb_local import DuckDbLocalAdapter
from contextox.analytics_duckdb import (
    AnalyticsError,
    da_cohort_breakdown as _da_cohort_breakdown,
    da_query_contract_metric as _da_query_contract_metric,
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
    PolicyDeniedError,
    PolicyEngine,
    PolicyTokenError,
    _CANONICAL_TABLE_POLICY,
)
from contextox.runtime import EventBroker
from contextox.store import (
    GovernanceStore,
    StoreError,
    StoreNotFoundError,
    StorePermissionError,
)


_BU_LABEL_ZH: dict[str, str] = {
    "fin_bu": "财务部",
    "ecom_bu": "电商部",
    "federation_mediator": "跨部门协同",
}

_TIER_LABEL_ZH: dict[str, str] = {
    "PRIVATE_NEVER_CROSS": "绝密不跨境",
    "ELEVATION_GATED": "审批脱敏可见",
    "BOUNDARY_AGGREGATE": "仅聚合可见",
    "SHARED_CONTRACT": "共享口径",
}

_SILVER_EXCLUDED_TABLES: frozenset[str] = frozenset(
    {
        "ecom_ad_creatives_bids",
        "ecom_sku_supplier_cost",
        "fin_company_pnl",
        "fin_fixed_cost_payroll",
    }
)


def _compact_json(payload: dict[str, Any]) -> str:
    """Serialize MCP tool output as compact UTF-8 JSON (zero ASCII escaping/whitespace bloat)."""
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _build_chinese_deny_message(
    *,
    reason_code: str,
    actor_bu: BuId,
    owner_bu: str,
    table_name: str,
    requested_tier: AccessTier,
) -> str:
    actor_zh = _BU_LABEL_ZH.get(actor_bu, actor_bu)
    owner_zh = _BU_LABEL_ZH.get(owner_bu, owner_bu)
    tier_zh = _TIER_LABEL_ZH.get(requested_tier, requested_tier)
    if reason_code == "private_never_cross_denied":
        return (
            f"权限网关已拦截（403）：当前视角【{actor_zh}】无权查看【{owner_zh}】的「{tier_zh}」原始表 `{table_name}`。"
            "请切换至归属部门视角查看，或在「② 清洗与元数据草案」查看清洗脱敏后的聚合视图。"
        )
    if reason_code == "mediator_raw_table_forbidden":
        return (
            f"权限网关已拦截（403）：【跨部门协同】禁止直接读取各部门原始私密表 `{table_name}`（{tier_zh}）。"
            "请切换至归属部门查看原始数据，或在「② 清洗与元数据草案」预览清洗聚合视图。"
        )
    if reason_code == "elevation_grant_required":
        return (
            f"权限网关已拦截（403）：`{table_name}` 属于【{owner_zh}】的「审批脱敏可见」数据，"
            f"当前【{actor_zh}】缺少有效跨部门授权，无法查看。"
        )
    if reason_code == "boundary_aggregate_raw_denied":
        return (
            f"权限网关已拦截（403）：`{table_name}` 属于「仅聚合可见」分级，跨部门视角不可读取原始明细行，"
            "请切换到「清洗后聚合视图」预览（满足 k>=10 匿名保护）。"
        )
    if reason_code == "silver_excluded_private_table":
        return (
            f"权限网关已拦截（403）：`{table_name}` 属于「{tier_zh}」受控表，"
            "在物理清洗阶段已被严格排除在跨部门清洗视图之外（零泄露隔离）。"
        )
    return (
        f"权限网关已拦截（403）：【{actor_zh}】无权访问 `{table_name}`（原因：{reason_code}），"
        "该次越权拦截已记入不可篡改审计流水。"
    )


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
    """Authoritative Python PEP-enforced real sample preview shared by REST API and MCP Gateway.

    Note: `allow_super_admin_workbench_bypass` is ONLY permitted from the loopback HTTP Workbench
    preview route (`token is None`) and is NEVER enabled for LLM MCP capability tokens.
    Even in local Demo Super-Admin preview mode, PII/secret columns remain masked and every
    preview writes an immutable `PolicyAuditReceipt` (`decision="redact"`).
    """
    bounded_limit = max(1, min(int(limit), 20))
    store.get_workspace(workspace_id)
    is_super_admin_preview = bool(
        allow_super_admin_workbench_bypass and actor_role == "super_admin" and token is None
    )

    upload = store.get_uploaded_file(workspace_id, table_name)
    src_meta = store.get_source_table(workspace_id, table_name)

    resolved_owner: str = "unknown"
    resolved_tier: AccessTier = "PRIVATE_NEVER_CROSS"
    resolved_sha: str = ""
    if upload is not None:
        resolved_owner = upload.bu_id
        resolved_tier = upload.access_tier
        resolved_sha = upload.sha256
    elif src_meta is not None:
        resolved_owner = str(src_meta.get("bu_id") or "unknown")
        resolved_tier = src_meta["access_tier"]
        resolved_sha = str(src_meta.get("sha256") or "")
    elif table_name in _CANONICAL_TABLE_POLICY:
        owner_c, tier_c, _ = _CANONICAL_TABLE_POLICY[table_name]
        resolved_owner = owner_c
        resolved_tier = tier_c
    elif table_name.startswith("silver_ecom."):
        resolved_owner = "ecom_bu"
        resolved_tier = "BOUNDARY_AGGREGATE"
    elif table_name.startswith("silver_fin."):
        resolved_owner = "fin_bu"
        resolved_tier = "BOUNDARY_AGGREGATE"

    if is_super_admin_preview:
        if stage == "raw":
            target_resource = upload.table_name if upload is not None else table_name
            if upload is not None:
                total_rows, cols, rows, highlights = store.read_uploaded_file_preview(
                    workspace_id, upload, limit=bounded_limit, super_admin_mask=True
                )
            else:
                total_rows, cols, rows, highlights = store.read_raw_source_preview_rows(
                    workspace_id, table_name, limit=bounded_limit, super_admin_mask=True
                )
            receipt = store.append_policy_audit_receipt(
                workspace_id=workspace_id,
                bu_id=actor_bu,
                actor_role="super_admin",
                tool_name="kb_preview_source_sample",
                target_resource=target_resource,
                requested_tier=resolved_tier,
                decision="redact",
                reason_code="super_admin_demo_preview_allowed",
                detail=(
                    f"本地演示超管视角（super_admin，当前视角={actor_bu}）只读预览原始表 "
                    f"{target_resource!r}（归属 {resolved_owner} · 分级 {resolved_tier}），"
                    "所有绝密与个人隐私列已强制脱敏为 [绝密列 · 超管脱敏展示]。"
                ),
                dataset_sha256=resolved_sha,
            )
            policy._emit_receipt(receipt)
            return (
                SourcePreviewResponse(
                    workspace_id=workspace_id,
                    table_name=upload.table_name if upload is not None else table_name,
                    stage="raw",
                    actor_bu=actor_bu,
                    owner_bu=upload.bu_id if upload is not None else resolved_owner,
                    access_tier=upload.access_tier if upload is not None else resolved_tier,
                    silver_view_name=None,
                    total_rows=total_rows,
                    columns=cols,
                    rows=rows,
                    dirty_highlights=highlights,
                    receipt_id=receipt.receipt_id,
                ),
                None,
            )

        # stage == "silver" in super_admin Workbench preview mode
        if table_name in _SILVER_EXCLUDED_TABLES:
            receipt = store.append_policy_audit_receipt(
                workspace_id=workspace_id,
                bu_id=actor_bu,
                actor_role="super_admin",
                tool_name="kb_preview_source_sample",
                target_resource=f"silver:{table_name}",
                requested_tier=resolved_tier,
                decision="deny",
                reason_code="silver_excluded_private_table",
                detail=(
                    f"Table {table_name!r} ({resolved_tier}) is strictly excluded from Silver cross-BU views."
                ),
            )
            policy._emit_receipt(receipt)
            return None, PreviewDeniedResponse(
                code="silver_excluded_private_table",
                message=receipt.detail,
                message_zh=_build_chinese_deny_message(
                    reason_code="silver_excluded_private_table",
                    actor_bu=actor_bu,
                    owner_bu=resolved_owner,
                    table_name=table_name,
                    requested_tier=resolved_tier,
                ),
                receipt_id=receipt.receipt_id,
                requested_tier=resolved_tier,
                owner_bu=resolved_owner,
                actor_bu=actor_bu,
                table_name=table_name,
            )

        if upload is not None:
            total_rows, cols, rows, highlights = store.read_uploaded_file_preview(
                workspace_id, upload, limit=bounded_limit, super_admin_mask=True
            )
            silver_view_name = None
            eff_tier: AccessTier = upload.access_tier
            eff_owner = upload.bu_id
        else:
            silver_view_name, total_rows, cols, rows = store.read_silver_view_preview_rows(
                workspace_id, table_name, actor_bu, limit=bounded_limit
            )
            highlights = []
            eff_tier = "BOUNDARY_AGGREGATE"
            eff_owner = resolved_owner

        receipt = store.append_policy_audit_receipt(
            workspace_id=workspace_id,
            bu_id=actor_bu,
            actor_role="super_admin",
            tool_name="kb_preview_source_sample",
            target_resource=f"silver:{table_name}",
            requested_tier=eff_tier,
            decision="redact",
            reason_code="super_admin_demo_preview_allowed",
            detail=(
                f"本地演示超管视角（super_admin，当前视角={actor_bu}）只读预览清洗视图 "
                f"{silver_view_name or table_name!r}（已剥离所有绝密与 PII 字段）。"
            ),
            dataset_sha256=resolved_sha,
        )
        policy._emit_receipt(receipt)
        return (
            SourcePreviewResponse(
                workspace_id=workspace_id,
                table_name=upload.table_name if upload is not None else table_name,
                stage="silver",
                actor_bu=actor_bu,
                owner_bu=eff_owner,
                access_tier=eff_tier,
                silver_view_name=silver_view_name,
                total_rows=total_rows,
                columns=cols,
                rows=rows,
                dirty_highlights=highlights,
                receipt_id=receipt.receipt_id,
            ),
            None,
        )

    eff_token = token or policy.mint_token(
        workspace_id=workspace_id,
        bu_id=actor_bu,
        actor_role=actor_role or f"{actor_bu}_preview_viewer",
    )

    if stage == "raw":
        target_resource = upload.table_name if upload is not None else table_name
        auth = policy.authorize(
            token=eff_token,
            tool_name="kb_preview_source_sample",
            target_resource=target_resource,
            raw_row_access=True,
            expected_bu_id=actor_bu,
            expected_workspace_id=workspace_id,
        )
        if not auth.allowed:
            return None, PreviewDeniedResponse(
                code=auth.reason_code,
                message=auth.detail,
                message_zh=_build_chinese_deny_message(
                    reason_code=auth.reason_code,
                    actor_bu=actor_bu,
                    owner_bu=resolved_owner,
                    table_name=table_name,
                    requested_tier=auth.receipt.requested_tier,
                ),
                receipt_id=auth.receipt.receipt_id,
                requested_tier=auth.receipt.requested_tier,
                owner_bu=resolved_owner,
                actor_bu=actor_bu,
                table_name=table_name,
            )

        if upload is not None:
            total_rows, cols, rows, highlights = store.read_uploaded_file_preview(
                workspace_id, upload, limit=bounded_limit
            )
            return (
                SourcePreviewResponse(
                    workspace_id=workspace_id,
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
                    receipt_id=auth.receipt.receipt_id,
                ),
                None,
            )

        total_rows, cols, rows, highlights = store.read_raw_source_preview_rows(
            workspace_id, table_name, limit=bounded_limit
        )
        return (
            SourcePreviewResponse(
                workspace_id=workspace_id,
                table_name=table_name,
                stage="raw",
                actor_bu=actor_bu,
                owner_bu=resolved_owner,
                access_tier=resolved_tier,
                silver_view_name=None,
                total_rows=total_rows,
                columns=cols,
                rows=rows,
                dirty_highlights=highlights,
                receipt_id=auth.receipt.receipt_id,
            ),
            None,
        )

    # stage == "silver"
    if table_name in _SILVER_EXCLUDED_TABLES:
        receipt = store.append_policy_audit_receipt(
            workspace_id=workspace_id,
            bu_id=actor_bu,
            actor_role=actor_role or f"{actor_bu}_preview_viewer",
            tool_name="kb_preview_source_sample",
            target_resource=f"silver:{table_name}",
            requested_tier=resolved_tier,
            decision="deny",
            reason_code="silver_excluded_private_table",
            detail=(
                f"Table {table_name!r} ({resolved_tier}) is strictly excluded from Silver cross-BU views."
            ),
        )
        policy._emit_receipt(receipt)
        return None, PreviewDeniedResponse(
            code="silver_excluded_private_table",
            message=receipt.detail,
            message_zh=_build_chinese_deny_message(
                reason_code="silver_excluded_private_table",
                actor_bu=actor_bu,
                owner_bu=resolved_owner,
                table_name=table_name,
                requested_tier=resolved_tier,
            ),
            receipt_id=receipt.receipt_id,
            requested_tier=resolved_tier,
            owner_bu=resolved_owner,
            actor_bu=actor_bu,
            table_name=table_name,
        )

    auth = policy.authorize(
        token=eff_token,
        tool_name="kb_preview_source_sample",
        target_resource=f"silver:{table_name}",
        requested_tier="BOUNDARY_AGGREGATE",
        raw_row_access=False,
        expected_bu_id=actor_bu,
        expected_workspace_id=workspace_id,
    )
    if not auth.allowed:
        return None, PreviewDeniedResponse(
            code=auth.reason_code,
            message=auth.detail,
            message_zh=_build_chinese_deny_message(
                reason_code=auth.reason_code,
                actor_bu=actor_bu,
                owner_bu=resolved_owner,
                table_name=table_name,
                requested_tier=auth.receipt.requested_tier,
            ),
            receipt_id=auth.receipt.receipt_id,
            requested_tier=auth.receipt.requested_tier,
            owner_bu=resolved_owner,
            actor_bu=actor_bu,
            table_name=table_name,
        )

    if upload is not None:
        total_rows, cols, rows, highlights = store.read_uploaded_file_preview(
            workspace_id, upload, limit=bounded_limit
        )
        return (
            SourcePreviewResponse(
                workspace_id=workspace_id,
                table_name=upload.table_name,
                stage="silver",
                actor_bu=actor_bu,
                owner_bu=upload.bu_id,
                access_tier=upload.access_tier,
                silver_view_name=None,
                total_rows=total_rows,
                columns=cols,
                rows=rows,
                dirty_highlights=highlights,
                receipt_id=auth.receipt.receipt_id,
            ),
            None,
        )

    silver_view_name, total_rows, cols, rows = store.read_silver_view_preview_rows(
        workspace_id, table_name, actor_bu, limit=bounded_limit
    )
    return (
        SourcePreviewResponse(
            workspace_id=workspace_id,
            table_name=table_name,
            stage="silver",
            actor_bu=actor_bu,
            owner_bu=resolved_owner,
            access_tier="BOUNDARY_AGGREGATE",
            silver_view_name=silver_view_name,
            total_rows=total_rows,
            columns=cols,
            rows=rows,
            dirty_highlights=[],
            receipt_id=auth.receipt.receipt_id,
        ),
        None,
    )


@dataclass(frozen=True)
class VerifiedMcpContext:
    """Verified capability token context bound strictly to the current ASGI request."""

    raw_token: str
    payload: CapabilityTokenPayload
    mcp_scope: McpBuScope


_ACTIVE_MCP_CONTEXT: ContextVar[VerifiedMcpContext | None] = ContextVar(
    "cantir_active_mcp_context", default=None
)


def _require_context() -> VerifiedMcpContext:
    ctx = _ACTIVE_MCP_CONTEXT.get()
    if ctx is None:
        raise RuntimeError("MCP tool invoked without verified Bearer capability context.")
    return ctx


def _extract_bearer_token(scope: dict[str, Any]) -> str | None:
    for raw_name, raw_value in scope.get("headers", ()):
        if raw_name.lower() == b"authorization":
            header_val = raw_value.decode("latin-1").strip()
            if header_val.lower().startswith("bearer "):
                token = header_val[7:].strip()
                return token or None
            return ""
    return None


def _extract_unverified_workspace_hint(token: str | None) -> str:
    """Best-effort workspace hint for audit logging ONLY when a forged/wrong-scope token fails auth."""
    if not token or "." not in token:
        return "unverified_workspace"
    try:
        import base64

        part = token.split(".", 1)[0]
        pad = "=" * ((4 - len(part) % 4) % 4)
        data = json.loads(base64.urlsafe_b64decode(part + pad))
        ws = data.get("workspace_id")
        if isinstance(ws, str) and ws:
            return ws
    except Exception:
        pass
    return "unverified_workspace"


class _McpBearerAuthEndpoint:
    """Fail-closed ASGI endpoint verifying HMAC-SHA256 Bearer token and BU scope before MCP."""

    def __init__(
        self,
        *,
        mcp_scope: McpBuScope,
        expected_bu: BuId,
        policy: PolicyEngine,
        session_manager: StreamableHTTPSessionManager,
    ) -> None:
        self.mcp_scope = mcp_scope
        self.expected_bu = expected_bu
        self.policy = policy
        self.session_manager = session_manager

    async def _send_json_error(
        self,
        send: Any,
        *,
        status: int,
        code: str,
        message: str,
        receipt_id: str | None = None,
    ) -> None:
        err = ErrorResponse(
            code=code,
            message=message,
            detail={"mcp_scope": self.mcp_scope, "audit_receipt_id": receipt_id} if receipt_id else {"mcp_scope": self.mcp_scope},
            request_id=f"req_{uuid4().hex[:12]}",
        )
        body = err.model_dump_json().encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"cache-control", b"no-store"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        token = _extract_bearer_token(scope)
        if token is None:
            receipt = self.policy.store.append_policy_audit_receipt(
                workspace_id="unverified_workspace",
                bu_id=self.expected_bu,
                actor_role="anonymous_mcp_caller",
                tool_name="mcp_auth_middleware",
                target_resource=f"/mcp/{self.mcp_scope}",
                requested_tier="PRIVATE_NEVER_CROSS",
                decision="deny",
                reason_code="missing_bearer_token",
                detail=f"Missing Authorization Bearer capability token for /mcp/{self.mcp_scope}.",
            )
            await self._send_json_error(
                send,
                status=401,
                code="missing_bearer_token",
                message="Authorization Bearer capability token is required.",
                receipt_id=receipt.receipt_id,
            )
            return

        try:
            payload = self.policy.verify_token(token, expected_bu_id=self.expected_bu)
        except PolicyTokenError as err:
            ws_hint = _extract_unverified_workspace_hint(token)
            receipt = self.policy.store.append_policy_audit_receipt(
                workspace_id=ws_hint,
                bu_id=self.expected_bu,
                actor_role="unverified_mcp_caller",
                tool_name="mcp_auth_middleware",
                target_resource=f"/mcp/{self.mcp_scope}",
                requested_tier="PRIVATE_NEVER_CROSS",
                decision="deny",
                reason_code=err.code,
                detail=err.message,
            )
            await self._send_json_error(
                send,
                status=err.http_status,
                code=err.code,
                message=err.message,
                receipt_id=receipt.receipt_id,
            )
            return

        token_ctx = _ACTIVE_MCP_CONTEXT.set(
            VerifiedMcpContext(
                raw_token=token,
                payload=payload,
                mcp_scope=self.mcp_scope,
            )
        )
        try:
            await self.session_manager.handle_request(scope, receive, send)
        finally:
            _ACTIVE_MCP_CONTEXT.reset(token_ctx)


class McpGateway:
    """Loopback MCP Gateway exposing 3 isolated BU-scoped StreamableHTTP endpoints."""

    def __init__(
        self,
        *,
        store: GovernanceStore,
        policy: PolicyEngine,
        events: EventBroker,
        decision_store: DecisionStateStore | None = None,
    ) -> None:
        self.store = store
        self.policy = policy
        self.events = events
        self.decision_store = decision_store or DecisionStateStore(store.data_dir)
        self._servers: dict[McpBuScope, MCPServer] = {}
        self._managers: dict[McpBuScope, StreamableHTTPSessionManager] = {}

        security = TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[
                "127.0.0.1:*",
                "127.0.0.1",
                "localhost:*",
                "localhost",
                "testserver",
            ],
            allowed_origins=[
                "http://127.0.0.1:*",
                "http://localhost:*",
                "http://testserver",
            ],
        )

        for mcp_scope in ("bu-finance", "bu-ecommerce", "federation-mediator"):
            typed_scope: McpBuScope = mcp_scope
            server = self._build_server(typed_scope)
            manager = StreamableHTTPSessionManager(
                app=server._lowlevel_server,
                json_response=True,
                stateless=True,
                security_settings=security,
            )
            self._servers[typed_scope] = server
            self._managers[typed_scope] = manager

    def _build_server(self, mcp_scope: McpBuScope) -> MCPServer:
        server = MCPServer(
            name=f"cantir-{mcp_scope}",
            instructions=(
                f"Cantir v2 Loopback PEP-enforced MCP Gateway for {mcp_scope}. "
                "Workspace and BU identity are cryptographically enforced by Bearer capability token."
            ),
        )
        self._register_tools(server)
        return server

    def _check_spoofed_param(
        self,
        ctx: VerifiedMcpContext,
        tool_name: str,
        *,
        requested_bu_id: str | None = None,
        requested_workspace_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Fail closed if an LLM attempts to spoof workspace_id or bu_id via tool arguments."""
        if requested_workspace_id is not None and requested_workspace_id != ctx.payload.workspace_id:
            receipt = self.store.append_policy_audit_receipt(
                workspace_id=ctx.payload.workspace_id,
                bu_id=ctx.payload.bu_id,
                actor_role=ctx.payload.actor_role,
                tool_name=tool_name,
                target_resource=f"workspace:{requested_workspace_id}",
                requested_tier="PRIVATE_NEVER_CROSS",
                decision="deny",
                reason_code="llm_workspace_param_spoofing_rejected",
                detail=(
                    f"Rejected LLM attempt to override workspace_id={ctx.payload.workspace_id!r} "
                    f"with {requested_workspace_id!r}."
                ),
            )
            return {
                "ok": False,
                "blocked": True,
                "http_status": 403,
                "reason_code": receipt.reason_code,
                "message": receipt.detail,
                "audit_receipt_id": receipt.receipt_id,
            }
        if requested_bu_id is not None and requested_bu_id != ctx.payload.bu_id:
            receipt = self.store.append_policy_audit_receipt(
                workspace_id=ctx.payload.workspace_id,
                bu_id=ctx.payload.bu_id,
                actor_role=ctx.payload.actor_role,
                tool_name=tool_name,
                target_resource=f"bu:{requested_bu_id}",
                requested_tier="PRIVATE_NEVER_CROSS",
                decision="deny",
                reason_code="llm_bu_param_spoofing_rejected",
                detail=(
                    f"Rejected LLM attempt to override verified bu_id={ctx.payload.bu_id!r} "
                    f"with {requested_bu_id!r}."
                ),
            )
            return {
                "ok": False,
                "blocked": True,
                "http_status": 403,
                "reason_code": receipt.reason_code,
                "message": receipt.detail,
                "audit_receipt_id": receipt.receipt_id,
            }
        return None

    def _register_tools(self, server: MCPServer) -> None:
        store = self.store
        policy = self.policy
        events = self.events
        decision_store = self.decision_store
        check_spoof = self._check_spoofed_param

        def _check_k_min_floor(
            ctx: VerifiedMcpContext,
            tool_name: str,
            k_min: int,
        ) -> dict[str, Any] | None:
            if isinstance(k_min, bool) or not isinstance(k_min, int) or k_min < policy.k_anonymity_floor:
                receipt = store.append_policy_audit_receipt(
                    workspace_id=ctx.payload.workspace_id,
                    bu_id=ctx.payload.bu_id,
                    actor_role=ctx.payload.actor_role,
                    tool_name=tool_name,
                    target_resource=f"k_anonymity:{k_min}",
                    requested_tier="BOUNDARY_AGGREGATE",
                    decision="deny",
                    reason_code="k_anonymity_floor_violation",
                    detail=(
                        f"k-匿名最小样本底线不可低于 {policy.k_anonymity_floor}（收到 k_min={k_min!r}），"
                        "权限网关已拒绝执行。"
                    ),
                )
                policy._emit_receipt(receipt)
                return {
                    "ok": False,
                    "blocked": True,
                    "http_status": 403,
                    "reason_code": "k_anonymity_floor_violation",
                    "message": receipt.detail,
                    "message_zh": receipt.detail,
                    "audit_receipt_id": receipt.receipt_id,
                }
            return None

        @server.tool(
            name="de_list_bu_datasets",
            description="List Zone 0 datasets and PEP access statuses strictly within the verified Bearer token scope.",
        )
        def de_list_bu_datasets(
            requested_bu_id: str | None = None,
            requested_workspace_id: str | None = None,
        ) -> dict[str, Any]:
            ctx = _require_context()
            spoof = check_spoof(
                ctx,
                "de_list_bu_datasets",
                requested_bu_id=requested_bu_id,
                requested_workspace_id=requested_workspace_id,
            )
            if spoof is not None:
                return spoof

            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="de_list_bu_datasets",
                target_resource=f"catalog:{bu_id}",
                requested_tier="SHARED_CONTRACT",
                raw_row_access=False,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return {
                    "ok": False,
                    "blocked": True,
                    "http_status": auth.http_status,
                    "reason_code": auth.reason_code,
                    "audit_receipt_id": auth.receipt.receipt_id,
                }
            grants = {
                g.target_resource for g in store.list_active_grants(ws_id, grantee_bu=bu_id)
            }
            sources = store.annotate_sources_for_bu(ws_id, bu_id, active_grant_resources=grants)
            return {
                "ok": True,
                "workspace_id": ws_id,
                "verified_bu_id": bu_id,
                "audit_receipt_id": auth.receipt.receipt_id,
                "datasets": [s.model_dump() for s in sources],
            }

        @server.tool(
            name="de_profile_dataset",
            description="Deterministically profile one allowlisted BU table (PII columns redacted, cross-BU raw blocked).",
        )
        def de_profile_dataset(
            table_name: str,
            sample_limit: int = 5,
            requested_bu_id: str | None = None,
        ) -> dict[str, Any]:
            ctx = _require_context()
            spoof = check_spoof(ctx, "de_profile_dataset", requested_bu_id=requested_bu_id)
            if spoof is not None:
                return spoof

            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="de_profile_dataset",
                target_resource=table_name,
                raw_row_access=True,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return {
                    "ok": False,
                    "blocked": True,
                    "http_status": auth.http_status,
                    "reason_code": auth.reason_code,
                    "message": auth.detail,
                    "audit_receipt_id": auth.receipt.receipt_id,
                }

            ws = store.get_workspace(ws_id)
            if not ws.seeded or not ws.dataset_dir:
                return {"ok": False, "error": "workspace_not_seeded", "message": "Seed workspace before profiling."}

            adapter = DuckDbLocalAdapter.from_manifest(workspace_id=ws_id, data_dir=Path(ws.dataset_dir))
            try:
                profile = adapter.profile_table(
                    workspace_id=ws_id,
                    bu_id=bu_id,
                    table_name=table_name,
                    sample_limit=max(1, min(sample_limit, 10)),
                )
            except AdapterSecurityError as exc:
                return {"ok": False, "blocked": True, "reason_code": exc.code, "message": exc.message}
            finally:
                adapter.close()
            return {
                "ok": True,
                "audit_receipt_id": auth.receipt.receipt_id,
                "profile": profile.model_dump(),
            }

        @server.tool(
            name="de_inspect_physical_anomalies",
            description="Run read-only Zone 0 dirty-data anomaly inspection strictly within the verified operating BU.",
        )
        def de_inspect_physical_anomalies(requested_bu_id: str | None = None) -> dict[str, Any]:
            ctx = _require_context()
            spoof = check_spoof(ctx, "de_inspect_physical_anomalies", requested_bu_id=requested_bu_id)
            if spoof is not None:
                return spoof

            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            if bu_id == "federation_mediator":
                receipt = store.append_policy_audit_receipt(
                    workspace_id=ws_id,
                    bu_id=bu_id,
                    actor_role=ctx.payload.actor_role,
                    tool_name="de_inspect_physical_anomalies",
                    target_resource="zone0_raw_tables",
                    requested_tier="PRIVATE_NEVER_CROSS",
                    decision="deny",
                    reason_code="mediator_zone0_inspection_forbidden",
                    detail="Federation mediator cannot inspect Zone 0 raw BU files.",
                )
                return {
                    "ok": False,
                    "blocked": True,
                    "http_status": 403,
                    "reason_code": receipt.reason_code,
                    "audit_receipt_id": receipt.receipt_id,
                }

            ws = store.get_workspace(ws_id)
            if not ws.seeded or not ws.dataset_dir:
                return {"ok": False, "error": "workspace_not_seeded"}

            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="de_inspect_physical_anomalies",
                target_resource=f"zone0:{bu_id}",
                requested_tier="PRIVATE_NEVER_CROSS",
                owner_bu=bu_id,
                raw_row_access=True,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return {"ok": False, "blocked": True, "reason_code": auth.reason_code, "audit_receipt_id": auth.receipt.receipt_id}

            report = inspect_physical_anomalies(Path(ws.dataset_dir), bu_id)
            return {
                "ok": True,
                "audit_receipt_id": auth.receipt.receipt_id,
                "report": report.model_dump(),
            }

        @server.tool(
            name="de_propose_cleansing_plan",
            description="Generate and persist a deterministic Zone 1 CleansingPlan for the verified operating BU.",
        )
        def de_propose_cleansing_plan(
            anomaly_ids: list[str] | None = None,
            requested_bu_id: str | None = None,
        ) -> dict[str, Any]:
            ctx = _require_context()
            spoof = check_spoof(ctx, "de_propose_cleansing_plan", requested_bu_id=requested_bu_id)
            if spoof is not None:
                return spoof

            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            if bu_id == "federation_mediator":
                receipt = store.append_policy_audit_receipt(
                    workspace_id=ws_id,
                    bu_id=bu_id,
                    actor_role=ctx.payload.actor_role,
                    tool_name="de_propose_cleansing_plan",
                    target_resource="zone1_cleansing_plan",
                    requested_tier="PRIVATE_NEVER_CROSS",
                    decision="deny",
                    reason_code="mediator_zone1_plan_forbidden",
                    detail="Federation mediator cannot propose BU-private Zone 1 cleansing plans.",
                )
                return {"ok": False, "blocked": True, "http_status": 403, "reason_code": receipt.reason_code, "audit_receipt_id": receipt.receipt_id}

            ws = store.get_workspace(ws_id)
            if not ws.seeded or not ws.dataset_dir:
                return {"ok": False, "error": "workspace_not_seeded"}

            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="de_propose_cleansing_plan",
                target_resource=f"zone1_plan:{bu_id}",
                requested_tier="PRIVATE_NEVER_CROSS",
                owner_bu=bu_id,
                raw_row_access=True,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return {"ok": False, "blocked": True, "reason_code": auth.reason_code, "audit_receipt_id": auth.receipt.receipt_id}

            spec = propose_cleansing_plan(Path(ws.dataset_dir), bu_id, anomaly_ids=anomaly_ids)
            record = store.save_cleansing_plan(ws_id, spec)
            return {
                "ok": True,
                "audit_receipt_id": auth.receipt.receipt_id,
                "plan": record.model_dump(),
            }

        @server.tool(
            name="de_compile_silver_views",
            description="Compile read-only DuckDB Silver views for a persisted CleansingPlan using exact SHA-256 CAS.",
        )
        def de_compile_silver_views(
            plan_id: str,
            plan_sha256: str,
            approved_by: str = "bu_owner",
            requested_bu_id: str | None = None,
        ) -> dict[str, Any]:
            ctx = _require_context()
            spoof = check_spoof(ctx, "de_compile_silver_views", requested_bu_id=requested_bu_id)
            if spoof is not None:
                return spoof

            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            if bu_id == "federation_mediator":
                receipt = store.append_policy_audit_receipt(
                    workspace_id=ws_id,
                    bu_id=bu_id,
                    actor_role=ctx.payload.actor_role,
                    tool_name="de_compile_silver_views",
                    target_resource=plan_id,
                    requested_tier="PRIVATE_NEVER_CROSS",
                    decision="deny",
                    reason_code="mediator_silver_compile_forbidden",
                    detail="Federation mediator cannot compile BU-private Silver views.",
                )
                return {"ok": False, "blocked": True, "http_status": 403, "reason_code": receipt.reason_code, "audit_receipt_id": receipt.receipt_id}

            ws = store.get_workspace(ws_id)
            if not ws.seeded or not ws.dataset_dir:
                return {"ok": False, "error": "workspace_not_seeded"}

            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="de_compile_silver_views",
                target_resource=plan_id,
                requested_tier="PRIVATE_NEVER_CROSS",
                owner_bu=bu_id,
                raw_row_access=True,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return {"ok": False, "blocked": True, "reason_code": auth.reason_code, "audit_receipt_id": auth.receipt.receipt_id}

            analytics_db = store.workspace_analytics_db(ws_id)
            try:
                compiled_resp = store.mark_cleansing_plan_compiled(
                    workspace_id=ws_id,
                    plan_id=plan_id,
                    bu_id=bu_id,
                    plan_sha256=plan_sha256,
                    approved_by=approved_by,
                    expected_version=None,
                    compile_fn=lambda spec: compile_silver_views(Path(ws.dataset_dir), bu_id, spec, analytics_db),
                )
            except StoreError as exc:
                return {"ok": False, "error": exc.code, "message": exc.message}

            events.publish(
                workspace_id=ws_id,
                bu_id=bu_id,
                event_type="silver_views_compiled",
                phase="zone1_cleansing",
                title=f"{bu_id} Silver views compiled via MCP",
                detail=f"Plan {plan_id} compiled read-only into {compiled_resp.compiled.schema_name}.",
                payload={
                    "plan_id": plan_id,
                    "plan_sha256": plan_sha256,
                    "schema_name": compiled_resp.compiled.schema_name,
                    "idempotent_replay": compiled_resp.idempotent_replay,
                },
            )
            return {
                "ok": True,
                "audit_receipt_id": auth.receipt.receipt_id,
                "result": compiled_resp.model_dump(),
            }

        @server.tool(
            name="de_detect_cross_bu_conflicts",
            description="Compute the Cross-BU DE Revenue & Accrued Marketing Bridge strictly from compiled Silver summaries.",
        )
        def de_detect_cross_bu_conflicts(
            fiscal_month: str = "2026-10",
            drift_month: str = "2026-11",
        ) -> dict[str, Any]:
            ctx = _require_context()
            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="de_detect_cross_bu_conflicts",
                target_resource="silver_cross_bu_bridge",
                requested_tier="BOUNDARY_AGGREGATE",
                raw_row_access=False,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return {"ok": False, "blocked": True, "reason_code": auth.reason_code, "audit_receipt_id": auth.receipt.receipt_id}

            ws = store.get_workspace(ws_id)
            compiled_map = {b.bu_id: b.silver_compiled for b in ws.business_units}
            if not (compiled_map.get("ecom_bu") and compiled_map.get("fin_bu")):
                return {
                    "ok": False,
                    "blocked": True,
                    "error": "silver_views_incomplete",
                    "message": "Both ecom_bu and fin_bu must compile Zone 1 Silver views before Cross-BU bridge execution.",
                }
            analytics_db = store.workspace_analytics_db(ws_id)
            report = detect_cross_bu_de_conflicts(
                analytics_db, fiscal_month=fiscal_month, drift_month=drift_month
            )
            msg_zh = f"AI 已完成 {fiscal_month} 跨部门口径对账，已在右侧「跨部门决策」展开归因瀑布"
            events.publish(
                workspace_id=ws_id,
                bu_id=bu_id,
                event_type="kb_ui_focus",
                phase="kb_ui_sync",
                title=msg_zh,
                detail=(
                    f"三数收入桥：GMV ¥{report.revenue_bridge.ecom_gmv_wan:.0f}万 → "
                    f"净确收 ¥{report.revenue_bridge.fin_net_recognized_revenue_wan:.0f}万"
                ),
                payload={
                    "view": "decision",
                    "sub_view": "waterfall",
                    "fiscal_month": fiscal_month,
                    "actor_bu": bu_id,
                    "tool_name": "de_detect_cross_bu_conflicts",
                    "message_zh": msg_zh,
                    "emitted_at": utc_now_rfc3339(),
                },
            )
            return {
                "ok": True,
                "audit_receipt_id": auth.receipt.receipt_id,
                "report": report.model_dump(),
            }

        @server.tool(
            name="gov_submit_dual_bu_decision_card",
            description="Inspect live Dual-BU decision adjudication card(s) and sign-off status from DecisionStateStore (never self-approves).",
        )
        def gov_submit_dual_bu_decision_card(
            adjudication_id: str = "adj_q4_budget_cut_2026",
            mission_id: str | None = None,
            proposal_id: str | None = None,
        ) -> dict[str, Any]:
            ctx = _require_context()
            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            target_id = adjudication_id or mission_id or "adj_q4_budget_cut_2026"
            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="gov_submit_dual_bu_decision_card",
                target_resource=f"decision:{target_id}",
                requested_tier="SHARED_CONTRACT",
                raw_row_access=False,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return {
                    "ok": False,
                    "blocked": True,
                    "reason_code": auth.reason_code,
                    "audit_receipt_id": auth.receipt.receipt_id,
                }

            try:
                store.get_workspace(ws_id)
                revision, adjudications, _, _, _ = decision_store.get_snapshot(ws_id)
            except StoreError as exc:
                return {"ok": False, "error": exc.code, "message": exc.message}

            cards = adjudications
            if adjudication_id:
                matched = [c for c in adjudications if c.adjudication_id == adjudication_id]
                if matched:
                    cards = matched
                elif mission_id is None and proposal_id is None:
                    return {
                        "ok": False,
                        "error": "decision_adjudication_not_found",
                        "message": f"未找到跨部门决策会签单 {adjudication_id!r}。",
                    }
            if proposal_id is not None:
                cards = [
                    c
                    for c in cards
                    if c.selected_scenario_id == proposal_id or c.adjudication_id == proposal_id
                ]

            primary = cards[0] if cards else (adjudications[0] if adjudications else None)
            msg_zh = "已在右侧「跨部门决策」打开双边会签卡片（仅支持财务部 × 电商部独立人工签收，AI 永不代签）"
            events.publish(
                workspace_id=ws_id,
                bu_id=bu_id,
                event_type="kb_ui_focus",
                phase="kb_ui_sync",
                title=msg_zh,
                detail=(
                    f"会签单 {primary.adjudication_id} · 状态 {primary.status} · "
                    f"方案 {primary.selected_scenario_id}"
                    if primary is not None
                    else "查看跨部门决策会签状态"
                ),
                payload={
                    "view": "decision",
                    "sub_view": "scenarios",
                    "adjudication_id": primary.adjudication_id if primary is not None else target_id,
                    "actor_bu": bu_id,
                    "tool_name": "gov_submit_dual_bu_decision_card",
                    "message_zh": msg_zh,
                    "emitted_at": utc_now_rfc3339(),
                },
            )
            return {
                "ok": True,
                "audit_receipt_id": auth.receipt.receipt_id,
                "revision": revision,
                "decision_status": primary.status if primary is not None else "PENDING_DUAL_SIGN",
                "adjudications": [c.model_dump() for c in cards],
                "note_zh": "AI 仅展示实时会签状态并联动前端卡片，严格禁止自签或代签；需财务部与电商部各自独立完成 /decisions/sign。",
            }

        @server.tool(
            name="gov_list_approved_contracts",
            description="List all Dual-BU bound Cross-BU Decision contracts (`status == BOUND_CONTRACT`) in the verified workspace.",
        )
        def gov_list_approved_contracts() -> dict[str, Any]:
            ctx = _require_context()
            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="gov_list_approved_contracts",
                target_resource="decision_contracts",
                requested_tier="SHARED_CONTRACT",
                raw_row_access=False,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return {
                    "ok": False,
                    "blocked": True,
                    "reason_code": auth.reason_code,
                    "audit_receipt_id": auth.receipt.receipt_id,
                }

            try:
                store.get_workspace(ws_id)
                revision, adjudications, _, _, _ = decision_store.get_snapshot(ws_id)
            except StoreError as exc:
                return {"ok": False, "error": exc.code, "message": exc.message}

            bound_contracts = [
                {
                    "contract_id": adj.contract_id,
                    "adjudication_id": adj.adjudication_id,
                    "workspace_id": adj.workspace_id,
                    "title_zh": adj.title_zh,
                    "status": adj.status,
                    "selected_scenario_id": adj.selected_scenario_id,
                    "target_cut_pct": adj.target_cut_pct,
                    "fin_signed": adj.fin_signed,
                    "fin_signed_by": adj.fin_signed_by,
                    "fin_signed_at": adj.fin_signed_at,
                    "fin_receipt_id": adj.fin_receipt_id,
                    "ecom_signed": adj.ecom_signed,
                    "ecom_signed_by": adj.ecom_signed_by,
                    "ecom_signed_at": adj.ecom_signed_at,
                    "ecom_receipt_id": adj.ecom_receipt_id,
                    "contract_bound_at": adj.contract_bound_at,
                    "evidence_view_hash": adj.evidence_view_hash,
                    "frozen_budget_wan": adj.frozen_budget_wan,
                    "updated_at": adj.updated_at,
                }
                for adj in adjudications
                if adj.status == "BOUND_CONTRACT" and adj.contract_id is not None
            ]
            return {
                "ok": True,
                "audit_receipt_id": auth.receipt.receipt_id,
                "revision": revision,
                "contracts": bound_contracts,
            }

        @server.tool(
            name="gov_test_raw_table_access",
            description="Test Authoritative PEP enforcement for a raw table read (records immutable PolicyAuditReceipt).",
        )
        def gov_test_raw_table_access(
            table_name: str,
            requested_bu_id: str | None = None,
        ) -> dict[str, Any]:
            ctx = _require_context()
            spoof = check_spoof(ctx, "gov_test_raw_table_access", requested_bu_id=requested_bu_id)
            if spoof is not None:
                return spoof

            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="gov_test_raw_table_access",
                target_resource=table_name,
                raw_row_access=True,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            msg_zh = (
                f"权限网关已拦截对 `{table_name}` 的越权读取（403），已在右侧「组织与权限」定位审计流水"
                if not auth.allowed
                else f"权限校验通过：`{table_name}` 允许当前视角只读访问，已在右侧「组织与权限」同步回执"
            )
            events.publish(
                workspace_id=ws_id,
                bu_id=bu_id,
                event_type="kb_ui_focus",
                phase="kb_ui_sync",
                title=msg_zh,
                detail=auth.detail,
                payload={
                    "view": "security",
                    "highlight_table": table_name,
                    "decision": auth.decision,
                    "reason_code": auth.reason_code,
                    "audit_receipt_id": auth.receipt.receipt_id,
                    "actor_bu": bu_id,
                    "tool_name": "gov_test_raw_table_access",
                    "message_zh": msg_zh,
                    "emitted_at": utc_now_rfc3339(),
                },
            )
            return {
                "ok": auth.allowed,
                "blocked": not auth.allowed,
                "http_status": auth.http_status,
                "verified_bu_id": bu_id,
                "target_resource": table_name,
                "decision": auth.decision,
                "reason_code": auth.reason_code,
                "detail": auth.detail,
                "audit_receipt": auth.receipt.model_dump(),
            }

        @server.tool(
            name="kb_get_pipeline_status",
            description="查询当前工作区的知识库治理进度、已生效模型摘要、多表画布、上传文件、只读数据库连接及双边确认/终审状态。",
        )
        def kb_get_pipeline_status(
            requested_workspace_id: str | None = None,
        ) -> str:
            ctx = _require_context()
            spoof = check_spoof(
                ctx,
                "kb_get_pipeline_status",
                requested_workspace_id=requested_workspace_id,
            )
            if spoof is not None:
                return _compact_json(spoof)

            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="kb_get_pipeline_status",
                target_resource=f"kb_pipeline:{ws_id}",
                requested_tier="SHARED_CONTRACT",
                raw_row_access=False,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return _compact_json(
                    {
                        "ok": False,
                        "blocked": True,
                        "http_status": auth.http_status,
                        "reason_code": auth.reason_code,
                        "audit_receipt_id": auth.receipt.receipt_id,
                    }
                )
            pipeline = store.get_kb_pipeline_state(ws_id)
            active_entries = [e for e in pipeline.kb_entries if e.status == "active"]
            kb_entries_summary = [
                {
                    "entry_id": e.entry_id,
                    "title_zh": e.title_zh,
                    "entity_name_zh": e.entity_name_zh,
                    "version": e.version,
                    "status": e.status,
                    "fields_count": e.fields_count,
                    "source_tables": e.source_tables,
                    "summary_zh": e.summary_zh,
                }
                for e in active_entries
            ]
            compact_pipeline = {
                "workspace_id": pipeline.workspace_id,
                "steps": [s.model_dump() for s in pipeline.steps],
                "selected_tables": pipeline.selected_tables,
                "uploads": [
                    {
                        "upload_id": u.upload_id,
                        "filename": u.filename,
                        "table_name": u.table_name,
                        "kind": u.kind,
                        "bu_id": u.bu_id,
                        "access_tier": u.access_tier,
                        "row_count": u.row_count,
                    }
                    for u in pipeline.uploads
                ],
                "connections": [
                    {
                        "connection_id": c.connection_id,
                        "name": c.name,
                        "adapter_kind": c.adapter_kind,
                        "database": c.database,
                        "status_zh": c.status_zh,
                    }
                    for c in pipeline.connections
                ],
                "schema_draft": {
                    "draft_id": pipeline.schema_draft.draft_id,
                    "version": pipeline.schema_draft.version,
                    "schema_sha256": pipeline.schema_draft.schema_sha256,
                    "status": pipeline.schema_draft.status,
                    "entity_name_zh": pipeline.schema_draft.entity_name_zh,
                    "selected_fields": [
                        {
                            "key": f.key,
                            "label_zh": f.label_zh,
                            "access_tier": f.access_tier,
                        }
                        for f in pipeline.schema_draft.fields
                        if f.selected
                    ],
                },
                "business_review": {
                    "pushed": pipeline.business_review.pushed,
                    "pushed_sha256": pipeline.business_review.pushed_sha256,
                    "fin_confirmed": pipeline.business_review.fin_confirmed,
                    "ecom_confirmed": pipeline.business_review.ecom_confirmed,
                },
                "final_approval": pipeline.final_approval.model_dump(),
            }
            return _compact_json(
                {
                    "ok": True,
                    "verified_bu_id": bu_id,
                    "audit_receipt_id": auth.receipt.receipt_id,
                    "active_kb_count": len(active_entries),
                    "kb_entries_summary": kb_entries_summary,
                    "selected_tables": pipeline.selected_tables,
                    "pipeline": compact_pipeline,
                }
            )

        @server.tool(
            name="kb_list_knowledge_base",
            description="查看当前工作区已生效的企业数据模型、业务词典与文档/多模态资产摘要，并自动联动右侧工作台展开「上线知识库」视图。",
        )
        def kb_list_knowledge_base(
            target_entry_id: str | None = None,
            sub_view: str | None = None,
            library_scope: str = "all",
            requested_workspace_id: str | None = None,
        ) -> str:
            ctx = _require_context()
            spoof = check_spoof(
                ctx,
                "kb_list_knowledge_base",
                requested_workspace_id=requested_workspace_id,
            )
            if spoof is not None:
                return _compact_json(spoof)

            if library_scope not in ("all", "shared", "fin_bu", "ecom_bu"):
                return _compact_json(
                    {
                        "ok": False,
                        "error": "invalid_library_scope",
                        "message_zh": "library_scope 仅支持 'all'、'shared'、'fin_bu' 或 'ecom_bu'。",
                    }
                )

            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="kb_list_knowledge_base",
                target_resource=f"kb_library:{ws_id}",
                requested_tier="SHARED_CONTRACT",
                raw_row_access=False,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return _compact_json(
                    {
                        "ok": False,
                        "blocked": True,
                        "http_status": auth.http_status,
                        "reason_code": auth.reason_code,
                        "audit_receipt_id": auth.receipt.receipt_id,
                    }
                )

            effective_role = "federation_mediator" if bu_id == "federation_mediator" else "bu_analyst"
            catalog = store.get_kb_catalog(
                ws_id,
                actor_bu=bu_id,
                actor_role=effective_role,
                library_scope=library_scope,  # type: ignore[arg-type]
                include_content=False,
            )
            entries = catalog.active_models
            selected_tables = store.get_workspace_canvas_tables(ws_id)
            first_id = entries[0].entry_id if entries else None
            resolved_entry_id = (target_entry_id or "").strip() or first_id
            compact_entries = [
                {
                    "entry_id": e.entry_id,
                    "title_zh": e.title_zh,
                    "entity_name_zh": e.entity_name_zh,
                    "version": e.version,
                    "status": e.status,
                    "summary_zh": e.summary_zh,
                    "source_tables": e.source_tables,
                    "fields_count": e.fields_count,
                    "fields": [
                        {"key": f.key, "label_zh": f.label_zh, "access_tier": f.access_tier}
                        for f in e.fields
                    ],
                }
                for e in entries
            ]
            compact_glossaries = [
                {
                    "asset_id": a.asset_id,
                    "title_zh": a.title_zh,
                    "library_scope": a.library_scope,
                    "access_tier": a.access_tier,
                    "summary_zh": a.summary_zh,
                    "bound_tables": a.bound_tables,
                    "version": a.version,
                }
                for a in catalog.glossary_assets
            ]
            compact_docs = [
                {
                    "asset_id": a.asset_id,
                    "title_zh": a.title_zh,
                    "library_scope": a.library_scope,
                    "access_tier": a.access_tier,
                    "mime_type": a.mime_type,
                    "summary_zh": a.summary_zh,
                    "bound_tables": a.bound_tables,
                    "version": a.version,
                }
                for a in catalog.doc_multimodal_assets
            ]
            msg_zh = "AI 已为你展开当前已生效企业知识库（含数据模型、业务词典与文档资产）"
            events.publish(
                workspace_id=ws_id,
                bu_id=bu_id,
                event_type="kb_ui_focus",
                phase="kb_ui_sync",
                title=msg_zh,
                detail=(
                    f"共 {len(compact_entries)} 套数据模型 · {len(compact_glossaries)} 项业务词典 · "
                    f"{len(compact_docs)} 项文档资产，已在右侧「上线知识库」展开。"
                ),
                payload={
                    "view": "kb_library",
                    "tab": "catalog",
                    "sub_view": sub_view,
                    "step": None,
                    "highlight_table": None,
                    "highlight_entry_id": resolved_entry_id,
                    "library_scope": library_scope,
                    "selected_tables": None,
                    "actor_bu": bu_id,
                    "tool_name": "kb_list_knowledge_base",
                    "message_zh": msg_zh,
                    "emitted_at": utc_now_rfc3339(),
                },
            )
            return _compact_json(
                {
                    "ok": True,
                    "verified_bu_id": bu_id,
                    "audit_receipt_id": auth.receipt.receipt_id,
                    "library_scope": library_scope,
                    "count": len(compact_entries),
                    "total_assets_count": len(compact_entries) + len(compact_glossaries) + len(compact_docs),
                    "entries": compact_entries,
                    "glossaries": compact_glossaries,
                    "docs": compact_docs,
                    "selected_tables": selected_tables,
                }
            )

        @server.tool(
            name="kb_select_workspace_tables",
            description="将指定数据表拖入或追加至右侧多表知识库画布（支持 mode='replace' 或 'add'），并实时同步右侧工作台第 1 步高亮。",
        )
        def kb_select_workspace_tables(
            tables: list[str],
            mode: str = "replace",
            requested_workspace_id: str | None = None,
        ) -> dict[str, Any]:
            ctx = _require_context()
            spoof = check_spoof(
                ctx,
                "kb_select_workspace_tables",
                requested_workspace_id=requested_workspace_id,
            )
            if spoof is not None:
                return spoof

            if mode not in ("replace", "add"):
                return {
                    "ok": False,
                    "error": "invalid_select_mode",
                    "message_zh": "mode 参数仅支持 'replace' 或 'add'。",
                }

            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="kb_select_workspace_tables",
                target_resource=f"kb_canvas:{ws_id}",
                requested_tier="SHARED_CONTRACT",
                raw_row_access=False,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return {
                    "ok": False,
                    "blocked": True,
                    "http_status": auth.http_status,
                    "reason_code": auth.reason_code,
                    "audit_receipt_id": auth.receipt.receipt_id,
                }

            current_tables = store.get_workspace_canvas_tables(ws_id)
            target_tables = (current_tables + list(tables)) if mode == "add" else list(tables)
            try:
                canvas_resp = store.update_workspace_canvas_tables(
                    workspace_id=ws_id,
                    tables=target_tables,
                    source="ai_agent",
                )
            except StoreError as exc:
                return {
                    "ok": False,
                    "error": exc.code,
                    "message": exc.message,
                    "message_zh": exc.message,
                }

            updated_tables = canvas_resp.tables
            highlight_table = tables[0].strip() if tables and isinstance(tables[0], str) and tables[0].strip() else (updated_tables[0] if updated_tables else None)
            msg_zh = f"AI 已将 {len(updated_tables)} 张关联表拖入右侧知识库画布"
            events.publish(
                workspace_id=ws_id,
                bu_id=bu_id,
                event_type="kb_tables_updated",
                phase="kb_canvas",
                title=msg_zh,
                detail=f"模式：{mode} · 画布表：{', '.join(updated_tables) if updated_tables else '（空）'}",
                payload={
                    "workspace_id": ws_id,
                    "tables": updated_tables,
                    "selected_tables": updated_tables,
                    "source": "ai_agent",
                    "mode": mode,
                    "updated_at": canvas_resp.updated_at,
                },
            )
            events.publish(
                workspace_id=ws_id,
                bu_id=bu_id,
                event_type="kb_ui_focus",
                phase="kb_ui_sync",
                title=msg_zh,
                detail=msg_zh,
                payload={
                    "view": "studio",
                    "step": 1,
                    "highlight_table": highlight_table,
                    "highlight_entry_id": None,
                    "selected_tables": updated_tables,
                    "actor_bu": bu_id,
                    "tool_name": "kb_select_workspace_tables",
                    "message_zh": msg_zh,
                    "emitted_at": utc_now_rfc3339(),
                },
            )
            return {
                "ok": True,
                "verified_bu_id": bu_id,
                "audit_receipt_id": auth.receipt.receipt_id,
                "mode": mode,
                "tables": updated_tables,
                "selected_tables": updated_tables,
                "updated_at": canvas_resp.updated_at,
                "message_zh": msg_zh,
            }

        @server.tool(
            name="kb_preview_source_sample",
            description="受 Python 权限网关（PEP）保护的真实样本预览（stage='raw' 查看原始脏数据与高亮标签，stage='silver' 查看清洗后标准视图；跨部门绝密原始表将被 403 拦截并记入审计）。",
        )
        def kb_preview_source_sample(
            table_name: str,
            stage: str = "raw",
            limit: int = 5,
            requested_bu_id: str | None = None,
        ) -> dict[str, Any]:
            ctx = _require_context()
            spoof = check_spoof(
                ctx,
                "kb_preview_source_sample",
                requested_bu_id=requested_bu_id,
            )
            if spoof is not None:
                return spoof

            if stage not in ("raw", "silver"):
                return {
                    "ok": False,
                    "error": "invalid_preview_stage",
                    "message_zh": "stage 参数仅支持 'raw' 或 'silver'。",
                }

            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            try:
                preview, denied = execute_pep_guarded_preview(
                    store,
                    policy,
                    workspace_id=ws_id,
                    actor_bu=bu_id,
                    table_name=table_name,
                    stage=stage,  # type: ignore[arg-type]
                    limit=max(1, min(int(limit), 20)),
                    token=ctx.raw_token,
                    actor_role=ctx.payload.actor_role,
                )
            except StoreError as exc:
                return {
                    "ok": False,
                    "error": exc.code,
                    "message": exc.message,
                    "message_zh": exc.message,
                }

            if denied is not None:
                events.publish(
                    workspace_id=ws_id,
                    bu_id=bu_id,
                    event_type="kb_ui_focus",
                    phase="kb_ui_sync",
                    title=f"权限网关已拦截越权预览：{table_name}",
                    detail=denied.message_zh,
                    payload={
                        "view": "studio",
                        "step": 2,
                        "stage": stage,
                        "highlight_table": table_name,
                        "highlight_entry_id": None,
                        "selected_tables": None,
                        "actor_bu": bu_id,
                        "tool_name": "kb_preview_source_sample",
                        "message_zh": f"权限网关已拦截对 `{table_name}` 的跨部门读取（403），已在右侧「① 选表与预览」高亮该表",
                        "emitted_at": utc_now_rfc3339(),
                    },
                )
                return {
                    "ok": False,
                    "blocked": True,
                    "http_status": 403,
                    **denied.model_dump(),
                }
            assert preview is not None
            stage_zh = "原始脏数据样本" if stage == "raw" else "清洗后标准视图"
            ux_stage_zh = "① 选表与预览" if stage == "raw" else "② 清洗与元数据草案"
            events.publish(
                workspace_id=ws_id,
                bu_id=bu_id,
                event_type="kb_ui_focus",
                phase="kb_ui_sync",
                title=f"AI 正在预览数据表：{table_name}",
                detail=f"已在右侧「{ux_stage_zh}」定位 `{table_name}`（{stage_zh}）",
                payload={
                    "view": "studio",
                    "step": 2,
                    "stage": stage,
                    "highlight_table": table_name,
                    "highlight_entry_id": None,
                    "selected_tables": None,
                    "actor_bu": bu_id,
                    "tool_name": "kb_preview_source_sample",
                    "message_zh": f"AI 已在右侧「{ux_stage_zh}」为你展开 `{table_name}`（{stage_zh}）",
                    "emitted_at": utc_now_rfc3339(),
                },
            )
            return {
                "ok": True,
                "audit_receipt_id": preview.receipt_id,
                "preview": preview.model_dump(),
            }

        @server.tool(
            name="kb_propose_json_schema",
            description="设计或更新企业知识库「② 清洗与元数据草案」中的可编辑 JSON 字段草案（仅生成/修订草案并同步至工作台，绝不替代双部门确认或终审入库）。",
        )
        def kb_propose_json_schema(
            entity_name_zh: str | None = None,
            selected_field_keys: list[str] | None = None,
            field_updates: list[dict[str, Any]] | None = None,
            requested_workspace_id: str | None = None,
        ) -> dict[str, Any]:
            ctx = _require_context()
            spoof = check_spoof(
                ctx,
                "kb_propose_json_schema",
                requested_workspace_id=requested_workspace_id,
            )
            if spoof is not None:
                return spoof

            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="kb_propose_json_schema",
                target_resource=f"kb_schema_draft:{ws_id}",
                requested_tier="SHARED_CONTRACT",
                raw_row_access=False,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return {
                    "ok": False,
                    "blocked": True,
                    "http_status": auth.http_status,
                    "reason_code": auth.reason_code,
                    "audit_receipt_id": auth.receipt.receipt_id,
                }

            current = store.get_or_create_kb_schema_draft(ws_id)
            next_title = (entity_name_zh or current.entity_name_zh).strip() or current.entity_name_zh
            fields_by_key: dict[str, KbSchemaField] = {f.key: f for f in current.fields}
            ordered_keys = [f.key for f in current.fields]

            if selected_field_keys is not None:
                selected_set = set(selected_field_keys)
                for k in ordered_keys:
                    f = fields_by_key[k]
                    fields_by_key[k] = f.model_copy(update={"selected": (k in selected_set)})

            if field_updates:
                for raw_upd in field_updates:
                    if not isinstance(raw_upd, dict) or not isinstance(raw_upd.get("key"), str):
                        continue
                    k = raw_upd["key"].strip()
                    if k in fields_by_key:
                        merged_data = fields_by_key[k].model_dump()
                        for allowed_key in (
                            "label_zh",
                            "json_type",
                            "source_mapping",
                            "formula_zh",
                            "access_tier",
                            "selected",
                            "description_zh",
                        ):
                            if allowed_key in raw_upd and raw_upd[allowed_key] is not None:
                                merged_data[allowed_key] = raw_upd[allowed_key]
                        try:
                            fields_by_key[k] = KbSchemaField.model_validate(merged_data)
                        except Exception:
                            continue
                    else:
                        try:
                            new_field = KbSchemaField.model_validate(raw_upd)
                            fields_by_key[new_field.key] = new_field
                            ordered_keys.append(new_field.key)
                        except Exception:
                            continue

            next_fields = [fields_by_key[k] for k in ordered_keys]
            if entity_name_zh is None and selected_field_keys is None and not field_updates:
                updated = current
            else:
                try:
                    updated = store.update_kb_schema_draft(
                        workspace_id=ws_id,
                        entity_name_zh=next_title,
                        fields=next_fields,
                    )
                except StoreError as exc:
                    return {"ok": False, "error": exc.code, "message_zh": exc.message}
                events.publish(
                    workspace_id=ws_id,
                    bu_id=bu_id,
                    event_type="kb_schema_updated",
                    phase="kb_schema",
                    title=f"知识库 JSON 字段草案已更新至 v{updated.version}",
                    detail=f"模型：{updated.entity_name_zh} · 指纹 {updated.schema_sha256[:12]}…",
                    payload={
                        "draft_id": updated.draft_id,
                        "version": updated.version,
                        "schema_sha256": updated.schema_sha256,
                    },
                )

            events.publish(
                workspace_id=ws_id,
                bu_id=bu_id,
                event_type="kb_ui_focus",
                phase="kb_ui_sync",
                title=f"AI 已联动聚焦「② 清洗与元数据草案」（v{updated.version}）",
                detail=f"模型：{updated.entity_name_zh} · 指纹 {updated.schema_sha256[:12]}…",
                payload={
                    "view": "studio",
                    "step": 4,
                    "highlight_table": None,
                    "highlight_entry_id": None,
                    "selected_tables": None,
                    "actor_bu": bu_id,
                    "tool_name": "kb_propose_json_schema",
                    "message_zh": f"AI 已为你定位到右侧「② 清洗与元数据草案」并更新字段结构（v{updated.version} · {updated.entity_name_zh}）",
                    "emitted_at": utc_now_rfc3339(),
                },
            )

            return {
                "ok": True,
                "audit_receipt_id": auth.receipt.receipt_id,
                "schema_draft": updated.model_dump(),
                "next_step_zh": (
                    "知识库元数据草案已同步至右侧工作台「② 清洗与元数据草案」。"
                    "请核对勾选字段与口径公式后推送至「③ 口径核对与入库」，"
                    "由财务部与电商部双边确认后再经高权限终审正式入库。"
                ),
            }

        @server.tool(
            name="kb_search_knowledge",
            description=(
                "使用受 Python 权限网关（PEP）保护的 SQLite FTS5 BM25 全文检索企业知识库"
                "（涵盖 V5/V6 VIP 会员分级、三数收入口径、权责营销补计、Q4 预算纪要、8 类脏数据规范、多模态架构图及已生效数据模型），"
                "返回带统一元数据 JSON 与绑定表/字段的命中结果并联动右侧知识库目录高亮。"
            ),
        )
        def kb_search_knowledge(
            query: str,
            library_scope: str = "all",
            limit: int = 8,
            requested_bu_id: str | None = None,
            requested_workspace_id: str | None = None,
        ) -> dict[str, Any]:
            ctx = _require_context()
            spoof = check_spoof(
                ctx,
                "kb_search_knowledge",
                requested_bu_id=requested_bu_id,
                requested_workspace_id=requested_workspace_id,
            )
            if spoof is not None:
                return spoof

            if library_scope not in ("all", "shared", "fin_bu", "ecom_bu"):
                return {
                    "ok": False,
                    "error": "invalid_library_scope",
                    "message_zh": "library_scope 仅支持 'all'、'shared'、'fin_bu' 或 'ecom_bu'。",
                }

            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="kb_search_knowledge",
                target_resource=f"kb_search:{library_scope}",
                requested_tier="SHARED_CONTRACT",
                raw_row_access=False,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return {
                    "ok": False,
                    "blocked": True,
                    "http_status": auth.http_status,
                    "reason_code": auth.reason_code,
                    "audit_receipt_id": auth.receipt.receipt_id,
                }

            # MCP agents NEVER receive super_admin bypass; strictly enforce BU scope.
            effective_role = "federation_mediator" if bu_id == "federation_mediator" else "bu_analyst"
            cleaned_q = (query or "").strip()
            hits = store.search_kb_bm25(
                ws_id,
                query=cleaned_q,
                actor_bu=bu_id,
                actor_role=effective_role,
                library_scope=library_scope,  # type: ignore[arg-type]
                limit=max(1, min(int(limit), 20)),
            )
            top_hit = hits[0] if hits else None
            highlight_asset_id = (
                top_hit.asset_id if top_hit and top_hit.asset_kind != "data_model" else None
            )
            highlight_entry_id = (
                top_hit.asset_id if top_hit and top_hit.asset_kind == "data_model" else None
            )
            msg_zh = (
                f"AI 已按「{cleaned_q}」完成 BM25 知识检索（命中 {len(hits)} 条受控资产）"
                if cleaned_q
                else "AI 已展开企业知识库检索视图"
            )
            events.publish(
                workspace_id=ws_id,
                bu_id=bu_id,
                event_type="kb_ui_focus",
                phase="kb_ui_sync",
                title=msg_zh,
                detail=(
                    f"最相关资产：{top_hit.title_zh}（BM25 分值 {top_hit.score}）"
                    if top_hit is not None
                    else f"关键词「{cleaned_q}」未命中当前部门可见资产。"
                ),
                payload={
                    "view": "kb_library",
                    "tab": "catalog",
                    "step": None,
                    "highlight_table": None,
                    "highlight_entry_id": highlight_entry_id,
                    "highlight_asset_id": highlight_asset_id,
                    "selected_tables": None,
                    "query": cleaned_q,
                    "actor_bu": bu_id,
                    "tool_name": "kb_search_knowledge",
                    "message_zh": msg_zh,
                    "emitted_at": utc_now_rfc3339(),
                },
            )
            return {
                "ok": True,
                "verified_bu_id": bu_id,
                "audit_receipt_id": auth.receipt.receipt_id,
                "engine": "sqlite_fts5_bm25",
                "query": cleaned_q,
                "library_scope": library_scope,
                "total_hits": len(hits),
                "hits": [h.model_dump() for h in hits],
            }

        @server.tool(
            name="kb_get_knowledge_graph",
            description=(
                "读取受 Python 权限网关（PEP）过滤的 Obsidian 风格企业双向知识图谱"
                "（包含部门、源表、数据模型、业务词典、多模态文档节点，以及表间 Join Key、概念约束边与 403 密级隔离墙），"
                "并自动联动右侧工作台切换至「关联图谱」视图。"
            ),
        )
        def kb_get_knowledge_graph(
            library_scope: str = "all",
            focus_node_id: str = "",
            include_fields: bool = False,
            requested_bu_id: str | None = None,
            requested_workspace_id: str | None = None,
        ) -> str:
            ctx = _require_context()
            spoof = check_spoof(
                ctx,
                "kb_get_knowledge_graph",
                requested_bu_id=requested_bu_id,
                requested_workspace_id=requested_workspace_id,
            )
            if spoof is not None:
                return _compact_json(spoof)

            if library_scope not in ("all", "shared", "fin_bu", "ecom_bu"):
                return _compact_json(
                    {
                        "ok": False,
                        "error": "invalid_library_scope",
                        "message_zh": "library_scope 仅支持 'all'、'shared'、'fin_bu' 或 'ecom_bu'。",
                    }
                )

            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="kb_get_knowledge_graph",
                target_resource=f"kb_graph:{library_scope}",
                requested_tier="SHARED_CONTRACT",
                raw_row_access=False,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return _compact_json(
                    {
                        "ok": False,
                        "blocked": True,
                        "http_status": auth.http_status,
                        "reason_code": auth.reason_code,
                        "audit_receipt_id": auth.receipt.receipt_id,
                    }
                )

            # MCP agents NEVER receive super_admin bypass; strictly enforce BU scope.
            effective_role = "federation_mediator" if bu_id == "federation_mediator" else "bu_analyst"
            cleaned_focus = (focus_node_id or "").strip()
            graph = store.build_kb_graph(
                ws_id,
                actor_bu=bu_id,
                actor_role=effective_role,
                library_scope=library_scope,  # type: ignore[arg-type]
                include_fields=bool(include_fields),
                expand_node_id=(cleaned_focus or None),
            )
            node_ids = {n.id for n in graph.nodes}
            resolved_focus: str | None = None
            if cleaned_focus:
                if cleaned_focus in node_ids:
                    resolved_focus = cleaned_focus
                elif f"table:{cleaned_focus}" in node_ids:
                    resolved_focus = f"table:{cleaned_focus}"
                elif f"model:{cleaned_focus}" in node_ids:
                    resolved_focus = f"model:{cleaned_focus}"
                elif f"asset:{cleaned_focus}" in node_ids:
                    resolved_focus = f"asset:{cleaned_focus}"

            join_keys = [
                f"{e.source}<->{e.target}({e.label_zh})"
                for e in graph.edges
                if e.kind == "join_key"
            ]
            linked_concepts = [
                f"{e.source}->{e.target}"
                for e in graph.edges
                if e.kind in ("defines_concept", "documents")
            ]
            msg_zh = (
                f"AI 已为你展开企业双向知识图谱（{graph.stats.node_count} 节点 · {graph.stats.edge_count} 条关联边）"
            )
            events.publish(
                workspace_id=ws_id,
                bu_id=bu_id,
                event_type="kb_ui_focus",
                phase="kb_ui_sync",
                title=msg_zh,
                detail=(
                    f"聚焦节点：{resolved_focus}" if resolved_focus else f"范围：{library_scope} · 含 {len(join_keys)} 条表间主键关联"
                ),
                payload={
                    "view": "kb_library",
                    "tab": "graph",
                    "step": None,
                    "highlight_table": None,
                    "highlight_entry_id": None,
                    "highlight_node_id": resolved_focus,
                    "expand_node_id": resolved_focus,
                    "include_fields": bool(include_fields),
                    "library_scope": library_scope,
                    "selected_tables": None,
                    "actor_bu": bu_id,
                    "tool_name": "kb_get_knowledge_graph",
                    "message_zh": msg_zh,
                    "emitted_at": utc_now_rfc3339(),
                },
            )
            non_field_nodes = [n for n in graph.nodes if n.kind != "field"]
            field_nodes = [n for n in graph.nodes if n.kind == "field"][:12]
            compact_nodes = [
                {
                    "id": n.id,
                    "kind": n.kind,
                    "label_zh": n.label_zh,
                    "access_tier": n.access_tier,
                    "locked": n.locked,
                    **({"owner_bu": n.owner_bu} if n.owner_bu != "federation_mediator" else {}),
                }
                for n in (non_field_nodes + field_nodes)
            ]
            return _compact_json(
                {
                    "ok": True,
                    "verified_bu_id": bu_id,
                    "audit_receipt_id": auth.receipt.receipt_id,
                    "workspace_id": ws_id,
                    "library_scope": library_scope,
                    "include_fields": bool(include_fields),
                    "focus_node_id": resolved_focus,
                    "stats": graph.stats.model_dump(),
                    "join_keys": join_keys,
                    "linked_concepts": linked_concepts[:24],
                    "nodes": compact_nodes,
                }
            )

        @server.tool(
            name="kb_read_asset",
            description=(
                "全文精读受 Python 权限网关（PEP）保护的企业知识库资产（业务词典、会议纪要、多模态说明），"
                "返回完整 Markdown 正文与统一元数据，并自动联动右侧知识库展开高亮该资产（跨部门私密资产 403 拦截）。"
            ),
        )
        def kb_read_asset(
            asset_id: str,
            requested_bu_id: str | None = None,
            requested_workspace_id: str | None = None,
        ) -> str:
            ctx = _require_context()
            spoof = check_spoof(
                ctx,
                "kb_read_asset",
                requested_bu_id=requested_bu_id,
                requested_workspace_id=requested_workspace_id,
            )
            if spoof is not None:
                return _compact_json(spoof)

            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            effective_role = "federation_mediator" if bu_id == "federation_mediator" else "bu_analyst"
            cleaned_id = (asset_id or "").strip()
            try:
                asset = store.get_kb_asset(
                    ws_id,
                    cleaned_id,
                    actor_bu=bu_id,
                    actor_role=effective_role,
                )
            except StorePermissionError as exc:
                receipt = store.append_policy_audit_receipt(
                    workspace_id=ws_id,
                    bu_id=bu_id,
                    actor_role=ctx.payload.actor_role,
                    tool_name="kb_read_asset",
                    target_resource=f"kb_asset:{cleaned_id}",
                    requested_tier="PRIVATE_NEVER_CROSS",
                    decision="deny",
                    reason_code=exc.code,
                    detail=exc.message,
                )
                policy._emit_receipt(receipt)
                return _compact_json(
                    {
                        "ok": False,
                        "blocked": True,
                        "http_status": 403,
                        "reason_code": exc.code,
                        "message": exc.message,
                        "message_zh": exc.message,
                        "audit_receipt_id": receipt.receipt_id,
                    }
                )
            except StoreNotFoundError as exc:
                return _compact_json(
                    {
                        "ok": False,
                        "error": exc.code,
                        "http_status": 404,
                        "message": exc.message,
                        "message_zh": exc.message,
                    }
                )

            receipt = store.append_policy_audit_receipt(
                workspace_id=ws_id,
                bu_id=bu_id,
                actor_role=ctx.payload.actor_role,
                tool_name="kb_read_asset",
                target_resource=f"kb_asset:{asset.asset_id}",
                requested_tier=asset.access_tier,
                decision="allow",
                reason_code="kb_asset_read_allowed",
                detail=f"全文读取受控知识资产《{asset.title_zh}》（{asset.asset_id} · {asset.version}）。",
            )
            policy._emit_receipt(receipt)

            msg_zh = f"AI 正在全文精读知识资产《{asset.title_zh}》"
            events.publish(
                workspace_id=ws_id,
                bu_id=bu_id,
                event_type="kb_ui_focus",
                phase="kb_ui_sync",
                title=msg_zh,
                detail=f"资产编号 {asset.asset_id} · 版本 {asset.version}",
                payload={
                    "view": "kb",
                    "tab": "catalog",
                    "asset_id": asset.asset_id,
                    "highlight_asset_id": asset.asset_id,
                    "asset_kind": asset.asset_kind,
                    "library_scope": "all",
                    "actor_bu": bu_id,
                    "tool_name": "kb_read_asset",
                    "message_zh": msg_zh,
                    "emitted_at": utc_now_rfc3339(),
                },
            )
            return _compact_json(
                {
                    "ok": True,
                    "verified_bu_id": bu_id,
                    "audit_receipt_id": receipt.receipt_id,
                    "asset_id": asset.asset_id,
                    "asset_kind": asset.asset_kind,
                    "library_scope": asset.library_scope,
                    "title_zh": asset.title_zh,
                    "summary_zh": asset.summary_zh,
                    "content_md": asset.content_md,
                    "mime_type": asset.mime_type,
                    "has_media_svg": bool(asset.media_svg),
                    "access_tier": asset.access_tier,
                    "owner_bu": asset.owner_bu,
                    "bound_tables": asset.bound_tables,
                    "bound_fields": asset.bound_fields,
                    "keywords": asset.keywords,
                    "metadata_json": asset.metadata_json,
                    "version": asset.version,
                    "source_ref": asset.source_ref,
                }
            )

        @server.tool(
            name="da_query_contract_metric",
            description=(
                "基于已编译只读清洗标准表执行白名单核心指标聚合查询（支持渠道/会员等级/月度/组合分组），"
                "严格执行 SQL k-匿名守卫（HAVING COUNT(*) >= k_min）并附带可验证 evidence_ref 与 audit_receipt_id。"
            ),
        )
        def da_query_contract_metric(
            metric: str,
            group_by: str = "channel_id",
            fiscal_month: str = "2026-10",
            k_min: int = 10,
            channel_filter: str | None = None,
            vip_tier_filter: str | None = None,
            contract_version_id: str = "baseline",
            requested_bu_id: str | None = None,
            requested_workspace_id: str | None = None,
        ) -> dict[str, Any]:
            ctx = _require_context()
            spoof = check_spoof(
                ctx,
                "da_query_contract_metric",
                requested_bu_id=requested_bu_id,
                requested_workspace_id=requested_workspace_id,
            )
            if spoof is not None:
                return spoof
            k_err = _check_k_min_floor(ctx, "da_query_contract_metric", k_min)
            if k_err is not None:
                return k_err

            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="da_query_contract_metric",
                target_resource=f"silver_metric:{metric}:{group_by}",
                requested_tier="BOUNDARY_AGGREGATE",
                raw_row_access=False,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return {
                    "ok": False,
                    "blocked": True,
                    "http_status": auth.http_status,
                    "reason_code": auth.reason_code,
                    "audit_receipt_id": auth.receipt.receipt_id,
                }
            try:
                res = _da_query_contract_metric(
                    store.get_analytics_db_path(ws_id),
                    metric=metric,
                    group_by=group_by,
                    fiscal_month=fiscal_month,
                    k_min=k_min,
                    contract_version_id=contract_version_id,
                    channel_filter=channel_filter,
                    vip_tier_filter=vip_tier_filter,
                    audit_receipt_id=auth.receipt.receipt_id,
                )
            except AnalyticsError as exc:
                return {
                    "ok": False,
                    "error": exc.code,
                    "http_status": exc.http_status,
                    "message": exc.message,
                    "details": exc.details,
                    "audit_receipt_id": auth.receipt.receipt_id,
                }
            return {
                "ok": True,
                "verified_bu_id": bu_id,
                "audit_receipt_id": auth.receipt.receipt_id,
                **res.model_dump(),
            }

        @server.tool(
            name="da_variance_waterfall",
            description=(
                "计算跨部门三数收入确认瀑布（GMV→有效成交→财务净确收，含 V6 T+30 退货豁免备付披露）"
                "与权责营销费用瀑布（直投→达人坑位补计→全口径营销）及四渠道 ROI 排名倒挂，联动右侧「跨部门决策」瀑布视图。"
            ),
        )
        def da_variance_waterfall(
            bridge_type: str = "all",
            fiscal_month: str = "2026-10",
            k_min: int = 10,
            contract_version_id: str = "baseline",
            requested_bu_id: str | None = None,
            requested_workspace_id: str | None = None,
        ) -> str:
            ctx = _require_context()
            spoof = check_spoof(
                ctx,
                "da_variance_waterfall",
                requested_bu_id=requested_bu_id,
                requested_workspace_id=requested_workspace_id,
            )
            if spoof is not None:
                return _compact_json(spoof)
            k_err = _check_k_min_floor(ctx, "da_variance_waterfall", k_min)
            if k_err is not None:
                return _compact_json(k_err)

            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="da_variance_waterfall",
                target_resource=f"silver_waterfall:{bridge_type}:{fiscal_month}",
                requested_tier="BOUNDARY_AGGREGATE",
                raw_row_access=False,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return _compact_json(
                    {
                        "ok": False,
                        "blocked": True,
                        "http_status": auth.http_status,
                        "reason_code": auth.reason_code,
                        "audit_receipt_id": auth.receipt.receipt_id,
                    }
                )
            try:
                res = _da_variance_waterfall(
                    store.get_analytics_db_path(ws_id),
                    bridge_type=bridge_type,
                    fiscal_month=fiscal_month,
                    k_min=k_min,
                    contract_version_id=contract_version_id,
                    audit_receipt_id=auth.receipt.receipt_id,
                )
            except AnalyticsError as exc:
                return _compact_json(
                    {
                        "ok": False,
                        "error": exc.code,
                        "http_status": exc.http_status,
                        "message": exc.message,
                        "details": exc.details,
                        "audit_receipt_id": auth.receipt.receipt_id,
                    }
                )

            msg_zh = f"AI 已拆解 {fiscal_month} 收入与营销归因瀑布，并在右侧「跨部门决策」定位瀑布图"
            events.publish(
                workspace_id=ws_id,
                bu_id=bu_id,
                event_type="kb_ui_focus",
                phase="kb_ui_sync",
                title=msg_zh,
                detail=(
                    f"GMV ¥{res.ecom_gmv_wan:.0f}万 → 财务净确收 ¥{res.fin_net_recognized_rev_wan:.0f}万 · "
                    f"权责营销 ¥{res.fin_accrued_mktg_wan:.0f}万"
                ),
                payload={
                    "view": "decision",
                    "sub_view": "waterfall",
                    "fiscal_month": fiscal_month,
                    "actor_bu": bu_id,
                    "tool_name": "da_variance_waterfall",
                    "message_zh": msg_zh,
                    "emitted_at": utc_now_rfc3339(),
                },
            )
            return _compact_json(
                {
                    "ok": True,
                    "verified_bu_id": bu_id,
                    "audit_receipt_id": auth.receipt.receipt_id,
                    **res.model_dump(),
                }
            )

        @server.tool(
            name="da_cohort_breakdown",
            description=(
                "按渠道（CH1..CH4）、会员等级（V1..V6）或月度序列展开完整跨部门经营漏斗"
                "（GMV、财务净确收、退货率、权责营销、CM2、净 ROI 与保护标签），严格执行 k-匿名守卫。"
            ),
        )
        def da_cohort_breakdown(
            dimension: str = "channel_id",
            fiscal_month: str = "2026-10",
            k_min: int = 10,
            channel_filter: str | None = None,
            contract_version_id: str = "baseline",
            requested_bu_id: str | None = None,
            requested_workspace_id: str | None = None,
        ) -> dict[str, Any]:
            ctx = _require_context()
            spoof = check_spoof(
                ctx,
                "da_cohort_breakdown",
                requested_bu_id=requested_bu_id,
                requested_workspace_id=requested_workspace_id,
            )
            if spoof is not None:
                return spoof
            k_err = _check_k_min_floor(ctx, "da_cohort_breakdown", k_min)
            if k_err is not None:
                return k_err

            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="da_cohort_breakdown",
                target_resource=f"silver_cohort:{dimension}:{fiscal_month}",
                requested_tier="BOUNDARY_AGGREGATE",
                raw_row_access=False,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return {
                    "ok": False,
                    "blocked": True,
                    "http_status": auth.http_status,
                    "reason_code": auth.reason_code,
                    "audit_receipt_id": auth.receipt.receipt_id,
                }
            try:
                res = _da_cohort_breakdown(
                    store.get_analytics_db_path(ws_id),
                    dimension=dimension,
                    fiscal_month=fiscal_month,
                    k_min=k_min,
                    channel_filter=channel_filter,
                    contract_version_id=contract_version_id,
                    audit_receipt_id=auth.receipt.receipt_id,
                )
            except AnalyticsError as exc:
                return {
                    "ok": False,
                    "error": exc.code,
                    "http_status": exc.http_status,
                    "message": exc.message,
                    "details": exc.details,
                    "audit_receipt_id": auth.receipt.receipt_id,
                }
            return {
                "ok": True,
                "verified_bu_id": bu_id,
                "audit_receipt_id": auth.receipt.receipt_id,
                **res.model_dump(),
            }

        @server.tool(
            name="ds_fit_channel_elasticity",
            description=(
                "基于只读清洗表历史日度消耗与财务校准净确收，使用确定性闭式对数幂律拟合各渠道边际递减弹性与边际 CM2。"
            ),
        )
        def ds_fit_channel_elasticity(
            fiscal_month: str = "2026-10",
            k_min: int = 10,
            lookback_months: int = 12,
            contract_version_id: str = "baseline",
            requested_bu_id: str | None = None,
            requested_workspace_id: str | None = None,
        ) -> dict[str, Any]:
            ctx = _require_context()
            spoof = check_spoof(
                ctx,
                "ds_fit_channel_elasticity",
                requested_bu_id=requested_bu_id,
                requested_workspace_id=requested_workspace_id,
            )
            if spoof is not None:
                return spoof
            k_err = _check_k_min_floor(ctx, "ds_fit_channel_elasticity", k_min)
            if k_err is not None:
                return k_err

            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="ds_fit_channel_elasticity",
                target_resource=f"ds_elasticity:{fiscal_month}",
                requested_tier="BOUNDARY_AGGREGATE",
                raw_row_access=False,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return {
                    "ok": False,
                    "blocked": True,
                    "http_status": auth.http_status,
                    "reason_code": auth.reason_code,
                    "audit_receipt_id": auth.receipt.receipt_id,
                }
            try:
                res = _ds_fit_channel_elasticity(
                    store.get_analytics_db_path(ws_id),
                    fiscal_month=fiscal_month,
                    k_min=k_min,
                    lookback_months=lookback_months,
                    contract_version_id=contract_version_id,
                    audit_receipt_id=auth.receipt.receipt_id,
                )
            except AnalyticsError as exc:
                return {
                    "ok": False,
                    "error": exc.code,
                    "http_status": exc.http_status,
                    "message": exc.message,
                    "details": exc.details,
                    "audit_receipt_id": auth.receipt.receipt_id,
                }
            return {
                "ok": True,
                "verified_bu_id": bu_id,
                "audit_receipt_id": auth.receipt.receipt_id,
                **res.model_dump(),
            }

        @server.tool(
            name="ds_simulate_budget_scenarios",
            description=(
                "运行确定性 4 方案预算削减约束仿真（一刀切 vs 方案 A/B/C），输出各渠道前后预算、达人坑位重谈、"
                "净确收/CM2/净 ROI 对比与护栏校验，并自动联动右侧「跨部门决策」方案对比卡片。"
            ),
        )
        def ds_simulate_budget_scenarios(
            target_cut_pct: float = 0.20,
            fiscal_month: str = "2026-10",
            protect_channels: list[str] | None = None,
            protect_vip_tiers: list[str] | None = None,
            max_single_channel_cut_pct: float = 0.45,
            k_min: int = 10,
            contract_version_id: str = "baseline",
            requested_bu_id: str | None = None,
            requested_workspace_id: str | None = None,
        ) -> str:
            ctx = _require_context()
            spoof = check_spoof(
                ctx,
                "ds_simulate_budget_scenarios",
                requested_bu_id=requested_bu_id,
                requested_workspace_id=requested_workspace_id,
            )
            if spoof is not None:
                return _compact_json(spoof)
            k_err = _check_k_min_floor(ctx, "ds_simulate_budget_scenarios", k_min)
            if k_err is not None:
                return _compact_json(k_err)

            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="ds_simulate_budget_scenarios",
                target_resource=f"ds_budget_sim:{fiscal_month}:{target_cut_pct:.2f}",
                requested_tier="BOUNDARY_AGGREGATE",
                raw_row_access=False,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return _compact_json(
                    {
                        "ok": False,
                        "blocked": True,
                        "http_status": auth.http_status,
                        "reason_code": auth.reason_code,
                        "audit_receipt_id": auth.receipt.receipt_id,
                    }
                )
            eff_protect_channels = tuple(protect_channels) if protect_channels is not None else ("CH4",)
            eff_protect_vip = tuple(protect_vip_tiers) if protect_vip_tiers is not None else ("V5", "V6")
            try:
                res = _ds_simulate_budget_scenarios(
                    store.get_analytics_db_path(ws_id),
                    target_cut_pct=target_cut_pct,
                    fiscal_month=fiscal_month,
                    protect_channels=eff_protect_channels,
                    protect_vip_tiers=eff_protect_vip,
                    max_single_channel_cut_pct=max_single_channel_cut_pct,
                    k_min=k_min,
                    contract_version_id=contract_version_id,
                    audit_receipt_id=auth.receipt.receipt_id,
                )
            except AnalyticsError as exc:
                return _compact_json(
                    {
                        "ok": False,
                        "error": exc.code,
                        "http_status": exc.http_status,
                        "message": exc.message,
                        "details": exc.details,
                        "audit_receipt_id": auth.receipt.receipt_id,
                    }
                )

            decision_store.record_simulation(
                ws_id,
                target_cut_pct=res.target_cut_pct,
                fiscal_month=res.fiscal_month,
                protect_channels=res.protect_channels,
                protect_vip_tiers=res.protect_vip_tiers,
                max_single_channel_cut_pct=res.max_single_channel_cut_pct,
                k_min=res.k_min,
                recommended_scenario_id=res.recommended_scenario_id,
                view_hash=res.evidence_ref.view_hash,
            )
            msg_zh = f"AI 已完成预算削减 {round(res.target_cut_pct * 100)}% 四方案仿真，并在右侧「跨部门决策」高亮推荐方案"
            events.publish(
                workspace_id=ws_id,
                bu_id=bu_id,
                event_type="kb_ui_focus",
                phase="kb_ui_sync",
                title=msg_zh,
                detail=f"推荐方案：{res.recommended_scenario_id} · 压降目标 ¥{res.target_cut_wan:.2f}万",
                payload={
                    "view": "decision",
                    "sub_view": "scenarios",
                    "scenario_id": res.recommended_scenario_id,
                    "fiscal_month": res.fiscal_month,
                    "actor_bu": bu_id,
                    "tool_name": "ds_simulate_budget_scenarios",
                    "message_zh": msg_zh,
                    "emitted_at": utc_now_rfc3339(),
                },
            )
            compact_scenarios = []
            for sc in res.scenarios:
                sc_entry: dict[str, Any] = {
                    "scenario_id": sc.scenario_id,
                    "label_zh": sc.label_zh,
                    "is_recommended": sc.is_recommended,
                    "after_spend_wan": sc.after_total_spend_wan,
                    "cut_wan": sc.total_spend_cut_wan,
                    "achieved_cut_pct": sc.achieved_cut_pct,
                    "projected_gmv_wan": sc.projected_gmv_wan,
                    "projected_net_rev_wan": sc.projected_net_rev_wan,
                    "projected_cm2_wan": sc.projected_cm2_wan,
                    "delta_cm2_wan": sc.delta_cm2_wan,
                    "projected_net_roi": sc.projected_net_roi,
                    "kol_unwound_wan": sc.kol_accrual_unwound_wan,
                    "delta_vs_flat": sc.delta_vs_flat_cut.model_dump(),
                    "constraints_all_passed": sc.constraints_checked.all_passed,
                    "allocations": [
                        {
                            "ch": a.channel_id,
                            **({"protected": True} if a.protected else {}),
                            "before": a.before_spend_wan,
                            "after": a.after_spend_wan,
                            "cut_pct": a.cut_pct,
                            **({"kol_cut": a.kol_accrual_cut_wan} if a.kol_accrual_cut_wan > 0 else {}),
                            "cm2": a.projected_cm2_wan,
                            "net_roi": a.projected_net_roi,
                        }
                        for a in sc.allocations
                    ],
                }
                if sc.constraints_checked.violations:
                    sc_entry["violations"] = sc.constraints_checked.violations
                compact_scenarios.append(sc_entry)
            return _compact_json(
                {
                    "ok": True,
                    "verified_bu_id": bu_id,
                    "audit_receipt_id": auth.receipt.receipt_id,
                    "fiscal_month": res.fiscal_month,
                    "k_min": res.k_min,
                    "target_cut_pct": res.target_cut_pct,
                    "target_cut_wan": res.target_cut_wan,
                    "protect_channels": res.protect_channels,
                    "protect_vip_tiers": res.protect_vip_tiers,
                    "max_single_channel_cut_pct": res.max_single_channel_cut_pct,
                    "baseline_spend_wan": res.baseline_spend_wan,
                    "baseline_gmv_wan": res.baseline_gmv_wan,
                    "baseline_net_rev_wan": res.baseline_net_rev_wan,
                    "baseline_cm2_wan": res.baseline_cm2_wan,
                    "baseline_net_roi": res.baseline_net_roi,
                    "v6_t30_exemption_impact": res.v6_t30_exemption_impact.model_dump(),
                    "recommended_scenario_id": res.recommended_scenario_id,
                    "recommendation_rationale_zh": res.recommendation_rationale_zh,
                    "scenarios": compact_scenarios,
                    "evidence_ref": res.evidence_ref.model_dump(),
                }
            )

        @server.tool(
            name="ds_register_drift_guard",
            description=(
                "评估次月经营指标漂移护栏（如双十一 11 月退货率飙升至 49.5% 击穿 35% 阈值）；"
                "若触发熔断，将记录冻结预算并重开已生效双边会签单，同时联动右侧「跨部门决策」漂移守卫视图。"
            ),
        )
        def ds_register_drift_guard(
            metric_name: str = "return_rate_pct",
            threshold_pct: float = 35.0,
            baseline_month: str = "2026-10",
            observed_month: str = "2026-11",
            observed_override_pct: float | None = None,
            freeze_budget_wan: float = 60.0,
            channel_id: str = "CH1",
            k_min: int = 10,
            contract_version_id: str = "baseline",
            requested_bu_id: str | None = None,
            requested_workspace_id: str | None = None,
        ) -> dict[str, Any]:
            ctx = _require_context()
            spoof = check_spoof(
                ctx,
                "ds_register_drift_guard",
                requested_bu_id=requested_bu_id,
                requested_workspace_id=requested_workspace_id,
            )
            if spoof is not None:
                return spoof
            k_err = _check_k_min_floor(ctx, "ds_register_drift_guard", k_min)
            if k_err is not None:
                return k_err

            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="ds_register_drift_guard",
                target_resource=f"ds_drift_guard:{metric_name}:{channel_id}:{observed_month}",
                requested_tier="BOUNDARY_AGGREGATE",
                raw_row_access=False,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return {
                    "ok": False,
                    "blocked": True,
                    "http_status": auth.http_status,
                    "reason_code": auth.reason_code,
                    "audit_receipt_id": auth.receipt.receipt_id,
                }
            try:
                res = _ds_register_drift_guard(
                    store.get_analytics_db_path(ws_id),
                    metric_name=metric_name,
                    threshold_pct=threshold_pct,
                    baseline_month=baseline_month,
                    observed_month=observed_month,
                    observed_override_pct=observed_override_pct,
                    freeze_budget_wan=freeze_budget_wan,
                    channel_id=channel_id,
                    k_min=k_min,
                    contract_version_id=contract_version_id,
                    audit_receipt_id=auth.receipt.receipt_id,
                )
            except AnalyticsError as exc:
                return {
                    "ok": False,
                    "error": exc.code,
                    "http_status": exc.http_status,
                    "message": exc.message,
                    "details": exc.details,
                    "audit_receipt_id": auth.receipt.receipt_id,
                }

            _primary_adj, reopened_ids = decision_store.record_drift_evaluation(ws_id, res)
            if res.breached:
                msg_zh = (
                    f"触发高危漂移熔断：{res.channel_id} {res.observed_month} 达 {res.observed_value:.2f}% "
                    f"（冻结 ¥{res.freeze_budget_wan:.0f}万 并重开双边会签）"
                )
                events.publish(
                    workspace_id=ws_id,
                    bu_id=bu_id,
                    event_type="kb_ui_focus",
                    phase="kb_ui_sync",
                    title=msg_zh,
                    detail=res.recommended_action,
                    payload={
                        "view": "decision",
                        "sub_view": "drift",
                        "guard_id": res.guard_id,
                        "reopened_adjudication_ids": reopened_ids,
                        "actor_bu": bu_id,
                        "tool_name": "ds_register_drift_guard",
                        "message_zh": msg_zh,
                        "emitted_at": utc_now_rfc3339(),
                    },
                )
            return {
                "ok": True,
                "verified_bu_id": bu_id,
                "audit_receipt_id": auth.receipt.receipt_id,
                "reopened_adjudication_ids": reopened_ids,
                **res.model_dump(),
            }

        @server.tool(
            name="gov_request_cross_bu_grant",
            description=(
                "受 Python 4 级权限网关（PEP）保护的跨部门临时脱敏访问申请："
                "对「绝密不跨境」表直接返回 403 硬拦截并记入审计；"
                "对「审批脱敏可见」表登记待人工审批申请单（绝不自动放行），并联动右侧「组织与权限」面板。"
            ),
        )
        def gov_request_cross_bu_grant(
            table_name: str,
            reason_zh: str,
            duration_hours: int = 24,
            requested_bu_id: str | None = None,
            requested_workspace_id: str | None = None,
        ) -> dict[str, Any]:
            ctx = _require_context()
            spoof = check_spoof(
                ctx,
                "gov_request_cross_bu_grant",
                requested_bu_id=requested_bu_id,
                requested_workspace_id=requested_workspace_id,
            )
            if spoof is not None:
                return spoof

            cleaned_table = (table_name or "").strip()
            cleaned_reason = (reason_zh or "").strip()
            if not cleaned_table or not cleaned_reason:
                return {
                    "ok": False,
                    "error": "invalid_grant_request",
                    "http_status": 400,
                    "message_zh": "请同时提供目标数据表名与中文申请理由。",
                }

            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            bounded_hours = max(1, min(int(duration_hours), 720))

            try:
                outcome, tier, owner_bu, receipt = policy.authorize_cross_bu_grant_request(
                    workspace_id=ws_id,
                    table_name=cleaned_table,
                    requester_bu=bu_id,
                    actor_role=ctx.payload.actor_role,
                    reason_zh=cleaned_reason,
                    duration_hours=bounded_hours,
                )
            except PolicyDeniedError as exc:
                msg_zh = f"权限网关 403 硬拦截：`{cleaned_table}` 属于绝密不跨境资产，物理禁止跨部门申请提权"
                events.publish(
                    workspace_id=ws_id,
                    bu_id=bu_id,
                    event_type="kb_ui_focus",
                    phase="kb_ui_sync",
                    title=msg_zh,
                    detail=exc.receipt.detail,
                    payload={
                        "view": "security",
                        "highlight_table": cleaned_table,
                        "decision": "deny",
                        "reason_code": exc.receipt.reason_code,
                        "audit_receipt_id": exc.receipt.receipt_id,
                        "actor_bu": bu_id,
                        "tool_name": "gov_request_cross_bu_grant",
                        "message_zh": msg_zh,
                        "emitted_at": utc_now_rfc3339(),
                    },
                )
                return {
                    "ok": False,
                    "blocked": True,
                    "auto_granted": False,
                    "http_status": 403,
                    "reason_code": exc.receipt.reason_code,
                    "message": exc.receipt.detail,
                    "message_zh": msg_zh,
                    "audit_receipt_id": exc.receipt.receipt_id,
                }

            if outcome == "pending_recorded":
                req_record = decision_store.record_pending_grant_request(
                    workspace_id=ws_id,
                    table_name=cleaned_table,
                    owner_bu=owner_bu,
                    requester_bu=bu_id,
                    access_tier=tier,
                    reason_zh=cleaned_reason,
                    duration_hours=bounded_hours,
                    audit_receipt_id=receipt.receipt_id,
                )
                msg_zh = (
                    f"已登记 `{cleaned_table}` 跨部门审批脱敏申请（待人工审批，未自动放行），"
                    "请在右侧「组织与权限」或「跨部门决策」审批队列中处理"
                )
                events.publish(
                    workspace_id=ws_id,
                    bu_id=bu_id,
                    event_type="org_updated",
                    phase="org_rbac",
                    title=f"新增跨部门脱敏待审申请：{cleaned_table}",
                    detail=f"申请方 {_BU_LABEL_ZH.get(bu_id, bu_id)} · 有效期 {bounded_hours}h · 未自动放行",
                    payload={
                        "kind": "grant_requested",
                        "request_id": req_record.request_id,
                        "table_name": cleaned_table,
                        "requester_bu": bu_id,
                        "audit_receipt_id": receipt.receipt_id,
                    },
                )
                events.publish(
                    workspace_id=ws_id,
                    bu_id=bu_id,
                    event_type="kb_ui_focus",
                    phase="kb_ui_sync",
                    title=msg_zh,
                    detail=receipt.detail,
                    payload={
                        "view": "security",
                        "highlight_table": cleaned_table,
                        "request_id": req_record.request_id,
                        "audit_receipt_id": receipt.receipt_id,
                        "actor_bu": bu_id,
                        "tool_name": "gov_request_cross_bu_grant",
                        "message_zh": msg_zh,
                        "emitted_at": utc_now_rfc3339(),
                    },
                )
                return {
                    "ok": True,
                    "auto_granted": False,
                    "status": "pending",
                    "verified_bu_id": bu_id,
                    "audit_receipt_id": receipt.receipt_id,
                    "grant_request": req_record.model_dump(),
                    "message_zh": msg_zh,
                }

            msg_zh = (
                f"当前部门已拥有 `{cleaned_table}` 本地只读权限，无需额外申请。"
                if outcome == "already_owner"
                else f"`{cleaned_table}` 已开放聚合或共享口径访问，无需临时提权。"
            )
            events.publish(
                workspace_id=ws_id,
                bu_id=bu_id,
                event_type="kb_ui_focus",
                phase="kb_ui_sync",
                title=msg_zh,
                detail=receipt.detail,
                payload={
                    "view": "security",
                    "highlight_table": cleaned_table,
                    "audit_receipt_id": receipt.receipt_id,
                    "actor_bu": bu_id,
                    "tool_name": "gov_request_cross_bu_grant",
                    "message_zh": msg_zh,
                    "emitted_at": utc_now_rfc3339(),
                },
            )
            return {
                "ok": True,
                "auto_granted": False,
                "status": outcome,
                "access_tier": tier,
                "verified_bu_id": bu_id,
                "audit_receipt_id": receipt.receipt_id,
                "message_zh": msg_zh,
            }

    @asynccontextmanager
    async def lifespan(self) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            for manager in self._managers.values():
                await stack.enter_async_context(manager.run())
            yield

    def mount_on_fastapi(self, app: FastAPI) -> None:
        """Register `/mcp/{bu_scope}` (with and without trailing slash) directly with zero 307 redirects."""
        for mcp_scope, manager in self._managers.items():
            expected_bu = MCP_SCOPE_TO_BU[mcp_scope]
            endpoint = _McpBearerAuthEndpoint(
                mcp_scope=mcp_scope,
                expected_bu=expected_bu,
                policy=self.policy,
                session_manager=manager,
            )
            app.router.routes.append(
                Route(f"/mcp/{mcp_scope}", endpoint=endpoint, methods=["GET", "POST", "DELETE"])
            )
            app.router.routes.append(
                Route(f"/mcp/{mcp_scope}/", endpoint=endpoint, methods=["GET", "POST", "DELETE"])
            )


__all__ = [
    "McpGateway",
    "VerifiedMcpContext",
    "BU_TO_MCP_SCOPE",
    "MCP_SCOPE_TO_BU",
    "execute_pep_guarded_preview",
]
