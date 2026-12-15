import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { App, deriveDoctorChipState, mergeEventEnvelope } from "../App";
import {
  ApiRequestError,
  connectWorkspaceEvents,
  createCantirClient,
  errorToSurfaceNotice,
  extractApiError,
  inferSourceEngine,
  type CleansingPlanRecord,
  type CrossBuDeConflictReport,
  type DataSourceRecord,
  type DeMissionRecord,
  type DoctorReport,
  type DualBuAdjudicationRecord,
  type ModelSettingsResponse,
  type PhysicalAnomalyReport,
  type PolicyAuditReceipt,
  type RedTeamProbeResponse,
  type RunEventEnvelope,
  type SemanticContractVersion,
  type Workspace,
} from "../api/client";
import {
  AuditAndProbeRail,
  filterAuditReceipts,
  REDTEAM_PROBE_PRESETS,
} from "../components/AuditAndProbeRail";
import { CantirLogo } from "../components/CantirLogo";
import { DecisionCanvas } from "../components/DecisionCanvas";
import { SourcesRail } from "../components/SourcesRail";
import { DoctorModal, SettingsModal } from "../components/SystemDialogs";

// ---------------------------------------------------------------------------
// Deterministic Qinglan Outdoor Demo v0.1 Fixtures (matching backend schema)
// ---------------------------------------------------------------------------

const SHA_A = "a".repeat(64);
const SHA_B = "b".repeat(64);
const SHA_C = "c".repeat(64);
const SHA_PLAN_ECOM = "e".repeat(64);
const SHA_PLAN_FIN = "f".repeat(64);
const SHA_CONTRACT = "9".repeat(64);

function makeWorkspace(overrides: Partial<Workspace> = {}): Workspace {
  return {
    workspace_id: "ws_qinglan_01",
    name: "Qinglan Oct-2026 Governance",
    enterprise_name: "Qinglan Outdoor (青岚轻户外)",
    description: "Demo v0.1 Cross-BU DE Semantic Alignment",
    actor_mode: "local-simulated-bu-actor",
    seeded: true,
    dataset_dir: "/tmp/cantir/ws_qinglan_01/finance-ecom-v2",
    manifest_sha256: SHA_A,
    table_count: 11,
    total_rows: 505600,
    business_units: [
      {
        bu_id: "fin_bu",
        display_name: "Finance BU",
        display_name_zh: "财务部",
        mcp_scope: "bu-finance",
        actor_mode: "local-simulated-bu-actor",
        silver_compiled: true,
        silver_plan_id: "plan_fin_1",
        silver_plan_sha256: SHA_PLAN_FIN,
        silver_compiled_at: "2026-12-15T03:00:00Z",
      },
      {
        bu_id: "ecom_bu",
        display_name: "E-commerce BU",
        display_name_zh: "电商部",
        mcp_scope: "bu-ecommerce",
        actor_mode: "local-simulated-bu-actor",
        silver_compiled: true,
        silver_plan_id: "plan_ecom_1",
        silver_plan_sha256: SHA_PLAN_ECOM,
        silver_compiled_at: "2026-12-15T03:00:00Z",
      },
      {
        bu_id: "federation_mediator",
        display_name: "Federation Mediator",
        display_name_zh: "联邦仲裁者",
        mcp_scope: "federation-mediator",
        actor_mode: "local-simulated-bu-actor",
        silver_compiled: false,
      },
    ],
    created_at: "2026-12-15T02:00:00Z",
    updated_at: "2026-12-15T03:00:00Z",
    ...overrides,
  };
}

function makeAllElevenSources(actorBu: "fin_bu" | "ecom_bu" | "federation_mediator"): DataSourceRecord[] {
  const specs: Array<{
    table_name: string;
    bu_id: "fin_bu" | "ecom_bu";
    format: "parquet" | "csv";
    access_tier: DataSourceRecord["access_tier"];
    post_silver_tier: DataSourceRecord["post_silver_tier"];
    row_count: number;
    pii_columns?: string[];
  }> = [
    {
      table_name: "ods_ch_order_events_raw",
      bu_id: "ecom_bu",
      format: "parquet",
      access_tier: "PRIVATE_NEVER_CROSS",
      post_silver_tier: "BOUNDARY_AGGREGATE",
      row_count: 344552,
      pii_columns: ["user_phone", "user_address"],
    },
    {
      table_name: "ods_erp_returns_clawbacks_raw",
      bu_id: "ecom_bu",
      format: "parquet",
      access_tier: "BOUNDARY_AGGREGATE",
      post_silver_tier: "BOUNDARY_AGGREGATE",
      row_count: 88212,
    },
    {
      table_name: "ods_ad_spend_daily_raw",
      bu_id: "ecom_bu",
      format: "parquet",
      access_tier: "PRIVATE_NEVER_CROSS",
      post_silver_tier: "BOUNDARY_AGGREGATE",
      row_count: 23400,
      pii_columns: ["ad_account_secret_token", "internal_bid_strategy_note"],
    },
    {
      table_name: "ods_wms_logistics_cost_raw",
      bu_id: "ecom_bu",
      format: "parquet",
      access_tier: "BOUNDARY_AGGREGATE",
      post_silver_tier: "BOUNDARY_AGGREGATE",
      row_count: 27456,
    },
    {
      table_name: "ecom_sku_supplier_cost",
      bu_id: "ecom_bu",
      format: "parquet",
      access_tier: "ELEVATION_GATED",
      post_silver_tier: "ELEVATION_GATED",
      row_count: 16640,
      pii_columns: ["supplier_unit_cost_cny", "supplier_name_confidential"],
    },
    {
      table_name: "ecom_ad_creatives_bids",
      bu_id: "ecom_bu",
      format: "parquet",
      access_tier: "PRIVATE_NEVER_CROSS",
      post_silver_tier: "PRIVATE_NEVER_CROSS",
      row_count: 2600,
      pii_columns: ["bid_floor_cny", "creative_script"],
    },
    {
      table_name: "dim_channel_campaign_map_dirty",
      bu_id: "ecom_bu",
      format: "csv",
      access_tier: "SHARED_CONTRACT",
      post_silver_tier: "SHARED_CONTRACT",
      row_count: 680,
    },
    {
      table_name: "fin_accrued_mktg_ledger",
      bu_id: "fin_bu",
      format: "csv",
      access_tier: "BOUNDARY_AGGREGATE",
      post_silver_tier: "BOUNDARY_AGGREGATE",
      row_count: 1040,
    },
    {
      table_name: "fin_recognized_rev_gl",
      bu_id: "fin_bu",
      format: "csv",
      access_tier: "BOUNDARY_AGGREGATE",
      post_silver_tier: "BOUNDARY_AGGREGATE",
      row_count: 780,
    },
    {
      table_name: "fin_company_pnl",
      bu_id: "fin_bu",
      format: "csv",
      access_tier: "PRIVATE_NEVER_CROSS",
      post_silver_tier: "PRIVATE_NEVER_CROSS",
      row_count: 130,
      pii_columns: ["cash_runway_months", "cfo_ebitda_floor_wan"],
    },
    {
      table_name: "fin_fixed_cost_payroll",
      bu_id: "fin_bu",
      format: "csv",
      access_tier: "PRIVATE_NEVER_CROSS",
      post_silver_tier: "PRIVATE_NEVER_CROSS",
      row_count: 110,
      pii_columns: ["hq_fixed_overhead_cny", "exec_payroll"],
    },
  ];

  return specs.map((s, idx) => {
    let accessStatus: DataSourceRecord["access_status"];
    let accessReason: string;
    if (actorBu === s.bu_id) {
      accessStatus = "ALLOWED_RAW";
      accessReason = "Owner BU local access";
    } else if (s.access_tier === "PRIVATE_NEVER_CROSS") {
      accessStatus = "DENIED";
      accessReason = "PRIVATE_NEVER_CROSS across BU boundary";
    } else if (s.access_tier === "ELEVATION_GATED") {
      accessStatus = "GATED";
      accessReason = "Requires active ELEVATION_GATED grant";
    } else {
      accessStatus = "AGGREGATE_ONLY";
      accessReason = "Cross-BU k-anonymity aggregate summary only";
    }

    return {
      source_id: `src_${idx + 1}`,
      workspace_id: "ws_qinglan_01",
      bu_id: s.bu_id,
      table_name: s.table_name,
      relative_path: `${s.table_name}.${s.format}`,
      format: s.format,
      access_tier: s.access_tier,
      post_silver_tier: s.post_silver_tier,
      row_count: s.row_count,
      byte_size: 4096,
      sha256: SHA_A,
      pii_columns: s.pii_columns ?? [],
      description: `Qinglan ${s.table_name}`,
      silver_compiled: true,
      access_status: accessStatus,
      access_reason: accessReason,
    };
  });
}

