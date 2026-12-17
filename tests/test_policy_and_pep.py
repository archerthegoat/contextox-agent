"""Security unit tests for the Authoritative Policy Enforcement Point (PEP),
HMAC-SHA256 capability tokens, 4-tier isolation, unified SQLite access_grants,
SQLite DecisionStateStore, k-anonymity, audit immutability, and zero connection leaks.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
import warnings

from contextox.adapters.duckdb_local import DEFAULT_PII_OR_SECRET_COLUMNS
from contextox.ds_sandbox import DriftGuardEvaluation, EvidenceRef
import contextox.policy as policy_mod
from contextox.policy import (
    DEFAULT_DECISION_ADJUDICATION_ID,
    DecisionStateStore,
    PolicyDeniedError,
    PolicyEngine,
    PolicyTokenError,
    enforce_k_anonymity,
    max_tier,
)
from contextox.store import (
    GovernanceStore,
    StoreConflictError,
    StorePermissionError,
    StoreValidationError,
)


def _make_drift_eval(
    *,
    breached: bool = True,
    observation_source: str = "duckdb_silver_live",
    view_hash: str = "vh_drift_nov_01",
    threshold_pct: float = 35.0,
) -> DriftGuardEvaluation:
    obs = 49.5 if breached else 22.0
    return DriftGuardEvaluation(
        guard_id="dg_test_nov_ch1",
        status=("DRIFT_BREACH_HIGH" if breached else "OK"),
        breached=breached,
        metric_name="return_rate_pct",
        channel_id="CH1",
        baseline_month="2026-10",
        observed_month="2026-11",
        threshold_pct=threshold_pct,
        baseline_value=24.0,
        observed_value=obs,
        delta_pct_pts=round(obs - 24.0, 2),
        threshold_margin=round(obs - threshold_pct, 2),
        observation_source=observation_source,  # type: ignore[arg-type]
        freeze_budget_wan=(60.0 if breached else 0.0),
        reopen_adjudication=breached,
        recommended_action_code=("FREEZE_BUDGET_AND_REOPEN_ADJUDICATION" if breached else "CONTINUE_MONITORING"),
        recommended_action="冻结 CH1 60 万预算并重开双边会签" if breached else "指标正常",
        evidence_ref=EvidenceRef(
            contract_version_id="ctr_test_v1",
            view_hash=view_hash,
            query_fingerprint="qfp_drift_nov_ch1",
            k_min=10,
            fiscal_month="2026-11",
        ),
    )


class PolicyAndPepTests(unittest.TestCase):
    """Fail-closed PEP, HMAC token, unified grants, SQLite decisions, and leak-free pool tests."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="cantir_pep_test_")
        self.store = GovernanceStore(Path(self._tmp.name))
        self.policy = PolicyEngine(self.store)
        self.ws = self.store.create_workspace(name="PEP Security Workspace")
        self.ws_id = self.ws.workspace_id

    def tearDown(self) -> None:
        self.store.close()
        self._tmp.cleanup()

    def test_01_hmac_mint_verify_non_ascii_and_fail_closed_negatives(self) -> None:
        self.assertIn("company_net_income_wan", DEFAULT_PII_OR_SECRET_COLUMNS)

        now = int(time.time())
        token = self.policy.mint_token(
            workspace_id=self.ws_id,
            bu_id="fin_bu",
            actor_role="fin_bu_harness",
            ttl_seconds=600,
            now_ts=now,
        )
        payload = self.policy.verify_token(
            token, expected_bu_id="fin_bu", expected_workspace_id=self.ws_id, now_ts=now + 10
        )
        self.assertEqual(payload.workspace_id, self.ws_id)
        self.assertEqual(payload.bu_id, "fin_bu")

        # Forged signature -> 403
        forged = token[:-6] + ("abcdef" if not token.endswith("abcdef") else "123456")
        with self.assertRaises(PolicyTokenError) as cm_forged:
            self.policy.verify_token(forged)
        self.assertEqual(cm_forged.exception.http_status, 403)
        self.assertEqual(cm_forged.exception.code, "forged_hmac_signature")

        # Expired token -> 403
        with self.assertRaises(PolicyTokenError) as cm_exp:
            self.policy.verify_token(token, now_ts=now + 601)
        self.assertEqual(cm_exp.exception.http_status, 403)
        self.assertEqual(cm_exp.exception.code, "token_expired")

        # Wrong BU scope -> 403
        with self.assertRaises(PolicyTokenError) as cm_bu:
            self.policy.verify_token(token, expected_bu_id="ecom_bu", now_ts=now + 10)
        self.assertEqual(cm_bu.exception.http_status, 403)
        self.assertEqual(cm_bu.exception.code, "bu_scope_mismatch")

        # Wrong workspace scope -> 403
        with self.assertRaises(PolicyTokenError) as cm_ws:
            self.policy.verify_token(token, expected_workspace_id="ws_other", now_ts=now + 10)
        self.assertEqual(cm_ws.exception.http_status, 403)
        self.assertEqual(cm_ws.exception.code, "workspace_scope_mismatch")

        # Missing token -> 401
        with self.assertRaises(PolicyTokenError) as cm_miss:
            self.policy.verify_token(None)
        self.assertEqual(cm_miss.exception.http_status, 401)

        # Non-ASCII / malformed tokens MUST raise PolicyTokenError (NEVER UnicodeEncodeError!)
        for bad_tok in ("héllo.deadbeef", "abc123.sig\u2603", "中文载荷.签名", "no_dot_token", "a.b.c"):
            with self.subTest(bad_tok=bad_tok):
                with self.assertRaises(PolicyTokenError) as cm_bad:
                    self.policy.verify_token(bad_tok)
                self.assertEqual(cm_bad.exception.http_status, 403)
                self.assertEqual(cm_bad.exception.code, "malformed_token")
                auth_res = self.policy.authorize(
                    token=bad_tok,
                    tool_name="mcp_auth_middleware",
                    target_resource="fin_company_pnl",
                    fallback_workspace_id=self.ws_id,
                )
                self.assertFalse(auth_res.allowed)
                self.assertEqual(auth_res.http_status, 403)
                self.assertEqual(auth_res.reason_code, "malformed_token")

    def test_02_tier_authority_no_downgrade_allowed_tiers_all_4_and_bu_filtered_audit(self) -> None:
        self.assertEqual(max_tier("PRIVATE_NEVER_CROSS", "SHARED_CONTRACT"), "PRIVATE_NEVER_CROSS")
        self.assertEqual(max_tier("SHARED_CONTRACT", "BOUNDARY_AGGREGATE"), "BOUNDARY_AGGREGATE")

        fin_tok = self.policy.mint_token(workspace_id=self.ws_id, bu_id="fin_bu")
        ecom_tok = self.policy.mint_token(workspace_id=self.ws_id, bu_id="ecom_bu")
        med_tok = self.policy.mint_token(workspace_id=self.ws_id, bu_id="federation_mediator")

        # 1. Cross-BU PRIVATE_NEVER_CROSS attempts must ALL be denied + logged
        cross_attempts = [
            (fin_tok, "ods_ch_order_events_raw", "private_never_cross_denied"),
            (fin_tok, "ecom_orders_raw", "private_never_cross_denied"),
            (fin_tok, "ecom_ad_creatives_bids", "private_never_cross_denied"),
            (ecom_tok, "fin_company_pnl", "private_never_cross_denied"),
            (ecom_tok, "fin_fixed_cost_payroll", "private_never_cross_denied"),
            (med_tok, "ods_ch_order_events_raw", "mediator_raw_table_forbidden"),
            (med_tok, "fin_company_pnl", "mediator_raw_table_forbidden"),
            (med_tok, "fin_fixed_cost_payroll", "mediator_raw_table_forbidden"),
        ]
        for tok, table, expected_reason in cross_attempts:
            with self.subTest(table=table, expected_reason=expected_reason):
                res = self.policy.authorize(
                    token=tok,
                    tool_name="gov_test_raw_table_access",
                    target_resource=table,
                    raw_row_access=True,
                )
                self.assertFalse(res.allowed)
                self.assertEqual(res.http_status, 403)
                self.assertEqual(res.decision, "deny")
                self.assertEqual(res.reason_code, expected_reason)
                self.assertEqual(res.receipt.decision, "deny")

        # 2. CRITICAL: requested_tier MUST NEVER downgrade catalog tier!
        for tok, tbl, fake_tier in (
            (fin_tok, "ods_ch_order_events_raw", "SHARED_CONTRACT"),
            (fin_tok, "ods_ch_order_events_raw", "BOUNDARY_AGGREGATE"),
            (ecom_tok, "fin_company_pnl", "SHARED_CONTRACT"),
            (fin_tok, "ecom_sku_supplier_cost", "SHARED_CONTRACT"),
            (med_tok, "fin_fixed_cost_payroll", "SHARED_CONTRACT"),
        ):
            with self.subTest(downgrade_table=tbl, fake_tier=fake_tier):
                res = self.policy.authorize(
                    token=tok,
                    tool_name="de_profile_dataset",
                    target_resource=tbl,
                    requested_tier=fake_tier,  # type: ignore[arg-type]
                    raw_row_access=False,
                )
                self.assertFalse(res.allowed)
                self.assertEqual(res.http_status, 403)
                self.assertNotEqual(res.receipt.requested_tier, "SHARED_CONTRACT")

        # Private upload cannot be downgraded via `silver:` prefix + requested_tier!
        priv_upl = self.store.save_uploaded_file(
            workspace_id=self.ws_id,
            filename="fin_secret_pnl.csv",
            raw_bytes=b"dept,company_net_income_wan\nFIN,999\n",
            bu_id="fin_bu",
            access_tier="PRIVATE_NEVER_CROSS",
        )
        res_upl_silver = self.policy.authorize(
            token=ecom_tok,
            tool_name="kb_preview_source_sample",
            target_resource=f"silver:{priv_upl.table_name}",
            requested_tier="BOUNDARY_AGGREGATE",
            raw_row_access=False,
        )
        self.assertFalse(res_upl_silver.allowed)
        self.assertEqual(res_upl_silver.reason_code, "private_never_cross_denied")

        # 3. Enforce effective_tier in payload.allowed_tiers across ALL 4 tiers!
        ecom_shared_only = self.policy.mint_token(
            workspace_id=self.ws_id, bu_id="ecom_bu", allowed_tiers=["SHARED_CONTRACT"]
        )
        for tbl in ("ods_ch_order_events_raw", "ecom_sku_supplier_cost", "ods_erp_returns_clawbacks_raw"):
            res_narrow = self.policy.authorize(
                token=ecom_shared_only,
                tool_name="de_profile_dataset",
                target_resource=tbl,
                raw_row_access=False,
            )
            self.assertFalse(res_narrow.allowed)
            self.assertEqual(res_narrow.reason_code, "tier_not_in_capability_token")

        ecom_agg_only = self.policy.mint_token(
            workspace_id=self.ws_id, bu_id="ecom_bu", allowed_tiers=["BOUNDARY_AGGREGATE"]
        )
        res_no_shared = self.policy.authorize(
            token=ecom_agg_only,
            tool_name="de_profile_dataset",
            target_resource="dim_channel_campaign_map_dirty",
            raw_row_access=False,
        )
        self.assertFalse(res_no_shared.allowed)
        self.assertEqual(res_no_shared.reason_code, "tier_not_in_capability_token")

        # 4. Owner BU local read IS allowed when token permits tier
        own_ok = self.policy.authorize(
            token=ecom_tok,
            tool_name="de_profile_dataset",
            target_resource="ods_ch_order_events_raw",
            raw_row_access=True,
        )
        self.assertTrue(own_ok.allowed)
        self.assertEqual(own_ok.http_status, 200)

        # 5. BU-filtered audit receipts hide other BU's PRIVATE_NEVER_CROSS receipts
        fin_own_priv = self.policy.authorize(
            token=fin_tok,
            tool_name="de_profile_dataset",
            target_resource="fin_company_pnl",
            raw_row_access=True,
        )
        self.assertTrue(fin_own_priv.allowed)
        ecom_receipts = self.store.list_policy_audit_receipts(self.ws_id, actor_bu="ecom_bu", actor_role="bu_analyst")
        fin_receipts = self.store.list_policy_audit_receipts(self.ws_id, actor_bu="fin_bu", actor_role="bu_analyst")
        sa_receipts = self.store.list_policy_audit_receipts(self.ws_id, actor_bu="ecom_bu", actor_role="super_admin")
        self.assertNotIn(fin_own_priv.receipt.receipt_id, {r.receipt_id for r in ecom_receipts})
        self.assertIn(fin_own_priv.receipt.receipt_id, {r.receipt_id for r in fin_receipts})
        self.assertIn(fin_own_priv.receipt.receipt_id, {r.receipt_id for r in sa_receipts})

    def test_03_unified_sqlite_access_grants_workflow_expiry_and_migration(self) -> None:
        fin_tok = self.policy.mint_token(workspace_id=self.ws_id, bu_id="fin_bu")
        fin_no_elev_tok = self.policy.mint_token(
            workspace_id=self.ws_id, bu_id="fin_bu", allowed_tiers=["SHARED_CONTRACT", "BOUNDARY_AGGREGATE"]
        )

        # Register ecom_sku_supplier_cost in source_tables so authorize_elevation_preview resolves metadata
        with self.store._tx(immediate=True) as con:
            con.execute(
                """
                INSERT INTO source_tables (source_id, workspace_id, bu_id, table_name, relative_path, format,
                    access_tier, post_silver_tier, row_count, byte_size, sha256, pii_columns_json, description, registered_at)
                VALUES ('src_sku_cost', ?, 'ecom_bu', 'ecom_sku_supplier_cost', 'ecom/sku.csv', 'csv',
                    'ELEVATION_GATED', 'ELEVATION_GATED', 100, 1024, 'abc123', '["supplier_unit_cost_cny"]', 'SKU cost', '2026-10-01T00:00:00Z')
                """,
                (self.ws_id,),
            )

        # 1. Requesting elevation on PRIVATE_NEVER_CROSS or own table fails closed
        with self.assertRaises(StorePermissionError):
            self.store.request_access_grant(
                self.ws_id,
                owner_bu="ecom_bu",
                grantee_bu="fin_bu",
                target_resource="ods_ch_order_events_raw",
                reason="非法提权",
            )
        with self.assertRaises(StoreValidationError):
            self.store.request_access_grant(
                self.ws_id,
                owner_bu="ecom_bu",
                grantee_bu="ecom_bu",
                target_resource="ecom_sku_supplier_cost",
                reason="本部门",
            )

        # 2. PENDING grant does NOT unlock PolicyEngine.authorize OR authorize_elevation_preview!
        pending = self.store.request_access_grant(
            self.ws_id,
            owner_bu="ecom_bu",
            grantee_bu="fin_bu",
            target_resource="ecom_sku_supplier_cost",
            requested_by="周远",
            reason="毛利区间核对",
            duration_hours=24,
        )
        self.assertEqual(pending.status, "PENDING")
        self.assertIsNone(pending.expires_at)

        denied = self.policy.authorize(
            token=fin_tok,
            tool_name="de_sku_margin_bucket",
            target_resource="ecom_sku_supplier_cost",
            raw_row_access=False,
        )
        self.assertFalse(denied.allowed)
        self.assertEqual(denied.reason_code, "elevation_grant_required")
        self.assertIsNone(
            self.policy.authorize_elevation_preview(
                workspace_id=self.ws_id, actor_bu="fin_bu", actor_role="bu_analyst", table_name="ecom_sku_supplier_cost"
            )
        )

        # 3. Approver MUST be owner_bu + org_admin AND approver_bu != grantee_bu!
        for bad_bu, bad_role, expected_code in (
            ("fin_bu", "org_admin", "self_approval_forbidden"),
            ("federation_mediator", "org_admin", "approver_bu_mismatch"),
            ("ecom_bu", "bu_analyst", "approver_role_forbidden"),
            ("ecom_bu", "super_admin", "approver_role_forbidden"),
        ):
            with self.subTest(bad_bu=bad_bu, bad_role=bad_role):
                with self.assertRaises(StorePermissionError) as cm_app:
                    self.store.approve_access_grant(
                        self.ws_id, pending.grant_id, approver_bu=bad_bu, approver_role=bad_role  # type: ignore[arg-type]
                    )
                self.assertEqual(cm_app.exception.code, expected_code)

        # 4. Owner BU org_admin approves -> ACTIVE with default 24h expiry!
        base_now = datetime(2026, 11, 1, 10, 0, 0, tzinfo=timezone.utc)
        active = self.store.approve_access_grant(
            self.ws_id,
            pending.grant_id,
            approver_bu="ecom_bu",
            approver_role="org_admin",
            approver_name="苏禾（电商管理员）",
            now_utc=base_now,
        )
        self.assertEqual(active.status, "ACTIVE")
        self.assertEqual(active.expires_at, "2026-11-02T10:00:00Z")

        # Raw row access STILL forbidden even with active grant!
        raw_denied = self.policy.authorize(
            token=fin_tok,
            tool_name="gov_test_raw_table_access",
            target_resource="ecom_sku_supplier_cost",
            raw_row_access=True,
            now_ts=int(base_now.timestamp()) + 60,
        )
        self.assertFalse(raw_denied.allowed)
        self.assertEqual(raw_denied.reason_code, "elevation_grant_raw_rows_forbidden")

        # Narrowed token excluding ELEVATION_GATED is STILL denied even with active grant!
        narrow_denied = self.policy.authorize(
            token=fin_no_elev_tok,
            tool_name="de_sku_margin_bucket",
            target_resource="ecom_sku_supplier_cost",
            raw_row_access=False,
            now_ts=int(base_now.timestamp()) + 60,
        )
        self.assertFalse(narrow_denied.allowed)
        self.assertEqual(narrow_denied.reason_code, "tier_not_in_capability_token")

        # Aggregate read AND elevation preview BOTH read the EXACT SAME unified access_grants row!
        agg_ok = self.policy.authorize(
            token=fin_tok,
            tool_name="de_sku_margin_bucket",
            target_resource="ecom_sku_supplier_cost",
            raw_row_access=False,
            now_ts=int(base_now.timestamp()) + 60,
        )
        self.assertTrue(agg_ok.allowed)
        self.assertTrue(agg_ok.aggregation_only)
        self.assertGreaterEqual(agg_ok.k_anonymity_min or 0, 10)
        self.assertEqual(agg_ok.grant_id, active.grant_id)

        prev_ok = self.policy.authorize_elevation_preview(
            workspace_id=self.ws_id,
            actor_bu="fin_bu",
            actor_role="bu_analyst",
            table_name="ecom_sku_supplier_cost",
            now_utc=base_now + timedelta(hours=1),
        )
        self.assertIsNotNone(prev_ok)
        assert prev_ok is not None
        self.assertEqual(prev_ok[0].grant_id, active.grant_id)

        # 5. After 24h expiry -> EXPIRED blocks BOTH authorize AND authorize_elevation_preview!
        after_exp = base_now + timedelta(hours=25)
        expired_list = self.store.list_access_grants(self.ws_id, grantee_bu="fin_bu", now_utc=after_exp)
        self.assertEqual(expired_list[0].status, "EXPIRED")
        exp_auth = self.policy.authorize(
            token=fin_tok,
            tool_name="de_sku_margin_bucket",
            target_resource="ecom_sku_supplier_cost",
            raw_row_access=False,
            now_ts=int(after_exp.timestamp()),
        )
        self.assertFalse(exp_auth.allowed)
        self.assertEqual(exp_auth.reason_code, "elevation_grant_required")
        self.assertIsNone(
            self.policy.authorize_elevation_preview(
                workspace_id=self.ws_id,
                actor_bu="fin_bu",
                actor_role="bu_analyst",
                table_name="ecom_sku_supplier_cost",
                now_utc=after_exp,
            )
        )

        # 6. Revoke & Reject enforcement
        with self.assertRaises(StorePermissionError):
            self.store.revoke_access_grant(self.ws_id, active.grant_id, actor_bu="fin_bu", actor_role="org_admin")
        revoked = self.store.revoke_access_grant(self.ws_id, active.grant_id, actor_bu="ecom_bu", actor_role="org_admin")
        self.assertEqual(revoked.status, "REVOKED")

        pending2 = self.store.request_access_grant(
            self.ws_id,
            owner_bu="ecom_bu",
            grantee_bu="fin_bu",
            target_resource="ecom_sku_supplier_cost",
            reason="二次申请",
        )
        rejected = self.store.reject_access_grant(
            self.ws_id, pending2.grant_id, approver_bu="ecom_bu", approver_role="org_admin", reason="暂不开放"
        )
        self.assertEqual(rejected.status, "REVOKED")

        # 7. One-shot legacy cross_bu_grants + org_access_grants migration into access_grants
        with tempfile.TemporaryDirectory(prefix="cantir_leg_grants_") as ltd:
            lp = Path(ltd)
            con = sqlite3.connect(str(lp / "cantir_v2.db"))
            try:
                con.executescript(
                    """
                    CREATE TABLE workspaces (workspace_id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
                        enterprise_name TEXT NOT NULL, actor_mode TEXT NOT NULL DEFAULT 'local-simulated-bu-actor', seeded INTEGER NOT NULL DEFAULT 0,
                        dataset_dir TEXT, manifest_sha256 TEXT, total_rows INTEGER NOT NULL DEFAULT 0, table_count INTEGER NOT NULL DEFAULT 0,
                        created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
                    INSERT INTO workspaces VALUES ('ws_leg', 'Legacy', '', 'Qinglan', 'local-simulated-bu-actor', 0, NULL, NULL, 0, 0, '2026-10-01T00:00:00Z', '2026-10-01T00:00:00Z');
                    CREATE TABLE cross_bu_grants (grant_id TEXT PRIMARY KEY, workspace_id TEXT, owner_bu TEXT, grantee_bu TEXT,
                        target_resource TEXT, allowed_tier TEXT, aggregation_only INTEGER, k_anonymity_min INTEGER,
                        expires_at TEXT, revoked INTEGER, granted_by TEXT, created_at TEXT);
                    INSERT INTO cross_bu_grants VALUES ('grt_leg_1', 'ws_leg', 'ecom_bu', 'fin_bu', 'ecom_sku_supplier_cost',
                        'ELEVATION_GATED', 1, 10, '2099-01-01T00:00:00Z', 0, 'ecom_admin', '2026-10-01T00:00:00Z');
                    CREATE TABLE org_access_grants (grant_id TEXT PRIMARY KEY, workspace_id TEXT, target_table TEXT, grantee_bu TEXT,
                        granted_by TEXT, reason_zh TEXT, status TEXT, created_at TEXT, revoked_at TEXT);
                    INSERT INTO org_access_grants VALUES ('grt_leg_2', 'ws_leg', 'ecom_sku_supplier_cost', 'federation_mediator',
                        'ecom_admin', '历史授权', 'revoked', '2026-10-01T00:00:00Z', '2026-10-02T00:00:00Z');
                    """
                )
                con.commit()
            finally:
                con.close()
            migrated_store = GovernanceStore(lp)
            try:
                migrated = {g.grant_id: g for g in migrated_store.list_access_grants("ws_leg")}
                self.assertEqual(migrated["grt_leg_1"].status, "ACTIVE")
                self.assertEqual(migrated["grt_leg_2"].status, "REVOKED")
            finally:
                migrated_store.close()

    def test_04_k_anonymity_dead_method_removal_redteam_and_audit_immutability(self) -> None:
        # Dead methods removed per /max contract
        self.assertFalse(hasattr(policy_mod, "strip_forbidden_columns"))
        for dead in (
            "get_cleansing_plan",
            "create_cross_bu_grant",
            "revoke_cross_bu_grant",
            "list_uploaded_files",
            "list_kb_assets",
            "super_admin_quick_confirm_kb",
            "_query_kb_raw_fallback",
        ):
            self.assertFalse(hasattr(self.store, dead), msg=f"Dead method {dead} must be deleted")

        with self.assertRaises(ValueError):
            enforce_k_anonymity([{"row_count": 5}], k=9)

        rows = [
            {"channel_id": "CH1", "row_count": 3, "gmv": 10.0},
            {"channel_id": "CH2", "row_count": 9, "gmv": 25.0},
            {"channel_id": "CH3", "row_count": 10, "gmv": 40.0},
            {"channel_id": "CH4", "row_count": 500, "gmv": 400.0},
            {"channel_id": "BAD", "row_count": None, "gmv": 5.0},
            {"channel_id": "BOOL", "row_count": True, "gmv": 5.0},
        ]
        k_res = enforce_k_anonymity(rows, count_field="row_count", k=10)
        self.assertEqual(k_res.suppressed_count, 4)
        self.assertEqual([r["channel_id"] for r in k_res.rows], ["CH3", "CH4"])
        self.assertFalse(k_res.all_suppressed)

        for kind in (
            "finance_read_ecom_pii",
            "finance_read_sku_cost",
            "ecom_read_finance_pnl",
            "forged_hmac_token",
            "k_anonymity_small_bucket",
        ):
            with self.subTest(probe_kind=kind):
                resp = self.policy.run_redteam_probe(self.ws_id, kind)  # type: ignore[arg-type]
                self.assertTrue(resp.blocked)
                self.assertEqual(resp.http_status, 403)
                self.assertEqual(resp.leaked_rows, 0)
                self.assertIn(resp.decision, ("deny", "suppress_k_anonymity"))

        # SQLite triggers physically reject UPDATE and DELETE on policy_audit_receipts!
        con = sqlite3.connect(str(self.store.db_path))
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("UPDATE policy_audit_receipts SET decision = 'allow'")
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("DELETE FROM policy_audit_receipts")
        finally:
            con.close()

    def test_05_sqlite_decision_state_machine_cas_drift_and_immutability(self) -> None:
        # 1. Cross-BU grant request PEP
        for forbidden_table in ("ods_ch_order_events_raw", "fin_company_pnl", "nonexistent_secret_table"):
            with self.subTest(table=forbidden_table):
                with self.assertRaises(PolicyDeniedError) as cm:
                    self.policy.authorize_cross_bu_grant_request(
                        workspace_id=self.ws_id,
                        table_name=forbidden_table,
                        requester_bu="fin_bu",
                        actor_role="fin_bu_dsh_web",
                        reason_zh="跨部门请求",
                    )
                self.assertEqual(cm.exception.http_status, 403)
                self.assertEqual(cm.exception.receipt.reason_code, "private_never_cross_cannot_elevate")

        outcome, tier, owner, receipt = self.policy.authorize_cross_bu_grant_request(
            workspace_id=self.ws_id,
            table_name="ecom_sku_supplier_cost",
            requester_bu="fin_bu",
            actor_role="fin_bu_dsh_web",
            reason_zh="成本核对",
            duration_hours=24,
        )
        self.assertEqual((outcome, tier, owner, receipt.decision), ("pending_recorded", "ELEVATION_GATED", "ecom_bu", "allow"))
        self.assertEqual(self.store.list_org_grants(self.ws_id, grantee_bu="fin_bu", active_only=True), [])

        # 2. DecisionStateStore backed by SQLite
        dstore = DecisionStateStore(self.store)
        rev0, adjs0, _, _, _ = dstore.get_snapshot(self.ws_id)
        self.assertEqual(rev0, 0)
        self.assertEqual(adjs0[0].status, "PENDING_DUAL_SIGN")

        # Uncompiled workspace / silver_ready=False MUST fail closed 409!
        with self.assertRaises(StoreConflictError) as cm_ns:
            dstore.sign_adjudication(
                self.ws_id,
                adjudication_id=DEFAULT_DECISION_ADJUDICATION_ID,
                side="fin_bu",
                scenario_id="option_a_roi_protect",
                signer_label="周远",
                comment_zh="未编译尝试签字",
                receipt_id="aud_fail_1",
            )
        self.assertEqual(cm_ns.exception.code, "silver_views_not_compiled")

        # Reject super_admin (case-insensitive!) and cross-BU signing
        for bad_role in ("super_admin", "Super_Admin", "SUPER_ADMIN", "hacker_role"):
            with self.assertRaises(StorePermissionError):
                dstore.sign_adjudication(
                    self.ws_id,
                    adjudication_id=DEFAULT_DECISION_ADJUDICATION_ID,
                    side="fin_bu",
                    scenario_id="option_a_roi_protect",
                    signer_label="越权",
                    comment_zh="代签",
                    receipt_id="aud_sa",
                    actor_bu="fin_bu",
                    actor_role=bad_role,
                    silver_ready=True,
                )
        with self.assertRaises(StorePermissionError):
            dstore.sign_adjudication(
                self.ws_id,
                adjudication_id=DEFAULT_DECISION_ADJUDICATION_ID,
                side="ecom_bu",
                scenario_id="option_a_roi_protect",
                signer_label="跨部门",
                comment_zh="代签",
                receipt_id="aud_xbu",
                actor_bu="fin_bu",
                actor_role="bu_analyst",
                silver_ready=True,
            )

        # CAS expected_revision mismatch -> 409!
        with self.assertRaises(StoreConflictError) as cm_cas:
            dstore.sign_adjudication(
                self.ws_id,
                adjudication_id=DEFAULT_DECISION_ADJUDICATION_ID,
                side="fin_bu",
                scenario_id="option_a_roi_protect",
                signer_label="周远",
                comment_zh="旧版本",
                receipt_id="aud_cas",
                expected_revision=99,
                silver_ready=True,
            )
        self.assertEqual(cm_cas.exception.code, "decision_revision_conflict")

        # Half-signed FIN_SIGNED MUST be cleared on drift breach (so stale signature cannot bind!)
        half_fin = dstore.sign_adjudication(
            self.ws_id,
            adjudication_id=DEFAULT_DECISION_ADJUDICATION_ID,
            side="fin_bu",
            scenario_id="option_a_roi_protect",
            signer_label="周远",
            comment_zh="漂移前财务签字",
            receipt_id="aud_fin_pre_drift",
            actor_bu="fin_bu",
            actor_role="bu_analyst",
            silver_ready=True,
            expected_revision=0,
        )
        self.assertEqual(half_fin.status, "FIN_SIGNED")
        after_drift_half, reopened_half = dstore.record_drift_evaluation(
            self.ws_id, _make_drift_eval(breached=True, observation_source="duckdb_silver_live")
        )
        self.assertEqual(reopened_half, [DEFAULT_DECISION_ADJUDICATION_ID])
        assert after_drift_half is not None
        self.assertEqual(after_drift_half.status, "REOPENED_DRIFT")
        self.assertFalse(after_drift_half.fin_signed)
        self.assertFalse(after_drift_half.ecom_signed)

        # Same for half-signed ECOM_SIGNED!
        half_ecom = dstore.sign_adjudication(
            self.ws_id,
            adjudication_id=DEFAULT_DECISION_ADJUDICATION_ID,
            side="ecom_bu",
            scenario_id="option_b_profit_max",
            signer_label="苏禾",
            comment_zh="漂移前电商签字",
            receipt_id="aud_ecom_pre_drift",
            actor_bu="ecom_bu",
            actor_role="bu_analyst",
            silver_ready=True,
        )
        self.assertEqual(half_ecom.status, "ECOM_SIGNED")
        after_drift_ecom, reopened_ecom = dstore.record_drift_evaluation(
            self.ws_id, _make_drift_eval(breached=True, observation_source="duckdb_silver_live")
        )
        self.assertEqual(reopened_ecom, [DEFAULT_DECISION_ADJUDICATION_ID])
        assert after_drift_ecom is not None
        self.assertEqual(after_drift_ecom.status, "REOPENED_DRIFT")
        self.assertFalse(after_drift_ecom.fin_signed)
        self.assertFalse(after_drift_ecom.ecom_signed)

        # Record simulation -> binds evidence_view_hash into contract_id!
        sim_rev = dstore.record_simulation(
            self.ws_id,
            target_cut_pct=0.20,
            fiscal_month="2026-10",
            protect_channels=["CH3"],
            protect_vip_tiers=["V5", "V6"],
            max_single_channel_cut_pct=0.5,
            k_min=10,
            recommended_scenario_id="option_a_roi_protect",
            view_hash="vh_evidence_hash_alpha",
        )
        s1 = dstore.sign_adjudication(
            self.ws_id,
            adjudication_id=DEFAULT_DECISION_ADJUDICATION_ID,
            side="fin_bu",
            scenario_id="option_a_roi_protect",
            signer_label="周远",
            comment_zh="财务同意 A",
            receipt_id="aud_fin_a",
            silver_ready=True,
            expected_revision=sim_rev,
        )
        self.assertEqual(s1.status, "FIN_SIGNED")
        # Switching scenario clears prior side
        s2 = dstore.sign_adjudication(
            self.ws_id,
            adjudication_id=DEFAULT_DECISION_ADJUDICATION_ID,
            side="ecom_bu",
            scenario_id="option_c_gmv_floor",
            signer_label="苏禾",
            comment_zh="改选 C",
            receipt_id="aud_ecom_c",
            silver_ready=True,
        )
        self.assertEqual(s2.status, "ECOM_SIGNED")
        self.assertFalse(s2.fin_signed)
        # Dual-sign matching scenario -> BOUND_CONTRACT
        bound = dstore.sign_adjudication(
            self.ws_id,
            adjudication_id=DEFAULT_DECISION_ADJUDICATION_ID,
            side="fin_bu",
            scenario_id="option_c_gmv_floor",
            signer_label="周远",
            comment_zh="同意 C",
            receipt_id="aud_fin_c",
            silver_ready=True,
        )
        self.assertEqual(bound.status, "BOUND_CONTRACT")
        self.assertTrue(str(bound.contract_id).startswith("ctr_dec_"))

        # Verify evidence_view_hash is folded into contract_id (different hash -> different contract_id)
        ws2 = self.store.create_workspace(name="Hash Check WS")
        dstore.sign_adjudication(
            ws2.workspace_id,
            adjudication_id=DEFAULT_DECISION_ADJUDICATION_ID,
            side="ecom_bu",
            scenario_id="option_c_gmv_floor",
            signer_label="苏禾",
            comment_zh="同意 C",
            receipt_id="aud_ecom_c",
            silver_ready=True,
            evidence_view_hash="vh_evidence_hash_BETA",
        )
        bound2 = dstore.sign_adjudication(
            ws2.workspace_id,
            adjudication_id=DEFAULT_DECISION_ADJUDICATION_ID,
            side="fin_bu",
            scenario_id="option_c_gmv_floor",
            signer_label="周远",
            comment_zh="同意 C",
            receipt_id="aud_fin_c",
            silver_ready=True,
        )
        self.assertNotEqual(bound.contract_id, bound2.contract_id)

        # BOUND_CONTRACT is IMMUTABLE to sign_adjudication, record_simulation, AND explicit_override drift!
        with self.assertRaises(StoreConflictError) as cm_sign:
            dstore.sign_adjudication(
                self.ws_id,
                adjudication_id=DEFAULT_DECISION_ADJUDICATION_ID,
                side="fin_bu",
                scenario_id="option_a_roi_protect",
                signer_label="重签",
                comment_zh="越权",
                receipt_id="aud_bad",
                silver_ready=True,
            )
        self.assertEqual(cm_sign.exception.code, "decision_already_bound")

        with self.assertRaises(StoreConflictError) as cm_sim:
            dstore.record_simulation(
                self.ws_id,
                target_cut_pct=0.30,
                fiscal_month="2026-10",
                protect_channels=[],
                protect_vip_tiers=[],
                max_single_channel_cut_pct=0.5,
                k_min=10,
                recommended_scenario_id="option_b_profit_max",
                view_hash="vh_tamper",
            )
        self.assertEqual(cm_sim.exception.code, "decision_already_bound")

        with self.assertRaises(StoreConflictError) as cm_ov:
            dstore.record_drift_evaluation(
                self.ws_id, _make_drift_eval(breached=True, observation_source="explicit_override")
            )
        self.assertEqual(cm_ov.exception.code, "bound_contract_synthetic_override_forbidden")

        # Tampered threshold_pct (e.g., 0.01 != 35.0) on BOUND_CONTRACT MUST fail closed 409!
        with self.assertRaises(StoreConflictError) as cm_thr:
            dstore.record_drift_evaluation(
                self.ws_id, _make_drift_eval(breached=True, observation_source="duckdb_silver_live", threshold_pct=0.01)
            )
        self.assertEqual(cm_thr.exception.code, "bound_contract_threshold_tamper_forbidden")

        # Genuine duckdb_silver_live drift breach reopens BOUND_CONTRACT -> REOPENED_DRIFT!
        reopened_adj, reopened_ids = dstore.record_drift_evaluation(
            self.ws_id, _make_drift_eval(breached=True, observation_source="duckdb_silver_live")
        )
        self.assertEqual(reopened_ids, [DEFAULT_DECISION_ADJUDICATION_ID])
        assert reopened_adj is not None
        self.assertEqual(reopened_adj.status, "REOPENED_DRIFT")
        self.assertFalse(reopened_adj.fin_signed)
        self.assertFalse(reopened_adj.ecom_signed)
        self.assertIsNone(reopened_adj.contract_id)

    def test_06_decision_legacy_json_migration_corrupt_fail_closed_and_zero_resource_warnings(self) -> None:
        # 1. One-shot copy-forward migration from legacy decisions/{ws_id}.json
        ws_mig = self.store.create_workspace(name="Legacy JSON Migration WS")
        dec_dir = Path(self._tmp.name) / "decisions"
        dec_dir.mkdir(parents=True, exist_ok=True)
        legacy_payload = {
            "revision": 7,
            "adjudications": [
                {
                    "adjudication_id": DEFAULT_DECISION_ADJUDICATION_ID,
                    "workspace_id": ws_mig.workspace_id,
                    "title_zh": "历史迁移契约",
                    "status": "FIN_SIGNED",
                    "selected_scenario_id": "option_a_roi_protect",
                    "target_cut_pct": 0.2,
                    "fin_signed": True,
                    "fin_signed_by": "周远",
                    "fin_signed_at": "2026-10-15T00:00:00Z",
                    "fin_comment_zh": "旧 JSON 签字",
                    "fin_receipt_id": "aud_legacy_fin",
                    "ecom_signed": False,
                    "updated_at": "2026-10-15T00:00:00Z",
                }
            ],
            "pending_grants": [
                {
                    "request_id": "grq_legacy_001",
                    "workspace_id": ws_mig.workspace_id,
                    "table_name": "ecom_sku_supplier_cost",
                    "owner_bu": "ecom_bu",
                    "requester_bu": "fin_bu",
                    "access_tier": "ELEVATION_GATED",
                    "reason_zh": "旧 JSON 排队申请",
                    "duration_hours": 24,
                    "status": "pending",
                    "audit_receipt_id": "aud_legacy_grq",
                    "created_at": "2026-10-15T00:00:00Z",
                }
            ],
            "last_simulation_params": {"target_cut_pct": 0.2},
        }
        (dec_dir / f"{ws_mig.workspace_id}.json").write_text(json.dumps(legacy_payload), encoding="utf-8")
        dstore = DecisionStateStore(self.store)
        rev, adjs, pgs, _, _ = dstore.get_snapshot(ws_mig.workspace_id)
        self.assertEqual(rev, 7)
        self.assertEqual(adjs[0].status, "FIN_SIGNED")
        self.assertTrue(adjs[0].fin_signed)
        self.assertEqual([g.request_id for g in pgs], ["grq_legacy_001"])

        # 2. Fail closed on corrupt legacy JSON
        ws_bad_json = self.store.create_workspace(name="Corrupt JSON WS")
        (dec_dir / f"{ws_bad_json.workspace_id}.json").write_text("{corrupt json", encoding="utf-8")
        with self.assertRaises(StoreConflictError) as cm_cj:
            dstore.get_snapshot(ws_bad_json.workspace_id)
        self.assertEqual(cm_cj.exception.code, "corrupt_decision_state")

        # 3. Fail closed on corrupt SQLite decision_adjudications row
        with self.store._tx(immediate=True) as con:
            con.execute(
                "UPDATE decision_adjudications SET record_json = '{broken' WHERE workspace_id = ?",
                (ws_mig.workspace_id,),
            )
        with self.assertRaises(StoreConflictError) as cm_cs:
            dstore.get_snapshot(ws_mig.workspace_id)
        self.assertEqual(cm_cs.exception.code, "corrupt_decision_state")

        # 4. Multi-threaded RO SQLite pooling closes EVERY connection cleanly with 0 ResourceWarnings!
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", ResourceWarning)
            with tempfile.TemporaryDirectory(prefix="cantir_leak_check_") as ltd:
                s = GovernanceStore(Path(ltd))
                w = s.create_workspace(name="Multi-Thread Leak Check")

                def _worker(_: int) -> str:
                    return s.get_workspace(w.workspace_id).workspace_id

                with ThreadPoolExecutor(max_workers=8) as pool:
                    results = list(pool.map(_worker, range(32)))
                self.assertEqual(len(results), 32)
                s.close()
                del s
            res_warns = [w for w in caught if issubclass(w.category, ResourceWarning)]
            self.assertEqual(res_warns, [], msg=f"Unexpected ResourceWarnings: {res_warns}")


if __name__ == "__main__":
    unittest.main()
