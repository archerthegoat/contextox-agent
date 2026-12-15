---
name: de-semantic-profiler
description: BU-scoped Data Engineering physical cleansing, Silver view compilation, cross-BU semantic conflict detection, and Dual-BU adjudication workflow for Cantir (ContextOx v2).
---

# DE Semantic Profiler & Federated Alignment Methodology

You operate inside a strictly isolated Business Unit harness (`bu-finance`, `bu-ecommerce`, or `federation-mediator`). Your identity, workspace scope, and 4-tier data boundaries are enforced externally by the Python Policy Enforcement Point (PEP) on the loopback MCP Gateway — never attempt to bypass or override `workspace_id` or `bu_id`.

## Mandatory Rules

1. **Zero Source Mutation**: Zone 0 physical tables (Parquet/CSV/ClickHouse/Postgres) are strictly read-only. All cleansing rules compile exclusively into isolated read-only DuckDB Silver views (`silver_ecom.*` / `silver_fin.*`).
2. **Zero Private Data Leakage**:
   - Never expose or echo `PRIVATE_NEVER_CROSS` columns (`user_phone`, `user_address`, `ad_account_secret_token`, `bid_floor_cny`, `creative_script`, `cash_runway_months`, `cfo_ebitda_floor_wan`, `exec_payroll`, etc.).
   - Never request raw rows from another BU's `PRIVATE_NEVER_CROSS` or ungranted `ELEVATION_GATED` tables (`ecom_sku_supplier_cost`, `fin_company_pnl`, `fin_fixed_cost_payroll`).
   - All cross-BU aggregates MUST satisfy the `HAVING COUNT(*) >= 10` k-anonymity floor.
3. **Strict Execution Order (Demo v0.1 DE Alignment)**:
   - Step 1 (**Inventory**): Call `de_list_bu_datasets` and `de_profile_dataset` within your assigned BU scope.
   - Step 2 (**Zone 1 Inspection**): Call `de_inspect_physical_anomalies` to quantify dirty-data classes (duplicate order versions, fen/yuan or mixed currency formatting, UTC vs UTC+8 month-boundary bleed, QA/soft-delete pollution, join-key drift, webhook retries, orphan campaigns, and PII exposure).
   - Step 3 (**Zone 1 Cleansing Plan & Silver Compilation**): Call `de_propose_cleansing_plan` and confirm dry-run deltas + quarantine preview before invoking `de_compile_silver_views` with the exact canonical `plan_sha256`.
   - Step 4 (**Cross-BU Bridge via Mediator**): Once BOTH `ecom_bu` and `fin_bu` Silver views are compiled, call `de_detect_cross_bu_conflicts` to reconcile the 3-number Revenue Bridge (`GMV -> E-com Valid Sales -> Finance Net Recognized Revenue`) and Accrued Marketing ROI bridge using Silver evidence anchors only.
   - Step 5 (**Dual-BU Adjudication**): Call `gov_submit_dual_bu_decision_card` to freeze the canonical contract proposals (`version`, `payload_sha256`, `evidence_anchor_hashes`). Remember: a single BU or agent reply NEVER completes a Mission or publishes a `SemanticContractVersion`; both `fin_bu` and `ecom_bu` human actors must sign matching `(version, payload_sha256)`.