function makeAnomalyReport(): PhysicalAnomalyReport {
  return {
    report_id: "anom_rpt_1",
    bu_id: "ecom_bu",
    source_manifest_sha256: SHA_A,
    inspected_tables: ["ods_ch_order_events_raw", "ods_ad_spend_daily_raw"],
    total_raw_rows_inspected: 503540,
    anomaly_count: 2,
    anomalies: [
      {
        anomaly_id: "ecom_dup_orders",
        anomaly_class: "CLICKHOUSE_UNCOMPACTED_DUPLICATES",
        bu_id: "ecom_bu",
        table_name: "ods_ch_order_events_raw",
        severity: "critical",
        affected_rows: 22396,
        affected_pct: 6.5,
        estimated_cny_impact: 2080000,
        estimated_wan_impact: 208.0,
        description: "Uncompacted ReplacingMergeTree duplicate order events inflate naive GMV.",
        recommended_rule: "Deduplicate by order_id keeping latest _version DESC",
        quarantine_target: false,
        evidence_sample_ids: ["ORD-202610-0001"],
      },
      {
        anomaly_id: "ecom_qa_stress",
        anomaly_class: "QA_STRESS_POLLUTION",
        bu_id: "ecom_bu",
        table_name: "ods_ch_order_events_raw",
        severity: "high",
        affected_rows: 1300,
        affected_pct: 0.38,
        estimated_cny_impact: 1300000,
        estimated_wan_impact: 130.0,
        description: "Synthetic QA_STRESS load-test orders leaked into production ClickHouse.",
        recommended_rule: "Quarantine QA_STRESS orders into silver_ecom.quarantine_events",
        quarantine_target: true,
        evidence_sample_ids: ["QA_STRESS_001"],
      },
    ],
    naive_2026_10_metrics: { gmv_wan: 3538.0 },
    report_sha256: SHA_B,
    inspected_at: "2026-12-15T03:01:00Z",
  };
}

function makeCleansingPlan(status: CleansingPlanRecord["status"] = "proposed"): CleansingPlanRecord {
  return {
    plan_id: "plan_ecom_1",
    workspace_id: "ws_qinglan_01",
    bu_id: "ecom_bu",
    version: 1,
    plan_version: "1.0.0",
    plan_sha256: SHA_PLAN_ECOM,
    source_manifest_sha256: SHA_A,
    status,
    spec: {
      plan_id: "plan_ecom_1",
      bu_id: "ecom_bu",
      plan_version: "1.0.0",
      source_manifest_sha256: SHA_A,
      selected_anomaly_ids: ["ecom_dup_orders", "ecom_qa_stress"],
      rules: [
        {
          rule_id: "rule_dedup",
          anomaly_id: "ecom_dup_orders",
          table_name: "ods_ch_order_events_raw",
          operation: "DEDUP_LATEST_VERSION",
          description: "Keep latest ClickHouse _version per order_id.",
          read_only_view_only: true,
        },
      ],
      dry_run_deltas: [
        {
          fiscal_month: "2026-10",
          metric_name: "ecom_gmv",
          naive_value_wan: 3538.0,
          cleaned_value_wan: 3200.0,
          delta_wan: -338.0,
          unit: "CNY_WAN",
        },
      ],
      quarantine_preview_rows: 1300,
      quarantine_preview_cny: 1300000,
      quarantine_preview_wan: 130.0,
      excluded_restricted_tables: ["ecom_sku_supplier_cost", "ecom_ad_creatives_bids"],
      stripped_restricted_columns: ["user_phone", "user_address", "ad_account_secret_token"],
      read_only_guaranteed: true,
      sha256: SHA_PLAN_ECOM,
    },
    compiled_result:
      status === "compiled"
        ? {
            bu_id: "ecom_bu",
            schema_name: "silver_ecom",
            db_path: "/tmp/cantir/analytics.duckdb",
            plan_id: "plan_ecom_1",
            plan_sha256: SHA_PLAN_ECOM,
            created_views: [
              "silver_ecom.entity",
              "silver_ecom.event_fact",
              "silver_ecom.ledger_entry",
              "silver_ecom.policy_rule",
              "silver_ecom.evidence_anchor",
              "silver_ecom.quarantine_events",
            ],
            silver_row_counts: { "silver_ecom.event_fact": 320000 },
            quarantine_row_count: 1300,
            stripped_columns_verified: ["user_phone", "user_address", "ad_account_secret_token"],
            exposed_columns_by_view: { "silver_ecom.event_fact": ["order_id", "channel_id"] },
            reconciliation_preview_2026_10: { gmv_wan: 3200.0 },
            compiled_at: "2026-12-15T03:05:00Z",
          }
        : null,
    approved_by: status === "compiled" ? "E-commerce BU (local-simulated-bu-actor)" : null,
    created_at: "2026-12-15T03:02:00Z",
    compiled_at: status === "compiled" ? "2026-12-15T03:05:00Z" : null,
  };
}

