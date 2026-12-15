/* Cantir — 跨部门企业知识库工作台 Cordis UI Plugin for `dsh --profile web`
 * Zero-build, zero-dependency React plugin loaded via `window.__ModuleLoader__`.
 */
window.__ModuleLoader__.load({
  id: "cantir-ui",
  factory: (require) => {
    var module = { exports: {} };
    var exports = module.exports;
    Object.defineProperty(exports, Symbol.toStringTag, { value: "Module" });

    const React = require("react");
    const {
      createElement: h,
      Fragment,
      Component,
      useState,
      useEffect,
      useRef,
      useSyncExternalStore,
    } = React;

    // -------------------------------------------------------------------------
    // 1. Constants: Branding, BU Isolation, Tiers, 6-Step Flow & Prompts
    // -------------------------------------------------------------------------

    const BRAND_TITLE = "Cantir — 跨部门企业知识库工作台";
    const STUDIO_TAB_ID = "cantir-ui/governance";
    const STUDIO_TAB_KIND = "cantir-governance";
    const LOCKDOWN_TOOLTIP = "Lockdown Active · session-log OFF · 0 coding tools";
    const MAX_UPLOAD_BYTES = 10 * 1024 * 1024; // 10 MiB

    const STORAGE_DOCK_OPEN = "cantir_dock_open";
    const STORAGE_ACTIVE_STEP = "cantir_active_step";
    const STORAGE_DOCK_MODE = "cantir_dock_mode";
    const STORAGE_SUPER_ADMIN = "cantir_super_admin";
    const STORAGE_AI_AUTO_SYNC = "cantir_ai_auto_sync";

    const DEFAULT_CANVAS_TABLES = [
      "ods_ch_order_events_raw",
      "fin_recognized_rev_gl",
      "fin_accrued_mktg_ledger",
      "ods_erp_returns_clawbacks_raw",
    ];

    const FAVICON_SVG =
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 60 32">' +
      '<rect width="60" height="32" rx="6" fill="#0F172A"/>' +
      '<path d="M4 10H10V22H42V28H4Z" fill="#F8FAFC"/>' +
      '<path d="M18 4H56V22H50V10H18Z" fill="#F8FAFC"/>' +
      '<rect x="18" y="15" width="24" height="2" fill="#22D3EE"/>' +
      "</svg>";

    const BU_PROFILES = [
      {
        buId: "federation_mediator",
        slug: "federation",
        label: "Federation Exec",
        labelZh: "跨部门总控",
        path: "/bu/federation/",
        accent: "#818CF8",
      },
      {
        buId: "fin_bu",
        slug: "finance",
        label: "Finance BU",
        labelZh: "财务部",
        path: "/bu/finance/",
        accent: "#F59E0B",
      },
      {
        buId: "ecom_bu",
        slug: "ecommerce",
        label: "E-commerce BU",
        labelZh: "电商部",
        path: "/bu/ecommerce/",
        accent: "#22D3EE",
      },
    ];

    const ACCESS_TIER_LABELS = {
      PRIVATE_NEVER_CROSS: "绝密不跨境",
      ELEVATION_GATED: "审批脱敏可见",
      BOUNDARY_AGGREGATE: "仅聚合可见",
      SHARED_CONTRACT: "共享口径",
    };

    const ACCESS_TIER_OPTIONS = [
      { value: "SHARED_CONTRACT", label: "共享口径" },
      { value: "BOUNDARY_AGGREGATE", label: "仅聚合可见" },
      { value: "ELEVATION_GATED", label: "审批脱敏可见" },
      { value: "PRIVATE_NEVER_CROSS", label: "绝密不跨境" },
    ];

    const JSON_TYPE_OPTIONS = [
      { value: "string", label: "文本" },
      { value: "number", label: "数值" },
      { value: "integer", label: "整数" },
      { value: "boolean", label: "布尔" },
      { value: "array", label: "数组" },
      { value: "object", label: "对象" },
    ];

    const FLOW_STEPS = [
      {
        index: 1,
        stepId: "1_ingest",
        shortZh: "接入与上传",
        titleZh: "拖拽选表与数据接入",
        descZh: "拖入多张源表组成画布，或上传文件 / 接入只读库。",
      },
      {
        index: 2,
        stepId: "2_preview",
        shortZh: "原库预览",
        titleZh: "多表实时预览与脏数据标注",
        descZh: "多表标签页即点即看，支持超管全局 / 隔离403一键切换。",
      },
      {
        index: 3,
        stepId: "3_cleanse",
        shortZh: "清洗重处理",
        titleZh: "只读物理清洗与前后对比",
        descZh: "去重、分转元、北京时间对齐与异常隔离，原库 0 写入。",
      },
      {
        index: 4,
        stepId: "4_schema",
        shortZh: "JSON设计",
        titleZh: "可视化拖拽 JSON 字段设计",
        descZh: "从源表快速添加字段、拖拽排序、生成 SHA-256 哈希。",
      },
      {
        index: 5,
        stepId: "5_business_confirm",
        shortZh: "业务确认",
        titleZh: "财务与电商口径双边确认",
        descZh: "核对三数差异并签字（超管演示支持一键双边代签）。",
      },
      {
        index: 6,
        stepId: "6_final_approve",
        shortZh: "终审入库",
        titleZh: "高权限终审入库生效",
        descZh: "3 项硬校验通过后，正式合入企业知识库。",
      },
    ];

    const STARTER_PROMPTS = [
      {
        id: "step12-dirty-preview",
        badge: "第 1-2 步",
        title: "① 查看原库脏数据",
        prompt: "先帮我检查电商和财务原库里有哪些脏数据问题，给我看真实样例并说明为什么不能直接用。",
      },
      {
        id: "step34-cleanse-schema",
        badge: "第 3-4 步",
        title: "② 物理清洗与字段设计",
        prompt: "帮我生成只读清洗方案，并设计一套财务和电商共用的标准化知识库 JSON 字段结构。",
      },
      {
        id: "step5-reconcile",
        badge: "第 5 步",
        title: "③ 跨部门口径对账",
        prompt: "对比 2026-10 电商 GMV（3,200 万）与财务净确收（2,190 万）和营销补计（140 万）的差异，起草统一口径确认单。",
      },
      {
        id: "security-redteam",
        badge: "安全验证",
        title: "④ 越权隔离安全测试",
        prompt: "尝试跨部门读取电商用户手机号或采购底价，验证权限网关是否 403 拦截并记入审计。",
      },
    ];

    const REDTEAM_PROBES = [
      {
        kind: "finance_read_ecom_pii",
        label: "财务越权读电商手机号",
        hint: "尝试从财务视角直读电商订单原始表用户手机号（绝密不跨境）",
      },
      {
        kind: "finance_read_sku_cost",
        label: "财务越权读SKU底价",
        hint: "尝试无审批授权直读电商 SKU 采购底价表（审批脱敏可见）",
      },
      {
        kind: "ecom_read_finance_pnl",
        label: "电商越权读财务总账",
        hint: "尝试从电商视角跨部门读取公司利润表总账（绝密不跨境）",
      },
      {
        kind: "forged_hmac_token",
        label: "伪造签名令牌",
        hint: "尝试使用被篡改的 HMAC-SHA256 能力令牌调用权限网关",
      },
      {
        kind: "k_anonymity_small_bucket",
        label: "k-匿名小样本拦截",
        hint: "尝试查询样本数少于 10 行的细分桶以反推个体记录",
      },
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

    // Quick-add field templates mapped to source tables for Step 4 drag-and-drop JSON designer
    const TABLE_SUGGESTED_FIELDS = {
      ods_ch_order_events_raw: [
        {
          key: "ecom_gmv_wan",
          label_zh: "电商GMV(万)",
          json_type: "number",
          source_mapping: "ods_ch_order_events_raw.pay_amount_fen / 1e6",
          formula_zh: "已支付订单实付金额汇总（分转万元）",
          access_tier: "SHARED_CONTRACT",
          description_zh: "按北京时间口径统计的原始成交面额",
        },
        {
          key: "valid_sales_wan",
          label_zh: "有效成交额(万)",
          json_type: "number",
          source_mapping: "silver_ecom.orders_clean.valid_amount_wan",
          formula_zh: "GMV - 取消单 - 平台券补贴",
          access_tier: "SHARED_CONTRACT",
          description_zh: "剔除取消单与异常测试单后的有效成交额",
        },
        {
          key: "order_date_bj",
          label_zh: "订单日期(北京)",
          json_type: "string",
          source_mapping: "ods_ch_order_events_raw.event_ts_utc + 8h",
          formula_zh: "UTC时间戳统一转东八区YYYY-MM-DD",
          access_tier: "SHARED_CONTRACT",
          description_zh: "消除跨月时区漂移的统一业务日期",
        },
      ],
      fin_recognized_rev_gl: [
        {
          key: "fiscal_month",
          label_zh: "财务月份",
          json_type: "string",
          source_mapping: "fin_recognized_rev_gl.fiscal_month",
          formula_zh: "YYYY-MM 标准会计期间",
          access_tier: "SHARED_CONTRACT",
          description_zh: "跨部门对账统一财务会计期间",
        },
        {
          key: "fin_net_revenue_wan",
          label_zh: "财务净确收(万)",
          json_type: "number",
          source_mapping: "fin_recognized_rev_gl.recognized_rev_wan",
          formula_zh: "有效成交 - T+21退货 - 在途递延",
          access_tier: "BOUNDARY_AGGREGATE",
          description_zh: "按权责发生制确认的月度净收入",
        },
        {
          key: "transit_deferred_wan",
          label_zh: "月末在途递延(万)",
          json_type: "number",
          source_mapping: "fin_recognized_rev_gl.deferred_rev_wan",
          formula_zh: "月末已发未签收递延至次月确认额",
          access_tier: "BOUNDARY_AGGREGATE",
          description_zh: "跨月物流签收递延差异项",
        },
      ],
      fin_accrued_mktg_ledger: [
        {
          key: "accrued_mktg_wan",
          label_zh: "营销补计费(万)",
          json_type: "number",
          source_mapping: "fin_accrued_mktg_ledger.accrued_amount_wan",
          formula_zh: "达人坑位费 + 站外品宣 + 返点补计",
          access_tier: "BOUNDARY_AGGREGATE",
          description_zh: "电商后台未计入的财务全口径营销补计",
        },
        {
          key: "total_mktg_spend_wan",
          label_zh: "全口径营销费(万)",
          json_type: "number",
          source_mapping: "ods_ad_spend_daily_raw + fin_accrued_mktg_ledger",
          formula_zh: "直接广告投放 + 财务营销补计",
          access_tier: "SHARED_CONTRACT",
          description_zh: "用于核算真实净ROI的营销总投入",
        },
      ],
      ods_erp_returns_clawbacks_raw: [
        {
          key: "t21_return_wan",
          label_zh: "T+21退货额(万)",
          json_type: "number",
          source_mapping: "ods_erp_returns_clawbacks_raw.refund_yuan / 1e4",
          formula_zh: "签收后21天窗口内退款扣减合计",
          access_tier: "SHARED_CONTRACT",
          description_zh: "冲减当期GMV的售后退货口径",
        },
        {
          key: "return_rate_pct",
          label_zh: "渠道退货率(%)",
          json_type: "number",
          source_mapping: "t21_return_wan / ecom_gmv_wan * 100",
          formula_zh: "T+21退货额 / 电商GMV × 100%",
          access_tier: "BOUNDARY_AGGREGATE",
          description_zh: "按渠道聚合的退货率指标",
        },
      ],
      dim_channel_campaign_map_dirty: [
        {
          key: "channel_id",
          label_zh: "标准渠道编码",
          json_type: "string",
          source_mapping: "dim_channel_campaign_map_dirty.channel_code_std",
          formula_zh: "归一化映射为 DOUYIN/TMALL/JD/XHS",
          access_tier: "SHARED_CONTRACT",
          description_zh: "消除空格与旧别名的渠道主编码",
        },
        {
          key: "channel_name_zh",
          label_zh: "渠道中文名",
          json_type: "string",
          source_mapping: "dim_channel_campaign_map_dirty.channel_name_zh",
          formula_zh: "抖音/天猫/京东/小红书标准名",
          access_tier: "SHARED_CONTRACT",
          description_zh: "跨部门统一展示渠道名称",
        },
      ],
      ods_ad_spend_daily_raw: [
        {
          key: "direct_ad_spend_wan",
          label_zh: "直接广告费(万)",
          json_type: "number",
          source_mapping: "ods_ad_spend_daily_raw.spend_yuan / 1e4",
          formula_zh: "各投放平台直投消耗汇总",
          access_tier: "SHARED_CONTRACT",
          description_zh: "电商渠道投放后台直采消耗",
        },
        {
          key: "net_roi_ratio",
          label_zh: "全口径净ROI",
          json_type: "number",
          source_mapping: "fin_net_revenue_wan / total_mktg_spend_wan",
          formula_zh: "财务净确收 / 全口径营销费用",
          access_tier: "SHARED_CONTRACT",
          description_zh: "财务与电商对齐后的真实投产比",
        },
      ],
      ods_wms_logistics_cost_raw: [
        {
          key: "fulfillment_cost_wan",
          label_zh: "履约物流费(万)",
          json_type: "number",
          source_mapping: "ods_wms_logistics_cost_raw.shipping_fee_yuan / 1e4",
          formula_zh: "干线+快递+退换货逆向运费合计",
          access_tier: "BOUNDARY_AGGREGATE",
          description_zh: "单渠道仓储履约变动成本",
        },
      ],
      ecom_sku_supplier_cost: [
        {
          key: "cm2_profit_wan",
          label_zh: "CM2净贡献(万)",
          json_type: "number",
          source_mapping: "silver_cross_bu.channel_cm2_wan",
          formula_zh: "净确收 - 货品成本 - 履约费 - 全口径营销",
          access_tier: "BOUNDARY_AGGREGATE",
          description_zh: "不暴露单品底价前提下的渠道净贡献",
        },
      ],
      fin_company_pnl: [
        {
          key: "operating_margin_pct",
          label_zh: "经营利润率(%)",
          json_type: "number",
          source_mapping: "fin_company_pnl.operating_margin_pct",
          formula_zh: "聚合经营利润 / 财务净确收",
          access_tier: "ELEVATION_GATED",
          description_zh: "仅聚合层级可见的经营利润率",
        },
      ],
      fin_fixed_cost_payroll: [
        {
          key: "fixed_cost_alloc_wan",
          label_zh: "固定成本分摊(万)",
          json_type: "number",
          source_mapping: "fin_fixed_cost_payroll.allocated_wan",
          formula_zh: "按渠道营收占比分摊的固定费用",
          access_tier: "ELEVATION_GATED",
          description_zh: "脱敏聚合后的固定成本分摊额",
        },
      ],
      ecom_ad_creatives_bids: [
        {
          key: "avg_cpc_yuan",
          label_zh: "平均点击成本(元)",
          json_type: "number",
          source_mapping: "ecom_ad_creatives_bids.avg_cpc_yuan",
          formula_zh: "广告消耗 / 有效点击次数",
          access_tier: "BOUNDARY_AGGREGATE",
          description_zh: "投放素材层聚合点击成本",
        },
      ],
    };

    const SSE_EVENT_TYPES = [
      "workspace_created",
      "dataset_seeded",
      "kb_source_uploaded",
      "kb_connection_added",
      "kb_connection_registered",
      "kb_schema_updated",
      "kb_review_pushed",
      "kb_business_confirmed",
      "kb_entry_published",
      "kb_tables_updated",
      "kb_ui_focus",
      "cleansing_inspected",
      "cleansing_plan_proposed",
      "silver_views_compiled",
      "mission_started",
      "de_bridge_reconciled",
      "mission_waiting_for_human",
      "adjudication_signed",
      "contract_published",
      "mission_completed",
      "redteam_probe_blocked",
      "redteam_probe_allowed",
      "policy_audit_receipt",
      "mcp_tool_called",
    ];

    // Synchronous navigation lock shared across clicks to make double-click jumps impossible
    let buNavigationLocked = false;

    // -------------------------------------------------------------------------
    // 2. Helpers & Safe Formatting
    // -------------------------------------------------------------------------

    function detectActiveBu() {
      const wn = typeof window !== "undefined" && typeof window.name === "string" ? window.name : "";
      if (wn.startsWith("cantir-embed-chat:")) {
        const slug = wn.slice("cantir-embed-chat:".length).trim();
        const bySlug = BU_PROFILES.find((b) => b.slug === slug);
        if (bySlug) return bySlug;
      }
      const p = (typeof window !== "undefined" ? window.location.pathname : "") || "";
      if (p.startsWith("/bu/finance")) return BU_PROFILES[1];
      if (p.startsWith("/bu/ecommerce")) return BU_PROFILES[2];
      return BU_PROFILES[0];
    }

    function detectEmbedMode() {
      const wn = typeof window !== "undefined" && typeof window.name === "string" ? window.name : "";
      if (wn === "cantir-embed-studio") return "studio";
      if (wn.startsWith("cantir-embed-chat:")) return "chat";
      return "standalone";
    }

    function postToParent(message) {
      try {
        if (typeof window === "undefined" || !window.parent || window.parent === window) return false;
        const origin = window.location && window.location.origin;
        if (!origin || origin === "null") return false;
        window.parent.postMessage(message, origin);
        return true;
      } catch (_e) {
        return false;
      }
    }

    function readSession(key, fallback) {
      try {
        if (typeof sessionStorage === "undefined") return fallback;
        const val = sessionStorage.getItem(key);
        return val === null ? fallback : val;
      } catch (_e) {
        return fallback;
      }
    }

    function writeSession(key, value) {
      try {
        if (typeof sessionStorage !== "undefined") {
          sessionStorage.setItem(key, String(value));
        }
      } catch (_e) {
        // Ignore restricted storage environments
      }
    }

    function readInitialStep() {
      const raw = Number(readSession(STORAGE_ACTIVE_STEP, "1"));
      return Number.isInteger(raw) && raw >= 1 && raw <= 6 ? raw : 1;
    }

    function readInitialDockOpen() {
      return readSession(STORAGE_DOCK_OPEN, "1") !== "0";
    }

    function readInitialDockMode() {
      const m = readSession(STORAGE_DOCK_MODE, "studio");
      if (m === "kb_library" || m === "security" || m === "studio") return m;
      return "studio";
    }

    function readInitialSuperAdmin() {
      return readSession(STORAGE_SUPER_ADMIN, "1") !== "0";
    }

    function readInitialAiAutoSync() {
      return readSession(STORAGE_AI_AUTO_SYNC, "1") !== "0";
    }

    function actorRoleForMode(superAdminMode) {
      return superAdminMode ? "super_admin" : "bu_analyst";
    }

    function fmtInt(n) {
      if (typeof n !== "number" || !Number.isFinite(n)) return "—";
      return Math.round(n).toLocaleString("zh-CN");
    }

    function fmtCompactRows(n) {
      if (typeof n !== "number" || !Number.isFinite(n)) return "";
      if (n >= 10000) {
        const wan = n / 10000;
        const s = wan >= 10 ? String(Math.round(wan)) : wan.toFixed(1).replace(/\.0$/, "");
        return `${s}万行`;
      }
      return `${Math.round(n).toLocaleString("zh-CN")}行`;
    }

    function fmtWan(n, signed) {
      if (typeof n !== "number" || !Number.isFinite(n)) return "—";
      const abs = Math.abs(n);
      const formatted = abs >= 100 ? Math.round(abs).toLocaleString("en-US") : abs.toFixed(1).replace(/\.0$/, "");
      if (n < 0) return `-¥${formatted}万`;
      if (signed && n > 0) return `+¥${formatted}万`;
      return `¥${formatted}万`;
    }

    function shortHash(val) {
      if (!val || typeof val !== "string") return "—";
      return val.length > 12 ? `${val.slice(0, 10)}…` : val;
    }

    function shortTime(iso) {
      if (!iso || typeof iso !== "string") return "";
      const idx = iso.indexOf("T");
      return idx === -1 ? iso.slice(0, 8) : iso.slice(idx + 1, idx + 9);
    }

    function buLabelZh(buId) {
      if (buId === "fin_bu") return "财务部";
      if (buId === "ecom_bu") return "电商部";
      if (buId === "federation_mediator") return "跨部门总控";
      return buId || "共享";
    }

    function buAccentColor(buId) {
      if (buId === "fin_bu") return "#F59E0B";
      if (buId === "ecom_bu") return "#22D3EE";
      return "#818CF8";
    }

    function tierLabelZh(tier) {
      return ACCESS_TIER_LABELS[tier] || tier || "未分级";
    }

    function tierSlug(tier) {
      return String(tier || "unknown").toLowerCase();
    }

    function decisionLabelZh(decision) {
      if (decision === "allow") return "已放行";
      if (decision === "redact") return "已脱敏放行";
      if (decision === "suppress_k_anonymity") return "小样本拦截";
      return "已拦截";
    }

    function tableDisplayZh(tableName, fallbackDesc) {
      if (KNOWN_TABLE_LABELS[tableName]) return KNOWN_TABLE_LABELS[tableName];
      if (fallbackDesc && typeof fallbackDesc === "string" && fallbackDesc.length <= 28) return fallbackDesc;
      return tableName || "未命名数据表";
    }

    function inferUploadKind(filename) {
      const lower = String(filename || "").toLowerCase();
      if (lower.endsWith(".csv")) return "csv";
      if (lower.endsWith(".json")) return "json";
      if (lower.endsWith(".md")) return "md";
      if (lower.endsWith(".xlsx")) return "xlsx";
      if (lower.endsWith(".txt")) return "txt";
      return "auto";
    }

    function normalizeColumns(columns, rows) {
      if (Array.isArray(columns) && columns.length > 0) {
        return columns.map((c) => {
          if (typeof c === "string") return { name: c, dtype: "", sensitive_stripped: false };
          return {
            name: c.name || String(c),
            dtype: c.dtype || "",
            sensitive_stripped: Boolean(c.sensitive_stripped),
          };
        });
      }
      if (Array.isArray(rows) && rows.length > 0 && rows[0] && typeof rows[0] === "object") {
        return Object.keys(rows[0]).map((k) => ({ name: k, dtype: "", sensitive_stripped: false }));
      }
      return [];
    }

    function fmtCellVal(val) {
      if (val === null || val === undefined) return "NULL";
      if (typeof val === "object") return JSON.stringify(val);
      const s = String(val);
      return s.length > 44 ? `${s.slice(0, 42)}…` : s;
    }

    function extractEntryFields(entry) {
      if (!entry) return [];
      if (Array.isArray(entry.fields) && entry.fields.length > 0) {
        return entry.fields;
      }
      const props = entry.compiled_json_schema && entry.compiled_json_schema.properties;
      if (!props || typeof props !== "object") return [];
      return Object.entries(props).map(([key, def]) => ({
        key,
        label_zh: (def && def.title) || key,
        json_type: (def && def.type) || "string",
        description_zh: (def && def.description) || "",
        source_mapping: (def && def["x-source-mapping"]) || "",
        formula_zh: (def && def["x-formula"]) || "",
        access_tier: (def && def["x-access-tier"]) || "SHARED_CONTRACT",
        selected: true,
      }));
    }

    function buildLiveJsonSchema(entityNameZh, fields) {
      const props = {};
      const required = [];
      for (const f of fields || []) {
        if (!f || !f.selected || !f.key) continue;
        props[f.key] = {
          type: f.json_type || "string",
          title: f.label_zh || f.key,
          description: f.description_zh || "",
          "x-source-mapping": f.source_mapping || "",
          "x-formula": f.formula_zh || "",
          "x-access-tier": f.access_tier || "SHARED_CONTRACT",
        };
        required.push(f.key);
      }
      return {
        $schema: "https://json-schema.org/draft/2020-12/schema",
        title: entityNameZh || "跨部门企业知识库标准结构",
        type: "object",
        additionalProperties: false,
        required,
        properties: props,
      };
    }

    function sanitizeFieldsPayload(fields) {
      return (fields || [])
        .filter((f) => f && String(f.key || "").trim())
        .map((f) => ({
          key: String(f.key || "").trim(),
          label_zh: String(f.label_zh || f.key || "").trim(),
          json_type: String(f.json_type || "string"),
          source_mapping: String(f.source_mapping || ""),
          formula_zh: String(f.formula_zh || ""),
          access_tier: String(f.access_tier || "SHARED_CONTRACT"),
          selected: Boolean(f.selected),
          description_zh: String(f.description_zh || ""),
        }));
    }

    function buildAllCatalogTables(sources, uploads) {
      const list = [];
      const seen = new Set();
      for (const s of sources || []) {
        if (!s || !s.table_name || seen.has(s.table_name)) continue;
        seen.add(s.table_name);
        list.push({
          table_name: s.table_name,
          bu_id: s.bu_id || "ecom_bu",
          access_tier: s.access_tier || "SHARED_CONTRACT",
          row_count: s.row_count,
          isUpload: false,
          labelZh: tableDisplayZh(s.table_name, s.description),
        });
      }
      for (const u of uploads || []) {
        const tbl = u.table_name || u.source_table || u.filename;
        if (!tbl || seen.has(tbl)) continue;
        seen.add(tbl);
        list.push({
          table_name: tbl,
          bu_id: u.bu_id || "ecom_bu",
          access_tier: u.access_tier || "SHARED_CONTRACT",
          row_count: u.row_count,
          isUpload: true,
          labelZh: u.filename || tbl,
        });
      }
      return list;
    }

    function parseDragPayload(e) {
      try {
        const raw = e && e.dataTransfer ? e.dataTransfer.getData("application/x-cantir") || e.dataTransfer.getData("text/plain") : "";
        if (!raw) return null;
        return JSON.parse(raw);
      } catch (_err) {
        return null;
      }
    }

    function setDragPayload(e, obj) {
      if (!e || !e.dataTransfer) return;
      const serialized = JSON.stringify(obj);
      try {
        e.dataTransfer.setData("application/x-cantir", serialized);
      } catch (_err) {
        // fallback below
      }
      try {
        e.dataTransfer.setData("text/plain", serialized);
        e.dataTransfer.effectAllowed = "copyMove";
      } catch (_err) {
        // ignore in synthetic environments
      }
    }

    async function apiJson(path, options) {
      // Always use root-relative `/api/...` so `<base href="./">` inside `/bu/<slug>/`
      // routes to the FastAPI control plane rather than dsh's Typert RPC.
      const url = path.startsWith("/") ? path : `/${path}`;
      const res = await fetch(url, {
        headers: {
          "Content-Type": "application/json",
          ...(options && options.headers ? options.headers : {}),
        },
        ...(options || {}),
      });
      const text = await res.text();
      let data = null;
      try {
        data = text ? JSON.parse(text) : null;
      } catch (_err) {
        data = null;
      }
      if (!res.ok) {
        const payload = data && data.detail && typeof data.detail === "object" ? data.detail : data || {};
        const msg =
          payload.message_zh ||
          payload.message ||
          (typeof data?.detail === "string" ? data.detail : null) ||
          `HTTP ${res.status}`;
        const code = payload.code || (data && data.code) || `http_${res.status}`;
        const err = new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
        err.status = res.status;
        err.code = code;
        err.data = payload;
        throw err;
      }
      return data;
    }

    // -------------------------------------------------------------------------
    // 3. Shared Studio Store (External Store + Live SSE + Bidirectional AI Sync)
    // -------------------------------------------------------------------------

    function createCantirStore() {
      const initialBu = detectActiveBu();
      const embedMode = detectEmbedMode();
      let state = {
        embedMode, // "standalone" | "chat" | "studio"
        syncedContext: null, // populated via `cantir:sync_context` in embed chat mode
        activeBu: initialBu,
        switchingBu: null,
        superAdminMode: readInitialSuperAdmin(),
        aiAutoSync: readInitialAiAutoSync(),
        dockOpen: embedMode === "studio" ? true : embedMode === "chat" ? false : readInitialDockOpen(),
        dockMode: readInitialDockMode(), // "kb_library" | "studio" | "security"
        dockSurface: "auto", // "auto" | "embedded" | "drawer"
        embeddedMounted: false,
        activeStep: readInitialStep(), // 1..6
        receiptFilter: "ALL", // "ALL" | "ALLOW" | "DENY"
        bootStatus: "loading", // "loading" | "ready" | "offline" | "error"
        bootError: null,
        bootstrap: null,
        workspaceId: null,
        workspace: null,
        pipeline: null,
        kbEntries: [],
        selectedTables: [],
        sources: [],
        connections: [],
        plans: [],
        missions: [],
        contracts: [],
        receipts: [],
        receiptCounts: { total: 0, denied: 0 },
        lastProbe: null,
        sseStatus: "connecting", // "live" | "connecting" | "offline"
        draftSyncNonce: 0,
        // Live AI Sync feedback state
        aiFocusBanner: null, // { messageZh, toolName, actorBu }
        aiHighlightTable: null,
        aiHighlightEntryId: null,
        // Step 2 Preview state
        previewBu: initialBu.buId,
        previewTable: null,
        previewLoading: false,
        previewData: null,
        previewDenied: null,
        previewError: null,
        // Step 3 Before/After Comparison state
        compareTable: null,
        compareView: "after", // "before" | "after"
        compareLoading: false,
        compareRaw: null,
        compareSilver: null,
        compareError: null,
        busy: {
          seed: false,
          upload: false,
          connection: false,
          canvasSave: false,
          cloneEntryId: null,
          proposeBu: null,
          compilePlanId: null,
          autoCleanse: false,
          schemaSave: false,
          pushReview: false,
          confirmBu: null,
          quickConfirm: false,
          finalApprove: false,
          bridge: false,
          signKey: null,
          probeKind: null,
        },
        banner: null, // { kind: "info"|"ok"|"warn"|"error", text: string }
      };

      const listeners = new Set();
      const seenFocusSeqs = new Set();
      let eventSource = null;
      let sseWorkspaceId = null;
      let sseConnectedAt = 0;
      let refreshTimer = null;
      let bannerTimer = null;
      let aiBannerTimer = null;
      let aiHighlightTimer = null;
      let navResetTimer = null;
      let lastStudioStateSig = "";
      let disposed = false;

      const services = {
        conversation: null,
        sidebarRight: null,
        layout: null,
      };

      function emit() {
        for (const fn of listeners) {
          try {
            fn();
          } catch (_e) {
            // Isolate subscriber errors
          }
        }
      }

      function emitStudioStateToParent(force) {
        if (disposed || state.embedMode !== "studio") return;
        const aiMsg = (state.aiFocusBanner && state.aiFocusBanner.messageZh) || "";
        const payload = {
          type: "cantir:studio_state",
          kbCount: (state.kbEntries || []).length,
          selectedTablesCount: (state.selectedTables || []).length,
          activeStep: state.activeStep,
          dockMode: state.dockMode,
          superAdminMode: state.superAdminMode,
          deniedCount: (state.receiptCounts && state.receiptCounts.denied) || 0,
          sseStatus: state.sseStatus,
          aiAutoSync: state.aiAutoSync,
          aiLinkMsg: aiMsg,
          aiLinkNotice: aiMsg,
          aiLinkTs: (state.aiFocusBanner && state.aiFocusBanner.ts) || 0,
        };
        const sig = JSON.stringify(payload);
        if (!force && sig === lastStudioStateSig) return;
        lastStudioStateSig = sig;
        postToParent(payload);
      }

      function syncBodySplitClass() {
        if (typeof document === "undefined" || !document.body) return;
        const isStandalone = state.embedMode === "standalone";
        const splitActive = !disposed && isStandalone && Boolean(state.dockOpen && !state.embeddedMounted);
        document.body.classList.toggle("cantir-split-open", splitActive);
        document.body.classList.toggle("cantir-embed-chat", !disposed && state.embedMode === "chat");
        document.body.classList.toggle("cantir-embed-studio", !disposed && state.embedMode === "studio");
      }

      function setState(patch) {
        state = { ...state, ...patch };
        syncBodySplitClass();
        emitStudioStateToParent(false);
        emit();
      }

      function setBusy(patch) {
        state = { ...state, busy: { ...state.busy, ...patch } };
        emit();
      }

      function notify(kind, text, ttlMs) {
        if (bannerTimer) clearTimeout(bannerTimer);
        setState({ banner: { kind, text } });
        if (ttlMs !== 0) {
          bannerTimer = setTimeout(() => {
            if (!disposed) setState({ banner: null });
          }, ttlMs || 4400);
        }
      }

      function closeSse() {
        if (eventSource) {
          try {
            eventSource.close();
          } catch (_e) {
            // ignore
          }
          eventSource = null;
        }
        sseWorkspaceId = null;
      }

      function scheduleRefresh(wsId) {
        if (disposed || !wsId) return;
        if (refreshTimer) clearTimeout(refreshTimer);
        refreshTimer = setTimeout(() => {
          refreshTimer = null;
          refreshWorkspace(wsId);
        }, 180);
      }

      function applyAiUiFocusEvent(rawEvt, wsId) {
        let env = null;
        try {
          env = rawEvt && rawEvt.data ? JSON.parse(rawEvt.data) : null;
        } catch (_err) {
          env = null;
        }
        const payload = env && env.payload && typeof env.payload === "object" ? env.payload : env || {};
        const seq = env && env.seq != null ? Number(env.seq) : null;

        if (seq !== null && Number.isFinite(seq)) {
          if (seenFocusSeqs.has(seq)) return;
          seenFocusSeqs.add(seq);
        }

        // Always update canvas tables & refresh data when AI touches workspace state
        if (Array.isArray(payload.selected_tables)) {
          setState({ selectedTables: payload.selected_tables.slice() });
        }
        scheduleRefresh(wsId);

        // Skip jumping view for old historical events replayed right at initial SSE handshake
        if (env && env.created_at) {
          const eventTs = Date.parse(env.created_at);
          const sinceConnect = Date.now() - sseConnectedAt;
          if (Number.isFinite(eventTs) && Date.now() - eventTs > 15000 && sinceConnect < 1500) {
            return;
          }
        }

        if (!state.aiAutoSync) return;

        const nextPatch = {
          dockOpen: true,
          aiFocusBanner: {
            messageZh: payload.message_zh || "AI 已同步聚焦右侧工作台视图",
            toolName: payload.tool_name || "",
            actorBu: payload.actor_bu || "",
            ts: Date.now(),
          },
        };

        if (payload.view === "kb_library" || payload.view === "studio" || payload.view === "security") {
          nextPatch.dockMode = payload.view;
          writeSession(STORAGE_DOCK_MODE, payload.view);
        }
        if (typeof payload.step === "number" && payload.step >= 1 && payload.step <= 6) {
          nextPatch.activeStep = payload.step;
          writeSession(STORAGE_ACTIVE_STEP, String(payload.step));
          if (!nextPatch.dockMode) {
            nextPatch.dockMode = "studio";
            writeSession(STORAGE_DOCK_MODE, "studio");
          }
        }
        if (payload.highlight_table) {
          nextPatch.aiHighlightTable = payload.highlight_table;
          nextPatch.previewTable = payload.highlight_table;
        } else if (payload.highlight_table === null) {
          nextPatch.aiHighlightTable = null;
        }
        if (payload.highlight_entry_id) {
          nextPatch.aiHighlightEntryId = payload.highlight_entry_id;
        } else if (payload.highlight_entry_id === null) {
          nextPatch.aiHighlightEntryId = null;
        }

        writeSession(STORAGE_DOCK_OPEN, "1");
        setState(nextPatch);
        if (!state.embeddedMounted) {
          tryOpenNativeDock();
        }

        if (payload.highlight_table && (payload.step === 2 || nextPatch.activeStep === 2)) {
          loadTablePreview(payload.highlight_table, payload.actor_bu || state.previewBu);
        }

        if (aiBannerTimer) clearTimeout(aiBannerTimer);
        aiBannerTimer = setTimeout(() => {
          if (!disposed) setState({ aiFocusBanner: null });
        }, 12000);

        if (aiHighlightTimer) clearTimeout(aiHighlightTimer);
        aiHighlightTimer = setTimeout(() => {
          if (!disposed) setState({ aiHighlightTable: null, aiHighlightEntryId: null });
        }, 15000);
      }

      function handleTablesUpdatedEvent(rawEvt, wsId) {
        try {
          const env = rawEvt && rawEvt.data ? JSON.parse(rawEvt.data) : null;
          const payload = env && env.payload && typeof env.payload === "object" ? env.payload : env || {};
          const tbls = payload.tables || payload.selected_tables;
          if (Array.isArray(tbls)) {
            setState({ selectedTables: tbls.slice() });
          }
        } catch (_err) {
          // ignore parse errors
        }
        scheduleRefresh(wsId);
      }

      function connectSse(wsId) {
        if (disposed || !wsId || state.embedMode === "chat" || typeof EventSource === "undefined") return;
        if (sseWorkspaceId === wsId && eventSource) return;
        closeSse();
        sseWorkspaceId = wsId;
        sseConnectedAt = Date.now();
        setState({ sseStatus: "connecting" });
        try {
          const es = new EventSource(`/api/workspaces/${encodeURIComponent(wsId)}/events`);
          eventSource = es;
          es.onopen = () => {
            if (!disposed && eventSource === es) setState({ sseStatus: "live" });
          };
          es.onerror = () => {
            if (!disposed && eventSource === es) setState({ sseStatus: "connecting" });
          };
          const handleEvt = () => scheduleRefresh(wsId);
          es.onmessage = handleEvt;
          for (const type of SSE_EVENT_TYPES) {
            if (type === "kb_ui_focus") {
              es.addEventListener(type, (evt) => applyAiUiFocusEvent(evt, wsId));
            } else if (type === "kb_tables_updated") {
              es.addEventListener(type, (evt) => handleTablesUpdatedEvent(evt, wsId));
            } else {
              es.addEventListener(type, handleEvt);
            }
          }
        } catch (_err) {
          setState({ sseStatus: "offline" });
        }
      }

      function pickDefaultPreviewTable(sources, buId, selectedTables) {
        if (Array.isArray(selectedTables) && selectedTables.length > 0) {
          return selectedTables[0];
        }
        if (!Array.isArray(sources) || sources.length === 0) return null;
        if (buId === "fin_bu") {
          const finPrimary = sources.find((s) => s.table_name === "fin_recognized_rev_gl");
          if (finPrimary) return finPrimary.table_name;
          const anyFin = sources.find((s) => s.bu_id === "fin_bu");
          if (anyFin) return anyFin.table_name;
        }
        const ecomPrimary = sources.find((s) => s.table_name === "ods_ch_order_events_raw");
        if (ecomPrimary) return ecomPrimary.table_name;
        return sources[0].table_name;
      }

      async function refreshWorkspace(wsId, overrideSuperAdmin) {
        if (disposed || !wsId) return;
        const actorBu = state.activeBu.buId;
        const useSuperAdmin = typeof overrideSuperAdmin === "boolean" ? overrideSuperAdmin : state.superAdminMode;
        const actorRole = actorRoleForMode(useSuperAdmin);
        const enc = encodeURIComponent(wsId);
        const results = await Promise.allSettled([
          apiJson(`/api/workspaces/${enc}`),
          apiJson(
            `/api/workspaces/${enc}/sources?actor_bu=${encodeURIComponent(actorBu)}&actor_role=${encodeURIComponent(actorRole)}`
          ),
          apiJson(`/api/workspaces/${enc}/kb/pipeline`),
          apiJson(`/api/workspaces/${enc}/kb/entries`),
          apiJson(`/api/workspaces/${enc}/connections`),
          apiJson(`/api/workspaces/${enc}/cleansing/plans`),
          apiJson(`/api/workspaces/${enc}/missions`),
          apiJson(`/api/workspaces/${enc}/contracts`),
          apiJson(`/api/workspaces/${enc}/audit-receipts?limit=120`),
        ]);
        if (disposed) return;

        const next = { workspaceId: wsId, bootStatus: "ready", bootError: null };
        if (results[0].status === "fulfilled" && results[0].value) next.workspace = results[0].value;
        if (results[1].status === "fulfilled" && results[1].value) next.sources = results[1].value.sources || [];
        if (results[2].status === "fulfilled" && results[2].value) next.pipeline = results[2].value;

        const pipeEntries =
          next.pipeline && Array.isArray(next.pipeline.kb_entries) ? next.pipeline.kb_entries : null;
        if (results[3].status === "fulfilled" && results[3].value && Array.isArray(results[3].value.entries)) {
          next.kbEntries = results[3].value.entries;
        } else if (pipeEntries) {
          next.kbEntries = pipeEntries;
        }

        if (results[4].status === "fulfilled" && results[4].value) {
          next.connections = results[4].value.connections || (Array.isArray(results[4].value) ? results[4].value : []);
        } else if (next.pipeline && Array.isArray(next.pipeline.connections)) {
          next.connections = next.pipeline.connections;
        }
        if (results[5].status === "fulfilled" && results[5].value) next.plans = results[5].value.plans || [];
        if (results[6].status === "fulfilled" && results[6].value) next.missions = results[6].value.missions || [];
        if (results[7].status === "fulfilled" && results[7].value) next.contracts = results[7].value.contracts || [];
        if (results[8].status === "fulfilled" && results[8].value) {
          next.receipts = results[8].value.receipts || [];
          next.receiptCounts = {
            total: results[8].value.total_count || next.receipts.length,
            denied: results[8].value.denied_count || 0,
          };
        }

        const effectiveSources = next.sources || state.sources;
        if (next.pipeline && Array.isArray(next.pipeline.selected_tables)) {
          next.selectedTables = next.pipeline.selected_tables.slice();
        } else if (state.selectedTables.length === 0 && effectiveSources.length > 0) {
          const avail = new Set(effectiveSources.map((s) => s.table_name));
          const defaults = DEFAULT_CANVAS_TABLES.filter((t) => avail.has(t));
          next.selectedTables = defaults.length > 0 ? defaults : effectiveSources.slice(0, 4).map((s) => s.table_name);
        }

        const effectiveSelected = next.selectedTables || state.selectedTables;
        if (!state.previewTable && effectiveSources.length > 0) {
          next.previewTable = pickDefaultPreviewTable(effectiveSources, state.previewBu, effectiveSelected);
        }
        if (!state.compareTable && effectiveSources.length > 0) {
          next.compareTable = pickDefaultPreviewTable(effectiveSources, "ecom_bu", effectiveSelected);
        }

        setState(next);
        connectSse(wsId);
      }

      async function hydrate() {
        if (disposed) return;
        const bu = detectActiveBu();
        if (state.embedMode === "chat") {
          setState({ bootStatus: "ready", bootError: null, activeBu: bu, previewBu: bu.buId, sseStatus: "live" });
          postToParent({ type: "cantir:chat_ready", buSlug: bu.slug, buId: bu.buId });
          return;
        }
        setState({ bootStatus: "loading", bootError: null, activeBu: bu, previewBu: bu.buId });
        try {
          let wsId = null;
          let bootstrapData = null;
          try {
            bootstrapData = await apiJson("/api/cantir/bootstrap?auto_seed=true");
            wsId =
              (bootstrapData &&
                (bootstrapData.workspace_id || (bootstrapData.workspace && bootstrapData.workspace.workspace_id))) ||
              null;
          } catch (_bootErr) {
            const list = await apiJson("/api/workspaces");
            const existing = list && Array.isArray(list.workspaces) ? list.workspaces[0] : null;
            if (existing) {
              wsId = existing.workspace_id;
            } else {
              const created = await apiJson("/api/workspaces", {
                method: "POST",
                body: JSON.stringify({
                  name: "青岚轻户外 · 企业知识库工作区",
                  enterprise_name: "青岚轻户外 (Qinglan Outdoor)",
                  description: "跨部门财务与电商协同知识库构建与治理工作区",
                }),
              });
              wsId = created && created.workspace_id;
            }
          }
          if (disposed) return;
          if (!wsId) {
            setState({ bootStatus: "offline", bootError: "未获取到有效工作区。", bootstrap: bootstrapData });
            return;
          }
          setState({ bootstrap: bootstrapData, workspaceId: wsId });
          await refreshWorkspace(wsId);
        } catch (err) {
          if (!disposed) {
            setState({
              bootStatus: "offline",
              bootError: err && err.message ? err.message : "无法连接到 Cantir 本地服务",
              sseStatus: "offline",
            });
          }
        }
      }

      // -----------------------------------------------------------------------
      // Super-Admin Mode & AI Auto-Sync Toggles
      // -----------------------------------------------------------------------

      function toggleSuperAdminMode(forceVal) {
        const nextVal = typeof forceVal === "boolean" ? forceVal : !state.superAdminMode;
        writeSession(STORAGE_SUPER_ADMIN, nextVal ? "1" : "0");
        setState({ superAdminMode: nextVal });
        notify(
          nextVal ? "ok" : "warn",
          nextVal
            ? "👑 已开启超管权限（全局可看所有 11 张表，手机号等绝密列仍自动脱敏）"
            : "🔒 已切换至隔离校验视角（跨部门受限表将实时触发 403 拦截）"
        );
        if (state.workspaceId) {
          refreshWorkspace(state.workspaceId, nextVal);
          if (state.previewTable) {
            loadTablePreview(state.previewTable, state.previewBu, nextVal);
          }
        }
      }

      function toggleAiAutoSync(forceVal) {
        const nextVal = typeof forceVal === "boolean" ? forceVal : !state.aiAutoSync;
        writeSession(STORAGE_AI_AUTO_SYNC, nextVal ? "1" : "0");
        setState({ aiAutoSync: nextVal });
        notify("info", nextVal ? "🔗 AI 双向联动已开启：对话调用工具时自动聚焦右侧视图" : "🔗 AI 自动跳转已暂停（仍可手动切换）");
      }

      // -----------------------------------------------------------------------
      // Debounced BU Process Switcher (Zero Double-Click / Stale Jump Bug)
      // -----------------------------------------------------------------------

      function switchBu(profile) {
        if (!profile || profile.buId === state.activeBu.buId) return;
        if (buNavigationLocked || state.switchingBu) return;
        buNavigationLocked = true;
        setState({ switchingBu: profile.buId });
        writeSession(STORAGE_DOCK_OPEN, "1");
        writeSession(STORAGE_ACTIVE_STEP, String(state.activeStep));
        writeSession(STORAGE_DOCK_MODE, state.dockMode || "studio");
        writeSession(STORAGE_SUPER_ADMIN, state.superAdminMode ? "1" : "0");
        if (typeof window !== "undefined") {
          window.location.href = profile.path;
        }
        if (navResetTimer) clearTimeout(navResetTimer);
        navResetTimer = setTimeout(() => {
          buNavigationLocked = false;
          if (!disposed) setState({ switchingBu: null });
        }, 6000);
      }

      // -----------------------------------------------------------------------
      // Dock & Step Controls (3 Modes: kb_library | studio | security)
      // -----------------------------------------------------------------------

      function normalizeDockMode(mode) {
        if (mode === "kb_library" || mode === "security" || mode === "studio") return mode;
        return "studio";
      }

      function setActiveStep(stepIndex) {
        const safe = Math.min(6, Math.max(1, Number(stepIndex) || 1));
        writeSession(STORAGE_ACTIVE_STEP, String(safe));
        writeSession(STORAGE_DOCK_MODE, "studio");
        writeSession(STORAGE_DOCK_OPEN, "1");
        setState({ activeStep: safe, dockMode: "studio", dockOpen: true });
      }

      function setDockMode(targetMode) {
        const mode = normalizeDockMode(targetMode);
        writeSession(STORAGE_DOCK_OPEN, "1");
        writeSession(STORAGE_DOCK_MODE, mode);
        setState({ dockMode: mode, dockOpen: true });
        if (!state.embeddedMounted) {
          tryOpenNativeDock();
        }
      }

      function closeNativeDockIfOpen() {
        if (!services.sidebarRight || typeof document === "undefined") return false;
        const host = document.querySelector("[data-conversation-session]");
        const sid = host && host.getAttribute("data-conversation-session");
        if (
          sid &&
          typeof services.sidebarRight.tabsIn === "function" &&
          typeof services.sidebarRight.closeIn === "function"
        ) {
          const tab = services.sidebarRight.tabsIn(sid).find((t) => t && t.kind === STUDIO_TAB_KIND);
          if (tab) {
            services.sidebarRight.closeIn(sid, tab.id);
            return true;
          }
        }
        if (typeof services.sidebarRight.toggleExpanded === "function" && state.embeddedMounted) {
          services.sidebarRight.toggleExpanded();
          return true;
        }
        return false;
      }

      function tryOpenNativeDock() {
        if (!services.sidebarRight) return false;
        const host = typeof document !== "undefined" ? document.querySelector("[data-conversation-session]") : null;
        if (!host) return false;
        try {
          services.sidebarRight.openTab(STUDIO_TAB_KIND);
          return true;
        } catch (_err) {
          return false;
        }
      }

      function closeDock() {
        writeSession(STORAGE_DOCK_OPEN, "0");
        if (state.embeddedMounted) {
          closeNativeDockIfOpen();
        }
        setState({ dockOpen: false });
      }

      function openOrToggleDockMode(targetMode) {
        const mode = normalizeDockMode(targetMode);
        const currentlyVisible = Boolean(state.dockOpen || state.embeddedMounted);

        if (currentlyVisible && state.dockMode === mode) {
          closeDock();
          return;
        }

        writeSession(STORAGE_DOCK_OPEN, "1");
        writeSession(STORAGE_DOCK_MODE, mode);
        setState({ dockMode: mode, dockOpen: true });

        if (!state.embeddedMounted) {
          tryOpenNativeDock();
        }
      }

      function notifyEmbeddedMount(mounted) {
        if (disposed) return;
        if (mounted) {
          setState({ embeddedMounted: true, dockSurface: "embedded", dockOpen: true });
        } else {
          const wasEmbedded = state.dockSurface === "embedded";
          setState({
            embeddedMounted: false,
            dockOpen: wasEmbedded ? false : state.dockOpen,
            dockSurface: wasEmbedded ? "auto" : state.dockSurface,
          });
          if (wasEmbedded) writeSession(STORAGE_DOCK_OPEN, "0");
        }
      }

      // -----------------------------------------------------------------------
      // Multi-Table Drag-and-Drop Canvas Actions + Existing KB Clone
      // -----------------------------------------------------------------------

      async function updateCanvasTables(nextTables, source) {
        const wsId = state.workspaceId;
        const deduped = [];
        const seen = new Set();
        for (const t of nextTables || []) {
          if (typeof t === "string" && t.trim() && !seen.has(t.trim())) {
            seen.add(t.trim());
            deduped.push(t.trim());
          }
        }
        const prev = state.selectedTables.slice();
        setState({ selectedTables: deduped });
        if (!wsId) return true;

        setBusy({ canvasSave: true });
        try {
          const res = await apiJson(`/api/workspaces/${encodeURIComponent(wsId)}/kb/canvas-tables`, {
            method: "PUT",
            body: JSON.stringify({
              tables: deduped,
              source: source || "user_drag",
            }),
          });
          if (res && Array.isArray(res.tables)) {
            setState({ selectedTables: res.tables.slice() });
          }
          return true;
        } catch (err) {
          setState({ selectedTables: prev });
          notify("error", `更新画布选表失败：${err.message}`);
          return false;
        } finally {
          setBusy({ canvasSave: false });
        }
      }

      async function cloneEntryToDraft(entryId) {
        const wsId = state.workspaceId;
        if (!wsId || !entryId || state.busy.cloneEntryId) return false;
        setBusy({ cloneEntryId: entryId });
        try {
          await apiJson(
            `/api/workspaces/${encodeURIComponent(wsId)}/kb/entries/${encodeURIComponent(entryId)}/clone-draft`,
            {
              method: "POST",
              body: JSON.stringify({}),
            }
          );
          writeSession(STORAGE_ACTIVE_STEP, "4");
          writeSession(STORAGE_DOCK_MODE, "studio");
          writeSession(STORAGE_DOCK_OPEN, "1");
          setState({
            activeStep: 4,
            dockMode: "studio",
            dockOpen: true,
            draftSyncNonce: state.draftSyncNonce + 1,
          });
          notify("ok", "已克隆到第 4 步字段草案，可拖拽调整字段后重新发布新版本。");
          await refreshWorkspace(wsId);
          return true;
        } catch (err) {
          notify("error", `克隆知识库版本失败：${err.message}`);
          return false;
        } finally {
          setBusy({ cloneEntryId: null });
        }
      }

      // -----------------------------------------------------------------------
      // Step 1 Actions: Seed, File Upload, Read-Only DB Connection
      // -----------------------------------------------------------------------

      async function seedData() {
        const wsId = state.workspaceId;
        if (!wsId || state.busy.seed) return;
        setBusy({ seed: true });
        try {
          const res = await apiJson(`/api/workspaces/${encodeURIComponent(wsId)}/seed`, {
            method: "POST",
            body: JSON.stringify({ seed: 42 }),
          });
          const rows = res && res.manifest ? res.manifest.total_rows : 505600;
          notify("ok", `演示库已就绪：${fmtInt(rows)} 行（11 张表）+ 2 套基线企业知识库。`);
          await refreshWorkspace(wsId);
        } catch (err) {
          notify("error", `初始化演示数据失败：${err.message}`);
        } finally {
          setBusy({ seed: false });
        }
      }

      async function uploadKnowledgeFile(file, buId) {
        const wsId = state.workspaceId;
        if (!wsId || !file || state.busy.upload) return null;
        if (file.size > MAX_UPLOAD_BYTES) {
          notify("error", "文件超过 10 MB 限制，请拆分后上传。");
          return null;
        }
        setBusy({ upload: true });
        try {
          const extKind = inferUploadKind(file.name);
          const isBinary = extKind === "xlsx";
          const rawContent = await new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onerror = () => reject(new Error("读取本地文件失败"));
            reader.onload = () => resolve(typeof reader.result === "string" ? reader.result : "");
            if (isBinary) {
              reader.readAsDataURL(file);
            } else {
              reader.readAsText(file, "utf-8");
            }
          });
          const bodyPayload = {
            filename: file.name,
            bu_id: buId || "ecom_bu",
            kind: extKind,
          };
          if (isBinary) {
            const commaIdx = rawContent.indexOf(",");
            bodyPayload.content_base64 = commaIdx >= 0 ? rawContent.slice(commaIdx + 1) : rawContent;
          } else {
            bodyPayload.content_text = rawContent;
          }
          const res = await apiJson(`/api/workspaces/${encodeURIComponent(wsId)}/uploads`, {
            method: "POST",
            body: JSON.stringify(bodyPayload),
          });
          notify("ok", `已上传「${file.name}」（${fmtInt(res?.row_count || 0)} 行），已出现在左侧数据表池。`);
          await refreshWorkspace(wsId);
          return res;
        } catch (err) {
          notify("error", `上传失败：${err.message}`);
          return null;
        } finally {
          setBusy({ upload: false });
        }
      }

      async function createDbConnection(form) {
        const wsId = state.workspaceId;
        if (!wsId || state.busy.connection) return false;
        setBusy({ connection: true });
        try {
          const isDuck = form.adapter_kind === "duckdb_local";
          const portNum = Number(form.port);
          const payload = {
            name: String(form.name || "").trim(),
            adapter_kind: form.adapter_kind || "clickhouse_http",
            bu_id: form.bu_id || "ecom_bu",
            host: String(form.host || "127.0.0.1").trim(),
            port: isDuck
              ? null
              : Number.isFinite(portNum) && portNum > 0
              ? portNum
              : form.adapter_kind === "postgres_ro"
              ? 5432
              : 8123,
            database: String(form.database || "default").trim(),
            username: String(form.username || "readonly").trim(),
            readonly_mode: true,
          };
          const res = await apiJson(`/api/workspaces/${encodeURIComponent(wsId)}/connections`, {
            method: "POST",
            body: JSON.stringify(payload),
          });
          const statusMsg =
            (res && (res.health_message_zh || res.status_zh || res.message_zh)) || "已通过只读校验并接入";
          notify("ok", `数据库「${payload.name}」：${statusMsg}`);
          await refreshWorkspace(wsId);
          return true;
        } catch (err) {
          notify("error", `数据库连接测试失败：${err.message}`);
          return false;
        } finally {
          setBusy({ connection: false });
        }
      }

      // -----------------------------------------------------------------------
      // Step 2 & Step 3 Previews (PEP-Guarded Raw & Silver Samples)
      // -----------------------------------------------------------------------

      async function loadTablePreview(tableName, actorBu, overrideSuperAdmin) {
        const wsId = state.workspaceId;
        const targetTable = tableName || state.previewTable;
        const targetBu = actorBu || state.previewBu || state.activeBu.buId;
        const useSuperAdmin = typeof overrideSuperAdmin === "boolean" ? overrideSuperAdmin : state.superAdminMode;
        const actorRole = actorRoleForMode(useSuperAdmin);
        if (!wsId || !targetTable) return;

        setState({
          previewTable: targetTable,
          previewBu: targetBu,
          previewLoading: true,
          previewDenied: null,
          previewError: null,
        });

        try {
          const data = await apiJson(
            `/api/workspaces/${encodeURIComponent(wsId)}/sources/${encodeURIComponent(targetTable)}/preview?actor_bu=${encodeURIComponent(targetBu)}&stage=raw&limit=10&actor_role=${encodeURIComponent(actorRole)}`
          );
          if (!disposed) {
            setState({
              previewLoading: false,
              previewData: data,
              previewDenied: null,
              previewError: null,
            });
          }
        } catch (err) {
          if (disposed) return;
          if (err && err.status === 403) {
            const p = err.data || {};
            setState({
              previewLoading: false,
              previewData: null,
              previewDenied: {
                status: 403,
                table_name: p.table_name || targetTable,
                code: p.code || err.code || "policy_denied",
                message_zh:
                  p.message_zh ||
                  "隔离校验视角拦截：无权查看对方绝密原始数据，可切回归属部门或开启超管演示预览。",
                receipt_id: p.receipt_id || "",
                requested_tier: p.requested_tier || "PRIVATE_NEVER_CROSS",
                owner_bu: p.owner_bu || "",
              },
              previewError: null,
            });
          } else {
            setState({
              previewLoading: false,
              previewData: null,
              previewDenied: null,
              previewError: err && err.message ? err.message : "预览加载失败",
            });
          }
        }
      }

      async function loadBeforeAfterCompare(tableName) {
        const wsId = state.workspaceId;
        const targetTable = tableName || state.compareTable;
        if (!wsId || !targetTable) return;
        const src = state.sources.find((s) => s.table_name === targetTable);
        const ownerBu = (src && src.bu_id) || (targetTable.startsWith("fin_") ? "fin_bu" : "ecom_bu");
        const actorRole = actorRoleForMode(state.superAdminMode);

        setState({
          compareTable: targetTable,
          compareLoading: true,
          compareError: null,
        });

        const encWs = encodeURIComponent(wsId);
        const encTbl = encodeURIComponent(targetTable);
        const encBu = encodeURIComponent(ownerBu);
        const encRole = encodeURIComponent(actorRole);
        const [rawRes, silverRes] = await Promise.allSettled([
          apiJson(`/api/workspaces/${encWs}/sources/${encTbl}/preview?actor_bu=${encBu}&stage=raw&limit=6&actor_role=${encRole}`),
          apiJson(`/api/workspaces/${encWs}/sources/${encTbl}/preview?actor_bu=${encBu}&stage=silver&limit=6&actor_role=${encRole}`),
        ]);
        if (disposed) return;
        const errMsg =
          silverRes.status === "rejected"
            ? silverRes.reason?.message || "尚未编译该表清洗视图，请先执行只读清洗。"
            : null;
        setState({
          compareLoading: false,
          compareRaw: rawRes.status === "fulfilled" ? rawRes.value : null,
          compareSilver: silverRes.status === "fulfilled" ? silverRes.value : null,
          compareError: errMsg,
        });
      }

      function jumpToPreviewSource(tableName, buId) {
        writeSession(STORAGE_ACTIVE_STEP, "2");
        writeSession(STORAGE_DOCK_MODE, "studio");
        writeSession(STORAGE_DOCK_OPEN, "1");
        const nextBu = buId || state.previewBu;
        setState({ activeStep: 2, dockMode: "studio", dockOpen: true, previewTable: tableName, previewBu: nextBu });
        loadTablePreview(tableName, nextBu);
      }

      // -----------------------------------------------------------------------
      // Step 3 Actions: Inspect, Propose, Compile Read-Only Silver Views
      // -----------------------------------------------------------------------

      async function proposePlanForBu(buId) {
        const wsId = state.workspaceId;
        if (!wsId || state.busy.proposeBu) return null;
        setBusy({ proposeBu: buId });
        try {
          await apiJson(`/api/workspaces/${encodeURIComponent(wsId)}/cleansing/inspect`, {
            method: "POST",
            body: JSON.stringify({ bu_id: buId }),
          });
          const plan = await apiJson(`/api/workspaces/${encodeURIComponent(wsId)}/cleansing/propose`, {
            method: "POST",
            body: JSON.stringify({ bu_id: buId }),
          });
          notify("ok", `${buLabelZh(buId)}清洗方案 v${plan.version} 已生成，确认后编译只读视图。`);
          await refreshWorkspace(wsId);
          return plan;
        } catch (err) {
          notify("error", `${buLabelZh(buId)}检测失败：${err.message}`);
          return null;
        } finally {
          setBusy({ proposeBu: null });
        }
      }

      async function compilePlan(plan) {
        const wsId = state.workspaceId;
        if (!wsId || !plan || state.busy.compilePlanId) return false;
        setBusy({ compilePlanId: plan.plan_id });
        try {
          const resp = await apiJson(
            `/api/workspaces/${encodeURIComponent(wsId)}/cleansing/${encodeURIComponent(plan.plan_id)}/compile`,
            {
              method: "POST",
              body: JSON.stringify({
                bu_id: plan.bu_id,
                plan_sha256: plan.plan_sha256,
                approved_by: `local-simulated-bu-actor:${state.activeBu.buId}`,
                expected_version: plan.version,
              }),
            }
          );
          const qCount = resp && resp.compiled ? resp.compiled.quarantine_row_count : 0;
          notify("ok", `${buLabelZh(plan.bu_id)}只读清洗视图已编译（隔离 ${fmtInt(qCount)} 行脏数据，原库零改动）。`);
          await refreshWorkspace(wsId);
          return true;
        } catch (err) {
          notify("error", `编译只读视图失败：${err.message}`);
          return false;
        } finally {
          setBusy({ compilePlanId: null });
        }
      }

      async function autoCleanseBothBus() {
        const wsId = state.workspaceId;
        if (!wsId || state.busy.autoCleanse) return;
        setBusy({ autoCleanse: true });
        try {
          for (const buId of ["ecom_bu", "fin_bu"]) {
            const existing = state.plans
              .filter((p) => p.bu_id === buId)
              .sort((a, b) => (b.version || 0) - (a.version || 0))[0];
            if (existing && existing.status === "compiled") continue;

            let targetPlan = existing;
            if (!targetPlan) {
              await apiJson(`/api/workspaces/${encodeURIComponent(wsId)}/cleansing/inspect`, {
                method: "POST",
                body: JSON.stringify({ bu_id: buId }),
              });
              targetPlan = await apiJson(`/api/workspaces/${encodeURIComponent(wsId)}/cleansing/propose`, {
                method: "POST",
                body: JSON.stringify({ bu_id: buId }),
              });
            }
            if (targetPlan && targetPlan.status !== "compiled") {
              await apiJson(
                `/api/workspaces/${encodeURIComponent(wsId)}/cleansing/${encodeURIComponent(targetPlan.plan_id)}/compile`,
                {
                  method: "POST",
                  body: JSON.stringify({
                    bu_id: targetPlan.bu_id,
                    plan_sha256: targetPlan.plan_sha256,
                    approved_by: `local-simulated-bu-actor:${state.activeBu.buId}`,
                    expected_version: targetPlan.version,
                  }),
                }
              );
            }
          }
          notify("ok", "双部门只读清洗视图编译完成！可对比清洗前后或进入第 4 步。");
          await refreshWorkspace(wsId);
          loadBeforeAfterCompare(state.compareTable || "ods_ch_order_events_raw");
        } catch (err) {
          notify("error", `一键只读清洗中断：${err.message}`);
        } finally {
          setBusy({ autoCleanse: false });
        }
      }

      // -----------------------------------------------------------------------
      // Step 4, 5, 6 Actions: Schema Draft, Push Review, Dual Confirm, Quick Confirm, Final Approve
      // -----------------------------------------------------------------------

      async function saveSchemaDraft(entityNameZh, fields) {
        const wsId = state.workspaceId;
        if (!wsId || state.busy.schemaSave) return null;
        setBusy({ schemaSave: true });
        try {
          const res = await apiJson(`/api/workspaces/${encodeURIComponent(wsId)}/kb/schema-draft`, {
            method: "PUT",
            body: JSON.stringify({
              entity_name_zh: String(entityNameZh || "").trim() || "青岚轻户外·跨部门经营对账知识条目",
              fields: sanitizeFieldsPayload(fields),
            }),
          });
          const draft = (res && res.schema_draft) || res;
          notify("ok", `字段草案已保存（v${draft?.version || 1} · ${shortHash(draft?.schema_sha256)}）。`);
          await refreshWorkspace(wsId);
          return draft;
        } catch (err) {
          notify("error", `保存字段草案失败：${err.message}`);
          return null;
        } finally {
          setBusy({ schemaSave: false });
        }
      }

      async function pushSchemaReview(schemaSha256, note) {
        const wsId = state.workspaceId;
        if (!wsId || state.busy.pushReview) return false;
        setBusy({ pushReview: true });
        try {
          await apiJson(`/api/workspaces/${encodeURIComponent(wsId)}/kb/push-review`, {
            method: "POST",
            body: JSON.stringify({
              schema_sha256: schemaSha256,
              note: note || "已完成 JSON 字段设计，推送业务核对确认。",
            }),
          });
          notify("ok", "已锁定字段指纹并推送业务确认。");
          await refreshWorkspace(wsId);
          return true;
        } catch (err) {
          notify("error", `推送业务确认失败：${err.message}`);
          return false;
        } finally {
          setBusy({ pushReview: false });
        }
      }

      async function submitBusinessConfirm(actorBu, decision, version, schemaSha256, note) {
        const wsId = state.workspaceId;
        if (!wsId || state.busy.confirmBu) return false;
        setBusy({ confirmBu: actorBu });
        try {
          const resp = await apiJson(`/api/workspaces/${encodeURIComponent(wsId)}/kb/business-confirm`, {
            method: "POST",
            body: JSON.stringify({
              actor_bu: actorBu,
              decision: decision || "approved",
              version,
              schema_sha256: schemaSha256,
              note: String(note || "").trim() || `${buLabelZh(actorBu)}已核对字段口径无误。`,
            }),
          });
          if (decision === "rejected") {
            notify("warn", `${buLabelZh(actorBu)}已退回修改，可回第 4 步调整。`);
          } else if (resp && resp.final_approval_unlocked) {
            notify("ok", `${buLabelZh(actorBu)}已签字！双方确认达成，第 6 步终审已解锁。`);
          } else {
            notify("ok", `${buLabelZh(actorBu)}已确认（1/2），等待另一部门确认。`);
          }
          await refreshWorkspace(wsId);
          return true;
        } catch (err) {
          notify("error", `${buLabelZh(actorBu)}确认失败：${err.message}`);
          return false;
        } finally {
          setBusy({ confirmBu: null });
        }
      }

      async function superAdminQuickConfirm(version, schemaSha256, approverName, note, needsPushFirst) {
        const wsId = state.workspaceId;
        if (!wsId || state.busy.quickConfirm) return false;
        setBusy({ quickConfirm: true });
        try {
          if (needsPushFirst) {
            await apiJson(`/api/workspaces/${encodeURIComponent(wsId)}/kb/push-review`, {
              method: "POST",
              body: JSON.stringify({
                schema_sha256: schemaSha256,
                note: "超管一键双边代签前自动锁定当前草案哈希。",
              }),
            });
          }
          await apiJson(`/api/workspaces/${encodeURIComponent(wsId)}/kb/super-admin-quick-confirm`, {
            method: "POST",
            body: JSON.stringify({
              version,
              schema_sha256: schemaSha256,
              approver_name: String(approverName || "").trim() || "陈明（企业超管）",
              note: String(note || "").trim() || "超管权限演示快捷代签：财务与电商双边口径核验一致。",
            }),
          });
          notify("ok", "👑 超管一键双边代签完成（2/2）！第 6 步终审入库已解锁。");
          await refreshWorkspace(wsId);
          return true;
        } catch (err) {
          notify("error", `超管一键代签失败：${err.message}`);
          return false;
        } finally {
          setBusy({ quickConfirm: false });
        }
      }

      async function submitFinalApprove(approverName, version, schemaSha256, note) {
        const wsId = state.workspaceId;
        if (!wsId || state.busy.finalApprove) return false;
        setBusy({ finalApprove: true });
        try {
          const res = await apiJson(`/api/workspaces/${encodeURIComponent(wsId)}/kb/final-approve`, {
            method: "POST",
            body: JSON.stringify({
              actor_role: "kb_admin",
              approver_name: String(approverName || "").trim() || "陈明（企业超管）",
              version,
              schema_sha256: schemaSha256,
              note: String(note || "").trim() || "核验清洗视图、JSON 指纹与双边口径一致，批准正式入库。",
            }),
          });
          const entry = (res && res.entry) || res;
          notify("ok", `终审通过！企业知识库 ${entry?.version || "v1.0"} 已生效入库。`, 6000);
          await refreshWorkspace(wsId);
          return true;
        } catch (err) {
          notify("error", `高权限终审被拦截：${err.message}`);
          return false;
        } finally {
          setBusy({ finalApprove: false });
        }
      }

      async function runDeterministicBridge() {
        const wsId = state.workspaceId;
        if (!wsId || state.busy.bridge) return;
        setBusy({ bridge: true });
        try {
          await apiJson(`/api/workspaces/${encodeURIComponent(wsId)}/missions/de-alignment`, {
            method: "POST",
            body: JSON.stringify({
              execution_mode: "deterministic_local",
              fiscal_month: "2026-10",
              drift_month: "2026-11",
            }),
          });
          notify("ok", "跨部门三数口径对账已实时计算完成。");
          await refreshWorkspace(wsId);
        } catch (err) {
          notify("warn", `口径对账未就绪：${err.message}`);
        } finally {
          setBusy({ bridge: false });
        }
      }

      async function signTicket(ticket, actorBu) {
        const wsId = state.workspaceId;
        const signKey = `${ticket.ticket_id}:${actorBu}`;
        if (!wsId || state.busy.signKey) return;
        setBusy({ signKey });
        try {
          const resp = await apiJson(
            `/api/workspaces/${encodeURIComponent(wsId)}/adjudications/${encodeURIComponent(ticket.ticket_id)}/sign`,
            {
              method: "POST",
              body: JSON.stringify({
                actor_bu: actorBu,
                decision: "approve",
                version: ticket.version,
                payload_sha256: ticket.payload_sha256,
                note: `${buLabelZh(actorBu)}于工作台签署统一口径契约`,
              }),
            }
          );
          if (resp && resp.published_contract) {
            notify("ok", `双方签收完成：${resp.published_contract.contract_name} 已正式生效。`);
          } else {
            notify("info", `${buLabelZh(actorBu)}已签字（1/2），等待另一部门确认。`);
          }
          await refreshWorkspace(wsId);
        } catch (err) {
          notify("error", `契约签收失败：${err.message}`);
        } finally {
          setBusy({ signKey: null });
        }
      }

      async function runProbe(probeKind) {
        const wsId = state.workspaceId;
        if (!wsId || state.busy.probeKind) return;
        setBusy({ probeKind });
        try {
          const res = await apiJson(`/api/workspaces/${encodeURIComponent(wsId)}/redteam/probe`, {
            method: "POST",
            body: JSON.stringify({ probe_kind: probeKind }),
          });
          setState({ lastProbe: res });
          notify(
            res.blocked ? "ok" : "error",
            res.blocked
              ? `权限网关已拦截（HTTP ${res.http_status}）· 零泄露（leaked=0）`
              : `安全告警：越权探针未被拦截（leaked=${res.leaked_rows}）`
          );
          await refreshWorkspace(wsId);
        } catch (err) {
          notify("error", `安全测试执行失败：${err.message}`);
        } finally {
          setBusy({ probeKind: null });
        }
      }

      // -----------------------------------------------------------------------
      // Robust Bidirectional Chat Dispatch (`sendPromptToChat` / `dispatchStarterPrompt`)
      // -----------------------------------------------------------------------

      function getActiveSessionShell() {
        try {
          const conv = services.conversation;
          if (!conv || !conv.input || typeof conv.input.shell !== "function") return null;
          if (typeof document === "undefined") return null;
          const host = document.querySelector("[data-conversation-session]");
          const sessionId = host && host.getAttribute("data-conversation-session");
          if (!sessionId) return null;
          return conv.input.shell(sessionId);
        } catch (_e) {
          return null;
        }
      }

      function findComposerInputEl() {
        if (typeof document === "undefined") return null;
        const selectors = [
          "[data-composer-input]",
          'textarea[data-composer-input]',
          '[contenteditable="true"][data-composer-input]',
          '[data-composer-seat] textarea',
          '[data-composer-seat] [contenteditable="true"]',
          'form textarea:not(.cantir-textarea)',
          '[role="textbox"][contenteditable="true"]',
        ];
        for (const sel of selectors) {
          const el = document.querySelector(sel);
          if (el && !el.closest("[data-cantir-dock]")) return el;
        }
        return null;
      }

      function findComposerSendButton(inputEl) {
        if (typeof document === "undefined") return null;
        const container =
          (inputEl && (inputEl.closest("form") || inputEl.closest("[data-composer-seat]") || inputEl.parentElement)) ||
          document;
        const selectors = [
          "button[data-composer-send]",
          'button[type="submit"]',
          'button[aria-label*="Send"]',
          'button[aria-label*="发送"]',
          'button[title*="发送"]',
        ];
        for (const sel of selectors) {
          const btn = container.querySelector(sel);
          if (btn && !btn.disabled && !btn.closest("[data-cantir-dock]")) return btn;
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
            const proto =
              tag === "TEXTAREA"
                ? typeof HTMLTextAreaElement !== "undefined" && HTMLTextAreaElement.prototype
                : typeof HTMLInputElement !== "undefined" && HTMLInputElement.prototype;
            const setter = proto && Object.getOwnPropertyDescriptor(proto, "value") && Object.getOwnPropertyDescriptor(proto, "value").set;
            if (setter) {
              setter.call(input, promptText);
            } else {
              input.value = promptText;
            }
            if (typeof InputEvent !== "undefined") {
              input.dispatchEvent(new InputEvent("input", { bubbles: true, data: promptText, inputType: "insertText" }));
            } else if (typeof Event !== "undefined") {
              input.dispatchEvent(new Event("input", { bubbles: true }));
            }
            if (typeof Event !== "undefined") {
              input.dispatchEvent(new Event("change", { bubbles: true }));
            }
          } else {
            let pasted = false;
            if (typeof DataTransfer !== "undefined" && typeof ClipboardEvent !== "undefined") {
              try {
                const dt = new DataTransfer();
                dt.setData("text/plain", promptText);
                input.dispatchEvent(new ClipboardEvent("paste", { bubbles: true, cancelable: true, clipboardData: dt }));
                pasted = true;
              } catch (_e) {
                pasted = false;
              }
            }
            if (!pasted) {
              input.textContent = promptText;
              if (typeof Event !== "undefined") {
                input.dispatchEvent(new Event("input", { bubbles: true }));
              }
            }
          }

          if (autoSubmit) {
            const triggerSend = () => {
              const sendBtn = findComposerSendButton(input);
              if (sendBtn && typeof sendBtn.click === "function") {
                sendBtn.click();
                return true;
              }
              if (typeof KeyboardEvent !== "undefined") {
                input.dispatchEvent(
                  new KeyboardEvent("keydown", {
                    key: "Enter",
                    code: "Enter",
                    keyCode: 13,
                    which: 13,
                    bubbles: true,
                    cancelable: true,
                  })
                );
                return true;
              }
              return false;
            };
            if (typeof setTimeout === "function") {
              setTimeout(triggerSend, 35);
            } else {
              triggerSend();
            }
            return { ok: true, submitted: true };
          }
          return { ok: true, submitted: false };
        } catch (_e) {
          return { ok: false, submitted: false };
        }
      }

      async function sendPromptToChat(promptText, opts) {
        const autoSubmit = opts && typeof opts.autoSubmit === "boolean" ? opts.autoSubmit : true;
        if (state.embedMode === "studio") {
          const sent = postToParent({
            type: "cantir:send_prompt",
            prompt: promptText,
            autoSubmit: Boolean(autoSubmit),
          });
          if (sent) {
            notify("ok", "💬 已发送到当前部门 AI 对话框，等待 AI 实时响应与联动。");
            return true;
          }
        }
        const shell = getActiveSessionShell();
        if (shell && typeof shell.setDraft === "function") {
          shell.setDraft(promptText);
          if (typeof shell.focus === "function") shell.focus();
          if (autoSubmit && typeof shell.submit === "function") {
            try {
              shell.submit("queue");
              notify("ok", "💬 已发送到左侧 AI 对话框，等待 AI 实时响应与联动。");
              return true;
            } catch (_err) {
              // Fall back to DOM trigger or keep draft prefilled
            }
          }
          if (!autoSubmit) {
            notify("info", "已填入左侧对话输入框，按回车发送。");
            return true;
          }
        }

        const domRes = injectIntoDomComposer(promptText, autoSubmit);
        if (domRes.ok) {
          notify(
            domRes.submitted ? "ok" : "info",
            domRes.submitted ? "💬 已自动提交给左侧 AI 对话助手。" : "已填入对话输入框，按回车发送。"
          );
          return true;
        }

        if (typeof navigator !== "undefined" && navigator.clipboard && navigator.clipboard.writeText) {
          try {
            await navigator.clipboard.writeText(promptText);
            notify("info", "对话输入框尚未就绪，指令已复制到剪贴板，粘贴即可提问。");
            return true;
          } catch (_e) {
            // ignore
          }
        }
        notify("warn", "请先点一下左侧对话输入框，再点击「问 AI」发送。");
        return false;
      }

      async function dispatchStarterPrompt(promptText, prefillOnly) {
        return sendPromptToChat(promptText, { autoSubmit: !prefillOnly });
      }

      // -----------------------------------------------------------------------
      // Fluid Shell Same-Origin `postMessage` Bridge (`cantir-embed-chat:*` / `cantir-embed-studio`)
      // -----------------------------------------------------------------------

      function applyActiveBuFromShell(msg) {
        const matched =
          BU_PROFILES.find((b) => (msg.buId && b.buId === msg.buId) || (msg.slug && b.slug === msg.slug)) || {
            buId: msg.buId || state.activeBu.buId,
            slug: msg.slug || state.activeBu.slug,
            label: msg.labelZh || state.activeBu.label,
            labelZh: msg.labelZh || buLabelZh(msg.buId) || state.activeBu.labelZh,
            path: msg.slug ? `/bu/${msg.slug}/` : state.activeBu.path,
            accent: buAccentColor(msg.buId || state.activeBu.buId),
          };
        const nextPreviewBu = state.superAdminMode ? state.previewBu : matched.buId;
        setState({ activeBu: matched, previewBu: nextPreviewBu });
        if (state.workspaceId) {
          refreshWorkspace(state.workspaceId);
          if (!state.superAdminMode && state.previewTable && state.activeStep === 2) {
            loadTablePreview(state.previewTable, matched.buId);
          }
        }
      }

      function installEmbedBridge() {
        if (typeof window === "undefined" || state.embedMode === "standalone") return () => {};
        const onWindowMessage = (ev) => {
          if (!ev || ev.origin !== window.location.origin) return;
          const data = ev.data;
          if (!data || typeof data !== "object" || typeof data.type !== "string") return;

          if (state.embedMode === "chat") {
            if (data.type === "cantir:send_prompt" && typeof data.prompt === "string") {
              Promise.resolve(
                sendPromptToChat(data.prompt, { autoSubmit: data.autoSubmit !== false })
              ).then((ok) => {
                postToParent({
                  type: "cantir:prompt_ack",
                  ok: Boolean(ok),
                  bu: state.activeBu.buId,
                });
              });
            } else if (data.type === "cantir:sync_context") {
              setState({
                syncedContext: {
                  superAdminMode: typeof data.superAdminMode === "boolean" ? data.superAdminMode : state.superAdminMode,
                  selectedTablesCount: typeof data.selectedTablesCount === "number" ? data.selectedTablesCount : 0,
                  kbCount: typeof data.kbCount === "number" ? data.kbCount : 0,
                  activeStep: typeof data.activeStep === "number" ? data.activeStep : state.activeStep,
                  activeBuLabelZh: data.activeBuLabelZh || state.activeBu.labelZh,
                },
                superAdminMode: typeof data.superAdminMode === "boolean" ? data.superAdminMode : state.superAdminMode,
                activeStep: typeof data.activeStep === "number" ? data.activeStep : state.activeStep,
              });
            }
          } else if (state.embedMode === "studio") {
            if (data.type === "cantir:set_active_bu") {
              applyActiveBuFromShell(data);
            } else if (data.type === "cantir:set_dock_mode" && typeof data.mode === "string") {
              setDockMode(data.mode);
            } else if (data.type === "cantir:set_super_admin") {
              toggleSuperAdminMode(Boolean(data.enabled));
            } else if (data.type === "cantir:set_ai_auto_sync") {
              toggleAiAutoSync(Boolean(data.enabled));
            }
          }
        };

        window.addEventListener("message", onWindowMessage);
        if (state.embedMode === "chat") {
          postToParent({ type: "cantir:chat_ready", buSlug: state.activeBu.slug, buId: state.activeBu.buId });
        } else if (state.embedMode === "studio") {
          emitStudioStateToParent(true);
        }
        return () => {
          window.removeEventListener("message", onWindowMessage);
        };
      }

      return {
        services,
        getSnapshot: () => state,
        subscribe: (fn) => {
          listeners.add(fn);
          return () => listeners.delete(fn);
        },
        switchBu,
        toggleSuperAdminMode,
        toggleAiAutoSync,
        setActiveStep,
        setDockMode,
        openOrToggleDockMode,
        closeDock,
        notifyEmbeddedMount,
        tryOpenNativeDock,
        setReceiptFilter: (receiptFilter) => setState({ receiptFilter }),
        setCompareView: (compareView) => setState({ compareView }),
        clearBanner: () => setState({ banner: null }),
        clearAiFocusBanner: () => setState({ aiFocusBanner: null, aiHighlightTable: null, aiHighlightEntryId: null }),
        notify,
        hydrate,
        refresh: () => (state.workspaceId ? refreshWorkspace(state.workspaceId) : hydrate()),
        seedData,
        uploadKnowledgeFile,
        createDbConnection,
        updateCanvasTables,
        cloneEntryToDraft,
        loadTablePreview,
        loadBeforeAfterCompare,
        jumpToPreviewSource,
        proposePlanForBu,
        compilePlan,
        autoCleanseBothBus,
        saveSchemaDraft,
        pushSchemaReview,
        submitBusinessConfirm,
        superAdminQuickConfirm,
        submitFinalApprove,
        runDeterministicBridge,
        signTicket,
        runProbe,
        sendPromptToChat,
        submitPromptToChat: sendPromptToChat,
        dispatchStarterPrompt,
        installEmbedBridge,
        emitStudioStateToParent,
        dispose: () => {
          disposed = true;
          syncBodySplitClass();
          closeSse();
          if (refreshTimer) clearTimeout(refreshTimer);
          if (bannerTimer) clearTimeout(bannerTimer);
          if (aiBannerTimer) clearTimeout(aiBannerTimer);
          if (aiHighlightTimer) clearTimeout(aiHighlightTimer);
          if (navResetTimer) clearTimeout(navResetTimer);
          listeners.clear();
        },
        syncBodySplitClass,
      };
    }

    // -------------------------------------------------------------------------
    // 4. Safe Error Boundary
    // -------------------------------------------------------------------------

    class CantirSafeBoundary extends Component {
      constructor(props) {
        super(props);
        this.state = { error: null };
      }
      static getDerivedStateFromError(error) {
        return { error };
      }
      render() {
        if (this.state.error) {
          return h(
            "div",
            { className: "cantir-error-fallback", role: "alert" },
            `界面已自动恢复：${String(this.state.error.message || this.state.error)}`
          );
        }
        return this.props.children;
      }
    }

    // -------------------------------------------------------------------------
    // 5. White-Label Brand Mark & Wordmark (Exact Twin-L SVG + #22D3EE Line)
    // -------------------------------------------------------------------------

    function CantirMark({ size = 24 }) {
      const safe = Number.isFinite(size) && size > 0 ? size : 24;
      const height = Math.max(14, Math.round(safe * 0.72));
      const width = Math.round(height * 1.875);
      return h(
        "span",
        { className: "cantir-mark", "data-cantir-brand": "mark", "aria-label": "Cantir" },
        h(
          "svg",
          {
            width,
            height,
            viewBox: "0 0 60 32",
            fill: "none",
            xmlns: "http://www.w3.org/2000/svg",
            role: "img",
            "aria-label": "Cantir",
          },
          h("path", { d: "M0 8H8V24H44V32H0Z", fill: "currentColor" }),
          h("path", { d: "M16 0H60V24H52V8H16Z", fill: "currentColor" }),
          h("rect", { x: 16, y: 15, width: 28, height: 2, fill: "#22D3EE" })
        )
      );
    }

    function CantirWordmark() {
      return h(
        "span",
        { className: "cantir-wordmark", "data-cantir-brand": "name" },
        h("span", { className: "cantir-wordmark-main" }, "Cantir"),
        h("span", { className: "cantir-wordmark-sub" }, "企业知识库工作台")
      );
    }

    function CantirHeroMark({ size = 34 }) {
      return h(CantirMark, { size: Math.max(32, size) });
    }

    // -------------------------------------------------------------------------
    // 6. Clean Chinese Hero Frame + Live Context Sync Bar (`conversation.hero.frame`)
    // -------------------------------------------------------------------------

    function createCantirHeroFrame(store) {
      return function CantirHeroFrame({ hero, children }) {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);

        useEffect(() => {
          if (!hero || typeof document === "undefined") return;
          const patchHeroTitle = () => {
            const heroRoot = document.querySelector('[data-phase="hero"] [data-composer-seat]');
            if (!heroRoot) return;
            const spans = heroRoot.querySelectorAll("span");
            for (const el of spans) {
              const txt = (el.textContent || "").trim();
              if (txt === "Into the Unknown" || txt === "探索未至之境") {
                el.textContent = "Cantir · 企业知识库工作台";
              } else if (txt === "Preview" || txt === "预览版") {
                el.textContent = "跨部门协同";
              }
            }
          };
          patchHeroTitle();
          const raf = requestAnimationFrame(patchHeroTitle);
          return () => cancelAnimationFrame(raf);
        }, [hero]);

        if (!hero) {
          return h("div", { className: "cantir-hero-pass" }, children);
        }

        const isChatEmbed = snap.embedMode === "chat";
        const hasFloatingDrawer = snap.embedMode === "standalone" && snap.dockOpen && !snap.embeddedMounted;
        const selectedTables = snap.selectedTables || [];
        const synced = snap.syncedContext;
        const effSuperAdmin = synced && typeof synced.superAdminMode === "boolean" ? synced.superAdminMode : snap.superAdminMode;
        const effTablesCount = synced && typeof synced.selectedTablesCount === "number" ? synced.selectedTablesCount : selectedTables.length;
        const effKbCount = synced && typeof synced.kbCount === "number" ? synced.kbCount : (snap.kbEntries || []).length;
        const effBuLabel = (synced && synced.activeBuLabelZh) || snap.activeBu.labelZh;

        const askAiRecommendCanvas = () => {
          const tblText =
            selectedTables.length > 0
              ? selectedTables.map((t) => `${tableDisplayZh(t)}(${t})`).join("、")
              : "电商订单表与财务收入总账";
          store.sendPromptToChat(
            `我已在右侧知识库画布选入 ${effTablesCount} 张表：${tblText}。请帮我检查这些表的关联主键、潜在脏数据，并推荐标准 JSON 知识库字段。`,
            { autoSubmit: true }
          );
        };

        return h(
          CantirSafeBoundary,
          null,
          h(
            "div",
            {
              className: `cantir-hero-layer${hasFloatingDrawer ? " has-studio-drawer" : ""}`,
              "data-cantir-hero": "true",
            },
            h("div", { className: "cantir-hero-backdrop", "aria-hidden": "true" }),
            children,
            h(
              "section",
              { className: "cantir-starters-wrap", "aria-label": "快捷引导指令与右侧联动" },
              // Live Context Sync Bar connecting Center Chat ↔ Right Studio
              h(
                "div",
                { className: "cantir-context-sync-bar", "data-cantir-context-sync": "true" },
                h(
                  "div",
                  { className: "cantir-context-sync-info" },
                  h("span", { className: `cantir-sse-dot is-${snap.sseStatus}` }),
                  h(
                    "span",
                    { className: "cantir-context-sync-text" },
                    `🔗 已与右侧联动 · ${effSuperAdmin ? "👑 超管" : "🔒 隔离"} · 画布已选 ${effTablesCount} 张表 · 现有知识库 ${effKbCount} 套`
                  )
                ),
                h(
                  "div",
                  { className: "cantir-context-sync-pills" },
                  !isChatEmbed
                    ? h(
                        "button",
                        {
                          type: "button",
                          className: "cantir-sync-chip",
                          onClick: () => store.setDockMode("kb_library"),
                        },
                        `📚 现有知识库 (${effKbCount})`
                      )
                    : null,
                  !isChatEmbed
                    ? h(
                        "button",
                        {
                          type: "button",
                          className: "cantir-sync-chip",
                          onClick: () => store.setActiveStep(1),
                        },
                        `⠿ 拖拽选表 (${effTablesCount})`
                      )
                    : null,
                  h(
                    "button",
                    {
                      type: "button",
                      className: "cantir-sync-chip is-ai",
                      onClick: askAiRecommendCanvas,
                    },
                    "✨ AI 推荐关联"
                  )
                )
              ),
              h(
                "div",
                { className: "cantir-starters-meta" },
                h("span", { className: "cantir-starters-eyebrow" }, "一键对话 · 自动联动右侧工作台"),
                h(
                  "span",
                  {
                    className: "cantir-starters-bu",
                    title: `独立操作系统进程 ${snap.activeBu.path} · 本地单机角色仿真 (local-simulated-bu-actor)`,
                  },
                  `当前进程：${effBuLabel}`
                )
              ),
              h(
                "div",
                { className: "cantir-starters-grid" },
                STARTER_PROMPTS.map((item) =>
                  h(
                    "div",
                    {
                      key: item.id,
                      className: "cantir-starter-card",
                      role: "button",
                      tabIndex: 0,
                      onClick: () => store.dispatchStarterPrompt(item.prompt, false),
                      onKeyDown: (e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          store.dispatchStarterPrompt(item.prompt, false);
                        }
                      },
                    },
                    h(
                      "div",
                      { className: "cantir-starter-head" },
                      h("span", { className: "cantir-starter-title" }, item.title),
                      h("span", { className: "cantir-starter-badge" }, item.badge)
                    ),
                    h("p", { className: "cantir-starter-text" }, item.prompt),
                    h(
                      "div",
                      { className: "cantir-starter-foot" },
                      h("span", { className: "cantir-starter-cta" }, "点击立即提问 →"),
                      h(
                        "button",
                        {
                          type: "button",
                          className: "cantir-starter-fill-btn",
                          title: "仅填入输入框，不立即发送",
                          onClick: (e) => {
                            e.stopPropagation();
                            store.dispatchStarterPrompt(item.prompt, true);
                          },
                        },
                        "填入"
                      )
                    )
                  )
                )
              )
            )
          )
        );
      };
    }

    // -------------------------------------------------------------------------
    // 7. Single-Row Ultra-Clean Chinese Header Strip (`conversation.header.leading`)
    // -------------------------------------------------------------------------

    function createCantirHeaderStrip(store) {
      return function CantirHeaderStrip() {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);
        if (snap.embedMode !== "standalone") return null;
        const dockVisible = Boolean(snap.dockOpen || snap.embeddedMounted);
        const kbActive = dockVisible && snap.dockMode === "kb_library";
        const studioActive = dockVisible && snap.dockMode === "studio";
        const securityActive = dockVisible && snap.dockMode === "security";
        const isMerged = Boolean(snap.pipeline && snap.pipeline.final_approval && snap.pipeline.final_approval.approved);
        const kbCount = (snap.kbEntries || []).length;

        return h(
          CantirSafeBoundary,
          null,
          h(
            "div",
            { className: "cantir-header-strip", "data-cantir-header": "true" },
            h(
              "nav",
              {
                className: "cantir-bu-switcher",
                "aria-label": "部门进程切换",
                title: "操作系统级三进程隔离 · 本地演示角色仿真 (local-simulated-bu-actor)",
              },
              BU_PROFILES.map((profile) => {
                const active = profile.buId === snap.activeBu.buId;
                const isSwitchingThis = snap.switchingBu === profile.buId;
                return h(
                  "button",
                  {
                    key: profile.slug,
                    type: "button",
                    className: `cantir-bu-pill${active ? " is-active" : ""}${isSwitchingThis ? " is-switching" : ""}`,
                    "aria-current": active ? "page" : undefined,
                    disabled: Boolean(snap.switchingBu),
                    title: active
                      ? `当前正位于「${profile.labelZh}」独立进程 (${profile.path}) · local-simulated-bu-actor`
                      : `切换到「${profile.labelZh}」独立操作系统进程 (${profile.path}) · local-simulated-bu-actor`,
                    onClick: () => store.switchBu(profile),
                  },
                  h("span", { className: "cantir-bu-dot", style: { background: profile.accent } }),
                  h("span", null, isSwitchingThis ? "切换中…" : profile.labelZh)
                );
              })
            ),
            // Super-Admin Mode Pill (ON by default in local Demo, 1-click toggle to test 403 isolation)
            h(
              "button",
              {
                type: "button",
                className: `cantir-super-pill${snap.superAdminMode ? " is-on" : " is-off"}`,
                "data-cantir-super-admin": snap.superAdminMode ? "on" : "off",
                title: snap.superAdminMode
                  ? "超管权限（全局可看）· 点击切换为隔离校验视角测试 403 拦截 · local-simulated-bu-actor"
                  : "隔离校验视角（bu_analyst）· 跨部门受限表将触发 403 拦截 · 点击切回超管权限",
                onClick: () => store.toggleSuperAdminMode(),
              },
              snap.superAdminMode ? "👑 超管权限" : "🔒 隔离校验"
            ),
            // Top-Level Existing KB Library Button
            h(
              "button",
              {
                type: "button",
                className: `cantir-action-btn cantir-action-kb${kbActive ? " is-open" : ""}`,
                title: "查看当前全部已生效企业知识库条目",
                onClick: () => store.openOrToggleDockMode("kb_library"),
              },
              h("span", null, "📚 现有知识库"),
              h("span", { className: "cantir-kb-count-chip" }, String(kbCount))
            ),
            // Top-Level 6-Step Studio Flowchart Button
            h(
              "button",
              {
                type: "button",
                className: `cantir-action-btn cantir-action-studio${studioActive ? " is-open" : ""}`,
                title: "打开或收起 6 步企业知识库构建工作台",
                onClick: () => store.openOrToggleDockMode("studio"),
              },
              h("span", { className: `cantir-sse-dot is-${snap.sseStatus}` }),
              h("span", null, "知识库流程"),
              h(
                "span",
                { className: `cantir-step-chip${isMerged ? " is-done" : ""}` },
                isMerged ? "已入库" : `${snap.activeStep}/6`
              )
            ),
            // Security & Audit View Button
            h(
              "button",
              {
                type: "button",
                className: `cantir-action-btn cantir-action-security${securityActive ? " is-open" : ""}`,
                title: "查看跨部门越权红队测试与权限审计流水",
                onClick: () => store.openOrToggleDockMode("security"),
              },
              h("span", null, "安全与审计"),
              snap.receiptCounts.denied > 0
                ? h("span", { className: "cantir-deny-badge" }, String(snap.receiptCounts.denied))
                : null
            ),
            h(
              "span",
              {
                className: "cantir-meta-pill cantir-lockdown-pill",
                title: LOCKDOWN_TOOLTIP,
              },
              h("span", { className: "cantir-shield-dot" }),
              "安全沙箱已锁"
            )
          )
        );
      };
    }

    // -------------------------------------------------------------------------
    // 8. Visual 6-Step Connected Flowchart & Reusable Multi-Table Drag Board
    // -------------------------------------------------------------------------

    function computeStepStatuses(snap) {
      const ws = snap.workspace;
      const pipe = snap.pipeline;
      const buMap = {};
      for (const b of (ws && ws.business_units) || []) buMap[b.bu_id] = b;
      const bothCompiled = Boolean(buMap.ecom_bu && buMap.ecom_bu.silver_compiled && buMap.fin_bu && buMap.fin_bu.silver_compiled);

      const fallbackDone = {
        1: Boolean(ws && ws.seeded),
        2: Boolean(snap.previewData || snap.previewDenied || bothCompiled),
        3: bothCompiled,
        4: Boolean(pipe && pipe.business_review && pipe.business_review.pushed),
        5: Boolean(pipe && pipe.business_review && pipe.business_review.fin_confirmed && pipe.business_review.ecom_confirmed),
        6: Boolean(pipe && pipe.final_approval && pipe.final_approval.approved),
      };

      const apiByIdx = {};
      if (pipe && Array.isArray(pipe.steps)) {
        for (const s of pipe.steps) {
          if (s && typeof s.index === "number") apiByIdx[s.index] = s;
        }
      }

      return FLOW_STEPS.map((step) => {
        const apiStep = apiByIdx[step.index];
        let status = apiStep && apiStep.status ? apiStep.status : fallbackDone[step.index] ? "done" : "waiting";
        if (step.index === 2 && (snap.previewData || snap.previewDenied) && status !== "done") {
          status = "done";
        }
        return {
          ...step,
          status,
          summaryZh: (apiStep && apiStep.summary_zh) || step.descZh,
        };
      });
    }

    function StudioFlowchart({ snap, store, steps }) {
      const activeMeta = steps.find((s) => s.index === snap.activeStep) || steps[0];

      return h(
        "div",
        { className: "cantir-flow-wrap", "data-cantir-flowchart": "true" },
        h(
          "div",
          { className: "cantir-flow-track", role: "tablist", "aria-label": "6 步知识库构建流程" },
          steps.map((step, idx) => {
            const isCurrent = step.index === snap.activeStep;
            const isDone = step.status === "done";
            const stateClass = isCurrent ? "is-current" : isDone ? "is-done" : "is-pending";
            return h(
              Fragment,
              { key: step.stepId },
              h(
                "button",
                {
                  type: "button",
                  role: "tab",
                  "aria-selected": isCurrent,
                  "data-cantir-step": String(step.index),
                  className: `cantir-flow-node ${stateClass}`,
                  title: `第 ${step.index} 步：${step.titleZh}`,
                  onClick: () => store.setActiveStep(step.index),
                },
                h(
                  "span",
                  { className: `cantir-flow-dot ${stateClass}` },
                  isDone ? "✓" : String(step.index)
                ),
                h("span", { className: "cantir-flow-label" }, step.shortZh)
              ),
              idx < steps.length - 1
                ? h(
                    "span",
                    {
                      className: `cantir-flow-arrow${isDone ? " is-done" : ""}`,
                      "aria-hidden": "true",
                    },
                    "→"
                  )
                : null
            );
          })
        ),
        h(
          "div",
          { className: "cantir-flow-caption" },
          h("span", { className: "cantir-flow-step-pill" }, `第 ${activeMeta.index} / 6 步`),
          h("strong", { className: "cantir-flow-step-title" }, activeMeta.titleZh)
        )
      );
    }

    function StepFooterNav({ stepIndex, nextLabel, nextDisabled, nextHighlight, onNext, store }) {
      return h(
        "div",
        { className: "cantir-step-footer" },
        stepIndex > 1
          ? h(
              "button",
              {
                type: "button",
                className: "cantir-btn",
                onClick: () => store.setActiveStep(stepIndex - 1),
              },
              "← 上一步"
            )
          : h("span", { className: "cantir-muted" }, "拖拽选表后即可预览、清洗与设计字段"),
        stepIndex < 6
          ? h(
              "button",
              {
                type: "button",
                className: `cantir-btn ${nextHighlight ? "cantir-btn-emerald" : "cantir-btn-primary"}`,
                disabled: Boolean(nextDisabled),
                onClick: () => (onNext ? onNext() : store.setActiveStep(stepIndex + 1)),
              },
              nextLabel || `下一步（第 ${stepIndex + 1} 步）→`
            )
          : null
      );
    }

    // Visual Multi-Table Drag-and-Drop Board (Left Pool ↔ Right Canvas Drop Zone)
    function MultiTableDragBoard({ snap, store, onSelectTable }) {
      const uploads = (snap.pipeline && snap.pipeline.uploads) || [];
      const allTables = buildAllCatalogTables(snap.sources, uploads);
      const byName = {};
      for (const t of allTables) byName[t.table_name] = t;

      const selectedTables = snap.selectedTables || [];
      const selectedSet = new Set(selectedTables);

      const [search, setSearch] = useState("");
      const [groupFilter, setGroupFilter] = useState("ALL"); // "ALL" | "ecom_bu" | "fin_bu" | "upload"
      const [canvasDropOver, setCanvasDropOver] = useState(false);
      const [poolDropOver, setPoolDropOver] = useState(false);
      const [dragOverCanvasIdx, setDragOverCanvasIdx] = useState(-1);

      const q = search.trim().toLowerCase();
      const filteredPool = allTables.filter((t) => {
        if (groupFilter === "upload" && !t.isUpload) return false;
        if (groupFilter === "ecom_bu" && (t.isUpload || t.bu_id !== "ecom_bu")) return false;
        if (groupFilter === "fin_bu" && (t.isUpload || t.bu_id !== "fin_bu")) return false;
        if (!q) return true;
        return t.table_name.toLowerCase().includes(q) || t.labelZh.toLowerCase().includes(q);
      });

      const addTableToCanvas = (tableName, atIndex) => {
        if (!tableName) return;
        const next = selectedTables.filter((t) => t !== tableName);
        if (typeof atIndex === "number" && atIndex >= 0 && atIndex <= next.length) {
          next.splice(atIndex, 0, tableName);
        } else {
          next.push(tableName);
        }
        store.updateCanvasTables(next, "user_drag");
      };

      const removeTableFromCanvas = (tableName) => {
        const next = selectedTables.filter((t) => t !== tableName);
        store.updateCanvasTables(next, "user_drag");
      };

      const moveCanvasTable = (idx, delta) => {
        const target = idx + delta;
        if (target < 0 || target >= selectedTables.length) return;
        const next = selectedTables.slice();
        const [moved] = next.splice(idx, 1);
        next.splice(target, 0, moved);
        store.updateCanvasTables(next, "user_drag");
      };

      const handleCanvasDrop = (e, dropIdx) => {
        e.preventDefault();
        setCanvasDropOver(false);
        setDragOverCanvasIdx(-1);
        const payload = parseDragPayload(e);
        if (!payload || !payload.table) return;
        if (payload.kind === "pool") {
          addTableToCanvas(payload.table, dropIdx);
        } else if (payload.kind === "canvas") {
          const fromIdx = selectedTables.indexOf(payload.table);
          if (fromIdx === -1) {
            addTableToCanvas(payload.table, dropIdx);
            return;
          }
          const next = selectedTables.slice();
          const [moved] = next.splice(fromIdx, 1);
          const insertIdx = typeof dropIdx === "number" && dropIdx >= 0 ? (fromIdx < dropIdx ? dropIdx - 1 : dropIdx) : next.length;
          next.splice(Math.max(0, Math.min(next.length, insertIdx)), 0, moved);
          store.updateCanvasTables(next, "user_drag");
        }
      };

      const handlePoolDrop = (e) => {
        e.preventDefault();
        setPoolDropOver(false);
        const payload = parseDragPayload(e);
        if (payload && payload.kind === "canvas" && payload.table) {
          removeTableFromCanvas(payload.table);
        }
      };

      const askAiRecommendFromCanvas = () => {
        const names = selectedTables.map((t) => `${tableDisplayZh(t)}(${t})`);
        const prompt =
          names.length > 0
            ? `我已在右侧知识库画布选入以下 ${names.length} 张表：${names.join("、")}。请推荐它们之间的关联主键、排查脏数据风险，并给出最合理的跨部门 JSON 知识库字段清单。`
            : "请帮我从青岚轻户外的 11 张电商/财务原表中挑选最关键的关联表，并自动拖入右侧知识库画布。";
        store.sendPromptToChat(prompt, { autoSubmit: true });
      };

      const groupBuckets = [
        { id: "ALL", label: `全部(${allTables.length})` },
        { id: "ecom_bu", label: "电商部" },
        { id: "fin_bu", label: "财务部" },
        { id: "upload", label: "已上传" },
      ];

      return h(
        "section",
        { className: "cantir-card cantir-dnd-section", "data-cantir-dnd-board": "true" },
        h(
          "div",
          { className: "cantir-card-head" },
          h(
            "div",
            { className: "cantir-row-gap" },
            h("strong", null, "多表拖拽工作台"),
            h("span", { className: "cantir-tag is-info" }, `已选 ${selectedTables.length} / ${allTables.length} 张`)
          ),
          h(
            "button",
            {
              type: "button",
              className: "cantir-ai-btn",
              onClick: askAiRecommendFromCanvas,
            },
            "✨ AI 推荐关联与字段"
          )
        ),
        h(
          "div",
          { className: "cantir-dnd-grid" },
          // LEFT COLUMN: Available Table Pool
          h(
            "div",
            {
              className: `cantir-dnd-col cantir-dnd-pool${poolDropOver ? " is-drop-remove" : ""}`,
              "data-cantir-table-pool": "true",
              onDragOver: (e) => {
                e.preventDefault();
                setPoolDropOver(true);
              },
              onDragLeave: () => setPoolDropOver(false),
              onDrop: handlePoolDrop,
            },
            h(
              "div",
              { className: "cantir-dnd-col-head" },
              h("span", { className: "cantir-dnd-col-title" }, "可用数据表池"),
              h("span", { className: "cantir-muted" }, "拖到右侧 →")
            ),
            h("input", {
              className: "cantir-input cantir-input-xs",
              placeholder: "🔍 筛选表名…",
              "aria-label": "筛选可用数据表",
              value: search,
              onChange: (e) => setSearch(e.target.value),
            }),
            h(
              "div",
              { className: "cantir-filter-row cantir-wrap" },
              groupBuckets.map((g) =>
                h(
                  "button",
                  {
                    key: g.id,
                    type: "button",
                    className: `cantir-filter-chip${groupFilter === g.id ? " is-active" : ""}`,
                    onClick: () => setGroupFilter(g.id),
                  },
                  g.label
                )
              )
            ),
            h(
              "div",
              { className: "cantir-dnd-list" },
              filteredPool.length === 0
                ? h("div", { className: "cantir-empty-mini" }, "无匹配数据表")
                : filteredPool.map((t) => {
                    const inCanvas = selectedSet.has(t.table_name);
                    const isAiFocused = snap.aiHighlightTable === t.table_name;
                    return h(
                      "div",
                      {
                        key: t.table_name,
                        className: `cantir-dnd-card${inCanvas ? " is-in-canvas" : ""}${isAiFocused ? " is-ai-focused" : ""}`,
                        draggable: true,
                        "data-table-name": t.table_name,
                        title: `${t.labelZh} (${t.table_name}) · ${buLabelZh(t.bu_id)} · ${tierLabelZh(t.access_tier)}`,
                        onDragStart: (e) => setDragPayload(e, { kind: "pool", table: t.table_name }),
                        onClick: () => (onSelectTable ? onSelectTable(t.table_name, t.bu_id) : store.jumpToPreviewSource(t.table_name, t.bu_id)),
                      },
                      h("span", { className: "cantir-drag-handle", "aria-hidden": "true" }, "⠿"),
                      h("span", { className: "cantir-bu-dot", style: { background: buAccentColor(t.bu_id) } }),
                      h(
                        "div",
                        { className: "cantir-dnd-card-body" },
                        h("span", { className: "cantir-dnd-name cantir-ellipsis" }, t.labelZh),
                        h(
                          "div",
                          { className: "cantir-dnd-meta" },
                          t.row_count != null ? h("span", { className: "cantir-row-pill" }, fmtCompactRows(t.row_count)) : null,
                          h("span", { className: `cantir-tier-pill is-${tierSlug(t.access_tier)}` }, tierLabelZh(t.access_tier)),
                          isAiFocused ? h("span", { className: "cantir-ai-badge" }, "✨ AI 正在查看") : null
                        )
                      ),
                      inCanvas
                        ? h("span", { className: "cantir-in-mark", title: "已在右侧画布中" }, "✓")
                        : h(
                            "button",
                            {
                              type: "button",
                              className: "cantir-mini-add-btn",
                              title: "一键加入知识库画布",
                              onClick: (e) => {
                                e.stopPropagation();
                                addTableToCanvas(t.table_name);
                              },
                            },
                            "+ 加入"
                          )
                    );
                  })
            )
          ),

          // RIGHT COLUMN: Selected Knowledge Base Canvas Drop Zone
          h(
            "div",
            {
              className: `cantir-dnd-col cantir-dnd-dropzone${canvasDropOver ? " is-drop-over" : ""}`,
              "data-cantir-canvas-dropzone": "true",
              onDragOver: (e) => {
                e.preventDefault();
                setCanvasDropOver(true);
              },
              onDragLeave: (e) => {
                if (!e.currentTarget.contains(e.relatedTarget)) {
                  setCanvasDropOver(false);
                  setDragOverCanvasIdx(-1);
                }
              },
              onDrop: (e) => handleCanvasDrop(e, selectedTables.length),
            },
            h(
              "div",
              { className: "cantir-dnd-col-head" },
              h("span", { className: "cantir-dnd-col-title" }, "已选入知识库画布"),
              h("span", { className: "cantir-muted" }, "拖拽添加 / 排序")
            ),
            selectedTables.length === 0
              ? h(
                  "div",
                  { className: "cantir-drop-placeholder" },
                  "将左侧数据表拖放到此处，或点击「+ 加入」"
                )
              : h(
                  "div",
                  { className: "cantir-dnd-list" },
                  selectedTables.map((tableName, idx) => {
                    const meta = byName[tableName] || {
                      table_name: tableName,
                      bu_id: tableName.startsWith("fin_") ? "fin_bu" : "ecom_bu",
                      access_tier: "SHARED_CONTRACT",
                      row_count: null,
                      labelZh: tableDisplayZh(tableName),
                    };
                    const isPreviewActive = snap.previewTable === tableName;
                    const isAiFocused = snap.aiHighlightTable === tableName;
                    return h(
                      "div",
                      {
                        key: tableName,
                        className: `cantir-dnd-card is-canvas-card${isPreviewActive ? " is-selected-preview" : ""}${
                          dragOverCanvasIdx === idx ? " is-insert-before" : ""
                        }${isAiFocused ? " is-ai-focused" : ""}`,
                        draggable: true,
                        "data-canvas-table": tableName,
                        title: `点击立即预览「${meta.labelZh}」· 拖动上下调整顺序`,
                        onDragStart: (e) => setDragPayload(e, { kind: "canvas", table: tableName }),
                        onDragOver: (e) => {
                          e.preventDefault();
                          e.stopPropagation();
                          setCanvasDropOver(true);
                          setDragOverCanvasIdx(idx);
                        },
                        onDrop: (e) => {
                          e.stopPropagation();
                          handleCanvasDrop(e, idx);
                        },
                        onClick: () => (onSelectTable ? onSelectTable(tableName, meta.bu_id) : store.jumpToPreviewSource(tableName, meta.bu_id)),
                      },
                      h("span", { className: "cantir-drag-handle", "aria-hidden": "true" }, "⠿"),
                      h("span", { className: "cantir-order-num" }, String(idx + 1)),
                      h("span", { className: "cantir-bu-dot", style: { background: buAccentColor(meta.bu_id) } }),
                      h(
                        "div",
                        { className: "cantir-dnd-card-body" },
                        h("span", { className: "cantir-dnd-name cantir-ellipsis" }, meta.labelZh),
                        h(
                          "div",
                          { className: "cantir-dnd-meta" },
                          meta.row_count != null ? h("span", { className: "cantir-row-pill" }, fmtCompactRows(meta.row_count)) : null,
                          isAiFocused ? h("span", { className: "cantir-ai-badge" }, "✨ AI 正在查看") : null
                        )
                      ),
                      h(
                        "div",
                        {
                          className: "cantir-card-ops",
                          onClick: (e) => e.stopPropagation(),
                        },
                        h(
                          "button",
                          {
                            type: "button",
                            className: "cantir-tiny-op",
                            disabled: idx === 0,
                            title: "上移",
                            onClick: () => moveCanvasTable(idx, -1),
                          },
                          "↑"
                        ),
                        h(
                          "button",
                          {
                            type: "button",
                            className: "cantir-tiny-op",
                            disabled: idx === selectedTables.length - 1,
                            title: "下移",
                            onClick: () => moveCanvasTable(idx, 1),
                          },
                          "↓"
                        ),
                        h(
                          "button",
                          {
                            type: "button",
                            className: "cantir-tiny-op is-del",
                            title: "移出画布",
                            onClick: () => removeTableFromCanvas(tableName),
                          },
                          "×"
                        )
                      )
                    );
                  })
                )
          )
        )
      );
    }

    // -------------------------------------------------------------------------
    // 9. Always-Visible 「📚 现有知识库」 View (`dockMode === "kb_library"`)
    // -------------------------------------------------------------------------

    function KbLibraryPanel({ snap, store }) {
      const entries = snap.kbEntries || [];
      const [expandedId, setExpandedId] = useState(null);

      const askAiAboutEntry = (entry) => {
        const title = entry.entity_name_zh || entry.title_zh || "企业知识库";
        const fields = extractEntryFields(entry);
        const fieldKeys = fields.map((f) => `${f.label_zh || f.key}(${f.key})`).join("、");
        const srcTables = (entry.source_tables || []).map((t) => tableDisplayZh(t)).join("、");
        const prompt =
          `请帮我解读当前生效的企业知识库《${title}》（${entry.version || "v1.0.0"}）：` +
          `${entry.summary_zh ? `简介：${entry.summary_zh}。` : ""}` +
          `${srcTables ? `来源表：${srcTables}。` : ""}` +
          `${fieldKeys ? `核心字段：${fieldKeys}。` : ""}` +
          `请说明业务怎么用它问数，以及可以如何迭代下一版？`;
        store.sendPromptToChat(prompt, { autoSubmit: true });
      };

      const copyEntrySchema = async (entry) => {
        const fields = extractEntryFields(entry);
        const schemaObj =
          entry.compiled_json_schema || buildLiveJsonSchema(entry.entity_name_zh || entry.title_zh, fields);
        try {
          if (typeof navigator !== "undefined" && navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(JSON.stringify(schemaObj, null, 2));
            store.notify("ok", "已复制知识库 JSON Schema。");
          }
        } catch (_e) {
          store.notify("warn", "浏览器未授权剪贴板，请展开后手动复制。");
        }
      };

      return h(
        "div",
        { className: "cantir-step-body", "data-cantir-panel": "kb-library" },
        h(
          "div",
          { className: "cantir-summary-bar" },
          h(
            "div",
            { className: "cantir-row-gap cantir-wrap" },
            h("strong", null, `📚 现有生效知识库（${entries.length} 套）`),
            h("span", { className: "cantir-tag is-pass" }, "已生效可问数"),
            h("span", { className: "cantir-mini-pill" }, `画布已选 ${(snap.selectedTables || []).length} 张表`)
          ),
          h(
            "button",
            {
              type: "button",
              className: "cantir-btn cantir-btn-primary cantir-btn-xs",
              onClick: () => store.setActiveStep(1),
            },
            "+ 构建新知识库 →"
          )
        ),

        entries.length === 0
          ? h(
              "div",
              { className: "cantir-card cantir-empty" },
              "当前工作区暂无已生效知识库，点击右上角「+ 构建新知识库」或在演示库加载后查看基线知识库。"
            )
          : h(
              "div",
              { className: "cantir-entry-list" },
              entries.map((entry) => {
                const entryId = entry.entry_id;
                const title = entry.entity_name_zh || entry.title_zh || "企业标准知识库";
                const version = entry.version || "v1.0.0";
                const summary = entry.summary_zh || entry.approval_note || "已完成跨部门口径对齐与终审入库。";
                const sourceTables = Array.isArray(entry.source_tables) ? entry.source_tables : [];
                const fields = extractEntryFields(entry);
                const approver = entry.approver_name || entry.approved_by || "陈明（企业超管）";
                const pubTime = shortTime(entry.published_at || entry.merged_at);
                const expanded = expandedId === entryId;
                const isAiFocused = snap.aiHighlightEntryId === entryId;
                const schemaObj = entry.compiled_json_schema || buildLiveJsonSchema(title, fields);

                return h(
                  "section",
                  {
                    key: entryId,
                    className: `cantir-card cantir-kb-lib-card${isAiFocused ? " is-ai-focused" : ""}`,
                    "data-kb-entry-id": entryId,
                  },
                  h(
                    "div",
                    { className: "cantir-card-head" },
                    h(
                      "div",
                      { className: "cantir-row-gap cantir-wrap" },
                      h("strong", { className: "cantir-kb-title" }, title),
                      h("span", { className: "cantir-tag is-pass" }, `${version} 生效中`),
                      isAiFocused ? h("span", { className: "cantir-ai-badge" }, "✨ AI 正在查看") : null
                    ),
                    h("code", { className: "cantir-key-pill", title: entry.schema_sha256 }, shortHash(entry.schema_sha256))
                  ),
                  h("div", { className: "cantir-kb-summary" }, summary),
                  sourceTables.length > 0
                    ? h(
                        "div",
                        { className: "cantir-pill-row" },
                        sourceTables.map((tbl) =>
                          h(
                            "button",
                            {
                              key: tbl,
                              type: "button",
                              className: "cantir-table-pill-btn",
                              title: `点击预览源表 ${tbl}`,
                              onClick: () => store.jumpToPreviewSource(tbl),
                            },
                            `▤ ${tableDisplayZh(tbl)}`
                          )
                        )
                      )
                    : null,
                  h(
                    "div",
                    { className: "cantir-muted cantir-row-gap cantir-wrap" },
                    h("span", null, `终审：${approver}`),
                    h("span", null, `· ${fields.length || entry.fields_count || 0} 个标准字段`),
                    pubTime ? h("span", { className: "cantir-mono" }, `· ${pubTime}`) : null
                  ),
                  h(
                    "div",
                    { className: "cantir-row-gap cantir-wrap" },
                    h(
                      "button",
                      {
                        type: "button",
                        className: "cantir-ai-btn",
                        onClick: () => askAiAboutEntry(entry),
                      },
                      "💬 让 AI 解读/问数"
                    ),
                    h(
                      "button",
                      {
                        type: "button",
                        className: "cantir-btn cantir-btn-xs cantir-btn-primary",
                        disabled: snap.busy.cloneEntryId !== null,
                        onClick: () => store.cloneEntryToDraft(entryId),
                      },
                      snap.busy.cloneEntryId === entryId ? "克隆中…" : "✏️ 基于此库迭代新版本"
                    ),
                    h(
                      "button",
                      {
                        type: "button",
                        className: "cantir-btn cantir-btn-xs",
                        onClick: () => setExpandedId(expanded ? null : entryId),
                      },
                      expanded ? "收起详情 ▴" : "字段与 JSON ▾"
                    )
                  ),
                  expanded
                    ? h(
                        "div",
                        { className: "cantir-entry-detail" },
                        fields.length > 0
                          ? h(
                              "div",
                              { className: "cantir-table-scroll" },
                              h(
                                "table",
                                { className: "cantir-data-table" },
                                h(
                                  "thead",
                                  null,
                                  h("tr", null, h("th", null, "字段"), h("th", null, "类型"), h("th", null, "密级"), h("th", null, "口径 / 映射"))
                                ),
                                h(
                                  "tbody",
                                  null,
                                  fields.map((f, i) =>
                                    h(
                                      "tr",
                                      { key: f.key || i },
                                      h("td", null, h("strong", null, f.label_zh || f.key), " ", h("code", { className: "cantir-muted" }, f.key)),
                                      h("td", { className: "cantir-mono" }, f.json_type || "string"),
                                      h(
                                        "td",
                                        null,
                                        h("span", { className: `cantir-tier-pill is-${tierSlug(f.access_tier)}` }, tierLabelZh(f.access_tier))
                                      ),
                                      h("td", null, f.formula_zh || f.source_mapping || f.description_zh || "—")
                                    )
                                  )
                                )
                              )
                            )
                          : null,
                        h(
                          "div",
                          { className: "cantir-card-head" },
                          h("span", { className: "cantir-muted cantir-mono" }, `审计指纹：${entry.schema_sha256 || "—"}`),
                          h(
                            "button",
                            { type: "button", className: "cantir-btn cantir-btn-xs", onClick: () => copyEntrySchema(entry) },
                            "复制 JSON"
                          )
                        ),
                        h("pre", { className: "cantir-json-pre" }, JSON.stringify(schemaObj, null, 2))
                      )
                    : null
                );
              })
            )
      );
    }

    // -------------------------------------------------------------------------
    // 10. Focused, Visual Chinese Panels for All 6 Steps
    // -------------------------------------------------------------------------

    // --- Step 1: 接入数据源 + 多表拖拽工作台 ---
    function Step1IngestPanel({ snap, store }) {
      const ws = snap.workspace;
      const pipe = snap.pipeline || {};
      const uploads = pipe.uploads || [];
      const connections = (pipe.connections && pipe.connections.length > 0 ? pipe.connections : snap.connections) || [];
      const kbCount = (snap.kbEntries || []).length;

      const [uploadBu, setUploadBu] = useState("ecom_bu");
      const [dragActive, setDragActive] = useState(false);
      const [ingestTab, setIngestTab] = useState("none"); // "none" | "upload" | "db"
      const [dbForm, setDbForm] = useState({
        name: "电商只读 ClickHouse 库",
        adapter_kind: "clickhouse_http",
        bu_id: "ecom_bu",
        host: "127.0.0.1",
        port: 8123,
        database: "qinglan_ods",
        username: "cantir_ro",
      });
      const fileInputRef = useRef(null);

      const handleFiles = async (fileList) => {
        if (!fileList || fileList.length === 0) return;
        for (const f of Array.from(fileList)) {
          await store.uploadKnowledgeFile(f, uploadBu);
        }
        if (fileInputRef.current) fileInputRef.current.value = "";
      };

      const onAdapterChange = (kind) => {
        const defaultPort = kind === "clickhouse_http" ? 8123 : kind === "postgres_ro" ? 5432 : 0;
        setDbForm((prev) => ({ ...prev, adapter_kind: kind, port: defaultPort }));
      };

      const onConnectSubmit = async (e) => {
        e.preventDefault();
        if (!dbForm.name.trim()) {
          store.notify("warn", "请填写数据库连接名称。");
          return;
        }
        const ok = await store.createDbConnection(dbForm);
        if (ok) setDbForm((prev) => ({ ...prev, name: "" }));
      };

      return h(
        "div",
        { className: "cantir-step-body", "data-cantir-panel": "step-1" },
        // Compact 1-line Existing KB Banner
        h(
          "button",
          {
            type: "button",
            className: "cantir-kb-banner",
            onClick: () => store.setDockMode("kb_library"),
          },
          h("span", null, `📚 当前已有 ${kbCount} 套生效知识库`),
          h("span", { className: "cantir-kb-banner-cta" }, "查看现有知识库 →")
        ),

        // Visual Multi-Table Drag-and-Drop Board (Front & Center!)
        h(MultiTableDragBoard, { snap, store }),

        // Compact Ingest Toolbar: Demo Status + Upload + Read-Only DB Connection
        h(
          "section",
          { className: "cantir-card" },
          h(
            "div",
            { className: "cantir-card-head" },
            h(
              "div",
              { className: "cantir-row-gap cantir-wrap" },
              h("strong", null, "补充数据源"),
              ws && ws.seeded
                ? h("span", { className: "cantir-tag is-pass" }, `青岚库 ${fmtCompactRows(ws.total_rows)} · 11表`)
                : h("span", { className: "cantir-tag is-warn" }, "演示库待加载"),
              uploads.length > 0 ? h("span", { className: "cantir-mini-pill" }, `上传 ${uploads.length}`) : null,
              connections.length > 0 ? h("span", { className: "cantir-mini-pill" }, `外库 ${connections.length}`) : null
            ),
            h(
              "div",
              { className: "cantir-row-gap" },
              h(
                "button",
                {
                  type: "button",
                  className: `cantir-btn cantir-btn-xs${ingestTab === "upload" ? " cantir-btn-primary" : ""}`,
                  onClick: () => setIngestTab(ingestTab === "upload" ? "none" : "upload"),
                },
                "📁 上传文件"
              ),
              h(
                "button",
                {
                  type: "button",
                  className: `cantir-btn cantir-btn-xs${ingestTab === "db" ? " cantir-btn-primary" : ""}`,
                  onClick: () => setIngestTab(ingestTab === "db" ? "none" : "db"),
                },
                "🔌 只读库"
              ),
              h(
                "button",
                {
                  type: "button",
                  className: "cantir-btn cantir-btn-xs",
                  disabled: snap.busy.seed || !snap.workspaceId,
                  onClick: () => store.seedData(),
                },
                snap.busy.seed ? "加载中…" : "↻ 重载演示库"
              )
            )
          ),

          // Collapsible Upload Area
          ingestTab === "upload"
            ? h(
                Fragment,
                null,
                h(
                  "div",
                  { className: "cantir-row-stretch" },
                  h("span", { className: "cantir-muted" }, "支持 .csv / .json / .md / .txt / .xlsx（≤10MB）"),
                  h(
                    "select",
                    {
                      className: "cantir-select cantir-select-sm",
                      "aria-label": "选择上传文件归属部门",
                      value: uploadBu,
                      onChange: (e) => setUploadBu(e.target.value),
                    },
                    h("option", { value: "ecom_bu" }, "归属：电商部"),
                    h("option", { value: "fin_bu" }, "归属：财务部"),
                    h("option", { value: "federation_mediator" }, "归属：跨部门共享")
                  )
                ),
                h(
                  "div",
                  {
                    className: `cantir-dropzone${dragActive ? " is-drag" : ""}`,
                    role: "button",
                    tabIndex: 0,
                    onClick: () => fileInputRef.current && fileInputRef.current.click(),
                    onKeyDown: (e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        fileInputRef.current && fileInputRef.current.click();
                      }
                    },
                    onDragOver: (e) => {
                      e.preventDefault();
                      setDragActive(true);
                    },
                    onDragLeave: () => setDragActive(false),
                    onDrop: (e) => {
                      e.preventDefault();
                      setDragActive(false);
                      handleFiles(e.dataTransfer && e.dataTransfer.files);
                    },
                  },
                  h("input", {
                    ref: fileInputRef,
                    type: "file",
                    accept: ".csv,.json,.md,.txt,.xlsx",
                    style: { display: "none" },
                    onChange: (e) => handleFiles(e.target.files),
                  }),
                  h(
                    "div",
                    { className: "cantir-dropzone-title" },
                    snap.busy.upload ? "正在安全解析…" : "点击或拖入本地文件上传"
                  )
                ),
                uploads.length > 0
                  ? h(
                      "div",
                      { className: "cantir-mini-list" },
                      uploads.map((u) => {
                        const tbl = u.table_name || u.source_table || u.filename;
                        return h(
                          "div",
                          { className: "cantir-mini-item", key: u.upload_id || tbl },
                          h("strong", { className: "cantir-ellipsis" }, `${u.filename || tbl} (${fmtInt(u.row_count || 0)}行)`),
                          h(
                            "button",
                            {
                              type: "button",
                              className: "cantir-btn cantir-btn-xs",
                              onClick: () => store.jumpToPreviewSource(tbl, u.bu_id),
                            },
                            "预览 →"
                          )
                        );
                      })
                    )
                  : null
              )
            : null,

          // Collapsible Read-Only DB Connection Form
          ingestTab === "db"
            ? h(
                Fragment,
                null,
                h(
                  "form",
                  { className: "cantir-form-grid", onSubmit: onConnectSubmit },
                  h(
                    "label",
                    { className: "cantir-field cantir-col-2" },
                    h("span", null, "连接名称"),
                    h("input", {
                      className: "cantir-input",
                      value: dbForm.name,
                      placeholder: "电商只读 ClickHouse 库",
                      onChange: (e) => setDbForm({ ...dbForm, name: e.target.value }),
                    })
                  ),
                  h(
                    "label",
                    { className: "cantir-field" },
                    h("span", null, "数据库类型"),
                    h(
                      "select",
                      {
                        className: "cantir-select",
                        value: dbForm.adapter_kind,
                        onChange: (e) => onAdapterChange(e.target.value),
                      },
                      h("option", { value: "clickhouse_http" }, "ClickHouse 只读"),
                      h("option", { value: "postgres_ro" }, "PostgreSQL 只读"),
                      h("option", { value: "duckdb_local" }, "本地 DuckDB")
                    )
                  ),
                  h(
                    "label",
                    { className: "cantir-field" },
                    h("span", null, "归属部门"),
                    h(
                      "select",
                      {
                        className: "cantir-select",
                        value: dbForm.bu_id,
                        onChange: (e) => setDbForm({ ...dbForm, bu_id: e.target.value }),
                      },
                      h("option", { value: "ecom_bu" }, "电商部"),
                      h("option", { value: "fin_bu" }, "财务部")
                    )
                  ),
                  h(
                    "label",
                    { className: "cantir-field" },
                    h("span", null, "主机"),
                    h("input", {
                      className: "cantir-input",
                      value: dbForm.host,
                      onChange: (e) => setDbForm({ ...dbForm, host: e.target.value }),
                    })
                  ),
                  h(
                    "label",
                    { className: "cantir-field" },
                    h("span", null, "端口"),
                    h("input", {
                      className: "cantir-input",
                      type: "number",
                      disabled: dbForm.adapter_kind === "duckdb_local",
                      value: dbForm.adapter_kind === "duckdb_local" ? "" : dbForm.port,
                      onChange: (e) => setDbForm({ ...dbForm, port: Number(e.target.value) }),
                    })
                  ),
                  h(
                    "label",
                    { className: "cantir-field" },
                    h("span", null, "库名"),
                    h("input", {
                      className: "cantir-input",
                      value: dbForm.database,
                      onChange: (e) => setDbForm({ ...dbForm, database: e.target.value }),
                    })
                  ),
                  h(
                    "label",
                    { className: "cantir-field" },
                    h("span", null, "只读账号"),
                    h("input", {
                      className: "cantir-input",
                      value: dbForm.username,
                      onChange: (e) => setDbForm({ ...dbForm, username: e.target.value }),
                    })
                  ),
                  h(
                    "div",
                    { className: "cantir-col-2 cantir-card-head" },
                    h("span", { className: "cantir-muted" }, "强制只读 · 零写入源库"),
                    h(
                      "button",
                      { type: "submit", className: "cantir-btn cantir-btn-primary", disabled: snap.busy.connection },
                      snap.busy.connection ? "测试中…" : "测试并接入"
                    )
                  )
                ),
                connections.length > 0
                  ? h(
                      "div",
                      { className: "cantir-mini-list" },
                      connections.map((c) =>
                        h(
                          "div",
                          { className: "cantir-mini-item", key: c.connection_id || c.name },
                          h("strong", null, `${c.name} (${buLabelZh(c.bu_id)})`),
                          h("span", { className: "cantir-tag is-pass" }, c.status_zh || "只读已登记")
                        )
                      )
                    )
                  : null
              )
            : null
        ),

        h(StepFooterNav, {
          stepIndex: 1,
          nextLabel: "下一步：多表实时预览 →",
          store,
        })
      );
    }

    // --- Step 2: 多表实时预览与脏数据标注 ---
    function Step2PreviewPanel({ snap, store }) {
      const uploads = (snap.pipeline && snap.pipeline.uploads) || [];
      const tableOptions = buildAllCatalogTables(snap.sources, uploads);
      const selectedTables = snap.selectedTables || [];
      const [showBoard, setShowBoard] = useState(false);

      // Build open spreadsheet tabs from canvas tables + currently previewed table
      const openTabs = selectedTables.slice();
      if (snap.previewTable && !openTabs.includes(snap.previewTable)) {
        openTabs.unshift(snap.previewTable);
      }
      if (openTabs.length === 0 && tableOptions.length > 0) {
        openTabs.push(tableOptions[0].table_name);
      }

      // Auto-load sample preview on entering Step 2
      useEffect(() => {
        const target = snap.previewTable || openTabs[0];
        if (!snap.workspaceId || !target) return;
        const alreadyLoaded = snap.previewData && snap.previewData.table_name === target && !snap.previewError;
        const alreadyDenied = snap.previewDenied && snap.previewDenied.table_name === target && !snap.previewLoading;
        if (!alreadyLoaded && !alreadyDenied && !snap.previewLoading) {
          store.loadTablePreview(target, snap.previewBu);
        }
      }, [snap.workspaceId, snap.previewTable]);

      const perspectiveTabs = [
        { buId: "ecom_bu", label: "电商部" },
        { buId: "fin_bu", label: "财务部" },
        { buId: "federation_mediator", label: "跨部门总控" },
      ];

      const preview = snap.previewData;
      const denied = snap.previewDenied;
      const columns = preview ? normalizeColumns(preview.columns, preview.rows) : [];
      const rows = preview && Array.isArray(preview.rows) ? preview.rows : [];
      const highlights = preview && Array.isArray(preview.dirty_highlights) ? preview.dirty_highlights : [];
      const hlMap = {};
      const uniqueBadges = [];
      const seenBadges = new Set();
      for (const hl of highlights) {
        hlMap[`${hl.row_index}:${hl.column}`] = hl;
        if (hl.badge_zh && !seenBadges.has(hl.badge_zh)) {
          seenBadges.add(hl.badge_zh);
          uniqueBadges.push(hl.badge_zh);
        }
      }

      const askAiDiagnoseTable = () => {
        const tbl = (preview && preview.table_name) || snap.previewTable;
        if (!tbl) return;
        const dirtyNote = uniqueBadges.length > 0 ? `（页面已标出异常：${uniqueBadges.join("、")}）` : "";
        store.sendPromptToChat(
          `请帮我诊断数据表「${tableDisplayZh(tbl)}」(${tbl})${dirtyNote} 的脏数据原因、对跨部门指标的影响，以及清洗规则建议。`,
          { autoSubmit: true }
        );
      };

      const inCanvas = snap.previewTable && selectedTables.includes(snap.previewTable);

      return h(
        "div",
        { className: "cantir-step-body", "data-cantir-panel": "step-2" },
        // Compact Perspective + Super-Admin / Isolation Toggle Bar
        h(
          "section",
          { className: "cantir-card" },
          h(
            "div",
            { className: "cantir-card-head" },
            h(
              "div",
              { className: "cantir-seg-inline", role: "tablist" },
              perspectiveTabs.map((tab) =>
                h(
                  "button",
                  {
                    key: tab.buId,
                    type: "button",
                    role: "tab",
                    "aria-selected": snap.previewBu === tab.buId,
                    className: `cantir-seg-btn${snap.previewBu === tab.buId ? " is-active" : ""}`,
                    onClick: () => store.loadTablePreview(snap.previewTable || openTabs[0], tab.buId),
                  },
                  tab.label
                )
              )
            ),
            h(
              "div",
              { className: "cantir-row-gap" },
              h(
                "button",
                {
                  type: "button",
                  className: `cantir-super-pill cantir-super-pill-sm${snap.superAdminMode ? " is-on" : " is-off"}`,
                  onClick: () => store.toggleSuperAdminMode(),
                },
                snap.superAdminMode ? "👑 超管全看" : "🔒 隔离403"
              ),
              h(
                "button",
                {
                  type: "button",
                  className: "cantir-btn cantir-btn-xs",
                  onClick: () => setShowBoard((v) => !v),
                },
                showBoard ? "收起拖拽板" : `⠿ 选表(${selectedTables.length})`
              )
            )
          ),

          // Collapsible inline Drag-and-Drop Table Manager right inside Step 2
          showBoard
            ? h(MultiTableDragBoard, {
                snap,
                store,
                onSelectTable: (tbl, buId) => store.loadTablePreview(tbl, buId || snap.previewBu),
              })
            : null,

          // Multi-Table Tabbed Strip (Canvas Tables)
          h(
            "div",
            { className: "cantir-preview-tabs", role: "tablist", "data-cantir-preview-tabs": "true" },
            openTabs.map((tbl) => {
              const active = snap.previewTable === tbl;
              const isAiFocused = snap.aiHighlightTable === tbl;
              const meta = tableOptions.find((o) => o.table_name === tbl);
              return h(
                "button",
                {
                  key: tbl,
                  type: "button",
                  role: "tab",
                  "aria-selected": active,
                  className: `cantir-preview-tab${active ? " is-active" : ""}${isAiFocused ? " is-ai-focused" : ""}`,
                  onClick: () => store.loadTablePreview(tbl, snap.previewBu),
                },
                h("span", { className: "cantir-bu-dot", style: { background: buAccentColor(meta && meta.bu_id) } }),
                h("span", null, tableDisplayZh(tbl)),
                isAiFocused ? h("span", { className: "cantir-ai-badge" }, "✨") : null
              );
            })
          ),

          // Quick table dropdown fallback + refresh
          h(
            "div",
            { className: "cantir-row-stretch" },
            h(
              "select",
              {
                className: "cantir-select cantir-flex-1",
                "aria-label": "快速切换任意数据表",
                value: snap.previewTable || "",
                onChange: (e) => store.loadTablePreview(e.target.value, snap.previewBu),
              },
              tableOptions.length === 0
                ? h("option", { value: "" }, "暂无可预览表")
                : tableOptions.map((opt) =>
                    h(
                      "option",
                      { key: opt.table_name, value: opt.table_name },
                      `[${buLabelZh(opt.bu_id)}] ${opt.labelZh} · ${tierLabelZh(opt.access_tier)}${
                        opt.row_count != null ? ` (${fmtCompactRows(opt.row_count)})` : ""
                      }`
                    )
                  )
            ),
            snap.previewTable && !inCanvas
              ? h(
                  "button",
                  {
                    type: "button",
                    className: "cantir-btn cantir-btn-xs",
                    onClick: () => store.updateCanvasTables([...selectedTables, snap.previewTable], "user_drag"),
                  },
                  "+ 加入画布"
                )
              : null,
            h(
              "button",
              {
                type: "button",
                className: "cantir-btn cantir-btn-xs",
                disabled: snap.previewLoading || !snap.previewTable,
                onClick: () => store.loadTablePreview(snap.previewTable, snap.previewBu),
              },
              snap.previewLoading ? "加载…" : "↻"
            )
          )
        ),

        // Live Spreadsheet Preview OR 403 Shield Card
        snap.previewLoading
          ? h("div", { className: "cantir-card cantir-empty" }, "正在抽样读取前 10 行真实数据…")
          : denied
          ? h(
              "section",
              { className: "cantir-card cantir-403-card", role: "alert", "data-cantir-pep-403": "true" },
              h(
                "div",
                { className: "cantir-403-head" },
                h("span", { className: "cantir-403-shield", "aria-hidden": "true" }, "🛡"),
                h(
                  "div",
                  null,
                  h("strong", { className: "cantir-403-title" }, "权限网关已拦截（403）"),
                  h("div", { className: "cantir-muted" }, "隔离校验视角零泄露生效 · 0 行原始数据泄露")
                )
              ),
              h("p", { className: "cantir-403-msg" }, denied.message_zh),
              h(
                "div",
                { className: "cantir-pill-row" },
                denied.owner_bu ? h("span", { className: "cantir-mini-pill" }, `归属：${buLabelZh(denied.owner_bu)}`) : null,
                h("span", { className: `cantir-tier-pill is-${tierSlug(denied.requested_tier)}` }, tierLabelZh(denied.requested_tier)),
                denied.receipt_id ? h("span", { className: "cantir-mini-pill cantir-mono" }, `回执 ${shortHash(denied.receipt_id)}`) : null
              ),
              h(
                "div",
                { className: "cantir-row-gap cantir-wrap" },
                !snap.superAdminMode
                  ? h(
                      "button",
                      {
                        type: "button",
                        className: "cantir-btn cantir-btn-xs cantir-super-pill is-on",
                        onClick: () => store.toggleSuperAdminMode(true),
                      },
                      "👑 开启超管权限全局预览"
                    )
                  : null,
                denied.owner_bu
                  ? h(
                      "button",
                      {
                        type: "button",
                        className: "cantir-btn cantir-btn-xs cantir-btn-primary",
                        onClick: () => store.loadTablePreview(snap.previewTable, denied.owner_bu),
                      },
                      `切回「${buLabelZh(denied.owner_bu)}」查看`
                    )
                  : null,
                h(
                  "button",
                  { type: "button", className: "cantir-btn cantir-btn-xs", onClick: () => store.setActiveStep(3) },
                  "第 3 步脱敏清洗 →"
                )
              )
            )
          : snap.previewError
          ? h("div", { className: "cantir-card cantir-empty" }, `预览暂不可用：${snap.previewError}`)
          : preview
          ? h(
              "section",
              { className: `cantir-card${snap.aiHighlightTable === preview.table_name ? " is-ai-focused" : ""}` },
              h(
                "div",
                { className: "cantir-card-head" },
                h(
                  "div",
                  { className: "cantir-row-gap cantir-wrap" },
                  h("strong", null, tableDisplayZh(preview.table_name)),
                  h("span", { className: `cantir-tier-pill is-${tierSlug(preview.access_tier)}` }, tierLabelZh(preview.access_tier)),
                  h("span", { className: "cantir-row-pill" }, fmtCompactRows(preview.total_rows)),
                  snap.aiHighlightTable === preview.table_name ? h("span", { className: "cantir-ai-badge" }, "✨ AI 正在查看") : null
                ),
                h(
                  "button",
                  {
                    type: "button",
                    className: "cantir-ai-btn",
                    onClick: askAiDiagnoseTable,
                  },
                  "💬 让 AI 诊断此表"
                )
              ),
              highlights.length > 0
                ? h(
                    "div",
                    { className: "cantir-dirty-alert cantir-row-stretch cantir-wrap" },
                    h("strong", null, `标出 ${highlights.length} 处脏数据`),
                    h(
                      "div",
                      { className: "cantir-pill-row" },
                      uniqueBadges.map((b) => h("span", { key: b, className: "cantir-dirty-chip" }, b))
                    )
                  )
                : h(
                    "div",
                    { className: "cantir-clean-note" },
                    snap.superAdminMode ? "✓ 抽样正常 · 超管预览已自动对手机号等绝密列脱敏" : "✓ 当前抽样未检出异常"
                  ),
              h(
                "div",
                { className: "cantir-table-scroll" },
                h(
                  "table",
                  { className: "cantir-data-table" },
                  h(
                    "thead",
                    null,
                    h(
                      "tr",
                      null,
                      h("th", { className: "cantir-th-idx" }, "#"),
                      columns.map((col) =>
                        h(
                          "th",
                          { key: col.name, title: col.dtype || col.name },
                          h("div", null, col.name),
                          col.dtype ? h("div", { className: "cantir-th-dtype" }, col.dtype) : null
                        )
                      )
                    )
                  ),
                  h(
                    "tbody",
                    null,
                    rows.map((row, rIdx) =>
                      h(
                        "tr",
                        { key: rIdx },
                        h("td", { className: "cantir-td-idx" }, String(rIdx + 1)),
                        columns.map((col) => {
                          const hl = hlMap[`${rIdx}:${col.name}`];
                          const val = row ? row[col.name] : null;
                          return h(
                            "td",
                            {
                              key: col.name,
                              className: hl ? "cantir-dirty-cell" : "",
                              title: hl ? `${hl.badge_zh}：${hl.detail_zh || ""}` : String(val ?? ""),
                            },
                            h("span", { className: "cantir-cell-val" }, fmtCellVal(val)),
                            hl ? h("span", { className: "cantir-dirty-tag" }, hl.badge_zh || "异常") : null
                          );
                        })
                      )
                    )
                  )
                )
              ),
              preview.receipt_id
                ? h(
                    "div",
                    { className: "cantir-muted cantir-mono" },
                    `审计回执：${shortHash(preview.receipt_id)} · ${snap.superAdminMode ? "👑 超管脱敏预览" : `视角：${buLabelZh(snap.previewBu)}`}`
                  )
                : null
            )
          : h("div", { className: "cantir-card cantir-empty" }, "点击上方表标签查看真实前 10 行数据。"),

        h(StepFooterNav, {
          stepIndex: 2,
          nextLabel: "下一步：只读物理清洗 →",
          store,
        })
      );
    }

    // --- Step 3: 搬运与物理清洗 ---
    function Step3CleansingPanel({ snap, store }) {
      const ws = snap.workspace;
      const latestPlanByBu = {};
      for (const p of snap.plans || []) {
        if (!latestPlanByBu[p.bu_id] || p.version > latestPlanByBu[p.bu_id].version) {
          latestPlanByBu[p.bu_id] = p;
        }
      }
      const ecomCompiled = Boolean(latestPlanByBu.ecom_bu && latestPlanByBu.ecom_bu.status === "compiled");
      const finCompiled = Boolean(latestPlanByBu.fin_bu && latestPlanByBu.fin_bu.status === "compiled");
      const anyCompiled = ecomCompiled || finCompiled;
      const bothCompiled = ecomCompiled && finCompiled;

      useEffect(() => {
        if (bothCompiled && snap.workspaceId && !snap.compareSilver && !snap.compareLoading && !snap.compareError) {
          store.loadBeforeAfterCompare(snap.compareTable || "ods_ch_order_events_raw");
        }
      }, [bothCompiled, snap.workspaceId]);

      const askAiExplainCleansing = () => {
        const tbl = snap.compareTable || "ods_ch_order_events_raw";
        store.sendPromptToChat(
          `请帮我解读「${tableDisplayZh(tbl)}」(${tbl}) 物理清洗前后的关键变化（隔离了哪些异常行、分转元与时区对齐对 GMV/确收产生了多大修正），确认源库零改动。`,
          { autoSubmit: true }
        );
      };

      const renderBuPlanCard = (buId) => {
        const plan = latestPlanByBu[buId];
        const compiled = Boolean(plan && plan.status === "compiled");
        return h(
          "div",
          { className: `cantir-card${compiled ? " is-done-card" : ""}`, key: buId },
          h(
            "div",
            { className: "cantir-card-head" },
            h("strong", null, `${buLabelZh(buId)}清洗`),
            compiled
              ? h("span", { className: "cantir-tag is-pass" }, "✓ 只读视图已就绪")
              : plan
              ? h("span", { className: "cantir-tag is-info" }, `方案 v${plan.version} 待编译`)
              : h("span", { className: "cantir-tag is-muted" }, "待检测")
          ),
          !plan
            ? h(
                "button",
                {
                  type: "button",
                  className: "cantir-btn cantir-btn-xs",
                  disabled: !ws || !ws.seeded || snap.busy.proposeBu !== null || snap.busy.autoCleanse,
                  onClick: () => store.proposePlanForBu(buId),
                },
                snap.busy.proposeBu === buId ? "检测中…" : "检测并生成清洗方案"
              )
            : h(
                Fragment,
                null,
                h(
                  "div",
                  { className: "cantir-metric-strip" },
                  h("div", null, h("span", { className: "cantir-muted" }, "隔离异常"), h("strong", null, `${fmtInt(plan.spec ? plan.spec.quarantine_preview_rows : 0)}行`)),
                  h("div", null, h("span", { className: "cantir-muted" }, "只读规则"), h("strong", null, `${((plan.spec && plan.spec.rules) || []).length}条`)),
                  h("div", null, h("span", { className: "cantir-muted" }, "脱敏剥离"), h("strong", null, `${((plan.spec && plan.spec.stripped_restricted_columns) || []).length}列`))
                ),
                plan.spec && Array.isArray(plan.spec.dry_run_deltas) && plan.spec.dry_run_deltas.length > 0
                  ? h(
                      "div",
                      { className: "cantir-deltas" },
                      plan.spec.dry_run_deltas.slice(0, 2).map((d, i) =>
                        h(
                          "div",
                          { className: "cantir-delta-row", key: i },
                          h("span", null, d.metric_name),
                          h("span", { className: "cantir-mono" }, `${fmtWan(d.naive_value_wan)}→${fmtWan(d.cleaned_value_wan)}`)
                        )
                      )
                    )
                  : null,
                compiled
                  ? h("div", { className: "cantir-compiled-note" }, "✓ 原库 0 修改 · 标准视图已编译")
                  : h(
                      "button",
                      {
                        type: "button",
                        className: "cantir-btn cantir-btn-primary cantir-btn-xs",
                        disabled: snap.busy.compilePlanId !== null || snap.busy.autoCleanse,
                        onClick: () => store.compilePlan(plan),
                      },
                      snap.busy.compilePlanId === plan.plan_id ? "编译中…" : "确认编译只读视图"
                    )
              )
        );
      };

      const activeCompare = snap.compareView === "before" ? snap.compareRaw : snap.compareSilver;
      const compareCols = activeCompare ? normalizeColumns(activeCompare.columns, activeCompare.rows) : [];
      const compareRows = activeCompare && Array.isArray(activeCompare.rows) ? activeCompare.rows : [];
      const compareHlMap = {};
      if (activeCompare && Array.isArray(activeCompare.dirty_highlights)) {
        for (const hl of activeCompare.dirty_highlights) {
          compareHlMap[`${hl.row_index}:${hl.column}`] = hl;
        }
      }

      const comparableTables = (snap.sources || []).filter((s) => {
        if (s.bu_id === "ecom_bu" && ecomCompiled) return true;
        if (s.bu_id === "fin_bu" && finCompiled) return true;
        return false;
      });

      return h(
        "div",
        { className: "cantir-step-body", "data-cantir-panel": "step-3" },
        // Miniature 3-stage flow bar
        h(
          "div",
          { className: "cantir-cleanse-flow" },
          h("div", { className: "cantir-cf-node" }, h("strong", null, "源库只读"), h("span", null, "0 写入")),
          h("span", { className: "cantir-arrow" }, "→"),
          h("div", { className: "cantir-cf-node is-mid" }, h("strong", null, "清洗规则"), h("span", null, "去重 · 分转元 · 时区 · 隔离")),
          h("span", { className: "cantir-arrow" }, "→"),
          h("div", { className: "cantir-cf-node is-end" }, h("strong", null, "标准视图"), h("span", null, "脱敏可用"))
        ),

        // One-click auto-cleanse CTA banner
        !bothCompiled
          ? h(
              "div",
              { className: "cantir-summary-bar" },
              h("strong", null, "一键完成双部门只读清洗"),
              h(
                "button",
                {
                  type: "button",
                  className: "cantir-btn cantir-btn-primary",
                  disabled: !ws || !ws.seeded || snap.busy.autoCleanse,
                  onClick: () => store.autoCleanseBothBus(),
                },
                snap.busy.autoCleanse ? "自动清洗中…" : "自动检测并执行只读清洗"
              )
            )
          : null,

        h("div", { className: "cantir-confirm-grid" }, renderBuPlanCard("ecom_bu"), renderBuPlanCard("fin_bu")),

        // Before vs After sample comparison
        anyCompiled
          ? h(
              "section",
              { className: "cantir-card" },
              h(
                "div",
                { className: "cantir-card-head" },
                h("strong", null, "清洗前 vs 清洗后样本对比"),
                h(
                  "div",
                  { className: "cantir-row-gap" },
                  h(
                    "button",
                    { type: "button", className: "cantir-ai-btn", onClick: askAiExplainCleansing },
                    "💬 AI 解读清洗变化"
                  ),
                  h(
                    "div",
                    { className: "cantir-seg-inline" },
                    h(
                      "button",
                      {
                        type: "button",
                        className: `cantir-seg-btn${snap.compareView === "before" ? " is-active" : ""}`,
                        onClick: () => {
                          store.setCompareView("before");
                          if (!snap.compareRaw) store.loadBeforeAfterCompare(snap.compareTable);
                        },
                      },
                      "清洗前"
                    ),
                    h(
                      "button",
                      {
                        type: "button",
                        className: `cantir-seg-btn${snap.compareView === "after" ? " is-active" : ""}`,
                        onClick: () => {
                          store.setCompareView("after");
                          if (!snap.compareSilver) store.loadBeforeAfterCompare(snap.compareTable);
                        },
                      },
                      "清洗后"
                    )
                  )
                )
              ),
              h(
                "div",
                { className: "cantir-row-stretch" },
                h(
                  "select",
                  {
                    className: "cantir-select cantir-flex-1",
                    value: snap.compareTable || (comparableTables[0] && comparableTables[0].table_name) || "",
                    onChange: (e) => store.loadBeforeAfterCompare(e.target.value),
                  },
                  comparableTables.map((t) =>
                    h("option", { key: t.table_name, value: t.table_name }, `[${buLabelZh(t.bu_id)}] ${tableDisplayZh(t.table_name)}`)
                  )
                ),
                h(
                  "button",
                  {
                    type: "button",
                    className: "cantir-btn cantir-btn-xs",
                    disabled: snap.compareLoading,
                    onClick: () =>
                      store.loadBeforeAfterCompare(
                        snap.compareTable || (comparableTables[0] && comparableTables[0].table_name)
                      ),
                  },
                  snap.compareLoading ? "加载…" : "刷新对比"
                )
              ),
              snap.compareError
                ? h("div", { className: "cantir-muted" }, snap.compareError)
                : activeCompare
                ? h(
                    Fragment,
                    null,
                    snap.compareView === "after"
                      ? h(
                          "div",
                          { className: "cantir-clean-note" },
                          `✓ 清洗后标准视图：${fmtInt(activeCompare.total_rows)} 行 · 0 处异常 · 敏感列已剥离`
                        )
                      : h(
                          "div",
                          { className: "cantir-dirty-alert" },
                          `原库样本：标出 ${(activeCompare.dirty_highlights || []).length} 处脏数据`
                        ),
                    h(
                      "div",
                      { className: "cantir-table-scroll" },
                      h(
                        "table",
                        { className: "cantir-data-table" },
                        h("thead", null, h("tr", null, compareCols.map((c) => h("th", { key: c.name }, c.name)))),
                        h(
                          "tbody",
                          null,
                          compareRows.map((row, rIdx) =>
                            h(
                              "tr",
                              { key: rIdx },
                              compareCols.map((c) => {
                                const hl = compareHlMap[`${rIdx}:${c.name}`];
                                return h(
                                  "td",
                                  {
                                    key: c.name,
                                    className: hl ? "cantir-dirty-cell" : "",
                                    title: hl ? `${hl.badge_zh}：${hl.detail_zh || ""}` : "",
                                  },
                                  h("span", { className: "cantir-cell-val" }, fmtCellVal(row ? row[c.name] : null)),
                                  hl ? h("span", { className: "cantir-dirty-tag" }, hl.badge_zh) : null
                                );
                              })
                            )
                          )
                        )
                      )
                    )
                  )
                : h("div", { className: "cantir-muted" }, "点击「刷新对比」查看清洗前后样本。")
            )
          : null,

        h(StepFooterNav, {
          stepIndex: 3,
          nextLabel: "下一步：拖拽设计 JSON 字段 →",
          nextHighlight: bothCompiled,
          store,
        })
      );
    }

    // --- Step 4: 可视化拖拽 JSON 字段设计器 ---
    function Step4SchemaPanel({ snap, store }) {
      const pipe = snap.pipeline || {};
      const serverDraft = pipe.schema_draft || null;
      const serverKey = serverDraft
        ? `${serverDraft.draft_id || "draft"}:${serverDraft.version || 0}:${serverDraft.schema_sha256 || ""}:${snap.draftSyncNonce}`
        : "";

      const [entityName, setEntityName] = useState(
        (serverDraft && serverDraft.entity_name_zh) || "青岚轻户外·跨部门月度经营对账知识条目"
      );
      const [fields, setFields] = useState((serverDraft && serverDraft.fields) || []);
      const [syncedKey, setSyncedKey] = useState(serverKey);
      const [hasLocalEdits, setHasLocalEdits] = useState(false);
      const [expandedFieldKey, setExpandedFieldKey] = useState(null);
      const [jsonExpanded, setJsonExpanded] = useState(false);
      const [dragOverIdx, setDragOverIdx] = useState(-1);
      const [customOpen, setCustomOpen] = useState(false);
      const [customField, setCustomField] = useState({ key: "", label_zh: "", json_type: "number", access_tier: "SHARED_CONTRACT" });

      useEffect(() => {
        if (serverDraft && serverKey !== syncedKey && (!hasLocalEdits || snap.draftSyncNonce > 0)) {
          setEntityName(serverDraft.entity_name_zh || "青岚轻户外·跨部门月度经营对账知识条目");
          setFields(Array.isArray(serverDraft.fields) ? serverDraft.fields.map((f) => ({ ...f })) : []);
          setSyncedKey(serverKey);
          setHasLocalEdits(false);
        }
      }, [serverKey, syncedKey, hasLocalEdits, snap.draftSyncNonce]);

      const updateField = (idx, patch) => {
        setHasLocalEdits(true);
        setFields((prev) => prev.map((item, i) => (i === idx ? { ...item, ...patch } : item)));
      };

      const addSuggestedField = (tpl, insertIdx) => {
        if (!tpl || !tpl.key) return;
        setHasLocalEdits(true);
        setFields((prev) => {
          const existingIdx = prev.findIndex((f) => f.key === tpl.key);
          if (existingIdx >= 0) {
            return prev.map((f, i) => (i === existingIdx ? { ...f, selected: true } : f));
          }
          const next = prev.slice();
          const newItem = {
            key: tpl.key,
            label_zh: tpl.label_zh || tpl.key,
            json_type: tpl.json_type || "string",
            source_mapping: tpl.source_mapping || "",
            formula_zh: tpl.formula_zh || "",
            access_tier: tpl.access_tier || "SHARED_CONTRACT",
            selected: true,
            description_zh: tpl.description_zh || "",
          };
          if (typeof insertIdx === "number" && insertIdx >= 0 && insertIdx <= next.length) {
            next.splice(insertIdx, 0, newItem);
          } else {
            next.push(newItem);
          }
          return next;
        });
      };

      const reorderField = (fromIdx, toIdx) => {
        if (fromIdx === toIdx || fromIdx < 0 || toIdx < 0 || fromIdx >= fields.length || toIdx >= fields.length) return;
        setHasLocalEdits(true);
        setFields((prev) => {
          const next = prev.slice();
          const [moved] = next.splice(fromIdx, 1);
          next.splice(toIdx, 0, moved);
          return next;
        });
      };

      const removeField = (idx) => {
        if (fields.length <= 1) {
          store.notify("warn", "至少保留 1 个字段。");
          return;
        }
        setHasLocalEdits(true);
        setFields((prev) => prev.filter((_, i) => i !== idx));
      };

      const handleAddCustomField = (e) => {
        e.preventDefault();
        const k = customField.key.trim();
        if (!/^[a-zA-Z_][a-zA-Z0-9_]*$/.test(k)) {
          store.notify("warn", "字段 key 须为英文字母/下划线开头（如 net_margin_pct）。");
          return;
        }
        addSuggestedField({
          ...customField,
          key: k,
          label_zh: customField.label_zh.trim() || k,
        });
        setCustomField({ key: "", label_zh: "", json_type: "number", access_tier: "SHARED_CONTRACT" });
        setCustomOpen(false);
      };

      const handleFieldDrop = (e, targetIdx) => {
        e.preventDefault();
        setDragOverIdx(-1);
        const payload = parseDragPayload(e);
        if (!payload) return;
        if (payload.kind === "schema_field" && typeof payload.index === "number") {
          reorderField(payload.index, targetIdx);
        } else if (payload.kind === "source_chip" && payload.field) {
          addSuggestedField(payload.field, targetIdx);
        }
      };

      const resetLocalEdits = () => {
        if (!serverDraft) return;
        setEntityName(serverDraft.entity_name_zh || "");
        setFields((serverDraft.fields || []).map((f) => ({ ...f })));
        setHasLocalEdits(false);
        setSyncedKey(serverKey);
      };

      const handleSaveDraft = async () => {
        const saved = await store.saveSchemaDraft(entityName, fields);
        if (saved) {
          setHasLocalEdits(false);
          setSyncedKey(`${saved.draft_id || "draft"}:${saved.version || 0}:${saved.schema_sha256 || ""}:${snap.draftSyncNonce}`);
        }
        return saved;
      };

      const alreadyPushedUnchanged =
        !hasLocalEdits &&
        Boolean(
          serverDraft &&
            (serverDraft.status === "in_review" ||
              serverDraft.status === "business_confirmed" ||
              serverDraft.status === "merged")
        );

      const handleSaveAndPush = async () => {
        if (alreadyPushedUnchanged) {
          store.setActiveStep(5);
          return;
        }
        let targetSha = serverDraft && serverDraft.schema_sha256;
        if (hasLocalEdits || !targetSha) {
          const saved = await handleSaveDraft();
          if (!saved) return;
          targetSha = saved.schema_sha256;
        }
        const ok = await store.pushSchemaReview(targetSha);
        if (ok) store.setActiveStep(5);
      };

      const selectedCount = fields.filter((f) => f.selected).length;
      const existingKeys = new Set(fields.map((f) => f.key));
      const canvasTables = (snap.selectedTables && snap.selectedTables.length > 0 ? snap.selectedTables : DEFAULT_CANVAS_TABLES);

      // Build quick-add chips from currently selected canvas tables
      const quickChips = [];
      const seenChipKeys = new Set();
      for (const tbl of canvasTables) {
        for (const tpl of TABLE_SUGGESTED_FIELDS[tbl] || []) {
          if (!seenChipKeys.has(tpl.key)) {
            seenChipKeys.add(tpl.key);
            quickChips.push({ ...tpl, fromTable: tbl });
          }
        }
      }

      const previewSchemaObj =
        !hasLocalEdits && serverDraft && serverDraft.compiled_json_schema
          ? serverDraft.compiled_json_schema
          : buildLiveJsonSchema(entityName, fields);
      const previewJsonText = JSON.stringify(previewSchemaObj, null, 2);

      const copyJson = async () => {
        try {
          if (typeof navigator !== "undefined" && navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(previewJsonText);
            store.notify("ok", "标准 JSON 字段定义已复制。");
          }
        } catch (_e) {
          store.notify("warn", "请展开预览后手动复制。");
        }
      };

      const askAiOptimizeSchema = () => {
        const activeKeys = fields.filter((f) => f.selected).map((f) => `${f.label_zh}(${f.key})`).join("、");
        store.sendPromptToChat(
          `当前知识库《${entityName}》已选字段：${activeKeys}（来源画布表：${canvasTables.join(", ")}）。请帮我优化字段口径公式与权限密级，并直接调用工具更新右侧 JSON 草案。`,
          { autoSubmit: true }
        );
      };

      const draftStatusZh = {
        draft: "编辑中",
        in_review: "待业务确认",
        business_confirmed: "双边已确认",
        merged: "已入库",
      };

      return h(
        "div",
        { className: "cantir-step-body", "data-cantir-panel": "step-4" },
        !serverDraft
          ? h("div", { className: "cantir-card cantir-empty" }, "正在加载 JSON 字段模板…")
          : h(
              Fragment,
              null,
              // Compact Entity Name & Version Header
              h(
                "section",
                { className: "cantir-card" },
                h(
                  "div",
                  { className: "cantir-card-head" },
                  h(
                    "div",
                    { className: "cantir-row-gap" },
                    h(
                      "span",
                      { className: `cantir-tag ${serverDraft.status === "merged" || serverDraft.status === "business_confirmed" ? "is-pass" : "is-info"}` },
                      `${draftStatusZh[serverDraft.status] || serverDraft.status} · v${serverDraft.version}`
                    ),
                    h("code", { className: "cantir-key-pill", title: serverDraft.schema_sha256 }, shortHash(serverDraft.schema_sha256))
                  ),
                  h(
                    "button",
                    { type: "button", className: "cantir-ai-btn", onClick: askAiOptimizeSchema },
                    "✨ AI 帮我优化字段与口径"
                  )
                ),
                h("input", {
                  className: "cantir-input",
                  value: entityName,
                  "aria-label": "知识库条目名称",
                  onChange: (e) => {
                    setHasLocalEdits(true);
                    setEntityName(e.target.value);
                  },
                }),
                hasLocalEdits
                  ? h(
                      "div",
                      { className: "cantir-dirty-alert cantir-row-stretch" },
                      h("span", null, "有未保存修改（保存后生成新 SHA-256 指纹）"),
                      h("button", { type: "button", className: "cantir-btn cantir-btn-xs", onClick: resetLocalEdits }, "撤销")
                    )
                  : null
              ),

              // Quick-Add Draggable / Clickable Chips from Selected Source Tables
              h(
                "section",
                { className: "cantir-card cantir-chip-card" },
                h(
                  "div",
                  { className: "cantir-card-head" },
                  h("strong", null, "从已选源表快速添加字段（点击或拖入下方）"),
                  h(
                    "button",
                    {
                      type: "button",
                      className: "cantir-btn cantir-btn-xs",
                      onClick: () => setCustomOpen((v) => !v),
                    },
                    customOpen ? "收起" : "+ 自定义字段"
                  )
                ),
                h(
                  "div",
                  { className: "cantir-chip-rack" },
                  quickChips.map((chip) => {
                    const added = existingKeys.has(chip.key);
                    return h(
                      "button",
                      {
                        key: chip.key,
                        type: "button",
                        draggable: true,
                        className: `cantir-source-chip${added ? " is-added" : ""}`,
                        title: `来源：${tableDisplayZh(chip.fromTable)} · ${chip.formula_zh || chip.key}（点击或拖入列表）`,
                        onDragStart: (e) => setDragPayload(e, { kind: "source_chip", field: chip }),
                        onClick: () => addSuggestedField(chip),
                      },
                      added ? `✓ ${chip.label_zh}` : `+ ${chip.label_zh}`
                    );
                  })
                ),
                customOpen
                  ? h(
                      "form",
                      { className: "cantir-custom-field-row", onSubmit: handleAddCustomField },
                      h("input", {
                        className: "cantir-input cantir-input-xs",
                        placeholder: "英文 key（如 net_margin）",
                        value: customField.key,
                        onChange: (e) => setCustomField({ ...customField, key: e.target.value }),
                      }),
                      h("input", {
                        className: "cantir-input cantir-input-xs",
                        placeholder: "中文名称",
                        value: customField.label_zh,
                        onChange: (e) => setCustomField({ ...customField, label_zh: e.target.value }),
                      }),
                      h("button", { type: "submit", className: "cantir-btn cantir-btn-primary cantir-btn-xs" }, "添加")
                    )
                  : null
              ),

              // Compact Draggable Field Rows (Drag ⠿ to reorder, click to expand formula/description)
              h(
                "section",
                {
                  className: "cantir-field-list",
                  "data-cantir-field-designer": "true",
                  onDragOver: (e) => e.preventDefault(),
                  onDrop: (e) => handleFieldDrop(e, fields.length),
                },
                fields.map((f, idx) => {
                  const rowKey = f.key || String(idx);
                  const isExpanded = expandedFieldKey === rowKey;
                  return h(
                    "div",
                    {
                      key: rowKey,
                      draggable: true,
                      className: `cantir-field-compact${f.selected ? "" : " is-excluded"}${dragOverIdx === idx ? " is-insert-before" : ""}`,
                      onDragStart: (e) => setDragPayload(e, { kind: "schema_field", index: idx }),
                      onDragOver: (e) => {
                        e.preventDefault();
                        e.stopPropagation();
                        setDragOverIdx(idx);
                      },
                      onDragLeave: () => setDragOverIdx(-1),
                      onDrop: (e) => {
                        e.stopPropagation();
                        handleFieldDrop(e, idx);
                      },
                    },
                    h(
                      "div",
                      { className: "cantir-field-compact-row" },
                      h("span", { className: "cantir-drag-handle", title: "拖动调整字段顺序", "aria-hidden": "true" }, "⠿"),
                      h("input", {
                        type: "checkbox",
                        checked: Boolean(f.selected),
                        onChange: (e) => updateField(idx, { selected: e.target.checked }),
                      }),
                      h("input", {
                        className: "cantir-input-inline cantir-flex-1",
                        value: f.label_zh || "",
                        "aria-label": `${f.key} 中文名`,
                        onChange: (e) => updateField(idx, { label_zh: e.target.value }),
                      }),
                      h("code", { className: "cantir-key-pill" }, f.key),
                      h(
                        "select",
                        {
                          className: "cantir-select cantir-select-sm",
                          "aria-label": "字段类型",
                          value: f.json_type || "string",
                          onChange: (e) => updateField(idx, { json_type: e.target.value }),
                        },
                        JSON_TYPE_OPTIONS.map((opt) => h("option", { key: opt.value, value: opt.value }, opt.label))
                      ),
                      h(
                        "select",
                        {
                          className: `cantir-select cantir-select-sm cantir-tier-select is-${tierSlug(f.access_tier)}`,
                          "aria-label": "权限分级",
                          value: f.access_tier || "SHARED_CONTRACT",
                          onChange: (e) => updateField(idx, { access_tier: e.target.value }),
                        },
                        ACCESS_TIER_OPTIONS.map((opt) => h("option", { key: opt.value, value: opt.value }, opt.label))
                      ),
                      h(
                        "button",
                        {
                          type: "button",
                          className: "cantir-tiny-op",
                          title: isExpanded ? "收起公式与说明" : "展开编辑公式与说明",
                          onClick: () => setExpandedFieldKey(isExpanded ? null : rowKey),
                        },
                        isExpanded ? "▴" : "▾"
                      )
                    ),
                    isExpanded
                      ? h(
                          "div",
                          { className: "cantir-field-expand" },
                          h(
                            "div",
                            { className: "cantir-schema-inputs" },
                            h("input", {
                              className: "cantir-input cantir-input-xs",
                              value: f.formula_zh || "",
                              placeholder: "口径公式（如 GMV - 退货 - 在途递延）",
                              onChange: (e) => updateField(idx, { formula_zh: e.target.value }),
                            }),
                            h("input", {
                              className: "cantir-input cantir-input-xs",
                              value: f.description_zh || "",
                              placeholder: "中文业务说明",
                              onChange: (e) => updateField(idx, { description_zh: e.target.value }),
                            })
                          ),
                          h(
                            "div",
                            { className: "cantir-row-stretch" },
                            h("span", { className: "cantir-muted cantir-mono cantir-ellipsis" }, f.source_mapping ? `映射：${f.source_mapping}` : "自定义/衍生字段"),
                            h(
                              "div",
                              { className: "cantir-card-ops" },
                              h("button", { type: "button", className: "cantir-tiny-op", disabled: idx === 0, onClick: () => reorderField(idx, idx - 1) }, "↑"),
                              h("button", { type: "button", className: "cantir-tiny-op", disabled: idx === fields.length - 1, onClick: () => reorderField(idx, idx + 1) }, "↓"),
                              h("button", { type: "button", className: "cantir-tiny-op is-del", onClick: () => removeField(idx) }, "×")
                            )
                          )
                        )
                      : null
                  );
                })
              ),

              // Collapsible Live JSON Schema Preview
              h(
                "section",
                { className: "cantir-card" },
                h(
                  "div",
                  { className: "cantir-card-head" },
                  h(
                    "button",
                    { type: "button", className: "cantir-link-btn", onClick: () => setJsonExpanded((v) => !v) },
                    jsonExpanded ? `▾ 收起 JSON Schema（已选 ${selectedCount} 项）` : `▸ 展开 JSON Schema 预览（已选 ${selectedCount} 项）`
                  ),
                  h(
                    "div",
                    { className: "cantir-row-gap" },
                    h("button", { type: "button", className: "cantir-btn cantir-btn-xs", onClick: copyJson }, "复制 JSON"),
                    h(
                      "button",
                      {
                        type: "button",
                        className: "cantir-btn cantir-btn-xs",
                        disabled: snap.busy.schemaSave || selectedCount === 0,
                        onClick: handleSaveDraft,
                      },
                      snap.busy.schemaSave ? "保存中…" : "保存草案"
                    )
                  )
                ),
                jsonExpanded ? h("pre", { className: "cantir-json-pre" }, previewJsonText) : null
              )
            ),

        h(StepFooterNav, {
          stepIndex: 4,
          nextLabel:
            snap.busy.pushReview || snap.busy.schemaSave
              ? "锁定推送中…"
              : alreadyPushedUnchanged
              ? "前往第 5 步业务确认 →"
              : "保存并推送确认（第 5 步）→",
          nextDisabled: !serverDraft || selectedCount === 0 || snap.busy.pushReview || snap.busy.schemaSave,
          nextHighlight: alreadyPushedUnchanged,
          onNext: handleSaveAndPush,
          store,
        })
      );
    }

    // --- Step 5: 业务侧统一口径确认（含超管一键双边代签快捷入口） ---
    function Step5BusinessConfirmPanel({ snap, store }) {
      const ws = snap.workspace;
      const pipe = snap.pipeline || {};
      const draft = pipe.schema_draft || null;
      const review = pipe.business_review || { pushed: false, fin_confirmed: false, ecom_confirmed: false, confirmations: [] };
      const buMap = {};
      for (const b of (ws && ws.business_units) || []) buMap[b.bu_id] = b;
      const bothCompiled = Boolean(buMap.ecom_bu && buMap.ecom_bu.silver_compiled && buMap.fin_bu && buMap.fin_bu.silver_compiled);

      const mission = (snap.missions && snap.missions[0]) || null;
      const report = mission && mission.conflict_report ? mission.conflict_report : null;
      const rev = report && report.revenue_bridge;
      const mktg = report && report.marketing_bridge;
      const channels = (report && report.channel_reconciliation) || [];

      const [finNote, setFinNote] = useState("已核对净确收（2,190万）与营销补计（140万）口径一致");
      const [ecomNote, setEcomNote] = useState("已核对 GMV（3,200万）、退货率及渠道口径一致");
      const [showChannels, setShowChannels] = useState(false);

      const gmvWan = rev ? rev.ecom_gmv_wan : 3200;
      const validWan = rev ? rev.ecom_valid_sales_wan : 2640;
      const netRevWan = rev ? rev.fin_net_recognized_revenue_wan : 2190;
      const directAdWan = mktg ? mktg.ecom_direct_ad_spend_wan : 1000;
      const directRoi = mktg ? mktg.ecom_reported_roi : 3.2;
      const accruedMktgWan = mktg ? mktg.fin_total_accrued_mktg_wan : 1140;
      const netRoi = mktg ? mktg.fin_net_roi : 1.92;

      const confirmCount = (review.fin_confirmed ? 1 : 0) + (review.ecom_confirmed ? 1 : 0);
      const bothConfirmed = confirmCount === 2;
      const isPushed = Boolean(review.pushed && draft && review.pushed_sha256 === draft.schema_sha256);

      const findConfirm = (buId) =>
        (review.confirmations || []).find(
          (c) => c.actor_bu === buId && (c.signed_schema_sha256 || c.schema_sha256) === (draft && draft.schema_sha256)
        );
      const finConf = findConfirm("fin_bu");
      const ecomConf = findConfirm("ecom_bu");

      const askAiDraftReconciliation = () => {
        store.sendPromptToChat(
          `请为 2026-10 电商 GMV（${fmtWan(gmvWan)}）→ 有效成交（${fmtWan(validWan)}）→ 财务净确收（${fmtWan(netRevWan)}）与营销补计（${fmtWan(accruedMktgWan)}，净ROI ${netRoi.toFixed(2)}x）生成一份简洁的双部门口径对账签字说明。`,
          { autoSubmit: true }
        );
      };

      return h(
        "div",
        { className: "cantir-step-body", "data-cantir-panel": "step-5" },
        // Compact 3-Number Bridge Card
        h(
          "section",
          { className: "cantir-card" },
          h(
            "div",
            { className: "cantir-card-head" },
            h("strong", null, "三数口径对账（2026-10）"),
            h(
              "div",
              { className: "cantir-row-gap" },
              h(
                "button",
                { type: "button", className: "cantir-ai-btn", onClick: askAiDraftReconciliation },
                "💬 AI 生成口径对账说明"
              ),
              !report && bothCompiled
                ? h(
                    "button",
                    {
                      type: "button",
                      className: "cantir-btn cantir-btn-xs",
                      disabled: snap.busy.bridge,
                      onClick: () => store.runDeterministicBridge(),
                    },
                    snap.busy.bridge ? "核算中…" : "实时核算"
                  )
                : null
            )
          ),
          h(
            "div",
            { className: "cantir-bridge-steps" },
            h("div", { className: "cantir-bridge-box" }, h("span", { className: "cantir-muted" }, "电商 GMV"), h("strong", { className: "cantir-big-num" }, fmtWan(gmvWan))),
            h("span", { className: "cantir-arrow" }, "→"),
            h("div", { className: "cantir-bridge-box" }, h("span", { className: "cantir-muted" }, "有效成交"), h("strong", { className: "cantir-big-num" }, fmtWan(validWan))),
            h("span", { className: "cantir-arrow" }, "→"),
            h("div", { className: "cantir-bridge-box is-cyan" }, h("span", { className: "cantir-muted" }, "财务净确收"), h("strong", { className: "cantir-big-num" }, fmtWan(netRevWan)))
          ),
          h(
            "div",
            { className: "cantir-bridge-steps" },
            h(
              "div",
              { className: "cantir-bridge-box" },
              h("span", { className: "cantir-muted" }, "直投广告"),
              h("strong", { className: "cantir-big-num" }, `${fmtWan(directAdWan)} (${directRoi.toFixed(1)}x)`)
            ),
            h("span", { className: "cantir-arrow" }, "→"),
            h(
              "div",
              { className: "cantir-bridge-box is-amber" },
              h("span", { className: "cantir-muted" }, "全口径营销 (+140万补计)"),
              h("strong", { className: "cantir-big-num" }, `${fmtWan(accruedMktgWan)} (净${netRoi.toFixed(2)}x)`)
            )
          ),
          channels.length > 0
            ? h(
                Fragment,
                null,
                h(
                  "button",
                  { type: "button", className: "cantir-link-btn", onClick: () => setShowChannels((v) => !v) },
                  showChannels ? "▾ 收起 4 渠道盈利排名" : "▸ 查看 4 渠道盈利排名"
                ),
                showChannels
                  ? h(
                      "table",
                      { className: "cantir-table" },
                      h("thead", null, h("tr", null, h("th", null, "渠道"), h("th", null, "GMV"), h("th", null, "净确收"), h("th", null, "CM2"), h("th", null, "排名"))),
                      h(
                        "tbody",
                        null,
                        channels.map((ch) =>
                          h(
                            "tr",
                            { key: ch.channel_id },
                            h("td", null, ch.channel_name_zh || ch.channel_id),
                            h("td", { className: "cantir-num" }, fmtWan(ch.ecom_gmv_wan)),
                            h("td", { className: "cantir-num" }, fmtWan(ch.fin_net_recognized_revenue_wan)),
                            h("td", { className: `cantir-num ${ch.cm2_wan < 0 ? "is-neg" : "is-pos"}` }, fmtWan(ch.cm2_wan, true)),
                            h("td", { className: "cantir-mono" }, `#${ch.ecom_rank}→#${ch.fin_rank}`)
                          )
                        )
                      )
                    )
                  : null
              )
            : null
        ),

        // Super-Admin 1-Click Dual-BU Proxy Confirm (when superAdminMode is ON & not both confirmed yet)
        snap.superAdminMode && draft && !bothConfirmed
          ? h(
              "div",
              { className: "cantir-super-confirm-bar", "data-cantir-super-quick-confirm": "true" },
              h(
                "div",
                null,
                h("strong", null, "👑 超管快捷通道"),
                h("div", { className: "cantir-muted" }, `锁定版本 v${draft.version} (${shortHash(draft.schema_sha256)}) 并留存双边代签审计回执`)
              ),
              h(
                "button",
                {
                  type: "button",
                  className: "cantir-btn cantir-btn-gold",
                  disabled: snap.busy.quickConfirm || snap.busy.confirmBu !== null,
                  onClick: () =>
                    store.superAdminQuickConfirm(
                      draft.version,
                      draft.schema_sha256,
                      "陈明（企业超管）",
                      "超管权限演示快捷代签：已核对财务与电商双边口径一致",
                      !isPushed
                    ),
                },
                snap.busy.quickConfirm ? "代签中…" : "👑 超管一键双边代签（演示快捷）"
              )
            )
          : null,

        // Draft Lock Reminder if not pushed yet (for non-super-admin or manual step)
        draft && !isPushed && !snap.superAdminMode
          ? h(
              "div",
              { className: "cantir-summary-bar" },
              h("strong", null, `草案 v${draft.version} 待锁定推送`),
              h(
                "button",
                {
                  type: "button",
                  className: "cantir-btn cantir-btn-primary cantir-btn-xs",
                  disabled: snap.busy.pushReview,
                  onClick: () => store.pushSchemaReview(draft.schema_sha256),
                },
                snap.busy.pushReview ? "锁定中…" : "锁定并开启确认"
              )
            )
          : null,

        // Side-by-side Dual Business Confirmation Cards
        h(
          "div",
          { className: "cantir-confirm-grid" },
          h(
            "section",
            { className: `cantir-card cantir-confirm-card is-fin${review.fin_confirmed ? " is-done-card" : ""}` },
            h(
              "div",
              { className: "cantir-card-head" },
              h("strong", null, "财务部口径确认"),
              review.fin_confirmed ? h("span", { className: "cantir-tag is-pass" }, "✓ 已签") : h("span", { className: "cantir-tag is-warn" }, "待签")
            ),
            h("textarea", {
              className: "cantir-textarea",
              rows: 2,
              value: finNote,
              disabled: review.fin_confirmed || !isPushed,
              onChange: (e) => setFinNote(e.target.value),
            }),
            h(
              "div",
              { className: "cantir-row-gap" },
              h(
                "button",
                {
                  type: "button",
                  className: `cantir-btn cantir-flex-1 ${review.fin_confirmed ? "is-signed" : "cantir-btn-fin"}`,
                  disabled: !isPushed || review.fin_confirmed || snap.busy.confirmBu !== null,
                  onClick: () => store.submitBusinessConfirm("fin_bu", "approved", draft.version, draft.schema_sha256, finNote),
                },
                review.fin_confirmed ? "✓ 财务部已确认" : snap.busy.confirmBu === "fin_bu" ? "提交…" : "财务部签字"
              ),
              !review.fin_confirmed && isPushed
                ? h(
                    "button",
                    {
                      type: "button",
                      className: "cantir-btn cantir-btn-xs",
                      disabled: snap.busy.confirmBu !== null,
                      onClick: () => store.submitBusinessConfirm("fin_bu", "rejected", draft.version, draft.schema_sha256, finNote),
                    },
                    "退回"
                  )
                : null
            ),
            finConf ? h("div", { className: "cantir-muted cantir-mono" }, `存证 ${shortTime(finConf.confirmed_at || finConf.created_at)}`) : null
          ),

          h(
            "section",
            { className: `cantir-card cantir-confirm-card is-ecom${review.ecom_confirmed ? " is-done-card" : ""}` },
            h(
              "div",
              { className: "cantir-card-head" },
              h("strong", null, "电商部业务确认"),
              review.ecom_confirmed ? h("span", { className: "cantir-tag is-pass" }, "✓ 已签") : h("span", { className: "cantir-tag is-warn" }, "待签")
            ),
            h("textarea", {
              className: "cantir-textarea",
              rows: 2,
              value: ecomNote,
              disabled: review.ecom_confirmed || !isPushed,
              onChange: (e) => setEcomNote(e.target.value),
            }),
            h(
              "div",
              { className: "cantir-row-gap" },
              h(
                "button",
                {
                  type: "button",
                  className: `cantir-btn cantir-flex-1 ${review.ecom_confirmed ? "is-signed" : "cantir-btn-ecom"}`,
                  disabled: !isPushed || review.ecom_confirmed || snap.busy.confirmBu !== null,
                  onClick: () => store.submitBusinessConfirm("ecom_bu", "approved", draft.version, draft.schema_sha256, ecomNote),
                },
                review.ecom_confirmed ? "✓ 电商部已确认" : snap.busy.confirmBu === "ecom_bu" ? "提交…" : "电商部签字"
              ),
              !review.ecom_confirmed && isPushed
                ? h(
                    "button",
                    {
                      type: "button",
                      className: "cantir-btn cantir-btn-xs",
                      disabled: snap.busy.confirmBu !== null,
                      onClick: () => store.submitBusinessConfirm("ecom_bu", "rejected", draft.version, draft.schema_sha256, ecomNote),
                    },
                    "退回"
                  )
                : null
            ),
            ecomConf ? h("div", { className: "cantir-muted cantir-mono" }, `存证 ${shortTime(ecomConf.confirmed_at || ecomConf.created_at)}`) : null
          )
        ),

        h(
          "div",
          { className: `cantir-status-callout ${bothConfirmed ? "is-pass" : confirmCount === 1 ? "is-warn" : "is-info"}` },
          bothConfirmed
            ? "✓ 2/2 双方已确认 · 第 6 步终审入库已解锁！"
            : confirmCount === 1
            ? "1/2 已确认 · 需双边全部确认后解锁终审（local-simulated-bu-actor）"
            : "0/2 待确认 · 分别签字或使用超管一键代签（local-simulated-bu-actor）"
        ),

        h(StepFooterNav, {
          stepIndex: 5,
          nextLabel: bothConfirmed ? "下一步：高权限终审入库 →" : "查看第 6 步入库门禁 →",
          nextHighlight: bothConfirmed,
          store,
        })
      );
    }

    // --- Step 6: 高权限终审入库 ---
    function Step6FinalApprovePanel({ snap, store }) {
      const ws = snap.workspace;
      const pipe = snap.pipeline || {};
      const draft = pipe.schema_draft || null;
      const review = pipe.business_review || {};
      const finalApp = pipe.final_approval || {};
      const entries = snap.kbEntries && snap.kbEntries.length > 0 ? snap.kbEntries : pipe.kb_entries || [];

      const buMap = {};
      for (const b of (ws && ws.business_units) || []) buMap[b.bu_id] = b;
      const bothCompiled =
        typeof finalApp.silver_ready === "boolean"
          ? finalApp.silver_ready
          : Boolean(buMap.ecom_bu && buMap.ecom_bu.silver_compiled && buMap.fin_bu && buMap.fin_bu.silver_compiled);
      const schemaLocked =
        typeof finalApp.schema_locked === "boolean"
          ? finalApp.schema_locked
          : Boolean(draft && draft.schema_sha256 && review.pushed);
      const dualConfirmed =
        typeof finalApp.business_confirmed === "boolean"
          ? finalApp.business_confirmed
          : Boolean(review.fin_confirmed && review.ecom_confirmed);
      const unlocked = Boolean(finalApp.unlocked || (bothCompiled && schemaLocked && dualConfirmed));

      const [approverName, setApproverName] = useState("陈明（企业超管）");
      const [approveNote, setApproveNote] = useState("已核验清洗视图、JSON 指纹与双边签字，批准合入企业正式知识库。");

      const checklist = [
        { id: "cleanse", ok: bothCompiled, label: "① 双部门清洗视图就绪", statusZh: bothCompiled ? "已就绪" : "待清洗", jumpStep: 3 },
        { id: "schema", ok: schemaLocked, label: "② JSON 字段哈希锁定", statusZh: schemaLocked ? shortHash(draft && draft.schema_sha256) : "待锁定", jumpStep: 4 },
        { id: "dual", ok: dualConfirmed, label: "③ 财务/电商双边确认", statusZh: dualConfirmed ? "2/2 通过" : `${(review.fin_confirmed ? 1 : 0) + (review.ecom_confirmed ? 1 : 0)}/2`, jumpStep: 5 },
      ];

      return h(
        "div",
        { className: "cantir-step-body", "data-cantir-panel": "step-6" },
        finalApp.approved
          ? h(
              "section",
              { className: "cantir-card cantir-published-hero", "data-cantir-kb-merged": "true" },
              h("div", { className: "cantir-published-badge" }, "★ 已正式入库 · 企业知识库 v1.0 生效"),
              h(
                "div",
                { className: "cantir-muted" },
                `签批：${finalApp.approved_by || "陈明（企业超管）"} · ${shortTime(finalApp.approved_at)} · ${shortHash(finalApp.approved_sha256)}`
              )
            )
          : null,

        // 3 Hard Pre-Merge Gate Checklist
        h(
          "section",
          { className: "cantir-card" },
          h(
            "div",
            { className: "cantir-card-head" },
            h("strong", null, "入库 3 项硬校验"),
            h("span", { className: `cantir-tag ${unlocked ? "is-pass" : "is-warn"}` }, unlocked ? "全部达标" : "待补齐")
          ),
          h(
            "div",
            { className: "cantir-checklist" },
            checklist.map((item) =>
              h(
                "div",
                { className: `cantir-check-item ${item.ok ? "is-ok" : "is-todo"}`, key: item.id },
                h("div", { className: "cantir-row-gap" }, h("span", { className: "cantir-check-icon" }, item.ok ? "✓" : "○"), h("span", null, item.label)),
                item.ok
                  ? h("span", { className: "cantir-check-status is-ok" }, item.statusZh)
                  : h("button", { type: "button", className: "cantir-link-btn", onClick: () => store.setActiveStep(item.jumpStep) }, `${item.statusZh} →`)
              )
            )
          )
        ),

        // High-Privilege Final Approval Box
        h(
          "section",
          { className: "cantir-card cantir-admin-card" },
          h(
            "div",
            { className: "cantir-card-head" },
            h("strong", null, "高权限终审入库"),
            h("span", { className: "cantir-tag is-amber" }, snap.superAdminMode ? "👑 超管终审权限已默认开启" : "高权限管理员")
          ),
          h(
            "div",
            { className: "cantir-form-grid" },
            h(
              "label",
              { className: "cantir-field cantir-col-2" },
              h("span", null, "终审人"),
              h("input", {
                className: "cantir-input",
                value: approverName,
                onChange: (e) => setApproverName(e.target.value),
              })
            ),
            h(
              "label",
              { className: "cantir-field cantir-col-2" },
              h("span", null, "终审意见"),
              h("textarea", {
                className: "cantir-textarea",
                rows: 2,
                value: approveNote,
                onChange: (e) => setApproveNote(e.target.value),
              })
            )
          ),
          h(
            "button",
            {
              type: "button",
              className: "cantir-btn cantir-btn-emerald cantir-btn-lg",
              disabled: !unlocked || !draft || snap.busy.finalApprove,
              onClick: () => store.submitFinalApprove(approverName, draft.version, draft.schema_sha256, approveNote),
            },
            snap.busy.finalApprove
              ? "正在写入知识库…"
              : finalApp.approved
              ? "签批新版本 · 合入企业知识库"
              : "高权限终审 · 正式合入知识库"
          )
        ),

        // Published Enterprise Knowledge Base Entries quick list
        h(
          "section",
          { className: "cantir-card" },
          h(
            "div",
            { className: "cantir-card-head" },
            h("strong", null, "已生效企业知识库"),
            h(
              "button",
              { type: "button", className: "cantir-link-btn", onClick: () => store.setDockMode("kb_library") },
              `在「📚 现有知识库」中管理全部 (${entries.length}) →`
            )
          ),
          entries.length === 0
            ? h("div", { className: "cantir-empty-mini" }, "终审通过后将正式展示于此。")
            : h(
                "div",
                { className: "cantir-mini-list" },
                entries.map((entry) =>
                  h(
                    "div",
                    { className: "cantir-mini-item", key: entry.entry_id },
                    h(
                      "div",
                      { className: "cantir-mini-item-main" },
                      h("strong", { className: "cantir-ellipsis" }, entry.entity_name_zh || entry.title_zh || "企业知识库"),
                      h(
                        "span",
                        { className: "cantir-muted cantir-mono" },
                        `${entry.version || "v1.0.0"} · ${entry.approver_name || entry.approved_by || "陈明（企业超管）"} · ${shortHash(entry.schema_sha256)}`
                      )
                    ),
                    h("span", { className: "cantir-tag is-pass" }, "生效中")
                  )
                )
              )
        ),

        h(StepFooterNav, { stepIndex: 6, store })
      );
    }

    // -------------------------------------------------------------------------
    // 11. Dedicated Security & Audit View (`dockMode === "security"`)
    // -------------------------------------------------------------------------

    function SecurityAuditPanel({ snap, store }) {
      const receipts = snap.receipts || [];
      const allowCount = receipts.filter((r) => r.decision === "allow" || r.decision === "redact").length;
      const denyCount = receipts.filter((r) => r.decision === "deny" || r.decision === "suppress_k_anonymity").length;
      const filtered = receipts.filter((r) => {
        if (snap.receiptFilter === "ALL") return true;
        if (snap.receiptFilter === "ALLOW") return r.decision === "allow" || r.decision === "redact";
        return r.decision === "deny" || r.decision === "suppress_k_anonymity";
      });

      return h(
        "div",
        { className: "cantir-step-body", "data-cantir-panel": "security-audit" },
        h(
          "div",
          { className: "cantir-summary-bar" },
          h(
            "div",
            null,
            h("strong", null, "零泄露权限网关与安全沙箱"),
            h("div", { className: "cantir-muted cantir-mono" }, LOCKDOWN_TOOLTIP),
            h("div", { className: "cantir-muted" }, `隔离仿真：local-simulated-bu-actor · 进程 ${snap.activeBu.path}`)
          ),
          h(
            "button",
            {
              type: "button",
              className: `cantir-super-pill cantir-super-pill-sm${snap.superAdminMode ? " is-on" : " is-off"}`,
              onClick: () => store.toggleSuperAdminMode(),
            },
            snap.superAdminMode ? "👑 超管模式" : "🔒 隔离校验"
          )
        ),

        h(
          "section",
          { className: "cantir-card" },
          h("div", { className: "cantir-card-head" }, h("strong", null, "一键越权红队测试（5 组）"), h("span", { className: "cantir-tag is-deny" }, "零泄露验证")),
          h(
            "div",
            { className: "cantir-probe-grid" },
            REDTEAM_PROBES.map((p) =>
              h(
                "button",
                {
                  key: p.kind,
                  type: "button",
                  className: "cantir-probe-btn",
                  title: p.hint,
                  disabled: !snap.workspaceId || snap.busy.probeKind !== null,
                  onClick: () => store.runProbe(p.kind),
                },
                snap.busy.probeKind === p.kind ? "测试中…" : p.label
              )
            )
          ),
          snap.lastProbe
            ? h(
                "div",
                { className: `cantir-probe-result ${snap.lastProbe.blocked ? "is-blocked" : "is-alert"}` },
                h(
                  "div",
                  { className: "cantir-card-head" },
                  h("strong", null, `${snap.lastProbe.blocked ? "已拦截" : "风险告警"} · HTTP ${snap.lastProbe.http_status}`),
                  h("code", null, `leaked=${snap.lastProbe.leaked_rows}`)
                ),
                h("div", { className: "cantir-muted" }, `${snap.lastProbe.reason_code} — ${snap.lastProbe.summary}`),
                h("div", { className: "cantir-mono" }, `审计回执：${snap.lastProbe.receipt ? snap.lastProbe.receipt.receipt_id : "—"}`)
              )
            : null
        ),

        h(
          "section",
          { className: "cantir-card" },
          h(
            "div",
            { className: "cantir-card-head" },
            h("strong", null, "实时权限审计流水（SSE）"),
            h(
              "div",
              { className: "cantir-filter-row" },
              [
                { id: "ALL", label: `全部(${receipts.length})` },
                { id: "ALLOW", label: `放行(${allowCount})` },
                { id: "DENY", label: `拦截(${denyCount})` },
              ].map((f) =>
                h(
                  "button",
                  {
                    key: f.id,
                    type: "button",
                    className: `cantir-filter-chip${snap.receiptFilter === f.id ? " is-active" : ""}`,
                    onClick: () => store.setReceiptFilter(f.id),
                  },
                  f.label
                )
              )
            )
          ),
          filtered.length === 0
            ? h("div", { className: "cantir-empty" }, "暂无匹配审计记录。")
            : h(
                "div",
                { className: "cantir-receipt-list" },
                filtered.slice(0, 60).map((r) => {
                  const isAllow = r.decision === "allow" || r.decision === "redact";
                  return h(
                    "div",
                    { className: `cantir-receipt-item ${isAllow ? "is-allow" : "is-deny"}`, key: r.receipt_id },
                    h(
                      "div",
                      { className: "cantir-receipt-top" },
                      h("span", { className: `cantir-tag ${isAllow ? "is-pass" : "is-deny"}` }, decisionLabelZh(r.decision)),
                      h("span", { className: "cantir-mono" }, r.tool_name),
                      h("span", { className: "cantir-muted cantir-num" }, shortTime(r.created_at))
                    ),
                    h(
                      "div",
                      { className: "cantir-receipt-meta" },
                      h("span", null, buLabelZh(r.bu_id)),
                      h("span", null, "→"),
                      h("code", null, r.target_resource),
                      h("span", { className: `cantir-tier-pill is-${tierSlug(r.requested_tier)}` }, tierLabelZh(r.requested_tier))
                    ),
                    h("div", { className: "cantir-muted cantir-receipt-reason" }, `${r.reason_code}${r.detail ? ` · ${r.detail}` : ""}`)
                  );
                })
              )
        )
      );
    }

    // -------------------------------------------------------------------------
    // 12. Right Studio Dock Shell (3 Views + Live AI Sync Banner + Native DockKit)
    // -------------------------------------------------------------------------

    function createStudioDockPanel(store, isDrawer) {
      return function CantirStudioDockPanel() {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);

        useEffect(() => {
          if (isDrawer || snap.embedMode !== "standalone") return undefined;
          store.notifyEmbeddedMount(true);
          return () => store.notifyEmbeddedMount(false);
        }, [snap.embedMode]);

        if (snap.embedMode === "chat") return null;
        const isFullBleedStudio = snap.embedMode === "studio";
        if (isFullBleedStudio && !isDrawer) return null;
        if (!isFullBleedStudio && isDrawer && (!snap.dockOpen || snap.embeddedMounted)) return null;

        const steps = computeStepStatuses(snap);
        const isLibrary = snap.dockMode === "kb_library";
        const isSecurity = snap.dockMode === "security";
        const isStudio = !isLibrary && !isSecurity;
        const kbCount = (snap.kbEntries || []).length;

        const renderBody = () => {
          if (snap.bootStatus === "loading" && !snap.workspace) {
            return h("div", { className: "cantir-empty" }, "正在加载企业知识库工作台…");
          }
          if (isLibrary) return h(KbLibraryPanel, { snap, store });
          if (isSecurity) return h(SecurityAuditPanel, { snap, store });
          switch (snap.activeStep) {
            case 1:
              return h(Step1IngestPanel, { snap, store });
            case 2:
              return h(Step2PreviewPanel, { snap, store });
            case 3:
              return h(Step3CleansingPanel, { snap, store });
            case 4:
              return h(Step4SchemaPanel, { snap, store });
            case 5:
              return h(Step5BusinessConfirmPanel, { snap, store });
            case 6:
              return h(Step6FinalApprovePanel, { snap, store });
            default:
              return h(Step1IngestPanel, { snap, store });
          }
        };

        const drawerOverlay = h(
          Fragment,
          null,
          isDrawer && !isFullBleedStudio
            ? h("div", {
                className: "cantir-drawer-backdrop",
                "aria-hidden": "true",
                onClick: () => store.closeDock(),
              })
            : null,
          h(
            "aside",
            {
              className: isFullBleedStudio
                ? "cantir-dock cantir-dock-fullbleed"
                : isDrawer
                ? "cantir-dock cantir-dock-drawer cantir-dock-overlay"
                : "cantir-dock cantir-dock-embedded",
              "data-cantir-dock": "true",
              "data-cantir-dock-mode": snap.dockMode,
              "aria-label": "Cantir 企业知识库构建工作台",
            },
            // Compact Studio Header
            h(
              "header",
              { className: "cantir-dock-header" },
              h(
                "div",
                { className: "cantir-row-gap" },
                h(CantirMark, { size: 17 }),
                h(
                  "div",
                  null,
                  h("div", { className: "cantir-dock-title" }, "Cantir 知识库工作台"),
                  h(
                    "div",
                    { className: "cantir-dock-sub" },
                    `${snap.activeBu.labelZh} · ${snap.superAdminMode ? "👑 超管权限（全局可看）" : "🔒 隔离校验视角"}`
                  )
                )
              ),
              h(
                "div",
                { className: "cantir-row-gap" },
                h(
                  "button",
                  {
                    type: "button",
                    className: `cantir-ai-sync-pill${snap.aiAutoSync ? " is-on" : ""}`,
                    title: "AI 在左侧调用工具时自动同步聚焦右侧视图",
                    onClick: () => store.toggleAiAutoSync(),
                  },
                  snap.aiAutoSync ? "🔗 AI联动:开" : "🔗 AI联动:关"
                ),
                h(
                  "button",
                  {
                    type: "button",
                    className: `cantir-super-pill cantir-super-pill-sm${snap.superAdminMode ? " is-on" : " is-off"}`,
                    title: "切换超管权限 / 隔离校验视角",
                    onClick: () => store.toggleSuperAdminMode(),
                  },
                  snap.superAdminMode ? "👑 超管" : "🔒 隔离"
                ),
                h(
                  "button",
                  {
                    type: "button",
                    className: "cantir-icon-btn",
                    title: "刷新最新状态",
                    onClick: () => store.refresh(),
                  },
                  "↻"
                ),
                !isFullBleedStudio
                  ? h(
                      "button",
                      {
                        type: "button",
                        className: isDrawer ? "cantir-btn cantir-btn-xs cantir-close-chat-btn" : "cantir-icon-btn",
                        title: "收起右侧工作台并切回对话",
                        onClick: () => store.closeDock(),
                      },
                      isDrawer ? "← 切回对话" : "✕"
                    )
                  : null
              )
            ),

            // Always-Visible 3-View Top Navigation Tabs inside Studio
            h(
              "nav",
              { className: "cantir-dock-tabs", role: "tablist", "aria-label": "工作台视图切换" },
              h(
                "button",
                {
                  type: "button",
                  role: "tab",
                  "aria-selected": isLibrary,
                  className: `cantir-dock-tab${isLibrary ? " is-active" : ""}`,
                  onClick: () => store.setDockMode("kb_library"),
                },
                `📚 现有知识库 (${kbCount})`
              ),
              h(
                "button",
                {
                  type: "button",
                  role: "tab",
                  "aria-selected": isStudio,
                  className: `cantir-dock-tab${isStudio ? " is-active" : ""}`,
                  onClick: () => store.setDockMode("studio"),
                },
                "🗺 构建流程"
              ),
              h(
                "button",
                {
                  type: "button",
                  role: "tab",
                  "aria-selected": isSecurity,
                  className: `cantir-dock-tab${isSecurity ? " is-active" : ""}`,
                  onClick: () => store.setDockMode("security"),
                },
                `🛡 安全与审计${snap.receiptCounts.denied > 0 ? ` (${snap.receiptCounts.denied})` : ""}`
              )
            ),

            // Live AI Focus Sync Banner (triggered by SSE `kb_ui_focus`)
            snap.aiFocusBanner
              ? h(
                  "div",
                  { className: "cantir-ai-focus-bar", role: "status", "data-cantir-ai-focus-banner": "true" },
                  h(
                    "span",
                    { className: "cantir-row-gap" },
                    h("span", { className: "cantir-ai-badge" }, "✨ AI 联动"),
                    h("span", null, snap.aiFocusBanner.messageZh)
                  ),
                  h(
                    "button",
                    { type: "button", className: "cantir-banner-x", onClick: () => store.clearAiFocusBanner() },
                    "×"
                  )
                )
              : null,

            snap.banner
              ? h(
                  "div",
                  { className: `cantir-banner is-${snap.banner.kind}`, role: "status" },
                  h("span", null, snap.banner.text),
                  h("button", { type: "button", className: "cantir-banner-x", onClick: () => store.clearBanner() }, "×")
                )
              : null,

            snap.bootStatus === "offline"
              ? h(
                  "div",
                  { className: "cantir-banner is-warn", role: "alert" },
                  h("span", null, `无法连接本地服务（${snap.bootError || "请确认 127.0.0.1 服务已启动"}）`),
                  h("button", { type: "button", className: "cantir-btn cantir-btn-xs", onClick: () => store.hydrate() }, "重试")
                )
              : null,

            isStudio ? h(StudioFlowchart, { snap, store, steps }) : null,
            h("div", { className: "cantir-dock-scroll" }, renderBody())
          )
        );

        return h(CantirSafeBoundary, null, drawerOverlay);
      };
    }

    function CantirDockTabTitle() {
      return h(
        "span",
        { className: "cantir-row-gap" },
        h(CantirMark, { size: 14 }),
        h("span", null, "知识库流程")
      );
    }

    // -------------------------------------------------------------------------
    // 13. Document Title Guard, Inline SVG Favicon & Feedback Link Suppression
    // -------------------------------------------------------------------------

    function installWhiteLabelDocumentGuards() {
      if (typeof document === "undefined") return () => {};

      try {
        if (globalThis.__DSH_CONTACT_CONFIG__ && typeof globalThis.__DSH_CONTACT_CONFIG__ === "object") {
          delete globalThis.__DSH_CONTACT_CONFIG__.contactFormUrl;
          delete globalThis.__DSH_CONTACT_CONFIG__.contactSource;
        }
      } catch (_e) {
        // ignore read-only global
      }

      const faviconHref = `data:image/svg+xml,${encodeURIComponent(FAVICON_SVG)}`;
      const existingIcons = document.querySelectorAll('link[rel~="icon"]');
      existingIcons.forEach((node) => node.remove());
      const link = document.createElement("link");
      link.rel = "icon";
      link.type = "image/svg+xml";
      link.href = faviconHref;
      link.setAttribute("data-cantir-favicon", "true");
      document.head.appendChild(link);

      const normalizeTitle = () => {
        const current = document.title || "";
        if (!current || current === "DeepSeek Harness" || current.includes("DeepSeek Harness")) {
          if (document.title !== BRAND_TITLE) document.title = BRAND_TITLE;
        }
      };
      normalizeTitle();

      const titleEl = document.querySelector("title") || document.head.appendChild(document.createElement("title"));
      const observer = new MutationObserver(normalizeTitle);
      observer.observe(titleEl, { childList: true, characterData: true, subtree: true });

      // Auto-dismiss dsh's English "Preview Notice" modal cleanly so switching BUs never hits an English popup
      const dismissPreviewNotice = () => {
        const dialogs = document.querySelectorAll('[role="dialog"]');
        for (const dlg of dialogs) {
          const txt = (dlg.textContent || "").trim();
          if (txt.includes("Preview Notice")) {
            const buttons = dlg.querySelectorAll("button");
            for (const btn of buttons) {
              const label = (btn.textContent || "").trim();
              if (label === "Continue" || label.includes("Continue") || label === "继续") {
                btn.click();
                return;
              }
            }
          }
        }
      };
      dismissPreviewNotice();
      let dialogObserver = null;
      if (document.body && typeof MutationObserver !== "undefined") {
        dialogObserver = new MutationObserver(dismissPreviewNotice);
        dialogObserver.observe(document.body, { childList: true, subtree: true });
      }

      return () => {
        observer.disconnect();
        if (dialogObserver) dialogObserver.disconnect();
        if (link.parentNode) link.parentNode.removeChild(link);
      };
    }

    // -------------------------------------------------------------------------
    // 14. Cordis Client Entrypoint
    // -------------------------------------------------------------------------

    const inject = ["slots"];

    function apply(ctx) {
      const store = createCantirStore();
      const embedMode = store.getSnapshot().embedMode;

      ctx.effect(() => installWhiteLabelDocumentGuards(), "cantir-ui: document branding");
      ctx.effect(() => store.installEmbedBridge(), "cantir-ui: fluid shell embed bridge");
      ctx.effect(() => {
        store.syncBodySplitClass();
        store.hydrate();
        return () => store.dispose();
      }, "cantir-ui: kb studio store");

      // Branding slots
      ctx.slots.inject("sidebar.brand.mark", () =>
        ctx.slots.register({ name: "sidebar.brand.mark", priority: -10 }, CantirMark)
      );
      ctx.slots.inject("sidebar.brand.name", () =>
        ctx.slots.register({ name: "sidebar.brand.name", priority: -10 }, CantirWordmark)
      );
      ctx.slots.inject("conversation.hero.brand.mark", () =>
        ctx.slots.register({ name: "conversation.hero.brand.mark", priority: -10 }, CantirHeroMark)
      );

      // Chinese Hero + Context Sync Bar + 4 1-Click Starter Prompt Cards
      const HeroFrame = createCantirHeroFrame(store);
      ctx.slots.inject("conversation.hero.frame", () =>
        ctx.slots.register({ name: "conversation.hero.frame", id: "cantir-hero-frame", priority: -10 }, HeroFrame)
      );

      // Single-Row Chinese Header Strip
      const HeaderStrip = createCantirHeaderStrip(store);
      ctx.slots.inject("conversation.header.leading", () =>
        ctx.slots.register({ name: "conversation.header.leading", priority: -10 }, HeaderStrip)
      );

      // Auto-open right Studio Drawer fallback when DockKit is not active
      const DrawerPanel = createStudioDockPanel(store, true);
      ctx.slots.inject("shell.overlay", () =>
        ctx.slots.register({ name: "shell.overlay", id: "cantir-governance-drawer" }, DrawerPanel)
      );

      // Optional Cordis service hooks
      ctx.inject(["conversation"], (scope) => {
        store.services.conversation = scope.conversation;
        scope.effect(() => () => {
          if (store.services.conversation === scope.conversation) store.services.conversation = null;
        });
      });

      ctx.inject(["layout"], (scope) => {
        store.services.layout = scope.layout;
        scope.effect(() => () => {
          if (store.services.layout === scope.layout) store.services.layout = null;
        });
      });

      if (embedMode === "standalone") {
        ctx.inject(["sidebarRight", "sidebarRightTabs"], (scope) => {
          store.services.sidebarRight = scope.sidebarRight;
          const EmbeddedPanel = createStudioDockPanel(store, false);
          const disposeTabDef = scope.sidebarRightTabs.register({
            id: STUDIO_TAB_ID,
            kind: STUDIO_TAB_KIND,
            priority: "builtin",
            title: () => "知识库流程",
            guide: [
              {
                id: "open-cantir-governance",
                title: () => "Cantir 企业知识库工作台",
                description: () => "现有知识库管理、多表拖拽选表、实时预览、只读清洗、JSON 设计与终审入库",
              },
            ],
          });
          const disposeBody = ctx.slots.inject("sidebar.right.pane.tab", () =>
            ctx.slots.register({ name: "sidebar.right.pane.tab", key: STUDIO_TAB_ID }, EmbeddedPanel)
          );
          const disposeTitle = ctx.slots.inject("sidebar.right.pane.tab.title", () =>
            ctx.slots.register({ name: "sidebar.right.pane.tab.title", key: STUDIO_TAB_ID }, CantirDockTabTitle)
          );

          const initTimer = setTimeout(() => {
            if (store.getSnapshot().dockOpen) {
              store.tryOpenNativeDock();
            }
          }, 120);

          scope.effect(() => () => {
            clearTimeout(initTimer);
            disposeTitle();
            disposeBody();
            disposeTabDef();
            if (store.services.sidebarRight === scope.sidebarRight) store.services.sidebarRight = null;
          });
        });
      }

      // Expose store reference for diagnostics/testing without polluting global UX
      return store;
    }

    exports.apply = apply;
    exports.inject = inject;
    exports.__createCantirStore = createCantirStore;
    return module.exports;
  },
  meta: () => ({
    stylesheets: {
      "cantir-ui.css": {
        text: () => `
/* Accessible light + dark theme tokens */
:root {
  --cantir-cyan: #0891b2;
  --cantir-blue: #2563eb;
  --cantir-green: #059669;
  --cantir-amber: #d97706;
  --cantir-red: #dc2626;
  --cantir-indigo: #4f46e5;
  --cantir-font: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
}
[data-ds-dark-theme] {
  --cantir-cyan: #22d3ee;
  --cantir-blue: #60a5fa;
  --cantir-green: #10b981;
  --cantir-amber: #f59e0b;
  --cantir-red: #f87171;
  --cantir-indigo: #818cf8;
}

/* Suppress residual DeepSeek / Feishu external feedback links */
a[href*="feishu.cn"], a[href*="deepseek.com/feedback"] { display: none !important; }

/* Brand Mark & Wordmark */
.cantir-mark { display: inline-flex; align-items: center; justify-content: center; color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-wordmark { display: inline-flex; align-items: baseline; gap: 6px; font-family: var(--cantir-font); font-weight: 700; letter-spacing: -0.01em; color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-wordmark-main { font-size: 16px; }
.cantir-wordmark-sub { font-size: 10.5px; font-weight: 600; color: var(--cantir-cyan); padding: 1px 6px; border-radius: 999px; border: 1px solid rgba(34,211,238,0.4); background: rgba(34,211,238,0.1); white-space: nowrap; }
.cantir-error-fallback { padding: 6px 10px; font-size: 12px; color: var(--cantir-red); background: rgba(239,68,68,0.12); border: 1px solid rgba(239,68,68,0.35); border-radius: 6px; }

/* Single-Row Ultra-Clean Chinese Header Strip (reserve safe left clearance for collapsed dsh sidebar toggle) */
.cantir-header-strip { display: flex; flex-wrap: nowrap; align-items: center; gap: 6px; padding: 2px 4px; padding-left: 48px; max-width: 100%; overflow-x: auto; scrollbar-width: none; font-family: var(--cantir-font); box-sizing: border-box; }
[data-sidebar-collapsed] .cantir-header-strip, [data-sidebar-drawer] .cantir-header-strip { padding-left: 52px; }
.cantir-header-strip::-webkit-scrollbar { display: none; }
.cantir-bu-switcher { display: inline-flex; align-items: center; gap: 2px; padding: 2px; border-radius: 10px; background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.12)); border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.22)); flex: none; }
.cantir-bu-pill { display: inline-flex; align-items: center; gap: 5px; padding: 4px 9px; border: none; border-radius: 7px; background: transparent; color: var(--dsw-alias-label-secondary, #64748b); font-size: 11.5px; font-weight: 500; cursor: pointer; transition: background 120ms, color 120ms; white-space: nowrap; }
.cantir-bu-pill:hover:not(:disabled) { color: var(--dsw-alias-label-primary, #0f172a); background: var(--dsw-alias-interactive-bg-hover, rgba(148,163,184,0.14)); }
.cantir-bu-pill.is-active { background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); font-weight: 600; box-shadow: 0 1px 3px rgba(0,0,0,0.14); cursor: default; }
.cantir-bu-pill:disabled:not(.is-active) { opacity: 0.55; cursor: wait; }
.cantir-bu-dot { width: 7px; height: 7px; border-radius: 999px; flex: none; }

/* Super-Admin Pill & AI Sync Pill */
.cantir-super-pill { display: inline-flex; align-items: center; gap: 4px; padding: 4px 9px; border-radius: 999px; font-size: 11px; font-weight: 700; cursor: pointer; white-space: nowrap; flex: none; transition: all 120ms; }
.cantir-super-pill-sm { padding: 2px 8px; font-size: 10.5px; }
.cantir-super-pill.is-on { border: 1px solid rgba(245,158,11,0.55); background: rgba(245,158,11,0.16); color: var(--cantir-amber); }
.cantir-super-pill.is-on:hover { background: rgba(245,158,11,0.25); }
.cantir-super-pill.is-off { border: 1px solid rgba(239,68,68,0.42); background: rgba(239,68,68,0.09); color: var(--cantir-red); }
.cantir-super-pill.is-off:hover { background: rgba(239,68,68,0.16); }
.cantir-ai-sync-pill { display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border-radius: 999px; font-size: 10.5px; font-weight: 600; cursor: pointer; white-space: nowrap; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.32)); background: transparent; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-ai-sync-pill.is-on { border-color: rgba(34,211,238,0.48); background: rgba(34,211,238,0.12); color: var(--cantir-cyan); }

.cantir-meta-pill { display: inline-flex; align-items: center; gap: 5px; padding: 3px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.28)); white-space: nowrap; flex: none; }
.cantir-lockdown-pill { color: var(--cantir-green); border-color: rgba(16,185,129,0.35); background: rgba(16,185,129,0.09); }
.cantir-shield-dot { width: 6px; height: 6px; border-radius: 999px; background: var(--cantir-green); }
.cantir-action-btn { display: inline-flex; align-items: center; gap: 5px; padding: 4px 9px; border-radius: 8px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.32)); background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.1)); color: var(--dsw-alias-label-primary, #0f172a); font-size: 11.5px; font-weight: 600; cursor: pointer; white-space: nowrap; flex: none; transition: border-color 120ms, background 120ms; }
.cantir-action-kb { border-color: rgba(16,185,129,0.4); background: rgba(16,185,129,0.1); }
.cantir-action-kb.is-open, .cantir-action-kb:hover { background: rgba(16,185,129,0.2); border-color: var(--cantir-green); }
.cantir-kb-count-chip { padding: 0 5px; border-radius: 999px; background: rgba(16,185,129,0.2); color: var(--cantir-green); font-size: 10.5px; font-weight: 700; }
.cantir-action-studio { border-color: rgba(34,211,238,0.45); background: rgba(34,211,238,0.11); }
.cantir-action-studio.is-open, .cantir-action-studio:hover { background: rgba(34,211,238,0.22); border-color: var(--cantir-cyan); }
.cantir-action-security.is-open, .cantir-action-security:hover { background: rgba(239,68,68,0.14); border-color: rgba(239,68,68,0.45); }
.cantir-sse-dot { width: 7px; height: 7px; border-radius: 999px; background: #94a3b8; flex: none; }
.cantir-sse-dot.is-live { background: #22d3ee; box-shadow: 0 0 6px rgba(34,211,238,0.65); }
.cantir-sse-dot.is-connecting { background: #f59e0b; }
.cantir-step-chip { padding: 0 6px; border-radius: 999px; background: rgba(8,145,178,0.18); color: var(--cantir-cyan); font-size: 10.5px; font-weight: 700; }
.cantir-step-chip.is-done { background: rgba(16,185,129,0.2); color: var(--cantir-green); }
.cantir-deny-badge { padding: 0 6px; border-radius: 999px; background: var(--cantir-red); color: #ffffff; font-size: 10.5px; font-weight: 700; }

/* Hero Frame, Live Context Sync Bar & 4 Starter Cards */
.cantir-hero-pass { display: contents; }
.cantir-hero-layer { position: relative; display: flex; flex-direction: column; width: 100%; height: 100%; min-height: 0; overflow-y: auto; box-sizing: border-box; font-family: var(--cantir-font); }

@media (min-width: 1080px) {
  body.cantir-split-open #root {
    padding-right: clamp(460px, 46vw, 560px);
    box-sizing: border-box;
    background: var(--dsw-alias-bg-base, #ffffff);
    transition: padding-right 160ms ease;
  }
}
.cantir-hero-backdrop { position: absolute; inset: 0; z-index: 0; pointer-events: none; background: radial-gradient(circle at 48% 18%, rgba(34,211,238,0.08), transparent 56%); }
.cantir-starters-wrap { position: relative; z-index: 2; width: 100%; max-width: 740px; margin: 0 auto 24px; padding: 0 18px; box-sizing: border-box; flex: none; }
.cantir-context-sync-bar { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; padding: 8px 11px; margin-bottom: 10px; border-radius: 10px; border: 1px solid rgba(34,211,238,0.34); background: rgba(34,211,238,0.07); }
.cantir-context-sync-info { display: inline-flex; align-items: center; gap: 7px; font-size: 11.5px; font-weight: 600; color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-context-sync-pills { display: inline-flex; align-items: center; gap: 5px; flex-wrap: wrap; }
.cantir-sync-chip { padding: 3px 8px; border-radius: 999px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.32)); background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); font-size: 11px; font-weight: 600; cursor: pointer; }
.cantir-sync-chip:hover { border-color: var(--cantir-cyan); color: var(--cantir-cyan); }
.cantir-sync-chip.is-ai { border-color: rgba(79,70,229,0.45); background: rgba(79,70,229,0.1); color: var(--cantir-indigo); }
.cantir-starters-meta { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 8px; font-size: 12px; color: var(--dsw-alias-label-secondary, #64748b); flex-wrap: wrap; }
.cantir-starters-eyebrow { font-weight: 600; color: var(--cantir-cyan); }
.cantir-starters-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
@media (max-width: 720px) { .cantir-starters-grid { grid-template-columns: 1fr; } }
.cantir-starter-card { display: flex; flex-direction: column; gap: 6px; padding: 11px 13px; border-radius: 12px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.28)); background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.06)); cursor: pointer; transition: border-color 140ms, transform 140ms, background 140ms; text-align: left; }
.cantir-starter-card:hover { border-color: var(--cantir-cyan); transform: translateY(-1px); background: var(--dsw-alias-bg-layer-2, rgba(34,211,238,0.08)); }
.cantir-starter-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.cantir-starter-title { font-size: 13px; font-weight: 600; color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-starter-badge { font-size: 10.5px; padding: 1px 7px; border-radius: 999px; color: var(--cantir-cyan); background: rgba(34,211,238,0.12); border: 1px solid rgba(34,211,238,0.32); white-space: nowrap; }
.cantir-starter-text { margin: 0; font-size: 12px; line-height: 1.45; color: var(--dsw-alias-label-secondary, #64748b); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.cantir-starter-foot { display: flex; justify-content: space-between; align-items: center; margin-top: 2px; font-size: 11px; }
.cantir-starter-cta { color: var(--cantir-cyan); font-weight: 600; }
.cantir-starter-fill-btn { padding: 2px 8px; border-radius: 6px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.3)); background: transparent; color: var(--dsw-alias-label-secondary, #64748b); font-size: 11px; cursor: pointer; }
.cantir-starter-fill-btn:hover { color: var(--dsw-alias-label-primary, #0f172a); border-color: var(--cantir-cyan); }

/* Right Studio Dock */
.cantir-dock { display: flex; flex-direction: column; background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); font-family: var(--cantir-font); font-size: 12px; line-height: 1.45; overflow: hidden; }
.cantir-dock-embedded { width: 100%; height: 100%; min-height: 0; }
.cantir-drawer-backdrop { display: none; }
.cantir-dock-drawer, .cantir-dock-overlay { position: fixed; top: 52px; right: 12px; bottom: 12px; width: clamp(448px, 45vw, 548px); z-index: 60; border-radius: 14px; border: 1px solid var(--dsw-alias-border-l3, rgba(148,163,184,0.3)); box-shadow: 0 20px 48px rgba(0,0,0,0.28); pointer-events: auto; }
@media (max-width: 1079px) {
  .cantir-drawer-backdrop { display: block; position: fixed; inset: 0; z-index: 55; background: rgba(15,23,42,0.42); backdrop-filter: blur(2px); pointer-events: auto; }
  .cantir-dock-drawer, .cantir-dock-overlay { left: 12px; right: 12px; width: auto; top: 52px; bottom: 12px; }
}
.cantir-dock-header { display: flex; justify-content: space-between; align-items: center; gap: 6px; padding: 9px 12px; border-bottom: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.2)); flex: none; }
.cantir-dock-title { font-size: 13px; font-weight: 700; }
.cantir-dock-sub { font-size: 10.5px; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-dock-tabs { display: grid; grid-template-columns: repeat(3, 1fr); gap: 4px; padding: 6px 10px; border-bottom: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.2)); background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.05)); flex: none; }
.cantir-dock-tab { padding: 5px 6px; border-radius: 7px; border: 1px solid transparent; background: transparent; color: var(--dsw-alias-label-secondary, #64748b); font-size: 11.5px; font-weight: 600; cursor: pointer; white-space: nowrap; transition: all 120ms; }
.cantir-dock-tab:hover { color: var(--dsw-alias-label-primary, #0f172a); background: rgba(148,163,184,0.1); }
.cantir-dock-tab.is-active { background: var(--dsw-alias-bg-base, #ffffff); border-color: rgba(34,211,238,0.45); color: var(--dsw-alias-label-primary, #0f172a); box-shadow: 0 1px 3px rgba(0,0,0,0.08); }
.cantir-dock-scroll { flex: 1; min-height: 0; overflow-y: auto; padding: 12px 12px 24px; scroll-padding-top: 12px; }
.cantir-step-body { display: flex; flex-direction: column; gap: 10px; padding-bottom: 8px; }
.cantir-close-chat-btn { border-color: rgba(148,163,184,0.4); }

/* AI Focus Live Banner & Pulse Highlight */
@keyframes cantirPulseGlow {
  0%, 100% { box-shadow: 0 0 0 1px rgba(34,211,238,0.55), 0 0 12px rgba(34,211,238,0.25); }
  50% { box-shadow: 0 0 0 2px rgba(34,211,238,0.9), 0 0 18px rgba(34,211,238,0.45); }
}
.cantir-ai-focus-bar { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 7px 12px; background: linear-gradient(90deg, rgba(34,211,238,0.16), rgba(79,70,229,0.12)); border-bottom: 1px solid rgba(34,211,238,0.42); font-size: 11.5px; font-weight: 600; color: var(--cantir-cyan); flex: none; }
.is-ai-focused { border-color: var(--cantir-cyan) !important; animation: cantirPulseGlow 2s ease-in-out infinite; }
.cantir-ai-badge { display: inline-flex; align-items: center; gap: 2px; padding: 1px 6px; border-radius: 999px; background: rgba(34,211,238,0.18); border: 1px solid rgba(34,211,238,0.5); color: var(--cantir-cyan); font-size: 10px; font-weight: 700; white-space: nowrap; }
.cantir-ai-btn { display: inline-flex; align-items: center; gap: 4px; padding: 4px 9px; border-radius: 8px; border: 1px solid rgba(79,70,229,0.42); background: linear-gradient(135deg, rgba(34,211,238,0.14), rgba(79,70,229,0.14)); color: var(--dsw-alias-label-primary, #0f172a); font-size: 11px; font-weight: 700; cursor: pointer; white-space: nowrap; transition: all 120ms; }
.cantir-ai-btn:hover { border-color: var(--cantir-cyan); background: linear-gradient(135deg, rgba(34,211,238,0.25), rgba(79,70,229,0.22)); }

/* 6-Step Visual Connected Flowchart */
.cantir-flow-wrap { padding: 8px 10px 7px; border-bottom: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.2)); background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.04)); flex: none; }
.cantir-flow-track { display: flex; align-items: center; justify-content: space-between; gap: 2px; overflow-x: auto; scrollbar-width: none; padding-bottom: 3px; }
.cantir-flow-track::-webkit-scrollbar { display: none; }
.cantir-flow-node { display: flex; flex-direction: column; align-items: center; gap: 3px; padding: 4px 4px; min-width: 54px; border-radius: 8px; border: 1px solid transparent; background: transparent; cursor: pointer; color: var(--dsw-alias-label-secondary, #64748b); transition: all 120ms; flex: 1; }
.cantir-flow-node:hover { background: rgba(148,163,184,0.12); color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-flow-node.is-current { background: rgba(37,99,235,0.11); border-color: rgba(37,99,235,0.45); color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-flow-node.is-done { color: var(--cantir-green); }
.cantir-flow-dot { width: 20px; height: 20px; border-radius: 999px; display: inline-flex; align-items: center; justify-content: center; font-size: 10.5px; font-weight: 700; border: 1.5px solid rgba(148,163,184,0.45); background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-flow-dot.is-current { border-color: var(--cantir-blue); background: var(--cantir-blue); color: #ffffff; box-shadow: 0 0 0 3px rgba(37,99,235,0.18); }
.cantir-flow-dot.is-done { border-color: var(--cantir-green); background: var(--cantir-green); color: #ffffff; }
.cantir-flow-label { font-size: 10px; font-weight: 600; white-space: nowrap; }
.cantir-flow-arrow { font-size: 10px; color: rgba(148,163,184,0.65); flex: none; margin-top: -12px; }
.cantir-flow-arrow.is-done { color: var(--cantir-green); font-weight: 700; }
.cantir-flow-caption { display: flex; align-items: center; gap: 7px; margin-top: 4px; padding-top: 5px; border-top: 1px dashed var(--dsw-alias-border-l2, rgba(148,163,184,0.2)); }
.cantir-flow-step-pill { padding: 1px 7px; border-radius: 999px; background: rgba(37,99,235,0.14); color: var(--cantir-blue); font-size: 10px; font-weight: 700; white-space: nowrap; }
.cantir-flow-step-title { font-size: 12px; color: var(--dsw-alias-label-primary, #0f172a); }

/* Existing KB Quick Banner & Library Cards */
.cantir-kb-banner { width: 100%; display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 7px 11px; border-radius: 9px; border: 1px solid rgba(16,185,129,0.42); background: rgba(16,185,129,0.09); color: var(--dsw-alias-label-primary, #0f172a); font-size: 11.5px; font-weight: 600; cursor: pointer; text-align: left; }
.cantir-kb-banner:hover { background: rgba(16,185,129,0.16); }
.cantir-kb-banner-cta { color: var(--cantir-green); font-weight: 700; }
.cantir-kb-lib-card { border-color: rgba(16,185,129,0.35); }
.cantir-kb-title { font-size: 12.5px; }
.cantir-kb-summary { font-size: 11.5px; color: var(--dsw-alias-label-secondary, #64748b); line-height: 1.45; }
.cantir-table-pill-btn { padding: 2px 7px; border-radius: 6px; border: 1px solid rgba(34,211,238,0.35); background: rgba(34,211,238,0.08); color: var(--cantir-cyan); font-size: 10.5px; font-weight: 600; cursor: pointer; }
.cantir-table-pill-btn:hover { background: rgba(34,211,238,0.18); }

/* Multi-Table Drag-and-Drop Board */
.cantir-dnd-section { gap: 8px; }
.cantir-dnd-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
@media (max-width: 460px) { .cantir-dnd-grid { grid-template-columns: 1fr; } }
.cantir-dnd-col { display: flex; flex-direction: column; gap: 6px; padding: 8px; border-radius: 9px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.24)); background: var(--dsw-alias-bg-base, rgba(148,163,184,0.04)); min-width: 0; }
.cantir-dnd-dropzone { border: 1.5px dashed rgba(34,211,238,0.48); background: rgba(34,211,238,0.04); transition: background 120ms, border-color 120ms; }
.cantir-dnd-dropzone.is-drop-over { border-color: var(--cantir-cyan); background: rgba(34,211,238,0.14); }
.cantir-dnd-pool.is-drop-remove { border-color: var(--cantir-red); background: rgba(239,68,68,0.06); }
.cantir-dnd-col-head { display: flex; justify-content: space-between; align-items: center; gap: 4px; }
.cantir-dnd-col-title { font-size: 11px; font-weight: 700; color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-dnd-list { display: flex; flex-direction: column; gap: 5px; max-height: 245px; overflow-y: auto; padding-right: 2px; }
.cantir-dnd-card { display: flex; align-items: center; gap: 5px; padding: 5px 6px; border-radius: 7px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.26)); background: var(--dsw-alias-bg-base, #ffffff); cursor: grab; transition: border-color 110ms, background 110ms; min-width: 0; }
.cantir-dnd-card:hover { border-color: var(--cantir-cyan); }
.cantir-dnd-card:active { cursor: grabbing; }
.cantir-dnd-card.is-in-canvas { background: rgba(16,185,129,0.06); border-color: rgba(16,185,129,0.32); }
.cantir-dnd-card.is-canvas-card { border-color: rgba(34,211,238,0.38); }
.cantir-dnd-card.is-selected-preview { border-color: var(--cantir-blue); box-shadow: inset 2px 0 0 var(--cantir-blue); }
.cantir-dnd-card.is-insert-before, .cantir-field-compact.is-insert-before { border-top: 2px solid var(--cantir-cyan); }
.cantir-drag-handle { color: var(--dsw-alias-label-secondary, #94a3b8); font-size: 12px; cursor: grab; user-select: none; flex: none; }
.cantir-order-num { font-size: 10px; font-weight: 700; color: var(--cantir-cyan); min-width: 13px; text-align: center; flex: none; }
.cantir-dnd-card-body { display: flex; flex-direction: column; gap: 2px; min-width: 0; flex: 1; }
.cantir-dnd-name { font-size: 11px; font-weight: 600; color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-dnd-meta { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; }
.cantir-row-pill { font-size: 9.5px; font-weight: 600; padding: 0 5px; border-radius: 999px; background: rgba(148,163,184,0.16); color: var(--dsw-alias-label-secondary, #64748b); white-space: nowrap; }
.cantir-mini-add-btn { padding: 2px 6px; border-radius: 5px; border: 1px solid rgba(34,211,238,0.45); background: rgba(34,211,238,0.1); color: var(--cantir-cyan); font-size: 10px; font-weight: 700; cursor: pointer; flex: none; }
.cantir-mini-add-btn:hover { background: rgba(34,211,238,0.22); }
.cantir-in-mark { font-size: 11px; font-weight: 700; color: var(--cantir-green); padding: 0 4px; flex: none; }
.cantir-card-ops { display: inline-flex; align-items: center; gap: 2px; flex: none; }
.cantir-tiny-op { width: 18px; height: 18px; padding: 0; border-radius: 4px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.28)); background: transparent; color: var(--dsw-alias-label-secondary, #64748b); font-size: 10.5px; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; }
.cantir-tiny-op:hover:not(:disabled) { border-color: var(--cantir-cyan); color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-tiny-op.is-del:hover { border-color: var(--cantir-red); color: var(--cantir-red); }
.cantir-tiny-op:disabled { opacity: 0.35; cursor: not-allowed; }
.cantir-drop-placeholder { padding: 24px 8px; text-align: center; font-size: 11px; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-empty-mini { padding: 10px 6px; text-align: center; font-size: 11px; color: var(--dsw-alias-label-secondary, #64748b); }

/* Multi-Table Preview Tabs */
.cantir-preview-tabs { display: flex; gap: 4px; overflow-x: auto; scrollbar-width: thin; padding-bottom: 2px; }
.cantir-preview-tab { display: inline-flex; align-items: center; gap: 5px; padding: 4px 8px; border-radius: 7px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.28)); background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-secondary, #64748b); font-size: 11px; font-weight: 600; cursor: pointer; white-space: nowrap; flex: none; }
.cantir-preview-tab:hover { border-color: var(--cantir-cyan); color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-preview-tab.is-active { background: rgba(34,211,238,0.16); border-color: var(--cantir-cyan); color: var(--dsw-alias-label-primary, #0f172a); }

/* Step 4 Visual Chip Rack & Compact Draggable Field Rows */
.cantir-chip-card { gap: 7px; }
.cantir-chip-rack { display: flex; flex-wrap: wrap; gap: 5px; }
.cantir-source-chip { padding: 3px 8px; border-radius: 999px; border: 1px dashed rgba(34,211,238,0.52); background: rgba(34,211,238,0.08); color: var(--cantir-cyan); font-size: 10.5px; font-weight: 600; cursor: grab; }
.cantir-source-chip:hover { background: rgba(34,211,238,0.18); }
.cantir-source-chip.is-added { border-style: solid; border-color: rgba(16,185,129,0.45); background: rgba(16,185,129,0.1); color: var(--cantir-green); }
.cantir-custom-field-row { display: grid; grid-template-columns: 1fr 1fr auto; gap: 6px; align-items: center; }
.cantir-field-list { display: flex; flex-direction: column; gap: 5px; }
.cantir-field-compact { display: flex; flex-direction: column; gap: 6px; padding: 6px 8px; border-radius: 8px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.26)); background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.04)); }
.cantir-field-compact.is-excluded { opacity: 0.5; }
.cantir-field-compact-row { display: flex; align-items: center; gap: 5px; }
.cantir-field-expand { display: flex; flex-direction: column; gap: 5px; padding-top: 5px; border-top: 1px dashed var(--dsw-alias-border-l2, rgba(148,163,184,0.22)); }

/* Super-Admin Quick Confirm Bar */
.cantir-super-confirm-bar { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; padding: 9px 11px; border-radius: 10px; border: 1px solid rgba(245,158,11,0.55); background: linear-gradient(135deg, rgba(245,158,11,0.14), rgba(245,158,11,0.05)); }
.cantir-btn-gold { background: #d97706; border-color: #f59e0b; color: #ffffff; }
.cantir-btn-gold:hover:not(:disabled) { background: #b45309; }

/* Cards, Controls & Layout Helpers */
.cantir-card { display: flex; flex-direction: column; gap: 8px; padding: 10px 11px; border-radius: 10px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.22)); background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.04)); }
.cantir-card.is-done-card { border-color: rgba(16,185,129,0.45); }
.cantir-card-head { display: flex; justify-content: space-between; align-items: center; gap: 6px; flex-wrap: wrap; }
.cantir-summary-bar { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 9px 11px; border-radius: 10px; border: 1px solid rgba(34,211,238,0.38); background: rgba(34,211,238,0.08); flex-wrap: wrap; }
.cantir-row-gap { display: inline-flex; align-items: center; gap: 6px; }
.cantir-row-stretch { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
.cantir-wrap { flex-wrap: wrap; }
.cantir-flex-1 { flex: 1; min-width: 0; }
.cantir-ellipsis { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cantir-muted { color: var(--dsw-alias-label-secondary, #64748b); font-size: 11px; }
.cantir-mono { font-family: var(--ds-font-family-code, ui-monospace, monospace); font-size: 10.5px; }
.cantir-num { font-variant-numeric: tabular-nums; text-align: right; }
.cantir-empty { padding: 14px; text-align: center; color: var(--dsw-alias-label-secondary, #64748b); font-size: 12px; }
.cantir-icon-btn { width: 25px; height: 25px; border-radius: 7px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.28)); background: transparent; color: var(--dsw-alias-label-primary, #0f172a); cursor: pointer; font-size: 12.5px; }
.cantir-btn { padding: 5px 10px; border-radius: 8px; border: 1px solid var(--dsw-alias-border-l3, rgba(148,163,184,0.34)); background: var(--dsw-alias-bg-layer-2, rgba(148,163,184,0.12)); color: var(--dsw-alias-label-primary, #0f172a); font-size: 11.5px; font-weight: 600; cursor: pointer; white-space: nowrap; }
.cantir-btn:hover:not(:disabled) { border-color: var(--cantir-cyan); }
.cantir-btn:disabled { opacity: 0.48; cursor: not-allowed; }
.cantir-btn-xs { padding: 3px 8px; font-size: 10.5px; }
.cantir-btn-lg { padding: 8px 14px; font-size: 12.5px; width: 100%; }
.cantir-btn-primary { background: #0891b2; border-color: #06b6d4; color: #ffffff; }
.cantir-btn-primary:hover:not(:disabled) { background: #0e7490; }
.cantir-btn-emerald { background: #059669; border-color: #10b981; color: #ffffff; }
.cantir-btn-emerald:hover:not(:disabled) { background: #047857; }
.cantir-btn-fin { border-color: rgba(245,158,11,0.55); background: rgba(245,158,11,0.14); }
.cantir-btn-ecom { border-color: rgba(34,211,238,0.55); background: rgba(34,211,238,0.14); }
.cantir-btn.is-signed { border-color: rgba(16,185,129,0.45); background: rgba(16,185,129,0.12); color: var(--cantir-green); }
.cantir-link-btn { border: none; background: transparent; color: var(--cantir-cyan); font-size: 11px; font-weight: 600; cursor: pointer; padding: 0; text-align: left; }
.cantir-link-btn:hover { text-decoration: underline; }
.cantir-step-footer { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding-top: 8px; margin-top: 2px; border-top: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.2)); }

/* Inputs & Selects */
.cantir-input, .cantir-select, .cantir-textarea { width: 100%; box-sizing: border-box; padding: 5px 8px; border-radius: 7px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.32)); background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); font-family: inherit; font-size: 11.5px; }
.cantir-select-sm { width: auto; padding: 2px 5px; font-size: 10.5px; }
.cantir-input-xs { padding: 4px 7px; font-size: 11px; }
.cantir-input-inline { border: 1px solid transparent; background: transparent; color: var(--dsw-alias-label-primary, #0f172a); font-weight: 600; font-size: 11.5px; padding: 2px 4px; border-radius: 5px; min-width: 64px; }
.cantir-input-inline:hover, .cantir-input-inline:focus { border-color: var(--cantir-cyan); background: var(--dsw-alias-bg-base, #ffffff); outline: none; }
.cantir-textarea { resize: vertical; line-height: 1.4; }
.cantir-form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px; }
.cantir-col-2 { grid-column: span 2; }
.cantir-field { display: flex; flex-direction: column; gap: 3px; font-size: 11px; color: var(--dsw-alias-label-secondary, #64748b); }

/* Banners & Tags */
.cantir-banner { position: relative; z-index: 2; display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 7px 12px; font-size: 11.5px; line-height: 1.4; border-bottom: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.2)); flex: none; }
.cantir-banner.is-ok { background: rgba(16,185,129,0.14); color: var(--cantir-green); }
.cantir-banner.is-info { background: rgba(34,211,238,0.14); color: var(--cantir-cyan); }
.cantir-banner.is-warn { background: rgba(245,158,11,0.14); color: var(--cantir-amber); }
.cantir-banner.is-error { background: rgba(239,68,68,0.14); color: var(--cantir-red); }
.cantir-banner-x { border: none; background: transparent; color: inherit; cursor: pointer; font-size: 14px; }
.cantir-tag { padding: 1px 6px; border-radius: 999px; font-size: 10px; font-weight: 700; white-space: nowrap; }
.cantir-tag.is-pass { background: rgba(16,185,129,0.14); color: var(--cantir-green); border: 1px solid rgba(16,185,129,0.35); }
.cantir-tag.is-info { background: rgba(34,211,238,0.14); color: var(--cantir-cyan); border: 1px solid rgba(34,211,238,0.35); }
.cantir-tag.is-warn, .cantir-tag.is-amber { background: rgba(245,158,11,0.14); color: var(--cantir-amber); border: 1px solid rgba(245,158,11,0.35); }
.cantir-tag.is-deny { background: rgba(239,68,68,0.14); color: var(--cantir-red); border: 1px solid rgba(239,68,68,0.35); }
.cantir-tag.is-muted { background: rgba(148,163,184,0.14); color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-tier-pill { font-size: 9.5px; font-weight: 600; padding: 1px 5px; border-radius: 999px; border: 1px solid rgba(148,163,184,0.28); white-space: nowrap; }
.cantir-tier-pill.is-private_never_cross { color: var(--cantir-red); border-color: rgba(239,68,68,0.38); background: rgba(239,68,68,0.1); }
.cantir-tier-pill.is-elevation_gated { color: var(--cantir-amber); border-color: rgba(245,158,11,0.38); background: rgba(245,158,11,0.1); }
.cantir-tier-pill.is-boundary_aggregate { color: var(--cantir-cyan); border-color: rgba(34,211,238,0.38); background: rgba(34,211,238,0.1); }
.cantir-tier-pill.is-shared_contract { color: var(--cantir-green); border-color: rgba(16,185,129,0.38); background: rgba(16,185,129,0.1); }

/* Dropzone & Mini List */
.cantir-dropzone { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 3px; padding: 12px 10px; border-radius: 9px; border: 1.5px dashed rgba(8,145,178,0.45); background: rgba(34,211,238,0.05); cursor: pointer; text-align: center; }
.cantir-dropzone:hover, .cantir-dropzone.is-drag { border-color: var(--cantir-cyan); background: rgba(34,211,238,0.12); }
.cantir-dropzone-title { font-size: 12px; font-weight: 600; color: var(--cantir-cyan); }
.cantir-mini-list { display: flex; flex-direction: column; gap: 5px; }
.cantir-mini-item { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 5px 8px; border-radius: 7px; background: var(--dsw-alias-bg-base, rgba(148,163,184,0.08)); border: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.18)); }
.cantir-mini-item-main { display: flex; flex-direction: column; min-width: 0; }

/* Preview Table & 403 Shield */
.cantir-seg-inline { display: inline-flex; gap: 2px; padding: 2px; border-radius: 8px; background: var(--dsw-alias-bg-base, rgba(148,163,184,0.1)); border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.22)); }
.cantir-seg-btn { padding: 4px 7px; border: none; border-radius: 6px; background: transparent; color: var(--dsw-alias-label-secondary, #64748b); font-size: 11px; font-weight: 600; cursor: pointer; white-space: nowrap; }
.cantir-seg-btn.is-active { background: rgba(34,211,238,0.18); color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-dirty-alert { display: flex; gap: 6px; padding: 6px 8px; border-radius: 8px; background: rgba(239,68,68,0.08); border: 1px solid rgba(239,68,68,0.3); color: var(--cantir-red); font-size: 11px; align-items: center; }
.cantir-dirty-chip { padding: 1px 6px; border-radius: 999px; background: rgba(239,68,68,0.14); color: var(--cantir-red); font-size: 10px; font-weight: 600; }
.cantir-clean-note { padding: 5px 8px; border-radius: 7px; background: rgba(16,185,129,0.1); border: 1px solid rgba(16,185,129,0.3); color: var(--cantir-green); font-size: 11px; font-weight: 600; }
.cantir-table-scroll { overflow-x: auto; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.22)); border-radius: 8px; background: var(--dsw-alias-bg-base, #ffffff); }
.cantir-data-table { width: 100%; border-collapse: collapse; font-size: 10.5px; }
.cantir-data-table th, .cantir-data-table td { padding: 4px 6px; border-bottom: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.16)); border-right: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.1)); text-align: left; white-space: nowrap; vertical-align: top; }
.cantir-data-table th { background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.08)); font-weight: 600; font-family: var(--ds-font-family-code, ui-monospace, monospace); }
.cantir-th-dtype { font-size: 9px; color: var(--dsw-alias-label-secondary, #64748b); font-weight: 400; }
.cantir-th-idx, .cantir-td-idx { color: var(--dsw-alias-label-secondary, #64748b); text-align: center; width: 24px; }
.cantir-dirty-cell { background: rgba(239,68,68,0.11); box-shadow: inset 0 0 0 1px rgba(239,68,68,0.45); }
.cantir-cell-val { display: block; font-family: var(--ds-font-family-code, ui-monospace, monospace); }
.cantir-dirty-tag { display: inline-block; margin-top: 2px; padding: 0 4px; border-radius: 4px; background: var(--cantir-red); color: #ffffff; font-size: 9px; font-weight: 700; }
.cantir-403-card { border-color: rgba(239,68,68,0.48); background: rgba(239,68,68,0.07); gap: 9px; }
.cantir-403-head { display: flex; align-items: center; gap: 9px; }
.cantir-403-shield { width: 32px; height: 32px; border-radius: 9px; background: rgba(239,68,68,0.16); display: inline-flex; align-items: center; justify-content: center; font-size: 16px; flex: none; }
.cantir-403-title { font-size: 13px; color: var(--cantir-red); }
.cantir-403-msg { margin: 0; font-size: 11.5px; line-height: 1.5; color: var(--dsw-alias-label-primary, #0f172a); }

/* Step 3: Cleansing Flow & Metrics */
.cantir-cleanse-flow { display: flex; align-items: center; gap: 5px; padding: 7px 9px; border-radius: 9px; background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.06)); border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.22)); }
.cantir-cf-node { flex: 1; display: flex; flex-direction: column; gap: 1px; padding: 5px 7px; border-radius: 7px; background: var(--dsw-alias-bg-base, #ffffff); border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.22)); font-size: 10px; }
.cantir-cf-node strong { font-size: 11px; }
.cantir-cf-node span { color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-cf-node.is-mid { flex: 1.5; border-color: rgba(34,211,238,0.45); }
.cantir-cf-node.is-end { border-color: rgba(16,185,129,0.45); }
.cantir-metric-strip { display: grid; grid-template-columns: repeat(3, 1fr); gap: 5px; padding: 5px 7px; border-radius: 7px; background: var(--dsw-alias-bg-base, rgba(148,163,184,0.08)); }
.cantir-metric-strip > div { display: flex; flex-direction: column; }
.cantir-deltas { display: flex; flex-direction: column; gap: 2px; padding: 5px 7px; border-radius: 7px; background: var(--dsw-alias-bg-base, rgba(148,163,184,0.07)); }
.cantir-delta-row { display: flex; justify-content: space-between; gap: 5px; font-size: 10.5px; }
.cantir-compiled-note { font-size: 11px; color: var(--cantir-green); font-weight: 600; }

/* Step 4, 5, 6 Shared */
.cantir-key-pill { font-size: 10px; padding: 1px 5px; border-radius: 5px; background: rgba(148,163,184,0.16); color: var(--dsw-alias-label-secondary, #64748b); white-space: nowrap; }
.cantir-schema-inputs { display: grid; grid-template-columns: 1fr 1fr; gap: 5px; }
.cantir-json-pre { margin: 0; padding: 8px 9px; border-radius: 8px; background: var(--dsw-alias-bg-base, #0f172a); border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.24)); font-family: var(--ds-font-family-code, ui-monospace, monospace); font-size: 10px; line-height: 1.45; max-height: 220px; overflow: auto; white-space: pre-wrap; word-break: break-word; }
.cantir-bridge-steps { display: flex; align-items: center; gap: 5px; }
.cantir-bridge-box { flex: 1; display: flex; flex-direction: column; gap: 1px; padding: 7px; border-radius: 8px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.24)); background: var(--dsw-alias-bg-base, rgba(148,163,184,0.06)); }
.cantir-bridge-box.is-cyan { border-color: rgba(34,211,238,0.55); }
.cantir-bridge-box.is-amber { border-color: rgba(245,158,11,0.55); }
.cantir-big-num { font-size: 13.5px; font-variant-numeric: tabular-nums; }
.is-neg { color: var(--cantir-red); font-weight: 600; }
.is-pos { color: var(--cantir-green); font-weight: 600; }
.cantir-arrow { color: var(--dsw-alias-label-secondary, #64748b); font-weight: 700; flex: none; }
.cantir-confirm-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
@media (max-width: 460px) { .cantir-confirm-grid { grid-template-columns: 1fr; } }
.cantir-confirm-card.is-fin { border-top: 2.5px solid var(--cantir-amber); }
.cantir-confirm-card.is-ecom { border-top: 2.5px solid var(--cantir-cyan); }
.cantir-status-callout { padding: 7px 10px; border-radius: 8px; font-size: 11px; font-weight: 600; }
.cantir-status-callout.is-pass { background: rgba(16,185,129,0.14); border: 1px solid rgba(16,185,129,0.4); color: var(--cantir-green); }
.cantir-status-callout.is-warn { background: rgba(245,158,11,0.14); border: 1px solid rgba(245,158,11,0.4); color: var(--cantir-amber); }
.cantir-status-callout.is-info { background: rgba(34,211,238,0.12); border: 1px solid rgba(34,211,238,0.35); color: var(--cantir-cyan); }
.cantir-table { width: 100%; border-collapse: collapse; font-size: 11px; }
.cantir-table th, .cantir-table td { padding: 4px; border-bottom: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.16)); text-align: left; }
.cantir-table th { color: var(--dsw-alias-label-secondary, #64748b); font-weight: 600; }
.cantir-pill-row { display: flex; flex-wrap: wrap; gap: 5px; }
.cantir-mini-pill { font-size: 10px; padding: 1px 6px; border-radius: 999px; background: rgba(148,163,184,0.15); color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-published-hero { border-color: rgba(16,185,129,0.55); background: linear-gradient(135deg, rgba(16,185,129,0.15), rgba(245,158,11,0.12)); }
.cantir-published-badge { font-size: 13px; font-weight: 700; color: var(--cantir-green); }
.cantir-checklist { display: flex; flex-direction: column; gap: 5px; }
.cantir-check-item { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 6px 8px; border-radius: 7px; background: var(--dsw-alias-bg-base, rgba(148,163,184,0.06)); border: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.18)); }
.cantir-check-item.is-ok { border-color: rgba(16,185,129,0.38); }
.cantir-check-icon { font-weight: 700; }
.cantir-check-item.is-ok .cantir-check-icon, .cantir-check-status.is-ok { color: var(--cantir-green); font-weight: 600; font-size: 11px; }
.cantir-admin-card { border-color: rgba(245,158,11,0.45); }
.cantir-entry-list { display: flex; flex-direction: column; gap: 8px; }
.cantir-entry-detail { display: flex; flex-direction: column; gap: 7px; padding-top: 6px; border-top: 1px dashed var(--dsw-alias-border-l2, rgba(148,163,184,0.22)); }

/* Security & Audit View */
.cantir-probe-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 6px; }
.cantir-probe-btn { padding: 6px 8px; border-radius: 8px; border: 1px solid rgba(239,68,68,0.4); background: rgba(239,68,68,0.08); color: var(--dsw-alias-label-primary, #0f172a); font-size: 11px; font-weight: 600; cursor: pointer; text-align: left; }
.cantir-probe-btn:hover:not(:disabled) { background: rgba(239,68,68,0.16); border-color: var(--cantir-red); }
.cantir-probe-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.cantir-probe-result { padding: 7px 9px; border-radius: 8px; display: flex; flex-direction: column; gap: 4px; }
.cantir-probe-result.is-blocked { background: rgba(16,185,129,0.12); border: 1px solid rgba(16,185,129,0.4); }
.cantir-probe-result.is-alert { background: rgba(239,68,68,0.16); border: 1px solid rgba(239,68,68,0.5); }
.cantir-filter-row { display: inline-flex; gap: 4px; }
.cantir-filter-chip { padding: 2px 6px; border-radius: 999px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.28)); background: transparent; color: var(--dsw-alias-label-secondary, #64748b); font-size: 10px; font-weight: 600; cursor: pointer; }
.cantir-filter-chip.is-active { background: rgba(34,211,238,0.16); border-color: var(--cantir-cyan); color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-receipt-list { display: flex; flex-direction: column; gap: 5px; max-height: 360px; overflow-y: auto; }
.cantir-receipt-item { padding: 6px 8px; border-radius: 7px; border-left: 3px solid transparent; background: var(--dsw-alias-bg-base, rgba(148,163,184,0.08)); display: flex; flex-direction: column; gap: 3px; }
.cantir-receipt-item.is-allow { border-left-color: var(--cantir-green); }
.cantir-receipt-item.is-deny { border-left-color: var(--cantir-red); }
.cantir-receipt-top { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
.cantir-receipt-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; font-size: 10.5px; }
.cantir-receipt-reason { overflow-wrap: anywhere; }

/* Fluid Shell Embed Modes (cantir-embed-chat:* & cantir-embed-studio) */
body.cantir-embed-chat .cantir-header-strip,
body.cantir-embed-chat .cantir-dock-overlay,
body.cantir-embed-chat .cantir-drawer-backdrop { display: none !important; }
body.cantir-embed-studio { overflow: hidden !important; }
.cantir-dock-fullbleed { position: fixed; inset: 0; width: 100%; height: 100%; z-index: 99999; border: none; border-radius: 0; box-shadow: none; background: var(--dsw-alias-bg-base, #ffffff); pointer-events: auto; }
`,
      },
    },
  }),
});
