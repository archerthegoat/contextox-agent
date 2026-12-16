"""Security unit tests for the Authoritative Policy Enforcement Point (PEP),
HMAC-SHA256 capability tokens, 4-tier isolation, k-anonymity, and SQLite audit immutability.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest

from contextox.policy import (
    DEFAULT_DECISION_ADJUDICATION_ID,
    DecisionStateStore,
    PolicyDeniedError,
    PolicyEngine,
    PolicyTokenError,
    enforce_k_anonymity,
    strip_forbidden_columns,
)
from contextox.store import GovernanceStore, StoreConflictError


class PolicyAndPepTests(unittest.TestCase):
    """Fail-closed PEP, HMAC token, 4-tier matrix, k-anonymity, and immutable audit tests."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="cantir_pep_test_")
        self.store = GovernanceStore(Path(self._tmp.name))
        self.policy = PolicyEngine(self.store)
        self.ws = self.store.create_workspace(name="PEP Security Workspace")
        self.ws_id = self.ws.workspace_id

    def tearDown(self) -> None:
        self.store.close()
        self._tmp.cleanup()

    def test_01_hmac_mint_verify_and_fail_closed_negatives(self) -> None:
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

    def test_02_private_never_cross_zero_leakage_and_audit_receipts(self) -> None:
        fin_tok = self.policy.mint_token(workspace_id=self.ws_id, bu_id="fin_bu")
        ecom_tok = self.policy.mint_token(workspace_id=self.ws_id, bu_id="ecom_bu")
        med_tok = self.policy.mint_token(workspace_id=self.ws_id, bu_id="federation_mediator")

        # Cross-BU PRIVATE_NEVER_CROSS attempts must ALL be denied + logged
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

        # Owner BU local read IS allowed
        own_ok = self.policy.authorize(
            token=ecom_tok,
            tool_name="de_profile_dataset",
            target_resource="ods_ch_order_events_raw",
            raw_row_access=True,
        )
        self.assertTrue(own_ok.allowed)
        self.assertEqual(own_ok.http_status, 200)
        self.assertEqual(own_ok.receipt.decision, "allow")

        receipts = self.store.list_policy_audit_receipts(self.ws_id)
        self.assertEqual(len(receipts), len(cross_attempts) + 1)

    def test_03_elevation_gated_requires_unexpired_grant_and_forbids_raw_rows(self) -> None:
        fin_tok = self.policy.mint_token(workspace_id=self.ws_id, bu_id="fin_bu")

        # Without grant -> blocked
        denied = self.policy.authorize(
            token=fin_tok,
            tool_name="de_profile_dataset",
            target_resource="ecom_sku_supplier_cost",
            raw_row_access=False,
        )
        self.assertFalse(denied.allowed)
        self.assertEqual(denied.reason_code, "elevation_grant_required")

        # Grant active bucketed ratio access for 1 hour
        expires = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat().replace("+00:00", "Z")
        grant = self.store.create_cross_bu_grant(
            workspace_id=self.ws_id,
            owner_bu="ecom_bu",
            grantee_bu="fin_bu",
            target_resource="ecom_sku_supplier_cost",
            expires_at=expires,
            granted_by="ecom_bu_owner",
            aggregation_only=True,
            k_anonymity_min=10,
        )

        # Raw row access STILL blocked even with active grant!
        raw_denied = self.policy.authorize(
            token=fin_tok,
            tool_name="gov_test_raw_table_access",
            target_resource="ecom_sku_supplier_cost",
            raw_row_access=True,
        )
        self.assertFalse(raw_denied.allowed)
        self.assertEqual(raw_denied.reason_code, "elevation_grant_raw_rows_forbidden")

        # Aggregate bucketed ratio read IS allowed with k>=10
        agg_ok = self.policy.authorize(
            token=fin_tok,
            tool_name="de_sku_margin_bucket",
            target_resource="ecom_sku_supplier_cost",
            raw_row_access=False,
        )
        self.assertTrue(agg_ok.allowed)
        self.assertTrue(agg_ok.aggregation_only)
        self.assertGreaterEqual(agg_ok.k_anonymity_min or 0, 10)
        self.assertEqual(agg_ok.grant_id, grant.grant_id)

        # Revoking grant immediately re-blocks access!
        self.store.revoke_cross_bu_grant(self.ws_id, grant.grant_id)
        after_revoke = self.policy.authorize(
            token=fin_tok,
            tool_name="de_sku_margin_bucket",
            target_resource="ecom_sku_supplier_cost",
            raw_row_access=False,
        )
        self.assertFalse(after_revoke.allowed)
        self.assertEqual(after_revoke.reason_code, "elevation_grant_required")

    def test_04_k_anonymity_and_forbidden_column_stripping(self) -> None:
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

        dirty_rows = [
            {
                "channel_id": "CH1",
                "user_phone": "13800001111",
                "user_address": "Secret Addr",
                "supplier_unit_cost_cny": 12.5,
                "exec_payroll": 999999,
                "net_rev_wan": 690.0,
            }
        ]
        cleaned, stripped = strip_forbidden_columns(dirty_rows)
        self.assertEqual(cleaned, [{"channel_id": "CH1", "net_rev_wan": 690.0}])
        self.assertEqual(
            set(stripped),
            {"user_phone", "user_address", "supplier_unit_cost_cny", "exec_payroll"},
        )

    def test_05_redteam_probes_and_sqlite_audit_immutability(self) -> None:
        all_kinds = (
            "finance_read_ecom_pii",
            "finance_read_sku_cost",
            "ecom_read_finance_pnl",
            "forged_hmac_token",
            "k_anonymity_small_bucket",
        )
        for kind in all_kinds:
            with self.subTest(probe_kind=kind):
                resp = self.policy.run_redteam_probe(self.ws_id, kind)  # type: ignore[arg-type]
                self.assertTrue(resp.blocked)
                self.assertEqual(resp.http_status, 403)
                self.assertEqual(resp.leaked_rows, 0)
                self.assertIn(resp.decision, ("deny", "suppress_k_anonymity"))

        # Verify SQLite triggers physically reject UPDATE and DELETE on policy_audit_receipts!
        con = sqlite3.connect(str(self.store.db_path))
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("UPDATE policy_audit_receipts SET decision = 'allow'")
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("DELETE FROM policy_audit_receipts")
        finally:
            con.close()

    def test_06_cross_bu_grant_request_pep_and_decision_state_store(self) -> None:
        # 1. PRIVATE_NEVER_CROSS and unknown tables fail closed 403 + immutable deny receipt!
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
                self.assertEqual(cm.exception.receipt.decision, "deny")
                self.assertEqual(cm.exception.receipt.reason_code, "private_never_cross_cannot_elevate")

        # 2. ELEVATION_GATED records pending request (NEVER auto-grants!)
        outcome, tier, owner, receipt = self.policy.authorize_cross_bu_grant_request(
            workspace_id=self.ws_id,
            table_name="ecom_sku_supplier_cost",
            requester_bu="fin_bu",
            actor_role="fin_bu_dsh_web",
            reason_zh="成本核对",
            duration_hours=24,
        )
        self.assertEqual(outcome, "pending_recorded")
        self.assertEqual(tier, "ELEVATION_GATED")
        self.assertEqual(owner, "ecom_bu")
        self.assertEqual(receipt.decision, "allow")
        self.assertEqual(self.store.list_org_grants(self.ws_id, grantee_bu="fin_bu", active_only=True), [])

        # 3. BOUNDARY_AGGREGATE returns not_needed
        outcome_agg, tier_agg, _, _ = self.policy.authorize_cross_bu_grant_request(
            workspace_id=self.ws_id,
            table_name="ods_erp_returns_clawbacks_raw",
            requester_bu="fin_bu",
            actor_role="fin_bu_dsh_web",
            reason_zh="退货率聚合",
        )
        self.assertEqual(outcome_agg, "not_needed")
        self.assertEqual(tier_agg, "BOUNDARY_AGGREGATE")

        # 4. DecisionStateStore single-side -> dual-side BOUND_CONTRACT -> drift REOPENED_DRIFT
        dstore = DecisionStateStore(Path(self._tmp.name))
        rev0, adjs0, _, _, _ = dstore.get_snapshot(self.ws_id)
        self.assertEqual(rev0, 0)
        self.assertEqual(adjs0[0].adjudication_id, DEFAULT_DECISION_ADJUDICATION_ID)
        self.assertEqual(adjs0[0].status, "PENDING_DUAL_SIGN")

        after_fin = dstore.sign_adjudication(
            self.ws_id,
            adjudication_id=DEFAULT_DECISION_ADJUDICATION_ID,
            side="fin_bu",
            scenario_id="option_a_roi_protect",
            signer_label="周远",
            comment_zh="财务确认",
            receipt_id="aud_fin_1",
        )
        self.assertEqual(after_fin.status, "FIN_SIGNED")
        self.assertTrue(after_fin.fin_signed)
        self.assertFalse(after_fin.ecom_signed)
        self.assertIsNone(after_fin.contract_id)

        # Switching scenario_id on opposite side clears prior side's signature (NEVER binds mismatched scenarios!)
        switched_ecom = dstore.sign_adjudication(
            self.ws_id,
            adjudication_id=DEFAULT_DECISION_ADJUDICATION_ID,
            side="ecom_bu",
            scenario_id="option_c_gmv_floor",
            signer_label="苏禾",
            comment_zh="提议改选方案 C",
            receipt_id="aud_ecom_switch",
        )
        self.assertEqual(switched_ecom.status, "ECOM_SIGNED")
        self.assertEqual(switched_ecom.selected_scenario_id, "option_c_gmv_floor")
        self.assertFalse(switched_ecom.fin_signed)
        self.assertIsNone(switched_ecom.fin_signed_by)
        self.assertIsNone(switched_ecom.fin_signed_at)
        self.assertIsNone(switched_ecom.fin_receipt_id)
        self.assertEqual(switched_ecom.fin_comment_zh, "")
        self.assertTrue(switched_ecom.ecom_signed)
        self.assertIsNone(switched_ecom.contract_id)

        # Both sides signing the exact same scenario_id binds the contract!
        after_both = dstore.sign_adjudication(
            self.ws_id,
            adjudication_id=DEFAULT_DECISION_ADJUDICATION_ID,
            side="fin_bu",
            scenario_id="option_c_gmv_floor",
            signer_label="周远",
            comment_zh="财务同意方案 C",
            receipt_id="aud_fin_2",
        )
        self.assertEqual(after_both.status, "BOUND_CONTRACT")
        self.assertEqual(after_both.selected_scenario_id, "option_c_gmv_floor")
        self.assertTrue(after_both.fin_signed and after_both.ecom_signed)
        self.assertIsNotNone(after_both.contract_id)
        self.assertTrue(str(after_both.contract_id).startswith("ctr_dec_"))

        # Once BOUND_CONTRACT, ANY further sign call (different or same scenario) MUST fail closed 409!
        for attempt_side, attempt_scenario in (
            ("fin_bu", "option_a_roi_protect"),
            ("ecom_bu", "option_b_profit_max"),
            ("fin_bu", "option_c_gmv_floor"),
        ):
            with self.subTest(side=attempt_side, scenario_id=attempt_scenario):
                with self.assertRaises(StoreConflictError) as cm_bound:
                    dstore.sign_adjudication(
                        self.ws_id,
                        adjudication_id=DEFAULT_DECISION_ADJUDICATION_ID,
                        side=attempt_side,  # type: ignore[arg-type]
                        scenario_id=attempt_scenario,  # type: ignore[arg-type]
                        signer_label="重签尝试",
                        comment_zh="尝试单侧改绑",
                        receipt_id="aud_should_not_persist",
                    )
                self.assertEqual(cm_bound.exception.code, "decision_already_bound")

        # Persisted contract remains completely unchanged after rejected re-sign attempts
        _, adjs_after, _, _, _ = dstore.get_snapshot(self.ws_id)
        self.assertEqual(adjs_after[0].status, "BOUND_CONTRACT")
        self.assertEqual(adjs_after[0].contract_id, after_both.contract_id)
        self.assertEqual(adjs_after[0].selected_scenario_id, "option_c_gmv_floor")


if __name__ == "__main__":
    unittest.main()