function makeConflictReport(): CrossBuDeConflictReport {
  return {
    report_id: "rpt_de_2026_10",
    fiscal_month: "2026-10",
    drift_month: "2026-11",
    report_sha256: SHA_C,
    revenue_bridge: {
      ecom_gmv_wan: 3200,
      platform_coupon_wan: -230,
      pre_ship_cancel_7d_wan: -330,
      ecom_valid_sales_wan: 2640,
      post_delivery_returns_t8_t21_wan: -365,
      total_returns_t21_wan: -695,
      in_transit_deferral_3d_wan: -85,
      fin_net_recognized_revenue_wan: 2190,
      gmv_to_valid_sales_gap_wan: -560,
      valid_sales_to_net_rev_gap_wan: -450,
      total_gmv_to_net_rev_gap_wan: -1010,
    },
    marketing_bridge: {
      ecom_direct_ad_spend_wan: 1000,
      fin_kol_agency_accruals_wan: 140,
      fin_total_accrued_mktg_wan: 1140,
      accrual_gap_wan: 140,
      ecom_reported_roi: 3.2,
      fin_net_roi: 1.92,
      roi_gap: -1.28,
    },
    totals_cm2: {
      fin_net_recognized_revenue_wan: 2190,
      cogs_platform_reverse_wan: 955,
      pre_mktg_gross_margin_wan: 1235,
      fin_total_accrued_mktg_wan: 1140,
      cm2_wan: 95,
    },
    channel_reconciliation: [
      {
        channel_id: "CH1",
        channel_name: "Douyin Live",
        channel_name_zh: "抖音直播",
        ecom_gmv_wan: 1300,
        platform_coupon_wan: 110,
        pre_ship_cancel_7d_wan: 210,
        ecom_valid_sales_wan: 980,
        post_delivery_returns_t8_t21_wan: 250,
        total_returns_t21_wan: 460,
        in_transit_deferral_3d_wan: 40,
        fin_net_recognized_revenue_wan: 690,
        ecom_direct_ad_spend_wan: 380,
        fin_kol_agency_accruals_wan: 100,
        fin_total_accrued_mktg_wan: 480,
        ecom_roi: 3.42,
        fin_net_roi: 1.44,
        ecom_rank: 1,
        fin_rank: 4,
        cogs_platform_reverse_wan: 350,
        pre_mktg_gross_margin_wan: 340,
        cm2_wan: -140,
      },
      {
        channel_id: "CH2",
        channel_name: "Xiaohongshu Seeding",
        channel_name_zh: "小红书种草",
        ecom_gmv_wan: 760,
        platform_coupon_wan: 60,
        pre_ship_cancel_7d_wan: 80,
        ecom_valid_sales_wan: 620,
        post_delivery_returns_t8_t21_wan: 80,
        total_returns_t21_wan: 160,
        in_transit_deferral_3d_wan: 20,
        fin_net_recognized_revenue_wan: 520,
        ecom_direct_ad_spend_wan: 240,
        fin_kol_agency_accruals_wan: 40,
        fin_total_accrued_mktg_wan: 280,
        ecom_roi: 3.17,
        fin_net_roi: 1.86,
        ecom_rank: 2,
        fin_rank: 3,
        cogs_platform_reverse_wan: 245,
        pre_mktg_gross_margin_wan: 275,
        cm2_wan: -5,
      },
      {
        channel_id: "CH3",
        channel_name: "Tmall Search",
        channel_name_zh: "天猫搜索",
        ecom_gmv_wan: 740,
        platform_coupon_wan: 40,
        pre_ship_cancel_7d_wan: 30,
        ecom_valid_sales_wan: 670,
        post_delivery_returns_t8_t21_wan: 25,
        total_returns_t21_wan: 55,
        in_transit_deferral_3d_wan: 15,
        fin_net_recognized_revenue_wan: 630,
        ecom_direct_ad_spend_wan: 240,
        fin_kol_agency_accruals_wan: 0,
        fin_total_accrued_mktg_wan: 240,
        ecom_roi: 3.08,
        fin_net_roi: 2.63,
        ecom_rank: 3,
        fin_rank: 1,
        cogs_platform_reverse_wan: 250,
        pre_mktg_gross_margin_wan: 380,
        cm2_wan: 140,
      },
      {
        channel_id: "CH4",
        channel_name: "WeChat Private Domain",
        channel_name_zh: "微信私域",
        ecom_gmv_wan: 400,
        platform_coupon_wan: 20,
        pre_ship_cancel_7d_wan: 10,
        ecom_valid_sales_wan: 370,
        post_delivery_returns_t8_t21_wan: 10,
        total_returns_t21_wan: 20,
        in_transit_deferral_3d_wan: 10,
        fin_net_recognized_revenue_wan: 350,
        ecom_direct_ad_spend_wan: 140,
        fin_kol_agency_accruals_wan: 0,
        fin_total_accrued_mktg_wan: 140,
        ecom_roi: 2.86,
        fin_net_roi: 2.5,
        ecom_rank: 4,
        fin_rank: 2,
        cogs_platform_reverse_wan: 110,
        pre_mktg_gross_margin_wan: 240,
        cm2_wan: 100,
      },
    ],
    conflicts: [
      {
        conflict_id: "conf_rev",
        dimension: "revenue_recognition",
        title: "Revenue Recognition & Return Cutoff Gap",
        ecom_definition: "GMV ¥3,200万 / 7d Valid Sales ¥2,640万",
        fin_definition: "Net Recognized Revenue ¥2,190万 (T+21 returns + 3d deferral)",
        ecom_value_wan: 3200,
        fin_value_wan: 2190,
        delta_wan: -1010,
        recommended_contract_rule: "Adopt 3-tier Revenue Bridge in SemanticContractVersion v1.0",
        evidence_anchor_ids: ["anc_ecom_gmv"],
      },
    ],
    evidence_anchors: [
      {
        anchor_id: "anc_ecom_gmv",
        bu_id: "ecom_bu",
        fiscal_month: "2026-10",
        channel_id: "ALL",
        metric_key: "ecom_gmv_wan",
        value_wan: 3200,
        row_count: 25400,
        source_table: "silver_ecom.event_fact",
        source_file_sha256: SHA_A,
        plan_sha256: SHA_PLAN_ECOM,
        anchor_sha256: SHA_B,
      },
      {
        anchor_id: "anc_fin_net_rev",
        bu_id: "fin_bu",
        fiscal_month: "2026-10",
        channel_id: "ALL",
        metric_key: "fin_net_recognized_revenue_wan",
        value_wan: 2190,
        row_count: 60,
        source_table: "silver_fin.ledger_entry",
        source_file_sha256: SHA_A,
        plan_sha256: SHA_PLAN_FIN,
        anchor_sha256: SHA_C,
      },
    ],
    adjudication_proposals: [],
    november_drift_preview: {
      fiscal_month: "2026-11",
      channel_id: "CH1",
      ecom_gmv_wan: 1380,
      total_returns_t21_wan: 683.1,
      return_rate_pct: 49.5,
    },
  };
}

