"""Comprehensive unittest suite for Demo v0.2/v0.3 DA Attribution & DS Budget-Cut Sandbox.

Covers:
- Live DuckDB read-only execution over real seeded Qinglan Outdoor (505,600-row) Silver views
- Seamless compatibility & hash invariance between DuckDB `VIEW` and materialized `TABLE` modes
- Exact 2026-10 Revenue Bridge (¥3,200万 -> ¥2,640万 -> ¥2,190万), Marketing Bridge (¥1,000万 -> ¥1,140万),
  4-channel 100% ROI ranking inversion, and V1..V6 VIP cohort reconciliation
- Strict SQL `HAVING COUNT(*) >= k_min` k-anonymity suppression & zero-leakage guarantees
- Pure-stdlib closed-form log-log OLS elasticity fitting & degenerate-series protection
- Deterministic 4-scenario budget-cut constraint optimization (`flat_cut` vs Options A/B/C)
- Live 2026-11 Double-11 return-rate drift breach (`49.50%` -> `DRIFT_BREACH_HIGH`, freeze ¥60万)
- Fail-closed guards on missing/uncompiled DB, disallowed enums, SQL injection strings, and read-only immutability
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

import duckdb

from contextox.analytics_duckdb import (
    ALLOWED_METRICS,
    AnalyticsError,
    da_cohort_breakdown,
    da_query_contract_metric,
    da_variance_waterfall,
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
    """Copy all `silver_ecom.*` and `silver_fin.*` views into a separate DB as materialized TABLEs."""
    con = duckdb.connect(str(mat_db_path))
    try:
        con.execute("SET threads = 1")
        src_lit = "'" + str(view_db_path).replace("'", "''") + "'"
        con.execute(f"ATTACH {src_lit} AS src_views (READ_ONLY)")
        for schema in ("silver_ecom", "silver_fin"):
            con.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
            objs = con.execute(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_catalog = 'src_views' AND table_schema = ?
                ORDER BY table_name
                """,
                [schema],
            ).fetchall()
            for (tbl_name,) in objs:
                con.execute(
                    f"CREATE OR REPLACE TABLE {schema}.{tbl_name} AS "
                    f"SELECT * FROM src_views.{schema}.{tbl_name}"
                )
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

        cls.manifest = seed_finance_ecom_v2(cls.data_dir, seed=42)
        ecom_plan = propose_cleansing_plan(cls.data_dir, "ecom_bu")
        fin_plan = propose_cleansing_plan(cls.data_dir, "fin_bu")

        compile_silver_views(cls.data_dir, "ecom_bu", ecom_plan, cls.view_db_path)
        compile_silver_views(cls.data_dir, "fin_bu", fin_plan, cls.view_db_path)

        # Materialized TABLE twin (matches `/max` materialized Silver mode)
        _materialize_silver_db(cls.view_db_path, cls.table_db_path)

        # Partially compiled DB (missing silver_fin) for fail-closed tests
        compile_silver_views(cls.data_dir, "ecom_bu", ecom_plan, cls.partial_db_path)

        # Degenerate DB (only 2 daily AD_SPEND dates per channel) for OLS fallback tests
        _materialize_silver_db(cls.view_db_path, cls.degenerate_db_path)
        dcon = duckdb.connect(str(cls.degenerate_db_path))
        try:
            dcon.execute(
                """
                DELETE FROM silver_ecom.event_fact
                WHERE event_type = 'AD_SPEND'
                  AND CAST(event_ts_shanghai AS DATE) NOT IN (DATE '2026-10-03', DATE '2026-10-04')
                """
            )
        finally:
            dcon.close()

        cls.initial_view_db_hash = _sha256_file(cls.view_db_path)
        cls.initial_table_db_hash = _sha256_file(cls.table_db_path)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_01_da_variance_waterfall_exact_reconciliation_and_inversion(self) -> None:
        wf = da_variance_waterfall(self.view_db_path, bridge_type="all", fiscal_month="2026-10", k_min=10)

        # Exact Revenue Bridge reconciliation (¥3,200万 -> ¥2,640万 -> ¥2,190万)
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

        # Live V6 T+30 return exemption disclosure
        self.assertGreater(wf.v6_t30_exemption_impact.v6_gmv_wan, 0.0)
        self.assertGreater(wf.v6_t30_exemption_impact.v6_sample_count, 100)
        self.assertGreater(wf.v6_t30_exemption_impact.historical_late_clawback_rate_pct, 0.0)
        self.assertGreater(wf.v6_t30_exemption_impact.estimated_v6_t30_exemption_reserve_wan, 0.0)

        # Exact Marketing Bridge reconciliation (¥1,000万 3.20x -> +¥140万 -> ¥1,140万 1.92x)
        self.assertAlmostEqual(wf.ecom_direct_ad_spend_wan, 1000.00, delta=0.01)
        self.assertAlmostEqual(wf.fin_kol_accrual_wan, 140.00, delta=0.01)
        self.assertAlmostEqual(wf.fin_accrued_mktg_wan, 1140.00, delta=0.01)
        self.assertAlmostEqual(wf.ecom_gmv_roi, 3.20, delta=0.01)
        self.assertAlmostEqual(wf.fin_net_roi, 1.92, delta=0.01)
        self.assertAlmostEqual(wf.roi_illusion_gap, -1.28, delta=0.01)
        self.assertAlmostEqual(wf.cm2_margin_wan, 95.00, delta=0.01)
        self.assertEqual(len(wf.marketing_waterfall), 3)

        # Exact 4-channel 100% ROI ranking inversion
        self.assertTrue(wf.ranking_inversion_detected)
        self.assertEqual(wf.suppressed_bucket_count, 0)
        by_ch = {c.channel_id: c for c in wf.channel_breakdown}
        self.assertEqual(
            {cid: (c.ecom_rank, c.fin_rank) for cid, c in by_ch.items()},
            {"CH1": (1, 4), "CH2": (2, 3), "CH3": (3, 1), "CH4": (4, 2)},
        )
        self.assertAlmostEqual(by_ch["CH1"].cm2_margin_wan, -140.00, delta=0.01)
        self.assertAlmostEqual(by_ch["CH4"].cm2_margin_wan, 100.00, delta=0.01)

        # Bridge-type filtering
        rev_only = da_variance_waterfall(self.view_db_path, bridge_type="revenue", fiscal_month="2026-10")
        self.assertEqual(len(rev_only.revenue_waterfall), 7)
        self.assertEqual(rev_only.marketing_waterfall, [])
        mktg_only = da_variance_waterfall(self.view_db_path, bridge_type="marketing", fiscal_month="2026-10")
        self.assertEqual(mktg_only.revenue_waterfall, [])
        self.assertEqual(len(mktg_only.marketing_waterfall), 3)

        # EvidenceRef checks
        self.assertEqual(wf.evidence_ref.contract_version_id, "baseline")
        self.assertEqual(len(wf.evidence_ref.view_hash), 64)
        self.assertEqual(len(wf.evidence_ref.query_fingerprint), 64)
        self.assertEqual(wf.evidence_ref.k_min, 10)

    def test_02_view_and_materialized_table_produce_identical_outputs_and_hashes(self) -> None:
        wf_view = da_variance_waterfall(self.view_db_path, fiscal_month="2026-10", k_min=10)
        wf_tbl = da_variance_waterfall(self.table_db_path, fiscal_month="2026-10", k_min=10)
        self.assertEqual(wf_view.model_dump(), wf_tbl.model_dump())

        m_view = da_query_contract_metric(self.view_db_path, "net_roi", group_by="channel_id", fiscal_month="2026-10")
        m_tbl = da_query_contract_metric(self.table_db_path, "net_roi", group_by="channel_id", fiscal_month="2026-10")
        self.assertEqual(m_view.model_dump(), m_tbl.model_dump())

        sim_view = ds_simulate_budget_scenarios(self.view_db_path, target_cut_pct=0.20, fiscal_month="2026-10")
        sim_tbl = ds_simulate_budget_scenarios(self.table_db_path, target_cut_pct=0.20, fiscal_month="2026-10")
        self.assertEqual(sim_view.model_dump(), sim_tbl.model_dump())

        dg_view = ds_register_drift_guard(self.view_db_path)
        dg_tbl = ds_register_drift_guard(self.table_db_path)
        self.assertEqual(dg_view.model_dump(), dg_tbl.model_dump())

    def test_03_da_query_contract_metric_all_metrics_and_k_anonymity(self) -> None:
        # Exercise every allowlisted metric
        expected_portfolio = {
            "gmv_wan": 3200.00,
            "valid_order_wan": 2640.00,
            "net_recognized_rev_wan": 2190.00,
            "direct_ad_spend_wan": 1000.00,
            "accrued_mktg_wan": 1140.00,
            "kol_accrual_wan": 140.00,
            "net_roi": 1.92,
            "gmv_roi": 3.20,
            "return_rate_pct": 21.72,
            "cm2_margin_wan": 95.00,
            "pre_mktg_gross_margin_wan": 1235.00,
        }
        self.assertEqual(set(expected_portfolio.keys()), set(ALLOWED_METRICS))
        for metric, expected_val in expected_portfolio.items():
            with self.subTest(metric=metric):
                res = da_query_contract_metric(
                    self.table_db_path,
                    metric,
                    group_by="channel_id",
                    fiscal_month="2026-10",
                    k_min=10,
                )
                self.assertEqual(len(res.rows), 4)
                self.assertEqual(res.suppressed_bucket_count, 0)
                self.assertAlmostEqual(res.portfolio_value, expected_val, delta=0.02)

        # Multi-month query (`fiscal_month="all"`) returns all 13 fiscal months
        trend = da_query_contract_metric(
            self.table_db_path,
            "return_rate_pct",
            group_by="fiscal_month",
            fiscal_month="all",
            channel_filter="CH1",
        )
        self.assertEqual(len(trend.rows), 13)
        by_month = {r.bucket_key: r.value for r in trend.rows}
        self.assertAlmostEqual(by_month["2026-10"], 35.38, delta=0.02)
        self.assertAlmostEqual(by_month["2026-11"], 49.50, delta=0.01)

        # Partial k-anonymity suppression: CH4 (5,000) and CH2 (6,000) suppressed under k_min=6500
        partial = da_query_contract_metric(
            self.table_db_path,
            "gmv_wan",
            group_by="channel_id",
            fiscal_month="2026-10",
            k_min=6500,
        )
        self.assertEqual([r.bucket_key for r in partial.rows], ["CH1", "CH3"])
        self.assertEqual(partial.suppressed_bucket_count, 2)
        self.assertFalse(partial.all_suppressed)
        # Portfolio sum reflects ONLY surviving buckets (1300 + 740 = 2040), never leaking suppressed buckets!
        self.assertAlmostEqual(partial.portfolio_value, 2040.00, delta=0.01)

        # Full k-anonymity suppression: k_min=20000 suppresses all 4 channels
        blocked = da_query_contract_metric(
            self.table_db_path,
            "net_recognized_rev_wan",
            group_by="channel_id",
            fiscal_month="2026-10",
            k_min=20000,
        )
        self.assertEqual(blocked.rows, [])
        self.assertEqual(blocked.suppressed_bucket_count, 4)
        self.assertTrue(blocked.all_suppressed)
        self.assertIsNone(blocked.portfolio_value)

        # Portfolio + vip_tier_filter honors V6 slice accurately
        v6_port = da_query_contract_metric(
            self.table_db_path,
            "return_rate_pct",
            group_by="portfolio",
            fiscal_month="2026-10",
            vip_tier_filter="V6",
        )
        self.assertEqual(len(v6_port.rows), 1)
        self.assertEqual(v6_port.rows[0].bucket_key, "ALL_V6")
        self.assertLess(v6_port.rows[0].value, 6.0)

    def test_04_da_cohort_breakdown_channels_vip_and_months(self) -> None:
        # VIP tier cohort breakdown reconciles 100% with Finance GL totals!
        vip = da_cohort_breakdown(self.table_db_path, dimension="vip_tier", fiscal_month="2026-10", k_min=10)
        self.assertEqual([c.cohort_key for c in vip.cohorts], ["V1", "V2", "V3", "V4", "V5", "V6"])
        self.assertEqual(vip.suppressed_bucket_count, 0)
        self.assertEqual(vip.total_sample_count, 28000)
        self.assertAlmostEqual(sum(c.gmv_wan for c in vip.cohorts), 3200.00, delta=0.10)
        self.assertAlmostEqual(sum(c.valid_order_wan for c in vip.cohorts), 2640.00, delta=0.10)
        self.assertAlmostEqual(sum(c.net_recognized_rev_wan for c in vip.cohorts), 2190.00, delta=0.10)
        self.assertAlmostEqual(sum(c.accrued_mktg_wan for c in vip.cohorts), 1140.00, delta=0.10)
        self.assertAlmostEqual(sum(c.cm2_margin_wan for c in vip.cohorts), 95.00, delta=0.15)

        by_tier = {c.cohort_key: c for c in vip.cohorts}
        # V5 and V6 high-value tiers carry explicit protection tags and <6% return rate
        self.assertEqual(by_tier["V5"].protection_tag, "PROTECT_VIP_RETENTION")
        self.assertEqual(by_tier["V6"].protection_tag, "PROTECT_VIP_T30_EXEMPTION")
        self.assertLess(by_tier["V5"].return_rate_pct, 6.0)
        self.assertLess(by_tier["V6"].return_rate_pct, 6.0)

        # High k_min cleanly suppresses smaller VIP tiers (e.g. V6 has ~3,200 orders)
        vip_high_k = da_cohort_breakdown(self.table_db_path, dimension="vip_tier", fiscal_month="2026-10", k_min=4000)
        self.assertGreater(vip_high_k.suppressed_bucket_count, 0)
        for row in vip_high_k.cohorts:
            self.assertGreaterEqual(row.sample_count, 4000)

        # Channel breakdown includes protection tags
        ch = da_cohort_breakdown(self.table_db_path, dimension="channel_id", fiscal_month="2026-10", k_min=10)
        by_ch = {c.cohort_key: c for c in ch.cohorts}
        self.assertEqual(by_ch["CH4"].protection_tag, "PROTECT_PRIVATE_DOMAIN")
        self.assertEqual(by_ch["CH1"].protection_tag, "NEGATIVE_CM2_HIGH_RETURN")

    def test_05_ds_fit_channel_elasticity_ols_and_degenerate_guards(self) -> None:
        # 1. Pure stdlib closed-form log-log OLS exact recovery test: rev = 2.5 * spend^0.65
        xs = [5.0, 8.0, 12.0, 18.0, 25.0, 40.0]
        ys = [2.5 * (x ** 0.65) for x in xs]
        a, beta, r2, n, is_deg = fit_power_law_log_log_ols(xs, ys)
        self.assertFalse(is_deg)
        self.assertEqual(n, 6)
        self.assertAlmostEqual(a, 2.5, delta=1e-6)
        self.assertAlmostEqual(beta, 0.65, delta=1e-6)
        self.assertAlmostEqual(r2, 1.0, delta=1e-6)

        # 2. Degenerate series guards (empty, zeros, negatives, constant spend)
        for bad_x, bad_y in [
            ([], []),
            ([10.0, 20.0], [30.0, 40.0]),
            ([0.0, 0.0, 0.0, -5.0], [10.0, 20.0, 30.0, 40.0]),
            ([10.0, 10.0, 10.0, 10.0], [15.0, 18.0, 22.0, 25.0]),
        ]:
            _, _, _, _, deg = fit_power_law_log_log_ols(bad_x, bad_y)
            self.assertTrue(deg)

        # 3. Live Qinglan elasticity fit
        rep = ds_fit_channel_elasticity(self.table_db_path, fiscal_month="2026-10", k_min=10)
        self.assertEqual(len(rep.channels), 4)
        self.assertEqual(rep.suppressed_bucket_count, 0)
        by_ch = {c.channel_id: c for c in rep.channels}
        for cid, fit in by_ch.items():
            self.assertGreater(fit.elasticity_beta, 0.25)
            self.assertLess(fit.elasticity_beta, 0.95)
            self.assertGreater(fit.sample_days, 250)
            self.assertGreater(fit.avg_daily_spend_wan, 0.0)
            self.assertGreater(fit.scale_a, 0.0)
            self.assertGreaterEqual(fit.r_squared, 0.0)
            self.assertLessEqual(fit.r_squared, 1.0)
        # Economic sanity: saturated negative-CM2 CH1 has lower marginal ROI & negative marginal CM2 vs profitable CH3/CH4
        self.assertLess(by_ch["CH1"].marginal_cm2_per_wan, 0.0)
        self.assertGreater(by_ch["CH3"].marginal_cm2_per_wan, 0.0)
        self.assertGreater(by_ch["CH4"].marginal_cm2_per_wan, 0.0)

        # 4. Degenerate DuckDB (<3 days of ad spend) falls back cleanly without crashing
        deg_rep = ds_fit_channel_elasticity(self.degenerate_db_path, fiscal_month="2026-10", k_min=10)
        self.assertEqual(len(deg_rep.channels), 4)
        for fit in deg_rep.channels:
            self.assertEqual(fit.fit_status, "fallback_degenerate")
            self.assertLess(fit.sample_days, 3)
            self.assertGreater(fit.elasticity_beta, 0.0)

    def test_06_ds_simulate_budget_scenarios_deterministic_and_pareto(self) -> None:
        sim_1 = ds_simulate_budget_scenarios(
            self.table_db_path,
            target_cut_pct=0.20,
            fiscal_month="2026-10",
            protect_channels=("CH4",),
            protect_vip_tiers=("V5", "V6"),
            max_single_channel_cut_pct=0.45,
            k_min=10,
        )
        sim_2 = ds_simulate_budget_scenarios(
            self.table_db_path,
            target_cut_pct=0.20,
            fiscal_month="2026-10",
            protect_channels=("CH4",),
            protect_vip_tiers=("V5", "V6"),
            max_single_channel_cut_pct=0.45,
            k_min=10,
        )
        # 100% deterministic replay
        self.assertEqual(sim_1.model_dump(), sim_2.model_dump())

        self.assertAlmostEqual(sim_1.baseline_spend_wan, 1140.00, delta=0.01)
        self.assertAlmostEqual(sim_1.target_cut_wan, 228.00, delta=0.01)
        self.assertEqual(sim_1.recommended_scenario_id, "option_a_roi_protect")
        self.assertEqual(
            [s.scenario_id for s in sim_1.scenarios],
            ["flat_cut", "option_a_roi_protect", "option_b_profit_max", "option_c_gmv_floor"],
        )

        by_id = {s.scenario_id: s for s in sim_1.scenarios}

        # Every scenario meets the exact 20% (-¥228万) budget target
        for s in sim_1.scenarios:
            self.assertAlmostEqual(s.after_total_spend_wan, 912.00, delta=0.15)
            self.assertAlmostEqual(s.total_spend_cut_wan, 228.00, delta=0.15)
            self.assertTrue(s.constraints_checked.budget_target_met)

        # flat_cut violates CH4 & V5/V6 protection and KOL accrual/V6 governance rules
        flat = by_id["flat_cut"]
        self.assertFalse(flat.constraints_checked.protect_channels_satisfied)
        self.assertFalse(flat.constraints_checked.protect_vip_tiers_satisfied)
        self.assertFalse(flat.constraints_checked.all_passed)

        # option_a_roi_protect passes ALL constraints, protects CH4 100%, unwinds KOL accruals, beats flat_cut
        opt_a = by_id["option_a_roi_protect"]
        self.assertTrue(opt_a.is_recommended)
        self.assertTrue(opt_a.constraints_checked.all_passed)
        self.assertGreater(opt_a.kol_accrual_unwound_wan, 0.0)
        self.assertGreater(opt_a.v6_t30_exemption_reserve_wan, 0.0)
        self.assertGreater(opt_a.delta_vs_flat_cut.delta_cm2_wan, 50.0)
        self.assertGreater(opt_a.delta_vs_flat_cut.delta_net_rev_wan, 50.0)
        self.assertGreater(opt_a.delta_vs_flat_cut.delta_net_roi, 0.05)
        opt_a_ch = {a.channel_id: a for a in opt_a.allocations}
        self.assertEqual(opt_a_ch["CH4"].cut_pct, 0.0)
        self.assertTrue(opt_a_ch["CH4"].protected)
        self.assertGreater(opt_a_ch["CH1"].kol_accrual_cut_wan, 0.0)
        for alloc in opt_a.allocations:
            self.assertLessEqual(alloc.cut_pct, 45.01)

        # Pareto frontier ordering across all 4 scenarios
        opt_b = by_id["option_b_profit_max"]
        opt_c = by_id["option_c_gmv_floor"]
        self.assertGreaterEqual(opt_b.projected_cm2_wan, opt_a.projected_cm2_wan)
        self.assertGreater(opt_a.projected_cm2_wan, opt_c.projected_cm2_wan)
        self.assertGreater(opt_c.projected_cm2_wan, flat.projected_cm2_wan)
        self.assertGreaterEqual(opt_c.projected_gmv_wan, opt_a.projected_gmv_wan)
        self.assertGreaterEqual(opt_a.projected_gmv_wan, opt_b.projected_gmv_wan)
        self.assertGreater(opt_c.projected_gmv_wan, flat.projected_gmv_wan)

        # Infeasible protection constraints fail closed
        with self.assertRaises(AnalyticsError) as ctx:
            ds_simulate_budget_scenarios(
                self.table_db_path,
                target_cut_pct=0.20,
                protect_channels=("CH1", "CH2", "CH3", "CH4"),
            )
        self.assertEqual(ctx.exception.code, "infeasible_budget_constraints")

    def test_07_ds_register_drift_guard_november_breach_and_ok_cases(self) -> None:
        # 1. Real 2026-11 vs 2026-10 CH1 Double-11 spike (49.50% > 35.0%) -> DRIFT_BREACH_HIGH
        breach = ds_register_drift_guard(
            self.table_db_path,
            metric_name="return_rate_pct",
            threshold_pct=35.0,
            baseline_month="2026-10",
            observed_month="2026-11",
            freeze_budget_wan=60.0,
        )
        self.assertEqual(breach.status, "DRIFT_BREACH_HIGH")
        self.assertTrue(breach.breached)
        self.assertEqual(breach.channel_id, "CH1")
        self.assertEqual(breach.observation_source, "duckdb_silver_live")
        self.assertAlmostEqual(breach.baseline_value, 35.38, delta=0.02)
        self.assertAlmostEqual(breach.observed_value, 49.50, delta=0.01)
        self.assertAlmostEqual(breach.delta_pct_pts, 14.12, delta=0.02)
        self.assertAlmostEqual(breach.freeze_budget_wan, 60.00, delta=0.01)
        self.assertTrue(breach.reopen_adjudication)
        self.assertEqual(breach.recommended_action_code, "FREEZE_BUDGET_AND_REOPEN_ADJUDICATION")
        self.assertEqual(len(breach.channel_observations), 4)
        self.assertEqual(len(breach.evidence_ref.view_hash), 64)

        # 2. CH4 in 2026-11 (5.24% <= 35.0%) -> OK
        ok_ch4 = ds_register_drift_guard(
            self.table_db_path,
            metric_name="return_rate_pct",
            threshold_pct=35.0,
            baseline_month="2026-10",
            observed_month="2026-11",
            channel_id="CH4",
        )
        self.assertEqual(ok_ch4.status, "OK")
        self.assertFalse(ok_ch4.breached)
        self.assertAlmostEqual(ok_ch4.observed_value, 5.24, delta=0.02)
        self.assertEqual(ok_ch4.freeze_budget_wan, 0.0)
        self.assertFalse(ok_ch4.reopen_adjudication)

        # 3. Explicit override support (e.g. simulating an intraday/unseeded month feed)
        override_ok = ds_register_drift_guard(
            self.table_db_path,
            metric_name="return_rate_pct",
            threshold_pct=35.0,
            baseline_month="2026-10",
            observed_month="2026-12",
            observed_override_pct=28.5,
        )
        self.assertEqual(override_ok.status, "OK")
        self.assertEqual(override_ok.observation_source, "explicit_override")
        self.assertAlmostEqual(override_ok.observed_value, 28.5, delta=0.01)

        override_breach = ds_register_drift_guard(
            self.table_db_path,
            metric_name="return_rate_pct",
            threshold_pct=35.0,
            baseline_month="2026-10",
            observed_month="2026-12",
            observed_override_pct=44.0,
            freeze_budget_wan=80.0,
        )
        self.assertEqual(override_breach.status, "DRIFT_BREACH_HIGH")
        self.assertAlmostEqual(override_breach.freeze_budget_wan, 80.0, delta=0.01)

        # 4. Portfolio-wide drift check (`channel_id=None`)
        port = ds_register_drift_guard(
            self.table_db_path,
            metric_name="return_rate_pct",
            threshold_pct=25.0,
            baseline_month="2026-10",
            observed_month="2026-11",
            channel_id=None,
        )
        self.assertEqual(port.channel_id, "ALL")
        self.assertEqual(port.status, "DRIFT_BREACH_HIGH")
        self.assertAlmostEqual(port.observed_value, 28.14, delta=0.05)

    def test_08_fail_closed_security_immutability_and_zero_banned_deps(self) -> None:
        # Missing DuckDB fails closed
        with self.assertRaises(AnalyticsError) as ctx:
            da_variance_waterfall(self.view_db_path.parent / "does_not_exist.duckdb")
        self.assertEqual(ctx.exception.code, "analytics_db_missing")

        # Partially compiled DB (missing silver_fin) fails closed
        with self.assertRaises(AnalyticsError) as ctx:
            da_query_contract_metric(self.partial_db_path, "gmv_wan")
        self.assertEqual(ctx.exception.code, "silver_objects_uncompiled")

        # Disallowed enums, injection strings, invalid k_min fail closed
        invalid_calls = [
            ("invalid_metric", lambda: da_query_contract_metric(self.table_db_path, "exec_payroll")),
            ("invalid_metric", lambda: da_query_contract_metric(self.table_db_path, "gmv_wan; DROP TABLE silver_ecom.event_fact")),
            ("invalid_dimension", lambda: da_query_contract_metric(self.table_db_path, "gmv_wan", group_by="user_phone")),
            ("invalid_dimension", lambda: da_cohort_breakdown(self.table_db_path, dimension="supplier_unit_cost_cny")),
            ("invalid_bridge_type", lambda: da_variance_waterfall(self.table_db_path, bridge_type="pnl")),
            ("invalid_fiscal_month", lambda: da_variance_waterfall(self.table_db_path, fiscal_month="2026-10' OR '1'='1")),
            ("invalid_k_min", lambda: da_query_contract_metric(self.table_db_path, "gmv_wan", k_min=1)),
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

        # Read-only immutability: neither DuckDB file changed a single byte!
        self.assertEqual(_sha256_file(self.view_db_path), self.initial_view_db_hash)
        self.assertEqual(_sha256_file(self.table_db_path), self.initial_table_db_hash)

        # Zero prohibited numerical third-party deps imported
        self.assertNotIn("numpy", sys.modules)
        self.assertNotIn("scipy", sys.modules)

        # Verify both new Chinese-first operational skills exist and document all 6 tools
        da_skill = (REPO_ROOT / "skills" / "da-variance-attribution" / "SKILL.md").read_text(encoding="utf-8")
        ds_skill = (REPO_ROOT / "skills" / "ds-whatif-sandbox" / "SKILL.md").read_text(encoding="utf-8")
        for tok in ("da_query_contract_metric", "da_variance_waterfall", "da_cohort_breakdown", "evidence_ref"):
            self.assertIn(tok, da_skill)
        for tok in ("ds_fit_channel_elasticity", "ds_simulate_budget_scenarios", "ds_register_drift_guard", "evidence_ref"):
            self.assertIn(tok, ds_skill)


if __name__ == "__main__":
    unittest.main()
