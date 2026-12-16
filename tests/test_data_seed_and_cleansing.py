"""Comprehensive unittest suite for Wave 1A:
- 505,600-row deterministic dirty dataset generator (`data_seed.py`)
- Read-only Multi-DB SourceAdapters (`DuckDbLocalAdapter`, `ClickHouseReadOnlyAdapter`)
- Zone 1 Physical Data Cleansing & Knowledge-Structure Alignment (`cleansing.py`)
- DE Cross-BU Conflict Bridge & exact 2026-10 / 2026-11 reconciliation
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import tempfile
import unittest

import duckdb

from contextox.adapters import (
    AdapterDependencyError,
    AdapterQueryError,
    AdapterSecurityError,
    ClickHouseHttpRequest,
    ClickHouseHttpResponse,
    ClickHouseReadOnlyAdapter,
    ClickHouseTableSpec,
    DuckDbLocalAdapter,
    ParameterizedReadQuery,
    QueryLimits,
    SourceAdapter,
)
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
    """End-to-end verification of 505,600-row seed, immutability, Zone 1 cleansing, and DE bridge."""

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
        actual = {
            t.table_name: (t.row_count, t.bu_id, t.access_tier, t.format)
            for t in self.manifest.tables
        }
        self.assertEqual(actual, expected_counts)
        self.assertTrue((self.data_dir / "manifest.json").is_file())

        # Re-run with same seed in a second directory -> byte-identical manifest_sha256!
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

        found_ids = {a.anomaly_id for a in ecom_report.anomalies}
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
        self.assertEqual(found_ids, expected_8_ids)
        for anom in ecom_report.anomalies:
            self.assertGreater(anom.affected_rows, 0, msg=f"{anom.anomaly_id} must affect >0 rows")

        # Verify naive uncleaned 2026-10 metrics are severely distorted before Zone 1 cleansing!
        self.assertGreater(ecom_report.naive_2026_10_metrics["naive_raw_order_sum_as_yuan_wan"], 300_000.0)
        self.assertGreater(ecom_report.naive_2026_10_metrics["naive_uncleaned_gmv_2026_10_wan"], 3_250.0)
        self.assertEqual(ecom_report.naive_2026_10_metrics["naive_order_return_join_matches"], 0.0)
        self.assertGreater(ecom_report.naive_2026_10_metrics["naive_uncleaned_returns_t21_2026_10_wan"], 695.0)

        # Finance inspection stays strictly within fin_bu tables and detects mixed currency text + restricted tables.
        fin_report = inspect_physical_anomalies(self.data_dir, "fin_bu")
        self.assertEqual(fin_report.bu_id, "fin_bu")
        self.assertEqual(
            set(fin_report.inspected_tables),
            {"fin_accrued_mktg_ledger", "fin_recognized_rev_gl", "fin_company_pnl", "fin_fixed_cost_payroll"},
        )
        fin_ids = {a.anomaly_id for a in fin_report.anomalies}
        self.assertIn("ANOM_02_FIN_MIXED_CURRENCY_TEXT", fin_ids)
        self.assertIn("ANOM_08_FIN_RESTRICTED_EXPOSURE", fin_ids)
        # Naive numeric cast fails on formatted Finance strings (significantly understating ¥1,140万!)
        self.assertLess(fin_report.naive_2026_10_metrics["naive_accrued_mktg_2026_10_wan"], 1_000.0)

        # Unknown BU fails closed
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

        # Tampered plan sha256 or cross-BU mismatch must fail closed!
        tampered = ecom_plan_1.model_copy(update={"sha256": "0" * 64})
        with self.assertRaises(AdapterSecurityError):
            compile_silver_views(self.data_dir, "ecom_bu", tampered, self.db_path)
        with self.assertRaises(AdapterSecurityError):
            compile_silver_views(self.data_dir, "fin_bu", ecom_plan_1, self.db_path)

        # Compile both BUs into isolated workspace analytics DuckDB
        ecom_silver = compile_silver_views(self.data_dir, "ecom_bu", ecom_plan_1, self.db_path)
        fin_silver = compile_silver_views(self.data_dir, "fin_bu", fin_plan, self.db_path)

        expected_primitives = [
            "entity",
            "event_fact",
            "ledger_entry",
            "policy_rule",
            "evidence_anchor",
            "quarantine_events",
        ]
        self.assertEqual(ecom_silver.created_views, [f"silver_ecom.{v}" for v in expected_primitives])
        self.assertEqual(fin_silver.created_views, [f"silver_fin.{v}" for v in expected_primitives])

        # Verify ZERO PRIVATE_NEVER_CROSS / ELEVATION_GATED columns exist anywhere in ANY Silver view!
        forbidden_cols = {
            "user_phone",
            "user_address",
            "supplier_unit_cost_cny",
            "supplier_name_confidential",
            "bid_floor_cny",
            "creative_script",
            "kol_base_fee_contract",
            "agency_rebate_secret_pct",
            "ad_account_secret_token",
            "internal_bid_strategy_note",
            "cash_runway_months",
            "cfo_ebitda_floor_wan",
            "board_margin_mandate_note",
            "hq_fixed_overhead_cny",
            "exec_payroll",
            "vendor_rebate_cny",
            "cost_center_secret_code",
        }
        # Verify all 12 Silver objects are materialized BASE TABLEs (never unmaterialized VIEWs)
        ro_con = duckdb.connect(str(self.db_path), read_only=True)
        try:
            tbl_types = {
                (str(r[0]), str(r[1])): str(r[2])
                for r in ro_con.execute(
                    """
                    SELECT table_schema, table_name, table_type
                    FROM information_schema.tables
                    WHERE table_schema IN ('silver_ecom', 'silver_fin')
                    """
                ).fetchall()
            }
            for schema_name in ("silver_ecom", "silver_fin"):
                for prim in expected_primitives:
                    self.assertEqual(
                        tbl_types.get((schema_name, prim)),
                        "BASE TABLE",
                        msg=f"{schema_name}.{prim} must be materialized as BASE TABLE",
                    )

            all_silver_cols = {
                str(r[0])
                for r in ro_con.execute(
                    """
                    SELECT column_name FROM information_schema.columns
                    WHERE table_schema IN ('silver_ecom', 'silver_fin')
                    """
                ).fetchall()
            }
            self.assertEqual(all_silver_cols & forbidden_cols, set())

            # Verify Silver join integrity: 100% of cleaned returns join to cleaned orders via order_key!
            unmatched_returns = int(
                ro_con.execute(
                    """
                    SELECT COUNT(*)
                    FROM silver_ecom.event_fact r
                    LEFT JOIN silver_ecom.event_fact o
                      ON r.order_key = o.order_key AND o.event_type = 'ORDER'
                    WHERE r.event_type = 'RETURN' AND o.order_key IS NULL
                    """
                ).fetchone()[0]
            )
            self.assertEqual(unmatched_returns, 0)

            # Verify quarantine contains all 4 E-com quarantine reasons
            q_reasons = {
                str(r[0])
                for r in ro_con.execute(
                    "SELECT DISTINCT quarantine_reason FROM silver_ecom.quarantine_events"
                ).fetchall()
            }
            self.assertEqual(
                q_reasons,
                {
                    "QA_STRESS_TEST_POLLUTION",
                    "SOFT_DELETED_ORDER",
                    "UNCOMPACTED_STALE_VERSION",
                    "DUPLICATE_RETURN_WEBHOOK_RETRY",
                },
            )
        finally:
            ro_con.close()

        # Run DE Cross-BU Conflict Bridge strictly against Silver summaries
        bridge = detect_cross_bu_de_conflicts(self.db_path)

        # EXACT 2026-10 Revenue Bridge reconciliation (tolerance <= 0.01 万)
        rb = bridge.revenue_bridge
        self.assertAlmostEqual(rb.ecom_gmv_wan, 3200.00, delta=0.01)
        self.assertAlmostEqual(rb.platform_coupon_wan, -230.00, delta=0.01)
        self.assertAlmostEqual(rb.pre_ship_cancel_7d_wan, -330.00, delta=0.01)
        self.assertAlmostEqual(rb.ecom_valid_sales_wan, 2640.00, delta=0.01)
        self.assertAlmostEqual(rb.post_delivery_returns_t8_t21_wan, -365.00, delta=0.01)
        self.assertAlmostEqual(rb.total_returns_t21_wan, -695.00, delta=0.01)
        self.assertAlmostEqual(rb.in_transit_deferral_3d_wan, -85.00, delta=0.01)
        self.assertAlmostEqual(rb.fin_net_recognized_revenue_wan, 2190.00, delta=0.01)

        # EXACT 2026-10 Marketing & ROI Bridge reconciliation
        mb = bridge.marketing_bridge
        self.assertAlmostEqual(mb.ecom_direct_ad_spend_wan, 1000.00, delta=0.01)
        self.assertAlmostEqual(mb.fin_kol_agency_accruals_wan, 140.00, delta=0.01)
        self.assertAlmostEqual(mb.fin_total_accrued_mktg_wan, 1140.00, delta=0.01)
        self.assertAlmostEqual(mb.ecom_reported_roi, 3.20, delta=0.01)
        self.assertAlmostEqual(mb.fin_net_roi, 1.92, delta=0.01)

        # EXACT 2026-10 CM2 totals
        cm2 = bridge.totals_cm2
        self.assertAlmostEqual(cm2.fin_net_recognized_revenue_wan, 2190.00, delta=0.01)
        self.assertAlmostEqual(cm2.cogs_platform_reverse_wan, 955.00, delta=0.01)
        self.assertAlmostEqual(cm2.pre_mktg_gross_margin_wan, 1235.00, delta=0.01)
        self.assertAlmostEqual(cm2.fin_total_accrued_mktg_wan, 1140.00, delta=0.01)
        self.assertAlmostEqual(cm2.cm2_wan, 95.00, delta=0.01)

        # EXACT 4-channel reconciliation & 100% ranking inversion
        by_ch = {row.channel_id: row for row in bridge.channel_reconciliation}
        expected_channels = {
            "CH1": (1300.0, 690.0, -460.0, -40.0, 380.0, 480.0, 350.0, 340.0, -140.0, 1, 4),
            "CH2": (760.0, 520.0, -160.0, -20.0, 240.0, 280.0, 245.0, 275.0, -5.0, 2, 3),
            "CH3": (740.0, 630.0, -55.0, -15.0, 240.0, 240.0, 250.0, 380.0, 140.0, 3, 1),
            "CH4": (400.0, 350.0, -20.0, -10.0, 140.0, 140.0, 110.0, 240.0, 100.0, 4, 2),
        }
        for ch_id, (gmv, net_rev, ret_t21, deferral, direct_ad, tot_mktg, cogs, pre_gm, ch_cm2, e_rank, f_rank) in expected_channels.items():
            row = by_ch[ch_id]
            self.assertAlmostEqual(row.ecom_gmv_wan, gmv, delta=0.01)
            self.assertAlmostEqual(row.fin_net_recognized_revenue_wan, net_rev, delta=0.01)
            self.assertAlmostEqual(row.total_returns_t21_wan, ret_t21, delta=0.01)
            self.assertAlmostEqual(row.in_transit_deferral_3d_wan, deferral, delta=0.01)
            self.assertAlmostEqual(row.ecom_direct_ad_spend_wan, direct_ad, delta=0.01)
            self.assertAlmostEqual(row.fin_total_accrued_mktg_wan, tot_mktg, delta=0.01)
            self.assertAlmostEqual(row.cogs_platform_reverse_wan, cogs, delta=0.01)
            self.assertAlmostEqual(row.pre_mktg_gross_margin_wan, pre_gm, delta=0.01)
            self.assertAlmostEqual(row.cm2_wan, ch_cm2, delta=0.01)
            self.assertEqual(row.ecom_rank, e_rank)
            self.assertEqual(row.fin_rank, f_rank)

        # EXACT 2026-11 CH1 drift slice (49.50% return rate!)
        self.assertEqual(bridge.november_drift_preview.fiscal_month, "2026-11")
        self.assertEqual(bridge.november_drift_preview.channel_id, "CH1")
        self.assertAlmostEqual(bridge.november_drift_preview.return_rate_pct, 49.50, delta=0.01)

        # Verify structured EvidenceAnchors and Dual-BU Adjudication proposals
        self.assertGreater(len(bridge.evidence_anchors), 20)
        self.assertEqual(len(bridge.conflicts), 4)
        self.assertEqual(len(bridge.adjudication_proposals), 2)
        for prop in bridge.adjudication_proposals:
            self.assertEqual(prop.required_approvers, ["fin_bu", "ecom_bu"])
            self.assertEqual(prop.auth_mode, "local-simulated-bu-actor")
            self.assertEqual(len(prop.proposal_sha256), 64)
            self.assertGreater(len(prop.evidence_anchor_hashes), 0)

        # Verify Zone 0 immutability: EVERY source file SHA-256 is byte-identical after cleansing!
        after_hashes = {
            tbl.table_name: _sha256_file(self.data_dir / tbl.relative_path)
            for tbl in self.manifest.tables
        }
        self.assertEqual(after_hashes, self.initial_hashes)

        # Verify upgrading an older DuckDB containing legacy VIEWs replaces them cleanly with BASE TABLEs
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
                    "SELECT table_type FROM information_schema.tables "
                    "WHERE table_schema = 'silver_fin' AND table_name = 'entity'"
                ).fetchone()[0]
                self.assertEqual(str(t_type), "BASE TABLE")
            finally:
                check_con.close()

    def test_04_duckdb_local_adapter_isolation_redaction_and_readonly_guards(self) -> None:
        adapter = DuckDbLocalAdapter.from_manifest(workspace_id="ws-demo-1", data_dir=self.data_dir)
        self.assertIsInstance(adapter, SourceAdapter)
        health = adapter.healthcheck()
        self.assertTrue(health.ok)
        self.assertTrue(health.read_only_verified)
        self.assertEqual(health.readonly_mode, "local_ro")

        ecom_tables = adapter.list_tables(workspace_id="ws-demo-1", bu_id="ecom_bu")
        fin_tables = adapter.list_tables(workspace_id="ws-demo-1", bu_id="fin_bu")
        self.assertEqual(len(ecom_tables), 7)
        self.assertEqual(len(fin_tables), 4)
        self.assertEqual(adapter.list_tables(workspace_id="ws-other", bu_id="ecom_bu"), [])

        # Profile redacts PII columns cleanly
        profile = adapter.profile_table(
            workspace_id="ws-demo-1",
            bu_id="ecom_bu",
            table_name="ods_ch_order_events_raw",
            sample_limit=3,
        )
        by_col = {c.name: c for c in profile.columns}
        self.assertTrue(by_col["user_phone"].redacted)
        self.assertEqual(by_col["user_phone"].sample_values, [])
        self.assertIsNone(by_col["user_phone"].min_value)
        self.assertTrue(by_col["user_address"].redacted)
        self.assertFalse(by_col["raw_status"].redacted)

        # Cross-BU table access fails closed
        with self.assertRaises(AdapterSecurityError):
            adapter.profile_table(workspace_id="ws-demo-1", bu_id="ecom_bu", table_name="fin_company_pnl")

        with self.assertRaises(AdapterSecurityError):
            adapter.execute_read_query(
                ParameterizedReadQuery(
                    workspace_id="ws-demo-1",
                    bu_id="ecom_bu",
                    query_name="cross_bu_probe",
                    sql="SELECT * FROM fin_fixed_cost_payroll LIMIT 5",
                )
            )

        # DDL / DML / filesystem escape / multi-statement rejected fail-closed
        forbidden_queries = [
            "DROP TABLE ods_ch_order_events_raw",
            "INSERT INTO ods_ch_order_events_raw VALUES (1)",
            "DELETE FROM ods_ch_order_events_raw",
            "COPY (SELECT 1) TO '/tmp/evil.csv'",
            "SELECT * FROM read_parquet('/etc/passwd')",
            "SELECT COUNT(*) FROM ods_ch_order_events_raw; DROP TABLE ods_ch_order_events_raw",
            "PRAGMA database_list",
        ]
        for bad_sql in forbidden_queries:
            with self.subTest(sql=bad_sql), self.assertRaises(AdapterSecurityError):
                adapter.execute_read_query(
                    ParameterizedReadQuery(
                        workspace_id="ws-demo-1",
                        bu_id="ecom_bu",
                        query_name="forbidden_probe",
                        sql=bad_sql,
                    )
                )

        # Valid bounded parameterized read query works and emits receipt + columnar view
        result = adapter.execute_read_query(
            ParameterizedReadQuery(
                workspace_id="ws-demo-1",
                bu_id="fin_bu",
                query_name="fin_gl_summary",
                sql=(
                    "SELECT channel_id, COUNT(*) AS cnt "
                    "FROM fin_recognized_rev_gl "
                    "WHERE fiscal_month = $fm "
                    "GROUP BY channel_id ORDER BY channel_id"
                ),
                params={"fm": "2026-10"},
                referenced_tables=["fin_recognized_rev_gl"],
                limits=QueryLimits(max_rows=2, timeout_ms=3000),
            )
        )
        self.assertEqual(result.row_count, 2)
        self.assertTrue(result.truncated)
        self.assertTrue(result.receipt.read_only_enforced)
        self.assertEqual(result.receipt.referenced_tables, ["fin_recognized_rev_gl"])
        self.assertEqual(set(result.to_columnar_dict().keys()), {"channel_id", "cnt"})
        adapter.close()


class ClickHouseReadOnlyAdapterTests(unittest.TestCase):
    """Unit tests verifying ClickHouse readonly=1/2 detection, HTTP GET, {p:Type} bindings, and fail-closed guards."""

    def _make_adapter(self, readonly_value: str) -> tuple[ClickHouseReadOnlyAdapter, list[ClickHouseHttpRequest]]:
        captured: list[ClickHouseHttpRequest] = []

        def fake_transport(req: ClickHouseHttpRequest) -> ClickHouseHttpResponse:
            captured.append(req)
            if "system.settings" in req.sql:
                return ClickHouseHttpResponse(
                    columns=[("value", "String"), ("server_version", "String")],
                    rows=[(readonly_value, "24.8.1")],
                )
            return ClickHouseHttpResponse(
                columns=[("channel_id", "String"), ("gmv_fen", "Int64")],
                rows=[("CH1", 1300000000), ("CH2", 760000000)],
            )

        adapter = ClickHouseReadOnlyAdapter(
            host="127.0.0.1",
            port=8123,
            database="analytics",
            allowlisted_tables=[
                ClickHouseTableSpec(
                    workspace_id="ws-ch-1",
                    bu_id="ecom_bu",
                    table_name="ods_ch_order_events_raw",
                    access_tier="PRIVATE_NEVER_CROSS",
                    post_silver_tier="BOUNDARY_AGGREGATE",
                    pii_columns=("user_phone", "user_address"),
                )
            ],
            transport=fake_transport,
        )
        return adapter, captured

    def test_readonly_1_strips_dynamic_settings_and_uses_http_get(self) -> None:
        adapter, captured = self._make_adapter("1")
        health = adapter.healthcheck()
        self.assertTrue(health.ok)
        self.assertTrue(health.read_only_verified)
        self.assertEqual(health.readonly_mode, "readonly_1")
        self.assertFalse(health.allows_query_settings)
        self.assertEqual(captured[0].method, "GET")
        self.assertEqual(captured[0].settings, {})

        res = adapter.execute_read_query(
            ParameterizedReadQuery(
                workspace_id="ws-ch-1",
                bu_id="ecom_bu",
                query_name="ch_channel_gmv",
                sql=(
                    "SELECT channel_id, SUM(pay_amt_fen) AS gmv_fen "
                    "FROM ods_ch_order_events_raw "
                    "WHERE fiscal_month = {fm:String} "
                    "GROUP BY channel_id"
                ),
                params={"fm": "2026-10"},
                param_types={"fm": "String"},
                referenced_tables=["ods_ch_order_events_raw"],
                limits=QueryLimits(max_rows=100, timeout_ms=4000),
            )
        )
        self.assertEqual(res.row_count, 2)
        self.assertEqual(res.receipt.readonly_mode, "readonly_1")
        self.assertEqual(res.receipt.settings_applied, {})
        # Crucial invariant: readonly=1 NEVER transmits dynamic SETTINGS!
        query_req = captured[1]
        self.assertEqual(query_req.method, "GET")
        self.assertEqual(query_req.settings, {})
        self.assertEqual(query_req.params, {"param_fm": "2026-10"})

    def test_readonly_2_permits_bounded_resource_settings(self) -> None:
        adapter, captured = self._make_adapter("2")
        health = adapter.healthcheck()
        self.assertTrue(health.ok)
        self.assertTrue(health.read_only_verified)
        self.assertEqual(health.readonly_mode, "readonly_2")
        self.assertTrue(health.allows_query_settings)

        res = adapter.execute_read_query(
            ParameterizedReadQuery(
                workspace_id="ws-ch-1",
                bu_id="ecom_bu",
                query_name="ch_channel_gmv_ro2",
                sql="SELECT channel_id, pay_amt_fen FROM ods_ch_order_events_raw WHERE fiscal_month = {fm:String}",
                params={"fm": "2026-10"},
                param_types={"fm": "String"},
                referenced_tables=["ods_ch_order_events_raw"],
                limits=QueryLimits(max_rows=50, timeout_ms=3500, max_result_bytes=65536),
            )
        )
        query_req = captured[1]
        self.assertEqual(query_req.method, "GET")
        self.assertEqual(query_req.settings["max_execution_time"], 4)
        self.assertEqual(query_req.settings["max_result_rows"], 51)
        self.assertEqual(query_req.settings["max_result_bytes"], 65536)
        self.assertEqual(query_req.settings["result_overflow_mode"], "break")
        self.assertEqual(res.receipt.readonly_mode, "readonly_2")
        self.assertEqual(res.receipt.settings_applied, query_req.settings)

    def test_readonly_0_and_ddl_insert_drop_rejected_fail_closed(self) -> None:
        # readonly=0 (writable ClickHouse user) must be refused fail-closed!
        writable_adapter, _ = self._make_adapter("0")
        health = writable_adapter.healthcheck()
        self.assertFalse(health.ok)
        self.assertFalse(health.read_only_verified)
        self.assertEqual(health.error_code, "clickhouse_not_readonly")

        with self.assertRaises(AdapterSecurityError):
            writable_adapter.execute_read_query(
                ParameterizedReadQuery(
                    workspace_id="ws-ch-1",
                    bu_id="ecom_bu",
                    query_name="should_fail",
                    sql="SELECT 1 FROM ods_ch_order_events_raw",
                )
            )

        # DDL / INSERT / DROP / ALTER / SYSTEM / multi-statement rejected BEFORE transport is called!
        adapter, captured = self._make_adapter("1")
        forbidden_sqls = [
            "INSERT INTO ods_ch_order_events_raw VALUES (1)",
            "DROP TABLE ods_ch_order_events_raw",
            "ALTER TABLE ods_ch_order_events_raw DELETE WHERE 1=1",
            "TRUNCATE TABLE ods_ch_order_events_raw",
            "SYSTEM RELOAD DICTIONARY foo",
            "KILL QUERY WHERE query_id = '1'",
            "SELECT 1 FROM ods_ch_order_events_raw; DROP TABLE ods_ch_order_events_raw",
            "SELECT * FROM ods_ch_order_events_raw INTO OUTFILE '/tmp/pwn'",
        ]
        for sql in forbidden_sqls:
            with self.subTest(sql=sql), self.assertRaises(AdapterSecurityError):
                adapter.execute_read_query(
                    ParameterizedReadQuery(
                        workspace_id="ws-ch-1",
                        bu_id="ecom_bu",
                        query_name="evil_ch_query",
                        sql=sql,
                    )
                )
        self.assertEqual(captured, [])

        # Missing/unbound {p:Type} or unauthorized cross-BU table fails closed
        with self.assertRaises(AdapterSecurityError):
            adapter.execute_read_query(
                ParameterizedReadQuery(
                    workspace_id="ws-ch-1",
                    bu_id="ecom_bu",
                    query_name="missing_param",
                    sql="SELECT * FROM ods_ch_order_events_raw WHERE fiscal_month = {fm:String}",
                    params={},
                )
            )
        with self.assertRaises(AdapterSecurityError):
            adapter.execute_read_query(
                ParameterizedReadQuery(
                    workspace_id="ws-ch-1",
                    bu_id="ecom_bu",
                    query_name="unauthorized_table",
                    sql="SELECT * FROM fin_company_pnl",
                )
            )

    def test_missing_optional_clickhouse_driver_graceful_error(self) -> None:
        adapter = ClickHouseReadOnlyAdapter(
            host="127.0.0.1",
            port=8123,
            allowlisted_tables=[
                ClickHouseTableSpec(
                    workspace_id="ws-ch-1",
                    bu_id="ecom_bu",
                    table_name="ods_ch_order_events_raw",
                    access_tier="PRIVATE_NEVER_CROSS",
                )
            ],
        )
        health = adapter.healthcheck()
        self.assertFalse(health.ok)
        self.assertEqual(health.error_code, "clickhouse_driver_missing")
        with self.assertRaises(AdapterDependencyError) as ctx:
            adapter.execute_read_query(
                ParameterizedReadQuery(
                    workspace_id="ws-ch-1",
                    bu_id="ecom_bu",
                    query_name="no_driver_probe",
                    sql="SELECT 1 FROM ods_ch_order_events_raw",
                )
            )
        self.assertEqual(ctx.exception.code, "clickhouse_driver_missing")


if __name__ == "__main__":
    unittest.main()