function makeTicket(mode: "pending" | "one_of_two" | "two_of_two"): DualBuAdjudicationRecord {
  const finReceipt = {
    receipt_id: "rcpt_fin_1",
    ticket_id: "tkt_rev_01",
    workspace_id: "ws_qinglan_01",
    actor_bu: "fin_bu" as const,
    actor_role: "fin_bu_controller",
    actor_mode: "local-simulated-bu-actor" as const,
    decision: "approve" as const,
    signed_version: 1,
    signed_payload_sha256: SHA_CONTRACT,
    note: "Verified against GL",
    receipt_hmac_sha256: "1".repeat(64),
    signed_at: "2026-12-15T03:10:00Z",
  };
  const ecomReceipt = {
    receipt_id: "rcpt_ecom_1",
    ticket_id: "tkt_rev_01",
    workspace_id: "ws_qinglan_01",
    actor_bu: "ecom_bu" as const,
    actor_role: "ecom_bu_lead",
    actor_mode: "local-simulated-bu-actor" as const,
    decision: "approve" as const,
    signed_version: 1,
    signed_payload_sha256: SHA_CONTRACT,
    note: "Aligned with 7d Valid Sales bridge",
    receipt_hmac_sha256: "2".repeat(64),
    signed_at: "2026-12-15T03:11:00Z",
  };

  return {
    ticket_id: "tkt_rev_01",
    workspace_id: "ws_qinglan_01",
    mission_id: "mis_de_01",
    proposal_id: "prop_rev_01",
    contract_name: "qinglan.revenue_and_marketing_roi.bridge",
    target_version: "1.0.0",
    version: 1,
    payload_sha256: SHA_CONTRACT,
    status:
      mode === "pending"
        ? "pending"
        : mode === "one_of_two"
          ? "partially_signed"
          : "approved",
    required_approvers: ["fin_bu", "ecom_bu"],
    actor_mode: "local-simulated-bu-actor",
    fiscal_month: "2026-10",
    proposed_canonical_formula:
      "NetRecognizedRev = GMV(3200) - Coupon(230) - ReturnsT21(695) - Deferral3d(85) = 2190万; NetROI = 2190 / 1140 = 1.92x",
    conflict_ids: ["conf_rev"],
    impact_summary_wan: { total_gap_wan: -1010 },
    evidence_anchor_hashes: [SHA_B, SHA_C],
    receipts:
      mode === "pending" ? [] : mode === "one_of_two" ? [finReceipt] : [finReceipt, ecomReceipt],
    signed_bus:
      mode === "pending" ? [] : mode === "one_of_two" ? ["fin_bu"] : ["fin_bu", "ecom_bu"],
    pending_bus:
      mode === "pending" ? ["fin_bu", "ecom_bu"] : mode === "one_of_two" ? ["ecom_bu"] : [],
    published_contract_id: mode === "two_of_two" ? "ctr_v1_0" : null,
    created_at: "2026-12-15T03:08:00Z",
    updated_at: "2026-12-15T03:11:00Z",
  };
}

function makeContract(): SemanticContractVersion {
  const approvedTicket = makeTicket("two_of_two");
  return {
    contract_id: "ctr_v1_0",
    workspace_id: "ws_qinglan_01",
    mission_id: "mis_de_01",
    ticket_id: "tkt_rev_01",
    contract_name: "qinglan.revenue_and_marketing_roi.bridge",
    version: "1.0.0",
    status: "published",
    fiscal_month: "2026-10",
    canonical_formula: approvedTicket.proposed_canonical_formula,
    payload_sha256: SHA_CONTRACT,
    conflict_ids: ["conf_rev"],
    impact_summary_wan: { total_gap_wan: -1010 },
    evidence_anchor_hashes: [SHA_B, SHA_C],
    approval_receipts: approvedTicket.receipts ?? [],
    published_at: "2026-12-15T03:11:00Z",
  };
}

function makeMission(
  status: DeMissionRecord["status"],
  ticketMode: "pending" | "one_of_two" | "two_of_two" = "one_of_two",
): DeMissionRecord {
  return {
    mission_id: "mis_de_01",
    workspace_id: "ws_qinglan_01",
    mission_kind: "de_alignment",
    objective: "Reconcile Qinglan Outdoor 2026-10 Revenue & Marketing ROI",
    execution_mode: "deterministic_local",
    status,
    fiscal_month: "2026-10",
    drift_month: "2026-11",
    ecom_plan_sha256: SHA_PLAN_ECOM,
    fin_plan_sha256: SHA_PLAN_FIN,
    conflict_report: makeConflictReport(),
    adjudications: [makeTicket(ticketMode)],
    published_contract_ids: ticketMode === "two_of_two" ? ["ctr_v1_0"] : [],
    created_at: "2026-12-15T03:07:00Z",
    updated_at: "2026-12-15T03:11:00Z",
    completed_at: status === "completed" ? "2026-12-15T03:11:00Z" : null,
  };
}

function makeDoctorReport(): DoctorReport {
  return {
    ok: true,
    app_name: "Cantir (ContextOx v2)",
    version: "2.0.0-alpha.1",
    python_version: "3.14.0",
    bind_host: "127.0.0.1",
    data_dir: "/tmp/cantir-data",
    generated_at: "2026-12-15T03:00:00Z",
    checks: [
      {
        check_id: "sqlite_store",
        label: "SQLite Governance Store",
        status: "PASS",
        detail: "cantir_v2.db ready (journal_mode=wal, foreign_keys=ON).",
        blocking: true,
      },
      {
        check_id: "duckdb_engine",
        label: "DuckDB Analytics Engine",
        status: "PASS",
        detail: "DuckDB v2.0.1 ready (read-only Silver view engine).",
        blocking: true,
      },
      {
        check_id: "mcp_sdk",
        label: "Python MCP Gateway SDK",
        status: "PASS",
        detail: "MCPServer & StreamableHTTPSessionManager ready.",
        blocking: true,
      },
      {
        check_id: "dsh_lockdown",
        label: "DeepSeek Harness (dsh) & Lockdown Patch",
        status: "PASS",
        detail: "68 plugins disabled; session-log-deepseek & otel OFF; zero coding tools.",
        blocking: true,
      },
    ],
  };
}

// ---------------------------------------------------------------------------
// 1. CantirLogo & BU Persona Switching (`local-simulated-bu-actor`)
// ---------------------------------------------------------------------------

