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
      useCallback,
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
      { value: "string", label: "文本 (string)" },
      { value: "number", label: "数值 (number)" },
      { value: "integer", label: "整数 (integer)" },
      { value: "boolean", label: "布尔 (boolean)" },
      { value: "array", label: "数组 (array)" },
      { value: "object", label: "对象 (object)" },
    ];

    const FLOW_STEPS = [
      {
        index: 1,
        stepId: "1_ingest",
        shortZh: "接入与上传",
        titleZh: "接入数据源与上传散落知识",
        descZh: "上传散落文件、连接已有只读数据库，或直接使用青岚轻户外 50.5 万行企业演示库。",
      },
      {
        index: 2,
        stepId: "2_preview",
        shortZh: "原库预览",
        titleZh: "预览原库真实数据（一眼看清库里长什么样）",
        descZh: "直接抽样查看原库前 10 行真实记录与脏数据标注，并亲眼验证跨部门 403 权限拦截。",
      },
      {
        index: 3,
        stepId: "3_cleanse",
        shortZh: "清洗重处理",
        titleZh: "搬运与物理清洗（源库只读 → 清洗重处理）",
        descZh: "对原库只读读取，自动完成去重、分转元、北京时间对齐与异常隔离，不改动原库一字节。",
      },
      {
        index: 4,
        stepId: "4_schema",
        shortZh: "JSON设计",
        titleZh: "结构化字段设计（JSON Schema 选配）",
        descZh: "可视化勾选知识库字段、微调口径公式与权限密级，实时生成带 SHA-256 指纹的标准 JSON。",
      },
      {
        index: 5,
        stepId: "5_business_confirm",
        shortZh: "业务确认",
        titleZh: "业务侧统一口径确认（同一工作区内协同）",
        descZh: "财务部与电商部核对三数口径差异并双边签字确认，无需跳转页面，双方确认后解锁终审。",
      },
      {
        index: 6,
        stepId: "6_final_approve",
        shortZh: "终审入库",
        titleZh: "高权限终审入库（合入企业正式知识库）",
        descZh: "核验清洗视图、JSON 哈希与双边口径均已达标后，高权限管理员终审签批并正式入库生效。",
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
      const p = (typeof window !== "undefined" ? window.location.pathname : "") || "";
      if (p.startsWith("/bu/finance")) return BU_PROFILES[1];
      if (p.startsWith("/bu/ecommerce")) return BU_PROFILES[2];
      return BU_PROFILES[0];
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
      // Auto-open Studio Dock on boot unless user explicitly closed it
      return readSession(STORAGE_DOCK_OPEN, "1") !== "0";
    }

    function readInitialDockMode() {
      const m = readSession(STORAGE_DOCK_MODE, "studio");
      return m === "security" ? "security" : "studio";
    }

    function fmtInt(n) {
      if (typeof n !== "number" || !Number.isFinite(n)) return "—";
      return Math.round(n).toLocaleString("zh-CN");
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
      return buId || "未知部门";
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
      return (fields || []).map((f) => ({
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
    // 3. Shared Studio Store (External Store + Live SSE + Debounced Navigation)
    // -------------------------------------------------------------------------

    function createCantirStore() {
      const initialBu = detectActiveBu();
      let state = {
        activeBu: initialBu,
        switchingBu: null,
        dockOpen: readInitialDockOpen(),
        dockMode: readInitialDockMode(), // "studio" | "security"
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
        sources: [],
        connections: [],
        plans: [],
        missions: [],
        contracts: [],
        receipts: [],
        receiptCounts: { total: 0, denied: 0 },
        lastProbe: null,
        sseStatus: "connecting", // "live" | "connecting" | "offline"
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
          proposeBu: null,
          compilePlanId: null,
          autoCleanse: false,
          schemaSave: false,
          pushReview: false,
          confirmBu: null,
          finalApprove: false,
          bridge: false,
          signKey: null,
          probeKind: null,
        },
        banner: null, // { kind: "info"|"ok"|"warn"|"error", text: string }
      };

      const listeners = new Set();
      let eventSource = null;
      let sseWorkspaceId = null;
      let refreshTimer = null;
      let bannerTimer = null;
      let navResetTimer = null;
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

      function syncBodySplitClass() {
        if (typeof document === "undefined" || !document.body) return;
        const splitActive = !disposed && Boolean(state.dockOpen && !state.embeddedMounted);
        document.body.classList.toggle("cantir-split-open", splitActive);
      }

      function setState(patch) {
        state = { ...state, ...patch };
        syncBodySplitClass();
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
          }, ttlMs || 4800);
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

      function connectSse(wsId) {
        if (disposed || !wsId || typeof EventSource === "undefined") return;
        if (sseWorkspaceId === wsId && eventSource) return;
        closeSse();
        sseWorkspaceId = wsId;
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
            es.addEventListener(type, handleEvt);
          }
        } catch (_err) {
          setState({ sseStatus: "offline" });
        }
      }

      function pickDefaultPreviewTable(sources, buId) {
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

      async function refreshWorkspace(wsId) {
        if (disposed || !wsId) return;
        const actorBu = state.activeBu.buId;
        const enc = encodeURIComponent(wsId);
        const results = await Promise.allSettled([
          apiJson(`/api/workspaces/${enc}`),
          apiJson(`/api/workspaces/${enc}/sources?actor_bu=${encodeURIComponent(actorBu)}`),
          apiJson(`/api/workspaces/${enc}/kb/pipeline`),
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
        if (results[3].status === "fulfilled" && results[3].value) {
          next.connections = results[3].value.connections || (Array.isArray(results[3].value) ? results[3].value : []);
        } else if (next.pipeline && Array.isArray(next.pipeline.connections)) {
          next.connections = next.pipeline.connections;
        }
        if (results[4].status === "fulfilled" && results[4].value) next.plans = results[4].value.plans || [];
        if (results[5].status === "fulfilled" && results[5].value) next.missions = results[5].value.missions || [];
        if (results[6].status === "fulfilled" && results[6].value) next.contracts = results[6].value.contracts || [];
        if (results[7].status === "fulfilled" && results[7].value) {
          next.receipts = results[7].value.receipts || [];
          next.receiptCounts = {
            total: results[7].value.total_count || next.receipts.length,
            denied: results[7].value.denied_count || 0,
          };
        }

        const effectiveSources = next.sources || state.sources;
        if (!state.previewTable && effectiveSources.length > 0) {
          next.previewTable = pickDefaultPreviewTable(effectiveSources, state.previewBu);
        }
        if (!state.compareTable && effectiveSources.length > 0) {
          next.compareTable = pickDefaultPreviewTable(effectiveSources, "ecom_bu");
        }

        setState(next);
        connectSse(wsId);
      }

      async function hydrate() {
        if (disposed) return;
        const bu = detectActiveBu();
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
      // Dock & Step Controls (Seamless DockKit + Overlay Drawer Coordination)
      // -----------------------------------------------------------------------

      function setActiveStep(stepIndex) {
        const safe = Math.min(6, Math.max(1, Number(stepIndex) || 1));
        writeSession(STORAGE_ACTIVE_STEP, String(safe));
        writeSession(STORAGE_DOCK_MODE, "studio");
        setState({ activeStep: safe, dockMode: "studio" });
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
        // Only open DockKit tab when an active conversation session exists in the DOM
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
        const mode = targetMode === "security" ? "security" : "studio";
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
          // If the user closed the native DockKit tab directly, don't flash the overlay drawer back open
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
          notify("ok", `演示案例库已就绪：共加载 ${fmtInt(rows)} 行真实业务样例数据（11 张表）。`);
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
          notify("ok", `已上传「${file.name}」（${fmtInt(res?.row_count || 0)} 行），可前往第 2 步直接预览。`);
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
            (res && (res.health_message_zh || res.status_zh || res.message_zh)) || "已通过只读校验并接入工作区";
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

      async function loadTablePreview(tableName, actorBu) {
        const wsId = state.workspaceId;
        const targetTable = tableName || state.previewTable;
        const targetBu = actorBu || state.previewBu || state.activeBu.buId;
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
            `/api/workspaces/${encodeURIComponent(wsId)}/sources/${encodeURIComponent(targetTable)}/preview?actor_bu=${encodeURIComponent(targetBu)}&stage=raw&limit=10`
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
                  "当前视角无权查看对方绝密原始数据，请切换归属部门查看或进入第 3 步清洗聚合视图。",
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

        setState({
          compareTable: targetTable,
          compareLoading: true,
          compareError: null,
        });

        const encWs = encodeURIComponent(wsId);
        const encTbl = encodeURIComponent(targetTable);
        const encBu = encodeURIComponent(ownerBu);
        const [rawRes, silverRes] = await Promise.allSettled([
          apiJson(`/api/workspaces/${encWs}/sources/${encTbl}/preview?actor_bu=${encBu}&stage=raw&limit=6`),
          apiJson(`/api/workspaces/${encWs}/sources/${encTbl}/preview?actor_bu=${encBu}&stage=silver&limit=6`),
        ]);
        if (disposed) return;
        const errMsg =
          silverRes.status === "rejected"
            ? silverRes.reason?.message || "尚未编译该表的清洗视图，请先完成对应部门的只读清洗编译。"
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
        const nextBu = buId || state.previewBu;
        setState({ activeStep: 2, dockMode: "studio", previewTable: tableName, previewBu: nextBu });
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
          notify("ok", `${buLabelZh(buId)}清洗方案 v${plan.version} 已生成，请核对隔离行数后确认编译。`);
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
          notify("ok", `${buLabelZh(plan.bu_id)}只读清洗视图已编译生效（已隔离 ${fmtInt(qCount)} 行脏数据，原库零改动）。`);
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
          notify("ok", "电商部与财务部只读清洗视图均已编译完成！现在可对比清洗前后样本或进入第 4 步。");
          await refreshWorkspace(wsId);
          loadBeforeAfterCompare(state.compareTable || "ods_ch_order_events_raw");
        } catch (err) {
          notify("error", `一键只读清洗中断：${err.message}`);
        } finally {
          setBusy({ autoCleanse: false });
        }
      }

      // -----------------------------------------------------------------------
      // Step 4, 5, 6 Actions: Schema Draft, Push Review, Dual Confirm, Final Approve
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
          notify("ok", `字段草案已保存（v${draft?.version || 1} · 指纹 ${shortHash(draft?.schema_sha256)}）。`);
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
              note: note || "已完成 JSON 字段设计，推送给财务部与电商部核对确认。",
            }),
          });
          notify("ok", "已锁定字段指纹并推送给业务确认，请在第 5 步完成双边签字。");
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
              note: String(note || "").trim() || `${buLabelZh(actorBu)}已核对字段口径与密级分级无误。`,
            }),
          });
          if (decision === "rejected") {
            notify("warn", `${buLabelZh(actorBu)}已退回修改，可返回第 4 步微调 JSON 字段后重新推送。`);
          } else if (resp && resp.final_approval_unlocked) {
            notify("ok", `${buLabelZh(actorBu)}已签字确认！双方口径已统一，第 6 步高权限终审入库已解锁。`);
          } else {
            notify("ok", `${buLabelZh(actorBu)}已完成口径确认（1/2），等待另一部门确认后解锁终审。`);
          }
          await refreshWorkspace(wsId);
          return true;
        } catch (err) {
          notify("error", `${buLabelZh(actorBu)}确认提交失败：${err.message}`);
          return false;
        } finally {
          setBusy({ confirmBu: null });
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
              approver_name: String(approverName || "").trim() || "数据治理负责人（高权限管理员）",
              version,
              schema_sha256: schemaSha256,
              note: String(note || "").trim() || "核验清洗视图、JSON 结构指纹与双边口径一致，批准正式入库。",
            }),
          });
          const entry = (res && res.entry) || res;
          notify("ok", `终审通过！企业知识库条目 ${entry?.version || "v1.0"} 已正式生效入库。`, 6500);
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
              ? `权限网关已成功拦截（HTTP ${res.http_status}）· 零数据泄露（leaked=0）`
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
      // Starter Prompt Dispatch to dsh Composer
      // -----------------------------------------------------------------------

      function getActiveSessionShell() {
        try {
          const conv = services.conversation;
          if (!conv || !conv.input || typeof conv.input.shell !== "function") return null;
          const host = document.querySelector("[data-conversation-session]");
          const sessionId = host && host.getAttribute("data-conversation-session");
          if (!sessionId) return null;
          return conv.input.shell(sessionId);
        } catch (_e) {
          return null;
        }
      }

      function fillComposerDom(promptText) {
        const shell = getActiveSessionShell();
        if (shell && typeof shell.setDraft === "function") {
          shell.setDraft(promptText);
          if (typeof shell.focus === "function") shell.focus();
          return true;
        }
        try {
          const input = document.querySelector("[data-composer-input]");
          if (!input) return false;
          input.focus();
          if (typeof DataTransfer !== "undefined" && typeof ClipboardEvent !== "undefined") {
            const dt = new DataTransfer();
            dt.setData("text/plain", promptText);
            input.dispatchEvent(new ClipboardEvent("paste", { bubbles: true, cancelable: true, clipboardData: dt }));
            return true;
          }
          return false;
        } catch (_e) {
          return false;
        }
      }

      async function dispatchStarterPrompt(promptText, prefillOnly) {
        const shell = getActiveSessionShell();
        if (shell && typeof shell.setDraft === "function") {
          shell.setDraft(promptText);
          if (typeof shell.focus === "function") shell.focus();
          if (!prefillOnly && typeof shell.submit === "function") {
            try {
              shell.submit("queue");
              notify("ok", "已将指令发送给 Cantir 智能助手。");
              return;
            } catch (_err) {
              // Keep draft prefilled when submit is unavailable
            }
          }
          notify("info", "已填入对话输入框，按回车即可发送。");
          return;
        }
        if (fillComposerDom(promptText)) {
          notify("info", "已填入对话输入框，按回车即可发送。");
          return;
        }
        if (navigator.clipboard && navigator.clipboard.writeText) {
          try {
            await navigator.clipboard.writeText(promptText);
            notify("info", "指令已复制，粘贴到左侧输入框即可发送。");
            return;
          } catch (_e) {
            // ignore
          }
        }
        notify("warn", "请点击左侧对话输入框后再发送快捷指令。");
      }

      return {
        services,
        getSnapshot: () => state,
        subscribe: (fn) => {
          listeners.add(fn);
          return () => listeners.delete(fn);
        },
        switchBu,
        setActiveStep,
        openOrToggleDockMode,
        closeDock,
        notifyEmbeddedMount,
        tryOpenNativeDock,
        setReceiptFilter: (receiptFilter) => setState({ receiptFilter }),
        setCompareView: (compareView) => setState({ compareView }),
        clearBanner: () => setState({ banner: null }),
        notify,
        hydrate,
        refresh: () => (state.workspaceId ? refreshWorkspace(state.workspaceId) : hydrate()),
        seedData,
        uploadKnowledgeFile,
        createDbConnection,
        loadTablePreview,
        loadBeforeAfterCompare,
        jumpToPreviewSource,
        proposePlanForBu,
        compilePlan,
        autoCleanseBothBus,
        saveSchemaDraft,
        pushSchemaReview,
        submitBusinessConfirm,
        submitFinalApprove,
        runDeterministicBridge,
        signTicket,
        runProbe,
        dispatchStarterPrompt,
        dispose: () => {
          disposed = true;
          syncBodySplitClass();
          closeSse();
          if (refreshTimer) clearTimeout(refreshTimer);
          if (bannerTimer) clearTimeout(bannerTimer);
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
    // 6. Clean Chinese Hero Frame (`conversation.hero.frame` HOC)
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

        const hasFloatingDrawer = snap.dockOpen && !snap.embeddedMounted;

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
              { className: "cantir-starters-wrap", "aria-label": "快捷引导指令" },
              h(
                "div",
                { className: "cantir-starters-meta" },
                h("span", { className: "cantir-starters-eyebrow" }, "新手推荐 · 点一下直接体验 6 步知识库构建"),
                h(
                  "span",
                  {
                    className: "cantir-starters-bu",
                    title: `独立操作系统进程 ${snap.activeBu.path} · 本地单机角色仿真 (local-simulated-bu-actor)`,
                  },
                  `当前部门进程：${snap.activeBu.labelZh}`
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
        const dockVisible = Boolean(snap.dockOpen || snap.embeddedMounted);
        const studioActive = dockVisible && snap.dockMode === "studio";
        const securityActive = dockVisible && snap.dockMode === "security";
        const isMerged = Boolean(snap.pipeline && snap.pipeline.final_approval && snap.pipeline.final_approval.approved);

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
            h(
              "span",
              {
                className: "cantir-meta-pill cantir-lockdown-pill",
                title: LOCKDOWN_TOOLTIP,
              },
              h("span", { className: "cantir-shield-dot" }),
              "安全沙箱已锁"
            ),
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
            )
          )
        );
      };
    }

    // -------------------------------------------------------------------------
    // 8. Visual 6-Step Connected Flowchart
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
          : h("span", { className: "cantir-muted" }, "也可直接在左侧与智能助手对话推进"),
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

    // -------------------------------------------------------------------------
    // 9. Focused Chinese Panels for All 6 Steps
    // -------------------------------------------------------------------------

    // --- Step 1: 接入数据源与上传散落知识 ---
    function Step1IngestPanel({ snap, store }) {
      const ws = snap.workspace;
      const pipe = snap.pipeline || {};
      const uploads = pipe.uploads || [];
      const connections = (pipe.connections && pipe.connections.length > 0 ? pipe.connections : snap.connections) || [];

      const [uploadBu, setUploadBu] = useState("ecom_bu");
      const [dragActive, setDragActive] = useState(false);
      const [dbOpen, setDbOpen] = useState(false);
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

      const finSources = snap.sources.filter((s) => s.bu_id === "fin_bu");
      const ecomSources = snap.sources.filter((s) => s.bu_id === "ecom_bu");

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
        if (ok) {
          setDbForm((prev) => ({ ...prev, name: "" }));
        }
      };

      return h(
        "div",
        { className: "cantir-step-body", "data-cantir-panel": "step-1" },
        // Card A: Upload scattered knowledge files
        h(
          "section",
          { className: "cantir-card" },
          h(
            "div",
            { className: "cantir-card-head" },
            h("strong", null, "卡片 A · 上传散落知识文件"),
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
              snap.busy.upload ? "正在安全解析并入暂存区…" : "点击或拖拽文件到此处上传"
            ),
            h(
              "div",
              { className: "cantir-muted" },
              "支持 .csv / .json / .md / .txt / .xlsx（制度文档、会议纪要、业务台账，≤ 10 MB）"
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
                    h(
                      "div",
                      { className: "cantir-mini-item-main" },
                      h("strong", { className: "cantir-ellipsis" }, u.filename || tbl),
                      h(
                        "span",
                        { className: "cantir-muted" },
                        `${buLabelZh(u.bu_id)} · ${
                          u.row_count != null
                            ? `${fmtInt(u.row_count)} 行${u.column_count ? ` / ${u.column_count} 列` : ""}`
                            : u.kind || "文档"
                        }`
                      )
                    ),
                    h(
                      "button",
                      {
                        type: "button",
                        className: "cantir-btn cantir-btn-xs",
                        onClick: () => store.jumpToPreviewSource(tbl, u.bu_id),
                      },
                      "去预览 →"
                    )
                  );
                })
              )
            : null
        ),

        // Card B: Connect existing read-only database (collapsible)
        h(
          "section",
          { className: "cantir-card" },
          h(
            "div",
            { className: "cantir-card-head" },
            h(
              "div",
              { className: "cantir-row-gap" },
              h("strong", null, "卡片 B · 连接已有数据库（只读，不改原库）"),
              connections.length > 0
                ? h("span", { className: "cantir-tag is-pass" }, `已接入 ${connections.length}`)
                : null
            ),
            h(
              "button",
              {
                type: "button",
                className: "cantir-btn cantir-btn-xs",
                onClick: () => setDbOpen((v) => !v),
              },
              dbOpen ? "收起表单" : "配置只读连接"
            )
          ),
          dbOpen
            ? h(
                "form",
                { className: "cantir-form-grid", onSubmit: onConnectSubmit },
                h(
                  "label",
                  { className: "cantir-field cantir-col-2" },
                  h("span", null, "连接名称"),
                  h("input", {
                    className: "cantir-input",
                    value: dbForm.name,
                    placeholder: "例如：电商只读 ClickHouse 库",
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
                    h("option", { value: "clickhouse_http" }, "ClickHouse (HTTP 只读)"),
                    h("option", { value: "postgres_ro" }, "PostgreSQL (只读)"),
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
                  h("span", null, "主机地址"),
                  h("input", {
                    className: "cantir-input",
                    value: dbForm.host,
                    placeholder: "127.0.0.1",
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
                    placeholder: dbForm.adapter_kind === "duckdb_local" ? "本地引擎无需端口" : "8123",
                    value: dbForm.adapter_kind === "duckdb_local" ? "" : dbForm.port,
                    onChange: (e) => setDbForm({ ...dbForm, port: Number(e.target.value) }),
                  })
                ),
                h(
                  "label",
                  { className: "cantir-field" },
                  h("span", null, "数据库名"),
                  h("input", {
                    className: "cantir-input",
                    value: dbForm.database,
                    placeholder: "qinglan_ods",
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
                    placeholder: "cantir_ro",
                    onChange: (e) => setDbForm({ ...dbForm, username: e.target.value }),
                  })
                ),
                h(
                  "div",
                  { className: "cantir-col-2 cantir-card-head" },
                  h("span", { className: "cantir-muted" }, "强制只读模式（绝不修改源库，不保存明文密码）"),
                  h(
                    "button",
                    {
                      type: "submit",
                      className: "cantir-btn cantir-btn-primary",
                      disabled: snap.busy.connection,
                    },
                    snap.busy.connection ? "正在检测…" : "一键测试并接入"
                  )
                )
              )
            : h(
                "div",
                { className: "cantir-muted" },
                "支持 ClickHouse / PostgreSQL / 本地 DuckDB 只读直连，不重建采集链路、不写入原库。"
              ),
          connections.length > 0
            ? h(
                "div",
                { className: "cantir-mini-list" },
                connections.map((c) =>
                  h(
                    "div",
                    { className: "cantir-mini-item", key: c.connection_id || c.name },
                    h(
                      "div",
                      { className: "cantir-mini-item-main" },
                      h("strong", null, c.name),
                      h(
                        "span",
                        { className: "cantir-muted", title: c.health_message_zh || "" },
                        `${buLabelZh(c.bu_id)} · ${c.adapter_kind} · ${c.database || ""}${
                          c.health_message_zh ? ` · ${c.health_message_zh}` : ""
                        }`
                      )
                    ),
                    h(
                      "span",
                      { className: `cantir-tag ${c.status === "connected" || c.status === "validated" ? "is-pass" : "is-info"}` },
                      c.status_zh || "只读已登记"
                    )
                  )
                )
              )
            : null
        ),

        // Card C: Enterprise Demo Case Dataset (Qinglan 505k rows / 11 tables)
        h(
          "section",
          { className: "cantir-card cantir-card-highlight" },
          h(
            "div",
            { className: "cantir-card-head" },
            h(
              "div",
              { className: "cantir-row-gap" },
              h("strong", null, "卡片 C · 企业演示案例库（青岚轻户外）"),
              ws && ws.seeded
                ? h("span", { className: "cantir-tag is-pass" }, `已自动就绪 · ${fmtInt(ws.total_rows)} 行`)
                : h("span", { className: "cantir-tag is-warn" }, "待初始化")
            ),
            h(
              "button",
              {
                type: "button",
                className: "cantir-btn cantir-btn-xs",
                disabled: snap.busy.seed || !snap.workspaceId,
                onClick: () => store.seedData(),
              },
              snap.busy.seed ? "加载中…" : ws && ws.seeded ? "重新加载演示库" : "一键加载 50.5 万行"
            )
          ),
          h(
            "div",
            { className: "cantir-bu-overview-grid" },
            h(
              "div",
              { className: "cantir-bu-box is-fin" },
              h("div", { className: "cantir-bu-box-head" }, h("strong", null, "财务部原库"), h("span", null, `${finSources.length || 4} 张表`)),
              h("div", { className: "cantir-muted" }, "收入确认总账、营销费用补计、利润表、渠道预算映射"),
              finSources.length > 0
                ? h(
                    "button",
                    {
                      type: "button",
                      className: "cantir-link-btn",
                      onClick: () => store.jumpToPreviewSource(finSources[0].table_name, "fin_bu"),
                    },
                    "直接预览财务原表 →"
                  )
                : null
            ),
            h(
              "div",
              { className: "cantir-bu-box is-ecom" },
              h("div", { className: "cantir-bu-box-head" }, h("strong", null, "电商部原库"), h("span", null, `${ecomSources.length || 7} 张表`)),
              h("div", { className: "cantir-muted" }, "订单流水、售后退款、广告投放、SKU底价、用户明细等"),
              ecomSources.length > 0
                ? h(
                    "button",
                    {
                      type: "button",
                      className: "cantir-link-btn",
                      onClick: () => store.jumpToPreviewSource(ecomSources[0].table_name, "ecom_bu"),
                    },
                    "直接预览电商原表 →"
                  )
                : null
            )
          )
        ),

        h(StepFooterNav, {
          stepIndex: 1,
          nextLabel: "下一步：预览原库真实数据 →",
          store,
        })
      );
    }

    // --- Step 2: 预览原库真实数据 ---
    function Step2PreviewPanel({ snap, store }) {
      const sources = snap.sources || [];
      const uploads = (snap.pipeline && snap.pipeline.uploads) || [];

      // Combine catalog sources + uploaded files (deduped by table_name)
      const tableOptions = [];
      const seen = new Set();
      for (const s of sources) {
        if (!s || !s.table_name || seen.has(s.table_name)) continue;
        seen.add(s.table_name);
        tableOptions.push({
          table_name: s.table_name,
          bu_id: s.bu_id,
          access_tier: s.access_tier,
          row_count: s.row_count,
          labelZh: tableDisplayZh(s.table_name, s.description),
        });
      }
      for (const u of uploads) {
        const tbl = u.table_name || u.source_table || u.filename;
        if (!tbl || seen.has(tbl)) continue;
        seen.add(tbl);
        tableOptions.push({
          table_name: tbl,
          bu_id: u.bu_id || "ecom_bu",
          access_tier: u.access_tier || "SHARED_CONTRACT",
          row_count: u.row_count,
          labelZh: `上传文件：${u.filename || tbl}`,
        });
      }

      // Auto-load sample preview on entering Step 2
      useEffect(() => {
        if (!snap.workspaceId || !snap.previewTable) return;
        const alreadyLoaded =
          snap.previewData &&
          snap.previewData.table_name === snap.previewTable &&
          !snap.previewError;
        const alreadyDenied =
          snap.previewDenied &&
          snap.previewDenied.table_name === snap.previewTable &&
          !snap.previewLoading;
        if (!alreadyLoaded && !alreadyDenied && !snap.previewLoading) {
          store.loadTablePreview(snap.previewTable, snap.previewBu);
        }
      }, [snap.workspaceId, snap.previewTable]);

      const perspectiveTabs = [
        { buId: "ecom_bu", label: "电商部原库" },
        { buId: "fin_bu", label: "财务部原库" },
        { buId: "federation_mediator", label: "跨部门总控视角" },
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
        const key = `${hl.row_index}:${hl.column}`;
        hlMap[key] = hl;
        if (hl.badge_zh && !seenBadges.has(hl.badge_zh)) {
          seenBadges.add(hl.badge_zh);
          uniqueBadges.push(hl.badge_zh);
        }
      }

      return h(
        "div",
        { className: "cantir-step-body", "data-cantir-panel": "step-2" },
        // Perspective Switcher Bar
        h(
          "section",
          { className: "cantir-card" },
          h(
            "div",
            { className: "cantir-card-head" },
            h("strong", null, "选择当前查看视角（实时触发权限网关校验）"),
            h("span", { className: "cantir-muted" }, "不跳转页面")
          ),
          h(
            "div",
            { className: "cantir-seg-bar", role: "tablist" },
            perspectiveTabs.map((tab) =>
              h(
                "button",
                {
                  key: tab.buId,
                  type: "button",
                  role: "tab",
                  "aria-selected": snap.previewBu === tab.buId,
                  className: `cantir-seg-btn${snap.previewBu === tab.buId ? " is-active" : ""}`,
                  onClick: () => store.loadTablePreview(snap.previewTable || (tableOptions[0] && tableOptions[0].table_name), tab.buId),
                },
                tab.label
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
                "aria-label": "选择要预览的数据表或上传文件",
                value: snap.previewTable || "",
                onChange: (e) => store.loadTablePreview(e.target.value, snap.previewBu),
              },
              tableOptions.length === 0
                ? h("option", { value: "" }, "暂无可预览的数据表（请先在第 1 步加载或上传）")
                : tableOptions.map((opt) =>
                    h(
                      "option",
                      { key: opt.table_name, value: opt.table_name },
                      `[${buLabelZh(opt.bu_id)}] ${opt.labelZh} · ${tierLabelZh(opt.access_tier)}${
                        opt.row_count != null ? ` (${fmtInt(opt.row_count)} 行)` : ""
                      }`
                    )
                  )
            ),
            h(
              "button",
              {
                type: "button",
                className: "cantir-btn",
                disabled: snap.previewLoading || !snap.previewTable,
                onClick: () => store.loadTablePreview(snap.previewTable, snap.previewBu),
              },
              snap.previewLoading ? "加载中…" : "重新抽样"
            )
          )
        ),

        // Real Sample Table OR Friendly 403 Policy Denial Card
        snap.previewLoading
          ? h("div", { className: "cantir-card cantir-empty" }, "正在经由权限网关抽样读取真实前 10 行数据…")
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
                  h("div", { className: "cantir-muted" }, "跨部门零泄露边界生效 · 未泄露任何一行原始数据")
                )
              ),
              h(
                "p",
                { className: "cantir-403-msg" },
                denied.message_zh ||
                  "当前视角无权查看对方绝密原始数据，请切换归属部门查看或进入第 3 步清洗聚合视图。"
              ),
              h(
                "div",
                { className: "cantir-pill-row" },
                denied.owner_bu
                  ? h("span", { className: "cantir-mini-pill" }, `数据归属：${buLabelZh(denied.owner_bu)}`)
                  : null,
                h(
                  "span",
                  { className: `cantir-tier-pill is-${tierSlug(denied.requested_tier)}` },
                  `密级：${tierLabelZh(denied.requested_tier)}`
                ),
                denied.receipt_id
                  ? h("span", { className: "cantir-mini-pill cantir-mono" }, `审计回执：${shortHash(denied.receipt_id)}`)
                  : null
              ),
              h(
                "div",
                { className: "cantir-row-gap cantir-wrap" },
                denied.owner_bu
                  ? h(
                      "button",
                      {
                        type: "button",
                        className: "cantir-btn cantir-btn-primary",
                        onClick: () => store.loadTablePreview(snap.previewTable, denied.owner_bu),
                      },
                      `切换为「${buLabelZh(denied.owner_bu)}」查看原表`
                    )
                  : null,
                h(
                  "button",
                  {
                    type: "button",
                    className: "cantir-btn",
                    onClick: () => store.setActiveStep(3),
                  },
                  "前往第 3 步：生成脱敏清洗视图 →"
                )
              )
            )
          : snap.previewError
          ? h("div", { className: "cantir-card cantir-empty" }, `预览暂时不可用：${snap.previewError}`)
          : preview
          ? h(
              "section",
              { className: "cantir-card" },
              h(
                "div",
                { className: "cantir-card-head" },
                h(
                  "div",
                  { className: "cantir-row-gap cantir-wrap" },
                  h("strong", null, tableDisplayZh(preview.table_name)),
                  h("span", { className: `cantir-tier-pill is-${tierSlug(preview.access_tier)}` }, tierLabelZh(preview.access_tier))
                ),
                h(
                  "span",
                  { className: "cantir-muted" },
                  `共 ${fmtInt(preview.total_rows)} 行 · 抽样前 ${rows.length} 行`
                )
              ),
              highlights.length > 0
                ? h(
                    "div",
                    { className: "cantir-dirty-alert" },
                    h("strong", null, `已标出 ${highlights.length} 处原库脏数据问题：`),
                    h(
                      "div",
                      { className: "cantir-pill-row" },
                      uniqueBadges.map((b) => h("span", { key: b, className: "cantir-dirty-chip" }, b))
                    )
                  )
                : h("div", { className: "cantir-clean-note" }, "当前抽样样本未检测到明显脏数据异常。"),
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
                    `权限放行审计回执：${preview.receipt_id} · 视角：${buLabelZh(snap.previewBu)}`
                  )
                : null
            )
          : h("div", { className: "cantir-card cantir-empty" }, "请从上方选择一张数据表查看真实样本。"),

        h(StepFooterNav, {
          stepIndex: 2,
          nextLabel: "下一步：开始只读物理清洗 →",
          store,
        })
      );
    }

    // --- Step 3: 搬运与物理清洗（源库只读 → 清洗重处理） ---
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

      const renderBuPlanCard = (buId) => {
        const plan = latestPlanByBu[buId];
        const compiled = Boolean(plan && plan.status === "compiled");
        return h(
          "div",
          { className: `cantir-card${compiled ? " is-done-card" : ""}`, key: buId },
          h(
            "div",
            { className: "cantir-card-head" },
            h("strong", null, `${buLabelZh(buId)} · 物理清洗任务`),
            compiled
              ? h("span", { className: "cantir-tag is-pass" }, "已完成只读视图")
              : plan
              ? h("span", { className: "cantir-tag is-info" }, `方案 v${plan.version} 待确认编译`)
              : h("span", { className: "cantir-tag is-muted" }, "待检测")
          ),
          !plan
            ? h(
                "div",
                { className: "cantir-row-stretch" },
                h("span", { className: "cantir-muted" }, "扫描重复行、金额单位、时区偏移与异常状态码"),
                h(
                  "button",
                  {
                    type: "button",
                    className: "cantir-btn",
                    disabled: !ws || !ws.seeded || snap.busy.proposeBu !== null || snap.busy.autoCleanse,
                    onClick: () => store.proposePlanForBu(buId),
                  },
                  snap.busy.proposeBu === buId ? "检测中…" : "检测并生成方案"
                )
              )
            : h(
                Fragment,
                null,
                h(
                  "div",
                  { className: "cantir-metric-strip" },
                  h(
                    "div",
                    null,
                    h("span", { className: "cantir-muted" }, "隔离异常行"),
                    h("strong", null, `${fmtInt(plan.spec ? plan.spec.quarantine_preview_rows : 0)} 行`)
                  ),
                  h(
                    "div",
                    null,
                    h("span", { className: "cantir-muted" }, "只读规则"),
                    h("strong", null, `${((plan.spec && plan.spec.rules) || []).length} 条`)
                  ),
                  h(
                    "div",
                    null,
                    h("span", { className: "cantir-muted" }, "剥离敏感列"),
                    h("strong", null, `${((plan.spec && plan.spec.stripped_restricted_columns) || []).length} 列`)
                  )
                ),
                plan.spec && Array.isArray(plan.spec.dry_run_deltas) && plan.spec.dry_run_deltas.length > 0
                  ? h(
                      "div",
                      { className: "cantir-deltas" },
                      plan.spec.dry_run_deltas.slice(0, 3).map((d, i) =>
                        h(
                          "div",
                          { className: "cantir-delta-row", key: i },
                          h("span", null, d.metric_name),
                          h(
                            "span",
                            { className: "cantir-mono" },
                            `${fmtWan(d.naive_value_wan)} → ${fmtWan(d.cleaned_value_wan)} (${fmtWan(d.delta_wan, true)})`
                          )
                        )
                      )
                    )
                  : null,
                compiled
                  ? h(
                      "div",
                      { className: "cantir-compiled-note" },
                      `✓ 已生成只读标准视图（${plan.compiled_result ? plan.compiled_result.schema_name : "silver"}），原库数据 0 修改。`
                    )
                  : h(
                      "button",
                      {
                        type: "button",
                        className: "cantir-btn cantir-btn-primary",
                        disabled: snap.busy.compilePlanId !== null || snap.busy.autoCleanse,
                        onClick: () => store.compilePlan(plan),
                      },
                      snap.busy.compilePlanId === plan.plan_id ? "正在编译只读视图…" : "确认编译只读标准视图"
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
        // Top 3-stage miniature pipeline diagram
        h(
          "div",
          { className: "cantir-cleanse-flow" },
          h("div", { className: "cantir-cf-node" }, h("strong", null, "源库只读读取"), h("span", null, "原库零写入")),
          h("span", { className: "cantir-arrow" }, "→"),
          h(
            "div",
            { className: "cantir-cf-node is-mid" },
            h("strong", null, "物理清洗规则"),
            h("span", null, "去重 · 分转元 · 北京时间 · 状态归一 · 异常隔离")
          ),
          h("span", { className: "cantir-arrow" }, "→"),
          h("div", { className: "cantir-cf-node is-end" }, h("strong", null, "清洗后标准视图"), h("span", null, "脱敏可用"))
        ),

        // One-click auto-cleanse CTA banner
        !bothCompiled
          ? h(
              "div",
              { className: "cantir-summary-bar" },
              h(
                "div",
                null,
                h("strong", null, "一键完成双部门只读清洗"),
                h("div", { className: "cantir-muted" }, "自动串联检测 → 生成规则 → 编译标准视图，全程不修改源库。")
              ),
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

        renderBuPlanCard("ecom_bu"),
        renderBuPlanCard("fin_bu"),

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
                    "清洗前（原库）"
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
                    "清洗后（标准视图）"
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
                    h(
                      "option",
                      { key: t.table_name, value: t.table_name },
                      `[${buLabelZh(t.bu_id)}] ${tableDisplayZh(t.table_name)}`
                    )
                  )
                ),
                h(
                  "button",
                  {
                    type: "button",
                    className: "cantir-btn",
                    disabled: snap.compareLoading,
                    onClick: () =>
                      store.loadBeforeAfterCompare(
                        snap.compareTable || (comparableTables[0] && comparableTables[0].table_name)
                      ),
                  },
                  snap.compareLoading ? "拉取对比中…" : "拉取样本对比"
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
                          `✓ 清洗后标准视图${activeCompare.silver_view_name ? ` (${activeCompare.silver_view_name})` : ""}：共 ${fmtInt(activeCompare.total_rows)} 行 · 0 处脏数据异常 · 绝密敏感列已自动剥离`
                        )
                      : h(
                          "div",
                          { className: "cantir-dirty-alert" },
                          `原库样本：检测到 ${(activeCompare.dirty_highlights || []).length} 处脏数据单元格（红框标注）`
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
                            compareCols.map((c) => h("th", { key: c.name }, c.name))
                          )
                        ),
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
                : h("div", { className: "cantir-muted" }, "点击「拉取样本对比」即可切换查看清洗前与清洗后的真实数据变化。")
            )
          : null,

        h(StepFooterNav, {
          stepIndex: 3,
          nextLabel: "下一步：设计知识库 JSON 字段 →",
          nextHighlight: bothCompiled,
          store,
        })
      );
    }

    // --- Step 4: 结构化字段设计（JSON Schema 选配） ---
    function Step4SchemaPanel({ snap, store }) {
      const pipe = snap.pipeline || {};
      const serverDraft = pipe.schema_draft || null;
      const serverKey = serverDraft
        ? `${serverDraft.draft_id || "draft"}:${serverDraft.version || 0}:${serverDraft.schema_sha256 || ""}`
        : "";

      const [entityName, setEntityName] = useState(
        (serverDraft && serverDraft.entity_name_zh) || "青岚轻户外·跨部门月度经营对账知识条目"
      );
      const [fields, setFields] = useState((serverDraft && serverDraft.fields) || []);
      const [syncedKey, setSyncedKey] = useState(serverKey);
      const [hasLocalEdits, setHasLocalEdits] = useState(false);
      const [jsonExpanded, setJsonExpanded] = useState(false);

      useEffect(() => {
        if (serverDraft && serverKey !== syncedKey && !hasLocalEdits) {
          setEntityName(serverDraft.entity_name_zh || "青岚轻户外·跨部门月度经营对账知识条目");
          setFields(Array.isArray(serverDraft.fields) ? serverDraft.fields.map((f) => ({ ...f })) : []);
          setSyncedKey(serverKey);
        }
      }, [serverKey, syncedKey, hasLocalEdits]);

      const updateField = (idx, patch) => {
        setHasLocalEdits(true);
        setFields((prev) => prev.map((item, i) => (i === idx ? { ...item, ...patch } : item)));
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
          setSyncedKey(`${saved.draft_id || "draft"}:${saved.version || 0}:${saved.schema_sha256 || ""}`);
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
        if (ok) {
          store.setActiveStep(5);
        }
      };

      const selectedCount = fields.filter((f) => f.selected).length;
      const previewSchemaObj =
        !hasLocalEdits && serverDraft && serverDraft.compiled_json_schema
          ? serverDraft.compiled_json_schema
          : buildLiveJsonSchema(entityName, fields);
      const previewJsonText = JSON.stringify(previewSchemaObj, null, 2);

      const copyJson = async () => {
        try {
          if (navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(previewJsonText);
            store.notify("ok", "标准 JSON 字段定义已复制到剪贴板。");
          }
        } catch (_e) {
          store.notify("warn", "浏览器未授权剪贴板，请手动选中复制。");
        }
      };

      const draftStatusZh = {
        draft: "草稿编辑中",
        in_review: "已推送业务确认",
        business_confirmed: "业务双边已确认",
        merged: "已正式入库",
      };

      return h(
        "div",
        { className: "cantir-step-body", "data-cantir-panel": "step-4" },
        !serverDraft
          ? h("div", { className: "cantir-card cantir-empty" }, "正在加载标准 JSON 字段模板…")
          : h(
              Fragment,
              null,
              h(
                "section",
                { className: "cantir-card" },
                h(
                  "div",
                  { className: "cantir-card-head" },
                  h("strong", null, "知识库条目名称与版本指纹"),
                  h(
                    "span",
                    { className: `cantir-tag ${serverDraft.status === "merged" || serverDraft.status === "business_confirmed" ? "is-pass" : "is-info"}` },
                    `${draftStatusZh[serverDraft.status] || serverDraft.status} · v${serverDraft.version}`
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
                h(
                  "div",
                  { className: "cantir-hash-row" },
                  h("span", { className: "cantir-muted" }, `已勾选 ${selectedCount} / ${fields.length} 个字段`),
                  h("code", { title: serverDraft.schema_sha256 }, `SHA-256: ${shortHash(serverDraft.schema_sha256)}`)
                ),
                hasLocalEdits
                  ? h(
                      "div",
                      { className: "cantir-dirty-alert cantir-row-stretch" },
                      h("span", null, "有未保存修改；保存后将生成新哈希，并需业务重新确认。"),
                      h(
                        "button",
                        { type: "button", className: "cantir-btn cantir-btn-xs", onClick: resetLocalEdits },
                        "撤销修改"
                      )
                    )
                  : null
              ),

              // Visual Field List
              h(
                "section",
                { className: "cantir-field-list" },
                fields.map((f, idx) =>
                  h(
                    "div",
                    { className: `cantir-schema-row${f.selected ? "" : " is-excluded"}`, key: f.key || idx },
                    h(
                      "div",
                      { className: "cantir-schema-row-top" },
                      h(
                        "label",
                        { className: "cantir-check-wrap" },
                        h("input", {
                          type: "checkbox",
                          checked: Boolean(f.selected),
                          onChange: (e) => updateField(idx, { selected: e.target.checked }),
                        }),
                        h("input", {
                          className: "cantir-input-inline",
                          value: f.label_zh || "",
                          "aria-label": `${f.key} 中文名`,
                          onChange: (e) => updateField(idx, { label_zh: e.target.value }),
                        })
                      ),
                      h("code", { className: "cantir-key-pill" }, f.key)
                    ),
                    h(
                      "div",
                      { className: "cantir-schema-controls" },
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
                      )
                    ),
                    h(
                      "div",
                      { className: "cantir-schema-inputs" },
                      h("input", {
                        className: "cantir-input cantir-input-xs",
                        value: f.formula_zh || "",
                        placeholder: "计算口径公式（例如：GMV - 退货 - 在途递延）",
                        onChange: (e) => updateField(idx, { formula_zh: e.target.value }),
                      }),
                      h("input", {
                        className: "cantir-input cantir-input-xs",
                        value: f.description_zh || "",
                        placeholder: "中文业务说明",
                        onChange: (e) => updateField(idx, { description_zh: e.target.value }),
                      })
                    ),
                    f.source_mapping
                      ? h("div", { className: "cantir-muted cantir-mono" }, `数据映射：${f.source_mapping}`)
                      : null
                  )
                )
              ),

              // Collapsible Real-time JSON Schema Preview
              h(
                "section",
                { className: "cantir-card" },
                h(
                  "div",
                  { className: "cantir-card-head" },
                  h(
                    "button",
                    {
                      type: "button",
                      className: "cantir-link-btn",
                      onClick: () => setJsonExpanded((v) => !v),
                    },
                    jsonExpanded
                      ? `▾ 收起实时标准 JSON 定义预览（已选 ${selectedCount} 项）`
                      : `▸ 展开实时标准 JSON 定义预览（已选 ${selectedCount} 项）`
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
                      snap.busy.schemaSave ? "保存中…" : "保存字段草案"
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
              ? "正在锁定并推送…"
              : alreadyPushedUnchanged
              ? "已推送 · 前往第 5 步业务确认 →"
              : "保存并推送给业务确认（进入第 5 步）→",
          nextDisabled: !serverDraft || selectedCount === 0 || snap.busy.pushReview || snap.busy.schemaSave,
          nextHighlight: alreadyPushedUnchanged,
          onNext: handleSaveAndPush,
          store,
        })
      );
    }

    // --- Step 5: 业务侧统一口径确认（同一工作区内协同，无需跳页！） ---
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
      const [ecomNote, setEcomNote] = useState("已核对 GMV（3,200万）、退货率及渠道口径字段一致");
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
        (review.confirmations || []).find((c) => c.actor_bu === buId && c.schema_sha256 === (draft && draft.schema_sha256));
      const finConf = findConfirm("fin_bu");
      const ecomConf = findConfirm("ecom_bu");

      return h(
        "div",
        { className: "cantir-step-body", "data-cantir-panel": "step-5" },
        // 3-Number Reconciliation Bridge Card
        h(
          "section",
          { className: "cantir-card" },
          h(
            "div",
            { className: "cantir-card-head" },
            h("strong", null, "财务 vs 电商三数口径对账（2026-10）"),
            !report && bothCompiled
              ? h(
                  "button",
                  {
                    type: "button",
                    className: "cantir-btn cantir-btn-xs",
                    disabled: snap.busy.bridge,
                    onClick: () => store.runDeterministicBridge(),
                  },
                  snap.busy.bridge ? "计算中…" : "实时刷新对账数"
                )
              : h("span", { className: "cantir-tag is-info" }, report ? "实时清洗核算" : "案例基准口径")
          ),
          h(
            "div",
            { className: "cantir-bridge-steps" },
            h(
              "div",
              { className: "cantir-bridge-box" },
              h("span", { className: "cantir-muted" }, "电商 GMV"),
              h("strong", { className: "cantir-big-num" }, fmtWan(gmvWan)),
              h("span", { className: "cantir-sub-delta" }, "订单原始成交面额")
            ),
            h("span", { className: "cantir-arrow" }, "→"),
            h(
              "div",
              { className: "cantir-bridge-box" },
              h("span", { className: "cantir-muted" }, "有效成交"),
              h("strong", { className: "cantir-big-num" }, fmtWan(validWan)),
              h("span", { className: "cantir-sub-delta is-neg" }, `扣除券/取消 -${fmtWan(gmvWan - validWan)}`)
            ),
            h("span", { className: "cantir-arrow" }, "→"),
            h(
              "div",
              { className: "cantir-bridge-box is-cyan" },
              h("span", { className: "cantir-muted" }, "财务净确收"),
              h("strong", { className: "cantir-big-num" }, fmtWan(netRevWan)),
              h("span", { className: "cantir-sub-delta is-neg" }, `总差异 -${fmtWan(gmvWan - netRevWan)}`)
            )
          ),
          h(
            "div",
            { className: "cantir-bridge-steps" },
            h(
              "div",
              { className: "cantir-bridge-box" },
              h("span", { className: "cantir-muted" }, "直接广告投放"),
              h("strong", { className: "cantir-big-num" }, fmtWan(directAdWan)),
              h("span", { className: "cantir-sub-delta" }, `电商口径 ROI ${directRoi.toFixed(2)}x`)
            ),
            h("span", { className: "cantir-arrow" }, "→"),
            h(
              "div",
              { className: "cantir-bridge-box is-amber" },
              h("span", { className: "cantir-muted" }, "全口径营销费用"),
              h("strong", { className: "cantir-big-num" }, fmtWan(accruedMktgWan)),
              h("span", { className: "cantir-sub-delta is-neg" }, `含 +¥140万补计 · 净 ROI ${netRoi.toFixed(2)}x`)
            )
          ),
          channels.length > 0
            ? h(
                Fragment,
                null,
                h(
                  "button",
                  {
                    type: "button",
                    className: "cantir-link-btn",
                    onClick: () => setShowChannels((v) => !v),
                  },
                  showChannels ? "▾ 收起 4 渠道盈利排名倒挂明细" : "▸ 查看 4 渠道盈利排名倒挂明细"
                ),
                showChannels
                  ? h(
                      "table",
                      { className: "cantir-table" },
                      h(
                        "thead",
                        null,
                        h("tr", null, h("th", null, "渠道"), h("th", null, "GMV"), h("th", null, "净确收"), h("th", null, "CM2 净贡献"), h("th", null, "排名变化"))
                      ),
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

        // Draft Lock Reminder if not pushed yet
        draft && !isPushed
          ? h(
              "div",
              { className: "cantir-summary-bar" },
              h(
                "div",
                null,
                h("strong", null, `字段草案 v${draft.version} 尚未锁定推送`),
                h("div", { className: "cantir-muted" }, `先锁定当前哈希 (${shortHash(draft.schema_sha256)}) 后即可发起双方确认。`)
              ),
              h(
                "button",
                {
                  type: "button",
                  className: "cantir-btn cantir-btn-primary",
                  disabled: snap.busy.pushReview,
                  onClick: () => store.pushSchemaReview(draft.schema_sha256),
                },
                snap.busy.pushReview ? "锁定中…" : "立即锁定并开启确认"
              )
            )
          : null,

        // Side-by-side Dual Business Confirmation Cards (Same Workspace, Zero Page Reload!)
        h(
          "div",
          { className: "cantir-confirm-grid" },
          // Finance BU Confirm Card
          h(
            "section",
            { className: `cantir-card cantir-confirm-card is-fin${review.fin_confirmed ? " is-done-card" : ""}` },
            h(
              "div",
              { className: "cantir-card-head" },
              h("strong", null, "财务部口径确认"),
              review.fin_confirmed
                ? h("span", { className: "cantir-tag is-pass" }, "✓ 已确认")
                : h("span", { className: "cantir-tag is-warn" }, "待确认")
            ),
            draft
              ? h("div", { className: "cantir-muted cantir-mono" }, `核对版本 v${draft.version} · ${shortHash(draft.schema_sha256)}`)
              : null,
            h("textarea", {
              className: "cantir-textarea",
              rows: 2,
              value: finNote,
              disabled: review.fin_confirmed || !isPushed,
              placeholder: "填写财务部口径核对备注…",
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
                  onClick: () =>
                    store.submitBusinessConfirm("fin_bu", "approved", draft.version, draft.schema_sha256, finNote),
                },
                review.fin_confirmed
                  ? "✓ 财务部已签字确认"
                  : snap.busy.confirmBu === "fin_bu"
                  ? "提交中…"
                  : "财务部签字确认"
              ),
              !review.fin_confirmed && isPushed
                ? h(
                    "button",
                    {
                      type: "button",
                      className: "cantir-btn cantir-btn-xs",
                      disabled: snap.busy.confirmBu !== null,
                      onClick: () =>
                        store.submitBusinessConfirm("fin_bu", "rejected", draft.version, draft.schema_sha256, finNote),
                    },
                    "退回"
                  )
                : null
            ),
            finConf
              ? h("div", { className: "cantir-muted cantir-mono" }, `存证时间：${shortTime(finConf.confirmed_at || finConf.created_at)}`)
              : null
          ),

          // E-commerce BU Confirm Card
          h(
            "section",
            { className: `cantir-card cantir-confirm-card is-ecom${review.ecom_confirmed ? " is-done-card" : ""}` },
            h(
              "div",
              { className: "cantir-card-head" },
              h("strong", null, "电商部业务确认"),
              review.ecom_confirmed
                ? h("span", { className: "cantir-tag is-pass" }, "✓ 已确认")
                : h("span", { className: "cantir-tag is-warn" }, "待确认")
            ),
            draft
              ? h("div", { className: "cantir-muted cantir-mono" }, `核对版本 v${draft.version} · ${shortHash(draft.schema_sha256)}`)
              : null,
            h("textarea", {
              className: "cantir-textarea",
              rows: 2,
              value: ecomNote,
              disabled: review.ecom_confirmed || !isPushed,
              placeholder: "填写电商部业务口径备注…",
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
                  onClick: () =>
                    store.submitBusinessConfirm("ecom_bu", "approved", draft.version, draft.schema_sha256, ecomNote),
                },
                review.ecom_confirmed
                  ? "✓ 电商部已签字确认"
                  : snap.busy.confirmBu === "ecom_bu"
                  ? "提交中…"
                  : "电商部签字确认"
              ),
              !review.ecom_confirmed && isPushed
                ? h(
                    "button",
                    {
                      type: "button",
                      className: "cantir-btn cantir-btn-xs",
                      disabled: snap.busy.confirmBu !== null,
                      onClick: () =>
                        store.submitBusinessConfirm("ecom_bu", "rejected", draft.version, draft.schema_sha256, ecomNote),
                    },
                    "退回"
                  )
                : null
            ),
            ecomConf
              ? h("div", { className: "cantir-muted cantir-mono" }, `存证时间：${shortTime(ecomConf.confirmed_at || ecomConf.created_at)}`)
              : null
          )
        ),

        // Clear Progress Banner (Explicit 1/2 wait vs 2/2 unlock)
        h(
          "div",
          {
            className: `cantir-status-callout ${bothConfirmed ? "is-pass" : confirmCount === 1 ? "is-warn" : "is-info"}`,
          },
          bothConfirmed
            ? "✓ 2/2 双方已确认 · 财务与电商口径达成一致，第 6 步高权限终审入库已解锁！"
            : confirmCount === 1
            ? "1/2 已确认 · 需双方都确认后才能提交终审（单边签字不会触发入库）"
            : "0/2 待确认 · 请在同一工作区内分别完成财务部与电商部双边核对签字"
        ),

        h(
          "div",
          { className: "cantir-muted" },
          "说明：本地演示支持在同一工作区仿真双部门签字（local-simulated-bu-actor），并严格校验精确版本与 SHA-256 哈希。"
        ),

        h(StepFooterNav, {
          stepIndex: 5,
          nextLabel: bothConfirmed ? "下一步：高权限终审入库 →" : "前往第 6 步查看入库条件 →",
          nextHighlight: bothConfirmed,
          store,
        })
      );
    }

    // --- Step 6: 高权限终审入库（合入企业正式知识库） ---
    function Step6FinalApprovePanel({ snap, store }) {
      const ws = snap.workspace;
      const pipe = snap.pipeline || {};
      const draft = pipe.schema_draft || null;
      const review = pipe.business_review || {};
      const finalApp = pipe.final_approval || {};
      const entries = pipe.kb_entries || [];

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

      const [approverName, setApproverName] = useState("陈明（数据治理委员会负责人）");
      const [approveNote, setApproveNote] = useState("已核验只读清洗视图、JSON 结构指纹与财务/电商双边签字，批准合入企业正式知识库。");
      const [expandedEntryId, setExpandedEntryId] = useState(null);

      const checklist = [
        {
          id: "cleanse",
          ok: bothCompiled,
          label: "① 双部门只读清洗视图就绪",
          statusZh: bothCompiled ? "已就绪" : "未完成",
          jumpStep: 3,
        },
        {
          id: "schema",
          ok: schemaLocked,
          label: "② JSON 字段结构哈希锁定",
          statusZh: schemaLocked ? `已锁定 (${shortHash(draft && draft.schema_sha256)})` : "待推送锁定",
          jumpStep: 4,
        },
        {
          id: "dual",
          ok: dualConfirmed,
          label: "③ 业务与财务双边统一口径",
          statusZh: dualConfirmed
            ? "2/2 已确认"
            : `${(review.fin_confirmed ? 1 : 0) + (review.ecom_confirmed ? 1 : 0)}/2 待确认`,
          jumpStep: 5,
        },
      ];

      return h(
        "div",
        { className: "cantir-step-body", "data-cantir-panel": "step-6" },
        // Formal Published Success Badge
        finalApp.approved
          ? h(
              "section",
              { className: "cantir-card cantir-published-hero", "data-cantir-kb-merged": "true" },
              h(
                "div",
                { className: "cantir-published-badge" },
                "★ 已正式入库 · 企业知识库 v1.0 生效"
              ),
              h(
                "div",
                { className: "cantir-muted" },
                `终审签批人：${finalApp.approved_by || "高权限管理员"} · 生效时间：${shortTime(finalApp.approved_at)} · 哈希：${shortHash(finalApp.approved_sha256)}`
              )
            )
          : null,

        // 3 Hard Pre-Merge Gate Checklist
        h(
          "section",
          { className: "cantir-card" },
          h("div", { className: "cantir-card-head" }, h("strong", null, "入库前 3 项硬校验清单"), h("span", { className: `cantir-tag ${unlocked ? "is-pass" : "is-warn"}` }, unlocked ? "全部达标" : "仍有前置项未完成")),
          h(
            "div",
            { className: "cantir-checklist" },
            checklist.map((item) =>
              h(
                "div",
                { className: `cantir-check-item ${item.ok ? "is-ok" : "is-todo"}`, key: item.id },
                h(
                  "div",
                  { className: "cantir-row-gap" },
                  h("span", { className: "cantir-check-icon" }, item.ok ? "✓" : "○"),
                  h("span", null, item.label)
                ),
                item.ok
                  ? h("span", { className: "cantir-check-status is-ok" }, item.statusZh)
                  : h(
                      "button",
                      {
                        type: "button",
                        className: "cantir-link-btn",
                        onClick: () => store.setActiveStep(item.jumpStep),
                      },
                      `${item.statusZh} · 去完成 →`
                    )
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
            h("strong", null, "高权限终审操作区"),
            h("span", { className: "cantir-tag is-amber" }, "高权限管理员（本地演示仿真）")
          ),
          h(
            "label",
            { className: "cantir-field" },
            h("span", null, "终审人姓名"),
            h("input", {
              className: "cantir-input",
              value: approverName,
              onChange: (e) => setApproverName(e.target.value),
            })
          ),
          h(
            "label",
            { className: "cantir-field" },
            h("span", null, "终审意见"),
            h("textarea", {
              className: "cantir-textarea",
              rows: 2,
              value: approveNote,
              onChange: (e) => setApproveNote(e.target.value),
            })
          ),
          h(
            "button",
            {
              type: "button",
              className: "cantir-btn cantir-btn-emerald cantir-btn-lg",
              disabled: !unlocked || !draft || snap.busy.finalApprove,
              title: unlocked ? "执行高权限终审并原子合入企业正式知识库" : "需先完成上方全部 3 项校验清单后解锁",
              onClick: () =>
                store.submitFinalApprove(approverName, draft.version, draft.schema_sha256, approveNote),
            },
            snap.busy.finalApprove
              ? "正在原子写入企业知识库…"
              : finalApp.approved
              ? "重新签批新版本 · 合入企业知识库"
              : "高权限终审 · 正式合入知识库"
          ),
          !unlocked
            ? h("div", { className: "cantir-muted" }, "安全门禁：只有双部门清洗视图就绪且财务/电商双边确认一致后，才允许高权限管理员合入正式知识库。")
            : null
        ),

        // Published Enterprise Knowledge Base Entries
        h(
          "section",
          { className: "cantir-card" },
          h(
            "div",
            { className: "cantir-card-head" },
            h("strong", null, "已生效企业知识库"),
            h("span", { className: "cantir-tag is-pass" }, `${entries.length} 条已生效`)
          ),
          entries.length === 0
            ? h("div", { className: "cantir-empty" }, "尚未合入正式知识条目。完成上方高权限终审后，此处将展示带完整存证的正式企业知识库。")
            : h(
                "div",
                { className: "cantir-entry-list" },
                entries.map((entry) => {
                  const expanded = expandedEntryId === entry.entry_id;
                  return h(
                    "div",
                    { className: "cantir-entry-card", key: entry.entry_id },
                    h(
                      "div",
                      {
                        className: "cantir-entry-head",
                        role: "button",
                        tabIndex: 0,
                        onClick: () => setExpandedEntryId(expanded ? null : entry.entry_id),
                        onKeyDown: (e) => {
                          if (e.key === "Enter" || e.key === " ") {
                            e.preventDefault();
                            setExpandedEntryId(expanded ? null : entry.entry_id);
                          }
                        },
                      },
                      h(
                        "div",
                        null,
                        h("strong", null, `${entry.title_zh || "企业标准知识条目"} `),
                        h("span", { className: "cantir-tag is-pass" }, entry.version || "v1.0")
                      ),
                      h("span", { className: "cantir-muted" }, expanded ? "收起 ▴" : "展开存证 ▾")
                    ),
                    h(
                      "div",
                      { className: "cantir-muted cantir-mono" },
                      `终审：${entry.approved_by || "管理员"} · ${entry.fields_count || 0} 个字段 · 指纹 ${shortHash(entry.schema_sha256)}`
                    ),
                    expanded
                      ? h(
                          "div",
                          { className: "cantir-entry-detail" },
                          h(
                            "div",
                            { className: "cantir-pill-row" },
                            (entry.business_confirmers || []).map((bc, idx) =>
                              h(
                                "span",
                                { className: "cantir-mini-pill", key: idx },
                                `✓ ${typeof bc === "string" ? buLabelZh(bc) : `${buLabelZh(bc.actor_bu)}已确认`}`
                              )
                            ),
                            h("span", { className: "cantir-mini-pill" }, `★ 终审：${entry.approved_by}`),
                            entry.contract_sha256
                              ? h("span", { className: "cantir-mini-pill cantir-mono" }, `契约哈希：${shortHash(entry.contract_sha256)}`)
                              : null
                          ),
                          entry.compiled_json_schema
                            ? h(
                                Fragment,
                                null,
                                h(
                                  "div",
                                  { className: "cantir-card-head" },
                                  h("span", { className: "cantir-muted" }, "正式入库 JSON Schema 结构"),
                                  h(
                                    "button",
                                    {
                                      type: "button",
                                      className: "cantir-btn cantir-btn-xs",
                                      onClick: async () => {
                                        try {
                                          if (navigator.clipboard && navigator.clipboard.writeText) {
                                            await navigator.clipboard.writeText(
                                              JSON.stringify(entry.compiled_json_schema, null, 2)
                                            );
                                            store.notify("ok", "已复制正式知识库 JSON 结构。");
                                          }
                                        } catch (_e) {
                                          // ignore
                                        }
                                      },
                                    },
                                    "复制正式 JSON"
                                  )
                                ),
                                h("pre", { className: "cantir-json-pre" }, JSON.stringify(entry.compiled_json_schema, null, 2))
                              )
                            : null
                        )
                      : null
                  );
                })
              )
        ),

        h(StepFooterNav, { stepIndex: 6, store })
      );
    }

    // -------------------------------------------------------------------------
    // 10. Dedicated Security & Audit View (Off Screen 1, Opened via Top Button)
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
            h("strong", null, "零泄露权限网关与安全沙箱状态"),
            h("div", { className: "cantir-muted cantir-mono" }, LOCKDOWN_TOOLTIP),
            h("div", { className: "cantir-muted" }, `隔离模式：local-simulated-bu-actor · 独立进程 ${snap.activeBu.path}`)
          ),
          h(
            "button",
            {
              type: "button",
              className: "cantir-btn cantir-btn-xs",
              onClick: () => store.openOrToggleDockMode("studio"),
            },
            "← 返回 6 步流程"
          )
        ),

        // 5 Chinese Red-Team Probes
        h(
          "section",
          { className: "cantir-card" },
          h(
            "div",
            { className: "cantir-card-head" },
            h("strong", null, "一键越权红队隔离测试（5 组）"),
            h("span", { className: "cantir-tag is-deny" }, "零泄露验证")
          ),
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
                  h(
                    "strong",
                    null,
                    `${snap.lastProbe.blocked ? "已成功拦截" : "存在泄露风险"} · HTTP ${snap.lastProbe.http_status}`
                  ),
                  h("code", null, `泄露行数=${snap.lastProbe.leaked_rows}`)
                ),
                h("div", { className: "cantir-muted" }, `${snap.lastProbe.reason_code} — ${snap.lastProbe.summary}`),
                h(
                  "div",
                  { className: "cantir-mono" },
                  `审计回执：${snap.lastProbe.receipt ? snap.lastProbe.receipt.receipt_id : "—"}`
                )
              )
            : null
        ),

        // Live SSE Chinese Audit Stream
        h(
          "section",
          { className: "cantir-card" },
          h(
            "div",
            { className: "cantir-card-head" },
            h("strong", null, "实时权限审计流水（SSE 自动刷新）"),
            h(
              "div",
              { className: "cantir-filter-row" },
              [
                { id: "ALL", label: `全部 (${receipts.length})` },
                { id: "ALLOW", label: `放行 (${allowCount})` },
                { id: "DENY", label: `拦截 (${denyCount})` },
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
            ? h("div", { className: "cantir-empty" }, "暂无匹配的权限审计记录。可点击上方红队测试或在左侧发起数据查询。")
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
    // 11. Right Studio Dock Shell (Native DockKit Tab + Auto-Open Overlay Fallback)
    // -------------------------------------------------------------------------

    function createStudioDockPanel(store, isDrawer) {
      return function CantirStudioDockPanel() {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);

        useEffect(() => {
          if (isDrawer) return undefined;
          store.notifyEmbeddedMount(true);
          return () => store.notifyEmbeddedMount(false);
        }, []);

        // Render drawer only when open and native DockKit panel isn't already visible
        if (isDrawer && (!snap.dockOpen || snap.embeddedMounted)) return null;

        const steps = computeStepStatuses(snap);
        const isSecurity = snap.dockMode === "security";

        const renderStepBody = () => {
          if (snap.bootStatus === "loading" && !snap.workspace) {
            return h("div", { className: "cantir-empty" }, "正在加载企业知识库工作台…");
          }
          if (isSecurity) {
            return h(SecurityAuditPanel, { snap, store });
          }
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
          isDrawer
            ? h("div", {
                className: "cantir-drawer-backdrop",
                "aria-hidden": "true",
                onClick: () => store.closeDock(),
              })
            : null,
          h(
            "aside",
            {
              className: isDrawer
                ? "cantir-dock cantir-dock-drawer cantir-dock-overlay"
                : "cantir-dock cantir-dock-embedded",
              "data-cantir-dock": "true",
              "aria-label": "Cantir 企业知识库构建工作台",
            },
            h(
              "header",
              { className: "cantir-dock-header" },
              h(
                "div",
                { className: "cantir-row-gap" },
                h(CantirMark, { size: 18 }),
                h(
                  "div",
                  null,
                  h("div", { className: "cantir-dock-title" }, isSecurity ? "安全隔离与权限审计" : "企业知识库构建流程"),
                  h(
                    "div",
                    { className: "cantir-dock-sub" },
                    `当前视角：${snap.activeBu.labelZh} · 实时通道 ${snap.sseStatus === "live" ? "已连接" : "重连中"}`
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
                    className: "cantir-btn cantir-btn-xs",
                    onClick: () => store.openOrToggleDockMode(isSecurity ? "studio" : "security"),
                  },
                  isSecurity ? "知识库流程" : "安全与审计"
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
                h(
                  "button",
                  {
                    type: "button",
                    className: isDrawer ? "cantir-btn cantir-btn-xs cantir-close-chat-btn" : "cantir-icon-btn",
                    title: "收起右侧工作台并切回对话",
                    onClick: () => store.closeDock(),
                  },
                  isDrawer ? "← 切回对话" : "✕"
                )
              )
            ),
            snap.banner
              ? h(
                  "div",
                  { className: `cantir-banner is-${snap.banner.kind}`, role: "status" },
                  h("span", null, snap.banner.text),
                  h(
                    "button",
                    { type: "button", className: "cantir-banner-x", onClick: () => store.clearBanner() },
                    "×"
                  )
                )
              : null,
            snap.bootStatus === "offline"
              ? h(
                  "div",
                  { className: "cantir-banner is-warn", role: "alert" },
                  h("span", null, `无法连接到本地服务（${snap.bootError || "请确认 127.0.0.1 服务已启动"}）`),
                  h("button", { type: "button", className: "cantir-btn cantir-btn-xs", onClick: () => store.hydrate() }, "重试")
                )
              : null,
            !isSecurity ? h(StudioFlowchart, { snap, store, steps }) : null,
            h("div", { className: "cantir-dock-scroll" }, renderStepBody())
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
    // 12. Document Title Guard, Inline SVG Favicon & Feedback Link Suppression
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

      return () => {
        observer.disconnect();
        if (link.parentNode) link.parentNode.removeChild(link);
      };
    }

    // -------------------------------------------------------------------------
    // 13. Cordis Client Entrypoint
    // -------------------------------------------------------------------------

    const inject = ["slots"];

    function apply(ctx) {
      const store = createCantirStore();

      ctx.effect(() => installWhiteLabelDocumentGuards(), "cantir-ui: document branding");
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

      // Chinese Hero + 4 1-Click Starter Prompt Cards
      const HeroFrame = createCantirHeroFrame(store);
      ctx.slots.inject("conversation.hero.frame", () =>
        ctx.slots.register({ name: "conversation.hero.frame", id: "cantir-hero-frame", priority: -10 }, HeroFrame)
      );

      // Ultra-clean Single-Row Chinese Header Strip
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
              title: () => "Cantir 企业知识库 6 步流程",
              description: () => "数据接入、原库脏数据预览、只读清洗、JSON 字段设计、双边确认与高权限终审入库",
            },
          ],
        });
        const disposeBody = ctx.slots.inject("sidebar.right.pane.tab", () =>
          ctx.slots.register({ name: "sidebar.right.pane.tab", key: STUDIO_TAB_ID }, EmbeddedPanel)
        );
        const disposeTitle = ctx.slots.inject("sidebar.right.pane.tab.title", () =>
          ctx.slots.register({ name: "sidebar.right.pane.tab.title", key: STUDIO_TAB_ID }, CantirDockTabTitle)
        );

        // If user wants dock open and a session is active, prefer native DockKit tab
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

    exports.apply = apply;
    exports.inject = inject;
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
.cantir-bu-pill { display: inline-flex; align-items: center; gap: 5px; padding: 4px 10px; border: none; border-radius: 7px; background: transparent; color: var(--dsw-alias-label-secondary, #64748b); font-size: 12px; font-weight: 500; cursor: pointer; transition: background 120ms, color 120ms; white-space: nowrap; }
.cantir-bu-pill:hover:not(:disabled) { color: var(--dsw-alias-label-primary, #0f172a); background: var(--dsw-alias-interactive-bg-hover, rgba(148,163,184,0.14)); }
.cantir-bu-pill.is-active { background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); font-weight: 600; box-shadow: 0 1px 3px rgba(0,0,0,0.14); cursor: default; }
.cantir-bu-pill:disabled:not(.is-active) { opacity: 0.55; cursor: wait; }
.cantir-bu-dot { width: 7px; height: 7px; border-radius: 999px; flex: none; }
.cantir-meta-pill { display: inline-flex; align-items: center; gap: 5px; padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 600; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.28)); white-space: nowrap; flex: none; }
.cantir-lockdown-pill { color: var(--cantir-green); border-color: rgba(16,185,129,0.35); background: rgba(16,185,129,0.09); }
.cantir-shield-dot { width: 6px; height: 6px; border-radius: 999px; background: var(--cantir-green); }
.cantir-action-btn { display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: 8px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.32)); background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.1)); color: var(--dsw-alias-label-primary, #0f172a); font-size: 12px; font-weight: 600; cursor: pointer; white-space: nowrap; flex: none; transition: border-color 120ms, background 120ms; }
.cantir-action-studio { border-color: rgba(34,211,238,0.45); background: rgba(34,211,238,0.11); }
.cantir-action-studio.is-open, .cantir-action-studio:hover { background: rgba(34,211,238,0.22); border-color: var(--cantir-cyan); }
.cantir-action-security.is-open, .cantir-action-security:hover { background: rgba(239,68,68,0.14); border-color: rgba(239,68,68,0.45); }
.cantir-sse-dot { width: 7px; height: 7px; border-radius: 999px; background: #94a3b8; }
.cantir-sse-dot.is-live { background: #22d3ee; box-shadow: 0 0 6px rgba(34,211,238,0.65); }
.cantir-sse-dot.is-connecting { background: #f59e0b; }
.cantir-step-chip { padding: 0 6px; border-radius: 999px; background: rgba(8,145,178,0.18); color: var(--cantir-cyan); font-size: 10.5px; font-weight: 700; }
.cantir-step-chip.is-done { background: rgba(16,185,129,0.2); color: var(--cantir-green); }
.cantir-deny-badge { padding: 0 6px; border-radius: 999px; background: var(--cantir-red); color: #ffffff; font-size: 10.5px; font-weight: 700; }

/* Hero Frame & 4 Plain-Chinese Starter Cards */
.cantir-hero-pass { display: contents; }
.cantir-hero-layer { position: relative; display: flex; flex-direction: column; width: 100%; height: 100%; min-height: 0; overflow-y: auto; box-sizing: border-box; font-family: var(--cantir-font); }

/* Desktop Side-by-Side Split Layout when non-embedded Studio drawer is open */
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
.cantir-starters-meta { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 10px; font-size: 12px; color: var(--dsw-alias-label-secondary, #64748b); flex-wrap: wrap; }
.cantir-starters-eyebrow { font-weight: 600; color: var(--cantir-cyan); }
.cantir-starters-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
@media (max-width: 720px) { .cantir-starters-grid { grid-template-columns: 1fr; } }
.cantir-starter-card { display: flex; flex-direction: column; gap: 6px; padding: 12px 14px; border-radius: 12px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.28)); background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.06)); cursor: pointer; transition: border-color 140ms, transform 140ms, background 140ms; text-align: left; }
.cantir-starter-card:hover { border-color: var(--cantir-cyan); transform: translateY(-1px); background: var(--dsw-alias-bg-layer-2, rgba(34,211,238,0.08)); }
.cantir-starter-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.cantir-starter-title { font-size: 13px; font-weight: 600; color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-starter-badge { font-size: 10.5px; padding: 1px 7px; border-radius: 999px; color: var(--cantir-cyan); background: rgba(34,211,238,0.12); border: 1px solid rgba(34,211,238,0.32); white-space: nowrap; }
.cantir-starter-text { margin: 0; font-size: 12px; line-height: 1.5; color: var(--dsw-alias-label-secondary, #64748b); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.cantir-starter-foot { display: flex; justify-content: space-between; align-items: center; margin-top: 2px; font-size: 11px; }
.cantir-starter-cta { color: var(--cantir-cyan); font-weight: 600; }
.cantir-starter-fill-btn { padding: 2px 8px; border-radius: 6px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.3)); background: transparent; color: var(--dsw-alias-label-secondary, #64748b); font-size: 11px; cursor: pointer; }
.cantir-starter-fill-btn:hover { color: var(--dsw-alias-label-primary, #0f172a); border-color: var(--cantir-cyan); }

/* Right Studio Dock (DockKit Tab & Auto-Open Side-by-Side / Responsive Overlay Drawer) */
.cantir-dock { display: flex; flex-direction: column; background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); font-family: var(--cantir-font); font-size: 12px; line-height: 1.5; overflow: hidden; }
.cantir-dock-embedded { width: 100%; height: 100%; min-height: 0; }
.cantir-drawer-backdrop { display: none; }
.cantir-dock-drawer, .cantir-dock-overlay { position: fixed; top: 52px; right: 12px; bottom: 12px; width: clamp(448px, 45vw, 548px); z-index: 60; border-radius: 14px; border: 1px solid var(--dsw-alias-border-l3, rgba(148,163,184,0.3)); box-shadow: 0 20px 48px rgba(0,0,0,0.28); pointer-events: auto; }
@media (max-width: 1079px) {
  .cantir-drawer-backdrop { display: block; position: fixed; inset: 0; z-index: 55; background: rgba(15,23,42,0.42); backdrop-filter: blur(2px); pointer-events: auto; }
  .cantir-dock-drawer, .cantir-dock-overlay { left: 12px; right: 12px; width: auto; top: 52px; bottom: 12px; }
}
.cantir-dock-header { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 10px 14px; border-bottom: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.2)); flex: none; }
.cantir-dock-title { font-size: 13.5px; font-weight: 700; }
.cantir-dock-sub { font-size: 11px; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-dock-scroll { flex: 1; min-height: 0; overflow-y: auto; padding: 16px 14px 28px; scroll-padding-top: 16px; }
.cantir-step-body { display: flex; flex-direction: column; gap: 12px; padding-bottom: 8px; }
.cantir-close-chat-btn { border-color: rgba(148,163,184,0.4); }

/* 6-Step Visual Connected Flowchart */
.cantir-flow-wrap { padding: 10px 12px 9px; border-bottom: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.2)); background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.05)); flex: none; }
.cantir-flow-track { display: flex; align-items: center; justify-content: space-between; gap: 2px; overflow-x: auto; scrollbar-width: none; padding-bottom: 4px; }
.cantir-flow-track::-webkit-scrollbar { display: none; }
.cantir-flow-node { display: flex; flex-direction: column; align-items: center; gap: 4px; padding: 5px 5px; min-width: 58px; border-radius: 9px; border: 1px solid transparent; background: transparent; cursor: pointer; color: var(--dsw-alias-label-secondary, #64748b); transition: background 120ms, border-color 120ms, color 120ms; flex: 1; }
.cantir-flow-node:hover { background: rgba(148,163,184,0.12); color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-flow-node.is-current { background: rgba(37,99,235,0.11); border-color: rgba(37,99,235,0.45); color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-flow-node.is-done { color: var(--cantir-green); }
.cantir-flow-dot { width: 22px; height: 22px; border-radius: 999px; display: inline-flex; align-items: center; justify-content: center; font-size: 11px; font-weight: 700; border: 1.5px solid rgba(148,163,184,0.45); background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-flow-dot.is-current { border-color: var(--cantir-blue); background: var(--cantir-blue); color: #ffffff; box-shadow: 0 0 0 3px rgba(37,99,235,0.18); }
.cantir-flow-dot.is-done { border-color: var(--cantir-green); background: var(--cantir-green); color: #ffffff; }
.cantir-flow-label { font-size: 10.5px; font-weight: 600; white-space: nowrap; }
.cantir-flow-arrow { font-size: 11px; color: rgba(148,163,184,0.65); flex: none; margin-top: -14px; }
.cantir-flow-arrow.is-done { color: var(--cantir-green); font-weight: 700; }
.cantir-flow-caption { display: flex; align-items: center; gap: 8px; margin-top: 6px; padding-top: 6px; border-top: 1px dashed var(--dsw-alias-border-l2, rgba(148,163,184,0.2)); }
.cantir-flow-step-pill { padding: 1px 7px; border-radius: 999px; background: rgba(37,99,235,0.14); color: var(--cantir-blue); font-size: 10.5px; font-weight: 700; white-space: nowrap; }
.cantir-flow-step-title { font-size: 12.5px; color: var(--dsw-alias-label-primary, #0f172a); }

/* Cards, Controls & Layout Helpers */
.cantir-card { display: flex; flex-direction: column; gap: 9px; padding: 11px 13px; border-radius: 11px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.22)); background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.05)); }
.cantir-card-highlight { border-color: rgba(34,211,238,0.38); }
.cantir-card.is-done-card { border-color: rgba(16,185,129,0.45); }
.cantir-card-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
.cantir-summary-bar { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 10px; border: 1px solid rgba(34,211,238,0.38); background: rgba(34,211,238,0.08); flex-wrap: wrap; }
.cantir-row-gap { display: inline-flex; align-items: center; gap: 6px; }
.cantir-row-stretch { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.cantir-wrap { flex-wrap: wrap; }
.cantir-flex-1 { flex: 1; min-width: 0; }
.cantir-ellipsis { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cantir-muted { color: var(--dsw-alias-label-secondary, #64748b); font-size: 11px; }
.cantir-mono { font-family: var(--ds-font-family-code, ui-monospace, monospace); font-size: 11px; }
.cantir-num { font-variant-numeric: tabular-nums; text-align: right; }
.cantir-empty { padding: 14px; text-align: center; color: var(--dsw-alias-label-secondary, #64748b); font-size: 12px; }
.cantir-icon-btn { width: 26px; height: 26px; border-radius: 7px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.28)); background: transparent; color: var(--dsw-alias-label-primary, #0f172a); cursor: pointer; font-size: 13px; }
.cantir-btn { padding: 6px 11px; border-radius: 8px; border: 1px solid var(--dsw-alias-border-l3, rgba(148,163,184,0.34)); background: var(--dsw-alias-bg-layer-2, rgba(148,163,184,0.12)); color: var(--dsw-alias-label-primary, #0f172a); font-size: 11.5px; font-weight: 600; cursor: pointer; white-space: nowrap; }
.cantir-btn:hover:not(:disabled) { border-color: var(--cantir-cyan); }
.cantir-btn:disabled { opacity: 0.48; cursor: not-allowed; }
.cantir-btn-xs { padding: 3px 8px; font-size: 11px; }
.cantir-btn-lg { padding: 9px 14px; font-size: 12.5px; width: 100%; }
.cantir-btn-primary { background: #0891b2; border-color: #06b6d4; color: #ffffff; }
.cantir-btn-primary:hover:not(:disabled) { background: #0e7490; }
.cantir-btn-emerald { background: #059669; border-color: #10b981; color: #ffffff; }
.cantir-btn-emerald:hover:not(:disabled) { background: #047857; }
.cantir-btn-fin { border-color: rgba(245,158,11,0.55); background: rgba(245,158,11,0.14); }
.cantir-btn-ecom { border-color: rgba(34,211,238,0.55); background: rgba(34,211,238,0.14); }
.cantir-btn.is-signed { border-color: rgba(16,185,129,0.45); background: rgba(16,185,129,0.12); color: var(--cantir-green); }
.cantir-link-btn { border: none; background: transparent; color: var(--cantir-cyan); font-size: 11.5px; font-weight: 600; cursor: pointer; padding: 0; text-align: left; }
.cantir-link-btn:hover { text-decoration: underline; }
.cantir-step-footer { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding-top: 8px; margin-top: 4px; border-top: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.2)); }

/* Inputs & Selects */
.cantir-input, .cantir-select, .cantir-textarea { width: 100%; box-sizing: border-box; padding: 6px 8px; border-radius: 7px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.32)); background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); font-family: inherit; font-size: 11.5px; }
.cantir-select-sm { width: auto; padding: 3px 7px; font-size: 11px; }
.cantir-input-xs { padding: 4px 7px; font-size: 11px; }
.cantir-input-inline { border: 1px solid transparent; background: transparent; color: var(--dsw-alias-label-primary, #0f172a); font-weight: 600; font-size: 12px; padding: 2px 5px; border-radius: 5px; width: 150px; }
.cantir-input-inline:hover, .cantir-input-inline:focus { border-color: var(--cantir-cyan); background: var(--dsw-alias-bg-base, #ffffff); outline: none; }
.cantir-textarea { resize: vertical; line-height: 1.45; }
.cantir-form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.cantir-col-2 { grid-column: span 2; }
.cantir-field { display: flex; flex-direction: column; gap: 3px; font-size: 11px; color: var(--dsw-alias-label-secondary, #64748b); }

/* Banners & Tags */
.cantir-banner { position: relative; z-index: 2; display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 8px 12px; font-size: 11.5px; line-height: 1.4; border-bottom: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.2)); flex: none; }
.cantir-banner.is-ok { background: rgba(16,185,129,0.14); color: var(--cantir-green); }
.cantir-banner.is-info { background: rgba(34,211,238,0.14); color: var(--cantir-cyan); }
.cantir-banner.is-warn { background: rgba(245,158,11,0.14); color: var(--cantir-amber); }
.cantir-banner.is-error { background: rgba(239,68,68,0.14); color: var(--cantir-red); }
.cantir-banner-x { border: none; background: transparent; color: inherit; cursor: pointer; font-size: 14px; }
.cantir-tag { padding: 1px 7px; border-radius: 999px; font-size: 10.5px; font-weight: 700; white-space: nowrap; }
.cantir-tag.is-pass { background: rgba(16,185,129,0.14); color: var(--cantir-green); border: 1px solid rgba(16,185,129,0.35); }
.cantir-tag.is-info { background: rgba(34,211,238,0.14); color: var(--cantir-cyan); border: 1px solid rgba(34,211,238,0.35); }
.cantir-tag.is-warn, .cantir-tag.is-amber { background: rgba(245,158,11,0.14); color: var(--cantir-amber); border: 1px solid rgba(245,158,11,0.35); }
.cantir-tag.is-deny { background: rgba(239,68,68,0.14); color: var(--cantir-red); border: 1px solid rgba(239,68,68,0.35); }
.cantir-tag.is-muted { background: rgba(148,163,184,0.14); color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-tier-pill { font-size: 10px; font-weight: 600; padding: 1px 6px; border-radius: 999px; border: 1px solid rgba(148,163,184,0.28); white-space: nowrap; }
.cantir-tier-pill.is-private_never_cross { color: var(--cantir-red); border-color: rgba(239,68,68,0.38); background: rgba(239,68,68,0.1); }
.cantir-tier-pill.is-elevation_gated { color: var(--cantir-amber); border-color: rgba(245,158,11,0.38); background: rgba(245,158,11,0.1); }
.cantir-tier-pill.is-boundary_aggregate { color: var(--cantir-cyan); border-color: rgba(34,211,238,0.38); background: rgba(34,211,238,0.1); }
.cantir-tier-pill.is-shared_contract { color: var(--cantir-green); border-color: rgba(16,185,129,0.38); background: rgba(16,185,129,0.1); }

/* Step 1: Dropzone, Mini List & BU Overview */
.cantir-dropzone { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; padding: 16px 12px; border-radius: 10px; border: 1.5px dashed rgba(8,145,178,0.45); background: rgba(34,211,238,0.05); cursor: pointer; text-align: center; transition: background 120ms, border-color 120ms; }
.cantir-dropzone:hover, .cantir-dropzone.is-drag { border-color: var(--cantir-cyan); background: rgba(34,211,238,0.12); }
.cantir-dropzone-title { font-size: 12.5px; font-weight: 600; color: var(--cantir-cyan); }
.cantir-mini-list { display: flex; flex-direction: column; gap: 6px; }
.cantir-mini-item { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 6px 8px; border-radius: 8px; background: var(--dsw-alias-bg-base, rgba(148,163,184,0.08)); border: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.18)); }
.cantir-mini-item-main { display: flex; flex-direction: column; min-width: 0; }
.cantir-bu-overview-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.cantir-bu-box { display: flex; flex-direction: column; gap: 5px; padding: 9px 10px; border-radius: 9px; background: var(--dsw-alias-bg-base, rgba(148,163,184,0.06)); border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.2)); }
.cantir-bu-box.is-fin { border-top: 2px solid var(--cantir-amber); }
.cantir-bu-box.is-ecom { border-top: 2px solid var(--cantir-cyan); }
.cantir-bu-box-head { display: flex; justify-content: space-between; align-items: center; font-size: 12px; }

/* Step 2: Perspective Switcher, Real Sample Table & 403 Shield Card */
.cantir-seg-bar { display: grid; grid-template-columns: repeat(3, 1fr); gap: 4px; padding: 3px; border-radius: 9px; background: var(--dsw-alias-bg-base, rgba(148,163,184,0.1)); border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.22)); }
.cantir-seg-inline { display: inline-flex; gap: 3px; padding: 2px; border-radius: 8px; background: var(--dsw-alias-bg-base, rgba(148,163,184,0.1)); border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.22)); }
.cantir-seg-btn { padding: 5px 8px; border: none; border-radius: 6px; background: transparent; color: var(--dsw-alias-label-secondary, #64748b); font-size: 11px; font-weight: 600; cursor: pointer; white-space: nowrap; }
.cantir-seg-btn.is-active { background: rgba(34,211,238,0.18); color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-dirty-alert { display: flex; flex-direction: column; gap: 5px; padding: 7px 9px; border-radius: 8px; background: rgba(239,68,68,0.08); border: 1px solid rgba(239,68,68,0.3); color: var(--cantir-red); font-size: 11px; }
.cantir-dirty-chip { padding: 1px 6px; border-radius: 999px; background: rgba(239,68,68,0.14); color: var(--cantir-red); font-size: 10px; font-weight: 600; }
.cantir-clean-note { padding: 6px 9px; border-radius: 8px; background: rgba(16,185,129,0.1); border: 1px solid rgba(16,185,129,0.3); color: var(--cantir-green); font-size: 11px; font-weight: 600; }
.cantir-table-scroll { overflow-x: auto; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.22)); border-radius: 8px; background: var(--dsw-alias-bg-base, #ffffff); }
.cantir-data-table { width: 100%; border-collapse: collapse; font-size: 11px; }
.cantir-data-table th, .cantir-data-table td { padding: 5px 7px; border-bottom: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.16)); border-right: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.1)); text-align: left; white-space: nowrap; vertical-align: top; }
.cantir-data-table th { background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.08)); font-weight: 600; font-family: var(--ds-font-family-code, ui-monospace, monospace); }
.cantir-th-dtype { font-size: 9.5px; color: var(--dsw-alias-label-secondary, #64748b); font-weight: 400; }
.cantir-th-idx, .cantir-td-idx { color: var(--dsw-alias-label-secondary, #64748b); text-align: center; width: 26px; }
.cantir-dirty-cell { background: rgba(239,68,68,0.11); box-shadow: inset 0 0 0 1px rgba(239,68,68,0.45); }
.cantir-cell-val { display: block; font-family: var(--ds-font-family-code, ui-monospace, monospace); }
.cantir-dirty-tag { display: inline-block; margin-top: 2px; padding: 0 5px; border-radius: 4px; background: var(--cantir-red); color: #ffffff; font-size: 9.5px; font-weight: 700; }
.cantir-403-card { border-color: rgba(239,68,68,0.48); background: rgba(239,68,68,0.07); gap: 10px; }
.cantir-403-head { display: flex; align-items: center; gap: 10px; }
.cantir-403-shield { width: 34px; height: 34px; border-radius: 10px; background: rgba(239,68,68,0.16); display: inline-flex; align-items: center; justify-content: center; font-size: 18px; flex: none; }
.cantir-403-title { font-size: 13.5px; color: var(--cantir-red); }
.cantir-403-msg { margin: 0; font-size: 12px; line-height: 1.55; color: var(--dsw-alias-label-primary, #0f172a); }

/* Step 3: Cleansing Flow & Metrics */
.cantir-cleanse-flow { display: flex; align-items: center; gap: 6px; padding: 9px 10px; border-radius: 10px; background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.07)); border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.22)); }
.cantir-cf-node { flex: 1; display: flex; flex-direction: column; gap: 2px; padding: 6px 8px; border-radius: 8px; background: var(--dsw-alias-bg-base, #ffffff); border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.22)); font-size: 10.5px; }
.cantir-cf-node strong { font-size: 11px; }
.cantir-cf-node span { color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-cf-node.is-mid { flex: 1.6; border-color: rgba(34,211,238,0.45); }
.cantir-cf-node.is-end { border-color: rgba(16,185,129,0.45); }
.cantir-metric-strip { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; padding: 6px 8px; border-radius: 8px; background: var(--dsw-alias-bg-base, rgba(148,163,184,0.08)); }
.cantir-metric-strip > div { display: flex; flex-direction: column; }
.cantir-deltas { display: flex; flex-direction: column; gap: 3px; padding: 6px 8px; border-radius: 7px; background: var(--dsw-alias-bg-base, rgba(148,163,184,0.07)); }
.cantir-delta-row { display: flex; justify-content: space-between; gap: 6px; font-size: 11px; }
.cantir-compiled-note { font-size: 11.5px; color: var(--cantir-green); font-weight: 600; }

/* Step 4: Schema Field Designer & JSON Preview */
.cantir-field-list { display: flex; flex-direction: column; gap: 8px; }
.cantir-schema-row { display: flex; flex-direction: column; gap: 6px; padding: 9px 10px; border-radius: 9px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.24)); background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.05)); }
.cantir-schema-row.is-excluded { opacity: 0.55; }
.cantir-schema-row-top { display: flex; justify-content: space-between; align-items: center; gap: 6px; }
.cantir-check-wrap { display: inline-flex; align-items: center; gap: 6px; }
.cantir-key-pill { font-size: 10.5px; padding: 1px 6px; border-radius: 5px; background: rgba(148,163,184,0.16); color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-schema-controls { display: flex; gap: 6px; flex-wrap: wrap; }
.cantir-schema-inputs { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
.cantir-json-pre { margin: 0; padding: 9px 10px; border-radius: 8px; background: var(--dsw-alias-bg-base, #0f172a); border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.24)); font-family: var(--ds-font-family-code, ui-monospace, monospace); font-size: 10.5px; line-height: 1.45; max-height: 240px; overflow: auto; white-space: pre-wrap; word-break: break-word; }

/* Step 5: Bridge & Side-by-Side Dual Business Confirmation */
.cantir-bridge-steps { display: flex; align-items: center; gap: 6px; }
.cantir-bridge-box { flex: 1; display: flex; flex-direction: column; gap: 2px; padding: 8px; border-radius: 8px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.24)); background: var(--dsw-alias-bg-base, rgba(148,163,184,0.06)); }
.cantir-bridge-box.is-cyan { border-color: rgba(34,211,238,0.55); }
.cantir-bridge-box.is-amber { border-color: rgba(245,158,11,0.55); }
.cantir-big-num { font-size: 14.5px; font-variant-numeric: tabular-nums; }
.cantir-sub-delta { font-size: 10px; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-sub-delta.is-neg, .is-neg { color: var(--cantir-red); font-weight: 600; }
.is-pos { color: var(--cantir-green); font-weight: 600; }
.cantir-arrow { color: var(--dsw-alias-label-secondary, #64748b); font-weight: 700; flex: none; }
.cantir-confirm-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
@media (max-width: 480px) { .cantir-confirm-grid { grid-template-columns: 1fr; } }
.cantir-confirm-card.is-fin { border-top: 2.5px solid var(--cantir-amber); }
.cantir-confirm-card.is-ecom { border-top: 2.5px solid var(--cantir-cyan); }
.cantir-status-callout { padding: 8px 11px; border-radius: 9px; font-size: 11.5px; font-weight: 600; }
.cantir-status-callout.is-pass { background: rgba(16,185,129,0.14); border: 1px solid rgba(16,185,129,0.4); color: var(--cantir-green); }
.cantir-status-callout.is-warn { background: rgba(245,158,11,0.14); border: 1px solid rgba(245,158,11,0.4); color: var(--cantir-amber); }
.cantir-status-callout.is-info { background: rgba(34,211,238,0.12); border: 1px solid rgba(34,211,238,0.35); color: var(--cantir-cyan); }
.cantir-hash-row { display: flex; justify-content: space-between; align-items: center; font-size: 11px; }
.cantir-table { width: 100%; border-collapse: collapse; font-size: 11px; }
.cantir-table th, .cantir-table td { padding: 5px 4px; border-bottom: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.16)); text-align: left; }
.cantir-table th { color: var(--dsw-alias-label-secondary, #64748b); font-weight: 600; }
.cantir-pill-row { display: flex; flex-wrap: wrap; gap: 5px; }
.cantir-mini-pill { font-size: 10.5px; padding: 2px 7px; border-radius: 999px; background: rgba(148,163,184,0.15); color: var(--dsw-alias-label-secondary, #64748b); }

/* Step 6: Hard Gate Checklist, Admin Approval & Published KB Entries */
.cantir-published-hero { border-color: rgba(16,185,129,0.55); background: linear-gradient(135deg, rgba(16,185,129,0.15), rgba(245,158,11,0.12)); }
.cantir-published-badge { font-size: 13.5px; font-weight: 700; color: var(--cantir-green); }
.cantir-checklist { display: flex; flex-direction: column; gap: 6px; }
.cantir-check-item { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 7px 9px; border-radius: 8px; background: var(--dsw-alias-bg-base, rgba(148,163,184,0.06)); border: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.18)); }
.cantir-check-item.is-ok { border-color: rgba(16,185,129,0.38); }
.cantir-check-icon { font-weight: 700; }
.cantir-check-item.is-ok .cantir-check-icon, .cantir-check-status.is-ok { color: var(--cantir-green); font-weight: 600; font-size: 11px; }
.cantir-admin-card { border-color: rgba(245,158,11,0.45); }
.cantir-entry-list { display: flex; flex-direction: column; gap: 7px; }
.cantir-entry-card { display: flex; flex-direction: column; gap: 6px; padding: 9px 10px; border-radius: 9px; border: 1px solid rgba(16,185,129,0.38); background: var(--dsw-alias-bg-base, rgba(16,185,129,0.04)); }
.cantir-entry-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; cursor: pointer; }
.cantir-entry-detail { display: flex; flex-direction: column; gap: 7px; padding-top: 6px; border-top: 1px dashed var(--dsw-alias-border-l2, rgba(148,163,184,0.22)); }

/* Security & Audit View */
.cantir-probe-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 6px; }
.cantir-probe-btn { padding: 7px 9px; border-radius: 8px; border: 1px solid rgba(239,68,68,0.4); background: rgba(239,68,68,0.08); color: var(--dsw-alias-label-primary, #0f172a); font-size: 11px; font-weight: 600; cursor: pointer; text-align: left; }
.cantir-probe-btn:hover:not(:disabled) { background: rgba(239,68,68,0.16); border-color: var(--cantir-red); }
.cantir-probe-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.cantir-probe-result { padding: 8px 10px; border-radius: 8px; display: flex; flex-direction: column; gap: 4px; }
.cantir-probe-result.is-blocked { background: rgba(16,185,129,0.12); border: 1px solid rgba(16,185,129,0.4); }
.cantir-probe-result.is-alert { background: rgba(239,68,68,0.16); border: 1px solid rgba(239,68,68,0.5); }
.cantir-filter-row { display: inline-flex; gap: 4px; }
.cantir-filter-chip { padding: 2px 7px; border-radius: 999px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.28)); background: transparent; color: var(--dsw-alias-label-secondary, #64748b); font-size: 10.5px; font-weight: 600; cursor: pointer; }
.cantir-filter-chip.is-active { background: rgba(34,211,238,0.16); border-color: var(--cantir-cyan); color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-receipt-list { display: flex; flex-direction: column; gap: 6px; max-height: 380px; overflow-y: auto; }
.cantir-receipt-item { padding: 7px 9px; border-radius: 8px; border-left: 3px solid transparent; background: var(--dsw-alias-bg-base, rgba(148,163,184,0.08)); display: flex; flex-direction: column; gap: 4px; }
.cantir-receipt-item.is-allow { border-left-color: var(--cantir-green); }
.cantir-receipt-item.is-deny { border-left-color: var(--cantir-red); }
.cantir-receipt-top { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
.cantir-receipt-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; font-size: 11px; }
.cantir-receipt-reason { overflow-wrap: anywhere; }
`,
      },
    },
  }),
});
