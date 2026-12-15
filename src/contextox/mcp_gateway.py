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
    BU_TO_MCP_SCOPE,
    BuId,
    ErrorResponse,
    MCP_SCOPE_TO_BU,
    McpBuScope,
)
from contextox.policy import (
    CapabilityTokenPayload,
    PolicyEngine,
    PolicyTokenError,
)
from contextox.runtime import EventBroker
from contextox.store import GovernanceStore, StoreError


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


__all__ = ["McpGateway", "VerifiedMcpContext", "BU_TO_MCP_SCOPE", "MCP_SCOPE_TO_BU"]