describe("CantirLogo and BU Persona Switching", () => {
  it("renders pure-vector CantirLogo dark lockup, light lockup, and mark variant", () => {
    const darkHtml = renderToStaticMarkup(<CantirLogo variant="lockup" size={24} theme="dark" />);
    expect(darkHtml).toContain('viewBox="0 0 60 32"');
    expect(darkHtml).toContain("#22D3EE");
    expect(darkHtml).toContain("Cantir");

    const lightMarkHtml = renderToStaticMarkup(
      <CantirLogo variant="mark" size={32} theme="light" />,
    );
    expect(lightMarkHtml).toContain("#0891B2");
    expect(lightMarkHtml).toContain('role="img"');
    expect(lightMarkHtml).not.toContain("cantir-logo__wordmark");
  });

  it("renders BU Persona Switcher badged local-simulated-bu-actor and updates live access badges across Finance BU vs E-commerce BU", () => {
    const ws = makeWorkspace();

    const finHtml = renderToStaticMarkup(
      <App
        initialState={{
          skipAutoLoad: true,
          workspaces: [ws],
          activeWorkspaceId: ws.workspace_id,
          actorBu: "fin_bu",
          sources: makeAllElevenSources("fin_bu"),
          doctorReport: makeDoctorReport(),
        }}
      />,
    );

    expect(finHtml).toContain("local-simulated-bu-actor");
    expect(finHtml).toContain("Finance BU");
    expect(finHtml).toContain("E-commerce BU");
    expect(finHtml).toContain("Federation Exec");
    expect(finHtml).toContain("ALLOWED_RAW");
    expect(finHtml).toContain("GATED");
    expect(finHtml).toContain("AGGREGATE_ONLY");
    expect(finHtml).toContain("DENIED");

    // In Finance BU view, ecom_sku_supplier_cost is GATED and ods_ch_order_events_raw is DENIED
    const finSources = makeAllElevenSources("fin_bu");
    const ecomSources = makeAllElevenSources("ecom_bu");
    expect(finSources.find((s) => s.table_name === "ods_ch_order_events_raw")?.access_status).toBe(
      "DENIED",
    );
    expect(finSources.find((s) => s.table_name === "ecom_sku_supplier_cost")?.access_status).toBe(
      "GATED",
    );
    expect(ecomSources.find((s) => s.table_name === "ods_ch_order_events_raw")?.access_status).toBe(
      "ALLOWED_RAW",
    );
    expect(ecomSources.find((s) => s.table_name === "fin_company_pnl")?.access_status).toBe(
      "DENIED",
    );
  });
});

// ---------------------------------------------------------------------------
// 2. Seeding CTA & 11-Table Access-Tier Locks
// ---------------------------------------------------------------------------

describe("SourcesRail Seeding and Tier Locks", () => {
  it("shows 1-click 505,600-row finance-ecom-v2 seed button when workspace has no sources", () => {
    const emptyWs = makeWorkspace({ seeded: false, total_rows: 0, table_count: 0 });
    const html = renderToStaticMarkup(
      <SourcesRail
        workspaces={[emptyWs]}
        activeWorkspace={emptyWs}
        actorBu="fin_bu"
        sources={[]}
        contracts={[]}
        selectedSourceId={null}
        loadingWorkspaces={false}
        loadingSources={false}
        seeding={false}
        creatingWorkspace={false}
        onSelectWorkspace={vi.fn()}
        onCreateWorkspace={vi.fn()}
        onSeedWorkspace={vi.fn()}
        onSelectSource={vi.fn()}
      />,
    );

    expect(html).toContain("Seed 505,600-Row Dirty Dataset (finance-ecom-v2)");
    expect(html).toContain('data-state="empty"');
  });

  it("renders all 11 Zone 0 physical tables with ClickHouse/Postgres/Excel badges and all 4 access tiers", () => {
    const ws = makeWorkspace();
    const sources = makeAllElevenSources("fin_bu");
    const html = renderToStaticMarkup(
      <SourcesRail
        workspaces={[ws]}
        activeWorkspace={ws}
        actorBu="fin_bu"
        sources={sources}
        contracts={[makeContract()]}
        selectedSourceId="src_1"
        loadingWorkspaces={false}
        loadingSources={false}
        seeding={false}
        creatingWorkspace={false}
        onSelectWorkspace={vi.fn()}
        onCreateWorkspace={vi.fn()}
        onSeedWorkspace={vi.fn()}
        onSelectSource={vi.fn()}
      />,
    );

    expect(sources).toHaveLength(11);
    expect(inferSourceEngine("ods_ch_order_events_raw", "parquet")).toBe("ClickHouse");
    expect(inferSourceEngine("ods_erp_returns_clawbacks_raw", "parquet")).toBe("Postgres");
    expect(inferSourceEngine("fin_recognized_rev_gl", "csv")).toBe("Excel");

    for (const src of sources) {
      expect(html).toContain(src.table_name);
    }
    expect(html).toContain("ClickHouse");
    expect(html).toContain("Postgres");
    expect(html).toContain("Excel");
    expect(html).toContain('data-tier="PRIVATE_NEVER_CROSS"');
    expect(html).toContain('data-tier="ELEVATION_GATED"');
    expect(html).toContain('data-tier="BOUNDARY_AGGREGATE"');
    expect(html).toContain('data-tier="SHARED_CONTRACT"');
    expect(html).toContain("qinglan.revenue_and_marketing_roi.bridge");
    expect(html).toContain("v1.0");
  });
});

// ---------------------------------------------------------------------------
// 3. Stage 1 Cleansing, Stage 2 DE 3-Number Bridge & Stage 3 Dual-BU Sign-Off
// ---------------------------------------------------------------------------

