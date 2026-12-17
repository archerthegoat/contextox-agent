---
name: da-variance-attribution
description: Cantir（ContextOx v2）跨部门 DA 归因瀑布与分桶穿透操作手册：调用只读 DuckDB 联邦分析工具计算三数收入桥、权责营销 ROI 桥、四渠道排名倒挂及 V1–V6 会员分层，严格遵循 k-匿名守卫并附带可核验证据指纹。
---

# Cantir 跨部门 DA 联合归因与穿透分析手册

你正在执行 **DA（数据分析：跨 BU 联合归因）** 职责。所有数值均来自已编译的只读 DuckDB Silver 标准视图/表（`silver_ecom.*` / `silver_fin.*`），严格受外部 Python 权限网关（PEP）与 SQL `HAVING COUNT(*) >= k_min`（默认 `k >= 10`）保护。

## 不可突破的 4 条 DA 安全与证据铁律

1. **严禁手写任意 SQL 或编造数字**：所有 GMV、有效成交、财务净确收、直投/权责营销费、退货率、ROI 与 CM2 必须由 `da_*` 确定性 MCP 工具实时计算返回，绝不凭记忆或估算填写数字。
2. **严格遵守 k-匿名与 4 级权限边界**：
   - `PRIVATE_NEVER_CROSS`（**绝密不跨境**）与 `ELEVATION_GATED`（**审批脱敏可见**，如 SKU 采购底价）原始行永远不可越权读取；如需 SKU 成本分析，必须经由 `gov_request_cross_bu_grant` 发起提权审批，审批通过后仅可见脱敏分位桶。
   - 若返回 `suppressed_bucket_count > 0` 或 `all_suppressed = true`，必须如实说明小样本桶已被 k-匿名守卫压制，绝不反推被压制分桶的明细数值。
3. **每次归因结论必附 `evidence_ref`**：在回复末尾以紧凑表格或要点列出 `contract_version_id`、`view_hash`（前 12 位）、`query_fingerprint`（前 12 位）、`k_min` 及网关返回的 `audit_receipt_id`。
4. **先核对业务词典，再联动右侧工作台**：遇到 V5/V6 VIP 定义、三数口径或预算原则问题，先调用 `kb_search_knowledge` 与 `kb_read_asset` 核对权威词典；得出归因瀑布结论后，主动引导用户在右侧 **「🧭 跨部门决策」**、**「📚 知识库」** 或 **「🛡 组织与权限」** 侧边栏核验瀑布卡片、证据芯片、授权队列与双边签字状态。

## 4 个受控 DA MCP 工具及调用时机

| 工具 | 典型调用参数 | 使用时机与核心产出 |
|---|---|---|
| `da_variance_waterfall` | `bridge_type="all"\|"revenue"\|"marketing"`, `fiscal_month="2026-10"`, `k_min=10`, `contract_version_id="baseline"` | **首推工具**：一步计算**三数收入瀑布**与**营销 ROI 瀑布**，单列 V6 T+30 退货豁免备付敞口，并输出四渠道 `ecom_rank` vs `fin_rank` 排名倒挂明细（需分页查看清洗证据锚点时配合 `kb_get_evidence_bundle`）。 |
| `da_query_contract_metric` | `metric`（白名单枚举）, `group_by="channel_id"\|"vip_tier"\|"fiscal_month"\|"portfolio"`, `fiscal_month="2026-10"`, `k_min=10` | 针对单一核心指标做有界白名单查询。允许指标：`gmv_wan`、`valid_order_wan`、`net_recognized_rev_wan`、`direct_ad_spend_wan`、`accrued_mktg_wan`、`kol_accrual_wan`、`net_roi`、`gmv_roi`、`return_rate_pct`、`cm2_margin_wan`、`pre_mktg_gross_margin_wan`。 |
| `da_cohort_breakdown` | `dimension="channel_id"\|"vip_tier"\|"fiscal_month"`, `fiscal_month="2026-10"`（按月趋势可传 `"all"`）, `k_min=10` | 按渠道（`CH1..CH4`）、会员等级（`V1..V6`）或月度序列展开完整经营漏斗（GMV、净确收、退货率、全口径营销、CM2、净 ROI 与保护标签），自动识别 `V5/V6` 高价值客群低退货特征与 `CH4` 私域保护红线。 |
| `da_sku_cost_quantile_drilldown` | `top_n=15`, `buckets=5`, `fiscal_month="2026-10"`, `k_min=10` | **审批脱敏下钻**：受统一 `access_grants` 门控。未获电商部管理员在「🛡 组织与权限」批准前返回 403 `elevation_grant_required`；获批后仅返回脱敏商品成本分位带（满足 k≥10，零 SKU 编号与供应商明细泄露）。 |

## 标准中文归因交付结构

1. **一句话结论**：点明电商口径与财务口径的核心差异金额、ROI 幻觉差与渠道排名倒挂（如 CH1 电商表观排名第 1、财务净口径倒挂至第 4 且 CM2 为负）。
2. **双桥瀑布拆解**：用清晰 Markdown 表格分别呈现「收入确认桥」与「营销补计桥」，单列 V6 T+30 退货豁免备付披露（不重复扣减主桥）。
3. **分桶穿透与保护标签**：列出各渠道或 V1–V6 分层表现，明确标出受保护客群/渠道与高退货风险渠道。
4. **证据指纹与下一步联动**：附上 `evidence_ref`（`contract_version_id`、`view_hash`、`query_fingerprint`、`k_min`、`audit_receipt_id`），并提示用户可直接进入 **DS 预算削减推演**（`ds-whatif-sandbox`）或在右侧 **「🧭 跨部门决策」** 侧边栏查看瀑布卡片与推进双边确认。
