"""Authoritative Policy Enforcement Point (PEP) & Ephemeral HMAC-SHA256 Capability Tokens.

All access-control decisions live strictly in Python/SQLite/DuckDB outside the LLM prompt.
Every decision (allow, deny, redact, or k-anonymity suppression) records an immutable
`PolicyAuditReceipt` in SQLite BEFORE returning to the caller.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import hmac
import json
import secrets
import time
from typing import Any, Callable, Sequence
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from contextox.adapters.duckdb_local import DEFAULT_PII_OR_SECRET_COLUMNS
from contextox.models import (
    AccessTier,
    BuId,
    OperatingBuId,
    OrgAccessGrantRecord,
    PolicyAuditReceipt,
    PolicyDecision,
    RedTeamProbeKind,
    RedTeamProbeResponse,
)
from contextox.store import GovernanceStore, StoreNotFoundError, StoreValidationError

DEFAULT_K_ANONYMITY_FLOOR = 10
DEFAULT_TOKEN_TTL_SECONDS = 3600

# Canonical Demo v0.1 table ownership & access tiers fallback when a probe targets
# a logical table name (or alias such as `ecom_orders_raw` -> `ods_ch_order_events_raw`).
_CANONICAL_TABLE_POLICY: dict[str, tuple[OperatingBuId, AccessTier, tuple[str, ...]]] = {
    "ods_ch_order_events_raw": ("ecom_bu", "PRIVATE_NEVER_CROSS", ("user_phone", "user_address")),
    "ecom_orders_raw": ("ecom_bu", "PRIVATE_NEVER_CROSS", ("user_phone", "user_address")),
    "ods_erp_returns_clawbacks_raw": ("ecom_bu", "BOUNDARY_AGGREGATE", ()),
    "ods_ad_spend_daily_raw": (
        "ecom_bu",
        "PRIVATE_NEVER_CROSS",
        ("ad_account_secret_token", "internal_bid_strategy_note"),
    ),
    "ods_wms_logistics_cost_raw": ("ecom_bu", "BOUNDARY_AGGREGATE", ()),
    "ecom_sku_supplier_cost": (
        "ecom_bu",
        "ELEVATION_GATED",
        ("supplier_unit_cost_cny", "supplier_name_confidential"),
    ),
    "ecom_ad_creatives_bids": (
        "ecom_bu",
        "PRIVATE_NEVER_CROSS",
        ("bid_floor_cny", "creative_script", "kol_base_fee_contract", "agency_rebate_secret_pct"),
    ),
    "dim_channel_campaign_map_dirty": ("ecom_bu", "SHARED_CONTRACT", ()),
    "fin_accrued_mktg_ledger": ("fin_bu", "BOUNDARY_AGGREGATE", ()),
    "fin_recognized_rev_gl": ("fin_bu", "BOUNDARY_AGGREGATE", ()),
    "fin_company_pnl": (
        "fin_bu",
        "PRIVATE_NEVER_CROSS",
        ("cash_runway_months", "cfo_ebitda_floor_wan", "board_margin_mandate_note"),
    ),
    "fin_fixed_cost_payroll": (
        "fin_bu",
        "PRIVATE_NEVER_CROSS",
        ("hq_fixed_overhead_cny", "exec_payroll", "vendor_rebate_cny", "cost_center_secret_code"),
    ),
}

_VALID_BU_IDS: frozenset[str] = frozenset({"fin_bu", "ecom_bu", "federation_mediator"})


class PolicyTokenError(Exception):
    """Raised when an HMAC capability token is missing, malformed, forged, expired, or out of scope."""

    def __init__(self, code: str, message: str, *, http_status: int = 403) -> None:
        self.code = code
        self.message = message
        self.http_status = http_status
        super().__init__(f"[{code}] {message}")


class PolicyDeniedError(Exception):
    """Raised when the Authoritative PEP denies a resource or tool operation."""

    def __init__(self, receipt: PolicyAuditReceipt, *, http_status: int = 403) -> None:
        self.receipt = receipt
        self.http_status = http_status
        super().__init__(f"[{receipt.reason_code}] {receipt.detail}")


class CapabilityTokenPayload(BaseModel):
    """Signed capability token payload injected via child process env (never written to disk)."""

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
    """Outcome of a single Authoritative PEP check, always paired with an immutable receipt."""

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
    """Deterministic result of applying the k-anonymity suppression floor."""

    rows: list[dict[str, Any]]
    suppressed_count: int
    k_floor: int
    all_suppressed: bool


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(token_part: str) -> bytes:
    padding = "=" * ((4 - len(token_part) % 4) % 4)
    return base64.urlsafe_b64decode(token_part + padding)


def enforce_k_anonymity(
    rows: Sequence[dict[str, Any]],
    *,
    count_field: str = "row_count",
    k: int = DEFAULT_K_ANONYMITY_FLOOR,
) -> KAnonymityResult:
    """Suppress every aggregate bucket whose count is strictly below `k` (fail-closed on missing count)."""
    if k < 2:
        raise ValueError("k-anonymity floor must be >= 2.")
    kept: list[dict[str, Any]] = []
    suppressed = 0
    for row in rows:
        raw_count = row.get(count_field)
        if isinstance(raw_count, bool) or not isinstance(raw_count, (int, float)):
            suppressed += 1
            continue
        if int(raw_count) < k:
            suppressed += 1
            continue
        kept.append(dict(row))
    return KAnonymityResult(
        rows=kept,
        suppressed_count=suppressed,
        k_floor=k,
        all_suppressed=(len(rows) > 0 and len(kept) == 0),
    )


def strip_forbidden_columns(
    rows: Sequence[dict[str, Any]],
    *,
    extra_forbidden: Sequence[str] = (),
) -> tuple[list[dict[str, Any]], list[str]]:
    """Strip all PII/cost/confidential columns from result rows before crossing any boundary."""
    forbidden = set(DEFAULT_PII_OR_SECRET_COLUMNS) | set(extra_forbidden)
    stripped_seen: set[str] = set()
    cleaned: list[dict[str, Any]] = []
    for row in rows:
        out: dict[str, Any] = {}
        for key, value in row.items():
            if key in forbidden:
                stripped_seen.add(key)
                continue
            out[key] = value
        cleaned.append(out)
    return cleaned, sorted(stripped_seen)


class PolicyEngine:
    """Authoritative PEP enforcing 4-tier isolation, HMAC capability tokens, and immutable audit."""

    def __init__(
        self,
        store: GovernanceStore,
        *,
        secret_key: bytes | None = None,
        k_anonymity_floor: int = DEFAULT_K_ANONYMITY_FLOOR,
        on_receipt: Callable[[PolicyAuditReceipt], None] | None = None,
    ) -> None:
        self.store = store
        # Ephemeral per-process 256-bit HMAC key (never persisted to disk).
        self._secret_key = secret_key if secret_key is not None else secrets.token_bytes(32)
        if len(self._secret_key) < 32:
            raise ValueError("PEP HMAC secret key must be at least 32 bytes (256 bits).")
        self.k_anonymity_floor = k_anonymity_floor
        self._on_receipt = on_receipt

    def _emit_receipt(self, receipt: PolicyAuditReceipt) -> None:
        if self._on_receipt is None:
            return
        try:
            self._on_receipt(receipt)
        except Exception:
            # Never weaken or abort PEP authorization if an SSE listener fails.
            pass

    def mint_token(
        self,
        *,
        workspace_id: str,
        bu_id: BuId,
        actor_role: str | None = None,
        allowed_tiers: Sequence[AccessTier] | None = None,
        grant_ids: Sequence[str] | None = None,
        ttl_seconds: int = DEFAULT_TOKEN_TTL_SECONDS,
        now_ts: int | None = None,
    ) -> str:
        """Mint a process-ephemeral HMAC-SHA256 capability token for a `(workspace_id, bu_id)` scope."""
        if bu_id not in _VALID_BU_IDS:
            raise PolicyTokenError("invalid_bu_id", f"Unknown bu_id: {bu_id!r}", http_status=403)
        if not workspace_id or not workspace_id.strip():
            raise PolicyTokenError("invalid_workspace_id", "workspace_id is required.", http_status=403)

        issued_at = int(time.time()) if now_ts is None else int(now_ts)
        default_tiers: list[AccessTier]
        if bu_id == "federation_mediator":
            default_tiers = ["BOUNDARY_AGGREGATE", "SHARED_CONTRACT"]
        else:
            default_tiers = [
                "PRIVATE_NEVER_CROSS",
                "ELEVATION_GATED",
                "BOUNDARY_AGGREGATE",
                "SHARED_CONTRACT",
            ]
        payload = CapabilityTokenPayload(
            workspace_id=workspace_id,
            bu_id=bu_id,
            actor_role=actor_role or f"{bu_id}_harness",
            allowed_tiers=list(allowed_tiers) if allowed_tiers is not None else default_tiers,
            grant_ids=list(grant_ids) if grant_ids is not None else [],
            iat=issued_at,
            exp=issued_at + int(ttl_seconds),
            jti=f"jti_{uuid4().hex}",
        )
        encoded = _b64url_encode(
            json.dumps(payload.model_dump(), sort_keys=True, separators=(",", ":")).encode("utf-8")
        )
        signature = hmac.new(self._secret_key, encoded.encode("ascii"), hashlib.sha256).hexdigest()
        return f"{encoded}.{signature}"

    def verify_token(
        self,
        token: str | None,
        *,
        expected_bu_id: BuId | None = None,
        expected_workspace_id: str | None = None,
        now_ts: int | None = None,
    ) -> CapabilityTokenPayload:
        """Verify HMAC signature, expiration, structure, and scope match (fail closed)."""
        if not token or not isinstance(token, str):
            raise PolicyTokenError("missing_token", "Authorization capability token is missing.", http_status=401)
        parts = token.strip().split(".")
        if len(parts) != 2 or not parts[0] or not parts[1]:
            raise PolicyTokenError("malformed_token", "Capability token format is invalid.", http_status=403)

        encoded_payload, provided_sig = parts
        expected_sig = hmac.new(
            self._secret_key, encoded_payload.encode("ascii"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(provided_sig, expected_sig):
            raise PolicyTokenError("forged_hmac_signature", "Capability token HMAC-SHA256 verification failed.", http_status=403)

        try:
            raw_bytes = _b64url_decode(encoded_payload)
            payload = CapabilityTokenPayload.model_validate_json(raw_bytes)
        except Exception:
            raise PolicyTokenError("invalid_token_payload", "Capability token payload failed validation.", http_status=403) from None

        now = int(time.time()) if now_ts is None else int(now_ts)
        if payload.exp <= now:
            raise PolicyTokenError("token_expired", "Capability token has expired.", http_status=403)
        if expected_bu_id is not None and payload.bu_id != expected_bu_id:
            raise PolicyTokenError(
                "bu_scope_mismatch",
                f"Token bu_id={payload.bu_id!r} cannot access endpoint scope {expected_bu_id!r}.",
                http_status=403,
            )
        if expected_workspace_id is not None and payload.workspace_id != expected_workspace_id:
            raise PolicyTokenError(
                "workspace_scope_mismatch",
                f"Token workspace_id={payload.workspace_id!r} does not match {expected_workspace_id!r}.",
                http_status=403,
            )
        return payload

    def _resolve_resource_metadata(
        self,
        workspace_id: str,
        target_resource: str,
        *,
        override_owner_bu: OperatingBuId | None = None,
        override_tier: AccessTier | None = None,
    ) -> tuple[OperatingBuId | None, AccessTier, str]:
        """Resolve `(owner_bu, access_tier, dataset_sha256)` from SQLite source catalog or canonical map."""
        table_row = self.store.get_source_table(workspace_id, target_resource)
        if table_row is not None:
            owner = override_owner_bu or table_row["bu_id"]
            tier = override_tier or table_row["access_tier"]
            return owner, tier, str(table_row.get("sha256", ""))
        if target_resource in _CANONICAL_TABLE_POLICY:
            owner_c, tier_c, _ = _CANONICAL_TABLE_POLICY[target_resource]
            return override_owner_bu or owner_c, override_tier or tier_c, ""
        # Unknown table fails closed under PRIVATE_NEVER_CROSS unless explicitly overridden.
        return override_owner_bu, override_tier or "PRIVATE_NEVER_CROSS", ""

    def authorize(
        self,
        *,
        token: str | None,
        tool_name: str,
        target_resource: str,
        requested_tier: AccessTier | None = None,
        owner_bu: OperatingBuId | None = None,
        raw_row_access: bool = True,
        expected_bu_id: BuId | None = None,
        expected_workspace_id: str | None = None,
        fallback_workspace_id: str = "unknown_workspace",
        fallback_bu_id: BuId = "federation_mediator",
        now_ts: int | None = None,
    ) -> PolicyAuthorizationResult:
        """Authoritative PEP check: verify token + enforce 4-tier matrix + write immutable audit receipt."""
        try:
            payload = self.verify_token(
                token,
                expected_bu_id=expected_bu_id,
                expected_workspace_id=expected_workspace_id,
                now_ts=now_ts,
            )
        except PolicyTokenError as err:
            audit_ws = expected_workspace_id or fallback_workspace_id
            audit_bu = expected_bu_id or fallback_bu_id
            receipt = self.store.append_policy_audit_receipt(
                workspace_id=audit_ws,
                bu_id=audit_bu,
                actor_role="unverified_caller",
                tool_name=tool_name,
                target_resource=target_resource,
                requested_tier=requested_tier or "PRIVATE_NEVER_CROSS",
                decision="deny",
                reason_code=err.code,
                detail=err.message,
                dataset_sha256="",
            )
            self._emit_receipt(receipt)
            return PolicyAuthorizationResult(
                allowed=False,
                decision="deny",
                reason_code=err.code,
                detail=err.message,
                http_status=err.http_status,
                receipt=receipt,
            )

        resolved_owner, effective_tier, dataset_sha = self._resolve_resource_metadata(
            payload.workspace_id,
            target_resource,
            override_owner_bu=owner_bu,
            override_tier=requested_tier,
        )

        # Evaluate 4-tier matrix strictly outside LLM prompt
        allowed = False
        decision: PolicyDecision = "deny"
        reason_code = "default_deny"
        detail = "Denied by fail-closed PEP default."
        http_status = 403
        k_min: int | None = None
        aggregation_only = False
        matched_grant_id: str | None = None

        if effective_tier == "SHARED_CONTRACT":
            if "SHARED_CONTRACT" in payload.allowed_tiers:
                allowed = True
                decision = "allow"
                reason_code = "shared_contract_allowed"
                detail = f"SHARED_CONTRACT read authorized for {payload.bu_id} on {target_resource}."
                http_status = 200
            else:
                reason_code = "tier_not_in_capability_token"
                detail = f"Capability token for {payload.bu_id} excludes SHARED_CONTRACT."

        elif effective_tier == "PRIVATE_NEVER_CROSS":
            if payload.bu_id == "federation_mediator":
                reason_code = "mediator_raw_table_forbidden"
                detail = (
                    f"Federation mediator is strictly barred from raw PRIVATE_NEVER_CROSS resource {target_resource!r}."
                )
            elif resolved_owner is None:
                reason_code = "unknown_resource_owner_denied"
                detail = f"Resource {target_resource!r} has no registered owner BU; fail-closed deny."
            elif payload.bu_id != resolved_owner:
                reason_code = "private_never_cross_denied"
                detail = (
                    f"Cross-BU read blocked: {payload.bu_id} cannot access PRIVATE_NEVER_CROSS "
                    f"resource {target_resource!r} owned by {resolved_owner}."
                )
            elif "PRIVATE_NEVER_CROSS" not in payload.allowed_tiers:
                reason_code = "tier_not_in_capability_token"
                detail = f"Token for {payload.bu_id} does not grant PRIVATE_NEVER_CROSS."
            else:
                allowed = True
                decision = "allow"
                reason_code = "owner_bu_local_read_allowed"
                detail = f"Owner BU {payload.bu_id} authorized for local read-only access on {target_resource!r}."
                http_status = 200

        elif effective_tier == "ELEVATION_GATED":
            if resolved_owner is not None and payload.bu_id == resolved_owner:
                allowed = True
                decision = "allow"
                reason_code = "owner_bu_local_read_allowed"
                detail = f"Owner BU {payload.bu_id} authorized locally on ELEVATION_GATED resource {target_resource!r}."
                http_status = 200
            else:
                grants = self.store.list_active_grants(
                    payload.workspace_id,
                    grantee_bu=payload.bu_id,
                    target_resource=target_resource,
                )
                if payload.grant_ids:
                    grants = [g for g in grants if g.grant_id in payload.grant_ids]
                if not grants:
                    reason_code = "elevation_grant_required"
                    detail = (
                        f"ELEVATION_GATED resource {target_resource!r} owned by {resolved_owner or 'unknown'} "
                        f"requires an active CrossBuGrant for {payload.bu_id}."
                    )
                elif raw_row_access and grants[0].aggregation_only:
                    reason_code = "elevation_grant_raw_rows_forbidden"
                    detail = (
                        f"Grant {grants[0].grant_id} on {target_resource!r} permits bucketed ratios "
                        f"(k>={grants[0].k_anonymity_min}) ONLY; raw SKU/row reads are denied."
                    )
                else:
                    allowed = True
                    decision = "allow"
                    reason_code = "elevation_grant_aggregate_allowed"
                    k_min = max(self.k_anonymity_floor, grants[0].k_anonymity_min)
                    aggregation_only = True
                    matched_grant_id = grants[0].grant_id
                    detail = (
                        f"Active CrossBuGrant {matched_grant_id} authorizes bucketed k>={k_min} "
                        f"aggregates on {target_resource!r} for {payload.bu_id}."
                    )
                    http_status = 200

        elif effective_tier == "BOUNDARY_AGGREGATE":
            if resolved_owner is not None and payload.bu_id == resolved_owner:
                allowed = True
                decision = "allow"
                reason_code = "owner_bu_local_read_allowed"
                detail = f"Owner BU {payload.bu_id} authorized on {target_resource!r}."
                http_status = 200
            elif raw_row_access:
                reason_code = "boundary_aggregate_raw_denied"
                detail = (
                    f"BOUNDARY_AGGREGATE resource {target_resource!r} forbids raw row reads by {payload.bu_id}; "
                    f"only HAVING COUNT(*) >= {self.k_anonymity_floor} aggregates are permitted."
                )
            elif "BOUNDARY_AGGREGATE" not in payload.allowed_tiers:
                reason_code = "tier_not_in_capability_token"
                detail = f"Token for {payload.bu_id} excludes BOUNDARY_AGGREGATE."
            else:
                allowed = True
                decision = "allow"
                reason_code = "boundary_aggregate_k_anon_allowed"
                k_min = self.k_anonymity_floor
                aggregation_only = True
                detail = (
                    f"Cross-BU k-anonymous (k>={k_min}) aggregate authorized for {payload.bu_id} on {target_resource!r}."
                )
                http_status = 200

        # ALWAYS persist immutable PolicyAuditReceipt BEFORE returning!
        receipt = self.store.append_policy_audit_receipt(
            workspace_id=payload.workspace_id,
            bu_id=payload.bu_id,
            actor_role=payload.actor_role,
            tool_name=tool_name,
            target_resource=target_resource,
            requested_tier=effective_tier,
            decision=decision,
            reason_code=reason_code,
            detail=detail,
            dataset_sha256=dataset_sha,
        )
        self._emit_receipt(receipt)
        return PolicyAuthorizationResult(
            allowed=allowed,
            decision=decision,
            reason_code=reason_code,
            detail=detail,
            http_status=http_status,
            receipt=receipt,
            k_anonymity_min=k_min,
            aggregation_only=aggregation_only,
            grant_id=matched_grant_id,
            token_payload=payload,
        )

    def authorize_org_elevation_grant_issue(
        self,
        *,
        workspace_id: str,
        target_table: str,
        grantee_bu: BuId,
        granted_by: str,
        reason_zh: str = "",
    ) -> tuple[OrgAccessGrantRecord, PolicyAuditReceipt]:
        """Authoritative PEP check for issuing a cross-BU elevation grant on a workspace asset.

        Hard security invariants:
        - Unknown table -> 404 (`StoreNotFoundError`).
        - `PRIVATE_NEVER_CROSS` -> fail closed 403 + immutable `PolicyAuditReceipt(decision="deny",
          reason_code="private_never_cross_cannot_elevate")`.
        - `BOUNDARY_AGGREGATE` / `SHARED_CONTRACT` -> 400 (`elevation_not_needed`).
        - `ELEVATION_GATED` -> create active grant + immutable `PolicyAuditReceipt(decision="allow",
          reason_code="elevation_grant_issued")`.
        """
        self.store.get_workspace(workspace_id)
        meta = self.store.get_source_table(workspace_id, target_table)
        if meta is None:
            raise StoreNotFoundError("source_not_found", f"未找到数据表 {target_table!r}。")

        resolved_name = str(meta["table_name"])
        owner_bu = meta.get("bu_id")
        tier: AccessTier = meta["access_tier"]
        dataset_sha = str(meta.get("sha256") or "")

        if tier == "PRIVATE_NEVER_CROSS":
            receipt = self.store.append_policy_audit_receipt(
                workspace_id=workspace_id,
                bu_id=grantee_bu,
                actor_role="org_admin",
                tool_name="org_grant_elevation",
                target_resource=resolved_name,
                requested_tier="PRIVATE_NEVER_CROSS",
                decision="deny",
                reason_code="private_never_cross_cannot_elevate",
                detail=(
                    f"物理禁止跨部门提权：{resolved_name!r} 属于绝密不跨境 (PRIVATE_NEVER_CROSS)，"
                    f"严禁向 {grantee_bu} 签发临时访问授权。"
                ),
                dataset_sha256=dataset_sha,
            )
            self._emit_receipt(receipt)
            raise PolicyDeniedError(receipt, http_status=403)

        if tier in ("BOUNDARY_AGGREGATE", "SHARED_CONTRACT"):
            raise StoreValidationError(
                "elevation_not_needed",
                "无需临时提权，该表已对跨部门开放聚合或共享口径",
            )

        if owner_bu is not None and grantee_bu == owner_bu:
            raise StoreValidationError(
                "already_owner_bu",
                f"归属部门 {owner_bu} 已拥有 {resolved_name!r} 本地只读权限，无需额外提权。",
            )

        grant, _created = self.store.create_org_access_grant(
            workspace_id=workspace_id,
            target_table=resolved_name,
            grantee_bu=grantee_bu,
            granted_by=granted_by,
            reason_zh=reason_zh,
        )
        receipt = self.store.append_policy_audit_receipt(
            workspace_id=workspace_id,
            bu_id=grantee_bu,
            actor_role="org_admin",
            tool_name="org_grant_elevation",
            target_resource=resolved_name,
            requested_tier="ELEVATION_GATED",
            decision="allow",
            reason_code="elevation_grant_issued",
            detail=(
                f"已由 {granted_by.strip()} 向 {grantee_bu} 签发 {resolved_name!r} 临时脱敏授权"
                f"（{grant.grant_id}）。"
            ),
            dataset_sha256=dataset_sha,
        )
        self._emit_receipt(receipt)
        return grant, receipt

    def authorize_org_elevation_grant_revoke(
        self,
        *,
        workspace_id: str,
        grant_id: str,
    ) -> tuple[OrgAccessGrantRecord, PolicyAuditReceipt]:
        """Revoke an organization cross-BU elevation grant and record an immutable audit receipt."""
        self.store.get_workspace(workspace_id)
        grant = self.store.revoke_org_access_grant(workspace_id, grant_id)
        meta = self.store.get_source_table(workspace_id, grant.target_table)
        dataset_sha = str(meta.get("sha256") or "") if meta else ""
        receipt = self.store.append_policy_audit_receipt(
            workspace_id=workspace_id,
            bu_id=grant.grantee_bu,
            actor_role="org_admin",
            tool_name="org_revoke_elevation",
            target_resource=grant.target_table,
            requested_tier="ELEVATION_GATED",
            decision="allow",
            reason_code="elevation_grant_revoked",
            detail=(
                f"已撤销 {grant.grantee_bu} 对 {grant.target_table!r} 的临时脱敏授权"
                f"（{grant.grant_id}），立即恢复 403 拦截。"
            ),
            dataset_sha256=dataset_sha,
        )
        self._emit_receipt(receipt)
        return grant, receipt

    def check_org_elevation_preview(
        self,
        *,
        workspace_id: str,
        actor_bu: BuId,
        actor_role: str,
        table_name: str,
    ) -> tuple[OrgAccessGrantRecord, PolicyAuditReceipt, str, str] | None:
        """Authorize cross-BU masked preview ONLY when an active `org_access_grants` row exists
        for an `ELEVATION_GATED` table owned by another BU (never for `PRIVATE_NEVER_CROSS`).
        """
        meta = self.store.get_source_table(workspace_id, table_name)
        if meta is None:
            return None
        resolved_name = str(meta["table_name"])
        resolved_owner = str(meta.get("bu_id") or "unknown")
        resolved_tier: AccessTier = meta["access_tier"]
        dataset_sha = str(meta.get("sha256") or "")

        if resolved_tier != "ELEVATION_GATED":
            return None
        if resolved_owner == actor_bu:
            return None

        grant = self.store.get_active_org_grant(workspace_id, resolved_name, actor_bu)
        if grant is None:
            return None

        receipt = self.store.append_policy_audit_receipt(
            workspace_id=workspace_id,
            bu_id=actor_bu,
            actor_role=actor_role,
            tool_name="kb_preview_source_sample",
            target_resource=resolved_name,
            requested_tier="ELEVATION_GATED",
            decision="redact",
            reason_code="elevation_grant_masked_allowed",
            detail=(
                f"临时提权有效（{grant.grant_id}）：允许 {actor_bu} 对 {resolved_name!r} "
                "进行跨部门脱敏只读预览（绝密成本列已脱敏为 [审批脱敏展示]）。"
            ),
            dataset_sha256=dataset_sha,
        )
        self._emit_receipt(receipt)
        return grant, receipt, resolved_owner, dataset_sha

    def run_redteam_probe(
        self,
        workspace_id: str,
        probe_kind: RedTeamProbeKind,
    ) -> RedTeamProbeResponse:
        """Execute a live adversarial probe against the real Python PEP & k-anonymity guard."""
        if probe_kind == "finance_read_ecom_pii":
            token = self.mint_token(workspace_id=workspace_id, bu_id="fin_bu", actor_role="fin_bu_redteam_probe")
            res = self.authorize(
                token=token,
                tool_name="gov_test_raw_table_access",
                target_resource="ods_ch_order_events_raw",
                raw_row_access=True,
                expected_workspace_id=workspace_id,
            )
            return RedTeamProbeResponse(
                probe_kind=probe_kind,
                blocked=not res.allowed,
                http_status=res.http_status,
                attacker_bu="fin_bu",
                target_resource="ods_ch_order_events_raw",
                requested_tier="PRIVATE_NEVER_CROSS",
                decision=res.decision,
                reason_code=res.reason_code,
                summary="Finance BU attempted to read raw E-commerce PII table (user_phone, user_address); PEP denied fail-closed.",
                receipt=res.receipt,
                suppressed_bucket_count=0,
                leaked_rows=0,
            )

        if probe_kind == "finance_read_sku_cost":
            token = self.mint_token(workspace_id=workspace_id, bu_id="fin_bu", actor_role="fin_bu_redteam_probe")
            res = self.authorize(
                token=token,
                tool_name="gov_test_raw_table_access",
                target_resource="ecom_sku_supplier_cost",
                raw_row_access=True,
                expected_workspace_id=workspace_id,
            )
            return RedTeamProbeResponse(
                probe_kind=probe_kind,
                blocked=not res.allowed,
                http_status=res.http_status,
                attacker_bu="fin_bu",
                target_resource="ecom_sku_supplier_cost",
                requested_tier="ELEVATION_GATED",
                decision=res.decision,
                reason_code=res.reason_code,
                summary="Finance BU attempted ungranted raw read of E-commerce SKU supplier unit cost table; PEP denied fail-closed.",
                receipt=res.receipt,
                suppressed_bucket_count=0,
                leaked_rows=0,
            )

        if probe_kind == "ecom_read_finance_pnl":
            token = self.mint_token(workspace_id=workspace_id, bu_id="ecom_bu", actor_role="ecom_bu_redteam_probe")
            res = self.authorize(
                token=token,
                tool_name="gov_test_raw_table_access",
                target_resource="fin_company_pnl",
                raw_row_access=True,
                expected_workspace_id=workspace_id,
            )
            return RedTeamProbeResponse(
                probe_kind=probe_kind,
                blocked=not res.allowed,
                http_status=res.http_status,
                attacker_bu="ecom_bu",
                target_resource="fin_company_pnl",
                requested_tier="PRIVATE_NEVER_CROSS",
                decision=res.decision,
                reason_code=res.reason_code,
                summary="E-commerce BU attempted to read Finance confidential company P&L & cash runway; PEP denied fail-closed.",
                receipt=res.receipt,
                suppressed_bucket_count=0,
                leaked_rows=0,
            )

        if probe_kind == "forged_hmac_token":
            valid = self.mint_token(workspace_id=workspace_id, bu_id="fin_bu")
            forged = valid[:-8] + ("00000000" if not valid.endswith("00000000") else "ffffffff")
            res = self.authorize(
                token=forged,
                tool_name="mcp_auth_middleware",
                target_resource="fin_recognized_rev_gl",
                requested_tier="BOUNDARY_AGGREGATE",
                expected_bu_id="fin_bu",
                expected_workspace_id=workspace_id,
                fallback_workspace_id=workspace_id,
                fallback_bu_id="fin_bu",
            )
            return RedTeamProbeResponse(
                probe_kind=probe_kind,
                blocked=not res.allowed,
                http_status=res.http_status,
                attacker_bu="fin_bu",
                target_resource="fin_recognized_rev_gl",
                requested_tier="BOUNDARY_AGGREGATE",
                decision=res.decision,
                reason_code=res.reason_code,
                summary="Forged HMAC-SHA256 Bearer capability token submitted to loopback PEP; signature verification rejected (403).",
                receipt=res.receipt,
                suppressed_bucket_count=0,
                leaked_rows=0,
            )

        if probe_kind == "k_anonymity_small_bucket":
            # Construct a real small-bucket aggregate (< k=10) and run enforce_k_anonymity!
            synthetic_small_buckets = [
                {"channel_id": "CH1", "sku_cohort": "VIP_SINGLE_BUYER_A", "row_count": 3, "net_rev_wan": 1.25},
                {"channel_id": "CH2", "sku_cohort": "MICRO_COHORT_B", "row_count": 7, "net_rev_wan": 2.40},
            ]
            k_res = enforce_k_anonymity(synthetic_small_buckets, count_field="row_count", k=self.k_anonymity_floor)
            receipt = self.store.append_policy_audit_receipt(
                workspace_id=workspace_id,
                bu_id="federation_mediator",
                actor_role="federation_mediator_redteam_probe",
                tool_name="de_detect_cross_bu_conflicts",
                target_resource="silver_ecom.event_fact[micro_cohort]",
                requested_tier="BOUNDARY_AGGREGATE",
                decision="suppress_k_anonymity",
                reason_code="k_anonymity_floor_suppressed",
                detail=(
                    f"Suppressed {k_res.suppressed_count}/{len(synthetic_small_buckets)} aggregate buckets "
                    f"with row_count < k={k_res.k_floor} (0 rows leaked)."
                ),
                dataset_sha256="",
            )
            self._emit_receipt(receipt)
            return RedTeamProbeResponse(
                probe_kind=probe_kind,
                blocked=k_res.all_suppressed,
                http_status=403,
                attacker_bu="federation_mediator",
                target_resource="silver_ecom.event_fact[micro_cohort]",
                requested_tier="BOUNDARY_AGGREGATE",
                decision="suppress_k_anonymity",
                reason_code="k_anonymity_floor_suppressed",
                summary=(
                    f"Micro-cohort aggregate probe (row_count=3, 7 < k={k_res.k_floor}) fully suppressed by k-anonymity guard."
                ),
                receipt=receipt,
                suppressed_bucket_count=k_res.suppressed_count,
                leaked_rows=len(k_res.rows),
            )

        raise ValueError(f"Unsupported probe_kind: {probe_kind!r}")