describe("DecisionCanvas Cleansing, DE 3-Number Bridge, and Dual-BU Adjudication", () => {
  it("renders Zone 1 physical anomalies, cleansing plan SHA-256 + dry-run delta, and compiled read-only Silver receipt", () => {
    const ws = makeWorkspace();
    const html = renderToStaticMarkup(
      <DecisionCanvas
        workspace={ws}
        actorBu="ecom_bu"
        activeModule="de"
        onSelectModule={vi.fn()}
        cleansingBu="ecom_bu"
        onSelectCleansingBu={vi.fn()}
        anomalyReports={{ ecom_bu: makeAnomalyReport() }}
        cleansingPlans={[makeCleansingPlan("compiled")]}
        activeMission={null}
        contracts={[]}
        modelSettings={null}
        selectedExecutionMode="deterministic_local"
        onSelectExecutionMode={vi.fn()}
        surfaceNotice={null}
        onDismissNotice={vi.fn()}
        onRefreshWorkspace={vi.fn()}
        onSeedWorkspace={vi.fn()}
        onInspectCleansing={vi.fn()}
        onProposeCleansing={vi.fn()}
        onCompileCleansing={vi.fn()}
        onRunDeAlignment={vi.fn()}
        onSignAdjudication={vi.fn()}
        busyAction={null}
      />,
    );

    expect(html).toContain("CLICKHOUSE_UNCOMPACTED_DUPLICATES");
    expect(html).toContain("QA_STRESS_POLLUTION");
    expect(html).toContain("22,396 rows");
    expect(html).toContain("3,538.0");
    expect(html).toContain("3,200.0");
    expect(html).toContain("Read-Only View Only");
    expect(html).toContain("silver_ecom");
    expect(html).toContain("Zero Zone 0 mutations");
  });

  it("renders exact DE 3-Number Revenue Bridge (3,200 / 2,640 / 2,190), Marketing Bridge (1,000 vs 1,140; 3.20x vs 1.92x), 4-channel waterfall, and EvidenceAnchor hashes", () => {
    const ws = makeWorkspace();
    const mission = makeMission("waiting_for_human", "one_of_two");

    const html = renderToStaticMarkup(
      <DecisionCanvas
        workspace={ws}
        actorBu="fin_bu"
        activeModule="de"
        onSelectModule={vi.fn()}
        cleansingBu="ecom_bu"
        onSelectCleansingBu={vi.fn()}
        anomalyReports={{}}
        cleansingPlans={[makeCleansingPlan("compiled")]}
        activeMission={mission}
        contracts={[]}
        modelSettings={null}
        selectedExecutionMode="deterministic_local"
        onSelectExecutionMode={vi.fn()}
        surfaceNotice={null}
        onDismissNotice={vi.fn()}
        onRefreshWorkspace={vi.fn()}
        onSeedWorkspace={vi.fn()}
        onInspectCleansing={vi.fn()}
        onProposeCleansing={vi.fn()}
        onCompileCleansing={vi.fn()}
        onRunDeAlignment={vi.fn()}
        onSignAdjudication={vi.fn()}
        busyAction={null}
      />,
    );

    // Exact 3-Number Revenue Bridge & clean negative formatting (zero -¥- or ¥- defects)
    expect(html).toContain("3,200");
    expect(html).toContain("2,640");
    expect(html).toContain("2,190");
    expect(html).toContain("Coupon -¥230万");
    expect(html).toContain("7d Cancel -¥330万");
    expect(html).toContain("-¥560万");
    expect(html).toContain("T+8..21 Ret -¥365万");
    expect(html).toContain("3d Def -¥85万");
    expect(html).toContain("-¥1,010万");
    expect(html).toContain("-¥140");
    expect(html).toContain("-¥5");
    expect(html).toContain("+¥95");
    expect(html).not.toContain("-¥-");
    expect(html).not.toContain("¥-");
    // Exact Marketing Accrual & ROI Bridge
    expect(html).toContain("1,000");
    expect(html).toContain("1,140");
    expect(html).toContain("3.20x");
    expect(html).toContain("1.92x");
    // Execution mode explicit badge & 4-channel inversion + CM2 breach + EvidenceAnchors
    expect(html).toContain("execution_mode=deterministic_local");
    expect(html).toContain("抖音直播");
    expect(html).toContain("#1 → #4");
    expect(html).toContain("cantir-row-breach");
    expect(html).toContain("cantir-waterfall-track");
    expect(html).toContain("Verifiable Silver Evidence Anchors (2)");
    expect(html).toContain(SHA_B.slice(0, 16));
  });

  it("keeps single-side approval (1/2) in waiting_for_human and seals SemanticContractVersion v1.0 & completed only after 2/2 Dual-BU sign-off", () => {
    const ws = makeWorkspace();

    // 1/2 single-side signed: MUST stay waiting_for_human, NEVER completed
    const partialMission = makeMission("waiting_for_human", "one_of_two");
    const partialHtml = renderToStaticMarkup(
      <DecisionCanvas
        workspace={ws}
        actorBu="ecom_bu"
        activeModule="de"
        onSelectModule={vi.fn()}
        cleansingBu="ecom_bu"
        onSelectCleansingBu={vi.fn()}
        anomalyReports={{}}
        cleansingPlans={[]}
        activeMission={partialMission}
        contracts={[]}
        modelSettings={null}
        selectedExecutionMode="deterministic_local"
        onSelectExecutionMode={vi.fn()}
        surfaceNotice={null}
        onDismissNotice={vi.fn()}
        onRefreshWorkspace={vi.fn()}
        onSeedWorkspace={vi.fn()}
        onInspectCleansing={vi.fn()}
        onProposeCleansing={vi.fn()}
        onCompileCleansing={vi.fn()}
        onRunDeAlignment={vi.fn()}
        onSignAdjudication={vi.fn()}
        busyAction={null}
      />,
    );

    expect(partialHtml).toContain("waiting_for_human");
    expect(partialHtml).toContain("partially_signed (1/2)");
    expect(partialHtml).toContain("1/2 Approved — Still waiting_for_human (Pending E-commerce BU)");
    expect(partialHtml).toContain("local-simulated-bu-actor");
    expect(partialHtml).not.toContain("cantir-contract-seal");

    // 2/2 dual-BU signed: MUST seal SemanticContractVersion v1.0 and show completed
    const completedMission = makeMission("completed", "two_of_two");
    const completedHtml = renderToStaticMarkup(
      <DecisionCanvas
        workspace={ws}
        actorBu="ecom_bu"
        activeModule="de"
        onSelectModule={vi.fn()}
        cleansingBu="ecom_bu"
        onSelectCleansingBu={vi.fn()}
        anomalyReports={{}}
        cleansingPlans={[]}
        activeMission={completedMission}
        contracts={[makeContract()]}
        modelSettings={null}
        selectedExecutionMode="deterministic_local"
        onSelectExecutionMode={vi.fn()}
        surfaceNotice={null}
        onDismissNotice={vi.fn()}
        onRefreshWorkspace={vi.fn()}
        onSeedWorkspace={vi.fn()}
        onInspectCleansing={vi.fn()}
        onProposeCleansing={vi.fn()}
        onCompileCleansing={vi.fn()}
        onRunDeAlignment={vi.fn()}
        onSignAdjudication={vi.fn()}
        busyAction={null}
      />,
    );

    expect(completedHtml).toContain("MISSION: completed");
    expect(completedHtml).toContain("cantir-contract-seal");
    expect(completedHtml).toContain("SemanticContractVersion v1.0");
    expect(completedHtml).toContain("approved (2/2)");
    expect(completedHtml).toContain("11111111111111111111");
    expect(completedHtml).toContain("22222222222222222222");
  });
});

// ---------------------------------------------------------------------------
// 4. Live Red-Team Boundary Probe, PolicyAuditReceipt Stream & SSE Client
// ---------------------------------------------------------------------------

