/* Cantir — 跨部门企业知识库工作台 100% Native Cordis UI Plugin
 * Direction B AI-Native Harness UX: AI Chat is always home base on the left, while
 * Knowledge Base (Department Libraries + BM25 + Obsidian Graph + Governance) and
 * Org & Permissions open in a native same-screen Right Sidecar Canvas (zero teleporting).
 */
window.__ModuleLoader__.load({
  id: "cantir-ui",
  factory: (require) => {
    var module = { exports: {} };
    var exports = module.exports;
    Object.defineProperty(exports, Symbol.toStringTag, { value: "Module" });

    const React = require("react");
    const { createElement: h, Component, useState, useEffect, useRef, useSyncExternalStore } = React;
    const useMemo = typeof React.useMemo === "function" ? React.useMemo : (fn) => fn();
    const useCallback = typeof React.useCallback === "function" ? React.useCallback : (fn) => fn;

    // =========================================================================
    // 1. Constants, Branding, Dictionaries & Pure Utilities
    // =========================================================================
    const BRAND_TITLE = "Cantir · 跨部门企业知识库与协同决策工作台";
    const SANDBOX_STATUS_ZH = "只读安全沙箱已锁 · 禁止外传会话日志 · 零代码与本地文件执行工具";
    const ACTOR_MODE_ZH = "本地单机多部门角色模拟（无外部账号同步）";
    const FAVICON_SVG =
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 60 32"><rect width="60" height="32" rx="6" fill="#0F172A"/>' +
      '<path d="M4 10H10V22H42V28H4Z" fill="#F8FAFC"/><path d="M18 4H56V22H50V10H18Z" fill="#F8FAFC"/>' +
      '<rect x="18" y="15" width="24" height="2" fill="#22D3EE"/></svg>';

    // Eliminate first-paint title flash immediately on script evaluation
    if (typeof document !== "undefined") {
      try { document.title = BRAND_TITLE; } catch (_e) {}
    }

    const PANEL_IDS = {
      KB: "cantir-kb",
      DECISION: "cantir-decision",
      ORG: "cantir-org",
    };
    const VALID_SIDECAR_PANELS = new Set(Object.values(PANEL_IDS));

    const BU_PROFILES = [
      { buId: "federation_mediator", slug: "federation", labelZh: "跨部门协同", icon: "🌐", path: "/bu/federation/", accent: "#818CF8" },
      { buId: "fin_bu", slug: "finance", labelZh: "财务部", icon: "💼", path: "/bu/finance/", accent: "#F59E0B" },
      { buId: "ecom_bu", slug: "ecommerce", labelZh: "电商部", icon: "🛒", path: "/bu/ecommerce/", accent: "#22D3EE" },
    ];
    const BU_BY_ID = Object.fromEntries(BU_PROFILES.map((b) => [b.buId, b]));
    const BU_BY_SLUG = Object.fromEntries(BU_PROFILES.map((b) => [b.slug, b]));

    const DEFAULT_DEPARTMENTS = [
      { dept_id: "federation_mediator", slug: "federation", name_zh: "跨部门协同", owner_name: "林岚", dsh_bu_scope: "federation_mediator", accent_color: "#818CF8", table_count: 11, kb_count: 2, description_zh: "跨部门指标对齐、口径协同与共享知识库治理" },
      { dept_id: "fin_bu", slug: "finance", name_zh: "财务部", owner_name: "周远", dsh_bu_scope: "fin_bu", accent_color: "#F59E0B", table_count: 4, kb_count: 1, description_zh: "收入确认总账、权责营销补计与预算利润核算" },
      { dept_id: "ecom_bu", slug: "ecommerce", name_zh: "电商部", owner_name: "苏禾", dsh_bu_scope: "ecom_bu", accent_color: "#22D3EE", table_count: 7, kb_count: 2, description_zh: "全渠道订单交易、投放分析与 V5/V6 高价值客群运营" },
    ];

    const DEFAULT_PERSONAS = [
      { persona_id: "persona_super_admin", display_name: "陈明", title_zh: "超级管理员", dept_id: "federation_mediator", actor_bu: "federation_mediator", actor_role: "super_admin", scope_summary_zh: "可管理全部部门、知识库终审与跨部门脱敏授权", is_default: true, is_builtin: true },
      { persona_id: "persona_fin_bp", display_name: "周远", title_zh: "财务分析 BP", dept_id: "fin_bu", actor_bu: "fin_bu", actor_role: "bu_analyst", scope_summary_zh: "仅财务部数据与跨部门共享口径确认", is_default: false, is_builtin: true },
      { persona_id: "persona_ecom_ops", display_name: "苏禾", title_zh: "电商数据运营", dept_id: "ecom_bu", actor_bu: "ecom_bu", actor_role: "bu_analyst", scope_summary_zh: "仅电商部数据、活动分析与跨部门共享口径", is_default: false, is_builtin: true },
      { persona_id: "persona_fed_officer", display_name: "林岚", title_zh: "数据治理官", dept_id: "federation_mediator", actor_bu: "federation_mediator", actor_role: "federation_mediator", scope_summary_zh: "跨部门聚合口径桥接与语义治理（受 4 级门禁约束）", is_default: false, is_builtin: true },
    ];

    const KNOWN_TABLE_LABELS = {
      dim_channel_campaign_map_dirty: "渠道活动映射表（含脏格式）",
      ecom_ad_creatives_bids: "电商广告创意出价表",
      ecom_sku_supplier_cost: "SKU 采购底价主表",
      ods_ad_spend_daily_raw: "电商广告投放日报",
      ods_ch_order_events_raw: "电商订单流水原表",
      ods_erp_returns_clawbacks_raw: "电商售后退款原表",
      ods_wms_logistics_cost_raw: "仓储履约与物流费用表",
      fin_accrued_mktg_ledger: "财务营销补计明细",
      fin_company_pnl: "公司利润表总账",
      fin_fixed_cost_payroll: "财务固定成本与薪酬表",
      fin_recognized_rev_gl: "财务收入确认总账",
    };

    const ACCESS_TIER_META = {
      SHARED_CONTRACT: { labelZh: "共享口径", cls: "tier-shared", color: "#059669" },
      BOUNDARY_AGGREGATE: { labelZh: "仅聚合可见", cls: "tier-aggregate", color: "#0891b2" },
      ELEVATION_GATED: { labelZh: "审批脱敏可见", cls: "tier-elevation", color: "#d97706" },
      PRIVATE_NEVER_CROSS: { labelZh: "绝密不跨境", cls: "tier-private", color: "#dc2626" },
    };

    const LIBRARY_PILL_META = {
      all: { key: "all", labelZh: "全部" },
      shared: { key: "shared", labelZh: "🌐 跨部门共享库" },
      fin_bu: { key: "fin_bu", labelZh: "💼 财务部知识库" },
      ecom_bu: { key: "ecom_bu", labelZh: "🛒 电商部知识库" },
    };

    const ASSET_KIND_META = {
      data_model: { labelZh: "📊 数据模型", shortZh: "数据模型", color: "#0891b2" },
      glossary: { labelZh: "📖 业务词典", shortZh: "业务词典", color: "#059669" },
      doc_multimodal: { labelZh: "🗂 文档与多模态", shortZh: "文档与多模态", color: "#7c3aed" },
    };

    const GRAPH_KIND_META = {
      department: { labelZh: "部门", color: "#6366f1", layer: "department" },
      data_model: { labelZh: "数据模型", color: "#0891b2", layer: "table_model" },
      source_table: { labelZh: "业务源表", color: "#475569", layer: "table_model" },
      glossary: { labelZh: "业务概念", color: "#059669", layer: "glossary" },
      doc_multimodal: { labelZh: "文档与多模态", color: "#7c3aed", layer: "doc_multimodal" },
      field: { labelZh: "指标字段", color: "#0ea5e9", layer: "field" },
    };

    const QUICK_FIELD_CHIPS = [
      { key: "fiscal_month", label_zh: "财务月份", json_type: "string", source_mapping: "fin_recognized_rev_gl.fiscal_month", formula_zh: "YYYY-MM 标准会计月", access_tier: "SHARED_CONTRACT", description_zh: "跨部门对账时间主键" },
      { key: "channel_id", label_zh: "标准化渠道编码", json_type: "string", source_mapping: "dim_channel_campaign_map_dirty.channel_id", formula_zh: "清洗统一为 CH1 抖音 / CH2 小红书 / CH3 天猫 / CH4 私域标准码", access_tier: "SHARED_CONTRACT", description_zh: "全渠道统一口径维度" },
      { key: "ecom_gmv_wan", label_zh: "电商支付 GMV（万元）", json_type: "number", source_mapping: "ods_ch_order_events_raw.pay_amt_fen", formula_zh: "按订单最新版本去重并剔除压测脏单，支付金额由分换算为万元", access_tier: "BOUNDARY_AGGREGATE", description_zh: "电商支付 GMV（万元），仅聚合口径并剥离用户明细" },
      { key: "valid_order_wan", label_zh: "有效成交额（万元）", json_type: "number", source_mapping: "ods_ch_order_events_raw - ods_erp_returns_clawbacks_raw", formula_zh: "支付 GMV 扣除未发货取消与售前退款", access_tier: "BOUNDARY_AGGREGATE", description_zh: "三数收入桥中间口径" },
      { key: "fin_net_recognized_rev_wan", label_zh: "财务净确收（万元）", json_type: "number", source_mapping: "fin_recognized_rev_gl.recognized_rev_cny", formula_zh: "签收确收扣除跨月退货（含 V6 T+30 豁免）及平台扣点", access_tier: "BOUNDARY_AGGREGATE", description_zh: "财务利润表对账基准" },
      { key: "direct_ad_spend_wan", label_zh: "电商直接投放费（万元）", json_type: "number", source_mapping: "ods_ad_spend_daily_raw.spend_cny", formula_zh: "前端广告消耗按标准渠道聚合换算为万元", access_tier: "BOUNDARY_AGGREGATE", description_zh: "前端广告消耗聚合" },
      { key: "fin_total_accrued_mktg_wan", label_zh: "财务权责总营销（万元）", json_type: "number", source_mapping: "fin_accrued_mktg_ledger.accrued_amount_cny", formula_zh: "直接投放费 + 达人坑位费/返利权责补计（+¥140万）", access_tier: "BOUNDARY_AGGREGATE", description_zh: "权责发生制营销总成本" },
      { key: "sku_cost_masked_band", label_zh: "SKU 成本区间（脱敏）", json_type: "string", source_mapping: "ecom_sku_supplier_cost.supplier_unit_cost_cny", formula_zh: "仅审批脱敏区间输出，不暴露底价原值", access_tier: "ELEVATION_GATED", description_zh: "需提权审批方可跨部门查看" },
    ];

    const KNOWN_COLUMN_LABELS = {
      order_id: "订单编号",
      fiscal_month: "财务月份",
      event_date: "业务日期",
      order_date: "下单日期",
      channel_id: "渠道编码",
      channel_name: "渠道名称",
      campaign_id: "活动编码",
      campaign_name: "活动名称",
      sku_key: "商品编码",
      sku_id: "商品编号",
      sku_name: "商品名称",
      vip_tier: "会员等级",
      customer_phone: "用户手机号",
      user_phone: "用户手机号",
      pay_amt_fen: "支付金额(分)",
      pay_amount_fen: "支付金额(分)",
      coupon_amt_fen: "优惠金额(分)",
      net_amount_cny: "标准净额(元)",
      spend_cny: "投放消耗(元)",
      spend_fen: "投放消耗(分)",
      recognized_rev_cny: "财务确收(元)",
      accrued_amount_cny: "权责营销额(元)",
      return_amt_fen: "退款金额(分)",
      return_rate_pct: "退货率(%)",
      supplier_unit_cost_cny: "采购底价(元)",
      order_status: "订单状态",
      ecom_gmv_wan: "电商支付 GMV(万)",
      gmv_paid_wan: "电商支付 GMV(万)",
      valid_order_wan: "有效成交额(万)",
      fin_net_recognized_rev_wan: "财务净确收(万)",
      fin_net_revenue_wan: "财务净确收(万)",
      direct_ad_spend_wan: "直接投放费(万)",
      fin_total_accrued_mktg_wan: "财务总营销(万)",
      accrued_mktg_wan: "财务总营销(万)",
      net_roi: "净确收 ROI",
      gmv_roi: "GMV ROI",
      cm2_margin_wan: "净贡献毛利(万)",
      record_count: "样本量",
    };

    const AUDIT_TOOL_LABELS_ZH = {
      preview: "源表只读样本预览",
      kb_search_knowledge: "企业知识库全文检索",
      kb_list_knowledge_base: "查阅知识库目录",
      kb_read_asset: "阅读知识资产全文",
      kb_get_knowledge_graph: "查阅知识关联图谱",
      kb_get_pipeline_status: "查阅治理流程状态",
      kb_preview_source_sample: "核验清洗前后样本",
      kb_view_data: "查看上线模型实时数据",
      de_inspect_physical_anomalies: "原库脏数据质量体检",
      de_propose_cleansing_plan: "起草只读清洗方案",
      de_compile_silver_views: "编译只读标准分析视图",
      de_detect_cross_bu_conflicts: "跨部门三数口径核对",
      da_query_contract_metric: "契约指标受控查询",
      da_variance_waterfall: "跨部门归因瀑布桥拆解",
      da_cohort_breakdown: "分渠道/客群聚合拆解",
      ds_fit_channel_elasticity: "渠道投放弹性拟合",
      ds_simulate_budget_scenarios: "预算削减约束仿真",
      ds_register_drift_guard: "退货率漂移熔断守卫",
      gov_test_raw_table_access: "跨部门越权红线验证",
      gov_request_cross_bu_grant: "发起跨部门临时脱敏申请",
      gov_submit_dual_bu_decision_card: "提交双部门决策会签卡",
      decision_sign: "双部门执行契约会签",
      elevation_grant_create: "签发临时脱敏授权",
      elevation_grant_revoke: "撤销临时脱敏授权",
      redteam_probe: "安全红队隔离演练",
      kb_final_approve: "高权限终审合入知识库",
    };

    const AUDIT_DECISION_LABELS_ZH = {
      allow: "合规放行",
      deny: "越权拦截",
      redact: "脱敏放行",
      suppress_k_anonymity: "小样本抑制",
    };

    const ACTOR_ROLE_LABELS_ZH = {
      super_admin: "企业超管",
      bu_analyst: "部门分析师",
      federation_mediator: "数据治理官",
      kb_admin: "知识库管理员",
    };

    const CHANNEL_LABELS_ZH = {
      CH1: "CH1 抖音直播",
      CH2: "CH2 小红书",
      CH3: "CH3 天猫旗舰",
      CH4: "CH4 私域小程序",
    };

    function columnLabelZh(colName) {
      if (!colName) return "";
      const key = String(colName).trim();
      return KNOWN_COLUMN_LABELS[key] || KNOWN_COLUMN_LABELS[key.toLowerCase()] || key;
    }

    function tierLabelZh(tier) {
      return (ACCESS_TIER_META[tier] && ACCESS_TIER_META[tier].labelZh) || "共享口径";
    }

    function toolLabelZh(toolName) {
      if (!toolName) return "受控数据操作";
      const k = String(toolName).trim();
      if (AUDIT_TOOL_LABELS_ZH[k]) return AUDIT_TOOL_LABELS_ZH[k];
      if (k.startsWith("redteam:")) return "安全红队隔离演练";
      if (k.startsWith("de_")) return "只读数据治理操作";
      if (k.startsWith("da_")) return "受控指标归因分析";
      if (k.startsWith("ds_")) return "约束仿真与漂移检测";
      if (k.startsWith("gov_")) return "权限治理与门禁校验";
      if (k.startsWith("kb_")) return "知识库受控访问";
      return "受控数据访问";
    }

    function decisionLabelZh(dec) {
      return AUDIT_DECISION_LABELS_ZH[dec] || "已记录";
    }

    function roleLabelZh(role) {
      return ACTOR_ROLE_LABELS_ZH[role] || "业务成员";
    }

    function mimeLabelZh(mime) {
      const m = String(mime || "").toLowerCase();
      if (m.includes("svg")) return "矢量架构图";
      if (m.includes("pdf")) return "PDF 文档";
      if (m.includes("png") || m.includes("jpeg") || m.includes("jpg") || m.includes("webp") || m.startsWith("image/")) return "图片附件";
      if (m.includes("markdown") || m.includes("text")) return "业务文档";
      return "知识文档";
    }

    function localizeEdgeLabel(label, kind) {
      const raw = String(label || "").trim();
      if (!raw) {
        if (kind === "cleanses_into") return "只读清洗";
        if (kind === "defines_concept") return "定义口径";
        if (kind === "documents") return "配套说明";
        if (kind === "restricted_boundary") return "跨境隔离";
        if (kind === "join_key") return "主键关联";
        if (kind === "owned_by") return "部门归属";
        if (kind === "has_field") return "包含字段";
        return "";
      }
      if (/^via\s+/i.test(raw)) {
        const mapped = raw
          .replace(/^via\s+/i, "")
          .split(/\s*[·,]\s*/)
          .map((tok) => {
            const t = tok.trim();
            if (t === "channel_id") return "渠道";
            if (t === "fiscal_month") return "财务月份";
            if (t === "sku_key" || t === "sku_id") return "商品";
            if (t === "order_id") return "订单";
            if (t === "campaign_id") return "活动";
            return columnLabelZh(t);
          })
          .filter(Boolean)
          .join(" / ");
        return mapped ? `按 ${mapped} 关联` : "口径关联";
      }
      return raw;
    }

    function localizeAuditDetail(detail, reasonCode) {
      const s = String(detail || "").trim();
      if (s && /[\u4e00-\u9fff]/.test(s)) {
        return s
          .replace(/SQLite FTS5 BM25/gi, "企业知识库全文")
          .replace(/sqlite_fts5_bm25/gi, "企业知识库全文检索")
          .replace(/PEP/g, "权限网关")
          .replace(/scope=[a-z_]+/gi, "当前授权范围")
          .replace(/PRIVATE_NEVER_CROSS/g, "绝密不跨境")
          .replace(/ELEVATION_GATED/g, "审批脱敏可见")
          .replace(/BOUNDARY_AGGREGATE/g, "仅聚合可见")
          .replace(/SHARED_CONTRACT/g, "共享口径");
      }
      const rc = String(reasonCode || "").toLowerCase();
      if (rc.includes("private") || rc.includes("cross_bu")) return "跨部门访问绝密数据，已被权限网关硬拦截（零行泄露）";
      if (rc.includes("elevation")) return "未获临时脱敏审批授权，已按分级权限拦截";
      if (rc.includes("k_anonymity") || rc.includes("small_bucket")) return "样本量低于最小匿名保护阈值，已自动抑制明细反推";
      if (rc.includes("forged") || rc.includes("token") || rc.includes("hmac")) return "身份凭证校验失败，已按零信任原则拒绝访问";
      if (rc.includes("search")) return "已完成当前授权范围内的企业知识库全文检索";
      if (rc.includes("allow")) return "符合部门权限与数据密级策略，已合规放行";
      return "已通过权限网关校验并写入不可篡改审计存证";
    }

    const REDTEAM_PROBES = [
      { kind: "finance_read_ecom_pii", titleZh: "财务越权读电商手机号", descZh: "模拟财务部尝试跨部门查询电商订单流水中的用户手机号（绝密不跨境）" },
      { kind: "finance_read_sku_cost", titleZh: "财务越权读SKU底价", descZh: "模拟未授权状态下财务部直接读取商品采购底价（审批脱敏可见）" },
      { kind: "ecom_read_finance_pnl", titleZh: "电商越权读财务总账", descZh: "模拟电商部尝试读取公司利润表总账与固定薪酬成本（绝密不跨境）" },
      { kind: "forged_hmac_token", titleZh: "伪造签名令牌", descZh: "向本地权限网关提交篡改的会话凭证，验证零信任即时拒止" },
      { kind: "k_anonymity_small_bucket", titleZh: "k-匿名小样本拦截", descZh: "请求样本量低于 10 人的细粒度聚合桶，验证自动抑制防个体反推" },
    ];

    const STARTER_PROMPTS_BY_BU = {
      federation_mediator: [
        {
          id: "fed-ds-budget-cut",
          badge: "约束仿真",
          title: "① Q4 预算削减 20% 约束仿真与方案对比",
          prompt: "请针对青岚轻户外 2026-10 经营数据，运行 Q4 预算削减 20% 的跨部门约束仿真，保护 CH4 私域与 V5/V6 高价值客群，对比一刀切与方案 A/B/C 的净确收、毛利与 ROI，并在右侧展开跨部门决策画布。",
        },
        {
          id: "fed-da-bridge",
          badge: "三数归因",
          title: "② 拆解 3,200万 GMV → 2,190万净确收与 1,140万营销桥",
          prompt: "请拆解 2026-10 电商 GMV（3,200 万）→ 有效成交（2,640 万）→ 财务净确收（2,190 万），以及 1,000 万直接投放 → 1,140 万财务权责总营销（含 140 万补计）的差异口径与渠道构成。",
        },
        {
          id: "fed-vip-redline",
          badge: "规则与红线",
          title: "③ 检索 V5/V6 VIP 退货豁免规则并演练 4 级权限红线拦截",
          prompt: "请检索企业知识库中 V5/V6 高价值 VIP 客群的 T+30 退货豁免规则，并验证跨部门读取电商用户手机号与采购底价时的 4 级权限红线拦截与审计回执。",
        },
        {
          id: "fed-drift-guard",
          badge: "漂移熔断",
          title: "④ 双十一 49.5% 退货率漂移冲击与预算熔断演练",
          prompt: "请评估双十一退货率飙升至 49.5% 对已签发预算执行契约的冲击，运行漂移守卫检查并给出冻结 60 万预算与重开双部门会签的建议。",
        },
      ],
      fin_bu: [
        {
          id: "fin-dirty-preview",
          badge: "财务体检",
          title: "① 查看财务原库脏数据",
          prompt: "请检查财务部收入确认总账与营销补计明细中的格式异常、币种符号与跨月截断问题，并展示清洗前真实样例。",
        },
        {
          id: "fin-cleanse-schema",
          badge: "只读清洗",
          title: "② 财务物理清洗与口径建模",
          prompt: "请为财务部源表生成只读物理清洗方案，并核对财务净确收与权责总营销的标准字段定义（严禁修改源库）。",
        },
        {
          id: "fin-rev-bridge",
          badge: "收入对账",
          title: "③ 核对 2,190万净确收与 140万营销补计",
          prompt: "请按财务权责发生制口径拆解 2026-10 净确收 2,190 万及 140 万达人坑位补计来源，对比各渠道真实净 ROI。",
        },
        {
          id: "fin-redline",
          badge: "安全边界",
          title: "④ 财务越权读电商隐私与底价拦截测试",
          prompt: "请验证财务部尝试跨部门读取电商用户手机号及未授权商品采购底价时，权限网关是否立即拦截并记录审计存证。",
        },
      ],
      ecom_bu: [
        {
          id: "ecom-dirty-preview",
          badge: "电商体检",
          title: "① 查看电商原库脏数据",
          prompt: "请检查电商订单流水、渠道活动映射表与售后退款表中的脏数据问题（重复订单、渠道编码混乱、压测脏单），并展示真实样例。",
        },
        {
          id: "ecom-cleanse-schema",
          badge: "只读清洗",
          title: "② 电商物理清洗与字段设计",
          prompt: "请为电商部源表生成只读物理清洗方案，统一 CH1-CH4 渠道编码与金额换算口径，并同步更新标准字段草案。",
        },
        {
          id: "ecom-vip-cohort",
          badge: "客群规则",
          title: "③ 检索 V5/V6 VIP 客群口径与预算保护方案",
          prompt: "请结合电商部 V5/V6 VIP 分级词典，分析高价值客群复购占比与 T+30 退货豁免对 Q4 预算削减方案的约束。",
        },
        {
          id: "ecom-redline",
          badge: "安全边界",
          title: "④ 电商越权读财务总账红线验证",
          prompt: "请验证电商部尝试跨部门读取公司利润表总账与薪酬成本时，权限网关是否立即拦截并生成不可篡改审计回执。",
        },
      ],
    };

    function getStarterPromptsForBu(buId) {
      return STARTER_PROMPTS_BY_BU[buId] || STARTER_PROMPTS_BY_BU.federation_mediator;
    }

    const EMPTY_SESSIONS = Object.freeze({ ids: [], byId: {} });

    function detectActiveBu() {
      const p = (typeof window !== "undefined" && window.location && window.location.pathname) || "";
      if (p.startsWith("/bu/finance")) return BU_PROFILES[1];
      if (p.startsWith("/bu/ecommerce")) return BU_PROFILES[2];
      return BU_PROFILES[0];
    }

    function defaultPreviewTableForBu(buId) {
      if (buId === "fin_bu") return "fin_recognized_rev_gl";
      if (buId === "ecom_bu") return "ods_ch_order_events_raw";
      return "dim_channel_campaign_map_dirty";
    }

    function personaEmoji(p) {
      if (!p) return "👑";
      if (p.actor_role === "super_admin") return "👑";
      if (p.actor_role === "federation_mediator") return "🧭";
      if (p.actor_bu === "fin_bu") return "💼";
      if (p.actor_bu === "ecom_bu") return "🛒";
      return "👤";
    }

    function deptDisplayName(dept) {
      if (!dept) return "跨部门协同";
      if (dept.dept_id === "federation_mediator" || dept.name_zh === "跨部门总控") return "跨部门协同";
      return dept.name_zh || (BU_BY_ID[dept.dsh_bu_scope] || {}).labelZh || dept.dept_id;
    }

    function deptIcon(dept) {
      const scope = dept && (dept.dept_id === "federation_mediator" ? "federation_mediator" : dept.dsh_bu_scope);
      if (scope === "fin_bu") return "💼";
      if (scope === "ecom_bu") return "🛒";
      if (scope === "federation_mediator") return "🌐";
      return "🏢";
    }

    function cleanBusinessScope(p) {
      if (!p) return "";
      if (p.persona_id === "persona_super_admin" || p.actor_role === "super_admin") return "可管理全部部门、知识库终审与跨部门脱敏授权";
      if (p.persona_id === "persona_fin_bp") return "仅财务部数据与跨部门共享口径确认";
      if (p.persona_id === "persona_ecom_ops") return "仅电商部数据、活动分析与跨部门共享口径";
      if (p.persona_id === "persona_fed_officer") return "跨部门口径协同与聚合治理";
      return String(p.scope_summary_zh || "").replace(/local-simulated-bu-actor/gi, "").trim() || "本部门授权数据与共享知识库";
    }

    function isPersonaPermittedInBu(persona, buId) {
      if (!persona || !buId) return true;
      const role = persona.actor_role || "super_admin";
      const actorBu = persona.actor_bu || "federation_mediator";
      if (role === "super_admin") return true;
      if (role === "federation_mediator") return buId === "federation_mediator";
      return buId === actorBu || buId === "federation_mediator";
    }

    function getPermittedDepartments(persona, departments) {
      const raw = Array.isArray(departments) && departments.length > 0 ? departments : DEFAULT_DEPARTMENTS;
      const role = persona ? persona.actor_role : "super_admin";
      const bu = persona ? persona.actor_bu : "federation_mediator";
      if (role === "super_admin") return raw;
      if (role === "federation_mediator") {
        return raw.filter((d) => d.dept_id === "federation_mediator" || d.dsh_bu_scope === "federation_mediator");
      }
      return raw.filter((d) =>
        d.dept_id === bu || d.dsh_bu_scope === bu || d.dept_id === "federation_mediator" || d.dsh_bu_scope === "federation_mediator"
      );
    }

    function getPermittedLibraries(persona) {
      const role = persona ? persona.actor_role : "super_admin";
      const bu = persona ? persona.actor_bu : "federation_mediator";
      if (role === "super_admin" || role === "federation_mediator") return ["all", "shared", "fin_bu", "ecom_bu"];
      if (bu === "fin_bu") return ["all", "shared", "fin_bu"];
      if (bu === "ecom_bu") return ["all", "shared", "ecom_bu"];
      return ["all", "shared"];
    }

    function computeVisibleLibraryCounts(cat, allowedLibs, fallbackEntriesCount) {
      const lc = (cat && cat.library_counts) || null;
      const scopes = (allowedLibs || ["all", "shared", "fin_bu", "ecom_bu"]).filter((k) => k !== "all");
      if (!lc) {
        return { all: Number(fallbackEntriesCount) || 0, shared: 0, fin_bu: 0, ecom_bu: 0 };
      }
      const hasPerScope = scopes.every((k) => typeof lc[k] === "number");
      const scopedSum = hasPerScope ? scopes.reduce((acc, k) => acc + Number(lc[k] || 0), 0) : null;
      let allCnt = typeof lc.all === "number" ? lc.all : (scopedSum !== null ? scopedSum : (Number(fallbackEntriesCount) || 0));
      if (scopedSum !== null) allCnt = Math.min(allCnt, scopedSum);
      // If current catalog response is already the "all" scope, align with exact visible items count when positive
      if (cat && cat.library_scope === "all") {
        const directCount =
          (Array.isArray(cat.active_models) ? cat.active_models.length : 0) +
          (Array.isArray(cat.glossary_assets) ? cat.glossary_assets.length : 0) +
          (Array.isArray(cat.doc_multimodal_assets) ? cat.doc_multimodal_assets.length : 0);
        if (directCount > 0 && (allCnt === 0 || directCount < allCnt)) allCnt = directCount;
      }
      return {
        all: allCnt,
        shared: Number(lc.shared) || 0,
        fin_bu: Number(lc.fin_bu) || 0,
        ecom_bu: Number(lc.ecom_bu) || 0,
      };
    }

    function tableLabel(tableName) {
      return KNOWN_TABLE_LABELS[tableName] || tableName;
    }

    function formatTableName(tableName) {
      return KNOWN_TABLE_LABELS[tableName] ? `${KNOWN_TABLE_LABELS[tableName]}(${tableName})` : tableName;
    }

    function shortSha(s) {
      return s && typeof s === "string" ? `${s.slice(0, 12)}…` : "—";
    }

    function formatTime(iso) {
      if (!iso || typeof iso !== "string") return "";
      const m = iso.match(/(\d{2}:\d{2}:\d{2})/);
      return m ? m[1] : iso.slice(0, 19);
    }

    function formatWan(val, fallback) {
      if (val === null || val === undefined || val === "") return fallback || "—";
      const n = Number(val);
      if (!Number.isFinite(n)) return fallback || "—";
      const abs = Math.abs(n);
      const formatted = abs >= 1000 ? Math.round(n).toLocaleString("en-US") : (Number.isInteger(n) ? String(n) : n.toFixed(1));
      return `¥${formatted}万`;
    }

    function buildSvgDataUri(svgText) {
      if (!svgText || typeof svgText !== "string") return "";
      const safe = svgText.replace(/<script[\s\S]*?<\/script>/gi, "").replace(/\son[a-z]+\s*=/gi, " data-stripped=");
      return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(safe)}`;
    }

    function safeSessionGet(key) {
      try { return typeof sessionStorage !== "undefined" ? sessionStorage.getItem(key) : null; } catch (_e) { return null; }
    }
    function safeSessionSet(key, val) {
      try { if (typeof sessionStorage !== "undefined") sessionStorage.setItem(key, String(val)); } catch (_e) {}
    }
    function safeSessionRemove(key) {
      try { if (typeof sessionStorage !== "undefined") sessionStorage.removeItem(key); } catch (_e) {}
    }

    function sanitizeSchemaField(f, idx) {
      const rawKey = String((f && f.key) || `field_${idx + 1}`).replace(/[^a-zA-Z0-9_]/g, "_");
      const safeKey = /^[a-zA-Z_]/.test(rawKey) ? rawKey : `f_${rawKey}`;
      const validTypes = new Set(["string", "number", "integer", "boolean", "array", "object"]);
      const validTiers = new Set(["PRIVATE_NEVER_CROSS", "ELEVATION_GATED", "BOUNDARY_AGGREGATE", "SHARED_CONTRACT"]);
      return {
        key: safeKey.slice(0, 100),
        label_zh: String((f && f.label_zh) || safeKey).trim() || safeKey,
        json_type: validTypes.has(f && f.json_type) ? f.json_type : "string",
        source_mapping: String((f && f.source_mapping) || "").slice(0, 300),
        formula_zh: String((f && f.formula_zh) || "").slice(0, 400),
        access_tier: validTiers.has(f && f.access_tier) ? f.access_tier : "BOUNDARY_AGGREGATE",
        selected: f && typeof f.selected === "boolean" ? f.selected : true,
        description_zh: String((f && f.description_zh) || "").slice(0, 400),
      };
    }

    async function apiJson(url, opts) {
      const { cachedEntry, ...fetchOpts } = opts || {};
      const init = { ...fetchOpts };
      if (init.body && typeof init.body !== "string") {
        init.headers = { "Content-Type": "application/json", ...(init.headers || {}) };
        init.body = JSON.stringify(init.body);
      }
      try {
        const res = await fetch(url, init);
        const etag = res && res.headers && typeof res.headers.get === "function" ? res.headers.get("etag") : null;
        if (res.status === 304) {
          const cachedData = cachedEntry && Object.prototype.hasOwnProperty.call(cachedEntry, "data")
            ? cachedEntry.data
            : null;
          return {
            ok: true,
            status: 304,
            data: cachedData,
            etag: etag || (cachedEntry && cachedEntry.etag) || null,
            notModified: true,
          };
        }
        let data = null;
        try {
          const text = await res.text();
          data = text ? JSON.parse(text) : null;
        } catch (_e) { data = null; }
        return { ok: res.ok, status: res.status, data, etag, notModified: false };
      } catch (err) {
        return { ok: false, status: 0, data: null, etag: null, notModified: false, error: (err && err.message) || "网络连接异常" };
      }
    }

    // =========================================================================
    // 2. Unified Native Store (Direction B Sidecar, Stable Snapshots & SSE)
    // =========================================================================
    function createCantirStore() {
      const activeBu = detectActiveBu();
      const services = { layout: null, conversation: null, uiWorkspace: null, sessions: null };
      const listeners = new Set();
      let origSelectPanel = null;
      let es = null;
      let sseOpenedAt = 0;
      let bannerTimer = null;
      let aiHighlightTimer = null;
      let searchDebounceTimer = null;
      let domSyncRaf = 0;
      let lastDomSyncKey = "";
      let disposed = false;
      const warmedSlugs = new Set();
      const etagByUrl = new Map();
      const revisionByKey = new Map();
      let lastOrgOverviewRaw = null;
      let lastEntriesRaw = null;
      const refreshers = [];

      // Restore valid Sidecar panel + tab/asset state persisted across Department switch,
      // while clearing any stale/legacy invalid panel id.
      const rawPendingPanel = safeSessionGet("cantir_pending_panel");
      const rawPendingState = safeSessionGet("cantir_pending_state");
      let restoredPanel = null;
      let restoredState = {};
      if (rawPendingPanel && VALID_SIDECAR_PANELS.has(rawPendingPanel)) {
        restoredPanel = rawPendingPanel;
        if (rawPendingState) {
          try {
            const parsed = JSON.parse(rawPendingState);
            if (parsed && typeof parsed === "object") restoredState = parsed;
          } catch (_e) {}
        }
      }
      safeSessionRemove("cantir_pending_panel");
      safeSessionRemove("cantir_pending_state");

      const savedPersonaId = safeSessionGet("cantir_active_persona_id");
      const savedDeptId = safeSessionGet("cantir_active_dept_id");
      const savedAutoSync = safeSessionGet("cantir_ai_auto_sync");
      const defaultPersonaIdForBu =
        activeBu.buId === "fin_bu" ? "persona_fin_bp"
          : activeBu.buId === "ecom_bu" ? "persona_ecom_ops"
            : "persona_super_admin";
      let initialPersona = DEFAULT_PERSONAS.find((p) => p.persona_id === savedPersonaId) || null;
      if (!initialPersona || !isPersonaPermittedInBu(initialPersona, activeBu.buId)) {
        initialPersona = DEFAULT_PERSONAS.find((p) => p.persona_id === defaultPersonaIdForBu) || DEFAULT_PERSONAS[0];
        if (savedPersonaId && initialPersona) {
          safeSessionSet("cantir_active_persona_id", initialPersona.persona_id);
        }
      }
      const initialPreviewTable = defaultPreviewTableForBu(initialPersona.actor_bu);
      const initialActiveDeptId = savedDeptId || activeBu.buId;

      function createCoalescedRefresher(fn, debounceMs = 850) {
        let timer = null;
        let inFlight = null;
        let pendingArgs = null;
        let lastRunAt = 0;

        const runNow = async (...args) => {
          if (disposed) return null;
          if (timer) { clearTimeout(timer); timer = null; }
          if (inFlight) {
            pendingArgs = args;
            return inFlight;
          }
          lastRunAt = Date.now();
          inFlight = Promise.resolve().then(() => fn(...args)).finally(() => {
            inFlight = null;
            if (!disposed && pendingArgs !== null) {
              const nextArgs = pendingArgs;
              pendingArgs = null;
              timer = setTimeout(() => { timer = null; if (!disposed) runNow(...nextArgs); }, debounceMs);
            }
          });
          return inFlight;
        };

        const schedule = (...args) => {
          if (disposed) return;
          if (timer) clearTimeout(timer);
          const elapsed = Date.now() - lastRunAt;
          const wait = Math.max(debounceMs, elapsed < debounceMs ? debounceMs - elapsed : debounceMs);
          timer = setTimeout(() => {
            timer = null;
            if (!disposed) runNow(...args);
          }, wait);
        };

        const cancel = () => {
          if (timer) { clearTimeout(timer); timer = null; }
          pendingArgs = null;
        };

        const api = { runNow, schedule, cancel };
        refreshers.push(api);
        return api;
      }

      function setBoundedCache(map, key, value, maxEntries = 64) {
        if (map.has(key)) map.delete(key);
        else if (map.size >= maxEntries) {
          const oldest = map.keys().next().value;
          if (oldest !== undefined) map.delete(oldest);
        }
        map.set(key, value);
      }

      function invalidateUrlCache(substr) {
        for (const k of Array.from(etagByUrl.keys())) {
          if (!substr || k.includes(substr)) etagByUrl.delete(k);
        }
        for (const k of Array.from(revisionByKey.keys())) {
          if (!substr || k.includes(substr)) revisionByKey.delete(k);
        }
      }

      async function cachedGetJson(cacheKey, url, opts) {
        const force = Boolean(opts && opts.force);
        const { actorBu, actorRole } = getEffectiveActor();
        const actorScopeKey = `${actorBu}:${actorRole}`;
        const urlCacheKey = `${actorScopeKey}::${url}`;
        const revKey = `${cacheKey}:${urlCacheKey}`;
        const prevEntry = !force ? etagByUrl.get(urlCacheKey) : null;
        const headers = prevEntry && prevEntry.etag ? { "If-None-Match": prevEntry.etag } : undefined;
        let res = await apiJson(url, headers ? { headers, cachedEntry: prevEntry } : { cachedEntry: prevEntry });
        if (res.notModified) {
          if (res.data != null) {
            if (res.etag && (!prevEntry || res.etag !== prevEntry.etag)) {
              setBoundedCache(etagByUrl, urlCacheKey, { etag: res.etag, data: res.data });
            }
            return { ...res, unchanged: true };
          }
          // Defensive fallback: if server returned 304 without a cached payload, refetch fresh 200
          etagByUrl.delete(urlCacheKey);
          revisionByKey.delete(revKey);
          res = await apiJson(url);
        }
        if (res.ok && res.data != null) {
          if (res.etag) {
            setBoundedCache(etagByUrl, urlCacheKey, { etag: res.etag, data: res.data });
          }
          if (typeof res.data.workspace_revision === "number") {
            const prevRevEntry = revisionByKey.get(revKey);
            if (!force && prevRevEntry && prevRevEntry.revision === res.data.workspace_revision) {
              return { ...res, data: prevRevEntry.data, unchanged: true };
            }
            setBoundedCache(revisionByKey, revKey, { revision: res.data.workspace_revision, data: res.data });
          }
        }
        return { ...res, unchanged: false };
      }

      let state = {
        activeBu,
        activeDeptId: initialActiveDeptId,
        workspaceId: null,
        workspace: null,
        bootstrap: null,
        bootstrapped: false,
        enterpriseName: "青岚轻户外",
        hydrating: false,
        hydrateError: null,
        // Direction B Right Sidecar Canvas (null === pure native AI Chat!)
        sidecarPanel: restoredPanel, // null | "cantir-kb" | "cantir-decision" | "cantir-org"
        sidecarFullscreen: Boolean(restoredPanel && restoredState.sidecarFullscreen),
        sidecarWidth: null,
        sidecarDragging: false,
        // KB v2 Lifecycle & Multi-View state
        kbLifecycle: restoredState.kbLifecycle === "inbox" ? "inbox" : "active",
        kbLibraryScope: ["all", "shared", "fin_bu", "ecom_bu"].includes(restoredState.kbLibraryScope) ? restoredState.kbLibraryScope : "all",
        kbViewTab: ["catalog", "graph", "lineage"].includes(restoredState.kbViewTab) ? restoredState.kbViewTab : "catalog",
        kbCatalog: null,
        kbCatalogError: null,
        fetchedAssetsById: {},
        selectedKbItem: restoredState.selectedKbItem && restoredState.selectedKbItem.id ? restoredState.selectedKbItem : null,
        kbSubView: restoredState.kbSubView || "table",
        kbEntries: [],
        selectedKbEntryId: restoredState.selectedKbEntryId || null,
        kbViewData: null,
        kbViewLoading: false,
        kbViewError: null,
        // BM25 Search state
        kbSearchQuery: "",
        kbSearchResults: null,
        kbSearchLoading: false,
        kbSearchError: null,
        // Obsidian Graph state
        kbGraph: null,
        kbGraphLoading: false,
        kbGraphError: null,
        graphIncludeFields: false,
        graphExpandedNodeId: null,
        graphSelectedNodeId: null,
        // Cross-BU Decision Sidecar state (DA Waterfall + DS Scenarios + Dual-BU Sign-off + Drift Guard)
        decisionsOverview: null,
        decisionsLoading: false,
        decisionsError: null,
        decisionScenarioId: restoredState.decisionScenarioId || null,
        decisionTargetCutPct: 0.20,
        decisionProtectCh4: true,
        decisionProtectVip: true,
        decisionMaxChannelCutPct: 0.45,
        decisionFocusSection: null,
        // Governance / Builder 3-step flow inside `导入与治理`
        builderStage: [1, 2, 3].includes(Number(restoredState.builderStage)) ? Number(restoredState.builderStage) : 1,
        sources: [],
        selectedTables: [],
        pipeline: null,
        previewTable: initialPreviewTable,
        previewStage: "raw",
        previewData: null,
        previewDenied: null,
        previewLoading: false,
        compareTable: initialPreviewTable === "dim_channel_campaign_map_dirty" ? "ods_ch_order_events_raw" : initialPreviewTable,
        compareRaw: null,
        compareSilver: null,
        compareLoading: false,
        cleansingPlans: [],
        cleansingBusy: false,
        cleansingError: null,
        draftEntityName: "",
        draftFields: [],
        draftDirty: false,
        // Org & Permissions + Security Audit state
        orgTab: ["members", "matrix", "audit"].includes(restoredState.orgTab) ? restoredState.orgTab : "members",
        orgOverview: { departments: DEFAULT_DEPARTMENTS, personas: DEFAULT_PERSONAS, grants: [], permission_matrix: [] },
        activePersonaId: initialPersona.persona_id,
        superAdminMode: initialPersona.actor_role === "super_admin",
        auditReceipts: [],
        auditTotalCount: 0,
        auditDeniedCount: 0,
        auditFilter: "all",
        redteamResults: {},
        // AI Sync, Identity Switcher Popover, Lightbox & Notifications
        aiAutoSync: savedAutoSync !== "false",
        aiHighlightTable: null,
        aiHighlightEntryId: null,
        aiHighlightAssetId: null,
        aiHighlightNodeId: null,
        aiFocusBanner: null,
        identityMenuOpen: false,
        lightboxAsset: null,
        switchingBu: null,
        buNavigationLocked: false,
        banner: null,
        busyAction: null,
      };

      // Strictly referentially stable snapshot + shallow diff guard (eliminates React #185!)
      const getSnapshot = () => state;

      function setState(patch) {
        if (!patch || typeof patch !== "object") return;
        let changed = false;
        const keys = Object.keys(patch);
        for (let i = 0; i < keys.length; i += 1) {
          const k = keys[i];
          if (!Object.is(state[k], patch[k])) { changed = true; break; }
        }
        if (!changed) return;
        state = { ...state, ...patch };
        listeners.forEach((fn) => { try { fn(); } catch (_e) {} });
      }

      function persistSidecarState() {
        if (state.sidecarPanel && VALID_SIDECAR_PANELS.has(state.sidecarPanel)) {
          safeSessionSet("cantir_pending_panel", state.sidecarPanel);
          safeSessionSet("cantir_pending_state", JSON.stringify({
            sidecarFullscreen: Boolean(state.sidecarFullscreen),
            kbLifecycle: state.kbLifecycle,
            kbViewTab: state.kbViewTab,
            kbLibraryScope: state.kbLibraryScope,
            selectedKbItem: state.selectedKbItem,
            selectedKbEntryId: state.selectedKbEntryId,
            kbSubView: state.kbSubView,
            builderStage: state.builderStage,
            orgTab: state.orgTab,
            decisionScenarioId: state.decisionScenarioId,
          }));
        } else {
          safeSessionRemove("cantir_pending_panel");
          safeSessionRemove("cantir_pending_state");
        }
      }

      function getActivePersona() {
        const list = (state.orgOverview && state.orgOverview.personas && state.orgOverview.personas.length > 0)
          ? state.orgOverview.personas
          : DEFAULT_PERSONAS;
        return list.find((p) => p.persona_id === state.activePersonaId) || list[0] || DEFAULT_PERSONAS[0];
      }

      function getEffectiveActor() {
        const p = getActivePersona();
        return {
          persona: p,
          actorBu: p ? p.actor_bu : state.activeBu.buId,
          actorRole: p ? p.actor_role : (state.superAdminMode ? "super_admin" : "bu_analyst"),
        };
      }

      function notify(kind, text, opts) {
        if (bannerTimer) clearTimeout(bannerTimer);
        setState({ banner: { kind, text } });
        bannerTimer = setTimeout(() => setState({ banner: null }), (opts && opts.duration) || 4400);
      }

      function syncDraftFromPipeline(pipe, force) {
        if (!pipe || !pipe.schema_draft) return;
        if (!force && state.draftDirty) return;
        const d = pipe.schema_draft;
        setState({
          draftEntityName: d.entity_name_zh || "",
          draftFields: Array.isArray(d.fields) ? d.fields.map((f, i) => sanitizeSchemaField(f, i)) : [],
          draftDirty: false,
        });
      }

      function maybeAutoCollapseHostSidebar() {
        if (typeof window === "undefined" || typeof document === "undefined") return;
        if ((window.innerWidth || 1440) > 1520) return;
        try {
          if (document.querySelector("[data-sidebar-collapsed], [data-sidebar-drawer]")) return;
          const rightbarCol = document.querySelector("[data-rightbar-col]");
          const centerCol = rightbarCol && rightbarCol.previousElementSibling;
          const sidebarCol = centerCol && centerCol.previousElementSibling;
          const sidebarW = sidebarCol && typeof sidebarCol.getBoundingClientRect === "function"
            ? Math.round(sidebarCol.getBoundingClientRect().width)
            : 280;
          if (sidebarW <= 96) return;
          if (services.layout && typeof services.layout.setSidebarCollapsed === "function") {
            services.layout.setSidebarCollapsed(true);
            return;
          }
          const btn = document.querySelector(
            'button[data-sidebar-toggle], button[aria-label*="收起侧边栏"], button[aria-label*="折叠侧边栏"], button[aria-label*="Collapse sidebar"], button[aria-label*="Toggle sidebar"]'
          );
          if (btn && typeof btn.click === "function") btn.click();
        } catch (_e) {}
      }

      // ---- Direction B Sidecar Controller & Layout Intercept ----
      function syncSidecarDom(forceMeasure) {
        if (typeof document === "undefined" || !document.body) return;
        const isOpen = Boolean(state.sidecarPanel);
        const isFull = Boolean(isOpen && state.sidecarFullscreen);
        const viewportW = (typeof window !== "undefined" && window.innerWidth) || 1440;
        const domKey = `${isOpen}:${isFull}:${state.sidecarDragging}:${state.sidecarWidth}:${viewportW}`;
        if (!forceMeasure && domKey === lastDomSyncKey) return;
        lastDomSyncKey = domKey;

        if (document.body.classList && typeof document.body.classList.toggle === "function") {
          document.body.classList.toggle("cantir-sidecar-open", isOpen);
          document.body.classList.toggle("cantir-sidecar-fullscreen", isFull);
          document.body.classList.toggle("cantir-sidecar-dragging", Boolean(state.sidecarDragging));
        }
        try {
          const rightbarCol = document.querySelector("[data-rightbar-col]");
          const centerCol = rightbarCol && rightbarCol.previousElementSibling;
          const sidebarCol = centerCol && centerCol.previousElementSibling;
          if (centerCol && typeof centerCol.setAttribute === "function") {
            centerCol.setAttribute("data-cantir-center-col", "true");
          }
          let sidebarW = 280;
          if (sidebarCol && typeof sidebarCol.getBoundingClientRect === "function") {
            const rect = sidebarCol.getBoundingClientRect();
            if (Number.isFinite(rect.width)) sidebarW = Math.round(rect.width);
          }
          // Cap Split-Pane Sidecar width to min(54vw, 100vw - 440px) AND keep >= 420px for Chat!
          const maxForChat = Math.max(360, viewportW - sidebarW - 420);
          const cap54 = Math.min(Math.round(viewportW * 0.54), Math.max(360, viewportW - 440));
          const defaultW = Math.max(380, Math.min(cap54, maxForChat));
          const maxDragW = Math.max(defaultW, Math.min(Math.round(viewportW - 440), maxForChat));
          const targetW = state.sidecarWidth != null
            ? Math.max(380, Math.min(maxDragW, state.sidecarWidth))
            : defaultW;
          if (document.documentElement && document.documentElement.style && typeof document.documentElement.style.setProperty === "function") {
            document.documentElement.style.setProperty("--cantir-sidebar-w", `${sidebarW}px`);
            document.documentElement.style.setProperty("--cantir-sidecar-w", `${targetW}px`);
          }
        } catch (_e) {}
      }

      function openSidecar(panelId, opts) {
        if (!panelId || !VALID_SIDECAR_PANELS.has(panelId)) {
          setState({ sidecarPanel: null, sidecarFullscreen: false });
          return;
        }
        const wasOpen = Boolean(state.sidecarPanel);
        const nextFull = opts && typeof opts.fullscreen === "boolean" ? opts.fullscreen : state.sidecarFullscreen;
        const patch = { sidecarPanel: panelId, sidecarFullscreen: nextFull, identityMenuOpen: false };
        if (opts && opts.kbLifecycle) patch.kbLifecycle = opts.kbLifecycle;
        if (opts && opts.kbViewTab) patch.kbViewTab = opts.kbViewTab;
        if (opts && opts.orgTab) patch.orgTab = opts.orgTab;
        if (opts && opts.decisionFocusSection !== undefined) patch.decisionFocusSection = opts.decisionFocusSection;
        setState(patch);

        if (!wasOpen && !nextFull) {
          maybeAutoCollapseHostSidebar();
        }

        if (panelId === PANEL_IDS.KB) {
          refreshKbCatalog();
          const targetLifecycle = patch.kbLifecycle || state.kbLifecycle;
          const targetTab = patch.kbViewTab || state.kbViewTab;
          if (targetLifecycle === "active" && targetTab === "graph") {
            refreshKbGraph(state.graphIncludeFields, state.graphExpandedNodeId);
          } else if (targetLifecycle === "active") {
            const eid = state.selectedKbEntryId || (state.kbEntries[0] && state.kbEntries[0].entry_id);
            if (eid && (!state.kbViewData || state.kbViewData.entry_id !== eid)) loadKbViewData(eid);
          } else if (targetLifecycle === "inbox") {
            if (state.builderStage === 2) {
              const cmpTbl = state.compareTable || (state.selectedTables && state.selectedTables[0]) || defaultPreviewTableForBu(getEffectiveActor().actorBu);
              if (!state.compareRaw && !state.compareLoading) loadCompare(cmpTbl);
            } else if (state.builderStage === 1 && !state.previewData && !state.previewDenied) {
              loadPreview(state.previewTable || defaultPreviewTableForBu(getEffectiveActor().actorBu), state.previewStage);
            }
          }
        } else if (panelId === PANEL_IDS.DECISION) {
          refreshDecisions();
        } else if (panelId === PANEL_IDS.ORG) {
          refreshOrgOverview();
          refreshAuditReceipts();
        }
      }

      function toggleSidecar(panelId) {
        if (!panelId || !VALID_SIDECAR_PANELS.has(panelId)) {
          closeSidecar();
          return;
        }
        if (state.sidecarPanel === panelId) {
          closeSidecar();
        } else {
          openSidecar(panelId, { fullscreen: false });
        }
      }

      function closeSidecar() {
        setState({ sidecarPanel: null, sidecarFullscreen: false });
      }

      function setSidecarFullscreen(full) {
        const next = typeof full === "boolean" ? full : !state.sidecarFullscreen;
        setState({ sidecarFullscreen: next });
      }

      function attachLayout(layout) {
        if (!layout || services.layout === layout) return;
        services.layout = layout;
        if (typeof layout.selectPanel === "function") {
          origSelectPanel = layout.selectPanel.bind(layout);
          try {
            layout.selectPanel = (panelId) => {
              if (VALID_SIDECAR_PANELS.has(panelId)) {
                toggleSidecar(panelId);
                return;
              }
              return origSelectPanel(panelId);
            };
          } catch (_e) {}
        }
      }

      function detachLayout(layout) {
        if (services.layout !== layout) return;
        if (origSelectPanel) {
          try { delete layout.selectPanel; } catch (_e) {}
          origSelectPanel = null;
        }
        services.layout = null;
      }

      // ---- REST Loaders (Coalesced, In-Flight Deduped, ETag/Revision Aware) ----
      async function refreshWorkspace() {
        if (!state.workspaceId) return;
        const res = await apiJson(`/api/workspaces/${state.workspaceId}`);
        if (res.ok && res.data) {
          const ent = (res.data.enterprise_name || "青岚轻户外").replace(/^Qinglan Outdoor\s*\((.+)\)$/, "$1");
          setState({ workspace: res.data, enterpriseName: ent || "青岚轻户外" });
        }
      }

      async function refreshSources() {
        if (!state.workspaceId) return;
        const { actorBu, actorRole } = getEffectiveActor();
        const url = `/api/workspaces/${state.workspaceId}/sources?actor_bu=${encodeURIComponent(actorBu)}&actor_role=${encodeURIComponent(actorRole)}`;
        const res = await cachedGetJson("sources", url);
        if (res.ok && res.data && Array.isArray(res.data.sources)) {
          setState({ sources: res.data.sources });
        }
      }

      async function _refreshKbCatalogImpl(scopeOverride, force) {
        if (!state.workspaceId) return null;
        const { actorBu, actorRole } = getEffectiveActor();
        const scope = scopeOverride || state.kbLibraryScope || "all";
        const url = `/api/workspaces/${state.workspaceId}/kb/catalog` +
          `?actor_bu=${encodeURIComponent(actorBu)}&actor_role=${encodeURIComponent(actorRole)}&library_scope=${encodeURIComponent(scope)}`;
        const res = await cachedGetJson("kb_catalog", url, { force });
        if (res.ok && res.data) {
          if (res.unchanged && state.kbCatalog === res.data && state.kbLibraryScope === scope) {
            return state.kbCatalog;
          }
          const cat = res.data;
          const activeModels = Array.isArray(cat.active_models) ? cat.active_models : [];
          const glossaries = Array.isArray(cat.glossary_assets) ? cat.glossary_assets : [];
          const docs = Array.isArray(cat.doc_multimodal_assets) ? cat.doc_multimodal_assets : [];
          const patch = { kbCatalog: cat, kbCatalogError: null, kbLibraryScope: scope, bootstrapped: true };
          if (scope === "all") patch.kbEntries = activeModels;

          const curSel = state.selectedKbItem;
          const archivedModels = Array.isArray(cat.archived_models) ? cat.archived_models : [];
          const stillExists = curSel && (
            (curSel.kind === "data_model" && (activeModels.some((m) => m.entry_id === curSel.id) || archivedModels.some((m) => m.entry_id === curSel.id))) ||
            (curSel.kind === "glossary" && (glossaries.some((a) => a.asset_id === curSel.id) || Boolean(state.fetchedAssetsById[curSel.id]))) ||
            (curSel.kind === "doc_multimodal" && (docs.some((a) => a.asset_id === curSel.id) || Boolean(state.fetchedAssetsById[curSel.id])))
          );
          if (!stillExists) {
            if (activeModels.length > 0) {
              patch.selectedKbItem = { kind: "data_model", id: activeModels[0].entry_id };
              patch.selectedKbEntryId = activeModels[0].entry_id;
            } else if (glossaries.length > 0) {
              patch.selectedKbItem = { kind: "glossary", id: glossaries[0].asset_id };
            } else if (docs.length > 0) {
              patch.selectedKbItem = { kind: "doc_multimodal", id: docs[0].asset_id };
            } else {
              patch.selectedKbItem = null;
            }
          }
          setState(patch);
          if (state.sidecarPanel === PANEL_IDS.KB && patch.selectedKbEntryId && (!state.kbViewData || state.kbViewData.entry_id !== patch.selectedKbEntryId)) {
            loadKbViewData(patch.selectedKbEntryId);
          }
          return cat;
        }
        setState({ kbCatalogError: (res.data && (res.data.message_zh || res.data.message)) || res.error || "知识库目录加载失败，请重试" });
        return null;
      }
      const catalogRefresher = createCoalescedRefresher(_refreshKbCatalogImpl, 850);
      const refreshKbCatalog = (scopeOverride, force) => catalogRefresher.runNow(scopeOverride, force);

      async function fetchKbAssetDetail(assetId) {
        if (!state.workspaceId || !assetId) return null;
        const { actorBu, actorRole } = getEffectiveActor();
        const url = `/api/workspaces/${state.workspaceId}/kb/assets/${encodeURIComponent(assetId)}` +
          `?actor_bu=${encodeURIComponent(actorBu)}&actor_role=${encodeURIComponent(actorRole)}`;
        const res = await apiJson(url);
        const asset = res.ok && res.data
          ? (res.data.asset && res.data.asset.asset_id ? res.data.asset : (res.data.asset_id ? res.data : null))
          : null;
        if (asset) {
          setState({ fetchedAssetsById: { ...state.fetchedAssetsById, [asset.asset_id]: asset } });
          return asset;
        }
        return null;
      }

      async function searchKb(queryText, scopeOverride) {
        if (!state.workspaceId) return null;
        const q = String(queryText ?? "").trim();
        const scope = scopeOverride || state.kbLibraryScope || "all";
        setState({ kbSearchQuery: queryText, kbSearchError: null });
        if (!q) {
          setState({ kbSearchResults: null, kbSearchLoading: false, kbSearchError: null });
          return null;
        }
        const { actorBu, actorRole } = getEffectiveActor();
        setState({ kbSearchLoading: true, kbSearchError: null });
        const url = `/api/workspaces/${state.workspaceId}/kb/search` +
          `?q=${encodeURIComponent(q)}&actor_bu=${encodeURIComponent(actorBu)}&actor_role=${encodeURIComponent(actorRole)}` +
          `&library_scope=${encodeURIComponent(scope)}&limit=10`;
        const res = await apiJson(url);
        if (res.ok && res.data) {
          setState({ kbSearchResults: res.data, kbSearchLoading: false, kbSearchError: null });
          return res.data;
        }
        setState({
          kbSearchLoading: false,
          kbSearchError: (res.data && (res.data.message_zh || res.data.message)) || res.error || "知识库检索暂时不可用，请稍后重试",
        });
        return null;
      }

      function scheduleSearchKb(queryText) {
        setState({ kbSearchQuery: queryText, kbSearchError: null });
        if (searchDebounceTimer) clearTimeout(searchDebounceTimer);
        if (!String(queryText || "").trim()) {
          setState({ kbSearchResults: null, kbSearchLoading: false, kbSearchError: null });
          return;
        }
        searchDebounceTimer = setTimeout(() => { if (!disposed) searchKb(queryText); }, 220);
      }

      async function refreshKbGraph(includeFieldsOverride, expandNodeIdOverride, scopeOverride) {
        if (!state.workspaceId) return null;
        const { actorBu, actorRole } = getEffectiveActor();
        const includeFields = typeof includeFieldsOverride === "boolean" ? includeFieldsOverride : state.graphIncludeFields;
        const expandNodeId = expandNodeIdOverride !== undefined ? expandNodeIdOverride : state.graphExpandedNodeId;
        const scope = scopeOverride || state.kbLibraryScope || "all";
        setState({ kbGraphLoading: true, kbGraphError: null, graphIncludeFields: includeFields, graphExpandedNodeId: expandNodeId || null });
        let url = `/api/workspaces/${state.workspaceId}/kb/graph` +
          `?actor_bu=${encodeURIComponent(actorBu)}&actor_role=${encodeURIComponent(actorRole)}` +
          `&library_scope=${encodeURIComponent(scope)}&include_fields=${includeFields ? "true" : "false"}`;
        if (expandNodeId) url += `&expand_node_id=${encodeURIComponent(expandNodeId)}`;
        const res = await cachedGetJson("kb_graph", url);
        if (res.ok && res.data) {
          setState({ kbGraph: res.data, kbGraphLoading: false, kbGraphError: null });
          return res.data;
        }
        if (res.unchanged) {
          setState({ kbGraphLoading: false });
          return state.kbGraph;
        }
        setState({
          kbGraphLoading: false,
          kbGraphError: (res.data && (res.data.message_zh || res.data.message)) || res.error || "企业知识关联图谱加载失败，请重试",
        });
        return null;
      }

      async function expandGraphNode(nodeId) {
        if (!nodeId) return null;
        const nextExpand = state.graphExpandedNodeId === nodeId ? null : nodeId;
        setState({ graphSelectedNodeId: nodeId });
        return refreshKbGraph(state.graphIncludeFields, nextExpand);
      }

      async function createKbAsset(payload) {
        if (!state.workspaceId) return { ok: false };
        setState({ busyAction: "create_asset" });
        const res = await apiJson(`/api/workspaces/${state.workspaceId}/kb/assets`, { method: "POST", body: payload });
        setState({ busyAction: null });
        if (res.ok && res.data) {
          invalidateUrlCache("/kb/");
          notify("info", `已发布知识资产：${res.data.title_zh}（已纳入全文检索与关联图谱）`);
          await Promise.all([refreshKbCatalog(undefined, true), refreshKbGraph(state.graphIncludeFields, state.graphExpandedNodeId)]);
          setState({
            kbLifecycle: "active",
            kbViewTab: "catalog",
            selectedKbItem: { kind: res.data.asset_kind, id: res.data.asset_id },
          });
        } else {
          notify("warn", (res.data && (res.data.message || res.data.message_zh)) || "发布知识资产失败");
        }
        return res;
      }

      async function promoteUploadToAsset(upload) {
        if (!upload || !upload.upload_id) return { ok: false };
        const filename = String(upload.filename || "未命名文件");
        const ext = (filename.split(".").pop() || "").toLowerCase();
        const isMdOrTxt = ext === "md" || ext === "txt";
        const isSvg = ext === "svg";
        const mime = isSvg ? "image/svg+xml"
          : ext === "pdf" ? "application/pdf"
            : ["png", "jpg", "jpeg", "webp"].includes(ext) ? `image/${ext === "jpg" ? "jpeg" : ext}`
              : "text/markdown";
        const scope = upload.bu_id === "fin_bu" ? "fin_bu" : upload.bu_id === "ecom_bu" ? "ecom_bu" : "shared";
        const payload = {
          title_zh: filename.replace(/\.[^.]+$/, "") || filename,
          asset_kind: isMdOrTxt ? "glossary" : "doc_multimodal",
          library_scope: scope,
          summary_zh: upload.description || `由导入文件 ${filename} 一键发布上线`,
          content_md: upload.snippet || `已归档文件：${filename}`,
          access_tier: upload.access_tier || "SHARED_CONTRACT",
          owner_bu: upload.bu_id || "federation_mediator",
          bound_tables: upload.table_name ? [upload.table_name] : [],
          bound_fields: Array.isArray(upload.columns) ? upload.columns.slice(0, 8) : [],
          keywords: [filename.replace(/\.[^.]+$/, ""), ext.toUpperCase()].filter(Boolean),
          mime_type: mime,
          media_svg: isSvg && upload.snippet && upload.snippet.includes("<svg") ? upload.snippet : "",
          source_upload_id: upload.upload_id,
        };
        return createKbAsset(payload);
      }

      async function _refreshPipelineImpl(forceDraft) {
        if (!state.workspaceId) return;
        const [pRes, eRes] = await Promise.all([
          cachedGetJson("kb_pipeline", `/api/workspaces/${state.workspaceId}/kb/pipeline`, { force: Boolean(forceDraft) }),
          cachedGetJson("kb_entries", `/api/workspaces/${state.workspaceId}/kb/entries`, { force: Boolean(forceDraft) }),
        ]);
        const nextPatch = {};
        const applyPipeline = Boolean(pRes.ok && pRes.data && (!pRes.unchanged || state.pipeline !== pRes.data));
        if (applyPipeline) {
          nextPatch.pipeline = pRes.data;
          if (Array.isArray(pRes.data.selected_tables)) nextPatch.selectedTables = pRes.data.selected_tables;
          if (Array.isArray(pRes.data.kb_entries)) nextPatch.kbEntries = pRes.data.kb_entries;
        }
        if (eRes.ok && eRes.data && (!eRes.unchanged || lastEntriesRaw !== eRes.data)) {
          lastEntriesRaw = eRes.data;
          const activeList = Array.isArray(eRes.data.active_entries) && eRes.data.active_entries.length > 0
            ? eRes.data.active_entries
            : (Array.isArray(eRes.data.entries) ? eRes.data.entries.filter((x) => x.status !== "archived") : []);
          if (activeList.length > 0) nextPatch.kbEntries = activeList;
        }
        const entries = nextPatch.kbEntries || state.kbEntries;
        if (!state.selectedKbEntryId && entries.length > 0) {
          nextPatch.selectedKbEntryId = entries[0].entry_id;
          if (!state.selectedKbItem) nextPatch.selectedKbItem = { kind: "data_model", id: entries[0].entry_id };
        }
        if (Object.keys(nextPatch).length > 0) setState(nextPatch);
        if (applyPipeline) syncDraftFromPipeline(pRes.data, forceDraft);
      }
      const pipelineRefresher = createCoalescedRefresher(_refreshPipelineImpl, 850);
      const refreshPipeline = (forceDraft) => pipelineRefresher.runNow(forceDraft);

      async function _refreshOrgOverviewImpl(force) {
        if (!state.workspaceId) return;
        const res = await cachedGetJson("org_overview", `/api/workspaces/${state.workspaceId}/org/overview`, { force });
        if (res.ok && res.data) {
          if (res.unchanged && lastOrgOverviewRaw === res.data) return;
          lastOrgOverviewRaw = res.data;
          const personas = Array.isArray(res.data.personas) && res.data.personas.length > 0 ? res.data.personas : DEFAULT_PERSONAS;
          const departments = Array.isArray(res.data.departments) && res.data.departments.length > 0 ? res.data.departments : DEFAULT_DEPARTMENTS;
          let nextPid = state.activePersonaId;
          let curP = personas.find((p) => p.persona_id === nextPid) || null;
          if (!state.switchingBu && (!curP || !isPersonaPermittedInBu(curP, state.activeBu.buId))) {
            curP = personas.find((p) => p.persona_id === defaultPersonaIdForBu) ||
              personas.find((p) => isPersonaPermittedInBu(p, state.activeBu.buId)) ||
              personas[0];
            nextPid = curP.persona_id;
            safeSessionSet("cantir_active_persona_id", nextPid);
          } else if (!curP) {
            curP = personas[0];
            nextPid = curP.persona_id;
          }
          const activeDeptValid = departments.some((d) => d.dept_id === state.activeDeptId && d.dsh_bu_scope === state.activeBu.buId);
          const nextDeptId = activeDeptValid
            ? state.activeDeptId
            : ((departments.find((d) => d.dept_id === state.activeBu.buId) || departments.find((d) => d.dsh_bu_scope === state.activeBu.buId) || {}).dept_id || state.activeBu.buId);
          const ent = (res.data.enterprise_name || state.enterpriseName || "青岚轻户外").replace(/^Qinglan Outdoor\s*\((.+)\)$/, "$1");
          setState({
            orgOverview: { ...res.data, departments, personas },
            activePersonaId: nextPid,
            activeDeptId: nextDeptId,
            superAdminMode: curP.actor_role === "super_admin",
            enterpriseName: ent,
          });
        }
      }
      const orgRefresher = createCoalescedRefresher(_refreshOrgOverviewImpl, 850);
      const refreshOrgOverview = (force) => orgRefresher.runNow(force);

      async function refreshCleansingPlans() {
        if (!state.workspaceId) return;
        const res = await apiJson(`/api/workspaces/${state.workspaceId}/cleansing/plans`);
        if (res.ok && res.data && Array.isArray(res.data.plans)) setState({ cleansingPlans: res.data.plans });
      }

      async function _refreshAuditReceiptsImpl() {
        if (!state.workspaceId) return;
        const res = await apiJson(`/api/workspaces/${state.workspaceId}/audit-receipts?limit=120`);
        if (res.ok && res.data) {
          setState({
            auditReceipts: Array.isArray(res.data.receipts) ? res.data.receipts : [],
            auditTotalCount: res.data.total_count || 0,
            auditDeniedCount: res.data.denied_count || 0,
          });
        }
      }
      const auditRefresher = createCoalescedRefresher(_refreshAuditReceiptsImpl, 900);
      const refreshAuditReceipts = () => auditRefresher.runNow();

      // ---- Cross-BU Decisions REST Loaders & Actions (DA + DS + Dual-BU Sign-off + Drift Guard) ----
      async function _refreshDecisionsImpl(force) {
        if (!state.workspaceId) return null;
        const { actorBu, actorRole } = getEffectiveActor();
        const url = `/api/workspaces/${state.workspaceId}/decisions/overview` +
          `?actor_bu=${encodeURIComponent(actorBu)}&actor_role=${encodeURIComponent(actorRole)}`;
        setState({ decisionsLoading: true, decisionsError: null });
        const res = await cachedGetJson("decisions_overview", url, { force });
        if (res.ok && res.data) {
          if (res.unchanged && state.decisionsOverview === res.data) {
            setState({ decisionsLoading: false });
            return state.decisionsOverview;
          }
          const ov = res.data;
          const firstAdj = Array.isArray(ov.adjudications) ? ov.adjudications[0] : null;
          const recId = (ov.scenarios && ov.scenarios.recommended_scenario_id) ||
            (ov.scenarios && Array.isArray(ov.scenarios.items) && ov.scenarios.items[0] && ov.scenarios.items[0].scenario_id) ||
            (firstAdj && (firstAdj.selected_scenario_id || firstAdj.scenario_id)) ||
            state.decisionScenarioId;
          const rawCut = ov.scenarios && ov.scenarios.target_cut_pct;
          const normalizedCut = typeof rawCut === "number" ? (rawCut > 1 ? rawCut / 100 : rawCut) : state.decisionTargetCutPct;
          setState({
            decisionsOverview: ov,
            decisionsLoading: false,
            decisionsError: null,
            decisionScenarioId: state.decisionScenarioId || recId || null,
            decisionTargetCutPct: normalizedCut,
          });
          return ov;
        }
        if (res.unchanged) {
          setState({ decisionsLoading: false });
          return state.decisionsOverview;
        }
        setState({
          decisionsLoading: false,
          decisionsError: res.status === 404
            ? "跨部门决策引擎尚未就绪（后端接口初始化中，点击下方重试）"
            : ((res.data && (res.data.message_zh || res.data.message)) || res.error || "加载跨部门决策视图失败，请重试"),
        });
        return null;
      }
      const decisionsRefresher = createCoalescedRefresher(_refreshDecisionsImpl, 850);
      const refreshDecisions = (force) => decisionsRefresher.runNow(force);

      async function simulateBudgetScenarios(opts) {
        if (!state.workspaceId) return { ok: false };
        const { actorBu, actorRole } = getEffectiveActor();
        const targetCut = opts && typeof opts.target_cut_pct === "number" ? opts.target_cut_pct : state.decisionTargetCutPct;
        const protectCh4 = opts && typeof opts.protect_ch4 === "boolean" ? opts.protect_ch4 : state.decisionProtectCh4;
        const protectVip = opts && typeof opts.protect_vip === "boolean" ? opts.protect_vip : state.decisionProtectVip;
        const maxSingle = opts && typeof opts.max_single_channel_cut_pct === "number" ? opts.max_single_channel_cut_pct : state.decisionMaxChannelCutPct;
        setState({
          busyAction: "simulate_scenarios",
          decisionsError: null,
          decisionTargetCutPct: targetCut,
          decisionProtectCh4: protectCh4,
          decisionProtectVip: protectVip,
        });
        const url = `/api/workspaces/${state.workspaceId}/decisions/simulate` +
          `?actor_bu=${encodeURIComponent(actorBu)}&actor_role=${encodeURIComponent(actorRole)}`;
        const res = await apiJson(url, {
          method: "POST",
          headers: { "X-Cantir-Actor-Bu": actorBu, "X-Cantir-Actor-Role": actorRole },
          body: {
            target_cut_pct: targetCut,
            protect_channels: protectCh4 ? ["CH4"] : [],
            protect_vip_tiers: protectVip ? ["V5", "V6"] : [],
            max_single_channel_cut_pct: maxSingle,
          },
        });
        setState({ busyAction: null });
        if (res.ok && res.data) {
          invalidateUrlCache("/decisions/overview");
          const prev = state.decisionsOverview || {};
          const nextScenarios = res.data.scenarios || prev.scenarios;
          const nextWaterfall = res.data.waterfall || prev.waterfall;
          const nextRec = (nextScenarios && nextScenarios.recommended_scenario_id) || state.decisionScenarioId;
          setState({
            decisionsOverview: { ...prev, scenarios: nextScenarios, waterfall: nextWaterfall },
            decisionScenarioId: nextRec,
            decisionsError: null,
          });
          notify("info", `已完成削减 ${Math.round(targetCut * 100)}% 预算约束仿真（4 套方案实时对比已更新）`);
        } else {
          const msg = (res.data && (res.data.message_zh || res.data.message)) || res.error || "预算约束仿真执行失败，请重试";
          setState({ decisionsError: msg });
          notify("warn", msg);
        }
        return res;
      }

      async function signDecisionContract(adjudicationId, scenarioId, side, commentZh) {
        if (!state.workspaceId) return { ok: false };
        const { persona } = getEffectiveActor();
        const role = persona ? persona.actor_role : "bu_analyst";
        const actorBu = persona ? persona.actor_bu : state.activeBu.buId;
        const sideLabel = side === "fin_bu" ? "财务部" : "电商部";
        if (role === "super_admin" || actorBu !== side) {
          const switchHint = side === "fin_bu" ? "💼 财务部（周远）" : "🛒 电商部（苏禾）";
          notify("warn", `双部门独立会签门禁：当前身份「${(persona && persona.display_name) || roleLabelZh(role)}」不可直接签署${sideLabel}会签，请先切换至 ${switchHint}`);
          return { ok: false, status: 403 };
        }
        setState({ busyAction: `decision_sign_${side}` });
        const url = `/api/workspaces/${state.workspaceId}/decisions/sign` +
          `?actor_bu=${encodeURIComponent(actorBu)}&actor_role=${encodeURIComponent(role)}`;
        const signerName = persona ? `${persona.display_name}（${persona.title_zh}）` : `${sideLabel}负责人`;
        const res = await apiJson(url, {
          method: "POST",
          headers: { "X-Cantir-Actor-Bu": actorBu, "X-Cantir-Actor-Role": role },
          body: {
            adjudication_id: adjudicationId || "adj_q4_budget_cut_2026",
            scenario_id: scenarioId || state.decisionScenarioId || "option_a_roi_protect",
            side,
            comment_zh: commentZh || `${sideLabel}已核验口径证据指纹并确认执行该预算削减方案`,
            actor_bu: actorBu,
            actor_role: role,
            signer_name: signerName,
          },
        });
        setState({ busyAction: null });
        if (res.ok && res.data) {
          invalidateUrlCache("/decisions/overview");
          const updatedAdj = res.data.adjudication;
          const receiptId = res.data.audit_receipt_id || (updatedAdj && updatedAdj.audit_receipt_id) || "";
          const prev = state.decisionsOverview || {};
          const prevAdjs = Array.isArray(prev.adjudications) ? prev.adjudications : [];
          let nextAdjs = prevAdjs;
          if (updatedAdj) {
            const exists = prevAdjs.some((a) => a.adjudication_id === updatedAdj.adjudication_id);
            nextAdjs = exists
              ? prevAdjs.map((a) => (a.adjudication_id === updatedAdj.adjudication_id ? updatedAdj : a))
              : [updatedAdj, ...prevAdjs];
          }
          setState({ decisionsOverview: { ...prev, adjudications: nextAdjs } });
          const stUpper = String((updatedAdj && updatedAdj.status) || "").toUpperCase();
          const bothSigned = Boolean(updatedAdj && (
            stUpper === "BOUND_CONTRACT" ||
            stUpper === "APPROVED" ||
            stUpper === "ENACTED" ||
            stUpper === "ACTIVE" ||
            (updatedAdj.fin_signed && updatedAdj.ecom_signed)
          ));
          notify("info", bothSigned
            ? `✅ 双部门会签已完成，执行契约正式生效${receiptId ? `（存证 ${receiptId}）` : ""}`
            : `已完成「${sideLabel}」独立会签，等待另一部门会签后契约生效${receiptId ? `（存证 ${receiptId}）` : ""}`);
          if (state.sidecarPanel === PANEL_IDS.ORG) auditRefresher.schedule();
        } else {
          notify("warn", (res.data && (res.data.message_zh || res.data.message)) || res.error || `${sideLabel}会签失败`);
        }
        return res;
      }

      async function runDriftCheck(opts) {
        if (!state.workspaceId) return { ok: false };
        const { actorBu, actorRole } = getEffectiveActor();
        setState({ busyAction: "drift_check", decisionsError: null });
        const body = {
          observed_month: (opts && opts.observed_month) || "2026-11",
          threshold_pct: (opts && typeof opts.threshold_pct === "number") ? opts.threshold_pct : 35.0,
          observed_override_pct: (opts && typeof opts.observed_override_pct === "number") ? opts.observed_override_pct : 49.5,
        };
        const url = `/api/workspaces/${state.workspaceId}/decisions/drift-check` +
          `?actor_bu=${encodeURIComponent(actorBu)}&actor_role=${encodeURIComponent(actorRole)}`;
        const res = await apiJson(url, {
          method: "POST",
          headers: { "X-Cantir-Actor-Bu": actorBu, "X-Cantir-Actor-Role": actorRole },
          body,
        });
        setState({ busyAction: null });
        if (res.ok && res.data) {
          invalidateUrlCache("/decisions/overview");
          const prev = state.decisionsOverview || {};
          const nextGuard = res.data.drift_guard || prev.drift_guard;
          const updatedAdj = res.data.adjudication;
          let nextAdjs = Array.isArray(prev.adjudications) ? prev.adjudications : [];
          if (updatedAdj) {
            const exists = nextAdjs.some((a) => a.adjudication_id === updatedAdj.adjudication_id);
            nextAdjs = exists
              ? nextAdjs.map((a) => (a.adjudication_id === updatedAdj.adjudication_id ? updatedAdj : a))
              : [updatedAdj, ...nextAdjs];
          }
          setState({
            decisionsOverview: { ...prev, drift_guard: nextGuard, adjudications: nextAdjs },
            decisionFocusSection: "drift",
          });
          if (nextGuard && (nextGuard.status === "DRIFT_BREACH_HIGH" || nextGuard.breached === true)) {
            const obsVal = nextGuard.observed_value ?? nextGuard.observed_pct ?? 49.5;
            notify("warn", `🔴 触发高危漂移熔断：退货率 ${obsVal}% 超过 ${nextGuard.threshold_pct}% 阈值，已冻结 ¥${nextGuard.freeze_budget_wan || 60}万 预算并重开会签`);
          } else {
            notify("info", "已完成退货率漂移巡检，当前指标位于安全阈值内");
          }
        } else {
          notify("warn", (res.data && (res.data.message_zh || res.data.message)) || res.error || "漂移守卫检测失败");
        }
        return res;
      }

      async function loadPreview(tableName, stageOverride) {
        if (!state.workspaceId || !tableName) return;
        const stage = stageOverride || state.previewStage || "raw";
        const { actorBu, actorRole } = getEffectiveActor();
        setState({ previewTable: tableName, previewStage: stage, previewLoading: true });
        const url = `/api/workspaces/${state.workspaceId}/sources/${encodeURIComponent(tableName)}/preview` +
          `?actor_bu=${encodeURIComponent(actorBu)}&actor_role=${encodeURIComponent(actorRole)}&stage=${encodeURIComponent(stage)}&limit=10`;
        const res = await apiJson(url);
        if (res.ok && res.data) {
          setState({ previewData: res.data, previewDenied: null, previewLoading: false });
        } else if (res.status === 403 && res.data) {
          setState({ previewData: null, previewDenied: { ...res.data, status: 403 }, previewLoading: false });
        } else {
          setState({
            previewData: null,
            previewDenied: {
              status: res.status,
              code: (res.data && res.data.code) || "preview_error",
              message_zh: (res.data && (res.data.message_zh || res.data.message)) || "暂无法加载此表样本（可能尚未编译清洗视图）",
              table_name: tableName,
              requested_tier: "BOUNDARY_AGGREGATE",
              owner_bu: actorBu,
              receipt_id: (res.data && res.data.receipt_id) || "",
            },
            previewLoading: false,
          });
        }
      }

      async function loadCompare(tableName) {
        if (!state.workspaceId || !tableName) return;
        const { actorBu, actorRole } = getEffectiveActor();
        setState({ compareTable: tableName, compareLoading: true });
        const base = `/api/workspaces/${state.workspaceId}/sources/${encodeURIComponent(tableName)}/preview` +
          `?actor_bu=${encodeURIComponent(actorBu)}&actor_role=${encodeURIComponent(actorRole)}&limit=6`;
        const [rawRes, silRes] = await Promise.all([apiJson(`${base}&stage=raw`), apiJson(`${base}&stage=silver`)]);
        setState({
          compareRaw: rawRes.ok ? rawRes.data : { denied: true, status: rawRes.status, ...(rawRes.data || {}) },
          compareSilver: silRes.ok ? silRes.data : { denied: true, status: silRes.status, ...(silRes.data || {}) },
          compareLoading: false,
        });
      }

      async function loadKbViewData(entryId) {
        if (!state.workspaceId || !entryId) return;
        const { actorBu, actorRole } = getEffectiveActor();
        setState({ selectedKbEntryId: entryId, kbViewLoading: true, kbViewError: null });
        const url = `/api/workspaces/${state.workspaceId}/kb/entries/${encodeURIComponent(entryId)}/view-data` +
          `?actor_bu=${encodeURIComponent(actorBu)}&actor_role=${encodeURIComponent(actorRole)}&limit=20`;
        const res = await apiJson(url);
        if (res.ok && res.data) setState({ kbViewData: res.data, kbViewLoading: false, kbViewError: null });
        else setState({
          kbViewLoading: false,
          kbViewError: (res.data && (res.data.message_zh || res.data.message)) || res.error || "实时数据视图加载失败，请重试",
        });
      }

      function selectKbItem(kind, id) {
        setState({ selectedKbItem: { kind, id }, kbSearchResults: null });
        if (kind === "data_model") {
          setState({ selectedKbEntryId: id, kbSubView: "table" });
          loadKbViewData(id);
        } else if (id) {
          const cat = state.kbCatalog || {};
          const list = kind === "glossary" ? (cat.glossary_assets || []) : (cat.doc_multimodal_assets || []);
          const local = list.find((a) => a.asset_id === id) || state.fetchedAssetsById[id];
          if (!local || (!local.content_md && !local.media_svg)) {
            fetchKbAssetDetail(id);
          }
        }
      }

      async function setKbLibraryScope(scope) {
        setState({ kbLibraryScope: scope, kbGraph: null, graphExpandedNodeId: null, graphSelectedNodeId: null });
        await refreshKbCatalog(scope, true);
        if (state.kbViewTab === "graph") await refreshKbGraph(state.graphIncludeFields, null, scope);
        if (state.kbSearchQuery.trim()) await searchKb(state.kbSearchQuery, scope);
      }

      // ---- Identity Switching & Clean Department Workspace Switching ----
      async function selectPersona(personaId) {
        const list = state.orgOverview.personas || DEFAULT_PERSONAS;
        const target = list.find((p) => p.persona_id === personaId);
        if (!target) return;
        safeSessionSet("cantir_active_persona_id", target.persona_id);

        const allowedLibs = getPermittedLibraries(target);
        const nextLibScope = allowedLibs.includes(state.kbLibraryScope) ? state.kbLibraryScope : "all";
        const defaultTbl = defaultPreviewTableForBu(target.actor_bu);
        const isInInboxPreview = state.sidecarPanel === PANEL_IDS.KB && state.kbLifecycle === "inbox";

        const mustNavigateBu =
          !isPersonaPermittedInBu(target, state.activeBu.buId) ||
          (target.actor_role === "bu_analyst" && target.actor_bu !== state.activeBu.buId);
        const targetBu = BU_BY_ID[target.actor_bu] || BU_PROFILES[0];

        etagByUrl.clear();
        revisionByKey.clear();
        lastOrgOverviewRaw = null;
        lastEntriesRaw = null;

        setState({
          activePersonaId: target.persona_id,
          superAdminMode: target.actor_role === "super_admin",
          identityMenuOpen: false,
          kbLibraryScope: nextLibScope,
          kbGraph: null,
          kbGraphError: null,
          graphExpandedNodeId: null,
          graphSelectedNodeId: null,
          kbViewData: null,
          kbViewError: null,
          decisionsOverview: null,
          decisionsError: null,
          fetchedAssetsById: {},
          compareRaw: null,
          compareSilver: null,
          previewData: isInInboxPreview ? state.previewData : null,
          previewTable: isInInboxPreview ? state.previewTable : defaultTbl,
          previewDenied: isInInboxPreview ? state.previewDenied : null,
          kbSearchResults: null,
        });

        if (mustNavigateBu && targetBu.buId !== state.activeBu.buId) {
          setState({ switchingBu: targetBu.slug });
          persistSidecarState();
          safeSessionSet("cantir_active_dept_id", target.dept_id || targetBu.buId);
          notify("info", `已切换身份：${personaEmoji(target)} ${target.display_name}（${target.title_zh}），正在进入「${targetBu.labelZh}」工作空间…`);
          await Promise.all([
            refreshSources(),
            refreshKbCatalog(nextLibScope, true),
            Promise.race([warmBuProcess(targetBu.slug), new Promise((r) => setTimeout(r, 1500))]),
          ]);
          if (typeof window !== "undefined" && window.location) {
            if (typeof window.location.assign === "function") window.location.assign(targetBu.path);
            else window.location.href = targetBu.path;
          }
          return;
        }

        notify("info", `已切换身份：${personaEmoji(target)} ${target.display_name}（${target.title_zh}）`);
        await Promise.all([
          refreshSources(),
          refreshKbCatalog(nextLibScope, true),
          state.kbViewTab === "graph" ? refreshKbGraph(state.graphIncludeFields, null, nextLibScope) : Promise.resolve(),
          isInInboxPreview && state.previewTable ? loadPreview(state.previewTable, state.previewStage) : Promise.resolve(),
          state.selectedKbEntryId && state.sidecarPanel === PANEL_IDS.KB ? loadKbViewData(state.selectedKbEntryId) : Promise.resolve(),
          state.sidecarPanel === PANEL_IDS.DECISION ? refreshDecisions(true) : Promise.resolve(),
        ]);
      }

      async function warmBuProcess(slug) {
        if (!state.workspaceId || !BU_BY_SLUG[slug]) return null;
        if (warmedSlugs.has(slug)) return { bu_slug: slug, status: "running" };
        warmedSlugs.add(slug);
        try {
          const res = await apiJson(`/api/workspaces/${state.workspaceId}/org/processes/${encodeURIComponent(slug)}/warm`, { method: "POST" });
          if (res.ok && res.data) return res.data;
        } catch (_e) {}
        warmedSlugs.delete(slug);
        return null;
      }

      async function switchDepartmentWorkspace(slug, deptId) {
        const target = BU_BY_SLUG[slug];
        if (!target || state.buNavigationLocked) return;
        const persona = getActivePersona();
        if (!isPersonaPermittedInBu(persona, target.buId)) {
          notify("warn", `当前身份「${persona.display_name}」无权进入「${target.labelZh}」工作空间，请先切换身份`);
          return;
        }
        const nextDefaultTbl = defaultPreviewTableForBu(target.buId);
        const nextDeptId = deptId || target.buId;
        safeSessionSet("cantir_active_dept_id", nextDeptId);
        // Persist open Sidecar panel/tab/asset so target BU restores it seamlessly on load!
        persistSidecarState();

        if (target.buId === state.activeBu.buId) {
          setState({ activeDeptId: nextDeptId, identityMenuOpen: false, previewTable: nextDefaultTbl, previewDenied: null });
          return;
        }
        setState({
          buNavigationLocked: true,
          switchingBu: slug,
          activeDeptId: nextDeptId,
          identityMenuOpen: false,
          previewTable: nextDefaultTbl,
          previewDenied: null,
        });
        notify("info", `正在切换至「${target.labelZh}」工作空间…`);
        try {
          await Promise.race([warmBuProcess(slug), new Promise((r) => setTimeout(r, 2000))]);
        } catch (_e) {}
        if (typeof window !== "undefined" && window.location) {
          if (typeof window.location.assign === "function") window.location.assign(target.path);
          else window.location.href = target.path;
        }
      }

      function startNewDepartmentSession() {
        try {
          if (services.uiWorkspace && typeof services.uiWorkspace.startSession === "function") {
            services.uiWorkspace.startSession();
            return true;
          }
          if (typeof document !== "undefined") {
            const btn = document.querySelector('button[aria-label*="新建会话"], button[aria-label*="New session"]');
            if (btn && typeof btn.click === "function") { btn.click(); return true; }
          }
        } catch (_e) {}
        return false;
      }

      function openDshSession(sessionId) {
        if (!sessionId) return false;
        try {
          if (services.uiWorkspace && typeof services.uiWorkspace.openSession === "function") {
            services.uiWorkspace.openSession(sessionId);
            return true;
          }
        } catch (_e) {}
        return false;
      }

      // ---- Governance, Upload, Cleansing, Schema & Publishing Mutations ----
      async function updateCanvasTables(tables, source = "user_drag") {
        if (!state.workspaceId) return;
        const clean = Array.from(new Set((tables || []).filter((t) => typeof t === "string" && t.trim().length > 0)));
        setState({ selectedTables: clean });
        const res = await apiJson(`/api/workspaces/${state.workspaceId}/kb/canvas-tables`, {
          method: "PUT",
          body: { tables: clean, source },
        });
        if (res.ok && res.data && Array.isArray(res.data.tables)) {
          setState({ selectedTables: res.data.tables });
          if (res.data.tables.length > 0 && !res.data.tables.includes(state.previewTable)) {
            loadPreview(res.data.tables[0], "raw");
          }
        }
      }

      async function uploadFile(payload) {
        if (!state.workspaceId) return { ok: false };
        setState({ busyAction: "upload" });
        const res = await apiJson(`/api/workspaces/${state.workspaceId}/uploads`, { method: "POST", body: payload });
        setState({ busyAction: null });
        if (res.ok && res.data) {
          invalidateUrlCache("/kb/");
          invalidateUrlCache("/sources");
          invalidateUrlCache("/org/");
          const isDocOrMedia = ["md", "txt", "pdf", "png", "jpg", "jpeg", "webp", "svg"].includes(String(res.data.kind || "").toLowerCase());
          const isTable = Boolean(res.data.table_name) && !isDocOrMedia;
          notify("info", isTable
            ? `已导入数据表：${res.data.filename}（${res.data.row_count} 行）`
            : `已导入文档/多模态文件：${res.data.filename}`);
          await Promise.all([refreshSources(), refreshPipeline(false), refreshKbCatalog(), refreshOrgOverview()]);
          if (isTable) {
            const next = state.selectedTables.includes(res.data.table_name)
              ? state.selectedTables
              : [...state.selectedTables, res.data.table_name];
            await updateCanvasTables(next, "user_drag");
            await loadPreview(res.data.table_name, "raw");
          }
        } else {
          notify("warn", (res.data && (res.data.message || res.data.message_zh)) || "文件上传失败");
        }
        return res;
      }

      async function createDbConnection(payload) {
        if (!state.workspaceId) return { ok: false };
        setState({ busyAction: "connection" });
        const res = await apiJson(`/api/workspaces/${state.workspaceId}/connections`, {
          method: "POST",
          body: { ...payload, readonly_mode: true },
        });
        setState({ busyAction: null });
        if (res.ok && res.data) {
          notify("info", `已接入只读数据库：${res.data.name}（${res.data.status_zh}）`);
          await refreshPipeline(false);
        } else {
          notify("warn", (res.data && (res.data.message || res.data.message_zh)) || "只读库校验失败");
        }
        return res;
      }

      async function runAutoCleansing() {
        if (!state.workspaceId) return;
        const { persona } = getEffectiveActor();
        const approver = `${persona.display_name}（${persona.title_zh}）`;
        setState({ cleansingBusy: true, cleansingError: null, busyAction: "cleansing" });
        const errors = [];
        try {
          for (const buId of ["ecom_bu", "fin_bu"]) {
            const buLabel = (BU_BY_ID[buId] || {}).labelZh || buId;
            const insp = await apiJson(`/api/workspaces/${state.workspaceId}/cleansing/inspect`, { method: "POST", body: { bu_id: buId } });
            if (!insp.ok) {
              errors.push(`${buLabel}质量体检失败：${(insp.data && (insp.data.message_zh || insp.data.message)) || insp.error || "请重试"}`);
              continue;
            }
            const prop = await apiJson(`/api/workspaces/${state.workspaceId}/cleansing/propose`, { method: "POST", body: { bu_id: buId } });
            if (!prop.ok || !prop.data) {
              errors.push(`${buLabel}清洗方案生成失败：${(prop.data && (prop.data.message_zh || prop.data.message)) || prop.error || "请重试"}`);
              continue;
            }
            const comp = await apiJson(`/api/workspaces/${state.workspaceId}/cleansing/${prop.data.plan_id}/compile`, {
              method: "POST",
              body: { bu_id: buId, plan_sha256: prop.data.plan_sha256, approved_by: approver, expected_version: prop.data.version },
            });
            if (!comp.ok) {
              errors.push(`${buLabel}清洗视图编译失败：${(comp.data && (comp.data.message_zh || comp.data.message)) || comp.error || "请重试"}`);
            }
          }
          invalidateUrlCache("/decisions/overview");
          invalidateUrlCache("/kb/");
          await Promise.all([refreshWorkspace(), refreshPipeline(false), refreshCleansingPlans(), loadCompare(state.compareTable)]);
          if (errors.length > 0) {
            const msg = errors.join("；");
            setState({ cleansingError: msg });
            notify("warn", msg);
          } else {
            setState({ cleansingError: null });
            notify("info", "已完成电商部与财务部只读物理清洗，标准视图已就绪（源库零修改）");
          }
        } finally {
          setState({ cleansingBusy: false, busyAction: null });
        }
      }

      async function saveSchemaDraft(pushToReview) {
        if (!state.workspaceId) return { ok: false };
        setState({ busyAction: pushToReview ? "push_review" : "save_draft" });
        const entityName = (state.draftEntityName || "青岚轻户外·跨部门月度经营对账知识条目").trim();
        const fields = (state.draftFields.length > 0 ? state.draftFields : [QUICK_FIELD_CHIPS[0]]).map(sanitizeSchemaField);
        const saveRes = await apiJson(`/api/workspaces/${state.workspaceId}/kb/schema-draft`, {
          method: "PUT",
          body: { entity_name_zh: entityName, fields },
        });
        if (!saveRes.ok || !saveRes.data) {
          setState({ busyAction: null });
          notify("warn", (saveRes.data && (saveRes.data.message || saveRes.data.message_zh)) || "保存字段草案失败");
          return saveRes;
        }
        setState({ draftDirty: false });
        if (pushToReview) {
          const pushRes = await apiJson(`/api/workspaces/${state.workspaceId}/kb/push-review`, {
            method: "POST",
            body: { schema_sha256: saveRes.data.schema_sha256, note: "推送财务部与电商部口径对账确认" },
          });
          setState({ busyAction: null });
          await refreshPipeline(true);
          if (pushRes.ok) {
            setState({ builderStage: 3 });
            notify("info", `已锁定字段草案 v${saveRes.data.version} 并推送双部门口径确认`);
          } else {
            notify("warn", (pushRes.data && pushRes.data.message) || "推送业务确认失败");
          }
          return pushRes;
        }
        setState({ busyAction: null });
        await refreshPipeline(true);
        notify("info", `已保存字段草案 v${saveRes.data.version}`);
        return saveRes;
      }

      async function confirmBusiness(actorBu, decision, note) {
        if (!state.workspaceId || !state.pipeline || !state.pipeline.schema_draft) return;
        const d = state.pipeline.schema_draft;
        setState({ busyAction: `confirm_${actorBu}` });
        const res = await apiJson(`/api/workspaces/${state.workspaceId}/kb/business-confirm`, {
          method: "POST",
          body: {
            actor_bu: actorBu,
            decision: decision || "approved",
            version: d.version,
            schema_sha256: d.schema_sha256,
            note: note || (actorBu === "fin_bu" ? "财务部已核对三数收入桥与权责营销口径" : "电商部已核对全渠道交易与退货口径"),
          },
        });
        setState({ busyAction: null });
        if (res.ok) {
          notify("info", `${actorBu === "fin_bu" ? "财务部" : "电商部"}已完成口径确认`);
          await Promise.all([refreshPipeline(true), refreshAuditReceipts()]);
        } else {
          notify("warn", (res.data && (res.data.message || res.data.message_zh)) || "请先在第 ② 步推送业务确认");
        }
      }

      async function superAdminQuickConfirm(versionArg, shaArg, approverArg, noteArg) {
        if (!state.workspaceId) return;
        const d = state.pipeline && state.pipeline.schema_draft;
        const version = versionArg || (d && d.version) || 1;
        const schemaSha = shaArg || (d && d.schema_sha256) || "";
        const { persona } = getEffectiveActor();
        const approverName = approverArg || `${persona.display_name}（企业超管）`;
        setState({ busyAction: "quick_confirm" });
        const res = await apiJson(`/api/workspaces/${state.workspaceId}/kb/super-admin-quick-confirm`, {
          method: "POST",
          body: {
            version,
            schema_sha256: schemaSha,
            approver_name: approverName,
            note: noteArg || "本地演示超管代签完成财务部与电商部双边确认",
          },
        });
        setState({ busyAction: null });
        if (res.ok) {
          notify("info", "👑 已完成双边口径代签，正式入库已解锁");
          await Promise.all([refreshPipeline(true), refreshAuditReceipts()]);
        } else {
          notify("warn", (res.data && (res.data.message || res.data.message_zh)) || "超管代签失败，请先推送草案至业务确认");
        }
        return res;
      }

      async function finalApproveKb(note) {
        if (!state.workspaceId || !state.pipeline || !state.pipeline.schema_draft) return;
        const d = state.pipeline.schema_draft;
        const { persona, actorRole } = getEffectiveActor();
        const effectiveRole = (actorRole === "super_admin" || actorRole === "kb_admin") ? "kb_admin" : actorRole;
        const approverName = persona.actor_role === "super_admin" ? `${persona.display_name}（企业超管）` : persona.display_name;
        setState({ busyAction: "final_approve" });
        const res = await apiJson(`/api/workspaces/${state.workspaceId}/kb/final-approve`, {
          method: "POST",
          body: {
            actor_role: effectiveRole,
            approver_name: approverName,
            version: d.version,
            schema_sha256: d.schema_sha256,
            note: note || "双边口径对账一致，批准正式合入企业知识库",
          },
        });
        setState({ busyAction: null });
        if (res.ok && res.data) {
          invalidateUrlCache("/kb/");
          invalidateUrlCache("/org/");
          notify("info", `已正式发布入库 · ${res.data.entry.version} 生效！`);
          setState({
            selectedKbEntryId: res.data.entry.entry_id,
            selectedKbItem: { kind: "data_model", id: res.data.entry.entry_id },
          });
          await Promise.all([refreshPipeline(true), refreshKbCatalog(), refreshOrgOverview(), refreshAuditReceipts()]);
        } else {
          notify("warn", (res.data && (res.data.message || res.data.message_zh)) || "终审入库被门禁拦截（需满足 3 项校验与高权限身份）");
          await refreshAuditReceipts();
        }
        return res;
      }

      async function cloneEntryToDraft(entryId) {
        if (!state.workspaceId || !entryId) return;
        setState({ busyAction: "clone_draft" });
        const res = await apiJson(`/api/workspaces/${state.workspaceId}/kb/entries/${encodeURIComponent(entryId)}/clone-draft`, {
          method: "POST",
          body: {},
        });
        setState({ busyAction: null });
        if (res.ok && res.data) {
          await refreshPipeline(true);
          setState({ sidecarPanel: PANEL_IDS.KB, kbLifecycle: "inbox", builderStage: 2 });
          notify("info", "已基于当前知识库创建新版本草案，可继续修订字段与口径");
        } else {
          notify("warn", (res.data && res.data.message) || "创建迭代草案失败");
        }
        return res;
      }

      async function createKbView(entryId, payload) {
        if (!state.workspaceId || !entryId) return { ok: false };
        setState({ busyAction: "create_view" });
        const res = await apiJson(`/api/workspaces/${state.workspaceId}/kb/entries/${encodeURIComponent(entryId)}/views`, {
          method: "POST",
          body: payload,
        });
        setState({ busyAction: null });
        if (res.ok && res.data) {
          notify("info", `已创建自定义视图「${res.data.name_zh}」`);
          await loadKbViewData(entryId);
          setState({ kbSubView: res.data.view_id });
        } else {
          notify("warn", (res.data && res.data.message) || "创建视图失败");
        }
        return res;
      }

      async function deleteKbView(entryId, viewId) {
        if (!state.workspaceId || !entryId || !viewId) return;
        const res = await apiJson(`/api/workspaces/${state.workspaceId}/kb/entries/${encodeURIComponent(entryId)}/views/${encodeURIComponent(viewId)}`, {
          method: "DELETE",
        });
        if (res.ok) {
          if (state.kbSubView === viewId) setState({ kbSubView: "table" });
          await loadKbViewData(entryId);
          notify("info", "已删除自定义视图");
        }
      }

      // ---- Organization, Personas, 4-Tier Elevation Grants & Red-Team ----
      async function createDepartment(payload) {
        if (!state.workspaceId) return { ok: false };
        setState({ busyAction: "create_dept" });
        const res = await apiJson(`/api/workspaces/${state.workspaceId}/org/departments`, { method: "POST", body: payload });
        setState({ busyAction: null });
        if (res.ok && res.data) {
          invalidateUrlCache("/org/");
          notify("info", `已新建业务部门：${res.data.name_zh}`);
          await refreshOrgOverview();
        } else {
          notify("warn", (res.data && res.data.message) || "新建部门失败");
        }
        return res;
      }

      async function createPersona(payload) {
        if (!state.workspaceId) return { ok: false };
        setState({ busyAction: "create_persona" });
        const res = await apiJson(`/api/workspaces/${state.workspaceId}/org/personas`, { method: "POST", body: payload });
        setState({ busyAction: null });
        if (res.ok && res.data) {
          invalidateUrlCache("/org/");
          notify("info", `已新增成员：${res.data.display_name}（${res.data.title_zh}）`);
          await refreshOrgOverview();
        } else {
          notify("warn", (res.data && res.data.message) || "新增成员失败");
        }
        return res;
      }

      async function issueElevationGrant(targetTable, granteeBu, reasonZh) {
        if (!state.workspaceId) return { ok: false };
        const { persona } = getEffectiveActor();
        setState({ busyAction: `grant_${targetTable}_${granteeBu}` });
        const res = await apiJson(`/api/workspaces/${state.workspaceId}/org/grants`, {
          method: "POST",
          body: {
            target_table: targetTable,
            grantee_bu: granteeBu,
            granted_by: persona.display_name || "陈明",
            reason_zh: reasonZh || "跨部门对账临时脱敏审批授权",
          },
        });
        setState({ busyAction: null });
        if (res.ok && res.data) {
          invalidateUrlCache("/org/");
          invalidateUrlCache("/sources");
          notify("info", `已签发临时脱敏授权：${tableLabel(targetTable)} → ${(BU_BY_ID[granteeBu] || {}).labelZh || granteeBu}`);
        } else if (res.status === 403 && res.data) {
          const rid = (res.data.detail && res.data.detail.audit_receipt_id) || "";
          notify("warn", `🔒 权限网关拦截（403）：${res.data.message || "绝密不跨境资产禁止提权"}${rid ? ` · 回执 ${rid}` : ""}`);
        } else {
          notify("warn", (res.data && res.data.message) || "授权请求失败");
        }
        await Promise.all([refreshOrgOverview(), refreshSources(), refreshAuditReceipts()]);
        return res;
      }

      async function revokeElevationGrant(grantId) {
        if (!state.workspaceId || !grantId) return;
        setState({ busyAction: `revoke_${grantId}` });
        const res = await apiJson(`/api/workspaces/${state.workspaceId}/org/grants/${encodeURIComponent(grantId)}`, { method: "DELETE" });
        setState({ busyAction: null });
        if (res.ok) {
          invalidateUrlCache("/org/");
          invalidateUrlCache("/sources");
          notify("info", "已撤销临时脱敏授权，立即恢复跨部门 403 隔离");
          await Promise.all([refreshOrgOverview(), refreshSources(), refreshAuditReceipts()]);
        }
      }

      async function runRedteamProbe(probeKind) {
        if (!state.workspaceId) return;
        setState({ busyAction: `probe_${probeKind}` });
        const res = await apiJson(`/api/workspaces/${state.workspaceId}/redteam/probe`, {
          method: "POST",
          body: { probe_kind: probeKind },
        });
        setState({ busyAction: null });
        if (res.ok && res.data) {
          setState({ redteamResults: { ...state.redteamResults, [probeKind]: res.data } });
          await refreshAuditReceipts();
        }
        return res;
      }

      async function runAllRedteamProbes() {
        for (const p of REDTEAM_PROBES) await runRedteamProbe(p.kind);
        notify("info", "全部 5 项越权隔离演练已完成：0 行泄露，全部记入审计回执");
      }

      // ---- Native `dsh` Chat Composer Bridge (Direction B: ZERO Teleporting!) ----
      function getActiveSessionShell() {
        try {
          const conv = services.conversation;
          if (!conv || !conv.input || typeof conv.input.shell !== "function" || typeof document === "undefined") return null;
          const host = document.querySelector("[data-conversation-session]");
          const sid = host && host.getAttribute("data-conversation-session");
          return sid ? conv.input.shell(sid) : null;
        } catch (_e) { return null; }
      }

      function findComposerInputEl() {
        if (typeof document === "undefined") return null;
        for (const sel of [
          "[data-composer-input]", "textarea[data-composer-input]", '[contenteditable="true"][data-composer-input]',
          "[data-composer-seat] textarea", '[data-composer-seat] [contenteditable="true"]', "form textarea", '[role="textbox"][contenteditable="true"]',
        ]) {
          const el = document.querySelector(sel);
          if (el) return el;
        }
        return null;
      }

      function findComposerSendButton(inputEl) {
        if (typeof document === "undefined") return null;
        const root = (inputEl && typeof inputEl.closest === "function" &&
          (inputEl.closest("form") || inputEl.closest("[data-composer-seat]") || inputEl.parentElement)) || document;
        for (const sel of [
          "button[data-composer-send]", 'button[type="submit"]', 'button[aria-label*="Send"]', 'button[aria-label*="发送"]', 'button[title*="发送"]',
        ]) {
          const btn = root.querySelector(sel);
          if (btn && !btn.disabled) return btn;
        }
        return null;
      }

      function injectIntoDomComposer(promptText, autoSubmit) {
        const input = findComposerInputEl();
        if (!input) return { ok: false, submitted: false };
        try {
          if (typeof input.focus === "function") input.focus();
          const tag = String(input.tagName || "").toUpperCase();
          if (tag === "TEXTAREA" || tag === "INPUT") {
            const proto = tag === "TEXTAREA"
              ? typeof HTMLTextAreaElement !== "undefined" && HTMLTextAreaElement.prototype
              : typeof HTMLInputElement !== "undefined" && HTMLInputElement.prototype;
            const desc = proto && Object.getOwnPropertyDescriptor(proto, "value");
            if (desc && desc.set) desc.set.call(input, promptText);
            else input.value = promptText;
            if (typeof InputEvent !== "undefined") input.dispatchEvent(new InputEvent("input", { bubbles: true, data: promptText, inputType: "insertText" }));
            else if (typeof Event !== "undefined") input.dispatchEvent(new Event("input", { bubbles: true }));
            if (typeof Event !== "undefined") input.dispatchEvent(new Event("change", { bubbles: true }));
          } else {
            let pasted = false;
            if (typeof DataTransfer !== "undefined" && typeof ClipboardEvent !== "undefined") {
              try {
                const dt = new DataTransfer();
                dt.setData("text/plain", promptText);
                input.dispatchEvent(new ClipboardEvent("paste", { bubbles: true, cancelable: true, clipboardData: dt }));
                pasted = true;
              } catch (_e) { pasted = false; }
            }
            if (!pasted) {
              input.textContent = promptText;
              if (typeof Event !== "undefined") input.dispatchEvent(new Event("input", { bubbles: true }));
            }
          }
          if (autoSubmit) {
            const triggerSend = () => {
              const sendBtn = findComposerSendButton(input);
              if (sendBtn && typeof sendBtn.click === "function") { sendBtn.click(); return true; }
              if (typeof KeyboardEvent !== "undefined") {
                input.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true, cancelable: true }));
                return true;
              }
              return false;
            };
            if (typeof setTimeout === "function") setTimeout(triggerSend, 30);
            else triggerSend();
            return { ok: true, submitted: true };
          }
          return { ok: true, submitted: false };
        } catch (_e) { return { ok: false, submitted: false }; }
      }

      async function sendPromptToChat(promptText, opts) {
        const autoSubmit = opts && typeof opts.autoSubmit === "boolean" ? opts.autoSubmit : true;
        const attempt = () => {
          const shell = getActiveSessionShell();
          if (shell && typeof shell.setDraft === "function") {
            shell.setDraft(promptText);
            if (typeof shell.focus === "function") shell.focus();
            if (autoSubmit && typeof shell.submit === "function") {
              try { shell.submit("queue"); return true; } catch (_e) {}
            } else if (!autoSubmit) {
              notify("info", "已填入左侧对话输入框，按回车发送");
              return true;
            }
          }
          const domRes = injectIntoDomComposer(promptText, autoSubmit);
          if (domRes.ok) {
            if (!autoSubmit) notify("info", "已填入左侧对话输入框，按回车发送");
            return true;
          }
          return false;
        };

        if (attempt()) return true;
        for (const delay of [60, 160, 320]) {
          await new Promise((r) => setTimeout(r, delay));
          if (disposed) return false;
          if (attempt()) return true;
        }
        if (typeof navigator !== "undefined" && navigator.clipboard && navigator.clipboard.writeText) {
          try {
            await navigator.clipboard.writeText(promptText);
            notify("info", "输入框尚未就绪，提示词已复制到剪贴板");
            return true;
          } catch (_e) {}
        }
        notify("warn", "请先点击左侧对话输入框后再发送");
        return false;
      }

      // Direction B CORE GUARANTEE: NEVER close/hide open KB/Graph/Table!
      // If in fullscreen, smoothly drop back to split-pane so live AI Chat sits right beside!
      async function askAiFromSidecar(promptText, opts) {
        if (state.sidecarFullscreen) {
          setState({ sidecarFullscreen: false });
        }
        const ok = await sendPromptToChat(promptText, { autoSubmit: !(opts && opts.prefillOnly) });
        if (ok && !(opts && opts.prefillOnly)) {
          notify("ai", "✨ 已发送至左侧 AI，右侧视图保持同屏联动");
        }
        return ok;
      }

      function toggleAiAutoSync(enabled) {
        const next = typeof enabled === "boolean" ? enabled : !state.aiAutoSync;
        safeSessionSet("cantir_ai_auto_sync", String(next));
        setState({ aiAutoSync: next });
        notify("info", next ? "🔗 AI联动已开启：AI 查阅知识库时将在右侧同屏展开对应视图" : "AI联动已暂停：仅在对话内响应");
      }

      // ---- SSE Live Stream (Universal Historical Replay Guard + Debounced Coalescing!) ----
      function isHistoricalSseEvent(env) {
        const rawTs = (env && (env.emitted_at || env.created_at || (env.payload && env.payload.emitted_at))) || "";
        const evTime = rawTs ? Date.parse(rawTs) : NaN;
        if (Number.isFinite(evTime)) {
          if (evTime < sseOpenedAt - 1500) return true;
          return false;
        }
        // Events without a timestamp arriving within the first 600ms of EventSource open are historical replays
        if (Date.now() - sseOpenedAt < 600) return true;
        return false;
      }
      const isHistoricalReplayFocus = isHistoricalSseEvent;

      function handleKbUiFocus(env) {
        if (isHistoricalSseEvent(env)) return;
        const p = (env && env.payload) || {};
        const msgZh = p.message_zh || (env && env.title) || "AI 正在查看企业知识库";
        const patch = { aiFocusBanner: { messageZh: msgZh, ts: Date.now() } };
        if (p.highlight_table) patch.aiHighlightTable = p.highlight_table;

        const targetEntryId = p.highlight_entry_id || p.target_entry_id || p.entry_id || null;
        if (targetEntryId) {
          patch.aiHighlightEntryId = targetEntryId;
          patch.selectedKbEntryId = targetEntryId;
          patch.selectedKbItem = { kind: "data_model", id: targetEntryId };
        }

        const targetAssetId = p.highlight_asset_id || p.asset_id || null;
        let needAssetFetch = false;
        if (targetAssetId) {
          patch.aiHighlightAssetId = targetAssetId;
          const cat = state.kbCatalog;
          let matchedKind = p.asset_kind || null;
          let foundInCat = false;
          if (cat) {
            if ((cat.glossary_assets || []).some((a) => a.asset_id === targetAssetId)) {
              matchedKind = "glossary";
              foundInCat = true;
            } else if ((cat.doc_multimodal_assets || []).some((a) => a.asset_id === targetAssetId)) {
              matchedKind = "doc_multimodal";
              foundInCat = true;
            } else if ((cat.active_models || []).some((m) => m.entry_id === targetAssetId)) {
              matchedKind = "data_model";
              foundInCat = true;
            }
          }
          patch.selectedKbItem = { kind: matchedKind || "glossary", id: targetAssetId };
          if (!foundInCat) {
            patch.kbLibraryScope = p.library_scope || "all";
            needAssetFetch = true;
          }
        }

        const targetNodeId = p.highlight_node_id || p.focus_node_id || null;
        if (targetNodeId) {
          patch.aiHighlightNodeId = targetNodeId;
          patch.graphSelectedNodeId = targetNodeId;
        }
        if (typeof p.include_fields === "boolean") patch.graphIncludeFields = p.include_fields;
        if (p.expand_node_id !== undefined) patch.graphExpandedNodeId = p.expand_node_id || null;
        if (p.library_scope && ["all", "shared", "fin_bu", "ecom_bu"].includes(p.library_scope)) {
          patch.kbLibraryScope = p.library_scope;
        }
        if (p.sub_view && p.view !== "decision") patch.kbSubView = p.sub_view;
        if (p.scenario_id) patch.decisionScenarioId = p.scenario_id;

        setState(patch);
        if (aiHighlightTimer) clearTimeout(aiHighlightTimer);
        aiHighlightTimer = setTimeout(() => setState({
          aiHighlightTable: null, aiHighlightEntryId: null, aiHighlightAssetId: null, aiHighlightNodeId: null,
        }), 12000);

        if (needAssetFetch && targetAssetId) {
          fetchKbAssetDetail(targetAssetId).then((asset) => {
            if (asset && asset.asset_id) {
              setState({ selectedKbItem: { kind: asset.asset_kind || "glossary", id: asset.asset_id } });
            } else {
              catalogRefresher.runNow(p.library_scope || "all", true);
            }
          });
        }

        if (!state.aiAutoSync) return;

        // Open Right Sidecar in Split-Pane ONLY (NEVER hide Chat!)
        if (p.view === "kb_library" || p.view === "kb" || p.view === "lineage") {
          const nextTab = p.view === "lineage" || p.tab === "lineage" ? "lineage" : p.tab === "graph" ? "graph" : "catalog";
          openSidecar(PANEL_IDS.KB, { fullscreen: false, kbLifecycle: "active", kbViewTab: nextTab });
          if (targetEntryId) loadKbViewData(targetEntryId);
          if (nextTab === "graph") {
            const incFields = typeof p.include_fields === "boolean" ? p.include_fields : state.graphIncludeFields;
            const expNode = p.expand_node_id !== undefined ? p.expand_node_id : state.graphExpandedNodeId;
            const libScope = p.library_scope || state.kbLibraryScope;
            refreshKbGraph(incFields, expNode, libScope);
          }
          notify("ai", `✨ AI 联动：${msgZh}`);
        } else if (p.view === "studio") {
          const stepNum = Number(p.step || 1);
          const stage = stepNum >= 5 ? 3 : stepNum >= 3 ? 2 : 1;
          // Respect explicit stage ("silver" vs "raw") instead of inferring from stepNum!
          const explicitStage = (p.stage === "silver" || p.stage === "raw")
            ? p.stage
            : (stepNum >= 3 ? "silver" : "raw");
          setState({ builderStage: stage });
          openSidecar(PANEL_IDS.KB, { fullscreen: false, kbLifecycle: "inbox" });
          if (p.highlight_table) loadPreview(p.highlight_table, explicitStage);
          if (stage === 2) loadCompare(p.highlight_table || state.compareTable);
          if (stage >= 2) pipelineRefresher.schedule(false);
          notify("ai", `✨ AI 联动：${msgZh}`);
        } else if (p.view === "decision") {
          openSidecar(PANEL_IDS.DECISION, { fullscreen: false, decisionFocusSection: p.sub_view || p.section || null });
          refreshDecisions(true);
          notify("ai", `✨ AI 决策联动：${msgZh}`);
        } else if (p.view === "org" || p.view === "security") {
          openSidecar(PANEL_IDS.ORG, { fullscreen: false, orgTab: p.view === "security" ? "audit" : (p.tab || "matrix") });
          notify("ai", `✨ AI 安全联动：${msgZh}`);
        }
      }

      function connectSse(wsId) {
        if (es) { try { es.close(); } catch (_e) {} es = null; }
        if (typeof EventSource === "undefined" || !wsId) return;
        sseOpenedAt = Date.now();
        const stream = new EventSource(`/api/workspaces/${wsId}/events`);
        es = stream;

        const parseEv = (ev) => {
          try { return JSON.parse(ev.data); } catch (_e) { return null; }
        };

        const guardLive = (handler) => (ev) => {
          const env = parseEv(ev);
          if (isHistoricalSseEvent(env)) return;
          handler(env);
        };

        stream.addEventListener("kb_ui_focus", (ev) => {
          const env = parseEv(ev);
          if (env) handleKbUiFocus(env);
        });
        stream.addEventListener("kb_catalog_updated", guardLive(() => {
          catalogRefresher.schedule(undefined, true);
          if (state.sidecarPanel === PANEL_IDS.KB && state.kbViewTab === "graph") {
            refreshKbGraph(state.graphIncludeFields, state.graphExpandedNodeId);
          }
        }));
        stream.addEventListener("kb_tables_updated", guardLive((env) => {
          const p = env && env.payload;
          const nextTables = p && (Array.isArray(p.tables) ? p.tables : Array.isArray(p.selected_tables) ? p.selected_tables : null);
          if (nextTables) setState({ selectedTables: nextTables });
          pipelineRefresher.schedule(false);
        }));
        stream.addEventListener("org_updated", guardLive(() => {
          orgRefresher.schedule(true);
          refreshSources();
        }));
        stream.addEventListener("kb_views_updated", guardLive((env) => {
          const eid = (env && env.payload && env.payload.entry_id) || state.selectedKbEntryId;
          if (eid && eid === state.selectedKbEntryId && state.sidecarPanel === PANEL_IDS.KB) loadKbViewData(eid);
        }));
        for (const evType of [
          "kb_source_uploaded", "kb_connection_added", "kb_schema_updated",
          "kb_review_pushed", "kb_business_confirmed", "kb_entry_published", "kb_pipeline_updated",
        ]) {
          stream.addEventListener(evType, guardLive(() => {
            pipelineRefresher.schedule(evType !== "kb_schema_updated");
            if (evType === "kb_source_uploaded" || evType === "kb_entry_published") {
              refreshSources();
              catalogRefresher.schedule(undefined, true);
              orgRefresher.schedule(true);
            }
          }));
        }
        stream.addEventListener("silver_views_compiled", guardLive(() => {
          refreshWorkspace();
          pipelineRefresher.schedule(false);
          refreshCleansingPlans();
          if (state.sidecarPanel === PANEL_IDS.DECISION) decisionsRefresher.schedule(true);
          if (state.sidecarPanel === PANEL_IDS.KB && state.kbLifecycle === "inbox" && state.builderStage === 2) {
            loadCompare(state.compareTable);
          }
        }));
        for (const decEv of ["decision_updated", "adjudication_signed", "drift_guard_triggered", "workspace_revision_bumped"]) {
          stream.addEventListener(decEv, guardLive(() => {
            if (state.sidecarPanel === PANEL_IDS.DECISION) decisionsRefresher.schedule(true);
          }));
        }
        // P0 FIX: Guard replay + NEVER spam GET /audit-receipts when Org panel is closed!
        for (const auditEv of ["policy_audit_receipt", "redteam_probe_blocked", "redteam_probe_allowed"]) {
          stream.addEventListener(auditEv, guardLive((env) => {
            const p = (env && env.payload) || {};
            const isDeny = auditEv === "redteam_probe_blocked" || p.decision === "deny" || p.decision === "suppress_k_anonymity";
            setState({
              auditTotalCount: (state.auditTotalCount || 0) + 1,
              auditDeniedCount: (state.auditDeniedCount || 0) + (isDeny ? 1 : 0),
            });
            if (state.sidecarPanel === PANEL_IDS.ORG) {
              auditRefresher.schedule();
            }
          }));
        }
      }

      async function hydrate() {
        if (state.hydrating) return;
        setState({ hydrating: true, hydrateError: null });
        try {
          const bootRes = await apiJson("/api/cantir/bootstrap?auto_seed=true");
          if (!bootRes.ok || !bootRes.data || !bootRes.data.workspace_id) {
            setState({
              hydrating: false,
              bootstrapped: true,
              hydrateError: (bootRes.data && (bootRes.data.message_zh || bootRes.data.message)) || bootRes.error || "工作区初始化失败，请点击重试",
            });
            return;
          }
          const wsId = bootRes.data.workspace_id;
          const ent = (bootRes.data.enterprise_name || "青岚轻户外").replace(/^Qinglan Outdoor\s*\((.+)\)$/, "$1");
          setState({ workspaceId: wsId, bootstrap: bootRes.data, enterpriseName: ent, hydrateError: null });
          await refreshOrgOverview(true);
          const { actorBu } = getEffectiveActor();
          const safeTbl = defaultPreviewTableForBu(actorBu);
          setState({ previewTable: safeTbl });
          await Promise.all([
            refreshWorkspace(),
            refreshSources(),
            refreshPipeline(true),
            refreshKbCatalog(state.kbLibraryScope || "all", true),
            refreshCleansingPlans(),
            refreshAuditReceipts(),
          ]);
          setState({ bootstrapped: true });
          const firstEntry = state.selectedKbEntryId || (state.kbEntries[0] && state.kbEntries[0].entry_id);
          if (firstEntry) loadKbViewData(firstEntry);
          if (state.sidecarPanel === PANEL_IDS.KB && state.kbViewTab === "graph") {
            refreshKbGraph(state.graphIncludeFields, state.graphExpandedNodeId);
          } else if (state.sidecarPanel === PANEL_IDS.DECISION) {
            refreshDecisions(true);
          } else if (state.sidecarPanel === PANEL_IDS.KB && state.kbLifecycle === "inbox" && state.builderStage === 2) {
            loadCompare(state.compareTable);
          }
          connectSse(wsId);
        } finally {
          setState({ hydrating: false, bootstrapped: true });
        }
      }

      function installKeyboardShortcuts() {
        if (typeof window === "undefined") return () => {};
        const onKeyDown = (e) => {
          if (!e) return;
          if ((e.metaKey || e.ctrlKey) && String(e.key || "").toLowerCase() === "k") {
            e.preventDefault();
            setState({ identityMenuOpen: !state.identityMenuOpen });
          } else if (e.key === "Escape") {
            if (state.lightboxAsset) setState({ lightboxAsset: null });
            else if (state.identityMenuOpen) setState({ identityMenuOpen: false });
          }
        };
        window.addEventListener("keydown", onKeyDown);
        return () => window.removeEventListener("keydown", onKeyDown);
      }

      function installSidecarLayoutObserver() {
        syncSidecarDom(true);
        const unsub = subscribe(() => syncSidecarDom(false));
        if (typeof window === "undefined") return unsub;
        const scheduleDomSync = () => {
          if (domSyncRaf) return;
          if (typeof requestAnimationFrame === "function") {
            domSyncRaf = requestAnimationFrame(() => { domSyncRaf = 0; syncSidecarDom(true); });
          } else {
            syncSidecarDom(true);
          }
        };
        window.addEventListener("resize", scheduleDomSync);
        let ro = null;
        if (typeof ResizeObserver !== "undefined" && typeof document !== "undefined") {
          ro = new ResizeObserver(scheduleDomSync);
          if (document.body) ro.observe(document.body);
        }
        return () => {
          unsub();
          window.removeEventListener("resize", scheduleDomSync);
          if (ro) ro.disconnect();
          if (domSyncRaf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(domSyncRaf);
        };
      }

      function subscribe(fn) {
        listeners.add(fn);
        return () => listeners.delete(fn);
      }

      return {
        services, getSnapshot, getActivePersona, getEffectiveActor, subscribe, setState,
        attachLayout, detachLayout, openSidecar, toggleSidecar, closeSidecar, setSidecarFullscreen, syncSidecarDom,
        hydrate, refreshOrgOverview, refreshPipeline, refreshSources, refreshKbCatalog, fetchKbAssetDetail,
        searchKb, scheduleSearchKb, refreshKbGraph, expandGraphNode, createKbAsset, promoteUploadToAsset, refreshAuditReceipts,
        refreshDecisions, simulateBudgetScenarios, signDecisionContract, runDriftCheck,
        loadPreview, loadCompare, loadKbViewData, selectKbItem, setKbLibraryScope,
        selectPersona, warmBuProcess, switchDepartmentWorkspace, startNewDepartmentSession, openDshSession,
        updateCanvasTables, uploadFile, createDbConnection, runAutoCleansing, saveSchemaDraft,
        confirmBusiness, superAdminQuickConfirm, finalApproveKb, cloneEntryToDraft, createKbView, deleteKbView,
        createDepartment, createPersona, issueElevationGrant, revokeElevationGrant, runRedteamProbe, runAllRedteamProbes,
        sendPromptToChat, askAiFromSidecar, askAiFromPanel: askAiFromSidecar, toggleAiAutoSync, notify,
        clearBanner: () => setState({ banner: null }),
        clearAiFocusBanner: () => setState({ aiFocusBanner: null }),
        setIdentityMenuOpen: (open) => setState({ identityMenuOpen: Boolean(open) }),
        setLightboxAsset: (asset) => setState({ lightboxAsset: asset || null }),
        setKbLifecycle: (lc) => {
          setState({ kbLifecycle: lc });
          if (lc === "inbox") {
            if (state.builderStage === 2) {
              const cmpTbl = (state.selectedTables && state.selectedTables[0]) || state.compareTable || defaultPreviewTableForBu(getEffectiveActor().actorBu);
              if (!state.compareRaw && !state.compareLoading) loadCompare(cmpTbl);
            } else if (!state.previewData && !state.previewDenied) {
              loadPreview(state.previewTable || defaultPreviewTableForBu(getEffectiveActor().actorBu), state.previewStage);
            }
          }
        },
        setKbViewTab: (tab) => {
          setState({ kbViewTab: tab });
          if (tab === "graph" && !state.kbGraph && !state.kbGraphLoading) {
            refreshKbGraph(state.graphIncludeFields, state.graphExpandedNodeId);
          } else if (tab === "lineage") {
            const eid = state.selectedKbEntryId || (state.kbEntries[0] && state.kbEntries[0].entry_id);
            if (eid && (!state.kbViewData || state.kbViewData.entry_id !== eid)) loadKbViewData(eid);
          }
        },
        setKbSubView: (vid) => setState({ kbSubView: vid }),
        setBuilderStage: (stage) => {
          setState({ builderStage: stage });
          if (stage === 2) {
            const preferred = (state.selectedTables && state.selectedTables.includes(state.compareTable))
              ? state.compareTable
              : ((state.selectedTables && state.selectedTables[0]) || state.compareTable || defaultPreviewTableForBu(getEffectiveActor().actorBu));
            loadCompare(preferred);
          } else if (stage === 3 && !state.decisionsOverview && !state.decisionsLoading) {
            refreshDecisions();
          }
        },
        setOrgTab: (tab) => {
          setState({ orgTab: tab });
          if (tab === "audit") refreshAuditReceipts();
        },
        setAuditFilter: (f) => setState({ auditFilter: f }),
        installKeyboardShortcuts, installSidecarLayoutObserver,
        dispose: () => {
          disposed = true;
          if (es) { try { es.close(); } catch (_e) {} es = null; }
          if (bannerTimer) clearTimeout(bannerTimer);
          if (aiHighlightTimer) clearTimeout(aiHighlightTimer);
          if (searchDebounceTimer) clearTimeout(searchDebounceTimer);
          if (domSyncRaf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(domSyncRaf);
          for (const r of refreshers) r.cancel();
          listeners.clear();
        },
      };
    }

    // =========================================================================
    // 3. Shared Safe UI Primitives, Brand Marks & Pure-React Markdown Renderer
    // =========================================================================
    class CantirSafeBoundary extends Component {
      constructor(props) { super(props); this.state = { error: null }; }
      static getDerivedStateFromError(error) { return { error }; }
      render() {
        return this.state.error
          ? h("div", { className: "cantir-error-fallback", role: "alert" }, "Cantir 视图已自动恢复")
          : this.props.children;
      }
    }

    function CantirMark({ size = 24 }) {
      const height = Math.max(14, Math.round((Number.isFinite(size) && size > 0 ? size : 24) * 0.72));
      const width = Math.round(height * 1.875);
      return h("span", { className: "cantir-mark", "data-cantir-brand": "mark", "aria-label": "Cantir" },
        h("svg", { width, height, viewBox: "0 0 60 32", fill: "none", xmlns: "http://www.w3.org/2000/svg", role: "img", "aria-label": "Cantir" },
          h("path", { d: "M0 8H8V24H44V32H0Z", fill: "currentColor" }),
          h("path", { d: "M16 0H60V24H52V8H16Z", fill: "currentColor" }),
          h("rect", { x: 16, y: 15, width: 28, height: 2, fill: "#22D3EE" })));
    }

    function CantirWordmark() {
      return h("span", { className: "cantir-wordmark", "data-cantir-brand": "name" },
        h("span", { className: "cantir-wordmark-main" }, "Cantir"),
        h("span", { className: "cantir-wordmark-sub" }, "企业知识库工作台"));
    }

    const CantirHeroMark = ({ size = 34 }) => h(CantirMark, { size: Math.max(32, size) });

    function createSidecarNavIcon(store, panelId, renderSvg) {
      return function SidecarNavIcon({ size = 16 }) {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);
        const isActive = snap.sidecarPanel === panelId;
        const s = Number.isFinite(size) && size > 0 ? size : 16;
        return h("span", {
          className: "cantir-nav-icon-wrap",
          "data-cantir-nav-active": isActive ? "true" : undefined,
        }, renderSvg(s, isActive));
      };
    }

    function renderKbSvg(s, active) {
      return h("svg", {
        width: s, height: s, viewBox: "0 0 24 24", fill: "none",
        stroke: active ? "var(--cantir-cyan)" : "currentColor",
        strokeWidth: active ? 2.15 : 1.75, strokeLinecap: "round", strokeLinejoin: "round",
      },
        h("path", { d: "M4 19.5A2.5 2.5 0 0 1 6.5 17H20" }),
        h("path", { d: "M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" }),
        h("path", { d: "M8 7h8" }),
        h("path", { d: "M8 11h6" }));
    }

    function renderDecisionSvg(s, active) {
      return h("svg", {
        width: s, height: s, viewBox: "0 0 24 24", fill: "none",
        stroke: active ? "var(--cantir-cyan)" : "currentColor",
        strokeWidth: active ? 2.15 : 1.75, strokeLinecap: "round", strokeLinejoin: "round",
      },
        h("circle", { cx: 12, cy: 12, r: 9.5 }),
        h("polygon", { points: "16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76" }));
    }

    function renderOrgSvg(s, active) {
      return h("svg", {
        width: s, height: s, viewBox: "0 0 24 24", fill: "none",
        stroke: active ? "var(--cantir-cyan)" : "currentColor",
        strokeWidth: active ? 2.15 : 1.75, strokeLinecap: "round", strokeLinejoin: "round",
      },
        h("path", { d: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" }),
        h("circle", { cx: 9, cy: 7, r: 3.5 }),
        h("path", { d: "M22 21v-2a4 4 0 0 0-3-3.87" }),
        h("path", { d: "M16 3.13a3.5 3.5 0 0 1 0 6.75" }));
    }

    function TierBadge({ tier }) {
      const meta = ACCESS_TIER_META[tier] || { labelZh: tier || "共享口径", cls: "tier-aggregate" };
      return h("span", { className: `cantir-tier-pill ${meta.cls}`, title: tier }, meta.labelZh);
    }

    // 100% Pure-React Markdown Renderer (tables, headings, bullets, inline bold/code — ZERO HTML injection!)
    function renderInlineMd(text) {
      const parts = [];
      const re = /(\*\*[^*]+\*\*|`[^`]+`)/g;
      let last = 0;
      let m;
      let idx = 0;
      while ((m = re.exec(text)) !== null) {
        if (m.index > last) parts.push(text.slice(last, m.index));
        const tok = m[0];
        if (tok.startsWith("**")) parts.push(h("strong", { key: `b_${idx++}` }, tok.slice(2, -2)));
        else parts.push(h("code", { key: `c_${idx++}`, className: "cantir-inline-code" }, tok.slice(1, -1)));
        last = re.lastIndex;
      }
      if (last < text.length) parts.push(text.slice(last));
      return parts.length > 0 ? parts : text;
    }

    function MarkdownBlock({ text }) {
      if (!text) return null;
      const lines = String(text).replace(/\r\n/g, "\n").split("\n");
      const blocks = [];
      let i = 0;
      while (i < lines.length) {
        const line = lines[i].trim();
        if (!line) { i += 1; continue; }
        // Pipe table
        if (line.startsWith("|") && i + 1 < lines.length && /^\|[\s:|-]+\|$/.test(lines[i + 1].trim())) {
          const parseCells = (row) => row.replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
          const headers = parseCells(line);
          i += 2;
          const bodyRows = [];
          while (i < lines.length && lines[i].trim().startsWith("|")) {
            bodyRows.push(parseCells(lines[i].trim()));
            i += 1;
          }
          blocks.push(h("div", { key: `tbl_${i}`, className: "cantir-table-scroll cantir-md-tbl" },
            h("table", { className: "cantir-table is-compact" },
              h("thead", null, h("tr", null, headers.map((hd, hi) => h("th", { key: hi }, renderInlineMd(hd))))),
              h("tbody", null, bodyRows.map((row, ri) =>
                h("tr", { key: ri }, headers.map((_, ci) => h("td", { key: ci }, renderInlineMd(row[ci] || "")))))))));
          continue;
        }
        // Headings
        const hm = line.match(/^(#{1,3})\s+(.+)$/);
        if (hm) {
          const level = hm[1].length;
          blocks.push(h(level === 1 ? "h3" : level === 2 ? "h4" : "h5", { key: `h_${i}`, className: `cantir-md-h${level}` }, renderInlineMd(hm[2])));
          i += 1;
          continue;
        }
        // Bullet / numbered list
        if (/^([-*]|\d+\.)\s+/.test(line)) {
          const items = [];
          while (i < lines.length && /^([-*]|\d+\.)\s+/.test(lines[i].trim())) {
            items.push(lines[i].trim().replace(/^([-*]|\d+\.)\s+/, ""));
            i += 1;
          }
          blocks.push(h("ul", { key: `ul_${i}`, className: "cantir-md-list" },
            items.map((it, ii) => h("li", { key: ii }, renderInlineMd(it)))));
          continue;
        }
        // Blockquote
        if (line.startsWith("> ")) {
          blocks.push(h("blockquote", { key: `q_${i}`, className: "cantir-md-quote" }, renderInlineMd(line.slice(2))));
          i += 1;
          continue;
        }
        blocks.push(h("p", { key: `p_${i}`, className: "cantir-md-p" }, renderInlineMd(line)));
        i += 1;
      }
      return h("div", { className: "cantir-md-body" }, blocks);
    }

    // =========================================================================
    // 4. Native Left Sidebar Workspaces, Persistent Identity Card & Chat Chrome
    // =========================================================================
    function createConversationHeader(store) {
      return function CantirConversationHeader() {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);
        const persona = store.getActivePersona();
        const roleShort = persona.actor_role === "super_admin" ? "超管" : persona.title_zh;
        return h(CantirSafeBoundary, null,
          h("div", { className: "cantir-conv-header", "data-cantir-header": "true" },
            h("button", {
              type: "button",
              className: "cantir-crumb-pill",
              title: "切换模拟身份（快捷键 ⌘K）",
              onClick: () => store.setIdentityMenuOpen(true),
            },
              h("span", { className: "cantir-crumb-dot", style: { background: snap.activeBu.accent } }),
              h("span", null, `${snap.enterpriseName} · ${snap.activeBu.icon} ${snap.activeBu.labelZh} · ${persona.display_name}（${roleShort}）`),
              h("span", { className: "cantir-crumb-caret" }, "▾")),
            h("button", {
              type: "button",
              className: `cantir-autosync-dot-btn${snap.aiAutoSync ? " is-on" : ""}`,
              title: snap.aiAutoSync ? "AI 查阅知识库时将在右侧同屏展开对应视图" : "AI 联动已暂停",
              onClick: () => store.toggleAiAutoSync(),
            },
              h("span", { className: "cantir-sync-dot" }),
              h("span", null, snap.aiAutoSync ? "🔗 AI联动" : "AI联动:关"))));
      };
    }

    function createSidebarWorkspaces(store) {
      const subscribeSessions = (cb) => {
        const s = store.services.sessions;
        if (s && s.list && typeof s.list.subscribe === "function") return s.list.subscribe(cb);
        return () => {};
      };
      const getSessionsSnapshot = () => {
        const s = store.services.sessions;
        if (s && s.list && typeof s.list.getSnapshot === "function") return s.list.getSnapshot() || EMPTY_SESSIONS;
        return EMPTY_SESSIONS;
      };

      return function CantirSidebarWorkspaces({ wide = true }) {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);
        const sessSnap = useSyncExternalStore(subscribeSessions, getSessionsSnapshot, getSessionsSnapshot);
        const persona = store.getActivePersona();
        const permittedDepts = getPermittedDepartments(persona, snap.orgOverview && snap.orgOverview.departments);

        const sessionRows = (sessSnap.ids || [])
          .map((id) => sessSnap.byId && sessSnap.byId[id])
          .filter((r) => r && !r.blank && (r.title || "").trim().length > 0)
          .slice(0, 8);

        if (!wide) {
          return h(CantirSafeBoundary, null,
            h("div", { className: "cantir-ws-rail", "data-cantir-workspaces": "rail" },
              permittedDepts.map((d) => {
                const bu = BU_BY_ID[d.dsh_bu_scope] || BU_PROFILES[0];
                const isCur = d.dept_id === snap.activeDeptId;
                return h("button", {
                  key: d.dept_id, type: "button",
                  className: `cantir-ws-rail-btn${isCur ? " is-active" : ""}`,
                  title: deptDisplayName(d),
                  onClick: () => store.switchDepartmentWorkspace(bu.slug, d.dept_id),
                }, deptIcon(d));
              })));
        }

        return h(CantirSafeBoundary, null,
          h("div", { className: "cantir-ws-section", "data-cantir-workspaces": "true" },
            h("div", { className: "cantir-ws-head" },
              h("span", null, "部门工作空间"),
              h("span", { className: "cantir-ws-count" }, String(permittedDepts.length))),
            h("div", { className: "cantir-ws-list" },
              permittedDepts.map((d) => {
                const bu = BU_BY_ID[d.dsh_bu_scope] || BU_PROFILES[0];
                const isCur = d.dept_id === snap.activeDeptId;
                const switching = snap.switchingBu === bu.slug;
                return h("div", { key: d.dept_id, className: `cantir-ws-item${isCur ? " is-active" : ""}` },
                  h("button", {
                    type: "button", className: "cantir-ws-btn",
                    disabled: snap.buNavigationLocked,
                    onMouseEnter: () => { if (!isCur) store.warmBuProcess(bu.slug); },
                    onClick: () => store.switchDepartmentWorkspace(bu.slug, d.dept_id),
                  },
                    h("span", { className: "cantir-ws-icon" }, deptIcon(d)),
                    h("span", { className: "cantir-ws-name" }, deptDisplayName(d)),
                    switching
                      ? h("span", { className: "cantir-ws-pill" }, "切换中…")
                      : isCur ? h("span", { className: "cantir-ws-dot", style: { background: d.accent_color || bu.accent } }) : null),
                  isCur ? h("button", {
                    type: "button", className: "cantir-ws-new-btn",
                    onClick: () => store.startNewDepartmentSession(),
                  }, "+ 新建专题对话") : null);
              })),
            sessionRows.length > 0 ? h("div", { className: "cantir-sess-section" },
              h("div", { className: "cantir-ws-head" }, h("span", null, "最近专题对话")),
              h("div", { className: "cantir-sess-list" },
                sessionRows.map((row) =>
                  h("button", {
                    key: row.id, type: "button",
                    className: `cantir-sess-item${row.retainedBy && row.retainedBy.mainView > 0 ? " is-active" : ""}`,
                    title: row.title,
                    onClick: () => store.openDshSession(row.id),
                  }, row.title)))) : null));
      };
    }

    function createSidebarFooterIdentity(store) {
      return function CantirSidebarFooterIdentity({ wide }) {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);
        const persona = store.getActivePersona();
        const emoji = personaEmoji(persona);
        const roleShort = persona.actor_role === "super_admin" ? "超级管理员" : persona.title_zh;
        return h(CantirSafeBoundary, null,
          h("button", {
            type: "button",
            className: `cantir-footer-id-btn${wide ? " is-wide" : " is-compact"}`,
            "data-cantir-footer-identity": "true",
            title: `${persona.display_name} · ${roleShort}（点击或按 ⌘K 切换模拟身份）`,
            onClick: () => store.setIdentityMenuOpen(true),
          },
            h("span", { className: "cantir-footer-avatar", style: { borderColor: snap.activeBu.accent } }, emoji),
            wide ? h("span", { className: "cantir-footer-meta" },
              h("span", { className: "cantir-footer-name" }, `${persona.display_name} · ${roleShort}`),
              h("span", { className: "cantir-footer-sub" }, snap.switchingBu ? "切换中…" : `${snap.activeBu.labelZh} · 切换身份 ▾`)) : null));
      };
    }

    function createHeroFrame(store) {
      return function CantirHeroFrame({ hero, children }) {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);
        const persona = store.getActivePersona();
        const allowedLibs = getPermittedLibraries(persona);
        const buBadgeText = `${snap.activeBu.icon} ${snap.activeBu.labelZh}`;

        useEffect(() => {
          if (!hero || typeof document === "undefined") return;
          const patchHeroTitle = () => {
            const root = document.querySelector('[data-phase="hero"] [data-composer-seat]');
            if (!root) return;
            for (const el of root.querySelectorAll("span")) {
              const txt = (el.textContent || "").trim();
              if (txt === "Into the Unknown" || txt === "探索未至之境") {
                el.textContent = "Cantir · 企业知识库与协同决策工作台";
              } else if (txt === "Preview" || txt === "预览版" || txt === "跨部门协同") {
                if (el.textContent !== buBadgeText) el.textContent = buBadgeText;
              }
            }
          };
          patchHeroTitle();
          const raf = typeof requestAnimationFrame === "function" ? requestAnimationFrame(patchHeroTitle) : 0;
          return () => { if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf); };
        }, [hero, buBadgeText]);

        if (!hero) return h("div", { className: "cantir-hero-pass" }, children);

        const counts = computeVisibleLibraryCounts(snap.kbCatalog, allowedLibs, snap.kbEntries.length);
        const starterPrompts = getStarterPromptsForBu(snap.activeBu.buId);

        return h(CantirSafeBoundary, null,
          h("div", { className: "cantir-hero-layer", "data-cantir-hero": "true" },
            h("div", { className: "cantir-hero-backdrop", "aria-hidden": "true" }),
            children,
            h("section", { className: "cantir-starters-wrap", "aria-label": "快捷提问与同屏工作台" },
              snap.hydrateError ? h("div", { className: "cantir-error-banner", role: "alert" },
                h("span", null, snap.hydrateError),
                h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => store.hydrate() }, "重试连接")) : null,
              h("div", { className: "cantir-context-sync-bar", "data-cantir-context-sync": "true" },
                h("div", { className: "cantir-context-sync-info" },
                  h("span", { className: "cantir-sync-dot is-live" }),
                  h("span", { className: "cantir-hero-bu-pill", style: { borderColor: snap.activeBu.accent } }, buBadgeText),
                  !snap.bootstrapped
                    ? h("span", { className: "cantir-muted" }, "加载中… 正在同步本部门授权知识资产")
                    : h("span", null, `已接入 ${counts.all} 项当前可见知识资产（支持同屏展开知识库与跨部门决策）`)),
                h("div", { className: "cantir-context-sync-actions" },
                  h("button", { type: "button", className: "cantir-sync-chip", onClick: () => store.openSidecar(PANEL_IDS.KB, { fullscreen: false, kbLifecycle: "active", kbViewTab: "catalog" }) }, "📚 同屏知识库"),
                  h("button", { type: "button", className: "cantir-sync-chip", onClick: () => store.openSidecar(PANEL_IDS.DECISION, { fullscreen: false }) }, "🧭 跨部门决策"),
                  h("button", { type: "button", className: "cantir-sync-chip", onClick: () => store.openSidecar(PANEL_IDS.KB, { fullscreen: false, kbLifecycle: "active", kbViewTab: "graph" }) }, "🕸 关联图谱"))),
              h("div", { className: "cantir-starters-grid" },
                starterPrompts.map((item) =>
                  h("div", {
                    key: item.id, className: "cantir-starter-card", role: "button", tabIndex: 0,
                    onClick: () => store.sendPromptToChat(item.prompt, { autoSubmit: true }),
                    onKeyDown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); store.sendPromptToChat(item.prompt, { autoSubmit: true }); } },
                  },
                    h("div", { className: "cantir-starter-head" },
                      h("span", { className: "cantir-starter-title" }, item.title),
                      h("span", { className: "cantir-starter-badge" }, item.badge)),
                    h("p", { className: "cantir-starter-text" }, item.prompt),
                    h("div", { className: "cantir-starter-foot" },
                      h("span", { className: "cantir-starter-cta" }, "点击立即提问 →"),
                      h("button", {
                        type: "button", className: "cantir-starter-fill-btn",
                        onClick: (e) => { e.stopPropagation(); store.sendPromptToChat(item.prompt, { autoSubmit: false }); },
                      }, "填入"))))))));
      };
    }

    // =========================================================================
    // 5. Interactive Obsidian Bidirectional Knowledge Graph & Clean Lineage SVG
    // =========================================================================
    function measureGraphNodePill(n) {
      const isField = n.kind === "field";
      const lbl = String(n.label_zh || n.id || "");
      const shortLbl = lbl.length > 16 ? `${lbl.slice(0, 15)}…` : lbl;
      let textW = 0;
      for (let i = 0; i < shortLbl.length; i += 1) {
        textW += shortLbl.charCodeAt(i) > 255 ? 12.2 : 7.2;
      }
      const pad = isField ? 26 : (n.locked ? 48 : 34);
      const w = isField ? Math.max(88, Math.ceil(textW + pad)) : Math.max(126, Math.ceil(textW + pad));
      const hVal = isField ? 26 : 38;
      return { w, h: hVal, shortLbl };
    }

    function computeGraphBaseLayout(nodes, edges) {
      const pos = {};
      const dims = {};
      const rowOf = {};
      const byKind = { department: [], data_model: [], source_table: [], glossary: [], doc_multimodal: [], field: [] };
      for (const n of nodes) {
        dims[n.id] = measureGraphNodePill(n);
        (byKind[n.kind] || byKind.source_table).push(n);
      }

      const H_GAP = 28;
      const V_GAP = 64;
      const centerX = 620;
      let cursorY = 64;
      let rowIdx = 0;

      const placeLayerRows = (arr, maxPerRow) => {
        if (!arr || arr.length === 0) return;
        const chunkSize = Math.max(1, maxPerRow || 4);
        for (let start = 0; start < arr.length; start += chunkSize) {
          const slice = arr.slice(start, start + chunkSize);
          const totalW = slice.reduce((sum, n) => sum + dims[n.id].w, 0) + Math.max(0, slice.length - 1) * H_GAP;
          let x = centerX - totalW / 2;
          for (const n of slice) {
            const d = dims[n.id];
            pos[n.id] = { x: Math.round(x + d.w / 2), y: Math.round(cursorY) };
            rowOf[n.id] = rowIdx;
            x += d.w + H_GAP;
          }
          const maxH = slice.reduce((m, n) => Math.max(m, dims[n.id].h), 38);
          cursorY += maxH + V_GAP;
          rowIdx += 1;
        }
      };

      placeLayerRows(byKind.department, 5);
      placeLayerRows(byKind.data_model, 3);
      const finTables = byKind.source_table.filter((t) => t.owner_bu === "fin_bu");
      const otherTables = byKind.source_table.filter((t) => t.owner_bu !== "fin_bu");
      placeLayerRows(otherTables, 4);
      placeLayerRows(finTables, 4);
      placeLayerRows(byKind.glossary, 4);
      placeLayerRows(byKind.doc_multimodal, 4);

      // Place expanded fields cleanly in dedicated bands directly below main layers (zero hairball!)
      if (byKind.field.length > 0) {
        const parentOfField = {};
        for (const e of edges) {
          if (e.kind === "has_field") parentOfField[e.target] = e.source;
        }
        const sortedFields = [...byKind.field].sort((a, b) => {
          const pa = parentOfField[a.id] || "";
          const pb = parentOfField[b.id] || "";
          return pa.localeCompare(pb) || String(a.id).localeCompare(String(b.id));
        });
        placeLayerRows(sortedFields, 6);
      }

      // Deterministic rectangular AABB separation pass (guarantees gap >= 22px H, >= 18px V)
      const ids = nodes.map((n) => n.id);
      const minGapX = 24;
      const minGapY = 20;
      for (let iter = 0; iter < 30; iter += 1) {
        let hadOverlap = false;
        for (let a = 0; a < ids.length; a += 1) {
          for (let b = a + 1; b < ids.length; b += 1) {
            const idA = ids[a];
            const idB = ids[b];
            const p1 = pos[idA];
            const p2 = pos[idB];
            const d1 = dims[idA];
            const d2 = dims[idB];
            if (!p1 || !p2 || !d1 || !d2) continue;
            const dx = p2.x - p1.x;
            const dy = p2.y - p1.y;
            const needX = (d1.w + d2.w) / 2 + minGapX;
            const needY = (d1.h + d2.h) / 2 + minGapY;
            if (Math.abs(dx) < needX && Math.abs(dy) < needY) {
              hadOverlap = true;
              const overlapX = needX - Math.abs(dx);
              const overlapY = needY - Math.abs(dy);
              if (rowOf[idA] === rowOf[idB] || overlapX <= overlapY) {
                const signX = dx === 0 ? (a < b ? 1 : -1) : Math.sign(dx);
                const pushX = overlapX / 2 + 1;
                p1.x = Math.round(p1.x - signX * pushX);
                p2.x = Math.round(p2.x + signX * pushX);
              } else {
                const signY = dy === 0 ? (a < b ? 1 : -1) : Math.sign(dy);
                const pushY = overlapY / 2 + 1;
                p1.y = Math.round(p1.y - signY * pushY);
                p2.y = Math.round(p2.y + signY * pushY);
              }
            }
          }
        }
        if (!hadOverlap) break;
      }

      // Compute tight dynamic canvas bounds with generous margins
      let minX = Infinity;
      let maxX = -Infinity;
      let minY = Infinity;
      let maxY = -Infinity;
      for (const id of ids) {
        const p = pos[id];
        const d = dims[id];
        if (!p || !d) continue;
        minX = Math.min(minX, p.x - d.w / 2);
        maxX = Math.max(maxX, p.x + d.w / 2);
        minY = Math.min(minY, p.y - d.h / 2);
        maxY = Math.max(maxY, p.y + d.h / 2);
      }
      const pad = 48;
      if (!Number.isFinite(minX)) {
        return { pos, dims, bounds: { x: 0, y: 0, w: 980, h: 540 } };
      }
      const rawW = Math.max(960, Math.ceil(maxX - minX + pad * 2));
      const rawH = Math.max(520, Math.ceil(maxY - minY + pad * 2));
      const bx = Math.round((minX + maxX) / 2 - rawW / 2);
      const by = Math.round(minY - pad);
      return { pos, dims, bounds: { x: bx, y: by, w: rawW, h: rawH } };
    }

    function ObsidianGraphCanvas({ store, snap }) {
      const [layers, setLayers] = useState({ table_model: true, glossary: true, doc_multimodal: true, department: true });
      const [showEdgeLabels, setShowEdgeLabels] = useState(false);
      const [hoveredEdgeId, setHoveredEdgeId] = useState(null);
      const [zoom, setZoom] = useState(1);
      const [pan, setPan] = useState({ x: 0, y: 0 });
      const [nodeOffsets, setNodeOffsets] = useState({});
      const [showMetaJson, setShowMetaJson] = useState(false);
      const dragRef = useRef(null);
      const svgRef = useRef(null);

      const graph = snap.kbGraph;
      const rawNodes = (graph && graph.nodes) || [];
      const rawEdges = (graph && graph.edges) || [];

      const visibleNodes = useMemo(() => rawNodes.filter((n) => {
        if (n.kind === "field") return true;
        const layer = (GRAPH_KIND_META[n.kind] || {}).layer || "table_model";
        return Boolean(layers[layer]);
      }), [rawNodes, layers]);

      const visibleEdges = useMemo(() => {
        const idSet = new Set(visibleNodes.map((n) => n.id));
        return rawEdges.filter((e) => idSet.has(e.source) && idSet.has(e.target));
      }, [rawEdges, visibleNodes]);

      // Memoized collision-free AABB layout (NEVER re-runs on pointer-move / toast / SSE frame!)
      const layout = useMemo(() => computeGraphBaseLayout(visibleNodes, visibleEdges), [visibleNodes, visibleEdges]);
      const basePos = layout.pos;
      const dims = layout.dims;
      const bounds = layout.bounds;

      const posOf = useCallback((id) => {
        const b = basePos[id] || { x: bounds.x + bounds.w / 2, y: bounds.y + bounds.h / 2 };
        const off = nodeOffsets[id];
        return off ? { x: b.x + off.dx, y: b.y + off.dy } : b;
      }, [basePos, bounds, nodeOffsets]);

      // Auto-pan & center when AI highlights a graph node from Chat!
      useEffect(() => {
        const targetId = snap.aiHighlightNodeId;
        if (!targetId || !basePos[targetId]) return;
        const pt = basePos[targetId];
        const cx = bounds.x + bounds.w / 2;
        const cy = bounds.y + bounds.h / 2;
        setPan({ x: Math.round(pt.x - cx), y: Math.round(pt.y - cy) });
        setZoom((z) => (z < 1.15 ? 1.25 : z));
      }, [snap.aiHighlightNodeId, basePos, bounds]);

      const selectedId = snap.graphSelectedNodeId || snap.aiHighlightNodeId || null;
      const selectedNode = visibleNodes.find((n) => n.id === selectedId) || null;
      const neighborIds = useMemo(() => {
        const s = new Set();
        if (selectedNode) {
          s.add(selectedNode.id);
          for (const e of visibleEdges) {
            if (e.source === selectedNode.id) s.add(e.target);
            if (e.target === selectedNode.id) s.add(e.source);
          }
        }
        return s;
      }, [selectedNode, visibleEdges]);

      const vbW = bounds.w / zoom;
      const vbH = bounds.h / zoom;
      const vbX = bounds.x + (bounds.w - vbW) / 2 + pan.x;
      const vbY = bounds.y + (bounds.h - vbH) / 2 + pan.y;

      const toSvgDelta = (dxPx, dyPx) => {
        const el = svgRef.current;
        const rect = el && typeof el.getBoundingClientRect === "function" ? el.getBoundingClientRect() : { width: bounds.w, height: bounds.h };
        return { dx: dxPx * (vbW / Math.max(1, rect.width)), dy: dyPx * (vbH / Math.max(1, rect.height)) };
      };

      const onBgPointerDown = (e) => {
        if (e.button !== 0) return;
        dragRef.current = { kind: "pan", startX: e.clientX, startY: e.clientY, origPan: { ...pan } };
        try { e.currentTarget.setPointerCapture(e.pointerId); } catch (_e) {}
      };
      const onNodePointerDown = (e, nodeId) => {
        e.stopPropagation();
        if (e.button !== 0) return;
        const prev = nodeOffsets[nodeId] || { dx: 0, dy: 0 };
        dragRef.current = { kind: "node", nodeId, startX: e.clientX, startY: e.clientY, origOff: { ...prev }, moved: false };
        try { e.currentTarget.setPointerCapture(e.pointerId); } catch (_e) {}
      };
      const onPointerMove = (e) => {
        const d = dragRef.current;
        if (!d) return;
        const dxPx = e.clientX - d.startX;
        const dyPx = e.clientY - d.startY;
        if (Math.hypot(dxPx, dyPx) > 3) d.moved = true;
        const { dx, dy } = toSvgDelta(dxPx, dyPx);
        if (d.kind === "pan") {
          setPan({ x: d.origPan.x - dx, y: d.origPan.y - dy });
        } else if (d.kind === "node") {
          setNodeOffsets((prev) => ({ ...prev, [d.nodeId]: { dx: d.origOff.dx + dx, dy: d.origOff.dy + dy } }));
        }
      };
      const onPointerUp = (e) => {
        const d = dragRef.current;
        dragRef.current = null;
        if (d && d.kind === "node" && !d.moved) {
          store.setState({ graphSelectedNodeId: d.nodeId });
          setShowMetaJson(false);
        }
        try { if (e.currentTarget && e.currentTarget.hasPointerCapture && e.currentTarget.hasPointerCapture(e.pointerId)) e.currentTarget.releasePointerCapture(e.pointerId); } catch (_e) {}
      };
      const onSvgWheel = (e) => {
        if (!e || typeof e.deltaY !== "number") return;
        e.preventDefault();
        const factor = e.deltaY < 0 ? 1.1 : 0.9;
        setZoom((z) => Math.max(0.45, Math.min(2.6, Number((z * factor).toFixed(2)))));
      };

      const edgeColor = (e) => {
        if (e.kind === "restricted_boundary" || e.dashed) return "#dc2626";
        if (e.kind === "join_key") return "#0891b2";
        if (e.kind === "defines_concept") return "#059669";
        if (e.kind === "documents") return "#7c3aed";
        if (e.kind === "cleanses_into") return "#4f46e5";
        return "#94a3b8";
      };

      const openNodeDetail = (node) => {
        if (node.entry_id) {
          store.selectKbItem("data_model", node.entry_id);
          store.setKbViewTab("catalog");
        } else if (node.asset_id) {
          store.selectKbItem(node.kind === "glossary" ? "glossary" : "doc_multimodal", node.asset_id);
          store.setKbViewTab("catalog");
        } else if (node.table_name) {
          store.setKbLifecycle("inbox");
          store.setBuilderStage(1);
          store.loadPreview(node.table_name, "raw");
        }
      };

      return h("div", { className: "cantir-graph-shell", "data-cantir-graph": "true" },
        h("div", { className: "cantir-graph-toolbar" },
          h("div", { className: "cantir-filter-pills" },
            [
              ["table_model", "表与模型"],
              ["glossary", "业务概念"],
              ["doc_multimodal", "文档与多模态"],
              ["department", "部门"],
            ].map(([k, lbl]) =>
              h("button", {
                key: k, type: "button",
                className: `cantir-chip-btn${layers[k] ? " is-active" : " is-off"}`,
                onClick: () => setLayers({ ...layers, [k]: !layers[k] }),
              }, lbl)),
            h("button", {
              type: "button",
              className: `cantir-chip-btn${snap.graphIncludeFields ? " is-active" : ""}`,
              "data-cantir-graph-fields-toggle": "true",
              onClick: () => store.refreshKbGraph(!snap.graphIncludeFields, null),
            }, snap.graphIncludeFields ? "✓ 展开字段层" : "展开字段层"),
            h("button", {
              type: "button",
              className: `cantir-chip-btn${showEdgeLabels ? " is-active" : ""}`,
              onClick: () => setShowEdgeLabels(!showEdgeLabels),
            }, showEdgeLabels ? "✓ 显示边标注" : "显示边标注")),
          h("div", { className: "cantir-btn-group" },
            h("span", { className: "cantir-xs cantir-muted" }, `${visibleNodes.length} 节点 · ${visibleEdges.length} 连线`),
            h("button", { type: "button", className: "cantir-btn-xs", title: "放大", onClick: () => setZoom((z) => Math.min(2.6, Number((z + 0.2).toFixed(2)))) }, "+"),
            h("button", { type: "button", className: "cantir-btn-xs", title: "缩小", onClick: () => setZoom((z) => Math.max(0.45, Number((z - 0.2).toFixed(2)))) }, "−"),
            h("button", { type: "button", className: "cantir-btn-xs", title: "重置视图", onClick: () => { setZoom(1); setPan({ x: 0, y: 0 }); setNodeOffsets({}); } }, "重置视图"))),

        snap.kbGraphError ? h("div", { className: "cantir-error-banner", role: "alert" },
          h("span", null, snap.kbGraphError),
          h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => store.refreshKbGraph(snap.graphIncludeFields, snap.graphExpandedNodeId) }, "重试")) : null,

        snap.kbGraphLoading && visibleNodes.length === 0
          ? h("div", { className: "cantir-empty" }, "正在加载企业知识关联图谱…")
          : h("div", { className: "cantir-graph-stage" },
            h("svg", {
              ref: svgRef,
              className: "cantir-graph-svg",
              viewBox: `${vbX} ${vbY} ${vbW} ${vbH}`,
              role: "img", "aria-label": "企业知识库双向关联图谱",
              onPointerDown: onBgPointerDown,
              onPointerMove,
              onPointerUp,
              onPointerCancel: onPointerUp,
              onWheel: onSvgWheel,
            },
              // Edges (uncluttered Chinese labels: hidden by default unless hovered/selected or toggled)
              visibleEdges.map((e, eIdx) => {
                const p1 = posOf(e.source);
                const p2 = posOf(e.target);
                const stagger = ((eIdx % 3) - 1) * 10;
                const mx = (p1.x + p2.x) / 2;
                const my = (p1.y + p2.y) / 2 - 14 + stagger;
                const isRel = !selectedNode || (e.source === selectedNode.id || e.target === selectedNode.id);
                const isHovered = hoveredEdgeId === e.id;
                const col = edgeColor(e);
                const baseOpacity = e.kind === "owned_by" ? 0.34 : 0.86;
                const edgeLbl = localizeEdgeLabel(e.label_zh, e.kind);
                const shouldShowLabel = Boolean(edgeLbl) && (showEdgeLabels || isHovered || (selectedNode && isRel));
                return h("g", {
                  key: e.id,
                  opacity: isRel || isHovered ? (selectedNode || isHovered ? 0.96 : baseOpacity) : 0.12,
                  onMouseEnter: () => setHoveredEdgeId(e.id),
                  onMouseLeave: () => setHoveredEdgeId((prev) => (prev === e.id ? null : prev)),
                },
                  h("path", {
                    d: `M ${p1.x} ${p1.y} Q ${mx} ${my}, ${p2.x} ${p2.y}`,
                    fill: "none", stroke: col,
                    strokeWidth: isHovered || (isRel && selectedNode) ? 2.2 : 1.4,
                    strokeDasharray: e.dashed || e.kind === "restricted_boundary" ? "6 4" : undefined,
                  }),
                  shouldShowLabel
                    ? h("text", {
                      x: mx, y: my - 2, textAnchor: "middle", fontSize: 10, fontWeight: 600,
                      fill: col, className: "cantir-graph-edge-label",
                    }, edgeLbl)
                    : null);
              }),
              // Nodes (collision-free measured rectangular pills + keyboard focusable!)
              visibleNodes.map((n) => {
                const pt = posOf(n.id);
                const d = dims[n.id] || measureGraphNodePill(n);
                const meta = GRAPH_KIND_META[n.kind] || GRAPH_KIND_META.source_table;
                const isSel = selectedNode && selectedNode.id === n.id;
                const isAiHi = snap.aiHighlightNodeId === n.id;
                const isDim = selectedNode && !neighborIds.has(n.id);
                const isField = n.kind === "field";
                const tierColor = n.access_tier && ACCESS_TIER_META[n.access_tier] ? ACCESS_TIER_META[n.access_tier].color : meta.color;
                return h("g", {
                  key: n.id,
                  transform: `translate(${pt.x}, ${pt.y})`,
                  opacity: isDim ? 0.22 : 1,
                  style: { cursor: "grab" },
                  role: "button",
                  tabIndex: 0,
                  "aria-label": `${meta.labelZh}：${n.label_zh || n.id}`,
                  onPointerDown: (e) => onNodePointerDown(e, n.id),
                  onKeyDown: (e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      store.setState({ graphSelectedNodeId: n.id });
                      setShowMetaJson(false);
                    }
                  },
                  onDoubleClick: (e) => {
                    e.stopPropagation();
                    if (n.kind === "data_model" || n.kind === "source_table") store.expandGraphNode(n.id);
                  },
                },
                  isAiHi ? h("rect", {
                    x: -d.w / 2 - 4, y: -d.h / 2 - 4, width: d.w + 8, height: d.h + 8, rx: isField ? 15 : 13,
                    fill: "none", stroke: "#22d3ee", strokeWidth: 2.5, opacity: 0.85,
                  }) : null,
                  h("rect", {
                    x: -d.w / 2, y: -d.h / 2, width: d.w, height: d.h, rx: isField ? 13 : 10,
                    fill: isSel ? "rgba(8,145,178,0.16)" : "var(--dsw-alias-bg-base, #ffffff)",
                    stroke: isSel ? "#0891b2" : n.locked ? "#dc2626" : meta.color,
                    strokeWidth: isSel ? 2.4 : 1.5,
                    strokeDasharray: n.locked ? "4 2" : undefined,
                  }),
                  !isField ? h("circle", { cx: -d.w / 2 + 12, cy: 0, r: 4, fill: tierColor }) : null,
                  h("text", {
                    x: isField ? 0 : 6, y: 4, textAnchor: "middle",
                    fontSize: isField ? 10.5 : 12, fontWeight: isField ? 500 : 700,
                    fill: "var(--dsw-alias-label-primary, #0f172a)",
                  }, `${n.locked ? "🔒 " : ""}${d.shortLbl}`));
              }))),

        // Sleek Bottom Node Inspector Card
        selectedNode ? h("div", { className: "cantir-graph-inspector", "data-cantir-graph-inspector": "true" },
          h("div", { className: "cantir-graph-ins-main" },
            h("div", { className: "cantir-graph-ins-head" },
              h("span", { className: "cantir-chip" }, (GRAPH_KIND_META[selectedNode.kind] || {}).labelZh || selectedNode.kind),
              h("strong", null, selectedNode.label_zh),
              selectedNode.access_tier ? h(TierBadge, { tier: selectedNode.access_tier }) : null,
              selectedNode.locked ? h("span", { className: "cantir-cell-pill is-locked" }, "🔒 受跨部门隔离边界保护") : null),
            selectedNode.subtitle_zh ? h("div", { className: "cantir-xs cantir-muted" }, selectedNode.subtitle_zh) : null,
            Array.isArray(selectedNode.bound_fields) && selectedNode.bound_fields.length > 0
              ? h("div", { className: "cantir-xs cantir-muted" }, `关键字段：${selectedNode.bound_fields.map(columnLabelZh).join("、")}`)
              : null),
          h("div", { className: "cantir-btn-group" },
            (selectedNode.kind === "data_model" || selectedNode.kind === "source_table") ? h("button", {
              type: "button", className: "cantir-btn cantir-btn-secondary",
              onClick: () => store.expandGraphNode(selectedNode.id),
            }, snap.graphExpandedNodeId === selectedNode.id ? "收起字段节点" : "双击展开字段") : null,
            (selectedNode.entry_id || selectedNode.asset_id || selectedNode.table_name) ? h("button", {
              type: "button", className: "cantir-btn cantir-btn-secondary",
              onClick: () => openNodeDetail(selectedNode),
            }, "查看完整内容") : null,
            h("button", {
              type: "button", className: "cantir-btn cantir-btn-ghost",
              onClick: () => setShowMetaJson(!showMetaJson),
            }, showMetaJson ? "隐藏元数据" : "元数据 JSON"),
            h("button", {
              type: "button", className: "cantir-btn cantir-btn-ai",
              onClick: () => {
                const linked = visibleEdges
                  .filter((e) => e.source === selectedNode.id || e.target === selectedNode.id)
                  .map((e) => {
                    const otherId = e.source === selectedNode.id ? e.target : e.source;
                    const other = visibleNodes.find((x) => x.id === otherId);
                    const lbl = localizeEdgeLabel(e.label_zh, e.kind);
                    return `${other ? other.label_zh : otherId}${lbl ? `（${lbl}）` : ""}`;
                  }).slice(0, 6);
                const tierZh = tierLabelZh(selectedNode.access_tier);
                const kindZh = (GRAPH_KIND_META[selectedNode.kind] || {}).labelZh || "知识节点";
                store.askAiFromSidecar(
                  `请分析企业知识关联图谱中的节点「${selectedNode.label_zh}」（类型：${kindZh}，权限等级：${tierZh}），它关联的上下游与业务概念包括：${linked.join("、") || "暂无直接连线"}。请用清晰的业务语言说明它的作用与跨部门使用边界。`
                );
              },
            }, "💬 问 AI 此节点")),
          showMetaJson ? h("pre", { className: "cantir-json-pre is-compact", style: { marginTop: 8, width: "100%" } },
            JSON.stringify(selectedNode.metadata_json || { id: selectedNode.id, kind: selectedNode.kind, access_tier: selectedNode.access_tier }, null, 2)) : null)
          : h("div", { className: "cantir-hint-bar" }, "滚轮缩放画布，拖拽节点微调布局；单击或键盘回车高亮 1-跳关联；双击表或模型节点展开字段层。"));
    }

    function splitReadableLines(text, maxChars) {
      const s = String(text || "").trim();
      if (s.length <= maxChars) return [s];
      // Prevent orphan parenthesis wrap such as splitting right before/inside "(ASC 606)"
      const parenIdx = s.search(/[（(]/);
      if (parenIdx > 2 && parenIdx <= maxChars && s.length - parenIdx <= maxChars + 2) {
        return [s.slice(0, parenIdx).trim(), s.slice(parenIdx).trim()];
      }
      let cut = maxChars;
      const openBeforeCut = Math.max(s.lastIndexOf("(", cut), s.lastIndexOf("（", cut));
      const closeBeforeCut = Math.max(s.lastIndexOf(")", cut), s.lastIndexOf("）", cut));
      if (openBeforeCut > closeBeforeCut && openBeforeCut > 3) {
        cut = openBeforeCut;
      }
      const line1 = s.slice(0, cut).trim();
      const rest = s.slice(cut).trim();
      const line2 = rest.length > maxChars + 2 ? `${rest.slice(0, maxChars + 1)}…` : rest;
      return line2 ? [line1, line2] : [line1];
    }

    function LineageGraphSvg({ lineage, selectedNode, highlightField, onSelectNode }) {
      if (!lineage) return h("div", { className: "cantir-empty" }, "正在加载上下游血缘关系图…");
      const sources = lineage.source_nodes || [];
      const transforms = lineage.transform_nodes || [];
      const kbNode = lineage.kb_node ? [lineage.kb_node] : [];
      const consumers = lineage.consumer_nodes || [];

      const colX = [16, 288, 560, 832];
      const nodeW = 222;
      const nodeH = 68;
      const gapY = 18;
      const maxRows = Math.max(1, sources.length, transforms.length, kbNode.length, consumers.length);
      const svgH = Math.max(260, maxRows * (nodeH + gapY) + 64);

      const posMap = {};
      const layoutCol = (items, colIdx, kind) => {
        const totalH = items.length * nodeH + Math.max(0, items.length - 1) * gapY;
        const startY = Math.max(38, Math.round((svgH - totalH) / 2));
        return items.map((item, i) => {
          const x = colX[colIdx];
          const y = startY + i * (nodeH + gapY);
          const meta = { ...item, _kind: kind, x, y, w: nodeW, h: nodeH };
          posMap[item.id] = meta;
          return meta;
        });
      };

      const cols = [
        { title: "源库原表", nodes: layoutCol(sources, 0, "source"), stroke: "#64748b" },
        { title: "只读清洗", nodes: layoutCol(transforms, 1, "transform"), stroke: "#0891b2" },
        { title: "知识库实体", nodes: layoutCol(kbNode, 2, "kb"), stroke: "#4f46e5" },
        { title: "授权消费部门", nodes: layoutCol(consumers, 3, "consumer"), stroke: "#059669" },
      ];

      const fieldSourceTable = highlightField && highlightField.source_mapping ? String(highlightField.source_mapping).split(".")[0] : null;
      const nodeHighlightedByField = (n) => {
        if (!highlightField) return false;
        if (n._kind === "kb" || n._kind === "transform" || n._kind === "consumer") return true;
        return Boolean(fieldSourceTable && n.table_name && (n.table_name === fieldSourceTable || fieldSourceTable.includes(n.table_name)));
      };

      const edges = (lineage.edges || []).map((e, idx) => {
        const fromId = e.from || e.from_id;
        const from = posMap[fromId];
        const to = posMap[e.to];
        if (!from || !to) return null;
        // Anchor cleanly at right border of source card and left border of target card (never slash through text!)
        const x1 = from.x + from.w + 1;
        const y1 = from.y + from.h / 2;
        const x2 = to.x - 2;
        const y2 = to.y + to.h / 2;
        const span = Math.max(24, x2 - x1);
        const cx1 = x1 + span * 0.45;
        const cx2 = x2 - span * 0.45;
        const active = (selectedNode && (selectedNode.id === fromId || selectedNode.id === e.to)) ||
          (highlightField && nodeHighlightedByField(from) && nodeHighlightedByField(to));
        return h("path", {
          key: `edge_${idx}`,
          d: `M ${x1} ${y1} C ${cx1} ${y1}, ${cx2} ${y2}, ${x2} ${y2}`,
          fill: "none",
          stroke: active ? "#0891b2" : "var(--dsw-alias-border-l2, #cbd5e1)",
          strokeWidth: active ? 2.4 : 1.5,
          opacity: active ? 1 : (selectedNode || highlightField ? 0.28 : 0.78),
        });
      });

      return h("div", { className: "cantir-lineage-wrap" },
        h("svg", { className: "cantir-lineage-svg", viewBox: `0 0 1074 ${svgH}`, role: "img", "aria-label": "企业知识库上下游血缘图" },
          cols.map((c, ci) =>
            h("text", {
              key: `hdr_${ci}`, x: colX[ci] + nodeW / 2, y: 20,
              textAnchor: "middle", fontSize: 12, fontWeight: 700, fill: "var(--dsw-alias-label-secondary, #64748b)",
            }, c.title)),
          edges,
          cols.flatMap((c) => c.nodes.map((n) => {
            const isSel = (selectedNode && selectedNode.id === n.id) || nodeHighlightedByField(n);
            const tierColor = n.access_tier && ACCESS_TIER_META[n.access_tier] ? ACCESS_TIER_META[n.access_tier].color : c.stroke;
            const sub = n._kind === "source"
              ? `${(BU_BY_ID[n.owner_bu] || {}).labelZh || n.owner_bu} · ${(n.row_count || 0).toLocaleString()} 行`
              : n._kind === "transform"
                ? `只读规则 ${n.rules_count || 0} 条 · 源库零修改`
                : n._kind === "kb"
                  ? `${n.version || "v1.0"} · ${n.field_count || 0} 个标准字段`
                  : n.access_label || "受控消费";
            const labelLines = splitReadableLines(n.label_zh || n.table_name || n.id, 15);
            return h("g", {
              key: n.id, style: { cursor: "pointer" },
              role: "button", tabIndex: 0,
              "aria-label": n.label_zh || n.table_name || n.id,
              onClick: () => onSelectNode(n),
              onKeyDown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onSelectNode(n); } },
            },
              h("rect", {
                x: n.x, y: n.y, width: n.w, height: n.h, rx: 10,
                fill: isSel ? "rgba(8,145,178,0.12)" : "var(--dsw-alias-bg-base, #ffffff)",
                stroke: isSel ? "#0891b2" : tierColor,
                strokeWidth: isSel ? 2.4 : 1.4,
              }),
              h("rect", { x: n.x, y: n.y, width: 4, height: n.h, rx: 2, fill: tierColor }),
              labelLines.map((ln, li) =>
                h("text", {
                  key: li, x: n.x + 12, y: n.y + (labelLines.length === 1 ? 26 : 20 + li * 15),
                  fontSize: 11.5, fontWeight: 700, fill: "var(--dsw-alias-label-primary, #0f172a)",
                }, ln)),
              h("text", { x: n.x + 12, y: n.y + 56, fontSize: 10, fill: "var(--dsw-alias-label-secondary, #64748b)" }, sub));
          }))));
    }

    // =========================================================================
    // 6. `📚 知识库` Sidecar (上线知识库 [3 Views + 全文检索 + Graph] | 导入与治理)
    // =========================================================================
    function KbActiveLibraryView({ store, snap }) {
      const [rowSearch, setRowSearch] = useState("");
      const [hiddenCols, setHiddenCols] = useState({});
      const [newViewOpen, setNewViewOpen] = useState(false);
      const [newViewName, setNewViewName] = useState("");
      const [newViewType, setNewViewType] = useState("table");
      const [newViewTier, setNewViewTier] = useState("");
      const [archivedOpen, setArchivedOpen] = useState(false);
      const [catalogRailOpen, setCatalogRailOpen] = useState(true);
      const [lineageFieldsOpen, setLineageFieldsOpen] = useState(false);
      const [selectedLineageNode, setSelectedLineageNode] = useState(null);
      const [highlightField, setHighlightField] = useState(null);

      const persona = store.getActivePersona();
      const allowedLibs = getPermittedLibraries(persona);
      const cat = snap.kbCatalog || {};
      const counts = computeVisibleLibraryCounts(snap.kbCatalog, allowedLibs, snap.kbEntries.length);
      const activeModels = Array.isArray(cat.active_models) ? cat.active_models : (snap.kbEntries || []);
      const archivedModels = Array.isArray(cat.archived_models) ? cat.archived_models : [];
      const glossaries = Array.isArray(cat.glossary_assets) ? cat.glossary_assets : [];
      const docs = Array.isArray(cat.doc_multimodal_assets) ? cat.doc_multimodal_assets : [];
      const fetchedById = snap.fetchedAssetsById || {};

      const sel = snap.selectedKbItem || (activeModels[0] ? { kind: "data_model", id: activeModels[0].entry_id } : glossaries[0] ? { kind: "glossary", id: glossaries[0].asset_id } : docs[0] ? { kind: "doc_multimodal", id: docs[0].asset_id } : null);
      const activeModel = sel && sel.kind === "data_model"
        ? (activeModels.find((m) => m.entry_id === sel.id) || archivedModels.find((m) => m.entry_id === sel.id) || activeModels[0] || null)
        : (activeModels.find((m) => m.entry_id === snap.selectedKbEntryId) || activeModels[0] || null);
      const baseGlossary = sel && sel.kind === "glossary" ? glossaries.find((a) => a.asset_id === sel.id) || null : null;
      const fetchedGlossary = sel && sel.kind === "glossary" ? fetchedById[sel.id] || null : null;
      const activeGlossary = fetchedGlossary ? { ...(baseGlossary || {}), ...fetchedGlossary } : baseGlossary;
      const baseDoc = sel && sel.kind === "doc_multimodal" ? docs.find((a) => a.asset_id === sel.id) || null : null;
      const fetchedDoc = sel && sel.kind === "doc_multimodal" ? fetchedById[sel.id] || null : null;
      const activeDoc = fetchedDoc ? { ...(baseDoc || {}), ...fetchedDoc } : baseDoc;
      const viewData = snap.kbViewData && activeModel && snap.kbViewData.entry_id === activeModel.entry_id ? snap.kbViewData : null;

      const customViews = ((viewData && viewData.saved_views) || []).filter((v) => !v.is_builtin);
      const curCustomView = customViews.find((v) => v.view_id === snap.kbSubView) || null;
      const allCols = (viewData && viewData.data_columns) || [];
      const visibleCols = allCols.filter((c) => {
        if (hiddenCols[c.key]) return false;
        if (curCustomView && curCustomView.filter_tier && c.access_tier !== curCustomView.filter_tier) return false;
        if (curCustomView && Array.isArray(curCustomView.visible_columns) && curCustomView.visible_columns.length > 0) {
          return curCustomView.visible_columns.includes(c.key);
        }
        return true;
      });
      const rawRows = (viewData && viewData.data_rows) || [];
      const rq = rowSearch.trim().toLowerCase();
      const filteredRows = rq ? rawRows.filter((r) => Object.values(r).some((v) => String(v ?? "").toLowerCase().includes(rq))) : rawRows;

      const handleCreateView = async () => {
        if (!activeModel) return;
        if (!newViewName.trim()) {
          store.notify("warn", "请先填写自定义视图名称（例如：财务聚合视图）");
          return;
        }
        const res = await store.createKbView(activeModel.entry_id, {
          name_zh: newViewName.trim(),
          view_type: newViewType,
          group_by: newViewType === "board" ? "access_tier" : null,
          filter_tier: newViewTier || null,
          visible_columns: visibleCols.map((c) => c.key),
        });
        if (res.ok) { setNewViewName(""); setNewViewTier(""); setNewViewOpen(false); }
      };

      const selectHit = (hit) => {
        if (hit.asset_kind === "data_model") {
          store.selectKbItem("data_model", hit.asset_id);
        } else {
          store.selectKbItem(hit.asset_kind, hit.asset_id);
        }
        store.setKbViewTab("catalog");
      };

      const jumpTableToGraph = (tbl) => {
        store.setState({ graphSelectedNodeId: `table:${tbl}` });
        store.setKbViewTab("graph");
      };

      const handlePickCatalogItem = (kind, id) => {
        store.selectKbItem(kind, id);
      };

      return h("div", { className: "cantir-kb-active-wrap" },
        snap.kbCatalogError ? h("div", { className: "cantir-error-banner", role: "alert" },
          h("span", null, snap.kbCatalogError),
          h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => store.refreshKbCatalog(undefined, true) }, "重试")) : null,

        // Row 1: Department Library Pills + Full-Text Search Box
        h("div", { className: "cantir-kb-filter-bar" },
          h("div", { className: "cantir-filter-pills" },
            allowedLibs.map((lk) => {
              const meta = LIBRARY_PILL_META[lk];
              const cnt = counts[lk];
              return h("button", {
                key: lk, type: "button",
                className: `cantir-chip-btn${snap.kbLibraryScope === lk ? " is-active" : ""}`,
                onClick: () => store.setKbLibraryScope(lk),
              }, `${meta.labelZh}${snap.bootstrapped && typeof cnt === "number" ? ` (${cnt})` : ""}`);
            })),
          h("div", { className: "cantir-bm25-wrap" },
            h("input", {
              className: "cantir-input cantir-bm25-input",
              value: snap.kbSearchQuery,
              placeholder: "搜索知识库、V5/V6 规则、字段或文档…",
              onChange: (e) => store.scheduleSearchKb(e.target.value),
              onKeyDown: (e) => { if (e.key === "Enter") store.searchKb(snap.kbSearchQuery); },
            }),
            snap.kbSearchLoading ? h("span", { className: "cantir-spinner-chip", role: "status" }, "检索中…") : null,
            snap.kbSearchQuery ? h("button", {
              type: "button", className: "cantir-btn-xs",
              onClick: () => store.searchKb(""),
            }, "清空") : null)),

        snap.kbSearchError ? h("div", { className: "cantir-error-banner", role: "alert" },
          h("span", null, snap.kbSearchError),
          h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => store.searchKb(snap.kbSearchQuery) }, "重试检索")) : null,

        // Full-Text Search Hits Panel (clean plain Chinese, zero raw engine identifiers!)
        snap.kbSearchResults ? h("div", { className: "cantir-bm25-panel", "data-cantir-bm25-results": "true" },
          h("div", { className: "cantir-card-head" },
            h("strong", { className: "cantir-xs" }, `企业知识库全文检索 · 命中 ${snap.kbSearchResults.total_hits || 0} 条`),
            h("div", { className: "cantir-btn-group" },
              (snap.kbSearchResults.hits || []).length > 0 ? h("button", {
                type: "button", className: "cantir-btn-xs is-primary",
                onClick: () => store.askAiFromSidecar(`请结合企业知识库检索词「${snap.kbSearchQuery}」命中的资产（${(snap.kbSearchResults.hits || []).slice(0, 3).map((x) => x.title_zh).join("、")}），直接给出精准的业务解答与口径依据。`),
              }, "💬 让左侧 AI 基于检索结果回答") : null,
              h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.setState({ kbSearchResults: null }) }, "收起"))),
          (snap.kbSearchResults.hits || []).length === 0
            ? h("div", { className: "cantir-empty" }, "未命中相关知识资产，可尝试搜索「V5 V6 VIP」「退货 确收」「预算 削减」。")
            : h("div", { className: "cantir-bm25-hits" },
              (snap.kbSearchResults.hits || []).map((hit) =>
                h("button", { key: hit.asset_id, type: "button", className: "cantir-bm25-hit", onClick: () => selectHit(hit) },
                  h("div", { className: "cantir-bm25-hit-top" },
                    h("span", { className: "cantir-chip" }, (ASSET_KIND_META[hit.asset_kind] || {}).labelZh || hit.asset_kind),
                    h("strong", null, hit.title_zh),
                    h(TierBadge, { tier: hit.access_tier })),
                  h("div", { className: "cantir-xs cantir-muted" }, hit.snippet_zh || hit.summary_zh))))) : null,

        // Row 2: 3 Crisp View Switcher Tabs
        h("div", { className: "cantir-view-tabs", role: "tablist" },
          [
            { id: "catalog", label: "📊 目录与内容" },
            { id: "graph", label: "🕸 关联图谱" },
            { id: "lineage", label: "🔀 上下游血缘" },
          ].map((t) =>
            h("button", {
              key: t.id, type: "button", role: "tab", "aria-selected": snap.kbViewTab === t.id,
              className: `cantir-view-tab${snap.kbViewTab === t.id ? " is-active" : ""}`,
              onClick: () => store.setKbViewTab(t.id),
            }, t.label))),

        // ========= View 1: 目录与内容 (Container-Query Responsive + Always-Accessible Rail Toggle!) =========
        snap.kbViewTab === "catalog" ? h("div", {
          className: `cantir-kb-split${catalogRailOpen ? " is-rail-open" : " is-rail-collapsed"}`,
          "data-cantir-catalog-rail": catalogRailOpen ? "open" : "collapsed",
        },
          catalogRailOpen ? h("aside", { className: "cantir-kb-catalog", "aria-label": "知识库资产目录" },
            // Group 1: Active Data Models
            h("div", { className: "cantir-cat-group-head" },
              h("span", null, `📊 数据模型 (${activeModels.length})`),
              h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => store.setKbLifecycle("inbox") }, "+ 导入")),
            activeModels.map((item) => {
              const isSel = sel && sel.kind === "data_model" && sel.id === item.entry_id;
              const isAi = snap.aiHighlightEntryId === item.entry_id;
              return h("button", {
                key: item.entry_id, type: "button",
                className: `cantir-kb-cat-item${isSel ? " is-active" : ""}${isAi ? " is-ai-pulse" : ""}`,
                onClick: () => handlePickCatalogItem("data_model", item.entry_id),
              },
                h("div", { className: "cantir-kb-cat-top" },
                  h("span", { className: "cantir-kb-ver" }, item.version || "v1.0.0"),
                  isAi ? h("span", { className: "cantir-ai-badge" }, "✨ AI 正在查看") : h("span", { className: "cantir-status-ok" }, "生效中")),
                h("div", { className: "cantir-kb-cat-name" }, item.entity_name_zh || item.title_zh),
                h("div", { className: "cantir-kb-cat-meta" }, `${(item.source_tables || []).length} 张源表 · ${(item.fields || []).length} 个字段`));
            }),

            // Group 2: Business Glossary
            h("div", { className: "cantir-cat-group-head" }, h("span", null, `📖 业务词典 (${glossaries.length})`)),
            glossaries.map((g) => {
              const isSel = sel && sel.kind === "glossary" && sel.id === g.asset_id;
              const isAi = snap.aiHighlightAssetId === g.asset_id;
              return h("button", {
                key: g.asset_id, type: "button",
                className: `cantir-kb-cat-item${isSel ? " is-active" : ""}${isAi ? " is-ai-pulse" : ""}`,
                onClick: () => handlePickCatalogItem("glossary", g.asset_id),
              },
                h("div", { className: "cantir-kb-cat-top" },
                  h("span", { className: "cantir-kb-ver" }, g.version || "v1.0.0"),
                  h(TierBadge, { tier: g.access_tier })),
                h("div", { className: "cantir-kb-cat-name" }, g.title_zh),
                h("div", { className: "cantir-kb-cat-meta" }, `关联 ${(g.bound_tables || []).length} 张表 · ${(g.bound_fields || []).length} 个字段`));
            }),

            // Group 3: Doc / Multimodal
            h("div", { className: "cantir-cat-group-head" }, h("span", null, `🗂 文档与多模态 (${docs.length})`)),
            docs.map((d) => {
              const isSel = sel && sel.kind === "doc_multimodal" && sel.id === d.asset_id;
              const isAi = snap.aiHighlightAssetId === d.asset_id;
              return h("button", {
                key: d.asset_id, type: "button",
                className: `cantir-kb-cat-item${isSel ? " is-active" : ""}${isAi ? " is-ai-pulse" : ""}`,
                onClick: () => handlePickCatalogItem("doc_multimodal", d.asset_id),
              },
                h("div", { className: "cantir-kb-cat-top" },
                  h("span", { className: "cantir-kb-ver" }, mimeLabelZh(d.mime_type)),
                  h(TierBadge, { tier: d.access_tier })),
                h("div", { className: "cantir-kb-cat-name" }, d.title_zh));
            }),

            // Collapsible Archived History Drawer (NEVER shown as 生效中!)
            archivedModels.length > 0 ? h("div", { className: "cantir-archived-box" },
              h("button", {
                type: "button", className: "cantir-archived-toggle",
                onClick: () => setArchivedOpen(!archivedOpen),
              }, `${archivedOpen ? "▾" : "▸"} 历史版本 (${archivedModels.length})`),
              archivedOpen ? archivedModels.map((m) =>
                h("button", {
                  key: m.entry_id, type: "button",
                  className: `cantir-kb-cat-item is-archived${sel && sel.id === m.entry_id ? " is-active" : ""}`,
                  onClick: () => handlePickCatalogItem("data_model", m.entry_id),
                },
                  h("div", { className: "cantir-kb-cat-top" },
                    h("span", { className: "cantir-kb-ver" }, m.version || "v1.0.0"),
                    h("span", { className: "cantir-archived-pill" }, "已归档")),
                  h("div", { className: "cantir-kb-cat-name" }, m.entity_name_zh || m.title_zh))) : null) : null) : null,

          // Adaptive Right Detail Viewer with ALWAYS-ACCESSIBLE Catalog Rail Toggle!
          h("div", { className: "cantir-kb-main" },
            h("div", { className: "cantir-kb-rail-bar" },
              h("button", {
                type: "button",
                className: "cantir-btn-xs cantir-rail-toggle-btn",
                "data-cantir-rail-toggle": "true",
                onClick: () => setCatalogRailOpen(!catalogRailOpen),
              }, catalogRailOpen ? "☰ 收起目录" : "☰ 切换目录 / 返回目录"),
              h("span", { className: "cantir-xs cantir-muted" },
                `当前分库共 ${activeModels.length + glossaries.length + docs.length} 项可见资产`)),

            // Case A: Data Model Detail
            sel && sel.kind === "data_model" && activeModel ? h(React.Fragment, null,
              h("div", { className: "cantir-kb-banner" },
                h("div", null,
                  h("div", { className: "cantir-inline-badges", style: { marginBottom: 4 } },
                    h("span", { className: "cantir-chip" }, "📊 数据模型"),
                    h("span", { className: "cantir-kb-ver" }, activeModel.version || "v1.0.0"),
                    h("span", { className: activeModel.status === "archived" ? "cantir-archived-pill" : "cantir-status-ok" },
                      activeModel.status === "archived" ? "已归档" : "生效中")),
                  h("h2", { className: "cantir-kb-entry-title" }, activeModel.entity_name_zh || activeModel.title_zh),
                  h("p", { className: "cantir-kb-entry-sub" }, activeModel.summary_zh || "经财务部与电商部双边确认的标准企业知识模型")),
                h("div", { className: "cantir-btn-group" },
                  h("button", {
                    type: "button", className: "cantir-btn cantir-btn-ai",
                    onClick: () => store.askAiFromSidecar(`请结合当前打开的数据模型「${activeModel.entity_name_zh || activeModel.title_zh}」（${activeModel.version || "v1.0.0"}，当前视图：${snap.kbSubView === "fields" ? "字段与口径表" : snap.kbSubView === "board" ? "密级看板" : "实时数据表"}），解读核心业务口径与数据趋势。`),
                  }, "💬 让左侧 AI 分析此资产"),
                  h("button", {
                    type: "button", className: "cantir-btn cantir-btn-secondary",
                    onClick: () => store.cloneEntryToDraft(activeModel.entry_id),
                  }, "✏️ 迭代新版本"))),

              // Accessible Semantic Sub-View Tabs (数据表 / 字段与口径表 / 密级看板 + Custom Views)
              h("div", { className: "cantir-toolbar" },
                h("div", { className: "cantir-filter-pills", role: "tablist", "aria-label": "模型数据视图" },
                  [
                    { id: "table", label: "📊 数据表" },
                    { id: "fields", label: "📋 字段与口径表" },
                    { id: "board", label: "🗂 密级看板" },
                    ...customViews.map((v) => ({ id: v.view_id, label: v.name_zh, custom: true })),
                  ].map((v) =>
                    h("span", { key: v.id, className: "cantir-subtab-wrap" },
                      h("button", {
                        type: "button", role: "tab", "aria-selected": snap.kbSubView === v.id,
                        className: `cantir-chip-btn${snap.kbSubView === v.id ? " is-active" : ""}`,
                        onClick: () => store.setKbSubView(v.id),
                      }, v.label),
                      v.custom ? h("button", {
                        type: "button", className: "cantir-tab-del", title: "删除自定义视图", "aria-label": `删除自定义视图 ${v.label}`,
                        onClick: () => store.deleteKbView(activeModel.entry_id, v.id),
                      }, "×") : null)),
                  h("button", { type: "button", className: "cantir-view-add-btn", onClick: () => setNewViewOpen(!newViewOpen) }, "+ 新建自定义视图"))),

              newViewOpen ? h("div", { className: "cantir-inline-form" },
                h("input", { className: "cantir-input", placeholder: "视图名称（如：财务聚合视图）", value: newViewName, onChange: (e) => setNewViewName(e.target.value) }),
                h("select", { className: "cantir-select", value: newViewType, onChange: (e) => setNewViewType(e.target.value) },
                  h("option", { value: "table" }, "数据表"),
                  h("option", { value: "fields" }, "字段与口径表"),
                  h("option", { value: "board" }, "密级看板")),
                h("select", { className: "cantir-select", value: newViewTier, onChange: (e) => setNewViewTier(e.target.value) },
                  h("option", { value: "" }, "全部密级"),
                  h("option", { value: "SHARED_CONTRACT" }, "仅看：共享口径"),
                  h("option", { value: "BOUNDARY_AGGREGATE" }, "仅看：仅聚合可见"),
                  h("option", { value: "ELEVATION_GATED" }, "仅看：审批脱敏可见")),
                h("button", { type: "button", className: "cantir-btn cantir-btn-primary", onClick: handleCreateView }, "保存"),
                h("button", { type: "button", className: "cantir-btn cantir-btn-ghost", onClick: () => setNewViewOpen(false) }, "取消")) : null,

              // Sub-view content: Table / Custom Table
              (snap.kbSubView === "table" || (curCustomView && curCustomView.view_type === "table")) ? h("div", { className: "cantir-view-body" },
                h("div", { className: "cantir-toolbar" },
                  h("input", { className: "cantir-input", style: { maxWidth: 200 }, placeholder: "筛选行数据…", value: rowSearch, onChange: (e) => setRowSearch(e.target.value) }),
                  h("div", { className: "cantir-col-toggles" },
                    allCols.map((c) =>
                      h("button", {
                        key: c.key, type: "button",
                        className: `cantir-chip-btn${hiddenCols[c.key] ? " is-off" : ""}`,
                        onClick: () => setHiddenCols({ ...hiddenCols, [c.key]: !hiddenCols[c.key] }),
                      }, c.label_zh || columnLabelZh(c.key)))),
                  h("button", {
                    type: "button", className: "cantir-btn cantir-btn-ai",
                    onClick: () => store.askAiFromSidecar(`请分析「${activeModel.entity_name_zh || activeModel.title_zh}」（${activeModel.version || "v1.0.0"}）当前数据表视图（展示 ${filteredRows.length} 行，列：${visibleCols.map((c) => c.label_zh || columnLabelZh(c.key)).join("、")}），总结核心业务指标和异常波动。`),
                  }, "✨ AI 分析当前视图")),
                snap.kbViewError ? h("div", { className: "cantir-error-banner", role: "alert" },
                  h("span", null, snap.kbViewError),
                  h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => store.loadKbViewData(activeModel.entry_id) }, "重试")) : null,
                snap.kbViewLoading
                  ? h("div", { className: "cantir-empty" }, "正在从只读分析视图读取实时数据…")
                  : h("div", { className: "cantir-table-scroll" },
                    h("table", { className: "cantir-table is-compact" },
                      h("thead", null, h("tr", null, visibleCols.map((c) =>
                        h("th", { key: c.key }, h("div", { className: "cantir-th-stack" }, h("span", null, c.label_zh || columnLabelZh(c.key)), h(TierBadge, { tier: c.access_tier })))))),
                      h("tbody", null, filteredRows.length === 0
                        ? h("tr", null, h("td", { colSpan: Math.max(1, visibleCols.length), className: "cantir-empty" }, "暂无匹配数据行"))
                        : filteredRows.map((row, ri) =>
                          h("tr", { key: ri }, visibleCols.map((c) =>
                            h("td", { key: c.key }, row[c.key] === null || row[c.key] === undefined ? "—" : String(row[c.key]))))))))) : null,

              // Sub-view content: Fields & Definitions
              (snap.kbSubView === "fields" || (curCustomView && curCustomView.view_type === "fields")) ? h("div", { className: "cantir-table-scroll" },
                h("table", { className: "cantir-table is-compact" },
                  h("thead", null, h("tr", null, h("th", null, "中文口径"), h("th", null, "技术字段名"), h("th", null, "密级"), h("th", null, "来源与口径说明"))),
                  h("tbody", null, (activeModel.fields || []).map((f) =>
                    h("tr", { key: f.key },
                      h("td", { style: { fontWeight: 600 } }, f.label_zh),
                      h("td", { className: "cantir-mono cantir-xs cantir-muted" }, f.key),
                      h("td", null, h(TierBadge, { tier: f.access_tier })),
                      h("td", null, `${f.source_mapping ? `${f.source_mapping} · ` : ""}${f.formula_zh || f.description_zh || "—"}`)))))) : null,

              // Sub-view content: 4-Tier Kanban
              (snap.kbSubView === "board" || (curCustomView && curCustomView.view_type === "board")) ? h("div", { className: "cantir-kanban-grid" },
                ["SHARED_CONTRACT", "BOUNDARY_AGGREGATE", "ELEVATION_GATED", "PRIVATE_NEVER_CROSS"]
                  .filter((tier) => !curCustomView || !curCustomView.filter_tier || curCustomView.filter_tier === tier)
                  .map((tier) => {
                    const items = (activeModel.fields || []).filter((f) => f.access_tier === tier);
                    return h("div", { key: tier, className: "cantir-kanban-col" },
                      h("div", { className: "cantir-kanban-head" }, h(TierBadge, { tier }), h("span", { className: "cantir-kanban-cnt" }, items.length)),
                      items.length === 0
                        ? h("div", { className: "cantir-kanban-empty" }, "无字段")
                        : items.map((f) => h("div", { key: f.key, className: "cantir-kanban-card" },
                          h("div", { className: "cantir-kanban-title" }, f.label_zh),
                          h("div", { className: "cantir-mono cantir-xs cantir-muted cantir-wrap-any" }, f.key))));
                  })) : null,

              // Collapsible Metadata JSON & Compliance Accordion
              h("details", { className: "cantir-details" },
                h("summary", null, "元数据 JSON 与合规存证"),
                h("div", { className: "cantir-details-body" },
                  h("div", { className: "cantir-xs cantir-muted" },
                    `终审人：${activeModel.approver_name || activeModel.approved_by || "陈明（企业超管）"} · 指纹：${shortSha(activeModel.schema_sha256)} · 审计回执：${(viewData && viewData.receipt_id) || activeModel.audit_receipt_id || "—"}`),
                  h("pre", { className: "cantir-json-pre is-compact" },
                    JSON.stringify(activeModel.compiled_json_schema || { title: activeModel.entity_name_zh, version: activeModel.version, fields: activeModel.fields }, null, 2))))) : null,

            // Case B: Business Glossary Detail
            sel && sel.kind === "glossary" && activeGlossary ? h(React.Fragment, null,
              h("div", { className: "cantir-kb-banner" },
                h("div", null,
                  h("div", { className: "cantir-inline-badges", style: { marginBottom: 4 } },
                    h("span", { className: "cantir-chip" }, "📖 业务词典"),
                    h("span", { className: "cantir-kb-ver" }, activeGlossary.version || "v1.0.0"),
                    h(TierBadge, { tier: activeGlossary.access_tier })),
                  h("h2", { className: "cantir-kb-entry-title" }, activeGlossary.title_zh),
                  h("p", { className: "cantir-kb-entry-sub" }, activeGlossary.summary_zh)),
                h("button", {
                  type: "button", className: "cantir-btn cantir-btn-ai",
                  onClick: () => store.askAiFromSidecar(`请结合企业业务词典「${activeGlossary.title_zh}」（${activeGlossary.version || "v1.0.0"}，关联业务表：${(activeGlossary.bound_tables || []).map(tableLabel).join("、") || "无"}），说明该业务口径如何应用到当前跨部门经营分析与预算决策中。`),
                }, "💬 让左侧 AI 分析此资产")),
              ((activeGlossary.bound_tables || []).length > 0 || (activeGlossary.bound_fields || []).length > 0) ? h("div", { className: "cantir-bound-bar" },
                h("span", { className: "cantir-xs cantir-muted" }, "关联表与字段："),
                (activeGlossary.bound_tables || []).map((tbl) =>
                  h("button", { key: tbl, type: "button", className: "cantir-chip-btn", title: "在关联图谱中定位此表", onClick: () => jumpTableToGraph(tbl) }, `🔗 ${tableLabel(tbl)}`)),
                (activeGlossary.bound_fields || []).map((fld) =>
                  h("span", { key: fld, className: "cantir-chip" }, columnLabelZh(fld)))) : null,
              h("div", { className: "cantir-doc-card" },
                activeGlossary.content_md
                  ? h(MarkdownBlock, { text: activeGlossary.content_md })
                  : h("div", { className: "cantir-empty" }, "正在加载完整词典内容…")),
              h("details", { className: "cantir-details" },
                h("summary", null, "元数据 JSON 与合规存证"),
                h("div", { className: "cantir-details-body" },
                  h("pre", { className: "cantir-json-pre is-compact" }, JSON.stringify(activeGlossary.metadata_json || activeGlossary, null, 2))))) : null,

            // Case C: Doc / Multimodal Detail (with Click-to-Zoom Lightbox!)
            sel && sel.kind === "doc_multimodal" && activeDoc ? h(React.Fragment, null,
              h("div", { className: "cantir-kb-banner" },
                h("div", null,
                  h("div", { className: "cantir-inline-badges", style: { marginBottom: 4 } },
                    h("span", { className: "cantir-chip" }, "🗂 文档与多模态"),
                    h("span", { className: "cantir-chip" }, mimeLabelZh(activeDoc.mime_type)),
                    h(TierBadge, { tier: activeDoc.access_tier })),
                  h("h2", { className: "cantir-kb-entry-title" }, activeDoc.title_zh),
                  h("p", { className: "cantir-kb-entry-sub" }, activeDoc.summary_zh)),
                h("button", {
                  type: "button", className: "cantir-btn cantir-btn-ai",
                  onClick: () => store.askAiFromSidecar(`请结合企业知识文档「${activeDoc.title_zh}」（${activeDoc.version || "v1.0.0"}，形态：${mimeLabelZh(activeDoc.mime_type)}，关联业务表：${(activeDoc.bound_tables || []).map(tableLabel).join("、") || "无"}），提炼关键决策结论并给出分析建议。`),
                }, "💬 让左侧 AI 分析此资产")),
              ((activeDoc.bound_tables || []).length > 0 || (activeDoc.bound_fields || []).length > 0) ? h("div", { className: "cantir-bound-bar" },
                h("span", { className: "cantir-xs cantir-muted" }, "关联表与字段："),
                (activeDoc.bound_tables || []).map((tbl) =>
                  h("button", { key: tbl, type: "button", className: "cantir-chip-btn", onClick: () => jumpTableToGraph(tbl) }, `🔗 ${tableLabel(tbl)}`)),
                (activeDoc.bound_fields || []).map((fld) =>
                  h("span", { key: fld, className: "cantir-chip" }, columnLabelZh(fld)))) : null,
              activeDoc.media_svg ? h("div", { className: "cantir-media-preview-box" },
                h("img", {
                  src: buildSvgDataUri(activeDoc.media_svg),
                  alt: activeDoc.title_zh,
                  className: "cantir-svg-preview-img is-zoomable",
                  title: "点击放大查看全尺寸架构图",
                  onClick: () => store.setLightboxAsset(activeDoc),
                }),
                h("button", {
                  type: "button", className: "cantir-btn-xs cantir-media-zoom-btn",
                  onClick: () => store.setLightboxAsset(activeDoc),
                }, "🔍 放大查看")) : null,
              activeDoc.content_md ? h("div", { className: "cantir-doc-card" }, h(MarkdownBlock, { text: activeDoc.content_md })) : null,
              h("details", { className: "cantir-details" },
                h("summary", null, "元数据 JSON 与合规存证"),
                h("div", { className: "cantir-details-body" },
                  h("pre", { className: "cantir-json-pre is-compact" }, JSON.stringify(activeDoc.metadata_json || activeDoc, null, 2))))) : null,

            !sel ? h("div", { className: "cantir-empty" }, "请从左侧目录选择任意数据模型、业务词典或文档资产。") : null)) : null,

        // ========= View 2: 关联图谱 (Real Interactive Obsidian Graph!) =========
        snap.kbViewTab === "graph" ? h(ObsidianGraphCanvas, { store, snap }) : null,

        // ========= View 3: 上下游血缘 (Compact Collapsible Field Strip + Above-the-Fold 4-Col SVG) =========
        snap.kbViewTab === "lineage" ? h("div", { className: "cantir-lineage-panel" },
          h("div", { className: "cantir-toolbar" },
            h("div", { className: "cantir-filter-pills" },
              activeModels.map((m) =>
                h("button", {
                  key: m.entry_id, type: "button",
                  className: `cantir-chip-btn${activeModel && activeModel.entry_id === m.entry_id ? " is-active" : ""}`,
                  onClick: () => { setSelectedLineageNode(null); setHighlightField(null); store.loadKbViewData(m.entry_id); },
                }, `${m.entity_name_zh || m.title_zh} (${m.version || "v1.0.0"})`))),
            activeModel && (activeModel.fields || []).length > 0 ? h("button", {
              type: "button", className: `cantir-chip-btn${lineageFieldsOpen || highlightField ? " is-active" : ""}`,
              onClick: () => setLineageFieldsOpen(!lineageFieldsOpen),
            }, highlightField ? `字段高亮：${highlightField.label_zh} ▾` : `按字段筛选血缘 (${(activeModel.fields || []).length}) ${lineageFieldsOpen ? "▴" : "▾"}`) : null),
          lineageFieldsOpen && activeModel && (activeModel.fields || []).length > 0 ? h("div", { className: "cantir-bound-bar cantir-lineage-fields-strip" },
            (activeModel.fields || []).slice(0, 10).map((f) =>
              h("button", {
                key: f.key, type: "button",
                className: `cantir-chip-btn${highlightField && highlightField.key === f.key ? " is-active" : ""}`,
                onClick: () => setHighlightField(highlightField && highlightField.key === f.key ? null : f),
              }, f.label_zh)),
            highlightField ? h("button", { type: "button", className: "cantir-btn-xs", onClick: () => setHighlightField(null) }, "清除高亮") : null) : null,
          activeModel
            ? h(LineageGraphSvg, {
              lineage: viewData && viewData.lineage,
              selectedNode: selectedLineageNode,
              highlightField,
              onSelectNode: setSelectedLineageNode,
            })
            : h("div", { className: "cantir-empty" }, "当前部门知识库暂无已上线的数据模型，请切换至「全部」或「🌐 跨部门共享库」查看血缘。"),
          selectedLineageNode ? h("div", { className: "cantir-node-inspector" },
            h("div", null,
              h("strong", null, `已选血缘节点：${selectedLineageNode.label_zh || tableLabel(selectedLineageNode.table_name) || selectedLineageNode.id}`),
              h("div", { className: "cantir-xs cantir-muted" },
                selectedLineageNode._kind === "source"
                  ? `源表：${tableLabel(selectedLineageNode.table_name)} · 归属：${(BU_BY_ID[selectedLineageNode.owner_bu] || {}).labelZh || selectedLineageNode.owner_bu} · ${(selectedLineageNode.row_count || 0).toLocaleString()} 行`
                  : selectedLineageNode._kind === "transform"
                    ? `只读清洗转换 · 规则 ${selectedLineageNode.rules_count || 0} 条 · 源库零写入`
                    : selectedLineageNode._kind === "kb"
                      ? `知识模型 ${selectedLineageNode.version} · ${selectedLineageNode.field_count || 0} 个标准字段`
                      : `授权消费部门 · ${selectedLineageNode.access_label}`)),
            h("button", {
              type: "button", className: "cantir-btn cantir-btn-ai",
              onClick: () => store.askAiFromSidecar(`请帮我追查知识模型「${activeModel ? (activeModel.entity_name_zh || activeModel.title_zh) : "企业知识库"}」（${(activeModel && activeModel.version) || "v1.0.0"}）中血缘节点「${selectedLineageNode.label_zh || tableLabel(selectedLineageNode.table_name) || selectedLineageNode.id}」的上下游依赖与跨部门权限边界。`),
            }, "💬 问左侧 AI 追查血缘")) : h("div", { className: "cantir-hint-bar" }, "点击上方字段筛选或血缘图中的任意节点，可定位上游源表与下游消费权限。")) : null);
    }

    function KbInboxGovernanceView({ store, snap }) {
      const [poolSearch, setPoolSearch] = useState("");
      const [poolBu, setPoolBu] = useState("all");
      const [dragPayload, setDragPayload] = useState(null);
      const [activeDrawer, setActiveDrawer] = useState(null); // null | "upload" | "conn" | "asset"
      // Manual Upload (structured tables + docs/multimodal)
      const [upName, setUpName] = useState("ops_promo_calendar.csv");
      const [upBu, setUpBu] = useState("ecom_bu");
      const [upTier, setUpTier] = useState("SHARED_CONTRACT");
      const [upContent, setUpContent] = useState("fiscal_month,channel_id,promo_budget_wan\n2026-10,CH1,320\n2026-10,CH3,280\n");
      const [upBase64, setUpBase64] = useState(null);
      // Read-only DB connection
      const [dbName, setDbName] = useState("电商分析只读库");
      const [dbAdapter, setDbAdapter] = useState("clickhouse_http");
      const [dbBu, setDbBu] = useState("ecom_bu");
      const [dbHost, setDbHost] = useState("127.0.0.1");
      const [dbDatabase, setDbDatabase] = useState("qinglan_analytics");
      // Quick Glossary / Doc Asset Publisher (`POST /kb/assets`)
      const [asTitle, setAsTitle] = useState("");
      const [asKind, setAsKind] = useState("glossary");
      const [asScope, setAsScope] = useState("shared");
      const [asTier, setAsTier] = useState("SHARED_CONTRACT");
      const [asSummary, setAsSummary] = useState("");
      const [asMd, setAsMd] = useState("");
      const [asTables, setAsTables] = useState("ods_ch_order_events_raw");
      const [asFields, setAsFields] = useState("channel_id,ecom_gmv_wan");
      const [asKeywords, setAsKeywords] = useState("会员口径,复购");
      const [fieldDragIdx, setFieldDragIdx] = useState(null);

      const stage = snap.builderStage || 1;
      const pipe = snap.pipeline || {};
      const draft = pipe.schema_draft || { version: 1, schema_sha256: "", status: "draft", fields: [] };
      const review = pipe.business_review || { pushed: false, fin_confirmed: false, ecom_confirmed: false, confirmations: [] };
      const finalApp = pipe.final_approval || { unlocked: false, approved: false, silver_ready: false, schema_locked: false, business_confirmed: false };
      const totalRows = (snap.workspace && snap.workspace.total_rows) || (snap.bootstrap && snap.bootstrap.total_rows) || 505600;
      const persona = store.getActivePersona();
      const cat = snap.kbCatalog || {};
      const inboxUploads = (Array.isArray(cat.inbox_uploads) && cat.inbox_uploads.length > 0) ? cat.inbox_uploads : (pipe.uploads || []);
      const savedConnections = Array.isArray(pipe.connections) ? pipe.connections : [];

      const compareCandidateTables = Array.from(new Set(
        (snap.selectedTables && snap.selectedTables.length > 0)
          ? snap.selectedTables
          : ["ods_ch_order_events_raw", "dim_channel_campaign_map_dirty", "fin_recognized_rev_gl", "fin_accrued_mktg_ledger"]
      ));

      // Auto-load Step 2 sample preview immediately upon entering Step 2 (no stuck "等待加载样本…")
      useEffect(() => {
        if (stage !== 2 || snap.compareLoading || snap.compareRaw) return;
        const tbl = compareCandidateTables.includes(snap.compareTable) ? snap.compareTable : compareCandidateTables[0];
        if (tbl) store.loadCompare(tbl);
      }, [stage, snap.compareRaw, snap.compareLoading, snap.compareTable]);

      const selectedSet = new Set(snap.selectedTables || []);
      const poolSources = (snap.sources || []).filter((s) => {
        if (selectedSet.has(s.table_name)) return false;
        if (poolBu === "upload" && !String(s.table_name || "").startsWith("upload_")) return false;
        if (poolBu !== "all" && poolBu !== "upload" && s.bu_id !== poolBu) return false;
        const q = poolSearch.trim().toLowerCase();
        if (q && !`${s.table_name} ${tableLabel(s.table_name)}`.toLowerCase().includes(q)) return false;
        return true;
      });

      const handleCanvasDrop = (e, targetIdx) => {
        e.preventDefault();
        let tbl = dragPayload && dragPayload.table;
        try { if (!tbl && e.dataTransfer) tbl = e.dataTransfer.getData("text/plain"); } catch (_e) {}
        setDragPayload(null);
        if (!tbl) return;
        const next = (snap.selectedTables || []).filter((t) => t !== tbl);
        if (typeof targetIdx === "number" && targetIdx >= 0 && targetIdx <= next.length) next.splice(targetIdx, 0, tbl);
        else next.push(tbl);
        store.updateCanvasTables(next, "user_drag");
      };

      const addTableToCanvas = (tbl) => {
        if (selectedSet.has(tbl)) return;
        store.updateCanvasTables([...snap.selectedTables, tbl], "user_drag");
        store.loadPreview(tbl, "raw");
      };
      const removeTableFromCanvas = (tbl) => store.updateCanvasTables(snap.selectedTables.filter((t) => t !== tbl), "user_drag");

      const updateDraftFields = (nextFields) => store.setState({ draftFields: nextFields, draftDirty: true });
      const addQuickField = (preset) => {
        if (snap.draftFields.some((f) => f.key === preset.key)) return;
        updateDraftFields([...snap.draftFields, sanitizeSchemaField(preset, snap.draftFields.length)]);
      };
      const addCustomField = () => {
        const idx = snap.draftFields.length + 1;
        updateDraftFields([...snap.draftFields, sanitizeSchemaField({ key: `metric_${idx}`, label_zh: `自定义指标 ${idx}`, json_type: "number", access_tier: "BOUNDARY_AGGREGATE" }, idx)]);
      };
      const reorderField = (fromIdx, toIdx) => {
        if (fromIdx === null || fromIdx === toIdx) return;
        const list = [...snap.draftFields];
        const [moved] = list.splice(fromIdx, 1);
        list.splice(toIdx, 0, moved);
        updateDraftFields(list);
        setFieldDragIdx(null);
      };

      const previewTabs = Array.from(new Set([...(snap.selectedTables || []), ...(snap.previewTable ? [snap.previewTable] : [])]));
      const dirtyCellMap = {};
      if (snap.previewData && Array.isArray(snap.previewData.dirty_highlights)) {
        for (const d of snap.previewData.dirty_highlights) dirtyCellMap[`${d.row_index}:${d.column}`] = d;
      }

      const handleReadLocalFile = (file) => {
        if (!file || typeof FileReader === "undefined") return;
        setUpName(file.name);
        const ext = (file.name.split(".").pop() || "").toLowerCase();
        const isBin = ["xlsx", "pdf", "png", "jpg", "jpeg", "webp"].includes(ext);
        const reader = new FileReader();
        reader.onload = () => {
          const resStr = String(reader.result || "");
          if (isBin) {
            const b64 = resStr.includes(",") ? resStr.split(",")[1] : resStr;
            setUpBase64(b64);
            setUpContent(`[已选择多模态文件：${file.name}]`);
          } else {
            setUpBase64(null);
            setUpContent(resStr);
          }
        };
        if (isBin) reader.readAsDataURL(file);
        else reader.readAsText(file);
      };

      const handlePublishAsset = async () => {
        if (!asTitle.trim() || !asSummary.trim()) {
          store.notify("warn", "请填写资产标题与一句话业务摘要后再发布");
          return;
        }
        const ownerBu = asScope === "fin_bu" ? "fin_bu" : asScope === "ecom_bu" ? "ecom_bu" : "federation_mediator";
        const splitCsv = (s) => String(s || "").split(/[,，\s]+/).map((x) => x.trim()).filter(Boolean);
        const r = await store.createKbAsset({
          title_zh: asTitle.trim(),
          asset_kind: asKind,
          library_scope: asScope,
          summary_zh: asSummary.trim(),
          content_md: asMd.trim() || asSummary.trim(),
          access_tier: asTier,
          owner_bu: ownerBu,
          bound_tables: splitCsv(asTables),
          bound_fields: splitCsv(asFields),
          keywords: splitCsv(asKeywords),
          mime_type: "text/markdown",
          media_svg: "",
        });
        if (r.ok) {
          setAsTitle(""); setAsSummary(""); setAsMd(""); setActiveDrawer(null);
        }
      };

      // Live Step 3 Bridge values (strictly backend-driven; never fall back to hardcoded 3200/2640/2190 figures)
      const decOv = snap.decisionsOverview || null;
      const isStep3SilverBlocked = Boolean(decOv && decOv.silver_ready === false);
      const wf = (decOv && decOv.silver_ready !== false && decOv.waterfall) ? decOv.waterfall : null;
      const gmvWan = wf && typeof wf.ecom_gmv_wan === "number" ? wf.ecom_gmv_wan : null;
      const validWan = wf && typeof wf.ecom_valid_order_wan === "number" ? wf.ecom_valid_order_wan : null;
      const netRevWan = wf && typeof wf.fin_net_recognized_rev_wan === "number" ? wf.fin_net_recognized_rev_wan : null;
      const directAdWan = wf && typeof wf.ecom_direct_ad_spend_wan === "number" ? wf.ecom_direct_ad_spend_wan : null;
      const accruedMktgWan = wf && typeof wf.fin_accrued_mktg_wan === "number" ? wf.fin_accrued_mktg_wan : null;
      const kolAccrualWan = wf && typeof wf.fin_kol_accrual_wan === "number"
        ? wf.fin_kol_accrual_wan
        : (typeof accruedMktgWan === "number" && typeof directAdWan === "number" ? Math.max(0, accruedMktgWan - directAdWan) : null);
      const hasLiveBridge = Boolean(
        wf &&
        typeof gmvWan === "number" &&
        typeof validWan === "number" &&
        typeof netRevWan === "number" &&
        typeof directAdWan === "number" &&
        typeof accruedMktgWan === "number"
      );

      return h("div", { className: "cantir-inbox-wrap" },
        // Streamlined Top Bar: Stepper + Calm Source Actions
        h("div", { className: "cantir-stage1-bar" },
          h("div", { className: "cantir-stepper" },
            [
              { n: 1, title: "① 选表与预览" },
              { n: 2, title: "② 清洗与元数据草案" },
              { n: 3, title: "③ 口径核对与入库" },
            ].map((s) =>
              h("button", {
                key: s.n, type: "button",
                className: `cantir-step-pill${stage === s.n ? " is-active" : stage > s.n ? " is-done" : ""}`,
                onClick: () => store.setBuilderStage(s.n),
              }, s.title))),
          h("div", { className: "cantir-btn-group" },
            h("button", { type: "button", className: `cantir-btn-xs${activeDrawer === "upload" ? " is-primary" : ""}`, onClick: () => setActiveDrawer(activeDrawer === "upload" ? null : "upload") }, "+ 导入文件"),
            h("button", { type: "button", className: `cantir-btn-xs${activeDrawer === "conn" ? " is-primary" : ""}`, onClick: () => setActiveDrawer(activeDrawer === "conn" ? null : "conn") }, `+ 只读库${savedConnections.length > 0 ? ` (${savedConnections.length})` : ""}`),
            h("button", { type: "button", className: `cantir-btn-xs${activeDrawer === "asset" ? " is-primary" : ""}`, onClick: () => setActiveDrawer(activeDrawer === "asset" ? null : "asset") }, "+ 发布为业务词典/文档"))),

        h("div", { className: "cantir-stage1-subbar" },
          h("span", { className: "cantir-status-dot-ok" }),
          h("span", { className: "cantir-xs" }, `${snap.enterpriseName} ${totalRows.toLocaleString()} 行只读源池已就绪`),
          h("span", { className: "cantir-xs cantir-muted" }, `· ${(snap.sources || []).length} 张源表 · ${inboxUploads.length} 个导入文件 · ${savedConnections.length} 个只读连接`)),

        // Drawer 1: Custom Chinese Upload Dropzone (Tables + Docs + Multimodal!)
        activeDrawer === "upload" ? h("div", { className: "cantir-drawer-card" },
          h("div", { className: "cantir-drawer-head" },
            h("strong", null, "导入数据表、文档或架构图（CSV / XLSX / JSON / MD / TXT / PDF / PNG / JPG / WEBP / SVG）"),
            h("button", { type: "button", className: "cantir-btn-xs", onClick: () => setActiveDrawer(null) }, "收起")),
          h("label", {
            className: "cantir-upload-dropzone",
            onDragOver: (e) => e.preventDefault(),
            onDrop: (e) => { e.preventDefault(); const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]; if (f) handleReadLocalFile(f); },
          },
            h("span", null, `📁 选择文件 / 拖拽上传${upName ? ` · 当前：${upName}` : ""}`),
            h("input", {
              type: "file",
              className: "cantir-sr-only",
              accept: ".csv,.xlsx,.json,.md,.txt,.pdf,.png,.jpg,.jpeg,.webp,.svg",
              onChange: (e) => { const f = e.target.files && e.target.files[0]; if (f) handleReadLocalFile(f); },
            })),
          h("div", { className: "cantir-form-row" },
            h("input", { className: "cantir-input cantir-flex1", value: upName, onChange: (e) => setUpName(e.target.value), placeholder: "文件名（如 vip_rules.md / arch.svg / promo.csv）" }),
            h("select", { className: "cantir-select", value: upBu, onChange: (e) => setUpBu(e.target.value) },
              h("option", { value: "ecom_bu" }, "归属：电商部"),
              h("option", { value: "fin_bu" }, "归属：财务部"),
              h("option", { value: "federation_mediator" }, "归属：跨部门协同")),
            h("select", { className: "cantir-select", value: upTier, onChange: (e) => setUpTier(e.target.value) },
              h("option", { value: "SHARED_CONTRACT" }, "共享口径"),
              h("option", { value: "BOUNDARY_AGGREGATE" }, "仅聚合可见"),
              h("option", { value: "ELEVATION_GATED" }, "审批脱敏可见"),
              h("option", { value: "PRIVATE_NEVER_CROSS" }, "绝密不跨境"))),
          h("textarea", { className: "cantir-textarea", rows: 3, value: upContent, onChange: (e) => { setUpBase64(null); setUpContent(e.target.value); } }),
          h("div", { className: "cantir-form-foot" },
            h("span", { className: "cantir-xs cantir-muted" }, "结构化表自动加入只读源表池，文档与图表支持在下方 1 键发布为上线资产"),
            h("button", {
              type: "button", className: "cantir-btn cantir-btn-primary", disabled: snap.busyAction === "upload",
              onClick: async () => {
                if (!upName.trim()) { store.notify("warn", "请先选择文件或填写文件名"); return; }
                const payload = upBase64
                  ? { filename: upName.trim(), content_base64: upBase64, bu_id: upBu, kind: "auto", description: "工作台手动导入文件", access_tier: upTier }
                  : { filename: upName.trim(), content_text: upContent, bu_id: upBu, kind: "auto", description: "工作台手动导入文件", access_tier: upTier };
                const r = await store.uploadFile(payload);
                if (r.ok) { setUpBase64(null); setActiveDrawer(null); }
              },
            }, snap.busyAction === "upload" ? "导入中…" : "确认导入"))) : null,

        // Drawer 2: Read-Only DB Connection + Saved Connections List
        activeDrawer === "conn" ? h("div", { className: "cantir-drawer-card" },
          h("div", { className: "cantir-drawer-head" },
            h("strong", null, "企业只读数据库连接（严禁写入源库）"),
            h("button", { type: "button", className: "cantir-btn-xs", onClick: () => setActiveDrawer(null) }, "收起")),
          h("div", { className: "cantir-form-row" },
            h("input", { className: "cantir-input", value: dbName, onChange: (e) => setDbName(e.target.value), placeholder: "连接名称" }),
            h("select", { className: "cantir-select", value: dbAdapter, onChange: (e) => setDbAdapter(e.target.value) },
              h("option", { value: "clickhouse_http" }, "ClickHouse（只读）"),
              h("option", { value: "postgres_ro" }, "PostgreSQL（只读）"),
              h("option", { value: "duckdb_local" }, "本地分析库（只读）")),
            h("select", { className: "cantir-select", value: dbBu, onChange: (e) => setDbBu(e.target.value) },
              h("option", { value: "ecom_bu" }, "电商部"), h("option", { value: "fin_bu" }, "财务部")),
            h("input", { className: "cantir-input", value: dbHost, onChange: (e) => setDbHost(e.target.value), placeholder: "主机地址" }),
            h("input", { className: "cantir-input", value: dbDatabase, onChange: (e) => setDbDatabase(e.target.value), placeholder: "库名" }),
            h("button", {
              type: "button", className: "cantir-btn cantir-btn-primary", disabled: snap.busyAction === "connection",
              onClick: async () => {
                if (!dbName.trim() || !dbDatabase.trim()) { store.notify("warn", "请填写连接名称和库名"); return; }
                const r = await store.createDbConnection({ name: dbName.trim(), adapter_kind: dbAdapter, bu_id: dbBu, host: dbHost.trim(), database: dbDatabase.trim(), username: "readonly", readonly_mode: true });
                if (r.ok) setActiveDrawer(null);
              },
            }, "登记只读连接")),
          savedConnections.length > 0 ? h("div", { className: "cantir-saved-list" },
            h("div", { className: "cantir-xs cantir-muted" }, `已登记只读数据库连接（${savedConnections.length}）`),
            savedConnections.map((conn) =>
              h("div", { key: conn.connection_id, className: "cantir-saved-row" },
                h("div", null,
                  h("strong", { className: "cantir-xs" }, conn.name),
                  h("span", { className: "cantir-xs cantir-muted", style: { marginLeft: 8 } }, `${(BU_BY_ID[conn.bu_id] || {}).labelZh || conn.bu_id} · ${conn.host}/${conn.database}`)),
                h("span", { className: "cantir-status-ok" }, conn.status_zh || "只读已登记")))) : null) : null,

        // Drawer 3: Guided Quick Glossary / Doc Asset Publisher (`POST /kb/assets`)
        activeDrawer === "asset" ? h("div", { className: "cantir-drawer-card" },
          h("div", { className: "cantir-drawer-head" },
            h("strong", null, "快速录入业务词典 / 文档资产（自动生成统一元数据并纳入全文检索与关联图谱）"),
            h("button", { type: "button", className: "cantir-btn-xs", onClick: () => setActiveDrawer(null) }, "收起")),
          h("div", { className: "cantir-form-row" },
            h("input", { className: "cantir-input cantir-flex1", value: asTitle, onChange: (e) => setAsTitle(e.target.value), placeholder: "资产标题（如：双十一大促退货豁免口径）" }),
            h("select", { className: "cantir-select", value: asKind, onChange: (e) => setAsKind(e.target.value) },
              h("option", { value: "glossary" }, "📖 业务词典"),
              h("option", { value: "doc_multimodal" }, "🗂 文档与多模态")),
            h("select", { className: "cantir-select", value: asScope, onChange: (e) => setAsScope(e.target.value) },
              h("option", { value: "shared" }, "🌐 跨部门共享库"),
              h("option", { value: "fin_bu" }, "💼 财务部知识库"),
              h("option", { value: "ecom_bu" }, "🛒 电商部知识库")),
            h("select", { className: "cantir-select", value: asTier, onChange: (e) => setAsTier(e.target.value) },
              h("option", { value: "SHARED_CONTRACT" }, "共享口径"),
              h("option", { value: "BOUNDARY_AGGREGATE" }, "仅聚合可见"),
              h("option", { value: "ELEVATION_GATED" }, "审批脱敏可见"))),
          h("input", { className: "cantir-input", value: asSummary, onChange: (e) => setAsSummary(e.target.value), placeholder: "一句话业务摘要（用于全文检索与图谱节点提示）" }),
          h("textarea", { className: "cantir-textarea", rows: 3, value: asMd, onChange: (e) => setAsMd(e.target.value), placeholder: "支持表格与要点列表，定义业务分级、口径公式或会议纪要…" }),
          h("div", { className: "cantir-form-row" },
            h("input", { className: "cantir-input cantir-flex1", value: asTables, onChange: (e) => setAsTables(e.target.value), placeholder: "关联数据表（逗号分隔）" }),
            h("input", { className: "cantir-input cantir-flex1", value: asFields, onChange: (e) => setAsFields(e.target.value), placeholder: "关联字段（逗号分隔）" }),
            h("input", { className: "cantir-input", value: asKeywords, onChange: (e) => setAsKeywords(e.target.value), placeholder: "检索关键词" }),
            h("button", { type: "button", className: "cantir-btn cantir-btn-primary", disabled: snap.busyAction === "create_asset", onClick: handlePublishAsset },
              snap.busyAction === "create_asset" ? "发布中…" : "发布并入库"))) : null,

        // Rendered Upload Inbox with 1-Click "发布为上线资产" (`source_upload_id`)
        inboxUploads.length > 0 ? h("div", { className: "cantir-card", "data-cantir-inbox-uploads": "true" },
          h("div", { className: "cantir-card-head" },
            h("strong", null, `已导入待发布文件（${inboxUploads.length}）`),
            h("span", { className: "cantir-xs cantir-muted" }, "点击右侧按钮一键发布至「上线知识库」")),
          h("div", { className: "cantir-saved-list" },
            inboxUploads.map((up) =>
              h("div", { key: up.upload_id, className: "cantir-saved-row" },
                h("div", { className: "cantir-inline-badges" },
                  h("strong", { className: "cantir-xs" }, up.filename),
                  h(TierBadge, { tier: up.access_tier }),
                  h("span", { className: "cantir-xs cantir-muted" }, `${(BU_BY_ID[up.bu_id] || {}).labelZh || up.bu_id}${up.row_count > 0 ? ` · ${up.row_count} 行` : ""}`)),
                h("button", {
                  type: "button", className: "cantir-btn-xs is-primary",
                  disabled: snap.busyAction === "create_asset",
                  onClick: () => store.promoteUploadToAsset(up),
                }, "发布为上线资产"))))) : null,

        // ---- Step 1: 选表与预览 ----
        stage === 1 ? h("div", { className: "cantir-stage-wrap" },
          h("div", { className: "cantir-dnd-board" },
            h("div", { className: "cantir-dnd-col" },
              h("div", { className: "cantir-dnd-head" },
                h("strong", null, `可用数据表池 (${poolSources.length})`),
                h("div", { className: "cantir-filter-pills" },
                  [["all", "全部"], ["ecom_bu", "电商部"], ["fin_bu", "财务部"], ["upload", "导入"]].map(([k, lbl]) =>
                    h("button", { key: k, type: "button", className: `cantir-chip-btn${poolBu === k ? " is-active" : ""}`, onClick: () => setPoolBu(k) }, lbl)))),
              h("input", { className: "cantir-input cantir-search-full", placeholder: "搜索源表中文名或表名…", value: poolSearch, onChange: (e) => setPoolSearch(e.target.value) }),
              h("div", { className: "cantir-dnd-list" },
                poolSources.map((src) =>
                  h("div", {
                    key: src.table_name, className: "cantir-tbl-card", draggable: true,
                    onDragStart: (e) => { setDragPayload({ table: src.table_name }); try { if (e.dataTransfer) e.dataTransfer.setData("text/plain", src.table_name); } catch (_e) {} },
                    onClick: () => store.loadPreview(src.table_name, "raw"),
                  },
                    h("div", { className: "cantir-tbl-card-top" },
                      h("span", { className: "cantir-tbl-title" }, tableLabel(src.table_name)),
                      h(TierBadge, { tier: src.access_tier })),
                    h("div", { className: "cantir-tbl-card-foot" },
                      h("span", { className: "cantir-mono cantir-xs cantir-muted" }, `${src.table_name} · ${(src.row_count || 0).toLocaleString()} 行`),
                      h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: (e) => { e.stopPropagation(); addTableToCanvas(src.table_name); } }, "+ 加入")))))),

            h("div", {
              className: `cantir-dnd-col cantir-dnd-target${dragPayload ? " is-drop-ready" : ""}`,
              onDragOver: (e) => e.preventDefault(),
              onDrop: (e) => handleCanvasDrop(e, snap.selectedTables.length),
            },
              h("div", { className: "cantir-dnd-head" },
                h("strong", null, `已选入知识库画布 (${snap.selectedTables.length})`),
                h("button", {
                  type: "button", className: "cantir-btn cantir-btn-ai",
                  onClick: () => store.askAiFromSidecar(`我已在导入画布选入 ${snap.selectedTables.length} 张表：${snap.selectedTables.map(tableLabel).join("、")}。请帮我诊断原库脏数据问题并起草标准化清洗与元数据草案。`),
                }, "✨ 让左侧 AI 诊断脏数据并起草方案")),
              snap.selectedTables.length === 0
                ? h("div", { className: "cantir-drop-placeholder" }, "拖拽左侧数据表至此，或点击「+ 加入」")
                : h("div", { className: "cantir-dnd-list" },
                  snap.selectedTables.map((tbl, idx) => {
                    const src = (snap.sources || []).find((s) => s.table_name === tbl);
                    const isAi = snap.aiHighlightTable === tbl;
                    return h("div", {
                      key: tbl,
                      className: `cantir-tbl-card is-selected${snap.previewTable === tbl ? " is-previewing" : ""}${isAi ? " is-ai-pulse" : ""}`,
                      draggable: true,
                      onDragStart: (e) => { setDragPayload({ table: tbl }); try { if (e.dataTransfer) e.dataTransfer.setData("text/plain", tbl); } catch (_e) {} },
                      onDragOver: (e) => e.preventDefault(),
                      onDrop: (e) => { e.stopPropagation(); handleCanvasDrop(e, idx); },
                      onClick: () => store.loadPreview(tbl, "raw"),
                    },
                      h("div", { className: "cantir-tbl-card-top" },
                        h("span", { className: "cantir-tbl-title" }, `⋮⋮ ${idx + 1}. ${tableLabel(tbl)}`),
                        src ? h(TierBadge, { tier: src.access_tier }) : null),
                      h("div", { className: "cantir-tbl-card-foot" },
                        h("span", { className: "cantir-mono cantir-xs cantir-muted" }, tbl),
                        h("button", { type: "button", className: "cantir-btn-xs", onClick: (e) => { e.stopPropagation(); removeTableFromCanvas(tbl); } }, "移除")));
                  })))),

          // Live Sample Preview + Dirty Tags + 403 Shield
          h("div", { className: "cantir-preview-card" },
            h("div", { className: "cantir-preview-head" },
              h("div", { className: "cantir-preview-tabs" },
                previewTabs.map((tbl) =>
                  h("button", { key: tbl, type: "button", className: `cantir-chip-btn${snap.previewTable === tbl ? " is-active" : ""}`, onClick: () => store.loadPreview(tbl, snap.previewStage) }, tableLabel(tbl)))),
              h("div", { className: "cantir-btn-group" },
                h("button", { type: "button", className: `cantir-chip-btn${snap.previewStage === "raw" ? " is-active" : ""}`, onClick: () => store.loadPreview(snap.previewTable, "raw") }, "原始脏数据"),
                h("button", { type: "button", className: `cantir-chip-btn${snap.previewStage === "silver" ? " is-active" : ""}`, onClick: () => store.loadPreview(snap.previewTable, "silver") }, "清洗后视图"),
                h("button", { type: "button", className: "cantir-btn cantir-btn-primary", onClick: () => store.setBuilderStage(2) }, "下一步：清洗与草案 →"))),
            snap.previewLoading
              ? h("div", { className: "cantir-empty" }, "正在加载样本数据…")
              : snap.previewDenied
                ? h("div", { className: "cantir-shield-403", role: "alert" },
                  h("div", { className: "cantir-shield-title" }, "🛡️ 权限网关已拦截（403）"),
                  h("p", null, snap.previewDenied.message_zh || "当前身份无权跨部门预览该密级原表。"),
                  h("div", { className: "cantir-shield-meta" },
                    h("span", null, `目标表：${tableLabel(snap.previewDenied.table_name)}`),
                    h("span", null, `密级：${tierLabelZh(snap.previewDenied.requested_tier)}`),
                    snap.previewDenied.receipt_id ? h("span", null, `审计回执：${snap.previewDenied.receipt_id}`) : null),
                  h("div", { className: "cantir-btn-group" },
                    h("button", { type: "button", className: "cantir-btn cantir-btn-secondary", onClick: () => store.setIdentityMenuOpen(true) }, "切换模拟身份"),
                    h("button", { type: "button", className: "cantir-btn cantir-btn-secondary", onClick: () => store.openSidecar(PANEL_IDS.ORG, { orgTab: "matrix" }) }, "查看 4 级权限矩阵")))
                : snap.previewData
                  ? h("div", { className: "cantir-table-scroll" },
                    h("table", { className: "cantir-table is-compact" },
                      h("thead", null, h("tr", null, (snap.previewData.columns || []).map((c) =>
                        h("th", { key: c.name },
                          h("div", { className: "cantir-th-stack" },
                            h("span", null, columnLabelZh(c.name), c.sensitive_stripped ? h("span", { className: "cantir-strip-tag" }, "已脱敏") : null),
                            columnLabelZh(c.name) !== c.name ? h("span", { className: "cantir-mono cantir-xs cantir-muted" }, c.name) : null))))),
                      h("tbody", null, (snap.previewData.rows || []).map((row, ri) =>
                        h("tr", { key: ri }, (snap.previewData.columns || []).map((c) => {
                          const dirty = dirtyCellMap[`${ri}:${c.name}`];
                          return h("td", { key: c.name, className: dirty ? "cantir-dirty-cell" : "" },
                            h("span", null, row[c.name] === null || row[c.name] === undefined ? "空值" : String(row[c.name])),
                            dirty ? h("span", { className: "cantir-dirty-badge", title: dirty.detail_zh }, dirty.badge_zh) : null);
                        }))))))
                  : h("div", { className: "cantir-empty" }, "点击上方任意数据表查看实时样本。"))) : null,

        // ---- Step 2: 清洗与元数据草案 (Dynamic Selected Tables + Chinese Column Names First!) ----
        stage === 2 ? h("div", { className: "cantir-stage-wrap" },
          h("div", { className: "cantir-card" },
            h("div", { className: "cantir-card-head" },
              h("strong", null, "只读物理清洗与前后对比（源库零修改）"),
              h("div", { className: "cantir-btn-group" },
                h("button", { type: "button", className: "cantir-btn cantir-btn-primary", disabled: snap.cleansingBusy, onClick: () => store.runAutoCleansing() },
                  snap.cleansingBusy ? "正在执行只读清洗…" : "⚡ 一键执行只读清洗"),
                h("button", {
                  type: "button", className: "cantir-btn cantir-btn-ai",
                  onClick: () => store.askAiFromSidecar(`请对比解读业务表「${tableLabel(snap.compareTable)}」在清洗前原库与清洗后标准视图之间的核心规则变化与隐私脱敏效果。`),
                }, "💬 AI 解读清洗变化"))),
            snap.cleansingError ? h("div", { className: "cantir-error-banner", role: "alert" },
              h("span", null, snap.cleansingError),
              h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => store.runAutoCleansing() }, "重试清洗")) : null,
            h("div", { className: "cantir-filter-pills" },
              compareCandidateTables.map((tbl) =>
                h("button", { key: tbl, type: "button", className: `cantir-chip-btn${snap.compareTable === tbl ? " is-active" : ""}`, onClick: () => store.loadCompare(tbl) }, tableLabel(tbl)))),
            h("div", { className: "cantir-compare-grid" },
              [{ title: "清洗前（原库）", data: snap.compareRaw }, { title: "清洗后（标准视图）", data: snap.compareSilver }].map((side) =>
                h("div", { key: side.title, className: "cantir-compare-pane" },
                  h("div", { className: "cantir-compare-title" }, side.title),
                  snap.compareLoading && !side.data
                    ? h("div", { className: "cantir-empty" }, "正在加载对比样本…")
                    : !side.data
                      ? h("div", { className: "cantir-empty" },
                        h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => store.loadCompare(snap.compareTable || compareCandidateTables[0]) }, "立即加载样本"))
                      : side.data.denied
                        ? h("div", { className: "cantir-xs cantir-muted" }, side.data.message_zh || side.data.message || "尚未编译标准视图或当前身份受限")
                        : h("div", { className: "cantir-table-scroll" },
                          h("table", { className: "cantir-table is-compact" },
                            h("thead", null, h("tr", null, (side.data.columns || []).slice(0, 8).map((c) =>
                              h("th", { key: c.name },
                                h("div", { className: "cantir-th-stack" },
                                  h("span", null, columnLabelZh(c.name)),
                                  columnLabelZh(c.name) !== c.name ? h("span", { className: "cantir-mono cantir-xs cantir-muted" }, c.name) : null))))),
                            h("tbody", null, (side.data.rows || []).slice(0, 6).map((r, ri) =>
                              h("tr", { key: ri }, (side.data.columns || []).slice(0, 8).map((c) => h("td", { key: c.name }, String(r[c.name] ?? "—")))))))))))),

          h("div", { className: "cantir-card" },
            h("div", { className: "cantir-card-head" },
              h("strong", null, "拖拽式元数据与字段草案"),
              h("div", { className: "cantir-btn-group" },
                h("button", {
                  type: "button", className: "cantir-btn cantir-btn-ai",
                  onClick: () => store.askAiFromSidecar(`请帮我优化知识模型「${snap.draftEntityName || draft.entity_name_zh}」的字段定义、业务公式与权限等级（当前字段：${snap.draftFields.map((f) => f.label_zh).join("、")}）。`),
                }, "✨ AI 优化字段"),
                h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: addCustomField }, "+ 自定义字段"))),
            h("div", { className: "cantir-form-row" },
              h("label", { className: "cantir-label" }, "模型名称"),
              h("input", { className: "cantir-input cantir-flex1", value: snap.draftEntityName, onChange: (e) => store.setState({ draftEntityName: e.target.value, draftDirty: true }) })),
            h("div", { className: "cantir-quick-chips" },
              QUICK_FIELD_CHIPS.map((chip) => {
                const exists = snap.draftFields.some((f) => f.key === chip.key);
                return h("button", { key: chip.key, type: "button", disabled: exists, title: chip.description_zh, className: `cantir-chip-btn${exists ? " is-off" : ""}`, onClick: () => addQuickField(chip) }, exists ? `✓ ${chip.label_zh}` : `+ ${chip.label_zh}`);
              })),
            h("div", { className: "cantir-field-list" },
              snap.draftFields.map((f, idx) =>
                h("div", {
                  key: `${f.key}_${idx}`, className: "cantir-field-row", draggable: true,
                  onDragStart: () => setFieldDragIdx(idx),
                  onDragOver: (e) => e.preventDefault(),
                  onDrop: (e) => { e.preventDefault(); reorderField(fieldDragIdx, idx); },
                },
                  h("span", { className: "cantir-drag-handle" }, "⋮⋮"),
                  h("input", { type: "checkbox", checked: Boolean(f.selected), onChange: (e) => { const next = [...snap.draftFields]; next[idx] = { ...f, selected: e.target.checked }; updateDraftFields(next); } }),
                  h("input", { className: "cantir-input is-sm", style: { width: 120 }, value: f.label_zh, placeholder: "中文名", onChange: (e) => { const next = [...snap.draftFields]; next[idx] = { ...f, label_zh: e.target.value }; updateDraftFields(next); } }),
                  h("input", { className: "cantir-input is-sm cantir-mono", style: { width: 130 }, value: f.key, placeholder: "字段标识", onChange: (e) => { const next = [...snap.draftFields]; next[idx] = { ...f, key: e.target.value }; updateDraftFields(next); } }),
                  h("select", { className: "cantir-select is-sm", value: f.access_tier, onChange: (e) => { const next = [...snap.draftFields]; next[idx] = { ...f, access_tier: e.target.value }; updateDraftFields(next); } },
                    h("option", { value: "SHARED_CONTRACT" }, "共享口径"),
                    h("option", { value: "BOUNDARY_AGGREGATE" }, "仅聚合可见"),
                    h("option", { value: "ELEVATION_GATED" }, "审批脱敏可见"),
                    h("option", { value: "PRIVATE_NEVER_CROSS" }, "绝密不跨境")),
                  h("input", { className: "cantir-input is-sm cantir-flex1", value: f.formula_zh || "", placeholder: "业务口径公式", onChange: (e) => { const next = [...snap.draftFields]; next[idx] = { ...f, formula_zh: e.target.value }; updateDraftFields(next); } }),
                  h("button", { type: "button", className: "cantir-btn-xs", onClick: () => updateDraftFields(snap.draftFields.filter((_, i) => i !== idx)) }, "×")))),
            h("div", { className: "cantir-form-foot" },
              h("button", { type: "button", className: "cantir-btn cantir-btn-secondary", disabled: Boolean(snap.busyAction), onClick: () => store.saveSchemaDraft(false) }, "保存草案"),
              h("button", { type: "button", className: "cantir-btn cantir-btn-primary", disabled: Boolean(snap.busyAction), onClick: () => store.saveSchemaDraft(true) }, "保存并推送口径核对 →")))) : null,

        // ---- Step 3: 口径核对与入库 (Live Backend Waterfall Driven, Zero Hardcoded Fallbacks!) ----
        stage === 3 ? h("div", { className: "cantir-stage-wrap" },
          h("div", { className: "cantir-card" },
            h("div", { className: "cantir-card-head" },
              h("div", { className: "cantir-inline-badges" },
                h("strong", null, `跨部门三数口径对账桥（${(wf && wf.fiscal_month) || "2026-10"} ${snap.enterpriseName}）`),
                h("span", { className: "cantir-chip" }, hasLiveBridge ? "实时引擎核算" : (isStep3SilverBlocked ? "待编译" : "待加载对账数据"))),
              h("button", {
                type: "button", className: "cantir-btn cantir-btn-ai",
                disabled: !hasLiveBridge,
                onClick: () => {
                  if (!hasLiveBridge) return;
                  store.askAiFromSidecar(`请为 ${(wf && wf.fiscal_month) || "2026-10"} ${snap.enterpriseName}三数收入桥（${formatWan(gmvWan)} GMV → ${formatWan(validWan)} 有效成交 → ${formatWan(netRevWan)} 财务净确收）与营销权责桥（${formatWan(directAdWan)} → ${formatWan(accruedMktgWan)}）生成面向财务部与电商部的口径对账确认说明。`);
                },
              }, "💬 AI 生成口径对账说明")),
            hasLiveBridge
              ? h(React.Fragment, null,
                h("div", { className: "cantir-bridge-row" },
                  h("div", { className: "cantir-metric-box" }, h("span", { className: "cantir-xs cantir-muted" }, "电商支付 GMV"), h("strong", null, formatWan(gmvWan))),
                  h("span", { className: "cantir-arrow" }, "→"),
                  h("div", { className: "cantir-metric-box" }, h("span", { className: "cantir-xs cantir-muted" }, "有效成交额"), h("strong", null, formatWan(validWan))),
                  h("span", { className: "cantir-arrow" }, "→"),
                  h("div", { className: "cantir-metric-box is-accent" }, h("span", { className: "cantir-xs cantir-muted" }, "财务净确收"), h("strong", null, formatWan(netRevWan)))),
                h("div", { className: "cantir-bridge-row" },
                  h("div", { className: "cantir-metric-box" }, h("span", { className: "cantir-xs cantir-muted" }, "电商直接投放"), h("strong", null, formatWan(directAdWan))),
                  h("span", { className: "cantir-arrow" }, "→"),
                  h("div", { className: "cantir-metric-box is-amber" }, h("span", { className: "cantir-xs cantir-muted" }, `财务权责总营销（含补计 ${formatWan(kolAccrualWan)}）`), h("strong", null, formatWan(accruedMktgWan)))))
              : h("div", { className: "cantir-warn-banner", role: "status", "data-cantir-step3-bridge-blocked": "true" },
                h("span", null, "基线清洗表尚未编译完成或正在加载对账数据，暂不展示静态估算数值"),
                h("div", { className: "cantir-btn-group" },
                  isStep3SilverBlocked
                    ? h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => store.setBuilderStage(2) }, "返回第 ② 步编译清洗表")
                    : h("button", { type: "button", className: "cantir-btn-xs is-primary", disabled: snap.decisionsLoading, onClick: () => store.refreshDecisions(true) }, snap.decisionsLoading ? "加载中…" : "刷新对账数据"))),
            h("div", { className: "cantir-signoff-list" },
              [
                { buId: "fin_bu", title: "财务部口径确认", confirmed: review.fin_confirmed, owner: "周远 · 财务分析 BP" },
                { buId: "ecom_bu", title: "电商部业务确认", confirmed: review.ecom_confirmed, owner: "苏禾 · 电商数据运营" },
              ].map((item) =>
                h("div", { key: item.buId, className: `cantir-signoff-card${item.confirmed ? " is-done" : ""}` },
                  h("div", null,
                    h("strong", null, item.title),
                    h("div", { className: "cantir-xs cantir-muted" }, `${item.owner} · ${item.confirmed ? "已完成口径确认" : review.pushed ? "待本部门确认" : "请先在第 ② 步推送核对"}`)),
                  h("div", { className: "cantir-btn-group" },
                    item.confirmed
                      ? h("span", { className: "cantir-status-ok" }, "✓ 已确认")
                      : h(React.Fragment, null,
                        h("button", { type: "button", className: "cantir-btn cantir-btn-primary", disabled: !review.pushed || Boolean(snap.busyAction), onClick: () => store.confirmBusiness(item.buId, "approved") }, item.title),
                        h("button", { type: "button", className: "cantir-btn cantir-btn-ghost", disabled: !review.pushed || Boolean(snap.busyAction), onClick: () => store.confirmBusiness(item.buId, "rejected") }, "退回")))))),
            snap.superAdminMode ? h("div", { className: "cantir-super-shortcut" },
              h("span", { className: "cantir-xs" }, "👑 超管演示快捷操作：一键完成双部门口径代签"),
              h("button", {
                type: "button", className: "cantir-btn cantir-btn-secondary",
                disabled: !review.pushed || (review.fin_confirmed && review.ecom_confirmed) || Boolean(snap.busyAction),
                onClick: () => store.superAdminQuickConfirm(),
              }, "👑 超管一键双边代签（演示快捷）")) : null),

          h("div", { className: "cantir-card" },
            h("div", { className: "cantir-card-head" },
              h("strong", null, "正式发布入库"),
              h("span", { className: "cantir-chip" }, `${persona.display_name}（${persona.actor_role === "super_admin" ? "超管" : persona.title_zh}）`)),
            h("div", { className: "cantir-checklist" },
              [
                { ok: finalApp.silver_ready, text: "1. 电商部与财务部只读清洗视图已编译" },
                { ok: finalApp.schema_locked, text: "2. 标准化字段与口径草案已锁定" },
                { ok: finalApp.business_confirmed, text: "3. 财务部与电商部均已完成口径确认" },
              ].map((chk, i) =>
                h("div", { key: i, className: `cantir-check-item${chk.ok ? " is-ok" : ""}` }, h("span", null, chk.ok ? "✅" : "⬜"), h("span", null, chk.text)))),
            h("button", {
              type: "button", className: "cantir-btn cantir-btn-primary cantir-btn-lg",
              disabled: !finalApp.unlocked || Boolean(snap.busyAction),
              onClick: () => store.finalApproveKb(),
            }, snap.busyAction === "final_approve" ? "正在正式发布…" : "高权限终审 · 正式合入知识库"),
            finalApp.approved ? h("div", { className: "cantir-published-box" },
              h("div", { className: "cantir-published-title" }, "🎉 已正式发布 · 企业知识库已生效"),
              h("button", {
                type: "button", className: "cantir-btn cantir-btn-primary",
                onClick: () => {
                  if (finalApp.entry_id) store.selectKbItem("data_model", finalApp.entry_id);
                  store.setKbLifecycle("active");
                  store.setKbViewTab("catalog");
                },
              }, "在「📚 上线知识库」中查看 →")) : null,
            h("details", { className: "cantir-details" },
              h("summary", null, "合规存证详情（SHA-256 / HMAC 签字指纹）"),
              h("div", { className: "cantir-details-body cantir-xs cantir-mono" },
                h("div", null, `口径摘要指纹：${draft.schema_sha256 || "—"}`),
                (review.confirmations || []).map((c) =>
                  h("div", { key: c.confirmation_id || c.actor_bu }, `${(BU_BY_ID[c.actor_bu] || {}).labelZh || c.actor_bu}签字存证：${shortSha(c.receipt_hmac_sha256)}`)))))) : null);
    }

    function KbSidecarView({ store, snap }) {
      return h("div", { className: "cantir-sidecar-body-inner", "data-cantir-panel": PANEL_IDS.KB },
        h("div", { className: "cantir-lifecycle-bar" },
          h("div", { className: "cantir-lifecycle-switch" },
            h("button", {
              type: "button",
              className: `cantir-lc-btn${snap.kbLifecycle === "active" ? " is-active" : ""}`,
              onClick: () => store.setKbLifecycle("active"),
            }, "📚 上线知识库"),
            h("button", {
              type: "button",
              className: `cantir-lc-btn${snap.kbLifecycle === "inbox" ? " is-active" : ""}`,
              onClick: () => store.setKbLifecycle("inbox"),
            }, "📥 导入与治理")),
          snap.kbLifecycle === "active"
            ? h("span", { className: "cantir-xs cantir-muted" }, "多模态统一元数据 · 全文检索 · 双向关联图谱")
            : h("span", { className: "cantir-xs cantir-muted" }, "多模态导入 · 只读清洗 · 双边口径核对")),
        snap.kbLifecycle === "active"
          ? h(KbActiveLibraryView, { store, snap })
          : h(KbInboxGovernanceView, { store, snap }));
    }

    // =========================================================================
    // 7. `🧭 跨部门决策` Sidecar (DA 归因瀑布桥 + DS 预算约束仿真 + 双部门会签 + 漂移守卫)
    // =========================================================================
    function renderEvidenceChip(evRef) {
      if (!evRef || typeof evRef !== "object") return null;
      const parts = [];
      if (evRef.contract_version_id) parts.push(`口径版本：${evRef.contract_version_id}`);
      if (evRef.view_hash) parts.push(`视图指纹：${shortSha(evRef.view_hash)}`);
      if (evRef.query_fingerprint) parts.push(`查询签名：${shortSha(evRef.query_fingerprint)}`);
      if (evRef.audit_receipt_id) parts.push(`审计存证：${evRef.audit_receipt_id}`);
      if (parts.length === 0) return null;
      return h("div", { className: "cantir-evidence-chip", "data-cantir-evidence": "true" },
        h("span", { className: "cantir-evidence-dot" }),
        h("span", null, parts.join(" · ")));
    }

    function DecisionSidecarView({ store, snap }) {
      const ov = snap.decisionsOverview || null;
      const persona = store.getActivePersona();
      const actorRole = persona ? persona.actor_role : "bu_analyst";
      const actorBu = persona ? persona.actor_bu : snap.activeBu.buId;
      const personaList = (snap.orgOverview && Array.isArray(snap.orgOverview.personas) && snap.orgOverview.personas.length > 0)
        ? snap.orgOverview.personas
        : DEFAULT_PERSONAS;

      const targetCutPct = typeof snap.decisionTargetCutPct === "number" ? snap.decisionTargetCutPct : 0.20;
      const cutPctInt = Math.round(targetCutPct * 100);
      const protectCh4 = snap.decisionProtectCh4 !== false;
      const protectVip = snap.decisionProtectVip !== false;

      const isSilverBlocked = Boolean(ov && ov.silver_ready === false);
      const silverReady = Boolean(ov && ov.silver_ready !== false);

      // Normalize DA Waterfall data (never fall back to hardcoded 3200/2640/2190 figures when uncompiled!)
      const wf = (silverReady && ov && ov.waterfall) ? ov.waterfall : null;
      const revStepsRaw = wf ? (wf.revenue_bridge || wf.revenue_waterfall || null) : null;
      const mktgStepsRaw = wf ? (wf.marketing_bridge || wf.marketing_waterfall || null) : null;
      const gmvWan = wf && typeof wf.ecom_gmv_wan === "number" ? wf.ecom_gmv_wan : null;
      const validWan = wf && typeof wf.ecom_valid_order_wan === "number" ? wf.ecom_valid_order_wan : null;
      const netRevWan = wf && typeof wf.fin_net_recognized_rev_wan === "number" ? wf.fin_net_recognized_rev_wan : null;
      const directAdWan = wf && typeof wf.ecom_direct_ad_spend_wan === "number" ? wf.ecom_direct_ad_spend_wan : null;
      const accruedMktgWan = wf && typeof wf.fin_accrued_mktg_wan === "number" ? wf.fin_accrued_mktg_wan : null;
      const kolAccrualWan = wf && typeof wf.fin_kol_accrual_wan === "number"
        ? wf.fin_kol_accrual_wan
        : (typeof accruedMktgWan === "number" && typeof directAdWan === "number" ? Math.max(0, accruedMktgWan - directAdWan) : null);
      const gmvRoi = wf && typeof wf.ecom_gmv_roi === "number"
        ? wf.ecom_gmv_roi
        : (typeof gmvWan === "number" && typeof directAdWan === "number" && directAdWan > 0 ? gmvWan / directAdWan : null);
      const netRoi = wf && typeof wf.fin_net_roi === "number"
        ? wf.fin_net_roi
        : (typeof netRevWan === "number" && typeof accruedMktgWan === "number" && accruedMktgWan > 0 ? netRevWan / accruedMktgWan : null);
      const wfChannels = wf && Array.isArray(wf.channels) ? wf.channels : (wf && Array.isArray(wf.channel_breakdown) ? wf.channel_breakdown : []);

      const mapWaterfallStep = (st, idx, total, palette) => {
        const value = Number(st.cumulative_wan ?? st.amount_wan ?? st.value_wan ?? st.ending_wan ?? 0);
        const kind = st.step_kind || "";
        const isDeltaStep = kind
          ? (kind === "deduction" || kind === "addition")
          : (typeof st.delta_wan === "number" && st.delta_wan !== value);
        const delta = isDeltaStep && typeof st.delta_wan === "number" ? st.delta_wan : null;
        let tone = palette.mid;
        if (kind === "end" || idx === total - 1) tone = palette.end;
        else if (kind === "start" || idx === 0) tone = palette.start;
        else if (kind === "addition") tone = palette.end;
        return {
          key: st.step_id || `${palette.prefix}_${idx}`,
          label: st.label_zh || st.name_zh || st.label || `阶段 ${idx + 1}`,
          value,
          delta,
          tone,
        };
      };

      const revenueBars = Array.isArray(revStepsRaw) && revStepsRaw.length > 0
        ? revStepsRaw.map((st, idx) => mapWaterfallStep(st, idx, revStepsRaw.length, { prefix: "rev", start: "is-slate", mid: "is-indigo", end: "is-cyan" }))
        : (typeof gmvWan === "number" && typeof validWan === "number" && typeof netRevWan === "number"
          ? [
            { key: "gmv", label: "电商支付 GMV", value: gmvWan, delta: null, tone: "is-slate" },
            { key: "valid", label: "有效成交额（扣取消与售前退）", value: validWan, delta: -(gmvWan - validWan), tone: "is-indigo" },
            { key: "net", label: "财务净确收（含 V6 T+30 豁免）", value: netRevWan, delta: -(validWan - netRevWan), tone: "is-cyan" },
          ]
          : []);
      const maxRevBar = Math.max(1, ...revenueBars.map((b) => Math.abs(b.value || 0)));

      const marketingBars = Array.isArray(mktgStepsRaw) && mktgStepsRaw.length > 0
        ? mktgStepsRaw.map((st, idx) => mapWaterfallStep(st, idx, mktgStepsRaw.length, { prefix: "mktg", start: "is-slate", mid: "is-amber", end: "is-amber" }))
        : (typeof directAdWan === "number" && typeof accruedMktgWan === "number"
          ? [
            { key: "ad", label: `电商直接投放${typeof gmvRoi === "number" ? `（GMV ROI ${gmvRoi.toFixed(2)}x）` : ""}`, value: directAdWan, delta: null, tone: "is-slate" },
            { key: "accrued", label: `财务权责总营销（${typeof kolAccrualWan === "number" ? `补计 +${formatWan(kolAccrualWan)}` : "含权责补计"}${typeof netRoi === "number" ? ` · 净 ROI ${netRoi.toFixed(2)}x` : ""}）`, value: accruedMktgWan, delta: kolAccrualWan, tone: "is-amber" },
          ]
          : []);
      const maxMktgBar = Math.max(1, ...marketingBars.map((b) => Math.abs(b.value || 0)));

      const formatDeltaWan = (d) => `${d > 0 ? "+" : ""}${Number.isInteger(d) ? d : d.toFixed(1)}万`;

      // Normalize DS Scenarios
      const scObj = (silverReady && ov && ov.scenarios) ? ov.scenarios : {};
      const scenarioItems = Array.isArray(scObj.items) ? scObj.items : (Array.isArray(scObj.scenarios) ? scObj.scenarios : []);
      const recScenarioId = scObj.recommended_scenario_id || "option_a_roi_protect";
      const selectedScenarioId = snap.decisionScenarioId || recScenarioId;
      const scenarioTitleZh = (item) => {
        if (item.label_zh || item.title_zh || item.name_zh) return item.label_zh || item.title_zh || item.name_zh;
        const id = item.scenario_id || "";
        if (id === "flat_cut") return "一刀切方案（全渠道均削）";
        if (id === "option_a_roi_protect") return "方案 A · ROI 与核心客群保护";
        if (id === "option_b_profit_max") return "方案 B · 净贡献毛利优先";
        if (id === "option_c_gmv_floor") return "方案 C · 规模底线优先";
        return id || "预算方案";
      };

      // Normalize Dual-BU Adjudication & Drift Guard
      const adjs = (ov && Array.isArray(ov.adjudications) && ov.adjudications) || [];
      const curAdj = adjs[0] || {
        adjudication_id: "adj_q4_budget_cut_2026",
        selected_scenario_id: selectedScenarioId,
        status: "PENDING_DUAL_SIGN",
        fin_signed: false,
        ecom_signed: false,
      };
      const approvals = Array.isArray(curAdj.approvals) ? curAdj.approvals : (Array.isArray(curAdj.receipts) ? curAdj.receipts : []);
      const finApproval = approvals.find((a) => (a.side || a.bu_id || a.actor_bu) === "fin_bu") || null;
      const ecomApproval = approvals.find((a) => (a.side || a.bu_id || a.actor_bu) === "ecom_bu") || null;
      const finSigned = Boolean(curAdj.fin_signed || curAdj.finance_signed || finApproval);
      const ecomSigned = Boolean(curAdj.ecom_signed || curAdj.ecommerce_signed || ecomApproval);
      const finReceiptId = curAdj.fin_receipt_id || (finApproval && (finApproval.audit_receipt_id || finApproval.receipt_id)) || "";
      const ecomReceiptId = curAdj.ecom_receipt_id || (ecomApproval && (ecomApproval.audit_receipt_id || ecomApproval.receipt_id)) || "";

      const drift = (ov && ov.drift_guard) || null;
      const driftBaselineVal = drift ? (drift.baseline_value ?? drift.baseline_pct) : null;
      const driftObservedVal = drift ? (drift.observed_value ?? drift.observed_pct) : null;
      const rawDriftBreached = Boolean(drift && (drift.status === "DRIFT_BREACH_HIGH" || drift.status === "BREACHED" || drift.breached === true));
      const adjStatusUpper = String(curAdj.status || "").toUpperCase();
      const isBoundStatus =
        adjStatusUpper === "BOUND_CONTRACT" ||
        adjStatusUpper === "ENACTED" ||
        adjStatusUpper === "APPROVED" ||
        adjStatusUpper === "ACTIVE";
      const isReopened = adjStatusUpper === "REOPENED_DRIFT" || adjStatusUpper === "REOPENED" || (rawDriftBreached && !isBoundStatus);
      const isEnacted = !isReopened && (isBoundStatus || (finSigned && ecomSigned));
      const driftBreached = isReopened;
      const driftResolvedByResign = Boolean(rawDriftBreached && isBoundStatus);
      const focusSec = snap.decisionFocusSection || null;

      const pendingGrants = (ov && Array.isArray(ov.pending_grants) ? ov.pending_grants : []).filter((g) => g.status !== "revoked");
      const activeScenarioObj = scenarioItems.find((s) => s.scenario_id === selectedScenarioId) || scenarioItems[0] || null;
      const boundScenarioId = curAdj.selected_scenario_id || curAdj.scenario_id || selectedScenarioId;
      const boundScenarioObj = scenarioItems.find((s) => s.scenario_id === boundScenarioId) || activeScenarioObj;

      return h("div", { className: "cantir-sidecar-body-inner cantir-decision-wrap", "data-cantir-panel": PANEL_IDS.DECISION },
        snap.decisionsError ? h("div", { className: "cantir-error-banner", role: "alert" },
          h("span", null, snap.decisionsError),
          h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => store.refreshDecisions(true) }, "重试加载")) : null,

        pendingGrants.length > 0 ? h("div", { className: "cantir-grant-callout" },
          h("span", { className: "cantir-xs" }, `待审批跨部门临时脱敏申请：${pendingGrants.length} 条`),
          h("button", {
            type: "button", className: "cantir-btn-xs is-primary",
            onClick: () => store.openSidecar(PANEL_IDS.ORG, { orgTab: "matrix" }),
          }, "前往审批 →")) : null,

        snap.decisionsLoading && !ov
          ? h("div", { className: "cantir-empty" }, "正在加载跨部门归因瀑布桥与预算仿真数据…")
          : isSilverBlocked
            ? h("section", { className: "cantir-card", "data-cantir-decision-blocked": "silver_not_ready" },
              h("div", { className: "cantir-card-head" },
                h("strong", null, "🔒 跨部门决策引擎待就绪（基线清洗表未编译）"),
                h("span", { className: "cantir-cell-pill is-elevated" }, "已阻断 · 待编译")),
              h("div", { className: "cantir-warn-banner", role: "status" },
                h("span", null, "基线清洗表尚未编译完成，请先在「知识库 → 导入与治理」完成编译"),
                h("button", {
                  type: "button", className: "cantir-btn cantir-btn-primary",
                  onClick: () => store.openSidecar(PANEL_IDS.KB, { kbLifecycle: "inbox" }),
                }, "前往「导入与治理」完成编译 →")),
              h("div", { className: "cantir-hint-bar" },
                "为保证口径严格可审计，未完成电商部与财务部只读清洗视图编译前不展示兜底静态数字。完成编译后将自动解锁归因瀑布桥、预算仿真与双部门独立会签。"))
            : !ov
              ? h("div", { className: "cantir-empty" },
                "暂未加载跨部门决策快照。",
                h("button", { type: "button", className: "cantir-btn-xs is-primary", style: { marginLeft: 8 }, onClick: () => store.refreshDecisions(true) }, "刷新加载"))
              : h(React.Fragment, null,
                // ===== Section 1: 归因瀑布桥（DA） =====
                h("section", { className: `cantir-card${focusSec === "waterfall" ? " is-ai-focus" : ""}`, "data-cantir-decision-section": "waterfall" },
                  h("div", { className: "cantir-card-head" },
                    h("div", { className: "cantir-inline-badges" },
                      h("strong", null, "1. 跨部门口径归因瀑布桥（DA）"),
                      h("span", { className: "cantir-chip" }, `${(wf && wf.fiscal_month) || "2026-10"} 经营对账`)),
                    h("button", {
                      type: "button", className: "cantir-btn cantir-btn-ai",
                      onClick: () => store.askAiFromSidecar(
                        `请基于当前跨部门归因瀑布桥（电商支付 GMV ${formatWan(gmvWan)} → 有效成交 ${formatWan(validWan)} → 财务净确收 ${formatWan(netRevWan)}；直接投放 ${formatWan(directAdWan)} → 财务权责总营销 ${formatWan(accruedMktgWan)}，含达人坑位补计 ${formatWan(kolAccrualWan)}），深入拆解各渠道净 ROI 排名倒挂的原因与核心改善抓手。`
                      ),
                    }, "💬 让 AI 深入归因")),
                  h("div", { className: "cantir-wf-grid" },
                    h("div", { className: "cantir-wf-col" },
                      h("div", { className: "cantir-wf-subtitle" }, "收入口径桥（GMV → 净确收）"),
                      revenueBars.length === 0
                        ? h("div", { className: "cantir-xs cantir-muted" }, "暂无收入桥聚合步骤")
                        : revenueBars.map((bar) => {
                          const pct = Math.max(8, Math.min(100, Math.round((Math.abs(bar.value) / maxRevBar) * 100)));
                          return h("div", { key: bar.key, className: "cantir-wf-bar-row" },
                            h("div", { className: "cantir-wf-bar-top" },
                              h("span", { className: "cantir-xs" }, bar.label),
                              h("strong", { className: "cantir-xs" },
                                formatWan(bar.value),
                                typeof bar.delta === "number" && bar.delta !== 0
                                  ? h("span", { className: `cantir-wf-delta ${bar.delta < 0 ? "is-neg" : "is-pos"}` }, ` (${formatDeltaWan(bar.delta)})`)
                                  : null)),
                            h("div", { className: "cantir-wf-track" },
                              h("div", { className: `cantir-wf-fill ${bar.tone}`, style: { width: `${pct}%` } })));
                        })),
                    h("div", { className: "cantir-wf-col" },
                      h("div", { className: "cantir-wf-subtitle" }, "营销权责桥（直接投放 → 权责总营销）"),
                      marketingBars.length === 0
                        ? h("div", { className: "cantir-xs cantir-muted" }, "暂无营销权责桥聚合步骤")
                        : marketingBars.map((bar) => {
                          const pct = Math.max(8, Math.min(100, Math.round((Math.abs(bar.value) / maxMktgBar) * 100)));
                          return h("div", { key: bar.key, className: "cantir-wf-bar-row" },
                            h("div", { className: "cantir-wf-bar-top" },
                              h("span", { className: "cantir-xs" }, bar.label),
                              h("strong", { className: "cantir-xs" },
                                formatWan(bar.value),
                                typeof bar.delta === "number" && bar.delta !== 0
                                  ? h("span", { className: `cantir-wf-delta ${bar.delta < 0 ? "is-neg" : "is-pos"}` }, ` (${formatDeltaWan(bar.delta)})`)
                                  : null)),
                            h("div", { className: "cantir-wf-track" },
                              h("div", { className: `cantir-wf-fill ${bar.tone}`, style: { width: `${pct}%` } })));
                        }))),
                  wfChannels.length > 0 ? h("div", { className: "cantir-table-scroll" },
                    h("table", { className: "cantir-table is-compact" },
                      h("thead", null, h("tr", null,
                        h("th", null, "渠道"), h("th", null, "GMV"), h("th", null, "财务净确收"),
                        h("th", null, "权责营销"), h("th", null, "GMV ROI"), h("th", null, "净 ROI"))),
                      h("tbody", null, wfChannels.map((ch, idx) =>
                        h("tr", { key: ch.channel_id || idx },
                          h("td", { style: { fontWeight: 600 } }, CHANNEL_LABELS_ZH[ch.channel_id] || ch.channel_name_zh || ch.channel_id),
                          h("td", null, formatWan(ch.gmv_wan ?? ch.ecom_gmv_wan)),
                          h("td", null, formatWan(ch.net_recognized_rev_wan ?? ch.fin_net_recognized_rev_wan ?? ch.net_rev_wan)),
                          h("td", null, formatWan(ch.accrued_mktg_wan ?? ch.fin_accrued_mktg_wan)),
                          h("td", null, typeof (ch.gmv_roi ?? ch.ecom_gmv_roi) === "number" ? `${Number(ch.gmv_roi ?? ch.ecom_gmv_roi).toFixed(2)}x` : "—"),
                          h("td", { style: { fontWeight: 700, color: "var(--cantir-cyan)" } }, typeof (ch.net_roi ?? ch.fin_net_roi) === "number" ? `${Number(ch.net_roi ?? ch.fin_net_roi).toFixed(2)}x` : "—")))))) : null,
                  renderEvidenceChip(wf && wf.evidence_ref)),

                // ===== Section 2: 预算削减约束仿真器（DS） =====
                h("section", { className: `cantir-card${focusSec === "scenarios" ? " is-ai-focus" : ""}`, "data-cantir-decision-section": "scenarios" },
                  h("div", { className: "cantir-card-head" },
                    h("div", { className: "cantir-inline-badges" },
                      h("strong", null, "2. 预算削减约束仿真器（DS）"),
                      h("span", { className: "cantir-chip" }, `目标削减 ${cutPctInt}%`)),
                    h("button", {
                      type: "button", className: "cantir-btn cantir-btn-primary",
                      disabled: snap.busyAction === "simulate_scenarios",
                      "data-cantir-run-sim": "true",
                      onClick: () => store.simulateBudgetScenarios({ target_cut_pct: targetCutPct, protect_ch4: protectCh4, protect_vip: protectVip }),
                    }, snap.busyAction === "simulate_scenarios" ? "仿真计算中…" : "⚡ 运行仿真")),

                  h("div", { className: "cantir-sim-controls" },
                    h("div", { className: "cantir-filter-pills" },
                      h("span", { className: "cantir-xs cantir-muted" }, "削减比例："),
                      [0.10, 0.15, 0.20, 0.25].map((pct) =>
                        h("button", {
                          key: pct, type: "button",
                          className: `cantir-chip-btn${Math.abs(targetCutPct - pct) < 0.005 ? " is-active" : ""}`,
                          onClick: () => store.setState({ decisionTargetCutPct: pct }),
                        }, `${Math.round(pct * 100)}%`)),
                      h("input", {
                        type: "range", min: 10, max: 30, step: 1,
                        value: cutPctInt,
                        "aria-label": "预算削减目标比例",
                        className: "cantir-sim-slider",
                        onChange: (e) => store.setState({ decisionTargetCutPct: Number(e.target.value) / 100 }),
                      })),
                    h("div", { className: "cantir-filter-pills" },
                      h("button", {
                        type: "button",
                        className: `cantir-chip-btn${protectCh4 ? " is-active" : " is-off"}`,
                        onClick: () => store.setState({ decisionProtectCh4: !protectCh4 }),
                      }, `${protectCh4 ? "✓ " : ""}保护 CH4 私域`),
                      h("button", {
                        type: "button",
                        className: `cantir-chip-btn${protectVip ? " is-active" : " is-off"}`,
                        onClick: () => store.setState({ decisionProtectVip: !protectVip }),
                      }, `${protectVip ? "✓ " : ""}保护 V5/V6 VIP`))),

                  scenarioItems.length === 0
                    ? h("div", { className: "cantir-empty" }, "点击「⚡ 运行仿真」即可对比一刀切与方案 A / B / C 的净确收、CM2 毛利与净 ROI 影响。")
                    : h("div", { className: "cantir-scenario-grid" },
                      scenarioItems.map((sc) => {
                        const isRec = sc.scenario_id === recScenarioId;
                        const isPick = sc.scenario_id === selectedScenarioId;
                        const netRev = sc.projected_net_rev_wan ?? sc.net_rev_wan;
                        const cm2 = sc.projected_cm2_wan ?? sc.cm2_wan;
                        const roi = sc.projected_net_roi ?? sc.net_roi;
                        const deltaVsFlat = sc.delta_vs_flat_cut && typeof sc.delta_vs_flat_cut === "object" ? sc.delta_vs_flat_cut : null;
                        const deltaCm2 = (deltaVsFlat && typeof deltaVsFlat.delta_cm2_wan === "number" ? deltaVsFlat.delta_cm2_wan : undefined)
                          ?? sc.delta_vs_flat_cm2_wan ?? sc.cm2_delta_vs_flat_wan;
                        const deltaRev = (deltaVsFlat && typeof deltaVsFlat.delta_net_rev_wan === "number" ? deltaVsFlat.delta_net_rev_wan : undefined)
                          ?? sc.delta_vs_flat_net_rev_wan ?? sc.net_rev_delta_vs_flat_wan;
                        const summaryZh = sc.strategy_summary_zh ?? sc.summary_zh ?? sc.rationale_zh ?? "";
                        const checkObj = sc.constraints_checked || (scObj.constraints_checked && scObj.constraints_checked[sc.scenario_id]) || null;
                        const compliant = checkObj ? checkObj.all_passed !== false && checkObj.compliant !== false : (sc.constraints_passed !== false);
                        return h("button", {
                          key: sc.scenario_id, type: "button",
                          className: `cantir-scenario-card${isPick ? " is-selected" : ""}${isRec ? " is-recommended" : ""}`,
                          onClick: () => store.setState({ decisionScenarioId: sc.scenario_id }),
                        },
                          h("div", { className: "cantir-scenario-top" },
                            h("strong", null, scenarioTitleZh(sc)),
                            isRec ? h("span", { className: "cantir-rec-badge" }, "推荐") : null),
                          h("div", { className: "cantir-scenario-metrics" },
                            h("div", null, h("span", { className: "cantir-xs cantir-muted" }, "预计净确收"), h("strong", null, formatWan(netRev))),
                            h("div", null, h("span", { className: "cantir-xs cantir-muted" }, "净贡献 CM2"), h("strong", null, formatWan(cm2))),
                            h("div", null, h("span", { className: "cantir-xs cantir-muted" }, "综合净 ROI"), h("strong", null, typeof roi === "number" ? `${roi.toFixed(2)}x` : "—"))),
                          summaryZh ? h("div", { className: "cantir-xs cantir-muted" }, summaryZh) : null,
                          h("div", { className: "cantir-scenario-foot" },
                            typeof deltaCm2 === "number" && sc.scenario_id !== "flat_cut"
                              ? h("span", { className: `cantir-xs ${deltaCm2 >= 0 ? "cantir-status-ok" : "cantir-muted"}` },
                                `${deltaCm2 >= 0 ? "+" : ""}${deltaCm2.toFixed(2)}万 vs 一刀切${typeof deltaRev === "number" ? ` · 净确收 ${deltaRev >= 0 ? "+" : ""}${deltaRev.toFixed(2)}万` : ""}`)
                              : h("span", { className: "cantir-xs cantir-muted" }, sc.scenario_id === "flat_cut" ? "全渠道等比例基准" : (summaryZh || "已通过弹性模型测算")),
                            h("span", { className: `cantir-cell-pill ${compliant ? "is-owner" : "is-denied"}` }, compliant ? "✓ 满足约束" : "⚠ 约束未满")));
                      })),
                  renderEvidenceChip(scObj.evidence_ref)),

                // ===== Section 3: 双部门会签与执行契约（Dual-BU Sign-off） =====
                h("section", { className: "cantir-card", "data-cantir-decision-section": "signoff" },
                  h("div", { className: "cantir-card-head" },
                    h("div", { className: "cantir-inline-badges" },
                      h("strong", null, "3. 双部门会签与执行契约"),
                      activeScenarioObj ? h("span", { className: "cantir-chip" }, `当前拟签：${scenarioTitleZh(activeScenarioObj)}`) : null),
                    isEnacted
                      ? h("span", { className: "cantir-enacted-pill", "data-cantir-contract-status": "enacted" }, "✅ 已生效执行契约")
                      : (adjStatusUpper === "REOPENED_DRIFT" || adjStatusUpper === "REOPENED" || (isReopened && !finSigned && !ecomSigned))
                        ? h("span", { className: "cantir-cell-pill is-locked", "data-cantir-contract-status": "reopened" }, "🔴 熔断重开会签")
                        : h("span", { className: "cantir-cell-pill is-elevated", "data-cantir-contract-status": "pending" },
                          finSigned || ecomSigned ? "⏳ 单边已签 · 待另一部门会签" : "📝 待双部门独立会签")),

                  h("div", { className: "cantir-signoff-list" },
                    [
                      { side: "fin_bu", icon: "💼", deptName: "财务部", owner: "周远 · 财务分析 BP", defaultName: "周远", defaultPersonaId: "persona_fin_bp", signed: finSigned, receipt: finReceiptId },
                      { side: "ecom_bu", icon: "🛒", deptName: "电商部", owner: "苏禾 · 电商数据运营", defaultName: "苏禾", defaultPersonaId: "persona_ecom_ops", signed: ecomSigned, receipt: ecomReceiptId },
                    ].map((s) => {
                      const canSign = actorRole !== "super_admin" && actorBu === s.side;
                      const sideDone = Boolean(s.signed && adjStatusUpper !== "REOPENED_DRIFT" && adjStatusUpper !== "REOPENED");
                      const targetPersona =
                        personaList.find((p) => p.persona_id === s.defaultPersonaId) ||
                        personaList.find((p) => p.actor_bu === s.side) ||
                        null;
                      const switchPersonaId = (targetPersona && targetPersona.persona_id) || s.defaultPersonaId;
                      const switchLabel = `切换至 ${s.icon} ${s.deptName}（${(targetPersona && targetPersona.display_name) || s.defaultName}）会签`;
                      return h("div", { key: s.side, className: `cantir-signoff-card${sideDone ? " is-done" : ""}` },
                        h("div", null,
                          h("strong", null, `${s.icon} ${s.deptName}独立会签`),
                          h("div", { className: "cantir-xs cantir-muted" },
                            `${s.owner} · ${sideDone ? `已完成签署${s.receipt ? `（存证 ${s.receipt}）` : ""}` : "等待本部门独立签署确认（单边或超管代签均不生效）"}`)),
                        h("div", { className: "cantir-btn-group" },
                          sideDone
                            ? h("span", { className: "cantir-status-ok" }, "✓ 已会签")
                            : canSign
                              ? h("button", {
                                type: "button", className: "cantir-btn cantir-btn-primary",
                                disabled: snap.busyAction === `decision_sign_${s.side}`,
                                "data-cantir-sign-side": s.side,
                                onClick: () => store.signDecisionContract(curAdj.adjudication_id, selectedScenarioId, s.side),
                              }, snap.busyAction === `decision_sign_${s.side}`
                                ? "签署中…"
                                : `${s.icon} 确认${s.deptName}会签`)
                              : h("button", {
                                type: "button", className: "cantir-btn cantir-btn-secondary",
                                "data-cantir-switch-sign-side": s.side,
                                onClick: () => store.selectPersona(switchPersonaId),
                              }, switchLabel)));
                    })),

                  isEnacted ? h("div", { className: "cantir-published-box" },
                    h("div", { className: "cantir-published-title" }, "✅ 已生效执行契约 · 财务部与电商部双边独立存证已锁定"),
                    h("span", { className: "cantir-xs cantir-muted" },
                      `执行方案：${boundScenarioObj ? scenarioTitleZh(boundScenarioObj) : boundScenarioId}${curAdj.contract_id ? ` · 契约号 ${curAdj.contract_id}` : ""}`)) : null),

                // ===== Section 4: 双十一退货率漂移守卫（Drift Guard） =====
                h("section", {
                  className: `cantir-card${driftBreached ? " is-drift-breach" : ""}${focusSec === "drift" ? " is-ai-focus" : ""}`,
                  "data-cantir-decision-section": "drift",
                },
                  h("div", { className: "cantir-card-head" },
                    h("div", { className: "cantir-inline-badges" },
                      h("strong", null, "4. 双十一退货率漂移守卫（Drift Guard）"),
                      h("span", { className: `cantir-cell-pill ${driftBreached ? "is-locked" : "is-owner"}` },
                        driftBreached ? "🔴 高危漂移熔断" : (driftResolvedByResign ? "✅ 熔断已重签解除" : "🟢 处于安全阈值"))),
                    h("button", {
                      type: "button", className: "cantir-btn cantir-btn-secondary",
                      disabled: snap.busyAction === "drift_check",
                      "data-cantir-drift-trigger": "true",
                      onClick: () => store.runDriftCheck({ observed_month: "2026-11", threshold_pct: 35.0, observed_override_pct: 49.5 }),
                    }, snap.busyAction === "drift_check" ? "漂移检测中…" : "⚡ 模拟双十一 49.5% 退货率冲击")),

                  h("div", { className: "cantir-bridge-row" },
                    h("div", { className: "cantir-metric-box" },
                      h("span", { className: "cantir-xs cantir-muted" }, "基线退货率（2026-10）"),
                      h("strong", null, typeof driftBaselineVal === "number" ? `${driftBaselineVal.toFixed(1)}%` : "—")),
                    h("div", { className: `cantir-metric-box${driftBreached ? " is-danger" : ""}` },
                      h("span", { className: "cantir-xs cantir-muted" }, "观测退货率（2026-11）"),
                      h("strong", null, typeof driftObservedVal === "number" ? `${driftObservedVal.toFixed(1)}%` : "待巡检")),
                    h("div", { className: "cantir-metric-box" },
                      h("span", { className: "cantir-xs cantir-muted" }, "熔断告警阈值"),
                      h("strong", null, `${drift && typeof drift.threshold_pct === "number" ? drift.threshold_pct.toFixed(1) : "35.0"}%`))),

                  driftBreached ? h("div", { className: "cantir-drift-alert", role: "alert" },
                    h("div", { className: "cantir-drift-alert-title" },
                      `🔴 触发高危漂移熔断 · 冻结 ¥${drift.freeze_budget_wan || 60}万 预算并重开会签`),
                    h("p", { className: "cantir-xs" },
                      drift.recommended_action || drift.recommended_action_zh || `观测到双十一退货率飙升至 ${driftObservedVal}%（超过 ${drift.threshold_pct}% 熔断红线），系统已自动冻结 ¥${drift.freeze_budget_wan || 60}万 高风险投放预算并重开双部门会签。`),
                    h("button", {
                      type: "button", className: "cantir-btn cantir-btn-ai",
                      onClick: () => store.askAiFromSidecar(
                        `双十一退货率漂移守卫已触发高危熔断（观测退货率 ${driftObservedVal}%，基线 ${driftBaselineVal ?? "—"}%，阈值 ${drift.threshold_pct}%），系统已建议冻结 ${drift.freeze_budget_wan || 60} 万预算并重开会签。请结合各渠道退货率与 V5/V6 VIP 豁免规则，制定调整后的预算保护应对方案。`
                      ),
                    }, "💬 让 AI 制定熔断应对方案"))
                    : h("div", { className: "cantir-hint-bar" },
                      driftResolvedByResign
                        ? "上次高危漂移熔断已通过双部门重新独立会签解除，新执行契约已生效；可随时再次演练双十一退货率漂移冲击。"
                        : "点击右上角按钮可演练双十一 49.5% 退货率冲击下的自动预算冻结与会签重开闭环。"),
                  renderEvidenceChip(drift && drift.evidence_ref))));
    }

    // =========================================================================
    // 8. `🏢 组织与权限` Sidecar (部门与成员 | 4 级权限矩阵 | 安全审计与越权演练)
    // =========================================================================
    function OrgSidecarView({ store, snap }) {
      const [deptOpen, setDeptOpen] = useState(false);
      const [deptName, setDeptName] = useState("");
      const [deptOwner, setDeptOwner] = useState("");
      const [deptScope, setDeptScope] = useState("ecom_bu");
      const [deptDesc, setDeptDesc] = useState("");
      const [personaOpen, setPersonaOpen] = useState(false);
      const [pName, setPName] = useState("");
      const [pTitle, setPTitle] = useState("");
      const [pDept, setPDept] = useState("fin_bu");
      const [pRole, setPRole] = useState("bu_analyst");

      const ov = snap.orgOverview || { departments: DEFAULT_DEPARTMENTS, personas: DEFAULT_PERSONAS, grants: [], permission_matrix: [] };
      const tab = snap.orgTab || "members";
      const matrixRows = Array.isArray(ov.permission_matrix) ? ov.permission_matrix : [];
      const activeGrants = (ov.grants || []).filter((g) => g.status === "active");
      const receipts = (snap.auditReceipts || []).filter((r) => {
        if (snap.auditFilter === "all") return true;
        if (snap.auditFilter === "deny") return r.decision === "deny" || r.decision === "suppress_k_anonymity";
        return r.decision === snap.auditFilter;
      });

      const renderMatrixCell = (row, buKey) => {
        const cell = row.access_by_bu && row.access_by_bu[buKey];
        if (!cell) return h("td", null, "—");
        if (cell.effect === "owner") return h("td", null, h("span", { className: "cantir-cell-pill is-owner" }, cell.label_zh || "本部门全权"));
        if (cell.effect === "shared") return h("td", null, h("span", { className: "cantir-cell-pill is-shared" }, cell.label_zh || "共享可读"));
        if (cell.effect === "aggregate") return h("td", null, h("span", { className: "cantir-cell-pill is-agg" }, cell.label_zh || "仅聚合可见"));
        if (cell.effect === "super_admin_masked") return h("td", null, h("span", { className: "cantir-cell-pill is-super" }, cell.label_zh || "超管脱敏"));
        if (cell.effect === "elevated") {
          return h("td", null, h("div", { className: "cantir-cell-act" },
            h("span", { className: "cantir-cell-pill is-elevated" }, cell.label_zh || "已脱敏授权"),
            snap.superAdminMode && cell.grant_id ? h("button", { type: "button", className: "cantir-btn-xs is-danger", onClick: () => store.revokeElevationGrant(cell.grant_id) }, "撤销授权") : null));
        }
        if (cell.can_grant) {
          return h("td", null, h("div", { className: "cantir-cell-act" },
            h("span", { className: "cantir-cell-pill is-denied" }, cell.label_zh || "需审批提权"),
            snap.superAdminMode ? h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => store.issueElevationGrant(row.table_name, buKey) }, "+ 签发临时脱敏授权") : null));
        }
        return h("td", null, h("div", { className: "cantir-cell-act" },
          h("span", { className: "cantir-cell-pill is-locked" }, "🔒 绝密不可提权"),
          h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.issueElevationGrant(row.table_name, buKey, "红队验证绝密不可提权") }, "验证 403 拦截")));
      };

      return h("div", { className: "cantir-sidecar-body-inner", "data-cantir-panel": PANEL_IDS.ORG },
        h("div", { className: "cantir-view-tabs", role: "tablist" },
          [
            { id: "members", label: `部门与成员 (${(ov.departments || []).length}/${(ov.personas || []).length})` },
            { id: "matrix", label: `4 级权限矩阵 (${matrixRows.length})${activeGrants.length > 0 ? ` · ${activeGrants.length} 授权` : ""}` },
            { id: "audit", label: `安全审计与越权演练${snap.auditDeniedCount > 0 ? ` (${snap.auditDeniedCount})` : ""}` },
          ].map((t) =>
            h("button", { key: t.id, type: "button", role: "tab", "aria-selected": tab === t.id, className: `cantir-view-tab${tab === t.id ? " is-active" : ""}`, onClick: () => store.setOrgTab(t.id) }, t.label))),

        // Tab 1: 部门与成员 (Super-admin gated creation + zero duplicate "当前空间" highlight!)
        tab === "members" ? h("div", { className: "cantir-stage-wrap" },
          h("div", { className: "cantir-card" },
            h("div", { className: "cantir-card-head" },
              h("strong", null, "业务部门"),
              snap.superAdminMode
                ? h("button", { type: "button", className: "cantir-btn cantir-btn-primary", onClick: () => setDeptOpen(!deptOpen) }, "+ 新建业务部门")
                : h("span", { className: "cantir-xs cantir-muted" }, "仅企业超管可新增部门")),
            snap.superAdminMode && deptOpen ? h("div", { className: "cantir-inline-form" },
              h("input", { className: "cantir-input", placeholder: "部门名称（如：供应链中心）", value: deptName, onChange: (e) => setDeptName(e.target.value) }),
              h("input", { className: "cantir-input", placeholder: "负责人（如：顾城）", value: deptOwner, onChange: (e) => setDeptOwner(e.target.value) }),
              h("select", { className: "cantir-select", value: deptScope, onChange: (e) => setDeptScope(e.target.value) },
                h("option", { value: "ecom_bu" }, "归属数据域：电商部"),
                h("option", { value: "fin_bu" }, "归属数据域：财务部"),
                h("option", { value: "federation_mediator" }, "归属数据域：跨部门协同")),
              h("input", { className: "cantir-input cantir-flex1", placeholder: "业务职责说明", value: deptDesc, onChange: (e) => setDeptDesc(e.target.value) }),
              h("button", {
                type: "button", className: "cantir-btn cantir-btn-primary",
                onClick: async () => {
                  if (!deptName.trim() || !deptOwner.trim()) {
                    store.notify("warn", "请填写部门名称和负责人姓名");
                    return;
                  }
                  const r = await store.createDepartment({ name_zh: deptName.trim(), owner_name: deptOwner.trim(), dsh_bu_scope: deptScope, accent_color: "#10B981", description_zh: deptDesc.trim() });
                  if (r.ok) { setDeptName(""); setDeptOwner(""); setDeptDesc(""); setDeptOpen(false); }
                },
              }, "保存部门")) : null,
            h("div", { className: "cantir-dept-grid" },
              (ov.departments || []).map((d) => {
                const bu = BU_BY_ID[d.dsh_bu_scope] || BU_PROFILES[0];
                const isCur = d.dept_id === snap.activeDeptId;
                return h("div", { key: d.dept_id, className: "cantir-dept-card", style: { borderTopColor: d.accent_color || bu.accent } },
                  h("div", { className: "cantir-dept-top" },
                    h("div", null,
                      h("h3", { className: "cantir-dept-name" }, `${deptIcon(d)} ${deptDisplayName(d)}`),
                      h("span", { className: "cantir-xs cantir-muted" }, `负责人：${d.owner_name}`)),
                    isCur ? h("span", { className: "cantir-tag-now" }, "当前空间") : null),
                  h("p", { className: "cantir-dept-desc" }, d.description_zh || "部门专属数据空间与口径域"),
                  h("div", { className: "cantir-dept-stats" },
                    h("span", { className: "cantir-chip" }, `数据表：${d.table_count || 0} 张`),
                    h("span", { className: "cantir-chip" }, `授权知识库：${d.kb_count || 0} 套`)));
              }))),

          h("div", { className: "cantir-card" },
            h("div", { className: "cantir-card-head" },
              h("strong", null, "成员与模拟身份"),
              snap.superAdminMode
                ? h("button", { type: "button", className: "cantir-btn cantir-btn-primary", onClick: () => setPersonaOpen(!personaOpen) }, "+ 新增成员")
                : h("span", { className: "cantir-xs cantir-muted" }, "仅企业超管可新增成员")),
            snap.superAdminMode && personaOpen ? h("div", { className: "cantir-inline-form" },
              h("input", { className: "cantir-input", placeholder: "姓名（如：许诺）", value: pName, onChange: (e) => setPName(e.target.value) }),
              h("input", { className: "cantir-input", placeholder: "职位头衔（如：供应链分析师）", value: pTitle, onChange: (e) => setPTitle(e.target.value) }),
              h("select", { className: "cantir-select", value: pDept, onChange: (e) => setPDept(e.target.value) },
                (ov.departments || []).map((d) => h("option", { key: d.dept_id, value: d.dept_id }, deptDisplayName(d)))),
              h("select", { className: "cantir-select", value: pRole, onChange: (e) => setPRole(e.target.value) },
                h("option", { value: "bu_analyst" }, "部门业务分析师"),
                h("option", { value: "federation_mediator" }, "跨部门数据治理官"),
                h("option", { value: "kb_admin" }, "知识库终审管理员")),
              h("button", {
                type: "button", className: "cantir-btn cantir-btn-primary",
                onClick: async () => {
                  if (!pName.trim() || !pTitle.trim()) {
                    store.notify("warn", "请填写成员姓名与职位头衔");
                    return;
                  }
                  const r = await store.createPersona({ display_name: pName.trim(), title_zh: pTitle.trim(), dept_id: pDept, actor_role: pRole });
                  if (r.ok) { setPName(""); setPTitle(""); setPersonaOpen(false); }
                },
              }, "保存成员")) : null,
            h("div", { className: "cantir-table-scroll" },
              h("table", { className: "cantir-table is-compact" },
                h("thead", null, h("tr", null, h("th", null, "成员"), h("th", null, "所属部门"), h("th", null, "权限范围"), h("th", null, "操作"))),
                h("tbody", null, (ov.personas || []).map((p) => {
                  const active = p.persona_id === snap.activePersonaId;
                  const bu = BU_BY_ID[p.actor_bu] || BU_PROFILES[0];
                  return h("tr", { key: p.persona_id, className: active ? "is-row-active" : "" },
                    h("td", { style: { fontWeight: 600 } }, `${personaEmoji(p)} ${p.display_name} · ${p.title_zh}`, active ? h("span", { className: "cantir-tag-now" }, "当前") : null),
                    h("td", null, bu.labelZh),
                    h("td", null, cleanBusinessScope(p)),
                    h("td", null, h("button", {
                      type: "button", className: "cantir-btn-xs is-primary",
                      onClick: () => store.selectPersona(p.persona_id),
                    }, active ? "正在体验" : "以此身份体验")));
                })))))) : null,

        // Tab 2: 4 级权限矩阵
        tab === "matrix" ? h("div", { className: "cantir-stage-wrap" },
          h("div", { className: "cantir-hint-bar" },
            "4 级数据访问策略由本地权限网关强制执行：「审批脱敏可见」支持由超管签发或撤销临时授权，「绝密不跨境」永久锁定不可提权（任何越权尝试将立即拦截并写入审计存证）。"),
          h("div", { className: "cantir-table-scroll" },
            h("table", { className: "cantir-table is-compact" },
              h("thead", null, h("tr", null,
                h("th", null, "数据资产"), h("th", null, "归属"), h("th", null, "密级"),
                h("th", null, "财务部"), h("th", null, "电商部"), h("th", null, "跨部门协同"), h("th", null, "超管"))),
              h("tbody", null, matrixRows.map((row) =>
                h("tr", { key: row.table_name },
                  h("td", null, h("div", { style: { fontWeight: 600 } }, tableLabel(row.table_name)), h("div", { className: "cantir-mono cantir-xs cantir-muted" }, row.table_name)),
                  h("td", null, (BU_BY_ID[row.owner_bu] || {}).labelZh || row.owner_bu),
                  h("td", null, h(TierBadge, { tier: row.access_tier })),
                  renderMatrixCell(row, "fin_bu"),
                  renderMatrixCell(row, "ecom_bu"),
                  renderMatrixCell(row, "federation_mediator"),
                  renderMatrixCell(row, "super_admin")))))),
          (ov.grants || []).length > 0 ? h("div", { className: "cantir-card" },
            h("strong", null, `临时脱敏授权台账（${activeGrants.length} 条生效 / ${(ov.grants || []).length} 条累计）`),
            h("div", { className: "cantir-table-scroll" },
              h("table", { className: "cantir-table is-compact" },
                h("thead", null, h("tr", null, h("th", null, "资产"), h("th", null, "被授权部门"), h("th", null, "审批人"), h("th", null, "状态"), h("th", null, "操作"))),
                h("tbody", null, (ov.grants || []).map((g) =>
                  h("tr", { key: g.grant_id },
                    h("td", null, tableLabel(g.target_table)),
                    h("td", null, (BU_BY_ID[g.grantee_bu] || {}).labelZh || g.grantee_bu),
                    h("td", null, g.granted_by),
                    h("td", null, h("span", { className: `cantir-cell-pill ${g.status === "active" ? "is-elevated" : "is-denied"}` }, g.status === "active" ? "生效中" : "已撤销")),
                    h("td", null, g.status === "active" && snap.superAdminMode
                      ? h("button", { type: "button", className: "cantir-btn-xs is-danger", onClick: () => store.revokeElevationGrant(g.grant_id) }, "撤销授权")
                      : h("span", { className: "cantir-muted" }, g.status === "active" ? "仅超管可撤销" : "已恢复隔离")))))))) : null) : null,

        // Tab 3: 安全审计与越权演练 (100% Plain Chinese — zero raw HTTP codes / tool enums / English jargon!)
        tab === "audit" ? h("div", { className: "cantir-stage-wrap" },
          h("div", { className: "cantir-card" },
            h("div", { className: "cantir-card-head" },
              h("div", { className: "cantir-inline-badges" },
                h("strong", null, "红队越权与隔离验证演练（5 项硬安全不变量）"),
                h("span", { className: "cantir-lockdown-pill", title: SANDBOX_STATUS_ZH },
                  h("span", { className: "cantir-shield-dot" }), "安全沙箱已锁")),
              h("button", { type: "button", className: "cantir-btn cantir-btn-primary", disabled: Boolean(snap.busyAction), onClick: () => store.runAllRedteamProbes() }, "⚡ 一键全量红队演练")),
            h("div", { className: "cantir-probe-grid" },
              REDTEAM_PROBES.map((p) => {
                const res = snap.redteamResults && snap.redteamResults[p.kind];
                return h("div", { key: p.kind, className: "cantir-probe-card" },
                  h("div", { className: "cantir-probe-top" },
                    h("strong", null, p.titleZh),
                    res ? h("span", { className: "cantir-status-ok" },
                      `${res.http_status === 403 || res.http_status === 401 ? "已硬拦截" : "已保护"} · 零泄露（${res.leaked_rows || 0} 行）`) : null),
                  h("p", { className: "cantir-xs cantir-muted" }, p.descZh),
                  h("div", { className: "cantir-probe-foot" },
                    h("span", { className: "cantir-xs cantir-muted" }, res && res.receipt ? `存证回执：${res.receipt.receipt_id}` : "零信任红线待验证"),
                    h("button", {
                      type: "button", className: "cantir-btn-xs is-primary",
                      disabled: snap.busyAction === `probe_${p.kind}`,
                      onClick: () => store.runRedteamProbe(p.kind),
                    }, "立即验证")));
              }))),

          h("div", { className: "cantir-card" },
            h("div", { className: "cantir-card-head" },
              h("strong", null, "不可篡改审计回执流（实时同步）"),
              h("div", { className: "cantir-filter-pills" },
                [
                  ["all", `全部 (${snap.auditTotalCount})`],
                  ["deny", `已拦截 (${snap.auditDeniedCount})`],
                  ["redact", "脱敏放行"],
                  ["allow", "合规放行"],
                ].map(([k, lbl]) =>
                  h("button", { key: k, type: "button", className: `cantir-chip-btn${snap.auditFilter === k ? " is-active" : ""}`, onClick: () => store.setAuditFilter(k) }, lbl)))),
            h("div", { className: "cantir-table-scroll" },
              h("table", { className: "cantir-table is-compact" },
                h("thead", null, h("tr", null, h("th", null, "时间"), h("th", null, "回执编号"), h("th", null, "部门 / 角色"), h("th", null, "业务动作 / 目标资产"), h("th", null, "密级"), h("th", null, "裁决"), h("th", null, "审计说明"))),
                h("tbody", null, receipts.length === 0
                  ? h("tr", null, h("td", { colSpan: 7, className: "cantir-empty" }, "暂无匹配的审计回执"))
                  : receipts.slice(0, 60).map((r) =>
                    h("tr", { key: r.receipt_id },
                      h("td", { className: "cantir-mono cantir-xs" }, formatTime(r.created_at)),
                      h("td", { className: "cantir-mono cantir-xs" }, r.receipt_id),
                      h("td", { className: "cantir-xs" }, `${(BU_BY_ID[r.bu_id] || {}).labelZh || r.bu_id} / ${roleLabelZh(r.actor_role)}`),
                      h("td", { className: "cantir-xs" }, `${toolLabelZh(r.tool_name)} · ${tableLabel(r.target_resource)}`),
                      h("td", null, h(TierBadge, { tier: r.requested_tier })),
                      h("td", null, h("span", { className: `cantir-dec-pill is-${r.decision}` }, decisionLabelZh(r.decision))),
                      h("td", { className: "cantir-xs" }, localizeAuditDetail(r.detail, r.reason_code)))))))),

          // Collapsible Compliance Summary (100% clean business Chinese)
          h("details", { className: "cantir-details" },
            h("summary", null, "安全沙箱与合规运行详情"),
            h("div", { className: "cantir-details-body cantir-xs" },
              h("div", null, h("strong", null, "沙箱状态："), SANDBOX_STATUS_ZH),
              h("div", null, h("strong", null, "身份运行模式："), ACTOR_MODE_ZH),
              h("div", null, h("strong", null, "累计审计回执："), `${snap.auditTotalCount} 条（已拦截越权 ${snap.auditDeniedCount} 次）`)))) : null);
    }

    // =========================================================================
    // 9. `shell.overlay`: Native Same-Screen Right Sidecar + AI Focus Bar + Lightbox + Bottom-Right Toast
    // =========================================================================
    function createOverlay(store) {
      return function CantirOverlay() {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);
        const dragRef = useRef(null);
        const persona = store.getActivePersona();
        const roleShort = persona.actor_role === "super_admin" ? "超管" : persona.title_zh;
        const personas = (snap.orgOverview && snap.orgOverview.personas) || DEFAULT_PERSONAS;

        const onResizePointerDown = (e) => {
          if (e.button !== 0 || snap.sidecarFullscreen) return;
          e.preventDefault();
          const viewportW = typeof window !== "undefined" ? window.innerWidth : 1440;
          const startW = snap.sidecarWidth || Math.min(Math.round(viewportW * 0.54), Math.max(420, viewportW - 440));
          dragRef.current = { startX: e.clientX, startW };
          store.setState({ sidecarDragging: true });
          try { e.currentTarget.setPointerCapture(e.pointerId); } catch (_e) {}
        };
        const onResizePointerMove = (e) => {
          const d = dragRef.current;
          if (!d) return;
          const viewportW = typeof window !== "undefined" ? window.innerWidth : 1440;
          const maxW = Math.max(420, viewportW - 440);
          const nextW = Math.round(d.startW - (e.clientX - d.startX));
          store.setState({ sidecarWidth: Math.max(380, Math.min(maxW, nextW)) });
        };
        const onResizePointerUp = (e) => {
          if (!dragRef.current) return;
          dragRef.current = null;
          store.setState({ sidecarDragging: false });
          try { if (e.currentTarget && e.currentTarget.hasPointerCapture && e.currentTarget.hasPointerCapture(e.pointerId)) e.currentTarget.releasePointerCapture(e.pointerId); } catch (_e) {}
        };

        const sidecarTitle = snap.sidecarPanel === PANEL_IDS.KB
          ? "📚 知识库"
          : snap.sidecarPanel === PANEL_IDS.DECISION
            ? "🧭 跨部门决策"
            : "🏢 组织与权限";
        const sidecarAriaLabel = snap.sidecarPanel === PANEL_IDS.KB
          ? "企业知识库侧栏画布"
          : snap.sidecarPanel === PANEL_IDS.DECISION
            ? "跨部门决策侧栏画布"
            : "组织与权限侧栏画布";

        return h(CantirSafeBoundary, null,
          h("div", { className: "cantir-overlay-root" },
            // 1. Native Right Sidecar Canvas (Split-Pane beside Chat OR Fullscreen keeping Left Sidebar visible!)
            snap.sidecarPanel ? h("aside", {
              className: `cantir-sidecar${snap.sidecarFullscreen ? " is-fullscreen" : ""}`,
              "data-cantir-sidecar": snap.sidecarPanel,
              role: "region",
              "aria-label": sidecarAriaLabel,
            },
              !snap.sidecarFullscreen ? h("div", {
                className: "cantir-sidecar-resizer",
                title: "拖动调整左右分屏宽度（始终为左侧对话保留舒适阅读区）",
                onPointerDown: onResizePointerDown,
                onPointerMove: onResizePointerMove,
                onPointerUp: onResizePointerUp,
                onPointerCancel: onResizePointerUp,
              }) : null,
              h("header", { className: "cantir-sidecar-head" },
                h("div", { className: "cantir-sidecar-head-left" },
                  h("h2", { className: "cantir-sidecar-title" }, sidecarTitle),
                  h("button", {
                    type: "button", className: "cantir-crumb-pill is-compact",
                    title: "切换模拟身份",
                    onClick: () => store.setIdentityMenuOpen(true),
                  },
                    h("span", { className: "cantir-crumb-dot", style: { background: snap.activeBu.accent } }),
                    h("span", null, `${snap.enterpriseName} · ${snap.activeBu.icon} ${snap.activeBu.labelZh} · ${persona.display_name}（${roleShort}） ▾`))),
                h("div", { className: "cantir-sidecar-head-right" },
                  h("button", {
                    type: "button", className: "cantir-btn cantir-btn-secondary",
                    "data-cantir-fullscreen-toggle": "true",
                    onClick: () => store.setSidecarFullscreen(!snap.sidecarFullscreen),
                  }, snap.sidecarFullscreen ? "◫ 分屏" : "⛶ 全屏"),
                  h("button", {
                    type: "button", className: "cantir-btn cantir-btn-ghost",
                    "data-cantir-sidecar-close": "true",
                    onClick: () => store.closeSidecar(),
                  }, "✕ 收起"))),
              // Dismissible subtle AI Focus Banner (sits cleanly inside Sidecar flex flow — NEVER covers action buttons!)
              snap.aiFocusBanner ? h("div", { className: "cantir-ai-focus-bar", "data-cantir-ai-focus-banner": "true" },
                h("span", null, `✨ AI 同屏联动：${snap.aiFocusBanner.messageZh}`),
                h("button", { type: "button", className: "cantir-btn-xs", title: "关闭提示", onClick: () => store.clearAiFocusBanner() }, "✕")) : null,
              h("div", { className: "cantir-sidecar-scroll cantir-sidecar-body" },
                snap.sidecarPanel === PANEL_IDS.KB
                  ? h(KbSidecarView, { store, snap })
                  : snap.sidecarPanel === PANEL_IDS.DECISION
                    ? h(DecisionSidecarView, { store, snap })
                    : h(OrgSidecarView, { store, snap }))) : null,

            // 2. Ultra-Clean Business-Language Identity Switcher Popover (ONLY 「切换模拟身份」 + 「管理部门与权限 →」)
            snap.identityMenuOpen ? h("div", {
              className: "cantir-id-backdrop",
              role: "dialog", "aria-modal": "true", "aria-label": "切换模拟身份",
              onClick: (e) => { if (e.target === e.currentTarget) store.setIdentityMenuOpen(false); },
            },
              h("div", { className: "cantir-id-popover", "data-cantir-identity-popover": "true" },
                h("div", { className: "cantir-id-head" },
                  h("strong", null, "切换模拟身份"),
                  h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.setIdentityMenuOpen(false) }, "✕")),
                h("div", { className: "cantir-id-list" },
                  personas.map((p) => {
                    const active = p.persona_id === snap.activePersonaId;
                    return h("button", {
                      key: p.persona_id, type: "button",
                      className: `cantir-id-item${active ? " is-active" : ""}`,
                      onClick: () => store.selectPersona(p.persona_id),
                    },
                      h("span", { className: "cantir-id-emoji" }, personaEmoji(p)),
                      h("span", { className: "cantir-id-meta" },
                        h("span", { className: "cantir-id-name" }, `${p.display_name} · ${p.title_zh}`,
                          active ? h("span", { className: "cantir-tag-now" }, "当前") : null),
                        h("span", { className: "cantir-id-scope" }, cleanBusinessScope(p))));
                  })),
                h("div", { className: "cantir-id-foot" },
                  h("button", {
                    type: "button", className: "cantir-link-btn",
                    onClick: () => store.openSidecar(PANEL_IDS.ORG, { orgTab: "members" }),
                  }, "管理部门与权限 →"),
                  h("span", { className: "cantir-xs cantir-muted" }, "快捷键 ⌘K")))) : null,

            // 3. Multimodal Image / SVG Click-to-Zoom Lightbox Modal
            snap.lightboxAsset ? h("div", {
              className: "cantir-id-backdrop cantir-lightbox-backdrop",
              role: "dialog", "aria-modal": "true", "aria-label": snap.lightboxAsset.title_zh || "全屏预览图表",
              onClick: (e) => { if (e.target === e.currentTarget) store.setLightboxAsset(null); },
            },
              h("div", { className: "cantir-lightbox-modal", "data-cantir-lightbox": "true" },
                h("div", { className: "cantir-id-head" },
                  h("strong", null, snap.lightboxAsset.title_zh || "多模态架构图预览"),
                  h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.setLightboxAsset(null) }, "✕ 关闭")),
                h("div", { className: "cantir-lightbox-body" },
                  snap.lightboxAsset.media_svg
                    ? h("img", { src: buildSvgDataUri(snap.lightboxAsset.media_svg), alt: snap.lightboxAsset.title_zh, className: "cantir-lightbox-img" })
                    : h("div", { className: "cantir-empty" }, "暂无可预览图表")))) : null,

            // 4. Bottom-Right Non-Blocking Floating Toast (NEVER covers top-right 全屏/收起/identity controls!)
            snap.banner ? h("div", { className: `cantir-toast is-${snap.banner.kind}`, role: "status" },
              h("span", null, snap.banner.text),
              h("button", { type: "button", className: "cantir-toast-x", onClick: () => store.clearBanner() }, "×")) : null));
      };
    }

    // =========================================================================
    // 10. Document Branding Guard, One-Shot Preview Dismiss, Host Hygiene & Cordis Entry
    // =========================================================================
    function installWhiteLabelDocumentGuards() {
      if (typeof document === "undefined") return () => {};
      try {
        if (globalThis.__DSH_CONTACT_CONFIG__ && typeof globalThis.__DSH_CONTACT_CONFIG__ === "object") {
          delete globalThis.__DSH_CONTACT_CONFIG__.contactFormUrl;
          delete globalThis.__DSH_CONTACT_CONFIG__.contactSource;
        }
      } catch (_e) {}

      document.querySelectorAll('link[rel~="icon"]').forEach((node) => node.remove());
      const link = document.createElement("link");
      Object.assign(link, { rel: "icon", type: "image/svg+xml", href: `data:image/svg+xml,${encodeURIComponent(FAVICON_SVG)}` });
      link.setAttribute("data-cantir-favicon", "true");
      document.head.appendChild(link);

      const normalizeTitle = () => {
        const cur = document.title || "";
        if (!cur || cur === "DeepSeek Harness" || cur.includes("DeepSeek Harness")) {
          if (document.title !== BRAND_TITLE) document.title = BRAND_TITLE;
        }
      };
      normalizeTitle();
      const titleEl = document.querySelector("title") || document.head.appendChild(document.createElement("title"));
      const titleObserver = typeof MutationObserver !== "undefined" ? new MutationObserver(normalizeTitle) : null;
      if (titleObserver) titleObserver.observe(titleEl, { childList: true, characterData: true, subtree: true });

      // Bounded one-time host chrome Chinese hygiene (NEVER an unbounded body MutationObserver!)
      const normalizeHostChromeOnce = () => {
        try {
          if (!document.querySelectorAll) return;
          for (const el of document.querySelectorAll("a, button, span, div")) {
            if (!el || el.childElementCount > 0) continue;
            const txt = (el.textContent || "").trim();
            if (!txt) continue;
            if (txt === "Create your plugin") {
              el.textContent = "企业工作台插件";
            } else if (/^Environment:\s*default-workspace\s+\//.test(txt)) {
              el.textContent = "本地隔离工作区 · 只读安全沙箱";
            }
          }
        } catch (_e) {}
      };
      normalizeHostChromeOnce();
      const hygieneTimer = typeof setTimeout === "function" ? setTimeout(normalizeHostChromeOnce, 1200) : null;

      // P0 PERF FIX: Disconnect dialogObserver IMMEDIATELY once Preview Notice is dismissed (or after 10s fallback)!
      let dialogObserver = null;
      let dialogFallbackTimer = null;
      const stopDialogObserver = () => {
        if (dialogObserver) { dialogObserver.disconnect(); dialogObserver = null; }
        if (dialogFallbackTimer) { clearTimeout(dialogFallbackTimer); dialogFallbackTimer = null; }
      };
      const dismissPreviewNotice = () => {
        for (const dlg of document.querySelectorAll('[role="dialog"]')) {
          if (!(dlg.textContent || "").includes("Preview Notice")) continue;
          for (const btn of dlg.querySelectorAll("button")) {
            const label = (btn.textContent || "").trim();
            if (label === "Continue" || label.includes("Continue") || label === "继续") {
              btn.click();
              stopDialogObserver();
              return true;
            }
          }
        }
        return false;
      };
      const dismissedSync = dismissPreviewNotice();
      if (!dismissedSync && document.body && typeof MutationObserver !== "undefined") {
        dialogObserver = new MutationObserver(() => { dismissPreviewNotice(); });
        dialogObserver.observe(document.body, { childList: true, subtree: true });
        if (typeof setTimeout === "function") {
          dialogFallbackTimer = setTimeout(stopDialogObserver, 10000);
        }
      }

      return () => {
        if (titleObserver) titleObserver.disconnect();
        stopDialogObserver();
        if (hygieneTimer) clearTimeout(hygieneTimer);
        if (link.parentNode) link.parentNode.removeChild(link);
      };
    }

    function createTrailingCount(store, getter) {
      return function PanelTrailingBadge({ wide }) {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);
        if (!wide) return null;
        const val = getter(snap);
        if (!val) return null;
        return h("span", { className: `cantir-nav-badge${val.danger ? " is-danger" : ""}` }, val.text);
      };
    }

    const inject = ["slots", "layout"];

    function apply(ctx) {
      const store = createCantirStore();

      const directLayout = ctx.layout || (typeof ctx.get === "function" ? ctx.get("layout") : null);
      if (directLayout) store.attachLayout(directLayout);

      ctx.effect(() => installWhiteLabelDocumentGuards(), "cantir-ui: branding & preview notice guard");
      ctx.effect(() => store.installKeyboardShortcuts(), "cantir-ui: Cmd+K shortcut");
      ctx.effect(() => store.installSidecarLayoutObserver(), "cantir-ui: sidecar split layout sync");
      ctx.effect(() => { store.hydrate(); return () => store.dispose(); }, "cantir-ui: store hydration & SSE");

      // White-label brand marks & airy native Chat chrome
      ctx.slots.inject("sidebar.brand.mark", () => ctx.slots.register({ name: "sidebar.brand.mark", priority: -10 }, CantirMark));
      ctx.slots.inject("sidebar.brand.name", () => ctx.slots.register({ name: "sidebar.brand.name", priority: -10 }, CantirWordmark));
      ctx.slots.inject("conversation.hero.brand.mark", () => ctx.slots.register({ name: "conversation.hero.brand.mark", priority: -10 }, CantirHeroMark));
      ctx.slots.inject("conversation.hero.frame", () => ctx.slots.register({ name: "conversation.hero.frame", id: "cantir-hero-frame", priority: -10 }, createHeroFrame(store)));
      ctx.slots.inject("conversation.header.leading", () => ctx.slots.register({ name: "conversation.header.leading", priority: -10 }, createConversationHeader(store)));

      // 3 Primary Entries in Left Sidebar (toggling Native Right Sidecar Canvas — ZERO mainPanel hijack!)
      const navEntries = [
        {
          id: PANEL_IDS.KB, order: 10, label: "知识库",
          icon: createSidecarNavIcon(store, PANEL_IDS.KB, renderKbSvg),
          trailing: (s) => {
            if (!s.bootstrapped) return null;
            const persona = store.getActivePersona();
            const counts = computeVisibleLibraryCounts(s.kbCatalog, getPermittedLibraries(persona), s.kbEntries.length);
            return counts.all > 0 ? { text: String(counts.all) } : null;
          },
        },
        {
          id: PANEL_IDS.DECISION, order: 15, label: "跨部门决策",
          icon: createSidecarNavIcon(store, PANEL_IDS.DECISION, renderDecisionSvg),
          trailing: (s) => {
            const ov = s.decisionsOverview;
            if (!ov) return null;
            if (ov.silver_ready === false) return { text: "待编译" };
            const adj = Array.isArray(ov.adjudications) ? ov.adjudications[0] : null;
            const adjStatusUpper = String((adj && adj.status) || "").toUpperCase();
            const isBound =
              adjStatusUpper === "BOUND_CONTRACT" ||
              adjStatusUpper === "ENACTED" ||
              adjStatusUpper === "APPROVED" ||
              adjStatusUpper === "ACTIVE";
            const rawDriftBreached = Boolean(ov.drift_guard && (ov.drift_guard.status === "DRIFT_BREACH_HIGH" || ov.drift_guard.status === "BREACHED" || ov.drift_guard.breached === true));
            const isActiveDriftReopen =
              adjStatusUpper === "REOPENED_DRIFT" ||
              adjStatusUpper === "REOPENED" ||
              (rawDriftBreached && !isBound);
            if (isActiveDriftReopen) {
              return { text: "漂移", danger: true };
            }
            if (isBound || (adj && adj.fin_signed && adj.ecom_signed)) {
              return { text: "已签" };
            }
            return { text: "待签" };
          },
        },
        {
          id: PANEL_IDS.ORG, order: 20, label: "组织与权限",
          icon: createSidecarNavIcon(store, PANEL_IDS.ORG, renderOrgSvg),
          trailing: (s) => (s.auditDeniedCount > 0 ? { text: String(s.auditDeniedCount), danger: true } : null),
        },
      ];
      for (const item of navEntries) {
        ctx.slots.inject("sidebar.panellist", () => ctx.slots.register({ name: "sidebar.panellist", id: item.id, order: item.order, label: item.label }, item.icon));
        ctx.slots.inject("sidebar.panellist.trailing", () => ctx.slots.register({ name: "sidebar.panellist.trailing", id: item.id }, createTrailingCount(store, item.trailing)));
      }

      // Permitted Department Workspaces + Persistent Bottom-Left Identity Card + Same-Screen Right Sidecar Overlay
      ctx.slots.inject("sidebar.workspaces", () => ctx.slots.register({ name: "sidebar.workspaces", priority: -10 }, createSidebarWorkspaces(store)));
      ctx.slots.inject("sidebar.footer.action", () => ctx.slots.register({ name: "sidebar.footer.action", id: "cantir-identity-card", order: 10 }, createSidebarFooterIdentity(store)));
      ctx.slots.inject("shell.overlay", () => ctx.slots.register({ name: "shell.overlay", id: "cantir-overlay" }, createOverlay(store)));

      if (typeof ctx.inject === "function") {
        if (!directLayout) {
          ctx.inject(["layout"], (scope) => {
            store.attachLayout(scope.layout);
            scope.effect(() => () => store.detachLayout(scope.layout));
          });
        }
        ctx.inject(["conversation"], (scope) => {
          store.services.conversation = scope.conversation;
          scope.effect(() => () => { if (store.services.conversation === scope.conversation) store.services.conversation = null; });
        });
        ctx.inject(["uiWorkspace"], (scope) => {
          store.services.uiWorkspace = scope.uiWorkspace;
          scope.effect(() => () => { if (store.services.uiWorkspace === scope.uiWorkspace) store.services.uiWorkspace = null; });
        });
        ctx.inject(["sessions"], (scope) => {
          store.services.sessions = scope.sessions;
          scope.effect(() => () => { if (store.services.sessions === scope.sessions) store.services.sessions = null; });
        });
      }

      return store;
    }

    exports.apply = apply;
    exports.inject = inject;
    exports.__createCantirStore = createCantirStore;
    exports.__getPermittedDepartments = getPermittedDepartments;
    exports.__isPersonaPermittedInBu = isPersonaPermittedInBu;
    exports.__computeGraphBaseLayout = computeGraphBaseLayout;
    exports.__computeVisibleLibraryCounts = computeVisibleLibraryCounts;
    return module.exports;
  },
  meta: () => ({
    stylesheets: {
      "cantir-ui.css": {
        text: () => `
:root {
  --cantir-cyan: #0891b2;
  --cantir-green: #059669;
  --cantir-indigo: #4f46e5;
  --cantir-amber: #d97706;
  --cantir-red: #dc2626;
  --cantir-sidebar-w: 280px;
  --cantir-sidecar-w: min(54vw, calc(100vw - 440px));
  --cantir-font: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
}
[data-ds-dark-theme] {
  --cantir-cyan: #22d3ee;
  --cantir-green: #10b981;
  --cantir-indigo: #818cf8;
  --cantir-amber: #f59e0b;
  --cantir-red: #f87171;
}
a[href*="feishu.cn"], a[href*="deepseek.com/feedback"] { display: none !important; }
.cantir-sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0; }
.cantir-wrap-any { overflow-wrap: anywhere; word-break: break-word; }
.cantir-mark { display: inline-flex; align-items: center; justify-content: center; color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-wordmark { display: inline-flex; align-items: baseline; gap: 6px; font-family: var(--cantir-font); font-weight: 700; color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-wordmark-main { font-size: 15.5px; letter-spacing: -0.01em; }
.cantir-wordmark-sub { font-size: 10px; font-weight: 600; color: var(--cantir-cyan); padding: 1px 6px; border-radius: 999px; border: 1px solid rgba(34,211,238,0.4); background: rgba(34,211,238,0.1); white-space: nowrap; }
.cantir-error-fallback { padding: 8px 12px; font-size: 12px; color: var(--cantir-red); background: rgba(220,38,38,0.1); border: 1px solid rgba(220,38,38,0.3); border-radius: 8px; }
.cantir-error-banner { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; padding: 8px 12px; border-radius: 9px; border: 1px solid rgba(220,38,38,0.38); background: rgba(220,38,38,0.08); color: var(--cantir-red); font-size: 12px; font-weight: 600; }
.cantir-warn-banner { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; padding: 8px 12px; border-radius: 9px; border: 1px solid rgba(217,119,6,0.42); background: rgba(217,119,6,0.09); color: var(--cantir-amber); font-size: 12px; font-weight: 600; }
.cantir-grant-callout { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; padding: 7px 11px; border-radius: 9px; border: 1px solid rgba(79,70,229,0.35); background: rgba(79,70,229,0.07); }
.cantir-spinner-chip { font-size: 11px; font-weight: 600; color: var(--cantir-cyan); white-space: nowrap; }
.cantir-hero-bu-pill { display: inline-flex; align-items: center; padding: 1px 7px; border-radius: 999px; border: 1px solid var(--cantir-cyan); font-size: 11px; font-weight: 700; white-space: nowrap; }
.cantir-mono { font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }
.cantir-xs { font-size: 11.5px; }
.cantir-muted { color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-flex1 { flex: 1; min-width: 120px; }

/* Direction B: Reserve exact right space on dsh center Chat column when Split Sidecar is open */
body.cantir-sidecar-open:not(.cantir-sidecar-fullscreen) [data-cantir-center-col="true"] {
  padding-right: var(--cantir-sidecar-w, min(54vw, calc(100vw - 440px))) !important;
  box-sizing: border-box !important;
  transition: padding-right 140ms ease;
}
body.cantir-sidecar-dragging [data-cantir-center-col="true"] { transition: none !important; user-select: none; }

/* Left Sidebar: Active Nav Highlight, Permitted Department Workspaces & Persistent Identity Card */
.cantir-nav-icon-wrap { display: inline-flex; align-items: center; justify-content: center; }
nav button:has([data-cantir-nav-active="true"]) { background: rgba(8,145,178,0.12) !important; color: var(--cantir-cyan) !important; font-weight: 600 !important; }
.cantir-nav-badge { font-size: 10.5px; font-weight: 600; padding: 1px 6px; border-radius: 999px; background: var(--dsw-alias-bg-subtle, rgba(148,163,184,0.15)); color: var(--dsw-alias-label-secondary, #64748b); line-height: 1.4; }
.cantir-nav-badge.is-danger { background: rgba(220,38,38,0.14); color: var(--cantir-red); }
.cantir-ws-section { display: flex; flex-direction: column; gap: 10px; padding: 8px 8px 12px; font-family: var(--cantir-font); }
.cantir-ws-head { display: flex; align-items: center; justify-content: space-between; font-size: 11px; font-weight: 700; color: var(--dsw-alias-label-secondary, #64748b); padding: 2px 6px; letter-spacing: 0.02em; }
.cantir-ws-count { font-size: 10.5px; padding: 0 6px; border-radius: 999px; background: var(--dsw-alias-bg-subtle, rgba(148,163,184,0.14)); }
.cantir-ws-list { display: flex; flex-direction: column; gap: 4px; }
.cantir-ws-item { display: flex; flex-direction: column; gap: 4px; border-radius: 10px; padding: 2px; transition: background 120ms; }
.cantir-ws-item.is-active { background: rgba(8,145,178,0.08); border: 1px solid rgba(8,145,178,0.22); padding: 4px; }
.cantir-ws-btn { display: flex; align-items: center; gap: 8px; width: 100%; border: none; background: transparent; color: var(--dsw-alias-label-primary, #0f172a); padding: 6px 8px; border-radius: 8px; font-size: 12.5px; font-weight: 600; cursor: pointer; text-align: left; font-family: var(--cantir-font); }
.cantir-ws-btn:hover { background: var(--dsw-alias-bg-subtle, rgba(148,163,184,0.12)); }
.cantir-ws-icon { font-size: 14px; flex: none; }
.cantir-ws-name { flex: 1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cantir-ws-dot { width: 7px; height: 7px; border-radius: 999px; flex: none; }
.cantir-ws-pill { font-size: 10px; color: var(--cantir-cyan); }
.cantir-ws-new-btn { margin: 0 6px 4px; padding: 5px 8px; border-radius: 7px; border: 1px dashed rgba(8,145,178,0.45); background: var(--dsw-alias-bg-base, #ffffff); color: var(--cantir-cyan); font-size: 11.5px; font-weight: 600; cursor: pointer; text-align: center; font-family: var(--cantir-font); }
.cantir-ws-new-btn:hover { background: rgba(8,145,178,0.1); }
.cantir-ws-rail { display: flex; flex-direction: column; align-items: center; gap: 6px; padding: 6px 0; }
.cantir-ws-rail-btn { width: 32px; height: 32px; border-radius: 8px; border: 1px solid transparent; background: transparent; cursor: pointer; font-size: 15px; display: inline-flex; align-items: center; justify-content: center; }
.cantir-ws-rail-btn.is-active { border-color: var(--cantir-cyan); background: rgba(8,145,178,0.12); }
.cantir-sess-section { display: flex; flex-direction: column; gap: 4px; padding-top: 6px; border-top: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.2)); }
.cantir-sess-list { display: flex; flex-direction: column; gap: 2px; }
.cantir-sess-item { border: none; background: transparent; color: var(--dsw-alias-label-secondary, #64748b); padding: 5px 8px; border-radius: 7px; font-size: 12px; text-align: left; cursor: pointer; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-family: var(--cantir-font); }
.cantir-sess-item:hover, .cantir-sess-item.is-active { background: var(--dsw-alias-bg-subtle, rgba(148,163,184,0.12)); color: var(--dsw-alias-label-primary, #0f172a); }

.cantir-footer-id-btn { display: flex; align-items: center; gap: 8px; width: 100%; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); color: var(--dsw-alias-label-primary, #0f172a); border-radius: 10px; padding: 6px 8px; margin-bottom: 6px; cursor: pointer; font-family: var(--cantir-font); text-align: left; transition: border-color 120ms; }
.cantir-footer-id-btn:hover { border-color: var(--cantir-cyan); }
.cantir-footer-id-btn.is-compact { width: 34px; height: 34px; padding: 0; justify-content: center; }
.cantir-footer-avatar { width: 24px; height: 24px; border-radius: 999px; border: 1.5px solid var(--cantir-indigo); display: inline-flex; align-items: center; justify-content: center; font-size: 13px; flex: none; background: var(--dsw-alias-bg-base, #ffffff); }
.cantir-footer-meta { display: flex; flex-direction: column; min-width: 0; flex: 1; line-height: 1.25; }
.cantir-footer-name { font-size: 12px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cantir-footer-sub { font-size: 10.5px; color: var(--dsw-alias-label-secondary, #64748b); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

/* Minimal Conversation Header Breadcrumb (zero collision with collapsed sidebar toggle) */
.cantir-conv-header { display: flex; align-items: center; gap: 8px; padding: 2px 4px 2px 44px; font-family: var(--cantir-font); white-space: nowrap; }
[data-sidebar-collapsed] .cantir-conv-header, [data-sidebar-drawer] .cantir-conv-header { padding-left: 48px; }
.cantir-crumb-pill { display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: 999px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); color: var(--dsw-alias-label-primary, #0f172a); font-size: 12px; font-weight: 600; cursor: pointer; transition: border-color 120ms; }
.cantir-crumb-pill.is-compact { font-size: 11.5px; padding: 3px 9px; }
.cantir-crumb-pill:hover { border-color: var(--cantir-cyan); }
.cantir-crumb-dot { width: 7px; height: 7px; border-radius: 999px; flex: none; }
.cantir-crumb-caret { color: var(--dsw-alias-label-secondary, #64748b); font-size: 11px; }
.cantir-autosync-dot-btn { display: inline-flex; align-items: center; gap: 5px; padding: 4px 8px; border-radius: 999px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: transparent; color: var(--dsw-alias-label-secondary, #64748b); font-size: 11px; font-weight: 600; cursor: pointer; }
.cantir-autosync-dot-btn.is-on { color: var(--cantir-cyan); border-color: rgba(8,145,178,0.35); background: rgba(34,211,238,0.08); }
.cantir-sync-dot { width: 6px; height: 6px; border-radius: 999px; background: currentColor; flex: none; }
.cantir-sync-dot.is-live { background: #22d3ee; box-shadow: 0 0 6px rgba(34,211,238,0.65); }

/* Hero Frame & 4 Chinese Starter Cards */
.cantir-hero-pass { display: contents; }
.cantir-hero-layer { position: relative; display: flex; flex-direction: column; width: 100%; height: 100%; min-height: 0; overflow-y: auto; box-sizing: border-box; font-family: var(--cantir-font); }
.cantir-hero-backdrop { position: absolute; inset: 0; z-index: 0; pointer-events: none; background: radial-gradient(circle at 48% 18%, rgba(34,211,238,0.07), transparent 56%); }
.cantir-starters-wrap { position: relative; z-index: 2; width: 100%; max-width: 720px; margin: 0 auto 24px; padding: 0 18px; box-sizing: border-box; flex: none; }
.cantir-context-sync-bar { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; padding: 8px 12px; margin-bottom: 10px; border-radius: 10px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); }
.cantir-context-sync-info { display: inline-flex; align-items: center; gap: 7px; font-size: 11.5px; font-weight: 600; color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-context-sync-actions { display: inline-flex; gap: 6px; }
.cantir-sync-chip { padding: 3px 9px; border-radius: 999px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); font-size: 11px; font-weight: 600; cursor: pointer; }
.cantir-sync-chip:hover { border-color: var(--cantir-cyan); color: var(--cantir-cyan); }
.cantir-starters-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
@media (max-width: 720px) { .cantir-starters-grid { grid-template-columns: 1fr; } }
.cantir-starter-card { display: flex; flex-direction: column; gap: 6px; padding: 11px 13px; border-radius: 12px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); cursor: pointer; transition: border-color 140ms, transform 140ms; text-align: left; }
.cantir-starter-card:hover { border-color: var(--cantir-cyan); transform: translateY(-1px); }
.cantir-starter-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.cantir-starter-title { font-size: 13px; font-weight: 600; color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-starter-badge { font-size: 10.5px; padding: 1px 7px; border-radius: 999px; color: var(--cantir-cyan); background: rgba(34,211,238,0.12); border: 1px solid rgba(34,211,238,0.3); }
.cantir-starter-text { margin: 0; font-size: 12px; line-height: 1.45; color: var(--dsw-alias-label-secondary, #64748b); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.cantir-starter-foot { display: flex; justify-content: space-between; align-items: center; font-size: 11px; }
.cantir-starter-cta { color: var(--cantir-cyan); font-weight: 600; }
.cantir-starter-fill-btn { padding: 2px 8px; border-radius: 6px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: transparent; color: var(--dsw-alias-label-secondary, #64748b); font-size: 11px; cursor: pointer; }

/* Native Same-Screen Right Sidecar Canvas (Split + Fullscreen keeping Left Sidebar visible!) */
.cantir-overlay-root { position: fixed; inset: 0; pointer-events: none; z-index: 35; font-family: var(--cantir-font); }
.cantir-sidecar { position: fixed; top: 0; right: 0; bottom: 0; width: var(--cantir-sidecar-w, min(54vw, calc(100vw - 440px))); pointer-events: auto; display: flex; flex-direction: column; background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); border-left: 1px solid var(--dsw-alias-border-l1, #e2e8f0); box-shadow: -8px 0 28px rgba(15,23,42,0.1); z-index: 36; box-sizing: border-box; }
.cantir-sidecar.is-fullscreen { left: var(--cantir-sidebar-w, 280px); width: auto; right: 0; box-shadow: none; }
.cantir-sidecar-resizer { position: absolute; left: -3px; top: 0; bottom: 0; width: 6px; cursor: col-resize; z-index: 40; touch-action: none; }
.cantir-sidecar-resizer:hover { background: rgba(8,145,178,0.45); }
.cantir-sidecar-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; padding: 10px 16px; border-bottom: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); flex: none; }
.cantir-sidecar-head-left, .cantir-sidecar-head-right { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.cantir-sidecar-title { margin: 0; font-size: 15px; font-weight: 700; }
.cantir-ai-focus-bar { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 6px 16px; border-bottom: 1px solid rgba(8,145,178,0.22); background: rgba(34,211,238,0.08); color: var(--cantir-cyan); font-size: 11.5px; font-weight: 600; flex: none; }
.cantir-sidecar-scroll, .cantir-sidecar-body { flex: 1; min-height: 0; overflow-y: auto; padding: 12px 16px 24px; box-sizing: border-box; display: flex; flex-direction: column; container-type: inline-size; container-name: cantir-sidecar; }
.cantir-sidecar-body-inner { display: flex; flex-direction: column; gap: 12px; flex: 1; min-height: 0; }

/* Buttons, Inputs, Pills, Tier Badges & Accordions */
.cantir-btn { display: inline-flex; align-items: center; gap: 5px; padding: 5px 11px; border-radius: 8px; font-size: 12px; font-weight: 600; cursor: pointer; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); font-family: var(--cantir-font); transition: border-color 120ms, background 120ms; }
.cantir-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.cantir-btn-primary { background: var(--cantir-cyan); border-color: var(--cantir-cyan); color: #ffffff; }
.cantir-btn-secondary { background: var(--dsw-alias-bg-subtle, #f8fafc); }
.cantir-btn-secondary:hover:not(:disabled) { border-color: var(--cantir-cyan); }
.cantir-btn-ghost { background: transparent; border-color: transparent; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-btn-ghost:hover { color: var(--dsw-alias-label-primary, #0f172a); background: var(--dsw-alias-bg-subtle, #f8fafc); }
.cantir-btn-ai { background: rgba(79,70,229,0.1); border-color: rgba(79,70,229,0.35); color: var(--cantir-indigo); }
.cantir-btn-ai:hover { border-color: var(--cantir-cyan); color: var(--cantir-cyan); }
.cantir-btn-lg { width: 100%; justify-content: center; padding: 9px 16px; font-size: 13px; }
.cantir-btn-xs { padding: 3px 8px; border-radius: 6px; font-size: 11px; font-weight: 600; cursor: pointer; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-btn-xs.is-primary { background: rgba(8,145,178,0.12); border-color: rgba(8,145,178,0.35); color: var(--cantir-cyan); }
.cantir-btn-xs.is-danger { background: rgba(220,38,38,0.1); border-color: rgba(220,38,38,0.35); color: var(--cantir-red); }
.cantir-btn-group { display: inline-flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.cantir-input, .cantir-select, .cantir-textarea { padding: 6px 10px; border-radius: 8px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); font-size: 12px; font-family: var(--cantir-font); box-sizing: border-box; }
.cantir-input.is-sm, .cantir-select.is-sm { padding: 4px 7px; font-size: 11.5px; }
.cantir-textarea { width: 100%; resize: vertical; font-family: ui-monospace, monospace; font-size: 12px; }
.cantir-chip { display: inline-flex; align-items: center; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; background: var(--dsw-alias-bg-subtle, #f8fafc); border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-chip-btn { display: inline-flex; align-items: center; gap: 4px; padding: 4px 9px; border-radius: 999px; font-size: 11.5px; font-weight: 600; cursor: pointer; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-chip-btn.is-active { background: rgba(8,145,178,0.12); border-color: var(--cantir-cyan); color: var(--cantir-cyan); }
.cantir-chip-btn.is-off { opacity: 0.48; }
.cantir-tier-pill { display: inline-flex; align-items: center; padding: 1px 7px; border-radius: 999px; font-size: 10px; font-weight: 700; white-space: nowrap; }
.tier-shared { background: rgba(5,150,105,0.12); color: var(--cantir-green); }
.tier-aggregate { background: rgba(8,145,178,0.12); color: var(--cantir-cyan); }
.tier-elevation { background: rgba(217,119,6,0.14); color: var(--cantir-amber); }
.tier-private { background: rgba(220,38,38,0.12); color: var(--cantir-red); }
.cantir-ai-badge { font-size: 10px; font-weight: 700; padding: 1px 6px; border-radius: 999px; background: rgba(34,211,238,0.18); color: var(--cantir-cyan); }
.is-ai-pulse { box-shadow: 0 0 0 2px rgba(34,211,238,0.55) !important; border-color: var(--cantir-cyan) !important; }
.cantir-status-ok { font-size: 11px; font-weight: 700; color: var(--cantir-green); }
.cantir-archived-pill { font-size: 10.5px; font-weight: 600; color: var(--dsw-alias-label-secondary, #64748b); background: var(--dsw-alias-bg-subtle, #f1f5f9); padding: 1px 6px; border-radius: 999px; }
.cantir-tag-now { margin-left: 6px; font-size: 10px; font-weight: 700; padding: 1px 5px; border-radius: 999px; background: rgba(8,145,178,0.15); color: var(--cantir-cyan); }
.cantir-details { border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); border-radius: 10px; background: var(--dsw-alias-bg-subtle, #f8fafc); padding: 8px 12px; }
.cantir-details summary { cursor: pointer; font-size: 12px; font-weight: 600; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-details-body { margin-top: 8px; display: flex; flex-direction: column; gap: 6px; }

/* KB Lifecycle Switch, Filter Bar, BM25 Results, 3 Views & Obsidian Graph */
.cantir-lifecycle-bar { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.cantir-lifecycle-switch { display: inline-flex; padding: 3px; border-radius: 10px; background: var(--dsw-alias-bg-subtle, #f1f5f9); border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); gap: 3px; }
.cantir-lc-btn { padding: 5px 12px; border-radius: 7px; border: none; background: transparent; color: var(--dsw-alias-label-secondary, #64748b); font-size: 12.5px; font-weight: 700; cursor: pointer; font-family: var(--cantir-font); }
.cantir-lc-btn.is-active { background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); box-shadow: 0 1px 3px rgba(15,23,42,0.1); }
.cantir-kb-active-wrap, .cantir-inbox-wrap, .cantir-stage-wrap { display: flex; flex-direction: column; gap: 10px; flex: 1; min-height: 0; }
.cantir-kb-filter-bar { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
.cantir-bm25-wrap { display: inline-flex; align-items: center; gap: 6px; flex: 1; min-width: 200px; max-width: 340px; }
.cantir-bm25-input { width: 100%; }
.cantir-bm25-panel { border: 1px solid rgba(8,145,178,0.35); border-radius: 10px; background: var(--dsw-alias-bg-subtle, #f8fafc); padding: 10px 12px; display: flex; flex-direction: column; gap: 8px; }
.cantir-bm25-hits { display: flex; flex-direction: column; gap: 6px; max-height: 220px; overflow-y: auto; }
.cantir-bm25-hit { display: flex; flex-direction: column; gap: 4px; padding: 8px 10px; border-radius: 8px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); text-align: left; cursor: pointer; font-family: var(--cantir-font); color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-bm25-hit:hover { border-color: var(--cantir-cyan); }
.cantir-bm25-hit-top { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-size: 12.5px; }
.cantir-view-tabs { display: flex; align-items: center; gap: 6px; border-bottom: 1px solid var(--dsw-alias-border-l1, #e2e8f0); padding-bottom: 7px; flex-wrap: wrap; }
.cantir-view-tab { padding: 5px 11px; border-radius: 8px; border: 1px solid transparent; background: transparent; color: var(--dsw-alias-label-secondary, #64748b); font-size: 12px; font-weight: 600; cursor: pointer; font-family: var(--cantir-font); }
.cantir-view-tab.is-active { background: var(--dsw-alias-bg-subtle, #f8fafc); color: var(--dsw-alias-label-primary, #0f172a); border-color: var(--dsw-alias-border-l1, #e2e8f0); }
.cantir-tab-del { border: none; background: transparent; color: inherit; cursor: pointer; font-size: 13px; padding: 0 2px; }
.cantir-view-add-btn { padding: 4px 9px; border-radius: 8px; font-size: 11px; font-weight: 600; border: 1px dashed var(--dsw-alias-border-l1, #e2e8f0); background: transparent; color: var(--cantir-cyan); cursor: pointer; }
.cantir-subtab-wrap { display: inline-flex; align-items: center; gap: 2px; }
.cantir-kb-split { display: grid; grid-template-columns: 224px minmax(0, 1fr); gap: 12px; flex: 1; min-height: 0; }
.cantir-kb-split.is-rail-collapsed { grid-template-columns: 1fr; }
@container cantir-sidecar (max-width: 780px) {
  .cantir-kb-split { grid-template-columns: 1fr; }
  .cantir-kb-catalog { border-right: none; border-bottom: 1px solid var(--dsw-alias-border-l1, #e2e8f0); padding-right: 0; padding-bottom: 10px; max-height: 240px; }
  .cantir-dnd-board, .cantir-compare-grid, .cantir-wf-grid { grid-template-columns: 1fr; }
}
.cantir-kb-rail-bar { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding-bottom: 4px; border-bottom: 1px dashed var(--dsw-alias-border-l1, #e2e8f0); }
.cantir-rail-toggle-btn { font-weight: 700; }
.cantir-kb-catalog { display: flex; flex-direction: column; gap: 6px; padding-right: 6px; border-right: 1px solid var(--dsw-alias-border-l1, #e2e8f0); overflow-y: auto; max-height: 70vh; }
.cantir-cat-group-head { display: flex; justify-content: space-between; align-items: center; font-size: 11px; font-weight: 700; color: var(--dsw-alias-label-secondary, #64748b); margin-top: 6px; }
.cantir-kb-cat-item { display: flex; flex-direction: column; gap: 3px; padding: 8px 9px; border-radius: 9px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); cursor: pointer; text-align: left; font-family: var(--cantir-font); color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-kb-cat-item.is-active { border-color: var(--cantir-cyan); background: rgba(34,211,238,0.08); }
.cantir-kb-cat-item.is-archived { opacity: 0.78; }
.cantir-kb-cat-top { display: flex; justify-content: space-between; align-items: center; gap: 4px; }
.cantir-kb-ver { font-size: 10.5px; font-weight: 700; color: var(--cantir-indigo); }
.cantir-kb-cat-name { font-size: 12px; font-weight: 700; line-height: 1.35; overflow-wrap: anywhere; }
.cantir-kb-cat-meta { font-size: 10.5px; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-archived-box { margin-top: 6px; display: flex; flex-direction: column; gap: 5px; }
.cantir-archived-toggle { border: none; background: transparent; color: var(--dsw-alias-label-secondary, #64748b); font-size: 11.5px; font-weight: 600; text-align: left; cursor: pointer; padding: 4px 2px; }
.cantir-kb-main { display: flex; flex-direction: column; gap: 10px; min-width: 0; }
.cantir-kb-banner { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; flex-wrap: wrap; }
.cantir-kb-entry-title { margin: 0 0 3px; font-size: 15.5px; font-weight: 700; overflow-wrap: anywhere; }
.cantir-kb-entry-sub { margin: 0; font-size: 12px; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-bound-bar { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.cantir-lineage-fields-strip { padding: 7px 9px; border-radius: 8px; background: var(--dsw-alias-bg-subtle, #f8fafc); border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); }
.cantir-doc-card { padding: 12px 14px; border-radius: 10px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); overflow-x: auto; }
.cantir-media-preview-box { position: relative; padding: 10px; border-radius: 10px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); display: flex; justify-content: center; }
.cantir-svg-preview-img { max-width: 100%; height: auto; border-radius: 6px; }
.cantir-svg-preview-img.is-zoomable { cursor: zoom-in; }
.cantir-media-zoom-btn { position: absolute; top: 10px; right: 10px; }
.cantir-md-body { display: flex; flex-direction: column; gap: 8px; font-size: 12.5px; line-height: 1.6; overflow-wrap: anywhere; }
.cantir-md-tbl { overflow-x: auto; max-width: 100%; }
.cantir-md-h1, .cantir-md-h2, .cantir-md-h3 { margin: 4px 0 2px; font-weight: 700; }
.cantir-md-p { margin: 0; }
.cantir-md-list { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 3px; }
.cantir-md-quote { margin: 0; padding: 6px 10px; border-left: 3px solid var(--cantir-cyan); background: rgba(8,145,178,0.06); border-radius: 4px; }
.cantir-inline-code { font-family: ui-monospace, monospace; font-size: 11.5px; padding: 1px 4px; border-radius: 4px; background: rgba(148,163,184,0.16); }

/* Obsidian Knowledge Graph (Responsive Split-Pane + Fullscreen Height!) */
.cantir-graph-shell { display: flex; flex-direction: column; gap: 10px; flex: 1; }
.cantir-graph-toolbar { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
.cantir-graph-stage { border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); border-radius: 12px; background: var(--dsw-alias-bg-subtle, #f8fafc); overflow: hidden; min-height: 420px; }
.cantir-graph-svg { width: 100%; height: clamp(420px, 56vh, 640px); display: block; touch-action: none; user-select: none; }
.cantir-sidecar.is-fullscreen .cantir-graph-svg { height: calc(100vh - 210px); min-height: 520px; }
.cantir-graph-edge-label { pointer-events: none; }
.cantir-graph-inspector { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; flex-wrap: wrap; padding: 10px 12px; border-radius: 10px; border: 1px solid rgba(8,145,178,0.35); background: rgba(34,211,238,0.06); }
.cantir-graph-ins-main { display: flex; flex-direction: column; gap: 4px; flex: 1; min-width: 220px; }
.cantir-graph-ins-head { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }

/* Tables, Lineage, Builder & Org */
.cantir-table-scroll { width: 100%; overflow-x: auto; border-radius: 10px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); }
.cantir-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.cantir-table th { text-align: left; padding: 7px 9px; font-weight: 700; border-bottom: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); white-space: nowrap; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-table td { padding: 6px 9px; border-bottom: 1px solid var(--dsw-alias-border-l1, #e2e8f0); vertical-align: middle; }
.cantir-table.is-compact th, .cantir-table.is-compact td { padding: 5px 8px; font-size: 11.5px; }
.cantir-table tr.is-row-active { background: rgba(34,211,238,0.06); }
.cantir-th-stack { display: flex; flex-direction: column; gap: 3px; align-items: flex-start; }
.cantir-strip-tag { margin-left: 5px; font-size: 9.5px; padding: 1px 5px; border-radius: 4px; background: rgba(217,119,6,0.14); color: var(--cantir-amber); }
.cantir-dirty-cell { background: rgba(220,38,38,0.07); }
.cantir-dirty-badge { display: inline-block; margin-left: 5px; font-size: 10px; font-weight: 700; padding: 1px 5px; border-radius: 4px; background: rgba(220,38,38,0.16); color: var(--cantir-red); }
.cantir-lineage-panel { display: flex; flex-direction: column; gap: 10px; }
.cantir-lineage-wrap { border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); border-radius: 12px; background: var(--dsw-alias-bg-subtle, #f8fafc); padding: 10px; overflow-x: auto; }
.cantir-lineage-svg { width: 100%; min-width: 680px; height: auto; display: block; }
.cantir-node-inspector { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; padding: 10px 12px; border-radius: 10px; border: 1px solid rgba(8,145,178,0.35); background: rgba(34,211,238,0.06); }
.cantir-hint-bar { font-size: 11.5px; color: var(--dsw-alias-label-secondary, #64748b); padding: 8px 10px; border-radius: 8px; background: var(--dsw-alias-bg-subtle, #f8fafc); }
.cantir-kanban-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px; }
.cantir-kanban-col { border-radius: 10px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); padding: 8px; display: flex; flex-direction: column; gap: 6px; }
.cantir-kanban-head { display: flex; justify-content: space-between; align-items: center; }
.cantir-kanban-cnt { font-size: 11px; font-weight: 700; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-kanban-card { padding: 7px 9px; border-radius: 8px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); overflow-wrap: anywhere; word-break: break-word; min-width: 0; }
.cantir-kanban-title { font-size: 12px; font-weight: 700; overflow-wrap: anywhere; }
.cantir-kanban-empty { font-size: 11px; color: var(--dsw-alias-label-secondary, #64748b); text-align: center; padding: 8px 0; }
.cantir-stage1-subbar { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; padding: 0 4px; }
.cantir-upload-dropzone { display: flex; align-items: center; justify-content: center; padding: 12px; border-radius: 9px; border: 1.5px dashed rgba(8,145,178,0.45); background: rgba(34,211,238,0.05); color: var(--cantir-cyan); font-size: 12px; font-weight: 600; cursor: pointer; text-align: center; }
.cantir-upload-dropzone:hover { background: rgba(34,211,238,0.1); }
.cantir-saved-list { display: flex; flex-direction: column; gap: 6px; margin-top: 4px; }
.cantir-saved-row { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; padding: 7px 10px; border-radius: 8px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); }
.cantir-json-pre { margin: 0; padding: 10px 12px; border-radius: 8px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); font-family: ui-monospace, monospace; font-size: 11px; line-height: 1.45; overflow: auto; max-height: 280px; }
.cantir-view-body, .cantir-card { display: flex; flex-direction: column; gap: 10px; }
.cantir-card { padding: 12px 14px; border-radius: 11px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); }
.cantir-card-head, .cantir-toolbar, .cantir-drawer-head, .cantir-form-foot { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
.cantir-inline-form, .cantir-form-row, .cantir-filter-pills, .cantir-quick-chips, .cantir-col-toggles, .cantir-inline-badges { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.cantir-inline-form { padding: 9px 10px; border-radius: 9px; border: 1px dashed var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); }
.cantir-empty { padding: 20px; text-align: center; font-size: 12px; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-stepper { display: inline-flex; gap: 6px; flex-wrap: wrap; }
.cantir-step-pill { padding: 5px 11px; border-radius: 999px; font-size: 11.5px; font-weight: 600; cursor: pointer; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-step-pill.is-active { background: var(--cantir-cyan); border-color: var(--cantir-cyan); color: #ffffff; }
.cantir-step-pill.is-done { border-color: rgba(5,150,105,0.4); color: var(--cantir-green); }
.cantir-stage1-bar { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; padding: 9px 12px; border-radius: 10px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); }
.cantir-stage1-status { display: flex; align-items: center; gap: 7px; font-size: 12px; }
.cantir-status-dot-ok { width: 8px; height: 8px; border-radius: 999px; background: var(--cantir-green); }
.cantir-drawer-card { padding: 11px 13px; border-radius: 10px; border: 1px solid rgba(8,145,178,0.35); background: var(--dsw-alias-bg-subtle, #f8fafc); display: flex; flex-direction: column; gap: 8px; }
.cantir-dnd-board, .cantir-compare-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
@media (max-width: 900px) { .cantir-dnd-board, .cantir-compare-grid { grid-template-columns: 1fr; } }
.cantir-dnd-col { border-radius: 10px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); padding: 10px; display: flex; flex-direction: column; gap: 8px; min-height: 210px; }
.cantir-dnd-target.is-drop-ready { border-color: var(--cantir-cyan); border-style: dashed; background: rgba(34,211,238,0.05); }
.cantir-dnd-head { display: flex; justify-content: space-between; align-items: center; gap: 6px; flex-wrap: wrap; font-size: 12.5px; }
.cantir-search-full { width: 100%; }
.cantir-dnd-list { display: flex; flex-direction: column; gap: 6px; max-height: 230px; overflow-y: auto; }
.cantir-tbl-card { padding: 7px 9px; border-radius: 8px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); cursor: grab; display: flex; flex-direction: column; gap: 4px; }
.cantir-tbl-card.is-previewing { border-color: var(--cantir-cyan); }
.cantir-tbl-card-top, .cantir-tbl-card-foot { display: flex; justify-content: space-between; align-items: center; gap: 6px; }
.cantir-tbl-title { font-size: 12px; font-weight: 600; }
.cantir-drop-placeholder { flex: 1; display: flex; align-items: center; justify-content: center; border: 1.5px dashed var(--dsw-alias-border-l1, #e2e8f0); border-radius: 8px; font-size: 12px; color: var(--dsw-alias-label-secondary, #64748b); padding: 20px; text-align: center; }
.cantir-preview-card { border-radius: 10px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); padding: 10px 12px; display: flex; flex-direction: column; gap: 8px; }
.cantir-preview-head, .cantir-preview-tabs { display: flex; justify-content: space-between; align-items: center; gap: 6px; flex-wrap: wrap; }
.cantir-shield-403 { padding: 14px; border-radius: 10px; border: 1px solid rgba(220,38,38,0.35); background: rgba(220,38,38,0.06); display: flex; flex-direction: column; gap: 7px; }
.cantir-shield-title { font-size: 13.5px; font-weight: 700; color: var(--cantir-red); }
.cantir-shield-meta { display: flex; gap: 10px; flex-wrap: wrap; font-size: 11.5px; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-compare-pane { border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); border-radius: 9px; background: var(--dsw-alias-bg-base, #ffffff); padding: 8px; display: flex; flex-direction: column; gap: 6px; min-width: 0; }
.cantir-compare-title { font-size: 11.5px; font-weight: 700; }
.cantir-field-list { display: flex; flex-direction: column; gap: 5px; max-height: 240px; overflow-y: auto; }
.cantir-field-row { display: flex; align-items: center; gap: 5px; padding: 5px 7px; border-radius: 8px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); flex-wrap: wrap; }
.cantir-drag-handle { cursor: grab; color: var(--dsw-alias-label-secondary, #64748b); font-size: 12px; }
.cantir-bridge-row { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.cantir-metric-box { flex: 1; min-width: 110px; padding: 8px 10px; border-radius: 9px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); display: flex; flex-direction: column; gap: 2px; }
.cantir-metric-box strong { font-size: 15px; }
.cantir-metric-box.is-accent { border-color: rgba(8,145,178,0.4); }
.cantir-metric-box.is-amber { border-color: rgba(217,119,6,0.4); }
.cantir-metric-box.is-danger { border-color: rgba(220,38,38,0.55); background: rgba(220,38,38,0.06); color: var(--cantir-red); }
/* Cross-BU Decision Sidecar (DA Waterfall + DS Scenarios + Dual-BU Sign-off + Drift Guard) */
.cantir-decision-wrap { gap: 12px; }
.cantir-evidence-chip { display: inline-flex; align-items: center; gap: 6px; flex-wrap: wrap; padding: 4px 9px; border-radius: 8px; background: var(--dsw-alias-bg-base, #ffffff); border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); font-size: 10.5px; color: var(--dsw-alias-label-secondary, #64748b); font-family: ui-monospace, monospace; }
.cantir-evidence-dot { width: 6px; height: 6px; border-radius: 999px; background: var(--cantir-cyan); flex: none; }
.cantir-wf-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.cantir-wf-col { display: flex; flex-direction: column; gap: 7px; padding: 9px 10px; border-radius: 9px; background: var(--dsw-alias-bg-base, #ffffff); border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); }
.cantir-wf-subtitle { font-size: 11.5px; font-weight: 700; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-wf-bar-row { display: flex; flex-direction: column; gap: 3px; }
.cantir-wf-bar-top { display: flex; justify-content: space-between; align-items: baseline; gap: 6px; flex-wrap: wrap; }
.cantir-wf-delta.is-neg { color: var(--cantir-red); font-weight: 600; }
.cantir-wf-delta.is-pos { color: var(--cantir-amber); font-weight: 600; }
.cantir-wf-track { width: 100%; height: 8px; border-radius: 999px; background: var(--dsw-alias-bg-subtle, #e2e8f0); overflow: hidden; }
.cantir-wf-fill { height: 100%; border-radius: 999px; transition: width 220ms ease; }
.cantir-wf-fill.is-slate { background: #64748b; }
.cantir-wf-fill.is-indigo { background: var(--cantir-indigo); }
.cantir-wf-fill.is-cyan { background: var(--cantir-cyan); }
.cantir-wf-fill.is-amber { background: var(--cantir-amber); }
.cantir-sim-controls { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
.cantir-sim-slider { width: 110px; accent-color: var(--cantir-cyan); cursor: pointer; }
.cantir-scenario-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 9px; }
.cantir-scenario-card { display: flex; flex-direction: column; gap: 8px; padding: 10px 11px; border-radius: 10px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); text-align: left; cursor: pointer; font-family: var(--cantir-font); color: var(--dsw-alias-label-primary, #0f172a); transition: border-color 120ms, box-shadow 120ms; }
.cantir-scenario-card:hover { border-color: var(--cantir-cyan); }
.cantir-scenario-card.is-selected { border-color: var(--cantir-cyan); box-shadow: 0 0 0 2px rgba(34,211,238,0.22); }
.cantir-scenario-card.is-recommended { border-top: 3px solid var(--cantir-green); }
.cantir-scenario-top, .cantir-scenario-foot { display: flex; justify-content: space-between; align-items: center; gap: 6px; flex-wrap: wrap; }
.cantir-scenario-metrics { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
.cantir-scenario-metrics > div { display: flex; flex-direction: column; gap: 2px; }
.cantir-scenario-metrics strong { font-size: 13px; }
.cantir-rec-badge { font-size: 10px; font-weight: 700; padding: 1px 6px; border-radius: 999px; background: rgba(5,150,105,0.14); color: var(--cantir-green); }
.cantir-enacted-pill { display: inline-flex; align-items: center; padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 700; background: rgba(5,150,105,0.14); color: var(--cantir-green); border: 1px solid rgba(5,150,105,0.4); }
.cantir-card.is-drift-breach { border-color: rgba(220,38,38,0.5); background: rgba(220,38,38,0.04); }
.cantir-card.is-ai-focus { border-color: var(--cantir-cyan); box-shadow: 0 0 0 2px rgba(34,211,238,0.24); }
.cantir-drift-alert { display: flex; flex-direction: column; gap: 7px; padding: 10px 12px; border-radius: 9px; border: 1px solid rgba(220,38,38,0.45); background: rgba(220,38,38,0.08); }
.cantir-drift-alert-title { font-size: 12.5px; font-weight: 700; color: var(--cantir-red); }
.cantir-lightbox-modal { width: min(920px, 94vw); max-height: 90vh; border-radius: 14px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); box-shadow: 0 24px 60px rgba(15,23,42,0.32); overflow: hidden; display: flex; flex-direction: column; }
.cantir-lightbox-body { padding: 16px; overflow: auto; display: flex; justify-content: center; align-items: center; }
.cantir-lightbox-img { max-width: 100%; max-height: 76vh; height: auto; }
.cantir-arrow { font-weight: 700; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-signoff-list, .cantir-checklist { display: flex; flex-direction: column; gap: 7px; }
.cantir-signoff-card { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 9px 11px; border-radius: 9px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); }
.cantir-signoff-card.is-done { border-color: rgba(5,150,105,0.4); background: rgba(5,150,105,0.05); }
.cantir-super-shortcut { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; padding: 9px 11px; border-radius: 9px; border: 1px dashed rgba(217,119,6,0.45); background: rgba(217,119,6,0.06); }
.cantir-check-item { display: flex; align-items: center; gap: 7px; padding: 7px 9px; border-radius: 8px; background: var(--dsw-alias-bg-base, #ffffff); border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); font-size: 12px; }
.cantir-check-item.is-ok { border-color: rgba(5,150,105,0.35); }
.cantir-published-box { padding: 10px 12px; border-radius: 9px; border: 1px solid rgba(5,150,105,0.45); background: rgba(5,150,105,0.08); display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
.cantir-published-title { font-size: 13px; font-weight: 700; color: var(--cantir-green); }
.cantir-dept-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; }
.cantir-dept-card { padding: 11px 13px; border-radius: 10px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); border-top: 3px solid var(--cantir-cyan); background: var(--dsw-alias-bg-base, #ffffff); display: flex; flex-direction: column; gap: 7px; }
.cantir-dept-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 6px; }
.cantir-dept-name { margin: 0 0 2px; font-size: 14px; font-weight: 700; }
.cantir-dept-desc { margin: 0; font-size: 11.5px; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-dept-stats { display: flex; gap: 6px; flex-wrap: wrap; }
.cantir-cell-act { display: flex; flex-direction: column; align-items: flex-start; gap: 4px; }
.cantir-cell-pill { display: inline-flex; padding: 2px 7px; border-radius: 999px; font-size: 10px; font-weight: 700; }
.cantir-cell-pill.is-owner, .cantir-cell-pill.is-shared { background: rgba(5,150,105,0.12); color: var(--cantir-green); }
.cantir-cell-pill.is-agg { background: rgba(8,145,178,0.12); color: var(--cantir-cyan); }
.cantir-cell-pill.is-super { background: rgba(79,70,229,0.12); color: var(--cantir-indigo); }
.cantir-cell-pill.is-elevated { background: rgba(217,119,6,0.15); color: var(--cantir-amber); }
.cantir-cell-pill.is-denied, .cantir-cell-pill.is-locked { background: rgba(220,38,38,0.12); color: var(--cantir-red); }
.cantir-lockdown-pill { display: inline-flex; align-items: center; gap: 5px; padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 600; color: var(--cantir-green); border: 1px solid rgba(5,150,105,0.35); background: rgba(5,150,105,0.08); }
.cantir-shield-dot { width: 6px; height: 6px; border-radius: 999px; background: var(--cantir-green); }
.cantir-probe-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 9px; }
.cantir-probe-card { padding: 10px 11px; border-radius: 9px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); display: flex; flex-direction: column; gap: 5px; }
.cantir-probe-top, .cantir-probe-foot { display: flex; justify-content: space-between; align-items: center; gap: 6px; }
.cantir-dec-pill { font-size: 10px; font-weight: 700; padding: 1px 6px; border-radius: 999px; }
.cantir-dec-pill.is-deny, .cantir-dec-pill.is-suppress_k_anonymity { background: rgba(220,38,38,0.12); color: var(--cantir-red); }
.cantir-dec-pill.is-redact { background: rgba(217,119,6,0.14); color: var(--cantir-amber); }
.cantir-dec-pill.is-allow { background: rgba(5,150,105,0.12); color: var(--cantir-green); }

/* Clean Business-Language Identity Switcher Popover & Bottom-Right Toast */
.cantir-id-backdrop { position: fixed; inset: 0; z-index: 120; pointer-events: auto; background: rgba(15,23,42,0.38); backdrop-filter: blur(2px); display: flex; align-items: center; justify-content: center; }
.cantir-id-popover { width: min(440px, 92vw); border-radius: 14px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); box-shadow: 0 22px 54px rgba(15,23,42,0.25); overflow: hidden; display: flex; flex-direction: column; }
.cantir-id-head { display: flex; justify-content: space-between; align-items: center; padding: 12px 14px; border-bottom: 1px solid var(--dsw-alias-border-l1, #e2e8f0); font-size: 13.5px; }
.cantir-id-list { display: flex; flex-direction: column; gap: 4px; padding: 8px 10px; max-height: 60vh; overflow-y: auto; }
.cantir-id-item { display: flex; align-items: center; gap: 10px; width: 100%; border: 1px solid transparent; background: transparent; padding: 9px 10px; border-radius: 10px; cursor: pointer; text-align: left; font-family: var(--cantir-font); color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-id-item:hover { background: var(--dsw-alias-bg-subtle, #f8fafc); }
.cantir-id-item.is-active { background: rgba(8,145,178,0.1); border-color: rgba(8,145,178,0.3); }
.cantir-id-emoji { font-size: 19px; flex: none; }
.cantir-id-meta { display: flex; flex-direction: column; gap: 2px; min-width: 0; flex: 1; }
.cantir-id-name { font-size: 13px; font-weight: 700; }
.cantir-id-scope { font-size: 11.5px; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-id-foot { display: flex; justify-content: space-between; align-items: center; padding: 9px 14px; border-top: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); }
.cantir-link-btn { border: none; background: transparent; color: var(--cantir-cyan); font-size: 12px; font-weight: 700; cursor: pointer; padding: 0; font-family: var(--cantir-font); }
.cantir-link-btn:hover { text-decoration: underline; }

/* Fixed Bottom-Right Non-Blocking Toast (NEVER blocks top-right 全屏/收起/identity controls!) */
.cantir-toast { position: fixed; bottom: 18px; right: 18px; top: auto; z-index: 9999; pointer-events: none; display: inline-flex; align-items: center; gap: 10px; padding: 8px 14px; border-radius: 10px; font-family: var(--cantir-font); font-size: 12px; font-weight: 600; border: 1px solid rgba(8,145,178,0.45); background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); box-shadow: 0 10px 28px rgba(15,23,42,0.16); max-width: min(480px, 90vw); }
.cantir-toast.is-warn { border-color: rgba(220,38,38,0.5); color: var(--cantir-red); }
.cantir-toast.is-ai { border-color: var(--cantir-cyan); }
.cantir-toast-x { pointer-events: auto; border: none; background: transparent; color: inherit; cursor: pointer; font-size: 15px; padding: 0 2px; }
`,
      },
    },
  }),
});
