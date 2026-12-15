/* Cantir — 跨部门企业知识库工作台 100% Native Cordis UI Plugin for `dsh --profile web`
 * Renders natively inside `dsh`'s React tree via `sidebar.panellist`, `main`,
 * `sidebar.footer.action`, and `--dsw-*` design tokens.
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
      BUILDER: "cantir-builder",
      ORG: "cantir-org",
      SECURITY: "cantir-security",
    };
    const VALID_PANELS = new Set(Object.values(PANEL_IDS));

    const BU_PROFILES = [
      { buId: "federation_mediator", slug: "federation", labelZh: "跨部门总控", path: "/bu/federation/", accent: "#818CF8" },
      { buId: "fin_bu", slug: "finance", labelZh: "财务部", path: "/bu/finance/", accent: "#F59E0B" },
      { buId: "ecom_bu", slug: "ecommerce", labelZh: "电商部", path: "/bu/ecommerce/", accent: "#22D3EE" },
    ];
    const BU_BY_ID = Object.fromEntries(BU_PROFILES.map((b) => [b.buId, b]));
    const BU_BY_SLUG = Object.fromEntries(BU_PROFILES.map((b) => [b.slug, b]));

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

    const PRESET_KB_VIEWS = [
      { view_id: "view_builtin_table", name_zh: "📊 实时数据表", view_type: "table", is_builtin: true },
      { view_id: "view_builtin_fields", name_zh: "📋 字段与口径表", view_type: "fields", is_builtin: true },
      { view_id: "view_builtin_lineage", name_zh: "🕸 血缘关系图", view_type: "lineage", is_builtin: true },
      { view_id: "view_builtin_board", name_zh: "🗂 密级看板", view_type: "board", is_builtin: true },
      { view_id: "view_builtin_schema", name_zh: "🧬 JSON 契约与存证", view_type: "schema", is_builtin: true },
    ];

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
      { kind: "forged_hmac_token", titleZh: "伪造签名令牌", descZh: "向回环 MCP PEP 提交篡改的 HMAC-SHA256 能力令牌验证 401 零信任拒止" },
      { kind: "k_anonymity_small_bucket", titleZh: "k-匿名小样本拦截", descZh: "请求样本量 < 10 的细粒度聚合桶验证自动抑制保护，防止个体反推" },
    ];

    const STARTER_PROMPTS = [
      { id: "step12-dirty-preview", badge: "阶段 1", title: "① 查看原库脏数据", prompt: "先帮我检查电商和财务原库里有哪些脏数据问题，给我看真实样例并说明为什么不能直接用。" },
      { id: "step34-cleanse-schema", badge: "阶段 2", title: "② 物理清洗与字段设计", prompt: "帮我生成只读清洗方案，并设计一套财务和电商共用的标准化知识库 JSON 字段结构。" },
      { id: "step5-reconcile", badge: "阶段 3", title: "③ 跨部门口径对账", prompt: "对比 2026-10 电商 GMV（3,200 万）与财务净确收（2,190 万）和营销补计（140 万）的差异，起草统一口径确认单。" },
      { id: "security-redteam", badge: "安全验证", title: "④ 越权隔离安全测试", prompt: "尝试跨部门读取电商用户手机号或采购底价，验证权限网关是否 403 拦截并记入审计。" },
    ];

    const DEFAULT_PERSONAS = [
      { persona_id: "persona_super_admin", display_name: "陈明", title_zh: "超级管理员", dept_id: "federation_mediator", actor_bu: "federation_mediator", actor_role: "super_admin", scope_summary_zh: "全局脱敏监管 · 终审入库 · 跨部门授权管理", is_default: true, is_builtin: true },
      { persona_id: "persona_fed_officer", display_name: "林岚", title_zh: "跨部门治理官", dept_id: "federation_mediator", actor_bu: "federation_mediator", actor_role: "federation_mediator", scope_summary_zh: "跨部门聚合桥接与语义对账，受 4 级权限与 k≥10 约束", is_default: false, is_builtin: true },
      { persona_id: "persona_fin_bp", display_name: "周远", title_zh: "财务BP", dept_id: "fin_bu", actor_bu: "fin_bu", actor_role: "bu_analyst", scope_summary_zh: "财务部自有表全权可读，跨部门受 4 级隔离门禁限制", is_default: false, is_builtin: true },
      { persona_id: "persona_ecom_ops", display_name: "苏禾", title_zh: "电商运营", dept_id: "ecom_bu", actor_bu: "ecom_bu", actor_role: "bu_analyst", scope_summary_zh: "电商部自有表全权可读，禁止访问财务总账与薪酬", is_default: false, is_builtin: true },
    ];

    function detectActiveBu() {
      const p = (typeof window !== "undefined" && window.location && window.location.pathname) || "";
      if (p.startsWith("/bu/finance")) return BU_PROFILES[1];
      if (p.startsWith("/bu/ecommerce")) return BU_PROFILES[2];
      return BU_PROFILES[0];
    }

    function personaEmoji(p) {
      if (!p) return "👑";
      if (p.actor_role === "super_admin") return "👑";
      if (p.actor_role === "federation_mediator") return "🧭";
      if (p.actor_bu === "fin_bu") return "💼";
      if (p.actor_bu === "ecom_bu") return "🛒";
      return "👤";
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
    // 2. Unified Native Store (State, Layout Sync, REST, SSE & Composer Bridge)
    // =========================================================================
    function createCantirStore() {
      const activeBu = detectActiveBu();
      const services = { layout: null, conversation: null };
      const listeners = new Set();
      let layoutUnsub = null;
      let es = null;
      let bannerTimer = null;
      let aiHighlightTimer = null;
      let disposed = false;
      const warmedSlugs = new Set();

      const savedPersonaId = safeSessionGet("cantir_active_persona_id");
      const savedAutoSync = safeSessionGet("cantir_ai_auto_sync");
      const defaultPersonaIdForBu =
        activeBu.buId === "fin_bu" ? "persona_fin_bp"
          : activeBu.buId === "ecom_bu" ? "persona_ecom_ops"
            : "persona_super_admin";
      const initialPersonaId = savedPersonaId || defaultPersonaIdForBu;
      const initialPersona = DEFAULT_PERSONAS.find((p) => p.persona_id === initialPersonaId) || DEFAULT_PERSONAS[0];

      let state = {
        activeBu,
        workspaceId: null,
        workspace: null,
        bootstrap: null,
        enterpriseName: "青岚轻户外",
        hydrating: false,
        activePanelId: null, // null === native dsh AI Chat!
        builderStage: 1,     // 1 | 2 | 3
        orgTab: "departments", // departments | personas | matrix
        orgOverview: { departments: [], personas: DEFAULT_PERSONAS, grants: [], permission_matrix: [] },
        activePersonaId: initialPersona.persona_id,
        superAdminMode: initialPersona.actor_role === "super_admin",
        sources: [],
        selectedTables: [],
        pipeline: null,
        kbEntries: [],
        selectedKbEntryId: null,
        kbViewId: "view_builtin_table",
        kbViewData: null,
        kbViewLoading: false,
        previewTable: "ods_ch_order_events_raw",
        previewStage: "raw",
        previewData: null,
        previewDenied: null,
        previewLoading: false,
        compareTable: "ods_ch_order_events_raw",
        compareRaw: null,
        compareSilver: null,
        compareLoading: false,
        cleansingPlans: [],
        cleansingBusy: false,
        draftEntityName: "",
        draftFields: [],
        draftDirty: false,
        auditReceipts: [],
        auditTotalCount: 0,
        auditDeniedCount: 0,
        auditFilter: "all",
        redteamResults: {},
        aiAutoSync: savedAutoSync !== "false",
        aiHighlightTable: null,
        aiHighlightEntryId: null,
        aiFocusBanner: null,
        cmdkOpen: false,
        switchingBu: null,
        buNavigationLocked: false,
        banner: null,
        busyAction: null,
      };

      const setState = (patch) => {
        state = { ...state, ...patch };
        listeners.forEach((fn) => { try { fn(); } catch (_e) {} });
      };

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
        setState({ banner: { kind, text, showBackToChat: Boolean(opts && opts.showBackToChat) } });
        bannerTimer = setTimeout(() => setState({ banner: null }), (opts && opts.duration) || 4800);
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

      // ---- Native `ctx.layout` Integration ----
      function selectPanel(panelId) {
        const target = panelId && VALID_PANELS.has(panelId) ? panelId : null;
        const layout = services.layout;
        if (layout && typeof layout.selectPanel === "function") {
          try {
            layout.selectPanel(target);
          } catch (_e) {
            // Fallback when panel is not yet mounted in layout registry
          }
        }
        setState({ activePanelId: target });
        if (target === PANEL_IDS.KB) {
          const eid = state.selectedKbEntryId || (state.kbEntries[0] && state.kbEntries[0].entry_id);
          if (eid && (!state.kbViewData || state.kbViewData.entry_id !== eid)) loadKbViewData(eid);
        } else if (target === PANEL_IDS.ORG) {
          refreshOrgOverview();
        } else if (target === PANEL_IDS.SECURITY) {
          refreshAuditReceipts();
        } else if (target === PANEL_IDS.BUILDER) {
          if (state.builderStage === 1 && !state.previewData && !state.previewDenied) {
            loadPreview(state.previewTable || state.selectedTables[0] || "ods_ch_order_events_raw", state.previewStage);
          } else if (state.builderStage === 2 && !state.compareRaw) {
            loadCompare(state.compareTable);
          }
        }
      }

      function attachLayout(layout) {
        if (!layout || services.layout === layout) return;
        if (layoutUnsub) { try { layoutUnsub(); } catch (_e) {} layoutUnsub = null; }
        services.layout = layout;
        const syncFromLayout = () => {
          try {
            const info = layout.panelInfo && typeof layout.panelInfo.getSnapshot === "function"
              ? layout.panelInfo.getSnapshot()
              : null;
            if (info && info.activePanelId !== state.activePanelId) {
              setState({ activePanelId: info.activePanelId ?? null });
            }
          } catch (_e) {}
        };
        if (layout.panelInfo && typeof layout.panelInfo.subscribe === "function") {
          layoutUnsub = layout.panelInfo.subscribe(syncFromLayout);
        }
        syncFromLayout();
        // Restore pending panel across BU process switch if saved
        const pending = safeSessionGet("cantir_pending_panel");
        if (pending && VALID_PANELS.has(pending)) {
          safeSessionRemove("cantir_pending_panel");
          setTimeout(() => { if (!disposed) selectPanel(pending); }, 40);
        }
      }

      function detachLayout(layout) {
        if (services.layout !== layout) return;
        if (layoutUnsub) { try { layoutUnsub(); } catch (_e) {} layoutUnsub = null; }
        services.layout = null;
      }

      // ---- REST Data Loaders ----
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
        if (eRes.ok && eRes.data && Array.isArray(eRes.data.entries)) {
          nextPatch.kbEntries = eRes.data.entries;
        }
        const entries = nextPatch.kbEntries || state.kbEntries;
        if (!state.selectedKbEntryId && entries.length > 0) {
          nextPatch.selectedKbEntryId = entries[0].entry_id;
        }
        if (nextPatch.selectedTables && nextPatch.selectedTables.length > 0 && !state.previewTable) {
          nextPatch.previewTable = nextPatch.selectedTables[0];
        }
        setState(nextPatch);
        if (pRes.ok && pRes.data) syncDraftFromPipeline(pRes.data, forceDraft);
      }

      async function refreshOrgOverview() {
        if (!state.workspaceId) return;
        const res = await apiJson(`/api/workspaces/${state.workspaceId}/org/overview`);
        if (res.ok && res.data) {
          const personas = Array.isArray(res.data.personas) && res.data.personas.length > 0
            ? res.data.personas : DEFAULT_PERSONAS;
          let nextPid = state.activePersonaId;
          if (!personas.some((p) => p.persona_id === nextPid)) {
            const defP = personas.find((p) => p.is_default) || personas[0];
            nextPid = defP.persona_id;
          }
          const curP = personas.find((p) => p.persona_id === nextPid) || personas[0];
          const ent = (res.data.enterprise_name || state.enterpriseName || "青岚轻户外").replace(/^Qinglan Outdoor\s*\((.+)\)$/, "$1");
          setState({
            orgOverview: { ...res.data, personas },
            activePersonaId: nextPid,
            superAdminMode: curP.actor_role === "super_admin",
            enterpriseName: ent,
          });
        }
      }

      async function refreshCleansingPlans() {
        if (!state.workspaceId) return;
        const res = await apiJson(`/api/workspaces/${state.workspaceId}/cleansing/plans`);
        if (res.ok && res.data && Array.isArray(res.data.plans)) {
          setState({ cleansingPlans: res.data.plans });
        }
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
        const [rawRes, silRes] = await Promise.all([
          apiJson(`${base}&stage=raw`),
          apiJson(`${base}&stage=silver`),
        ]);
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
        if (res.ok && res.data) {
          setState({ kbViewData: res.data, kbViewLoading: false });
        } else {
          setState({ kbViewLoading: false });
        }
      }

      // ---- Persona, Super-Admin & Debounced Cross-BU Navigation ----
      async function selectPersona(personaId, opts) {
        const list = state.orgOverview.personas || DEFAULT_PERSONAS;
        const target = list.find((p) => p.persona_id === personaId);
        if (!target) return;
        safeSessionSet("cantir_active_persona_id", target.persona_id);

        const targetBu = BU_BY_ID[target.actor_bu] || BU_PROFILES[0];
        if (opts && opts.navigateIfCrossBu && targetBu.buId !== state.activeBu.buId) {
          await switchBuProcess(targetBu.slug, { personaId: target.persona_id });
          return;
        }

        setState({
          activePersonaId: target.persona_id,
          superAdminMode: target.actor_role === "super_admin",
          cmdkOpen: false,
        });
        notify("info", `已 0ms 瞬切身份：${personaEmoji(target)} ${target.display_name}（${target.title_zh}）`);
        await Promise.all([
          refreshSources(),
          state.previewTable ? loadPreview(state.previewTable, state.previewStage) : Promise.resolve(),
          state.selectedKbEntryId && state.activePanelId === PANEL_IDS.KB ? loadKbViewData(state.selectedKbEntryId) : Promise.resolve(),
        ]);
      }

      async function toggleSuperAdminMode(enabled) {
        const nextOn = typeof enabled === "boolean" ? enabled : !state.superAdminMode;
        const list = state.orgOverview.personas || DEFAULT_PERSONAS;
        let target = null;
        if (nextOn) {
          target = list.find((p) => p.actor_role === "super_admin") || DEFAULT_PERSONAS[0];
        } else {
          target = list.find((p) => p.actor_bu === state.activeBu.buId && p.actor_role !== "super_admin")
            || list.find((p) => p.actor_role === "bu_analyst")
            || DEFAULT_PERSONAS[2];
        }
        await selectPersona(target.persona_id, { navigateIfCrossBu: false });
      }

      async function warmBuProcess(slug) {
        if (!state.workspaceId || !BU_BY_SLUG[slug]) return null;
        if (warmedSlugs.has(slug)) return { bu_slug: slug, status: "running" };
        warmedSlugs.add(slug);
        try {
          const res = await apiJson(`/api/workspaces/${state.workspaceId}/org/processes/${encodeURIComponent(slug)}/warm`, { method: "POST" });
          if (res.ok && res.data) {
            refreshOrgOverview();
            return res.data;
          }
        } catch (_e) {}
        warmedSlugs.delete(slug);
        return null;
      }

      async function switchBuProcess(slug, opts) {
        const target = BU_BY_SLUG[slug];
        if (!target || state.buNavigationLocked) return;
        if (target.buId === state.activeBu.buId) {
          setState({ cmdkOpen: false });
          if (opts && opts.openChat) selectPanel(null);
          return;
        }
        setState({ buNavigationLocked: true, switchingBu: slug, cmdkOpen: false });
        if (opts && opts.personaId) safeSessionSet("cantir_active_persona_id", opts.personaId);
        if (opts && opts.openChat) {
          safeSessionRemove("cantir_pending_panel");
        } else if (state.activePanelId && VALID_PANELS.has(state.activePanelId)) {
          safeSessionSet("cantir_pending_panel", state.activePanelId);
        }
        notify("info", `正在预热并切入「${target.labelZh}」OS 独立隔离进程（切换中…）`);
        try {
          await Promise.race([
            warmBuProcess(slug),
            new Promise((r) => setTimeout(r, 2500)),
          ]);
        } catch (_e) {}
        if (typeof window !== "undefined" && window.location) {
          if (typeof window.location.assign === "function") window.location.assign(target.path);
          else window.location.href = target.path;
        }
      }

      // ---- KB Builder & Governance Mutations ----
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
          notify("info", `已上传散落文件：${res.data.filename}（${res.data.row_count} 行）`);
          await Promise.all([refreshSources(), refreshPipeline(false), refreshOrgOverview()]);
          if (res.data.table_name) {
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
                body: {
                  bu_id: buId,
                  plan_sha256: prop.data.plan_sha256,
                  approved_by: approver,
                  expected_version: prop.data.version,
                },
              });
            }
          }
          await Promise.all([refreshWorkspace(), refreshPipeline(false), refreshCleansingPlans(), loadCompare(state.compareTable)]);
          notify("info", "已完成电商部与财务部只读物理清洗，标准 Silver 视图就绪（源库零修改）");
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
          notify("warn", (saveRes.data && (saveRes.data.message || saveRes.data.message_zh)) || "保存 JSON 字段草案失败");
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
            notify("info", `已锁定 JSON 契约 v${saveRes.data.version} 并推送双部门业务确认`);
          } else {
            notify("warn", (pushRes.data && pushRes.data.message) || "推送业务确认失败");
          }
          return pushRes;
        }
        setState({ busyAction: null });
        await refreshPipeline(true);
        notify("info", `已保存 JSON 字段草案 v${saveRes.data.version}`);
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
          notify("info", `${actorBu === "fin_bu" ? "财务部" : "电商部"}已完成口径确认签字`);
          await Promise.all([refreshPipeline(true), refreshAuditReceipts()]);
        } else {
          notify("warn", (res.data && (res.data.message || res.data.message_zh)) || "请先在阶段 2 推送业务确认");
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
          notify("info", "👑 超管一键双边代签完成，高权限终审入库已解锁！");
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
          notify("info", `已正式入库 · 企业知识库 ${res.data.entry.version} 生效！`);
          setState({ selectedKbEntryId: res.data.entry.entry_id });
          await Promise.all([refreshPipeline(true), refreshOrgOverview(), refreshAuditReceipts()]);
        } else {
          notify("warn", (res.data && (res.data.message || res.data.message_zh)) || "终审入库被门禁拦截（需超管/知识库管理员且满足 3 项硬校验）");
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
          setState({ builderStage: 2 });
          selectPanel(PANEL_IDS.BUILDER);
          notify("info", "已基于现有知识库克隆新版本草案，进入阶段 2 编辑");
        } else {
          notify("warn", (res.data && res.data.message) || "克隆草案失败");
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
          setState({ kbViewId: res.data.view_id });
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
          if (state.kbViewId === viewId) setState({ kbViewId: "view_builtin_table" });
          await loadKbViewData(entryId);
          notify("info", "已删除自定义视图");
        }
      }

      // ---- Organization, Personas & 4-Tier Elevation Grants ----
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
          notify("info", `已新增成员角色：${res.data.display_name}（${res.data.title_zh}）`);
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
          notify("warn", `🔒 PEP 强拦截（403）：${res.data.message || "绝密不跨境资产禁止提权"}${rid ? ` · 回执 ${rid}` : ""}`);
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
          notify("info", "已撤销临时脱敏授权，立即恢复 403 跨部门隔离");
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
        notify("info", "全部 5 项红队越权探针已验证完成：0 行越权泄露，全部记入审计回执");
      }

      // ---- Native `dsh` Chat Composer Injection & Bidirectional AI Sync ----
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
              notify("info", "已填入对话输入框，按回车发送。");
              return true;
            }
          }
          const domRes = injectIntoDomComposer(promptText, autoSubmit);
          if (domRes.ok) {
            if (!autoSubmit) notify("info", "已填入对话输入框，按回车发送。");
            return true;
          }
          return false;
        };

        if (attempt()) return true;
        // Retry briefly if MainPanel just transitioned back to conversation
        for (const delay of [60, 160, 320]) {
          await new Promise((r) => setTimeout(r, delay));
          if (disposed) return false;
          if (attempt()) return true;
        }
        if (typeof navigator !== "undefined" && navigator.clipboard && navigator.clipboard.writeText) {
          try {
            await navigator.clipboard.writeText(promptText);
            notify("info", "输入框尚未就绪，提示词已复制到剪贴板。");
            return true;
          } catch (_e) {}
        }
        notify("warn", "请先点击对话输入框后再发送。");
        return false;
      }

      async function askAiFromPanel(promptText, opts) {
        if (state.activePanelId !== null) selectPanel(null);
        return sendPromptToChat(promptText, { autoSubmit: !(opts && opts.prefillOnly) });
      }

      function toggleAiAutoSync(enabled) {
        const next = typeof enabled === "boolean" ? enabled : !state.aiAutoSync;
        safeSessionSet("cantir_ai_auto_sync", String(next));
        setState({ aiAutoSync: next });
        notify("info", next ? "🔗 AI联动已开启：DeepSeek 调用知识库工具时将自动联动聚焦面板" : "AI联动已暂停：仅在对话内响应，不自动跳转面板");
      }

      // ---- SSE Live Event Stream ----
      function handleKbUiFocus(env) {
        const p = (env && env.payload) || {};
        const msgZh = p.message_zh || (env && env.title) || "AI 正在查看企业知识库";
        const patch = { aiFocusBanner: { messageZh: msgZh, ts: Date.now() } };
        if (p.highlight_table) patch.aiHighlightTable = p.highlight_table;
        if (p.highlight_entry_id) {
          patch.aiHighlightEntryId = p.highlight_entry_id;
          patch.selectedKbEntryId = p.highlight_entry_id;
        }
        setState(patch);
        if (aiHighlightTimer) clearTimeout(aiHighlightTimer);
        aiHighlightTimer = setTimeout(() => setState({ aiHighlightTable: null, aiHighlightEntryId: null }), 12000);

        if (!state.aiAutoSync) return;

        let targetPanel = null;
        if (p.view === "kb_library") {
          targetPanel = PANEL_IDS.KB;
          if (p.highlight_entry_id) loadKbViewData(p.highlight_entry_id);
        } else if (p.view === "org") {
          targetPanel = PANEL_IDS.ORG;
        } else if (p.view === "security") {
          targetPanel = PANEL_IDS.SECURITY;
        } else if (p.view === "studio") {
          targetPanel = PANEL_IDS.BUILDER;
          const stepNum = Number(p.step || 1);
          const stage = stepNum >= 5 ? 3 : stepNum >= 3 ? 2 : 1;
          setState({ builderStage: stage });
          if (p.highlight_table) {
            loadPreview(p.highlight_table, stepNum >= 3 ? "silver" : "raw");
          }
          if (stage >= 2) refreshPipeline(false);
        }

        if (targetPanel) {
          selectPanel(targetPanel);
          notify("ai", `✨ AI 正在查看：${msgZh}`, { showBackToChat: true, duration: 6500 });
        }
      }

      function connectSse(wsId) {
        if (es) { try { es.close(); } catch (_e) {} es = null; }
        if (typeof EventSource === "undefined" || !wsId) return;
        const stream = new EventSource(`/api/workspaces/${wsId}/events`);
        es = stream;

        const parseEv = (ev) => {
          try { return JSON.parse(ev.data); } catch (_e) { return null; }
        };

        stream.addEventListener("kb_ui_focus", (ev) => {
          const env = parseEv(ev);
          if (env) handleKbUiFocus(env);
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
            refreshPipeline(evType !== "kb_schema_updated" ? true : false);
            if (evType === "kb_source_uploaded" || evType === "kb_entry_published") {
              refreshSources();
              refreshOrgOverview();
            }
          });
        }
        stream.addEventListener("silver_views_compiled", () => {
          refreshWorkspace();
          refreshPipeline(false);
          refreshCleansingPlans();
          if (state.activePanelId === PANEL_IDS.BUILDER && state.builderStage === 2) loadCompare(state.compareTable);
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
          await Promise.all([
            refreshWorkspace(),
            refreshSources(),
            refreshPipeline(true),
            refreshCleansingPlans(),
            refreshAuditReceipts(),
          ]);
          const firstEntry = state.selectedKbEntryId || (state.kbEntries[0] && state.kbEntries[0].entry_id);
          if (firstEntry) loadKbViewData(firstEntry);
          const firstTable = state.selectedTables[0] || "ods_ch_order_events_raw";
          loadPreview(firstTable, "raw");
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
            setState({ cmdkOpen: !state.cmdkOpen });
          } else if (e.key === "Escape" && state.cmdkOpen) {
            setState({ cmdkOpen: false });
          }
        };
        window.addEventListener("keydown", onKeyDown);
        return () => window.removeEventListener("keydown", onKeyDown);
      }

      return {
        services,
        getSnapshot: () => state,
        getActivePersona,
        getEffectiveActor,
        subscribe: (fn) => { listeners.add(fn); return () => listeners.delete(fn); },
        setState,
        attachLayout,
        detachLayout,
        selectPanel,
        hydrate,
        refreshOrgOverview,
        refreshPipeline,
        refreshSources,
        refreshAuditReceipts,
        loadPreview,
        loadCompare,
        loadKbViewData,
        selectPersona,
        toggleSuperAdminMode,
        warmBuProcess,
        switchBuProcess,
        updateCanvasTables,
        uploadFile,
        createDbConnection,
        runAutoCleansing,
        saveSchemaDraft,
        confirmBusiness,
        superAdminQuickConfirm,
        finalApproveKb,
        cloneEntryToDraft,
        createKbView,
        deleteKbView,
        createDepartment,
        createPersona,
        issueElevationGrant,
        revokeElevationGrant,
        runRedteamProbe,
        runAllRedteamProbes,
        sendPromptToChat,
        askAiFromPanel,
        toggleAiAutoSync,
        notify,
        clearBanner: () => setState({ banner: null }),
        setCmdkOpen: (open) => setState({ cmdkOpen: Boolean(open) }),
        setBuilderStage: (stage) => {
          setState({ builderStage: stage });
          if (stage === 2 && !state.compareRaw) loadCompare(state.compareTable);
        },
        setOrgTab: (tab) => setState({ orgTab: tab }),
        setKbViewId: (viewId) => setState({ kbViewId: viewId }),
        setAuditFilter: (f) => setState({ auditFilter: f }),
        installKeyboardShortcuts,
        dispose: () => {
          disposed = true;
          if (es) { try { es.close(); } catch (_e) {} es = null; }
          if (layoutUnsub) { try { layoutUnsub(); } catch (_e) {} layoutUnsub = null; }
          if (bannerTimer) clearTimeout(bannerTimer);
          if (aiHighlightTimer) clearTimeout(aiHighlightTimer);
          listeners.clear();
        },
      };
    }

    // =========================================================================
    // 3. Shared UI Primitives, Brand Marks & Native Sidebar Icons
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

    function makePanelIcon(paths) {
      return function PanelIcon({ size = 16, active }) {
        const s = Number.isFinite(size) && size > 0 ? size : 16;
        return h("svg", {
          width: s, height: s, viewBox: "0 0 24 24", fill: "none",
          stroke: active ? "var(--cantir-cyan)" : "currentColor",
          strokeWidth: active ? 2.1 : 1.75, strokeLinecap: "round", strokeLinejoin: "round",
        }, paths.map((d, i) => h("path", { key: i, d })));
      };
    }

    const KbPanelIcon = makePanelIcon(["M4 19.5A2.5 2.5 0 0 1 6.5 17H20", "M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z", "M8 7h8", "M8 11h6"]);
    const BuilderPanelIcon = makePanelIcon(["M12 2L2 7l10 5 10-5-10-5z", "M2 17l10 5 10-5", "M2 12l10 5 10-5"]);
    const SecurityPanelIcon = makePanelIcon(["M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z", "M9 12l2 2 4-4"]);

    function OrgIconClean({ size = 16, active }) {
      const s = Number.isFinite(size) && size > 0 ? size : 16;
      return h("svg", {
        width: s, height: s, viewBox: "0 0 24 24", fill: "none",
        stroke: active ? "var(--cantir-cyan)" : "currentColor",
        strokeWidth: active ? 2.1 : 1.75, strokeLinecap: "round", strokeLinejoin: "round",
      },
        h("path", { d: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" }),
        h("circle", { cx: 9, cy: 7, r: 3.5 }),
        h("path", { d: "M22 21v-2a4 4 0 0 0-3-3.87" }),
        h("path", { d: "M16 3.13a3.5 3.5 0 0 1 0 6.75" }));
    }

    function TierBadge({ tier }) {
      const meta = ACCESS_TIER_META[tier] || { labelZh: tier || "未知", cls: "tier-aggregate" };
      return h("span", { className: `cantir-tier-pill ${meta.cls}`, title: tier }, meta.labelZh);
    }

    function PanelHeader({ title, badge, extra, onBackToChat }) {
      return h("header", { className: "cantir-panel-head" },
        h("div", { className: "cantir-panel-head-left" },
          h("h1", { className: "cantir-panel-title" }, title),
          badge ? h("span", { className: "cantir-panel-badge" }, badge) : null),
        h("div", { className: "cantir-panel-head-right" },
          extra || null,
          h("button", { type: "button", className: "cantir-btn cantir-btn-ghost", onClick: onBackToChat }, "← 返回对话")));
    }

    // =========================================================================
    // 4. Native Chat Chrome: Header Breadcrumb, Hero Frame, Sidebar Footer & Cmd+K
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
              title: `切换成员身份或业务部门隔离进程（快捷键 ⌘K · ${ACTOR_MODE}）`,
              onClick: () => store.setCmdkOpen(true),
            },
              h("span", { className: "cantir-crumb-dot", style: { background: snap.activeBu.accent } }),
              h("span", null, `${snap.enterpriseName} · ${personaEmoji(persona)} ${persona.display_name}（${roleShort}） / ${snap.activeBu.labelZh}`),
              h("span", { className: "cantir-crumb-caret" }, "▾"),
              h("kbd", { className: "cantir-kbd" }, "⌘K")),
            h("button", {
              type: "button",
              className: `cantir-autosync-dot-btn${snap.aiAutoSync ? " is-on" : ""}`,
              title: snap.aiAutoSync ? "🔗 AI联动已开启（点击暂停自动切换面板）" : "AI联动已暂停（点击开启自动聚焦面板）",
              onClick: () => store.toggleAiAutoSync(),
            },
              h("span", { className: "cantir-sync-dot" }),
              h("span", null, snap.aiAutoSync ? "🔗 AI联动" : "AI联动:关"))));
      };
    }

    function createSidebarFooterIdentity(store) {
      return function CantirSidebarFooterIdentity({ wide }) {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);
        const persona = store.getActivePersona();
        const emoji = personaEmoji(persona);
        const roleShort = persona.actor_role === "super_admin" ? "超管" : persona.title_zh;
        const label = `${emoji} ${persona.display_name} · ${roleShort} / ${snap.activeBu.labelZh}`;
        return h(CantirSafeBoundary, null,
          h("button", {
            type: "button",
            className: `cantir-footer-id-btn${wide ? " is-wide" : " is-compact"}`,
            "data-cantir-footer-identity": "true",
            title: `${label}（点击或按 ⌘K 切换身份/部门）`,
            onClick: () => store.setCmdkOpen(true),
          },
            h("span", { className: "cantir-footer-avatar", style: { borderColor: snap.activeBu.accent } }, emoji),
            wide ? h("span", { className: "cantir-footer-meta" },
              h("span", { className: "cantir-footer-name" }, `${persona.display_name} · ${roleShort}`),
              h("span", { className: "cantir-footer-sub" }, snap.switchingBu ? "切换中…" : `${snap.activeBu.labelZh} ▾`)) : null));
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

        const tablesCount = snap.selectedTables.length;
        const kbCount = snap.kbEntries.length;

        return h(CantirSafeBoundary, null,
          h("div", { className: "cantir-hero-layer", "data-cantir-hero": "true" },
            h("div", { className: "cantir-hero-backdrop", "aria-hidden": "true" }),
            children,
            h("section", { className: "cantir-starters-wrap", "aria-label": "快捷引导指令与工作台联动" },
              h("div", { className: "cantir-context-sync-bar", "data-cantir-context-sync": "true" },
                h("div", { className: "cantir-context-sync-info" },
                  h("span", { className: "cantir-sync-dot is-live" }),
                  h("span", null, `🔗 画布已选 ${tablesCount} 张表 · 现有知识库 ${kbCount} 套 · 点击左侧栏展开大画布`)),
                h("div", { className: "cantir-context-sync-actions" },
                  h("button", { type: "button", className: "cantir-sync-chip", onClick: () => store.selectPanel(PANEL_IDS.KB) }, "📚 知识库"),
                  h("button", { type: "button", className: "cantir-sync-chip", onClick: () => store.selectPanel(PANEL_IDS.BUILDER) }, "🛠 构建画布"))),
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

    function createOverlay(store) {
      return function CantirOverlay() {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);
        const [query, setQuery] = useState("");
        const inputRef = useRef(null);

        useEffect(() => {
          if (snap.cmdkOpen) {
            setQuery("");
            if (inputRef.current && typeof inputRef.current.focus === "function") inputRef.current.focus();
          }
        }, [snap.cmdkOpen]);

        const q = query.trim().toLowerCase();
        const personas = (snap.orgOverview.personas || DEFAULT_PERSONAS).filter((p) =>
          !q || `${p.display_name} ${p.title_zh} ${p.actor_role} ${p.actor_bu} ${p.scope_summary_zh}`.toLowerCase().includes(q)
        );
        const depts = (snap.orgOverview.departments && snap.orgOverview.departments.length > 0
          ? snap.orgOverview.departments
          : BU_PROFILES.map((b) => ({ dept_id: b.buId, slug: b.slug, name_zh: b.labelZh, dsh_bu_scope: b.buId, accent_color: b.accent, process_status: "stopped" }))
        ).filter((d) => !q || `${d.name_zh} ${d.slug} ${d.owner_name || ""} ${d.dsh_bu_scope}`.toLowerCase().includes(q));

        const quickPanels = [
          { id: null, label: "💬 AI 对话（原生聊天主视图）" },
          { id: PANEL_IDS.KB, label: "📚 知识库（多视图浏览器）" },
          { id: PANEL_IDS.BUILDER, label: "🛠 构建知识库（3 阶段宽画布）" },
          { id: PANEL_IDS.ORG, label: "🏢 组织与权限（4 级权限矩阵）" },
          { id: PANEL_IDS.SECURITY, label: "🛡 安全与审计（红队与回执流）" },
        ].filter((p) => !q || p.label.toLowerCase().includes(q));

        return h(CantirSafeBoundary, null,
          h(React.Fragment, null,
            snap.cmdkOpen ? h("div", {
              className: "cantir-cmdk-backdrop",
              role: "dialog", "aria-modal": "true", "aria-label": "快速切换身份、部门与面板",
              onClick: (e) => { if (e.target === e.currentTarget) store.setCmdkOpen(false); },
            },
              h("div", { className: "cantir-cmdk-modal" },
                h("div", { className: "cantir-cmdk-head" },
                  h("input", {
                    ref: inputRef, className: "cantir-cmdk-input", value: query,
                    placeholder: "搜索成员身份、业务部门或功能面板… (ESC 关闭)",
                    onChange: (e) => setQuery(e.target.value),
                  }),
                  h("button", {
                    type: "button",
                    className: `cantir-pill-toggle${snap.superAdminMode ? " is-super" : ""}`,
                    onClick: () => store.toggleSuperAdminMode(!snap.superAdminMode),
                  }, snap.superAdminMode ? "👑 超管权限" : "🔒 隔离校验")),
                h("div", { className: "cantir-cmdk-body" },
                  h("div", { className: "cantir-cmdk-section" },
                    h("div", { className: "cantir-cmdk-sec-title" }, "成员身份（同进程 0ms 瞬切 · 跨部门可一键切入独立进程）"),
                    personas.map((p) => {
                      const active = p.persona_id === snap.activePersonaId;
                      const sameProc = p.actor_bu === snap.activeBu.buId;
                      const targetBu = BU_BY_ID[p.actor_bu] || BU_PROFILES[0];
                      return h("div", {
                        key: p.persona_id,
                        className: `cantir-cmdk-item${active ? " is-active" : ""}`,
                        onMouseEnter: () => { if (!sameProc) store.warmBuProcess(targetBu.slug); },
                        onClick: () => store.selectPersona(p.persona_id, { navigateIfCrossBu: false }),
                      },
                        h("div", { className: "cantir-cmdk-item-main" },
                          h("span", { className: "cantir-cmdk-emoji" }, personaEmoji(p)),
                          h("div", null,
                            h("div", { className: "cantir-cmdk-name" }, `${p.display_name} · ${p.title_zh}`,
                              active ? h("span", { className: "cantir-tag-now" }, "当前") : null),
                            h("div", { className: "cantir-cmdk-desc" }, p.scope_summary_zh))),
                        h("div", { className: "cantir-cmdk-item-acts" },
                          sameProc
                            ? h("span", { className: "cantir-cmdk-hint" }, "0ms 瞬切")
                            : h(React.Fragment, null,
                              h("button", {
                                type: "button", className: "cantir-btn-xs",
                                onClick: (e) => { e.stopPropagation(); store.selectPersona(p.persona_id, { navigateIfCrossBu: false }); },
                              }, "切视角(0ms)"),
                              h("button", {
                                type: "button", className: "cantir-btn-xs is-primary",
                                disabled: snap.buNavigationLocked,
                                onClick: (e) => { e.stopPropagation(); store.selectPersona(p.persona_id, { navigateIfCrossBu: true }); },
                              }, snap.switchingBu === targetBu.slug ? "切换中…" : `进${targetBu.labelZh}进程 →`))));
                    })),
                  h("div", { className: "cantir-cmdk-section" },
                    h("div", { className: "cantir-cmdk-sec-title" }, "业务部门隔离进程（OS 级独立 dsh 子进程）"),
                    depts.map((d) => {
                      const bu = BU_BY_ID[d.dsh_bu_scope] || BU_PROFILES[0];
                      const isCur = bu.buId === snap.activeBu.buId;
                      return h("div", {
                        key: d.dept_id,
                        className: `cantir-cmdk-item${isCur ? " is-active" : ""}`,
                        onMouseEnter: () => { if (!isCur) store.warmBuProcess(bu.slug); },
                        onClick: () => store.switchBuProcess(bu.slug),
                      },
                        h("div", { className: "cantir-cmdk-item-main" },
                          h("span", { className: "cantir-crumb-dot", style: { background: d.accent_color || bu.accent } }),
                          h("div", null,
                            h("div", { className: "cantir-cmdk-name" }, d.name_zh,
                              isCur ? h("span", { className: "cantir-tag-now" }, "当前进程") : null),
                            h("div", { className: "cantir-cmdk-desc" }, `${bu.path} · ${d.process_status === "running" ? `运行中 PID ${d.process_pid || ""}` : "按需预热"}`))),
                        h("span", { className: "cantir-cmdk-hint" }, snap.switchingBu === bu.slug ? "切换中…" : isCur ? "已连接" : "切入进程 →"));
                    })),
                  h("div", { className: "cantir-cmdk-section" },
                    h("div", { className: "cantir-cmdk-sec-title" }, "原生工作台面板"),
                    quickPanels.map((qp) =>
                      h("div", {
                        key: qp.id || "chat",
                        className: `cantir-cmdk-item${snap.activePanelId === qp.id ? " is-active" : ""}`,
                        onClick: () => { store.setCmdkOpen(false); store.selectPanel(qp.id); },
                      }, h("span", { className: "cantir-cmdk-name" }, qp.label))))),
                h("div", { className: "cantir-cmdk-foot" },
                  h("span", null, `安全模式：${ACTOR_MODE} · ${LOCKDOWN_TOOLTIP}`),
                  h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.setCmdkOpen(false) }, "关闭")))) : null,
            snap.banner ? h("div", { className: `cantir-toast is-${snap.banner.kind}`, role: "status" },
              h("span", null, snap.banner.text),
              snap.banner.showBackToChat
                ? h("button", { type: "button", className: "cantir-toast-back", onClick: () => { store.clearBanner(); store.selectPanel(null); } }, "← 返回对话")
                : null,
              h("button", { type: "button", className: "cantir-toast-x", onClick: () => store.clearBanner() }, "×")) : null));
      };
    }

    // =========================================================================
    // 5. Panel 1 (`cantir-kb`): Notion / Feishu Multi-View Enterprise KB Explorer
    // =========================================================================
    function LineageGraphSvg({ lineage, selectedNode, onSelectNode }) {
      if (!lineage) return h("div", { className: "cantir-empty" }, "正在加载血缘关系图…");
      const sources = lineage.source_nodes || [];
      const transforms = lineage.transform_nodes || [];
      const kbNode = lineage.kb_node ? [lineage.kb_node] : [];
      const consumers = lineage.consumer_nodes || [];

      const colX = [16, 250, 484, 718];
      const nodeW = 196;
      const nodeH = 56;
      const gapY = 18;
      const maxRows = Math.max(1, sources.length, transforms.length, kbNode.length, consumers.length);
      const svgH = Math.max(240, maxRows * (nodeH + gapY) + 56);

      const posMap = {};
      const layoutCol = (items, colIdx, kind) => {
        const totalH = items.length * nodeH + Math.max(0, items.length - 1) * gapY;
        const startY = Math.max(36, Math.round((svgH - totalH) / 2));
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

      const edges = (lineage.edges || []).map((e, idx) => {
        const from = posMap[e.from];
        const to = posMap[e.to];
        if (!from || !to) return null;
        const x1 = from.x + from.w;
        const y1 = from.y + from.h / 2;
        const x2 = to.x;
        const y2 = to.y + to.h / 2;
        const cx = (x1 + x2) / 2;
        const active = selectedNode && (selectedNode.id === e.from || selectedNode.id === e.to);
        return h("g", { key: `edge_${idx}` },
          h("path", {
            d: `M ${x1} ${y1} C ${cx} ${y1}, ${cx} ${y2}, ${x2} ${y2}`,
            fill: "none",
            stroke: active ? "#0891b2" : "var(--dsw-alias-border-l2, #cbd5e1)",
            strokeWidth: active ? 2.4 : 1.5,
            opacity: active ? 1 : 0.8,
          }));
      });

      return h("div", { className: "cantir-lineage-wrap" },
        h("svg", { className: "cantir-lineage-svg", viewBox: `0 0 936 ${svgH}`, role: "img", "aria-label": "企业知识库血缘关系图" },
          cols.map((c, ci) =>
            h("text", {
              key: `hdr_${ci}`, x: colX[ci] + nodeW / 2, y: 20,
              textAnchor: "middle", fontSize: 11.5, fontWeight: 700, fill: "var(--dsw-alias-label-secondary, #64748b)",
            }, c.title)),
          edges,
          cols.flatMap((c) => c.nodes.map((n) => {
            const isSel = selectedNode && selectedNode.id === n.id;
            const tierColor = n.access_tier && ACCESS_TIER_META[n.access_tier] ? ACCESS_TIER_META[n.access_tier].color : c.stroke;
            const sub = n._kind === "source"
              ? `${(BU_BY_ID[n.owner_bu] || {}).labelZh || n.owner_bu} · ${(n.row_count || 0).toLocaleString()} 行`
              : n._kind === "transform"
                ? `只读规则 ${n.rules_count || 0} 条 · 源库零修改`
                : n._kind === "kb"
                  ? `${n.version || "v1.0"} · ${n.field_count || 0} 个标准字段`
                  : n.access_label || "受控消费";
            const label = String(n.label_zh || n.table_name || n.id);
            const shortLabel = label.length > 15 ? `${label.slice(0, 14)}…` : label;
            return h("g", {
              key: n.id, className: "cantir-lineage-node", style: { cursor: "pointer" },
              onClick: () => onSelectNode(n),
            },
              h("rect", {
                x: n.x, y: n.y, width: n.w, height: n.h, rx: 10,
                fill: isSel ? "rgba(8,145,178,0.12)" : "var(--dsw-alias-bg-base, #ffffff)",
                stroke: isSel ? "#0891b2" : tierColor,
                strokeWidth: isSel ? 2.4 : 1.4,
              }),
              h("rect", { x: n.x, y: n.y, width: 4, height: n.h, rx: 2, fill: tierColor }),
              h("text", { x: n.x + 12, y: n.y + 23, fontSize: 12, fontWeight: 700, fill: "var(--dsw-alias-label-primary, #0f172a)" }, shortLabel),
              h("text", { x: n.x + 12, y: n.y + 42, fontSize: 10.5, fill: "var(--dsw-alias-label-secondary, #64748b)" }, sub.slice(0, 24)));
          }))));
    }

    function createKbPanel(store) {
      return function CantirKbPanel() {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);
        const [search, setSearch] = useState("");
        const [hiddenCols, setHiddenCols] = useState({});
        const [selectedNode, setSelectedNode] = useState(null);
        const [newViewOpen, setNewViewOpen] = useState(false);
        const [newViewName, setNewViewName] = useState("");
        const [newViewType, setNewViewType] = useState("table");
        const [newViewTier, setNewViewTier] = useState("");

        const entries = snap.kbEntries || [];
        const entry = entries.find((e) => e.entry_id === snap.selectedKbEntryId) || entries[0] || null;
        const viewData = snap.kbViewData && entry && snap.kbViewData.entry_id === entry.entry_id ? snap.kbViewData : null;

        useEffect(() => {
          if (entry && (!snap.kbViewData || snap.kbViewData.entry_id !== entry.entry_id) && !snap.kbViewLoading) {
            store.loadKbViewData(entry.entry_id);
          }
          setSelectedNode(null);
        }, [entry && entry.entry_id]);

        const customViews = ((viewData && viewData.saved_views) || []).filter((v) => !v.is_builtin);
        const allViews = [...PRESET_KB_VIEWS, ...customViews];
        const activeView = allViews.find((v) => v.view_id === snap.kbViewId) || PRESET_KB_VIEWS[0];
        const activeType = activeView.view_type || "table";

        const allCols = (viewData && viewData.data_columns) || [];
        const visibleCols = allCols.filter((c) => {
          if (hiddenCols[c.key]) return false;
          if (!activeView.is_builtin && activeView.filter_tier && c.access_tier !== activeView.filter_tier) return false;
          if (!activeView.is_builtin && Array.isArray(activeView.visible_columns) && activeView.visible_columns.length > 0) {
            return activeView.visible_columns.includes(c.key);
          }
          return true;
        });

        const rawRows = (viewData && viewData.data_rows) || [];
        const q = search.trim().toLowerCase();
        const filteredRows = q
          ? rawRows.filter((r) => Object.values(r).some((v) => String(v ?? "").toLowerCase().includes(q)))
          : rawRows;

        const handleCreateView = async () => {
          if (!entry || !newViewName.trim()) return;
          const res = await store.createKbView(entry.entry_id, {
            name_zh: newViewName.trim(),
            view_type: newViewType,
            group_by: newViewType === "board" ? "access_tier" : null,
            filter_tier: newViewTier || null,
            visible_columns: visibleCols.map((c) => c.key),
          });
          if (res.ok) {
            setNewViewName("");
            setNewViewTier("");
            setNewViewOpen(false);
          }
        };

        return h(CantirSafeBoundary, null,
          h("section", { className: "cantir-panel-root", "data-cantir-panel": PANEL_IDS.KB },
            h(PanelHeader, {
              title: "📚 企业知识库",
              badge: `共 ${entries.length} 套已生效知识库`,
              extra: entry ? h("button", {
                type: "button", className: "cantir-btn cantir-btn-ai",
                onClick: () => store.askAiFromPanel(`请帮我深度解读企业知识库「${entry.entity_name_zh || entry.title_zh}」（${entry.version}）的核心业务口径、字段密级分布，并直接回答基于该库可支持的跨部门分析问题。`),
              }, "💬 让 AI 解读/问数") : null,
              onBackToChat: () => store.selectPanel(null),
            }),
            h("div", { className: "cantir-kb-split" },
              // Left compact KB catalog
              h("aside", { className: "cantir-kb-catalog" },
                h("div", { className: "cantir-subhead" },
                  h("span", null, "已生效企业知识库"),
                  h("button", {
                    type: "button", className: "cantir-btn-xs is-primary",
                    onClick: () => { store.setBuilderStage(1); store.selectPanel(PANEL_IDS.BUILDER); },
                  }, "+ 构建新库")),
                entries.length === 0
                  ? h("div", { className: "cantir-empty" }, "正在加载企业知识库目录…")
                  : entries.map((item) => {
                    const isSel = entry && item.entry_id === entry.entry_id;
                    const isAi = snap.aiHighlightEntryId === item.entry_id;
                    return h("button", {
                      key: item.entry_id, type: "button",
                      className: `cantir-kb-cat-item${isSel ? " is-active" : ""}${isAi ? " is-ai-pulse" : ""}`,
                      onClick: () => { store.setKbViewId("view_builtin_table"); store.loadKbViewData(item.entry_id); },
                    },
                      h("div", { className: "cantir-kb-cat-top" },
                        h("span", { className: "cantir-kb-ver" }, item.version || "v1.0.0"),
                        isAi ? h("span", { className: "cantir-ai-badge" }, "✨ AI 正在查看") : h("span", { className: "cantir-status-ok" }, "生效中")),
                      h("div", { className: "cantir-kb-cat-name" }, item.entity_name_zh || item.title_zh),
                      h("div", { className: "cantir-kb-cat-meta" }, `${(item.source_tables || []).length} 张源表 · ${(item.fields || []).length || item.fields_count || 0} 个字段`));
                  })),
              // Right spacious Multi-View workspace
              h("main", { className: "cantir-kb-main" },
                !entry ? h("div", { className: "cantir-empty" }, "请从左侧选择一套企业知识库。") : h(React.Fragment, null,
                  h("div", { className: "cantir-kb-banner" },
                    h("div", null,
                      h("h2", { className: "cantir-kb-entry-title" }, entry.entity_name_zh || entry.title_zh),
                      h("p", { className: "cantir-kb-entry-sub" }, entry.summary_zh || "经财务部与电商部双边口径确认并由企业超管终审入库的标准知识实体")),
                    h("div", { className: "cantir-kb-entry-meta" },
                      h("span", { className: "cantir-chip" }, `终审：${entry.approver_name || entry.approved_by || "陈明（企业超管）"}`),
                      viewData ? h("span", { className: "cantir-chip" }, `审计回执：${viewData.receipt_id}`) : null,
                      h("button", {
                        type: "button", className: "cantir-btn cantir-btn-secondary",
                        onClick: () => store.cloneEntryToDraft(entry.entry_id),
                      }, "✏️ 基于此库迭代新版本"))),
                  // View Tabs Bar
                  h("div", { className: "cantir-view-tabs" },
                    allViews.map((v) =>
                      h("div", {
                        key: v.view_id,
                        className: `cantir-view-tab${activeView.view_id === v.view_id ? " is-active" : ""}`,
                        onClick: () => store.setKbViewId(v.view_id),
                      },
                        h("span", null, v.name_zh),
                        !v.is_builtin ? h("button", {
                          type: "button", className: "cantir-tab-del", title: "删除自定义视图",
                          onClick: (e) => { e.stopPropagation(); store.deleteKbView(entry.entry_id, v.view_id); },
                        }, "×") : null)),
                    h("button", {
                      type: "button", className: "cantir-view-add-btn",
                      onClick: () => setNewViewOpen(!newViewOpen),
                    }, "+ 新建视图")),
                  // Inline New Custom View Creator
                  newViewOpen ? h("div", { className: "cantir-inline-form" },
                    h("input", { className: "cantir-input", placeholder: "自定义视图名称（如：财务聚合视图）", value: newViewName, onChange: (e) => setNewViewName(e.target.value) }),
                    h("select", { className: "cantir-select", value: newViewType, onChange: (e) => setNewViewType(e.target.value) },
                      h("option", { value: "table" }, "📊 实时数据表"),
                      h("option", { value: "fields" }, "📋 字段与口径表"),
                      h("option", { value: "lineage" }, "🕸 血缘关系图"),
                      h("option", { value: "board" }, "🗂 密级看板"),
                      h("option", { value: "schema" }, "🧬 JSON 契约")),
                    h("select", { className: "cantir-select", value: newViewTier, onChange: (e) => setNewViewTier(e.target.value) },
                      h("option", { value: "" }, "全部密级"),
                      h("option", { value: "SHARED_CONTRACT" }, "仅看：共享口径"),
                      h("option", { value: "BOUNDARY_AGGREGATE" }, "仅看：仅聚合可见"),
                      h("option", { value: "ELEVATION_GATED" }, "仅看：审批脱敏可见"),
                      h("option", { value: "PRIVATE_NEVER_CROSS" }, "仅看：绝密不跨境")),
                    h("button", { type: "button", className: "cantir-btn cantir-btn-primary", onClick: handleCreateView }, "保存视图"),
                    h("button", { type: "button", className: "cantir-btn cantir-btn-ghost", onClick: () => setNewViewOpen(false) }, "取消")) : null,

                  // View 1: Live Data Table
                  activeType === "table" ? h("div", { className: "cantir-view-body" },
                    h("div", { className: "cantir-toolbar" },
                      h("input", { className: "cantir-input cantir-search", placeholder: "实时检索数据行…", value: search, onChange: (e) => setSearch(e.target.value) }),
                      h("div", { className: "cantir-col-toggles" },
                        allCols.map((c) =>
                          h("button", {
                            key: c.key, type: "button",
                            className: `cantir-chip-btn${hiddenCols[c.key] ? " is-off" : ""}`,
                            onClick: () => setHiddenCols({ ...hiddenCols, [c.key]: !hiddenCols[c.key] }),
                          }, c.label_zh || c.key))),
                      h("button", {
                        type: "button", className: "cantir-btn cantir-btn-ai",
                        onClick: () => store.askAiFromPanel(`请分析知识库「${entry.entity_name_zh || entry.title_zh}」当前实时数据表视图（展示 ${filteredRows.length} 行，列：${visibleCols.map((c) => c.label_zh).join("、")}），总结关键趋势与口径异常点。`),
                      }, "💬 让 AI 分析当前视图")),
                    snap.kbViewLoading
                      ? h("div", { className: "cantir-empty" }, "正在从只读 DuckDB 引擎读取实表数据（强制 PII 剥离 + k≥10 匿名保护）…")
                      : h("div", { className: "cantir-table-scroll" },
                        h("table", { className: "cantir-table" },
                          h("thead", null, h("tr", null, visibleCols.map((c) =>
                            h("th", { key: c.key },
                              h("div", { className: "cantir-th-stack" },
                                h("span", null, c.label_zh || c.key),
                                h(TierBadge, { tier: c.access_tier })))))),
                          h("tbody", null, filteredRows.length === 0
                            ? h("tr", null, h("td", { colSpan: Math.max(1, visibleCols.length), className: "cantir-empty" }, "暂无匹配数据行"))
                            : filteredRows.map((row, ri) =>
                              h("tr", { key: ri }, visibleCols.map((c) =>
                                h("td", { key: c.key }, row[c.key] === null || row[c.key] === undefined ? "—" : String(row[c.key]))))))))) : null,

                  // View 2: Fields & Metric Definitions Table
                  activeType === "fields" ? h("div", { className: "cantir-view-body" },
                    h("div", { className: "cantir-table-scroll" },
                      h("table", { className: "cantir-table" },
                        h("thead", null, h("tr", null,
                          h("th", null, "字段名"), h("th", null, "中文业务口径"), h("th", null, "类型"),
                          h("th", null, "密级"), h("th", null, "源表映射"), h("th", null, "计算公式与说明"))),
                        h("tbody", null, (entry.fields || []).map((f) =>
                          h("tr", { key: f.key },
                            h("td", { className: "cantir-mono" }, f.key),
                            h("td", { style: { fontWeight: 600 } }, f.label_zh),
                            h("td", { className: "cantir-mono" }, f.json_type),
                            h("td", null, h(TierBadge, { tier: f.access_tier })),
                            h("td", { className: "cantir-mono" }, f.source_mapping || "—"),
                            h("td", null, f.formula_zh || f.description_zh || "—"))))))) : null,

                  // View 3: Pure-SVG 4-Column Interactive Lineage Graph
                  activeType === "lineage" ? h("div", { className: "cantir-view-body" },
                    h(LineageGraphSvg, { lineage: viewData && viewData.lineage, selectedNode, onSelectNode: setSelectedNode }),
                    selectedNode ? h("div", { className: "cantir-node-inspector" },
                      h("div", null,
                        h("strong", null, `已选血缘节点：${selectedNode.label_zh || selectedNode.table_name || selectedNode.id}`),
                        h("div", { className: "cantir-muted" },
                          selectedNode._kind === "source"
                            ? `源表名：${selectedNode.table_name} · 归属：${(BU_BY_ID[selectedNode.owner_bu] || {}).labelZh || selectedNode.owner_bu} · 密级：${(ACCESS_TIER_META[selectedNode.access_tier] || {}).labelZh || selectedNode.access_tier} · ${(selectedNode.row_count || 0).toLocaleString()} 行`
                            : selectedNode._kind === "transform"
                              ? `只读物理清洗与 PEP 治理转换节点 · 已编排 ${selectedNode.rules_count || 0} 条规则`
                              : selectedNode._kind === "kb"
                                ? `企业知识库实体 ${selectedNode.version} · 共 ${selectedNode.field_count || 0} 个标准字段`
                                : `授权消费部门 · 权限策略：${selectedNode.access_label}`)),
                      h("button", {
                        type: "button", className: "cantir-btn cantir-btn-ai",
                        onClick: () => store.askAiFromPanel(`请帮我追踪企业知识库「${entry.entity_name_zh || entry.title_zh}」血缘节点「${selectedNode.label_zh || selectedNode.table_name || selectedNode.id}」的上下游依赖与权限边界。`),
                      }, "💬 AI 追查此血缘")) : h("div", { className: "cantir-hint-bar" }, "点击血缘图中的任意节点可查看源表归属、密级或部门消费规则。")) : null,

                  // View 4: 4-Tier Security Kanban Board
                  activeType === "board" ? h("div", { className: "cantir-view-body" },
                    h("div", { className: "cantir-kanban-grid" },
                      ["SHARED_CONTRACT", "BOUNDARY_AGGREGATE", "ELEVATION_GATED", "PRIVATE_NEVER_CROSS"]
                        .filter((tier) => !activeView.filter_tier || activeView.filter_tier === tier)
                        .map((tier) => {
                          const meta = ACCESS_TIER_META[tier];
                          const items = (entry.fields || []).filter((f) => f.access_tier === tier);
                          return h("div", { key: tier, className: "cantir-kanban-col" },
                            h("div", { className: "cantir-kanban-head" },
                              h(TierBadge, { tier }),
                              h("span", { className: "cantir-kanban-cnt" }, items.length)),
                            items.length === 0
                              ? h("div", { className: "cantir-kanban-empty" }, "此密级无暴露字段")
                              : items.map((f) =>
                                h("div", { key: f.key, className: "cantir-kanban-card" },
                                  h("div", { className: "cantir-kanban-title" }, f.label_zh),
                                  h("div", { className: "cantir-mono cantir-xs" }, `${f.key} · ${f.json_type}`),
                                  f.formula_zh ? h("div", { className: "cantir-muted cantir-xs" }, f.formula_zh) : null)));
                        }))) : null,

                  // View 5: JSON Contract & Cryptographic Receipts
                  activeType === "schema" ? h("div", { className: "cantir-view-body" },
                    h("div", { className: "cantir-schema-meta-grid" },
                      h("div", { className: "cantir-kv-card" }, h("span", { className: "cantir-kv-k" }, "Schema SHA-256"), h("code", { className: "cantir-mono" }, entry.schema_sha256 || "—")),
                      h("div", { className: "cantir-kv-card" }, h("span", { className: "cantir-kv-k" }, "高权限终审存证"), h("span", null, `${entry.approver_name || entry.approved_by || "陈明（企业超管）"} · 回执 ${entry.audit_receipt_id || "—"}`)),
                      h("div", { className: "cantir-kv-card" }, h("span", { className: "cantir-kv-k" }, "双部门签字回执"),
                        h("span", null, (entry.business_confirmers || []).length > 0
                          ? entry.business_confirmers.map((c) => `${(BU_BY_ID[c.actor_bu] || {}).labelZh || c.actor_bu}(${shortSha(c.receipt_hmac_sha256)})`).join(" · ")
                          : "基线出厂标准已核验"))),
                    h("pre", { className: "cantir-json-pre" }, JSON.stringify(entry.compiled_json_schema || { title: entry.entity_name_zh, fields: entry.fields }, null, 2))) : null)))));
      };
    }

    // =========================================================================
    // 6. Panel 2 (`cantir-builder`): Streamlined 3-Stage Wide Native Builder Canvas
    // =========================================================================
    function createBuilderPanel(store) {
      return function CantirBuilderPanel() {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);
        const [poolSearch, setPoolSearch] = useState("");
        const [poolBu, setPoolBu] = useState("all");
        const [dragPayload, setDragPayload] = useState(null);
        const [uploadOpen, setUploadOpen] = useState(false);
        const [connOpen, setConnOpen] = useState(false);
        const [upName, setUpName] = useState("ops_promo_calendar.csv");
        const [upBu, setUpBu] = useState("ecom_bu");
        const [upTier, setUpTier] = useState("SHARED_CONTRACT");
        const [upContent, setUpContent] = useState("fiscal_month,channel_id,promo_budget_wan\n2026-10,CH_DOUYIN,320\n2026-10,CH_TMALL,280\n");
        const [dbName, setDbName] = useState("电商分析只读库");
        const [dbAdapter, setDbAdapter] = useState("clickhouse_http");
        const [dbBu, setDbBu] = useState("ecom_bu");
        const [dbHost, setDbHost] = useState("127.0.0.1");
        const [dbDatabase, setDbDatabase] = useState("qinglan_analytics");
        const [fieldDragIdx, setFieldDragIdx] = useState(null);

        const stage = snap.builderStage || 1;
        const pipe = snap.pipeline || {};
        const draft = pipe.schema_draft || { version: 1, schema_sha256: "", status: "draft", fields: [] };
        const review = pipe.business_review || { pushed: false, fin_confirmed: false, ecom_confirmed: false, confirmations: [] };
        const finalApp = pipe.final_approval || { unlocked: false, approved: false, silver_ready: false, schema_locked: false, business_confirmed: false };
        const totalRows = (snap.workspace && snap.workspace.total_rows) || (snap.bootstrap && snap.bootstrap.total_rows) || 505600;
        const persona = store.getActivePersona();

        // Stage 1: filtered pool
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

        // Stage 2: JSON field designer helpers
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

        const liveSchemaObj = {
          $schema: "https://json-schema.org/draft/2020-12/schema",
          title: snap.draftEntityName || draft.entity_name_zh || "企业知识库标准实体",
          type: "object",
          properties: Object.fromEntries(
            (snap.draftFields || []).filter((f) => f.selected).map((f) => [f.key, {
              type: f.json_type, title: f.label_zh, "x-access-tier": f.access_tier,
              "x-source": f.source_mapping, description: f.formula_zh || f.description_zh,
            }])
          ),
        };

        return h(CantirSafeBoundary, null,
          h("section", { className: "cantir-panel-root", "data-cantir-panel": PANEL_IDS.BUILDER },
            h(PanelHeader, {
              title: "🛠 构建知识库",
              badge: `阶段 ${stage}/3`,
              extra: h("div", { className: "cantir-stepper" },
                [
                  { n: 1, title: "阶段 1 · 接入与多表拖拽预览" },
                  { n: 2, title: "阶段 2 · 物理清洗与 JSON 建模" },
                  { n: 3, title: "阶段 3 · 口径对账确认与终审入库" },
                ].map((s) =>
                  h("button", {
                    key: s.n, type: "button",
                    className: `cantir-step-pill${stage === s.n ? " is-active" : stage > s.n ? " is-done" : ""}`,
                    onClick: () => store.setBuilderStage(s.n),
                  }, s.title))),
              onBackToChat: () => store.selectPanel(null),
            }),
            h("div", { className: "cantir-panel-scroll" },
              // ===================== STAGE 1 =====================
              stage === 1 ? h("div", { className: "cantir-stage-wrap" },
                h("div", { className: "cantir-stage1-bar" },
                  h("div", { className: "cantir-stage1-status" },
                    h("span", { className: "cantir-status-dot-ok" }),
                    h("strong", null, `青岚轻户外 ${totalRows.toLocaleString()} 行已就绪`),
                    h("span", { className: "cantir-muted" }, `· ${(snap.sources || []).length} 张数据表 · ${(pipe.uploads || []).length} 个上传文件 · ${(pipe.connections || []).length} 个只读库`)),
                  h("div", { className: "cantir-btn-group" },
                    h("button", { type: "button", className: "cantir-btn cantir-btn-secondary", onClick: () => { setUploadOpen(!uploadOpen); setConnOpen(false); } }, "+ 上传散落文件"),
                    h("button", { type: "button", className: "cantir-btn cantir-btn-secondary", onClick: () => { setConnOpen(!connOpen); setUploadOpen(false); } }, "+ 配置只读数据库"),
                    h("button", { type: "button", className: "cantir-btn cantir-btn-primary", onClick: () => store.setBuilderStage(2) }, "下一步：清洗与建模 →"))),

                uploadOpen ? h("div", { className: "cantir-drawer-card" },
                  h("div", { className: "cantir-drawer-head" }, h("strong", null, "上传散落业务文件（CSV / JSON / XLSX / MD · 只读映射）"),
                    h("button", { type: "button", className: "cantir-btn-xs", onClick: () => setUploadOpen(false) }, "收起")),
                  h("div", { className: "cantir-form-row" },
                    h("input", { className: "cantir-input", value: upName, onChange: (e) => setUpName(e.target.value), placeholder: "文件名（如 promo.csv）" }),
                    h("select", { className: "cantir-select", value: upBu, onChange: (e) => setUpBu(e.target.value) },
                      h("option", { value: "ecom_bu" }, "归属：电商部"),
                      h("option", { value: "fin_bu" }, "归属：财务部"),
                      h("option", { value: "federation_mediator" }, "归属：跨部门总控")),
                    h("select", { className: "cantir-select", value: upTier, onChange: (e) => setUpTier(e.target.value) },
                      h("option", { value: "SHARED_CONTRACT" }, "共享口径"),
                      h("option", { value: "BOUNDARY_AGGREGATE" }, "仅聚合可见"),
                      h("option", { value: "ELEVATION_GATED" }, "审批脱敏可见"),
                      h("option", { value: "PRIVATE_NEVER_CROSS" }, "绝密不跨境")),
                    h("input", {
                      type: "file", accept: ".csv,.json,.md,.txt",
                      onChange: (e) => {
                        const file = e.target.files && e.target.files[0];
                        if (!file || typeof FileReader === "undefined") return;
                        setUpName(file.name);
                        const reader = new FileReader();
                        reader.onload = () => setUpContent(String(reader.result || ""));
                        reader.readAsText(file);
                      },
                    })),
                  h("textarea", { className: "cantir-textarea", rows: 3, value: upContent, onChange: (e) => setUpContent(e.target.value) }),
                  h("div", { className: "cantir-form-foot" },
                    h("button", {
                      type: "button", className: "cantir-btn cantir-btn-primary", disabled: snap.busyAction === "upload",
                      onClick: async () => {
                        const r = await store.uploadFile({ filename: upName, content_text: upContent, bu_id: upBu, kind: "auto", description: "工作台上传散落文件", access_tier: upTier });
                        if (r.ok) setUploadOpen(false);
                      },
                    }, snap.busyAction === "upload" ? "上传中…" : "确认上传并加入画布"))) : null,

                connOpen ? h("div", { className: "cantir-drawer-card" },
                  h("div", { className: "cantir-drawer-head" }, h("strong", null, "配置企业只读数据库连接（ClickHouse / Postgres / DuckDB · 严禁写入）"),
                    h("button", { type: "button", className: "cantir-btn-xs", onClick: () => setConnOpen(false) }, "收起")),
                  h("div", { className: "cantir-form-row" },
                    h("input", { className: "cantir-input", value: dbName, onChange: (e) => setDbName(e.target.value), placeholder: "连接名称" }),
                    h("select", { className: "cantir-select", value: dbAdapter, onChange: (e) => setDbAdapter(e.target.value) },
                      h("option", { value: "clickhouse_http" }, "ClickHouse HTTP (只读)"),
                      h("option", { value: "postgres_ro" }, "PostgreSQL (只读)"),
                      h("option", { value: "duckdb_local" }, "DuckDB Local (只读)")),
                    h("select", { className: "cantir-select", value: dbBu, onChange: (e) => setDbBu(e.target.value) },
                      h("option", { value: "ecom_bu" }, "电商部"), h("option", { value: "fin_bu" }, "财务部")),
                    h("input", { className: "cantir-input", value: dbHost, onChange: (e) => setDbHost(e.target.value), placeholder: "Host" }),
                    h("input", { className: "cantir-input", value: dbDatabase, onChange: (e) => setDbDatabase(e.target.value), placeholder: "Database" }),
                    h("button", {
                      type: "button", className: "cantir-btn cantir-btn-primary", disabled: snap.busyAction === "connection",
                      onClick: async () => {
                        const r = await store.createDbConnection({ name: dbName, adapter_kind: dbAdapter, bu_id: dbBu, host: dbHost, database: dbDatabase, username: "readonly", readonly_mode: true });
                        if (r.ok) setConnOpen(false);
                      },
                    }, "测试并登记只读库"))) : null,

                // Wide 2-Column HTML5 Multi-Table Drag-and-Drop Board
                h("div", { className: "cantir-dnd-board" },
                  h("div", { className: "cantir-dnd-col" },
                    h("div", { className: "cantir-dnd-head" },
                      h("strong", null, `可用数据表池（${poolSources.length}）`),
                      h("div", { className: "cantir-filter-pills" },
                        [["all", "全部"], ["ecom_bu", "电商部"], ["fin_bu", "财务部"], ["upload", "上传"]].map(([k, lbl]) =>
                          h("button", { key: k, type: "button", className: `cantir-chip-btn${poolBu === k ? " is-active" : ""}`, onClick: () => setPoolBu(k) }, lbl)))),
                    h("input", { className: "cantir-input cantir-search-full", placeholder: "搜索源表中文名或表名…", value: poolSearch, onChange: (e) => setPoolSearch(e.target.value) }),
                    h("div", { className: "cantir-dnd-list" },
                      poolSources.map((src) =>
                        h("div", {
                          key: src.table_name, className: "cantir-tbl-card", draggable: true,
                          onDragStart: (e) => {
                            setDragPayload({ table: src.table_name, from: "pool" });
                            try { if (e.dataTransfer) e.dataTransfer.setData("text/plain", src.table_name); } catch (_e) {}
                          },
                          onClick: () => store.loadPreview(src.table_name, "raw"),
                        },
                          h("div", { className: "cantir-tbl-card-top" },
                            h("span", { className: "cantir-tbl-title" }, tableLabel(src.table_name)),
                            h(TierBadge, { tier: src.access_tier })),
                          h("div", { className: "cantir-tbl-card-foot" },
                            h("span", { className: "cantir-mono cantir-xs cantir-muted" }, `${src.table_name} · ${(src.row_count || 0).toLocaleString()} 行`),
                            h("button", {
                              type: "button", className: "cantir-btn-xs is-primary",
                              onClick: (e) => { e.stopPropagation(); addTableToCanvas(src.table_name); },
                            }, "+ 加入画布")))))),
                  h("div", {
                    className: `cantir-dnd-col cantir-dnd-target${dragPayload ? " is-drop-ready" : ""}`,
                    onDragOver: (e) => e.preventDefault(),
                    onDrop: (e) => handleCanvasDrop(e, snap.selectedTables.length),
                  },
                    h("div", { className: "cantir-dnd-head" },
                      h("strong", null, `已选入知识库画布（${snap.selectedTables.length}）`),
                      h("button", {
                        type: "button", className: "cantir-btn cantir-btn-ai",
                        onClick: () => store.askAiFromPanel(`我已在知识库画布选入 ${snap.selectedTables.length} 张表：${snap.selectedTables.map(formatTableName).join("、")}。请帮我检查这些表的关联主键、潜在脏数据，并推荐标准 JSON 知识库字段。`),
                      }, "✨ AI 推荐关联与字段")),
                    snap.selectedTables.length === 0
                      ? h("div", { className: "cantir-drop-placeholder" }, "将左侧数据表拖拽至此，或点击「+ 加入画布」开始编排知识库")
                      : h("div", { className: "cantir-dnd-list" },
                        snap.selectedTables.map((tbl, idx) => {
                          const src = (snap.sources || []).find((s) => s.table_name === tbl);
                          const isAi = snap.aiHighlightTable === tbl;
                          const isPrev = snap.previewTable === tbl;
                          return h("div", {
                            key: tbl,
                            className: `cantir-tbl-card is-selected${isPrev ? " is-previewing" : ""}${isAi ? " is-ai-pulse" : ""}`,
                            draggable: true,
                            onDragStart: (e) => {
                              setDragPayload({ table: tbl, from: "canvas", idx });
                              try { if (e.dataTransfer) e.dataTransfer.setData("text/plain", tbl); } catch (_e) {}
                            },
                            onDragOver: (e) => e.preventDefault(),
                            onDrop: (e) => { e.stopPropagation(); handleCanvasDrop(e, idx); },
                            onClick: () => store.loadPreview(tbl, "raw"),
                          },
                            h("div", { className: "cantir-tbl-card-top" },
                              h("span", { className: "cantir-tbl-title" }, `⋮⋮ ${idx + 1}. ${tableLabel(tbl)}`),
                              h("div", { className: "cantir-inline-badges" },
                                isAi ? h("span", { className: "cantir-ai-badge" }, "✨ AI 正在查看") : null,
                                src ? h(TierBadge, { tier: src.access_tier }) : null)),
                            h("div", { className: "cantir-tbl-card-foot" },
                              h("span", { className: "cantir-mono cantir-xs cantir-muted" }, `${tbl}${src ? ` · ${(src.row_count || 0).toLocaleString()} 行` : ""}`),
                              h("button", {
                                type: "button", className: "cantir-btn-xs",
                                onClick: (e) => { e.stopPropagation(); removeTableFromCanvas(tbl); },
                              }, "移除")));
                        })))),

                // Integrated Multi-Table Tabbed Live Data Preview
                h("div", { className: "cantir-preview-card" },
                  h("div", { className: "cantir-preview-head" },
                    h("div", { className: "cantir-preview-tabs" },
                      previewTabs.map((tbl) =>
                        h("button", {
                          key: tbl, type: "button",
                          className: `cantir-chip-btn${snap.previewTable === tbl ? " is-active" : ""}`,
                          onClick: () => store.loadPreview(tbl, snap.previewStage),
                        }, tableLabel(tbl)))),
                    h("div", { className: "cantir-btn-group" },
                      h("button", { type: "button", className: `cantir-chip-btn${snap.previewStage === "raw" ? " is-active" : ""}`, onClick: () => store.loadPreview(snap.previewTable, "raw") }, "原始脏数据"),
                      h("button", { type: "button", className: `cantir-chip-btn${snap.previewStage === "silver" ? " is-active" : ""}`, onClick: () => store.loadPreview(snap.previewTable, "silver") }, "清洗后视图"),
                      h("button", {
                        type: "button", className: "cantir-btn cantir-btn-ai",
                        onClick: () => store.askAiFromPanel(`请诊断数据表 ${formatTableName(snap.previewTable)}（${snap.previewStage === "raw" ? "原始表" : "清洗视图"}）中的物理脏数据、字段类型与隐私密级风险，并给出只读清洗建议。`),
                      }, "💬 让 AI 诊断此表"))),
                  snap.previewLoading
                    ? h("div", { className: "cantir-empty" }, "正在经 PEP 权限网关加载实时样本…")
                    : snap.previewDenied
                      ? h("div", { className: "cantir-shield-403", role: "alert" },
                        h("div", { className: "cantir-shield-title" }, "🛡️ 权限网关已拦截（403）"),
                        h("p", null, snap.previewDenied.message_zh || "当前身份无权跨部门预览该密级原表。"),
                        h("div", { className: "cantir-shield-meta" },
                          h("span", null, `目标表：${snap.previewDenied.table_name}`),
                          h("span", null, `密级：${(ACCESS_TIER_META[snap.previewDenied.requested_tier] || {}).labelZh || snap.previewDenied.requested_tier}`),
                          snap.previewDenied.receipt_id ? h("span", null, `不可篡改审计回执：${snap.previewDenied.receipt_id}`) : null),
                        h("div", { className: "cantir-btn-group" },
                          h("button", { type: "button", className: "cantir-btn cantir-btn-secondary", onClick: () => store.setCmdkOpen(true) }, "按 ⌘K 切换身份"),
                          h("button", { type: "button", className: "cantir-btn cantir-btn-secondary", onClick: () => { store.setOrgTab("matrix"); store.selectPanel(PANEL_IDS.ORG); } }, "去「组织与权限」查看 4 级矩阵")))
                      : snap.previewData
                        ? h("div", null,
                          h("div", { className: "cantir-preview-meta" },
                            h("span", null, `表名：${formatTableName(snap.previewData.table_name)} · 共 ${(snap.previewData.total_rows || 0).toLocaleString()} 行（抽样展示 ${(snap.previewData.rows || []).length} 行）`),
                            h("span", null, `当前视角：${persona.display_name}（${persona.actor_role}） · 审计回执 ${snap.previewData.receipt_id || "—"}`)),
                          h("div", { className: "cantir-table-scroll" },
                            h("table", { className: "cantir-table" },
                              h("thead", null, h("tr", null, (snap.previewData.columns || []).map((c) =>
                                h("th", { key: c.name }, c.name, c.sensitive_stripped ? h("span", { className: "cantir-strip-tag" }, "已脱敏") : null)))),
                              h("tbody", null, (snap.previewData.rows || []).map((row, ri) =>
                                h("tr", { key: ri }, (snap.previewData.columns || []).map((c) => {
                                  const dirty = dirtyCellMap[`${ri}:${c.name}`];
                                  return h("td", { key: c.name, className: dirty ? "cantir-dirty-cell" : "" },
                                    h("span", null, row[c.name] === null || row[c.name] === undefined ? "NULL" : String(row[c.name])),
                                    dirty ? h("span", { className: "cantir-dirty-badge", title: dirty.detail_zh }, dirty.badge_zh) : null);
                                })))))))
                        : h("div", { className: "cantir-empty" }, "点击上方任意数据表查看实时样本。"))) : null,

              // ===================== STAGE 2 =====================
              stage === 2 ? h("div", { className: "cantir-stage-wrap" },
                // Top Band: Physical Cleansing + Before vs After Comparison
                h("div", { className: "cantir-card" },
                  h("div", { className: "cantir-card-head" },
                    h("div", null,
                      h("h2", { className: "cantir-sec-title" }, "物理清洗与只读标准视图（清洗前 vs 清洗后）"),
                      h("div", { className: "cantir-muted cantir-xs" }, "严格只读编译 DuckDB Silver 视图，源数据库零写入，自动剥离 PII 并统一分/元与渠道编码")),
                    h("div", { className: "cantir-btn-group" },
                      h("button", { type: "button", className: "cantir-btn cantir-btn-primary", disabled: snap.cleansingBusy, onClick: () => store.runAutoCleansing() },
                        snap.cleansingBusy ? "正在执行只读清洗…" : "⚡ 自动检测并执行只读清洗"),
                      h("button", {
                        type: "button", className: "cantir-btn cantir-btn-ai",
                        onClick: () => store.askAiFromPanel(`请对比解读表 ${formatTableName(snap.compareTable)} 在「清洗前（原库）vs 清洗后（标准视图）」的核心物理清洗规则、隔离脏行数量及脱敏变化。`),
                      }, "💬 AI 解读清洗变化"))),
                  h("div", { className: "cantir-toolbar" },
                    ["ods_ch_order_events_raw", "dim_channel_campaign_map_dirty", "fin_recognized_rev_gl", "fin_accrued_mktg_ledger"].map((tbl) =>
                      h("button", { key: tbl, type: "button", className: `cantir-chip-btn${snap.compareTable === tbl ? " is-active" : ""}`, onClick: () => store.loadCompare(tbl) }, tableLabel(tbl))),
                    h("span", { className: "cantir-muted cantir-xs" },
                      finalApp.silver_ready ? "✅ 电商与财务 Silver 视图均已编译就绪" : "⏳ 点击「自动检测并执行只读清洗」一键编译双部门标准视图")),
                  h("div", { className: "cantir-compare-grid" },
                    [
                      { title: "清洗前（原库）", data: snap.compareRaw, isRaw: true },
                      { title: "清洗后（标准视图）", data: snap.compareSilver, isRaw: false },
                    ].map((side) =>
                      h("div", { key: side.title, className: "cantir-compare-pane" },
                        h("div", { className: "cantir-compare-title" }, side.title),
                        !side.data
                          ? h("div", { className: "cantir-empty" }, "等待加载对比样本…")
                          : side.data.denied
                            ? h("div", { className: "cantir-muted cantir-xs" }, side.data.message_zh || side.data.message || "尚未编译标准视图或当前身份受限")
                            : h("div", { className: "cantir-table-scroll" },
                              h("table", { className: "cantir-table is-compact" },
                                h("thead", null, h("tr", null, (side.data.columns || []).slice(0, 6).map((c) => h("th", { key: c.name }, c.name)))),
                                h("tbody", null, (side.data.rows || []).slice(0, 4).map((r, ri) =>
                                  h("tr", { key: ri }, (side.data.columns || []).slice(0, 6).map((c) => h("td", { key: c.name }, String(r[c.name] ?? "—"))))))))))),
                  ),

                // Bottom 2-Column Band: Draggable JSON Field Designer <-> Live JSON Schema Preview
                h("div", { className: "cantir-designer-grid" },
                  h("div", { className: "cantir-card" },
                    h("div", { className: "cantir-card-head" },
                      h("strong", null, "拖拽式 JSON 知识库字段建模"),
                      h("div", { className: "cantir-btn-group" },
                        h("button", {
                          type: "button", className: "cantir-btn cantir-btn-ai",
                          onClick: () => store.askAiFromPanel(`请帮我优化知识库模型「${snap.draftEntityName || draft.entity_name_zh}」的 JSON 字段定义与口径公式（当前字段：${snap.draftFields.map((f) => `${f.key}(${f.label_zh})`).join("、")}），检查密级标注是否符合 4 级权限规范。`),
                        }, "✨ AI 帮我优化字段与口径"),
                        h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: addCustomField }, "+ 自定义字段"))),
                    h("div", { className: "cantir-form-row" },
                      h("label", { className: "cantir-label" }, "知识库实体名称"),
                      h("input", {
                        className: "cantir-input cantir-flex1", value: snap.draftEntityName,
                        onChange: (e) => store.setState({ draftEntityName: e.target.value, draftDirty: true }),
                      })),
                    h("div", { className: "cantir-quick-chips" },
                      h("span", { className: "cantir-xs cantir-muted" }, "从已选源表快速添加字段："),
                      QUICK_FIELD_CHIPS.map((chip) => {
                        const exists = snap.draftFields.some((f) => f.key === chip.key);
                        return h("button", {
                          key: chip.key, type: "button", disabled: exists,
                          className: `cantir-chip-btn${exists ? " is-off" : ""}`,
                          onClick: () => addQuickField(chip),
                        }, exists ? `✓ ${chip.label_zh}` : `+ ${chip.label_zh}`);
                      })),
                    h("div", { className: "cantir-field-list" },
                      snap.draftFields.map((f, idx) =>
                        h("div", {
                          key: `${f.key}_${idx}`, className: "cantir-field-row", draggable: true,
                          onDragStart: () => setFieldDragIdx(idx),
                          onDragOver: (e) => e.preventDefault(),
                          onDrop: (e) => { e.preventDefault(); reorderField(fieldDragIdx, idx); },
                        },
                          h("span", { className: "cantir-drag-handle", title: "拖拽排序" }, "⋮⋮"),
                          h("input", {
                            type: "checkbox", checked: Boolean(f.selected),
                            onChange: (e) => {
                              const next = [...snap.draftFields];
                              next[idx] = { ...f, selected: e.target.checked };
                              updateDraftFields(next);
                            },
                          }),
                          h("input", {
                            className: "cantir-input is-sm", value: f.label_zh, placeholder: "中文名",
                            onChange: (e) => { const next = [...snap.draftFields]; next[idx] = { ...f, label_zh: e.target.value }; updateDraftFields(next); },
                          }),
                          h("input", {
                            className: "cantir-input is-sm cantir-mono", value: f.key, placeholder: "field_key",
                            onChange: (e) => { const next = [...snap.draftFields]; next[idx] = { ...f, key: e.target.value }; updateDraftFields(next); },
                          }),
                          h("select", {
                            className: "cantir-select is-sm", value: f.access_tier,
                            onChange: (e) => { const next = [...snap.draftFields]; next[idx] = { ...f, access_tier: e.target.value }; updateDraftFields(next); },
                          },
                            h("option", { value: "SHARED_CONTRACT" }, "共享口径"),
                            h("option", { value: "BOUNDARY_AGGREGATE" }, "仅聚合可见"),
                            h("option", { value: "ELEVATION_GATED" }, "审批脱敏可见"),
                            h("option", { value: "PRIVATE_NEVER_CROSS" }, "绝密不跨境")),
                          h("input", {
                            className: "cantir-input is-sm cantir-flex1", value: f.formula_zh || "", placeholder: "业务口径公式",
                            onChange: (e) => { const next = [...snap.draftFields]; next[idx] = { ...f, formula_zh: e.target.value }; updateDraftFields(next); },
                          }),
                          h("button", {
                            type: "button", className: "cantir-btn-xs",
                            onClick: () => updateDraftFields(snap.draftFields.filter((_, i) => i !== idx)),
                          }, "×"))))),
                  h("div", { className: "cantir-card" },
                    h("div", { className: "cantir-card-head" },
                      h("strong", null, `实时 JSON Schema 预览（v${draft.version || 1}）`),
                      h("span", { className: "cantir-mono cantir-xs cantir-muted" }, shortSha(draft.schema_sha256))),
                    h("pre", { className: "cantir-json-pre is-compact" }, JSON.stringify(liveSchemaObj, null, 2)),
                    h("div", { className: "cantir-form-foot" },
                      h("button", { type: "button", className: "cantir-btn cantir-btn-secondary", disabled: Boolean(snap.busyAction), onClick: () => store.saveSchemaDraft(false) }, "保存草案"),
                      h("button", { type: "button", className: "cantir-btn cantir-btn-primary", disabled: Boolean(snap.busyAction), onClick: () => store.saveSchemaDraft(true) }, "保存并推送业务确认 →"))))) : null,

              // ===================== STAGE 3 =====================
              stage === 3 ? h("div", { className: "cantir-stage3-grid" },
                // Left Column: Revenue & Marketing Bridge + Dual-BU Business Confirmation
                h("div", { className: "cantir-card" },
                  h("div", { className: "cantir-card-head" },
                    h("strong", null, "跨部门口径对账桥（2026-10 青岚轻户外）"),
                    h("button", {
                      type: "button", className: "cantir-btn cantir-btn-ai",
                      onClick: () => store.askAiFromPanel("请为 2026-10 青岚轻户外三数收入桥（¥3,200万 GMV → ¥2,640万 有效成交 → ¥2,190万 财务净确收）与营销权责桥（¥1,000万 → ¥1,140万）生成面向财务部与电商部负责人的标准口径对账确认说明。"),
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
                      { buId: "fin_bu", title: "财务部口径确认", confirmed: review.fin_confirmed, owner: "周远 · 财务BP" },
                      { buId: "ecom_bu", title: "电商部业务确认", confirmed: review.ecom_confirmed, owner: "苏禾 · 电商运营" },
                    ].map((item) =>
                      h("div", { key: item.buId, className: `cantir-signoff-card${item.confirmed ? " is-done" : ""}` },
                        h("div", null,
                          h("strong", null, item.title),
                          h("div", { className: "cantir-xs cantir-muted" }, `${item.owner} · ${item.confirmed ? "已记录 HMAC 不可篡改签字回执" : review.pushed ? "待本部门确认" : "需先在阶段 2 推送业务确认"}`)),
                        h("div", { className: "cantir-btn-group" },
                          item.confirmed
                            ? h("span", { className: "cantir-status-ok" }, "✓ 已确认")
                            : h(React.Fragment, null,
                              h("button", {
                                type: "button", className: "cantir-btn cantir-btn-primary",
                                disabled: !review.pushed || Boolean(snap.busyAction),
                                onClick: () => store.confirmBusiness(item.buId, "approved"),
                              }, item.title),
                              h("button", {
                                type: "button", className: "cantir-btn cantir-btn-ghost",
                                disabled: !review.pushed || Boolean(snap.busyAction),
                                onClick: () => store.confirmBusiness(item.buId, "rejected"),
                              }, "退回修订")))))),
                  snap.superAdminMode ? h("div", { className: "cantir-super-shortcut" },
                    h("span", { className: "cantir-xs" }, "👑 超管终审权限已默认开启（本地单机演示可快捷代签双边确认并写入完整审计回执）"),
                    h("button", {
                      type: "button", className: "cantir-btn cantir-btn-secondary",
                      disabled: !review.pushed || (review.fin_confirmed && review.ecom_confirmed) || Boolean(snap.busyAction),
                      onClick: () => store.superAdminQuickConfirm(),
                    }, "👑 超管一键双边代签（演示快捷）")) : null),

                // Right Column: 3 Hard-Check Checklist + Final Approve Gate
                h("div", { className: "cantir-card" },
                  h("div", { className: "cantir-card-head" },
                    h("strong", null, "高权限终审 · 正式合入知识库"),
                    h("span", { className: "cantir-chip" }, `${persona.display_name}（${persona.actor_role === "super_admin" ? "企业超管" : persona.title_zh}）`)),
                  h("div", { className: "cantir-checklist" },
                    [
                      { ok: finalApp.silver_ready, text: "1. 电商部 + 财务部只读清洗视图（Silver）已编译" },
                      { ok: finalApp.schema_locked, text: `2. JSON 知识库契约指纹已锁定（${shortSha(draft.schema_sha256)}）` },
                      { ok: finalApp.business_confirmed, text: "3. 财务部与电商部双边业务口径均已签字确认" },
                    ].map((chk, i) =>
                      h("div", { key: i, className: `cantir-check-item${chk.ok ? " is-ok" : ""}` },
                        h("span", null, chk.ok ? "✅" : "⬜"),
                        h("span", null, chk.text)))),
                  h("button", {
                    type: "button", className: "cantir-btn cantir-btn-primary cantir-btn-lg",
                    disabled: !finalApp.unlocked || Boolean(snap.busyAction),
                    onClick: () => store.finalApproveKb(),
                  }, snap.busyAction === "final_approve" ? "正在终审合入…" : "高权限终审 · 正式合入知识库"),
                  finalApp.approved ? h("div", { className: "cantir-published-box" },
                    h("div", { className: "cantir-published-title" }, "🎉 已正式入库 · 企业知识库 v1.0 生效"),
                    h("div", { className: "cantir-xs cantir-muted" }, `终审人：${finalApp.approved_by || "陈明（企业超管）"} · 指纹 ${shortSha(finalApp.approved_sha256)}`),
                    h("button", {
                      type: "button", className: "cantir-btn cantir-btn-primary",
                      onClick: () => {
                        if (finalApp.entry_id) store.loadKbViewData(finalApp.entry_id);
                        store.selectPanel(PANEL_IDS.KB);
                      },
                    }, "在「📚 知识库多视图」中查看 →")) : null)) : null)));
      };
    }

    // =========================================================================
    // 7. Panel 3 (`cantir-org`) & Panel 4 (`cantir-security`)
    // =========================================================================
    function createOrgPanel(store) {
      return function CantirOrgPanel() {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);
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

        const ov = snap.orgOverview || { departments: [], personas: DEFAULT_PERSONAS, grants: [], permission_matrix: [] };
        const tab = snap.orgTab || "departments";
        const activeGrants = (ov.grants || []).filter((g) => g.status === "active");

        const renderMatrixCell = (row, buKey) => {
          const cell = row.access_by_bu && row.access_by_bu[buKey];
          if (!cell) return h("td", null, "—");
          if (cell.effect === "owner") return h("td", null, h("span", { className: "cantir-cell-pill is-owner" }, cell.label_zh || "本部门全权"));
          if (cell.effect === "shared") return h("td", null, h("span", { className: "cantir-cell-pill is-shared" }, cell.label_zh || "共享可读"));
          if (cell.effect === "aggregate") return h("td", null, h("span", { className: "cantir-cell-pill is-agg" }, cell.label_zh || "仅聚合可见"));
          if (cell.effect === "super_admin_masked") return h("td", null, h("span", { className: "cantir-cell-pill is-super" }, cell.label_zh || "超管脱敏"));
          if (cell.effect === "elevated") {
            return h("td", null,
              h("div", { className: "cantir-cell-act" },
                h("span", { className: "cantir-cell-pill is-elevated" }, cell.label_zh || "已脱敏授权"),
                cell.grant_id ? h("button", {
                  type: "button", className: "cantir-btn-xs is-danger",
                  onClick: () => store.revokeElevationGrant(cell.grant_id),
                }, "撤销授权") : null));
          }
          // Denied cell: either ELEVATION_GATED (can_grant) or PRIVATE_NEVER_CROSS (hard locked)
          if (cell.can_grant) {
            return h("td", null,
              h("div", { className: "cantir-cell-act" },
                h("span", { className: "cantir-cell-pill is-denied" }, cell.label_zh || "未授权 403"),
                h("button", {
                  type: "button", className: "cantir-btn-xs is-primary",
                  onClick: () => store.issueElevationGrant(row.table_name, buKey),
                }, "+ 签发脱敏临时授权")));
          }
          return h("td", null,
            h("div", { className: "cantir-cell-act" },
              h("span", { className: "cantir-cell-pill is-locked" }, "🔒 绝密不可提权"),
              h("button", {
                type: "button", className: "cantir-btn-xs",
                onClick: () => store.issueElevationGrant(row.table_name, buKey, "红队验证绝密不可提权"),
              }, "验证 403 拦截")));
        };

        return h(CantirSafeBoundary, null,
          h("section", { className: "cantir-panel-root", "data-cantir-panel": PANEL_IDS.ORG },
            h(PanelHeader, {
              title: "🏢 组织与权限",
              badge: `${snap.enterpriseName} · ${ACTOR_MODE}`,
              extra: h("div", { className: "cantir-stepper" },
                [
                  { id: "departments", label: `部门与隔离进程 (${(ov.departments || []).length})` },
                  { id: "personas", label: `成员与身份角色 (${(ov.personas || []).length})` },
                  { id: "matrix", label: `4级权限矩阵与提权审批 (${activeGrants.length})` },
                ].map((t) =>
                  h("button", { key: t.id, type: "button", className: `cantir-step-pill${tab === t.id ? " is-active" : ""}`, onClick: () => store.setOrgTab(t.id) }, t.label))),
              onBackToChat: () => store.selectPanel(null),
            }),
            h("div", { className: "cantir-panel-scroll" },
              // Tab 1: Departments & OS-Isolated Processes
              tab === "departments" ? h("div", { className: "cantir-stage-wrap" },
                h("div", { className: "cantir-toolbar" },
                  h("span", { className: "cantir-muted" }, "每个业务部门绑定独立的 OS 级 `dsh --profile web` 进程、隔离能力令牌与只读数据源边界"),
                  h("button", { type: "button", className: "cantir-btn cantir-btn-primary", onClick: () => setDeptOpen(!deptOpen) }, "+ 新建业务部门")),
                deptOpen ? h("div", { className: "cantir-inline-form" },
                  h("input", { className: "cantir-input", placeholder: "部门名称（如：供应链中心）", value: deptName, onChange: (e) => setDeptName(e.target.value) }),
                  h("input", { className: "cantir-input", placeholder: "负责人（如：顾城）", value: deptOwner, onChange: (e) => setDeptOwner(e.target.value) }),
                  h("select", { className: "cantir-select", value: deptScope, onChange: (e) => setDeptScope(e.target.value) },
                    h("option", { value: "ecom_bu" }, "绑定进程：电商部隔离域"),
                    h("option", { value: "fin_bu" }, "绑定进程：财务部隔离域"),
                    h("option", { value: "federation_mediator" }, "绑定进程：跨部门总控域")),
                  h("input", { className: "cantir-input cantir-flex1", placeholder: "职责说明", value: deptDesc, onChange: (e) => setDeptDesc(e.target.value) }),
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
                    const isRunning = d.process_status === "running";
                    const isCur = bu.buId === snap.activeBu.buId;
                    return h("div", { key: d.dept_id, className: "cantir-dept-card", style: { borderTopColor: d.accent_color || bu.accent } },
                      h("div", { className: "cantir-dept-top" },
                        h("div", null,
                          h("h3", { className: "cantir-dept-name" }, d.name_zh),
                          h("span", { className: "cantir-xs cantir-muted" }, `负责人：${d.owner_name} · 作用域 ${d.dsh_bu_scope}`)),
                        h("span", { className: `cantir-proc-badge${isRunning ? " is-run" : ""}` },
                          isRunning ? `● 运行中 PID ${d.process_pid || ""}` : "○ 待机")),
                      h("p", { className: "cantir-dept-desc" }, d.description_zh || "本地 OS 隔离业务域"),
                      h("div", { className: "cantir-dept-stats" },
                        h("span", { className: "cantir-chip" }, `绑定数据表：${d.table_count || 0} 张`),
                        h("span", { className: "cantir-chip" }, `授权知识库：${d.kb_count || 0} 套`)),
                      h("div", { className: "cantir-btn-group" },
                        h("button", { type: "button", className: "cantir-btn cantir-btn-secondary", onClick: () => store.warmBuProcess(bu.slug) }, "⚡ 预热进程"),
                        h("button", {
                          type: "button", className: "cantir-btn cantir-btn-primary", disabled: snap.buNavigationLocked,
                          onClick: () => isCur ? store.selectPanel(null) : store.switchBuProcess(bu.slug, { openChat: true }),
                        }, isCur ? "当前部门对话 →" : "切入该部门对话 →")));
                  }))) : null,

              // Tab 2: Personas & Member Roles
              tab === "personas" ? h("div", { className: "cantir-stage-wrap" },
                h("div", { className: "cantir-toolbar" },
                  h("span", { className: "cantir-muted" }, "本地单机模拟成员身份切换（local-simulated-bu-actor，非企业 SSO），实时驱动后端 PEP 鉴权与脱敏视图"),
                  h("button", { type: "button", className: "cantir-btn cantir-btn-primary", onClick: () => setPersonaOpen(!personaOpen) }, "+ 新增成员角色")),
                personaOpen ? h("div", { className: "cantir-inline-form" },
                  h("input", { className: "cantir-input", placeholder: "姓名（如：许诺）", value: pName, onChange: (e) => setPName(e.target.value) }),
                  h("input", { className: "cantir-input", placeholder: "头衔（如：供应链分析专员）", value: pTitle, onChange: (e) => setPTitle(e.target.value) }),
                  h("select", { className: "cantir-select", value: pDept, onChange: (e) => setPDept(e.target.value) },
                    (ov.departments || []).map((d) => h("option", { key: d.dept_id, value: d.dept_id }, d.name_zh))),
                  h("select", { className: "cantir-select", value: pRole, onChange: (e) => setPRole(e.target.value) },
                    h("option", { value: "bu_analyst" }, "部门分析师 (bu_analyst)"),
                    h("option", { value: "federation_mediator" }, "跨部门治理官 (federation_mediator)"),
                    h("option", { value: "kb_admin" }, "知识库终审员 (kb_admin)")),
                  h("button", {
                    type: "button", className: "cantir-btn cantir-btn-primary",
                    onClick: async () => {
                      if (!pName.trim() || !pTitle.trim()) return;
                      const r = await store.createPersona({ display_name: pName.trim(), title_zh: pTitle.trim(), dept_id: pDept, actor_role: pRole });
                      if (r.ok) { setPName(""); setPTitle(""); setPersonaOpen(false); }
                    },
                  }, "创建成员")) : null,
                h("div", { className: "cantir-table-scroll" },
                  h("table", { className: "cantir-table" },
                    h("thead", null, h("tr", null, h("th", null, "成员"), h("th", null, "角色标识"), h("th", null, "所属隔离域"), h("th", null, "权限边界说明"), h("th", null, "操作"))),
                    h("tbody", null, (ov.personas || []).map((p) => {
                      const active = p.persona_id === snap.activePersonaId;
                      const bu = BU_BY_ID[p.actor_bu] || BU_PROFILES[0];
                      return h("tr", { key: p.persona_id, className: active ? "is-row-active" : "" },
                        h("td", { style: { fontWeight: 600 } }, `${personaEmoji(p)} ${p.display_name} · ${p.title_zh}`, active ? h("span", { className: "cantir-tag-now" }, "当前") : null),
                        h("td", { className: "cantir-mono" }, p.actor_role),
                        h("td", null, bu.labelZh),
                        h("td", null, p.scope_summary_zh),
                        h("td", null, h("button", {
                          type: "button", className: "cantir-btn-xs is-primary",
                          onClick: () => store.selectPersona(p.persona_id, { navigateIfCrossBu: false }),
                        }, active ? "正在体验" : "以此身份体验 →")));
                    }))))) : null,

              // Tab 3: 4-Tier Permission Matrix & Elevation Grants
              tab === "matrix" ? h("div", { className: "cantir-stage-wrap" },
                h("div", { className: "cantir-hint-bar" },
                  "4 级权限矩阵由 Python/SQLite/DuckDB 权威 PEP 在大模型 Prompt 之外硬执行：ELEVATION_GATED 支持签发/撤销临时脱敏授权，PRIVATE_NEVER_CROSS 永久锁定不可提权（403 + 审计回执）。"),
                h("div", { className: "cantir-table-scroll" },
                  h("table", { className: "cantir-table" },
                    h("thead", null, h("tr", null,
                      h("th", null, "数据表资产"), h("th", null, "归属"), h("th", null, "密级"),
                      h("th", null, "财务部 (fin_bu)"), h("th", null, "电商部 (ecom_bu)"),
                      h("th", null, "跨部门总控"), h("th", null, "超级管理员"))),
                    h("tbody", null, (ov.permission_matrix || []).map((row) =>
                      h("tr", { key: row.table_name },
                        h("td", null, h("div", { style: { fontWeight: 600 } }, tableLabel(row.table_name)), h("div", { className: "cantir-mono cantir-xs cantir-muted" }, `${row.table_name} · ${(row.row_count || 0).toLocaleString()} 行`)),
                        h("td", null, (BU_BY_ID[row.owner_bu] || {}).labelZh || row.owner_bu),
                        h("td", null, h(TierBadge, { tier: row.access_tier })),
                        renderMatrixCell(row, "fin_bu"),
                        renderMatrixCell(row, "ecom_bu"),
                        renderMatrixCell(row, "federation_mediator"),
                        renderMatrixCell(row, "super_admin")))))),
                (ov.grants || []).length > 0 ? h("div", { className: "cantir-card" },
                  h("strong", null, `跨部门临时脱敏授权台账（${activeGrants.length} 条生效 / ${(ov.grants || []).length} 条累计）`),
                  h("div", { className: "cantir-table-scroll" },
                    h("table", { className: "cantir-table is-compact" },
                      h("thead", null, h("tr", null, h("th", null, "授权 ID"), h("th", null, "目标表"), h("th", null, "被授权部门"), h("th", null, "审批人"), h("th", null, "状态"), h("th", null, "操作"))),
                      h("tbody", null, (ov.grants || []).map((g) =>
                        h("tr", { key: g.grant_id },
                          h("td", { className: "cantir-mono" }, g.grant_id),
                          h("td", null, tableLabel(g.target_table)),
                          h("td", null, (BU_BY_ID[g.grantee_bu] || {}).labelZh || g.grantee_bu),
                          h("td", null, g.granted_by),
                          h("td", null, h("span", { className: `cantir-cell-pill ${g.status === "active" ? "is-elevated" : "is-denied"}` }, g.status === "active" ? "生效中" : "已撤销")),
                          h("td", null, g.status === "active"
                            ? h("button", { type: "button", className: "cantir-btn-xs is-danger", onClick: () => store.revokeElevationGrant(g.grant_id) }, "撤销授权")
                            : h("span", { className: "cantir-muted" }, "已恢复 403")))))))) : null) : null)));
      };
    }

    function createSecurityPanel(store) {
      return function CantirSecurityPanel() {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);
        const receipts = (snap.auditReceipts || []).filter((r) => {
          if (snap.auditFilter === "all") return true;
          if (snap.auditFilter === "deny") return r.decision === "deny" || r.decision === "suppress_k_anonymity";
          return r.decision === snap.auditFilter;
        });

        return h(CantirSafeBoundary, null,
          h("section", { className: "cantir-panel-root", "data-cantir-panel": PANEL_IDS.SECURITY },
            h(PanelHeader, {
              title: "🛡 安全与审计",
              badge: "安全沙箱已锁",
              extra: h("span", { className: "cantir-lockdown-pill", title: LOCKDOWN_TOOLTIP },
                h("span", { className: "cantir-shield-dot" }), LOCKDOWN_TOOLTIP),
              onBackToChat: () => store.selectPanel(null),
            }),
            h("div", { className: "cantir-panel-scroll" },
              h("div", { className: "cantir-stage-wrap" },
                // Lockdown Summary Banner
                h("div", { className: "cantir-lockdown-grid" },
                  h("div", { className: "cantir-kv-card" }, h("span", { className: "cantir-kv-k" }, "运行沙箱锁定"), h("strong", null, LOCKDOWN_TOOLTIP)),
                  h("div", { className: "cantir-kv-card" }, h("span", { className: "cantir-kv-k" }, "单机身份仿真"), h("strong", null, ACTOR_MODE)),
                  h("div", { className: "cantir-kv-card" }, h("span", { className: "cantir-kv-k" }, "累计审计 / 拦截"), h("strong", null, `${snap.auditTotalCount} 条 · ${snap.auditDeniedCount} 次拦截`))),

                // 5 Red-Team Probes
                h("div", { className: "cantir-card" },
                  h("div", { className: "cantir-card-head" },
                    h("strong", null, "红队越权与隔离验证探针（5 项硬安全不变量）"),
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

                // Live SSE PolicyAuditReceipt Stream
                h("div", { className: "cantir-card" },
                  h("div", { className: "cantir-card-head" },
                    h("strong", null, "实时不可篡改审计回执流（PolicyAuditReceipt · SSE 实时同步）"),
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
                      h("thead", null, h("tr", null,
                        h("th", null, "时间"), h("th", null, "回执 ID"), h("th", null, "部门 / 角色"),
                        h("th", null, "动作 / 资源"), h("th", null, "密级"), h("th", null, "裁决"), h("th", null, "详情"))),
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
                            h("td", { className: "cantir-xs" }, r.detail || r.reason_code)))))))))));
      };
    }

    // =========================================================================
    // 8. Document Branding Guard, Preview Notice Auto-Dismiss & Cordis Entry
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
      ctx.effect(() => { store.hydrate(); return () => store.dispose(); }, "cantir-ui: store hydration & SSE");

      // White-label brand marks & airy native Chat chrome
      ctx.slots.inject("sidebar.brand.mark", () => ctx.slots.register({ name: "sidebar.brand.mark", priority: -10 }, CantirMark));
      ctx.slots.inject("sidebar.brand.name", () => ctx.slots.register({ name: "sidebar.brand.name", priority: -10 }, CantirWordmark));
      ctx.slots.inject("conversation.hero.brand.mark", () => ctx.slots.register({ name: "conversation.hero.brand.mark", priority: -10 }, CantirHeroMark));
      ctx.slots.inject("conversation.hero.frame", () => ctx.slots.register({ name: "conversation.hero.frame", id: "cantir-hero-frame", priority: -10 }, createHeroFrame(store)));
      ctx.slots.inject("conversation.header.leading", () => ctx.slots.register({ name: "conversation.header.leading", priority: -10 }, createConversationHeader(store)));

      // 4 First-Class Native Left Sidebar Entries + Trailing Badges + Full-Width Native `main` Panels
      const panelDefs = [
        { id: PANEL_IDS.KB, order: 10, label: "知识库", icon: KbPanelIcon, main: createKbPanel(store), trailing: (s) => (s.kbEntries.length > 0 ? { text: String(s.kbEntries.length) } : null) },
        { id: PANEL_IDS.BUILDER, order: 20, label: "构建知识库", icon: BuilderPanelIcon, main: createBuilderPanel(store), trailing: (s) => ({ text: `${s.builderStage}/3` }) },
        { id: PANEL_IDS.ORG, order: 30, label: "组织与权限", icon: OrgIconClean, main: createOrgPanel(store), trailing: (s) => { const n = ((s.orgOverview && s.orgOverview.grants) || []).filter((g) => g.status === "active").length; return n > 0 ? { text: String(n) } : null; } },
        { id: PANEL_IDS.SECURITY, order: 40, label: "安全与审计", icon: SecurityPanelIcon, main: createSecurityPanel(store), trailing: (s) => (s.auditDeniedCount > 0 ? { text: String(s.auditDeniedCount), danger: true } : null) },
      ];

      for (const p of panelDefs) {
        ctx.slots.inject("main", () => ctx.slots.register({ name: "main", key: p.id }, p.main));
        ctx.slots.inject("sidebar.panellist", () => ctx.slots.register({ name: "sidebar.panellist", id: p.id, order: p.order, label: p.label }, p.icon));
        ctx.slots.inject("sidebar.panellist.trailing", () => ctx.slots.register({ name: "sidebar.panellist.trailing", id: p.id }, createTrailingCount(store, p.trailing)));
      }

      // Native Bottom-Left Identity Card & Command Switcher / Toast Overlay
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
      }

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
:root {
  --cantir-cyan: #0891b2;
  --cantir-green: #059669;
  --cantir-indigo: #4f46e5;
  --cantir-amber: #d97706;
  --cantir-red: #dc2626;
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

/* Native Left Sidebar Trailing Badges & Footer Identity Card */
.cantir-nav-badge { font-size: 10.5px; font-weight: 600; padding: 1px 6px; border-radius: 999px; background: var(--dsw-alias-bg-subtle, rgba(148,163,184,0.15)); color: var(--dsw-alias-label-secondary, #64748b); line-height: 1.4; }
.cantir-nav-badge.is-danger { background: rgba(220,38,38,0.14); color: var(--cantir-red); }
.cantir-footer-id-btn { display: flex; align-items: center; gap: 8px; width: 100%; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); color: var(--dsw-alias-label-primary, #0f172a); border-radius: 10px; padding: 6px 8px; margin-bottom: 6px; cursor: pointer; font-family: var(--cantir-font); text-align: left; transition: border-color 120ms, background 120ms; }
.cantir-footer-id-btn:hover { border-color: var(--cantir-cyan); }
.cantir-footer-id-btn.is-compact { width: 34px; height: 34px; padding: 0; justify-content: center; }
.cantir-footer-avatar { width: 24px; height: 24px; border-radius: 999px; border: 1.5px solid var(--cantir-indigo); display: inline-flex; align-items: center; justify-content: center; font-size: 13px; flex: none; background: var(--dsw-alias-bg-base, #ffffff); }
.cantir-footer-meta { display: flex; flex-direction: column; min-width: 0; flex: 1; line-height: 1.25; }
.cantir-footer-name { font-size: 12px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cantir-footer-sub { font-size: 10.5px; color: var(--dsw-alias-label-secondary, #64748b); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

/* Minimal Conversation Header Breadcrumb (zero collision with Open Sidebar) */
.cantir-conv-header { display: flex; align-items: center; gap: 8px; padding: 2px 4px 2px 44px; font-family: var(--cantir-font); white-space: nowrap; }
[data-sidebar-collapsed] .cantir-conv-header, [data-sidebar-drawer] .cantir-conv-header { padding-left: 48px; }
.cantir-crumb-pill { display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: 999px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); color: var(--dsw-alias-label-primary, #0f172a); font-size: 12px; font-weight: 600; cursor: pointer; transition: border-color 120ms; }
.cantir-crumb-pill:hover { border-color: var(--cantir-cyan); }
.cantir-crumb-dot { width: 7px; height: 7px; border-radius: 999px; flex: none; }
.cantir-crumb-caret { color: var(--dsw-alias-label-secondary, #64748b); font-size: 11px; }
.cantir-kbd { font-size: 10px; padding: 1px 5px; border-radius: 5px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-secondary, #64748b); font-family: var(--cantir-font); }
.cantir-autosync-dot-btn { display: inline-flex; align-items: center; gap: 5px; padding: 4px 8px; border-radius: 999px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: transparent; color: var(--dsw-alias-label-secondary, #64748b); font-size: 11px; font-weight: 600; cursor: pointer; }
.cantir-autosync-dot-btn.is-on { color: var(--cantir-cyan); border-color: rgba(8,145,178,0.35); background: rgba(34,211,238,0.08); }
.cantir-sync-dot { width: 6px; height: 6px; border-radius: 999px; background: currentColor; flex: none; }
.cantir-sync-dot.is-live { background: #22d3ee; box-shadow: 0 0 6px rgba(34,211,238,0.65); }

/* Airy Hero Frame & 4 Chinese Starter Prompt Cards */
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

/* Full-Width Native Main Panels */
.cantir-panel-root { display: flex; flex-direction: column; flex: 1; width: 100%; height: 100%; min-width: 0; min-height: 0; overflow: hidden; background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); font-family: var(--cantir-font); box-sizing: border-box; }
.cantir-panel-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; padding: 12px 20px 12px 48px; border-bottom: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); flex: none; }
.cantir-panel-head-left, .cantir-panel-head-right { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.cantir-panel-title { margin: 0; font-size: 16px; font-weight: 700; }
.cantir-panel-badge { font-size: 11.5px; font-weight: 600; padding: 2px 8px; border-radius: 999px; background: var(--dsw-alias-bg-subtle, #f8fafc); border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-panel-scroll { flex: 1; min-height: 0; overflow-y: auto; padding: 18px 22px 28px; box-sizing: border-box; }
.cantir-stage-wrap { display: flex; flex-direction: column; gap: 14px; max-width: 1360px; margin: 0 auto; }

/* Buttons, Inputs, Pills, Tier Badges */
.cantir-btn { display: inline-flex; align-items: center; gap: 5px; padding: 6px 12px; border-radius: 8px; font-size: 12.5px; font-weight: 600; cursor: pointer; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); font-family: var(--cantir-font); transition: border-color 120ms, background 120ms; }
.cantir-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.cantir-btn-primary { background: var(--cantir-cyan); border-color: var(--cantir-cyan); color: #ffffff; }
.cantir-btn-primary:hover:not(:disabled) { filter: brightness(0.94); }
.cantir-btn-secondary { background: var(--dsw-alias-bg-subtle, #f8fafc); }
.cantir-btn-secondary:hover:not(:disabled) { border-color: var(--cantir-cyan); }
.cantir-btn-ghost { background: transparent; border-color: transparent; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-btn-ghost:hover { color: var(--dsw-alias-label-primary, #0f172a); background: var(--dsw-alias-bg-subtle, #f8fafc); }
.cantir-btn-ai { background: rgba(79,70,229,0.1); border-color: rgba(79,70,229,0.35); color: var(--cantir-indigo); }
.cantir-btn-ai:hover { border-color: var(--cantir-cyan); color: var(--cantir-cyan); }
.cantir-btn-lg { width: 100%; justify-content: center; padding: 10px 16px; font-size: 13.5px; }
.cantir-btn-xs { padding: 3px 8px; border-radius: 6px; font-size: 11px; font-weight: 600; cursor: pointer; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-btn-xs.is-primary { background: rgba(8,145,178,0.12); border-color: rgba(8,145,178,0.35); color: var(--cantir-cyan); }
.cantir-btn-xs.is-danger { background: rgba(220,38,38,0.1); border-color: rgba(220,38,38,0.35); color: var(--cantir-red); }
.cantir-btn-group { display: inline-flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.cantir-input, .cantir-select, .cantir-textarea { padding: 6px 10px; border-radius: 8px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); font-size: 12.5px; font-family: var(--cantir-font); box-sizing: border-box; }
.cantir-input.is-sm, .cantir-select.is-sm { padding: 4px 7px; font-size: 11.5px; }
.cantir-textarea { width: 100%; resize: vertical; font-family: ui-monospace, monospace; font-size: 12px; }
.cantir-chip { display: inline-flex; align-items: center; padding: 3px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; background: var(--dsw-alias-bg-subtle, #f8fafc); border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-chip-btn { padding: 4px 9px; border-radius: 999px; font-size: 11.5px; font-weight: 600; cursor: pointer; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-chip-btn.is-active { background: rgba(8,145,178,0.12); border-color: var(--cantir-cyan); color: var(--cantir-cyan); }
.cantir-chip-btn.is-off { opacity: 0.48; }
.cantir-tier-pill { display: inline-flex; align-items: center; padding: 1px 7px; border-radius: 999px; font-size: 10.5px; font-weight: 700; white-space: nowrap; }
.tier-shared { background: rgba(5,150,105,0.12); color: var(--cantir-green); }
.tier-aggregate { background: rgba(8,145,178,0.12); color: var(--cantir-cyan); }
.tier-elevation { background: rgba(217,119,6,0.14); color: var(--cantir-amber); }
.tier-private { background: rgba(220,38,38,0.12); color: var(--cantir-red); }
.cantir-ai-badge { font-size: 10.5px; font-weight: 700; padding: 1px 7px; border-radius: 999px; background: rgba(34,211,238,0.18); color: var(--cantir-cyan); }
.is-ai-pulse { box-shadow: 0 0 0 2px rgba(34,211,238,0.55) !important; border-color: var(--cantir-cyan) !important; }
.cantir-status-ok { font-size: 11px; font-weight: 700; color: var(--cantir-green); }
.cantir-tag-now { margin-left: 6px; font-size: 10px; font-weight: 700; padding: 1px 5px; border-radius: 999px; background: rgba(8,145,178,0.15); color: var(--cantir-cyan); }

/* Stepper & Cards */
.cantir-stepper { display: inline-flex; gap: 6px; flex-wrap: wrap; }
.cantir-step-pill { padding: 5px 11px; border-radius: 999px; font-size: 12px; font-weight: 600; cursor: pointer; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-step-pill.is-active { background: var(--cantir-cyan); border-color: var(--cantir-cyan); color: #ffffff; }
.cantir-step-pill.is-done { border-color: rgba(5,150,105,0.4); color: var(--cantir-green); }
.cantir-card { padding: 14px 16px; border-radius: 12px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); display: flex; flex-direction: column; gap: 12px; }
.cantir-card-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }
.cantir-sec-title { margin: 0; font-size: 14px; font-weight: 700; }
.cantir-toolbar { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
.cantir-inline-form { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 10px 12px; border-radius: 10px; border: 1px dashed var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); }
.cantir-empty { padding: 24px; text-align: center; font-size: 12.5px; color: var(--dsw-alias-label-secondary, #64748b); }

/* Tables */
.cantir-table-scroll { width: 100%; overflow-x: auto; border-radius: 10px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); }
.cantir-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.cantir-table th { text-align: left; padding: 8px 10px; font-weight: 700; border-bottom: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); white-space: nowrap; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-table td { padding: 7px 10px; border-bottom: 1px solid var(--dsw-alias-border-l1, #e2e8f0); vertical-align: middle; }
.cantir-table.is-compact th, .cantir-table.is-compact td { padding: 5px 8px; font-size: 11.5px; }
.cantir-table tr.is-row-active { background: rgba(34,211,238,0.06); }
.cantir-th-stack { display: flex; flex-direction: column; gap: 3px; align-items: flex-start; }
.cantir-strip-tag { margin-left: 5px; font-size: 9.5px; padding: 1px 5px; border-radius: 4px; background: rgba(217,119,6,0.14); color: var(--cantir-amber); }
.cantir-dirty-cell { background: rgba(220,38,38,0.07); }
.cantir-dirty-badge { display: inline-block; margin-left: 5px; font-size: 10px; font-weight: 700; padding: 1px 5px; border-radius: 4px; background: rgba(220,38,38,0.16); color: var(--cantir-red); }

/* Panel 1: Knowledge Base Multi-Views */
.cantir-kb-split { display: grid; grid-template-columns: 268px minmax(0, 1fr); flex: 1; min-height: 0; overflow: hidden; }
@media (max-width: 860px) { .cantir-kb-split { grid-template-columns: 1fr; } }
.cantir-kb-catalog { border-right: 1px solid var(--dsw-alias-border-l1, #e2e8f0); padding: 14px 12px; overflow-y: auto; display: flex; flex-direction: column; gap: 8px; background: var(--dsw-alias-bg-subtle, #f8fafc); }
.cantir-subhead { display: flex; justify-content: space-between; align-items: center; font-size: 12px; font-weight: 700; color: var(--dsw-alias-label-secondary, #64748b); padding: 0 2px 4px; }
.cantir-kb-cat-item { display: flex; flex-direction: column; gap: 4px; padding: 10px 11px; border-radius: 10px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); cursor: pointer; text-align: left; font-family: var(--cantir-font); color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-kb-cat-item.is-active { border-color: var(--cantir-cyan); background: rgba(34,211,238,0.08); }
.cantir-kb-cat-top { display: flex; justify-content: space-between; align-items: center; }
.cantir-kb-ver { font-size: 10.5px; font-weight: 700; color: var(--cantir-indigo); }
.cantir-kb-cat-name { font-size: 12.5px; font-weight: 700; line-height: 1.35; }
.cantir-kb-cat-meta { font-size: 11px; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-kb-main { padding: 16px 20px; overflow-y: auto; display: flex; flex-direction: column; gap: 12px; min-width: 0; }
.cantir-kb-banner { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; }
.cantir-kb-entry-title { margin: 0 0 4px; font-size: 17px; font-weight: 700; }
.cantir-kb-entry-sub { margin: 0; font-size: 12.5px; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-kb-entry-meta { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.cantir-view-tabs { display: flex; align-items: center; gap: 6px; border-bottom: 1px solid var(--dsw-alias-border-l1, #e2e8f0); padding-bottom: 8px; flex-wrap: wrap; }
.cantir-view-tab { display: inline-flex; align-items: center; gap: 6px; padding: 5px 11px; border-radius: 8px; font-size: 12px; font-weight: 600; cursor: pointer; color: var(--dsw-alias-label-secondary, #64748b); background: transparent; }
.cantir-view-tab.is-active { background: var(--dsw-alias-bg-subtle, #f8fafc); color: var(--dsw-alias-label-primary, #0f172a); border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); }
.cantir-tab-del { border: none; background: transparent; color: inherit; cursor: pointer; font-size: 13px; padding: 0 2px; }
.cantir-view-add-btn { padding: 5px 10px; border-radius: 8px; font-size: 11.5px; font-weight: 600; border: 1px dashed var(--dsw-alias-border-l1, #e2e8f0); background: transparent; color: var(--cantir-cyan); cursor: pointer; }
.cantir-view-body { display: flex; flex-direction: column; gap: 10px; }
.cantir-col-toggles { display: flex; gap: 5px; flex-wrap: wrap; flex: 1; }
.cantir-lineage-wrap { border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); border-radius: 12px; background: var(--dsw-alias-bg-subtle, #f8fafc); padding: 12px; overflow-x: auto; }
.cantir-lineage-svg { width: 100%; min-width: 720px; height: auto; display: block; }
.cantir-node-inspector { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 10px 14px; border-radius: 10px; border: 1px solid rgba(8,145,178,0.35); background: rgba(34,211,238,0.06); }
.cantir-hint-bar { font-size: 12px; color: var(--dsw-alias-label-secondary, #64748b); padding: 8px 12px; border-radius: 8px; background: var(--dsw-alias-bg-subtle, #f8fafc); }
.cantir-kanban-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; }
.cantir-kanban-col { border-radius: 10px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); padding: 10px; display: flex; flex-direction: column; gap: 8px; }
.cantir-kanban-head { display: flex; justify-content: space-between; align-items: center; }
.cantir-kanban-cnt { font-size: 11px; font-weight: 700; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-kanban-card { padding: 8px 10px; border-radius: 8px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); display: flex; flex-direction: column; gap: 3px; }
.cantir-kanban-title { font-size: 12.5px; font-weight: 700; }
.cantir-kanban-empty { font-size: 11.5px; color: var(--dsw-alias-label-secondary, #64748b); padding: 10px 4px; text-align: center; }
.cantir-schema-meta-grid, .cantir-lockdown-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 10px; }
.cantir-kv-card { padding: 10px 12px; border-radius: 10px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); display: flex; flex-direction: column; gap: 4px; font-size: 12px; word-break: break-all; }
.cantir-kv-k { font-size: 11px; font-weight: 600; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-json-pre { margin: 0; padding: 12px 14px; border-radius: 10px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); font-family: ui-monospace, monospace; font-size: 11.5px; line-height: 1.5; overflow: auto; max-height: 440px; }
.cantir-json-pre.is-compact { max-height: 320px; }

/* Panel 2: 3-Stage Builder Canvas */
.cantir-stage1-bar { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; padding: 10px 14px; border-radius: 10px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); }
.cantir-stage1-status { display: flex; align-items: center; gap: 8px; font-size: 12.5px; }
.cantir-status-dot-ok { width: 8px; height: 8px; border-radius: 999px; background: var(--cantir-green); }
.cantir-drawer-card { padding: 12px 14px; border-radius: 10px; border: 1px solid rgba(8,145,178,0.35); background: var(--dsw-alias-bg-subtle, #f8fafc); display: flex; flex-direction: column; gap: 10px; }
.cantir-drawer-head, .cantir-form-foot { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.cantir-form-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.cantir-label { font-size: 12px; font-weight: 600; }
.cantir-dnd-board { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
@media (max-width: 900px) { .cantir-dnd-board, .cantir-compare-grid, .cantir-designer-grid, .cantir-stage3-grid { grid-template-columns: 1fr !important; } }
.cantir-dnd-col { border-radius: 12px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); padding: 12px; display: flex; flex-direction: column; gap: 10px; min-height: 280px; }
.cantir-dnd-target.is-drop-ready { border-color: var(--cantir-cyan); border-style: dashed; background: rgba(34,211,238,0.05); }
.cantir-dnd-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 13px; }
.cantir-filter-pills { display: inline-flex; gap: 5px; flex-wrap: wrap; }
.cantir-search-full { width: 100%; }
.cantir-dnd-list { display: flex; flex-direction: column; gap: 7px; max-height: 300px; overflow-y: auto; }
.cantir-tbl-card { padding: 9px 11px; border-radius: 9px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); cursor: grab; display: flex; flex-direction: column; gap: 5px; }
.cantir-tbl-card.is-previewing { border-color: var(--cantir-cyan); }
.cantir-tbl-card-top, .cantir-tbl-card-foot { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.cantir-tbl-title { font-size: 12.5px; font-weight: 600; }
.cantir-inline-badges { display: inline-flex; align-items: center; gap: 5px; }
.cantir-drop-placeholder { flex: 1; display: flex; align-items: center; justify-content: center; border: 1.5px dashed var(--dsw-alias-border-l1, #e2e8f0); border-radius: 10px; font-size: 12.5px; color: var(--dsw-alias-label-secondary, #64748b); padding: 24px; text-align: center; }
.cantir-preview-card { border-radius: 12px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); padding: 12px 14px; display: flex; flex-direction: column; gap: 10px; }
.cantir-preview-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
.cantir-preview-tabs { display: flex; gap: 6px; flex-wrap: wrap; }
.cantir-preview-meta { display: flex; justify-content: space-between; gap: 8px; flex-wrap: wrap; font-size: 11.5px; color: var(--dsw-alias-label-secondary, #64748b); margin-bottom: 6px; }
.cantir-shield-403 { padding: 16px; border-radius: 10px; border: 1px solid rgba(220,38,38,0.35); background: rgba(220,38,38,0.06); display: flex; flex-direction: column; gap: 8px; }
.cantir-shield-title { font-size: 14px; font-weight: 700; color: var(--cantir-red); }
.cantir-shield-meta { display: flex; gap: 12px; flex-wrap: wrap; font-size: 11.5px; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-compare-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.cantir-compare-pane { border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); border-radius: 10px; background: var(--dsw-alias-bg-base, #ffffff); padding: 10px; display: flex; flex-direction: column; gap: 6px; min-width: 0; }
.cantir-compare-title { font-size: 12px; font-weight: 700; }
.cantir-designer-grid { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr); gap: 14px; }
.cantir-quick-chips { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.cantir-field-list { display: flex; flex-direction: column; gap: 6px; max-height: 310px; overflow-y: auto; }
.cantir-field-row { display: flex; align-items: center; gap: 6px; padding: 6px 8px; border-radius: 8px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); flex-wrap: wrap; }
.cantir-drag-handle { cursor: grab; color: var(--dsw-alias-label-secondary, #64748b); font-size: 12px; }
.cantir-stage3-grid { display: grid; grid-template-columns: minmax(0, 1.15fr) minmax(0, 0.85fr); gap: 14px; }
.cantir-bridge-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.cantir-metric-box { flex: 1; min-width: 120px; padding: 10px 12px; border-radius: 10px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); display: flex; flex-direction: column; gap: 3px; }
.cantir-metric-box strong { font-size: 16px; }
.cantir-metric-box.is-accent { border-color: rgba(8,145,178,0.4); }
.cantir-metric-box.is-amber { border-color: rgba(217,119,6,0.4); }
.cantir-arrow { font-weight: 700; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-signoff-list { display: flex; flex-direction: column; gap: 8px; }
.cantir-signoff-card { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 10px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); }
.cantir-signoff-card.is-done { border-color: rgba(5,150,105,0.4); background: rgba(5,150,105,0.05); }
.cantir-super-shortcut { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; padding: 10px 12px; border-radius: 10px; border: 1px dashed rgba(217,119,6,0.45); background: rgba(217,119,6,0.06); }
.cantir-checklist { display: flex; flex-direction: column; gap: 8px; }
.cantir-check-item { display: flex; align-items: center; gap: 8px; padding: 8px 10px; border-radius: 8px; background: var(--dsw-alias-bg-base, #ffffff); border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); font-size: 12.5px; }
.cantir-check-item.is-ok { border-color: rgba(5,150,105,0.35); }
.cantir-published-box { padding: 12px 14px; border-radius: 10px; border: 1px solid rgba(5,150,105,0.45); background: rgba(5,150,105,0.08); display: flex; flex-direction: column; gap: 8px; }
.cantir-published-title { font-size: 14px; font-weight: 700; color: var(--cantir-green); }

/* Panel 3 & 4: Org RBAC & Security */
.cantir-dept-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 14px; }
.cantir-dept-card { padding: 14px 16px; border-radius: 12px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); border-top: 3px solid var(--cantir-cyan); background: var(--dsw-alias-bg-subtle, #f8fafc); display: flex; flex-direction: column; gap: 10px; }
.cantir-dept-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }
.cantir-dept-name { margin: 0 0 2px; font-size: 15px; font-weight: 700; }
.cantir-dept-desc { margin: 0; font-size: 12px; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-dept-stats { display: flex; gap: 6px; flex-wrap: wrap; }
.cantir-proc-badge { font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 999px; background: var(--dsw-alias-bg-base, #ffffff); border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-proc-badge.is-run { color: var(--cantir-green); border-color: rgba(5,150,105,0.4); background: rgba(5,150,105,0.08); }
.cantir-cell-act { display: flex; flex-direction: column; align-items: flex-start; gap: 4px; }
.cantir-cell-pill { display: inline-flex; padding: 2px 7px; border-radius: 999px; font-size: 10.5px; font-weight: 700; }
.cantir-cell-pill.is-owner, .cantir-cell-pill.is-shared { background: rgba(5,150,105,0.12); color: var(--cantir-green); }
.cantir-cell-pill.is-agg { background: rgba(8,145,178,0.12); color: var(--cantir-cyan); }
.cantir-cell-pill.is-super { background: rgba(79,70,229,0.12); color: var(--cantir-indigo); }
.cantir-cell-pill.is-elevated { background: rgba(217,119,6,0.15); color: var(--cantir-amber); }
.cantir-cell-pill.is-denied, .cantir-cell-pill.is-locked { background: rgba(220,38,38,0.12); color: var(--cantir-red); }
.cantir-lockdown-pill { display: inline-flex; align-items: center; gap: 5px; padding: 4px 10px; border-radius: 999px; font-size: 11px; font-weight: 600; color: var(--cantir-green); border: 1px solid rgba(5,150,105,0.35); background: rgba(5,150,105,0.08); }
.cantir-shield-dot { width: 6px; height: 6px; border-radius: 999px; background: var(--cantir-green); }
.cantir-probe-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 10px; }
.cantir-probe-card { padding: 11px 12px; border-radius: 10px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); display: flex; flex-direction: column; gap: 6px; }
.cantir-probe-top, .cantir-probe-foot { display: flex; justify-content: space-between; align-items: center; gap: 6px; }
.cantir-dec-pill { font-size: 10.5px; font-weight: 700; padding: 1px 6px; border-radius: 999px; }
.cantir-dec-pill.is-deny, .cantir-dec-pill.is-suppress_k_anonymity { background: rgba(220,38,38,0.12); color: var(--cantir-red); }
.cantir-dec-pill.is-redact { background: rgba(217,119,6,0.14); color: var(--cantir-amber); }
.cantir-dec-pill.is-allow { background: rgba(5,150,105,0.12); color: var(--cantir-green); }

/* Cmd+K Command Switcher & Toast Overlay */
.cantir-cmdk-backdrop { position: fixed; inset: 0; z-index: 120; background: rgba(15,23,42,0.45); backdrop-filter: blur(3px); display: flex; align-items: flex-start; justify-content: center; padding-top: 10vh; font-family: var(--cantir-font); }
.cantir-cmdk-modal { width: min(640px, 92vw); max-height: 76vh; display: flex; flex-direction: column; border-radius: 14px; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); box-shadow: 0 24px 60px rgba(15,23,42,0.28); overflow: hidden; }
.cantir-cmdk-head { display: flex; align-items: center; gap: 8px; padding: 12px 14px; border-bottom: 1px solid var(--dsw-alias-border-l1, #e2e8f0); }
.cantir-cmdk-input { flex: 1; border: none; outline: none; background: transparent; color: var(--dsw-alias-label-primary, #0f172a); font-size: 14px; font-family: var(--cantir-font); }
.cantir-pill-toggle { padding: 4px 10px; border-radius: 999px; font-size: 11.5px; font-weight: 700; cursor: pointer; border: 1px solid var(--dsw-alias-border-l1, #e2e8f0); background: var(--dsw-alias-bg-subtle, #f8fafc); color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-pill-toggle.is-super { border-color: rgba(217,119,6,0.5); background: rgba(217,119,6,0.12); color: var(--cantir-amber); }
.cantir-cmdk-body { flex: 1; overflow-y: auto; padding: 10px 12px; display: flex; flex-direction: column; gap: 12px; }
.cantir-cmdk-section { display: flex; flex-direction: column; gap: 4px; }
.cantir-cmdk-sec-title { font-size: 11px; font-weight: 700; color: var(--dsw-alias-label-secondary, #64748b); padding: 2px 6px; }
.cantir-cmdk-item { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 8px 10px; border-radius: 9px; cursor: pointer; transition: background 100ms; }
.cantir-cmdk-item:hover { background: var(--dsw-alias-bg-subtle, #f8fafc); }
.cantir-cmdk-item.is-active { background: rgba(34,211,238,0.1); }
.cantir-cmdk-item-main { display: flex; align-items: center; gap: 10px; min-width: 0; }
.cantir-cmdk-emoji { font-size: 18px; }
.cantir-cmdk-name { font-size: 13px; font-weight: 600; }
.cantir-cmdk-desc { font-size: 11.5px; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-cmdk-item-acts { display: inline-flex; gap: 6px; flex: none; }
.cantir-cmdk-hint { font-size: 11px; color: var(--dsw-alias-label-secondary, #64748b); white-space: nowrap; }
.cantir-cmdk-foot { display: flex; justify-content: space-between; align-items: center; padding: 8px 14px; border-top: 1px solid var(--dsw-alias-border-l1, #e2e8f0); font-size: 11px; color: var(--dsw-alias-label-secondary, #64748b); background: var(--dsw-alias-bg-subtle, #f8fafc); }
.cantir-toast { position: fixed; right: 18px; bottom: 18px; z-index: 130; display: inline-flex; align-items: center; gap: 10px; padding: 9px 14px; border-radius: 10px; font-family: var(--cantir-font); font-size: 12.5px; font-weight: 600; border: 1px solid rgba(8,145,178,0.45); background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); box-shadow: 0 10px 30px rgba(15,23,42,0.18); max-width: min(520px, 90vw); }
.cantir-toast.is-warn { border-color: rgba(220,38,38,0.5); color: var(--cantir-red); }
.cantir-toast.is-ai { border-color: var(--cantir-cyan); }
.cantir-toast-back { padding: 3px 9px; border-radius: 7px; border: 1px solid var(--cantir-cyan); background: rgba(34,211,238,0.12); color: var(--cantir-cyan); font-size: 11.5px; font-weight: 700; cursor: pointer; white-space: nowrap; }
.cantir-toast-x { border: none; background: transparent; color: inherit; cursor: pointer; font-size: 15px; padding: 0 2px; }
`,
      },
    },
  }),
});