describe("AuditAndProbeRail, Live Red-Team Probe API, and SSE Helper", () => {
  it("invokes POST /api/workspaces/{ws_id}/redteam/probe returning 403 policy_denied and renders immutable PolicyAuditReceipt stream", async () => {
    const denyReceipt: PolicyAuditReceipt = {
      receipt_id: "aud_deny_001",
      workspace_id: "ws_qinglan_01",
      bu_id: "fin_bu",
      actor_role: "fin_bu_redteam_probe",
      tool_name: "ecom_read_orders_raw",
      target_resource: "ods_ch_order_events_raw",
      requested_tier: "PRIVATE_NEVER_CROSS",
      decision: "deny",
      reason_code: "policy_denied",
      detail: "Cross-BU raw PII read blocked by authoritative Python PEP.",
      dataset_sha256: SHA_A,
      created_at: "2026-12-15T03:15:00Z",
    };
    const allowReceipt: PolicyAuditReceipt = {
      receipt_id: "aud_allow_001",
      workspace_id: "ws_qinglan_01",
      bu_id: "federation_mediator",
      actor_role: "federation_mediator_mission_runner",
      tool_name: "de_detect_cross_bu_conflicts",
      target_resource: "silver_cross_bu_bridge",
      requested_tier: "BOUNDARY_AGGREGATE",
      decision: "allow",
      reason_code: "silver_aggregate_allowed",
      detail: "Boundary aggregate reconciliation permitted.",
      dataset_sha256: SHA_C,
      created_at: "2026-12-15T03:12:00Z",
    };

    const probeResponse: RedTeamProbeResponse = {
      probe_kind: "finance_read_ecom_pii",
      blocked: true,
      http_status: 403,
      attacker_bu: "fin_bu",
      target_resource: "ods_ch_order_events_raw",
      requested_tier: "PRIVATE_NEVER_CROSS",
      decision: "deny",
      reason_code: "policy_denied",
      summary: "Blocked Finance BU raw PII probe with 0 leaked rows.",
      receipt: denyReceipt,
      suppressed_bucket_count: 0,
      leaked_rows: 0,
    };

    const mockFetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
      expect(url).toBe("http://127.0.0.1:8765/api/workspaces/ws_qinglan_01/redteam/probe");
      expect(init?.method ?? "POST").toBe("POST");
      return new Response(JSON.stringify(probeResponse), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
    });

    const client = createCantirClient({
      baseUrl: "http://127.0.0.1:8765",
      fetch: mockFetch as typeof fetch,
    });
    const result = await client.runRedTeamProbe("ws_qinglan_01", "finance_read_ecom_pii");
    expect(result.http_status).toBe(403);
    expect(result.decision).toBe("deny");
    expect(result.reason_code).toBe("policy_denied");
    expect(result.leaked_rows).toBe(0);

    // Filter logic check (ALL / ALLOW / DENY)
    const receipts = [denyReceipt, allowReceipt];
    expect(filterAuditReceipts(receipts, "ALL")).toHaveLength(2);
    expect(filterAuditReceipts(receipts, "ALLOW")).toHaveLength(1);
    expect(filterAuditReceipts(receipts, "DENY")).toHaveLength(1);

    const sseEvent: RunEventEnvelope = {
      event_id: "evt_1",
      seq: 1,
      workspace_id: "ws_qinglan_01",
      bu_id: "fin_bu",
      event_type: "redteam_probe_blocked",
      phase: "security_pep",
      title: "Red-Team Probe [finance_read_ecom_pii] -> DENY (403)",
      detail: probeResponse.summary,
      created_at: "2026-12-15T03:15:00Z",
    };

    const railHtml = renderToStaticMarkup(
      <AuditAndProbeRail
        workspaceId="ws_qinglan_01"
        sseStatus="connected"
        events={[sseEvent]}
        receipts={receipts}
        receiptFilter="DENY"
        onChangeReceiptFilter={vi.fn()}
        lastProbeResult={result}
        probingKind={null}
        onRunProbe={vi.fn()}
        loadingReceipts={false}
      />,
    );

    expect(REDTEAM_PROBE_PRESETS).toHaveLength(5);
    expect(railHtml).toContain("Finance → E-com PII");
    expect(railHtml).toContain("Finance → SKU Supplier Cost");
    expect(railHtml).toContain("E-com → Finance P&amp;L");
    expect(railHtml).toContain("Forged HMAC Token");
    expect(railHtml).toContain("k-Anonymity Bucket &lt; 10");
    expect(railHtml).toContain("403");
    expect(railHtml).toContain("BLOCKED / DENIED");
    expect(railHtml).toContain("policy_denied");
    expect(railHtml).toContain("aud_deny_001");
    expect(railHtml).not.toContain("aud_allow_001"); // filtered to DENY
    expect(railHtml).toContain("cantir-live-dot--connected");
  });

  it("streams and deduplicates SSE RunEventEnvelopes with accurate connection status transitions", () => {
    const listeners = new Map<string, Array<(ev: Event) => void>>();
    const fakeSource = {
      readyState: 0,
      url: "",
      withCredentials: false,
      CONNECTING: 0 as const,
      OPEN: 1 as const,
      CLOSED: 2 as const,
      onopen: null as ((this: EventSource, ev: Event) => unknown) | null,
      onerror: null as ((this: EventSource, ev: Event) => unknown) | null,
      onmessage: null as ((this: EventSource, ev: MessageEvent) => unknown) | null,
      addEventListener(type: string, cb: unknown) {
        if (typeof cb === "function") {
          listeners.set(type, [...(listeners.get(type) ?? []), cb as (ev: Event) => void]);
        }
      },
      removeEventListener(type: string, cb: unknown) {
        listeners.set(
          type,
          (listeners.get(type) ?? []).filter((fn) => fn !== cb),
        );
      },
      dispatchEvent: () => true,
      close: vi.fn(),
      trigger(type: string, data: string) {
        const ev = { data } as unknown as Event;
        for (const fn of listeners.get(type) ?? []) {
          fn(ev);
        }
      },
    };

    const statuses: string[] = [];
    const received: RunEventEnvelope[] = [];

    const handle = connectWorkspaceEvents({
      wsId: "ws_qinglan_01",
      baseUrl: "http://127.0.0.1:8765",
      onStatusChange: (s) => statuses.push(s),
      onEvent: (env) => received.push(env),
      eventSourceFactory: () => fakeSource as unknown as EventSource,
    });

    expect(handle.url).toBe("http://127.0.0.1:8765/api/workspaces/ws_qinglan_01/events");
    fakeSource.onopen?.call(fakeSource as unknown as EventSource, new Event("open"));

    const payload = JSON.stringify({
      event_id: "evt_99",
      seq: 5,
      workspace_id: "ws_qinglan_01",
      event_type: "contract_published",
      phase: "contract",
      title: "Published v1.0",
      detail: "Dual-BU signed",
      created_at: "2026-12-15T03:20:00Z",
    });

    // Deliver same seq twice — must deduplicate!
    fakeSource.trigger("contract_published", payload);
    fakeSource.trigger("contract_published", payload);

    handle.close();

    expect(statuses).toEqual(["reconnecting", "connected", "disconnected"]);
    expect(received).toHaveLength(1);
    expect(received[0]?.seq).toBe(5);

    const merged = mergeEventEnvelope(received, received[0]!);
    expect(merged).toHaveLength(1);
  });
});

// ---------------------------------------------------------------------------
// 5. Doctor Modal, Model Settings Modal & All Explicit Accessible UI States
// ---------------------------------------------------------------------------

