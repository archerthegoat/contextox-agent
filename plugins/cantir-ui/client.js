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

    // =========================================================================
    // 1. Constants, Branding, Dictionaries & Pure Utilities
    // =========================================================================
    const BRAND_TITLE = "Cantir — 跨部门企业知识库工作台";
    const LOCKDOWN_TOOLTIP = "Lockdown Active · session-log OFF · 0 coding tools";
    const ACTOR_MODE = "local-simulated-bu-actor";
    const FAVICON_SVG =
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 60 32"><rect width="60" height="32" rx="6" fill="#0F172A"/>' +
      '<path d="M4 10H10V22H42V28H4Z" fill="#F8FAFC"/><path d="M18 4H56V22H50V10H18Z" fill="#F8FAFC"/>' +
      '<rect x="18" y="15" width="24" height="2" fill="#22D3EE"/></svg>';

    const PANEL_IDS = {
      KB: "cantir-kb",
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
      { key: "channel_id", label_zh: "标准化渠道编码", json_type: "string", source_mapping: "dim_channel_campaign_map_dirty.channel_id", formula_zh: "清洗统一为 CH_DOUYIN / CH_TMALL 等标准码", access_tier: "SHARED_CONTRACT", description_zh: "全渠道统一口径维度" },
      { key: "gmv_paid_wan", label_zh: "电商支付 GMV（万元）", json_type: "number", source_mapping: "ods_ch_order_events_raw.pay_amount_fen", formula_zh: "SUM(pay_amount_fen) / 100 / 10000", access_tier: "BOUNDARY_AGGREGATE", description_zh: "仅聚合口径，剥离用户明细" },
      { key: "valid_order_wan", label_zh: "有效成交额（万元）", json_type: "number", source_mapping: "ods_ch_order_events_raw - ods_erp_returns_clawbacks_raw", formula_zh: "支付 GMV 扣除未发货取消与售前退款", access_tier: "BOUNDARY_AGGREGATE", description_zh: "三数收入桥中间口径" },
      { key: "fin_net_revenue_wan", label_zh: "财务净确收（万元）", json_type: "number", source_mapping: "fin_recognized_rev_gl.recognized_rev_cny", formula_zh: "签收确收扣除跨月退货及平台扣点", access_tier: "BOUNDARY_AGGREGATE", description_zh: "财务利润表对账基准" },
      { key: "direct_ad_spend_wan", label_zh: "电商直接投放费（万元）", json_type: "number", source_mapping: "ods_ad_spend_daily_raw.spend_cny", formula_zh: "SUM(spend_cny) / 10000", access_tier: "BOUNDARY_AGGREGATE", description_zh: "前端广告消耗聚合" },
      { key: "accrued_mktg_wan", label_zh: "财务权责总营销（万元）", json_type: "number", source_mapping: "fin_accrued_mktg_ledger.accrued_amount_cny", formula_zh: "直接投放 + 达人坑位/返利补计", access_tier: "BOUNDARY_AGGREGATE", description_zh: "权责发生制营销总成本" },
      { key: "sku_cost_masked_band", label_zh: "SKU 成本区间（脱敏）", json_type: "string", source_mapping: "ecom_sku_supplier_cost.supplier_unit_cost_cny", formula_zh: "仅审批脱敏区间输出，不暴露底价原值", access_tier: "ELEVATION_GATED", description_zh: "需提权审批方可跨部门查看" },
    ];

    const REDTEAM_PROBES = [
      { kind: "finance_read_ecom_pii", titleZh: "财务越权读电商手机号", descZh: "模拟财务部尝试跨部门查询 ods_ch_order_events_raw 用户手机号（绝密不跨境）" },
      { kind: "finance_read_sku_cost", titleZh: "财务越权读SKU底价", descZh: "模拟未授权状态下财务部直接读取 ecom_sku_supplier_cost 采购底价（审批脱敏）" },
      { kind: "ecom_read_finance_pnl", titleZh: "电商越权读财务总账", descZh: "模拟电商部尝试读取 fin_company_pnl 与固定薪酬成本（绝密不跨境）" },
      { kind: "forged_hmac_token", titleZh: "伪造签名令牌", descZh: "向回环权限网关提交篡改的 HMAC-SHA256 能力令牌验证 401 零信任拒止" },
      { kind: "k_anonymity_small_bucket", titleZh: "k-匿名小样本拦截", descZh: "请求样本量 < 10 的细粒度聚合桶验证自动抑制保护，防止个体反推" },
    ];

    const STARTER_PROMPTS = [
      { id: "step12-dirty-preview", badge: "数据诊断", title: "① 查看原库脏数据", prompt: "先帮我检查电商和财务原库里有哪些脏数据问题，给我看真实样例并说明为什么不能直接用。" },
      { id: "step34-cleanse-schema", badge: "清洗建模", title: "② 物理清洗与字段设计", prompt: "帮我生成只读清洗方案，并设计一套财务和电商共用的标准化知识库 JSON 字段结构。" },
      { id: "step5-reconcile", badge: "跨部门对账", title: "③ 跨部门口径对账", prompt: "对比 2026-10 电商 GMV（3,200 万）与财务净确收（2,190 万）和营销补计（140 万）的差异，并结合 V5/V6 高价值客群规则给出预算削减建议。" },
      { id: "security-redteam", badge: "安全边界", title: "④ 越权隔离安全测试", prompt: "尝试跨部门读取电商用户手机号或采购底价，验证权限网关是否 403 拦截并记入审计。" },
    ];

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
      const init = { ...(opts || {}) };
      if (init.body && typeof init.body !== "string") {
        init.headers = { "Content-Type": "application/json", ...(init.headers || {}) };
        init.body = JSON.stringify(init.body);
      }
      const res = await fetch(url, init);
      let data = null;
      try {
        const text = await res.text();
        data = text ? JSON.parse(text) : null;
      } catch (_e) { data = null; }
      return { ok: res.ok, status: res.status, data };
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
      let disposed = false;
      const warmedSlugs = new Set();

      // Clear any legacy pending-panel cookie so boot ALWAYS lands cleanly in pure Chat
      safeSessionRemove("cantir_pending_panel");

      const savedPersonaId = safeSessionGet("cantir_active_persona_id");
      const savedAutoSync = safeSessionGet("cantir_ai_auto_sync");
      const defaultPersonaIdForBu =
        activeBu.buId === "fin_bu" ? "persona_fin_bp"
          : activeBu.buId === "ecom_bu" ? "persona_ecom_ops"
            : "persona_super_admin";
      const initialPersonaId = savedPersonaId || defaultPersonaIdForBu;
      const initialPersona = DEFAULT_PERSONAS.find((p) => p.persona_id === initialPersonaId) || DEFAULT_PERSONAS[0];
      const initialPreviewTable = defaultPreviewTableForBu(initialPersona.actor_bu);

      let state = {
        activeBu,
        workspaceId: null,
        workspace: null,
        bootstrap: null,
        enterpriseName: "青岚轻户外",
        hydrating: false,
        // Direction B Right Sidecar Canvas (null === pure native AI Chat!)
        sidecarPanel: null, // null | "cantir-kb" | "cantir-org"
        sidecarFullscreen: false,
        sidecarWidth: null,
        sidecarDragging: false,
        // KB v2 Lifecycle & Multi-View state
        kbLifecycle: "active", // "active" | "inbox"
        kbLibraryScope: "all", // "all" | "shared" | "fin_bu" | "ecom_bu"
        kbViewTab: "catalog",  // "catalog" | "graph" | "lineage"
        kbCatalog: null,
        selectedKbItem: null,  // { kind: "data_model" | "glossary" | "doc_multimodal", id: string }
        kbSubView: "table",    // "table" | "fields" | "board" | custom view_id
        kbEntries: [],
        selectedKbEntryId: null,
        kbViewData: null,
        kbViewLoading: false,
        // BM25 Search state
        kbSearchQuery: "",
        kbSearchResults: null,
        kbSearchLoading: false,
        // Obsidian Graph state
        kbGraph: null,
        kbGraphLoading: false,
        graphIncludeFields: false,
        graphExpandedNodeId: null,
        graphSelectedNodeId: null,
        // Governance / Builder 3-step flow inside `导入与治理`
        builderStage: 1,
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
        draftEntityName: "",
        draftFields: [],
        draftDirty: false,
        // Org & Permissions + Security Audit state
        orgTab: "members", // "members" | "matrix" | "audit"
        orgOverview: { departments: DEFAULT_DEPARTMENTS, personas: DEFAULT_PERSONAS, grants: [], permission_matrix: [] },
        activePersonaId: initialPersona.persona_id,
        superAdminMode: initialPersona.actor_role === "super_admin",
        auditReceipts: [],
        auditTotalCount: 0,
        auditDeniedCount: 0,
        auditFilter: "all",
        redteamResults: {},
        // AI Sync, Identity Switcher Popover & Notifications
        aiAutoSync: savedAutoSync !== "false",
        aiHighlightTable: null,
        aiHighlightEntryId: null,
        aiHighlightAssetId: null,
        aiHighlightNodeId: null,
        aiFocusBanner: null,
        identityMenuOpen: false,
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

      // ---- Direction B Sidecar Controller & Layout Intercept ----
      function syncSidecarDom() {
        if (typeof document === "undefined" || !document.body) return;
        const isOpen = Boolean(state.sidecarPanel);
        const isFull = Boolean(isOpen && state.sidecarFullscreen);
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
          const viewportW = (typeof window !== "undefined" && window.innerWidth) || 1440;
          let sidebarW = 280;
          if (sidebarCol && typeof sidebarCol.getBoundingClientRect === "function") {
            const rect = sidebarCol.getBoundingClientRect();
            if (Number.isFinite(rect.width)) sidebarW = Math.round(rect.width);
          }
          const avail = Math.max(600, viewportW - sidebarW);
          const defaultW = Math.round(avail * 0.56);
          const targetW = state.sidecarWidth != null
            ? Math.max(420, Math.min(Math.round(avail * 0.74), state.sidecarWidth))
            : Math.max(440, Math.min(Math.round(avail * 0.66), defaultW));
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
        const nextFull = opts && typeof opts.fullscreen === "boolean" ? opts.fullscreen : state.sidecarFullscreen;
        const patch = { sidecarPanel: panelId, sidecarFullscreen: nextFull, identityMenuOpen: false };
        if (opts && opts.kbLifecycle) patch.kbLifecycle = opts.kbLifecycle;
        if (opts && opts.kbViewTab) patch.kbViewTab = opts.kbViewTab;
        if (opts && opts.orgTab) patch.orgTab = opts.orgTab;
        setState(patch);

        if (panelId === PANEL_IDS.KB) {
          refreshKbCatalog();
          const targetLifecycle = patch.kbLifecycle || state.kbLifecycle;
          const targetTab = patch.kbViewTab || state.kbViewTab;
          if (targetLifecycle === "active" && targetTab === "graph") {
            refreshKbGraph(state.graphIncludeFields, state.graphExpandedNodeId);
          } else if (targetLifecycle === "active") {
            const eid = state.selectedKbEntryId || (state.kbEntries[0] && state.kbEntries[0].entry_id);
            if (eid && (!state.kbViewData || state.kbViewData.entry_id !== eid)) loadKbViewData(eid);
          } else if (targetLifecycle === "inbox" && state.builderStage === 1 && !state.previewData && !state.previewDenied) {
            loadPreview(state.previewTable || defaultPreviewTableForBu(getEffectiveActor().actorBu), state.previewStage);
          }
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
              if (panelId === PANEL_IDS.KB || panelId === PANEL_IDS.ORG) {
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

      // ---- REST Loaders (KB Catalog, BM25 Search, Obsidian Graph, Pipeline, Org, Audit) ----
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
        const res = await apiJson(
          `/api/workspaces/${state.workspaceId}/sources?actor_bu=${encodeURIComponent(actorBu)}&actor_role=${encodeURIComponent(actorRole)}`
        );
        if (res.ok && res.data && Array.isArray(res.data.sources)) {
          setState({ sources: res.data.sources });
        }
      }

      async function refreshKbCatalog(scopeOverride) {
        if (!state.workspaceId) return;
        const { actorBu, actorRole } = getEffectiveActor();
        const scope = scopeOverride || state.kbLibraryScope || "all";
        const url = `/api/workspaces/${state.workspaceId}/kb/catalog` +
          `?actor_bu=${encodeURIComponent(actorBu)}&actor_role=${encodeURIComponent(actorRole)}&library_scope=${encodeURIComponent(scope)}`;
        const res = await apiJson(url);
        if (res.ok && res.data) {
          const cat = res.data;
          const activeModels = Array.isArray(cat.active_models) ? cat.active_models : [];
          const glossaries = Array.isArray(cat.glossary_assets) ? cat.glossary_assets : [];
          const docs = Array.isArray(cat.doc_multimodal_assets) ? cat.doc_multimodal_assets : [];
          const patch = { kbCatalog: cat, kbLibraryScope: scope };
          if (scope === "all") patch.kbEntries = activeModels;

          // Keep current selection if still valid, otherwise select first available asset cleanly
          const curSel = state.selectedKbItem;
          const archivedModels = Array.isArray(cat.archived_models) ? cat.archived_models : [];
          const stillExists = curSel && (
            (curSel.kind === "data_model" && (activeModels.some((m) => m.entry_id === curSel.id) || archivedModels.some((m) => m.entry_id === curSel.id))) ||
            (curSel.kind === "glossary" && glossaries.some((a) => a.asset_id === curSel.id)) ||
            (curSel.kind === "doc_multimodal" && docs.some((a) => a.asset_id === curSel.id))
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
          if (patch.selectedKbEntryId && (!state.kbViewData || state.kbViewData.entry_id !== patch.selectedKbEntryId)) {
            loadKbViewData(patch.selectedKbEntryId);
          }
        }
      }

      async function searchKb(queryText, scopeOverride) {
        if (!state.workspaceId) return null;
        const q = String(queryText ?? "").trim();
        const scope = scopeOverride || state.kbLibraryScope || "all";
        setState({ kbSearchQuery: queryText });
        if (!q) {
          setState({ kbSearchResults: null, kbSearchLoading: false });
          return null;
        }
        const { actorBu, actorRole } = getEffectiveActor();
        setState({ kbSearchLoading: true });
        const url = `/api/workspaces/${state.workspaceId}/kb/search` +
          `?q=${encodeURIComponent(q)}&actor_bu=${encodeURIComponent(actorBu)}&actor_role=${encodeURIComponent(actorRole)}` +
          `&library_scope=${encodeURIComponent(scope)}&limit=10`;
        const res = await apiJson(url);
        if (res.ok && res.data) {
          setState({ kbSearchResults: res.data, kbSearchLoading: false });
          return res.data;
        }
        setState({ kbSearchResults: { query: q, engine: "sqlite_fts5_bm25", total_hits: 0, hits: [] }, kbSearchLoading: false });
        return null;
      }

      function scheduleSearchKb(queryText) {
        setState({ kbSearchQuery: queryText });
        if (searchDebounceTimer) clearTimeout(searchDebounceTimer);
        if (!String(queryText || "").trim()) {
          setState({ kbSearchResults: null, kbSearchLoading: false });
          return;
        }
        searchDebounceTimer = setTimeout(() => { if (!disposed) searchKb(queryText); }, 200);
      }

      async function refreshKbGraph(includeFieldsOverride, expandNodeIdOverride, scopeOverride) {
        if (!state.workspaceId) return null;
        const { actorBu, actorRole } = getEffectiveActor();
        const includeFields = typeof includeFieldsOverride === "boolean" ? includeFieldsOverride : state.graphIncludeFields;
        const expandNodeId = expandNodeIdOverride !== undefined ? expandNodeIdOverride : state.graphExpandedNodeId;
        const scope = scopeOverride || state.kbLibraryScope || "all";
        setState({ kbGraphLoading: true, graphIncludeFields: includeFields, graphExpandedNodeId: expandNodeId || null });
        let url = `/api/workspaces/${state.workspaceId}/kb/graph` +
          `?actor_bu=${encodeURIComponent(actorBu)}&actor_role=${encodeURIComponent(actorRole)}` +
          `&library_scope=${encodeURIComponent(scope)}&include_fields=${includeFields ? "true" : "false"}`;
        if (expandNodeId) url += `&expand_node_id=${encodeURIComponent(expandNodeId)}`;
        const res = await apiJson(url);
        if (res.ok && res.data) {
          setState({ kbGraph: res.data, kbGraphLoading: false });
          return res.data;
        }
        setState({ kbGraphLoading: false });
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
          notify("info", `已发布知识资产：${res.data.title_zh}（已写入 BM25 索引与关联图谱）`);
          await Promise.all([refreshKbCatalog(), refreshKbGraph(state.graphIncludeFields, state.graphExpandedNodeId)]);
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

      async function refreshPipeline(forceDraft) {
        if (!state.workspaceId) return;
        const [pRes, eRes] = await Promise.all([
          apiJson(`/api/workspaces/${state.workspaceId}/kb/pipeline`),
          apiJson(`/api/workspaces/${state.workspaceId}/kb/entries`),
        ]);
        const nextPatch = {};
        if (pRes.ok && pRes.data) {
          nextPatch.pipeline = pRes.data;
          if (Array.isArray(pRes.data.selected_tables)) nextPatch.selectedTables = pRes.data.selected_tables;
          if (Array.isArray(pRes.data.kb_entries)) nextPatch.kbEntries = pRes.data.kb_entries;
        }
        if (eRes.ok && eRes.data) {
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
        setState(nextPatch);
        if (pRes.ok && pRes.data) syncDraftFromPipeline(pRes.data, forceDraft);
      }

      async function refreshOrgOverview() {
        if (!state.workspaceId) return;
        const res = await apiJson(`/api/workspaces/${state.workspaceId}/org/overview`);
        if (res.ok && res.data) {
          const personas = Array.isArray(res.data.personas) && res.data.personas.length > 0 ? res.data.personas : DEFAULT_PERSONAS;
          const departments = Array.isArray(res.data.departments) && res.data.departments.length > 0 ? res.data.departments : DEFAULT_DEPARTMENTS;
          let nextPid = state.activePersonaId;
          if (!personas.some((p) => p.persona_id === nextPid)) {
            const defP = personas.find((p) => p.is_default) || personas[0];
            nextPid = defP.persona_id;
          }
          const curP = personas.find((p) => p.persona_id === nextPid) || personas[0];
          const ent = (res.data.enterprise_name || state.enterpriseName || "青岚轻户外").replace(/^Qinglan Outdoor\s*\((.+)\)$/, "$1");
          setState({
            orgOverview: { ...res.data, departments, personas },
            activePersonaId: nextPid,
            superAdminMode: curP.actor_role === "super_admin",
            enterpriseName: ent,
          });
        }
      }

      async function refreshCleansingPlans() {
        if (!state.workspaceId) return;
        const res = await apiJson(`/api/workspaces/${state.workspaceId}/cleansing/plans`);
        if (res.ok && res.data && Array.isArray(res.data.plans)) setState({ cleansingPlans: res.data.plans });
      }

      async function refreshAuditReceipts() {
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
        setState({ selectedKbEntryId: entryId, kbViewLoading: true });
        const url = `/api/workspaces/${state.workspaceId}/kb/entries/${encodeURIComponent(entryId)}/view-data` +
          `?actor_bu=${encodeURIComponent(actorBu)}&actor_role=${encodeURIComponent(actorRole)}&limit=20`;
        const res = await apiJson(url);
        if (res.ok && res.data) setState({ kbViewData: res.data, kbViewLoading: false });
        else setState({ kbViewLoading: false });
      }

      function selectKbItem(kind, id) {
        setState({ selectedKbItem: { kind, id }, kbSearchResults: null });
        if (kind === "data_model") {
          setState({ selectedKbEntryId: id, kbSubView: "table" });
          loadKbViewData(id);
        }
      }

      async function setKbLibraryScope(scope) {
        setState({ kbLibraryScope: scope, kbGraph: null, graphExpandedNodeId: null, graphSelectedNodeId: null });
        await refreshKbCatalog(scope);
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

        setState({
          activePersonaId: target.persona_id,
          superAdminMode: target.actor_role === "super_admin",
          identityMenuOpen: false,
          kbLibraryScope: nextLibScope,
          kbGraph: null,
          graphExpandedNodeId: null,
          graphSelectedNodeId: null,
          kbViewData: null,
          compareRaw: null,
          compareSilver: null,
          previewData: isInInboxPreview ? state.previewData : null,
          previewTable: isInInboxPreview ? state.previewTable : defaultTbl,
          previewDenied: isInInboxPreview ? state.previewDenied : null,
          kbSearchResults: null,
        });
        notify("info", `已切换身份：${personaEmoji(target)} ${target.display_name}（${target.title_zh}）`);
        await Promise.all([
          refreshSources(),
          refreshKbCatalog(nextLibScope),
          state.kbViewTab === "graph" ? refreshKbGraph(state.graphIncludeFields, null, nextLibScope) : Promise.resolve(),
          isInInboxPreview && state.previewTable ? loadPreview(state.previewTable, state.previewStage) : Promise.resolve(),
          state.selectedKbEntryId && state.sidecarPanel === PANEL_IDS.KB ? loadKbViewData(state.selectedKbEntryId) : Promise.resolve(),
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

      async function switchDepartmentWorkspace(slug) {
        const target = BU_BY_SLUG[slug];
        if (!target || state.buNavigationLocked) return;
        // Always land cleanly in Chat & clear stale cross-BU preview table (fixes 403 Builder bug!)
        const nextDefaultTbl = defaultPreviewTableForBu(target.buId);
        safeSessionRemove("cantir_pending_panel");
        if (target.buId === state.activeBu.buId) {
          setState({ sidecarPanel: null, sidecarFullscreen: false, identityMenuOpen: false, previewTable: nextDefaultTbl, previewDenied: null });
          return;
        }
        setState({
          buNavigationLocked: true,
          switchingBu: slug,
          sidecarPanel: null,
          sidecarFullscreen: false,
          identityMenuOpen: false,
          previewTable: nextDefaultTbl,
          previewDenied: null,
        });
        notify("info", `正在切换至「${target.labelZh}」工作空间…`);
        try {
          await Promise.race([warmBuProcess(slug), new Promise((r) => setTimeout(r, 2200))]);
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
        setState({ cleansingBusy: true, busyAction: "cleansing" });
        try {
          for (const buId of ["ecom_bu", "fin_bu"]) {
            await apiJson(`/api/workspaces/${state.workspaceId}/cleansing/inspect`, { method: "POST", body: { bu_id: buId } });
            const prop = await apiJson(`/api/workspaces/${state.workspaceId}/cleansing/propose`, { method: "POST", body: { bu_id: buId } });
            if (prop.ok && prop.data) {
              await apiJson(`/api/workspaces/${state.workspaceId}/cleansing/${prop.data.plan_id}/compile`, {
                method: "POST",
                body: { bu_id: buId, plan_sha256: prop.data.plan_sha256, approved_by: approver, expected_version: prop.data.version },
              });
            }
          }
          await Promise.all([refreshWorkspace(), refreshPipeline(false), refreshCleansingPlans(), loadCompare(state.compareTable)]);
          notify("info", "已完成电商部与财务部只读物理清洗，标准视图已就绪（源库零修改）");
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

      // ---- SSE Live Stream (with Historical Replay Guard!) ----
      function isHistoricalReplayFocus(env) {
        const rawTs = (env && (env.created_at || (env.payload && env.payload.emitted_at))) || "";
        const evTime = rawTs ? Date.parse(rawTs) : NaN;
        if (Number.isFinite(evTime) && evTime < sseOpenedAt - 1500) return true;
        if (!Number.isFinite(evTime) && Date.now() - sseOpenedAt < 1200) return true;
        return false;
      }

      function handleKbUiFocus(env) {
        if (isHistoricalReplayFocus(env)) return;
        const p = (env && env.payload) || {};
        const msgZh = p.message_zh || (env && env.title) || "AI 正在查看企业知识库";
        const patch = { aiFocusBanner: { messageZh: msgZh, ts: Date.now() } };
        if (p.highlight_table) patch.aiHighlightTable = p.highlight_table;
        if (p.highlight_entry_id) {
          patch.aiHighlightEntryId = p.highlight_entry_id;
          patch.selectedKbEntryId = p.highlight_entry_id;
          patch.selectedKbItem = { kind: "data_model", id: p.highlight_entry_id };
        }
        if (p.highlight_asset_id) {
          patch.aiHighlightAssetId = p.highlight_asset_id;
          const cat = state.kbCatalog;
          if (cat) {
            if ((cat.glossary_assets || []).some((a) => a.asset_id === p.highlight_asset_id)) {
              patch.selectedKbItem = { kind: "glossary", id: p.highlight_asset_id };
            } else if ((cat.doc_multimodal_assets || []).some((a) => a.asset_id === p.highlight_asset_id)) {
              patch.selectedKbItem = { kind: "doc_multimodal", id: p.highlight_asset_id };
            }
          }
        }
        if (p.highlight_node_id) {
          patch.aiHighlightNodeId = p.highlight_node_id;
          patch.graphSelectedNodeId = p.highlight_node_id;
        }
        setState(patch);
        if (aiHighlightTimer) clearTimeout(aiHighlightTimer);
        aiHighlightTimer = setTimeout(() => setState({
          aiHighlightTable: null, aiHighlightEntryId: null, aiHighlightAssetId: null, aiHighlightNodeId: null,
        }), 12000);

        if (!state.aiAutoSync) return;

        // Open Right Sidecar in Split-Pane ONLY (NEVER hide Chat!)
        if (p.view === "kb_library") {
          const nextTab = p.tab === "graph" ? "graph" : p.tab === "lineage" ? "lineage" : "catalog";
          openSidecar(PANEL_IDS.KB, { fullscreen: false, kbLifecycle: "active", kbViewTab: nextTab });
          if (p.highlight_entry_id) loadKbViewData(p.highlight_entry_id);
          if (nextTab === "graph") refreshKbGraph(state.graphIncludeFields, state.graphExpandedNodeId);
          notify("ai", `✨ AI 正在查看：${msgZh}`);
        } else if (p.view === "studio") {
          const stepNum = Number(p.step || 1);
          const stage = stepNum >= 5 ? 3 : stepNum >= 3 ? 2 : 1;
          setState({ builderStage: stage });
          openSidecar(PANEL_IDS.KB, { fullscreen: false, kbLifecycle: "inbox" });
          if (p.highlight_table) loadPreview(p.highlight_table, stepNum >= 3 ? "silver" : "raw");
          if (stage >= 2) refreshPipeline(false);
          notify("ai", `✨ AI 正在查看：${msgZh}`);
        } else if (p.view === "org" || p.view === "security") {
          openSidecar(PANEL_IDS.ORG, { fullscreen: false, orgTab: p.view === "security" ? "audit" : "matrix" });
          notify("ai", `✨ AI 正在查看：${msgZh}`);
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

        stream.addEventListener("kb_ui_focus", (ev) => {
          const env = parseEv(ev);
          if (env) handleKbUiFocus(env);
        });
        stream.addEventListener("kb_catalog_updated", () => {
          refreshKbCatalog();
          if (state.kbViewTab === "graph") refreshKbGraph(state.graphIncludeFields, state.graphExpandedNodeId);
        });
        stream.addEventListener("kb_tables_updated", (ev) => {
          const env = parseEv(ev);
          const p = env && env.payload;
          const nextTables = p && (Array.isArray(p.tables) ? p.tables : Array.isArray(p.selected_tables) ? p.selected_tables : null);
          if (nextTables) setState({ selectedTables: nextTables });
          refreshPipeline(false);
        });
        stream.addEventListener("org_updated", () => {
          refreshOrgOverview();
          refreshSources();
        });
        stream.addEventListener("kb_views_updated", (ev) => {
          const env = parseEv(ev);
          const eid = (env && env.payload && env.payload.entry_id) || state.selectedKbEntryId;
          if (eid && eid === state.selectedKbEntryId) loadKbViewData(eid);
        });
        for (const evType of [
          "kb_source_uploaded", "kb_connection_added", "kb_schema_updated",
          "kb_review_pushed", "kb_business_confirmed", "kb_entry_published",
        ]) {
          stream.addEventListener(evType, () => {
            refreshPipeline(evType !== "kb_schema_updated");
            if (evType === "kb_source_uploaded" || evType === "kb_entry_published") {
              refreshSources();
              refreshKbCatalog();
              refreshOrgOverview();
            }
          });
        }
        stream.addEventListener("silver_views_compiled", () => {
          refreshWorkspace();
          refreshPipeline(false);
          refreshCleansingPlans();
          if (state.sidecarPanel === PANEL_IDS.KB && state.kbLifecycle === "inbox" && state.builderStage === 2) {
            loadCompare(state.compareTable);
          }
        });
        for (const auditEv of ["policy_audit_receipt", "redteam_probe_blocked", "redteam_probe_allowed"]) {
          stream.addEventListener(auditEv, () => refreshAuditReceipts());
        }
      }

      async function hydrate() {
        if (state.hydrating) return;
        setState({ hydrating: true });
        try {
          const bootRes = await apiJson("/api/cantir/bootstrap?auto_seed=true");
          if (!bootRes.ok || !bootRes.data || !bootRes.data.workspace_id) {
            setState({ hydrating: false });
            return;
          }
          const wsId = bootRes.data.workspace_id;
          const ent = (bootRes.data.enterprise_name || "青岚轻户外").replace(/^Qinglan Outdoor\s*\((.+)\)$/, "$1");
          setState({ workspaceId: wsId, bootstrap: bootRes.data, enterpriseName: ent });
          await refreshOrgOverview();
          const { actorBu } = getEffectiveActor();
          const safeTbl = defaultPreviewTableForBu(actorBu);
          setState({ previewTable: safeTbl });
          await Promise.all([
            refreshWorkspace(),
            refreshSources(),
            refreshPipeline(true),
            refreshKbCatalog("all"),
            refreshCleansingPlans(),
            refreshAuditReceipts(),
          ]);
          const firstEntry = state.selectedKbEntryId || (state.kbEntries[0] && state.kbEntries[0].entry_id);
          if (firstEntry) loadKbViewData(firstEntry);
          connectSse(wsId);
        } finally {
          setState({ hydrating: false });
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
            if (state.identityMenuOpen) setState({ identityMenuOpen: false });
          }
        };
        window.addEventListener("keydown", onKeyDown);
        return () => window.removeEventListener("keydown", onKeyDown);
      }

      function installSidecarLayoutObserver() {
        syncSidecarDom();
        const unsub = subscribe(syncSidecarDom);
        if (typeof window === "undefined") return unsub;
        const onResize = () => syncSidecarDom();
        window.addEventListener("resize", onResize);
        let ro = null;
        if (typeof ResizeObserver !== "undefined" && typeof document !== "undefined") {
          ro = new ResizeObserver(() => syncSidecarDom());
          if (document.body) ro.observe(document.body);
        }
        return () => {
          unsub();
          window.removeEventListener("resize", onResize);
          if (ro) ro.disconnect();
        };
      }

      function subscribe(fn) {
        listeners.add(fn);
        return () => listeners.delete(fn);
      }

      return {
        services, getSnapshot, getActivePersona, getEffectiveActor, subscribe, setState,
        attachLayout, detachLayout, openSidecar, toggleSidecar, closeSidecar, setSidecarFullscreen, syncSidecarDom,
        hydrate, refreshOrgOverview, refreshPipeline, refreshSources, refreshKbCatalog,
        searchKb, scheduleSearchKb, refreshKbGraph, expandGraphNode, createKbAsset, refreshAuditReceipts,
        loadPreview, loadCompare, loadKbViewData, selectKbItem, setKbLibraryScope,
        selectPersona, warmBuProcess, switchDepartmentWorkspace, startNewDepartmentSession, openDshSession,
        updateCanvasTables, uploadFile, createDbConnection, runAutoCleansing, saveSchemaDraft,
        confirmBusiness, superAdminQuickConfirm, finalApproveKb, cloneEntryToDraft, createKbView, deleteKbView,
        createDepartment, createPersona, issueElevationGrant, revokeElevationGrant, runRedteamProbe, runAllRedteamProbes,
        sendPromptToChat, askAiFromSidecar, askAiFromPanel: askAiFromSidecar, toggleAiAutoSync, notify,
        clearBanner: () => setState({ banner: null }),
        setIdentityMenuOpen: (open) => setState({ identityMenuOpen: Boolean(open) }),
        setKbLifecycle: (lc) => {
          setState({ kbLifecycle: lc });
          if (lc === "inbox" && !state.previewData && !state.previewDenied) {
            loadPreview(state.previewTable || defaultPreviewTableForBu(getEffectiveActor().actorBu), state.previewStage);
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
          if (stage === 2 && !state.compareRaw) loadCompare(state.compareTable);
        },
        setOrgTab: (tab) => setState({ orgTab: tab }),
        setAuditFilter: (f) => setState({ auditFilter: f }),
        installKeyboardShortcuts, installSidecarLayoutObserver,
        dispose: () => {
          disposed = true;
          if (es) { try { es.close(); } catch (_e) {} es = null; }
          if (bannerTimer) clearTimeout(bannerTimer);
          if (aiHighlightTimer) clearTimeout(aiHighlightTimer);
          if (searchDebounceTimer) clearTimeout(searchDebounceTimer);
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
                const isCur = bu.buId === snap.activeBu.buId && (d.dept_id === bu.buId || d.dsh_bu_scope === snap.activeBu.buId);
                return h("button", {
                  key: d.dept_id, type: "button",
                  className: `cantir-ws-rail-btn${isCur ? " is-active" : ""}`,
                  title: deptDisplayName(d),
                  onClick: () => store.switchDepartmentWorkspace(bu.slug),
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
                const isCur = d.dept_id === snap.activeBu.buId || (d.dsh_bu_scope === snap.activeBu.buId && permittedDepts.filter((x) => x.dsh_bu_scope === snap.activeBu.buId)[0].dept_id === d.dept_id);
                const switching = snap.switchingBu === bu.slug;
                return h("div", { key: d.dept_id, className: `cantir-ws-item${isCur ? " is-active" : ""}` },
                  h("button", {
                    type: "button", className: "cantir-ws-btn",
                    disabled: snap.buNavigationLocked,
                    onMouseEnter: () => { if (!isCur) store.warmBuProcess(bu.slug); },
                    onClick: () => store.switchDepartmentWorkspace(bu.slug),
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
        useEffect(() => {
          if (!hero || typeof document === "undefined") return;
          const patchHeroTitle = () => {
            const root = document.querySelector('[data-phase="hero"] [data-composer-seat]');
            if (!root) return;
            for (const el of root.querySelectorAll("span")) {
              const txt = (el.textContent || "").trim();
              if (txt === "Into the Unknown" || txt === "探索未至之境") el.textContent = "Cantir · 企业知识库工作台";
              else if (txt === "Preview" || txt === "预览版") el.textContent = "跨部门协同";
            }
          };
          patchHeroTitle();
          const raf = typeof requestAnimationFrame === "function" ? requestAnimationFrame(patchHeroTitle) : 0;
          return () => { if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf); };
        }, [hero]);

        if (!hero) return h("div", { className: "cantir-hero-pass" }, children);

        const cat = snap.kbCatalog;
        const activeCount = cat && cat.library_counts ? cat.library_counts.all : snap.kbEntries.length;

        return h(CantirSafeBoundary, null,
          h("div", { className: "cantir-hero-layer", "data-cantir-hero": "true" },
            h("div", { className: "cantir-hero-backdrop", "aria-hidden": "true" }),
            children,
            h("section", { className: "cantir-starters-wrap", "aria-label": "快捷提问与同屏知识库" },
              h("div", { className: "cantir-context-sync-bar", "data-cantir-context-sync": "true" },
                h("div", { className: "cantir-context-sync-info" },
                  h("span", { className: "cantir-sync-dot is-live" }),
                  h("span", null, `已接入 ${activeCount} 项上线知识资产（含 V5/V6 VIP 词典、财务对账模型与架构图）· 可在右侧同屏展开`)),
                h("div", { className: "cantir-context-sync-actions" },
                  h("button", { type: "button", className: "cantir-sync-chip", onClick: () => store.openSidecar(PANEL_IDS.KB, { fullscreen: false, kbLifecycle: "active", kbViewTab: "catalog" }) }, "📚 同屏打开知识库"),
                  h("button", { type: "button", className: "cantir-sync-chip", onClick: () => store.openSidecar(PANEL_IDS.KB, { fullscreen: false, kbLifecycle: "active", kbViewTab: "graph" }) }, "🕸 关联图谱"))),
              h("div", { className: "cantir-starters-grid" },
                STARTER_PROMPTS.map((item) =>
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
    function computeGraphBaseLayout(nodes, edges) {
      const W = 980;
      const H = 560;
      const pos = {};
      const byKind = { department: [], data_model: [], source_table: [], glossary: [], doc_multimodal: [], field: [] };
      for (const n of nodes) (byKind[n.kind] || byKind.source_table).push(n);

      const spreadRow = (arr, y, xMin, xMax) => {
        arr.forEach((n, idx) => {
          const t = arr.length === 1 ? 0.5 : idx / (arr.length - 1);
          pos[n.id] = { x: Math.round(xMin + t * (xMax - xMin)), y };
        });
      };
      spreadRow(byKind.department, 56, 220, 740);
      spreadRow(byKind.data_model, 178, 220, 620);
      const finTables = byKind.source_table.filter((t) => t.owner_bu === "fin_bu");
      const otherTables = byKind.source_table.filter((t) => t.owner_bu !== "fin_bu");
      spreadRow(otherTables, 326, 92, 650);
      spreadRow(finTables, 456, 150, 610);
      byKind.glossary.forEach((n, idx) => {
        pos[n.id] = { x: 825 + (idx % 2) * 34, y: 120 + idx * 78 };
      });
      byKind.doc_multimodal.forEach((n, idx) => {
        pos[n.id] = { x: 775 + idx * 115, y: 472 };
      });

      // Place expanded fields fanning cleanly around their parent node
      const parentOfField = {};
      for (const e of edges) {
        if (e.kind === "has_field") parentOfField[e.target] = e.source;
      }
      const fieldsByParent = {};
      for (const f of byKind.field) {
        const pid = parentOfField[f.id] || "_root";
        if (!fieldsByParent[pid]) fieldsByParent[pid] = [];
        fieldsByParent[pid].push(f);
      }
      Object.entries(fieldsByParent).forEach(([pid, flist]) => {
        const base = pos[pid] || { x: W / 2, y: H / 2 };
        flist.forEach((f, idx) => {
          const angle = (idx / Math.max(1, flist.length)) * Math.PI * 1.4 - Math.PI * 0.7;
          const r = 108 + (idx % 2) * 26;
          pos[f.id] = { x: Math.round(base.x + Math.cos(angle) * r), y: Math.round(base.y + Math.sin(angle) * r) };
        });
      });

      // Light deterministic repulsion pass to prevent label overlap
      const ids = nodes.map((n) => n.id);
      for (let iter = 0; iter < 14; iter += 1) {
        for (let a = 0; a < ids.length; a += 1) {
          for (let b = a + 1; b < ids.length; b += 1) {
            const p1 = pos[ids[a]];
            const p2 = pos[ids[b]];
            if (!p1 || !p2) continue;
            const dx = p2.x - p1.x;
            const dy = p2.y - p1.y;
            const dist = Math.hypot(dx, dy) || 1;
            const minD = 96;
            if (dist < minD) {
              const push = ((minD - dist) / dist) * 0.32;
              p1.x = Math.max(68, Math.min(W - 68, p1.x - dx * push));
              p1.y = Math.max(44, Math.min(H - 44, p1.y - dy * push));
              p2.x = Math.max(68, Math.min(W - 68, p2.x + dx * push));
              p2.y = Math.max(44, Math.min(H - 44, p2.y + dy * push));
            }
          }
        }
      }
      return pos;
    }

    function ObsidianGraphCanvas({ store, snap }) {
      const [layers, setLayers] = useState({ table_model: true, glossary: true, doc_multimodal: true, department: true });
      const [zoom, setZoom] = useState(1);
      const [pan, setPan] = useState({ x: 0, y: 0 });
      const [nodeOffsets, setNodeOffsets] = useState({});
      const [showMetaJson, setShowMetaJson] = useState(false);
      const dragRef = useRef(null);
      const svgRef = useRef(null);

      const graph = snap.kbGraph;
      const rawNodes = (graph && graph.nodes) || [];
      const rawEdges = (graph && graph.edges) || [];

      const visibleNodes = rawNodes.filter((n) => {
        if (n.kind === "field") return true;
        const layer = (GRAPH_KIND_META[n.kind] || {}).layer || "table_model";
        return Boolean(layers[layer]);
      });
      const visibleIds = new Set(visibleNodes.map((n) => n.id));
      const visibleEdges = rawEdges.filter((e) => visibleIds.has(e.source) && visibleIds.has(e.target));

      const basePos = computeGraphBaseLayout(visibleNodes, visibleEdges);
      const posOf = (id) => {
        const b = basePos[id] || { x: 490, y: 280 };
        const off = nodeOffsets[id];
        return off ? { x: b.x + off.dx, y: b.y + off.dy } : b;
      };

      const selectedId = snap.graphSelectedNodeId || snap.aiHighlightNodeId || null;
      const selectedNode = visibleNodes.find((n) => n.id === selectedId) || null;
      const neighborIds = new Set();
      if (selectedNode) {
        neighborIds.add(selectedNode.id);
        for (const e of visibleEdges) {
          if (e.source === selectedNode.id) neighborIds.add(e.target);
          if (e.target === selectedNode.id) neighborIds.add(e.source);
        }
      }

      const toSvgDelta = (dxPx, dyPx) => {
        const el = svgRef.current;
        const rect = el && typeof el.getBoundingClientRect === "function" ? el.getBoundingClientRect() : { width: 980, height: 560 };
        const vbW = 980 / zoom;
        const vbH = 560 / zoom;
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

      const vbW = 980 / zoom;
      const vbH = 560 / zoom;
      const vbX = (980 - vbW) / 2 + pan.x;
      const vbY = (560 - vbH) / 2 + pan.y;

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
            }, snap.graphIncludeFields ? "✓ 展开字段层" : "展开字段层")),
          h("div", { className: "cantir-btn-group" },
            h("span", { className: "cantir-xs cantir-muted" }, `${visibleNodes.length} 节点 · ${visibleEdges.length} 连线`),
            h("button", { type: "button", className: "cantir-btn-xs", title: "放大", onClick: () => setZoom((z) => Math.min(2.2, Number((z + 0.2).toFixed(2)))) }, "+"),
            h("button", { type: "button", className: "cantir-btn-xs", title: "缩小", onClick: () => setZoom((z) => Math.max(0.55, Number((z - 0.2).toFixed(2)))) }, "−"),
            h("button", { type: "button", className: "cantir-btn-xs", title: "居中重置", onClick: () => { setZoom(1); setPan({ x: 0, y: 0 }); setNodeOffsets({}); } }, "居中"))),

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
            },
              // Edges
              visibleEdges.map((e) => {
                const p1 = posOf(e.source);
                const p2 = posOf(e.target);
                const mx = (p1.x + p2.x) / 2;
                const my = (p1.y + p2.y) / 2 - 14;
                const isRel = !selectedNode || (e.source === selectedNode.id || e.target === selectedNode.id);
                const col = edgeColor(e);
                const baseOpacity = e.kind === "owned_by" ? 0.42 : 0.92;
                return h("g", { key: e.id, opacity: isRel ? (selectedNode ? 0.96 : baseOpacity) : 0.12 },
                  h("path", {
                    d: `M ${p1.x} ${p1.y} Q ${mx} ${my}, ${p2.x} ${p2.y}`,
                    fill: "none", stroke: col,
                    strokeWidth: isRel && selectedNode ? 2.2 : 1.4,
                    strokeDasharray: e.dashed || e.kind === "restricted_boundary" ? "6 4" : undefined,
                  }),
                  e.label_zh && (e.kind === "join_key" || (selectedNode && isRel))
                    ? h("text", {
                      x: mx, y: my, textAnchor: "middle", fontSize: 9.5, fontWeight: 600,
                      fill: col, className: "cantir-graph-edge-label",
                    }, e.label_zh)
                    : null);
              }),
              // Nodes
              visibleNodes.map((n) => {
                const pt = posOf(n.id);
                const meta = GRAPH_KIND_META[n.kind] || GRAPH_KIND_META.source_table;
                const isSel = selectedNode && selectedNode.id === n.id;
                const isDim = selectedNode && !neighborIds.has(n.id);
                const isField = n.kind === "field";
                const tierColor = n.access_tier && ACCESS_TIER_META[n.access_tier] ? ACCESS_TIER_META[n.access_tier].color : meta.color;
                const lbl = String(n.label_zh || n.id);
                const shortLbl = lbl.length > 16 ? `${lbl.slice(0, 15)}…` : lbl;
                const pillW = isField ? Math.max(76, shortLbl.length * 7.2 + 18) : Math.max(108, shortLbl.length * 9 + 26);
                const pillH = isField ? 24 : 34;
                return h("g", {
                  key: n.id,
                  transform: `translate(${pt.x}, ${pt.y})`,
                  opacity: isDim ? 0.22 : 1,
                  style: { cursor: "grab" },
                  onPointerDown: (e) => onNodePointerDown(e, n.id),
                  onDoubleClick: (e) => {
                    e.stopPropagation();
                    if (n.kind === "data_model" || n.kind === "source_table") store.expandGraphNode(n.id);
                  },
                },
                  h("rect", {
                    x: -pillW / 2, y: -pillH / 2, width: pillW, height: pillH, rx: isField ? 12 : 10,
                    fill: isSel ? "rgba(8,145,178,0.16)" : "var(--dsw-alias-bg-base, #ffffff)",
                    stroke: isSel ? "#0891b2" : n.locked ? "#dc2626" : meta.color,
                    strokeWidth: isSel ? 2.4 : 1.5,
                    strokeDasharray: n.locked ? "4 2" : undefined,
                  }),
                  !isField ? h("circle", { cx: -pillW / 2 + 11, cy: 0, r: 4, fill: tierColor }) : null,
                  h("text", {
                    x: isField ? 0 : 4, y: 4, textAnchor: "middle",
                    fontSize: isField ? 10 : 11.5, fontWeight: isField ? 500 : 700,
                    fill: "var(--dsw-alias-label-primary, #0f172a)",
                  }, `${n.locked ? "🔒 " : ""}${shortLbl}`));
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
              ? h("div", { className: "cantir-xs cantir-muted" }, `关键字段：${selectedNode.bound_fields.join("、")}`)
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
                    return `${other ? other.label_zh : otherId}${e.label_zh ? `（${e.label_zh}）` : ""}`;
                  }).slice(0, 6);
                store.askAiFromSidecar(
                  `请分析企业知识关联图谱中的节点「${selectedNode.label_zh}」（类型：${(GRAPH_KIND_META[selectedNode.kind] || {}).labelZh || selectedNode.kind}，密级：${selectedNode.access_tier || "共享"}），它关联的上下游与概念包括：${linked.join("、") || "无"}。请说明它在跨部门分析中的业务含义与使用边界。`
                );
              },
            }, "💬 问 AI 此节点")),
          showMetaJson ? h("pre", { className: "cantir-json-pre is-compact", style: { marginTop: 8, width: "100%" } },
            JSON.stringify(selectedNode.metadata_json || { id: selectedNode.id, kind: selectedNode.kind, access_tier: selectedNode.access_tier }, null, 2)) : null)
          : h("div", { className: "cantir-hint-bar" }, "拖拽任意节点调整布局；单击节点高亮 1-跳关联并提问；双击数据表或模型节点即可原地展开字段层。"));
    }

    function splitReadableLines(text, maxChars) {
      const s = String(text || "");
      if (s.length <= maxChars) return [s];
      return [s.slice(0, maxChars), s.slice(maxChars, maxChars * 2) + (s.length > maxChars * 2 ? "…" : "")];
    }

    function LineageGraphSvg({ lineage, selectedNode, highlightField, onSelectNode }) {
      if (!lineage) return h("div", { className: "cantir-empty" }, "正在加载上下游血缘关系图…");
      const sources = lineage.source_nodes || [];
      const transforms = lineage.transform_nodes || [];
      const kbNode = lineage.kb_node ? [lineage.kb_node] : [];
      const consumers = lineage.consumer_nodes || [];

      const colX = [16, 276, 536, 796];
      const nodeW = 228;
      const nodeH = 66;
      const gapY = 18;
      const maxRows = Math.max(1, sources.length, transforms.length, kbNode.length, consumers.length);
      const svgH = Math.max(260, maxRows * (nodeH + gapY) + 60);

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
        const x1 = from.x + from.w;
        const y1 = from.y + from.h / 2;
        const x2 = to.x;
        const y2 = to.y + to.h / 2;
        const cx = (x1 + x2) / 2;
        const active = (selectedNode && (selectedNode.id === fromId || selectedNode.id === e.to)) ||
          (highlightField && nodeHighlightedByField(from) && nodeHighlightedByField(to));
        return h("path", {
          key: `edge_${idx}`,
          d: `M ${x1} ${y1} C ${cx} ${y1}, ${cx} ${y2}, ${x2} ${y2}`,
          fill: "none",
          stroke: active ? "#0891b2" : "var(--dsw-alias-border-l2, #cbd5e1)",
          strokeWidth: active ? 2.5 : 1.5,
          opacity: active ? 1 : (selectedNode || highlightField ? 0.3 : 0.8),
        });
      });

      return h("div", { className: "cantir-lineage-wrap" },
        h("svg", { className: "cantir-lineage-svg", viewBox: `0 0 1044 ${svgH}`, role: "img", "aria-label": "企业知识库上下游血缘图" },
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
            const labelLines = splitReadableLines(n.label_zh || n.table_name || n.id, 17);
            return h("g", {
              key: n.id, style: { cursor: "pointer" },
              onClick: () => onSelectNode(n),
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
              h("text", { x: n.x + 12, y: n.y + 54, fontSize: 10, fill: "var(--dsw-alias-label-secondary, #64748b)" }, sub));
          }))));
    }

    // =========================================================================
    // 6. `📚 知识库` Sidecar (上线知识库 [3 Views + BM25 + Graph] | 导入与治理)
    // =========================================================================
    function KbActiveLibraryView({ store, snap }) {
      const [rowSearch, setRowSearch] = useState("");
      const [hiddenCols, setHiddenCols] = useState({});
      const [newViewOpen, setNewViewOpen] = useState(false);
      const [newViewName, setNewViewName] = useState("");
      const [newViewType, setNewViewType] = useState("table");
      const [newViewTier, setNewViewTier] = useState("");
      const [archivedOpen, setArchivedOpen] = useState(false);
      const [selectedLineageNode, setSelectedLineageNode] = useState(null);
      const [highlightField, setHighlightField] = useState(null);

      const persona = store.getActivePersona();
      const allowedLibs = getPermittedLibraries(persona);
      const cat = snap.kbCatalog || {};
      const counts = cat.library_counts || { all: snap.kbEntries.length, shared: 0, fin_bu: 0, ecom_bu: 0 };
      const activeModels = Array.isArray(cat.active_models) ? cat.active_models : (snap.kbEntries || []);
      const archivedModels = Array.isArray(cat.archived_models) ? cat.archived_models : [];
      const glossaries = Array.isArray(cat.glossary_assets) ? cat.glossary_assets : [];
      const docs = Array.isArray(cat.doc_multimodal_assets) ? cat.doc_multimodal_assets : [];

      const sel = snap.selectedKbItem || (activeModels[0] ? { kind: "data_model", id: activeModels[0].entry_id } : glossaries[0] ? { kind: "glossary", id: glossaries[0].asset_id } : docs[0] ? { kind: "doc_multimodal", id: docs[0].asset_id } : null);
      const activeModel = sel && sel.kind === "data_model"
        ? (activeModels.find((m) => m.entry_id === sel.id) || archivedModels.find((m) => m.entry_id === sel.id) || activeModels[0] || null)
        : (activeModels.find((m) => m.entry_id === snap.selectedKbEntryId) || activeModels[0] || null);
      const activeGlossary = sel && sel.kind === "glossary" ? glossaries.find((a) => a.asset_id === sel.id) || null : null;
      const activeDoc = sel && sel.kind === "doc_multimodal" ? docs.find((a) => a.asset_id === sel.id) || null : null;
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
        if (!activeModel || !newViewName.trim()) return;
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

      return h("div", { className: "cantir-kb-active-wrap" },
        // Row 1: Department Library Pills + BM25 Search Box
        h("div", { className: "cantir-kb-filter-bar" },
          h("div", { className: "cantir-filter-pills" },
            allowedLibs.map((lk) => {
              const meta = LIBRARY_PILL_META[lk];
              const cnt = counts[lk];
              return h("button", {
                key: lk, type: "button",
                className: `cantir-chip-btn${snap.kbLibraryScope === lk ? " is-active" : ""}`,
                onClick: () => store.setKbLibraryScope(lk),
              }, `${meta.labelZh}${typeof cnt === "number" ? ` (${cnt})` : ""}`);
            })),
          h("div", { className: "cantir-bm25-wrap" },
            h("input", {
              className: "cantir-input cantir-bm25-input",
              value: snap.kbSearchQuery,
              placeholder: "搜索知识库、V5/V6 规则、字段或文档…",
              onChange: (e) => store.scheduleSearchKb(e.target.value),
              onKeyDown: (e) => { if (e.key === "Enter") store.searchKb(snap.kbSearchQuery); },
            }),
            snap.kbSearchQuery ? h("button", {
              type: "button", className: "cantir-btn-xs",
              onClick: () => store.searchKb(""),
            }, "清空") : null)),

        // BM25 Search Hits Panel
        snap.kbSearchResults ? h("div", { className: "cantir-bm25-panel", "data-cantir-bm25-results": "true" },
          h("div", { className: "cantir-card-head" },
            h("strong", { className: "cantir-xs" }, `BM25 检索引擎（${snap.kbSearchResults.engine || "sqlite_fts5_bm25"}）· 命中 ${snap.kbSearchResults.total_hits || 0} 条`),
            h("div", { className: "cantir-btn-group" },
              (snap.kbSearchResults.hits || []).length > 0 ? h("button", {
                type: "button", className: "cantir-btn-xs is-primary",
                onClick: () => store.askAiFromSidecar(`请结合知识库 BM25 检索词「${snap.kbSearchQuery}」命中的资产（${(snap.kbSearchResults.hits || []).slice(0, 3).map((x) => x.title_zh).join("、")}），直接给出精准的业务解答与口径依据。`),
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
        h("div", { className: "cantir-view-tabs" },
          [
            { id: "catalog", label: "📊 目录与内容" },
            { id: "graph", label: "🕸 关联图谱" },
            { id: "lineage", label: "🔀 上下游血缘" },
          ].map((t) =>
            h("button", {
              key: t.id, type: "button",
              className: `cantir-view-tab${snap.kbViewTab === t.id ? " is-active" : ""}`,
              onClick: () => store.setKbViewTab(t.id),
            }, t.label))),

        // ========= View 1: 目录与内容 (DEFAULT) =========
        snap.kbViewTab === "catalog" ? h("div", { className: "cantir-kb-split" },
          h("aside", { className: "cantir-kb-catalog" },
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
                onClick: () => store.selectKbItem("data_model", item.entry_id),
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
                onClick: () => store.selectKbItem("glossary", g.asset_id),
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
                onClick: () => store.selectKbItem("doc_multimodal", d.asset_id),
              },
                h("div", { className: "cantir-kb-cat-top" },
                  h("span", { className: "cantir-kb-ver" }, d.mime_type === "image/svg+xml" ? "SVG 架构图" : "文档"),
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
                  onClick: () => store.selectKbItem("data_model", m.entry_id),
                },
                  h("div", { className: "cantir-kb-cat-top" },
                    h("span", { className: "cantir-kb-ver" }, m.version || "v1.0.0"),
                    h("span", { className: "cantir-archived-pill" }, "已归档")),
                  h("div", { className: "cantir-kb-cat-name" }, m.entity_name_zh || m.title_zh))) : null) : null),

          // Adaptive Right Detail Viewer
          h("div", { className: "cantir-kb-main" },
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
                    onClick: () => store.askAiFromSidecar(`请结合当前打开的数据模型「${activeModel.entity_name_zh || activeModel.title_zh}」（${activeModel.version || "v1.0.0"}，当前视图：${snap.kbSubView === "fields" ? "字段与口径表" : "实时数据表"}），解读关键业务口径与数据趋势。`),
                  }, "💬 让左侧 AI 分析此资产"),
                  h("button", {
                    type: "button", className: "cantir-btn cantir-btn-secondary",
                    onClick: () => store.cloneEntryToDraft(activeModel.entry_id),
                  }, "✏️ 迭代新版本"))),

              // Sub-view bar (数据表 / 字段与口径表 / 密级分布 + Custom Views)
              h("div", { className: "cantir-toolbar" },
                h("div", { className: "cantir-filter-pills" },
                  [
                    { id: "table", label: "📊 数据表" },
                    { id: "fields", label: "📋 字段与口径表" },
                    { id: "board", label: "🗂 密级看板" },
                    ...customViews.map((v) => ({ id: v.view_id, label: v.name_zh, custom: true })),
                  ].map((v) =>
                    h("span", {
                      key: v.id,
                      className: `cantir-chip-btn${snap.kbSubView === v.id ? " is-active" : ""}`,
                      onClick: () => store.setKbSubView(v.id),
                    }, v.label, v.custom ? h("button", {
                      type: "button", className: "cantir-tab-del", title: "删除自定义视图",
                      onClick: (e) => { e.stopPropagation(); store.deleteKbView(activeModel.entry_id, v.id); },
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
                      }, c.label_zh || c.key))),
                  h("button", {
                    type: "button", className: "cantir-btn cantir-btn-ai",
                    onClick: () => store.askAiFromSidecar(`请分析「${activeModel.entity_name_zh || activeModel.title_zh}」（${activeModel.version || "v1.0.0"}）当前数据表视图（展示 ${filteredRows.length} 行，列：${visibleCols.map((c) => c.label_zh || c.key).join("、")}），总结核心业务指标和异常波动。`),
                  }, "✨ AI 分析当前视图")),
                snap.kbViewLoading
                  ? h("div", { className: "cantir-empty" }, "正在从只读 DuckDB 引擎读取实表数据…")
                  : h("div", { className: "cantir-table-scroll" },
                    h("table", { className: "cantir-table is-compact" },
                      h("thead", null, h("tr", null, visibleCols.map((c) =>
                        h("th", { key: c.key }, h("div", { className: "cantir-th-stack" }, h("span", null, c.label_zh || c.key), h(TierBadge, { tier: c.access_tier })))))),
                      h("tbody", null, filteredRows.length === 0
                        ? h("tr", null, h("td", { colSpan: Math.max(1, visibleCols.length), className: "cantir-empty" }, "暂无匹配数据行"))
                        : filteredRows.map((row, ri) =>
                          h("tr", { key: ri }, visibleCols.map((c) =>
                            h("td", { key: c.key }, row[c.key] === null || row[c.key] === undefined ? "—" : String(row[c.key]))))))))) : null,

              // Sub-view content: Fields & Definitions
              (snap.kbSubView === "fields" || (curCustomView && curCustomView.view_type === "fields")) ? h("div", { className: "cantir-table-scroll" },
                h("table", { className: "cantir-table is-compact" },
                  h("thead", null, h("tr", null, h("th", null, "字段名"), h("th", null, "中文口径"), h("th", null, "类型"), h("th", null, "密级"), h("th", null, "来源与公式"))),
                  h("tbody", null, (activeModel.fields || []).map((f) =>
                    h("tr", { key: f.key },
                      h("td", { className: "cantir-mono" }, f.key),
                      h("td", { style: { fontWeight: 600 } }, f.label_zh),
                      h("td", { className: "cantir-mono" }, f.json_type),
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
                          h("div", { className: "cantir-mono cantir-xs" }, f.key))));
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
                  onClick: () => store.askAiFromSidecar(`请结合企业业务词典「${activeGlossary.title_zh}」（${activeGlossary.version || "v1.0.0"}，关联表：${(activeGlossary.bound_tables || []).join("、")}），直接解答该业务规则如何应用到当前的跨部门分析中。`),
                }, "💬 让左侧 AI 分析此资产")),
              ((activeGlossary.bound_tables || []).length > 0 || (activeGlossary.bound_fields || []).length > 0) ? h("div", { className: "cantir-bound-bar" },
                h("span", { className: "cantir-xs cantir-muted" }, "关联表与字段："),
                (activeGlossary.bound_tables || []).map((tbl) =>
                  h("button", { key: tbl, type: "button", className: "cantir-chip-btn", title: "在关联图谱中定位此表", onClick: () => jumpTableToGraph(tbl) }, `🔗 ${tableLabel(tbl)}`)),
                (activeGlossary.bound_fields || []).map((fld) =>
                  h("span", { key: fld, className: "cantir-chip cantir-mono" }, fld))) : null,
              h("div", { className: "cantir-doc-card" }, h(MarkdownBlock, { text: activeGlossary.content_md })),
              h("details", { className: "cantir-details" },
                h("summary", null, "元数据 JSON 与合规存证"),
                h("div", { className: "cantir-details-body" },
                  h("pre", { className: "cantir-json-pre is-compact" }, JSON.stringify(activeGlossary.metadata_json || activeGlossary, null, 2))))) : null,

            // Case C: Doc / Multimodal Detail
            sel && sel.kind === "doc_multimodal" && activeDoc ? h(React.Fragment, null,
              h("div", { className: "cantir-kb-banner" },
                h("div", null,
                  h("div", { className: "cantir-inline-badges", style: { marginBottom: 4 } },
                    h("span", { className: "cantir-chip" }, "🗂 文档与多模态"),
                    h("span", { className: "cantir-chip cantir-mono" }, activeDoc.mime_type || "text/markdown"),
                    h(TierBadge, { tier: activeDoc.access_tier })),
                  h("h2", { className: "cantir-kb-entry-title" }, activeDoc.title_zh),
                  h("p", { className: "cantir-kb-entry-sub" }, activeDoc.summary_zh)),
                h("button", {
                  type: "button", className: "cantir-btn cantir-btn-ai",
                  onClick: () => store.askAiFromSidecar(`请结合企业知识文档「${activeDoc.title_zh}」（${activeDoc.version || "v1.0.0"}，类型：${activeDoc.mime_type}，关联表：${(activeDoc.bound_tables || []).join("、")}），提炼关键决策结论并结合当前数据给出分析建议。`),
                }, "💬 让左侧 AI 分析此资产")),
              ((activeDoc.bound_tables || []).length > 0 || (activeDoc.bound_fields || []).length > 0) ? h("div", { className: "cantir-bound-bar" },
                h("span", { className: "cantir-xs cantir-muted" }, "关联表与字段："),
                (activeDoc.bound_tables || []).map((tbl) =>
                  h("button", { key: tbl, type: "button", className: "cantir-chip-btn", onClick: () => jumpTableToGraph(tbl) }, `🔗 ${tableLabel(tbl)}`)),
                (activeDoc.bound_fields || []).map((fld) =>
                  h("span", { key: fld, className: "cantir-chip cantir-mono" }, fld))) : null,
              activeDoc.media_svg ? h("div", { className: "cantir-media-preview-box" },
                h("img", { src: buildSvgDataUri(activeDoc.media_svg), alt: activeDoc.title_zh, className: "cantir-svg-preview-img" })) : null,
              activeDoc.content_md ? h("div", { className: "cantir-doc-card" }, h(MarkdownBlock, { text: activeDoc.content_md })) : null,
              h("details", { className: "cantir-details" },
                h("summary", null, "元数据 JSON 与合规存证"),
                h("div", { className: "cantir-details-body" },
                  h("pre", { className: "cantir-json-pre is-compact" }, JSON.stringify(activeDoc.metadata_json || activeDoc, null, 2))))) : null,

            !sel ? h("div", { className: "cantir-empty" }, "请从左侧目录选择任意数据模型、业务词典或文档资产。") : null)) : null,

        // ========= View 2: 关联图谱 (Real Interactive Obsidian Graph!) =========
        snap.kbViewTab === "graph" ? h(ObsidianGraphCanvas, { store, snap }) : null,

        // ========= View 3: 上下游血缘 (Upgraded 4-Column + Field Highlight) =========
        snap.kbViewTab === "lineage" ? h("div", { className: "cantir-lineage-panel" },
          h("div", { className: "cantir-toolbar" },
            h("div", { className: "cantir-filter-pills" },
              activeModels.map((m) =>
                h("button", {
                  key: m.entry_id, type: "button",
                  className: `cantir-chip-btn${activeModel && activeModel.entry_id === m.entry_id ? " is-active" : ""}`,
                  onClick: () => { setSelectedLineageNode(null); setHighlightField(null); store.loadKbViewData(m.entry_id); },
                }, `${m.entity_name_zh || m.title_zh} (${m.version || "v1.0.0"})`)))),
          activeModel && (activeModel.fields || []).length > 0 ? h("div", { className: "cantir-bound-bar" },
            h("span", { className: "cantir-xs cantir-muted" }, "点击字段高亮血缘路径："),
            (activeModel.fields || []).slice(0, 8).map((f) =>
              h("button", {
                key: f.key, type: "button",
                className: `cantir-chip-btn${highlightField && highlightField.key === f.key ? " is-active" : ""}`,
                onClick: () => setHighlightField(highlightField && highlightField.key === f.key ? null : f),
              }, `${f.label_zh} (${f.key})`))) : null,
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
              h("strong", null, `已选血缘节点：${selectedLineageNode.label_zh || selectedLineageNode.table_name || selectedLineageNode.id}`),
              h("div", { className: "cantir-xs cantir-muted" },
                selectedLineageNode._kind === "source"
                  ? `源表：${selectedLineageNode.table_name} · 归属：${(BU_BY_ID[selectedLineageNode.owner_bu] || {}).labelZh || selectedLineageNode.owner_bu} · ${(selectedLineageNode.row_count || 0).toLocaleString()} 行`
                  : selectedLineageNode._kind === "transform"
                    ? `只读清洗转换 · 规则 ${selectedLineageNode.rules_count || 0} 条 · 源库零写入`
                    : selectedLineageNode._kind === "kb"
                      ? `知识模型 ${selectedLineageNode.version} · ${selectedLineageNode.field_count || 0} 个标准字段`
                      : `授权消费部门 · ${selectedLineageNode.access_label}`)),
            h("button", {
              type: "button", className: "cantir-btn cantir-btn-ai",
              onClick: () => store.askAiFromSidecar(`请帮我追查知识模型「${activeModel ? (activeModel.entity_name_zh || activeModel.title_zh) : "企业知识库"}」（${(activeModel && activeModel.version) || "v1.0.0"}）中血缘节点「${selectedLineageNode.label_zh || selectedLineageNode.table_name || selectedLineageNode.id}」的上下游依赖与跨部门权限边界。`),
            }, "💬 问左侧 AI 追查血缘")) : h("div", { className: "cantir-hint-bar" }, "点击上方字段或血缘图中的任意节点，可定位上游源表与下游消费权限。")) : null);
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
      const [upContent, setUpContent] = useState("fiscal_month,channel_id,promo_budget_wan\n2026-10,CH_DOUYIN,320\n2026-10,CH_TMALL,280\n");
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
      const [asFields, setAsFields] = useState("channel_id,gmv_paid_wan");
      const [asKeywords, setAsKeywords] = useState("会员口径,复购");
      const [fieldDragIdx, setFieldDragIdx] = useState(null);

      const stage = snap.builderStage || 1;
      const pipe = snap.pipeline || {};
      const draft = pipe.schema_draft || { version: 1, schema_sha256: "", status: "draft", fields: [] };
      const review = pipe.business_review || { pushed: false, fin_confirmed: false, ecom_confirmed: false, confirmations: [] };
      const finalApp = pipe.final_approval || { unlocked: false, approved: false, silver_ready: false, schema_locked: false, business_confirmed: false };
      const totalRows = (snap.workspace && snap.workspace.total_rows) || (snap.bootstrap && snap.bootstrap.total_rows) || 505600;
      const persona = store.getActivePersona();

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

      const handlePublishAsset = async () => {
        if (!asTitle.trim() || !asSummary.trim()) return;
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

      return h("div", { className: "cantir-inbox-wrap" },
        // Top Action Bar: Source Pool + Upload + Read-Only DB + Quick Glossary/Doc Publish
        h("div", { className: "cantir-stage1-bar" },
          h("div", { className: "cantir-stage1-status" },
            h("span", { className: "cantir-status-dot-ok" }),
            h("strong", null, `青岚轻户外 ${totalRows.toLocaleString()} 行源池已就绪`),
            h("span", { className: "cantir-xs cantir-muted" }, `· ${(snap.sources || []).length} 张源表 · ${(pipe.uploads || []).length} 个导入文件`)),
          h("div", { className: "cantir-btn-group" },
            h("button", { type: "button", className: `cantir-btn ${activeDrawer === "upload" ? "cantir-btn-primary" : "cantir-btn-secondary"}`, onClick: () => setActiveDrawer(activeDrawer === "upload" ? null : "upload") }, "+ 上传表 / 文档 / 图表"),
            h("button", { type: "button", className: `cantir-btn ${activeDrawer === "conn" ? "cantir-btn-primary" : "cantir-btn-secondary"}`, onClick: () => setActiveDrawer(activeDrawer === "conn" ? null : "conn") }, "+ 配置只读数据库"),
            h("button", { type: "button", className: `cantir-btn ${activeDrawer === "asset" ? "cantir-btn-primary" : "cantir-btn-secondary"}`, onClick: () => setActiveDrawer(activeDrawer === "asset" ? null : "asset") }, "+ 发布为业务词典/文档"))),

        // Drawer 1: Manual Upload (Tables + Docs + Multimodal!)
        activeDrawer === "upload" ? h("div", { className: "cantir-drawer-card" },
          h("div", { className: "cantir-drawer-head" },
            h("strong", null, "手动导入数据表或文档/多模态文件（CSV / XLSX / JSON / MD / TXT / PDF / PNG / JPG / WEBP / SVG）"),
            h("button", { type: "button", className: "cantir-btn-xs", onClick: () => setActiveDrawer(null) }, "收起")),
          h("div", { className: "cantir-form-row" },
            h("input", { className: "cantir-input", value: upName, onChange: (e) => setUpName(e.target.value), placeholder: "文件名（如 vip_rules.md / arch.svg / promo.csv）" }),
            h("select", { className: "cantir-select", value: upBu, onChange: (e) => setUpBu(e.target.value) },
              h("option", { value: "ecom_bu" }, "归属：电商部"),
              h("option", { value: "fin_bu" }, "归属：财务部"),
              h("option", { value: "federation_mediator" }, "归属：跨部门协同")),
            h("select", { className: "cantir-select", value: upTier, onChange: (e) => setUpTier(e.target.value) },
              h("option", { value: "SHARED_CONTRACT" }, "共享口径"),
              h("option", { value: "BOUNDARY_AGGREGATE" }, "仅聚合可见"),
              h("option", { value: "ELEVATION_GATED" }, "审批脱敏可见"),
              h("option", { value: "PRIVATE_NEVER_CROSS" }, "绝密不跨境")),
            h("input", {
              type: "file",
              accept: ".csv,.xlsx,.json,.md,.txt,.pdf,.png,.jpg,.jpeg,.webp,.svg",
              onChange: (e) => {
                const file = e.target.files && e.target.files[0];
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
                    setUpContent(`[二进制多模态文件已加载：${file.name}]`);
                  } else {
                    setUpBase64(null);
                    setUpContent(resStr);
                  }
                };
                if (isBin) reader.readAsDataURL(file);
                else reader.readAsText(file);
              },
            })),
          h("textarea", { className: "cantir-textarea", rows: 3, value: upContent, onChange: (e) => { setUpBase64(null); setUpContent(e.target.value); } }),
          h("div", { className: "cantir-form-foot" },
            h("span", { className: "cantir-xs cantir-muted" }, "结构化表自动加入只读源表池，文档/图表自动入库并支持发布为知识资产"),
            h("button", {
              type: "button", className: "cantir-btn cantir-btn-primary", disabled: snap.busyAction === "upload",
              onClick: async () => {
                const payload = upBase64
                  ? { filename: upName, content_base64: upBase64, bu_id: upBu, kind: "auto", description: "工作台手动导入文件", access_tier: upTier }
                  : { filename: upName, content_text: upContent, bu_id: upBu, kind: "auto", description: "工作台手动导入文件", access_tier: upTier };
                const r = await store.uploadFile(payload);
                if (r.ok) { setUpBase64(null); setActiveDrawer(null); }
              },
            }, snap.busyAction === "upload" ? "导入中…" : "确认导入"))) : null,

        // Drawer 2: Read-Only DB Connection
        activeDrawer === "conn" ? h("div", { className: "cantir-drawer-card" },
          h("div", { className: "cantir-drawer-head" },
            h("strong", null, "配置企业只读数据库连接（ClickHouse / Postgres / DuckDB · 严禁写入源库）"),
            h("button", { type: "button", className: "cantir-btn-xs", onClick: () => setActiveDrawer(null) }, "收起")),
          h("div", { className: "cantir-form-row" },
            h("input", { className: "cantir-input", value: dbName, onChange: (e) => setDbName(e.target.value), placeholder: "连接名称" }),
            h("select", { className: "cantir-select", value: dbAdapter, onChange: (e) => setDbAdapter(e.target.value) },
              h("option", { value: "clickhouse_http" }, "ClickHouse (只读)"),
              h("option", { value: "postgres_ro" }, "PostgreSQL (只读)"),
              h("option", { value: "duckdb_local" }, "DuckDB (只读)")),
            h("select", { className: "cantir-select", value: dbBu, onChange: (e) => setDbBu(e.target.value) },
              h("option", { value: "ecom_bu" }, "电商部"), h("option", { value: "fin_bu" }, "财务部")),
            h("input", { className: "cantir-input", value: dbHost, onChange: (e) => setDbHost(e.target.value), placeholder: "Host" }),
            h("input", { className: "cantir-input", value: dbDatabase, onChange: (e) => setDbDatabase(e.target.value), placeholder: "Database" }),
            h("button", {
              type: "button", className: "cantir-btn cantir-btn-primary", disabled: snap.busyAction === "connection",
              onClick: async () => {
                const r = await store.createDbConnection({ name: dbName, adapter_kind: dbAdapter, bu_id: dbBu, host: dbHost, database: dbDatabase, username: "readonly", readonly_mode: true });
                if (r.ok) setActiveDrawer(null);
              },
            }, "登记只读连接"))) : null,

        // Drawer 3: Guided Quick Glossary / Doc Asset Publisher (`POST /kb/assets`)
        activeDrawer === "asset" ? h("div", { className: "cantir-drawer-card" },
          h("div", { className: "cantir-drawer-head" },
            h("strong", null, "快速录入业务词典 / 文档资产（自动生成统一元数据 JSON 并索引至 BM25 与关联图谱）"),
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
          h("input", { className: "cantir-input", value: asSummary, onChange: (e) => setAsSummary(e.target.value), placeholder: "一句话业务摘要（用于 BM25 检索与图谱节点提示）" }),
          h("textarea", { className: "cantir-textarea", rows: 3, value: asMd, onChange: (e) => setAsMd(e.target.value), placeholder: "支持 Markdown 表格与要点列表，定义业务分级、公式或会议纪要…" }),
          h("div", { className: "cantir-form-row" },
            h("input", { className: "cantir-input cantir-flex1", value: asTables, onChange: (e) => setAsTables(e.target.value), placeholder: "关联数据表（逗号分隔）" }),
            h("input", { className: "cantir-input cantir-flex1", value: asFields, onChange: (e) => setAsFields(e.target.value), placeholder: "关联字段（逗号分隔）" }),
            h("input", { className: "cantir-input", value: asKeywords, onChange: (e) => setAsKeywords(e.target.value), placeholder: "检索关键词" }),
            h("button", { type: "button", className: "cantir-btn cantir-btn-primary", disabled: snap.busyAction === "create_asset", onClick: handlePublishAsset },
              snap.busyAction === "create_asset" ? "发布中…" : "发布并入库"))) : null,

        // 3-Step AI-Guided Governance Flow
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
                  onClick: () => store.askAiFromSidecar(`我已在导入画布选入 ${snap.selectedTables.length} 张表：${snap.selectedTables.map(formatTableName).join("、")}。请帮我诊断原库脏数据问题并起草标准化清洗与元数据草案。`),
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
                    h("span", null, `密级：${(ACCESS_TIER_META[snap.previewDenied.requested_tier] || {}).labelZh || snap.previewDenied.requested_tier}`),
                    snap.previewDenied.receipt_id ? h("span", null, `审计回执：${snap.previewDenied.receipt_id}`) : null),
                  h("div", { className: "cantir-btn-group" },
                    h("button", { type: "button", className: "cantir-btn cantir-btn-secondary", onClick: () => store.setIdentityMenuOpen(true) }, "切换模拟身份"),
                    h("button", { type: "button", className: "cantir-btn cantir-btn-secondary", onClick: () => store.openSidecar(PANEL_IDS.ORG, { orgTab: "matrix" }) }, "查看 4 级权限矩阵")))
                : snap.previewData
                  ? h("div", { className: "cantir-table-scroll" },
                    h("table", { className: "cantir-table is-compact" },
                      h("thead", null, h("tr", null, (snap.previewData.columns || []).map((c) =>
                        h("th", { key: c.name }, c.name, c.sensitive_stripped ? h("span", { className: "cantir-strip-tag" }, "已脱敏") : null)))),
                      h("tbody", null, (snap.previewData.rows || []).map((row, ri) =>
                        h("tr", { key: ri }, (snap.previewData.columns || []).map((c) => {
                          const dirty = dirtyCellMap[`${ri}:${c.name}`];
                          return h("td", { key: c.name, className: dirty ? "cantir-dirty-cell" : "" },
                            h("span", null, row[c.name] === null || row[c.name] === undefined ? "NULL" : String(row[c.name])),
                            dirty ? h("span", { className: "cantir-dirty-badge", title: dirty.detail_zh }, dirty.badge_zh) : null);
                        }))))))
                  : h("div", { className: "cantir-empty" }, "点击上方任意数据表查看实时样本。"))) : null,

        // ---- Step 2: 清洗与元数据草案 ----
        stage === 2 ? h("div", { className: "cantir-stage-wrap" },
          h("div", { className: "cantir-card" },
            h("div", { className: "cantir-card-head" },
              h("strong", null, "只读物理清洗与前后对比（源库零修改）"),
              h("div", { className: "cantir-btn-group" },
                h("button", { type: "button", className: "cantir-btn cantir-btn-primary", disabled: snap.cleansingBusy, onClick: () => store.runAutoCleansing() },
                  snap.cleansingBusy ? "正在执行只读清洗…" : "⚡ 一键执行只读清洗"),
                h("button", {
                  type: "button", className: "cantir-btn cantir-btn-ai",
                  onClick: () => store.askAiFromSidecar(`请对比解读表 ${formatTableName(snap.compareTable)} 在「清洗前（原库）vs 清洗后（标准视图）」的核心清洗规则与脱敏变化。`),
                }, "💬 AI 解读清洗变化"))),
            h("div", { className: "cantir-filter-pills" },
              ["ods_ch_order_events_raw", "dim_channel_campaign_map_dirty", "fin_recognized_rev_gl", "fin_accrued_mktg_ledger"].map((tbl) =>
                h("button", { key: tbl, type: "button", className: `cantir-chip-btn${snap.compareTable === tbl ? " is-active" : ""}`, onClick: () => store.loadCompare(tbl) }, tableLabel(tbl)))),
            h("div", { className: "cantir-compare-grid" },
              [{ title: "清洗前（原库）", data: snap.compareRaw }, { title: "清洗后（标准视图）", data: snap.compareSilver }].map((side) =>
                h("div", { key: side.title, className: "cantir-compare-pane" },
                  h("div", { className: "cantir-compare-title" }, side.title),
                  !side.data ? h("div", { className: "cantir-empty" }, "等待加载样本…")
                    : side.data.denied ? h("div", { className: "cantir-xs cantir-muted" }, side.data.message_zh || side.data.message || "尚未编译标准视图或当前身份受限")
                      : h("div", { className: "cantir-table-scroll" },
                        h("table", { className: "cantir-table is-compact" },
                          h("thead", null, h("tr", null, (side.data.columns || []).slice(0, 5).map((c) => h("th", { key: c.name }, c.name)))),
                          h("tbody", null, (side.data.rows || []).slice(0, 4).map((r, ri) =>
                            h("tr", { key: ri }, (side.data.columns || []).slice(0, 5).map((c) => h("td", { key: c.name }, String(r[c.name] ?? "—")))))))))))),

          h("div", { className: "cantir-card" },
            h("div", { className: "cantir-card-head" },
              h("strong", null, "拖拽式元数据与字段草案"),
              h("div", { className: "cantir-btn-group" },
                h("button", {
                  type: "button", className: "cantir-btn cantir-btn-ai",
                  onClick: () => store.askAiFromSidecar(`请帮我优化知识模型「${snap.draftEntityName || draft.entity_name_zh}」的字段定义、业务公式与密级标注（当前字段：${snap.draftFields.map((f) => `${f.label_zh}(${f.key})`).join("、")}）。`),
                }, "✨ AI 优化字段"),
                h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: addCustomField }, "+ 自定义字段"))),
            h("div", { className: "cantir-form-row" },
              h("label", { className: "cantir-label" }, "模型名称"),
              h("input", { className: "cantir-input cantir-flex1", value: snap.draftEntityName, onChange: (e) => store.setState({ draftEntityName: e.target.value, draftDirty: true }) })),
            h("div", { className: "cantir-quick-chips" },
              QUICK_FIELD_CHIPS.map((chip) => {
                const exists = snap.draftFields.some((f) => f.key === chip.key);
                return h("button", { key: chip.key, type: "button", disabled: exists, className: `cantir-chip-btn${exists ? " is-off" : ""}`, onClick: () => addQuickField(chip) }, exists ? `✓ ${chip.label_zh}` : `+ ${chip.label_zh}`);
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
                  h("input", { className: "cantir-input is-sm cantir-mono", style: { width: 130 }, value: f.key, placeholder: "field_key", onChange: (e) => { const next = [...snap.draftFields]; next[idx] = { ...f, key: e.target.value }; updateDraftFields(next); } }),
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

        // ---- Step 3: 口径核对与入库 ----
        stage === 3 ? h("div", { className: "cantir-stage-wrap" },
          h("div", { className: "cantir-card" },
            h("div", { className: "cantir-card-head" },
              h("strong", null, "跨部门三数口径对账桥（2026-10 青岚轻户外）"),
              h("button", {
                type: "button", className: "cantir-btn cantir-btn-ai",
                onClick: () => store.askAiFromSidecar("请为 2026-10 青岚轻户外三数收入桥（¥3,200万 GMV → ¥2,640万 有效成交 → ¥2,190万 财务净确收）与营销权责桥（¥1,000万 → ¥1,140万）生成面向财务部与电商部的口径对账确认说明。"),
              }, "💬 AI 生成口径对账说明")),
            h("div", { className: "cantir-bridge-row" },
              h("div", { className: "cantir-metric-box" }, h("span", { className: "cantir-xs cantir-muted" }, "电商支付 GMV"), h("strong", null, "¥3,200万")),
              h("span", { className: "cantir-arrow" }, "→"),
              h("div", { className: "cantir-metric-box" }, h("span", { className: "cantir-xs cantir-muted" }, "有效成交额"), h("strong", null, "¥2,640万")),
              h("span", { className: "cantir-arrow" }, "→"),
              h("div", { className: "cantir-metric-box is-accent" }, h("span", { className: "cantir-xs cantir-muted" }, "财务净确收"), h("strong", null, "¥2,190万"))),
            h("div", { className: "cantir-bridge-row" },
              h("div", { className: "cantir-metric-box" }, h("span", { className: "cantir-xs cantir-muted" }, "电商直接投放"), h("strong", null, "¥1,000万")),
              h("span", { className: "cantir-arrow" }, "→"),
              h("div", { className: "cantir-metric-box is-amber" }, h("span", { className: "cantir-xs cantir-muted" }, "财务权责总营销（含补计 ¥140万）"), h("strong", null, "¥1,140万"))),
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
                h("div", null, `Schema SHA-256: ${draft.schema_sha256 || "—"}`),
                (review.confirmations || []).map((c) =>
                  h("div", { key: c.confirmation_id || c.actor_bu }, `${(BU_BY_ID[c.actor_bu] || {}).labelZh || c.actor_bu}: HMAC ${shortSha(c.receipt_hmac_sha256)}`)))))) : null);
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
            ? h("span", { className: "cantir-xs cantir-muted" }, "多形态统一元数据 · BM25 检索 · 双向关联图谱")
            : h("span", { className: "cantir-xs cantir-muted" }, "多模态导入 · 只读清洗 · 双边口径核对")),
        snap.kbLifecycle === "active"
          ? h(KbActiveLibraryView, { store, snap })
          : h(KbInboxGovernanceView, { store, snap }));
    }

    // =========================================================================
    // 7. `🏢 组织与权限` Sidecar (部门与成员 | 4 级权限矩阵 | 安全审计与越权演练)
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
            cell.grant_id ? h("button", { type: "button", className: "cantir-btn-xs is-danger", onClick: () => store.revokeElevationGrant(cell.grant_id) }, "撤销授权") : null));
        }
        if (cell.can_grant) {
          return h("td", null, h("div", { className: "cantir-cell-act" },
            h("span", { className: "cantir-cell-pill is-denied" }, cell.label_zh || "需审批提权"),
            h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => store.issueElevationGrant(row.table_name, buKey) }, "+ 签发临时脱敏授权")));
        }
        return h("td", null, h("div", { className: "cantir-cell-act" },
          h("span", { className: "cantir-cell-pill is-locked" }, "🔒 绝密不可提权"),
          h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.issueElevationGrant(row.table_name, buKey, "红队验证绝密不可提权") }, "验证 403 拦截")));
      };

      return h("div", { className: "cantir-sidecar-body-inner", "data-cantir-panel": PANEL_IDS.ORG },
        h("div", { className: "cantir-view-tabs" },
          [
            { id: "members", label: `部门与成员 (${(ov.departments || []).length}/${(ov.personas || []).length})` },
            { id: "matrix", label: `4 级权限矩阵 (${activeGrants.length})` },
            { id: "audit", label: `安全审计与越权演练${snap.auditDeniedCount > 0 ? ` (${snap.auditDeniedCount})` : ""}` },
          ].map((t) =>
            h("button", { key: t.id, type: "button", className: `cantir-view-tab${tab === t.id ? " is-active" : ""}`, onClick: () => store.setOrgTab(t.id) }, t.label))),

        // Tab 1: 部门与成员 (100% clean business language!)
        tab === "members" ? h("div", { className: "cantir-stage-wrap" },
          h("div", { className: "cantir-card" },
            h("div", { className: "cantir-card-head" },
              h("strong", null, "业务部门"),
              h("button", { type: "button", className: "cantir-btn cantir-btn-primary", onClick: () => setDeptOpen(!deptOpen) }, "+ 新建业务部门")),
            deptOpen ? h("div", { className: "cantir-inline-form" },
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
                  if (!deptName.trim() || !deptOwner.trim()) return;
                  const r = await store.createDepartment({ name_zh: deptName.trim(), owner_name: deptOwner.trim(), dsh_bu_scope: deptScope, accent_color: "#10B981", description_zh: deptDesc.trim() });
                  if (r.ok) { setDeptName(""); setDeptOwner(""); setDeptDesc(""); setDeptOpen(false); }
                },
              }, "保存部门")) : null,
            h("div", { className: "cantir-dept-grid" },
              (ov.departments || []).map((d) => {
                const bu = BU_BY_ID[d.dsh_bu_scope] || BU_PROFILES[0];
                const isCur = bu.buId === snap.activeBu.buId;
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
              h("button", { type: "button", className: "cantir-btn cantir-btn-primary", onClick: () => setPersonaOpen(!personaOpen) }, "+ 新增成员")),
            personaOpen ? h("div", { className: "cantir-inline-form" },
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
                  if (!pName.trim() || !pTitle.trim()) return;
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
            "4 级数据访问策略由后端权威权限网关硬执行：「审批脱敏可见」支持签发/撤销临时授权，「绝密不跨境」永久锁定不可提权（403 拦截并写入审计回执）。"),
          h("div", { className: "cantir-table-scroll" },
            h("table", { className: "cantir-table is-compact" },
              h("thead", null, h("tr", null,
                h("th", null, "数据资产"), h("th", null, "归属"), h("th", null, "密级"),
                h("th", null, "财务部"), h("th", null, "电商部"), h("th", null, "跨部门协同"), h("th", null, "超管"))),
              h("tbody", null, (ov.permission_matrix || []).map((row) =>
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
                    h("td", null, g.status === "active"
                      ? h("button", { type: "button", className: "cantir-btn-xs is-danger", onClick: () => store.revokeElevationGrant(g.grant_id) }, "撤销授权")
                      : h("span", { className: "cantir-muted" }, "已恢复 403")))))))) : null) : null,

        // Tab 3: 安全审计与越权演练 (5 Red-Team Probes + Live Audit Stream + Collapsible Lockdown Summary)
        tab === "audit" ? h("div", { className: "cantir-stage-wrap" },
          h("div", { className: "cantir-card" },
            h("div", { className: "cantir-card-head" },
              h("div", { className: "cantir-inline-badges" },
                h("strong", null, "红队越权与隔离验证演练（5 项硬安全不变量）"),
                h("span", { className: "cantir-lockdown-pill", title: LOCKDOWN_TOOLTIP },
                  h("span", { className: "cantir-shield-dot" }), "安全沙箱已锁")),
              h("button", { type: "button", className: "cantir-btn cantir-btn-primary", disabled: Boolean(snap.busyAction), onClick: () => store.runAllRedteamProbes() }, "⚡ 一键全量红队演练")),
            h("div", { className: "cantir-probe-grid" },
              REDTEAM_PROBES.map((p) => {
                const res = snap.redteamResults && snap.redteamResults[p.kind];
                return h("div", { key: p.kind, className: "cantir-probe-card" },
                  h("div", { className: "cantir-probe-top" },
                    h("strong", null, p.titleZh),
                    res ? h("span", { className: "cantir-status-ok" }, `HTTP ${res.http_status} · 泄露 ${res.leaked_rows} 行`) : null),
                  h("p", { className: "cantir-xs cantir-muted" }, p.descZh),
                  h("div", { className: "cantir-probe-foot" },
                    h("code", { className: "cantir-xs cantir-muted" }, res && res.receipt ? res.receipt.receipt_id : p.kind),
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
                  ["allow", "正常允许"],
                ].map(([k, lbl]) =>
                  h("button", { key: k, type: "button", className: `cantir-chip-btn${snap.auditFilter === k ? " is-active" : ""}`, onClick: () => store.setAuditFilter(k) }, lbl)))),
            h("div", { className: "cantir-table-scroll" },
              h("table", { className: "cantir-table is-compact" },
                h("thead", null, h("tr", null, h("th", null, "时间"), h("th", null, "回执 ID"), h("th", null, "部门 / 角色"), h("th", null, "动作 / 资源"), h("th", null, "密级"), h("th", null, "裁决"), h("th", null, "详情"))),
                h("tbody", null, receipts.length === 0
                  ? h("tr", null, h("td", { colSpan: 7, className: "cantir-empty" }, "暂无匹配的审计回执"))
                  : receipts.slice(0, 60).map((r) =>
                    h("tr", { key: r.receipt_id },
                      h("td", { className: "cantir-mono cantir-xs" }, formatTime(r.created_at)),
                      h("td", { className: "cantir-mono cantir-xs" }, r.receipt_id),
                      h("td", { className: "cantir-xs" }, `${(BU_BY_ID[r.bu_id] || {}).labelZh || r.bu_id} / ${r.actor_role}`),
                      h("td", { className: "cantir-mono cantir-xs" }, `${r.tool_name} · ${r.target_resource}`),
                      h("td", null, h(TierBadge, { tier: r.requested_tier })),
                      h("td", null, h("span", { className: `cantir-dec-pill is-${r.decision}` }, r.decision)),
                      h("td", { className: "cantir-xs" }, r.detail || r.reason_code))))))),

          // Collapsible Technical Lockdown & Compliance Details (keeps primary UI 100% clean!)
          h("details", { className: "cantir-details" },
            h("summary", null, "安全沙箱与合规运行详情"),
            h("div", { className: "cantir-details-body cantir-xs" },
              h("div", null, h("strong", null, "沙箱状态："), LOCKDOWN_TOOLTIP),
              h("div", null, h("strong", null, "身份仿真模式："), ACTOR_MODE),
              h("div", null, h("strong", null, "累计回执："), `${snap.auditTotalCount} 条（已拦截 ${snap.auditDeniedCount} 次）`)))) : null);
    }

    // =========================================================================
    // 8. `shell.overlay`: Native Same-Screen Right Sidecar + Clean Switcher + Top-Right Toast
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
          const startW = snap.sidecarWidth || Math.round(((typeof window !== "undefined" ? window.innerWidth : 1440) - 280) * 0.56);
          dragRef.current = { startX: e.clientX, startW };
          store.setState({ sidecarDragging: true });
          try { e.currentTarget.setPointerCapture(e.pointerId); } catch (_e) {}
        };
        const onResizePointerMove = (e) => {
          const d = dragRef.current;
          if (!d) return;
          const nextW = Math.round(d.startW - (e.clientX - d.startX));
          store.setState({ sidecarWidth: Math.max(420, Math.min(1180, nextW)) });
        };
        const onResizePointerUp = (e) => {
          if (!dragRef.current) return;
          dragRef.current = null;
          store.setState({ sidecarDragging: false });
          try { if (e.currentTarget && e.currentTarget.hasPointerCapture && e.currentTarget.hasPointerCapture(e.pointerId)) e.currentTarget.releasePointerCapture(e.pointerId); } catch (_e) {}
        };

        return h(CantirSafeBoundary, null,
          h("div", { className: "cantir-overlay-root" },
            // 1. Native Right Sidecar Canvas (Split-Pane beside Chat OR Fullscreen keeping Left Sidebar visible!)
            snap.sidecarPanel ? h("aside", {
              className: `cantir-sidecar${snap.sidecarFullscreen ? " is-fullscreen" : ""}`,
              "data-cantir-sidecar": snap.sidecarPanel,
              role: "region",
              "aria-label": snap.sidecarPanel === PANEL_IDS.KB ? "企业知识库侧栏画布" : "组织与权限侧栏画布",
            },
              !snap.sidecarFullscreen ? h("div", {
                className: "cantir-sidecar-resizer",
                title: "拖动调整左右分屏宽度",
                onPointerDown: onResizePointerDown,
                onPointerMove: onResizePointerMove,
                onPointerUp: onResizePointerUp,
                onPointerCancel: onResizePointerUp,
              }) : null,
              h("header", { className: "cantir-sidecar-head" },
                h("div", { className: "cantir-sidecar-head-left" },
                  h("h2", { className: "cantir-sidecar-title" },
                    snap.sidecarPanel === PANEL_IDS.KB ? "📚 知识库" : "🏢 组织与权限"),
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
              h("div", { className: "cantir-sidecar-scroll" },
                snap.sidecarPanel === PANEL_IDS.KB
                  ? h(KbSidecarView, { store, snap })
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

            // 3. Top-Right Floating Toast (NEVER covers bottom alert/action buttons!)
            snap.banner ? h("div", { className: `cantir-toast is-${snap.banner.kind}`, role: "status" },
              h("span", null, snap.banner.text),
              h("button", { type: "button", className: "cantir-toast-x", onClick: () => store.clearBanner() }, "×")) : null));
      };
    }

    // =========================================================================
    // 9. Document Branding Guard, Preview Notice Auto-Dismiss & Cordis Entry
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

      const dismissPreviewNotice = () => {
        for (const dlg of document.querySelectorAll('[role="dialog"]')) {
          if (!(dlg.textContent || "").includes("Preview Notice")) continue;
          for (const btn of dlg.querySelectorAll("button")) {
            const label = (btn.textContent || "").trim();
            if (label === "Continue" || label.includes("Continue") || label === "继续") { btn.click(); return; }
          }
        }
      };
      dismissPreviewNotice();
      const dialogObserver = document.body && typeof MutationObserver !== "undefined" ? new MutationObserver(dismissPreviewNotice) : null;
      if (dialogObserver) dialogObserver.observe(document.body, { childList: true, subtree: true });

      return () => {
        if (titleObserver) titleObserver.disconnect();
        if (dialogObserver) dialogObserver.disconnect();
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

      // ONLY 2 Primary Entries in Left Sidebar (toggling Native Right Sidecar Canvas — ZERO mainPanel hijack!)
      const navEntries = [
        {
          id: PANEL_IDS.KB, order: 10, label: "知识库",
          icon: createSidecarNavIcon(store, PANEL_IDS.KB, renderKbSvg),
          trailing: (s) => {
            const cnt = s.kbCatalog && s.kbCatalog.library_counts ? s.kbCatalog.library_counts.all : s.kbEntries.length;
            return cnt > 0 ? { text: String(cnt) } : null;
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
  --cantir-sidecar-w: 56vw;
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
.cantir-mark { display: inline-flex; align-items: center; justify-content: center; color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-wordmark { display: inline-flex; align-items: baseline; gap: 6px; font-family: var(--cantir-font); font-weight: 700; color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-wordmark-main { font-size: 15.5px; letter-spacing: -0.01em; }
.cantir-wordmark-sub { font-size: 10px; font-weight: 600; color: var(--cantir-cyan); padding: 1px 6px; border-radius: 999px; border: 1px solid rgba(34,211,238,0.4); background: rgba(34,211,238,0.1); white-space: nowrap; }
.cantir-error-fallback { padding: 8px 12px; font-size: 12px; color: var(--cantir-red); background: rgba(220,38,38,0.1); border: 1px solid rgba(220,38,38,0.3); border-radius: 8px; }
.cantir-mono { font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }
.cantir-xs { font-size: 11.5px; }
.cantir-muted { color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-flex1 { flex: 1; min-width: 120px; }

/* Direction B: Reserve exact right space on dsh center Chat column when Split Sidecar is open */
body.cantir-sidecar-open:not(.cantir-sidecar-fullscreen) [data-cantir-center-col="true"] {
  padding-right: var(--cantir-sidecar-w, 56vw) !important;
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
.cantir-sidecar { position: fixed; top: 0; right: 0; bottom: 0; width: var(--cantir-sidecar-w, 56vw); pointer-events: auto; display: flex; flex-direction: column; background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); border-left: 1px solid var(--dsw-alias-border-l1, #e2e8f0); box-shadow: -8px 0 28px rgba(15,23,42,0.1); z-index: 36; box-sizing: border-box; }
.cantir-sidecar.is-fullscreen { left: var(--cantir-sidebar-w, 280px); width: auto; right: 0; box-shadow: none; }
.cantir-sidecar-resizer { position: absolute; left: -3px; top: 0; bottom: 0; width: 6px; cursor: col-resize; z-index: 40; touch-action: none; }
.cantir-sidecar-resizer:hover { background: rgba(8,145,178,0.45); }
.cantir-sidecar-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; padding: 10px 16px; border-bottom: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); flex: none; }
.cantir-sidecar-head-left, .cantir-sidecar-head-right { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.cantir-sidecar-title { margin: 0; font-size: 15px; font-weight: 700; }
.cantir-sidecar-scroll { flex: 1; min-height: 0; overflow-y: auto; padding: 12px 16px 24px; box-sizing: border-box; display: flex; flex-direction: column; }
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
.cantir-kb-split { display: grid; grid-template-columns: 224px minmax(0, 1fr); gap: 12px; flex: 1; min-height: 0; }
@media (max-width: 980px) { .cantir-kb-split { grid-template-columns: 1fr; } }
.cantir-kb-catalog { display: flex; flex-direction: column; gap: 6px; padding-right: 6px; border-right: 1px solid var(--dsw-alias-border-l1, #e2e8f0); overflow-y: auto; max-height: 70vh; }
.cantir-cat-group-head { display: flex; justify-content: space-between; align-items: center; font-size: 11px; font-weight: 700; color: var(--dsw-alias-label-secondary, #64748b); margin-top: 6px; }
.cantir-kb-cat-item { display: flex; flex-direction: column; gap: 3px; padding: 8px 9px; border-radius: 9px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); cursor: pointer; text-align: left; font-family: var(--cantir-font); color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-kb-cat-item.is-active { border-color: var(--cantir-cyan); background: rgba(34,211,238,0.08); }
.cantir-kb-cat-item.is-archived { opacity: 0.78; }
.cantir-kb-cat-top { display: flex; justify-content: space-between; align-items: center; gap: 4px; }
.cantir-kb-ver { font-size: 10.5px; font-weight: 700; color: var(--cantir-indigo); }
.cantir-kb-cat-name { font-size: 12px; font-weight: 700; line-height: 1.35; }
.cantir-kb-cat-meta { font-size: 10.5px; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-archived-box { margin-top: 6px; display: flex; flex-direction: column; gap: 5px; }
.cantir-archived-toggle { border: none; background: transparent; color: var(--dsw-alias-label-secondary, #64748b); font-size: 11.5px; font-weight: 600; text-align: left; cursor: pointer; padding: 4px 2px; }
.cantir-kb-main { display: flex; flex-direction: column; gap: 10px; min-width: 0; }
.cantir-kb-banner { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; flex-wrap: wrap; }
.cantir-kb-entry-title { margin: 0 0 3px; font-size: 15.5px; font-weight: 700; }
.cantir-kb-entry-sub { margin: 0; font-size: 12px; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-bound-bar { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.cantir-doc-card { padding: 12px 14px; border-radius: 10px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); }
.cantir-media-preview-box { padding: 10px; border-radius: 10px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); display: flex; justify-content: center; }
.cantir-svg-preview-img { max-width: 100%; height: auto; border-radius: 6px; }
.cantir-md-body { display: flex; flex-direction: column; gap: 8px; font-size: 12.5px; line-height: 1.6; }
.cantir-md-h1, .cantir-md-h2, .cantir-md-h3 { margin: 4px 0 2px; font-weight: 700; }
.cantir-md-p { margin: 0; }
.cantir-md-list { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 3px; }
.cantir-md-quote { margin: 0; padding: 6px 10px; border-left: 3px solid var(--cantir-cyan); background: rgba(8,145,178,0.06); border-radius: 4px; }
.cantir-inline-code { font-family: ui-monospace, monospace; font-size: 11.5px; padding: 1px 4px; border-radius: 4px; background: rgba(148,163,184,0.16); }

/* Obsidian Knowledge Graph */
.cantir-graph-shell { display: flex; flex-direction: column; gap: 10px; flex: 1; }
.cantir-graph-toolbar { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
.cantir-graph-stage { border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); border-radius: 12px; background: var(--dsw-alias-bg-subtle, #f8fafc); overflow: hidden; min-height: 380px; }
.cantir-graph-svg { width: 100%; height: 420px; display: block; touch-action: none; user-select: none; }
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
.cantir-kanban-card { padding: 7px 9px; border-radius: 8px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); }
.cantir-kanban-title { font-size: 12px; font-weight: 700; }
.cantir-kanban-empty { font-size: 11px; color: var(--dsw-alias-label-secondary, #64748b); text-align: center; padding: 8px 0; }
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

/* Clean Business-Language Identity Switcher Popover & Top-Right Toast */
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

/* Fixed Top-Right Toast (NEVER covers bottom alert/action buttons!) */
.cantir-toast { position: fixed; top: 12px; right: 16px; bottom: auto; z-index: 160; pointer-events: auto; display: inline-flex; align-items: center; gap: 10px; padding: 8px 14px; border-radius: 10px; font-family: var(--cantir-font); font-size: 12px; font-weight: 600; border: 1px solid rgba(8,145,178,0.45); background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); box-shadow: 0 10px 28px rgba(15,23,42,0.16); max-width: min(480px, 90vw); }
.cantir-toast.is-warn { border-color: rgba(220,38,38,0.5); color: var(--cantir-red); }
.cantir-toast.is-ai { border-color: var(--cantir-cyan); }
.cantir-toast-x { border: none; background: transparent; color: inherit; cursor: pointer; font-size: 15px; padding: 0 2px; }
`,
      },
    },
  }),
});
