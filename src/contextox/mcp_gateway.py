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

from contextox.adapters.base import AdapterSecurityError
from contextox.adapters.duckdb_local import DuckDbLocalAdapter
from contextox.cleansing import (
    compile_silver_views,
    detect_cross_bu_de_conflicts,
    inspect_physical_anomalies,
    propose_cleansing_plan,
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
    PolicyEngine,
    PolicyTokenError,
    _CANONICAL_TABLE_POLICY,
)
from contextox.runtime import EventBroker
from contextox.store import GovernanceStore, StoreError


_BU_LABEL_ZH: dict[str, str] = {
    "fin_bu": "财务部",
    "ecom_bu": "电商部",
    "federation_mediator": "跨部门总控",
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
            "请切换至归属部门视角查看，或进入第 3 步查看清洗脱敏后的聚合视图。"
        )
    if reason_code == "mediator_raw_table_forbidden":
        return (
            f"权限网关已拦截（403）：【跨部门总控】禁止直接读取各部门原始私密表 `{table_name}`（{tier_zh}）。"
            "请切换至归属部门查看原始数据，或进入第 3 步预览清洗聚合视图。"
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
) -> tuple[SourcePreviewResponse | None, PreviewDeniedResponse | None]:
    """Authoritative Python PEP-enforced real sample preview shared by REST API and MCP Gateway."""
    bounded_limit = max(1, min(int(limit), 20))
    store.get_workspace(workspace_id)
    eff_token = token or policy.mint_token(
        workspace_id=workspace_id,
        bu_id=actor_bu,
        actor_role=actor_role or f"{actor_bu}_preview_viewer",
    )

    upload = store.get_uploaded_file(workspace_id, table_name)
    src_meta = store.get_source_table(workspace_id, table_name)

    resolved_owner: str = "unknown"
    resolved_tier: AccessTier = "PRIVATE_NEVER_CROSS"
    if upload is not None:
        resolved_owner = upload.bu_id
        resolved_tier = upload.access_tier
    elif src_meta is not None:
        resolved_owner = str(src_meta.get("bu_id") or "unknown")
        resolved_tier = src_meta["access_tier"]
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
    ) -> None:
        self.store = store
        self.policy = policy
        self.events = events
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
        check_spoof = self._check_spoofed_param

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
            return {
                "ok": True,
                "audit_receipt_id": auth.receipt.receipt_id,
                "report": report.model_dump(),
            }

        @server.tool(
            name="gov_submit_dual_bu_decision_card",
            description="Submit or inspect frozen Dual-BU adjudication decision cards for a Mission (never self-approves).",
        )
        def gov_submit_dual_bu_decision_card(
            mission_id: str,
            proposal_id: str | None = None,
        ) -> dict[str, Any]:
            ctx = _require_context()
            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="gov_submit_dual_bu_decision_card",
                target_resource=f"mission:{mission_id}",
                requested_tier="SHARED_CONTRACT",
                raw_row_access=False,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return {"ok": False, "blocked": True, "reason_code": auth.reason_code, "audit_receipt_id": auth.receipt.receipt_id}

            try:
                mission = store.get_mission(ws_id, mission_id)
            except StoreError as exc:
                return {"ok": False, "error": exc.code, "message": exc.message}

            cards = mission.adjudications
            if proposal_id is not None:
                cards = [c for c in cards if c.proposal_id == proposal_id]
            return {
                "ok": True,
                "audit_receipt_id": auth.receipt.receipt_id,
                "mission_status": mission.status,
                "adjudications": [c.model_dump() for c in cards],
            }

        @server.tool(
            name="gov_list_approved_contracts",
            description="List all Dual-BU approved SemanticContractVersion records in the verified workspace.",
        )
        def gov_list_approved_contracts() -> dict[str, Any]:
            ctx = _require_context()
            ws_id = ctx.payload.workspace_id
            bu_id = ctx.payload.bu_id
            auth = policy.authorize(
                token=ctx.raw_token,
                tool_name="gov_list_approved_contracts",
                target_resource="semantic_contracts",
                requested_tier="SHARED_CONTRACT",
                raw_row_access=False,
                expected_bu_id=bu_id,
                expected_workspace_id=ws_id,
            )
            if not auth.allowed:
                return {"ok": False, "blocked": True, "reason_code": auth.reason_code, "audit_receipt_id": auth.receipt.receipt_id}

            contracts = store.list_contracts(ws_id)
            return {
                "ok": True,
                "audit_receipt_id": auth.receipt.receipt_id,
                "contracts": [c.model_dump() for c in contracts],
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
            description="查询当前工作区的 6 步知识库构建进度、已上传文件、只读数据库连接、JSON 字段草案及双边确认/终审状态。",
        )
        def kb_get_pipeline_status(
            requested_workspace_id: str | None = None,
        ) -> dict[str, Any]:
            ctx = _require_context()
            spoof = check_spoof(
                ctx,
                "kb_get_pipeline_status",
                requested_workspace_id=requested_workspace_id,
            )
            if spoof is not None:
                return spoof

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
                return {
                    "ok": False,
                    "blocked": True,
                    "http_status": auth.http_status,
                    "reason_code": auth.reason_code,
                    "audit_receipt_id": auth.receipt.receipt_id,
                }
            pipeline = store.get_kb_pipeline_state(ws_id)
            return {
                "ok": True,
                "verified_bu_id": bu_id,
                "audit_receipt_id": auth.receipt.receipt_id,
                "pipeline": pipeline.model_dump(),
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
                return {
                    "ok": False,
                    "blocked": True,
                    "http_status": 403,
                    **denied.model_dump(),
                }
            assert preview is not None
            return {
                "ok": True,
                "audit_receipt_id": preview.receipt_id,
                "preview": preview.model_dump(),
            }

        @server.tool(
            name="kb_propose_json_schema",
            description="设计或更新企业知识库第 4 步可编辑 JSON 字段草案（仅生成/修订草案并同步至工作台，绝不替代财务/电商双边确认或高权限终审入库）。",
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

            return {
                "ok": True,
                "audit_receipt_id": auth.receipt.receipt_id,
                "schema_draft": updated.model_dump(),
                "next_step_zh": (
                    "知识库 JSON 字段草案已同步至右侧工作台第 4 步。"
                    "请核对勾选字段与口径公式后点击「保存并推送给业务确认」，"
                    "由财务部与电商部双边确认后再经高权限终审正式入库。"
                ),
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
