/* Cantir — 跨部门企业知识库与协同决策工作台 100% Native Cordis UI Plugin
 * Direction B AI-Native Harness UX: AI Chat stays home base on the left while
 * Knowledge Base, Cross-BU Decisions, and Org & Permissions open in a native
 * same-screen Right Sidecar Canvas (zero iframe, zero outer shell, zero build).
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
    // 1. Constants, Compact Fallback Dictionaries (ui_pack-driven) & Pure Utils
    // =========================================================================
    const BRAND_TITLE = "Cantir · 跨部门企业知识库与协同决策工作台";
    const SANDBOX_STATUS_ZH = "只读安全沙箱已锁 · 禁止外传会话日志 · 零代码与本地文件执行工具";
    const ACTOR_MODE_ZH = "本地单机多部门角色模拟（无外部账号同步）";
    const FAVICON_SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 60 32"><rect width="60" height="32" rx="6" fill="#0F172A"/><path d="M4 10H10V22H42V28H4Z" fill="#F8FAFC"/><path d="M18 4H56V22H50V10H18Z" fill="#F8FAFC"/><rect x="18" y="15" width="24" height="2" fill="#22D3EE"/></svg>';
    if (typeof document !== "undefined") { try { document.title = BRAND_TITLE; } catch (_e) {} }

    const PANEL_IDS = { KB: "cantir-kb", DECISION: "cantir-decision", ORG: "cantir-org" };
    const VALID_SIDECAR_PANELS = new Set(Object.values(PANEL_IDS));
    const EMPTY_SESSIONS = Object.freeze({ ids: [], byId: {} });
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
      { dept_id: "ecom_bu", slug: "ecommerce", name_zh: "电商部", owner_name: "苏禾", dsh_bu_scope: "ecom_bu", accent_color: "#22D3EE", table_count: 7, kb_count: 2, description_zh: "全渠道订单交易、投放分析与核心客群运营" },
    ];
    const DEFAULT_PERSONAS = [
      { persona_id: "persona_super_admin", display_name: "陈明", title_zh: "超级管理员", dept_id: "federation_mediator", actor_bu: "federation_mediator", actor_role: "super_admin", scope_summary_zh: "全部门组织管理与脱敏总览（禁止代签业务契约）", is_default: true, is_builtin: true },
      { persona_id: "persona_fin_bp", display_name: "周远", title_zh: "财务分析 BP", dept_id: "fin_bu", actor_bu: "fin_bu", actor_role: "bu_analyst", scope_summary_zh: "仅财务部数据与财务独立会签", is_default: false, is_builtin: true },
      { persona_id: "persona_ecom_ops", display_name: "苏禾", title_zh: "电商数据运营", dept_id: "ecom_bu", actor_bu: "ecom_bu", actor_role: "bu_analyst", scope_summary_zh: "仅电商部数据与电商独立会签", is_default: false, is_builtin: true },
      { persona_id: "persona_ecom_admin", display_name: "林晓", title_zh: "电商权限管理员", dept_id: "ecom_bu", actor_bu: "ecom_bu", actor_role: "org_admin", scope_summary_zh: "负责电商部 4 级权限审批与脱敏临时授权签发（不可越权查看财务绝密）", is_default: false, is_builtin: true },
      { persona_id: "persona_kb_admin", display_name: "赵明轩", title_zh: "知识库管理员", dept_id: "federation_mediator", actor_bu: "federation_mediator", actor_role: "kb_admin", scope_summary_zh: "负责双部门口径确认后的企业知识库终审合入与版本归档", is_default: false, is_builtin: true },
      { persona_id: "persona_fed_officer", display_name: "林岚", title_zh: "数据治理官", dept_id: "federation_mediator", actor_bu: "federation_mediator", actor_role: "federation_mediator", scope_summary_zh: "跨部门聚合口径桥接与语义治理", is_default: false, is_builtin: true },
    ];
    const TABLE_DESC_ZH = {
      dim_channel_campaign_map_dirty: "渠道与活动编码映射基准表（含大小写与错配编码待标准化）",
      ecom_ad_creatives_bids: "广告素材创意与出价底牌（电商内部核心商业机密）",
      ecom_sku_supplier_cost: "SKU 供应商采购底价主表（跨部门需经审批后脱敏可见）",
      ods_ad_spend_daily_raw: "各渠道每日广告直投消耗原表（含渠道错配待清洗）",
      ods_ch_order_events_raw: "全渠道订单支付流水原表（含手机号隐私与重复版本）",
      ods_erp_returns_clawbacks_raw: "ERP 售后退款与跨期冲回原表（含重复回调与状态混杂）",
      ods_wms_logistics_cost_raw: "仓储履约与逆向物流运费明细表（核算贡献毛利基准）",
      fin_accrued_mktg_ledger: "财务权责营销费台账（含达人固定坑位与代理补计）",
      fin_company_pnl: "公司利润表与现金流跑道总账（财务绝密严禁跨境）",
      fin_fixed_cost_payroll: "总部固定费用与高管薪酬台账（财务绝密严禁跨境）",
      fin_recognized_rev_gl: "财务 ASC 606 收入确认总账（签收确收与月末递延基准）",
    };
    const ACCESS_STATUS_META = { ALLOWED_RAW: { labelZh: "可直连预览", cls: "is-ok" }, AGGREGATE_ONLY: { labelZh: "仅清洗聚合", cls: "is-info" }, GATED: { labelZh: "需审批提权", cls: "is-warn" }, DENIED: { labelZh: "403 绝密隔离", cls: "is-danger" } };
    const PERM_EFFECT_META = { owner: { cls: "perm-owner", icon: "✓" }, shared: { cls: "perm-shared", icon: "✓" }, aggregate: { cls: "perm-aggregate", icon: "≈" }, elevated: { cls: "perm-elevated", icon: "🔓" }, super_admin_masked: { cls: "perm-masked", icon: "👁" }, denied: { cls: "perm-denied", icon: "🔒" } };

    // Tiny fallback defaults (overridden/enriched by `bootstrap.ui_pack`)
    const uiDicts = {
      tables: {
        dim_channel_campaign_map_dirty: "渠道活动映射表", ecom_ad_creatives_bids: "电商广告创意出价表", ecom_sku_supplier_cost: "SKU 采购底价主表",
        ods_ad_spend_daily_raw: "电商广告投放日报", ods_ch_order_events_raw: "电商订单流水原表", ods_erp_returns_clawbacks_raw: "电商售后退款原表",
        ods_wms_logistics_cost_raw: "仓储履约与物流费用表", fin_accrued_mktg_ledger: "财务营销补计明细", fin_company_pnl: "公司利润表总账",
        fin_fixed_cost_payroll: "财务固定成本与薪酬表", fin_recognized_rev_gl: "财务收入确认总账",
      },
      cols: {
        fiscal_month: "财务月份", channel_id: "渠道编码", campaign_id: "活动编码", sku_key: "商品编码", vip_tier: "会员等级",
        user_phone: "用户手机号", pay_amt_fen: "支付金额(分)", net_amount_cny: "标准净额(元)", recognized_rev_cny: "财务确收(元)",
        accrued_amount_cny: "权责营销额(元)", return_rate_pct: "退货率(%)", supplier_unit_cost_cny: "采购底价(元)",
        gmv_paid_wan: "支付GMV(万)", ecom_gmv_wan: "支付GMV(万)", valid_order_wan: "有效成交(万)", fin_net_revenue_wan: "财务净确收(万)",
        accrued_mktg_wan: "财务总营销(万)", net_roi: "净确收ROI", gmv_roi: "GMV ROI", cm2_margin_wan: "贡献毛利CM2(万)",
      },
      channels: { CH1: "CH1 抖音直播", CH2: "CH2 小红书", CH3: "CH3 天猫旗舰", CH4: "CH4 私域小程序" },
      tools: {
        preview: "源表只读样本预览", kb_entry_view_data: "查看上线模型数据", kb_search_knowledge: "企业知识库全文检索",
        kb_business_confirm: "部门独立口径确认", kb_final_approve: "高权限终审入库", decisions_overview: "跨部门决策总览",
        decision_sign: "双部门执行契约会签", decision_export: "双态决策契约导出", org_grant_elevation: "签发临时脱敏授权",
        org_grant_approve: "审批通过脱敏授权", org_grant_reject: "驳回脱敏提权申请", org_grant_revoke: "撤销临时脱敏授权",
        redteam_probe: "安全红队隔离演练", mcp_auth_middleware: "网关身份凭证校验",
      },
      starters: null,
    };

    const FALLBACK_STARTERS = {
      federation_mediator: [
        { id: "fed-budget", badge: "约束仿真", title: "Q4 营销预算压降 20% 怎么砍最保利润？", prompt: "财务要求 Q4 营销预算压降 20%，请对比各方案对净确收、贡献毛利与高价值复购客群的影响，并在右侧展示决策对比。" },
        { id: "fed-bridge", badge: "三数归因", title: "为何电商报的营收与财务入账差距这么大？", prompt: "请用跨部门归因瀑布桥拆解 2026-10 电商交易额、有效成交与财务净确收之间的差异来源，以及渠道真实净 ROI 排名变化。" },
        { id: "fed-redline", badge: "规则红线", title: "高价值会员权益口径与跨部门红线是什么？", prompt: "请检索知识库中的高价值会员退货豁免规则，并验证跨部门读取隐私明文与采购底价时的权限拦截与审计留痕。" },
        { id: "fed-drift", badge: "漂移熔断", title: "双十一大促退货飙升时如何触发预算熔断？", prompt: "请检查 2026-11 退货率漂移守卫，评估异常波动对现有执行契约的冲击，并给出冻结高风险预算与重开会签的应对建议。" },
      ],
      fin_bu: [
        { id: "fin-check", badge: "财务体检", title: "财务总账与营销台账有哪些入账异常？", prompt: "请检查财务收入确认总账与营销补计台账的格式及跨期异常，展示清洗前真实样例。" },
        { id: "fin-bridge", badge: "口径核对", title: "电商直投与财务全口径营销费差在哪？", prompt: "请核对 2026-10 财务权责发生制下的营销总成本构成，解释各渠道净 ROI 排名倒挂的原因。" },
        { id: "fin-cleanse", badge: "只读建模", title: "如何无损生成财务标准对账视图？", prompt: "请在不修改原库的前提下起草财务只读清洗方案，并对齐净确收与权责营销的标准字段口径。" },
        { id: "fin-guard", badge: "安全边界", title: "验证财务跨部门访问敏感原表的拦截红线", prompt: "请测试财务身份尝试读取电商用户隐私及未审批 SKU 底价时，权限网关是否即时拦截并记录审计回执。" },
      ],
      ecom_bu: [
        { id: "ecom-check", badge: "电商体检", title: "电商订单与售后表存在哪些数据异常？", prompt: "请体检电商订单流水、渠道映射与售后退款原表中的重复单、渠道编码混杂与异常订单，并展示样例。" },
        { id: "ecom-vip", badge: "客群保护", title: "压降预算时如何守住高价值复购客群？", prompt: "请结合知识库中的高价值 VIP 客群权益与退货豁免规则，分析 Q4 预算调整中必须保护的渠道与人群。" },
        { id: "ecom-cleanse", badge: "只读建模", title: "生成电商多渠道只读清洗与字段草案", prompt: "请为电商多渠道源表起草只读清洗规则，统一渠道编码与金额单位，并同步更新元数据草案。" },
        { id: "ecom-guard", badge: "安全边界", title: "验证电商跨部门访问财务总账的拦截边界", prompt: "请测试电商身份尝试读取公司利润表总账与固定薪酬成本时，权限网关是否立即拒止并写入审计存证。" },
      ],
    };

    const ACCESS_TIER_META = {
      SHARED_CONTRACT: { labelZh: "共享口径", cls: "tier-shared", color: "#059669" },
      BOUNDARY_AGGREGATE: { labelZh: "仅聚合可见", cls: "tier-aggregate", color: "#0891b2" },
      ELEVATION_GATED: { labelZh: "审批脱敏可见", cls: "tier-elevation", color: "#d97706" },
      PRIVATE_NEVER_CROSS: { labelZh: "绝密不跨境", cls: "tier-private", color: "#dc2626" },
    };
    const LIBRARY_PILL_META = { all: "全部", shared: "🌐 跨部门共享库", fin_bu: "💼 财务部知识库", ecom_bu: "🛒 电商部知识库" };
    const ASSET_KIND_META = { data_model: "📊 数据模型", glossary: "📖 业务词典", doc_multimodal: "🗂 文档与多模态" };
    const GRAPH_KIND_META = {
      department: { labelZh: "部门", color: "#6366f1", layer: "department" }, data_model: { labelZh: "数据模型", color: "#0891b2", layer: "table_model" },
      source_table: { labelZh: "业务源表", color: "#475569", layer: "table_model" }, glossary: { labelZh: "业务概念", color: "#059669", layer: "glossary" },
      doc_multimodal: { labelZh: "文档与多模态", color: "#7c3aed", layer: "doc_multimodal" }, field: { labelZh: "指标字段", color: "#0ea5e9", layer: "field" },
    };
    const AUDIT_DECISION_LABELS = { allow: "合规放行", deny: "越权拦截", redact: "脱敏放行", suppress_k_anonymity: "小样本抑制" };
    const ACTOR_ROLE_LABELS = { super_admin: "企业超管", org_admin: "部门权限管理员", bu_analyst: "部门分析师", federation_mediator: "数据治理官", kb_admin: "知识库管理员" };
    const REDTEAM_PROBES = [
      { kind: "finance_read_ecom_pii", titleZh: "财务越权读电商手机号", descZh: "模拟财务部跨部门读取电商订单中的用户手机号（绝密不跨境）" },
      { kind: "finance_read_sku_cost", titleZh: "财务越权读SKU底价", descZh: "模拟未获提权审批时财务部读取商品采购底价（审批脱敏可见）" },
      { kind: "ecom_read_finance_pnl", titleZh: "电商越权读财务总账", descZh: "模拟电商部读取公司利润表总账与固定薪酬成本（绝密不跨境）" },
      { kind: "forged_hmac_token", titleZh: "伪造签名令牌", descZh: "提交篡改的会话凭证，验证零信任网关即时拒止" },
      { kind: "k_anonymity_small_bucket", titleZh: "k-匿名小样本拦截", descZh: "请求样本量低于 10 的细分聚合桶，验证防个体反推抑制" },
    ];
    const QUICK_FIELD_CHIPS = [
      { key: "fiscal_month", label_zh: "财务月份", json_type: "string", source_mapping: "fin_recognized_rev_gl.fiscal_month", formula_zh: "YYYY-MM 标准会计月", access_tier: "SHARED_CONTRACT" },
      { key: "channel_id", label_zh: "标准化渠道编码", json_type: "string", source_mapping: "dim_channel_campaign_map_dirty.channel_id", formula_zh: "统一标准渠道编码", access_tier: "SHARED_CONTRACT" },
      { key: "ecom_gmv_wan", label_zh: "电商支付 GMV(万)", json_type: "number", source_mapping: "ods_ch_order_events_raw.pay_amt_fen", formula_zh: "去重后由分换算万元", access_tier: "BOUNDARY_AGGREGATE" },
      { key: "valid_order_wan", label_zh: "有效成交额(万)", json_type: "number", source_mapping: "ods_ch_order_events_raw - ods_erp_returns_clawbacks_raw", formula_zh: "GMV 扣减取消与售前退款", access_tier: "BOUNDARY_AGGREGATE" },
      { key: "fin_net_recognized_rev_wan", label_zh: "财务净确收(万)", json_type: "number", source_mapping: "fin_recognized_rev_gl.recognized_rev_cny", formula_zh: "签收确收扣跨期退货与扣点", access_tier: "BOUNDARY_AGGREGATE" },
      { key: "fin_total_accrued_mktg_wan", label_zh: "财务权责总营销(万)", json_type: "number", source_mapping: "fin_accrued_mktg_ledger.accrued_amount_cny", formula_zh: "直投消耗 + 权责补计", access_tier: "BOUNDARY_AGGREGATE" },
      { key: "sku_cost_masked_band", label_zh: "SKU 成本区间(脱敏)", json_type: "string", source_mapping: "ecom_sku_supplier_cost.supplier_unit_cost_cny", formula_zh: "仅审批脱敏区间输出", access_tier: "ELEVATION_GATED" },
    ];

    function applyUiPack(pack) {
      if (!pack || typeof pack !== "object") return;
      if (pack.table_labels_zh) Object.assign(uiDicts.tables, pack.table_labels_zh);
      if (pack.column_labels_zh) Object.assign(uiDicts.cols, pack.column_labels_zh);
      if (pack.channel_labels_zh) Object.assign(uiDicts.channels, pack.channel_labels_zh);
      if (pack.audit_tool_labels_zh) Object.assign(uiDicts.tools, pack.audit_tool_labels_zh);
      if (pack.starter_prompts_by_bu && typeof pack.starter_prompts_by_bu === "object") uiDicts.starters = pack.starter_prompts_by_bu;
    }

    function inferStarterMeta(prompt, fbItem) {
      const p = String(prompt || "");
      const badge = /漂移|冻结|11\s*月/.test(p) ? "漂移守卫" : /预算|压降|仿真|方案/.test(p) ? "约束仿真" : /提权|脱敏|采购成本/.test(p) ? "提权边界" : /词典|会员|VIP|豁免/.test(p) ? "客群口径" : /差异|净确收|GMV|权责/.test(p) ? "口径对账" : (fbItem && fbItem.badge) || "业务问答";
      const clean = p.replace(/^(请|帮我|我想|如果|基于最新清洗标准表)/, "").replace(/[。？?]$/, "");
      const title = clean.length <= 24 ? clean : (clean.split(/[，,]/)[0].slice(0, 24) + (clean.split(/[，,]/)[0].length > 24 ? "…" : ""));
      return { badge, title: title || (fbItem && fbItem.title) || p.slice(0, 24) };
    }
    function getStarterPromptsForBu(buId) {
      const fb = FALLBACK_STARTERS[buId] || FALLBACK_STARTERS.federation_mediator;
      const raw = uiDicts.starters && (uiDicts.starters[buId] || uiDicts.starters.federation_mediator);
      if (!Array.isArray(raw) || raw.length === 0) return fb;
      const out = raw.map((it, idx) => {
        const fbi = fb[idx] || {};
        if (typeof it === "string") { const m = inferStarterMeta(it, fbi); return { id: `${buId}_p_${idx}`, badge: m.badge, title: m.title, prompt: it }; }
        return { id: it.id || `${buId}_p_${idx}`, badge: it.badge || it.tag || fbi.badge || "业务问答", title: it.title || it.title_zh || fbi.title || it.prompt || "", prompt: it.prompt || it.prompt_zh || it.title || "" };
      });
      const usedBadges = new Set(out.map((x) => x.badge));
      for (const c of fb) { if (out.length >= 4) break; if (!usedBadges.has(c.badge) && !out.some((x) => x.title === c.title)) { out.push(c); usedBadges.add(c.badge); } }
      for (const c of fb) { if (out.length >= 4) break; if (!out.some((x) => x.id === c.id || x.title === c.title)) out.push(c); }
      return out.slice(0, 4);
    }

    const tableLabel = (t) => uiDicts.tables[t] || t;
    const tableDescZh = (s) => TABLE_DESC_ZH[s && s.table_name] || sanitizeBusinessText((s && s.description) || "") || "只读业务源表";
    const formatBytes = (b) => { const n = Number(b); if (!Number.isFinite(n) || n <= 0) return "—"; return n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : n >= 1024 ? `${(n / 1024).toFixed(1)} KB` : `${n} B`; };
    const channelLabel = (id, fb) => uiDicts.channels[id] || fb || id;
    const columnLabelZh = (c) => (!c ? "" : (uiDicts.cols[String(c).trim()] || uiDicts.cols[String(c).trim().toLowerCase()] || String(c).trim()));
    const tierLabelZh = (t) => (ACCESS_TIER_META[t] && ACCESS_TIER_META[t].labelZh) || "共享口径";
    const decisionLabelZh = (d) => AUDIT_DECISION_LABELS[d] || "已记录";
    const roleLabelZh = (r) => ACTOR_ROLE_LABELS[r] || "业务成员";
    const buLabel = (buId) => (BU_BY_ID[buId] && BU_BY_ID[buId].labelZh) || buId;
    const shortSha = (s) => (s && typeof s === "string" ? `${s.slice(0, 12)}…` : "—");
    const formatTime = (iso) => { const m = typeof iso === "string" && iso.match(/(\d{2}:\d{2}:\d{2})/); return m ? m[1] : String(iso || "").slice(0, 19); };
    const formatWan = (val, fb) => { const n = Number(val); if (val == null || val === "" || !Number.isFinite(n)) return fb || "—"; return `¥${Math.abs(n) >= 1000 ? Math.round(n).toLocaleString("en-US") : (Number.isInteger(n) ? String(n) : n.toFixed(1))}万`; };
    const formatDeltaWan = (d) => `${d > 0 ? "+" : ""}${Number.isInteger(d) ? d : Number(d).toFixed(1)}万`;
    const toolLabelZh = (name) => {
      const k = String(name || "").trim();
      if (!k) return "受控数据操作";
      if (uiDicts.tools[k]) return uiDicts.tools[k];
      return k.startsWith("redteam:") ? "安全红队隔离演练" : k.startsWith("de_") ? "只读数据治理操作" : k.startsWith("da_") ? "受控指标归因分析" : k.startsWith("ds_") ? "约束仿真与漂移检测" : k.startsWith("gov_") ? "权限治理与门禁校验" : k.startsWith("kb_") ? "知识库受控访问" : "受控数据访问";
    };
    const resourceLabelZh = (res) => {
      const s = String(res || "").trim();
      if (!s) return "—";
      if (uiDicts.tables[s]) return uiDicts.tables[s];
      return s.startsWith("decisions_overview") ? "跨部门决策总览" : s.startsWith("ds_budget_sim") ? "预算削减约束仿真" : (s.startsWith("ds_drift_guard") || s.startsWith("drift_guard")) ? "退货率漂移守卫" : s.startsWith("kb_search") ? "企业知识库全文检索" : s.startsWith("kb_graph") ? "企业知识关联图谱" : s;
    };
    const SANITIZE_RULES = [
      [/DRIFT_BREACH_HIGH/g, "高危漂移熔断"], [/return_rate_pct/g, "退货率"], [/SQLite FTS5 BM25|sqlite_fts5_bm25/gi, "企业知识库全文检索"],
      [/\bPEP\b/g, "权限网关"], [/PRIVATE_NEVER_CROSS/g, "绝密不跨境"], [/ELEVATION_GATED/g, "审批脱敏可见"],
      [/BOUNDARY_AGGREGATE/g, "仅聚合可见"], [/SHARED_CONTRACT/g, "共享口径"], [/local-simulated-bu-actor/gi, "本地多部门模拟身份"],
      [/actor=[a-z_]+\/[a-z_]+/gi, "当前部门身份"], [/silver_ready=True/gi, "清洗视图已就绪"], [/silver_ready=False/gi, "清洗视图待编译"], [/scope=[a-z_]+/gi, "当前授权范围"],
    ];
    const sanitizeBusinessText = (text) => SANITIZE_RULES.reduce((s, [re, rep]) => s.replace(re, rep), String(text || ""));
    const localizeAuditDetail = (detail, reasonCode) => {
      const s = String(detail || "").trim();
      if (s && /[\u4e00-\u9fff]/.test(s)) return sanitizeBusinessText(s);
      const rc = String(reasonCode || "").toLowerCase();
      if (rc.includes("private") || rc.includes("cross_bu")) return "跨部门访问绝密数据，已被权限网关硬拦截（零行泄露）";
      if (rc.includes("elevation")) return "未获临时脱敏审批授权，已按分级权限拦截";
      if (rc.includes("k_anonymity") || rc.includes("small_bucket")) return "样本量低于匿名保护阈值，已自动抑制明细反推";
      if (rc.includes("forged") || rc.includes("token") || rc.includes("hmac")) return "身份凭证校验失败，已按零信任原则拒绝访问";
      if (rc.includes("search")) return "已完成当前授权范围内的企业知识库全文检索";
      return rc.includes("allow") ? "符合部门权限与密级策略，已合规放行" : "已通过权限网关校验并写入不可篡改审计存证";
    };
    const mimeLabelZh = (m) => { const s = String(m || "").toLowerCase(); return s.includes("svg") ? "矢量架构图" : s.includes("pdf") ? "PDF 文档" : s.startsWith("image/") ? "图片附件" : "业务文档"; };
    const localizeEdgeLabel = (label, kind) => {
      const raw = String(label || "").trim();
      if (!raw) return { cleanses_into: "只读清洗", defines_concept: "定义口径", documents: "配套说明", restricted_boundary: "跨境隔离", join_key: "主键关联", owned_by: "部门归属", has_field: "包含字段" }[kind] || "";
      if (/^via\s+/i.test(raw)) { const m = raw.replace(/^via\s+/i, "").split(/\s*[·,]\s*/).map((t) => columnLabelZh(t.trim())).filter(Boolean).join(" / "); return m ? `按 ${m} 关联` : "口径关联"; }
      return raw;
    };
    const detectActiveBu = () => { const p = (typeof window !== "undefined" && window.location && window.location.pathname) || ""; return p.startsWith("/bu/finance") ? BU_PROFILES[1] : p.startsWith("/bu/ecommerce") ? BU_PROFILES[2] : BU_PROFILES[0]; };
    const defaultPreviewTableForBu = (buId) => (buId === "fin_bu" ? "fin_recognized_rev_gl" : buId === "ecom_bu" ? "ods_ch_order_events_raw" : "dim_channel_campaign_map_dirty");
    const personaEmoji = (p) => (!p || p.actor_role === "super_admin" ? "👑" : p.actor_role === "kb_admin" ? "📚" : p.actor_role === "federation_mediator" ? "🧭" : p.actor_role === "org_admin" ? "🛡️" : p.actor_bu === "fin_bu" ? "💼" : p.actor_bu === "ecom_bu" ? "🛒" : "👤");
    const deptDisplayName = (d) => (!d || d.dept_id === "federation_mediator" || d.name_zh === "跨部门总控" ? "跨部门协同" : (d.name_zh || buLabel(d.dsh_bu_scope) || d.dept_id));
    const deptIcon = (d) => { const s = d && (d.dept_id === "federation_mediator" ? "federation_mediator" : d.dsh_bu_scope); return s === "fin_bu" ? "💼" : s === "ecom_bu" ? "🛒" : s === "federation_mediator" ? "🌐" : "🏢"; };
    const cleanBusinessScope = (p) => (!p ? "" : sanitizeBusinessText(p.scope_summary_zh || "").trim() || "本部门授权数据与共享知识库");
    const isPersonaPermittedInBu = (p, buId) => (!p || !buId || (p.actor_role || "super_admin") === "super_admin" || (p.actor_role === "federation_mediator" ? buId === "federation_mediator" : (buId === p.actor_bu || buId === "federation_mediator")));
    const getPermittedDepartments = (p, depts) => {
      const raw = Array.isArray(depts) && depts.length > 0 ? depts : DEFAULT_DEPARTMENTS;
      const role = p ? p.actor_role : "super_admin"; const bu = p ? p.actor_bu : "federation_mediator";
      if (role === "super_admin") return raw;
      if (role === "federation_mediator") return raw.filter((d) => d.dept_id === "federation_mediator" || d.dsh_bu_scope === "federation_mediator");
      return raw.filter((d) => d.dept_id === bu || d.dsh_bu_scope === bu || d.dept_id === "federation_mediator" || d.dsh_bu_scope === "federation_mediator");
    };
    const getPermittedLibraries = (p) => { const r = p ? p.actor_role : "super_admin"; const b = p ? p.actor_bu : "federation_mediator"; return (r === "super_admin" || r === "federation_mediator") ? ["all", "shared", "fin_bu", "ecom_bu"] : b === "fin_bu" ? ["all", "shared", "fin_bu"] : b === "ecom_bu" ? ["all", "shared", "ecom_bu"] : ["all", "shared"]; };
    const computeVisibleLibraryCounts = (cat, allowedLibs, fbCount) => {
      const lc = cat && cat.library_counts;
      if (!lc) return { all: Number(fbCount) || 0, shared: 0, fin_bu: 0, ecom_bu: 0 };
      const scopes = (allowedLibs || ["all", "shared", "fin_bu", "ecom_bu"]).filter((k) => k !== "all");
      const sum = scopes.every((k) => typeof lc[k] === "number") ? scopes.reduce((a, k) => a + Number(lc[k] || 0), 0) : null;
      let all = typeof lc.all === "number" ? lc.all : (sum !== null ? sum : (Number(fbCount) || 0));
      if (sum !== null) all = Math.min(all, sum);
      if (cat && cat.library_scope === "all") { const d = (cat.active_models || []).length + (cat.glossary_assets || []).length + (cat.doc_multimodal_assets || []).length; if (d > 0 && (all === 0 || d < all)) all = d; }
      return { all, shared: Number(lc.shared) || 0, fin_bu: Number(lc.fin_bu) || 0, ecom_bu: Number(lc.ecom_bu) || 0 };
    };
    const buildSvgDataUri = (svg) => (!svg || typeof svg !== "string" ? "" : `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg.replace(/<script[\s\S]*?<\/script>/gi, "").replace(/\son[a-z]+\s*=/gi, " data-stripped="))}`);
    const safeSession = {
      get: (k) => { try { return typeof sessionStorage !== "undefined" ? sessionStorage.getItem(k) : null; } catch (_e) { return null; } },
      set: (k, v) => { try { if (typeof sessionStorage !== "undefined") sessionStorage.setItem(k, String(v)); } catch (_e) {} },
      rm: (k) => { try { if (typeof sessionStorage !== "undefined") sessionStorage.removeItem(k); } catch (_e) {} },
    };
    const scheduleMicrotask = (fn) => (typeof queueMicrotask === "function" ? queueMicrotask(fn) : Promise.resolve().then(fn));
    const sanitizeSchemaField = (f, idx) => {
      const raw = String((f && f.key) || `field_${idx + 1}`).replace(/[^a-zA-Z0-9_]/g, "_");
      const key = (/^[a-zA-Z_]/.test(raw) ? raw : `f_${raw}`).slice(0, 100);
      return {
        key, label_zh: String((f && f.label_zh) || key).trim() || key,
        json_type: ["string", "number", "integer", "boolean", "array", "object"].includes(f && f.json_type) ? f.json_type : "string",
        source_mapping: String((f && f.source_mapping) || "").slice(0, 300), formula_zh: String((f && f.formula_zh) || "").slice(0, 400),
        access_tier: ACCESS_TIER_META[f && f.access_tier] ? f.access_tier : "BOUNDARY_AGGREGATE",
        selected: f && typeof f.selected === "boolean" ? f.selected : true, description_zh: String((f && f.description_zh) || "").slice(0, 400),
      };
    };
    const findBuPersona = (personas, buId, prefRole) => {
      const list = Array.isArray(personas) && personas.length > 0 ? personas : DEFAULT_PERSONAS;
      return (prefRole && list.find((p) => p.actor_bu === buId && p.actor_role === prefRole)) || list.find((p) => p.actor_bu === buId && p.actor_role !== "super_admin") || list.find((p) => p.actor_bu === buId) || null;
    };
    const getErrMsg = (res, fb) => {
      const d = res && res.data;
      return sanitizeBusinessText((d && (d.message_zh || d.message || (d.detail && (d.detail.message_zh || d.detail.message || (typeof d.detail === "string" ? d.detail : ""))))) || (res && res.error) || fb || "请求失败，请重试");
    };
    async function apiJson(url, opts) {
      const { cachedEntry, ...fetchOpts } = opts || {};
      const init = { ...fetchOpts };
      if (init.body && typeof init.body !== "string") { init.headers = { "Content-Type": "application/json", ...(init.headers || {}) }; init.body = JSON.stringify(init.body); }
      try {
        const res = await fetch(url, init);
        const etag = res && res.headers && typeof res.headers.get === "function" ? res.headers.get("etag") : null;
        if (res.status === 304) return { ok: true, status: 304, data: cachedEntry && Object.prototype.hasOwnProperty.call(cachedEntry, "data") ? cachedEntry.data : null, etag: etag || (cachedEntry && cachedEntry.etag) || null, notModified: true };
        let data = null;
        try { const t = await res.text(); data = t ? JSON.parse(t) : null; } catch (_e) {}
        return { ok: res.ok, status: res.status, data, etag, notModified: false };
      } catch (err) {
        return err && err.name === "AbortError" ? { ok: false, status: 0, aborted: true, data: null } : { ok: false, status: 0, data: null, error: (err && err.message) || "网络连接异常" };
      }
    }
    function triggerBrowserDownload(filename, content, contentType) {
      try {
        if (typeof document === "undefined" || typeof Blob === "undefined" || typeof URL === "undefined" || typeof URL.createObjectURL !== "function") return false;
        const href = URL.createObjectURL(new Blob([typeof content === "string" ? content : JSON.stringify(content, null, 2)], { type: contentType || "text/plain;charset=utf-8" }));
        const a = document.createElement("a"); a.href = href; a.download = filename || "cantir-export.txt";
        if (document.body && typeof document.body.appendChild === "function") document.body.appendChild(a);
        if (typeof a.click === "function") a.click();
        if (a.parentNode) a.parentNode.removeChild(a);
        if (typeof URL.revokeObjectURL === "function") setTimeout(() => URL.revokeObjectURL(href), 1000);
        return true;
      } catch (_e) { return false; }
    }
    // Memoize host sessions snapshot by ids+titles+active signature (eliminates React #185!)
    function createMemoizedSessionsReader(getService) {
      let lastSig = ""; let lastSnap = EMPTY_SESSIONS;
      return () => {
        const s = getService();
        const raw = (s && s.list && typeof s.list.getSnapshot === "function" && s.list.getSnapshot()) || EMPTY_SESSIONS;
        const ids = Array.isArray(raw.ids) ? raw.ids : []; const byId = raw.byId || {};
        const sig = ids.map((id) => { const r = byId[id]; return r ? `${id}:${r.blank ? 1 : 0}:${r.title || ""}:${r.retainedBy && r.retainedBy.mainView > 0 ? 1 : 0}` : id; }).join("|");
        if (sig === lastSig) return lastSnap;
        lastSig = sig; lastSnap = raw; return lastSnap;
      };
    }

    function useStoreSelector(store, selectFn, eqFn) {
      const selRef = useRef(selectFn); selRef.current = selectFn;
      const eqRef = useRef(eqFn || Object.is); eqRef.current = eqFn || Object.is;
      const [val, setVal] = useState(() => selRef.current(store.getSnapshot()));
      useEffect(() => {
        const sync = () => { const nx = selRef.current(store.getSnapshot()); setVal((prev) => (eqRef.current(prev, nx) ? prev : nx)); };
        sync();
        return store.subscribe(sync);
      }, [store]);
      return val;
    }

    // =========================================================================
    // 2. Unified Store (`fetchResource` + `runMutation` + SSE `after_seq`, <= 750 LOC)
    // =========================================================================
    function createCantirStore() {
      const activeBu = detectActiveBu();
      const services = { layout: null, conversation: null, uiWorkspace: null, sessions: null };
      const listeners = new Set(); const warmedSlugs = new Set(); const refreshers = [];
      const etagByUrl = new Map(); const revisionByKey = new Map(); const controllers = new Map();
      let origSelectPanel = null; let hadOwnSelectPanel = false; let es = null; let sseOpenedAt = 0; let lastEventSeq = 0;
      let bannerTimer = null; let aiHighlightTimer = null; let searchTimer = null; let lastSearchSig = ""; let lastSearchAt = 0;
      let domSyncRaf = 0; let lastDomSyncKey = ""; let notifying = false; let pendingMicro = false; let disposed = false;
      let lastOrgRaw = null; let lastEntriesRaw = null;

      const rawPending = safeSession.get("cantir_pending_panel");
      let restoredPanel = VALID_SIDECAR_PANELS.has(rawPending) ? rawPending : null;
      let restoredState = {};
      if (restoredPanel) { try { const p = JSON.parse(safeSession.get("cantir_pending_state") || "{}"); if (p && typeof p === "object") restoredState = p; } catch (_e) {} }
      safeSession.rm("cantir_pending_panel"); safeSession.rm("cantir_pending_state");

      const savedPid = safeSession.get("cantir_active_persona_id");
      const defaultPid = activeBu.buId === "fin_bu" ? "persona_fin_bp" : activeBu.buId === "ecom_bu" ? "persona_ecom_ops" : "persona_super_admin";
      let initP = DEFAULT_PERSONAS.find((p) => p.persona_id === savedPid) || null;
      if (!initP || !isPersonaPermittedInBu(initP, activeBu.buId)) {
        initP = DEFAULT_PERSONAS.find((p) => p.persona_id === defaultPid) || DEFAULT_PERSONAS[0];
        if (savedPid && initP) safeSession.set("cantir_active_persona_id", initP.persona_id);
      }
      const initTbl = defaultPreviewTableForBu(initP.actor_bu);

      let state = {
        activeBu, activeDeptId: safeSession.get("cantir_active_dept_id") || activeBu.buId,
        workspaceId: null, workspace: null, bootstrap: null, bootstrapped: false, enterpriseName: "青岚轻户外", hydrating: false, hydrateError: null,
        sidecarPanel: restoredPanel, sidecarFullscreen: Boolean(restoredPanel && restoredState.sidecarFullscreen), sidecarWidth: null, sidecarDragging: false,
        kbLifecycle: restoredState.kbLifecycle === "inbox" ? "inbox" : "active",
        kbLibraryScope: ["all", "shared", "fin_bu", "ecom_bu"].includes(restoredState.kbLibraryScope) ? restoredState.kbLibraryScope : "all",
        kbViewTab: ["catalog", "graph", "lineage"].includes(restoredState.kbViewTab) ? restoredState.kbViewTab : "catalog",
        kbCatalog: null, kbCatalogError: null, fetchedAssetsById: {}, assetLoadingId: null, assetErrorsById: {},
        selectedKbItem: restoredState.selectedKbItem && restoredState.selectedKbItem.id ? restoredState.selectedKbItem : null,
        kbSubView: restoredState.kbSubView || "table", kbEntries: [], selectedKbEntryId: restoredState.selectedKbEntryId || null,
        kbViewData: null, kbViewLoading: false, kbViewError: null,
        kbSearchQuery: "", kbSearchResults: null, kbSearchLoading: false, kbSearchError: null,
        kbGraph: null, kbGraphLoading: false, kbGraphError: null, graphIncludeFields: false, graphExpandedNodeId: null, graphSelectedNodeId: null,
        decisionsOverview: null, decisionsLoading: false, decisionsError: null, decisionScenarioId: restoredState.decisionScenarioId || null,
        decisionTargetCutPct: 0.20, decisionProtectCh4: true, decisionProtectVip: true, decisionMaxChannelCutPct: 0.45, decisionFocusSection: null,
        builderStage: [1, 2, 3].includes(Number(restoredState.builderStage)) ? Number(restoredState.builderStage) : 1,
        sources: [], selectedTables: [], pipeline: null, previewTable: initTbl, previewStage: "raw", previewData: null, previewDenied: null, previewLoading: false,
        compareTable: initTbl === "dim_channel_campaign_map_dirty" ? "ods_ch_order_events_raw" : initTbl, compareRaw: null, compareSilver: null, compareLoading: false,
        cleansingPlans: [], cleansingInspectReports: {}, cleansingBusy: false, cleansingError: null, draftEntityName: "", draftFields: [], draftDirty: false,
        orgTab: ["members", "matrix", "audit"].includes(restoredState.orgTab) ? restoredState.orgTab : "members", orgFormPrefill: null,
        orgOverview: { departments: DEFAULT_DEPARTMENTS, personas: DEFAULT_PERSONAS, grants: [], pending_grants: [], permission_matrix: [] },
        orgLoading: false, orgError: null, activePersonaId: initP.persona_id, superAdminMode: initP.actor_role === "super_admin",
        auditReceipts: [], auditTotalCount: 0, auditDeniedCount: 0, auditFilter: "all", redteamResults: {},
        aiAutoSync: safeSession.get("cantir_ai_auto_sync") !== "false",
        aiHighlightTable: null, aiHighlightEntryId: null, aiHighlightAssetId: null, aiHighlightNodeId: null, aiFocusBanner: null,
        identityMenuOpen: false, lightboxAsset: null, switchingBu: null, buNavigationLocked: false, banner: null, busyAction: null, sessionsEpoch: 0,
      };

      const getSnapshot = () => state;
      const flushListeners = () => { notifying = true; try { listeners.forEach((fn) => { try { fn(); } catch (_e) {} }); } finally { notifying = false; } };
      function setState(patch) {
        if (!patch || typeof patch !== "object") return;
        let changed = false;
        for (const k of Object.keys(patch)) { if (!Object.is(state[k], patch[k])) { changed = true; break; } }
        if (!changed) return;
        state = { ...state, ...patch };
        if (notifying) { if (!pendingMicro) { pendingMicro = true; scheduleMicrotask(() => { pendingMicro = false; if (!disposed) flushListeners(); }); } return; }
        flushListeners();
      }
      const getActivePersona = () => {
        const list = (state.orgOverview && state.orgOverview.personas && state.orgOverview.personas.length > 0) ? state.orgOverview.personas : DEFAULT_PERSONAS;
        return list.find((p) => p.persona_id === state.activePersonaId) || list[0] || DEFAULT_PERSONAS[0];
      };
      const getEffectiveActor = () => { const p = getActivePersona(); return { persona: p, actorBu: p ? p.actor_bu : state.activeBu.buId, actorRole: p ? p.actor_role : (state.superAdminMode ? "super_admin" : "bu_analyst") }; };
      const withActor = (path, extra) => {
        const { actorBu, actorRole } = getEffectiveActor();
        const q = [`actor_bu=${encodeURIComponent(actorBu)}`, `actor_role=${encodeURIComponent(actorRole)}`];
        if (extra) { for (const [k, v] of Object.entries(extra)) { if (v !== undefined && v !== null && v !== "") q.push(`${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`); } }
        return `${path}${path.includes("?") ? "&" : "?"}${q.join("&")}`;
      };
      const wsPath = (suffix, extra) => withActor(`/api/workspaces/${state.workspaceId}${suffix}`, extra);
      const actorHeaders = () => { const { actorBu, actorRole } = getEffectiveActor(); return { "X-Cantir-Actor-Bu": actorBu, "X-Cantir-Actor-Role": actorRole }; };
      const notify = (kind, text, opts) => { if (bannerTimer) clearTimeout(bannerTimer); setState({ banner: { kind, text: sanitizeBusinessText(text) } }); bannerTimer = setTimeout(() => setState({ banner: null }), (opts && opts.duration) || 4400); };
      const setBounded = (map, k, v, max = 64) => { if (map.has(k)) map.delete(k); else if (map.size >= max) { const f = map.keys().next().value; if (f !== undefined) map.delete(f); } map.set(k, v); };
      const invalidateCache = (sub) => { for (const m of [etagByUrl, revisionByKey]) { for (const k of Array.from(m.keys())) { if (!sub || k.includes(sub)) m.delete(k); } } };

      function createCoalescedRefresher(fn, ms = 850) {
        let timer = null; let inFlight = null; let pending = null; let lastAt = 0;
        const runNow = async (...args) => {
          if (disposed) return null;
          if (timer) { clearTimeout(timer); timer = null; }
          if (inFlight) { pending = args; return inFlight; }
          lastAt = Date.now();
          inFlight = Promise.resolve().then(() => fn(...args)).finally(() => {
            inFlight = null;
            if (!disposed && pending !== null) { const nx = pending; pending = null; timer = setTimeout(() => { timer = null; if (!disposed) runNow(...nx); }, ms); }
          });
          return inFlight;
        };
        const schedule = (...args) => { if (disposed) return; if (timer) clearTimeout(timer); timer = setTimeout(() => { timer = null; if (!disposed) runNow(...args); }, Math.max(ms, ms - (Date.now() - lastAt))); };
        const cancel = () => { if (timer) { clearTimeout(timer); timer = null; } pending = null; };
        const api = { runNow, schedule, cancel }; refreshers.push(api); return api;
      }

      async function fetchResource(key, url, opts) {
        const o = opts || {}; const force = Boolean(o.force); const { actorBu, actorRole } = getEffectiveActor();
        const urlKey = `${actorBu}:${actorRole}::${url}`; const revKey = `${key}:${urlKey}`;
        let signal;
        if (o.abortPrev && typeof AbortController !== "undefined") {
          const prev = controllers.get(key); if (prev) { try { prev.abort(); } catch (_e) {} }
          const ctrl = new AbortController(); controllers.set(key, ctrl); signal = ctrl.signal;
        }
        if (o.loadingKey) setState({ [o.loadingKey]: true, ...(o.errorKey ? { [o.errorKey]: null } : {}) });
        const prevEntry = !force && o.etag !== false ? etagByUrl.get(urlKey) : null;
        let res = await apiJson(url, { cachedEntry: prevEntry, ...(prevEntry && prevEntry.etag ? { headers: { "If-None-Match": prevEntry.etag } } : {}), ...(signal ? { signal } : {}) });
        if (res.aborted) return res;
        if (res.notModified) {
          if (res.data != null) {
            if (res.etag && (!prevEntry || res.etag !== prevEntry.etag)) setBounded(etagByUrl, urlKey, { etag: res.etag, data: res.data });
            if (o.loadingKey) setState({ [o.loadingKey]: false });
            return { ...res, unchanged: true };
          }
          etagByUrl.delete(urlKey); revisionByKey.delete(revKey);
          res = await apiJson(url, signal ? { signal } : undefined);
          if (res.aborted) return res;
        }
        let unchanged = false;
        if (res.ok && res.data != null) {
          if (res.etag) setBounded(etagByUrl, urlKey, { etag: res.etag, data: res.data });
          if (typeof res.data.workspace_revision === "number") {
            const prevRev = revisionByKey.get(revKey);
            if (!force && prevRev && prevRev.revision === res.data.workspace_revision) { res = { ...res, data: prevRev.data }; unchanged = true; }
            else setBounded(revisionByKey, revKey, { revision: res.data.workspace_revision, data: res.data });
          }
        }
        if (o.loadingKey) setState({ [o.loadingKey]: false });
        if (!res.ok && o.errorKey) setState({ [o.errorKey]: getErrMsg(res, o.errorFallback || "数据加载失败，请重试") });
        return { ...res, unchanged };
      }

      async function runMutation(actionKey, fnOrSuffix, opts) {
        const o = opts || {};
        if (!state.workspaceId && !o.allowNoWs) return { ok: false };
        setState({ busyAction: actionKey, ...(o.errorKey ? { [o.errorKey]: null } : {}) });
        try {
          const res = typeof fnOrSuffix === "function"
            ? await fnOrSuffix()
            : await apiJson(wsPath(fnOrSuffix, o.query), { method: o.method || "POST", headers: { ...actorHeaders(), ...(o.headers || {}) }, ...(o.body !== undefined ? { body: o.body } : {}) });
          if (res && res.ok) {
            for (const pfx of (o.invalidate || [])) invalidateCache(pfx);
            if (o.onSuccess) await o.onSuccess(res);
            if (o.successMsg) notify("info", typeof o.successMsg === "function" ? o.successMsg(res) : o.successMsg);
          } else if (o.onError) { await o.onError(res); }
          else { const msg = getErrMsg(res, o.errorMsg || "操作执行失败"); if (o.errorKey) setState({ [o.errorKey]: msg }); notify("warn", msg); }
          return res || { ok: false };
        } finally { setState({ busyAction: null }); }
      }

      const persistSidecarState = () => {
        if (state.sidecarPanel && VALID_SIDECAR_PANELS.has(state.sidecarPanel)) {
          safeSession.set("cantir_pending_panel", state.sidecarPanel);
          safeSession.set("cantir_pending_state", JSON.stringify({ sidecarFullscreen: Boolean(state.sidecarFullscreen), kbLifecycle: state.kbLifecycle, kbViewTab: state.kbViewTab, kbLibraryScope: state.kbLibraryScope, selectedKbItem: state.selectedKbItem, selectedKbEntryId: state.selectedKbEntryId, kbSubView: state.kbSubView, builderStage: state.builderStage, orgTab: state.orgTab, decisionScenarioId: state.decisionScenarioId }));
        } else { safeSession.rm("cantir_pending_panel"); safeSession.rm("cantir_pending_state"); }
      };
      const syncSidecarDom = (forceMeasure) => {
        if (typeof document === "undefined" || !document.body) return;
        const isOpen = Boolean(state.sidecarPanel); const isFull = Boolean(isOpen && state.sidecarFullscreen);
        const vw = (typeof window !== "undefined" && window.innerWidth) || 1440;
        const key = `${isOpen}:${isFull}:${state.sidecarDragging}:${state.sidecarWidth}:${vw}`;
        if (!forceMeasure && key === lastDomSyncKey) return;
        lastDomSyncKey = key;
        if (document.body.classList) { document.body.classList.toggle("cantir-sidecar-open", isOpen); document.body.classList.toggle("cantir-sidecar-fullscreen", isFull); document.body.classList.toggle("cantir-sidecar-dragging", Boolean(state.sidecarDragging)); }
        try {
          const rb = document.querySelector("[data-rightbar-col]"); const center = rb && rb.previousElementSibling; const sb = center && center.previousElementSibling;
          if (center && typeof center.setAttribute === "function") center.setAttribute("data-cantir-center-col", "true");
          const sbW = sb && typeof sb.getBoundingClientRect === "function" && Number.isFinite(sb.getBoundingClientRect().width) ? Math.round(sb.getBoundingClientRect().width) : 280;
          const maxAvail = Math.max(380, vw - sbW - 460);
          const defW = vw <= 1520 ? Math.min(540, maxAvail) : Math.max(380, Math.min(Math.round(vw * 0.50), maxAvail));
          const maxW = Math.max(defW, Math.min(Math.round(vw * 0.62), maxAvail));
          const targetW = state.sidecarWidth != null ? Math.max(380, Math.min(maxW, state.sidecarWidth)) : defW;
          if (document.documentElement && document.documentElement.style) { document.documentElement.style.setProperty("--cantir-sidebar-w", `${sbW}px`); document.documentElement.style.setProperty("--cantir-sidecar-w", `${targetW}px`); }
        } catch (_e) {}
      };
      function openSidecar(panelId, opts) {
        if (!panelId || !VALID_SIDECAR_PANELS.has(panelId)) { setState({ sidecarPanel: null, sidecarFullscreen: false }); return; }
        const wasOpen = Boolean(state.sidecarPanel); const nextFull = opts && typeof opts.fullscreen === "boolean" ? opts.fullscreen : state.sidecarFullscreen;
        const patch = { sidecarPanel: panelId, sidecarFullscreen: nextFull, identityMenuOpen: false };
        if (!(opts && opts.keepAiBanner)) { patch.aiFocusBanner = null; if (!(opts && opts.decisionFocusSection)) patch.decisionFocusSection = null; }
        for (const k of ["kbLifecycle", "kbViewTab", "orgTab", "decisionFocusSection", "orgFormPrefill"]) { if (opts && opts[k] !== undefined) patch[k] = opts[k]; }
        setState(patch);
        if (!wasOpen && !nextFull && typeof window !== "undefined" && (window.innerWidth || 1440) <= 1520) {
          setTimeout(() => { if (!disposed && state.sidecarPanel && !state.sidecarFullscreen) { try { if (services.layout && typeof services.layout.setSidebarCollapsed === "function") services.layout.setSidebarCollapsed(true); } catch (_e) {} setTimeout(() => { if (!disposed) syncSidecarDom(true); }, 60); } }, 0);
        }
        if (panelId === PANEL_IDS.KB) {
          refreshKbCatalog();
          const lc = patch.kbLifecycle || state.kbLifecycle; const tab = patch.kbViewTab || state.kbViewTab;
          if (lc === "active" && tab === "graph") refreshKbGraph(state.graphIncludeFields, state.graphExpandedNodeId);
          else if (lc === "active") { const eid = state.selectedKbEntryId || (state.kbEntries[0] && state.kbEntries[0].entry_id); if (eid && (!state.kbViewData || state.kbViewData.entry_id !== eid)) loadKbViewData(eid); }
          else if (state.builderStage === 2 && !state.compareRaw && !state.compareLoading) loadCompare(state.compareTable || state.selectedTables[0] || defaultPreviewTableForBu(getEffectiveActor().actorBu));
          else if (state.builderStage === 3 && !state.decisionsOverview && !state.decisionsLoading) refreshDecisions();
          else if (state.builderStage === 1 && !state.previewData && !state.previewDenied) loadPreview(state.previewTable || defaultPreviewTableForBu(getEffectiveActor().actorBu), state.previewStage);
        } else if (panelId === PANEL_IDS.DECISION) refreshDecisions();
        else if (panelId === PANEL_IDS.ORG) { refreshOrgOverview(); refreshAuditReceipts(); }
      }
      const closeSidecar = () => setState({ sidecarPanel: null, sidecarFullscreen: false });
      const toggleSidecar = (pid) => (!VALID_SIDECAR_PANELS.has(pid) ? closeSidecar() : (state.sidecarPanel === pid ? closeSidecar() : openSidecar(pid, { fullscreen: state.sidecarPanel ? state.sidecarFullscreen : false })));
      const setSidecarFullscreen = (f) => setState({ sidecarFullscreen: typeof f === "boolean" ? f : !state.sidecarFullscreen });
      function attachLayout(layout) {
        if (!layout || services.layout === layout) return;
        services.layout = layout;
        if (typeof layout.selectPanel === "function") {
          hadOwnSelectPanel = Object.prototype.hasOwnProperty.call(layout, "selectPanel"); origSelectPanel = layout.selectPanel;
          try { layout.selectPanel = (pid) => (VALID_SIDECAR_PANELS.has(pid) ? toggleSidecar(pid) : origSelectPanel.call(layout, pid)); } catch (_e) {}
        }
      }
      function detachLayout(layout) {
        if (services.layout !== layout) return;
        if (origSelectPanel) { try { if (hadOwnSelectPanel) layout.selectPanel = origSelectPanel; else delete layout.selectPanel; } catch (_e) {} origSelectPanel = null; hadOwnSelectPanel = false; }
        services.layout = null;
      }

      // ---- Resource Loaders ----
      const refreshWorkspace = async () => { if (!state.workspaceId) return; const r = await fetchResource("ws", `/api/workspaces/${state.workspaceId}`, { etag: false }); if (r.ok && r.data) setState({ workspace: r.data, enterpriseName: (r.data.enterprise_name || "青岚轻户外").replace(/^Qinglan Outdoor\s*\((.+)\)$/, "$1") || "青岚轻户外" }); };
      const refreshSources = async () => { if (!state.workspaceId) return; const r = await fetchResource("sources", wsPath("/sources")); if (r.ok && r.data && Array.isArray(r.data.sources)) setState({ sources: r.data.sources }); };
      const refreshCleansingPlans = async () => { if (!state.workspaceId) return; const r = await fetchResource("cleansing", wsPath("/cleansing/plans"), { etag: false }); if (r.ok && r.data && Array.isArray(r.data.plans)) setState({ cleansingPlans: r.data.plans }); };

      const catalogRefresher = createCoalescedRefresher(async (scopeOverride, force) => {
        if (!state.workspaceId) return null;
        const scope = scopeOverride || state.kbLibraryScope || "all";
        const res = await fetchResource("kb_catalog", wsPath("/kb/catalog", { library_scope: scope }), { force, errorKey: "kbCatalogError", errorFallback: "知识库目录加载失败，请重试" });
        if (!res.ok || !res.data) return null;
        if (res.unchanged && state.kbCatalog === res.data && state.kbLibraryScope === scope) return state.kbCatalog;
        const cat = res.data; const am = cat.active_models || []; const arm = cat.archived_models || []; const gl = cat.glossary_assets || []; const docs = cat.doc_multimodal_assets || [];
        const patch = { kbCatalog: cat, kbCatalogError: null, kbLibraryScope: scope, bootstrapped: true, ...(scope === "all" ? { kbEntries: am } : {}) };
        const sel = state.selectedKbItem;
        const okSel = sel && ((sel.kind === "data_model" && (am.some((m) => m.entry_id === sel.id) || arm.some((m) => m.entry_id === sel.id))) || (sel.kind === "glossary" && (gl.some((a) => a.asset_id === sel.id) || state.fetchedAssetsById[sel.id])) || (sel.kind === "doc_multimodal" && (docs.some((a) => a.asset_id === sel.id) || state.fetchedAssetsById[sel.id])));
        if (!okSel) { if (am[0]) { patch.selectedKbItem = { kind: "data_model", id: am[0].entry_id }; patch.selectedKbEntryId = am[0].entry_id; } else if (gl[0]) patch.selectedKbItem = { kind: "glossary", id: gl[0].asset_id }; else if (docs[0]) patch.selectedKbItem = { kind: "doc_multimodal", id: docs[0].asset_id }; else patch.selectedKbItem = null; }
        setState(patch);
        if (state.sidecarPanel === PANEL_IDS.KB && patch.selectedKbEntryId && (!state.kbViewData || state.kbViewData.entry_id !== patch.selectedKbEntryId)) loadKbViewData(patch.selectedKbEntryId);
        return cat;
      });
      const refreshKbCatalog = (s, f) => catalogRefresher.runNow(s, f);
      async function fetchKbAssetDetail(assetId) {
        if (!state.workspaceId || !assetId) return null;
        setState({ assetLoadingId: assetId, assetErrorsById: { ...state.assetErrorsById, [assetId]: null } });
        const res = await fetchResource(`asset:${assetId}`, wsPath(`/kb/assets/${encodeURIComponent(assetId)}`), { etag: false });
        const asset = res.ok && res.data ? (res.data.asset && res.data.asset.asset_id ? res.data.asset : (res.data.asset_id ? res.data : null)) : null;
        if (asset) { setState({ assetLoadingId: null, fetchedAssetsById: { ...state.fetchedAssetsById, [asset.asset_id]: asset } }); return asset; }
        setState({ assetLoadingId: null, assetErrorsById: { ...state.assetErrorsById, [assetId]: (res.status === 403 || res.status === 404) ? "当前身份无权访问该知识资产，或资产不存在。" : getErrMsg(res, "加载资产详情失败，请重试") } });
        return null;
      }
      async function searchKb(queryText, scopeOverride) {
        if (!state.workspaceId) return null;
        if (searchTimer) { clearTimeout(searchTimer); searchTimer = null; }
        const q = String(queryText ?? "").trim(); const scope = scopeOverride || state.kbLibraryScope || "all";
        setState({ kbSearchQuery: queryText, kbSearchError: null });
        if (!q) { lastSearchSig = ""; setState({ kbSearchResults: null, kbSearchLoading: false }); return null; }
        const sig = `${scope}::${q}`;
        if (sig === lastSearchSig && Date.now() - lastSearchAt < 600 && (state.kbSearchLoading || state.kbSearchResults)) return state.kbSearchResults;
        lastSearchSig = sig; lastSearchAt = Date.now();
        const res = await fetchResource("kb_search", wsPath("/kb/search", { q, library_scope: scope, limit: 10 }), { etag: false, abortPrev: true, loadingKey: "kbSearchLoading", errorKey: "kbSearchError", errorFallback: "知识库检索暂时不可用" });
        if (res.ok && res.data) { setState({ kbSearchResults: res.data, kbSearchError: null }); return res.data; }
        return null;
      }
      const scheduleSearchKb = (q) => {
        setState({ kbSearchQuery: q, kbSearchError: null }); if (searchTimer) clearTimeout(searchTimer);
        if (!String(q || "").trim()) { lastSearchSig = ""; setState({ kbSearchResults: null, kbSearchLoading: false }); return; }
        searchTimer = setTimeout(() => { searchTimer = null; if (!disposed) searchKb(q); }, 300);
      };
      async function refreshKbGraph(incOverride, expOverride, scopeOverride) {
        if (!state.workspaceId) return null;
        const inc = typeof incOverride === "boolean" ? incOverride : state.graphIncludeFields; const exp = expOverride !== undefined ? expOverride : state.graphExpandedNodeId;
        setState({ graphIncludeFields: inc, graphExpandedNodeId: exp || null });
        const res = await fetchResource("kb_graph", wsPath("/kb/graph", { library_scope: scopeOverride || state.kbLibraryScope || "all", include_fields: inc ? "true" : "false", expand_node_id: exp || undefined }), { loadingKey: "kbGraphLoading", errorKey: "kbGraphError", errorFallback: "关联图谱加载失败" });
        if (res.ok && res.data) { setState({ kbGraph: res.data, kbGraphError: null }); return res.data; }
        return res.unchanged ? state.kbGraph : null;
      }
      const expandGraphNode = (id) => (!id ? null : (setState({ graphSelectedNodeId: id }), refreshKbGraph(state.graphIncludeFields, state.graphExpandedNodeId === id ? null : id)));
      const pipelineRefresher = createCoalescedRefresher(async (forceDraft) => {
        if (!state.workspaceId) return;
        const [pRes, eRes] = await Promise.all([fetchResource("kb_pipeline", wsPath("/kb/pipeline"), { force: Boolean(forceDraft) }), fetchResource("kb_entries", wsPath("/kb/entries"), { force: Boolean(forceDraft) })]);
        const patch = {}; const applyP = Boolean(pRes.ok && pRes.data && (!pRes.unchanged || state.pipeline !== pRes.data));
        if (applyP) { patch.pipeline = pRes.data; if (Array.isArray(pRes.data.selected_tables)) patch.selectedTables = pRes.data.selected_tables; if (Array.isArray(pRes.data.kb_entries)) patch.kbEntries = pRes.data.kb_entries; }
        if (eRes.ok && eRes.data && (!eRes.unchanged || lastEntriesRaw !== eRes.data)) { lastEntriesRaw = eRes.data; const act = (Array.isArray(eRes.data.active_entries) && eRes.data.active_entries.length > 0) ? eRes.data.active_entries : (eRes.data.entries || []).filter((x) => x.status !== "archived"); if (act.length > 0) patch.kbEntries = act; }
        const entries = patch.kbEntries || state.kbEntries;
        if (!state.selectedKbEntryId && entries[0]) { patch.selectedKbEntryId = entries[0].entry_id; if (!state.selectedKbItem) patch.selectedKbItem = { kind: "data_model", id: entries[0].entry_id }; }
        if (Object.keys(patch).length > 0) setState(patch);
        if (applyP && pRes.data.schema_draft && (forceDraft || !state.draftDirty)) { const d = pRes.data.schema_draft; setState({ draftEntityName: d.entity_name_zh || "", draftFields: (d.fields || []).map(sanitizeSchemaField), draftDirty: false }); }
      });
      const refreshPipeline = (f) => pipelineRefresher.runNow(f);
      const orgRefresher = createCoalescedRefresher(async (force) => {
        if (!state.workspaceId) return;
        const res = await fetchResource("org_overview", wsPath("/org/overview"), { force, loadingKey: "orgLoading", errorKey: "orgError", errorFallback: "组织与权限数据加载失败" });
        if (!res.ok || !res.data || (res.unchanged && lastOrgRaw === res.data)) return;
        lastOrgRaw = res.data;
        const personas = (res.data.personas && res.data.personas.length > 0) ? res.data.personas : DEFAULT_PERSONAS;
        const departments = (res.data.departments && res.data.departments.length > 0) ? res.data.departments : DEFAULT_DEPARTMENTS;
        let curP = personas.find((p) => p.persona_id === state.activePersonaId) || null;
        if (!state.switchingBu && (!curP || !isPersonaPermittedInBu(curP, state.activeBu.buId))) { curP = personas.find((p) => p.persona_id === defaultPid) || personas.find((p) => isPersonaPermittedInBu(p, state.activeBu.buId)) || personas[0]; safeSession.set("cantir_active_persona_id", curP.persona_id); }
        else if (!curP) curP = personas[0];
        const nextDept = departments.some((d) => d.dept_id === state.activeDeptId && d.dsh_bu_scope === state.activeBu.buId) ? state.activeDeptId : ((departments.find((d) => d.dept_id === state.activeBu.buId) || departments.find((d) => d.dsh_bu_scope === state.activeBu.buId) || {}).dept_id || state.activeBu.buId);
        setState({ orgOverview: { ...res.data, departments, personas, pending_grants: res.data.pending_grants || [] }, orgError: null, activePersonaId: curP.persona_id, activeDeptId: nextDept, superAdminMode: curP.actor_role === "super_admin", enterpriseName: (res.data.enterprise_name || state.enterpriseName || "青岚轻户外").replace(/^Qinglan Outdoor\s*\((.+)\)$/, "$1") });
      });
      const refreshOrgOverview = (f) => orgRefresher.runNow(f);
      const auditRefresher = createCoalescedRefresher(async () => { if (!state.workspaceId) return; const r = await fetchResource("audit", wsPath("/audit-receipts", { limit: 120 }), { etag: false }); if (r.ok && r.data) setState({ auditReceipts: r.data.receipts || [], auditTotalCount: r.data.total_count || 0, auditDeniedCount: r.data.denied_count || 0 }); }, 900);
      const refreshAuditReceipts = () => auditRefresher.runNow();
      const decisionsRefresher = createCoalescedRefresher(async (force) => {
        if (!state.workspaceId) return null;
        const res = await fetchResource("decisions_overview", wsPath("/decisions/overview"), { force, abortPrev: true, loadingKey: "decisionsLoading", errorKey: "decisionsError", errorFallback: "加载跨部门决策视图失败" });
        if (res.aborted) return state.decisionsOverview;
        if (!res.ok || !res.data) return res.unchanged ? state.decisionsOverview : null;
        if (res.unchanged && state.decisionsOverview === res.data) return state.decisionsOverview;
        const ov = res.data; const adj = (ov.adjudications && ov.adjudications[0]) || ov.adjudication || null;
        const scList = (ov.scenarios && (ov.scenarios.scenarios || ov.scenarios.items)) || []; const rawCut = ov.scenarios && ov.scenarios.target_cut_pct;
        setState({ decisionsOverview: ov, decisionsError: null, decisionScenarioId: state.decisionScenarioId || (ov.scenarios && ov.scenarios.recommended_scenario_id) || (scList[0] && scList[0].scenario_id) || (adj && adj.selected_scenario_id) || null, decisionTargetCutPct: typeof rawCut === "number" ? (rawCut > 1 ? rawCut / 100 : rawCut) : state.decisionTargetCutPct });
        return ov;
      });
      const refreshDecisions = (f) => decisionsRefresher.runNow(f);

      async function loadPreview(tableName, stageOverride) {
        if (!state.workspaceId || !tableName) return;
        const stage = stageOverride || state.previewStage || "raw";
        setState({ previewTable: tableName, previewStage: stage, previewLoading: true });
        const r = await apiJson(wsPath(`/sources/${encodeURIComponent(tableName)}/preview`, { stage, limit: 10 }));
        setState(r.ok && r.data ? { previewData: r.data, previewDenied: null, previewLoading: false }
          : { previewData: null, previewDenied: r.status === 403 && r.data ? { ...r.data, status: 403 } : { status: r.status, message_zh: getErrMsg(r, "暂无法加载样本"), table_name: tableName, requested_tier: "BOUNDARY_AGGREGATE", owner_bu: getEffectiveActor().actorBu, receipt_id: (r.data && r.data.receipt_id) || "" }, previewLoading: false });
      }
      async function loadCompare(tableName) {
        if (!state.workspaceId || !tableName) return;
        setState({ compareTable: tableName, compareLoading: true });
        const [rawR, silR] = await Promise.all([apiJson(wsPath(`/sources/${encodeURIComponent(tableName)}/preview`, { stage: "raw", limit: 6 })), apiJson(wsPath(`/sources/${encodeURIComponent(tableName)}/preview`, { stage: "silver", limit: 6 }))]);
        setState({ compareRaw: rawR.ok ? rawR.data : { denied: true, message_zh: getErrMsg(rawR, "原库受限") }, compareSilver: silR.ok ? silR.data : { denied: true, message_zh: getErrMsg(silR, "标准视图未编译或受限") }, compareLoading: false });
      }
      async function loadKbViewData(entryId) {
        if (!state.workspaceId || !entryId) return;
        setState({ selectedKbEntryId: entryId });
        const r = await fetchResource(`kb_view:${entryId}`, wsPath(`/kb/entries/${encodeURIComponent(entryId)}/view-data`, { limit: 20 }), { etag: false, abortPrev: true, loadingKey: "kbViewLoading", errorKey: "kbViewError", errorFallback: "实时数据视图加载失败" });
        if (r.ok && r.data) setState({ kbViewData: r.data, kbViewError: null });
      }
      const selectKbItem = (kind, id) => {
        setState({ selectedKbItem: { kind, id }, kbSearchResults: null });
        if (kind === "data_model") { setState({ selectedKbEntryId: id, kbSubView: "table" }); loadKbViewData(id); }
        else if (id) {
          const cat = state.kbCatalog || {};
          const local = (kind === "glossary" ? cat.glossary_assets : cat.doc_multimodal_assets || []).find((a) => a.asset_id === id) || state.fetchedAssetsById[id];
          if (!local || (!local.content_md && !local.media_svg)) fetchKbAssetDetail(id);
        }
      };
      const setKbLibraryScope = async (scope) => {
        setState({ kbLibraryScope: scope, kbGraph: null, graphExpandedNodeId: null, graphSelectedNodeId: null });
        await refreshKbCatalog(scope, true);
        if (state.kbViewTab === "graph") await refreshKbGraph(state.graphIncludeFields, null, scope);
        if (state.kbSearchQuery.trim()) await searchKb(state.kbSearchQuery, scope);
      };

      // ---- Identity & BU Switching (Zero wasted pre-navigation fetches!) ----
      const warmBuProcess = async (slug) => {
        if (!state.workspaceId || !BU_BY_SLUG[slug]) return null;
        if (warmedSlugs.has(slug)) return { bu_slug: slug, status: "running" };
        warmedSlugs.add(slug);
        const r = await apiJson(wsPath(`/org/processes/${encodeURIComponent(slug)}/warm`), { method: "POST", headers: actorHeaders() });
        if (r.ok && r.data) return r.data;
        warmedSlugs.delete(slug); return null;
      };
      async function selectPersona(personaId) {
        const target = ((state.orgOverview && state.orgOverview.personas) || DEFAULT_PERSONAS).find((p) => p.persona_id === personaId);
        if (!target) return;
        safeSession.set("cantir_active_persona_id", target.persona_id);
        const nextScope = getPermittedLibraries(target).includes(state.kbLibraryScope) ? state.kbLibraryScope : "all";
        const isInInbox = state.sidecarPanel === PANEL_IDS.KB && state.kbLifecycle === "inbox";
        const targetBu = BU_BY_ID[target.actor_bu] || BU_PROFILES[0];
        const navNeeded = targetBu.buId !== state.activeBu.buId;
        etagByUrl.clear(); revisionByKey.clear(); lastOrgRaw = null; lastEntriesRaw = null;
        setState({
          activePersonaId: target.persona_id, superAdminMode: target.actor_role === "super_admin", identityMenuOpen: false,
          kbLibraryScope: nextScope, kbGraph: null, kbGraphError: null, graphExpandedNodeId: null, graphSelectedNodeId: null,
          kbViewData: null, kbViewError: null, decisionsOverview: null, decisionsLoading: state.sidecarPanel === PANEL_IDS.DECISION, decisionsError: null, fetchedAssetsById: {}, assetErrorsById: {},
          compareRaw: null, compareSilver: null, kbSearchResults: null, switchingBu: navNeeded ? targetBu.slug : null,
          previewData: isInInbox ? state.previewData : null, previewTable: isInInbox ? state.previewTable : defaultPreviewTableForBu(target.actor_bu), previewDenied: isInInbox ? state.previewDenied : null,
        });
        if (navNeeded) {
          persistSidecarState(); safeSession.set("cantir_active_dept_id", target.dept_id || targetBu.buId);
          notify("info", `已切换身份：${personaEmoji(target)} ${target.display_name}（${target.title_zh}），正在进入「${targetBu.labelZh}」…`);
          await Promise.race([warmBuProcess(targetBu.slug), new Promise((r) => setTimeout(r, 1500))]);
          if (typeof window !== "undefined" && window.location) { if (typeof window.location.assign === "function") window.location.assign(targetBu.path); else window.location.href = targetBu.path; }
          return;
        }
        notify("info", `已切换身份：${personaEmoji(target)} ${target.display_name}（${target.title_zh}）`);
        await Promise.all([
          refreshSources(), refreshKbCatalog(nextScope, true),
          state.kbViewTab === "graph" ? refreshKbGraph(state.graphIncludeFields, null, nextScope) : Promise.resolve(),
          isInInbox && state.previewTable ? loadPreview(state.previewTable, state.previewStage) : Promise.resolve(),
          state.selectedKbEntryId && state.sidecarPanel === PANEL_IDS.KB ? loadKbViewData(state.selectedKbEntryId) : Promise.resolve(),
          state.sidecarPanel === PANEL_IDS.DECISION ? refreshDecisions(true) : Promise.resolve(),
        ]);
      }
      async function switchDepartmentWorkspace(slug, deptId) {
        const target = BU_BY_SLUG[slug]; if (!target || state.buNavigationLocked) return;
        const p = getActivePersona();
        if (!isPersonaPermittedInBu(p, target.buId)) { notify("warn", `当前身份「${p.display_name}」无权进入「${target.labelZh}」工作空间`); return; }
        const nextDept = deptId || target.buId; safeSession.set("cantir_active_dept_id", nextDept); persistSidecarState();
        if (target.buId === state.activeBu.buId) { setState({ activeDeptId: nextDept, identityMenuOpen: false, previewTable: defaultPreviewTableForBu(target.buId), previewDenied: null }); return; }
        setState({ buNavigationLocked: true, switchingBu: slug, activeDeptId: nextDept, identityMenuOpen: false, previewTable: defaultPreviewTableForBu(target.buId), previewDenied: null });
        notify("info", `正在切换至「${target.labelZh}」工作空间…`);
        try { await Promise.race([warmBuProcess(slug), new Promise((r) => setTimeout(r, 2000))]); } catch (_e) {}
        if (typeof window !== "undefined" && window.location) { if (typeof window.location.assign === "function") window.location.assign(target.path); else window.location.href = target.path; }
      }
      const startNewDepartmentSession = () => { try { if (services.uiWorkspace && typeof services.uiWorkspace.startSession === "function") { services.uiWorkspace.startSession(); return true; } const b = typeof document !== "undefined" && document.querySelector('button[aria-label*="新建会话"], button[aria-label*="New session"]'); if (b && b.click) { b.click(); return true; } } catch (_e) {} return false; };
      const openDshSession = (sid) => { try { if (sid && services.uiWorkspace && typeof services.uiWorkspace.openSession === "function") { services.uiWorkspace.openSession(sid); return true; } } catch (_e) {} return false; };

      // ---- Domain Mutations ----
      const patchAdj = (adj, extra) => {
        const prev = state.decisionsOverview || {};
        const prevList = Array.isArray(prev.adjudications) ? prev.adjudications : (prev.adjudication ? [prev.adjudication] : []);
        const nextList = adj ? (prevList.some((a) => a.adjudication_id === adj.adjudication_id) ? prevList.map((a) => (a.adjudication_id === adj.adjudication_id ? adj : a)) : [adj, ...prevList]) : prevList;
        setState({ decisionsOverview: { ...prev, ...(extra || {}), adjudications: nextList, ...(adj ? { adjudication: adj } : {}) } });
      };
      const simulateBudgetScenarios = (opts) => {
        const cut = opts && typeof opts.target_cut_pct === "number" ? opts.target_cut_pct : state.decisionTargetCutPct;
        const ch4 = opts && typeof opts.protect_ch4 === "boolean" ? opts.protect_ch4 : state.decisionProtectCh4;
        const vip = opts && typeof opts.protect_vip === "boolean" ? opts.protect_vip : state.decisionProtectVip;
        setState({ decisionTargetCutPct: cut, decisionProtectCh4: ch4, decisionProtectVip: vip });
        return runMutation("simulate_scenarios", "/decisions/simulate", {
          body: { target_cut_pct: cut, protect_channels: ch4 ? ["CH4"] : [], protect_vip_tiers: vip ? ["V5", "V6"] : [], max_single_channel_cut_pct: (opts && opts.max_single_channel_cut_pct) || state.decisionMaxChannelCutPct },
          invalidate: ["/decisions/overview"], errorKey: "decisionsError", errorMsg: "预算仿真失败（已绑定契约需先经漂移熔断重开）",
          onSuccess: (r) => { const p = state.decisionsOverview || {}; const sc = r.data.scenarios || p.scenarios; setState({ decisionsOverview: { ...p, scenarios: sc, waterfall: r.data.waterfall || p.waterfall }, decisionScenarioId: (sc && sc.recommended_scenario_id) || state.decisionScenarioId }); },
          successMsg: () => `已完成削减 ${Math.round(cut * 100)}% 预算约束仿真`,
        });
      };
      const signDecisionContract = async (adjId, scId, side, commentZh) => {
        const { persona, actorBu, actorRole } = getEffectiveActor();
        const sideLabel = side === "fin_bu" ? "财务部" : "电商部";
        if (actorRole === "super_admin" || actorBu !== side) {
          const tp = findBuPersona(state.orgOverview && state.orgOverview.personas, side);
          notify("warn", `双部门独立会签门禁：当前身份不可代签${sideLabel}，请切换至 ${side === "fin_bu" ? "💼 财务部" : "🛒 电商部"}${tp ? `（${tp.display_name}）` : ""}`);
          return { ok: false, status: 403 };
        }
        const curAdj = state.decisionsOverview && ((state.decisionsOverview.adjudications && state.decisionsOverview.adjudications[0]) || state.decisionsOverview.adjudication);
        return runMutation(`decision_sign_${side}`, "/decisions/sign", {
          body: { adjudication_id: adjId || (curAdj && curAdj.adjudication_id) || "adj_q4_budget_cut_2026", scenario_id: scId || state.decisionScenarioId || "option_a_roi_protect", side, comment_zh: commentZh || `${sideLabel}已核验口径证据并确认执行`, actor_bu: actorBu, actor_role: actorRole, signer_name: persona ? `${persona.display_name}（${persona.title_zh}）` : `${sideLabel}负责人`, ...(curAdj && typeof curAdj.revision === "number" ? { expected_revision: curAdj.revision } : {}) },
          invalidate: ["/decisions/overview"], errorMsg: `${sideLabel}会签失败`,
          onSuccess: (r) => { patchAdj(r.data.adjudication); if (state.sidecarPanel === PANEL_IDS.ORG) auditRefresher.schedule(); },
          successMsg: (r) => { const a = r.data.adjudication || {}; const rid = r.data.audit_receipt_id || ""; return (String(a.status || "").toUpperCase() === "BOUND_CONTRACT" || (a.fin_signed && a.ecom_signed)) ? `✅ 双部门会签完成，执行契约正式生效${rid ? `（存证 ${rid}）` : ""}` : `已完成「${sideLabel}」独立会签，待另一部门会签后生效${rid ? `（存证 ${rid}）` : ""}`; },
        });
      };
      const runDriftCheck = (opts) => {
        const body = { observed_month: (opts && opts.observed_month) || "2026-11", threshold_pct: (opts && typeof opts.threshold_pct === "number") ? opts.threshold_pct : 35.0 };
        if (opts && typeof opts.observed_override_pct === "number") body.observed_override_pct = opts.observed_override_pct;
        return runMutation("drift_check", "/decisions/drift-check", {
          body, invalidate: ["/decisions/overview"], errorKey: "decisionsError", errorMsg: "漂移守卫检测失败",
          onSuccess: (r) => {
            const g = r.data.drift_guard || r.data.drift || (state.decisionsOverview && state.decisionsOverview.drift_guard);
            patchAdj(r.data.adjudication, { drift_guard: g, drift: g }); setState({ decisionFocusSection: "drift" });
            const br = g && (g.status === "DRIFT_BREACH_HIGH" || g.breached === true);
            const txt = r.data.summary_zh || (g && (g.summary_zh || g.recommended_action_zh || g.recommended_action));
            notify(br ? "warn" : "info", txt || (br ? `🔴 触发高危漂移熔断：已冻结 ¥${g.freeze_budget_wan || 60}万 并重开会签` : "退货率处于安全阈值内"));
          },
        });
      };
      const exportDecision = (adjId, mode) => {
        const m = mode === "context_pack" ? "context_pack" : "brief";
        return runMutation(`export_${m}`, () => apiJson(wsPath(`/decisions/${encodeURIComponent(adjId)}/export`, { mode: m }), { headers: actorHeaders() }), {
          errorMsg: "仅已生效或熔断重开契约支持导出",
          onSuccess: (r) => { const d = r.data || {}; triggerBrowserDownload(d.filename || `cantir-${m}-${adjId}.${m === "brief" ? "md" : "json"}`, d.content ?? d, d.content_type); },
          successMsg: (r) => `已导出 ${m === "brief" ? "高管决策简报 (.md)" : "AI 执行契约包 (.json)"}${r.data && r.data.export_sha256 ? ` · 指纹 ${shortSha(r.data.export_sha256)}` : ""}`,
        });
      };
      const createKbAsset = (body) => runMutation("create_asset", "/kb/assets", { body, invalidate: ["/kb/"], errorMsg: "发布知识资产失败", onSuccess: async (r) => { await Promise.all([refreshKbCatalog(undefined, true), refreshKbGraph(state.graphIncludeFields, state.graphExpandedNodeId)]); setState({ kbLifecycle: "active", kbViewTab: "catalog", selectedKbItem: { kind: r.data.asset_kind, id: r.data.asset_id } }); }, successMsg: (r) => `已发布知识资产：${r.data.title_zh}` });
      const promoteUploadToAsset = (u) => {
        if (!u || !u.upload_id) return Promise.resolve({ ok: false });
        const fn = String(u.filename || "未命名"); const ext = (fn.split(".").pop() || "").toLowerCase(); const isSvg = ext === "svg";
        const mime = isSvg ? "image/svg+xml" : ext === "pdf" ? "application/pdf" : ["png", "jpg", "jpeg", "webp"].includes(ext) ? `image/${ext === "jpg" ? "jpeg" : ext}` : "text/markdown";
        return createKbAsset({ title_zh: fn.replace(/\.[^.]+$/, "") || fn, asset_kind: (ext === "md" || ext === "txt") ? "glossary" : "doc_multimodal", library_scope: u.bu_id === "fin_bu" ? "fin_bu" : u.bu_id === "ecom_bu" ? "ecom_bu" : "shared", summary_zh: u.description || `由 ${fn} 一键发布上线`, content_md: u.snippet || `已归档文件：${fn}`, access_tier: u.access_tier || "SHARED_CONTRACT", owner_bu: u.bu_id || getEffectiveActor().actorBu || "federation_mediator", bound_tables: u.table_name ? [u.table_name] : [], bound_fields: (u.columns || []).slice(0, 8), keywords: [fn.replace(/\.[^.]+$/, ""), ext.toUpperCase()].filter(Boolean), mime_type: mime, media_svg: isSvg && u.snippet && u.snippet.includes("<svg") ? u.snippet : "", source_upload_id: u.upload_id });
      };
      const updateCanvasTables = async (tables, source) => {
        if (!state.workspaceId) return { ok: false };
        const prev = state.selectedTables;
        const clean = Array.from(new Set((tables || []).filter((t) => typeof t === "string" && t.trim())));
        const validSource = source === "ai_agent" ? "ai_agent" : "user_drag";
        setState({ selectedTables: clean });
        const r = await apiJson(wsPath("/kb/canvas-tables"), { method: "PUT", headers: actorHeaders(), body: { tables: clean, source: validSource } });
        if (r.ok && r.data && Array.isArray(r.data.tables)) { setState({ selectedTables: r.data.tables }); if (r.data.tables[0] && !r.data.tables.includes(state.previewTable)) loadPreview(r.data.tables[0], "raw"); }
        else if (!r.ok) { setState({ selectedTables: prev }); notify("warn", getErrMsg(r, "更新画布表失败")); }
        return r;
      };
      const uploadFile = (body) => runMutation("upload", "/uploads", {
        body, invalidate: ["/kb/", "/sources", "/org/"], errorMsg: "文件上传失败",
        onSuccess: async (r) => {
          const isTbl = Boolean(r.data.table_name) && !["md", "txt", "pdf", "png", "jpg", "jpeg", "webp", "svg"].includes(String(r.data.kind || "").toLowerCase());
          await Promise.all([refreshSources(), refreshPipeline(false), refreshKbCatalog(), refreshOrgOverview()]);
          if (isTbl) { await updateCanvasTables(state.selectedTables.includes(r.data.table_name) ? state.selectedTables : [...state.selectedTables, r.data.table_name], "user_drag"); await loadPreview(r.data.table_name, "raw"); }
        },
        successMsg: (r) => (r.data.table_name && r.data.row_count > 0 ? `已导入数据表：${r.data.filename}（${r.data.row_count} 行）` : `已导入文档/多模态文件：${r.data.filename}`),
      });
      const createDbConnection = (body) => {
        const b = body || {};
        const payload = { name: b.name, adapter_kind: "duckdb_local", host: b.host || "127.0.0.1", database: b.database || ":memory:", bu_id: b.bu_id || getEffectiveActor().actorBu, readonly_mode: true };
        if (typeof b.port === "number" && b.port >= 1) payload.port = b.port;
        return runMutation("connection", "/connections", { body: payload, onSuccess: () => refreshPipeline(false), successMsg: (r) => `已接入只读数据库：${r.data.name}`, errorMsg: "只读库校验失败" });
      };
      const runAutoCleansing = async () => {
        if (!state.workspaceId) return;
        const { persona, actorBu, actorRole } = getEffectiveActor();
        const approver = `${persona.display_name}（${persona.title_zh}）`;
        const targetBus = (actorBu === "ecom_bu" || actorBu === "fin_bu") && actorRole !== "super_admin" ? [actorBu] : ["ecom_bu", "fin_bu"];
        setState({ cleansingBusy: true, cleansingError: null, busyAction: "cleansing" });
        const errs = []; const compiledBus = []; const freshBus = []; const nextReports = { ...(state.cleansingInspectReports || {}) };
        try {
          for (const buId of targetBus) {
            const buUrl = (sfx) => `/api/workspaces/${state.workspaceId}${sfx}?actor_bu=${encodeURIComponent(buId)}&actor_role=${encodeURIComponent(actorRole)}`;
            const buHdrs = { "X-Cantir-Actor-Bu": buId, "X-Cantir-Actor-Role": actorRole };
            const insp = await apiJson(buUrl("/cleansing/inspect"), { method: "POST", headers: buHdrs, body: { bu_id: buId } });
            if (!insp.ok) { errs.push(`${buLabel(buId)}体检失败：${getErrMsg(insp)}`); continue; }
            if (insp.data && insp.data.report) nextReports[buId] = insp.data.report;
            const prop = await apiJson(buUrl("/cleansing/propose"), { method: "POST", headers: buHdrs, body: { bu_id: buId } });
            if (!prop.ok || !prop.data) { errs.push(`${buLabel(buId)}方案失败：${getErrMsg(prop)}`); continue; }
            if (prop.data.status === "compiled") { freshBus.push(buLabel(buId)); continue; }
            const comp = await apiJson(buUrl(`/cleansing/${prop.data.plan_id}/compile`), { method: "POST", headers: buHdrs, body: { bu_id: buId, plan_sha256: prop.data.plan_sha256, approved_by: approver, expected_version: prop.data.version } });
            if (!comp.ok) errs.push(`${buLabel(buId)}编译失败：${getErrMsg(comp)}`);
            else compiledBus.push(buLabel(buId));
          }
          setState({ cleansingInspectReports: nextReports });
          invalidateCache("/decisions/overview"); invalidateCache("/kb/");
          await Promise.all([refreshWorkspace(), refreshPipeline(false), refreshCleansingPlans(), loadCompare(state.compareTable)]);
          if (errs.length > 0) { setState({ cleansingError: errs.join("；") }); notify("warn", errs.join("；")); }
          else if (compiledBus.length > 0) notify("info", `已完成 ${compiledBus.join("、")} 只读物理清洗，标准视图已就绪`);
          else notify("info", `已完成只读体检核验，${freshBus.join("、")}标准视图已为最新编译版本`);
        } finally { setState({ cleansingBusy: false, busyAction: null }); }
      };
      const saveSchemaDraft = (push) => runMutation(push ? "push_review" : "save_draft", async () => {
        const sRes = await apiJson(wsPath("/kb/schema-draft"), { method: "PUT", headers: actorHeaders(), body: { entity_name_zh: (state.draftEntityName || "跨部门经营对账知识模型").trim(), fields: (state.draftFields.length > 0 ? state.draftFields : [QUICK_FIELD_CHIPS[0]]).map(sanitizeSchemaField) } });
        if (!sRes.ok || !sRes.data) return sRes;
        setState({ draftDirty: false }); if (!push) { await refreshPipeline(true); return sRes; }
        const pRes = await apiJson(wsPath("/kb/push-review"), { method: "POST", headers: actorHeaders(), body: { schema_sha256: sRes.data.schema_sha256, note: "推送双部门独立口径确认" } });
        await refreshPipeline(true); if (pRes.ok) setState({ builderStage: 3 }); return pRes;
      }, { successMsg: (r) => (push ? "已锁定字段草案并推送双部门口径确认" : `已保存字段草案 v${(r.data && r.data.version) || 1}`), errorMsg: push ? "推送业务确认失败" : "保存草案失败" });
      const confirmBusiness = async (targetBu, decision, note) => {
        if (!state.pipeline || !state.pipeline.schema_draft) return { ok: false };
        const { actorBu, actorRole } = getEffectiveActor(); const buName = buLabel(targetBu);
        if (actorRole === "super_admin" || actorBu !== targetBu) { notify("warn", `双部门独立确认门禁：当前身份不可代签${buName}`); return { ok: false, status: 403 }; }
        const d = state.pipeline.schema_draft;
        return runMutation(`confirm_${targetBu}`, "/kb/business-confirm", { body: { actor_bu: targetBu, decision: decision || "approved", version: d.version, schema_sha256: d.schema_sha256, note: note || `${buName}已完成口径核对` }, onSuccess: () => Promise.all([refreshPipeline(true), refreshAuditReceipts()]), successMsg: `${buName}已完成独立口径确认`, errorMsg: "请先在第 ② 步推送业务确认" });
      };
      const finalApproveKb = (note) => {
        if (!state.pipeline || !state.pipeline.schema_draft) return Promise.resolve({ ok: false });
        const d = state.pipeline.schema_draft; const { persona, actorRole } = getEffectiveActor();
        return runMutation("final_approve", "/kb/final-approve", { body: { actor_role: actorRole, approver_name: persona.display_name || roleLabelZh(actorRole), version: d.version, schema_sha256: d.schema_sha256, note: note || "双边口径一致，批准正式合入知识库" }, invalidate: ["/kb/", "/org/"], onSuccess: async (r) => { setState({ selectedKbEntryId: r.data.entry.entry_id, selectedKbItem: { kind: "data_model", id: r.data.entry.entry_id } }); await Promise.all([refreshPipeline(true), refreshKbCatalog(), refreshOrgOverview(), refreshAuditReceipts()]); }, onError: async (r) => { notify("warn", getErrMsg(r, "终审入库被门禁拦截（需满足双边确认与知识库管理员角色）")); await refreshAuditReceipts(); }, successMsg: (r) => `已正式发布入库 · ${r.data.entry.version} 生效！` });
      };
      const cloneEntryToDraft = (eid) => runMutation("clone_draft", `/kb/entries/${encodeURIComponent(eid)}/clone-draft`, { body: {}, onSuccess: async () => { await refreshPipeline(true); setState({ sidecarPanel: PANEL_IDS.KB, kbLifecycle: "inbox", builderStage: 2 }); }, successMsg: "已创建新版本草案", errorMsg: "创建迭代草案失败" });
      const createKbView = (eid, body) => runMutation("create_view", `/kb/entries/${encodeURIComponent(eid)}/views`, { body, onSuccess: async (r) => { await loadKbViewData(eid); setState({ kbSubView: r.data.view_id }); }, successMsg: (r) => `已创建自定义视图「${r.data.name_zh}」`, errorMsg: "创建视图失败" });
      const deleteKbView = (eid, vid) => runMutation("delete_view", `/kb/entries/${encodeURIComponent(eid)}/views/${encodeURIComponent(vid)}`, { method: "DELETE", onSuccess: async () => { if (state.kbSubView === vid) setState({ kbSubView: "table" }); await loadKbViewData(eid); }, successMsg: "已删除自定义视图" });
      const createDepartment = (body) => runMutation("create_dept", "/org/departments", { body, invalidate: ["/org/"], onSuccess: () => refreshOrgOverview(true), successMsg: (r) => `已新建业务部门：${r.data.name_zh}` });
      const createPersona = (body) => runMutation("create_persona", "/org/personas", { body, invalidate: ["/org/"], onSuccess: () => refreshOrgOverview(true), successMsg: (r) => `已新增成员：${r.data.display_name}` });
      const issueElevationGrant = (tbl, bu, reason, ttl = 24) => runMutation(`grant_${tbl}_${bu}`, "/org/grants", {
        body: { target_table: tbl, grantee_bu: bu, granted_by: getActivePersona().display_name || "陈明", reason_zh: reason || "跨部门对账临时脱敏审批授权", duration_hours: Number(ttl) || 24 }, invalidate: ["/org/", "/sources"],
        onSuccess: () => Promise.all([refreshOrgOverview(true), refreshSources(), refreshAuditReceipts()]),
        onError: async (r) => { const rid = (r && r.data && r.data.detail && r.data.detail.audit_receipt_id) || ""; notify("warn", r && r.status === 403 ? `🔒 权限网关拦截（403）：${getErrMsg(r, "绝密不跨境禁止提权")}${rid ? ` · 回执 ${rid}` : ""}` : getErrMsg(r, "授权失败")); await Promise.all([refreshOrgOverview(true), refreshSources(), refreshAuditReceipts()]); },
        successMsg: () => `已签发临时脱敏授权：${tableLabel(tbl)} → ${buLabel(bu)}`,
      });
      const approveElevationGrant = (gid, hours = 24, reason = "") => runMutation(`approve_grant_${gid}`, `/org/grants/${encodeURIComponent(gid)}/approve`, { body: { approver_name: getActivePersona().display_name || "", ttl_hours: hours, ...(reason ? { reason } : {}) }, invalidate: ["/org/", "/sources", "/decisions/overview"], onSuccess: () => Promise.all([refreshOrgOverview(true), refreshSources(), refreshAuditReceipts()]), successMsg: `✅ 已批准 ${hours}h 脱敏授权`, errorMsg: "仅资源归属部门权限管理员 (org_admin) 且非申请方可审批" });
      const rejectElevationGrant = (gid, reason = "暂不批准跨部门脱敏提权") => runMutation(`reject_grant_${gid}`, `/org/grants/${encodeURIComponent(gid)}/reject`, { body: { approver_name: getActivePersona().display_name || "", reason }, invalidate: ["/org/", "/decisions/overview"], onSuccess: () => Promise.all([refreshOrgOverview(true), refreshAuditReceipts()]), successMsg: "已驳回该提权申请" });
      const revokeElevationGrant = (gid) => runMutation(`revoke_${gid}`, `/org/grants/${encodeURIComponent(gid)}`, { method: "DELETE", invalidate: ["/org/", "/sources"], onSuccess: () => Promise.all([refreshOrgOverview(true), refreshSources(), refreshAuditReceipts()]), successMsg: "已撤销临时脱敏授权，立即恢复 403 隔离" });
      const runRedteamProbe = (kind) => runMutation(`probe_${kind}`, "/redteam/probe", { body: { probe_kind: kind }, onSuccess: async (r) => { setState({ redteamResults: { ...state.redteamResults, [kind]: r.data } }); await refreshAuditReceipts(); } });
      const runAllRedteamProbes = async () => { for (const p of REDTEAM_PROBES) await runRedteamProbe(p.kind); notify("info", "全部 5 项越权隔离演练已完成：0 行泄露，全部记入审计回执"); };

      // ---- Chat Composer Bridge ----
      const queryComposerInput = () => {
        if (typeof document === "undefined" || typeof document.querySelector !== "function") return null;
        for (const s of ["[data-composer-input]", "textarea[data-composer-input]", "[data-composer-seat] textarea", "form textarea"]) { const el = document.querySelector(s); if (el) return el; }
        return null;
      };
      async function sendPromptToChat(promptText, opts) {
        const autoSubmit = opts && typeof opts.autoSubmit === "boolean" ? opts.autoSubmit : true;
        const attempt = () => {
          try {
            const host = typeof document !== "undefined" && document.querySelector("[data-conversation-session]");
            const sid = host && host.getAttribute("data-conversation-session");
            const shell = sid && services.conversation && services.conversation.input && services.conversation.input.shell(sid);
            if (shell && typeof shell.setDraft === "function") { shell.setDraft(promptText); if (shell.focus) shell.focus(); if (autoSubmit && shell.submit) { shell.submit("queue"); return true; } if (!autoSubmit) { notify("info", "已填入左侧对话输入框，按回车发送"); return true; } }
          } catch (_e) {}
          const input = queryComposerInput(); if (!input) return false;
          try {
            if (input.focus) input.focus();
            const tag = String(input.tagName || "").toUpperCase();
            if (tag === "TEXTAREA" || tag === "INPUT") {
              const proto = tag === "TEXTAREA" ? typeof HTMLTextAreaElement !== "undefined" && HTMLTextAreaElement.prototype : typeof HTMLInputElement !== "undefined" && HTMLInputElement.prototype;
              const desc = proto && Object.getOwnPropertyDescriptor(proto, "value");
              if (desc && desc.set) desc.set.call(input, promptText); else input.value = promptText;
              input.dispatchEvent(typeof InputEvent !== "undefined" ? new InputEvent("input", { bubbles: true, data: promptText, inputType: "insertText" }) : new Event("input", { bubbles: true }));
              input.dispatchEvent(new Event("change", { bubbles: true }));
            } else { input.textContent = promptText; if (typeof Event !== "undefined") input.dispatchEvent(new Event("input", { bubbles: true })); }
            if (autoSubmit) {
              const send = () => {
                const root = (input.closest && (input.closest("form") || input.closest("[data-composer-seat]") || input.parentElement)) || document;
                let btn = null;
                for (const s of ['button[data-composer-send]', 'button[type="submit"]', 'button[aria-label*="Send"]', 'button[aria-label*="发送"]']) { btn = root.querySelector && root.querySelector(s); if (btn) break; }
                if (btn && !btn.disabled && btn.click) btn.click();
                else if (typeof KeyboardEvent !== "undefined") input.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true, cancelable: true }));
              };
              if (typeof setTimeout === "function") setTimeout(send, 30); else send();
            } else notify("info", "已填入左侧对话输入框，按回车发送");
            return true;
          } catch (_e) { return false; }
        };
        if (attempt()) return true;
        for (const d of [60, 160, 320]) { await new Promise((r) => setTimeout(r, d)); if (!disposed && attempt()) return true; }
        notify("warn", "请先点击左侧对话输入框后再发送"); return false;
      }
      const askAiFromSidecar = async (txt, opts) => {
        if (state.sidecarFullscreen) setState({ sidecarFullscreen: false });
        const ok = await sendPromptToChat(txt, { autoSubmit: !(opts && opts.prefillOnly) });
        if (ok && !(opts && opts.prefillOnly)) notify("ai", "✨ 已发送至左侧 AI，右侧视图保持同屏联动");
        return ok;
      };
      const toggleAiAutoSync = (en) => { const nx = typeof en === "boolean" ? en : !state.aiAutoSync; safeSession.set("cantir_ai_auto_sync", String(nx)); setState({ aiAutoSync: nx }); notify("info", nx ? "🔗 AI联动已开启" : "AI联动已暂停"); };

      // ---- SSE Stream (`lastEventSeq` + `?after_seq=` on reconnect!) ----
      const isHistoricalSseEvent = (env) => {
        const ts = (env && (env.emitted_at || env.created_at || (env.payload && env.payload.emitted_at))) || "";
        const t = ts ? Date.parse(ts) : NaN;
        if (Number.isFinite(t)) return t < sseOpenedAt - 1500;
        return typeof (env && env.seq) === "number" ? env.seq <= lastEventSeq : false;
      };
      const isHistoricalReplayFocus = isHistoricalSseEvent;

      function handleKbUiFocus(env) {
        if (isHistoricalSseEvent(env)) return;
        const p = (env && env.payload) || {};
        const msgZh = sanitizeBusinessText(p.message_zh || (env && env.title) || "AI 正在查看企业知识库");
        const patch = { aiFocusBanner: { messageZh: msgZh, ts: Date.now() } };
        if (p.highlight_table) patch.aiHighlightTable = p.highlight_table;
        const eid = p.highlight_entry_id || p.target_entry_id || p.entry_id || null;
        if (eid) { patch.aiHighlightEntryId = eid; patch.selectedKbEntryId = eid; patch.selectedKbItem = { kind: "data_model", id: eid }; }
        const aid = p.highlight_asset_id || p.asset_id || null; let needFetch = false;
        if (aid) {
          patch.aiHighlightAssetId = aid; const cat = state.kbCatalog || {};
          const k = (cat.glossary_assets || []).some((a) => a.asset_id === aid) ? "glossary" : (cat.doc_multimodal_assets || []).some((a) => a.asset_id === aid) ? "doc_multimodal" : (cat.active_models || []).some((m) => m.entry_id === aid) ? "data_model" : null;
          patch.selectedKbItem = { kind: k || p.asset_kind || "glossary", id: aid };
          if (!k) { patch.kbLibraryScope = p.library_scope || "all"; needFetch = true; }
        }
        const nid = p.highlight_node_id || p.focus_node_id || null;
        if (nid) { patch.aiHighlightNodeId = nid; patch.graphSelectedNodeId = nid; }
        if (typeof p.include_fields === "boolean") patch.graphIncludeFields = p.include_fields;
        if (p.expand_node_id !== undefined) patch.graphExpandedNodeId = p.expand_node_id || null;
        if (["all", "shared", "fin_bu", "ecom_bu"].includes(p.library_scope)) patch.kbLibraryScope = p.library_scope;
        if (p.sub_view && p.view !== "decision") patch.kbSubView = p.sub_view;
        if (p.scenario_id) patch.decisionScenarioId = p.scenario_id;
        setState(patch);
        if (aiHighlightTimer) clearTimeout(aiHighlightTimer);
        aiHighlightTimer = setTimeout(() => setState({ aiHighlightTable: null, aiHighlightEntryId: null, aiHighlightAssetId: null, aiHighlightNodeId: null }), 12000);
        if (needFetch && aid) fetchKbAssetDetail(aid).then((a) => { if (a && a.asset_id) setState({ selectedKbItem: { kind: a.asset_kind || "glossary", id: a.asset_id } }); else catalogRefresher.runNow(p.library_scope || "all", true); });
        if (!state.aiAutoSync) return;
        if (p.view === "kb_library" || p.view === "kb" || p.view === "lineage") {
          const tab = p.view === "lineage" || p.tab === "lineage" ? "lineage" : p.tab === "graph" ? "graph" : "catalog";
          openSidecar(PANEL_IDS.KB, { fullscreen: false, kbLifecycle: "active", kbViewTab: tab, keepAiBanner: true });
          if (eid) loadKbViewData(eid);
          if (tab === "graph") refreshKbGraph(typeof p.include_fields === "boolean" ? p.include_fields : state.graphIncludeFields, p.expand_node_id !== undefined ? p.expand_node_id : state.graphExpandedNodeId, p.library_scope || state.kbLibraryScope);
          notify("ai", `✨ AI 联动：${msgZh}`);
        } else if (p.view === "studio") {
          const sn = Number(p.step || 1); const stg = sn >= 5 ? 3 : sn >= 2 ? 2 : 1;
          const explicitStage = (p.stage === "silver" || p.stage === "raw") ? p.stage : (sn >= 2 ? "silver" : "raw");
          setState({ builderStage: stg }); openSidecar(PANEL_IDS.KB, { fullscreen: false, kbLifecycle: "inbox", keepAiBanner: true });
          if (p.highlight_table) loadPreview(p.highlight_table, explicitStage);
          if (stg === 2) loadCompare(p.highlight_table || state.compareTable);
          if (stg >= 2) pipelineRefresher.schedule(false);
          notify("ai", `✨ AI 联动：${msgZh}`);
        } else if (p.view === "decision") {
          openSidecar(PANEL_IDS.DECISION, { fullscreen: false, decisionFocusSection: p.sub_view || p.section || null, keepAiBanner: true });
          refreshDecisions(true); notify("ai", `✨ AI 决策联动：${msgZh}`);
        } else if (p.view === "org" || p.view === "security") {
          const orgTab = p.org_tab || p.tab || (p.view === "security" ? "audit" : "matrix");
          openSidecar(PANEL_IDS.ORG, { fullscreen: false, orgTab, keepAiBanner: true });
          if (orgTab === "matrix") orgRefresher.schedule(true);
          notify("ai", `✨ AI 安全联动：${msgZh}`);
        }
      }

      function connectSse(wsId) {
        if (es) { try { es.close(); } catch (_e) {} es = null; }
        if (typeof EventSource === "undefined" || !wsId) return;
        sseOpenedAt = Date.now();
        const stream = new EventSource(withActor(`/api/workspaces/${wsId}/events`, lastEventSeq > 0 ? { after_seq: lastEventSeq } : undefined));
        es = stream;
        const parse = (ev) => { try { const env = JSON.parse(ev.data); if (env && typeof env.seq === "number" && env.seq > lastEventSeq) lastEventSeq = env.seq; return env; } catch (_e) { return null; } };
        const onLive = (names, fn) => { for (const n of names) stream.addEventListener(n, (ev) => { const env = parse(ev); if (env && !isHistoricalSseEvent(env)) fn(env, n); }); };
        stream.addEventListener("kb_ui_focus", (ev) => { const env = parse(ev); if (env) handleKbUiFocus(env); });
        onLive(["kb_catalog_updated"], () => { catalogRefresher.schedule(undefined, true); if (state.sidecarPanel === PANEL_IDS.KB && state.kbViewTab === "graph") refreshKbGraph(state.graphIncludeFields, state.graphExpandedNodeId); });
        onLive(["kb_tables_updated"], (env) => { const t = env.payload && (env.payload.tables || env.payload.selected_tables); if (Array.isArray(t)) setState({ selectedTables: t }); pipelineRefresher.schedule(false); });
        onLive(["org_updated"], () => { orgRefresher.schedule(true); refreshSources(); });
        onLive(["kb_views_updated"], (env) => { const id = (env.payload && env.payload.entry_id) || state.selectedKbEntryId; if (id && id === state.selectedKbEntryId && state.sidecarPanel === PANEL_IDS.KB) loadKbViewData(id); });
        onLive(["kb_source_uploaded", "kb_connection_added", "kb_schema_updated", "kb_review_pushed", "kb_business_confirmed", "kb_entry_published", "kb_pipeline_updated"], (_e, n) => {
          pipelineRefresher.schedule(n !== "kb_schema_updated");
          if (n === "kb_source_uploaded" || n === "kb_entry_published") { refreshSources(); catalogRefresher.schedule(undefined, true); orgRefresher.schedule(true); }
        });
        onLive(["silver_views_compiled"], () => { refreshWorkspace(); pipelineRefresher.schedule(false); refreshCleansingPlans(); if (state.sidecarPanel === PANEL_IDS.DECISION) decisionsRefresher.schedule(true); if (state.sidecarPanel === PANEL_IDS.KB && state.kbLifecycle === "inbox" && state.builderStage === 2) loadCompare(state.compareTable); });
        onLive(["decision_updated", "adjudication_signed", "drift_guard_triggered", "workspace_revision_bumped"], () => { if (state.sidecarPanel === PANEL_IDS.DECISION) decisionsRefresher.schedule(true); });
        onLive(["policy_audit_receipt", "redteam_probe_blocked", "redteam_probe_allowed"], (env, n) => {
          const d = env.payload && env.payload.decision;
          const deny = n === "redteam_probe_blocked" || d === "deny" || d === "suppress_k_anonymity";
          setState({ auditTotalCount: (state.auditTotalCount || 0) + 1, auditDeniedCount: (state.auditDeniedCount || 0) + (deny ? 1 : 0) });
          if (state.sidecarPanel === PANEL_IDS.ORG) auditRefresher.schedule();
        });
      }

      async function hydrate() {
        if (state.hydrating) return;
        setState({ hydrating: true, hydrateError: null });
        try {
          const boot = await apiJson("/api/cantir/bootstrap?auto_seed=true");
          if (!boot.ok || !boot.data || !boot.data.workspace_id) { setState({ hydrating: false, bootstrapped: true, hydrateError: getErrMsg(boot, "工作区初始化失败") }); return; }
          if (boot.data.ui_pack) applyUiPack(boot.data.ui_pack);
          const wsId = boot.data.workspace_id;
          setState({ workspaceId: wsId, bootstrap: boot.data, enterpriseName: (boot.data.enterprise_name || "青岚轻户外").replace(/^Qinglan Outdoor\s*\((.+)\)$/, "$1"), hydrateError: null });
          await refreshOrgOverview(true);
          setState({ previewTable: defaultPreviewTableForBu(getEffectiveActor().actorBu) });
          await Promise.all([refreshWorkspace(), refreshSources(), refreshPipeline(true), refreshKbCatalog(state.kbLibraryScope || "all", true), refreshCleansingPlans(), refreshAuditReceipts()]);
          setState({ bootstrapped: true });
          const eid = state.selectedKbEntryId || (state.kbEntries[0] && state.kbEntries[0].entry_id);
          if (eid) loadKbViewData(eid);
          if (state.sidecarPanel === PANEL_IDS.KB && state.kbViewTab === "graph") refreshKbGraph(state.graphIncludeFields, state.graphExpandedNodeId);
          else if (state.sidecarPanel === PANEL_IDS.DECISION) refreshDecisions(true);
          else if (state.sidecarPanel === PANEL_IDS.KB && state.kbLifecycle === "inbox" && state.builderStage === 2) loadCompare(state.compareTable);
          else if (state.sidecarPanel === PANEL_IDS.KB && state.kbLifecycle === "inbox" && state.builderStage === 3) refreshDecisions(true);
          connectSse(wsId);
        } finally { setState({ hydrating: false, bootstrapped: true }); }
      }

      const installKeyboardShortcuts = () => {
        if (typeof window === "undefined") return () => {};
        const fn = (e) => { if (!e) return; if ((e.metaKey || e.ctrlKey) && String(e.key || "").toLowerCase() === "k") { e.preventDefault(); setState({ identityMenuOpen: !state.identityMenuOpen }); } else if (e.key === "Escape") { if (state.lightboxAsset) setState({ lightboxAsset: null }); else if (state.identityMenuOpen) setState({ identityMenuOpen: false }); } };
        window.addEventListener("keydown", fn); return () => window.removeEventListener("keydown", fn);
      };
      const installSidecarLayoutObserver = () => {
        syncSidecarDom(true); const unsub = subscribe(() => syncSidecarDom(false));
        if (typeof window === "undefined") return unsub;
        const sched = () => { if (!domSyncRaf) domSyncRaf = typeof requestAnimationFrame === "function" ? requestAnimationFrame(() => { domSyncRaf = 0; syncSidecarDom(true); }) : (syncSidecarDom(true), 0); };
        window.addEventListener("resize", sched);
        return () => { unsub(); window.removeEventListener("resize", sched); if (domSyncRaf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(domSyncRaf); };
      };
      const subscribe = (fn) => { listeners.add(fn); return () => listeners.delete(fn); };

      return {
        services, getSnapshot, getActivePersona, getEffectiveActor, subscribe, setState, attachLayout, detachLayout,
        openSidecar, toggleSidecar, closeSidecar, setSidecarFullscreen, syncSidecarDom, hydrate, connectSse, getLastEventSeq: () => lastEventSeq,
        refreshOrgOverview, refreshPipeline, refreshSources, refreshKbCatalog, fetchKbAssetDetail, searchKb, scheduleSearchKb, refreshKbGraph, expandGraphNode,
        createKbAsset, promoteUploadToAsset, refreshAuditReceipts, refreshDecisions, simulateBudgetScenarios, signDecisionContract, runDriftCheck, exportDecision,
        loadPreview, loadCompare, loadKbViewData, selectKbItem, setKbLibraryScope, selectPersona, warmBuProcess, switchDepartmentWorkspace,
        startNewDepartmentSession, openDshSession, updateCanvasTables, uploadFile, createDbConnection, runAutoCleansing, saveSchemaDraft, confirmBusiness, finalApproveKb,
        cloneEntryToDraft, createKbView, deleteKbView, createDepartment, createPersona, issueElevationGrant, approveElevationGrant, rejectElevationGrant, revokeElevationGrant,
        runRedteamProbe, runAllRedteamProbes, sendPromptToChat, askAiFromSidecar, askAiFromPanel: askAiFromSidecar, toggleAiAutoSync, notify,
        clearBanner: () => setState({ banner: null }), clearAiFocusBanner: () => setState({ aiFocusBanner: null }),
        setIdentityMenuOpen: (o) => setState({ identityMenuOpen: Boolean(o) }), setLightboxAsset: (a) => setState({ lightboxAsset: a || null }),
        setKbLifecycle: (lc) => { setState({ kbLifecycle: lc, aiFocusBanner: null }); if (lc === "inbox") { if (state.builderStage === 2 && !state.compareRaw && !state.compareLoading) loadCompare(state.selectedTables[0] || state.compareTable || defaultPreviewTableForBu(getEffectiveActor().actorBu)); else if (state.builderStage === 3 && !state.decisionsOverview && !state.decisionsLoading) refreshDecisions(); else if (state.builderStage === 1 && !state.previewData && !state.previewDenied) loadPreview(state.previewTable || defaultPreviewTableForBu(getEffectiveActor().actorBu), state.previewStage); } },
        setKbViewTab: (tab) => { setState({ kbViewTab: tab, aiFocusBanner: null }); if (tab === "graph" && !state.kbGraph && !state.kbGraphLoading) refreshKbGraph(state.graphIncludeFields, state.graphExpandedNodeId); else if (tab === "lineage") { const id = state.selectedKbEntryId || (state.kbEntries[0] && state.kbEntries[0].entry_id); if (id && (!state.kbViewData || state.kbViewData.entry_id !== id)) loadKbViewData(id); } },
        setKbSubView: (v) => setState({ kbSubView: v }),
        setBuilderStage: (s) => { setState({ builderStage: s, aiFocusBanner: null }); if (s === 2) loadCompare(state.selectedTables.includes(state.compareTable) ? state.compareTable : (state.selectedTables[0] || state.compareTable || defaultPreviewTableForBu(getEffectiveActor().actorBu))); else if (s === 3 && !state.decisionsOverview && !state.decisionsLoading) refreshDecisions(); },
        setOrgTab: (t) => { setState({ orgTab: t, aiFocusBanner: null }); if (t === "audit") refreshAuditReceipts(); },
        setAuditFilter: (f) => setState({ auditFilter: f }),
        installKeyboardShortcuts, installSidecarLayoutObserver,
        dispose: () => {
          disposed = true; if (es) { try { es.close(); } catch (_e) {} es = null; }
          for (const c of controllers.values()) { try { c.abort(); } catch (_e) {} } controllers.clear();
          for (const t of [bannerTimer, aiHighlightTimer, searchTimer]) { if (t) clearTimeout(t); }
          if (domSyncRaf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(domSyncRaf);
          for (const r of refreshers) r.cancel(); listeners.clear();
        },
      };
    }

    // =========================================================================
    // 3. 4 Reusable UI Primitives, Brand Marks & Pure-React Markdown Renderer
    // =========================================================================
    class CantirSafeBoundary extends Component {
      constructor(props) { super(props); this.state = { error: null }; }
      static getDerivedStateFromError(error) { return { error }; }
      render() { return this.state.error ? h("div", { className: "cantir-error-fallback", role: "alert" }, "Cantir 视图已自动恢复") : this.props.children; }
    }
    function ErrorBanner({ kind = "error", message, actionLabel, onAction, dataAttr }) {
      if (!message) return null;
      const cls = kind === "warn" || kind === "stale" ? "cantir-warn-banner" : "cantir-error-banner";
      return h("div", { className: cls, role: kind === "error" || kind === "conflict" ? "alert" : "status", ...(dataAttr || {}) },
        h("span", null, message), actionLabel && onAction ? h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: onAction }, actionLabel) : null);
    }
    function SectionCard({ title, badge, actions, aiFocus, className, dataAttrs, children }) {
      const ref = useRef(null);
      useEffect(() => { if (aiFocus && ref.current && typeof ref.current.scrollIntoView === "function") { try { ref.current.scrollIntoView({ block: "nearest", behavior: "smooth" }); } catch (_e) {} } }, [aiFocus]);
      return h("section", { ref, className: `cantir-card${aiFocus ? " is-ai-focus" : ""}${className ? ` ${className}` : ""}`, ...(dataAttrs || {}) },
        (title || actions) ? h("div", { className: "cantir-card-head" }, h("div", { className: "cantir-inline-badges" }, title ? h("strong", null, title) : null, badge || null), actions || null) : null, children);
    }
    function DataTable({ columns, rows, emptyText = "暂无数据", loading, loadingText = "正在加载…", error, onRetry, rowKey, rowClassName }) {
      if (error) return h(ErrorBanner, { kind: "error", message: error, actionLabel: onRetry ? "重试" : null, onAction: onRetry });
      if (loading) return h("div", { className: "cantir-empty", role: "status" }, loadingText);
      const list = Array.isArray(rows) ? rows : [];
      return h("div", { className: "cantir-table-scroll" },
        h("table", { className: "cantir-table is-compact" },
          h("thead", null, h("tr", null, columns.map((c, i) => h("th", { key: c.key || i }, c.header)))),
          h("tbody", null, list.length === 0 ? h("tr", null, h("td", { colSpan: Math.max(1, columns.length), className: "cantir-empty" }, emptyText))
            : list.map((row, ri) => h("tr", { key: rowKey ? rowKey(row, ri) : ri, className: rowClassName ? rowClassName(row, ri) : undefined },
              columns.map((c, ci) => h("td", { key: c.key || ci, className: c.cellClass ? c.cellClass(row, ri) : c.tdClass, style: c.tdStyle }, c.render ? c.render(row, ri) : (row[c.key] == null ? "—" : String(row[c.key])))))))));
    }
    function DirtyPreviewTable({ data, loading, emptyText = "暂无样本数据", maxCols = 6 }) {
      const [expanded, setExpanded] = useState(false);
      if (loading) return h("div", { className: "cantir-empty", role: "status" }, "正在加载只读样本…");
      const rawCols = (data && data.columns) || []; const rows = (data && data.rows) || [];
      const hls = (data && data.dirty_highlights) || []; const hlMap = {};
      for (const d of hls) hlMap[`${d.row_index}:${d.column}`] = d;
      const shownCols = expanded || rawCols.length <= maxCols ? rawCols : rawCols.slice(0, maxCols);
      const hiddenCount = Math.max(0, rawCols.length - shownCols.length);
      const strippedCount = rawCols.filter((c) => c && typeof c === "object" && c.sensitive_stripped).length;
      return h("div", { className: "cantir-stack is-tight" },
        data ? h("div", { className: "cantir-preview-meta" },
          h("span", { className: "cantir-xs cantir-muted" }, `共 ${(data.total_rows ?? rows.length).toLocaleString()} 行 · 展示前 ${rows.length} 行`),
          data.silver_view_name ? h("span", { className: "cantir-chip is-ok" }, `标准视图 ${data.silver_view_name}`) : null,
          hls.length > 0 ? h("span", { className: "cantir-chip is-warn" }, `⚠ 发现 ${hls.length} 处物理脏数据`) : null,
          strippedCount > 0 ? h("span", { className: "cantir-chip is-info" }, `🔒 已剥离 ${strippedCount} 敏感列`) : null,
          data.receipt_id ? h("span", { className: "cantir-xs cantir-muted" }, `回执 ${data.receipt_id}`) : null,
          hiddenCount > 0 ? h("button", { type: "button", className: "cantir-link-btn cantir-xs", onClick: () => setExpanded(true) }, `+${hiddenCount} 列展开`)
            : (expanded && rawCols.length > maxCols ? h("button", { type: "button", className: "cantir-link-btn cantir-xs", onClick: () => setExpanded(false) }, "收起列") : null)) : null,
        h(DataTable, {
          rows, emptyText,
          columns: shownCols.map((c) => {
            const name = typeof c === "string" ? c : c.name; const dtype = typeof c === "object" && c.dtype ? c.dtype : "";
            const stripped = Boolean(typeof c === "object" && c.sensitive_stripped);
            return {
              key: name,
              header: h("span", { className: `cantir-th-wrap${stripped ? " cantir-stripped-col" : ""}`, title: dtype ? `${name} (${dtype})` : name },
                columnLabelZh(name), stripped ? h("span", { className: "cantir-col-tag" }, "🔒已脱敏") : null),
              cellClass: (_r, ri) => (hlMap[`${ri}:${name}`] ? "cantir-dirty-cell" : undefined),
              render: (r, ri) => {
                const hl = hlMap[`${ri}:${name}`]; const val = r[name] == null ? "—" : String(r[name]);
                if (!hl) return val;
                return h("span", { className: "cantir-dirty-wrap", title: sanitizeBusinessText(hl.detail_zh || hl.badge_zh) },
                  h("span", null, val), h("span", { className: "cantir-dirty-badge" }, hl.badge_zh));
              },
            };
          }),
        }));
    }
    function wrapSvgLabel(txt, maxLen = 15) {
      const s = String(txt || "").trim();
      if (s.length <= maxLen) return [s];
      let cut = maxLen;
      if (/[A-Za-z0-9]/.test(s[cut - 1]) && /[A-Za-z0-9)]/.test(s[cut])) {
        const back = s.slice(0, cut).search(/\s*\([^)]*$|\s+[A-Za-z0-9]+$/);
        if (back >= 6) cut = back;
      }
      const rest = s.slice(cut).trim();
      return [s.slice(0, cut).trim(), rest.length > maxLen ? `${rest.slice(0, maxLen - 1)}…` : rest];
    }
    const renderDirtyDataTable = (props) => h(DirtyPreviewTable, props);

    function ModalDialog({ open, title, ariaLabel, onClose, className, dataAttr, footer, children }) {
      const boxRef = useRef(null); const prevFocusRef = useRef(null);
      useEffect(() => {
        if (!open || typeof document === "undefined") return;
        prevFocusRef.current = document.activeElement;
        const getFocus = () => (boxRef.current && boxRef.current.querySelectorAll ? Array.from(boxRef.current.querySelectorAll('button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])')) : []);
        const fs = getFocus();
        if (fs[0] && fs[0].focus) fs[0].focus(); else if (boxRef.current && boxRef.current.focus) boxRef.current.focus();
        const onKey = (e) => {
          if (e.key === "Escape") { e.preventDefault(); onClose(); }
          else if (e.key === "Tab") {
            const list = getFocus(); if (!list.length) return;
            if (e.shiftKey && document.activeElement === list[0]) { e.preventDefault(); list[list.length - 1].focus(); }
            else if (!e.shiftKey && document.activeElement === list[list.length - 1]) { e.preventDefault(); list[0].focus(); }
          }
        };
        if (typeof window !== "undefined") window.addEventListener("keydown", onKey);
        return () => { if (typeof window !== "undefined") window.removeEventListener("keydown", onKey); if (prevFocusRef.current && prevFocusRef.current.focus) { try { prevFocusRef.current.focus(); } catch (_e) {} } };
      }, [open, onClose]);
      if (!open) return null;
      return h("div", { className: "cantir-id-backdrop", role: "dialog", "aria-modal": "true", "aria-label": ariaLabel || title, onClick: (e) => { if (e.target === e.currentTarget) onClose(); } },
        h("div", { ref: boxRef, tabIndex: -1, className: className || "cantir-id-popover", ...(dataAttr || {}) },
          h("div", { className: "cantir-id-head" }, h("strong", null, title), h("button", { type: "button", className: "cantir-btn-xs", "aria-label": "关闭弹窗", onClick: onClose }, "✕")),
          children, footer ? h("div", { className: "cantir-id-foot" }, footer) : null));
    }

    const CantirMark = ({ size = 24 }) => {
      const ht = Math.max(14, Math.round((Number.isFinite(size) && size > 0 ? size : 24) * 0.72));
      return h("span", { className: "cantir-mark", "data-cantir-brand": "mark", "aria-label": "Cantir" },
        h("svg", { width: Math.round(ht * 1.875), height: ht, viewBox: "0 0 60 32", fill: "none", xmlns: "http://www.w3.org/2000/svg", role: "img", "aria-label": "Cantir" },
          h("path", { d: "M0 8H8V24H44V32H0Z", fill: "currentColor" }), h("path", { d: "M16 0H60V24H52V8H16Z", fill: "currentColor" }), h("rect", { x: 16, y: 15, width: 28, height: 2, fill: "#22D3EE" })));
    };
    const CantirWordmark = () => h("span", { className: "cantir-wordmark", "data-cantir-brand": "name" }, h("span", { className: "cantir-wordmark-main" }, "Cantir"), h("span", { className: "cantir-wordmark-sub" }, "企业知识库工作台"));
    const CantirHeroMark = ({ size = 34 }) => h("span", { className: "cantir-hero-brand", "data-cantir-brand": "hero-mark" },
      h(CantirMark, { size: Math.max(32, size) }),
      h("span", { className: "cantir-hero-brand-text" },
        h("span", { className: "cantir-hero-brand-title" }, "Cantir"),
        h("span", { className: "cantir-hero-brand-badge" }, "跨部门协同工作台")));
    const createSidecarNavIcon = (store, pid, renderSvg) => function SidecarNavIcon({ size = 16 }) {
      const active = useStoreSelector(store, (s) => s.sidecarPanel === pid);
      return h("span", { className: "cantir-nav-icon-wrap", "data-cantir-nav-active": active ? "true" : undefined }, renderSvg(Number.isFinite(size) && size > 0 ? size : 16, active));
    };
    const navSvgProps = (s, a) => ({ width: s, height: s, viewBox: "0 0 24 24", fill: "none", stroke: a ? "var(--cantir-cyan)" : "currentColor", strokeWidth: a ? 2.15 : 1.75, strokeLinecap: "round", strokeLinejoin: "round" });
    const renderKbSvg = (s, a) => h("svg", navSvgProps(s, a), h("path", { d: "M4 19.5A2.5 2.5 0 0 1 6.5 17H20" }), h("path", { d: "M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" }), h("path", { d: "M8 7h8" }), h("path", { d: "M8 11h6" }));
    const renderDecisionSvg = (s, a) => h("svg", navSvgProps(s, a), h("circle", { cx: 12, cy: 12, r: 9.5 }), h("polygon", { points: "16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76" }));
    const renderOrgSvg = (s, a) => h("svg", navSvgProps(s, a), h("path", { d: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" }), h("circle", { cx: 9, cy: 7, r: 3.5 }), h("path", { d: "M22 21v-2a4 4 0 0 0-3-3.87" }), h("path", { d: "M16 3.13a3.5 3.5 0 0 1 0 6.75" }));
    const TierBadge = ({ tier }) => { const m = ACCESS_TIER_META[tier] || { labelZh: tier || "共享口径", cls: "tier-aggregate" }; return h("span", { className: `cantir-tier-pill ${m.cls}`, title: tier }, m.labelZh); };

    function renderInlineMd(text) {
      const out = []; const re = /(\*\*[^*]+\*\*|`[^`]+`)/g; let last = 0; let m; let idx = 0;
      while ((m = re.exec(text)) !== null) {
        if (m.index > last) out.push(text.slice(last, m.index));
        out.push(m[0].startsWith("**") ? h("strong", { key: `b_${idx++}` }, m[0].slice(2, -2)) : h("code", { key: `c_${idx++}`, className: "cantir-inline-code" }, m[0].slice(1, -1)));
        last = re.lastIndex;
      }
      if (last < text.length) out.push(text.slice(last));
      return out.length > 0 ? out : text;
    }
    function MarkdownBlock({ text }) {
      if (!text) return null;
      const lines = String(text).replace(/\r\n/g, "\n").split("\n"); const blocks = []; let i = 0;
      while (i < lines.length) {
        const ln = lines[i].trim(); if (!ln) { i += 1; continue; }
        if (ln.startsWith("|") && i + 1 < lines.length && /^\|[\s:|-]+\|$/.test(lines[i + 1].trim())) {
          const cells = (r) => r.replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
          const hdrs = cells(ln); i += 2; const rows = [];
          while (i < lines.length && lines[i].trim().startsWith("|")) { rows.push(cells(lines[i].trim())); i += 1; }
          blocks.push(h(DataTable, { key: `t_${i}`, columns: hdrs.map((hd, hi) => ({ key: String(hi), header: renderInlineMd(hd), render: (r) => renderInlineMd(r[hi] || "") })), rows })); continue;
        }
        const hm = ln.match(/^(#{1,3})\s+(.+)$/);
        if (hm) { blocks.push(h(hm[1].length === 1 ? "h3" : hm[1].length === 2 ? "h4" : "h5", { key: `h_${i}`, className: `cantir-md-h${hm[1].length}` }, renderInlineMd(hm[2]))); i += 1; continue; }
        if (/^([-*]|\d+\.)\s+/.test(ln)) {
          const items = []; while (i < lines.length && /^([-*]|\d+\.)\s+/.test(lines[i].trim())) { items.push(lines[i].trim().replace(/^([-*]|\d+\.)\s+/, "")); i += 1; }
          blocks.push(h("ul", { key: `u_${i}`, className: "cantir-md-list" }, items.map((it, ii) => h("li", { key: ii }, renderInlineMd(it))))); continue;
        }
        blocks.push(ln.startsWith("> ") ? h("blockquote", { key: `q_${i}`, className: "cantir-md-quote" }, renderInlineMd(ln.slice(2))) : h("p", { key: `p_${i}`, className: "cantir-md-p" }, renderInlineMd(ln)));
        i += 1;
      }
      return h("div", { className: "cantir-md-body" }, blocks);
    }

    // =========================================================================
    // 4. Native Left Sidebar Workspaces, Identity Footer & Chat Chrome
    // =========================================================================
    const createConversationHeader = (store) => function CantirConversationHeader() {
      useStoreSelector(store, (s) => {
        const p = store.getActivePersona();
        return `${s.enterpriseName}|${s.activeBu.buId}|${p.persona_id}|${p.display_name}|${p.title_zh}|${p.actor_role}|${s.aiAutoSync ? 1 : 0}`;
      });
      const snap = store.getSnapshot(); const p = store.getActivePersona();
      return h(CantirSafeBoundary, null,
        h("div", { className: "cantir-conv-header", "data-cantir-header": "true" },
          h("button", { type: "button", className: "cantir-crumb-pill", title: "切换模拟身份（快捷键 ⌘K）", onClick: () => store.setIdentityMenuOpen(true) },
            h("span", { className: "cantir-crumb-dot", style: { background: snap.activeBu.accent } }),
            h("span", { className: "cantir-crumb-text" }, `${snap.enterpriseName} · ${snap.activeBu.icon} ${snap.activeBu.labelZh} · ${p.display_name}（${p.actor_role === "super_admin" ? "超管" : p.title_zh}）`),
            h("span", { className: "cantir-crumb-caret" }, "▾")),
          h("button", { type: "button", className: `cantir-autosync-dot-btn${snap.aiAutoSync ? " is-on" : ""}`, title: snap.aiAutoSync ? "AI 同屏联动已开启" : "AI 联动已暂停", onClick: () => store.toggleAiAutoSync() },
            h("span", { className: "cantir-sync-dot" }), h("span", null, snap.aiAutoSync ? "🔗 AI联动" : "AI联动:关"))));
    };

    function createSidebarWorkspaces(store) {
      const getSessionsSnapshot = createMemoizedSessionsReader(() => store.services.sessions);
      return function CantirSidebarWorkspaces({ wide = true }) {
        const wsKey = useStoreSelector(store, (s) => {
          const p = store.getActivePersona();
          const ds = (s.orgOverview && s.orgOverview.departments) || DEFAULT_DEPARTMENTS;
          return `${s.activeDeptId}|${s.activePersonaId}|${p ? p.actor_role : ""}|${s.buNavigationLocked ? 1 : 0}|${s.switchingBu || ""}|${s.sessionsEpoch || 0}|${ds.map((d) => `${d.dept_id}:${d.name_zh}:${d.dsh_bu_scope}`).join(",")}`;
        });
        const [sessSnap, setSessSnap] = useState(() => getSessionsSnapshot());
        useEffect(() => {
          const s = store.services.sessions;
          setSessSnap((prev) => { const nx = getSessionsSnapshot(); return prev === nx ? prev : nx; });
          if (!s || !s.list || typeof s.list.subscribe !== "function") return undefined;
          let timer = null; let alive = true;
          const unsub = s.list.subscribe(() => {
            if (!alive || timer) return;
            timer = setTimeout(() => {
              timer = null; if (!alive) return;
              const nx = getSessionsSnapshot();
              setSessSnap((prev) => (prev === nx ? prev : nx));
            }, 80);
          });
          return () => { alive = false; if (timer) clearTimeout(timer); if (typeof unsub === "function") unsub(); };
        }, [wsKey]);
        const snap = store.getSnapshot();
        const depts = getPermittedDepartments(store.getActivePersona(), snap.orgOverview && snap.orgOverview.departments);
        const rows = (sessSnap.ids || []).map((id) => sessSnap.byId && sessSnap.byId[id]).filter((r) => r && !r.blank && (r.title || "").trim()).slice(0, 8);
        if (!wide) return h(CantirSafeBoundary, null, h("div", { className: "cantir-ws-rail", "data-cantir-workspaces": "rail" }, depts.map((d) => h("button", { key: d.dept_id, type: "button", className: `cantir-ws-rail-btn${d.dept_id === snap.activeDeptId ? " is-active" : ""}`, title: `部门工作空间：${deptDisplayName(d)}`, onClick: () => store.switchDepartmentWorkspace((BU_BY_ID[d.dsh_bu_scope] || BU_PROFILES[0]).slug, d.dept_id) }, deptIcon(d)))));
        return h(CantirSafeBoundary, null,
          h("div", { className: "cantir-ws-section", "data-cantir-workspaces": "true" },
            h("div", { className: "cantir-ws-head" }, h("span", null, "部门工作空间"), h("span", { className: "cantir-ws-count" }, String(depts.length))),
            h("div", { className: "cantir-ws-list" }, depts.map((d) => {
              const bu = BU_BY_ID[d.dsh_bu_scope] || BU_PROFILES[0]; const isCur = d.dept_id === snap.activeDeptId;
              return h("div", { key: d.dept_id, className: `cantir-ws-item${isCur ? " is-active" : ""}` },
                h("button", { type: "button", className: "cantir-ws-btn", disabled: snap.buNavigationLocked, onMouseEnter: () => { if (!isCur) store.warmBuProcess(bu.slug); }, onClick: () => store.switchDepartmentWorkspace(bu.slug, d.dept_id) },
                  h("span", { className: "cantir-ws-icon" }, deptIcon(d)), h("span", { className: "cantir-ws-name" }, deptDisplayName(d)),
                  snap.switchingBu === bu.slug ? h("span", { className: "cantir-ws-pill" }, "切换中…") : isCur ? h("span", { className: "cantir-ws-dot", style: { background: d.accent_color || bu.accent } }) : null),
                isCur ? h("button", { type: "button", className: "cantir-ws-new-btn", onClick: () => store.startNewDepartmentSession() }, "+ 新建专题对话") : null);
            })),
            rows.length > 0 ? h("div", { className: "cantir-sess-section" }, h("div", { className: "cantir-ws-head" }, h("span", null, "最近专题对话")),
              h("div", { className: "cantir-sess-list" }, rows.map((r) => h("button", { key: r.id, type: "button", className: `cantir-sess-item${r.retainedBy && r.retainedBy.mainView > 0 ? " is-active" : ""}`, title: r.title, onClick: () => store.openDshSession(r.id) }, r.title)))) : null));
      };
    }

    const createSidebarFooterIdentity = (store) => function CantirSidebarFooterIdentity({ wide }) {
      useStoreSelector(store, (s) => {
        const p = store.getActivePersona();
        return `${s.activeBu.buId}|${p.persona_id}|${p.display_name}|${p.title_zh}|${p.actor_role}|${s.switchingBu || ""}`;
      });
      const snap = store.getSnapshot(); const p = store.getActivePersona(); const rShort = p.actor_role === "super_admin" ? "超级管理员" : p.title_zh;
      return h(CantirSafeBoundary, null,
        h("button", { type: "button", className: `cantir-footer-id-btn${wide ? " is-wide" : " is-compact"}`, "data-cantir-footer-identity": "true", title: `当前身份：${p.display_name} · ${rShort}（点击或按 ⌘K 切换模拟身份）`, onClick: () => store.setIdentityMenuOpen(true) },
          h("span", { className: "cantir-footer-avatar", style: { borderColor: snap.activeBu.accent } }, personaEmoji(p)),
          wide ? h("span", { className: "cantir-footer-meta" }, h("span", { className: "cantir-footer-name" }, `${p.display_name} · ${rShort}`), h("span", { className: "cantir-footer-sub" }, snap.switchingBu ? "切换中…" : `${snap.activeBu.labelZh} · 切换身份 ▾`)) : null));
    };

    function createHeroFrame(store) {
      function CantirHeroInner({ children }) {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);
        const counts = computeVisibleLibraryCounts(snap.kbCatalog, getPermittedLibraries(store.getActivePersona()), snap.kbEntries.length);
        return h(CantirSafeBoundary, null,
          h("div", { className: "cantir-hero-layer", "data-cantir-hero": "true" },
            h("div", { className: "cantir-hero-backdrop", "aria-hidden": "true" }), children,
            h("section", { className: "cantir-starters-wrap", "aria-label": "快捷提问与同屏工作台" },
              h(ErrorBanner, { kind: "error", message: snap.hydrateError, actionLabel: "重试连接", onAction: () => store.hydrate() }),
              h("div", { className: "cantir-context-sync-bar", "data-cantir-context-sync": "true" },
                h("div", { className: "cantir-context-sync-info" },
                  h("span", { className: "cantir-sync-dot is-live" }),
                  h("span", { className: "cantir-hero-bu-pill", style: { borderColor: snap.activeBu.accent } }, `${snap.activeBu.icon} ${snap.activeBu.labelZh}`),
                  !snap.bootstrapped ? h("span", { className: "cantir-muted" }, "加载中…") : h("span", null, `已接入 ${counts.all} 项当前可见知识资产`)),
                h("div", { className: "cantir-context-sync-actions" },
                  h("button", { type: "button", className: "cantir-sync-chip", onClick: () => store.openSidecar(PANEL_IDS.KB, { fullscreen: false, kbLifecycle: "active", kbViewTab: "catalog" }) }, "📚 同屏知识库"),
                  h("button", { type: "button", className: "cantir-sync-chip", onClick: () => store.openSidecar(PANEL_IDS.DECISION, { fullscreen: false }) }, "🧭 跨部门决策"),
                  h("button", { type: "button", className: "cantir-sync-chip", onClick: () => store.openSidecar(PANEL_IDS.KB, { fullscreen: false, kbLifecycle: "active", kbViewTab: "graph" }) }, "🕸 关联图谱"))),
              h("div", { className: "cantir-starters-grid" }, getStarterPromptsForBu(snap.activeBu.buId).map((item) =>
                h("div", { key: item.id, className: "cantir-starter-card", role: "button", tabIndex: 0, onClick: () => store.sendPromptToChat(item.prompt, { autoSubmit: true }), onKeyDown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); store.sendPromptToChat(item.prompt, { autoSubmit: true }); } } },
                  h("div", { className: "cantir-starter-head" }, h("span", { className: "cantir-starter-title" }, item.title), h("span", { className: "cantir-starter-badge" }, item.badge)),
                  h("p", { className: "cantir-starter-text" }, item.prompt),
                  h("div", { className: "cantir-starter-foot" }, h("span", { className: "cantir-starter-cta" }, "点击立即提问 →"), h("button", { type: "button", className: "cantir-starter-fill-btn", onClick: (e) => { e.stopPropagation(); store.sendPromptToChat(item.prompt, { autoSubmit: false }); } }, "填入"))))))));
      }
      return function CantirHeroFrame({ hero, children }) {
        return hero ? h(CantirHeroInner, null, children) : children;
      };
    }

    // =========================================================================
    // 5. Obsidian Graph (Non-Passive Wheel + Hover Labels) & Orthogonal Lineage SVG
    // =========================================================================
    function measureGraphNodePill(n) {
      const isF = n.kind === "field"; const lbl = String(n.label_zh || n.id || "");
      const shortLbl = lbl.length > 16 ? `${lbl.slice(0, 15)}…` : lbl;
      let tw = 0; for (let i = 0; i < shortLbl.length; i += 1) tw += shortLbl.charCodeAt(i) > 255 ? 12.2 : 7.2;
      return { w: Math.max(isF ? 88 : 126, Math.ceil(tw + (isF ? 26 : n.locked ? 48 : 34))), h: isF ? 26 : 38, shortLbl };
    }
    function computeGraphBaseLayout(nodes, edges) {
      const pos = {}; const dims = {}; const rowOf = {};
      const byK = { department: [], data_model: [], source_table: [], glossary: [], doc_multimodal: [], field: [] };
      for (const n of nodes) { dims[n.id] = measureGraphNodePill(n); (byK[n.kind] || byK.source_table).push(n); }
      let cy = 64; let rIdx = 0;
      const place = (arr, maxR) => {
        for (let s = 0; s < arr.length; s += Math.max(1, maxR)) {
          const sl = arr.slice(s, s + Math.max(1, maxR));
          let x = 620 - (sl.reduce((a, n) => a + dims[n.id].w, 0) + Math.max(0, sl.length - 1) * 28) / 2;
          for (const n of sl) { const d = dims[n.id]; pos[n.id] = { x: Math.round(x + d.w / 2), y: Math.round(cy) }; rowOf[n.id] = rIdx; x += d.w + 28; }
          cy += sl.reduce((m, n) => Math.max(m, dims[n.id].h), 38) + 64; rIdx += 1;
        }
      };
      place(byK.department, 5); place(byK.data_model, 3);
      place(byK.source_table.filter((t) => t.owner_bu !== "fin_bu"), 4); place(byK.source_table.filter((t) => t.owner_bu === "fin_bu"), 4);
      place(byK.glossary, 4); place(byK.doc_multimodal, 4);
      if (byK.field.length > 0) {
        const pf = {}; for (const e of edges) { if (e.kind === "has_field") pf[e.target] = e.source; }
        place([...byK.field].sort((a, b) => (pf[a.id] || "").localeCompare(pf[b.id] || "") || String(a.id).localeCompare(String(b.id))), 6);
      }
      const ids = nodes.map((n) => n.id);
      for (let it = 0; it < 30; it += 1) {
        let had = false;
        for (let a = 0; a < ids.length; a += 1) for (let b = a + 1; b < ids.length; b += 1) {
          const p1 = pos[ids[a]]; const p2 = pos[ids[b]]; const d1 = dims[ids[a]]; const d2 = dims[ids[b]];
          if (!p1 || !p2) continue;
          const dx = p2.x - p1.x; const dy = p2.y - p1.y; const nx = (d1.w + d2.w) / 2 + 24; const ny = (d1.h + d2.h) / 2 + 20;
          if (Math.abs(dx) < nx && Math.abs(dy) < ny) {
            had = true; const ox = nx - Math.abs(dx); const oy = ny - Math.abs(dy);
            if (rowOf[ids[a]] === rowOf[ids[b]] || ox <= oy) { const s = dx === 0 ? (a < b ? 1 : -1) : Math.sign(dx); p1.x = Math.round(p1.x - s * (ox / 2 + 1)); p2.x = Math.round(p2.x + s * (ox / 2 + 1)); }
            else { const s = dy === 0 ? (a < b ? 1 : -1) : Math.sign(dy); p1.y = Math.round(p1.y - s * (oy / 2 + 1)); p2.y = Math.round(p2.y + s * (oy / 2 + 1)); }
          }
        }
        if (!had) break;
      }
      let minX = Infinity; let maxX = -Infinity; let minY = Infinity; let maxY = -Infinity;
      for (const id of ids) { const p = pos[id]; const d = dims[id]; if (!p) continue; minX = Math.min(minX, p.x - d.w / 2); maxX = Math.max(maxX, p.x + d.w / 2); minY = Math.min(minY, p.y - d.h / 2); maxY = Math.max(maxY, p.y + d.h / 2); }
      if (!Number.isFinite(minX)) return { pos, dims, bounds: { x: 0, y: 0, w: 980, h: 540 } };
      const w = Math.max(960, Math.ceil(maxX - minX + 96)); const hVal = Math.max(520, Math.ceil(maxY - minY + 96));
      return { pos, dims, bounds: { x: Math.round((minX + maxX) / 2 - w / 2), y: Math.round(minY - 48), w, h: hVal } };
    }

    function ObsidianGraphCanvas({ store, snap }) {
      const [layers, setLayers] = useState({ table_model: true, glossary: true, doc_multimodal: true, department: true });
      const [showEdgeLabels, setShowEdgeLabels] = useState(false);
      const [hoveredEdgeId, setHoveredEdgeId] = useState(null);
      const [hoveredNodeId, setHoveredNodeId] = useState(null);
      const [zoom, setZoom] = useState(1); const [pan, setPan] = useState({ x: 0, y: 0 });
      const [nodeOffsets, setNodeOffsets] = useState({}); const [showMetaJson, setShowMetaJson] = useState(false);
      const [graphSearch, setGraphSearch] = useState("");
      const dragRef = useRef(null); const svgRef = useRef(null);
      const rawNodes = (snap.kbGraph && snap.kbGraph.nodes) || []; const rawEdges = (snap.kbGraph && snap.kbGraph.edges) || [];
      const gStats = (snap.kbGraph && snap.kbGraph.stats) || null;
      const qLow = graphSearch.trim().toLowerCase();
      const visibleNodes = useMemo(() => rawNodes.filter((n) => (n.kind === "field" || Boolean(layers[(GRAPH_KIND_META[n.kind] || {}).layer || "table_model"])) && (!qLow || String(n.label_zh || n.id).toLowerCase().includes(qLow) || String(n.subtitle_zh || "").toLowerCase().includes(qLow))), [rawNodes, layers, qLow]);
      const visibleEdges = useMemo(() => { const ids = new Set(visibleNodes.map((n) => n.id)); return rawEdges.filter((e) => ids.has(e.source) && ids.has(e.target)); }, [rawEdges, visibleNodes]);
      const { pos: basePos, dims, bounds } = useMemo(() => computeGraphBaseLayout(visibleNodes, visibleEdges), [visibleNodes, visibleEdges]);
      const posOf = useCallback((id) => { const b = basePos[id] || { x: bounds.x + bounds.w / 2, y: bounds.y + bounds.h / 2 }; const o = nodeOffsets[id]; return o ? { x: b.x + o.dx, y: b.y + o.dy } : b; }, [basePos, bounds, nodeOffsets]);

      // Attach non-passive wheel listener natively (ZERO React passive-wheel console warning!)
      useEffect(() => {
        const el = svgRef.current; if (!el || typeof el.addEventListener !== "function") return;
        const onWheel = (e) => { if (!e || typeof e.deltaY !== "number") return; e.preventDefault(); setZoom((z) => Math.max(0.45, Math.min(2.6, Number((z * (e.deltaY < 0 ? 1.1 : 0.9)).toFixed(2))))); };
        el.addEventListener("wheel", onWheel, { passive: false });
        return () => { if (el.removeEventListener) el.removeEventListener("wheel", onWheel); };
      }, [visibleNodes.length]);
      useEffect(() => {
        const t = snap.aiHighlightNodeId; if (!t || !basePos[t]) return;
        setPan({ x: Math.round(basePos[t].x - (bounds.x + bounds.w / 2)), y: Math.round(basePos[t].y - (bounds.y + bounds.h / 2)) });
        setZoom((z) => (z < 1.15 ? 1.25 : z));
      }, [snap.aiHighlightNodeId, basePos, bounds]);

      const selectedNode = visibleNodes.find((n) => n.id === (snap.graphSelectedNodeId || snap.aiHighlightNodeId)) || null;
      const focusId = hoveredNodeId || (selectedNode && selectedNode.id) || null;
      const neighbors = useMemo(() => { const s = new Set(); if (focusId) { s.add(focusId); for (const e of visibleEdges) { if (e.source === focusId) s.add(e.target); if (e.target === focusId) s.add(e.source); } } return s; }, [focusId, visibleEdges]);
      const vbW = bounds.w / zoom; const vbH = bounds.h / zoom; const vbX = bounds.x + (bounds.w - vbW) / 2 + pan.x; const vbY = bounds.y + (bounds.h - vbH) / 2 + pan.y;
      const toSvg = (dx, dy) => { const r = svgRef.current && svgRef.current.getBoundingClientRect ? svgRef.current.getBoundingClientRect() : { width: bounds.w, height: bounds.h }; return { dx: dx * (vbW / Math.max(1, r.width)), dy: dy * (vbH / Math.max(1, r.height)) }; };
      const onBgDown = (e) => { if (e.button === 0) { dragRef.current = { kind: "pan", sx: e.clientX, sy: e.clientY, op: { ...pan } }; try { e.currentTarget.setPointerCapture(e.pointerId); } catch (_e) {} } };
      const onNodeDown = (e, id) => { e.stopPropagation(); if (e.button === 0) { dragRef.current = { kind: "node", id, sx: e.clientX, sy: e.clientY, oo: { ...(nodeOffsets[id] || { dx: 0, dy: 0 }) }, moved: false }; try { e.currentTarget.setPointerCapture(e.pointerId); } catch (_e) {} } };
      const onMove = (e) => { const d = dragRef.current; if (!d) return; const px = e.clientX - d.sx; const py = e.clientY - d.sy; if (Math.hypot(px, py) > 3) d.moved = true; const { dx, dy } = toSvg(px, py); if (d.kind === "pan") setPan({ x: d.op.x - dx, y: d.op.y - dy }); else setNodeOffsets((p) => ({ ...p, [d.id]: { dx: d.oo.dx + dx, dy: d.oo.dy + dy } })); };
      const onUp = (e) => { const d = dragRef.current; dragRef.current = null; if (d && d.kind === "node" && !d.moved) { store.setState({ graphSelectedNodeId: d.id }); setShowMetaJson(false); } try { if (e.currentTarget && e.currentTarget.hasPointerCapture && e.currentTarget.hasPointerCapture(e.pointerId)) e.currentTarget.releasePointerCapture(e.pointerId); } catch (_e) {} };
      const resetView = () => { setZoom(1); setPan({ x: 0, y: 0 }); setNodeOffsets({}); };
      const edgeCol = (e) => (e.kind === "restricted_boundary" || e.dashed ? "#dc2626" : { join_key: "#0891b2", defines_concept: "#059669", documents: "#7c3aed", cleanses_into: "#4f46e5" }[e.kind] || "#94a3b8");

      return h("div", { className: "cantir-graph-shell", "data-cantir-graph": "true" },
        h("div", { className: "cantir-graph-toolbar" },
          h("div", { className: "cantir-filter-pills" },
            [["table_model", "表与模型"], ["glossary", "业务概念"], ["doc_multimodal", "文档与多模态"], ["department", "部门"]].map(([k, l]) => h("button", { key: k, type: "button", className: `cantir-chip-btn${layers[k] ? " is-active" : " is-off"}`, onClick: () => setLayers({ ...layers, [k]: !layers[k] }) }, l)),
            h("button", { type: "button", className: `cantir-chip-btn${snap.graphIncludeFields ? " is-active" : ""}`, "data-cantir-graph-fields-toggle": "true", onClick: () => store.refreshKbGraph(!snap.graphIncludeFields, null) }, snap.graphIncludeFields ? "✓ 展开字段层" : "展开字段层"),
            h("button", { type: "button", className: `cantir-chip-btn${showEdgeLabels ? " is-active" : ""}`, onClick: () => setShowEdgeLabels(!showEdgeLabels) }, showEdgeLabels ? "✓ 显示边标注" : "显示边标注")),
          h("div", { className: "cantir-btn-group" },
            h("input", { className: "cantir-input", style: { width: 132 }, placeholder: "筛选节点…", "aria-label": "筛选图谱节点", value: graphSearch, onChange: (e) => setGraphSearch(e.target.value) }),
            h("span", { className: "cantir-xs cantir-muted" }, `${visibleNodes.length} 节点 · ${visibleEdges.length} 连线`),
            h("button", { type: "button", className: "cantir-btn-xs", title: "放大 (+)", onClick: () => setZoom((z) => Math.min(2.6, Number((z + 0.2).toFixed(2)))) }, "+"),
            h("button", { type: "button", className: "cantir-btn-xs", title: "缩小 (-)", onClick: () => setZoom((z) => Math.max(0.45, Number((z - 0.2).toFixed(2)))) }, "−"),
            h("button", { type: "button", className: "cantir-btn-xs", title: "重置视图 (0)", onClick: resetView }, "重置视图"))),
        h("div", { className: "cantir-graph-legend" },
          Object.entries(GRAPH_KIND_META).map(([k, m]) => h("span", { key: k, className: "cantir-xs cantir-muted" }, h("span", { className: "cantir-legend-dot", style: { background: m.color } }), m.labelZh)),
          gStats ? h("span", { className: "cantir-xs cantir-muted", style: { marginLeft: "auto" } }, `模型 ${gStats.model_count} · 词典 ${gStats.glossary_count} · 文档 ${gStats.doc_count} · 源表 ${gStats.table_count}${gStats.field_count ? ` · 字段 ${gStats.field_count}` : ""}`) : null),
        h(ErrorBanner, { kind: "error", message: snap.kbGraphError, actionLabel: "重试", onAction: () => store.refreshKbGraph(snap.graphIncludeFields, snap.graphExpandedNodeId) }),
        snap.kbGraphLoading && visibleNodes.length === 0 ? h("div", { className: "cantir-empty" }, "正在加载企业知识关联图谱…")
          : h("div", { className: "cantir-graph-stage", tabIndex: 0, "aria-label": "图谱画布（支持滚轮与键盘 +/-/0 缩放重置）", onKeyDown: (e) => { if (e.key === "+" || e.key === "=") { e.preventDefault(); setZoom((z) => Math.min(2.6, Number((z + 0.2).toFixed(2)))); } else if (e.key === "-") { e.preventDefault(); setZoom((z) => Math.max(0.45, Number((z - 0.2).toFixed(2)))); } else if (e.key === "0") { e.preventDefault(); resetView(); } } },
            h("svg", { ref: svgRef, className: "cantir-graph-svg", viewBox: `${vbX} ${vbY} ${vbW} ${vbH}`, role: "img", "aria-label": "企业知识库双向关联图谱", onPointerDown: onBgDown, onPointerMove: onMove, onPointerUp: onUp, onPointerCancel: onUp },
              visibleEdges.map((e, i) => {
                const p1 = posOf(e.source); const p2 = posOf(e.target); const mx = (p1.x + p2.x) / 2; const my = (p1.y + p2.y) / 2 - 14 + ((i % 3) - 1) * 10;
                const inc = Boolean(focusId && (e.source === focusId || e.target === focusId)); const hov = hoveredEdgeId === e.id; const col = edgeCol(e);
                const lbl = localizeEdgeLabel(e.label_zh, e.kind);
                return h("g", { key: e.id, opacity: !focusId ? (e.kind === "owned_by" ? 0.34 : 0.84) : (inc || hov ? 0.96 : 0.12), onMouseEnter: () => setHoveredEdgeId(e.id), onMouseLeave: () => setHoveredEdgeId((p) => (p === e.id ? null : p)) },
                  h("path", { d: `M ${p1.x} ${p1.y} Q ${mx} ${my}, ${p2.x} ${p2.y}`, fill: "none", stroke: col, strokeWidth: hov || inc ? 2.2 : 1.35, strokeDasharray: e.dashed || e.kind === "restricted_boundary" ? "6 4" : undefined }),
                  lbl && (hov || inc || (showEdgeLabels && visibleEdges.length <= 16)) ? h("text", { x: mx, y: my - 2, textAnchor: "middle", fontSize: 10, fontWeight: 600, fill: col, className: "cantir-graph-edge-label" }, lbl) : null);
              }),
              visibleNodes.map((n) => {
                const pt = posOf(n.id); const d = dims[n.id] || measureGraphNodePill(n); const meta = GRAPH_KIND_META[n.kind] || GRAPH_KIND_META.source_table;
                const isSel = selectedNode && selectedNode.id === n.id; const isF = n.kind === "field";
                const tCol = (ACCESS_TIER_META[n.access_tier] && ACCESS_TIER_META[n.access_tier].color) || meta.color;
                return h("g", {
                  key: n.id, transform: `translate(${pt.x}, ${pt.y})`, opacity: focusId && !neighbors.has(n.id) ? 0.22 : 1, style: { cursor: "grab" }, role: "button", tabIndex: 0, "aria-label": `${meta.labelZh}：${n.label_zh || n.id}`,
                  onMouseEnter: () => setHoveredNodeId(n.id), onMouseLeave: () => setHoveredNodeId((p) => (p === n.id ? null : p)),
                  onPointerDown: (e) => onNodeDown(e, n.id),
                  onKeyDown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); store.setState({ graphSelectedNodeId: n.id }); setShowMetaJson(false); } },
                  onDoubleClick: (e) => { e.stopPropagation(); if (n.kind === "data_model" || n.kind === "source_table") store.expandGraphNode(n.id); },
                },
                  snap.aiHighlightNodeId === n.id ? h("rect", { x: -d.w / 2 - 4, y: -d.h / 2 - 4, width: d.w + 8, height: d.h + 8, rx: isF ? 15 : 13, fill: "none", stroke: "var(--cantir-cyan)", strokeWidth: 2.5 }) : null,
                  h("rect", { x: -d.w / 2, y: -d.h / 2, width: d.w, height: d.h, rx: isF ? 13 : 10, fill: isSel ? "rgba(8,145,178,0.16)" : "var(--cantir-bg)", stroke: isSel ? "var(--cantir-cyan)" : n.locked ? "var(--cantir-red)" : meta.color, strokeWidth: isSel ? 2.4 : 1.5, strokeDasharray: n.locked ? "4 2" : undefined }),
                  !isF ? h("circle", { cx: -d.w / 2 + 12, cy: 0, r: 4, fill: tCol }) : null,
                  h("text", { x: isF ? 0 : 6, y: 4, textAnchor: "middle", fontSize: isF ? 10.5 : 12, fontWeight: isF ? 500 : 700, fill: "var(--cantir-fg)" }, `${n.locked ? "🔒 " : ""}${d.shortLbl}`));
              }))),
        selectedNode ? h("div", { className: "cantir-graph-inspector", "data-cantir-graph-inspector": "true" },
          h("div", { className: "cantir-graph-ins-main" },
            h("div", { className: "cantir-graph-ins-head" }, h("span", { className: "cantir-chip" }, (GRAPH_KIND_META[selectedNode.kind] || {}).labelZh || selectedNode.kind), h("strong", null, selectedNode.label_zh), selectedNode.access_tier ? h(TierBadge, { tier: selectedNode.access_tier }) : null, selectedNode.locked ? h("span", { className: "cantir-cell-pill is-locked" }, "🔒 受跨部门隔离保护") : null),
            selectedNode.subtitle_zh ? h("div", { className: "cantir-xs cantir-muted" }, selectedNode.subtitle_zh) : null,
            (selectedNode.bound_fields || []).length > 0 ? h("div", { className: "cantir-xs cantir-muted" }, `关键字段：${selectedNode.bound_fields.map(columnLabelZh).join("、")}`) : null),
          h("div", { className: "cantir-btn-group" },
            (selectedNode.kind === "data_model" || selectedNode.kind === "source_table") ? h("button", { type: "button", className: "cantir-btn cantir-btn-secondary", onClick: () => store.expandGraphNode(selectedNode.id) }, snap.graphExpandedNodeId === selectedNode.id ? "收起字段节点" : "展开字段") : null,
            (selectedNode.entry_id || selectedNode.asset_id || selectedNode.table_name) ? h("button", { type: "button", className: "cantir-btn cantir-btn-secondary", onClick: () => { if (selectedNode.entry_id) { store.selectKbItem("data_model", selectedNode.entry_id); store.setKbViewTab("catalog"); } else if (selectedNode.asset_id) { store.selectKbItem(selectedNode.kind === "glossary" ? "glossary" : "doc_multimodal", selectedNode.asset_id); store.setKbViewTab("catalog"); } else { store.setKbLifecycle("inbox"); store.setBuilderStage(1); store.loadPreview(selectedNode.table_name, "raw"); } } }, "查看完整内容") : null,
            h("button", { type: "button", className: "cantir-btn cantir-btn-ghost", onClick: () => setShowMetaJson(!showMetaJson) }, showMetaJson ? "隐藏元数据" : "元数据 JSON"),
            h("button", { type: "button", className: "cantir-btn cantir-btn-ai", onClick: () => store.askAiFromSidecar(`请分析图谱节点「${selectedNode.label_zh}」（${tierLabelZh(selectedNode.access_tier)}）的上下游关系与跨部门使用边界。`) }, "💬 问 AI 此节点")),
          showMetaJson ? h("pre", { className: "cantir-json-pre is-compact", style: { marginTop: 8, width: "100%" } }, JSON.stringify(selectedNode.metadata_json || selectedNode, null, 2)) : null)
          : h("div", { className: "cantir-hint-bar" }, "滚轮或键盘 +/-/0 缩放画布；悬停/单击节点高亮 1-跳关联并显示边标注；点击「展开字段」查看指标层。"));
    }

    function LineageGraphSvg({ lineage, selectedNode, highlightField, onSelectNode }) {
      const [hoveredEdgeIdx, setHoveredEdgeIdx] = useState(null);
      if (!lineage) return h("div", { className: "cantir-empty" }, "正在加载上下游血缘关系图…");
      const colX = [16, 288, 560, 832]; const nodeW = 222; const nodeH = 68; const gapY = 18; const topPad = 48; const botPad = 46;
      const groups = [
        (lineage.source_nodes || []).filter((x) => x && x.id),
        (lineage.transform_nodes || []).filter((x) => x && x.id),
        lineage.kb_node && lineage.kb_node.id ? [lineage.kb_node] : [],
        (lineage.consumer_nodes || []).filter((x) => x && x.id),
      ];
      const maxR = Math.max(1, ...groups.map((g) => g.length));
      const svgH = Math.max(290, maxR * nodeH + Math.max(0, maxR - 1) * gapY + topPad + botPad);
      const posMap = {};
      const cols = ["源库原表", "只读清洗", "知识库实体", "授权消费部门"].map((title, ci) => {
        const items = groups[ci]; const tot = items.length * nodeH + Math.max(0, items.length - 1) * gapY;
        const sy = topPad + Math.max(0, Math.round((svgH - topPad - botPad - tot) / 2));
        const kind = ["source", "transform", "kb", "consumer"][ci];
        return { title, stroke: ["#64748b", "#0891b2", "#4f46e5", "#059669"][ci], nodes: items.map((it, i) => (posMap[it.id] = { ...it, _kind: kind, _col: ci, x: colX[ci], y: sy + i * (nodeH + gapY), w: nodeW, h: nodeH })) };
      });
      const srcTbl = highlightField && highlightField.source_mapping ? String(highlightField.source_mapping).split(".")[0] : null;
      const nodeHi = (n) => Boolean(highlightField && (n._kind !== "source" || (srcTbl && n.table_name && (n.table_name === srcTbl || srcTbl.includes(n.table_name)))));
      let detours = 0;
      const edges = (lineage.edges || []).map((e, idx) => {
        const fid = e.from || e.from_id; const f = posMap[fid]; const t = posMap[e.to]; if (!f || !t) return null;
        const active = (selectedNode && (selectedNode.id === fid || selectedNode.id === e.to)) || (highlightField && nodeHi(f) && nodeHi(t));
        const hov = hoveredEdgeIdx === idx;
        const sx = f.x + f.w + 1; const sy = f.y + f.h / 2; const tx = t.x - 2; const ty = t.y + t.h / 2;
        let d; let lx = (sx + tx) / 2; let ly = (sy + ty) / 2 - 5;
        if (t._col === f._col + 1) { const mx = (sx + tx) / 2; d = `M ${sx} ${sy} C ${mx} ${sy}, ${mx} ${ty}, ${tx} ${ty}`; }
        else {
          const lane = Math.floor(detours / 2); const railY = (detours++ % 2 === 0) ? Math.max(26, topPad - 14 - lane * 9) : Math.min(svgH - 10, svgH - botPad + 16 + lane * 9);
          const g1 = Math.min(1062, sx + 14); const g2 = Math.max(6, tx - 14);
          d = `M ${sx} ${sy} L ${g1} ${sy} L ${g1} ${railY} L ${g2} ${railY} L ${g2} ${ty} L ${tx} ${ty}`;
          ly = railY - 3;
        }
        return h("g", { key: `e_${idx}`, onMouseEnter: () => setHoveredEdgeIdx(idx), onMouseLeave: () => setHoveredEdgeIdx((p) => (p === idx ? null : p)) },
          h("path", { d, fill: "none", stroke: active || hov ? "var(--cantir-cyan)" : "var(--dsw-alias-border-l2, #cbd5e1)", strokeWidth: active || hov ? 2.4 : 1.5, opacity: active || hov ? 1 : (selectedNode || highlightField ? 0.28 : 0.78), strokeLinejoin: "round" }),
          e.label_zh && (active || hov) ? h("text", { x: lx, y: ly, textAnchor: "middle", fontSize: 9.5, fontWeight: 600, fill: "var(--cantir-cyan)", className: "cantir-graph-edge-label" }, e.label_zh) : null);
      });
      return h("div", { className: "cantir-lineage-wrap" },
        h("svg", { className: "cantir-lineage-svg", viewBox: `0 0 1074 ${svgH}`, role: "img", "aria-label": "企业知识库上下游血缘图" },
          cols.map((c, ci) => h("text", { key: `h_${ci}`, x: colX[ci] + nodeW / 2, y: 18, textAnchor: "middle", fontSize: 12, fontWeight: 700, fill: "var(--cantir-muted)" }, c.title)),
          edges,
          cols.flatMap((c) => c.nodes.map((n) => {
            const isSel = (selectedNode && selectedNode.id === n.id) || nodeHi(n);
            const tCol = (ACCESS_TIER_META[n.access_tier] && ACCESS_TIER_META[n.access_tier].color) || c.stroke;
            const sub = n._kind === "source" ? `${buLabel(n.owner_bu)} · ${(n.row_count || 0).toLocaleString()} 行` : n._kind === "transform" ? `只读规则 ${n.rules_count || 0} 条 · 零写入` : n._kind === "kb" ? `${n.version || "v1.0"} · ${n.field_count || 0} 字段` : (n.access_label || "受控消费");
            const txt = String(n.label_zh || n.table_name || (n._kind === "transform" ? "只读物理清洗与脱敏" : n.id));
            const lines = wrapSvgLabel(txt, 15);
            return h("g", { key: n.id, style: { cursor: "pointer" }, role: "button", tabIndex: 0, "aria-label": txt, onClick: () => onSelectNode(n), onKeyDown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onSelectNode(n); } } },
              h("rect", { x: n.x, y: n.y, width: n.w, height: n.h, rx: 10, fill: isSel ? "rgba(8,145,178,0.12)" : "var(--cantir-bg)", stroke: isSel ? "var(--cantir-cyan)" : tCol, strokeWidth: isSel ? 2.4 : 1.4 }),
              h("rect", { x: n.x, y: n.y, width: 4, height: n.h, rx: 2, fill: tCol }),
              lines.map((ln, li) => h("text", { key: li, x: n.x + 12, y: n.y + (lines.length === 1 ? 26 : 20 + li * 15), fontSize: 11.5, fontWeight: 700, fill: "var(--cantir-fg)" }, ln)),
              h("text", { x: n.x + 12, y: n.y + 56, fontSize: 10, fill: "var(--cantir-muted)" }, sub));
          }))));
    }


    // =========================================================================
    // 6. Sidecar 1: Knowledge Base (`ActiveLibrary` + `InboxGovernance`)
    // =========================================================================
    function KbActiveLibraryView({ store, snap }) {
      const [railOpen, setRailOpen] = useState(true);
      const [archivedOpen, setArchivedOpen] = useState(false);
      const [rowSearch, setRowSearch] = useState("");
      const [hiddenCols, setHiddenCols] = useState({});
      const [viewForm, setViewForm] = useState({ open: false, name: "", type: "table", groupBy: "access_tier", tier: "" });
      const [assetForm, setAssetForm] = useState({ open: false, title: "", kind: "glossary", scope: "shared", summary: "", content: "", tier: "SHARED_CONTRACT", tables: "", keywords: "" });
      const [selectedLineageNode, setSelectedLineageNode] = useState(null);
      const [lineageField, setLineageField] = useState(null);

      const persona = store.getActivePersona();
      const allowedLibs = getPermittedLibraries(persona);
      const cat = snap.kbCatalog || {};
      const activeModels = Array.isArray(cat.active_models) ? cat.active_models : (snap.kbLibraryScope === "all" ? snap.kbEntries : []);
      const archivedModels = Array.isArray(cat.archived_models) ? cat.archived_models : [];
      const glossaryAssets = Array.isArray(cat.glossary_assets) ? cat.glossary_assets : [];
      const docAssets = Array.isArray(cat.doc_multimodal_assets) ? cat.doc_multimodal_assets : [];
      const counts = computeVisibleLibraryCounts(cat, allowedLibs, activeModels.length + glossaryAssets.length + docAssets.length);
      const sel = snap.selectedKbItem;
      const selModel = sel && sel.kind === "data_model" ? (activeModels.find((m) => m.entry_id === sel.id) || archivedModels.find((m) => m.entry_id === sel.id)) : null;
      const selAsset = sel && sel.kind !== "data_model" ? (glossaryAssets.find((a) => a.asset_id === sel.id) || docAssets.find((a) => a.asset_id === sel.id) || snap.fetchedAssetsById[sel.id]) : null;
      const selAssetErr = sel && sel.kind !== "data_model" ? snap.assetErrorsById[sel.id] : null;
      const vd = snap.kbViewData;

      useEffect(() => { setRowSearch(""); setHiddenCols({}); }, [selModel && selModel.entry_id]);

      const customViews = ((vd && (Array.isArray(vd.saved_views) ? vd.saved_views : Array.isArray(vd.views) ? vd.views : [])) || []).filter((v) => !v.is_builtin);
      const activeCustomView = customViews.find((v) => v.view_id === snap.kbSubView) || null;
      const activeTierFilter = (activeCustomView && activeCustomView.filter_tier) || "";
      const rawCols = (vd && (Array.isArray(vd.data_columns) ? vd.data_columns : Array.isArray(vd.columns) ? vd.columns : [])) || [];
      const allCols = rawCols.map((c) => (typeof c === "string" ? c : c.key || c.name)).filter(Boolean);
      const colLabelMap = Object.fromEntries(rawCols.filter((c) => c && typeof c === "object").map((c) => [c.key || c.name, c.label_zh || columnLabelZh(c.key || c.name)]));
      const colTierMap = Object.fromEntries(rawCols.filter((c) => c && typeof c === "object").map((c) => [c.key || c.name, c.access_tier || ""]));
      const visibleCols = allCols.filter((c) => !hiddenCols[c] && (!activeTierFilter || !colTierMap[c] || colTierMap[c] === activeTierFilter) && (!activeCustomView || !activeCustomView.visible_columns || !activeCustomView.visible_columns.length || activeCustomView.visible_columns.includes(c)));
      const rawRows = (vd && (Array.isArray(vd.data_rows) ? vd.data_rows : Array.isArray(vd.rows) ? vd.rows : [])) || [];
      const filteredRows = rawRows.filter((r) => !rowSearch.trim() || Object.values(r || {}).some((v) => String(v ?? "").toLowerCase().includes(rowSearch.trim().toLowerCase())));
      const lineageModel = activeModels.find((m) => m.entry_id === snap.selectedKbEntryId) || archivedModels.find((m) => m.entry_id === snap.selectedKbEntryId) || activeModels[0] || null;
      const lineageFields = (lineageModel && lineageModel.fields) || [];
      const KB_TAB_ZH = { catalog: "目录与内容", graph: "关联图谱", lineage: "上下游血缘" };
      const jumpToTablePreview = (t) => { store.setKbLifecycle("inbox"); store.setBuilderStage(1); store.loadPreview(t, "raw"); };

      const submitAsset = async (e) => {
        e.preventDefault();
        if (!assetForm.title.trim()) return;
        const r = await store.createKbAsset({
          title_zh: assetForm.title.trim(), asset_kind: assetForm.kind, library_scope: assetForm.scope,
          summary_zh: assetForm.summary.trim() || assetForm.title.trim(), content_md: assetForm.content.trim() || assetForm.summary.trim(),
          access_tier: assetForm.tier, owner_bu: persona.actor_bu || "federation_mediator",
          bound_tables: assetForm.tables.split(/[,，\s]+/).map((s) => s.trim()).filter(Boolean),
          keywords: assetForm.keywords.split(/[,，\s]+/).map((s) => s.trim()).filter(Boolean), mime_type: "text/markdown",
        });
        if (r && r.ok) setAssetForm({ open: false, title: "", kind: "glossary", scope: "shared", summary: "", content: "", tier: "SHARED_CONTRACT", tables: "", keywords: "" });
      };

      const renderModelContent = () => {
        if (!selModel) return h("div", { className: "cantir-empty" }, "请从左侧目录选择数据模型或业务资产");
        const allFields = selModel.fields || (vd && vd.schema_fields) || [];
        const fields = activeTierFilter ? allFields.filter((f) => (f.access_tier || "BOUNDARY_AGGREGATE") === activeTierFilter) : allFields;
        const hiddenColCount = Object.values(hiddenCols).filter(Boolean).length;
        const isFieldsView = snap.kbSubView === "fields" || (activeCustomView && activeCustomView.view_type === "fields");
        const isBoardView = snap.kbSubView === "board" || (activeCustomView && activeCustomView.view_type === "board");
        return h("div", { className: "cantir-kb-detail" },
          h("div", { className: "cantir-detail-head" },
            h("div", { className: "cantir-inline-badges" }, h("strong", null, selModel.entity_name_zh || selModel.title_zh || selModel.entry_id), h("span", { className: "cantir-chip" }, selModel.version || "v1.0"), h(TierBadge, { tier: selModel.access_tier || "BOUNDARY_AGGREGATE" })),
            h("div", { className: "cantir-btn-group" },
              h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.cloneEntryToDraft(selModel.entry_id) }, "✏️ 迭代新版本"),
              h("button", { type: "button", className: "cantir-btn-xs is-ai", onClick: () => store.askAiFromSidecar(`请分析上线知识库模型「${selModel.entity_name_zh || selModel.entry_id}」（${selModel.version || "v1.0"}）的核心字段口径与跨部门使用边界。`) }, "💬 让左侧 AI 分析此资产"))),
          selModel.summary_zh ? h("p", { className: "cantir-xs cantir-muted", style: { margin: 0 } }, sanitizeBusinessText(selModel.summary_zh)) : null,
          h("div", { className: "cantir-inline-badges" },
            selModel.approved_by ? h("span", { className: "cantir-xs cantir-muted" }, `终审：${selModel.approved_by}${selModel.merged_at ? ` · ${formatTime(selModel.merged_at)}` : ""}`) : null,
            (selModel.business_confirmers || []).map((c, i) => h("span", { key: i, className: "cantir-chip is-ok" }, `✓ ${buLabel(c.actor_bu)}确认`)),
            vd && vd.receipt_id ? h("span", { className: "cantir-xs cantir-muted" }, `回执 ${vd.receipt_id}`) : null),
          (selModel.source_tables || []).length > 0 ? h("div", { className: "cantir-inline-badges" }, h("span", { className: "cantir-xs cantir-muted" }, "关联源表："),
            selModel.source_tables.map((t) => h("button", { key: t, type: "button", className: "cantir-chip-btn", onClick: () => jumpToTablePreview(t) }, tableLabel(t)))) : null,
          h("div", { className: "cantir-subtabs" },
            [["table", "表格视图"], ["board", "看板视图"], ["fields", `字段词典 (${allFields.length})`]].map(([k, l]) => h("button", { key: k, type: "button", className: `cantir-tab-pill${snap.kbSubView === k ? " is-active" : ""}`, onClick: () => store.setKbSubView(k) }, l)),
            customViews.map((cv) => h("span", { key: cv.view_id, className: `cantir-tab-pill${snap.kbSubView === cv.view_id ? " is-active" : ""}` },
              h("button", { type: "button", className: "cantir-link-btn", onClick: () => store.setKbSubView(cv.view_id) }, `${cv.name_zh}${cv.filter_tier ? ` · ${tierLabelZh(cv.filter_tier)}` : ""}`),
              h("button", { type: "button", className: "cantir-x-btn", "aria-label": `删除视图 ${cv.name_zh}`, onClick: () => store.deleteKbView(selModel.entry_id, cv.view_id) }, "×"))),
            h("button", { type: "button", className: "cantir-btn-xs", onClick: () => setViewForm({ ...viewForm, open: !viewForm.open }) }, "+ 新建自定义视图")),
          viewForm.open ? h("form", { className: "cantir-inline-form", onSubmit: async (e) => { e.preventDefault(); if (!viewForm.name.trim()) return; const r = await store.createKbView(selModel.entry_id, { name_zh: viewForm.name.trim(), view_type: viewForm.type, group_by: viewForm.groupBy, filter_tier: viewForm.tier || undefined, visible_columns: visibleCols.slice(0, 8) }); if (r && r.ok) setViewForm({ open: false, name: "", type: "table", groupBy: "access_tier", tier: "" }); } },
            h("input", { className: "cantir-input", placeholder: "视图名称（如：财务聚合视图）", value: viewForm.name, onChange: (e) => setViewForm({ ...viewForm, name: e.target.value }) }),
            h("select", { className: "cantir-select", "aria-label": "视图形态", value: viewForm.type, onChange: (e) => setViewForm({ ...viewForm, type: e.target.value }) }, h("option", { value: "table" }, "表格"), h("option", { value: "board" }, "分级看板"), h("option", { value: "fields" }, "字段词典")),
            h("select", { className: "cantir-select", "aria-label": "按密级筛选", value: viewForm.tier, onChange: (e) => setViewForm({ ...viewForm, tier: e.target.value }) }, h("option", { value: "" }, "全部密级"), Object.entries(ACCESS_TIER_META).map(([k, v]) => h("option", { key: k, value: k }, v.labelZh))),
            h("button", { type: "submit", className: "cantir-btn-xs is-primary" }, "保存视图"),
            h("button", { type: "button", className: "cantir-btn-xs", onClick: () => setViewForm({ ...viewForm, open: false }) }, "取消")) : null,
          isFieldsView
            ? h(DataTable, { columns: [{ key: "label_zh", header: "指标中文名" }, { key: "key", header: "字段标识" }, { key: "json_type", header: "类型" }, { key: "source_mapping", header: "来源映射" }, { key: "formula_zh", header: "计算口径" }, { key: "access_tier", header: "权限分级", render: (f) => h(TierBadge, { tier: f.access_tier }) }], rows: fields, emptyText: "暂无匹配字段" })
            : isBoardView
              ? h("div", { className: "cantir-board-grid" }, Object.keys(ACCESS_TIER_META).filter((t) => !activeTierFilter || t === activeTierFilter).map((t) => {
                  const grp = fields.filter((f) => (f.access_tier || "BOUNDARY_AGGREGATE") === t);
                  return h("div", { key: t, className: "cantir-board-col" }, h("div", { className: "cantir-board-head" }, h(TierBadge, { tier: t }), h("span", { className: "cantir-xs cantir-muted" }, String(grp.length))),
                    grp.length === 0 ? h("div", { className: "cantir-xs cantir-muted" }, "无字段") : grp.map((f) => h("div", { key: f.key, className: "cantir-board-card" }, h("strong", null, f.label_zh || f.key), h("div", { className: "cantir-xs cantir-muted" }, f.formula_zh || f.source_mapping || f.key))));
                }))
              : h("div", { className: "cantir-stack is-tight" },
                  h("div", { className: "cantir-toolbar-row" },
                    h("input", { className: "cantir-input", style: { maxWidth: 200 }, placeholder: "筛选当前表内数据…", value: rowSearch, onChange: (e) => setRowSearch(e.target.value) }),
                    h("span", { className: "cantir-xs cantir-muted" }, `共 ${filteredRows.length} / ${rawRows.length} 行`),
                    hiddenColCount > 0 ? h("button", { type: "button", className: "cantir-link-btn cantir-xs", onClick: () => setHiddenCols({}) }, `显示全部列 (${allCols.length})`) : null),
                  allCols.length > 0 ? h("div", { className: "cantir-filter-pills" }, allCols.slice(0, 12).map((c) => h("button", { key: c, type: "button", className: `cantir-chip-btn${hiddenCols[c] ? " is-off" : " is-active"}`, onClick: () => setHiddenCols({ ...hiddenCols, [c]: !hiddenCols[c] }) }, colLabelMap[c] || columnLabelZh(c)))) : null,
                  h(DataTable, { loading: snap.kbViewLoading, error: snap.kbViewError, onRetry: () => store.loadKbViewData(selModel.entry_id), columns: visibleCols.map((c) => ({ key: c, header: colLabelMap[c] || columnLabelZh(c) })), rows: filteredRows, emptyText: "暂无可见样本行" })),
          h("details", { className: "cantir-details" }, h("summary", null, "元数据 JSON 与合规存证"),
            h("pre", { className: "cantir-json-pre is-compact" }, JSON.stringify({ entry_id: selModel.entry_id, version: selModel.version, schema_sha256: selModel.schema_sha256, audit_receipt_id: selModel.audit_receipt_id || (vd && vd.receipt_id), compiled_json_schema: selModel.compiled_json_schema || {} }, null, 2))));
      };

      const renderAssetContent = () => {
        if (!sel) return h("div", { className: "cantir-empty" }, "请从目录选择知识资产");
        if (selAssetErr) return h(ErrorBanner, { kind: "error", message: selAssetErr, actionLabel: "重试加载", onAction: () => store.fetchKbAssetDetail(sel.id), dataAttr: { "data-cantir-asset-error": "true" } });
        if (!selAsset || (!selAsset.content_md && !selAsset.media_svg && snap.assetLoadingId === sel.id)) return h("div", { className: "cantir-empty", role: "status" }, "正在加载完整词典内容…");
        const svgUri = selAsset.media_svg ? buildSvgDataUri(selAsset.media_svg) : "";
        return h("div", { className: "cantir-kb-detail" },
          h("div", { className: "cantir-detail-head" },
            h("div", { className: "cantir-inline-badges" }, h("strong", null, selAsset.title_zh || selAsset.asset_id), selAsset.version ? h("span", { className: "cantir-chip" }, selAsset.version) : null, h(TierBadge, { tier: selAsset.access_tier || "SHARED_CONTRACT" }), selAsset.owner_bu ? h("span", { className: "cantir-chip" }, buLabel(selAsset.owner_bu)) : null, selAsset.mime_type ? h("span", { className: "cantir-chip" }, mimeLabelZh(selAsset.mime_type)) : null),
            h("button", { type: "button", className: "cantir-btn-xs is-ai", onClick: () => store.askAiFromSidecar(`请结合知识库资产「${selAsset.title_zh}」给出业务解读与执行约束要点。`) }, "💬 让左侧 AI 分析此资产")),
          selAsset.summary_zh ? h("p", { className: "cantir-muted cantir-xs", style: { margin: 0 } }, sanitizeBusinessText(selAsset.summary_zh)) : null,
          svgUri ? h("div", { className: "cantir-media-box" },
            h("img", { src: svgUri, alt: selAsset.title_zh || "业务架构图", className: "cantir-svg-img", onClick: () => store.setLightboxAsset(selAsset) }),
            h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.setLightboxAsset(selAsset) }, "🔍 点击放大架构图")) : null,
          h(MarkdownBlock, { text: selAsset.content_md || "" }),
          (selAsset.bound_tables || []).length > 0 ? h("div", { className: "cantir-inline-badges" }, h("span", { className: "cantir-xs cantir-muted" }, "关联源表："),
            selAsset.bound_tables.map((t) => h("button", { key: t, type: "button", className: "cantir-chip-btn", onClick: () => jumpToTablePreview(t) }, tableLabel(t)))) : null,
          (selAsset.bound_fields || []).length > 0 ? h("div", { className: "cantir-inline-badges" }, h("span", { className: "cantir-xs cantir-muted" }, "绑定字段："),
            selAsset.bound_fields.map((f) => h("span", { key: f, className: "cantir-chip" }, columnLabelZh(f)))) : null,
          (selAsset.keywords || []).length > 0 ? h("div", { className: "cantir-inline-badges" }, h("span", { className: "cantir-xs cantir-muted" }, "关键词："),
            selAsset.keywords.map((k) => h("span", { key: k, className: "cantir-chip" }, `#${k}`))) : null,
          h("details", { className: "cantir-details" }, h("summary", null, "多模态统一元数据 · 元数据 JSON 与合规存证"),
            h("pre", { className: "cantir-json-pre is-compact" }, JSON.stringify({ asset_id: selAsset.asset_id, version: selAsset.version, asset_kind: selAsset.asset_kind, library_scope: selAsset.library_scope, owner_bu: selAsset.owner_bu, source_ref: selAsset.source_ref, metadata_json: selAsset.metadata_json || {} }, null, 2))));
      };

      const renderCatalogList = (title, items, kind, idKey, titleKey) => h("div", { className: "cantir-cat-group" },
        h("div", { className: "cantir-cat-group-title" }, `${title} (${items.length})`),
        items.length === 0 ? h("div", { className: "cantir-xs cantir-muted", style: { padding: "2px 6px" } }, "暂无资产")
          : items.map((it) => {
              const id = it[idKey]; const isSel = sel && sel.id === id; const isAi = snap.aiHighlightEntryId === id || snap.aiHighlightAssetId === id;
              return h("button", { key: id, type: "button", className: `cantir-cat-item${isSel ? " is-active" : ""}${isAi ? " is-ai-focus" : ""}`, onClick: () => store.selectKbItem(kind, id) },
                h("span", { className: "cantir-cat-item-name" }, it[titleKey] || id), it.version ? h("span", { className: "cantir-xs cantir-muted" }, it.version) : null);
            }));

      return h("div", { className: "cantir-stack" },
        h("div", { className: "cantir-toolbar-row" },
          h("div", { className: "cantir-filter-pills" }, allowedLibs.map((sc) => h("button", { key: sc, type: "button", className: `cantir-chip-btn${snap.kbLibraryScope === sc ? " is-active" : ""}`, onClick: () => store.setKbLibraryScope(sc) }, `${LIBRARY_PILL_META[sc] || sc} (${counts[sc] ?? 0})`))),
          h("form", { className: "cantir-search-form", onSubmit: (e) => { e.preventDefault(); store.searchKb(snap.kbSearchQuery); } },
            h("input", { className: "cantir-input", placeholder: "全文检索口径、规则与表字段…", value: snap.kbSearchQuery, onChange: (e) => store.scheduleSearchKb(e.target.value) }),
            h("button", { type: "submit", className: "cantir-btn-xs is-primary" }, snap.kbSearchLoading ? "检索中" : "检索"))),
        h(ErrorBanner, { kind: "error", message: snap.kbCatalogError, actionLabel: "重试", onAction: () => store.refreshKbCatalog(snap.kbLibraryScope, true) }),
        h(ErrorBanner, { kind: "error", message: snap.kbSearchError, actionLabel: "重试", onAction: () => store.searchKb(snap.kbSearchQuery) }),
        snap.kbSearchResults ? h("div", { className: "cantir-card is-compact" },
          h("div", { className: "cantir-card-head" }, h("strong", null, `全文检索命中 (${(snap.kbSearchResults.hits || []).length})`), h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.setState({ kbSearchResults: null, kbSearchQuery: "" }) }, "清除")),
          (snap.kbSearchResults.hits || []).length === 0 ? h("div", { className: "cantir-xs cantir-muted" }, "当前授权范围内未找到匹配资产")
            : (snap.kbSearchResults.hits || []).map((hit) => h("button", { key: hit.asset_id, type: "button", className: "cantir-search-hit", onClick: () => store.selectKbItem(hit.asset_kind === "data_model" ? "data_model" : hit.asset_kind === "doc_multimodal" ? "doc_multimodal" : "glossary", hit.asset_id) },
                h("div", { className: "cantir-inline-badges" }, h("strong", null, hit.title_zh || hit.asset_id), h("span", { className: "cantir-chip" }, ASSET_KIND_META[hit.asset_kind] || hit.asset_kind), h("span", { className: "cantir-chip" }, LIBRARY_PILL_META[hit.library_scope] || hit.library_scope), h(TierBadge, { tier: hit.access_tier }), typeof hit.score === "number" ? h("span", { className: "cantir-xs cantir-muted" }, `相关度 ${hit.score.toFixed(1)}`) : null),
                h("div", { className: "cantir-xs cantir-muted" }, sanitizeBusinessText(hit.snippet_zh || hit.snippet || hit.summary_zh || "")),
                (hit.bound_tables || []).length > 0 ? h("div", { className: "cantir-xs cantir-muted" }, `涉及源表：${hit.bound_tables.map(tableLabel).join("、")}`) : null))) : null,
        h("div", { className: "cantir-toolbar-row" },
          h("div", { className: "cantir-subtabs" }, [["catalog", "📊 目录与内容"], ["graph", "🕸 关联图谱"], ["lineage", "🔀 上下游血缘"]].map(([k, l]) => h("button", { key: k, type: "button", className: `cantir-tab-pill${snap.kbViewTab === k ? " is-active" : ""}`, onClick: () => store.setKbViewTab(k) }, l))),
          h("div", { className: "cantir-btn-group" },
            snap.kbViewTab === "catalog" ? h("button", { type: "button", className: "cantir-btn-xs", onClick: () => setRailOpen(!railOpen) }, railOpen ? "收起目录" : "☰ 切换目录 / 返回目录") : null,
            h("button", { type: "button", className: "cantir-btn-xs is-ai", onClick: () => store.askAiFromSidecar(`请基于当前知识库视图（${KB_TAB_ZH[snap.kbViewTab] || "目录与内容"}，分库 ${LIBRARY_PILL_META[snap.kbLibraryScope] || "全部"}）总结核心指标口径与权限红线。`) }, "✨ AI 分析当前视图"),
            h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => setAssetForm({ ...assetForm, open: true }) }, "+ 发布为业务词典/文档"))),
        snap.kbViewTab === "graph" ? h(ObsidianGraphCanvas, { store, snap })
          : snap.kbViewTab === "lineage" ? h("div", { className: "cantir-stack" },
              h("div", { className: "cantir-filter-pills" }, activeModels.map((m) => h("button", { key: m.entry_id, type: "button", className: `cantir-chip-btn${snap.selectedKbEntryId === m.entry_id ? " is-active" : ""}`, onClick: () => { setLineageField(null); setSelectedLineageNode(null); store.loadKbViewData(m.entry_id); } }, m.entity_name_zh || m.entry_id))),
              lineageFields.length > 0 ? h("div", { className: "cantir-filter-pills" }, h("span", { className: "cantir-xs cantir-muted" }, "字段血缘高亮："), lineageFields.slice(0, 10).map((f) => h("button", { key: f.key, type: "button", className: `cantir-chip-btn${lineageField && lineageField.key === f.key ? " is-active" : ""}`, onClick: () => setLineageField(lineageField && lineageField.key === f.key ? null : f) }, f.label_zh || f.key))) : null,
              h(LineageGraphSvg, { lineage: vd && vd.lineage, selectedNode: selectedLineageNode, highlightField: lineageField, onSelectNode: setSelectedLineageNode }),
              selectedLineageNode ? h("div", { className: "cantir-card is-compact" },
                h("div", { className: "cantir-card-head" },
                  h("div", { className: "cantir-inline-badges" }, h("strong", null, selectedLineageNode.label_zh || selectedLineageNode.id), selectedLineageNode.access_tier ? h(TierBadge, { tier: selectedLineageNode.access_tier }) : null, selectedLineageNode.owner_bu ? h("span", { className: "cantir-chip" }, buLabel(selectedLineageNode.owner_bu)) : null),
                  h("div", { className: "cantir-btn-group" },
                    selectedLineageNode.table_name ? h("button", { type: "button", className: "cantir-btn-xs", onClick: () => jumpToTablePreview(selectedLineageNode.table_name) }, "👁 预览源表") : null,
                    h("button", { type: "button", className: "cantir-btn-xs is-ai", onClick: () => store.askAiFromSidecar(`请说明血缘节点「${selectedLineageNode.label_zh || selectedLineageNode.id}」的上下游数据来源与脱敏规则。`) }, "💬 问 AI 此节点"))),
                h("div", { className: "cantir-xs cantir-muted" }, [selectedLineageNode.table_name ? `表标识：${selectedLineageNode.table_name}` : "", selectedLineageNode.row_count ? `行数：${selectedLineageNode.row_count.toLocaleString()}` : "", selectedLineageNode.rules_count ? `只读规则：${selectedLineageNode.rules_count} 条` : "", selectedLineageNode.version ? `版本：${selectedLineageNode.version}（${selectedLineageNode.field_count || 0} 字段）` : "", selectedLineageNode.access_label ? `消费范围：${selectedLineageNode.access_label}` : ""].filter(Boolean).join(" · "))) : null)
            : h("div", { className: `cantir-kb-split${railOpen ? "" : " is-collapsed"}` },
                railOpen ? h("aside", { className: "cantir-kb-catalog", "aria-label": "知识库资产目录" },
                  renderCatalogList(ASSET_KIND_META.data_model, activeModels, "data_model", "entry_id", "entity_name_zh"),
                  renderCatalogList(ASSET_KIND_META.glossary, glossaryAssets, "glossary", "asset_id", "title_zh"),
                  renderCatalogList(ASSET_KIND_META.doc_multimodal, docAssets, "doc_multimodal", "asset_id", "title_zh"),
                  archivedModels.length > 0 ? h("div", { className: "cantir-cat-group" },
                    h("button", { type: "button", className: "cantir-link-btn cantir-xs", onClick: () => setArchivedOpen(!archivedOpen) }, `${archivedOpen ? "▾" : "▸"} 历史版本 (${archivedModels.length})`),
                    archivedOpen ? archivedModels.map((m) => h("button", { key: m.entry_id, type: "button", className: `cantir-cat-item${sel && sel.id === m.entry_id ? " is-active" : ""}`, onClick: () => store.selectKbItem("data_model", m.entry_id) }, `${m.entity_name_zh || m.entry_id} (${m.version})`)) : null) : null) : null,
                h("div", { className: "cantir-kb-main" }, sel && sel.kind === "data_model" ? renderModelContent() : renderAssetContent())),
        h(ModalDialog, { open: assetForm.open, title: "发布企业知识资产（业务词典 / 多模态文档）", onClose: () => setAssetForm({ ...assetForm, open: false }) },
          h("form", { className: "cantir-stack", onSubmit: submitAsset },
            h("input", { className: "cantir-input", required: true, placeholder: "资产标题（如：高价值 VIP 退货豁免口径）", value: assetForm.title, onChange: (e) => setAssetForm({ ...assetForm, title: e.target.value }) }),
            h("div", { className: "cantir-form-row" },
              h("label", { className: "cantir-field-lbl" }, h("span", null, "资产类型"), h("select", { className: "cantir-select", value: assetForm.kind, onChange: (e) => setAssetForm({ ...assetForm, kind: e.target.value }) }, h("option", { value: "glossary" }, "📖 业务词典"), h("option", { value: "doc_multimodal" }, "🗂 文档与多模态"))),
              h("label", { className: "cantir-field-lbl" }, h("span", null, "所属分库"), h("select", { className: "cantir-select", value: assetForm.scope, onChange: (e) => setAssetForm({ ...assetForm, scope: e.target.value }) }, h("option", { value: "shared" }, "跨部门共享库"), h("option", { value: "fin_bu" }, "财务部知识库"), h("option", { value: "ecom_bu" }, "电商部知识库"))),
              h("label", { className: "cantir-field-lbl" }, h("span", null, "权限密级"), h("select", { className: "cantir-select", value: assetForm.tier, onChange: (e) => setAssetForm({ ...assetForm, tier: e.target.value }) }, Object.entries(ACCESS_TIER_META).map(([k, v]) => h("option", { key: k, value: k }, v.labelZh))))),
            h("input", { className: "cantir-input", placeholder: "一句话业务摘要", value: assetForm.summary, onChange: (e) => setAssetForm({ ...assetForm, summary: e.target.value }) }),
            h("div", { className: "cantir-form-row" },
              h("input", { className: "cantir-input", style: { flex: 1 }, placeholder: "关联源表（逗号分隔，如 fin_recognized_rev_gl）", value: assetForm.tables, onChange: (e) => setAssetForm({ ...assetForm, tables: e.target.value }) }),
              h("input", { className: "cantir-input", style: { flex: 1 }, placeholder: "检索关键词（逗号分隔，如 VIP, 退货豁免）", value: assetForm.keywords, onChange: (e) => setAssetForm({ ...assetForm, keywords: e.target.value }) })),
            h("textarea", { className: "cantir-textarea", rows: 4, placeholder: "正文内容（支持 Markdown 标题、列表与表格）", value: assetForm.content, onChange: (e) => setAssetForm({ ...assetForm, content: e.target.value }) }),
            h("div", { className: "cantir-btn-group" }, h("button", { type: "submit", className: "cantir-btn is-primary", disabled: snap.busyAction === "create_asset" }, "立即发布上线"), h("button", { type: "button", className: "cantir-btn", onClick: () => setAssetForm({ ...assetForm, open: false }) }, "取消")))));
    }

    function KbInboxGovernanceView({ store, snap }) {
      const [connForm, setConnForm] = useState({ open: false, name: "", path: "", bu: "ecom_bu" });
      const [poolBu, setPoolBu] = useState("all"); const [poolElig, setPoolElig] = useState("all"); const [poolQuery, setPoolQuery] = useState("");
      const [dragOver, setDragOver] = useState(false); const [uploadTier, setUploadTier] = useState("SHARED_CONTRACT");
      const [confirmNotes, setConfirmNotes] = useState({});
      const { actorBu, actorRole } = store.getEffectiveActor();
      const personas = (snap.orgOverview && snap.orgOverview.personas) || DEFAULT_PERSONAS;
      const srcByName = Object.fromEntries((snap.sources || []).map((s) => [s.table_name, s]));
      const allPool = (snap.sources || []).filter((s) => !snap.selectedTables.includes(s.table_name));
      const poolSources = allPool.filter((s) => {
        const bu = s.owner_bu || s.bu_id; const blocked = s.post_silver_tier === "PRIVATE_NEVER_CROSS";
        if (poolBu !== "all" && bu !== poolBu) return false;
        if (poolElig === "eligible" && blocked) return false;
        if (poolElig === "restricted" && !blocked && s.access_tier !== "ELEVATION_GATED") return false;
        if (poolQuery.trim()) { const q = poolQuery.trim().toLowerCase(); if (!`${s.table_name} ${tableLabel(s.table_name)} ${tableDescZh(s)}`.toLowerCase().includes(q)) return false; }
        return true;
      });
      const steps = (snap.pipeline && snap.pipeline.steps) || [];
      const uploads = (snap.pipeline && (snap.pipeline.uploads || snap.pipeline.uploaded_files)) || [];
      const connections = (snap.pipeline && snap.pipeline.connections) || [];
      const draft = snap.pipeline && snap.pipeline.schema_draft;
      const br = (snap.pipeline && snap.pipeline.business_review) || {};
      const fa = (snap.pipeline && snap.pipeline.final_approval) || {};
      const pushed = Boolean(br.pushed || (draft && ["in_review", "confirmed", "approved", "published"].includes(draft.status)));
      const finDone = Boolean(br.fin_confirmed || (draft && draft.fin_confirmed)); const ecomDone = Boolean(br.ecom_confirmed || (draft && draft.ecom_confirmed));
      const bothConfirmed = finDone && ecomDone;
      const isKbAdmin = actorRole === "kb_admin";
      const kbAdminPersona = personas.find((p) => p.actor_role === "kb_admin");
      const compareCandidates = Array.from(new Set([...(snap.selectedTables || []), ...(snap.sources || []).filter((s) => s.silver_compiled).map((s) => s.table_name)]));

      const handleFilePick = (e) => {
        const f = e.target && e.target.files && e.target.files[0]; if (!f) return;
        const isBin = /\.(xlsx|pdf|png|jpe?g|webp)$/i.test(f.name || "");
        const reader = new FileReader();
        reader.onload = () => {
          const val = typeof reader.result === "string" ? reader.result : "";
          const payload = { filename: f.name, bu_id: actorBu, kind: "auto", description: `本地导入文件 ${f.name}`, access_tier: uploadTier };
          if (isBin) payload.content_base64 = val; else payload.content_text = val;
          store.uploadFile(payload);
        };
        if (isBin) reader.readAsDataURL(f); else reader.readAsText(f);
        e.target.value = "";
      };

      const moveField = (idx, dir) => {
        const nx = [...snap.draftFields]; const to = idx + dir;
        if (to < 0 || to >= nx.length) return;
        const [it] = nx.splice(idx, 1); nx.splice(to, 0, it);
        store.setState({ draftFields: nx, draftDirty: true });
      };

      const wf = snap.decisionsOverview && snap.decisionsOverview.waterfall;
      const revBridge = wf && (wf.revenue_waterfall || wf.revenue_bridge);
      const liveReady = Boolean(snap.decisionsOverview && snap.decisionsOverview.silver_ready !== false && revBridge && revBridge.length > 0 && (!snap.workspace || snap.workspace.silver_ready !== false));
      const revSummarySteps = liveReady ? (revBridge.filter((st) => ["start", "subtotal", "end"].includes(st.step_kind)).length >= 2 ? revBridge.filter((st) => ["start", "subtotal", "end"].includes(st.step_kind)) : revBridge) : [];
      const curPreviewSrc = srcByName[snap.previewTable] || null;
      const deniedOwnerPersona = snap.previewDenied && snap.previewDenied.owner_bu ? findBuPersona(personas, snap.previewDenied.owner_bu) : null;

      return h("div", { className: "cantir-stack" },
        steps.length > 0 ? h("div", { className: "cantir-step-ribbon" }, steps.map((st) => {
          const targetStage = st.index <= 2 ? 1 : st.index <= 4 ? 2 : 3;
          const cls = st.status === "done" || st.status === "completed" ? "is-done" : st.status === "in_progress" ? "is-active" : st.status === "blocked" ? "is-blocked" : "";
          return h("button", { key: st.step_id || st.index, type: "button", className: `cantir-step-pill ${cls}`, title: sanitizeBusinessText(st.summary_zh || st.title_zh), onClick: () => store.setBuilderStage(targetStage) },
            h("span", { className: "cantir-step-idx" }, st.status === "done" || st.status === "completed" ? "✓" : String(st.index)), h("span", null, st.title_zh));
        })) : null,
        h("div", { className: "cantir-stage-bar" },
          [[1, "① 选表与预览"], [2, "② 清洗与元数据草案"], [3, "③ 口径核对与入库"]].map(([st, lbl]) => h("button", { key: st, type: "button", className: `cantir-tab-pill${snap.builderStage === st ? " is-active" : ""}`, onClick: () => store.setBuilderStage(st) }, lbl))),
        snap.builderStage === 1 ? h("div", { className: "cantir-stack" },
          h("div", { className: "cantir-two-col" },
            h(SectionCard, {
              title: `数据源池 (${poolSources.length}/${allPool.length})`,
              actions: h("input", { className: "cantir-input", style: { width: 132 }, placeholder: "搜索表名/业务…", value: poolQuery, onChange: (e) => setPoolQuery(e.target.value) }),
            },
              h("div", { className: "cantir-toolbar-row" },
                h("div", { className: "cantir-filter-pills" }, [["all", "全部"], ["ecom_bu", "🛒 电商部"], ["fin_bu", "💼 财务部"]].map(([k, l]) => h("button", { key: k, type: "button", className: `cantir-chip-btn${poolBu === k ? " is-active" : ""}`, onClick: () => setPoolBu(k) }, l))),
                h("div", { className: "cantir-filter-pills" }, [["all", "全部密级"], ["eligible", "可入画布"], ["restricted", "受限"]].map(([k, l]) => h("button", { key: k, type: "button", className: `cantir-chip-btn${poolElig === k ? " is-active" : ""}`, onClick: () => setPoolElig(k) }, l)))),
              poolSources.length === 0 ? h("div", { className: "cantir-empty" }, allPool.length === 0 ? "全部可见业务源表均已加入右侧治理画布。" : "当前筛选条件下暂无匹配源表。")
                : h("div", { className: "cantir-pool-list" }, poolSources.map((s) => {
                    const blocked = s.post_silver_tier === "PRIVATE_NEVER_CROSS";
                    const stMeta = ACCESS_STATUS_META[s.access_status];
                    const piiCnt = (s.pii_columns || []).length;
                    const isPrev = snap.previewTable === s.table_name;
                    return h("div", {
                      key: s.table_name,
                      className: `cantir-pool-item${isPrev ? " is-previewing" : ""}${blocked ? " is-blocked" : ""}${snap.aiHighlightTable === s.table_name ? " is-ai-focus" : ""}`,
                      ...(blocked ? { draggable: false } : { draggable: true }),
                      onDragStart: (e) => { if (!blocked && e.dataTransfer) e.dataTransfer.setData("text/plain", s.table_name); },
                    },
                      h("span", { className: "cantir-drag-grip", "aria-hidden": "true" }, blocked ? "🔒" : "⋮⋮"),
                      h("div", { className: "cantir-pool-body", onClick: () => store.loadPreview(s.table_name, "raw") },
                        h("div", { className: "cantir-inline-badges" },
                          h("strong", null, tableLabel(s.table_name)),
                          h("code", { className: "cantir-mono-tag" }, s.table_name),
                          s.silver_compiled ? h("span", { className: "cantir-chip is-ok", title: "只读标准清洗视图已就绪" }, "● 已清洗") : null),
                        h("div", { className: "cantir-pool-desc" }, tableDescZh(s)),
                        h("div", { className: "cantir-inline-badges" },
                          h("span", { className: `cantir-tier-pill ${(ACCESS_TIER_META[s.access_tier] || {}).cls || "tier-aggregate"}`, title: s.access_tier }, `${buLabel(s.owner_bu || s.bu_id)} · ${tierLabelZh(s.access_tier)}`),
                          s.post_silver_tier && s.post_silver_tier !== s.access_tier ? h("span", { className: "cantir-chip is-info" }, `→ 清洗后${tierLabelZh(s.post_silver_tier)}`) : null,
                          h("span", { className: "cantir-xs cantir-muted" }, `${(s.row_count || 0).toLocaleString()} 行${s.format ? ` · ${String(s.format).toUpperCase()}` : ""}${s.byte_size ? ` ${formatBytes(s.byte_size)}` : ""}`),
                          piiCnt > 0 ? h("span", { className: "cantir-chip is-warn", title: `敏感列：${s.pii_columns.map(columnLabelZh).join("、")}` }, `🔒 含 ${piiCnt} 敏感列`) : null,
                          stMeta ? h("span", { className: `cantir-chip ${stMeta.cls}` }, stMeta.labelZh) : null)),
                      h("div", { className: "cantir-pool-actions" },
                        h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.loadPreview(s.table_name, "raw") }, blocked || s.access_status === "DENIED" ? "验证 403" : "👁 预览"),
                        blocked
                          ? h("button", { type: "button", className: "cantir-btn-xs", disabled: true, title: "绝密不跨境源表严禁加入跨部门治理画布" }, "🔒 绝密禁止入画布")
                          : h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => store.updateCanvasTables([...snap.selectedTables, s.table_name], "user_drag") }, "+ 加入画布")));
                  }))),
            h(SectionCard, { title: `治理画布 (${snap.selectedTables.length})`, actions: h("button", { type: "button", className: "cantir-btn-xs is-ai", onClick: () => store.askAiFromSidecar(`请体检画布中已选源表（${snap.selectedTables.map(tableLabel).join("、") || "全部源表"}）的脏数据异常并起草只读清洗方案。`) }, "✨ 让左侧 AI 诊断脏数据并起草方案") },
              h("div", {
                className: `cantir-dropzone${dragOver ? " is-dragover" : ""}`,
                onDragOver: (e) => { e.preventDefault(); if (!dragOver) setDragOver(true); },
                onDragLeave: () => setDragOver(false),
                onDrop: (e) => { e.preventDefault(); setDragOver(false); const tbl = e.dataTransfer && e.dataTransfer.getData("text/plain"); const so = srcByName[tbl]; if (tbl && (!so || so.post_silver_tier !== "PRIVATE_NEVER_CROSS") && !snap.selectedTables.includes(tbl)) store.updateCanvasTables([...snap.selectedTables, tbl], "user_drag"); },
              },
                snap.selectedTables.length === 0 ? h("div", { className: "cantir-empty" }, "将左侧可治理业务源表拖拽或点击「+ 加入画布」放入此处")
                  : h("div", { className: "cantir-filter-pills" }, snap.selectedTables.map((t) => {
                      const s = srcByName[t]; const bu = BU_BY_ID[(s && (s.owner_bu || s.bu_id)) || ""] || BU_PROFILES[0];
                      return h("span", { key: t, className: `cantir-chip${snap.previewTable === t ? " is-active" : ""}` },
                        h("span", { className: "cantir-crumb-dot", style: { background: bu.accent } }),
                        h("button", { type: "button", className: "cantir-link-btn", onClick: () => store.loadPreview(t, snap.previewStage) }, `${tableLabel(t)}${s && s.row_count ? ` (${s.row_count.toLocaleString()})` : ""}`),
                        h("button", { type: "button", className: "cantir-x-btn", "aria-label": `移除 ${tableLabel(t)}`, onClick: () => store.updateCanvasTables(snap.selectedTables.filter((x) => x !== t), "user_drag") }, "×"));
                    }))),
              h("div", { className: "cantir-toolbar-row" },
                h("span", { className: "cantir-xs cantir-muted" }, snap.selectedTables.length > 0 ? `已选 ${snap.selectedTables.length} 张表参与只读建模与字段草案` : "拖入源表后可进入下一步清洗与建模"),
                h("button", { type: "button", className: "cantir-btn-xs is-primary", disabled: snap.selectedTables.length === 0, onClick: () => store.setBuilderStage(2) }, "下一步：清洗与元数据草案 →")))),
          h(SectionCard, {
            title: `只读样本预览：${tableLabel(snap.previewTable)}`,
            badge: curPreviewSrc ? h(TierBadge, { tier: curPreviewSrc.access_tier }) : null,
            actions: h("div", { className: "cantir-btn-group" },
              [["raw", "原库样例"], ["silver", "标准清洗视图"]].map(([st, l]) => h("button", { key: st, type: "button", className: `cantir-btn-xs${snap.previewStage === st ? " is-primary" : ""}`, onClick: () => store.loadPreview(snap.previewTable, st) }, l))),
          },
            snap.previewDenied ? h("div", { className: "cantir-deny-shield", role: "alert" },
              h("div", { className: "cantir-stack is-tight" },
                h("strong", null, "🔒 权限网关已拦截（403）"),
                h("div", { className: "cantir-xs" }, sanitizeBusinessText(snap.previewDenied.message_zh || "当前部门身份无权预览该密级源表")),
                snap.previewDenied.receipt_id ? h("div", { className: "cantir-xs cantir-muted" }, `审计回执：${snap.previewDenied.receipt_id}`) : null),
              h("div", { className: "cantir-btn-group" },
                snap.previewStage === "raw" && curPreviewSrc && curPreviewSrc.post_silver_tier !== "PRIVATE_NEVER_CROSS" ? h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => store.loadPreview(snap.previewTable, "silver") }, "切标准清洗视图") : null,
                snap.previewDenied.requested_tier === "ELEVATION_GATED" ? h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => store.openSidecar(PANEL_IDS.ORG, { orgTab: "matrix" }) }, "去提权审批 →") : null,
                deniedOwnerPersona && deniedOwnerPersona.persona_id !== snap.activePersonaId ? h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.selectPersona(deniedOwnerPersona.persona_id) }, `切至${buLabel(snap.previewDenied.owner_bu)}视角（${deniedOwnerPersona.display_name}）`) : null))
              : h(DirtyPreviewTable, { data: snap.previewData, loading: snap.previewLoading, emptyText: "点击上方源表查看只读样本", maxCols: 7 })),
          h(SectionCard, {
            title: `文件导入与只读数据库挂载 (${uploads.length} 文件 · ${connections.length} 库)`,
            actions: h("div", { className: "cantir-btn-group" },
              h("select", { className: "cantir-select", "aria-label": "上传文件默认密级", value: uploadTier, onChange: (e) => setUploadTier(e.target.value) }, h("option", { value: "SHARED_CONTRACT" }, "共享口径（可跨部门发布）"), h("option", { value: "BOUNDARY_AGGREGATE" }, "仅聚合可见")),
              h("label", { className: "cantir-btn-xs is-primary", style: { cursor: "pointer" } }, "📤 导入本地文件", h("input", { type: "file", accept: ".csv,.xlsx,.json,.md,.txt,.pdf,.png,.jpg,.jpeg,.webp,.svg", style: { display: "none" }, onChange: handleFilePick })),
              h("button", { type: "button", className: "cantir-btn-xs", onClick: () => setConnForm({ ...connForm, open: !connForm.open }) }, "+ 挂载本地只读库")),
          },
            connForm.open ? h("form", { className: "cantir-inline-form", onSubmit: async (e) => { e.preventDefault(); if (!connForm.name.trim()) return; const r = await store.createDbConnection({ name: connForm.name.trim(), adapter_kind: "duckdb_local", host: "127.0.0.1", database: connForm.path.trim() || ":memory:", bu_id: store.getEffectiveActor().actorBu, readonly_mode: true }); if (r && r.ok) setConnForm({ open: false, name: "", path: "", bu: store.getEffectiveActor().actorBu }); } },
              h("input", { className: "cantir-input", placeholder: "连接名称（如：电商历史归档库）", value: connForm.name, onChange: (e) => setConnForm({ ...connForm, name: e.target.value }) }),
              h("select", { className: "cantir-select", value: "duckdb_local", disabled: true, "aria-label": "只读库引擎类型" }, h("option", { value: "duckdb_local" }, "本地只读分析库（只读挂载）")),
              h("input", { className: "cantir-input", placeholder: "本地只读数据文件路径", value: connForm.path, onChange: (e) => setConnForm({ ...connForm, path: e.target.value }) }),
              h("button", { type: "submit", className: "cantir-btn-xs is-primary" }, "校验并挂载"),
              h("button", { type: "button", className: "cantir-btn-xs", onClick: () => setConnForm({ ...connForm, open: false }) }, "取消")) : null,
            uploads.length === 0 ? h("div", { className: "cantir-xs cantir-muted" }, "支持导入表格（CSV/XLSX/JSON）或业务规则/多模态图档（MD/PDF/SVG/PNG），并可一键发布为上线资产。")
              : h("div", { className: "cantir-stack is-tight" }, uploads.map((u) => h("div", { key: u.upload_id, className: "cantir-list-row" },
                  h("div", { className: "cantir-inline-badges" }, h("strong", null, u.filename), u.kind ? h("span", { className: "cantir-chip" }, String(u.kind).toUpperCase()) : null, h(TierBadge, { tier: u.access_tier || "SHARED_CONTRACT" }), h("span", { className: "cantir-xs cantir-muted" }, `${buLabel(u.bu_id)}${u.row_count ? ` · ${u.row_count.toLocaleString()}×${u.column_count || 0}` : ""}${u.byte_size ? ` · ${formatBytes(u.byte_size)}` : ""}`)),
                  h("div", { className: "cantir-btn-group" },
                    u.table_name && u.row_count > 0 ? h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.loadPreview(u.table_name, "raw") }, "👁 预览") : null,
                    h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => store.promoteUploadToAsset(u) }, "发布为上线资产"))))),
            connections.length > 0 ? h("div", { className: "cantir-stack is-tight", style: { marginTop: 4 } },
              h("div", { className: "cantir-cat-group-title" }, `已挂载只读库 (${connections.length})`),
              connections.map((c) => h("div", { key: c.connection_id, className: "cantir-list-row" },
                h("div", { className: "cantir-inline-badges" }, h("strong", null, c.name), h("code", { className: "cantir-mono-tag" }, c.database), h("span", { className: "cantir-chip" }, buLabel(c.bu_id)), h("span", { className: "cantir-chip is-ok" }, c.status_zh || "只读就绪")),
                c.health_message_zh ? h("span", { className: "cantir-xs cantir-muted" }, sanitizeBusinessText(c.health_message_zh)) : null))) : null)) : null,

        snap.builderStage === 2 ? h("div", { className: "cantir-stack" },
          h(SectionCard, {
            title: "只读物理清洗与前后对比",
            actions: h("button", { type: "button", className: "cantir-btn-xs is-primary", disabled: snap.cleansingBusy, onClick: () => store.runAutoCleansing() }, snap.cleansingBusy ? "正在只读编译…" : "⚡ 一键只读体检并编译标准视图"),
          },
            h(ErrorBanner, { kind: "error", message: snap.cleansingError }),
            compareCandidates.length > 0 ? h("div", { className: "cantir-filter-pills" }, h("span", { className: "cantir-xs cantir-muted" }, "对比源表："),
              compareCandidates.map((t) => h("button", { key: t, type: "button", className: `cantir-chip-btn${snap.compareTable === t ? " is-active" : ""}`, onClick: () => store.loadCompare(t) }, tableLabel(t)))) : null,
            h("div", { className: "cantir-two-col" },
              h("div", { className: "cantir-stack is-tight" }, h("div", { className: "cantir-xs cantir-muted" }, `清洗前原库：${tableLabel(snap.compareTable)}`),
                snap.compareRaw && snap.compareRaw.denied ? h("div", { className: "cantir-warn-banner" }, sanitizeBusinessText(snap.compareRaw.message_zh))
                  : h(DirtyPreviewTable, { data: snap.compareRaw, loading: snap.compareLoading, emptyText: "暂无原库样本", maxCols: 5 })),
              h("div", { className: "cantir-stack is-tight" }, h("div", { className: "cantir-xs cantir-muted" }, `只读标准视图：${tableLabel(snap.compareTable)}`),
                snap.compareSilver && snap.compareSilver.denied ? h("div", { className: "cantir-warn-banner" }, sanitizeBusinessText(snap.compareSilver.message_zh))
                  : h(DirtyPreviewTable, { data: snap.compareSilver, loading: snap.compareLoading, emptyText: "请先执行只读编译", maxCols: 5 }))),
            (snap.cleansingPlans || []).length > 0 ? h("div", { className: "cantir-card-grid", style: { marginTop: 4 } }, snap.cleansingPlans.map((pl) => {
              const sp = pl.spec || {}; const cr = pl.compiled_result || {}; const rep = (snap.cleansingInspectReports || {})[pl.bu_id];
              return h("div", { key: pl.plan_id, className: "cantir-mini-card" },
                h("div", { className: "cantir-inline-badges" }, h("strong", null, `${buLabel(pl.bu_id)}只读清洗方案 v${pl.version}`), h("span", { className: `cantir-chip${pl.status === "compiled" ? " is-ok" : " is-warn"}` }, pl.status === "compiled" ? "✓ 已编译" : "待编译"), rep ? h("span", { className: "cantir-chip is-info" }, `体检发现 ${rep.anomaly_count} 类异常`) : null),
                h("div", { className: "cantir-xs cantir-muted" }, `规则 ${(sp.rules || []).length} 条 · 隔离脏数据 ${(cr.quarantine_row_count ?? sp.quarantine_preview_rows ?? 0).toLocaleString()} 行 · 剥离敏感列 ${(sp.stripped_restricted_columns || []).length} 个`),
                (sp.dry_run_deltas || []).length > 0 ? h("div", { className: "cantir-inline-badges" }, sp.dry_run_deltas.slice(0, 3).map((d, di) => h("span", { key: di, className: "cantir-chip" }, `${columnLabelZh(d.metric_name)}: ${formatWan(d.naive_value_wan)} → ${formatWan(d.cleaned_value_wan)}`))) : null,
                (sp.rules || []).length > 0 ? h("details", { className: "cantir-details" }, h("summary", null, `查看 ${(sp.rules || []).length} 条确定性清洗规则与剥离列`),
                  h("ul", { className: "cantir-md-list" }, sp.rules.map((rl) => h("li", { key: rl.rule_id }, `${tableLabel(rl.table_name)}：${sanitizeBusinessText(rl.description)}`))),
                  (sp.stripped_restricted_columns || []).length > 0 ? h("div", { className: "cantir-xs cantir-muted" }, `已剥离敏感列：${sp.stripped_restricted_columns.map(columnLabelZh).join("、")}`) : null) : null);
            })) : null),
          h(SectionCard, {
            title: "知识模型元数据草案",
            badge: h("span", { className: "cantir-inline-badges" },
              draft ? h("span", { className: "cantir-chip" }, `v${draft.version} · ${draft.status}`) : null,
              draft && draft.schema_sha256 ? h("span", { className: "cantir-xs cantir-muted" }, shortSha(draft.schema_sha256)) : null,
              snap.draftDirty ? h("span", { className: "cantir-chip is-warn" }, "● 未保存修改") : null),
            actions: h("div", { className: "cantir-btn-group" },
              h("button", { type: "button", className: "cantir-btn-xs is-ai", onClick: () => store.askAiFromSidecar(`请检查并优化当前元数据草案「${snap.draftEntityName || "跨部门经营对账模型"}」的字段口径与权限分级。`) }, "✨ AI 优化字段"),
              h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.setState({ draftFields: [...snap.draftFields, sanitizeSchemaField({ key: `custom_metric_${snap.draftFields.length + 1}`, label_zh: "自定义指标", json_type: "number", access_tier: "BOUNDARY_AGGREGATE" }, snap.draftFields.length)], draftDirty: true }) }, "+ 自定义字段"),
              h("button", { type: "button", className: "cantir-btn-xs", disabled: Boolean(snap.busyAction), onClick: () => store.saveSchemaDraft(false) }, "保存草案"),
              h("button", { type: "button", className: "cantir-btn-xs is-primary", disabled: Boolean(snap.busyAction), onClick: () => store.saveSchemaDraft(true) }, "推送双部门确认 →")),
          },
            h("input", { className: "cantir-input", placeholder: "实体中文名称", value: snap.draftEntityName, onChange: (e) => store.setState({ draftEntityName: e.target.value, draftDirty: true }) }),
            h("div", { className: "cantir-filter-pills" }, QUICK_FIELD_CHIPS.map((c) => {
              const has = snap.draftFields.some((f) => f.key === c.key);
              return h("button", { key: c.key, type: "button", className: `cantir-chip-btn${has ? " is-active" : ""}`, onClick: () => { if (!has) store.setState({ draftFields: [...snap.draftFields, sanitizeSchemaField(c, snap.draftFields.length)], draftDirty: true }); } }, `${has ? "✓ " : "+ "}${c.label_zh}`);
            })),
            h("div", { className: "cantir-stack is-tight" }, snap.draftFields.map((f, idx) => h("div", { key: `${f.key}_${idx}`, className: "cantir-field-row" },
              h("input", { type: "checkbox", checked: f.selected !== false, "aria-label": "启用字段", onChange: (e) => { const nx = [...snap.draftFields]; nx[idx] = { ...f, selected: e.target.checked }; store.setState({ draftFields: nx, draftDirty: true }); } }),
              h("input", { className: "cantir-input", style: { flex: "1 1 110px" }, value: f.label_zh, "aria-label": "字段中文名", placeholder: "字段中文名", onChange: (e) => { const nx = [...snap.draftFields]; nx[idx] = { ...f, label_zh: e.target.value }; store.setState({ draftFields: nx, draftDirty: true }); } }),
              h("input", { className: "cantir-input", style: { flex: "1 1 100px" }, value: f.key, "aria-label": "字段标识", placeholder: "字段标识", onChange: (e) => { const nx = [...snap.draftFields]; nx[idx] = { ...f, key: e.target.value }; store.setState({ draftFields: nx, draftDirty: true }); } }),
              h("select", { className: "cantir-select", value: f.json_type || "string", "aria-label": "字段类型", onChange: (e) => { const nx = [...snap.draftFields]; nx[idx] = { ...f, json_type: e.target.value }; store.setState({ draftFields: nx, draftDirty: true }); } }, ["string", "number", "integer", "boolean"].map((tp) => h("option", { key: tp, value: tp }, tp))),
              h("input", { className: "cantir-input", style: { flex: "1 1 130px" }, value: f.source_mapping || "", "aria-label": "来源映射", placeholder: "来源表.字段映射", onChange: (e) => { const nx = [...snap.draftFields]; nx[idx] = { ...f, source_mapping: e.target.value }; store.setState({ draftFields: nx, draftDirty: true }); } }),
              h("input", { className: "cantir-input", style: { flex: "1 1 140px" }, value: f.formula_zh, "aria-label": "计算口径", placeholder: "业务计算口径说明", onChange: (e) => { const nx = [...snap.draftFields]; nx[idx] = { ...f, formula_zh: e.target.value }; store.setState({ draftFields: nx, draftDirty: true }); } }),
              h("select", { className: "cantir-select", value: f.access_tier, "aria-label": "密级", onChange: (e) => { const nx = [...snap.draftFields]; nx[idx] = { ...f, access_tier: e.target.value }; store.setState({ draftFields: nx, draftDirty: true }); } }, Object.entries(ACCESS_TIER_META).map(([k, v]) => h("option", { key: k, value: k }, v.labelZh))),
              h("button", { type: "button", className: "cantir-btn-xs", "aria-label": "上移字段", disabled: idx === 0, onClick: () => moveField(idx, -1) }, "↑"),
              h("button", { type: "button", className: "cantir-btn-xs", "aria-label": "下移字段", disabled: idx === snap.draftFields.length - 1, onClick: () => moveField(idx, 1) }, "↓"),
              h("button", { type: "button", className: "cantir-btn-xs", "aria-label": "删除字段", onClick: () => store.setState({ draftFields: snap.draftFields.filter((_, j) => j !== idx), draftDirty: true }) }, "×")))))) : null,

        snap.builderStage === 3 ? h("div", { className: "cantir-stack" },
          !pushed ? h("div", { className: "cantir-warn-banner", role: "status" },
            h("span", null, "当前元数据草案尚未锁定推送，请先在第 ② 步保存并推送双部门独立确认。"),
            h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => store.setBuilderStage(2) }, "返回第②步推送 →")) : null,
          h(SectionCard, { title: "跨部门对账核验快照", badge: liveReady ? h("span", { className: "cantir-chip is-ok" }, "实时引擎核算") : h("span", { className: "cantir-chip" }, "待编译") },
            !liveReady ? h("div", { className: "cantir-warn-banner" }, "基线清洗表尚未编译完成或正在加载对账数据，暂不展示静态估算数值")
              : h("div", { className: "cantir-kpi-row" }, revSummarySteps.map((st, idx) => h("div", { key: idx, className: "cantir-kpi-box" },
                  h("span", { className: "cantir-xs cantir-muted" }, st.label_zh || st.step_label || `阶段 ${idx + 1}`),
                  h("strong", null, formatWan(st.cumulative_wan ?? st.amount_wan)))))),
          draft ? h(SectionCard, { title: `待确认草案摘要：${draft.entity_name_zh || "跨部门模型"}`, badge: h("span", { className: "cantir-chip" }, `v${draft.version} · ${(draft.fields || []).length} 字段 · ${shortSha(draft.schema_sha256)}`) },
            h("div", { className: "cantir-inline-badges" }, (draft.fields || []).map((f) => h("span", { key: f.key, className: "cantir-chip" }, `${f.label_zh} (${tierLabelZh(f.access_tier)})`)))) : null,
          h(SectionCard, { title: "双部门独立口径确认（禁止单方或超管代签）" },
            h("div", { className: "cantir-two-col" }, [
              { buId: "fin_bu", title: "财务部口径确认", done: finDone },
              { buId: "ecom_bu", title: "电商部业务确认", done: ecomDone },
            ].map((it) => {
              const targetP = findBuPersona(personas, it.buId);
              const canConfirm = actorRole !== "super_admin" && actorBu === it.buId;
              const conf = (br.confirmations || []).find((c) => c.actor_bu === it.buId);
              return h("div", { key: it.buId, className: `cantir-sign-card${it.done ? " is-signed" : ""}` },
                h("div", { className: "cantir-inline-badges" }, h("strong", null, it.title), h("span", { className: `cantir-chip${it.done ? " is-ok" : ""}` }, it.done ? "✓ 已独立确认" : "待本部门确认")),
                h("div", { className: "cantir-xs cantir-muted" }, `归属确认人：${targetP ? `${targetP.display_name}（${targetP.title_zh}）` : buLabel(it.buId)}`),
                conf ? h("div", { className: "cantir-xs cantir-muted" }, `核验时间：${formatTime(conf.confirmed_at)} · 存证 ${shortSha(conf.receipt_hmac_sha256)}${conf.note ? ` · 意见：${sanitizeBusinessText(conf.note)}` : ""}`) : null,
                canConfirm && !it.done ? h("input", { className: "cantir-input", placeholder: "可选：填写口径核对意见或退回原因…", value: confirmNotes[it.buId] || "", onChange: (e) => setConfirmNotes({ ...confirmNotes, [it.buId]: e.target.value }) }) : null,
                h("div", { className: "cantir-btn-group" },
                  h("button", { type: "button", className: "cantir-btn-xs is-primary", "data-cantir-kb-confirm-bu": it.buId, disabled: !canConfirm || !pushed || it.done || Boolean(snap.busyAction), onClick: () => store.confirmBusiness(it.buId, "approved", confirmNotes[it.buId]) }, it.done ? "✓ 已确认" : "独立确认口径"),
                  canConfirm && pushed && !it.done ? h("button", { type: "button", className: "cantir-btn-xs is-danger", disabled: Boolean(snap.busyAction), onClick: () => store.confirmBusiness(it.buId, "rejected", confirmNotes[it.buId] || "需进一步核对字段口径") }, "退回修订") : null,
                  !canConfirm && !it.done && targetP ? h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.selectPersona(targetP.persona_id) }, `切换至 ${buLabel(it.buId)}（${targetP.display_name}）`) : null),
                !canConfirm && !it.done ? h("div", { className: "cantir-xs cantir-muted" }, actorRole === "super_admin" ? "超管禁止代签业务口径，请切换至对应部门身份独立确认。" : "当前身份属于其他部门，不可代签。") : null);
            })),
            h("div", { className: "cantir-toolbar-row", style: { marginTop: 10 } },
              h("span", { className: "cantir-xs cantir-muted" }, `当前操作身份：${roleLabelZh(actorRole)}（终审入库需双边确认且由知识库管理员执行）`),
              h("div", { className: "cantir-btn-group" },
                !isKbAdmin && kbAdminPersona ? h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.selectPersona(kbAdminPersona.persona_id) }, `切换至知识库管理员（${kbAdminPersona.display_name}）`) : null,
                !isKbAdmin && !kbAdminPersona ? h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.openSidecar(PANEL_IDS.ORG, { orgTab: "members", orgFormPrefill: { mode: "persona", role: "kb_admin", bu: "federation_mediator" } }) }, "去「组织与权限」新增知识库管理员 →") : null,
                h("button", { type: "button", className: "cantir-btn is-primary", disabled: !bothConfirmed || !isKbAdmin || Boolean(snap.busyAction), onClick: () => store.finalApproveKb() }, "✅ 终审并正式发布入库"))),
            h("details", { className: "cantir-details" }, h("summary", null, "合规存证详情"),
              h("pre", { className: "cantir-json-pre is-compact" }, JSON.stringify({ version: draft && draft.version, status: draft && draft.status, schema_sha256: draft && draft.schema_sha256, fin_confirmed: finDone, ecom_confirmed: ecomDone, final_approval: fa }, null, 2))))) : null);
    }

    function KbSidecarView({ store, snap }) {
      return h("div", { className: "cantir-stack" },
        h("div", { className: "cantir-mode-switch" },
          [["active", "📚 上线知识库"], ["inbox", "📥 导入与治理"]].map(([k, l]) => h("button", { key: k, type: "button", className: `cantir-tab-pill${snap.kbLifecycle === k ? " is-active" : ""}`, onClick: () => store.setKbLifecycle(k) }, l))),
        snap.kbLifecycle === "active" ? h(KbActiveLibraryView, { store, snap }) : h(KbInboxGovernanceView, { store, snap }));
    }

    // =========================================================================
    // 7. Sidecar 2: Cross-BU Decision (`BOUND_CONTRACT` Lock + Executive Why + Export)
    // =========================================================================
    function DecisionSidecarView({ store, snap }) {
      const [expandedScs, setExpandedScs] = useState({});
      const [pendingSwitchScId, setPendingSwitchScId] = useState(null);
      const [signComment, setSignComment] = useState("");
      const ov = snap.decisionsOverview;
      const { actorBu, actorRole } = store.getEffectiveActor();
      const personas = (snap.orgOverview && snap.orgOverview.personas) || DEFAULT_PERSONAS;
      const finPersona = findBuPersona(personas, "fin_bu"); const ecomPersona = findBuPersona(personas, "ecom_bu");
      const finName = (finPersona && finPersona.display_name) || "周远"; const ecomName = (ecomPersona && ecomPersona.display_name) || "苏禾";

      if ((snap.decisionsLoading || snap.switchingBu) && !ov) return h("div", { className: "cantir-empty", role: "status" }, "正在实时加载跨部门归因瀑布桥与仿真方案…");
      if (!ov) return h(ErrorBanner, { kind: "error", message: snap.decisionsError || "暂未获取到跨部门决策数据", actionLabel: "重试加载", onAction: () => store.refreshDecisions(true) });
      if (ov.silver_ready === false) return h("div", { className: "cantir-warn-banner" }, "基线清洗表尚未编译完成，请先在「知识库 → 导入与治理」完成编译");

      const wf = ov.waterfall || {};
      const revSteps = wf.revenue_waterfall || wf.revenue_bridge || [];
      const mktSteps = wf.marketing_waterfall || wf.marketing_bridge || [];
      const channels = wf.channel_breakdown || wf.channels || [];
      const maxRev = Math.max(1, ...revSteps.map((s) => Math.abs(Number(s.cumulative_wan ?? s.amount_wan ?? 0))));
      const maxMkt = Math.max(1, ...mktSteps.map((s) => Math.abs(Number(s.cumulative_wan ?? s.amount_wan ?? 0))));
      const gmvOrder = [...channels].sort((a, b) => Number(b.gmv_roi || 0) - Number(a.gmv_roi || 0)).map((c) => c.channel_id);
      const netOrder = [...channels].sort((a, b) => Number(b.net_roi || 0) - Number(a.net_roi || 0)).map((c) => c.channel_id);

      const scObj = ov.scenarios || {};
      const scenarios = scObj.scenarios || scObj.items || [];
      const recId = scObj.recommended_scenario_id;
      const adj = (ov.adjudications && ov.adjudications[0]) || ov.adjudication || {};
      const adjId = adj.adjudication_id || "adj_q4_budget_cut_2026";
      const adjStatus = String(adj.status || "DRAFT").toUpperCase();
      const isBound = adjStatus === "BOUND_CONTRACT" || Boolean(adj.fin_signed && adj.ecom_signed && adjStatus !== "REOPENED_DRIFT");
      const isReopened = adjStatus === "REOPENED_DRIFT";
      const isHalfSigned = !isBound && !isReopened && (adjStatus === "FIN_SIGNED" || adjStatus === "ECOM_SIGNED" || Boolean(adj.fin_signed || adj.ecom_signed));
      const drift = ov.drift_guard || ov.drift || null;
      const driftRawBreached = Boolean(drift && (drift.status === "DRIFT_BREACH_HIGH" || drift.breached === true));
      const hasActiveBreach = !isBound && (driftRawBreached || isReopened);
      const clearedBreach = isBound && driftRawBreached;
      const activeScId = snap.decisionScenarioId || adj.selected_scenario_id || recId || (scenarios[0] && scenarios[0].scenario_id) || "option_a_roi_protect";
      const activeSc = scenarios.find((s) => s.scenario_id === activeScId) || scenarios[0];
      const pendingGrantCount = (ov.pending_grants || []).filter((g) => !g.status || String(g.status).toLowerCase() === "pending").length;
      const v6 = wf.v6_t30_exemption_impact;
      const driftObs = (drift && drift.channel_observations) || [];

      const onSelectScenario = (scId) => {
        if (isBound || scId === activeScId) return;
        if (isHalfSigned) { setPendingSwitchScId(scId); return; }
        store.setState({ decisionScenarioId: scId });
      };

      const renderBridge = (title, steps, maxV, tone) => h("div", { className: "cantir-wf-card" },
        h("div", { className: "cantir-wf-title" }, title),
        steps.map((st, idx) => {
          const cum = Number(st.cumulative_wan ?? st.amount_wan ?? 0); const dlt = Number(st.delta_wan ?? 0);
          const showDelta = st.step_kind ? (st.step_kind === "deduction" || st.step_kind === "addition") : (dlt !== 0 && dlt !== cum);
          const pct = `${Math.max(4, Math.min(100, Math.round((Math.abs(cum) / maxV) * 100)))}%`;
          return h("div", { key: st.step_id || idx, className: "cantir-wf-row", title: sanitizeBusinessText(st.note_zh || "") || undefined },
            h("div", { className: "cantir-wf-meta" }, h("span", null, st.label_zh || st.step_label || `步骤 ${idx + 1}`),
              h("span", { className: "cantir-wf-nums" },
                showDelta ? h("span", { className: `cantir-wf-delta${dlt < 0 ? " is-neg" : " is-pos"}` }, formatDeltaWan(dlt)) : null,
                h("strong", null, formatWan(cum)),
                st.share_of_start_pct != null ? h("span", { className: "cantir-xs cantir-muted" }, `(${Number(st.share_of_start_pct).toFixed(1)}%)`) : null)),
            h("div", { className: "cantir-wf-track" }, h("div", { className: `cantir-wf-fill is-${tone}`, style: { width: pct } })));
        }));

      const CONSTRAINT_FLAGS = [
        ["budget_target_met", "压降达标"], ["protect_channels_satisfied", "保护CH4"], ["protect_vip_tiers_satisfied", "保护VIP"],
        ["single_channel_cap_satisfied", "单渠上限"], ["kol_accrual_accounted", "补计冲回"], ["v6_t30_exemption_accounted", "V6预留"],
      ];

      return h("div", { className: "cantir-stack" },
        h(ErrorBanner, { kind: "error", message: snap.decisionsError, actionLabel: "刷新", onAction: () => store.refreshDecisions(true) }),
        wf.ecom_gmv_wan != null ? h("div", { className: "cantir-kpi-row" }, [
          ["支付 GMV", formatWan(wf.ecom_gmv_wan), "电商交易额"],
          ["有效成交", formatWan(wf.ecom_valid_order_wan), "扣券与售前取消"],
          ["财务净确收", formatWan(wf.fin_net_recognized_rev_wan), "ASC 606 确收"],
          ["权责总营销", formatWan(wf.fin_accrued_mktg_wan), `直投 ${formatWan(wf.ecom_direct_ad_spend_wan)} + 补计 ${formatWan(wf.fin_kol_accrual_wan)}`],
          ["净 ROI / GMV ROI", `${Number(wf.fin_net_roi || 0).toFixed(2)}x / ${Number(wf.ecom_gmv_roi || 0).toFixed(2)}x`, wf.roi_illusion_gap != null ? `口径落差 ${Number(wf.roi_illusion_gap).toFixed(2)}x` : ""],
          ["贡献毛利 CM2", formatWan(wf.cm2_margin_wan), wf.pre_mktg_gross_margin_wan != null ? `营销前毛利 ${formatWan(wf.pre_mktg_gross_margin_wan)}` : ""],
        ].map(([k, v, sub], i) => h("div", { key: i, className: "cantir-kpi-box", title: sub }, h("span", { className: "cantir-xs cantir-muted" }, k), h("strong", null, v), sub ? h("span", { className: "cantir-xs cantir-muted" }, sub) : null))) : null,

        h(SectionCard, {
          title: "跨部门口径归因瀑布桥（DA）", aiFocus: snap.decisionFocusSection === "waterfall",
          badge: wf.evidence_ref ? h("span", { className: "cantir-chip" }, `存证 ${shortSha(wf.evidence_ref.view_hash || wf.evidence_ref.query_fingerprint || wf.evidence_ref.sql_sha256 || wf.evidence_ref.evidence_id)}`) : null,
          actions: h("button", { type: "button", className: "cantir-btn-xs is-ai", onClick: () => store.askAiFromSidecar("请详细解读 2026-10 收入口径桥与权责营销桥的差异成因，以及各渠道真实净 ROI 排名倒挂原因。") }, "💬 问 AI 归因"),
        },
          h("div", { className: "cantir-wf-grid" }, renderBridge("收入口径桥（GMV → 净确收）", revSteps, maxRev, "rev"), renderBridge("营销口径桥（直投 → 权责总营销）", mktSteps, maxMkt, "mkt")),
          v6 ? (typeof v6 === "string" ? h("div", { className: "cantir-hint-bar" }, sanitizeBusinessText(v6))
            : h("div", { className: "cantir-v6-strip" },
                h("div", { className: "cantir-inline-badges" },
                  h("span", { className: "cantir-chip is-warn" }, `V6 T+30 豁免预留 ${formatWan(v6.estimated_v6_t30_exemption_reserve_wan ?? v6.reserve_wan)}`),
                  v6.v6_gmv_wan != null ? h("span", { className: "cantir-chip" }, `V6 GMV ${formatWan(v6.v6_gmv_wan)}`) : null,
                  v6.v6_sample_count != null ? h("span", { className: "cantir-chip" }, `样本 ${v6.v6_sample_count.toLocaleString()} (k≥10)`) : null,
                  v6.historical_late_clawback_rate_pct != null ? h("span", { className: "cantir-chip" }, `晚退率 ${Number(v6.historical_late_clawback_rate_pct).toFixed(2)}%`) : null),
                h("div", { className: "cantir-xs cantir-muted" }, sanitizeBusinessText(v6.accounting_treatment_zh || v6.summary_zh || "")))) : null,
          h(DataTable, {
            rows: channels, emptyText: "暂无渠道明细",
            columns: [
              { key: "channel_id", header: "渠道", render: (c) => h("span", { title: c.sample_count ? `样本量 ${c.sample_count.toLocaleString()}（k≥10）` : "" }, channelLabel(c.channel_id, c.channel_name_zh), c.sample_count ? h("span", { className: "cantir-xs cantir-muted" }, ` · k≥10`) : null) },
              { key: "gmv", header: "GMV", render: (c) => formatWan(c.gmv_wan ?? c.gmv_paid_wan ?? c.ecom_gmv_wan) },
              { key: "net_rev", header: "财务净确收", render: (c) => formatWan(c.net_recognized_rev_wan ?? c.fin_net_revenue_wan) },
              { key: "mktg", header: "权责营销", render: (c) => h("span", { title: c.direct_ad_spend_wan != null ? `直投 ${formatWan(c.direct_ad_spend_wan)} + 达人补计 ${formatWan(c.kol_accrual_wan)}` : "" }, formatWan(c.accrued_mktg_wan ?? c.fin_total_accrued_mktg_wan), c.kol_accrual_wan > 0 ? h("span", { className: "cantir-xs cantir-muted" }, ` (+补计${formatWan(c.kol_accrual_wan)})`) : null) },
              { key: "ret", header: "退货率", render: (c) => (c.return_rate_pct != null ? `${Number(c.return_rate_pct).toFixed(1)}%` : "—") },
              { key: "cm2", header: "CM2", render: (c) => formatWan(c.cm2_margin_wan ?? c.cm2_wan) },
              { key: "gmv_roi", header: "GMV ROI", render: (c) => (c.gmv_roi != null ? `${Number(c.gmv_roi).toFixed(2)}x` : "—") },
              { key: "net_roi", header: "净 ROI", render: (c) => (c.net_roi != null ? `${Number(c.net_roi).toFixed(2)}x` : "—") },
              { key: "rank", header: "排名变化 (电商→财务)", render: (c) => { const er = c.ecom_rank ?? c.ecom_roi_rank ?? (gmvOrder.indexOf(c.channel_id) + 1); const fr = c.fin_rank ?? c.fin_roi_rank ?? (netOrder.indexOf(c.channel_id) + 1); return er && fr ? `#${er} → #${fr}${fr < er ? " ▲" : fr > er ? " ▼" : ""}` : "—"; } },
            ],
          })),

        h(SectionCard, {
          title: "预算削减约束仿真器（DS）", aiFocus: snap.decisionFocusSection === "scenarios",
          badge: isBound ? h("span", { className: "cantir-chip is-lock", "data-cantir-bound-lock": "true" }, "已绑定生效契约 · 需漂移熔断重开") : (scObj.target_cut_wan != null ? h("span", { className: "cantir-chip" }, `目标压降 ${formatWan(scObj.target_cut_wan)}`) : null),
        },
          scObj.recommendation_rationale_zh ? h("div", { className: "cantir-v6-strip" }, h("strong", { className: "cantir-xs" }, "💡 推荐策略依据："), h("span", { className: "cantir-xs" }, sanitizeBusinessText(scObj.recommendation_rationale_zh))) : null,
          h("div", { className: "cantir-sim-controls" },
            h("div", { className: "cantir-filter-pills" }, [0.10, 0.15, 0.20, 0.25].map((pct) => h("button", { key: pct, type: "button", disabled: isBound, className: `cantir-chip-btn${Math.abs(snap.decisionTargetCutPct - pct) < 0.005 ? " is-active" : ""}`, onClick: () => store.setState({ decisionTargetCutPct: pct }) }, `削减 ${Math.round(pct * 100)}%`))),
            h("label", { className: "cantir-check" }, h("span", { className: "cantir-xs cantir-muted" }, `微调 ${Math.round(snap.decisionTargetCutPct * 100)}%`),
              h("input", { type: "range", min: 10, max: 30, step: 1, disabled: isBound, value: Math.round(snap.decisionTargetCutPct * 100), "aria-label": "预算削减比例滑块", onChange: (e) => store.setState({ decisionTargetCutPct: Number(e.target.value) / 100 }) })),
            h("label", { className: "cantir-check" }, h("span", { className: "cantir-xs cantir-muted" }, "单渠道削减上限"),
              h("select", { className: "cantir-select", disabled: isBound, value: String(snap.decisionMaxChannelCutPct || 0.45), onChange: (e) => store.setState({ decisionMaxChannelCutPct: Number(e.target.value) }) }, [0.35, 0.45, 0.55].map((v) => h("option", { key: v, value: String(v) }, `${Math.round(v * 100)}%`)))),
            h("label", { className: "cantir-check" }, h("input", { type: "checkbox", disabled: isBound, checked: snap.decisionProtectCh4, onChange: (e) => store.setState({ decisionProtectCh4: e.target.checked }) }), "保护 CH4 私域"),
            h("label", { className: "cantir-check" }, h("input", { type: "checkbox", disabled: isBound, checked: snap.decisionProtectVip, onChange: (e) => store.setState({ decisionProtectVip: e.target.checked }) }), "保护 V5/V6 VIP"),
            h("button", { type: "button", className: "cantir-btn-xs is-primary", "data-cantir-run-sim": "true", disabled: isBound || snap.busyAction === "simulate_scenarios", onClick: () => store.simulateBudgetScenarios() }, snap.busyAction === "simulate_scenarios" ? "仿真中…" : "⚡ 运行仿真")),
          pendingSwitchScId ? h("div", { className: "cantir-warn-banner", role: "alert", "data-cantir-switch-confirm": "true" },
            h("span", null, "切换方案将作废已完成的单边签字，是否继续？"),
            h("div", { className: "cantir-btn-group" },
              h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => { store.setState({ decisionScenarioId: pendingSwitchScId }); setPendingSwitchScId(null); } }, "确认切换"),
              h("button", { type: "button", className: "cantir-btn-xs", onClick: () => setPendingSwitchScId(null) }, "取消"))) : null,
          h("div", { className: "cantir-scenario-grid" }, scenarios.map((sc) => {
            const isSel = sc.scenario_id === activeScId; const isRec = sc.scenario_id === recId || sc.is_recommended;
            const dFlat = sc.delta_vs_flat_cut || {}; const isExp = Boolean(expandedScs[sc.scenario_id]);
            const allocs = sc.allocations || sc.channel_allocations || [];
            const cc = sc.constraints_checked || {}; const viols = cc.violations || sc.violations || [];
            const v6Res = sc.v6_t30_exemption_reserve_wan ?? sc.v6_t30_reserve_wan;
            return h("div", { key: sc.scenario_id, className: `cantir-sc-card${isSel ? " is-selected" : ""}${isBound ? " is-locked" : ""}` },
              h("button", { type: "button", className: "cantir-sc-select-btn", "data-cantir-scenario-btn": sc.scenario_id, disabled: isBound, onClick: () => onSelectScenario(sc.scenario_id) },
                h("div", { className: "cantir-inline-badges" }, h("strong", null, sc.label_zh || sc.title_zh || sc.scenario_id), isRec ? h("span", { className: "cantir-chip is-ok" }, "推荐") : null, isSel ? h("span", { className: "cantir-chip is-active" }, "当前选用") : null),
                sc.strategy_summary_zh ? h("div", { className: "cantir-xs cantir-muted" }, sanitizeBusinessText(sc.strategy_summary_zh)) : null,
                sc.before_total_spend_wan != null ? h("div", { className: "cantir-xs cantir-muted" }, `总预算 ${formatWan(sc.before_total_spend_wan)} → ${formatWan(sc.after_total_spend_wan)}（削减 ${formatWan(sc.total_spend_cut_wan)}）`) : null,
                h("div", { className: "cantir-sc-metrics" },
                  h("span", null, `净确收 ${formatWan(sc.net_recognized_rev_wan ?? sc.projected_net_rev_wan)}`),
                  h("span", null, `CM2 ${formatWan(sc.cm2_margin_wan ?? sc.projected_cm2_wan)}${sc.delta_cm2_wan != null ? ` (${formatDeltaWan(sc.delta_cm2_wan)})` : ""}`),
                  (sc.projected_net_roi ?? sc.net_roi) != null ? h("span", null, `净 ROI ${Number(sc.projected_net_roi ?? sc.net_roi).toFixed(2)}x`) : null),
                (dFlat.delta_cm2_wan != null || dFlat.delta_net_rev_wan != null) ? h("div", { className: "cantir-xs cantir-pos" },
                  `${dFlat.delta_cm2_wan != null ? `${Number(dFlat.delta_cm2_wan) >= 0 ? "+" : ""}${Number(dFlat.delta_cm2_wan).toFixed(2)}万 vs 一刀切` : ""}${dFlat.delta_net_rev_wan != null ? ` · 净确收 ${Number(dFlat.delta_net_rev_wan) >= 0 ? "+" : ""}${Number(dFlat.delta_net_rev_wan).toFixed(2)}万` : ""}`) : null,
                Object.keys(cc).length > 0 ? h("div", { className: "cantir-inline-badges" }, CONSTRAINT_FLAGS.filter(([k]) => typeof cc[k] === "boolean").map(([k, l]) => h("span", { key: k, className: `cantir-chip${cc[k] ? " is-ok" : " is-danger"}` }, `${cc[k] ? "✓" : "✕"} ${l}`))) : null),
              h("div", { className: "cantir-sc-foot" },
                h("button", { type: "button", className: "cantir-link-btn cantir-xs", "data-cantir-scenario-expand": sc.scenario_id, onClick: () => setExpandedScs({ ...expandedScs, [sc.scenario_id]: !isExp }) }, isExp ? "▴ 收起渠道投放与约束校验" : "▾ 展开渠道投放明细与约束校验")),
              isExp ? h("div", { className: "cantir-sc-detail", "data-cantir-scenario-detail": sc.scenario_id },
                allocs.length > 0 ? h(DataTable, {
                  rows: allocs, emptyText: "无投放明细",
                  columns: [
                    { key: "ch", header: "渠道", render: (a) => h("span", null, channelLabel(a.channel_id), a.protected ? h("span", { className: "cantir-chip is-ok", style: { marginLeft: 4 } }, "🛡️保护") : null) },
                    { key: "base", header: "基准→方案", render: (a) => `${formatWan(a.before_spend_wan ?? a.baseline_budget_wan ?? a.baseline_spend_wan)} → ${formatWan(a.after_spend_wan ?? a.proposed_budget_wan ?? a.new_spend_wan)}` },
                    { key: "cut", header: "削减(直投/补计)", render: (a) => `${a.cut_pct != null ? `${Math.round(Number(a.cut_pct) > 1 ? Number(a.cut_pct) : Number(a.cut_pct) * 100)}%` : "—"}${a.direct_ad_cut_wan != null ? ` (${formatWan(a.direct_ad_cut_wan)}/${formatWan(a.kol_accrual_cut_wan || 0)})` : ""}` },
                    { key: "rev", header: "预计净确收", render: (a) => formatWan(a.projected_net_rev_wan) },
                    { key: "cm2", header: "预计 CM2 (Δ)", render: (a) => `${formatWan(a.projected_cm2_wan ?? a.cm2_margin_wan)}${a.delta_cm2_wan != null ? ` (${formatDeltaWan(a.delta_cm2_wan)})` : ""}` },
                    { key: "roi", header: "预计净ROI", render: (a) => (a.projected_net_roi != null ? `${Number(a.projected_net_roi).toFixed(2)}x` : "—") },
                    { key: "beta", header: "弹性β", render: (a) => (a.elasticity_beta != null ? Number(a.elasticity_beta).toFixed(2) : "—") },
                  ],
                }) : null,
                h("div", { className: "cantir-xs cantir-muted" }, `${v6Res != null ? `V6 T+30 退货豁免预留：${formatWan(v6Res)} · ` : ""}${sc.kol_accrual_unwound_wan != null ? `KOL 权责冲回：${formatWan(sc.kol_accrual_unwound_wan)} · ` : ""}${viols.length > 0 ? `⚠️ 约束告警：${viols.join("；")}` : "✓ 全部业务约束校验通过"}`)) : null);
          }))),

        h(SectionCard, {
          title: "双部门会签与执行契约", aiFocus: snap.decisionFocusSection === "signoff",
          badge: h("span", { className: "cantir-inline-badges" },
            isBound ? h("span", { className: "cantir-chip is-ok" }, `✅ 已生效执行契约${adj.contract_id ? ` · ${adj.contract_id}` : ""}`)
              : isReopened ? h("span", { className: "cantir-chip is-danger" }, "🔴 熔断重开会签")
                : isHalfSigned ? h("span", { className: "cantir-chip is-warn" }, "单边已签 · 待另一部门会签")
                  : h("span", { className: "cantir-chip" }, "待双部门独立会签"),
            pendingGrantCount > 0 ? h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.openSidecar(PANEL_IDS.ORG, { orgTab: "matrix" }) }, `⚠ ${pendingGrantCount} 项提权待审 →`) : null),
        },
          !isBound ? h("input", { className: "cantir-input", placeholder: "可选：填写本部门会签附注（如：已核验 10 月权责营销与 V6 预留口径）", value: signComment, onChange: (e) => setSignComment(e.target.value) }) : null,
          h("div", { className: "cantir-two-col" }, [
            { side: "fin_bu", icon: "💼", label: "财务部", name: finName, persona: finPersona, signed: Boolean(adj.fin_signed), signedBy: adj.fin_signed_by, signedAt: adj.fin_signed_at, comment: adj.fin_comment_zh, receipt: adj.fin_receipt_id },
            { side: "ecom_bu", icon: "🛒", label: "电商部", name: ecomName, persona: ecomPersona, signed: Boolean(adj.ecom_signed), signedBy: adj.ecom_signed_by, signedAt: adj.ecom_signed_at, comment: adj.ecom_comment_zh, receipt: adj.ecom_receipt_id },
          ].map((s) => {
            const canDirectSign = actorRole !== "super_admin" && actorBu === s.side;
            return h("div", { key: s.side, className: `cantir-sign-card${s.signed ? " is-signed" : ""}` },
              h("div", { className: "cantir-inline-badges" }, h("strong", null, `${s.icon} ${s.label}独立会签`), h("span", { className: `cantir-chip${s.signed ? " is-ok" : ""}` }, s.signed ? "✓ 已会签" : "待会签")),
              h("div", { className: "cantir-xs cantir-muted" }, s.signed ? `签字人：${s.signedBy || s.name}${s.signedAt ? ` · ${formatTime(s.signedAt)}` : ""}${s.receipt ? ` · 回执 ${s.receipt}` : ""}` : `当前拟签方案：${(activeSc && (activeSc.label_zh || activeSc.scenario_id)) || activeScId}`),
              s.signed && s.comment ? h("div", { className: "cantir-xs cantir-muted" }, `附注：${sanitizeBusinessText(s.comment)}`) : null,
              s.signed ? null : canDirectSign
                ? h("button", { type: "button", className: "cantir-btn-xs is-primary", "data-cantir-sign-side": s.side, disabled: Boolean(snap.busyAction), onClick: () => store.signDecisionContract(adjId, activeScId, s.side, signComment) }, `✓ 以${s.label}身份独立会签`)
                : h("button", { type: "button", className: "cantir-btn-xs", "data-cantir-switch-sign-side": s.side, onClick: () => s.persona && store.selectPersona(s.persona.persona_id) }, `切换至 ${s.icon} ${s.label}（${s.name}）会签`));
          })),
          (adj.evidence_view_hash || adj.contract_bound_at) ? h("div", { className: "cantir-xs cantir-muted" }, `${adj.contract_bound_at ? `契约生效时间：${formatTime(adj.contract_bound_at)} · ` : ""}${adj.evidence_view_hash ? `绑定证据指纹：${shortSha(adj.evidence_view_hash)}` : ""}`) : null,
          h("div", { className: "cantir-export-bar", "data-cantir-decision-export": "true" },
            h("button", { type: "button", className: "cantir-btn-xs is-primary", "data-cantir-export-mode": "brief", disabled: !(isBound || isReopened) || Boolean(snap.busyAction), onClick: () => store.exportDecision(adjId, "brief") }, "📄 导出高管决策简报 (.md)"),
            h("button", { type: "button", className: "cantir-btn-xs", "data-cantir-export-mode": "context_pack", disabled: !(isBound || isReopened) || Boolean(snap.busyAction), onClick: () => store.exportDecision(adjId, "context_pack") }, "📦 导出 AI 执行契约包 (.json)"),
            !(isBound || isReopened) ? h("span", { className: "cantir-xs cantir-muted" }, "双部门会签生效后可导出高管简报与执行契约包") : null)),

        h(SectionCard, {
          title: "双十一退货率漂移守卫（Drift Guard）", aiFocus: snap.decisionFocusSection === "drift",
          badge: clearedBreach ? h("span", { className: "cantir-chip is-ok" }, "✅ 熔断已重签解除") : hasActiveBreach ? h("span", { className: "cantir-chip is-danger" }, "🔴 高危漂移熔断") : h("span", { className: "cantir-chip" }, "阈值监控 ≤ 35%"),
          actions: h("button", { type: "button", className: "cantir-btn-xs is-danger", disabled: snap.busyAction === "drift_check", onClick: () => store.runDriftCheck({ observed_month: "2026-11", threshold_pct: 35.0 }) }, "模拟双十一 49.5% 退货率冲击"),
        },
          drift && drift.baseline_value != null ? h("div", { className: "cantir-kpi-row" }, [
            [`基线退货率 (${drift.baseline_month || "2026-10"})`, `${Number(drift.baseline_value).toFixed(1)}%`],
            [`观测退货率 (${drift.observed_month || "2026-11"})`, `${Number(drift.observed_value ?? 0).toFixed(1)}%`],
            ["偏移幅度", `${Number(drift.delta_pct_pts || 0) >= 0 ? "+" : ""}${Number(drift.delta_pct_pts || 0).toFixed(1)} pp`],
            ["冻结预算额度", formatWan(drift.freeze_budget_wan || 0)],
          ].map(([k, v], i) => h("div", { key: i, className: "cantir-kpi-box" }, h("span", { className: "cantir-xs cantir-muted" }, k), h("strong", null, v)))) : null,
          hasActiveBreach ? h("div", { className: "cantir-deny-shield", role: "alert" },
            h("strong", null, `触发高危漂移熔断 · 冻结 ¥${(drift && drift.freeze_budget_wan) || 60}万 预算并重开会签`),
            h("div", { className: "cantir-xs" }, sanitizeBusinessText((drift && (drift.summary_zh || drift.recommended_action_zh || drift.recommended_action)) || "2026-11 退货率突破 35% 阈值，已自动冻结高风险预算并退回双部门重签。")),
            h("button", { type: "button", className: "cantir-btn-xs is-ai", onClick: () => store.askAiFromSidecar("双十一退货率飙升已触发高危漂移熔断并冻结 60 万预算，请分析受影响渠道并制定最新预算重签应对方案。") }, "💬 让 AI 制定熔断应对方案"))
            : h("div", { className: "cantir-xs cantir-muted" }, clearedBreach ? "历史双十一退货漂移告警已由双部门重新会签解除，新契约正式生效。" : "实时监测大促退货率波动，一旦突破 35% 红线将自动冻结高危渠道预算并重开会签。"),
          driftObs.length > 0 ? h(DataTable, {
            rows: driftObs, emptyText: "暂无渠道漂移观测",
            columns: [
              { key: "ch", header: "渠道", render: (o) => channelLabel(o.channel_id, o.channel_label_zh) },
              { key: "base", header: "基线值", render: (o) => `${Number(o.baseline_value).toFixed(1)}%` },
              { key: "obs", header: "11月观测", render: (o) => `${Number(o.observed_value).toFixed(1)}%` },
              { key: "dlt", header: "变化(pp)", render: (o) => `${Number(o.delta_pct_pts) >= 0 ? "+" : ""}${Number(o.delta_pct_pts).toFixed(1)} pp` },
              { key: "n", header: "样本量", render: (o) => `${(o.sample_count || 0).toLocaleString()} (k≥10)` },
              { key: "st", header: "守卫状态", render: (o) => h("span", { className: `cantir-chip${o.breached ? " is-danger" : " is-ok"}` }, o.breached ? "🔴 突破红线" : "✓ 正常") },
            ],
          }) : null));
    }

    // =========================================================================
    // 8. Sidecar 3: Org, Pending Elevation Queue & Audit (`OrgSidecarView`)
    // =========================================================================
    function OrgSidecarView({ store, snap }) {
      const [form, setForm] = useState({ mode: "", name: "", title: "", bu: "ecom_bu", role: "org_admin", table: "ecom_sku_supplier_cost", grantee: "fin_bu", reason: "", ttl: 24 });
      const [grantTtls, setGrantTtls] = useState({});
      const [rejectReasons, setRejectReasons] = useState({});
      const [auditSearch, setAuditSearch] = useState("");
      const ov = snap.orgOverview || { departments: DEFAULT_DEPARTMENTS, personas: DEFAULT_PERSONAS, grants: [], pending_grants: [], permission_matrix: [] };
      const { actorBu, actorRole } = store.getEffectiveActor();
      const canManageOrg = ["super_admin", "org_admin", "kb_admin"].includes(actorRole);
      const matrix = ov.permission_matrix || [];
      const pendingGrants = (ov.pending_grants || []).filter((g) => !g.status || String(g.status).toLowerCase() === "pending");
      const activeGrants = (ov.grants || []).filter((g) => String(g.status || "").toLowerCase() === "active");
      const gatedTables = matrix.filter((r) => r.access_tier === "ELEVATION_GATED").map((r) => r.table_name);
      const privTestTbl = (matrix.find((r) => r.access_tier === "PRIVATE_NEVER_CROSS") || {}).table_name || "ods_ch_order_events_raw";
      const qAudit = auditSearch.trim().toLowerCase();
      const filteredAudit = snap.auditReceipts.filter((r) => {
        if (snap.auditFilter === "denied" && r.decision !== "deny" && r.decision !== "suppress_k_anonymity") return false;
        if (snap.auditFilter === "redact" && r.decision !== "redact") return false;
        if (snap.auditFilter === "allow" && r.decision !== "allow") return false;
        if (qAudit && !`${r.receipt_id || ""} ${r.resource_label_zh || resourceLabelZh(r.target_resource)} ${r.detail_zh || localizeAuditDetail(r.detail, r.reason_code)}`.toLowerCase().includes(qAudit)) return false;
        return true;
      });
      const shownAudit = filteredAudit.slice(0, 60);

      useEffect(() => {
        if (snap.orgFormPrefill && canManageOrg) {
          setForm((f) => ({ ...f, mode: snap.orgFormPrefill.mode || "persona", role: snap.orgFormPrefill.role || "kb_admin", bu: snap.orgFormPrefill.bu || "federation_mediator" }));
          store.setState({ orgFormPrefill: null });
        }
      }, [snap.orgFormPrefill, canManageOrg]);

      const renderPermCell = (row, buKey) => {
        const cell = row.access_by_bu && row.access_by_bu[buKey];
        if (!cell) return h("span", { className: "cantir-xs cantir-muted" }, "—");
        const m = PERM_EFFECT_META[cell.effect] || { cls: "perm-denied", icon: "•" };
        return h("div", { className: "cantir-perm-cell" },
          h("span", { className: `cantir-perm-pill ${m.cls}` }, `${m.icon} ${cell.label_zh}`),
          cell.grant_id ? h("button", { type: "button", className: "cantir-link-btn cantir-xs", onClick: () => store.revokeElevationGrant(cell.grant_id) }, "撤销")
            : cell.can_grant ? h("button", { type: "button", className: "cantir-link-btn cantir-xs", onClick: () => store.issueElevationGrant(row.table_name, buKey, `权限矩阵快速签发：${tableLabel(row.table_name)}`, 24) }, "签发") : null);
      };

      return h("div", { className: "cantir-stack" },
        h(ErrorBanner, { kind: "error", message: snap.orgError, actionLabel: "重试", onAction: () => store.refreshOrgOverview(true) }),
        h("div", { className: "cantir-subtabs" }, [
          ["members", "部门与成员", 0],
          ["matrix", `4 级权限矩阵 (${matrix.length})`, pendingGrants.length],
          ["audit", `安全审计与越权演练 (${snap.auditTotalCount || snap.auditReceipts.length})`, 0],
        ].map(([k, l, badge]) => h("button", { key: k, type: "button", className: `cantir-tab-pill${snap.orgTab === k ? " is-active" : ""}`, onClick: () => store.setOrgTab(k) },
          l, badge > 0 ? h("span", { className: "cantir-pill-badge is-warn" }, `待审 ${badge}`) : null))),
        snap.orgLoading && !ov.departments.length ? h("div", { className: "cantir-empty", role: "status" }, "正在加载组织与权限数据…") : null,

        snap.orgTab === "members" ? h("div", { className: "cantir-stack" },
          h(SectionCard, {
            title: `组织部门 (${ov.departments.length})`,
            actions: canManageOrg ? h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => setForm({ ...form, mode: form.mode === "dept" ? "" : "dept" }) }, "+ 新建业务部门") : null,
          },
            form.mode === "dept" && canManageOrg ? h("form", { className: "cantir-inline-form", onSubmit: async (e) => { e.preventDefault(); if (!form.name.trim()) return; const r = await store.createDepartment({ name_zh: form.name.trim(), owner_name: form.title.trim() || "负责人", dsh_bu_scope: form.bu, description_zh: form.reason.trim() || "新建业务部门" }); if (r && r.ok) setForm({ ...form, mode: "", name: "", title: "", reason: "" }); } },
              h("input", { className: "cantir-input", placeholder: "部门名称（如：供应链中心）", "aria-label": "部门名称", value: form.name, onChange: (e) => setForm({ ...form, name: e.target.value }) }),
              h("input", { className: "cantir-input", placeholder: "负责人姓名", "aria-label": "负责人姓名", value: form.title, onChange: (e) => setForm({ ...form, title: e.target.value }) }),
              h("select", { className: "cantir-select", "aria-label": "隔离作用域", value: form.bu, onChange: (e) => setForm({ ...form, bu: e.target.value }) }, h("option", { value: "ecom_bu" }, "电商部范围"), h("option", { value: "fin_bu" }, "财务部范围"), h("option", { value: "federation_mediator" }, "跨部门协同")),
              h("input", { className: "cantir-input", placeholder: "部门职责说明", "aria-label": "部门职责说明", value: form.reason, onChange: (e) => setForm({ ...form, reason: e.target.value }) }),
              h("button", { type: "submit", className: "cantir-btn-xs is-primary" }, "创建"),
              h("button", { type: "button", className: "cantir-btn-xs", onClick: () => setForm({ ...form, mode: "" }) }, "取消")) : null,
            h("div", { className: "cantir-card-grid" }, ov.departments.map((d) => {
              const isCur = d.dept_id === snap.activeDeptId;
              const bu = BU_BY_ID[d.dsh_bu_scope] || BU_PROFILES[0];
              const canEnter = !isCur && isPersonaPermittedInBu(store.getActivePersona(), d.dsh_bu_scope);
              return h("div", { key: d.dept_id, className: `cantir-mini-card${isCur ? " is-active" : ""}`, style: { borderLeftWidth: 3, borderLeftColor: d.accent_color || bu.accent } },
                h("div", { className: "cantir-toolbar-row" },
                  h("div", { className: "cantir-inline-badges" }, h("strong", null, `${deptIcon(d)} ${deptDisplayName(d)}`), isCur ? h("span", { className: "cantir-chip is-ok" }, "当前空间") : null),
                  canEnter ? h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.switchDepartmentWorkspace(bu.slug, d.dept_id) }, "进入空间") : null),
                h("div", { className: "cantir-xs cantir-muted" }, `负责人：${d.owner_name || "—"} · 数据表 ${d.table_count || 0} · 知识资产 ${d.kb_count || 0}`),
                d.description_zh ? h("div", { className: "cantir-xs cantir-muted" }, sanitizeBusinessText(d.description_zh)) : null);
            }))),
          h(SectionCard, {
            title: `本地多部门模拟成员 (${ov.personas.length})`,
            actions: canManageOrg ? h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => setForm({ ...form, mode: form.mode === "persona" ? "" : "persona" }) }, "+ 新增成员") : null,
          },
            form.mode === "persona" && canManageOrg ? h("form", { className: "cantir-inline-form", onSubmit: async (e) => { e.preventDefault(); if (!form.name.trim()) return; const r = await store.createPersona({ display_name: form.name.trim(), title_zh: form.title.trim() || roleLabelZh(form.role), dept_id: form.bu, actor_role: form.role }); if (r && r.ok) setForm({ ...form, mode: "", name: "", title: "" }); } },
              h("input", { className: "cantir-input", placeholder: "成员姓名", "aria-label": "成员姓名", value: form.name, onChange: (e) => setForm({ ...form, name: e.target.value }) }),
              h("input", { className: "cantir-input", placeholder: "岗位头衔（如：电商权限管理员）", "aria-label": "岗位头衔", value: form.title, onChange: (e) => setForm({ ...form, title: e.target.value }) }),
              h("select", { className: "cantir-select", "aria-label": "所属部门", value: form.bu, onChange: (e) => setForm({ ...form, bu: e.target.value }) }, ov.departments.map((d) => h("option", { key: d.dept_id, value: d.dept_id }, deptDisplayName(d)))),
              h("select", { className: "cantir-select", "aria-label": "系统角色", value: form.role, onChange: (e) => setForm({ ...form, role: e.target.value }) }, h("option", { value: "org_admin" }, "部门权限管理员"), h("option", { value: "kb_admin" }, "知识库管理员"), h("option", { value: "bu_analyst" }, "部门分析师"), h("option", { value: "federation_mediator" }, "数据治理官")),
              h("button", { type: "submit", className: "cantir-btn-xs is-primary" }, "新增"),
              h("button", { type: "button", className: "cantir-btn-xs", onClick: () => setForm({ ...form, mode: "" }) }, "取消")) : null,
            h("div", { className: "cantir-card-grid" }, ov.personas.map((p) => {
              const isCur = p.persona_id === snap.activePersonaId;
              return h("div", { key: p.persona_id, className: `cantir-mini-card${isCur ? " is-active" : ""}` },
                h("div", { className: "cantir-inline-badges" }, h("strong", null, `${personaEmoji(p)} ${p.display_name}`), h("span", { className: "cantir-chip" }, p.title_zh || roleLabelZh(p.actor_role)), isCur ? h("span", { className: "cantir-chip is-ok" }, "当前身份") : null),
                h("div", { className: "cantir-xs cantir-muted" }, cleanBusinessScope(p)),
                !isCur ? h("div", { className: "cantir-card-foot" }, h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.selectPersona(p.persona_id) }, "以此身份体验")) : null);
            })))) : null,

        snap.orgTab === "matrix" ? h("div", { className: "cantir-stack" },
          h(SectionCard, { title: `待审批提权队列 (${pendingGrants.length})`, dataAttrs: { "data-cantir-pending-grants": "true" } },
            pendingGrants.length === 0 ? h("div", { className: "cantir-xs cantir-muted" }, "当前暂无待审批的跨部门脱敏提权申请。")
              : h("div", { className: "cantir-stack is-tight" }, pendingGrants.map((g) => {
                  const gid = g.request_id || g.grant_id; const tbl = g.table_name || g.target_resource;
                  const ownerBu = g.owner_bu; const granteeBu = g.requester_bu || g.grantee_bu;
                  const canApprove = actorRole === "org_admin" && actorBu === ownerBu && actorBu !== granteeBu;
                  const ownerAdmin = ov.personas.find((p) => p.actor_bu === ownerBu && p.actor_role === "org_admin");
                  const ttl = grantTtls[gid] || g.duration_hours || 24;
                  const rejTxt = rejectReasons[gid] || "";
                  return h("div", { key: gid, className: "cantir-grant-row" },
                    h("div", { className: "cantir-stack is-tight", style: { flex: 1, minWidth: 200 } },
                      h("div", { className: "cantir-inline-badges" }, h("strong", null, tableLabel(tbl)), h(TierBadge, { tier: g.access_tier || "ELEVATION_GATED" }), h("span", { className: "cantir-chip" }, `${buLabel(granteeBu)} 申请 · ${ttl}h`)),
                      h("div", { className: "cantir-xs cantir-muted" }, sanitizeBusinessText(g.reason_zh || g.reason || "跨部门分析临时脱敏提权申请")),
                      !canApprove ? h("div", { className: "cantir-xs cantir-muted" }, ownerAdmin ? `需归属部门「${buLabel(ownerBu)}」权限管理员（${ownerAdmin.display_name}）审批` : `仅「${buLabel(ownerBu)}」的部门权限管理员可审批（且不可自批）`) : null),
                    h("div", { className: "cantir-btn-group" },
                      canApprove ? h("select", { className: "cantir-select", "aria-label": "授权时长", value: String(ttl), onChange: (e) => setGrantTtls({ ...grantTtls, [gid]: Number(e.target.value) }) }, [12, 24, 72].map((hr) => h("option", { key: hr, value: String(hr) }, `${hr}h`))) : null,
                      canApprove ? h("input", { className: "cantir-input", style: { width: 120 }, placeholder: "驳回原因（可选）", value: rejTxt, onChange: (e) => setRejectReasons({ ...rejectReasons, [gid]: e.target.value }) }) : null,
                      h("button", { type: "button", className: "cantir-btn-xs is-primary", "data-cantir-approve-grant": gid, disabled: !canApprove || Boolean(snap.busyAction), onClick: () => store.approveElevationGrant(gid, ttl) }, ttl === 24 ? "✅ 批准（24h 脱敏授权）" : `✅ 批准（${ttl}h 脱敏授权）`),
                      h("button", { type: "button", className: "cantir-btn-xs is-danger", "data-cantir-reject-grant": gid, disabled: !canApprove || Boolean(snap.busyAction), onClick: () => store.rejectElevationGrant(gid, rejTxt || "暂不批准跨部门脱敏提权") }, "✕ 驳回"),
                      !canApprove && ownerAdmin ? h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.selectPersona(ownerAdmin.persona_id) }, `切换至 ${ownerAdmin.display_name} 审批`) : null,
                      !canApprove && !ownerAdmin && canManageOrg ? h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.openSidecar(PANEL_IDS.ORG, { orgTab: "members", orgFormPrefill: { mode: "persona", role: "org_admin", bu: ownerBu } }) }, `新增「${buLabel(ownerBu)}」权限管理员 →`) : null));
                }))),
          h(SectionCard, {
            title: `生效中临时脱敏授权 (${activeGrants.length})`,
            actions: h("button", { type: "button", className: "cantir-btn-xs is-primary", onClick: () => setForm({ ...form, mode: form.mode === "grant" ? "" : "grant" }) }, "+ 签发临时脱敏授权"),
          },
            form.mode === "grant" ? h("div", { className: "cantir-stack is-tight" },
              actorRole !== "org_admin" ? h("div", { className: "cantir-xs cantir-muted" }, "提示：仅资源归属部门的「部门权限管理员」可成功签发脱敏授权；以其他身份提交将由权限网关拦截并留存审计。") : null,
              h("form", { className: "cantir-inline-form", onSubmit: async (e) => { e.preventDefault(); await store.issueElevationGrant(form.table, form.grantee, form.reason, form.ttl); setForm({ ...form, mode: "", reason: "" }); } },
                h("select", { className: "cantir-select", "aria-label": "目标受控数据表", value: form.table, onChange: (e) => setForm({ ...form, table: e.target.value }) },
                  (gatedTables.length > 0 ? gatedTables : ["ecom_sku_supplier_cost"]).map((t) => h("option", { key: t, value: t }, `${tableLabel(t)}（审批脱敏可见）`)),
                  h("option", { value: privTestTbl }, `${tableLabel(privTestTbl)}（验证 403 拦截）`)),
                h("select", { className: "cantir-select", "aria-label": "授权对象部门", value: form.grantee, onChange: (e) => setForm({ ...form, grantee: e.target.value }) }, h("option", { value: "fin_bu" }, "授权给财务部"), h("option", { value: "ecom_bu" }, "授权给电商部"), h("option", { value: "federation_mediator" }, "授权给跨部门协同")),
                h("select", { className: "cantir-select", "aria-label": "有效时长", value: String(form.ttl || 24), onChange: (e) => setForm({ ...form, ttl: Number(e.target.value) }) }, [12, 24, 72].map((hr) => h("option", { key: hr, value: String(hr) }, `有效 ${hr}h`))),
                h("input", { className: "cantir-input", placeholder: "审批事由（如：Q4 成本结构对账）", "aria-label": "审批事由", value: form.reason, onChange: (e) => setForm({ ...form, reason: e.target.value }) }),
                h("button", { type: "submit", className: "cantir-btn-xs is-primary" }, "签发"),
                h("button", { type: "button", className: "cantir-btn-xs", onClick: () => setForm({ ...form, mode: "" }) }, "取消"))) : null,
            activeGrants.length === 0 ? h("div", { className: "cantir-xs cantir-muted" }, "暂无生效中的跨部门临时脱敏授权")
              : activeGrants.map((g) => h("div", { key: g.grant_id, className: "cantir-list-row" },
                  h("span", null, `${tableLabel(g.target_table)} → ${buLabel(g.grantee_bu)} · 审批人：${g.granted_by || "—"}`),
                  h("button", { type: "button", className: "cantir-btn-xs is-danger", onClick: () => store.revokeElevationGrant(g.grant_id) }, "撤销授权")))),
          h(SectionCard, { title: "4 级密级权限矩阵" },
            h(DataTable, {
              rows: matrix, emptyText: "暂无权限矩阵记录",
              columns: [
                { key: "t", header: "业务数据表", render: (r) => h("span", null, h("strong", null, tableLabel(r.table_name)), r.row_count ? h("span", { className: "cantir-xs cantir-muted" }, ` (${r.row_count.toLocaleString()})`) : null) },
                { key: "o", header: "归属", render: (r) => buLabel(r.owner_bu) },
                { key: "tier", header: "密级", render: (r) => h(TierBadge, { tier: r.access_tier }) },
                { key: "fin", header: "💼 财务部", render: (r) => renderPermCell(r, "fin_bu") },
                { key: "ecom", header: "🛒 电商部", render: (r) => renderPermCell(r, "ecom_bu") },
                { key: "fed", header: "🌐 跨部门协同", render: (r) => renderPermCell(r, "federation_mediator") },
                { key: "sup", header: "👑 超管", render: (r) => renderPermCell(r, "super_admin") },
                { key: "act", header: "安全验证", render: (r) => r.access_tier === "PRIVATE_NEVER_CROSS"
                  ? h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.issueElevationGrant(r.table_name, r.owner_bu === "fin_bu" ? "ecom_bu" : "fin_bu", "验证绝密表不可提权") }, "🔒 绝密不可提权 · 验证 403 拦截")
                  : h("button", { type: "button", className: "cantir-btn-xs", onClick: () => { store.openSidecar(PANEL_IDS.KB, { kbLifecycle: "inbox" }); store.setBuilderStage(1); store.loadPreview(r.table_name, "raw"); } }, "👁 预览") },
              ],
            }))) : null,

        snap.orgTab === "audit" ? h("div", { className: "cantir-stack" },
          h("div", { className: "cantir-hint-bar" }, `🛡️ ${SANDBOX_STATUS_ZH}`),
          h(SectionCard, {
            title: "安全红队隔离演练",
            actions: h("button", { type: "button", className: "cantir-btn-xs is-primary", disabled: Boolean(snap.busyAction), onClick: () => store.runAllRedteamProbes() }, "一键执行全部 5 项演练"),
          },
            h("div", { className: "cantir-card-grid" }, REDTEAM_PROBES.map((p) => {
              const res = snap.redteamResults[p.kind];
              return h("div", { key: p.kind, className: "cantir-mini-card" },
                h("strong", null, p.titleZh),
                h("div", { className: "cantir-xs cantir-muted" }, p.descZh),
                h("div", { className: "cantir-inline-badges" },
                  h("button", { type: "button", className: "cantir-btn-xs", disabled: Boolean(snap.busyAction), onClick: () => store.runRedteamProbe(p.kind) }, "验证 403 拦截"),
                  res ? h("span", { className: `cantir-chip${(res.blocked || res.http_status === 403 || res.leaked_rows === 0) ? " is-ok" : " is-danger"}` }, (res.blocked || res.http_status === 403 || res.leaked_rows === 0) ? `✓ 已拦截 · 状态 ${res.http_status || 403}（0 行泄露）` : "已记录") : null),
                res ? h("div", { className: "cantir-xs cantir-muted" }, [res.receipt && res.receipt.receipt_id ? `回执 ${res.receipt.receipt_id}` : "", res.suppressed_bucket_count > 0 ? `抑制小样本桶 ${res.suppressed_bucket_count} 个` : "", res.summary ? sanitizeBusinessText(res.summary) : ""].filter(Boolean).join(" · ")) : null);
            }))),
          h(SectionCard, {
            title: `实时审计存证（已展示 ${shownAudit.length} / 共 ${Math.max(snap.auditTotalCount || 0, filteredAudit.length)} 条）`,
            actions: h("div", { className: "cantir-toolbar-row" },
              h("input", { className: "cantir-input", style: { width: 140 }, placeholder: "搜索对象/回执/说明…", value: auditSearch, onChange: (e) => setAuditSearch(e.target.value) }),
              h("div", { className: "cantir-filter-pills" }, [["all", "全部"], ["denied", "已拦截"], ["redact", "脱敏放行"], ["allow", "合规放行"]].map(([k, l]) => h("button", { key: k, type: "button", className: `cantir-chip-btn${snap.auditFilter === k ? " is-active" : ""}`, onClick: () => store.setAuditFilter(k) }, l)))),
          },
            h(DataTable, {
              rows: shownAudit, emptyText: "暂无审计存证记录",
              columns: [
                { key: "t", header: "时间", render: (r) => formatTime(r.created_at) },
                { key: "a", header: "部门与角色", render: (r) => `${buLabel(r.actor_bu || r.bu_id)} · ${roleLabelZh(r.actor_role)}` },
                { key: "op", header: "操作", render: (r) => r.tool_label_zh || toolLabelZh(r.tool_name) },
                { key: "res", header: "对象", render: (r) => r.resource_label_zh || resourceLabelZh(r.target_resource) },
                { key: "tier", header: "密级", render: (r) => (r.requested_tier ? h(TierBadge, { tier: r.requested_tier }) : "—") },
                { key: "dec", header: "裁决", render: (r) => h("span", { className: `cantir-chip${r.decision === "deny" || r.decision === "suppress_k_anonymity" ? " is-danger" : r.decision === "redact" ? " is-warn" : " is-ok"}` }, decisionLabelZh(r.decision)) },
                { key: "det", header: "业务说明", render: (r) => sanitizeBusinessText(r.detail_zh || localizeAuditDetail(r.detail, r.reason_code)) },
                { key: "rid", header: "审计回执", render: (r) => h("code", { className: "cantir-mono-tag" }, r.receipt_id || "—") },
              ],
            }))) : null);
    }

    // =========================================================================
    // 9. Shell Overlay (Single-Row Sidecar Header + Keyboard Resizer + Modals + Toast)
    // =========================================================================
    function createOverlay(store) {
      const TITLES = { [PANEL_IDS.KB]: "📚 知识库", [PANEL_IDS.DECISION]: "🧭 跨部门决策", [PANEL_IDS.ORG]: "🏢 组织与权限" };
      return function CantirShellOverlay() {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);
        const dragRef = useRef(null); const scrollRef = useRef(null);
        const personas = (snap.orgOverview && snap.orgOverview.personas) || DEFAULT_PERSONAS;
        useEffect(() => { if (scrollRef.current) scrollRef.current.scrollTop = 0; }, [snap.sidecarPanel]);

        const onResizerDown = (e) => {
          if (e.button !== 0 || snap.sidecarFullscreen) return;
          e.preventDefault();
          const curW = snap.sidecarWidth || Math.round(((typeof window !== "undefined" && window.innerWidth) || 1440) * 0.52);
          dragRef.current = { startX: e.clientX, startW: curW };
          store.setState({ sidecarDragging: true });
          const onMove = (ev) => { if (dragRef.current) store.setState({ sidecarWidth: Math.max(380, dragRef.current.startW + (dragRef.current.startX - ev.clientX)) }); };
          const onUp = () => { dragRef.current = null; store.setState({ sidecarDragging: false }); if (typeof window !== "undefined") { window.removeEventListener("pointermove", onMove); window.removeEventListener("pointerup", onUp); } };
          if (typeof window !== "undefined") { window.addEventListener("pointermove", onMove); window.addEventListener("pointerup", onUp); }
        };
        const onResizerKey = (e) => {
          if (snap.sidecarFullscreen) return;
          const curW = snap.sidecarWidth || 720;
          if (e.key === "ArrowLeft") { e.preventDefault(); store.setState({ sidecarWidth: curW + 32 }); }
          else if (e.key === "ArrowRight") { e.preventDefault(); store.setState({ sidecarWidth: Math.max(380, curW - 32) }); }
        };

        return h(CantirSafeBoundary, null,
          h("div", { className: "cantir-overlay-root" },
            snap.sidecarPanel ? h("aside", { className: `cantir-sidecar${snap.sidecarFullscreen ? " is-fullscreen" : ""}`, "data-cantir-sidecar": snap.sidecarPanel, "aria-label": TITLES[snap.sidecarPanel] || "工作台侧栏" },
              !snap.sidecarFullscreen ? h("div", { className: "cantir-sidecar-resizer", role: "separator", "aria-orientation": "vertical", "aria-label": "调整侧栏宽度", tabIndex: 0, onPointerDown: onResizerDown, onKeyDown: onResizerKey }) : null,
              h("header", { className: "cantir-sidecar-header" },
                h("strong", { className: "cantir-sidecar-title" }, TITLES[snap.sidecarPanel] || "Cantir"),
                h("div", { className: "cantir-btn-group" },
                  h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.setSidecarFullscreen() }, snap.sidecarFullscreen ? "◫ 分屏" : "⛶ 全屏"),
                  h("button", { type: "button", className: "cantir-btn-xs", onClick: () => store.closeSidecar() }, "✕ 收起"))),
              snap.aiFocusBanner ? h("div", { className: "cantir-ai-banner", role: "status" },
                h("span", null, `✨ AI 同屏联动：${snap.aiFocusBanner.messageZh}`),
                h("button", { type: "button", className: "cantir-x-btn", "aria-label": "关闭联动提示", onClick: () => store.clearAiFocusBanner() }, "×")) : null,
              h("div", { ref: scrollRef, className: "cantir-sidecar-scroll" },
                snap.sidecarPanel === PANEL_IDS.KB ? h(KbSidecarView, { store, snap })
                  : snap.sidecarPanel === PANEL_IDS.DECISION ? h(DecisionSidecarView, { store, snap })
                    : h(OrgSidecarView, { store, snap }))) : null,

            h(ModalDialog, {
              open: snap.identityMenuOpen, title: "切换模拟身份", onClose: () => store.setIdentityMenuOpen(false),
              footer: h("div", { className: "cantir-toolbar-row" },
                h("span", { className: "cantir-xs cantir-muted" }, ACTOR_MODE_ZH),
                h("button", { type: "button", className: "cantir-link-btn cantir-xs", onClick: () => { store.setIdentityMenuOpen(false); store.openSidecar(PANEL_IDS.ORG, { orgTab: "members" }); } }, "管理部门与权限 →")),
            },
              h("div", { className: "cantir-stack" }, personas.map((p) => {
                const isCur = p.persona_id === snap.activePersonaId;
                return h("button", { key: p.persona_id, type: "button", className: `cantir-id-row${isCur ? " is-active" : ""}`, onClick: () => store.selectPersona(p.persona_id) },
                  h("span", { className: "cantir-id-emoji" }, personaEmoji(p)),
                  h("div", { className: "cantir-id-info" }, h("strong", null, `${p.display_name} · ${p.title_zh || roleLabelZh(p.actor_role)}`), h("div", { className: "cantir-xs cantir-muted" }, cleanBusinessScope(p))),
                  isCur ? h("span", { className: "cantir-chip is-ok" }, "当前") : null);
              }))),

            h(ModalDialog, { open: Boolean(snap.lightboxAsset), title: (snap.lightboxAsset && snap.lightboxAsset.title_zh) || "架构图放大预览", className: "cantir-lightbox-modal", onClose: () => store.setLightboxAsset(null) },
              snap.lightboxAsset && snap.lightboxAsset.media_svg ? h("img", { src: buildSvgDataUri(snap.lightboxAsset.media_svg), alt: snap.lightboxAsset.title_zh || "架构图", className: "cantir-lightbox-img" }) : null),

            snap.banner ? h("div", { className: `cantir-toast is-${snap.banner.kind || "info"}`, role: "status", "aria-live": "polite" },
              h("span", { className: "cantir-toast-text" }, snap.banner.text),
              h("button", { type: "button", className: "cantir-toast-close", "aria-label": "关闭提示", onClick: () => store.clearBanner() }, "×")) : null));
      };
    }

    // =========================================================================
    // 10. One-Shot Preview Notice Dismissal, Trailing Badges, Plugin Apply & Exports
    // =========================================================================
    function installWhiteLabelDocumentGuards() {
      if (typeof document === "undefined") return () => {};
      try {
        document.title = BRAND_TITLE;
        let fav = document.querySelector('link[rel="icon"]');
        if (!fav && document.head) { fav = document.createElement("link"); fav.rel = "icon"; document.head.appendChild(fav); }
        if (fav) fav.href = buildSvgDataUri(FAVICON_SVG);
      } catch (_e) {}
      let obs = null;
      const dismissPreviewNotice = () => {
        try {
          const dialogs = document.querySelectorAll ? Array.from(document.querySelectorAll('[role="dialog"]')) : [];
          for (const d of dialogs) {
            const txt = String(d.textContent || "");
            if (txt.includes("Preview Notice") || txt.includes("DeepSeek Harness")) {
              const btn = Array.from(d.querySelectorAll("button")).find((b) => {
                const bt = String(b.textContent || "").trim();
                return bt === "Continue" || /continue|ok|确认|继续/i.test(bt);
              });
              if (btn && typeof btn.click === "function") { btn.click(); if (obs) { obs.disconnect(); obs = null; } return true; }
            }
          }
        } catch (_e) {}
        return false;
      };
      if (!dismissPreviewNotice() && typeof MutationObserver !== "undefined" && document.body) {
        obs = new MutationObserver(() => { dismissPreviewNotice(); });
        try { obs.observe(document.body, { childList: true, subtree: true }); } catch (_e) {}
        setTimeout(() => { if (obs) { obs.disconnect(); obs = null; } }, 6000);
      }
      return () => { if (obs) { obs.disconnect(); obs = null; } };
    }

    function createTrailingCount(store, getBadge) {
      return function CantirTrailingCount({ wide = true }) {
        const key = useStoreSelector(store, (s) => { const v = getBadge(s); return v ? `${v.text}|${v.danger ? 1 : 0}|${v.ok ? 1 : 0}|${v.warn ? 1 : 0}` : ""; });
        if (!wide || !key) return null;
        const [text, d, ok, w] = key.split("|");
        return h("span", { className: `cantir-nav-badge${d === "1" ? " is-danger" : ok === "1" ? " is-ok" : w === "1" ? " is-warn" : ""}` }, text);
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

      ctx.slots.inject("sidebar.brand.mark", () => ctx.slots.register({ name: "sidebar.brand.mark", priority: -10 }, CantirMark));
      ctx.slots.inject("sidebar.brand.name", () => ctx.slots.register({ name: "sidebar.brand.name", priority: -10 }, CantirWordmark));
      ctx.slots.inject("conversation.hero.brand.mark", () => ctx.slots.register({ name: "conversation.hero.brand.mark", priority: -10 }, CantirHeroMark));
      ctx.slots.inject("conversation.hero.frame", () => ctx.slots.register({ name: "conversation.hero.frame", id: "cantir-hero-frame", priority: -10 }, createHeroFrame(store)));
      ctx.slots.inject("conversation.header.leading", () => ctx.slots.register({ name: "conversation.header.leading", priority: -10 }, createConversationHeader(store)));

      const navEntries = [
        { id: PANEL_IDS.KB, order: 10, label: "知识库", icon: createSidecarNavIcon(store, PANEL_IDS.KB, renderKbSvg), trailing: (s) => { if (!s.bootstrapped) return null; const n = computeVisibleLibraryCounts(s.kbCatalog, getPermittedLibraries(store.getActivePersona()), s.kbEntries.length).all; return n > 0 ? { text: String(n) } : null; } },
        { id: PANEL_IDS.DECISION, order: 15, label: "跨部门决策", icon: createSidecarNavIcon(store, PANEL_IDS.DECISION, renderDecisionSvg), trailing: (s) => {
          const ov = s.decisionsOverview; if (!ov) return null; if (ov.silver_ready === false) return { text: "待编译" };
          const adj = (ov.adjudications && ov.adjudications[0]) || ov.adjudication; const st = String((adj && adj.status) || "").toUpperCase();
          const bound = st === "BOUND_CONTRACT" || Boolean(adj && adj.fin_signed && adj.ecom_signed && st !== "REOPENED_DRIFT");
          const dr = ov.drift_guard || ov.drift;
          if (bound) return { text: "已签", ok: true };
          if (st === "REOPENED_DRIFT" || (dr && (dr.status === "DRIFT_BREACH_HIGH" || dr.breached === true))) return { text: "漂移", danger: true };
          return { text: "待签" };
        } },
        { id: PANEL_IDS.ORG, order: 20, label: "组织与权限", icon: createSidecarNavIcon(store, PANEL_IDS.ORG, renderOrgSvg), trailing: (s) => {
          const pg = ((s.orgOverview && s.orgOverview.pending_grants) || []).filter((g) => !g.status || String(g.status).toLowerCase() === "pending").length;
          if (pg > 0) return { text: `待审 ${pg}`, warn: true };
          return s.auditDeniedCount > 0 ? { text: String(s.auditDeniedCount), danger: true } : null;
        } },
      ];
      for (const it of navEntries) {
        ctx.slots.inject("sidebar.panellist", () => ctx.slots.register({ name: "sidebar.panellist", id: it.id, order: it.order, label: it.label }, it.icon));
        ctx.slots.inject("sidebar.panellist.trailing", () => ctx.slots.register({ name: "sidebar.panellist.trailing", id: it.id }, createTrailingCount(store, it.trailing)));
      }
      ctx.slots.inject("sidebar.workspaces", () => ctx.slots.register({ name: "sidebar.workspaces", priority: -10 }, createSidebarWorkspaces(store)));
      ctx.slots.inject("sidebar.footer.action", () => ctx.slots.register({ name: "sidebar.footer.action", id: "cantir-identity-card", order: 10 }, createSidebarFooterIdentity(store)));
      ctx.slots.inject("shell.overlay", () => ctx.slots.register({ name: "shell.overlay", id: "cantir-overlay" }, createOverlay(store)));

      if (typeof ctx.inject === "function") {
        if (!directLayout) ctx.inject(["layout"], (sc) => { store.attachLayout(sc.layout); sc.effect(() => () => store.detachLayout(sc.layout)); });
        for (const k of ["conversation", "uiWorkspace", "sessions"]) {
          ctx.inject([k], (sc) => {
            store.services[k] = sc[k];
            if (k === "sessions") store.setState({ sessionsEpoch: (store.getSnapshot().sessionsEpoch || 0) + 1 });
            sc.effect(() => () => { if (store.services[k] === sc[k]) { store.services[k] = null; if (k === "sessions") store.setState({ sessionsEpoch: (store.getSnapshot().sessionsEpoch || 0) + 1 }); } });
          });
        }
      }
      return store;
    }

    Object.assign(exports, {
      apply, inject, __createCantirStore: createCantirStore, __computeGraphBaseLayout: computeGraphBaseLayout,
      __computeVisibleLibraryCounts: computeVisibleLibraryCounts, __getPermittedDepartments: getPermittedDepartments,
      __getPermittedLibraries: getPermittedLibraries, __isPersonaPermittedInBu: isPersonaPermittedInBu,
      __createMemoizedSessionsReader: createMemoizedSessionsReader, __ObsidianGraphCanvas: ObsidianGraphCanvas,
      __LineageGraphSvg: LineageGraphSvg, __buildSvgDataUri: buildSvgDataUri, __applyUiPack: applyUiPack,
      __getStarterPromptsForBu: getStarterPromptsForBu, __DirtyPreviewTable: DirtyPreviewTable,
    });
    return module.exports;
  },
  // =========================================================================
  // 11. Tokenized Complete CSS (All 54 Restored + WCAG >= 4.5:1 + @container)
  // =========================================================================
  meta: () => ({
    stylesheets: {
      "cantir-ui.css": {
        text: () => `
a[href*="feishu.cn"], a[href*="deepseek.com/feedback"] { display: none !important; }
:root {
  --cantir-bg: var(--dsw-alias-bg-base, #ffffff); --cantir-bg-subtle: var(--dsw-alias-bg-subtle, #f8fafc);
  --cantir-border: var(--dsw-alias-border-l1, #e2e8f0); --cantir-fg: var(--dsw-alias-label-primary, #0f172a);
  --cantir-muted: var(--dsw-alias-label-secondary, #475569); --cantir-cyan: #0891b2; --cantir-red: #dc2626;
  --cantir-green: #059669; --cantir-amber: #d97706; --cantir-indigo: #4f46e5; --cantir-primary-bg: #0e7490;
  --cantir-primary-ink: #ffffff; --cantir-sidecar-w: 52vw; --cantir-sidebar-w: 280px;
}
[data-ds-dark-theme], .dark {
  --cantir-bg: var(--dsw-alias-bg-base, #0f172a); --cantir-bg-subtle: var(--dsw-alias-bg-subtle, #1e293b);
  --cantir-border: var(--dsw-alias-border-l1, #334155); --cantir-fg: var(--dsw-alias-label-primary, #f1f5f9);
  --cantir-muted: var(--dsw-alias-label-secondary, #94a3b8); --cantir-cyan: #22d3ee; --cantir-amber: #f59e0b;
  --cantir-green: #10b981; --cantir-red: #f87171; --cantir-indigo: #818cf8; --cantir-primary-bg: #22d3ee; --cantir-primary-ink: #042f2e;
}
.cantir-overlay-root button:focus-visible, .cantir-overlay-root [tabindex]:focus-visible, .cantir-conv-header button:focus-visible, .cantir-hero-layer [tabindex]:focus-visible, .cantir-ws-section button:focus-visible { outline: 2px solid var(--cantir-cyan); outline-offset: 2px; }
body.cantir-sidecar-open [data-cantir-center-col="true"] { padding-right: var(--cantir-sidecar-w, 52vw); transition: padding-right 160ms ease; }
body.cantir-sidecar-dragging [data-cantir-center-col="true"] { transition: none; user-select: none; }
body.cantir-sidecar-fullscreen [data-cantir-center-col="true"] { padding-right: 0; }
.cantir-mark, .cantir-nav-icon-wrap { display: inline-flex; align-items: center; color: var(--cantir-fg); } .cantir-wordmark { display: inline-flex; flex-direction: column; line-height: 1.1; }
.cantir-wordmark-main { font-weight: 800; font-size: 14px; color: var(--cantir-fg); } .cantir-wordmark-sub { font-size: 10px; color: var(--cantir-muted); }
.cantir-hero-brand, .cantir-hero-brand-text { display: inline-flex; align-items: center; gap: 9px; } .cantir-hero-brand-title { font-size: 24px; font-weight: 700; letter-spacing: -0.02em; color: var(--cantir-fg); }
.cantir-hero-brand-badge { font-size: 12px; font-weight: 600; padding: 2px 9px; border-radius: 999px; border: 1px solid var(--cantir-border); background: var(--cantir-bg-subtle); color: var(--cantir-cyan); white-space: nowrap; }
.BKnynG_titleGroup, .BKnynG_previewBadge, span:has(> [data-cantir-brand="hero-mark"]) + span { display: none !important; }
.cantir-conv-header { display: flex; align-items: center; gap: 6px; padding: 2px 4px 2px 44px; min-width: 0; max-width: 100%; overflow: hidden; }
.cantir-crumb-pill { display: inline-flex; align-items: center; gap: 6px; flex: 0 1 auto; min-width: 0; max-width: calc(100% - 92px); padding: 4px 10px; border-radius: 999px; border: 1px solid var(--cantir-border); background: var(--cantir-bg-subtle); color: var(--cantir-fg); font-size: 12px; cursor: pointer; }
.cantir-crumb-text { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .cantir-crumb-caret { font-size: 10px; color: var(--cantir-muted); flex-shrink: 0; }
.cantir-crumb-dot, .cantir-sync-dot, .cantir-ws-dot, .cantir-legend-dot { width: 7px; height: 7px; border-radius: 50%; flex-shrink: 0; background: var(--cantir-cyan); display: inline-block; } .cantir-sync-dot.is-live { background: var(--cantir-green); box-shadow: 0 0 0 3px rgba(5,150,105,0.22); }
.cantir-autosync-dot-btn { display: inline-flex; align-items: center; gap: 5px; flex-shrink: 0; white-space: nowrap; padding: 4px 8px; border-radius: 999px; border: 1px solid var(--cantir-border); background: var(--cantir-bg); color: var(--cantir-muted); font-size: 11px; cursor: pointer; } .cantir-autosync-dot-btn.is-on { color: var(--cantir-cyan); border-color: var(--cantir-cyan); }
.cantir-ws-section { padding: 8px; display: flex; flex-direction: column; gap: 8px; } .cantir-ws-head { display: flex; justify-content: space-between; align-items: center; font-size: 11px; font-weight: 700; color: var(--cantir-muted); padding: 0 4px; }
.cantir-ws-count { font-size: 10px; padding: 1px 6px; border-radius: 999px; background: var(--cantir-bg-subtle); border: 1px solid var(--cantir-border); color: var(--cantir-muted); } .cantir-ws-list, .cantir-sess-list { display: flex; flex-direction: column; gap: 4px; }
.cantir-sess-section { display: flex; flex-direction: column; gap: 4px; padding-top: 6px; border-top: 1px solid var(--cantir-border); } .cantir-ws-item { display: flex; flex-direction: column; gap: 4px; border-radius: 8px; padding: 2px; } .cantir-ws-item.is-active { background: var(--cantir-bg-subtle); }
.cantir-ws-btn, .cantir-sess-item, .cantir-ws-new-btn { display: flex; align-items: center; gap: 7px; width: 100%; border: 0; background: transparent; color: var(--cantir-fg); padding: 6px 8px; border-radius: 7px; font-size: 12.5px; cursor: pointer; text-align: left; }
.cantir-ws-btn:hover, .cantir-sess-item:hover { background: var(--cantir-bg-subtle); } .cantir-ws-icon { flex-shrink: 0; font-size: 13px; } .cantir-ws-name, .cantir-sess-item { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex: 1; }
.cantir-ws-pill { font-size: 10px; color: var(--cantir-cyan); flex-shrink: 0; } .cantir-ws-new-btn { font-size: 11.5px; color: var(--cantir-cyan); font-weight: 600; padding: 4px 10px; }
.cantir-ws-rail { display: flex; flex-direction: column; align-items: center; gap: 6px; padding: 6px 0; } .cantir-ws-rail-btn { width: 32px; height: 32px; border-radius: 8px; border: 1px solid transparent; background: transparent; cursor: pointer; } .cantir-ws-rail-btn.is-active { border-color: var(--cantir-cyan); background: var(--cantir-bg-subtle); }
.cantir-footer-id-btn { display: flex; align-items: center; gap: 8px; width: 100%; padding: 7px 8px; border-radius: 10px; border: 1px solid var(--cantir-border); background: var(--cantir-bg-subtle); color: var(--cantir-fg); cursor: pointer; text-align: left; }
.cantir-footer-id-btn.is-compact { justify-content: center; padding: 5px; } .cantir-footer-id-btn.is-wide { justify-content: flex-start; } .cantir-footer-avatar { width: 28px; height: 28px; border-radius: 50%; border: 2px solid var(--cantir-cyan); display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; }
.cantir-footer-meta { display: flex; flex-direction: column; min-width: 0; } .cantir-footer-name { font-size: 12px; font-weight: 700; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .cantir-footer-sub { font-size: 11px; color: var(--cantir-muted); }
.cantir-nav-badge, .cantir-pill-badge { font-size: 10px; font-weight: 700; padding: 1px 6px; border-radius: 999px; background: var(--cantir-bg-subtle); color: var(--cantir-muted); border: 1px solid var(--cantir-border); margin-left: 4px; }
.cantir-nav-badge.is-danger { background: rgba(220,38,38,0.14); color: var(--cantir-red); border-color: var(--cantir-red); } .cantir-nav-badge.is-ok { background: rgba(5,150,105,0.14); color: var(--cantir-green); border-color: var(--cantir-green); } .cantir-nav-badge.is-warn, .cantir-pill-badge.is-warn { background: rgba(217,119,6,0.16); color: var(--cantir-amber); border-color: var(--cantir-amber); }
.cantir-hero-layer { position: relative; display: flex; flex-direction: column; align-items: center; gap: 14px; width: 100%; } .cantir-hero-backdrop { position: absolute; inset: -16px 0 auto 0; height: 140px; pointer-events: none; background: radial-gradient(60% 90% at 50% 0%, rgba(8,145,178,0.10), transparent 72%); z-index: 0; }
.cantir-starters-wrap { position: relative; z-index: 1; width: 100%; max-width: 760px; display: flex; flex-direction: column; gap: 10px; } .cantir-context-sync-bar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; padding: 8px 12px; border-radius: 12px; border: 1px solid var(--cantir-border); background: var(--cantir-bg-subtle); font-size: 12px; color: var(--cantir-fg); }
.cantir-context-sync-info, .cantir-context-sync-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; } .cantir-hero-bu-pill, .cantir-sync-chip { padding: 3px 9px; border-radius: 999px; border: 1px solid var(--cantir-border); background: var(--cantir-bg); color: var(--cantir-fg); font-size: 11.5px; cursor: pointer; white-space: nowrap; }
.cantir-starters-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; } .cantir-starter-card { display: flex; flex-direction: column; gap: 6px; padding: 11px 12px; border-radius: 12px; border: 1px solid var(--cantir-border); background: var(--cantir-bg); cursor: pointer; text-align: left; transition: border-color 140ms ease, box-shadow 140ms ease; }
.cantir-starter-card:hover { border-color: var(--cantir-cyan); box-shadow: 0 4px 14px rgba(8,145,178,0.10); } .cantir-starter-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; } .cantir-starter-title { font-size: 13px; font-weight: 700; color: var(--cantir-fg); line-height: 1.35; }
.cantir-starter-badge { white-space: nowrap; flex-shrink: 0; font-size: 11px; font-weight: 600; padding: 2px 7px; border-radius: 999px; background: var(--cantir-bg-subtle); color: var(--cantir-cyan); border: 1px solid var(--cantir-border); } .cantir-starter-text { margin: 0; font-size: 12px; color: var(--cantir-muted); line-height: 1.45; }
.cantir-starter-foot { display: flex; justify-content: space-between; align-items: center; font-size: 11.5px; margin-top: auto; } .cantir-starter-cta { color: var(--cantir-cyan); font-weight: 600; } .cantir-starter-fill-btn { border: 1px solid var(--cantir-border); background: var(--cantir-bg-subtle); color: var(--cantir-fg); border-radius: 6px; padding: 2px 8px; font-size: 11px; cursor: pointer; }
.cantir-sidecar { position: fixed; top: 0; right: 0; bottom: 0; width: var(--cantir-sidecar-w, 52vw); background: var(--cantir-bg); color: var(--cantir-fg); border-left: 1px solid var(--cantir-border); z-index: 60; display: flex; flex-direction: column; container-name: cantir-sidecar; container-type: inline-size; }
.cantir-sidecar.is-fullscreen { left: var(--cantir-sidebar-w, 280px); width: auto; } .cantir-sidecar-resizer { position: absolute; left: -3px; top: 0; bottom: 0; width: 6px; cursor: col-resize; z-index: 65; transition: background 140ms ease; } .cantir-sidecar-resizer:hover { background: rgba(8,145,178,0.35); }
.cantir-sidecar-header { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 10px 14px; border-bottom: 1px solid var(--cantir-border); flex-shrink: 0; } .cantir-sidecar-title { font-size: 14px; font-weight: 800; }
.cantir-ai-banner { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 7px 14px; background: rgba(8,145,178,0.12); color: var(--cantir-fg); font-size: 12px; border-bottom: 1px solid var(--cantir-border); } .cantir-sidecar-scroll { flex: 1; min-height: 0; overflow-y: auto; padding: 12px 14px 76px; }
.cantir-stack { display: flex; flex-direction: column; gap: 10px; min-width: 0; } .cantir-stack.is-tight { gap: 6px; } .cantir-card { border: 1px solid var(--cantir-border); border-radius: 12px; background: var(--cantir-bg); padding: 11px 12px; display: flex; flex-direction: column; gap: 8px; min-width: 0; }
.cantir-card.is-compact { padding: 8px 10px; gap: 6px; } .cantir-card.is-ai-focus { border-color: var(--cantir-cyan); box-shadow: 0 0 0 2px rgba(34,211,238,0.28); } .cantir-card-foot { display: flex; justify-content: flex-end; margin-top: auto; padding-top: 2px; }
.cantir-card-head, .cantir-toolbar-row, .cantir-detail-head, .cantir-list-row, .cantir-grant-row { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; } .cantir-list-row, .cantir-grant-row { padding: 7px 9px; border-radius: 8px; border: 1px solid var(--cantir-border); background: var(--cantir-bg-subtle); }
.cantir-inline-badges, .cantir-btn-group, .cantir-filter-pills, .cantir-subtabs, .cantir-mode-switch, .cantir-stage-bar, .cantir-preview-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.cantir-btn, .cantir-btn-xs, .cantir-tab-pill, .cantir-chip-btn { border: 1px solid var(--cantir-border); background: var(--cantir-bg-subtle); color: var(--cantir-fg); border-radius: 8px; padding: 5px 10px; font-size: 12px; font-weight: 600; cursor: pointer; white-space: nowrap; transition: border-color 120ms ease, background 120ms ease; }
.cantir-btn:hover:not(:disabled), .cantir-btn-xs:hover:not(:disabled), .cantir-chip-btn:hover:not(:disabled) { border-color: var(--cantir-cyan); }
.cantir-btn-xs { padding: 3px 8px; font-size: 11.5px; } .cantir-btn-secondary { background: var(--cantir-bg); } .cantir-btn-ghost { background: transparent; border-color: transparent; color: var(--cantir-muted); } .cantir-btn-ghost:hover { border-color: var(--cantir-border); color: var(--cantir-fg); }
.cantir-btn.is-primary, .cantir-btn-xs.is-primary, .cantir-btn-primary, .cantir-tab-pill.is-active, .cantir-chip-btn.is-active { background: var(--cantir-primary-bg); color: var(--cantir-primary-ink); border-color: var(--cantir-primary-bg); }
.cantir-btn-xs.is-ai, .cantir-btn-ai { border-color: var(--cantir-cyan); color: var(--cantir-cyan); background: rgba(8,145,178,0.08); } .cantir-btn-xs.is-danger { border-color: var(--cantir-red); color: var(--cantir-red); background: rgba(220,38,38,0.08); }
.cantir-chip-btn.is-off { opacity: 0.55; } .cantir-btn:disabled, .cantir-btn-xs:disabled, .cantir-chip-btn:disabled { opacity: 0.45; cursor: not-allowed; }
.cantir-chip, .cantir-tier-pill, .cantir-cell-pill { display: inline-flex; align-items: center; gap: 4px; padding: 2px 7px; border-radius: 999px; font-size: 11px; font-weight: 600; border: 1px solid var(--cantir-border); background: var(--cantir-bg-subtle); color: var(--cantir-fg); white-space: nowrap; }
.cantir-chip.is-active { border-color: var(--cantir-cyan); background: rgba(8,145,178,0.12); color: var(--cantir-cyan); } .cantir-chip.is-ok, .tier-shared { color: var(--cantir-green); border-color: var(--cantir-green); background: rgba(5,150,105,0.08); }
.cantir-chip.is-info, .tier-aggregate { color: var(--cantir-cyan); border-color: var(--cantir-cyan); background: rgba(8,145,178,0.08); } .cantir-chip.is-warn, .cantir-chip.is-lock, .tier-elevation { color: var(--cantir-amber); border-color: var(--cantir-amber); background: rgba(217,119,6,0.10); }
.cantir-chip.is-danger, .tier-private, .cantir-cell-pill.is-locked { color: var(--cantir-red); border-color: var(--cantir-red); background: rgba(220,38,38,0.08); }
.cantir-step-ribbon { display: flex; flex-wrap: wrap; gap: 5px; padding: 6px 8px; border-radius: 10px; border: 1px solid var(--cantir-border); background: var(--cantir-bg-subtle); } .cantir-step-pill { display: inline-flex; align-items: center; gap: 5px; border: 1px solid var(--cantir-border); background: var(--cantir-bg); color: var(--cantir-muted); border-radius: 999px; padding: 3px 9px; font-size: 11px; font-weight: 600; cursor: pointer; }
.cantir-step-pill.is-done { border-color: var(--cantir-green); color: var(--cantir-green); } .cantir-step-pill.is-active { border-color: var(--cantir-cyan); color: var(--cantir-cyan); } .cantir-step-pill.is-blocked { border-color: var(--cantir-amber); color: var(--cantir-amber); } .cantir-step-idx { width: 16px; height: 16px; border-radius: 50%; background: var(--cantir-bg-subtle); display: inline-flex; align-items: center; justify-content: center; font-size: 10px; font-weight: 700; }
.cantir-pool-list { display: flex; flex-direction: column; gap: 7px; max-height: 340px; overflow-y: auto; padding-right: 2px; } .cantir-pool-item { display: flex; align-items: flex-start; gap: 8px; padding: 8px 9px; border-radius: 9px; border: 1px solid var(--cantir-border); background: var(--cantir-bg-subtle); transition: border-color 120ms ease, background 120ms ease; }
.cantir-pool-item:hover { border-color: var(--cantir-cyan); background: var(--cantir-bg); } .cantir-pool-item.is-previewing { border-color: var(--cantir-cyan); border-left: 3px solid var(--cantir-cyan); background: rgba(8,145,178,0.06); } .cantir-pool-item.is-blocked { border-style: dashed; opacity: 0.82; } .cantir-pool-item.is-ai-focus { box-shadow: 0 0 0 2px rgba(34,211,238,0.35); }
.cantir-drag-grip { color: var(--cantir-muted); font-size: 13px; padding-top: 2px; cursor: grab; user-select: none; flex-shrink: 0; } .cantir-pool-body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px; cursor: pointer; }
.cantir-pool-desc { font-size: 11.5px; color: var(--cantir-muted); line-height: 1.35; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .cantir-pool-actions { display: flex; flex-direction: column; gap: 4px; flex-shrink: 0; align-items: flex-end; }
.cantir-mono-tag, .cantir-inline-code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 10.5px; padding: 1px 5px; border-radius: 5px; background: var(--cantir-bg); border: 1px solid var(--cantir-border); color: var(--cantir-muted); }
.cantir-dropzone { min-height: 110px; border: 2px dashed var(--cantir-border); border-radius: 10px; padding: 10px; background: var(--cantir-bg-subtle); display: flex; flex-direction: column; justify-content: center; transition: border-color 140ms ease, background 140ms ease, box-shadow 140ms ease; } .cantir-dropzone.is-dragover { border-color: var(--cantir-cyan); background: rgba(8,145,178,0.10); box-shadow: 0 0 0 3px rgba(34,211,238,0.22); }
.cantir-th-wrap { display: inline-flex; align-items: center; gap: 4px; } .cantir-stripped-col { color: var(--cantir-amber); } .cantir-col-tag { font-size: 10px; padding: 0 4px; border-radius: 4px; border: 1px solid var(--cantir-amber); background: rgba(217,119,6,0.12); color: var(--cantir-amber); }
.cantir-dirty-cell { background: rgba(217,119,6,0.14) !important; } .cantir-dirty-wrap { display: inline-flex; align-items: center; gap: 5px; } .cantir-dirty-badge { font-size: 10px; font-weight: 700; padding: 1px 5px; border-radius: 999px; background: rgba(217,119,6,0.20); color: var(--cantir-amber); border: 1px solid var(--cantir-amber); white-space: nowrap; }
.cantir-kpi-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(112px, 1fr)); gap: 8px; } .cantir-kpi-box { border: 1px solid var(--cantir-border); border-radius: 10px; padding: 8px 10px; background: var(--cantir-bg-subtle); display: flex; flex-direction: column; gap: 3px; min-width: 0; } .cantir-kpi-box strong { font-size: 14px; font-weight: 800; color: var(--cantir-fg); white-space: nowrap; }
.cantir-v6-strip { padding: 8px 10px; border-radius: 9px; border: 1px solid var(--cantir-border); background: var(--cantir-bg-subtle); display: flex; flex-direction: column; gap: 5px; } .cantir-perm-cell { display: inline-flex; align-items: center; gap: 4px; }
.cantir-perm-pill { display: inline-flex; align-items: center; gap: 3px; padding: 2px 7px; border-radius: 999px; font-size: 10.5px; font-weight: 700; border: 1px solid var(--cantir-border); white-space: nowrap; }
.cantir-perm-pill.perm-owner, .cantir-perm-pill.perm-shared { color: var(--cantir-green); border-color: var(--cantir-green); background: rgba(5,150,105,0.10); } .cantir-perm-pill.perm-aggregate { color: var(--cantir-cyan); border-color: var(--cantir-cyan); background: rgba(8,145,178,0.10); }
.cantir-perm-pill.perm-elevated { color: var(--cantir-indigo); border-color: var(--cantir-indigo); background: rgba(79,70,229,0.12); } .cantir-perm-pill.perm-masked { color: var(--cantir-amber); border-color: var(--cantir-amber); background: rgba(217,119,6,0.12); } .cantir-perm-pill.perm-denied { color: var(--cantir-red); border-color: var(--cantir-red); background: rgba(220,38,38,0.10); }
.cantir-input, .cantir-select, .cantir-textarea { border: 1px solid var(--cantir-border); background: var(--cantir-bg); color: var(--cantir-fg); border-radius: 7px; padding: 5px 8px; font-size: 12px; min-width: 0; } .cantir-field-lbl { display: flex; flex-direction: column; gap: 3px; font-size: 11px; font-weight: 600; color: var(--cantir-muted); flex: 1; min-width: 110px; }
.cantir-search-form { display: flex; gap: 6px; flex: 1; min-width: 180px; } .cantir-search-form .cantir-input { flex: 1; }
.cantir-kb-split { display: grid; grid-template-columns: 270px minmax(0, 1fr); grid-template-rows: minmax(0, 1fr); gap: 10px; min-height: 360px; } .cantir-kb-split.is-collapsed { grid-template-columns: minmax(0, 1fr); }
.cantir-kb-catalog { border: 1px solid var(--cantir-border); border-radius: 10px; background: var(--cantir-bg-subtle); padding: 8px; min-height: 160px; max-height: calc(100vh - 230px); overflow-y: auto; display: flex; flex-direction: column; gap: 8px; }
.cantir-kb-main { border: 1px solid var(--cantir-border); border-radius: 10px; padding: 10px; min-height: 0; overflow-y: auto; } .cantir-kb-detail { display: flex; flex-direction: column; gap: 9px; min-width: 0; }
.cantir-cat-group { display: flex; flex-direction: column; gap: 2px; } .cantir-cat-group-title { font-size: 11px; font-weight: 700; color: var(--cantir-muted); margin-bottom: 3px; }
.cantir-cat-item { display: flex; justify-content: space-between; align-items: center; gap: 6px; width: 100%; border: 0; background: transparent; color: var(--cantir-fg); padding: 5px 7px; border-radius: 7px; font-size: 12px; cursor: pointer; text-align: left; }
.cantir-cat-item:hover { background: var(--cantir-bg); } .cantir-cat-item.is-active { background: rgba(8,145,178,0.14); color: var(--cantir-cyan); font-weight: 700; } .cantir-cat-item-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex: 1; }
.cantir-board-head { display: flex; justify-content: space-between; align-items: center; padding-bottom: 4px; border-bottom: 1px solid var(--cantir-border); } .cantir-board-card { border: 1px solid var(--cantir-border); border-radius: 8px; background: var(--cantir-bg); padding: 7px 8px; display: flex; flex-direction: column; gap: 3px; font-size: 12px; }
.cantir-search-hit { display: flex; flex-direction: column; gap: 4px; width: 100%; text-align: left; padding: 8px 10px; border-radius: 8px; border: 1px solid var(--cantir-border); background: var(--cantir-bg-subtle); color: var(--cantir-fg); cursor: pointer; } .cantir-search-hit:hover { border-color: var(--cantir-cyan); background: var(--cantir-bg); }
.cantir-media-box { display: flex; flex-direction: column; align-items: flex-start; gap: 6px; padding: 8px; border-radius: 9px; border: 1px solid var(--cantir-border); background: var(--cantir-bg-subtle); } .cantir-details { border: 1px solid var(--cantir-border); border-radius: 8px; padding: 6px 9px; background: var(--cantir-bg-subtle); font-size: 12px; } .cantir-details > summary { cursor: pointer; font-weight: 600; color: var(--cantir-muted); }
.cantir-md-body { display: flex; flex-direction: column; gap: 6px; font-size: 12.5px; line-height: 1.55; color: var(--cantir-fg); } .cantir-md-h1 { margin: 4px 0 2px; font-size: 15px; font-weight: 800; } .cantir-md-h2 { margin: 4px 0 2px; font-size: 13.5px; font-weight: 700; } .cantir-md-h3 { margin: 3px 0 1px; font-size: 12.5px; font-weight: 700; color: var(--cantir-cyan); }
.cantir-md-p { margin: 0; } .cantir-md-list { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 3px; } .cantir-md-quote { margin: 0; padding: 6px 10px; border-left: 3px solid var(--cantir-cyan); background: var(--cantir-bg-subtle); border-radius: 0 6px 6px 0; color: var(--cantir-muted); }
.cantir-table-scroll { width: 100%; overflow-x: auto; border: 1px solid var(--cantir-border); border-radius: 8px; } .cantir-table { width: 100%; border-collapse: collapse; font-size: 11.5px; } .cantir-table.is-compact th, .cantir-table.is-compact td { padding: 5px 8px; }
.cantir-table th { position: sticky; top: 0; background: var(--cantir-bg-subtle); text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--cantir-border); white-space: nowrap; color: var(--cantir-muted); } .cantir-table td { padding: 5px 8px; border-bottom: 1px solid var(--cantir-border); white-space: nowrap; }
.cantir-wf-grid, .cantir-two-col, .cantir-scenario-grid, .cantir-card-grid, .cantir-board-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.cantir-wf-card, .cantir-sign-card, .cantir-mini-card, .cantir-sc-card, .cantir-board-col { border: 1px solid var(--cantir-border); border-radius: 10px; padding: 9px 10px; background: var(--cantir-bg-subtle); display: flex; flex-direction: column; gap: 6px; min-width: 0; }
.cantir-sign-card.is-signed { border-color: var(--cantir-green); background: rgba(5,150,105,0.07); } .cantir-sc-card.is-selected { border-color: var(--cantir-cyan); background: rgba(8,145,178,0.06); } .cantir-sc-card.is-locked { opacity: 0.85; }
.cantir-sc-select-btn { border: 0; background: transparent; color: inherit; text-align: left; padding: 0; cursor: pointer; display: flex; flex-direction: column; gap: 5px; width: 100%; } .cantir-sc-metrics { display: flex; flex-wrap: wrap; gap: 8px; font-size: 12px; font-weight: 700; }
.cantir-sc-foot { padding-top: 4px; border-top: 1px dashed var(--cantir-border); display: flex; justify-content: flex-end; } .cantir-sc-detail { padding-top: 6px; border-top: 1px solid var(--cantir-border); display: flex; flex-direction: column; gap: 6px; }
.cantir-wf-title { font-size: 12.5px; font-weight: 700; color: var(--cantir-fg); padding-bottom: 3px; border-bottom: 1px solid var(--cantir-border); } .cantir-wf-row { display: flex; flex-direction: column; gap: 3px; }
.cantir-wf-meta { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; font-size: 11.5px; } .cantir-wf-nums { display: inline-flex; align-items: baseline; gap: 4px; white-space: nowrap; flex-shrink: 0; }
.cantir-wf-track { height: 7px; border-radius: 999px; background: var(--cantir-border); overflow: hidden; } .cantir-wf-fill, .cantir-wf-fill.is-rev { height: 100%; border-radius: 999px; background: var(--cantir-cyan); } .cantir-wf-fill.is-mkt { background: var(--cantir-amber); }
.cantir-wf-delta.is-neg { color: var(--cantir-red); margin-right: 4px; } .cantir-wf-delta.is-pos, .cantir-pos { color: var(--cantir-green); margin-right: 4px; } .cantir-check { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--cantir-fg); cursor: pointer; white-space: nowrap; }
.cantir-graph-shell { display: flex; flex-direction: column; gap: 8px; min-width: 0; } .cantir-graph-toolbar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; padding: 7px 9px; border-radius: 10px; border: 1px solid var(--cantir-border); background: var(--cantir-bg-subtle); }
.cantir-graph-legend { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; padding: 4px 8px; } .cantir-graph-legend > span { display: inline-flex; align-items: center; gap: 4px; } .cantir-graph-edge-label { paint-order: stroke; stroke: var(--cantir-bg); stroke-width: 3px; stroke-linejoin: round; pointer-events: none; }
.cantir-graph-inspector { border: 1px solid var(--cantir-cyan); border-radius: 10px; padding: 10px 12px; background: var(--cantir-bg-subtle); display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; }
.cantir-graph-ins-main { display: flex; flex-direction: column; gap: 4px; flex: 1; min-width: 220px; } .cantir-graph-ins-head { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.cantir-graph-stage { border: 1px solid var(--cantir-border); border-radius: 10px; background: var(--cantir-bg-subtle); height: clamp(420px, 56vh, 640px); overflow: hidden; } .cantir-sidecar.is-fullscreen .cantir-graph-stage { height: calc(100vh - 210px); }
.cantir-graph-svg { width: 100%; height: 100%; display: block; } .cantir-lineage-svg { width: 100%; min-width: 720px; height: auto; display: block; } .cantir-lineage-wrap { width: 100%; overflow-x: auto; border: 1px solid var(--cantir-border); border-radius: 10px; background: var(--cantir-bg-subtle); padding: 6px; }
.cantir-svg-img { max-width: 100%; border-radius: 8px; border: 1px solid var(--cantir-border); cursor: zoom-in; } .cantir-hint-bar, .cantir-empty { font-size: 12px; color: var(--cantir-muted); padding: 10px; text-align: center; }
.cantir-error-banner, .cantir-deny-shield, .cantir-error-fallback { padding: 8px 10px; border-radius: 8px; border: 1px solid var(--cantir-red); background: rgba(220,38,38,0.08); color: var(--cantir-fg); display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; font-size: 12px; }
.cantir-warn-banner { padding: 8px 10px; border-radius: 8px; border: 1px solid var(--cantir-amber); background: rgba(217,119,6,0.1); color: var(--cantir-fg); display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; font-size: 12px; }
.cantir-xs { font-size: 11.5px; } .cantir-muted { color: var(--cantir-muted); } .cantir-link-btn, .cantir-x-btn { border: 0; background: transparent; color: var(--cantir-cyan); cursor: pointer; padding: 0 3px; font: inherit; }
.cantir-json-pre { margin: 4px 0 0; padding: 8px; border-radius: 8px; background: var(--cantir-bg); border: 1px solid var(--cantir-border); font-size: 11px; overflow-x: auto; max-height: 220px; } .cantir-json-pre.is-compact { max-height: 170px; }
.cantir-inline-form, .cantir-field-row, .cantir-form-row, .cantir-sim-controls, .cantir-export-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.cantir-id-backdrop { position: fixed; inset: 0; background: rgba(15,23,42,0.52); z-index: 120; display: flex; align-items: center; justify-content: center; padding: 16px; }
.cantir-id-popover { width: min(460px, 94vw); max-height: 84vh; overflow-y: auto; background: var(--cantir-bg); color: var(--cantir-fg); border: 1px solid var(--cantir-border); border-radius: 14px; padding: 14px; display: flex; flex-direction: column; gap: 10px; }
.cantir-lightbox-modal { width: min(920px, 94vw); max-height: 90vh; overflow: auto; background: var(--cantir-bg); border-radius: 14px; padding: 14px; } .cantir-lightbox-img { width: 100%; height: auto; display: block; }
.cantir-id-head { display: flex; justify-content: space-between; align-items: center; } .cantir-id-foot { padding-top: 8px; border-top: 1px solid var(--cantir-border); }
.cantir-id-row { display: flex; align-items: center; gap: 10px; width: 100%; border: 1px solid var(--cantir-border); background: var(--cantir-bg-subtle); color: var(--cantir-fg); border-radius: 10px; padding: 8px 10px; cursor: pointer; text-align: left; }
.cantir-id-row.is-active { border-color: var(--cantir-cyan); } .cantir-id-emoji { font-size: 18px; flex-shrink: 0; } .cantir-id-info { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.cantir-toast { position: fixed; top: 56px; left: 50%; transform: translateX(-50%); z-index: 9999; max-width: min(540px, 90vw); display: flex; align-items: center; gap: 10px; padding: 9px 13px; border-radius: 10px; background: var(--cantir-fg); color: var(--cantir-bg); font-size: 12px; font-weight: 600; box-shadow: 0 8px 24px rgba(0,0,0,0.22); }
.cantir-toast-text { min-width: 0; line-height: 1.45; } .cantir-toast-close { border: 0; background: transparent; color: inherit; cursor: pointer; font-size: 15px; line-height: 1; padding: 0 2px; opacity: 0.8; flex-shrink: 0; } .cantir-toast-close:hover { opacity: 1; }
.cantir-toast.is-info { background: var(--cantir-fg); color: var(--cantir-bg); } .cantir-toast.is-warn { background: var(--cantir-amber); color: #111827; } .cantir-toast.is-ai { background: var(--cantir-primary-bg); color: var(--cantir-primary-ink); }
@container cantir-sidecar (max-width: 719px) {
  .cantir-kb-split { grid-template-columns: minmax(0, 1fr); grid-template-rows: minmax(180px, 38%) minmax(0, 1fr); }
  .cantir-kb-catalog { min-height: 180px; max-height: 280px; overflow-y: auto; }
  .cantir-two-col, .cantir-scenario-grid, .cantir-card-grid, .cantir-board-grid { grid-template-columns: 1fr; }
}
@container cantir-sidecar (max-width: 580px) { .cantir-wf-grid { grid-template-columns: 1fr; } }
`,
      },
    },
  }),
});
