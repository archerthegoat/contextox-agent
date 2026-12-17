"""Comprehensive unittest suite for Zone 0 Seed, Zone 1 Physical Cleansing, Blue/Green Swap & DE Bridge:
- 505,600-row deterministic dirty dataset generator with physical `vip_tier` & `company_net_income_wan` PII (`data_seed.py`)
- Slim Read-Only `DuckDbLocalAdapter` isolation & PII redaction
- Zone 1 Physical Data Cleansing, pre-aggregated Silver summaries (`daily_channel_summary`, `monthly_vip_summary`),
  atomic Blue/Green `.duckdb` swap with zero RO downtime, and k-anonymity-hardened DE Cross-BU Conflict Bridge (`cleansing.py`)
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import tempfile
import unittest

import duckdb

from contextox.adapters.base import AdapterSecurityError, SourceAdapter
from contextox.adapters.duckdb_local import DuckDbLocalAdapter
from contextox.cleansing import (
    compile_silver_views,
    detect_cross_bu_de_conflicts,
    inspect_physical_anomalies,
    propose_cleansing_plan,
)
from contextox.data_seed import EXPECTED_TOTAL_ROWS, seed_finance_ecom_v2


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


class DataSeedAndCleansingTests(unittest.TestCase):
    """End-to-end verification of 505,600-row seed, immutability, Zone 1 cleansing, Blue/Green swap, and DE bridge."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="contextox_v2_seed_")
        cls.data_dir = Path(cls._tmp.name) / "finance-ecom-v2"
        cls.db_path = Path(cls._tmp.name) / "ws_analytics.duckdb"
        cls.manifest = seed_finance_ecom_v2(cls.data_dir, seed=42)
        cls.initial_hashes = {
            tbl.table_name: _sha256_file(cls.data_dir / tbl.relative_path)
            for tbl in cls.manifest.tables
        }

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_01_seed_scale_speed_and_determinism(self) -> None:
        self.assertEqual(self.manifest.total_rows, EXPECTED_TOTAL_ROWS)
        self.assertEqual(self.manifest.total_rows, 505_600)
        self.assertEqual(self.manifest.table_count, 11)
        self.assertLess(self.manifest.elapsed_seconds, 10.0)

        expected_counts = {
            "ods_ch_order_events_raw": (320_000, "ecom_bu", "PRIVATE_NEVER_CROSS", "parquet"),
            "ods_erp_returns_clawbacks_raw": (78_000, "ecom_bu", "BOUNDARY_AGGREGATE", "parquet"),
            "ods_ad_spend_daily_raw": (48_000, "ecom_bu", "PRIVATE_NEVER_CROSS", "parquet"),
            "ods_wms_logistics_cost_raw": (24_000, "ecom_bu", "BOUNDARY_AGGREGATE", "parquet"),
            "ecom_sku_supplier_cost": (16_640, "ecom_bu", "ELEVATION_GATED", "parquet"),
            "ecom_ad_creatives_bids": (2_400, "ecom_bu", "PRIVATE_NEVER_CROSS", "parquet"),
            "dim_channel_campaign_map_dirty": (1_500, "ecom_bu", "SHARED_CONTRACT", "csv"),
            "fin_accrued_mktg_ledger": (6_500, "fin_bu", "BOUNDARY_AGGREGATE", "csv"),
            "fin_recognized_rev_gl": (5_200, "fin_bu", "BOUNDARY_AGGREGATE", "csv"),
            "fin_company_pnl": (1_560, "fin_bu", "PRIVATE_NEVER_CROSS", "csv"),
            "fin_fixed_cost_payroll": (1_800, "fin_bu", "PRIVATE_NEVER_CROSS", "csv"),
        }
        actual = {t.table_name: (t.row_count, t.bu_id, t.access_tier, t.format) for t in self.manifest.tables}
        self.assertEqual(actual, expected_counts)
        self.assertTrue((self.data_dir / "manifest.json").is_file())

        # Byte-identical manifest_sha256 on deterministic replay with seed=42
        with tempfile.TemporaryDirectory(prefix="contextox_v2_det_") as d2:
            m2 = seed_finance_ecom_v2(Path(d2), seed=42)
            self.assertEqual(m2.manifest_sha256, self.manifest.manifest_sha256)
            self.assertEqual(
                {t.table_name: t.sha256 for t in m2.tables},
                {t.table_name: t.sha256 for t in self.manifest.tables},
            )

    def test_02_inspect_physical_anomalies_catches_all_8_classes(self) -> None:
        ecom_report = inspect_physical_anomalies(self.data_dir, "ecom_bu")
        self.assertEqual(ecom_report.bu_id, "ecom_bu")
        self.assertEqual(ecom_report.anomaly_count, 8)
        expected_8_ids = {
            "ANOM_01_DUPLICATE_ORDER_VERSIONS",
            "ANOM_02_UNIT_MISMATCH_FEN_YUAN",
            "ANOM_03_TIMEZONE_MONTH_BOUNDARY_BLEED",
            "ANOM_04_DIRTY_STATUS_AND_QA_POLLUTION",
            "ANOM_05_JOIN_KEY_FORMAT_DRIFT",
            "ANOM_06_DUPLICATE_WEBHOOK_RETRIES",
            "ANOM_07_ORPHAN_AND_DIRTY_CAMPAIGN_MAPPING",
            "ANOM_08_PII_AND_RESTRICTED_EXPOSURE",
        }
        self.assertEqual({a.anomaly_id for a in ecom_report.anomalies}, expected_8_ids)
        for anom in ecom_report.anomalies:
            self.assertGreater(anom.affected_rows, 0, msg=f"{anom.anomaly_id} must affect >0 rows")

        self.assertGreater(ecom_report.naive_2026_10_metrics["naive_raw_order_sum_as_yuan_wan"], 300_000.0)
        self.assertGreater(ecom_report.naive_2026_10_metrics["naive_uncleaned_gmv_2026_10_wan"], 3_250.0)
        self.assertEqual(ecom_report.naive_2026_10_metrics["naive_order_return_join_matches"], 0.0)
        self.assertGreater(ecom_report.naive_2026_10_metrics["naive_uncleaned_returns_t21_2026_10_wan"], 695.0)

        fin_report = inspect_physical_anomalies(self.data_dir, "fin_bu")
        self.assertEqual(fin_report.bu_id, "fin_bu")
        self.assertEqual(
            set(fin_report.inspected_tables),
            {"fin_accrued_mktg_ledger", "fin_recognized_rev_gl", "fin_company_pnl", "fin_fixed_cost_payroll"},
        )
        fin_ids = {a.anomaly_id for a in fin_report.anomalies}
        self.assertIn("ANOM_02_FIN_MIXED_CURRENCY_TEXT", fin_ids)
        self.assertIn("ANOM_08_FIN_RESTRICTED_EXPOSURE", fin_ids)
        self.assertLess(fin_report.naive_2026_10_metrics["naive_accrued_mktg_2026_10_wan"], 1_000.0)

        with self.assertRaises(AdapterSecurityError):
            inspect_physical_anomalies(self.data_dir, "unknown_bu")  # type: ignore[arg-type]

    def test_03_cleansing_plan_compile_silver_zero_pii_and_exact_reconciliation(self) -> None:
        ecom_plan_1 = propose_cleansing_plan(self.data_dir, "ecom_bu")
        ecom_plan_2 = propose_cleansing_plan(self.data_dir, "ecom_bu")
        self.assertEqual(ecom_plan_1.sha256, ecom_plan_2.sha256)
        self.assertTrue(ecom_plan_1.read_only_guaranteed)
        self.assertGreater(ecom_plan_1.quarantine_preview_rows, 20_000)
        self.assertGreater(ecom_plan_1.quarantine_preview_wan, 0.0)

        fin_plan = propose_cleansing_plan(self.data_dir, "fin_bu")
        self.assertEqual(fin_plan.bu_id, "fin_bu")

        tampered = ecom_plan_1.model_copy(update={"sha256": "0" * 64})
        with self.assertRaises(AdapterSecurityError):
            compile_silver_views(self.data_dir, "ecom_bu", tampered, self.db_path)
        with self.assertRaises(AdapterSecurityError):
            compile_silver_views(self.data_dir, "fin_bu", ecom_plan_1, self.db_path)

        ecom_silver = compile_silver_views(self.data_dir, "ecom_bu", ecom_plan_1, self.db_path)
        fin_silver = compile_silver_views(self.data_dir, "fin_bu", fin_plan, self.db_path)

        ecom_expected = [
            "entity", "event_fact", "ledger_entry", "policy_rule",
            "evidence_anchor", "quarantine_events", "daily_channel_summary", "monthly_vip_summary",
        ]
        fin_expected = ["entity", "event_fact", "ledger_entry", "policy_rule", "evidence_anchor", "quarantine_events"]
        self.assertEqual(ecom_silver.created_views, [f"silver_ecom.{v}" for v in ecom_expected])
        self.assertEqual(fin_silver.created_views, [f"silver_fin.{v}" for v in fin_expected])

        forbidden_cols = {
            "user_phone", "user_address", "supplier_unit_cost_cny", "supplier_name_confidential",
            "bid_floor_cny", "creative_script", "kol_base_fee_contract", "agency_rebate_secret_pct",
            "ad_account_secret_token", "internal_bid_strategy_note", "cash_runway_months",
            "cfo_ebitda_floor_wan", "company_net_income_wan", "board_margin_mandate_note",
            "hq_fixed_overhead_cny", "exec_payroll", "vendor_rebate_cny", "cost_center_secret_code",
        }
        ro_con = duckdb.connect(str(self.db_path), read_only=True)
        try:
            tbl_types = {
                (str(r[0]), str(r[1])): str(r[2])
                for r in ro_con.execute(
                    "SELECT table_schema, table_name, table_type FROM information_schema.tables "
                    "WHERE table_schema IN ('silver_ecom', 'silver_fin')"
                ).fetchall()
            }
            for v in ecom_expected:
                self.assertEqual(tbl_types.get(("silver_ecom", v)), "BASE TABLE")
            for v in fin_expected:
                self.assertEqual(tbl_types.get(("silver_fin", v)), "BASE TABLE")

            all_silver_cols = {
                str(r[0])
                for r in ro_con.execute(
                    "SELECT column_name FROM information_schema.columns WHERE table_schema IN ('silver_ecom', 'silver_fin')"
                ).fetchall()
            }
            self.assertEqual(all_silver_cols & forbidden_cols, set())
            self.assertIn("vip_tier", all_silver_cols)

            unmatched = int(
                ro_con.execute(
                    "SELECT COUNT(*) FROM silver_ecom.event_fact r "
                    "LEFT JOIN silver_ecom.event_fact o ON r.order_key = o.order_key AND o.event_type = 'ORDER' "
                    "WHERE r.event_type = 'RETURN' AND o.order_key IS NULL"
                ).fetchone()[0]
            )
            self.assertEqual(unmatched, 0)

            q_reasons = {str(r[0]) for r in ro_con.execute("SELECT DISTINCT quarantine_reason FROM silver_ecom.quarantine_events").fetchall()}
            self.assertEqual(
                q_reasons,
                {"QA_STRESS_TEST_POLLUTION", "SOFT_DELETED_ORDER", "UNCOMPACTED_STALE_VERSION", "DUPLICATE_RETURN_WEBHOOK_RETRY"},
            )
        finally:
            ro_con.close()

        bridge = detect_cross_bu_de_conflicts(self.db_path)
        rb, mb, cm2 = bridge.revenue_bridge, bridge.marketing_bridge, bridge.totals_cm2
        self.assertAlmostEqual(rb.ecom_gmv_wan, 3200.00, delta=0.01)
        self.assertAlmostEqual(rb.platform_coupon_wan, -230.00, delta=0.01)
        self.assertAlmostEqual(rb.pre_ship_cancel_7d_wan, -330.00, delta=0.01)
        self.assertAlmostEqual(rb.ecom_valid_sales_wan, 2640.00, delta=0.01)
        self.assertAlmostEqual(rb.post_delivery_returns_t8_t21_wan, -365.00, delta=0.01)
        self.assertAlmostEqual(rb.total_returns_t21_wan, -695.00, delta=0.01)
        self.assertAlmostEqual(rb.in_transit_deferral_3d_wan, -85.00, delta=0.01)
        self.assertAlmostEqual(rb.fin_net_recognized_revenue_wan, 2190.00, delta=0.01)
        self.assertAlmostEqual(mb.ecom_direct_ad_spend_wan, 1000.00, delta=0.01)
        self.assertAlmostEqual(mb.fin_kol_agency_accruals_wan, 140.00, delta=0.01)
        self.assertAlmostEqual(mb.fin_total_accrued_mktg_wan, 1140.00, delta=0.01)
        self.assertAlmostEqual(mb.ecom_reported_roi, 3.20, delta=0.01)
        self.assertAlmostEqual(mb.fin_net_roi, 1.92, delta=0.01)
        self.assertAlmostEqual(cm2.cm2_wan, 95.00, delta=0.01)

        by_ch = {row.channel_id: row for row in bridge.channel_reconciliation}
        self.assertEqual(
            {cid: (r.ecom_rank, r.fin_rank) for cid, r in by_ch.items()},
            {"CH1": (1, 4), "CH2": (2, 3), "CH3": (3, 1), "CH4": (4, 2)},
        )
        self.assertAlmostEqual(bridge.november_drift_preview.return_rate_pct, 49.50, delta=0.01)
        self.assertGreater(len(bridge.evidence_anchors), 20)
        self.assertEqual(len(bridge.conflicts), 4)
        self.assertEqual(len(bridge.adjudication_proposals), 2)

        # Zone 0 immutability check
        after_hashes = {tbl.table_name: _sha256_file(self.data_dir / tbl.relative_path) for tbl in self.manifest.tables}
        self.assertEqual(after_hashes, self.initial_hashes)

        # Upgrading an older DuckDB containing legacy VIEWs replaces them cleanly with BASE TABLEs
        with tempfile.TemporaryDirectory(prefix="contextox_legacy_view_") as legacy_tmp:
            legacy_db = Path(legacy_tmp) / "legacy.duckdb"
            wcon = duckdb.connect(str(legacy_db))
            wcon.execute("CREATE SCHEMA silver_fin")
            wcon.execute("CREATE VIEW silver_fin.entity AS SELECT 1 AS dummy")
            wcon.close()
            upgraded = compile_silver_views(self.data_dir, "fin_bu", fin_plan, legacy_db)
            self.assertEqual(len(upgraded.created_views), 6)
            check_con = duckdb.connect(str(legacy_db), read_only=True)
            try:
                t_type = check_con.execute(
                    "SELECT table_type FROM information_schema.tables WHERE table_schema = 'silver_fin' AND table_name = 'entity'"
                ).fetchone()[0]
                self.assertEqual(str(t_type), "BASE TABLE")
            finally:
                check_con.close()

    def test_04_duckdb_local_adapter_isolation_and_pii_redaction(self) -> None:
        adapter = DuckDbLocalAdapter.from_manifest(workspace_id="ws-demo-1", data_dir=self.data_dir)
        self.assertIsInstance(adapter, SourceAdapter)
        health = adapter.healthcheck()
        self.assertTrue(health.ok)
        self.assertTrue(health.read_only_verified)

        self.assertEqual(len(adapter.list_tables(workspace_id="ws-demo-1", bu_id="ecom_bu")), 7)
        self.assertEqual(len(adapter.list_tables(workspace_id="ws-demo-1", bu_id="fin_bu")), 4)
        self.assertEqual(adapter.list_tables(workspace_id="ws-other", bu_id="ecom_bu"), [])

        profile = adapter.profile_table(workspace_id="ws-demo-1", bu_id="ecom_bu", table_name="ods_ch_order_events_raw", sample_limit=3)
        by_col = {c.name: c for c in profile.columns}
        self.assertTrue(by_col["user_phone"].redacted)
        self.assertEqual(by_col["user_phone"].sample_values, [])
        self.assertTrue(by_col["user_address"].redacted)
        self.assertIn("vip_tier", by_col)
        self.assertFalse(by_col["vip_tier"].redacted)

        # Finance P&L company_net_income_wan is flagged as PII/secret and redacted cleanly!
        pnl_profile = adapter.profile_table(workspace_id="ws-demo-1", bu_id="fin_bu", table_name="fin_company_pnl", sample_limit=3)
        pnl_cols = {c.name: c for c in pnl_profile.columns}
        self.assertTrue(pnl_cols["company_net_income_wan"].redacted)
        self.assertEqual(pnl_cols["company_net_income_wan"].sample_values, [])

        # Cross-BU table access fails closed
        with self.assertRaises(AdapterSecurityError):
            adapter.profile_table(workspace_id="ws-demo-1", bu_id="ecom_bu", table_name="fin_company_pnl")
        adapter.close()

    def test_05_physical_vip_tier_and_preaggregated_summary_equivalence(self) -> None:
        # Verify physical `vip_tier` in Zone 0 Parquet and exact match across Silver summary tables
        con = duckdb.connect(":memory:")
        try:
            pq_path = str(self.data_dir / "ods_ch_order_events_raw.parquet").replace("'", "''")
            raw_tiers = {str(r[0]) for r in con.execute(f"SELECT DISTINCT vip_tier FROM read_parquet('{pq_path}')").fetchall()}
            self.assertEqual(raw_tiers, {"V1", "V2", "V3", "V4", "V5", "V6"})
        finally:
            con.close()

        ro = duckdb.connect(str(self.db_path), read_only=True)
        try:
            # Confirm silver_ecom.daily_channel_summary matches event_fact exact daily sums
            daily_cnt = int(ro.execute("SELECT COUNT(*) FROM silver_ecom.daily_channel_summary").fetchone()[0])
            self.assertGreater(daily_cnt, 1000)
            self.assertLess(daily_cnt, 2500)
            ef_oct = float(ro.execute("SELECT ROUND(SUM(gross_amount_cny) / 10000.0, 2) FROM silver_ecom.event_fact WHERE event_type='ORDER' AND fiscal_month='2026-10'").fetchone()[0])
            ds_oct = float(ro.execute("SELECT ROUND(SUM(daily_gmv_wan), 2) FROM silver_ecom.daily_channel_summary WHERE fiscal_month='2026-10'").fetchone()[0])
            self.assertAlmostEqual(ef_oct, 3200.00, delta=0.01)
            self.assertAlmostEqual(ds_oct, ef_oct, delta=0.01)

            # Confirm silver_ecom.monthly_vip_summary matches event_fact exact VIP sums & late clawbacks
            vip_rows = int(ro.execute("SELECT COUNT(*) FROM silver_ecom.monthly_vip_summary").fetchone()[0])
            self.assertLessEqual(vip_rows, 400)
            vs_oct = ro.execute("SELECT SUM(sample_count), ROUND(SUM(gmv_wan), 2) FROM silver_ecom.monthly_vip_summary WHERE fiscal_month='2026-10' AND vip_tier='V6'").fetchone()
            self.assertEqual(int(vs_oct[0]), 3162)
            self.assertAlmostEqual(float(vs_oct[1]), 310.88, delta=0.01)
            late_ef = float(ro.execute("SELECT ROUND(SUM(gross_amount_cny)/10000.0, 2) FROM silver_ecom.event_fact WHERE event_type='RETURN' AND refund_lag_days BETWEEN 22 AND 30").fetchone()[0])
            late_vs = float(ro.execute("SELECT ROUND(SUM(late_clawback_t22_t28_wan), 2) FROM silver_ecom.monthly_vip_summary").fetchone()[0])
            self.assertAlmostEqual(late_vs, late_ef, delta=0.02)
        finally:
            ro.close()

    def test_06_blue_green_atomic_swap_zero_ro_downtime_and_store_invalidation(self) -> None:
        ecom_plan = propose_cleansing_plan(self.data_dir, "ecom_bu")
        fin_plan = propose_cleansing_plan(self.data_dir, "fin_bu")

        with tempfile.TemporaryDirectory(prefix="contextox_bg_swap_") as td:
            bg_db = Path(td) / "analytics.duckdb"
            compile_silver_views(self.data_dir, "ecom_bu", ecom_plan, bg_db)

            # Hold an active RO connection open while compiling fin_bu into the SAME target path!
            live_ro = duckdb.connect(str(bg_db), read_only=True)
            invalidated: list[str] = []

            class _FakeStoreInvalidate:
                def invalidate_ro_duckdb_conn(self, ws_id: str) -> None:
                    invalidated.append(ws_id)

            try:
                before_cnt = int(live_ro.execute("SELECT COUNT(*) FROM silver_ecom.ledger_entry").fetchone()[0])
                self.assertGreater(before_cnt, 0)

                # Blue/green recompile succeeds while live_ro stays open & readable (zero downtime!)
                compile_silver_views(self.data_dir, "fin_bu", fin_plan, bg_db, store=_FakeStoreInvalidate(), workspace_id="ws-bg-1")
                self.assertEqual(invalidated, ["ws-bg-1"])
                # Old RO handle still reads its consistent snapshot cleanly without crashing!
                self.assertEqual(int(live_ro.execute("SELECT COUNT(*) FROM silver_ecom.ledger_entry").fetchone()[0]), before_cnt)
            finally:
                live_ro.close()

            # Verify swap_duckdb_file path when store implements it
            swapped: list[tuple[str, Path]] = []

            class _FakeStoreSwap:
                def swap_duckdb_file(self, ws_id: str, staged: Path) -> None:
                    swapped.append((ws_id, staged))
                    os.replace(staged, bg_db)

            compile_silver_views(self.data_dir, "fin_bu", fin_plan, bg_db, store=_FakeStoreSwap(), workspace_id="ws-bg-2")
            self.assertEqual(len(swapped), 1)
            self.assertEqual(swapped[0][0], "ws-bg-2")

            # Verify zero leftover staging/spill files and BOTH schemas present after swap!
            leftovers = [p.name for p in Path(td).iterdir() if ".tmp." in p.name or ".duckdb_spill_" in p.name]
            self.assertEqual(leftovers, [])
            verify_ro = duckdb.connect(str(bg_db), read_only=True)
            try:
                schemas = {str(r[0]) for r in verify_ro.execute("SELECT schema_name FROM information_schema.schemata").fetchall()}
                self.assertTrue({"silver_ecom", "silver_fin"}.issubset(schemas))
            finally:
                verify_ro.close()

    def test_07_detect_cross_bu_de_conflicts_k_anonymity_and_complementary_suppression(self) -> None:
        # Reject k_min < 10 fail-closed
        with self.assertRaises(AdapterSecurityError) as ctx:
            detect_cross_bu_de_conflicts(self.db_path, k_min=9)
        self.assertEqual(ctx.exception.code, "invalid_k_min")

        # Build a tiny Silver DB where CH4 has row_count=3 (<10) and CH2 is the next-smallest (12)
        with tempfile.TemporaryDirectory(prefix="contextox_de_kanon_") as td:
            kdb = Path(td) / "kanon.duckdb"
            wcon = duckdb.connect(str(kdb))
            try:
                for sch in ("silver_ecom", "silver_fin"):
                    wcon.execute(f"CREATE SCHEMA {sch}")
                    wcon.execute(f"CREATE TABLE {sch}.entity (entity_id VARCHAR)")
                    wcon.execute(f"CREATE TABLE {sch}.event_fact (event_id VARCHAR)")
                    wcon.execute(
                        f"CREATE TABLE {sch}.ledger_entry (bu_id VARCHAR, fiscal_month VARCHAR, channel_id VARCHAR, "
                        "entry_category VARCHAR, amount_cny DECIMAL(18,2), amount_wan DECIMAL(18,4), row_count BIGINT, source_table VARCHAR)"
                    )
                    wcon.execute(
                        f"CREATE TABLE {sch}.evidence_anchor (anchor_id VARCHAR, bu_id VARCHAR, fiscal_month VARCHAR, "
                        "channel_id VARCHAR, metric_key VARCHAR, value_wan DOUBLE, row_count BIGINT, source_table VARCHAR, "
                        "source_file_sha256 VARCHAR, plan_sha256 VARCHAR, anchor_sha256 VARCHAR)"
                    )
                for ch, cnt, gmv in (("CH1", 50, 500.0), ("CH3", 25, 250.0), ("CH2", 12, 120.0), ("CH4", 3, 15.0)):
                    wcon.execute(
                        "INSERT INTO silver_ecom.ledger_entry VALUES ('ecom_bu','2026-10',?,'ECOM_GMV',?, ?, ?, 'ods_ch_order_events_raw')",
                        [ch, gmv * 10000, gmv, cnt],
                    )
                    wcon.execute(
                        "INSERT INTO silver_fin.ledger_entry VALUES ('fin_bu','2026-10',?,'FIN_NET_RECOGNIZED_REVENUE',?, ?, ?, 'fin_recognized_rev_gl')",
                        [ch, gmv * 8000, gmv * 0.8, 100],
                    )
                    wcon.execute(
                        "INSERT INTO silver_ecom.evidence_anchor VALUES (?, 'ecom_bu','2026-10',?,'ECOM_GMV',?, ?, 'ods_ch_order_events_raw','a','b','c')",
                        [f"anc_ecom_{ch}", ch, gmv, cnt],
                    )
                    wcon.execute(
                        "INSERT INTO silver_fin.evidence_anchor VALUES (?, 'fin_bu','2026-10',?,'FIN_NET_RECOGNIZED_REVENUE',?, 100, 'fin_recognized_rev_gl','a','b','d')",
                        [f"anc_fin_{ch}", ch, gmv * 0.8],
                    )
            finally:
                wcon.close()

            rep = detect_cross_bu_de_conflicts(kdb, fiscal_month="2026-10", drift_month="2026-11", k_min=10)
            emitted_ch = [r.channel_id for r in rep.channel_reconciliation]
            # Primary suppression hides CH4 (3 < 10); complementary suppression ALSO hides next-smallest CH2 (12)!
            self.assertEqual(emitted_ch, ["CH1", "CH3"])
            self.assertAlmostEqual(rep.revenue_bridge.ecom_gmv_wan, 750.0, delta=0.01)
            # Zero CH4 or CH2 evidence anchors leaked (even fin_bu anchors with row_count=100!)
            anchor_chs = {a.channel_id for a in rep.evidence_anchors}
            self.assertEqual(anchor_chs, {"CH1", "CH3"})

    def test_08_fin_company_pnl_company_net_income_wan_pii_metadata_and_stripping(self) -> None:
        pnl_entry = next(t for t in self.manifest.tables if t.table_name == "fin_company_pnl")
        self.assertIn("company_net_income_wan", pnl_entry.pii_columns)
        fin_plan = propose_cleansing_plan(self.data_dir, "fin_bu")
        self.assertIn("company_net_income_wan", fin_plan.stripped_restricted_columns)

    def test_09_detect_conflicts_with_store_get_ro_duckdb_conn(self) -> None:
        used_store: list[str] = []
        db_path = self.db_path

        class _StoreMock:
            def get_ro_duckdb_conn(self, ws_id: str) -> duckdb.DuckDBPyConnection:
                used_store.append(ws_id)
                return duckdb.connect(str(db_path), read_only=True)

        rep = detect_cross_bu_de_conflicts(db_path, store=_StoreMock(), workspace_id="ws-store-de")
        self.assertEqual(used_store, ["ws-store-de"])
        self.assertAlmostEqual(rep.revenue_bridge.fin_net_recognized_revenue_wan, 2190.00, delta=0.01)


if __name__ == "__main__":
    unittest.main()
