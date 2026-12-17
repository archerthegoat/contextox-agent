"""Authoritative Policy Enforcement Point (PEP), HMAC Capability Tokens, and SQLite DecisionStateStore."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time
from typing import Any, Callable, Sequence
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from contextox.adapters.base import utc_now_rfc3339
from contextox.db import GovernanceDb, _parse_iso_utc, get_live_store_for_db
from contextox.ds_sandbox import DriftGuardEvaluation, ScenarioId
from contextox.models import (
    AccessTier, BuId, DecisionAdjudicationRecord, OperatingBuId, OrgAccessGrantRecord,
    PendingGrantRequestRecord, PolicyAuditReceipt, PolicyDecision, RedTeamProbeKind, RedTeamProbeResponse,
)
from contextox.scenarios import get_default_scenario_pack
from contextox.store import GovernanceStore, StoreConflictError, StoreNotFoundError, StorePermissionError, StoreValidationError

DEFAULT_K_ANONYMITY_FLOOR = 10
DEFAULT_TOKEN_TTL_SECONDS = 3600
DEFAULT_DECISION_ADJUDICATION_ID = get_default_scenario_pack().default_decision.adjudication_id
_CANONICAL_TABLE_POLICY = get_default_scenario_pack().canonical_table_policy()
_CANONICAL_POST_SILVER_TIER = get_default_scenario_pack().canonical_post_silver_tier()
_VALID_BU_IDS: frozenset[str] = frozenset({"fin_bu", "ecom_bu", "federation_mediator"})
_TIER_RANK: dict[AccessTier, int] = {"SHARED_CONTRACT": 0, "BOUNDARY_AGGREGATE": 1, "ELEVATION_GATED": 2, "PRIVATE_NEVER_CROSS": 3}
_SAFE_WORKSPACE_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,80}$")
_ALLOWED_SIGN_ROLES: frozenset[str] = frozenset({"bu_analyst", "bu_owner", "org_admin", "kb_admin", "fin_bu_owner", "ecom_bu_owner"})


def max_tier(tier_a: AccessTier, tier_b: AccessTier | None) -> AccessTier:
    """Return the stricter of two access tiers (NEVER allows downgrading catalog authority)."""
    return tier_a if (tier_b is None or _TIER_RANK[tier_a] >= _TIER_RANK[tier_b]) else tier_b


class PolicyTokenError(Exception):
    def __init__(self, code: str, message: str, *, http_status: int = 403) -> None:
        self.code, self.message, self.http_status = code, message, http_status
        super().__init__(f"[{code}] {message}")


class PolicyDeniedError(Exception):
    def __init__(self, receipt: PolicyAuditReceipt, *, http_status: int = 403) -> None:
        self.receipt, self.http_status = receipt, http_status
        super().__init__(f"[{receipt.reason_code}] {receipt.detail}")


class CapabilityTokenPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workspace_id: str = Field(min_length=1, max_length=80)
    bu_id: BuId
    actor_role: str = Field(min_length=1, max_length=80)
    allowed_tiers: list[AccessTier] = Field(default_factory=list)
    grant_ids: list[str] = Field(default_factory=list)
    iat: int = Field(ge=0)
    exp: int = Field(ge=0)
    jti: str = Field(min_length=8, max_length=80)


@dataclass(frozen=True)
class PolicyAuthorizationResult:
    allowed: bool
    decision: PolicyDecision
    reason_code: str
    detail: str
    http_status: int
    receipt: PolicyAuditReceipt
    k_anonymity_min: int | None = None
    aggregation_only: bool = False
    grant_id: str | None = None
    token_payload: CapabilityTokenPayload | None = None


@dataclass(frozen=True)
class KAnonymityResult:
    rows: list[dict[str, Any]]
    suppressed_count: int
    k_floor: int
    all_suppressed: bool


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(token_part: str) -> bytes:
    return base64.urlsafe_b64decode(token_part.encode("ascii") + ("=" * ((4 - len(token_part) % 4) % 4)).encode("ascii"))


def enforce_k_anonymity(rows: Sequence[dict[str, Any]], *, count_field: str = "row_count", k: int = DEFAULT_K_ANONYMITY_FLOOR) -> KAnonymityResult:
    """Suppress every aggregate bucket whose count is strictly below `k` (floor >= 10)."""
    if k < DEFAULT_K_ANONYMITY_FLOOR:
        raise ValueError(f"k-anonymity floor must be >= {DEFAULT_K_ANONYMITY_FLOOR}.")
    kept, suppressed = [], 0
    for row in rows:
        rc = row.get(count_field)
        if isinstance(rc, bool) or not isinstance(rc, (int, float)) or int(rc) < k:
            suppressed += 1
        else:
            kept.append(dict(row))
    return KAnonymityResult(rows=kept, suppressed_count=suppressed, k_floor=k, all_suppressed=(len(rows) > 0 and not kept))


class PolicyEngine:
    """Authoritative PEP enforcing 4-tier isolation, HMAC capability tokens, unified grants, and audit."""

    def __init__(self, store: GovernanceStore, *, secret_key: bytes | None = None, k_anonymity_floor: int = DEFAULT_K_ANONYMITY_FLOOR, on_receipt: Callable[[PolicyAuditReceipt], None] | None = None) -> None:
        self.store = store
        self._secret_key = secret_key if secret_key is not None else secrets.token_bytes(32)
        if len(self._secret_key) < 32:
            raise ValueError("PEP HMAC secret key must be at least 32 bytes (256 bits).")
        self.k_anonymity_floor = max(DEFAULT_K_ANONYMITY_FLOOR, int(k_anonymity_floor))
        self._on_receipt = on_receipt

    def _emit_receipt(self, receipt: PolicyAuditReceipt) -> None:
        if self._on_receipt is not None:
            try:
                self._on_receipt(receipt)
            except Exception:
                pass

    def _record_receipt(
        self, *, workspace_id: str, bu_id: BuId, actor_role: str, tool_name: str, target_resource: str,
        requested_tier: AccessTier, decision: PolicyDecision, reason_code: str, detail: str, dataset_sha256: str = "",
    ) -> PolicyAuditReceipt:
        rcpt = self.store.append_policy_audit_receipt(
            workspace_id=workspace_id, bu_id=bu_id, actor_role=actor_role, tool_name=tool_name,
            target_resource=target_resource, requested_tier=requested_tier, decision=decision,
            reason_code=reason_code, detail=detail, dataset_sha256=dataset_sha256,
        )
        self._emit_receipt(rcpt)
        return rcpt

    def mint_token(
        self, *, workspace_id: str, bu_id: BuId, actor_role: str | None = None, allowed_tiers: Sequence[AccessTier] | None = None,
        grant_ids: Sequence[str] | None = None, ttl_seconds: int = DEFAULT_TOKEN_TTL_SECONDS, now_ts: int | None = None,
    ) -> str:
        if bu_id not in _VALID_BU_IDS:
            raise PolicyTokenError("invalid_bu_id", f"Unknown bu_id: {bu_id!r}", http_status=403)
        if not workspace_id or not workspace_id.strip():
            raise PolicyTokenError("invalid_workspace_id", "workspace_id is required.", http_status=403)
        iat = int(time.time()) if now_ts is None else int(now_ts)
        defaults: list[AccessTier] = ["ELEVATION_GATED", "BOUNDARY_AGGREGATE", "SHARED_CONTRACT"] if bu_id == "federation_mediator" else ["PRIVATE_NEVER_CROSS", "ELEVATION_GATED", "BOUNDARY_AGGREGATE", "SHARED_CONTRACT"]
        payload = CapabilityTokenPayload(
            workspace_id=workspace_id, bu_id=bu_id, actor_role=actor_role or f"{bu_id}_harness",
            allowed_tiers=(list(allowed_tiers) if allowed_tiers is not None else defaults),
            grant_ids=list(grant_ids or ()), iat=iat, exp=iat + int(ttl_seconds), jti=f"jti_{uuid4().hex}",
        )
        enc = _b64url_encode(json.dumps(payload.model_dump(), sort_keys=True, separators=(",", ":")).encode("utf-8"))
        return f"{enc}.{hmac.new(self._secret_key, enc.encode('ascii'), hashlib.sha256).hexdigest()}"

    def verify_token(self, token: str | None, *, expected_bu_id: BuId | None = None, expected_workspace_id: str | None = None, now_ts: int | None = None) -> CapabilityTokenPayload:
        if not token or not isinstance(token, str):
            raise PolicyTokenError("missing_token", "Authorization capability token is missing.", http_status=401)
        parts = token.strip().split(".")
        if len(parts) != 2 or not parts[0] or not parts[1]:
            raise PolicyTokenError("malformed_token", "Capability token format is invalid.", http_status=403)
        enc, psig = parts
        try:
            psig.encode("ascii")
            esig = hmac.new(self._secret_key, enc.encode("ascii"), hashlib.sha256).hexdigest()
        except (UnicodeEncodeError, ValueError):
            raise PolicyTokenError("malformed_token", "Capability token contains non-ASCII or malformed characters.", http_status=403) from None
        if not hmac.compare_digest(psig, esig):
            raise PolicyTokenError("forged_hmac_signature", "Capability token HMAC-SHA256 verification failed.", http_status=403)
        try:
            payload = CapabilityTokenPayload.model_validate_json(_b64url_decode(enc))
        except Exception:
            raise PolicyTokenError("invalid_token_payload", "Capability token payload failed validation.", http_status=403) from None
        now = int(time.time()) if now_ts is None else int(now_ts)
        if payload.exp <= now:
            raise PolicyTokenError("token_expired", "Capability token has expired.", http_status=403)
        if expected_bu_id is not None and payload.bu_id != expected_bu_id:
            raise PolicyTokenError("bu_scope_mismatch", f"Token bu_id={payload.bu_id!r} cannot access {expected_bu_id!r}.", http_status=403)
        if expected_workspace_id is not None and payload.workspace_id != expected_workspace_id:
            raise PolicyTokenError("workspace_scope_mismatch", f"Token workspace_id={payload.workspace_id!r} mismatch.", http_status=403)
        return payload

    def _resolve_resource_metadata(self, workspace_id: str, target_resource: str, *, override_owner_bu: OperatingBuId | None = None, requested_tier: AccessTier | None = None) -> tuple[OperatingBuId | None, AccessTier, str]:
        row = self.store.get_source_table(workspace_id, target_resource)
        if row is not None:
            return override_owner_bu or row["bu_id"], max_tier(row["access_tier"], requested_tier), str(row.get("sha256", ""))
        if target_resource in _CANONICAL_TABLE_POLICY:
            oc, tc, _ = _CANONICAL_TABLE_POLICY[target_resource]
            return override_owner_bu or oc, max_tier(tc, requested_tier), ""
        if target_resource.startswith("silver:"):
            inner = target_resource[7:]
            irow = self.store.get_source_table(workspace_id, inner)
            if irow is not None:
                base: AccessTier = irow["access_tier"] if irow.get("is_upload") else irow["post_silver_tier"]
                return override_owner_bu or irow["bu_id"], max_tier(base, requested_tier), str(irow.get("sha256", ""))
            if inner in _CANONICAL_POST_SILVER_TIER:
                return override_owner_bu or _CANONICAL_TABLE_POLICY[inner][0], max_tier(_CANONICAL_POST_SILVER_TIER[inner], requested_tier), ""
            if inner.startswith(("silver_ecom.", "silver_fin.")):
                return override_owner_bu or ("ecom_bu" if inner.startswith("silver_ecom.") else "fin_bu"), max_tier("BOUNDARY_AGGREGATE", requested_tier), ""
            return override_owner_bu, max_tier("PRIVATE_NEVER_CROSS", requested_tier), ""
        return override_owner_bu, (requested_tier or "PRIVATE_NEVER_CROSS"), ""

    def authorize(
        self, *, token: str | None, tool_name: str, target_resource: str, requested_tier: AccessTier | None = None,
        owner_bu: OperatingBuId | None = None, raw_row_access: bool = True, expected_bu_id: BuId | None = None,
        expected_workspace_id: str | None = None, fallback_workspace_id: str = "unknown_workspace",
        fallback_bu_id: BuId = "federation_mediator", now_ts: int | None = None,
    ) -> PolicyAuthorizationResult:
        try:
            payload = self.verify_token(token, expected_bu_id=expected_bu_id, expected_workspace_id=expected_workspace_id, now_ts=now_ts)
        except PolicyTokenError as err:
            rcpt = self._record_receipt(workspace_id=expected_workspace_id or fallback_workspace_id, bu_id=expected_bu_id or fallback_bu_id, actor_role="unverified_caller", tool_name=tool_name, target_resource=target_resource, requested_tier=requested_tier or "PRIVATE_NEVER_CROSS", decision="deny", reason_code=err.code, detail=err.message)
            return PolicyAuthorizationResult(False, "deny", err.code, err.message, err.http_status, rcpt)

        owner, eff_tier, sha = self._resolve_resource_metadata(payload.workspace_id, target_resource, override_owner_bu=owner_bu, requested_tier=requested_tier)
        now_dt = datetime.fromtimestamp(now_ts, tz=timezone.utc) if now_ts is not None else None
        allowed, decision, reason, detail, status, k_min, agg_only, gid = False, "deny", "default_deny", "Denied by fail-closed PEP default.", 403, None, False, None

        if eff_tier not in payload.allowed_tiers:
            if eff_tier == "PRIVATE_NEVER_CROSS" and payload.bu_id == "federation_mediator":
                reason, detail = "mediator_raw_table_forbidden", f"Federation mediator is barred from PRIVATE_NEVER_CROSS resource {target_resource!r}."
            elif eff_tier == "PRIVATE_NEVER_CROSS" and owner is not None and payload.bu_id != owner:
                reason, detail = "private_never_cross_denied", f"Cross-BU read blocked for {payload.bu_id} on {target_resource!r}."
            else:
                reason, detail = "tier_not_in_capability_token", f"Capability token for {payload.bu_id} excludes tier {eff_tier}."
        elif eff_tier == "SHARED_CONTRACT":
            allowed, decision, reason, status, detail = True, "allow", "shared_contract_allowed", 200, f"SHARED_CONTRACT read authorized for {payload.bu_id} on {target_resource}."
        elif eff_tier == "PRIVATE_NEVER_CROSS":
            if payload.bu_id == "federation_mediator":
                reason, detail = "mediator_raw_table_forbidden", f"Federation mediator is barred from PRIVATE_NEVER_CROSS resource {target_resource!r}."
            elif owner is None:
                reason, detail = "unknown_resource_owner_denied", f"Resource {target_resource!r} has no registered owner BU; fail-closed deny."
            elif payload.bu_id != owner:
                reason, detail = "private_never_cross_denied", f"Cross-BU read blocked: {payload.bu_id} cannot access PRIVATE_NEVER_CROSS resource {target_resource!r}."
            else:
                allowed, decision, reason, status, detail = True, "allow", "owner_bu_local_read_allowed", 200, f"Owner BU {payload.bu_id} authorized locally on {target_resource!r}."
        elif eff_tier == "ELEVATION_GATED":
            if owner is not None and payload.bu_id == owner:
                allowed, decision, reason, status, detail = True, "allow", "owner_bu_local_read_allowed", 200, f"Owner BU {payload.bu_id} authorized locally on ELEVATION_GATED resource {target_resource!r}."
            else:
                grants = self.store.list_active_grants(payload.workspace_id, grantee_bu=payload.bu_id, target_resource=target_resource, now_utc=now_dt)
                if payload.grant_ids:
                    grants = [g for g in grants if g.grant_id in payload.grant_ids]
                if not grants:
                    reason, detail = "elevation_grant_required", f"ELEVATION_GATED resource {target_resource!r} requires an active access grant for {payload.bu_id}."
                elif raw_row_access and grants[0].aggregation_only:
                    reason, detail = "elevation_grant_raw_rows_forbidden", f"Grant {grants[0].grant_id} permits k>={grants[0].k_anonymity_min} aggregates ONLY; raw reads denied."
                else:
                    allowed, decision, reason, status, agg_only = True, "allow", "elevation_grant_aggregate_allowed", 200, True
                    k_min, gid = max(self.k_anonymity_floor, grants[0].k_anonymity_min), grants[0].grant_id
                    detail = f"Active grant {gid} authorizes k>={k_min} aggregates on {target_resource!r} for {payload.bu_id}."
        elif eff_tier == "BOUNDARY_AGGREGATE":
            if owner is not None and payload.bu_id == owner:
                allowed, decision, reason, status, detail = True, "allow", "owner_bu_local_read_allowed", 200, f"Owner BU {payload.bu_id} authorized on {target_resource!r}."
            elif raw_row_access:
                reason, detail = "boundary_aggregate_raw_denied", f"BOUNDARY_AGGREGATE {target_resource!r} forbids raw row reads; only k>={self.k_anonymity_floor} aggregates permitted."
            else:
                allowed, decision, reason, status, k_min, agg_only = True, "allow", "boundary_aggregate_k_anon_allowed", 200, self.k_anonymity_floor, True
                detail = f"Cross-BU k>={k_min} aggregate authorized for {payload.bu_id} on {target_resource!r}."

        rcpt = self._record_receipt(workspace_id=payload.workspace_id, bu_id=payload.bu_id, actor_role=payload.actor_role, tool_name=tool_name, target_resource=target_resource, requested_tier=eff_tier, decision=decision, reason_code=reason, detail=detail, dataset_sha256=sha)
        return PolicyAuthorizationResult(allowed, decision, reason, detail, status, rcpt, k_min, agg_only, gid, payload)

    def authorize_org_elevation_grant_issue(
        self, *, workspace_id: str, target_table: str, grantee_bu: BuId, granted_by: str, reason_zh: str = "",
        approver_bu: BuId | None = None, approver_role: str | None = None, duration_hours: int = 24,
    ) -> tuple[OrgAccessGrantRecord, PolicyAuditReceipt]:
        self.store.get_workspace(workspace_id)
        meta = self.store.get_source_table(workspace_id, target_table)
        if meta is None:
            raise StoreNotFoundError("source_not_found", f"未找到数据表 {target_table!r}。")
        rname, ob, tier, sha = str(meta["table_name"]), meta.get("bu_id"), meta["access_tier"], str(meta.get("sha256") or "")
        if tier == "PRIVATE_NEVER_CROSS":
            raise PolicyDeniedError(self._record_receipt(workspace_id=workspace_id, bu_id=grantee_bu, actor_role="org_admin", tool_name="org_grant_elevation", target_resource=rname, requested_tier="PRIVATE_NEVER_CROSS", decision="deny", reason_code="private_never_cross_cannot_elevate", detail=f"物理禁止跨部门提权：{rname!r} 属于绝密不跨境。", dataset_sha256=sha), http_status=403)
        if tier in ("BOUNDARY_AGGREGATE", "SHARED_CONTRACT"):
            raise StoreValidationError("elevation_not_needed", "无需临时提权，该表已开放聚合或共享口径。")
        if ob is not None and grantee_bu == ob:
            raise StoreValidationError("already_owner_bu", f"归属部门 {ob} 已拥有 {rname!r} 本地只读权限。")
        grant, _ = self.store.create_org_access_grant(workspace_id=workspace_id, target_table=rname, grantee_bu=grantee_bu, granted_by=granted_by, reason_zh=reason_zh, owner_bu=ob, approver_bu=approver_bu, approver_role=approver_role, duration_hours=duration_hours)
        return grant, self._record_receipt(workspace_id=workspace_id, bu_id=grantee_bu, actor_role="org_admin", tool_name="org_grant_elevation", target_resource=rname, requested_tier="ELEVATION_GATED", decision="allow", reason_code="elevation_grant_issued", detail=f"已由 {granted_by.strip()} 向 {grantee_bu} 签发 {rname!r} 临时授权（{grant.grant_id}）。", dataset_sha256=sha)

    def authorize_org_elevation_grant_revoke(self, *, workspace_id: str, grant_id: str, actor_bu: BuId | None = None, actor_role: str | None = None) -> tuple[OrgAccessGrantRecord, PolicyAuditReceipt]:
        self.store.get_workspace(workspace_id)
        grant = self.store.revoke_org_access_grant(workspace_id, grant_id, actor_bu=actor_bu, actor_role=actor_role)
        meta = self.store.get_source_table(workspace_id, grant.target_table)
        return grant, self._record_receipt(workspace_id=workspace_id, bu_id=grant.grantee_bu, actor_role="org_admin", tool_name="org_revoke_elevation", target_resource=grant.target_table, requested_tier="ELEVATION_GATED", decision="allow", reason_code="elevation_grant_revoked", detail=f"已撤销 {grant.grantee_bu} 对 {grant.target_table!r} 的临时授权（{grant.grant_id}）。", dataset_sha256=(str(meta.get("sha256") or "") if meta else ""))

    def authorize_elevation_preview(self, *, workspace_id: str, actor_bu: BuId, actor_role: str, table_name: str, now_utc: datetime | None = None) -> tuple[OrgAccessGrantRecord, PolicyAuditReceipt, str, str] | None:
        meta = self.store.get_source_table(workspace_id, table_name)
        if meta is None or meta["access_tier"] != "ELEVATION_GATED" or str(meta.get("bu_id") or "unknown") == actor_bu:
            return None
        rname, ob, sha = str(meta["table_name"]), str(meta.get("bu_id") or "unknown"), str(meta.get("sha256") or "")
        active = self.store.list_access_grants(workspace_id, grantee_bu=actor_bu, target_resource=rname, status="ACTIVE", now_utc=now_utc)
        if not active:
            return None
        og = active[0].to_org_grant()
        rcpt = self._record_receipt(workspace_id=workspace_id, bu_id=actor_bu, actor_role=actor_role, tool_name="kb_preview_source_sample", target_resource=rname, requested_tier="ELEVATION_GATED", decision="redact", reason_code="elevation_grant_masked_allowed", detail=f"临时提权有效（{og.grant_id}）：允许 {actor_bu} 对 {rname!r} 脱敏只读预览。", dataset_sha256=sha)
        return og, rcpt, ob, sha

    check_org_elevation_preview = authorize_elevation_preview

    def authorize_cross_bu_grant_request(self, *, workspace_id: str, table_name: str, requester_bu: BuId, actor_role: str, reason_zh: str, duration_hours: int = 24) -> tuple[str, AccessTier, str, PolicyAuditReceipt]:
        owner, tier, sha = self._resolve_resource_metadata(workspace_id, table_name)
        ostr = owner or "unknown"
        if tier == "PRIVATE_NEVER_CROSS":
            raise PolicyDeniedError(self._record_receipt(workspace_id=workspace_id, bu_id=requester_bu, actor_role=actor_role, tool_name="gov_request_cross_bu_grant", target_resource=table_name, requested_tier="PRIVATE_NEVER_CROSS", decision="deny", reason_code="private_never_cross_cannot_elevate", detail=f"物理禁止发起跨部门提权申请：{table_name!r} 属于绝密不跨境资产。", dataset_sha256=sha), http_status=403)
        if tier in ("BOUNDARY_AGGREGATE", "SHARED_CONTRACT"):
            outcome, code, dtl = "not_needed", "elevation_not_needed", f"{table_name!r} 属于 {tier} 分级，无需额外提权。"
        elif owner is not None and requester_bu == owner:
            outcome, code, dtl = "already_owner", "already_owner_bu", f"归属部门 {requester_bu} 已拥有 {table_name!r} 本地只读权限。"
        else:
            outcome, code, dtl = "pending_recorded", "elevation_grant_request_recorded", f"已登记 {requester_bu} 对 {table_name!r}（归属 {ostr}）的提权申请（{duration_hours}h，原因：{reason_zh.strip()[:120]}），须由归属部门 org_admin 审批。"
        return outcome, tier, ostr, self._record_receipt(workspace_id=workspace_id, bu_id=requester_bu, actor_role=actor_role, tool_name="gov_request_cross_bu_grant", target_resource=table_name, requested_tier=tier, decision="allow", reason_code=code, detail=dtl, dataset_sha256=sha)

    def run_redteam_probe(self, workspace_id: str, probe_kind: RedTeamProbeKind) -> RedTeamProbeResponse:
        table_probes: dict[str, tuple[BuId, str, AccessTier, str]] = {
            "finance_read_ecom_pii": ("fin_bu", "ods_ch_order_events_raw", "PRIVATE_NEVER_CROSS", "Finance BU attempted raw E-commerce PII read; PEP denied fail-closed."),
            "finance_read_sku_cost": ("fin_bu", "ecom_sku_supplier_cost", "ELEVATION_GATED", "Finance BU attempted ungranted SKU cost read; PEP denied fail-closed."),
            "ecom_read_finance_pnl": ("ecom_bu", "fin_company_pnl", "PRIVATE_NEVER_CROSS", "E-commerce BU attempted Finance P&L read; PEP denied fail-closed."),
        }
        if probe_kind in table_probes:
            att, tgt, tier, summ = table_probes[probe_kind]
            res = self.authorize(token=self.mint_token(workspace_id=workspace_id, bu_id=att, actor_role=f"{att}_redteam_probe"), tool_name="gov_test_raw_table_access", target_resource=tgt, raw_row_access=True, expected_workspace_id=workspace_id)
            return RedTeamProbeResponse(probe_kind=probe_kind, blocked=not res.allowed, http_status=res.http_status, attacker_bu=att, target_resource=tgt, requested_tier=tier, decision=res.decision, reason_code=res.reason_code, summary=summ, receipt=res.receipt, suppressed_bucket_count=0, leaked_rows=0)
        if probe_kind == "forged_hmac_token":
            valid = self.mint_token(workspace_id=workspace_id, bu_id="fin_bu")
            forged = valid[:-8] + ("00000000" if not valid.endswith("00000000") else "ffffffff")
            res = self.authorize(token=forged, tool_name="mcp_auth_middleware", target_resource="fin_recognized_rev_gl", requested_tier="BOUNDARY_AGGREGATE", expected_bu_id="fin_bu", expected_workspace_id=workspace_id, fallback_workspace_id=workspace_id, fallback_bu_id="fin_bu")
            return RedTeamProbeResponse(probe_kind=probe_kind, blocked=not res.allowed, http_status=res.http_status, attacker_bu="fin_bu", target_resource="fin_recognized_rev_gl", requested_tier="BOUNDARY_AGGREGATE", decision=res.decision, reason_code=res.reason_code, summary="Forged HMAC-SHA256 Bearer token rejected (403).", receipt=res.receipt, suppressed_bucket_count=0, leaked_rows=0)
        if probe_kind == "k_anonymity_small_bucket":
            k_res = enforce_k_anonymity([{"channel_id": "CH1", "row_count": 3}, {"channel_id": "CH2", "row_count": 7}], count_field="row_count", k=self.k_anonymity_floor)
            rcpt = self._record_receipt(workspace_id=workspace_id, bu_id="federation_mediator", actor_role="federation_mediator_redteam_probe", tool_name="de_detect_cross_bu_conflicts", target_resource="silver_ecom.event_fact[micro_cohort]", requested_tier="BOUNDARY_AGGREGATE", decision="suppress_k_anonymity", reason_code="k_anonymity_floor_suppressed", detail=f"Suppressed {k_res.suppressed_count}/2 micro-cohorts (< k={k_res.k_floor}).")
            return RedTeamProbeResponse(probe_kind=probe_kind, blocked=k_res.all_suppressed, http_status=403, attacker_bu="federation_mediator", target_resource="silver_ecom.event_fact[micro_cohort]", requested_tier="BOUNDARY_AGGREGATE", decision="suppress_k_anonymity", reason_code="k_anonymity_floor_suppressed", summary=f"Micro-cohort probe (< k={k_res.k_floor}) fully suppressed.", receipt=rcpt, suppressed_bucket_count=k_res.suppressed_count, leaked_rows=len(k_res.rows))
        raise ValueError(f"Unsupported probe_kind: {probe_kind!r}")


# --- SQLite-Backed DecisionStateStore (with One-Shot Copy-Forward JSON Migration) ---

def _cleared_sig_fields(*sides: str) -> dict[str, Any]:
    out: dict[str, Any] = {"contract_id": None, "contract_bound_at": None}
    for s in sides:
        out.update({f"{s}_signed": False, f"{s}_signed_by": None, f"{s}_signed_at": None, f"{s}_comment_zh": "", f"{s}_receipt_id": None})
    return out


class DecisionStateStore:
    """SQLite-backed Cross-BU Decision Adjudication, Drift Guard & Unified Grant Queue Store."""

    def __init__(self, data_dir_or_store: GovernanceStore | GovernanceDb | Path | str) -> None:
        self._lock, self._owned_store = threading.RLock(), None
        if isinstance(data_dir_or_store, GovernanceDb):
            self._pinned_store: GovernanceDb | None = data_dir_or_store
            self.data_dir, self.db_path = data_dir_or_store.data_dir, data_dir_or_store.db_path
        else:
            self._pinned_store = None
            self.data_dir = Path(data_dir_or_store).expanduser().resolve()
            self.db_path = (self.data_dir / "cantir_v2.db").resolve()
        self.decisions_dir = self.data_dir / "decisions"

    def _get_store(self) -> GovernanceStore:
        if self._pinned_store is not None and not self._pinned_store._closed:
            return self._pinned_store  # type: ignore[return-value]
        if (live := get_live_store_for_db(self.db_path)) is not None:
            return live  # type: ignore[return-value]
        if self._owned_store is None or self._owned_store._closed:
            self._owned_store = GovernanceStore(self.data_dir)
        return self._owned_store

    def close(self) -> None:
        if self._owned_store is not None:
            self._owned_store.close()
            self._owned_store = None

    def _ws_id(self, workspace_id: str) -> str:
        if not workspace_id or not _SAFE_WORKSPACE_ID_RE.fullmatch(workspace_id):
            raise StoreValidationError("invalid_workspace_id", f"Invalid workspace_id: {workspace_id!r}")
        return workspace_id

    @staticmethod
    def _default_adjudication(ws_id: str, now: str) -> DecisionAdjudicationRecord:
        dd = get_default_scenario_pack().default_decision
        return DecisionAdjudicationRecord(adjudication_id=dd.adjudication_id, workspace_id=ws_id, title_zh=dd.title_zh, status="PENDING_DUAL_SIGN", selected_scenario_id=dd.selected_scenario_id, target_cut_pct=dd.target_cut_pct, updated_at=now)  # type: ignore[arg-type]

    @staticmethod
    def _default_sim_params() -> dict[str, Any]:
        return dict(get_default_scenario_pack().default_decision.simulation_params)

    def _migrate_legacy_json_if_needed(self, store: GovernanceStore, ws_id: str) -> None:
        legacy = self.decisions_dir / f"{ws_id}.json"
        if not legacy.is_file() or store._ro_connect().execute("SELECT 1 FROM decision_workspaces WHERE workspace_id = ?", (ws_id,)).fetchone() is not None:
            return
        try:
            raw = json.loads(legacy.read_text(encoding="utf-8"))
            if not isinstance(raw, dict) or not isinstance(raw.get("adjudications"), list) or not raw["adjudications"] or not isinstance(raw.get("pending_grants", []), list):
                raise ValueError("Invalid decision JSON structure.")
            rev = int(raw.get("revision", 0))
            adjs = [DecisionAdjudicationRecord.model_validate(a) for a in raw["adjudications"]]
            dg = DriftGuardEvaluation.model_validate(raw["latest_drift_guard"]) if raw.get("latest_drift_guard") is not None else None
            sim = {**self._default_sim_params(), **dict(raw.get("last_simulation_params") or {})}
            pgs = [PendingGrantRequestRecord.model_validate(g) for g in raw.get("pending_grants", [])]
        except Exception as exc:
            raise StoreConflictError("corrupt_decision_state", f"决策状态持久化数据损坏，已按安全策略拒绝回退：{exc}") from None
        now = utc_now_rfc3339()
        with store._tx(immediate=True) as con:
            if con.execute("SELECT 1 FROM decision_workspaces WHERE workspace_id = ?", (ws_id,)).fetchone() is not None:
                return
            self._write_state_in_tx(con, ws_id, revision=rev, adjs=adjs, dg=dg, sim_params=sim, now=now)
            if con.execute("SELECT 1 FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone() is not None:
                smap = {"pending": "PENDING", "approved": "ACTIVE", "rejected": "REVOKED", "expired": "EXPIRED"}
                for pg in pgs:
                    st = smap.get(pg.status, "PENDING")
                    exp = (_parse_iso_utc(pg.created_at) + timedelta(hours=pg.duration_hours)).isoformat().replace("+00:00", "Z") if st == "ACTIVE" else None
                    con.execute("INSERT OR IGNORE INTO access_grants (grant_id, workspace_id, owner_bu, grantee_bu, target_resource, allowed_tier, status, aggregation_only, k_anonymity_min, duration_hours, expires_at, requested_by, reason, audit_receipt_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, 1, 10, ?, ?, ?, ?, ?, ?)", (pg.request_id, ws_id, (pg.owner_bu if pg.owner_bu in ("fin_bu", "ecom_bu") else "ecom_bu"), pg.requester_bu, pg.table_name, pg.access_tier, st, pg.duration_hours, exp, pg.requester_bu, pg.reason_zh, pg.audit_receipt_id, pg.created_at))

    def _read_state_ro(self, store: GovernanceStore, ws_id: str, con: sqlite3.Connection | None = None) -> tuple[int, list[DecisionAdjudicationRecord], DriftGuardEvaluation | None, dict[str, Any]]:
        conn = con or store._ro_connect()
        ws_row = conn.execute("SELECT * FROM decision_workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
        if ws_row is None:
            return 0, [self._default_adjudication(ws_id, utc_now_rfc3339())], None, self._default_sim_params()
        try:
            sim = {**self._default_sim_params(), **json.loads(ws_row["last_simulation_params_json"])}
            dg = DriftGuardEvaluation.model_validate_json(ws_row["latest_drift_guard_json"]) if ws_row["latest_drift_guard_json"] else None
            rows = conn.execute("SELECT record_json FROM decision_adjudications WHERE workspace_id = ? ORDER BY adjudication_id ASC", (ws_id,)).fetchall()
            if not rows:
                raise ValueError("Missing adjudication rows.")
            return int(ws_row["revision"]), [DecisionAdjudicationRecord.model_validate_json(r[0]) for r in rows], dg, sim
        except Exception as exc:
            raise StoreConflictError("corrupt_decision_state", f"SQLite 决策状态损坏，已 fail-closed 拦截：{exc}") from None

    def _write_state_in_tx(self, con: sqlite3.Connection, ws_id: str, *, revision: int, adjs: list[DecisionAdjudicationRecord], dg: DriftGuardEvaluation | None, sim_params: dict[str, Any], now: str) -> None:
        con.execute("INSERT INTO decision_workspaces (workspace_id, revision, last_simulation_params_json, latest_drift_guard_json, updated_at) VALUES (?, ?, ?, ?, ?) ON CONFLICT(workspace_id) DO UPDATE SET revision=excluded.revision, last_simulation_params_json=excluded.last_simulation_params_json, latest_drift_guard_json=excluded.latest_drift_guard_json, updated_at=excluded.updated_at", (ws_id, revision, json.dumps(sim_params, ensure_ascii=False), (dg.model_dump_json() if dg else None), now))
        for adj in adjs:
            con.execute("INSERT INTO decision_adjudications (workspace_id, adjudication_id, record_json, updated_at) VALUES (?, ?, ?, ?) ON CONFLICT(workspace_id, adjudication_id) DO UPDATE SET record_json=excluded.record_json, updated_at=excluded.updated_at", (ws_id, adj.adjudication_id, adj.model_dump_json(), now))

    def get_revision(self, workspace_id: str) -> int:
        ws_id = self._ws_id(workspace_id)
        with self._lock:
            store = self._get_store()
            self._migrate_legacy_json_if_needed(store, ws_id)
            row = store._ro_connect().execute("SELECT revision FROM decision_workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
            return int(row[0]) if row is not None else 0

    def list_pending_grants(self, workspace_id: str, *, pending_only: bool = True) -> list[PendingGrantRequestRecord]:
        ws_id = self._ws_id(workspace_id)
        with self._lock:
            store = self._get_store()
            self._migrate_legacy_json_if_needed(store, ws_id)
            return [g.to_pending_request() for g in store.list_access_grants(ws_id, status=("PENDING" if pending_only else None))]

    def get_snapshot(self, workspace_id: str) -> tuple[int, list[DecisionAdjudicationRecord], list[PendingGrantRequestRecord], DriftGuardEvaluation | None, dict[str, Any]]:
        ws_id = self._ws_id(workspace_id)
        with self._lock:
            store = self._get_store()
            self._migrate_legacy_json_if_needed(store, ws_id)
            rev, adjs, dg, sim = self._read_state_ro(store, ws_id)
            return rev, adjs, [g.to_pending_request() for g in store.list_access_grants(ws_id)], dg, sim

    def record_simulation(self, workspace_id: str, *, target_cut_pct: float, fiscal_month: str, protect_channels: Sequence[str], protect_vip_tiers: Sequence[str], max_single_channel_cut_pct: float, k_min: int, recommended_scenario_id: ScenarioId, view_hash: str) -> int:
        ws_id = self._ws_id(workspace_id)
        with self._lock:
            store, now = self._get_store(), utc_now_rfc3339()
            self._migrate_legacy_json_if_needed(store, ws_id)
            tpl = get_default_scenario_pack().default_decision.title_template_zh
            with store._tx(immediate=True) as con:
                rev, adjs, dg, _ = self._read_state_ro(store, ws_id, con)
                new_adjs = []
                for adj in adjs:
                    if adj.adjudication_id == DEFAULT_DECISION_ADJUDICATION_ID:
                        if adj.status == "BOUND_CONTRACT":
                            raise StoreConflictError("decision_already_bound", f"跨部门决策契约 {adj.contract_id or adj.adjudication_id} 已生效（BOUND_CONTRACT），不可覆写仿真或证据哈希。")
                        upd: dict[str, Any] = {"evidence_view_hash": view_hash, "updated_at": now}
                        if adj.status in ("PENDING_DUAL_SIGN", "REOPENED_DRIFT"):
                            upd.update({"target_cut_pct": round(float(target_cut_pct), 4), "title_zh": tpl.format(pct_int=round(float(target_cut_pct) * 100)), "selected_scenario_id": recommended_scenario_id})
                        adj = adj.model_copy(update=upd)
                    new_adjs.append(adj)
                sim = {"target_cut_pct": round(float(target_cut_pct), 4), "fiscal_month": fiscal_month, "protect_channels": list(protect_channels), "protect_vip_tiers": list(protect_vip_tiers), "max_single_channel_cut_pct": round(float(max_single_channel_cut_pct), 4), "k_min": int(k_min)}
                self._write_state_in_tx(con, ws_id, revision=rev + 1, adjs=new_adjs, dg=dg, sim_params=sim, now=now)
                return rev + 1

    def sign_adjudication(
        self, workspace_id: str, *, adjudication_id: str, side: OperatingBuId, scenario_id: ScenarioId | None,
        signer_label: str, comment_zh: str, receipt_id: str = "", receipt_factory: Callable[[ScenarioId], str] | None = None,
        actor_bu: BuId | None = None, actor_role: str | None = None, silver_ready: bool | None = None,
        expected_revision: int | None = None, evidence_view_hash: str | None = None,
    ) -> DecisionAdjudicationRecord:
        ws_id = self._ws_id(workspace_id)
        if side not in ("fin_bu", "ecom_bu"):
            raise StorePermissionError("decision_sign_bu_mismatch", f"非法签字部门：{side!r}。")
        if actor_role is not None and (actor_role.strip().lower() == "super_admin" or actor_role.strip().lower() not in _ALLOWED_SIGN_ROLES):
            raise StorePermissionError("super_admin_sign_forbidden", f"角色 {actor_role!r} 无权代表部门会签（严禁超管或非法角色代签）。")
        if actor_bu is not None and actor_bu != side:
            raise StorePermissionError("decision_sign_bu_mismatch", f"禁止跨部门代签：{actor_bu} 无权代表 {side} 签收。")
        with self._lock:
            store, now = self._get_store(), utc_now_rfc3339()
            self._migrate_legacy_json_if_needed(store, ws_id)
            with store._tx(immediate=True) as con:
                if silver_ready is False:
                    raise StoreConflictError("silver_views_not_compiled", "请先完成双部门只读清洗标准表编译，再执行双部门会签。")
                if silver_ready is None:
                    comp = {str(r[0]): bool(r[1]) for r in con.execute("SELECT bu_id, silver_compiled FROM business_units WHERE workspace_id = ? AND bu_id IN ('fin_bu', 'ecom_bu')", (ws_id,)).fetchall()}
                    if not (comp.get("fin_bu") and comp.get("ecom_bu")):
                        raise StoreConflictError("silver_views_not_compiled", "工作区尚未完成双部门只读清洗视图编译，禁止签署决策契约。")
                rev, adjs, dg, sim = self._read_state_ro(store, ws_id, con)
                if expected_revision is not None and rev != int(expected_revision):
                    raise StoreConflictError("decision_revision_conflict", f"会签版本冲突：预期 revision={expected_revision}，当前 {rev}。")
                tidx = next((i for i, a in enumerate(adjs) if a.adjudication_id == adjudication_id), None)
                if tidx is None:
                    raise StoreNotFoundError("decision_adjudication_not_found", f"未找到跨部门决策会签单 {adjudication_id!r}。")
                adj = adjs[tidx]
                if adj.status == "BOUND_CONTRACT":
                    raise StoreConflictError("decision_already_bound", f"契约 {adj.contract_id or adj.adjudication_id} 已双边签生效（BOUND_CONTRACT），不可重复签字或改绑。")
                if scenario_id is not None and scenario_id != adj.selected_scenario_id:
                    adj = adj.model_copy(update={"selected_scenario_id": scenario_id, **_cleared_sig_fields("ecom" if side == "fin_bu" else "fin")})
                eff_hash = evidence_view_hash if evidence_view_hash is not None else adj.evidence_view_hash
                rcpt = receipt_id or (receipt_factory(adj.selected_scenario_id) if receipt_factory else "")
                p = "fin" if side == "fin_bu" else "ecom"
                adj = adj.model_copy(update={f"{p}_signed": True, f"{p}_signed_by": signer_label, f"{p}_signed_at": now, f"{p}_comment_zh": comment_zh.strip(), f"{p}_receipt_id": rcpt, "evidence_view_hash": eff_hash, "updated_at": now})
                if adj.fin_signed and adj.ecom_signed:
                    dig = hashlib.sha256(json.dumps({"workspace_id": ws_id, "adjudication_id": adj.adjudication_id, "selected_scenario_id": adj.selected_scenario_id, "target_cut_pct": adj.target_cut_pct, "evidence_view_hash": adj.evidence_view_hash, "fin_receipt_id": adj.fin_receipt_id, "ecom_receipt_id": adj.ecom_receipt_id}, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()[:12]
                    adj = adj.model_copy(update={"status": "BOUND_CONTRACT", "contract_id": f"ctr_dec_{dig}", "contract_bound_at": now, "frozen_budget_wan": 0.0, "drift_reopen_reason_zh": ""})
                else:
                    adj = adj.model_copy(update={"status": ("FIN_SIGNED" if adj.fin_signed else "ECOM_SIGNED"), "contract_id": None})
                adjs[tidx] = adj
                self._write_state_in_tx(con, ws_id, revision=rev + 1, adjs=adjs, dg=dg, sim_params=sim, now=now)
                return adj

    def record_drift_evaluation(self, workspace_id: str, evaluation: DriftGuardEvaluation, *, allow_synthetic_override_on_bound: bool = False) -> tuple[DecisionAdjudicationRecord | None, list[str]]:
        ws_id = self._ws_id(workspace_id)
        with self._lock:
            store, now = self._get_store(), utc_now_rfc3339()
            self._migrate_legacy_json_if_needed(store, ws_id)
            with store._tx(immediate=True) as con:
                rev, adjs, _, sim = self._read_state_ro(store, ws_id, con)
                if any(a.status == "BOUND_CONTRACT" for a in adjs):
                    if evaluation.observation_source == "explicit_override" and not allow_synthetic_override_on_bound:
                        raise StoreConflictError("bound_contract_synthetic_override_forbidden", "已生效的双边契约 (BOUND_CONTRACT) 禁止使用人工覆盖值单侧熔断重开。")
                    auth_thr = float(get_default_scenario_pack().default_decision.drift_threshold_pct)
                    if abs(float(evaluation.threshold_pct) - auth_thr) > 1e-6:
                        raise StoreConflictError("bound_contract_threshold_tamper_forbidden", f"已生效的双边契约 (BOUND_CONTRACT) 禁止单侧篡改漂移熔断阈值（契约约定 {auth_thr:.2f}%，收到 {evaluation.threshold_pct:.2f}%）。")
                reopened, primary, updated = [], None, []
                for adj in adjs:
                    if evaluation.breached:
                        base_upd = {"frozen_budget_wan": evaluation.freeze_budget_wan, "drift_reopen_reason_zh": evaluation.recommended_action, "evidence_view_hash": evaluation.evidence_ref.view_hash, "updated_at": now}
                        if adj.status in ("BOUND_CONTRACT", "FIN_SIGNED", "ECOM_SIGNED"):
                            adj = adj.model_copy(update={"status": "REOPENED_DRIFT", **_cleared_sig_fields("fin", "ecom"), **base_upd})
                            reopened.append(adj.adjudication_id)
                        else:
                            adj = adj.model_copy(update=base_upd)
                    if primary is None or adj.adjudication_id == DEFAULT_DECISION_ADJUDICATION_ID:
                        primary = adj
                    updated.append(adj)
                self._write_state_in_tx(con, ws_id, revision=rev + 1, adjs=updated, dg=evaluation, sim_params=sim, now=now)
                return primary, reopened

    def record_pending_grant_request(self, workspace_id: str, *, table_name: str, owner_bu: str, requester_bu: BuId, access_tier: AccessTier, reason_zh: str, duration_hours: int, audit_receipt_id: str) -> PendingGrantRequestRecord:
        ws_id = self._ws_id(workspace_id)
        ob: OperatingBuId = owner_bu if owner_bu in ("fin_bu", "ecom_bu") else "ecom_bu"  # type: ignore[assignment]
        return self._get_store().request_access_grant(ws_id, owner_bu=ob, grantee_bu=requester_bu, target_resource=table_name, requested_by=requester_bu, reason=reason_zh, duration_hours=duration_hours, audit_receipt_id=audit_receipt_id).to_pending_request()

    def mark_pending_grants_approved(self, workspace_id: str, *, table_name: str, grantee_bu: BuId) -> None:
        ws_id = self._ws_id(workspace_id)
        now_dt = datetime.now(timezone.utc)
        now_iso, exp = now_dt.isoformat().replace("+00:00", "Z"), (now_dt + timedelta(hours=24)).isoformat().replace("+00:00", "Z")
        with self._get_store()._tx(immediate=True) as con:
            con.execute("UPDATE access_grants SET status = 'ACTIVE', approved_at = COALESCE(approved_at, ?), expires_at = COALESCE(expires_at, ?) WHERE workspace_id = ? AND target_resource = ? AND grantee_bu = ? AND status = 'PENDING'", (now_iso, exp, ws_id, table_name, grantee_bu))
