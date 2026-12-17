"""Comprehensive unittest suite for Demo v0.2/v0.3 DA Attribution, K-Anonymity Hardening,
Wave 3 SKU Quantile Drilldown, Pre-Aggregated Silver Summaries & DS Budget-Cut Sandbox.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import duckdb

from contextox.analytics_duckdb import (
    ALLOWED_METRICS,
    AnalyticsError,
    da_cohort_breakdown,
    da_query_contract_metric,
    da_sku_cost_quantile_drilldown,
    da_variance_waterfall,
    load_channel_live_profiles,
)
from contextox.cleansing import compile_silver_views, propose_cleansing_plan
from contextox.data_seed import seed_finance_ecom_v2
from contextox.ds_sandbox import (
    ds_fit_channel_elasticity,
    ds_register_drift_guard,
    ds_simulate_budget_scenarios,
    fit_power_law_log_log_ols,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _materialize_silver_db(view_db_path: Path, mat_db_path: Path) -> None:
    """Copy all `silver_ecom.*` and `silver_fin.*` objects into a separate DB as materialized TABLEs."""
    con = duckdb.connect(str(mat_db_path))
    try:
        con.execute("SET threads = 1")
        src_lit = "'" + str(view_db_path).replace("'", "''") + "'"
        con.execute(f"ATTACH {src_lit} AS src_views (READ_ONLY)")
        for schema in ("silver_ecom", "silver_fin"):
            con.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
            objs = con.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_catalog = 'src_views' AND table_schema = ? ORDER BY table_name",
                [schema],
            ).fetchall()
            for (tbl_name,) in objs:
                con.execute(f"CREATE OR REPLACE TABLE {schema}.{tbl_name} AS SELECT * FROM src_views.{schema}.{tbl_name}")
        con.execute("DETACH src_views")
    finally:
        con.close()


class DaDsSandboxTests(unittest.TestCase):
    """End-to-end deterministic verification of `analytics_duckdb.py` and `ds_sandbox.py`."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="contextox_da_ds_")
        tmp_root = Path(cls._tmp.name)
        cls.data_dir = tmp_root / "finance-ecom-v2"
        cls.view_db_path = tmp_root / "analytics_views.duckdb"
        cls.table_db_path = tmp_root / "analytics_tables.duckdb"
        cls.partial_db_path = tmp_root / "analytics_partial.duckdb"
        cls.degenerate_db_path = tmp_root / "analytics_degenerate.duckdb"
        cls.legacy_fallback_db_path = tmp_root / "analytics_legacy_fallback.duckdb"

        cls.manifest = seed_finance_ecom_v2(cls.data_dir, seed=42)
        ecom_plan = propose_cleansing_plan(cls.data_dir, "ecom_bu")
        fin_plan = propose_cleansing_plan(cls.data_dir, "fin_bu")

        compile_silver_views(cls.data_dir, "ecom_bu", ecom_plan, cls.view_db_path)
        compile_silver_views(cls.data_dir, "fin_bu", fin_plan, cls.view_db_path)

        _materialize_silver_db(cls.view_db_path, cls.table_db_path)
        compile_silver_views(cls.data_dir, "ecom_bu", ecom_plan, cls.partial_db_path)

        # Degenerate DB (only 2 daily AD_SPEND dates per channel) for OLS fallback tests
        _materialize_silver_db(cls.view_db_path, cls.degenerate_db_path)
        dcon = duckdb.connect(str(cls.degenerate_db_path))
        try:
            dcon.execute(
                "DELETE FROM silver_ecom.event_fact WHERE event_type = 'AD_SPEND' "
                "AND CAST(event_ts_shanghai AS DATE) NOT IN (DATE '2026-10-03', DATE '2026-10-04')"
            )
            dcon.execute(
                "UPDATE silver_ecom.daily_channel_summary SET direct_spend_wan = 0.0 "
                "WHERE order_date NOT IN (DATE '2026-10-03', DATE '2026-10-04')"
            )
        finally:
            dcon.close()

        # Legacy DB without pre-aggregated summary tables (tests transparent event_fact fallback!)
        _materialize_silver_db(cls.view_db_path, cls.legacy_fallback_db_path)
        lcon = duckdb.connect(str(cls.legacy_fallback_db_path))
        try:
            lcon.execute("DROP TABLE silver_ecom.daily_channel_summary")
            lcon.execute("DROP TABLE silver_ecom.monthly_vip_summary")
        finally:
            lcon.close()

        cls.initial_view_db_hash = _sha256_file(cls.view_db_path)
        cls.initial_table_db_hash = _sha256_file(cls.table_db_path)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_01_da_variance_waterfall_exact_reconciliation_and_inversion(self) -> None:
        wf = da_variance_waterfall(self.view_db_path, bridge_type="all", fiscal_month="2026-10", k_min=10)
        self.assertAlmostEqual(wf.ecom_gmv_wan, 3200.00, delta=0.01)
        self.assertAlmostEqual(wf.ecom_valid_order_wan, 2640.00, delta=0.01)
        self.assertAlmostEqual(wf.fin_net_recognized_rev_wan, 2190.00, delta=0.01)
        self.assertEqual(len(wf.revenue_waterfall), 7)
        rev_by_id = {s.step_id: s for s in wf.revenue_waterfall}
        self.assertAlmostEqual(rev_by_id["ecom_gmv"].cumulative_wan, 3200.00, delta=0.01)
        self.assertAlmostEqual(rev_by_id["platform_coupon"].delta_wan, -230.00, delta=0.01)
        self.assertAlmostEqual(rev_by_id["pre_ship_cancel_7d"].delta_wan, -330.00, delta=0.01)
        self.assertAlmostEqual(rev_by_id["ecom_valid_sales"].cumulative_wan, 2640.00, delta=0.01)
        self.assertAlmostEqual(rev_by_id["post_delivery_return_t8_t21"].delta_wan, -365.00, delta=0.01)
        self.assertAlmostEqual(rev_by_id["in_transit_deferral_3d"].delta_wan, -85.00, delta=0.01)
        self.assertAlmostEqual(rev_by_id["fin_net_recognized_revenue"].cumulative_wan, 2190.00, delta=0.01)

        self.assertFalse(wf.v6_t30_exemption_impact.suppressed)
        self.assertEqual(wf.v6_t30_exemption_impact.v6_sample_count, 3162)
        self.assertAlmostEqual(wf.v6_t30_exemption_impact.v6_gmv_wan, 310.88, delta=0.01)
        self.assertAlmostEqual(wf.v6_t30_exemption_impact.historical_late_clawback_rate_pct, 1.10, delta=0.01)
        self.assertAlmostEqual(wf.v6_t30_exemption_impact.estimated_v6_t30_exemption_reserve_wan, 3.42, delta=0.01)

        self.assertAlmostEqual(wf.ecom_direct_ad_spend_wan, 1000.00, delta=0.01)
        self.assertAlmostEqual(wf.fin_kol_accrual_wan, 140.00, delta=0.01)
        self.assertAlmostEqual(wf.fin_accrued_mktg_wan, 1140.00, delta=0.01)
        self.assertAlmostEqual(wf.ecom_gmv_roi, 3.20, delta=0.01)
        self.assertAlmostEqual(wf.fin_net_roi, 1.92, delta=0.01)
        self.assertAlmostEqual(wf.roi_illusion_gap, -1.28, delta=0.01)
        self.assertAlmostEqual(wf.cm2_margin_wan, 95.00, delta=0.01)
        self.assertEqual(len(wf.marketing_waterfall), 3)

        self.assertTrue(wf.ranking_inversion_detected)
        by_ch = {c.channel_id: c for c in wf.channel_breakdown}
        self.assertEqual({cid: (c.ecom_rank, c.fin_rank) for cid, c in by_ch.items()}, {"CH1": (1, 4), "CH2": (2, 3), "CH3": (3, 1), "CH4": (4, 2)})

        rev_only = da_variance_waterfall(self.view_db_path, bridge_type="revenue", fiscal_month="2026-10")
        self.assertEqual(len(rev_only.revenue_waterfall), 7)
        self.assertEqual(rev_only.marketing_waterfall, [])
        mktg_only = da_variance_waterfall(self.view_db_path, bridge_type="marketing", fiscal_month="2026-10")
        self.assertEqual(mktg_only.revenue_waterfall, [])
        self.assertEqual(len(mktg_only.marketing_waterfall), 3)

        self.assertEqual(wf.evidence_ref.contract_version_id, "baseline")
        self.assertEqual(len(wf.evidence_ref.view_hash), 64)
        self.assertEqual(len(wf.evidence_ref.query_fingerprint), 64)
        self.assertEqual(wf.evidence_ref.k_min, 10)

    def test_02_view_and_materialized_table_produce_identical_outputs_and_hashes(self) -> None:
        self.assertEqual(
            da_variance_waterfall(self.view_db_path, fiscal_month="2026-10", k_min=10).model_dump(),
            da_variance_waterfall(self.table_db_path, fiscal_month="2026-10", k_min=10).model_dump(),
        )
        self.assertEqual(
            da_query_contract_metric(self.view_db_path, "net_roi", group_by="channel_id", fiscal_month="2026-10").model_dump(),
            da_query_contract_metric(self.table_db_path, "net_roi", group_by="channel_id", fiscal_month="2026-10").model_dump(),
        )
        self.assertEqual(
            ds_simulate_budget_scenarios(self.view_db_path, target_cut_pct=0.20, fiscal_month="2026-10").model_dump(),
            ds_simulate_budget_scenarios(self.table_db_path, target_cut_pct=0.20, fiscal_month="2026-10").model_dump(),
        )
        self.assertEqual(
            ds_register_drift_guard(self.view_db_path).model_dump(),
            ds_register_drift_guard(self.table_db_path).model_dump(),
        )

    def test_03_da_query_contract_metric_all_metrics_and_k_anonymity(self) -> None:
        expected_portfolio = {
            "gmv_wan": 3200.00, "valid_order_wan": 2640.00, "net_recognized_rev_wan": 2190.00,
            "direct_ad_spend_wan": 1000.00, "accrued_mktg_wan": 1140.00, "kol_accrual_wan": 140.00,
            "net_roi": 1.92, "gmv_roi": 3.20, "return_rate_pct": 21.72,
            "cm2_margin_wan": 95.00, "pre_mktg_gross_margin_wan": 1235.00,
        }
        self.assertEqual(set(expected_portfolio.keys()), set(ALLOWED_METRICS))
        for metric, expected_val in expected_portfolio.items():
            with self.subTest(metric=metric):
                res = da_query_contract_metric(self.table_db_path, metric, group_by="channel_id", fiscal_month="2026-10", k_min=10)
                self.assertEqual(len(res.rows), 4)
                self.assertEqual(res.suppressed_bucket_count, 0)
                self.assertAlmostEqual(res.portfolio_value, expected_val, delta=0.02)

        trend = da_query_contract_metric(self.table_db_path, "return_rate_pct", group_by="fiscal_month", fiscal_month="all", channel_filter="CH1")
        self.assertEqual(len(trend.rows), 13)
        by_month = {r.bucket_key: r.value for r in trend.rows}
        self.assertAlmostEqual(by_month["2026-10"], 35.38, delta=0.02)
        self.assertAlmostEqual(by_month["2026-11"], 49.50, delta=0.01)

        partial = da_query_contract_metric(self.table_db_path, "gmv_wan", group_by="channel_id", fiscal_month="2026-10", k_min=6500)
        self.assertEqual([r.bucket_key for r in partial.rows], ["CH1", "CH3"])
        self.assertEqual(partial.suppressed_bucket_count, 2)
        self.assertAlmostEqual(partial.portfolio_value, 2040.00, delta=0.01)

        blocked = da_query_contract_metric(self.table_db_path, "net_recognized_rev_wan", group_by="channel_id", fiscal_month="2026-10", k_min=20000)
        self.assertEqual(blocked.rows, [])
        self.assertEqual(blocked.suppressed_bucket_count, 4)
        self.assertTrue(blocked.all_suppressed)
        self.assertIsNone(blocked.portfolio_value)

        v6_port = da_query_contract_metric(self.table_db_path, "return_rate_pct", group_by="portfolio", fiscal_month="2026-10", vip_tier_filter="V6")
        self.assertEqual(len(v6_port.rows), 1)
        self.assertEqual(v6_port.rows[0].bucket_key, "ALL_V6")
        self.assertLess(v6_port.rows[0].value, 6.0)

    def test_04_da_cohort_breakdown_channels_vip_and_months(self) -> None:
        vip = da_cohort_breakdown(self.table_db_path, dimension="vip_tier", fiscal_month="2026-10", k_min=10)
        self.assertEqual([c.cohort_key for c in vip.cohorts], ["V1", "V2", "V3", "V4", "V5", "V6"])
        self.assertEqual(vip.suppressed_bucket_count, 0)
        self.assertEqual(vip.total_sample_count, 28000)
        self.assertAlmostEqual(sum(c.gmv_wan for c in vip.cohorts), 3200.00, delta=0.10)
        self.assertAlmostEqual(sum(c.net_recognized_rev_wan for c in vip.cohorts), 2190.00, delta=0.10)
        self.assertAlmostEqual(sum(c.cm2_margin_wan for c in vip.cohorts), 95.00, delta=0.15)

        by_tier = {c.cohort_key: c for c in vip.cohorts}
        self.assertEqual(by_tier["V5"].protection_tag, "PROTECT_VIP_RETENTION")
        self.assertEqual(by_tier["V6"].protection_tag, "PROTECT_VIP_T30_EXEMPTION")
        self.assertLess(by_tier["V5"].return_rate_pct, 6.0)
        self.assertLess(by_tier["V6"].return_rate_pct, 6.0)

        vip_high_k = da_cohort_breakdown(self.table_db_path, dimension="vip_tier", fiscal_month="2026-10", k_min=4000)
        self.assertGreater(vip_high_k.suppressed_bucket_count, 0)
        for row in vip_high_k.cohorts:
            self.assertGreaterEqual(row.sample_count, 4000)

        ch = da_cohort_breakdown(self.table_db_path, dimension="channel_id", fiscal_month="2026-10", k_min=10)
        by_ch = {c.cohort_key: c for c in ch.cohorts}
        self.assertEqual(by_ch["CH4"].protection_tag, "PROTECT_PRIVATE_DOMAIN")
        self.assertEqual(by_ch["CH1"].protection_tag, "NEGATIVE_CM2_HIGH_RETURN")

    def test_05_ds_fit_channel_elasticity_ols_and_degenerate_guards(self) -> None:
        xs = [5.0, 8.0, 12.0, 18.0, 25.0, 40.0]
        ys = [2.5 * (x ** 0.65) for x in xs]
        a, beta, r2, n, is_deg = fit_power_law_log_log_ols(xs, ys)
        self.assertFalse(is_deg)
        self.assertEqual(n, 6)
        self.assertAlmostEqual(a, 2.5, delta=1e-6)
        self.assertAlmostEqual(beta, 0.65, delta=1e-6)
        self.assertAlmostEqual(r2, 1.0, delta=1e-6)

        for bad_x, bad_y in [([], []), ([10.0, 20.0], [30.0, 40.0]), ([0.0, 0.0, 0.0, -5.0], [10.0, 20.0, 30.0, 40.0]), ([10.0, 10.0, 10.0, 10.0], [15.0, 18.0, 22.0, 25.0])]:
            self.assertTrue(fit_power_law_log_log_ols(bad_x, bad_y)[4])

        rep = ds_fit_channel_elasticity(self.table_db_path, fiscal_month="2026-10", k_min=10)
        self.assertEqual(len(rep.channels), 4)
        by_ch = {c.channel_id: c for c in rep.channels}
        self.assertLess(by_ch["CH1"].marginal_cm2_per_wan, 0.0)
        self.assertGreater(by_ch["CH3"].marginal_cm2_per_wan, 0.0)
        self.assertGreater(by_ch["CH4"].marginal_cm2_per_wan, 0.0)

        deg_rep = ds_fit_channel_elasticity(self.degenerate_db_path, fiscal_month="2026-10", k_min=10)
        self.assertEqual(len(deg_rep.channels), 4)
        for fit in deg_rep.channels:
            self.assertEqual(fit.fit_status, "fallback_degenerate")
            self.assertLess(fit.sample_days, 3)

    def test_06_ds_simulate_budget_scenarios_deterministic_and_pareto(self) -> None:
        sim_1 = ds_simulate_budget_scenarios(self.table_db_path, target_cut_pct=0.20, fiscal_month="2026-10")
        sim_2 = ds_simulate_budget_scenarios(self.table_db_path, target_cut_pct=0.20, fiscal_month="2026-10")
        self.assertEqual(sim_1.model_dump(), sim_2.model_dump())

        self.assertAlmostEqual(sim_1.baseline_spend_wan, 1140.00, delta=0.01)
        self.assertAlmostEqual(sim_1.target_cut_wan, 228.00, delta=0.01)
        self.assertEqual(sim_1.recommended_scenario_id, "option_a_roi_protect")
        by_id = {s.scenario_id: s for s in sim_1.scenarios}

        for s in sim_1.scenarios:
            self.assertAlmostEqual(s.after_total_spend_wan, 912.00, delta=0.15)
            self.assertTrue(s.constraints_checked.budget_target_met)

        flat, opt_a, opt_b, opt_c = by_id["flat_cut"], by_id["option_a_roi_protect"], by_id["option_b_profit_max"], by_id["option_c_gmv_floor"]
        self.assertFalse(flat.constraints_checked.all_passed)
        self.assertTrue(opt_a.constraints_checked.all_passed)
        self.assertGreaterEqual(opt_b.projected_cm2_wan, opt_a.projected_cm2_wan)
        self.assertGreater(opt_a.projected_cm2_wan, opt_c.projected_cm2_wan)
        self.assertGreater(opt_c.projected_cm2_wan, flat.projected_cm2_wan)

        with self.assertRaises(AnalyticsError) as ctx:
            ds_simulate_budget_scenarios(self.table_db_path, target_cut_pct=0.20, protect_channels=("CH1", "CH2", "CH3", "CH4"))
        self.assertEqual(ctx.exception.code, "infeasible_budget_constraints")

    def test_07_ds_register_drift_guard_november_breach_and_ok_cases(self) -> None:
        breach = ds_register_drift_guard(self.table_db_path, metric_name="return_rate_pct", threshold_pct=35.0, baseline_month="2026-10", observed_month="2026-11", freeze_budget_wan=60.0)
        self.assertEqual(breach.status, "DRIFT_BREACH_HIGH")
        self.assertTrue(breach.breached)
        self.assertAlmostEqual(breach.baseline_value, 35.38, delta=0.02)
        self.assertAlmostEqual(breach.observed_value, 49.50, delta=0.01)
        self.assertAlmostEqual(breach.freeze_budget_wan, 60.00, delta=0.01)
        self.assertIn("49.50%", breach.recommended_action)
        self.assertIn("35.38%", breach.recommended_action)
        self.assertIn("+14.12%", breach.recommended_action)
        self.assertIn("35.00%", breach.recommended_action)
        self.assertNotIn("DRIFT_BREACH_HIGH", breach.recommended_action)
        self.assertNotIn("高危漂移熔断（高危漂移熔断）", breach.recommended_action)

        ok_ch4 = ds_register_drift_guard(self.table_db_path, channel_id="CH4")
        self.assertEqual(ok_ch4.status, "OK")
        self.assertAlmostEqual(ok_ch4.observed_value, 5.24, delta=0.02)

        override_ok = ds_register_drift_guard(self.table_db_path, observed_month="2026-12", observed_override_pct=28.5)
        self.assertEqual(override_ok.status, "OK")
        self.assertEqual(override_ok.observation_source, "explicit_override")

        port = ds_register_drift_guard(self.table_db_path, threshold_pct=25.0, channel_id=None)
        self.assertEqual(port.channel_id, "ALL")
        self.assertEqual(port.status, "DRIFT_BREACH_HIGH")
        self.assertAlmostEqual(port.observed_value, 28.14, delta=0.05)

    def test_08_fail_closed_security_immutability_and_zero_banned_deps(self) -> None:
        with self.assertRaises(AnalyticsError) as ctx:
            da_variance_waterfall(self.view_db_path.parent / "does_not_exist.duckdb")
        self.assertEqual(ctx.exception.code, "analytics_db_missing")

        with self.assertRaises(AnalyticsError) as ctx:
            da_query_contract_metric(self.partial_db_path, "gmv_wan")
        self.assertEqual(ctx.exception.code, "silver_objects_uncompiled")

        invalid_calls = [
            ("invalid_metric", lambda: da_query_contract_metric(self.table_db_path, "exec_payroll")),
            ("invalid_metric", lambda: da_query_contract_metric(self.table_db_path, "gmv_wan; DROP TABLE silver_ecom.event_fact")),
            ("invalid_dimension", lambda: da_query_contract_metric(self.table_db_path, "gmv_wan", group_by="user_phone")),
            ("invalid_dimension", lambda: da_cohort_breakdown(self.table_db_path, dimension="supplier_unit_cost_cny")),
            ("invalid_bridge_type", lambda: da_variance_waterfall(self.table_db_path, bridge_type="pnl")),
            ("invalid_fiscal_month", lambda: da_variance_waterfall(self.table_db_path, fiscal_month="2026-10' OR '1'='1")),
            ("invalid_k_min", lambda: da_query_contract_metric(self.table_db_path, "gmv_wan", k_min=1)),
            ("invalid_k_min", lambda: da_query_contract_metric(self.table_db_path, "gmv_wan", k_min=9)),
            ("invalid_k_min", lambda: da_query_contract_metric(self.table_db_path, "gmv_wan", k_min=True)),  # type: ignore[arg-type]
            ("invalid_channel_filter", lambda: da_cohort_breakdown(self.table_db_path, channel_filter="CH99")),
            ("invalid_drift_metric", lambda: ds_register_drift_guard(self.table_db_path, metric_name="exec_payroll")),
            ("invalid_target_cut_pct", lambda: ds_simulate_budget_scenarios(self.table_db_path, target_cut_pct=0.95)),
            ("no_data_for_period", lambda: da_variance_waterfall(self.table_db_path, fiscal_month="2030-01")),
        ]
        for expected_code, fn in invalid_calls:
            with self.subTest(expected_code=expected_code), self.assertRaises(AnalyticsError) as ctx:
                fn()
            self.assertEqual(ctx.exception.code, expected_code)

        self.assertEqual(_sha256_file(self.view_db_path), self.initial_view_db_hash)
        self.assertEqual(_sha256_file(self.table_db_path), self.initial_table_db_hash)
        self.assertNotIn("numpy", sys.modules)
        self.assertNotIn("scipy", sys.modules)

        da_skill = (REPO_ROOT / "skills" / "da-variance-attribution" / "SKILL.md").read_text(encoding="utf-8")
        ds_skill = (REPO_ROOT / "skills" / "ds-whatif-sandbox" / "SKILL.md").read_text(encoding="utf-8")
        for tok in ("da_query_contract_metric", "da_variance_waterfall", "da_cohort_breakdown", "evidence_ref"):
            self.assertIn(tok, da_skill)
        for tok in ("ds_fit_channel_elasticity", "ds_simulate_budget_scenarios", "ds_register_drift_guard", "evidence_ref"):
            self.assertIn(tok, ds_skill)

    def test_09_golden_business_numbers_exact_snapshot_lock(self) -> None:
        """Exact golden snapshot lock ensuring physical vip_tier & Silver pre-aggregates preserve 100% of demo numbers."""
        wf = da_variance_waterfall(self.table_db_path, fiscal_month="2026-10", k_min=10)
        vip = da_cohort_breakdown(self.table_db_path, dimension="vip_tier", fiscal_month="2026-10", k_min=10)
        sim = ds_simulate_budget_scenarios(self.table_db_path, target_cut_pct=0.20, fiscal_month="2026-10")
        dg = ds_register_drift_guard(self.table_db_path)

        self.assertEqual((wf.ecom_gmv_wan, wf.ecom_valid_order_wan, wf.fin_net_recognized_rev_wan), (3200.0, 2640.0, 2190.0))
        self.assertEqual((wf.ecom_direct_ad_spend_wan, wf.fin_accrued_mktg_wan), (1000.0, 1140.0))
        self.assertEqual(
            [(c.cohort_key, c.sample_count, c.gmv_wan, c.net_recognized_rev_wan, c.cm2_margin_wan, c.return_rate_pct) for c in vip.cohorts],
            [
                ("V1", 3887, 483.82, 239.17, -50.15, 41.76),
                ("V2", 4670, 573.72, 326.05, -34.86, 33.47),
                ("V3", 5468, 650.98, 431.25, 1.74, 23.74),
                ("V4", 5235, 600.02, 442.36, 36.32, 15.83),
                ("V5", 5578, 580.57, 485.24, 85.77, 5.98),
                ("V6", 3162, 310.88, 265.93, 56.18, 5.37),
            ],
        )
        by_sc = {s.scenario_id: s for s in sim.scenarios}
        opt_a = by_sc["option_a_roi_protect"]
        self.assertEqual(opt_a.projected_cm2_wan, 206.19)
        self.assertEqual(opt_a.delta_vs_flat_cut.delta_cm2_wan, 68.44)
        self.assertEqual(opt_a.projected_net_roi, 2.15)
        self.assertEqual(opt_a.projected_net_rev_wan, 1958.91)
        self.assertEqual(opt_a.projected_gmv_wan, 2615.17)
        self.assertEqual(opt_a.kol_accrual_unwound_wan, 84.0)
        self.assertTrue(opt_a.constraints_checked.all_passed)
        self.assertEqual(by_sc["flat_cut"].projected_cm2_wan, 137.75)
        self.assertEqual(by_sc["option_b_profit_max"].projected_cm2_wan, 216.73)
        self.assertEqual(by_sc["option_c_gmv_floor"].projected_cm2_wan, 195.34)
        self.assertEqual((dg.status, dg.baseline_value, dg.observed_value, dg.freeze_budget_wan), ("DRIFT_BREACH_HIGH", 35.38, 49.5, 60.0))

    def test_10_v6_t30_exemption_k_anonymity_suppression(self) -> None:
        # High k_min > 3,162 suppresses V6 disclosure cleanly on full DB (zero exact V6 counts or amounts!)
        wf_high = da_variance_waterfall(self.table_db_path, fiscal_month="2026-10", k_min=4000)
        v6 = wf_high.v6_t30_exemption_impact
        self.assertTrue(v6.suppressed)
        self.assertEqual(v6.v6_sample_count, 0)
        self.assertEqual(v6.v6_gmv_wan, 0.0)
        self.assertEqual(v6.observed_late_clawback_t22_t28_wan, 0.0)
        self.assertEqual(v6.estimated_v6_t30_exemption_reserve_wan, 0.0)

        # Even on a legacy DB without monthly_vip_summary containing only 2 V6 orders, k_min=10 suppresses V6!
        with tempfile.TemporaryDirectory(prefix="contextox_v6_micro_") as td:
            mdb = Path(td) / "micro_v6.duckdb"
            _materialize_silver_db(self.legacy_fallback_db_path, mdb)
            wcon = duckdb.connect(str(mdb))
            try:
                wcon.execute("DELETE FROM silver_ecom.event_fact WHERE event_type='ORDER' AND fiscal_month='2026-10' AND vip_tier='V6' AND order_key NOT IN (SELECT order_key FROM silver_ecom.event_fact WHERE event_type='ORDER' AND fiscal_month='2026-10' AND vip_tier='V6' LIMIT 2)")
            finally:
                wcon.close()
            wf_micro = da_variance_waterfall(mdb, fiscal_month="2026-10", k_min=10)
            self.assertTrue(wf_micro.v6_t30_exemption_impact.suppressed)
            self.assertEqual(wf_micro.v6_t30_exemption_impact.v6_sample_count, 0)
            self.assertEqual(wf_micro.v6_t30_exemption_impact.v6_gmv_wan, 0.0)

    def test_11_portfolio_differencing_and_complementary_cell_suppression(self) -> None:
        # Case 1: k_min=5500 -> only CH4 (5000) < 5500; complementary suppression ALSO hides next-smallest CH2 (6000)!
        ch_res = da_query_contract_metric(self.table_db_path, "gmv_wan", group_by="channel_id", fiscal_month="2026-10", k_min=5500)
        port_res = da_query_contract_metric(self.table_db_path, "gmv_wan", group_by="portfolio", fiscal_month="2026-10", k_min=5500)
        self.assertEqual([r.bucket_key for r in ch_res.rows], ["CH1", "CH3"])
        self.assertEqual(ch_res.suppressed_bucket_count, 2)
        self.assertEqual(port_res.suppressed_bucket_count, 2)
        # portfolio - sum(channel_id) == 0.00 -> impossible to reconstruct CH4!
        self.assertAlmostEqual(port_res.portfolio_value, sum(r.value for r in ch_res.rows), delta=0.001)
        self.assertAlmostEqual(port_res.portfolio_value, 2040.00, delta=0.01)

        # Case 2: 2-channel micro-DB (CH1=20 / 20.0万, CH4=3 / 15.0万): complementary suppression hides BOTH!
        with tempfile.TemporaryDirectory(prefix="contextox_diff_") as td:
            ddb = Path(td) / "diff.duckdb"
            wcon = duckdb.connect(str(ddb))
            try:
                for sch in ("silver_ecom", "silver_fin"):
                    wcon.execute(f"CREATE SCHEMA {sch}")
                    wcon.execute(f"CREATE TABLE {sch}.entity (entity_id VARCHAR)")
                    wcon.execute(f"CREATE TABLE {sch}.event_fact (event_id VARCHAR)")
                    wcon.execute(f"CREATE TABLE {sch}.ledger_entry (bu_id VARCHAR, fiscal_month VARCHAR, channel_id VARCHAR, entry_category VARCHAR, amount_cny DECIMAL(18,2), amount_wan DECIMAL(18,4), row_count BIGINT, source_table VARCHAR)")
                    wcon.execute(f"CREATE TABLE {sch}.evidence_anchor (anchor_id VARCHAR, bu_id VARCHAR, fiscal_month VARCHAR, channel_id VARCHAR, metric_key VARCHAR, value_wan DOUBLE, row_count BIGINT, source_table VARCHAR, source_file_sha256 VARCHAR, plan_sha256 VARCHAR, anchor_sha256 VARCHAR)")
                for ch, cnt, gmv in (("CH1", 20, 20.0), ("CH4", 3, 15.0)):
                    wcon.execute("INSERT INTO silver_ecom.ledger_entry VALUES ('ecom_bu','2026-10',?,'ECOM_GMV',?,?,?,'t')", [ch, gmv * 10000, gmv, cnt])
            finally:
                wcon.close()
            for gb in ("channel_id", "portfolio", "fiscal_month"):
                res = da_query_contract_metric(ddb, "gmv_wan", group_by=gb, fiscal_month="2026-10", k_min=10)
                self.assertTrue(res.all_suppressed, msg=f"group_by={gb} must suppress to block differencing")
                self.assertEqual(res.rows, [])
                self.assertIsNone(res.portfolio_value)

    def test_12_legacy_fallback_store_pooling_and_single_profile_load(self) -> None:
        # 1. Fallback DB without daily_channel_summary / monthly_vip_summary produces identical outputs!
        self.assertEqual(
            da_variance_waterfall(self.table_db_path, fiscal_month="2026-10").model_dump(),
            da_variance_waterfall(self.legacy_fallback_db_path, fiscal_month="2026-10").model_dump(),
        )
        vip_fast = da_cohort_breakdown(self.table_db_path, dimension="vip_tier", fiscal_month="2026-10")
        vip_fb = da_cohort_breakdown(self.legacy_fallback_db_path, dimension="vip_tier", fiscal_month="2026-10")
        self.assertEqual([c.model_dump() for c in vip_fast.cohorts], [c.model_dump() for c in vip_fb.cohorts])
        self.assertEqual(
            ds_simulate_budget_scenarios(self.table_db_path, target_cut_pct=0.20, fiscal_month="2026-10").model_dump(),
            ds_simulate_budget_scenarios(self.legacy_fallback_db_path, target_cut_pct=0.20, fiscal_month="2026-10").model_dump(),
        )

        # 2. Verify ds_simulate_budget_scenarios invokes load_channel_live_profiles EXACTLY ONCE!
        with patch("contextox.ds_sandbox.load_channel_live_profiles", wraps=load_channel_live_profiles) as spy:
            ds_simulate_budget_scenarios(self.table_db_path, target_cut_pct=0.20, fiscal_month="2026-10")
            self.assertEqual(spy.call_count, 1)

        # 3. Verify store.get_ro_duckdb_conn(workspace_id) reuse path works cleanly!
        calls: list[str] = []
        db_p = self.table_db_path

        class _StoreMock:
            def get_ro_duckdb_conn(self, ws_id: str) -> duckdb.DuckDBPyConnection:
                calls.append(ws_id)
                return duckdb.connect(str(db_p), read_only=True)

        sim_store = ds_simulate_budget_scenarios(_StoreMock(), target_cut_pct=0.20, fiscal_month="2026-10", workspace_id="ws-pool-1")
        self.assertEqual(calls, ["ws-pool-1"])  # Single RO handle borrow for entire simulation!
        self.assertEqual(sim_store.recommended_scenario_id, "option_a_roi_protect")

    def test_13_da_sku_cost_quantile_drilldown_zero_sku_id_and_bucket_merge(self) -> None:
        sku_pq = self.data_dir / "ecom_sku_supplier_cost.parquet"
        res = da_sku_cost_quantile_drilldown(self.table_db_path, fiscal_month="2026-10", top_n=15, buckets=5, k_min=10, raw_sku_csv_path=sku_pq)
        self.assertEqual(res.emitted_buckets, 5)
        self.assertLessEqual(res.emitted_buckets, 5)
        self.assertEqual(res.merged_adjacent_bands, 0)
        self.assertFalse(res.all_suppressed)
        self.assertGreaterEqual(res.total_sample_count, 100)
        for band in res.bands:
            self.assertGreaterEqual(band.sample_count, 10)
            self.assertEqual((band.masked_gross_margin_ratio_pct * 2.0) % 1.0, 0.0)  # 0.5% masked step
            self.assertIn("–", band.return_rate_range_pct)
            self.assertIn("–", band.gross_margin_band_zh)

        # ZERO raw SKU IDs, supplier names, or supplier unit costs anywhere in serialized output!
        wire = json.dumps(res.model_dump(), ensure_ascii=False)
        for forbidden in ("SKU-0", "QL_0", "SUPPLIER_OEM", "supplier_unit_cost"):
            self.assertNotIn(forbidden, wire)

        # Dynamic adjacent-band merge when k_min=80 exceeds individual 3-SKU bucket sizes (~50-66 orders)
        merged = da_sku_cost_quantile_drilldown(self.table_db_path, fiscal_month="2026-10", top_n=15, buckets=5, k_min=80, raw_sku_csv_path=sku_pq)
        self.assertGreater(merged.merged_adjacent_bands, 0)
        self.assertLess(merged.emitted_buckets, 5)
        self.assertGreaterEqual(merged.emitted_buckets, 1)
        for band in merged.bands:
            self.assertGreaterEqual(band.sample_count, 80)

        # Full suppression when total Top-15 orders < k_min
        sup = da_sku_cost_quantile_drilldown(self.table_db_path, fiscal_month="2026-10", top_n=15, buckets=5, k_min=500, raw_sku_csv_path=sku_pq)
        self.assertTrue(sup.all_suppressed)
        self.assertEqual(sup.bands, [])
        self.assertEqual(sup.suppressed_bucket_count, 1)

        # Fail-closed parameter validation
        for code, fn in [
            ("invalid_top_n", lambda: da_sku_cost_quantile_drilldown(self.table_db_path, top_n=0, raw_sku_csv_path=sku_pq)),
            ("invalid_buckets", lambda: da_sku_cost_quantile_drilldown(self.table_db_path, buckets=6, raw_sku_csv_path=sku_pq)),
            ("invalid_k_min", lambda: da_sku_cost_quantile_drilldown(self.table_db_path, k_min=9, raw_sku_csv_path=sku_pq)),
            ("sku_cost_source_missing", lambda: da_sku_cost_quantile_drilldown(self.table_db_path, raw_sku_csv_path=self.data_dir / "missing.parquet")),
        ]:
            with self.subTest(code=code), self.assertRaises(AnalyticsError) as ctx:
                fn()
            self.assertEqual(ctx.exception.code, code)

    def test_14_preaggregated_summary_tables_accelerate_vip_and_ds(self) -> None:
        # Warm both pools then verify pre-aggregated DB runs substantially faster than event_fact fallback
        da_cohort_breakdown(self.table_db_path, dimension="vip_tier", fiscal_month="2026-10")
        da_cohort_breakdown(self.legacy_fallback_db_path, dimension="vip_tier", fiscal_month="2026-10")
        ds_simulate_budget_scenarios(self.table_db_path, fiscal_month="2026-10")
        ds_simulate_budget_scenarios(self.legacy_fallback_db_path, fiscal_month="2026-10")

        t0 = time.perf_counter()
        for _ in range(3):
            da_cohort_breakdown(self.table_db_path, dimension="vip_tier", fiscal_month="2026-10")
            ds_simulate_budget_scenarios(self.table_db_path, fiscal_month="2026-10")
        fast_ms = (time.perf_counter() - t0) * 1000.0

        t1 = time.perf_counter()
        for _ in range(3):
            da_cohort_breakdown(self.legacy_fallback_db_path, dimension="vip_tier", fiscal_month="2026-10")
            ds_simulate_budget_scenarios(self.legacy_fallback_db_path, fiscal_month="2026-10")
        slow_ms = (time.perf_counter() - t1) * 1000.0

        self.assertLess(fast_ms, slow_ms)


if __name__ == "__main__":
    unittest.main()