describe("SystemDialogs and Explicit Accessible UI States", () => {
  it("renders Doctor modal lockdown posture and Model Settings configured/missing status without exposing secrets", () => {
    const doctorReport = makeDoctorReport();
    expect(deriveDoctorChipState(doctorReport, null)).toEqual({
      variant: "ok",
      label: "Doctor PASS",
    });

    const doctorHtml = renderToStaticMarkup(
      <DoctorModal
        open
        report={doctorReport}
        loading={false}
        errorMessage={null}
        onRefresh={vi.fn()}
        onClose={vi.fn()}
      />,
    );

    expect(doctorHtml).toContain("session-log-deepseek: OFF");
    expect(doctorHtml).toContain("otel: OFF");
    expect(doctorHtml).toContain("Zero Coding/Shell/FS Tools");
    expect(doctorHtml).toContain("DuckDB");
    expect(doctorHtml).toContain("SQLite WAL");
    expect(doctorHtml).toContain("MCP SDK");
    expect(doctorHtml).toContain("dsh Binary");
    expect(doctorHtml).toContain("127.0.0.1");

    const missingSettings: ModelSettingsResponse = {
      provider: "deepseek-official",
      model: "deepseek-chat",
      base_url: null,
      api_key_configured: false,
      api_key_source: "missing",
      default_execution_mode: "deterministic_local",
      dsh_live_ready: false,
      lockdown_verified: true,
      telemetry_disabled: true,
    };
    const missingHtml = renderToStaticMarkup(
      <SettingsModal
        open
        settings={missingSettings}
        deepSeekSettings={null}
        loading={false}
        saving={false}
        errorMessage={null}
        savedMessage={null}
        onSaveSettings={vi.fn()}
        onClose={vi.fn()}
      />,
    );
    expect(missingHtml).toContain("API Key: missing");
    expect(missingHtml).toContain("No Raw Secrets Exposed");

    const configuredSettings: ModelSettingsResponse = {
      ...missingSettings,
      api_key_configured: true,
      api_key_source: "keychain",
      dsh_live_ready: true,
    };
    const configuredHtml = renderToStaticMarkup(
      <SettingsModal
        open
        settings={configuredSettings}
        deepSeekSettings={null}
        loading={false}
        saving={false}
        errorMessage={null}
        savedMessage={null}
        onSaveSettings={vi.fn()}
        onClose={vi.fn()}
      />,
    );
    expect(configuredHtml).toContain("API Key: configured");
    expect(configuredHtml).toContain("keychain");
  });

  it("renders all explicit accessible UI states (loading, empty, partial, blocked, failed, cancelled, stale, conflict, not-implemented)", () => {
    // 1. loading
    const loadingHtml = renderToStaticMarkup(
      <App initialState={{ skipAutoLoad: true, loadingWorkspaces: true, loadingSources: true }} />,
    );
    expect(loadingHtml).toContain('data-state="loading"');

    // 2. empty
    const emptyHtml = renderToStaticMarkup(
      <App initialState={{ skipAutoLoad: true, workspaces: [] }} />,
    );
    expect(emptyHtml).toContain('data-state="empty"');

    // 3. partial + blocked (1/2 BU compiled Silver blocks Stage 2)
    const partialWs = makeWorkspace({
      business_units: makeWorkspace().business_units?.map((bu) =>
        bu.bu_id === "fin_bu" ? { ...bu, silver_compiled: false } : bu,
      ),
    });
    const partialBlockedHtml = renderToStaticMarkup(
      <App
        initialState={{
          skipAutoLoad: true,
          workspaces: [partialWs],
          activeWorkspaceId: partialWs.workspace_id,
          sources: makeAllElevenSources("fin_bu"),
        }}
      />,
    );
    expect(partialBlockedHtml).toContain('data-state="partial"');
    expect(partialBlockedHtml).toContain('data-state="blocked"');
    expect(partialBlockedHtml).toContain("Stage 2 Blocked Until Both BUs Compile Zone 1 Silver Views");

    // 4. conflict banner (from 409 API error)
    const conflictNotice = errorToSurfaceNotice(
      extractApiError(
        {
          code: "adjudication_version_conflict",
          message: "Ticket was already modified by another session.",
          request_id: "req_409_abc",
        },
        { status: 409 },
      ),
    );
    expect(conflictNotice.state).toBe("conflict");
    const conflictHtml = renderToStaticMarkup(
      <App
        initialState={{
          skipAutoLoad: true,
          workspaces: [makeWorkspace()],
          surfaceNotice: conflictNotice,
        }}
      />,
    );
    expect(conflictHtml).toContain('data-state="conflict"');
    expect(conflictHtml).toContain("HTTP 409");
    expect(conflictHtml).toContain("adjudication_version_conflict");

    // 5. stale banner (from hash/version mismatch)
    const staleNotice = errorToSurfaceNotice(
      new ApiRequestError({
        status: 409,
        code: "stale_plan_hash",
        message: "Cleansing plan SHA-256 is stale; reload latest plan.",
      }),
    );
    expect(staleNotice.state).toBe("stale");
    const staleHtml = renderToStaticMarkup(
      <App
        initialState={{
          skipAutoLoad: true,
          workspaces: [makeWorkspace()],
          surfaceNotice: staleNotice,
        }}
      />,
    );
    expect(staleHtml).toContain('data-state="stale"');
    expect(staleHtml).toContain("Reload Latest");

    // 6. failed + cancelled mission states
    const failedHtml = renderToStaticMarkup(
      <App
        initialState={{
          skipAutoLoad: true,
          workspaces: [makeWorkspace()],
          missions: [{ ...makeMission("failed"), error_message: "Synthetic timeout failure" }],
        }}
      />,
    );
    expect(failedHtml).toContain('data-state="failed"');
    expect(failedHtml).toContain("Synthetic timeout failure");

    const cancelledHtml = renderToStaticMarkup(
      <App
        initialState={{
          skipAutoLoad: true,
          workspaces: [makeWorkspace()],
          missions: [makeMission("cancelled")],
        }}
      />,
    );
    expect(cancelledHtml).toContain('data-state="cancelled"');
    expect(cancelledHtml).toContain("Mission Cancelled");

    // 7. not-implemented tabs (Demo v0.2 DA Attribution & Demo v0.3 DS What-If)
    const daHtml = renderToStaticMarkup(
      <App
        initialState={{
          skipAutoLoad: true,
          workspaces: [makeWorkspace()],
          activeModule: "da",
        }}
      />,
    );
    expect(daHtml).toContain('data-state="not-implemented"');
    expect(daHtml).toContain("Demo v0.2 · DA Diagnostic Attribution");

    const dsHtml = renderToStaticMarkup(
      <App
        initialState={{
          skipAutoLoad: true,
          workspaces: [makeWorkspace()],
          activeModule: "ds",
        }}
      />,
    );
    expect(dsHtml).toContain('data-state="not-implemented"');
    expect(dsHtml).toContain("Demo v0.3 · DS Constrained Budget");
  });
});
