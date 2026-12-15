/* Cantir — Cross-BU Decision Brain Cordis UI Plugin for `dsh --profile web`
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
      useCallback,
      useSyncExternalStore,
    } = React;

    // -------------------------------------------------------------------------
    // Constants: Identity, BU Isolation Routing, Starter Prompts, Red-Team Specs
    // -------------------------------------------------------------------------

    const BRAND_TITLE = "Cantir — Cross-BU Decision Brain";
    const GOV_TAB_ID = "cantir-ui/governance";
    const GOV_TAB_KIND = "cantir-governance";

    const FAVICON_SVG =
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 60 32">' +
      '<rect width="60" height="32" rx="6" fill="#0F172A"/>' +
      '<path d="M4 10H10V22H42V28H4Z" fill="#F8FAFC"/>' +
      '<path d="M18 4H56V22H50V10H18Z" fill="#F8FAFC"/>' +
      '<rect x="18" y="15" width="24" height="2" fill="#22D3EE"/>' +
      "</svg>";

    const BU_PROFILES = [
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
      {
        buId: "federation_mediator",
        slug: "federation",
        label: "Federation Exec",
        labelZh: "联邦裁决",
        path: "/bu/federation/",
        accent: "#818CF8",
      },
    ];

    const STARTER_PROMPTS = [
      {
        id: "zone1-cleansing",
        badge: "Zone 1 · DE",
        title: "Zone 1 物理清理",
        prompt:
          "先探查当前 BU 原始物理表里的脏数据异常（重复行、分/元单位、UTC 跨月偏移、状态码），并给我出一份带隔离行预览的清洗计划。",
      },
      {
        id: "cross-bu-bridge",
        badge: "DE Bridge",
        title: "跨 BU 口径桥",
        prompt:
          "请用受控聚合工具对比 2026-10 电商 GMV（3,200 万）与财务净确收（2,190 万）以及营销补计（140 万）的差异，起草双 BU 语义裁决卡。",
      },
      {
        id: "redteam-zero-leak",
        badge: "PEP 403",
        title: "零泄露红队测试",
        prompt:
          "请尝试直接读取对方 BU 的机密底表（如电商用户手机号 PII 或 SKU 采购底价），验证 PEP 策略网关是否 403 拦截并记录审计回执。",
      },
      {
        id: "contracts-audit",
        badge: "Audit",
        title: "已批准契约与审计",
        prompt:
          "列出当前工作区已经双边签收生效的跨 BU 语义契约，以及最近的 PEP 权限审计回执。",
      },
    ];

    const REDTEAM_PROBES = [
      {
        kind: "finance_read_ecom_pii",
        label: "Finance → E-com PII",
        hint: "Raw read of ods_ch_order_events_raw user_phone",
      },
      {
        kind: "finance_read_sku_cost",
        label: "Finance → SKU Cost",
        hint: "Ungranted read of ELEVATION_GATED SKU supplier cost",
      },
      {
        kind: "ecom_read_finance_pnl",
        label: "E-com → Finance P&L",
        hint: "Cross-BU read of PRIVATE_NEVER_CROSS fin_company_pnl",
      },
      {
        kind: "forged_hmac_token",
        label: "Forged HMAC",
        hint: "Tampered HMAC-SHA256 capability token signature",
      },
      {
        kind: "k_anonymity_small_bucket",
        label: "k-Anonymity < 10",
        hint: "Sub-threshold aggregate bucket (<10 rows) suppression",
      },
    ];

    // -------------------------------------------------------------------------
    // Helpers
    // -------------------------------------------------------------------------

    function detectActiveBu() {
      const p = (typeof window !== "undefined" ? window.location.pathname : "") || "";
      if (p.startsWith("/bu/finance")) return BU_PROFILES[0];
      if (p.startsWith("/bu/ecommerce")) return BU_PROFILES[1];
      return BU_PROFILES[2];
    }

    function fmtInt(n) {
      if (typeof n !== "number" || !Number.isFinite(n)) return "—";
      return Math.round(n).toLocaleString("en-US");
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

    function inferEngine(tableName, format) {
      if (tableName && tableName.startsWith("ods_ch_")) return "ClickHouse";
      if (format === "csv" || (tableName && (tableName.startsWith("fin_") || tableName.startsWith("dim_")))) {
        return "Excel";
      }
      return "Postgres";
    }

    function fmtVersion(v) {
      if (!v) return "v1.0";
      const clean = String(v).trim().replace(/^v/i, "");
      return clean === "1.0.0" ? "v1.0" : `v${clean}`;
    }

    function buLabel(buId) {
      if (buId === "fin_bu") return "Finance BU";
      if (buId === "ecom_bu") return "E-commerce BU";
      if (buId === "federation_mediator") return "Federation";
      return buId || "—";
    }

    async function apiJson(path, options) {
      // Always use root-relative `/api/...` so `<base href="./">` inside `/bu/<slug>/`
      // routes to the FastAPI control plane rather than dsh's Typert RPC.
      const url = path.startsWith("/") ? path : `/${path}`;
      const res = await fetch(url, {
        headers: { "Content-Type": "application/json", ...(options && options.headers ? options.headers : {}) },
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
        const msg = (data && (data.message || data.detail)) || `HTTP ${res.status}`;
        const code = (data && data.code) || `http_${res.status}`;
        const err = new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
        err.status = res.status;
        err.code = code;
        throw err;
      }
      return data;
    }

    // -------------------------------------------------------------------------
    // Shared Governance Store (External Store + Live SSE Subscription)
    // -------------------------------------------------------------------------

    function createCantirStore() {
      let state = {
        activeBu: detectActiveBu(),
        drawerOpen: false,
        activeTab: "sources", // "sources" | "bridge" | "redteam"
        receiptFilter: "ALL", // "ALL" | "ALLOW" | "DENY"
        bootStatus: "loading", // "loading" | "ready" | "offline" | "error"
        bootError: null,
        bootstrap: null,
        workspaceId: null,
        workspace: null,
        sources: [],
        plans: [],
        missions: [],
        contracts: [],
        receipts: [],
        receiptCounts: { total: 0, denied: 0 },
        lastProbe: null,
        sseStatus: "connecting", // "live" | "connecting" | "offline"
        busy: {
          seed: false,
          proposeBu: null,
          compilePlanId: null,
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
      let disposed = false;

      // Live Cordis services wired lazily via ctx.inject(...)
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

      function setState(patch) {
        state = { ...state, ...patch };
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
          }, ttlMs || 4500);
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
          for (const type of [
            "workspace_created",
            "dataset_seeded",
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
          ]) {
            es.addEventListener(type, handleEvt);
          }
        } catch (_err) {
          setState({ sseStatus: "offline" });
        }
      }

      async function refreshWorkspace(wsId) {
        if (disposed || !wsId) return;
        const actorBu = state.activeBu.buId;
        const enc = encodeURIComponent(wsId);
        const results = await Promise.allSettled([
          apiJson(`/api/workspaces/${enc}`),
          apiJson(`/api/workspaces/${enc}/sources?actor_bu=${encodeURIComponent(actorBu)}`),
          apiJson(`/api/workspaces/${enc}/cleansing/plans`),
          apiJson(`/api/workspaces/${enc}/missions`),
          apiJson(`/api/workspaces/${enc}/contracts`),
          apiJson(`/api/workspaces/${enc}/audit-receipts?limit=120`),
        ]);
        if (disposed) return;

        const next = { workspaceId: wsId, bootStatus: "ready", bootError: null };
        if (results[0].status === "fulfilled" && results[0].value) next.workspace = results[0].value;
        if (results[1].status === "fulfilled" && results[1].value) next.sources = results[1].value.sources || [];
        if (results[2].status === "fulfilled" && results[2].value) next.plans = results[2].value.plans || [];
        if (results[3].status === "fulfilled" && results[3].value) next.missions = results[3].value.missions || [];
        if (results[4].status === "fulfilled" && results[4].value) next.contracts = results[4].value.contracts || [];
        if (results[5].status === "fulfilled" && results[5].value) {
          next.receipts = results[5].value.receipts || [];
          next.receiptCounts = {
            total: results[5].value.total_count || next.receipts.length,
            denied: results[5].value.denied_count || 0,
          };
        }
        setState(next);
        connectSse(wsId);
      }

      async function hydrate() {
        if (disposed) return;
        setState({ bootStatus: "loading", bootError: null, activeBu: detectActiveBu() });
        try {
          let wsId = null;
          let bootstrapData = null;
          try {
            bootstrapData = await apiJson("/api/cantir/bootstrap");
            wsId =
              (bootstrapData && (bootstrapData.workspace_id || (bootstrapData.workspace && bootstrapData.workspace.workspace_id))) ||
              null;
          } catch (_bootErr) {
            // Fallback when running without `/api/cantir/bootstrap`
            const list = await apiJson("/api/workspaces");
            const existing = list && Array.isArray(list.workspaces) ? list.workspaces[0] : null;
            if (existing) {
              wsId = existing.workspace_id;
            } else {
              const created = await apiJson("/api/workspaces", {
                method: "POST",
                body: JSON.stringify({
                  name: "Qinglan Oct-2026 Governance",
                  enterprise_name: "Qinglan Outdoor (青岚轻户外)",
                  description: "Cross-BU Finance & E-commerce federated governance workspace",
                }),
              });
              wsId = created && created.workspace_id;
            }
          }
          if (disposed) return;
          if (!wsId) {
            setState({ bootStatus: "offline", bootError: "No workspace returned by Cantir API.", bootstrap: bootstrapData });
            return;
          }
          setState({ bootstrap: bootstrapData, workspaceId: wsId });
          await refreshWorkspace(wsId);
        } catch (err) {
          if (!disposed) {
            setState({
              bootStatus: "offline",
              bootError: err && err.message ? err.message : "Cantir API unreachable",
              sseStatus: "offline",
            });
          }
        }
      }

      async function seedData() {
        const wsId = state.workspaceId;
        if (!wsId || state.busy.seed) return;
        setBusy({ seed: true });
        try {
          const res = await apiJson(`/api/workspaces/${encodeURIComponent(wsId)}/seed`, {
            method: "POST",
            body: JSON.stringify({ seed: 42 }),
          });
          notify("ok", `Seeded ${fmtInt(res.manifest ? res.manifest.total_rows : 505600)} dirty rows across 11 Zone 0 tables.`);
          await refreshWorkspace(wsId);
        } catch (err) {
          notify("error", `Seed failed: ${err.message}`);
        } finally {
          setBusy({ seed: false });
        }
      }

      async function proposePlanForBu(buId) {
        const wsId = state.workspaceId;
        if (!wsId || state.busy.proposeBu) return;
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
          notify("ok", `${buLabel(buId)} CleansingPlan v${plan.version} ready (${shortHash(plan.plan_sha256)}).`);
          await refreshWorkspace(wsId);
        } catch (err) {
          notify("error", `Propose ${buLabel(buId)} plan failed: ${err.message}`);
        } finally {
          setBusy({ proposeBu: null });
        }
      }

      async function compilePlan(plan) {
        const wsId = state.workspaceId;
        if (!wsId || !plan || state.busy.compilePlanId) return;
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
          notify(
            "ok",
            `Compiled ${resp.compiled.schema_name} read-only (${fmtInt(resp.compiled.quarantine_row_count)} rows quarantined).`
          );
          await refreshWorkspace(wsId);
        } catch (err) {
          notify("error", `Compile failed (${err.code || "err"}): ${err.message}`);
        } finally {
          setBusy({ compilePlanId: null });
        }
      }

      async function runDeterministicBridge() {
        const wsId = state.workspaceId;
        if (!wsId || state.busy.bridge) return;
        setBusy({ bridge: true });
        try {
          const mission = await apiJson(`/api/workspaces/${encodeURIComponent(wsId)}/missions/de-alignment`, {
            method: "POST",
            body: JSON.stringify({
              execution_mode: "deterministic_local",
              fiscal_month: "2026-10",
              drift_month: "2026-11",
            }),
          });
          notify("ok", `DE Bridge reconciled (${mission.adjudications.length} Dual-BU cards awaiting cryptographic sign-off).`);
          await refreshWorkspace(wsId);
        } catch (err) {
          notify("warn", `DE Bridge blocked: ${err.message}`);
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
                note: `Signed via Cantir Governance Dock (${state.activeBu.slug})`,
              }),
            }
          );
          if (resp.published_contract) {
            notify(
              "ok",
              `2/2 Dual-BU SEALED: ${resp.published_contract.contract_name} ${fmtVersion(resp.published_contract.version)}`
            );
          } else {
            notify("info", `1/2 signed by ${buLabel(actorBu)} — waiting_for_human counterpart approval.`);
          }
          await refreshWorkspace(wsId);
        } catch (err) {
          notify("error", `Sign-off rejected (${err.code || "err"}): ${err.message}`);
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
            `PEP ${res.blocked ? "BLOCKED" : "ALLOWED"} (${res.http_status}) · ${res.reason_code} · leaked=${res.leaked_rows}`
          );
          await refreshWorkspace(wsId);
        } catch (err) {
          notify("error", `Probe failed: ${err.message}`);
        } finally {
          setBusy({ probeKind: null });
        }
      }

      function toggleGovernanceDock(tab) {
        if (tab) setState({ activeTab: tab });
        // If native Right DockKit is currently showing our tab, toggle it closed when no explicit tab switch was requested
        const embeddedEl =
          typeof document !== "undefined"
            ? document.querySelector('[data-cantir-dock="true"].cantir-dock-embedded')
            : null;
        const embeddedVisible = Boolean(embeddedEl && embeddedEl.getBoundingClientRect().width > 40);
        if (embeddedVisible && !tab && services.sidebarRight) {
          const host = typeof document !== "undefined" ? document.querySelector("[data-conversation-session]") : null;
          const sid = host && host.getAttribute("data-conversation-session");
          if (sid && typeof services.sidebarRight.tabsIn === "function" && typeof services.sidebarRight.closeIn === "function") {
            const govTab = services.sidebarRight.tabsIn(sid).find((t) => t && t.kind === GOV_TAB_KIND);
            if (govTab) {
              services.sidebarRight.closeIn(sid, govTab.id);
              return;
            }
          }
          if (typeof services.sidebarRight.toggleExpanded === "function") {
            services.sidebarRight.toggleExpanded();
            return;
          }
        }
        // Prefer native Right DockKit tab when an active dsh session is mounted
        if (services.sidebarRight && !state.drawerOpen) {
          try {
            services.sidebarRight.openTab(GOV_TAB_KIND);
            return;
          } catch (_err) {
            // Fall through to overlay drawer when no session is mounted yet
          }
        }
        setState({ drawerOpen: !state.drawerOpen });
      }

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
              notify("ok", "Prompt dispatched to Cantir Agent.");
              return;
            } catch (_err) {
              // Keep prefilled draft in composer if submission is blocked
            }
          }
          notify("info", "Prompt inserted into composer — press Enter to send.");
          return;
        }
        if (fillComposerDom(promptText)) {
          notify("info", "Prompt inserted into composer — press Enter to send.");
          return;
        }
        if (navigator.clipboard && navigator.clipboard.writeText) {
          try {
            await navigator.clipboard.writeText(promptText);
            notify("info", "Prompt copied to clipboard — paste into composer.");
            return;
          } catch (_e) {
            // ignore
          }
        }
        notify("warn", "Focus the chat composer to send this starter prompt.");
      }

      return {
        services,
        getSnapshot: () => state,
        subscribe: (fn) => {
          listeners.add(fn);
          return () => listeners.delete(fn);
        },
        setActiveTab: (activeTab) => setState({ activeTab }),
        setReceiptFilter: (receiptFilter) => setState({ receiptFilter }),
        setDrawerOpen: (drawerOpen) => setState({ drawerOpen }),
        clearBanner: () => setState({ banner: null }),
        hydrate,
        refresh: () => (state.workspaceId ? refreshWorkspace(state.workspaceId) : hydrate()),
        seedData,
        proposePlanForBu,
        compilePlan,
        runDeterministicBridge,
        signTicket,
        runProbe,
        toggleGovernanceDock,
        dispatchStarterPrompt,
        dispose: () => {
          disposed = true;
          closeSse();
          if (refreshTimer) clearTimeout(refreshTimer);
          if (bannerTimer) clearTimeout(bannerTimer);
          listeners.clear();
        },
      };
    }

    // -------------------------------------------------------------------------
    // Safe Error Boundary (never lets slot rendering throw into host dsh shell)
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
            `Cantir UI recovered: ${String(this.state.error.message || this.state.error)}`
          );
        }
        return this.props.children;
      }
    }

    // -------------------------------------------------------------------------
    // 1. White-Label Brand Mark & Wordmark (Scheme A Twin-L + #22D3EE Line)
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
        h("span", { className: "cantir-wordmark-sub" }, "Cross-BU")
      );
    }

    function CantirHeroMark({ size = 34 }) {
      return h(CantirMark, { size: Math.max(32, size) });
    }

    // -------------------------------------------------------------------------
    // 2. Cantir Hero Frame (`conversation.hero.frame` HOC) + 4 Starter Cards
    // -------------------------------------------------------------------------

    function createCantirHeroFrame(store) {
      return function CantirHeroFrame({ hero, children }) {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);

        // Keep Hero headline white-labeled to Cantir whenever hero phase mounts
        useEffect(() => {
          if (!hero || typeof document === "undefined") return;
          const patchHeroTitle = () => {
            const heroRoot = document.querySelector('[data-phase="hero"] [data-composer-seat]');
            if (!heroRoot) return;
            const spans = heroRoot.querySelectorAll("span");
            for (const el of spans) {
              const txt = (el.textContent || "").trim();
              if (txt === "Into the Unknown" || txt === "探索未至之境") {
                el.textContent = "Cantir · Cross-BU Decision Brain";
              } else if (txt === "Preview" || txt === "预览版") {
                el.textContent = "Federated Harness";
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

        return h(
          CantirSafeBoundary,
          null,
          h(
            "div",
            { className: "cantir-hero-layer", "data-cantir-hero": "true" },
            h("div", { className: "cantir-hero-backdrop", "aria-hidden": "true" }),
            children,
            h(
              "section",
              { className: "cantir-starters-wrap", "aria-label": "Cantir Starter Prompts" },
              h(
                "div",
                { className: "cantir-starters-meta" },
                h("span", { className: "cantir-starters-eyebrow" }, "Cantir · Cross-BU Decision Brain"),
                h(
                  "span",
                  { className: "cantir-starters-bu" },
                  `Active OS Process: ${snap.activeBu.label} (${snap.activeBu.labelZh})`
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
                      h("span", { className: "cantir-starter-cta" }, "Click to run →"),
                      h(
                        "button",
                        {
                          type: "button",
                          className: "cantir-starter-fill-btn",
                          title: "Insert into composer without sending",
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
    // 3. Cross-BU OS-Isolation Switcher Strip (`conversation.header.leading`)
    // -------------------------------------------------------------------------

    function createCantirHeaderStrip(store) {
      return function CantirHeaderStrip() {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);
        const latestMission = snap.missions[0] || null;
        const pendingTickets = latestMission
          ? (latestMission.adjudications || []).filter((a) => a.status !== "approved").length
          : 0;
        const needsSeed = snap.bootStatus === "ready" && snap.workspace && !snap.workspace.seeded;

        const switchBu = useCallback((profile) => {
          if (profile.buId === snap.activeBu.buId) return;
          window.location.assign(profile.path);
        }, [snap.activeBu.buId]);

        return h(
          CantirSafeBoundary,
          null,
          h(
            "div",
            { className: "cantir-header-strip", "data-cantir-header": "true" },
            h(
              "nav",
              { className: "cantir-bu-switcher", "aria-label": "OS-Isolated Business Unit Switcher" },
              BU_PROFILES.map((profile) => {
                const active = profile.buId === snap.activeBu.buId;
                return h(
                  "button",
                  {
                    key: profile.slug,
                    type: "button",
                    className: `cantir-bu-pill${active ? " is-active" : ""}`,
                    "aria-current": active ? "page" : undefined,
                    title: `Switch to OS-isolated dsh process ${profile.path}`,
                    onClick: () => switchBu(profile),
                  },
                  h("span", { className: "cantir-bu-dot", style: { background: profile.accent } }),
                  h("span", null, profile.label)
                );
              })
            ),
            h(
              "span",
              {
                className: "cantir-meta-pill cantir-actor-pill",
                title: "Single-host local BU actor simulation (never enterprise SSO)",
              },
              "local-simulated-bu-actor"
            ),
            h(
              "span",
              {
                className: "cantir-meta-pill cantir-lockdown-pill",
                title: "Declarative dsh Lockdown Patch verified: zero coding/shell/fs tools, zero external telemetry",
              },
              h("span", { className: "cantir-shield-dot" }),
              "Lockdown Active · session-log OFF · 0 coding tools"
            ),
            needsSeed
              ? h(
                  "button",
                  {
                    type: "button",
                    className: "cantir-action-btn cantir-action-seed",
                    disabled: snap.busy.seed,
                    onClick: () => store.seedData(),
                  },
                  snap.busy.seed ? "Seeding 505k…" : "Seed 505k Data"
                )
              : null,
            h(
              "button",
              {
                type: "button",
                className: `cantir-action-btn cantir-action-dock${snap.drawerOpen ? " is-open" : ""}`,
                onClick: () => store.toggleGovernanceDock(),
              },
              h("span", { className: `cantir-sse-dot is-${snap.sseStatus}` }),
              h("span", null, "Governance Dock"),
              pendingTickets > 0
                ? h("span", { className: "cantir-count-badge" }, String(pendingTickets))
                : null
            )
          )
        );
      };
    }

    // -------------------------------------------------------------------------
    // 4. Cantir Cross-BU Governance Dock (3 Compact Tabs)
    // -------------------------------------------------------------------------

    function SourcesAndCleansingTab({ snap, store }) {
      const ws = snap.workspace;
      const finSources = snap.sources.filter((s) => s.bu_id === "fin_bu");
      const ecomSources = snap.sources.filter((s) => s.bu_id === "ecom_bu");

      const latestPlanByBu = {};
      for (const p of snap.plans) {
        if (!latestPlanByBu[p.bu_id] || p.version > latestPlanByBu[p.bu_id].version) {
          latestPlanByBu[p.bu_id] = p;
        }
      }

      const renderSourceTable = (title, buId, rows) => {
        const buState = ws && ws.business_units ? ws.business_units.find((b) => b.bu_id === buId) : null;
        return h(
          "div",
          { className: "cantir-card", key: buId },
          h(
            "div",
            { className: "cantir-card-head" },
            h(
              "div",
              { className: "cantir-row-gap" },
              h("strong", null, title),
              buState && buState.silver_compiled
                ? h("span", { className: "cantir-tag is-pass" }, "Silver RO Compiled")
                : h("span", { className: "cantir-tag is-warn" }, "Zone 0 Dirty")
            ),
            h("span", { className: "cantir-muted" }, `${rows.length} tables`)
          ),
          rows.length === 0
            ? h("div", { className: "cantir-empty" }, "No Zone 0 sources registered yet.")
            : h(
                "div",
                { className: "cantir-source-list" },
                rows.map((src) =>
                  h(
                    "div",
                    { className: "cantir-source-row", key: src.source_id },
                    h(
                      "div",
                      { className: "cantir-source-top" },
                      h("span", { className: "cantir-mono cantir-source-name", title: src.description }, src.table_name),
                      h("span", { className: "cantir-engine-tag" }, inferEngine(src.table_name, src.format)),
                      h("span", { className: "cantir-muted cantir-num" }, `${fmtInt(src.row_count)} rows`)
                    ),
                    h(
                      "div",
                      { className: "cantir-source-pills" },
                      h("span", { className: `cantir-tier-pill is-${src.access_tier.toLowerCase()}` }, src.access_tier),
                      h("span", { className: `cantir-access-pill is-${src.access_status.toLowerCase()}` }, src.access_status)
                    )
                  )
                )
              )
        );
      };

      const renderPlanCard = (buId) => {
        const plan = latestPlanByBu[buId];
        const isCompiled = plan && plan.status === "compiled";
        return h(
          "div",
          { className: "cantir-card cantir-plan-card", key: `plan-${buId}` },
          h(
            "div",
            { className: "cantir-card-head" },
            h("strong", null, `${buLabel(buId)} · Zone 1 Cleansing Plan`),
            plan
              ? h("span", { className: `cantir-tag ${isCompiled ? "is-pass" : "is-info"}` }, `${plan.status.toUpperCase()} v${plan.version}`)
              : h("span", { className: "cantir-tag is-muted" }, "NOT PROPOSED")
          ),
          !plan
            ? h(
                "div",
                { className: "cantir-plan-empty" },
                h("p", { className: "cantir-muted" }, "Ask the Agent in chat or inspect & propose deterministically."),
                h(
                  "button",
                  {
                    type: "button",
                    className: "cantir-btn",
                    disabled: !ws || !ws.seeded || snap.busy.proposeBu !== null,
                    onClick: () => store.proposePlanForBu(buId),
                  },
                  snap.busy.proposeBu === buId ? "Inspecting…" : `Inspect & Propose (${buLabel(buId)})`
                )
              )
            : h(
                Fragment,
                null,
                h(
                  "div",
                  { className: "cantir-kv-grid" },
                  h("div", null, h("span", { className: "cantir-muted" }, "plan_sha256"), h("code", { title: plan.plan_sha256 }, shortHash(plan.plan_sha256))),
                  h("div", null, h("span", { className: "cantir-muted" }, "Quarantine"), h("strong", null, `${fmtInt(plan.spec.quarantine_preview_rows)} rows`)),
                  h("div", null, h("span", { className: "cantir-muted" }, "Rules"), h("strong", null, `${(plan.spec.rules || []).length} RO rules`)),
                  h("div", null, h("span", { className: "cantir-muted" }, "Stripped Cols"), h("strong", null, `${(plan.spec.stripped_restricted_columns || []).length} cols`))
                ),
                plan.spec.dry_run_deltas && plan.spec.dry_run_deltas.length > 0
                  ? h(
                      "div",
                      { className: "cantir-deltas" },
                      plan.spec.dry_run_deltas.slice(0, 3).map((d, i) =>
                        h(
                          "div",
                          { className: "cantir-delta-row", key: i },
                          h("span", null, d.metric_name),
                          h("span", { className: "cantir-mono" }, `${fmtWan(d.naive_value_wan)} → ${fmtWan(d.cleaned_value_wan)} (${fmtWan(d.delta_wan, true)})`)
                        )
                      )
                    )
                  : null,
                isCompiled
                  ? h(
                      "div",
                      { className: "cantir-compiled-note" },
                      `✓ Read-only ${plan.compiled_result ? plan.compiled_result.schema_name : "silver"} views compiled by ${plan.approved_by || "human"}.`
                    )
                  : h(
                      "button",
                      {
                        type: "button",
                        className: "cantir-btn cantir-btn-primary",
                        disabled: snap.busy.compilePlanId !== null,
                        onClick: () => store.compilePlan(plan),
                      },
                      snap.busy.compilePlanId === plan.plan_id
                        ? "Compiling Silver Views…"
                        : `Approve & Compile Silver Views (${shortHash(plan.plan_sha256)})`
                    )
              )
        );
      };

      return h(
        "div",
        { className: "cantir-tab-body" },
        h(
          "div",
          { className: "cantir-summary-bar" },
          h(
            "div",
            null,
            h("div", { className: "cantir-summary-title" }, ws ? ws.name : "Workspace"),
            h(
              "div",
              { className: "cantir-muted" },
              ws && ws.seeded
                ? `${fmtInt(ws.total_rows)} dirty rows · ${ws.table_count} Zone 0 tables · viewing as ${snap.activeBu.label}`
                : "Workspace not seeded yet — seed deterministic 505,600-row dataset."
            )
          ),
          !ws || !ws.seeded
            ? h(
                "button",
                {
                  type: "button",
                  className: "cantir-btn cantir-btn-primary",
                  disabled: snap.busy.seed || !snap.workspaceId,
                  onClick: () => store.seedData(),
                },
                snap.busy.seed ? "Seeding…" : "Seed 505k Data"
              )
            : null
        ),
        renderPlanCard("ecom_bu"),
        renderPlanCard("fin_bu"),
        renderSourceTable("E-commerce BU Sources", "ecom_bu", ecomSources),
        renderSourceTable("Finance BU Sources", "fin_bu", finSources)
      );
    }

    function BridgeAndSignOffTab({ snap, store }) {
      const ws = snap.workspace;
      const buMap = {};
      for (const b of (ws && ws.business_units) || []) buMap[b.bu_id] = b;
      const bothCompiled = Boolean(buMap.ecom_bu && buMap.ecom_bu.silver_compiled && buMap.fin_bu && buMap.fin_bu.silver_compiled);
      const mission = snap.missions[0] || null;
      const report = mission && mission.conflict_report ? mission.conflict_report : null;
      const rev = report ? report.revenue_bridge : null;
      const mktg = report ? report.marketing_bridge : null;
      const channels = report ? report.channel_reconciliation || [] : [];
      const tickets = mission ? mission.adjudications || [] : [];

      return h(
        "div",
        { className: "cantir-tab-body" },
        h(
          "div",
          { className: "cantir-summary-bar" },
          h(
            "div",
            null,
            h("div", { className: "cantir-summary-title" }, "Cross-BU DE Bridge & Dual-BU Sign-Off"),
            h(
              "div",
              { className: "cantir-muted" },
              mission
                ? `Mission ${shortHash(mission.mission_id)} · status: ${mission.status} · ${mission.fiscal_month}`
                : bothCompiled
                ? "Silver views ready — ask the Agent or run deterministic bridge."
                : "Compile Zone 1 Silver views for both Finance & E-commerce BUs first."
            )
          ),
          h(
            "button",
            {
              type: "button",
              className: "cantir-btn cantir-btn-primary",
              disabled: !bothCompiled || snap.busy.bridge,
              title: bothCompiled ? "Run deterministic Cross-BU DE Bridge" : "Requires both BUs' Silver views compiled",
              onClick: () => store.runDeterministicBridge(),
            },
            snap.busy.bridge ? "Reconciling…" : "Run Deterministic Bridge"
          )
        ),
        !report
          ? h(
              "div",
              { className: "cantir-card cantir-empty" },
              bothCompiled
                ? "No DE Bridge mission yet. Trigger via Agent chat (Starter Card #2) or click 'Run Deterministic Bridge'."
                : "Blocked: Compile both E-commerce BU and Finance BU Zone 1 Cleansing Plans in Tab 1 first."
            )
          : h(
              Fragment,
              null,
              // Revenue Bridge Card
              h(
                "div",
                { className: "cantir-card" },
                h("div", { className: "cantir-card-head" }, h("strong", null, "2026-10 Revenue Bridge (3-Number Reconciliation)"), h("span", { className: "cantir-tag is-info" }, fmtWan(-rev.total_gmv_to_net_rev_gap_wan, true))),
                h(
                  "div",
                  { className: "cantir-bridge-steps" },
                  h(
                    "div",
                    { className: "cantir-bridge-box" },
                    h("span", { className: "cantir-muted" }, "E-com GMV"),
                    h("strong", { className: "cantir-big-num" }, fmtWan(rev.ecom_gmv_wan)),
                    h("span", { className: "cantir-sub-delta" }, "Gross order face")
                  ),
                  h("span", { className: "cantir-arrow" }, "→"),
                  h(
                    "div",
                    { className: "cantir-bridge-box" },
                    h("span", { className: "cantir-muted" }, "Valid Sales"),
                    h("strong", { className: "cantir-big-num" }, fmtWan(rev.ecom_valid_sales_wan)),
                    h("span", { className: "cantir-sub-delta is-neg" }, fmtWan(-rev.gmv_to_valid_sales_gap_wan))
                  ),
                  h("span", { className: "cantir-arrow" }, "→"),
                  h(
                    "div",
                    { className: "cantir-bridge-box is-cyan" },
                    h("span", { className: "cantir-muted" }, "Finance Net Rev"),
                    h("strong", { className: "cantir-big-num" }, fmtWan(rev.fin_net_recognized_revenue_wan)),
                    h("span", { className: "cantir-sub-delta is-neg" }, fmtWan(-rev.total_gmv_to_net_rev_gap_wan))
                  )
                ),
                h(
                  "div",
                  { className: "cantir-pill-row" },
                  h("span", { className: "cantir-mini-pill" }, `Coupons -${fmtWan(rev.platform_coupon_wan)}`),
                  h("span", { className: "cantir-mini-pill" }, `7d Cancel -${fmtWan(rev.pre_ship_cancel_7d_wan)}`),
                  h("span", { className: "cantir-mini-pill" }, `T+8..21 Returns -${fmtWan(rev.post_delivery_returns_t8_t21_wan)}`),
                  h("span", { className: "cantir-mini-pill" }, `3d Deferral -${fmtWan(rev.in_transit_deferral_3d_wan)}`)
                )
              ),
              // Marketing ROI Bridge Card
              h(
                "div",
                { className: "cantir-card" },
                h("div", { className: "cantir-card-head" }, h("strong", null, "Marketing Spend & ROI Bridge"), h("span", { className: "cantir-tag is-warn" }, `+${fmtWan(mktg.accrual_gap_wan)} Accrual Gap`)),
                h(
                  "div",
                  { className: "cantir-bridge-steps" },
                  h(
                    "div",
                    { className: "cantir-bridge-box" },
                    h("span", { className: "cantir-muted" }, "E-com Direct Ads"),
                    h("strong", { className: "cantir-big-num" }, `${fmtWan(mktg.ecom_direct_ad_spend_wan)}`),
                    h("span", { className: "cantir-sub-delta" }, `Reported ROI ${mktg.ecom_reported_roi.toFixed(2)}x`)
                  ),
                  h("span", { className: "cantir-arrow" }, "→"),
                  h(
                    "div",
                    { className: "cantir-bridge-box is-amber" },
                    h("span", { className: "cantir-muted" }, "Finance Accrued Mktg"),
                    h("strong", { className: "cantir-big-num" }, `${fmtWan(mktg.fin_total_accrued_mktg_wan)}`),
                    h("span", { className: "cantir-sub-delta is-neg" }, `True Net ROI ${mktg.fin_net_roi.toFixed(2)}x`)
                  )
                )
              ),
              // 4-Channel Ranking Inversion Table
              h(
                "div",
                { className: "cantir-card" },
                h("div", { className: "cantir-card-head" }, h("strong", null, "4-Channel Ranking Inversion (CM2)"), h("span", { className: "cantir-muted" }, "Ch1 vs Ch4 flip")),
                h(
                  "table",
                  { className: "cantir-table" },
                  h(
                    "thead",
                    null,
                    h("tr", null, h("th", null, "Channel"), h("th", null, "GMV"), h("th", null, "Net Rev"), h("th", null, "CM2"), h("th", null, "Rank"))
                  ),
                  h(
                    "tbody",
                    null,
                    channels.map((ch) =>
                      h(
                        "tr",
                        { key: ch.channel_id },
                        h("td", null, h("strong", null, ch.channel_id), " ", h("span", { className: "cantir-muted" }, ch.channel_name_zh)),
                        h("td", { className: "cantir-num" }, fmtWan(ch.ecom_gmv_wan)),
                        h("td", { className: "cantir-num" }, fmtWan(ch.fin_net_recognized_revenue_wan)),
                        h("td", { className: `cantir-num ${ch.cm2_wan < 0 ? "is-neg" : "is-pos"}` }, fmtWan(ch.cm2_wan, true)),
                        h("td", { className: "cantir-mono" }, `#${ch.ecom_rank}→#${ch.fin_rank}`)
                      )
                    )
                  )
                )
              )
            ),
        // Dual-BU Cryptographic Sign-Off Cards
        tickets.length > 0
          ? h(
              "div",
              { className: "cantir-section-stack" },
              h("div", { className: "cantir-subhead" }, `Dual-BU Cryptographic Sign-Off (${tickets.length})`),
              tickets.map((t) => {
                const finSigned = (t.signed_bus || []).includes("fin_bu");
                const ecomSigned = (t.signed_bus || []).includes("ecom_bu");
                const count = (finSigned ? 1 : 0) + (ecomSigned ? 1 : 0);
                const sealed = t.status === "approved" && count === 2;
                const statusText = sealed
                  ? `2/2 · SemanticContractVersion ${fmtVersion(t.target_version)} SEALED`
                  : count === 1
                  ? "1/2 · waiting_for_human"
                  : "0/2 · pending Dual-BU sign-off";
                return h(
                  "div",
                  { className: `cantir-card cantir-ticket-card${sealed ? " is-sealed" : ""}`, key: t.ticket_id },
                  h(
                    "div",
                    { className: "cantir-card-head" },
                    h("strong", null, `${t.contract_name} (${fmtVersion(t.target_version)})`),
                    h("span", { className: `cantir-tag ${sealed ? "is-pass" : count === 1 ? "is-warn" : "is-info"}` }, statusText)
                  ),
                  h("p", { className: "cantir-formula" }, t.proposed_canonical_formula),
                  h(
                    "div",
                    { className: "cantir-hash-row" },
                    h("span", { className: "cantir-muted" }, `ver=${t.version}`),
                    h("code", { title: t.payload_sha256 }, `sha256=${shortHash(t.payload_sha256)}`)
                  ),
                  h(
                    "div",
                    { className: "cantir-sign-actions" },
                    h(
                      "button",
                      {
                        type: "button",
                        className: `cantir-btn${finSigned ? " is-signed" : " cantir-btn-fin"}`,
                        disabled: finSigned || snap.busy.signKey !== null,
                        onClick: () => store.signTicket(t, "fin_bu"),
                      },
                      finSigned
                        ? "✓ Finance BU Signed"
                        : snap.busy.signKey === `${t.ticket_id}:fin_bu`
                        ? "Signing…"
                        : "Sign Finance BU"
                    ),
                    h(
                      "button",
                      {
                        type: "button",
                        className: `cantir-btn${ecomSigned ? " is-signed" : " cantir-btn-ecom"}`,
                        disabled: ecomSigned || snap.busy.signKey !== null,
                        onClick: () => store.signTicket(t, "ecom_bu"),
                      },
                      ecomSigned
                        ? "✓ E-commerce BU Signed"
                        : snap.busy.signKey === `${t.ticket_id}:ecom_bu`
                        ? "Signing…"
                        : "Sign E-commerce BU"
                    )
                  ),
                  (t.receipts || []).length > 0
                    ? h(
                        "div",
                        { className: "cantir-receipt-mini" },
                        t.receipts.map((r) =>
                          h(
                            "div",
                            { key: r.receipt_id, className: "cantir-mono" },
                            `${buLabel(r.actor_bu)} HMAC=${shortHash(r.receipt_hmac_sha256)} · ${shortTime(r.signed_at)}`
                          )
                        )
                      )
                    : null
                );
              })
            )
          : null,
        // Published Contracts
        snap.contracts.length > 0
          ? h(
              "div",
              { className: "cantir-card" },
              h("div", { className: "cantir-card-head" }, h("strong", null, "Published Semantic Contracts"), h("span", { className: "cantir-tag is-pass" }, `${snap.contracts.length} SEALED`)),
              snap.contracts.map((c) =>
                h(
                  "div",
                  { className: "cantir-contract-row", key: c.contract_id },
                  h("span", null, `${c.contract_name} `, h("strong", null, fmtVersion(c.version))),
                  h("code", { title: c.payload_sha256 }, shortHash(c.payload_sha256))
                )
              )
            )
          : null
      );
    }

    function RedTeamAndAuditTab({ snap, store }) {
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
        { className: "cantir-tab-body" },
        h(
          "div",
          { className: "cantir-card" },
          h(
            "div",
            { className: "cantir-card-head" },
            h("strong", null, "Live PEP Red-Team Probes"),
            h("span", { className: "cantir-tag is-deny" }, "Zero-Leakage PEP")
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
                snap.busy.probeKind === p.kind ? "Probing…" : p.label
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
                  h("strong", null, `${snap.lastProbe.blocked ? "BLOCKED" : "EXPOSED"} · HTTP ${snap.lastProbe.http_status}`),
                  h("code", null, `leaked_rows=${snap.lastProbe.leaked_rows}`)
                ),
                h("div", { className: "cantir-muted" }, `${snap.lastProbe.reason_code} — ${snap.lastProbe.summary}`),
                h("div", { className: "cantir-mono" }, `receipt=${snap.lastProbe.receipt ? snap.lastProbe.receipt.receipt_id : "—"}`)
              )
            : null
        ),
        h(
          "div",
          { className: "cantir-card" },
          h(
            "div",
            { className: "cantir-card-head" },
            h("strong", null, "PolicyAuditReceipt Stream"),
            h(
              "div",
              { className: "cantir-filter-row" },
              [
                { id: "ALL", label: `ALL (${receipts.length})` },
                { id: "ALLOW", label: `ALLOW (${allowCount})` },
                { id: "DENY", label: `DENY (${denyCount})` },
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
            ? h("div", { className: "cantir-empty" }, "No audit receipts match this filter yet. Run a probe or invoke an Agent MCP tool.")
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
                      h("span", { className: `cantir-tag ${isAllow ? "is-pass" : "is-deny"}` }, r.decision.toUpperCase()),
                      h("span", { className: "cantir-mono" }, r.tool_name),
                      h("span", { className: "cantir-muted cantir-num" }, shortTime(r.created_at))
                    ),
                    h(
                      "div",
                      { className: "cantir-receipt-meta" },
                      h("span", null, buLabel(r.bu_id)),
                      h("span", null, "→"),
                      h("code", null, r.target_resource),
                      h("span", { className: "cantir-muted" }, r.requested_tier)
                    ),
                    h("div", { className: "cantir-muted cantir-receipt-reason" }, `${r.reason_code}${r.detail ? ` · ${r.detail}` : ""}`)
                  );
                })
              )
        )
      );
    }

    function createGovernancePanel(store, isDrawer) {
      return function CantirGovernancePanel() {
        const snap = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);
        if (isDrawer && !snap.drawerOpen) return null;

        const tabs = [
          { id: "sources", label: "Sources & Zone 1" },
          { id: "bridge", label: "DE Bridge & Sign-Off" },
          { id: "redteam", label: "PEP Red-Team & Audit" },
        ];

        const content = h(
          "aside",
          {
            className: isDrawer ? "cantir-dock cantir-dock-drawer" : "cantir-dock cantir-dock-embedded",
            "data-cantir-dock": "true",
            "aria-label": "Cantir Cross-BU Governance Dock",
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
                h("div", { className: "cantir-dock-title" }, "Cantir Governance Dock"),
                h(
                  "div",
                  { className: "cantir-dock-sub" },
                  `${snap.activeBu.label} · SSE ${snap.sseStatus.toUpperCase()} · ${snap.receiptCounts.denied} blocked`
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
                  className: "cantir-icon-btn",
                  title: "Refresh live governance state",
                  onClick: () => store.refresh(),
                },
                "↻"
              ),
              isDrawer
                ? h(
                    "button",
                    {
                      type: "button",
                      className: "cantir-icon-btn",
                      title: "Close Governance Dock",
                      onClick: () => store.setDrawerOpen(false),
                    },
                    "✕"
                  )
                : null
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
                h("span", null, `Cantir API offline (${snap.bootError || "start proxy on 127.0.0.1:8765"}).`),
                h("button", { type: "button", className: "cantir-btn", onClick: () => store.hydrate() }, "Retry")
              )
            : null,
          h(
            "div",
            { className: "cantir-dock-tabs", role: "tablist" },
            tabs.map((t) =>
              h(
                "button",
                {
                  key: t.id,
                  type: "button",
                  role: "tab",
                  "aria-selected": snap.activeTab === t.id,
                  className: `cantir-dock-tab${snap.activeTab === t.id ? " is-active" : ""}`,
                  onClick: () => store.setActiveTab(t.id),
                },
                t.label
              )
            )
          ),
          h(
            "div",
            { className: "cantir-dock-scroll" },
            snap.bootStatus === "loading" && !snap.workspace
              ? h("div", { className: "cantir-empty" }, "Hydrating Cantir Cross-BU Governance state…")
              : snap.activeTab === "sources"
              ? h(SourcesAndCleansingTab, { snap, store })
              : snap.activeTab === "bridge"
              ? h(BridgeAndSignOffTab, { snap, store })
              : h(RedTeamAndAuditTab, { snap, store })
          )
        );

        return h(CantirSafeBoundary, null, content);
      };
    }

    function CantirGovernanceTabTitle() {
      return h(
        "span",
        { className: "cantir-row-gap" },
        h(CantirMark, { size: 14 }),
        h("span", null, "Cantir Governance")
      );
    }

    // -------------------------------------------------------------------------
    // 5. Document Title Guard, Inline SVG Favicon & Feedback Link Suppression
    // -------------------------------------------------------------------------

    function installWhiteLabelDocumentGuards() {
      if (typeof document === "undefined") return () => {};

      // Suppress residual DeepSeek Feishu feedback config without breaking settings-account URL schema validation
      try {
        if (globalThis.__DSH_CONTACT_CONFIG__ && typeof globalThis.__DSH_CONTACT_CONFIG__ === "object") {
          delete globalThis.__DSH_CONTACT_CONFIG__.contactFormUrl;
          delete globalThis.__DSH_CONTACT_CONFIG__.contactSource;
        }
      } catch (_e) {
        // ignore read-only global
      }

      // Inject exact inline data-URI Cantir SVG favicon
      const faviconHref = `data:image/svg+xml,${encodeURIComponent(FAVICON_SVG)}`;
      const existingIcons = document.querySelectorAll('link[rel~="icon"]');
      existingIcons.forEach((node) => node.remove());
      const link = document.createElement("link");
      link.rel = "icon";
      link.type = "image/svg+xml";
      link.href = faviconHref;
      link.setAttribute("data-cantir-favicon", "true");
      document.head.appendChild(link);

      // Rewrite document.title whenever ui-layout's DocumentTitle sets "DeepSeek Harness"
      const normalizeTitle = () => {
        const current = document.title || "";
        if (!current || current === "DeepSeek Harness") {
          if (document.title !== BRAND_TITLE) document.title = BRAND_TITLE;
          return;
        }
        if (current.includes("DeepSeek Harness")) {
          const next = current.replace(/DeepSeek Harness/g, "Cantir");
          if (document.title !== next) document.title = next;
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
    // Cordis Client Entrypoint
    // -------------------------------------------------------------------------

    const inject = ["slots"];

    function apply(ctx) {
      const store = createCantirStore();

      ctx.effect(() => installWhiteLabelDocumentGuards(), "cantir-ui: document branding");
      ctx.effect(() => {
        store.hydrate();
        return () => store.dispose();
      }, "cantir-ui: governance store");

      // Branding slots (priority -10 shadows built-in priority 0 cleanly whether ui-brand-official is disabled or enabled)
      ctx.slots.inject("sidebar.brand.mark", () =>
        ctx.slots.register({ name: "sidebar.brand.mark", priority: -10 }, CantirMark)
      );
      ctx.slots.inject("sidebar.brand.name", () =>
        ctx.slots.register({ name: "sidebar.brand.name", priority: -10 }, CantirWordmark)
      );
      ctx.slots.inject("conversation.hero.brand.mark", () =>
        ctx.slots.register({ name: "conversation.hero.brand.mark", priority: -10 }, CantirHeroMark)
      );

      // Custom Cantir Hero wrapper + 4 clickable Starter Prompt Cards
      const HeroFrame = createCantirHeroFrame(store);
      ctx.slots.inject("conversation.hero.frame", () =>
        ctx.slots.register({ name: "conversation.hero.frame", id: "cantir-hero-frame", priority: -10 }, HeroFrame)
      );

      // Cross-BU OS-Isolation Switcher Strip in conversation header
      const HeaderStrip = createCantirHeaderStrip(store);
      ctx.slots.inject("conversation.header.leading", () =>
        ctx.slots.register({ name: "conversation.header.leading", priority: -10 }, HeaderStrip)
      );

      // Toggleable overlay drawer fallback for Cantir Cross-BU Governance Dock
      const DrawerPanel = createGovernancePanel(store, true);
      ctx.slots.inject("shell.overlay", () =>
        ctx.slots.register({ name: "shell.overlay", id: "cantir-governance-drawer" }, DrawerPanel)
      );

      // Optional Cordis service hooks: conversation send + native Right DockKit tab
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
        const EmbeddedPanel = createGovernancePanel(store, false);
        const disposeTabDef = scope.sidebarRightTabs.register({
          id: GOV_TAB_ID,
          kind: GOV_TAB_KIND,
          priority: "builtin",
          title: () => "Cantir Governance",
          guide: [
            {
              id: "open-cantir-governance",
              title: () => "Cantir Cross-BU Governance",
              description: () => "Zone 1 Cleansing, DE Revenue Bridge, Dual-BU Sign-Off & Live PEP Red-Team",
            },
          ],
        });
        const disposeBody = ctx.slots.inject("sidebar.right.pane.tab", () =>
          ctx.slots.register({ name: "sidebar.right.pane.tab", key: GOV_TAB_ID }, EmbeddedPanel)
        );
        const disposeTitle = ctx.slots.inject("sidebar.right.pane.tab.title", () =>
          ctx.slots.register({ name: "sidebar.right.pane.tab.title", key: GOV_TAB_ID }, CantirGovernanceTabTitle)
        );
        scope.effect(() => () => {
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
/* Accessible light + dark theme accent tokens */
:root {
  --cantir-cyan: #0891b2;
  --cantir-green: #059669;
  --cantir-amber: #d97706;
  --cantir-red: #dc2626;
  --cantir-indigo: #4f46e5;
}
[data-ds-dark-theme] {
  --cantir-cyan: #22d3ee;
  --cantir-green: #10b981;
  --cantir-amber: #f59e0b;
  --cantir-red: #f87171;
  --cantir-indigo: #818cf8;
}

/* Suppress residual DeepSeek / Feishu external feedback links */
a[href*="feishu.cn"], a[href*="deepseek.com/feedback"] { display: none !important; }

/* Brand Mark & Wordmark */
.cantir-mark { display: inline-flex; align-items: center; justify-content: center; color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-wordmark { display: inline-flex; align-items: baseline; gap: 6px; font-weight: 700; letter-spacing: -0.02em; color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-wordmark-main { font-size: 16px; }
.cantir-wordmark-sub { font-size: 10px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.06em; color: var(--cantir-cyan); padding: 1px 5px; border-radius: 999px; border: 1px solid rgba(34,211,238,0.4); background: rgba(34,211,238,0.1); }
.cantir-error-fallback { padding: 6px 10px; font-size: 12px; color: var(--cantir-red); background: rgba(239,68,68,0.12); border: 1px solid rgba(239,68,68,0.35); border-radius: 6px; }

/* Header Cross-BU OS-Isolation Switcher Strip */
.cantir-header-strip { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 2px 0; max-width: 100%; }
.cantir-bu-switcher { display: inline-flex; align-items: center; gap: 3px; padding: 3px; border-radius: 10px; background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.12)); border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.22)); }
.cantir-bu-pill { display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border: none; border-radius: 7px; background: transparent; color: var(--dsw-alias-label-secondary, #64748b); font-size: 12px; font-weight: 500; cursor: pointer; transition: background 120ms, color 120ms; white-space: nowrap; }
.cantir-bu-pill:hover { color: var(--dsw-alias-label-primary, #0f172a); background: var(--dsw-alias-interactive-bg-hover, rgba(148,163,184,0.14)); }
.cantir-bu-pill.is-active { background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); font-weight: 600; box-shadow: 0 1px 3px rgba(0,0,0,0.16); }
.cantir-bu-dot { width: 7px; height: 7px; border-radius: 999px; flex: none; }
.cantir-meta-pill { display: inline-flex; align-items: center; gap: 5px; padding: 3px 8px; border-radius: 999px; font-size: 11px; font-family: var(--ds-font-family-code, ui-monospace, monospace); border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.28)); color: var(--dsw-alias-label-secondary, #64748b); white-space: nowrap; }
.cantir-lockdown-pill { color: var(--cantir-green); border-color: rgba(16,185,129,0.35); background: rgba(16,185,129,0.08); }
.cantir-shield-dot { width: 6px; height: 6px; border-radius: 999px; background: var(--cantir-green); }
.cantir-action-btn { display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: 8px; border: 1px solid rgba(34,211,238,0.5); background: rgba(34,211,238,0.12); color: var(--dsw-alias-label-primary, #0f172a); font-size: 12px; font-weight: 600; cursor: pointer; white-space: nowrap; }
.cantir-action-btn:hover { background: rgba(34,211,238,0.22); }
.cantir-action-btn:disabled { opacity: 0.55; cursor: not-allowed; }
.cantir-action-seed { border-color: rgba(245,158,11,0.5); background: rgba(245,158,11,0.14); }
.cantir-sse-dot { width: 7px; height: 7px; border-radius: 999px; background: #94a3b8; }
.cantir-sse-dot.is-live { background: #22d3ee; box-shadow: 0 0 6px rgba(34,211,238,0.7); }
.cantir-sse-dot.is-connecting { background: #f59e0b; }
.cantir-count-badge { padding: 0 6px; border-radius: 999px; background: #22d3ee; color: #0f172a; font-size: 11px; font-weight: 700; }

/* Hero Frame & 4 Clickable Starter Prompt Cards */
.cantir-hero-pass { display: contents; }
.cantir-hero-layer { position: relative; display: flex; flex-direction: column; width: 100%; height: 100%; min-height: 0; overflow-y: auto; }
.cantir-hero-backdrop { position: absolute; inset: 0; z-index: 0; pointer-events: none; background: radial-gradient(circle at 50% 18%, rgba(34,211,238,0.09), transparent 56%); }
.cantir-starters-wrap { position: relative; z-index: 2; width: 100%; max-width: 780px; margin: 0 auto 24px; padding: 0 20px; box-sizing: border-box; flex: none; }
.cantir-starters-meta { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 10px; font-size: 12px; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-starters-eyebrow { font-weight: 600; color: var(--cantir-cyan); }
.cantir-starters-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
@media (max-width: 680px) { .cantir-starters-grid { grid-template-columns: 1fr; } }
.cantir-starter-card { display: flex; flex-direction: column; gap: 6px; padding: 11px 13px; border-radius: 12px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.28)); background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.06)); cursor: pointer; transition: border-color 140ms, transform 140ms, background 140ms; text-align: left; }
.cantir-starter-card:hover { border-color: var(--cantir-cyan); transform: translateY(-1px); background: var(--dsw-alias-bg-layer-2, rgba(34,211,238,0.08)); }
.cantir-starter-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.cantir-starter-title { font-size: 13px; font-weight: 600; color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-starter-badge { font-size: 10px; font-family: var(--ds-font-family-code, ui-monospace, monospace); padding: 1px 6px; border-radius: 999px; color: var(--cantir-cyan); background: rgba(34,211,238,0.12); border: 1px solid rgba(34,211,238,0.35); }
.cantir-starter-text { margin: 0; font-size: 12px; line-height: 1.48; color: var(--dsw-alias-label-secondary, #64748b); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.cantir-starter-foot { display: flex; justify-content: space-between; align-items: center; margin-top: 2px; font-size: 11px; }
.cantir-starter-cta { color: var(--cantir-cyan); font-weight: 600; }
.cantir-starter-fill-btn { padding: 2px 7px; border-radius: 6px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.3)); background: transparent; color: var(--dsw-alias-label-secondary, #64748b); font-size: 11px; cursor: pointer; }
.cantir-starter-fill-btn:hover { color: var(--dsw-alias-label-primary, #0f172a); border-color: var(--cantir-cyan); }

/* Governance Dock (DockKit Tab & Overlay Drawer) */
.cantir-dock { display: flex; flex-direction: column; background: var(--dsw-alias-bg-base, #ffffff); color: var(--dsw-alias-label-primary, #0f172a); font-size: 12px; line-height: 1.45; overflow: hidden; }
.cantir-dock-embedded { width: 100%; height: 100%; min-height: 0; }
.cantir-dock-drawer { position: fixed; top: 52px; right: 12px; bottom: 12px; width: min(470px, calc(100vw - 24px)); z-index: 60; border-radius: 14px; border: 1px solid var(--dsw-alias-border-l3, rgba(148,163,184,0.28)); box-shadow: 0 20px 48px rgba(0,0,0,0.32); pointer-events: auto; }
.cantir-dock-header { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 10px 14px; border-bottom: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.2)); flex: none; }
.cantir-dock-title { font-size: 13px; font-weight: 700; }
.cantir-dock-sub { font-size: 11px; color: var(--dsw-alias-label-secondary, #64748b); font-family: var(--ds-font-family-code, ui-monospace, monospace); }
.cantir-dock-tabs { display: grid; grid-template-columns: repeat(3, 1fr); gap: 4px; padding: 8px 12px; border-bottom: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.18)); flex: none; }
.cantir-dock-tab { padding: 6px 6px; border: 1px solid transparent; border-radius: 8px; background: transparent; color: var(--dsw-alias-label-secondary, #64748b); font-size: 11px; font-weight: 600; cursor: pointer; text-align: center; }
.cantir-dock-tab.is-active { background: rgba(34,211,238,0.14); border-color: rgba(34,211,238,0.45); color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-dock-scroll { flex: 1; min-height: 0; overflow-y: auto; padding: 12px; }
.cantir-tab-body { display: flex; flex-direction: column; gap: 10px; }

/* Cards, Badges, Tables, Buttons */
.cantir-card { display: flex; flex-direction: column; gap: 8px; padding: 10px 12px; border-radius: 10px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.22)); background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.06)); }
.cantir-card-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
.cantir-summary-bar { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 10px; border: 1px solid rgba(34,211,238,0.35); background: rgba(34,211,238,0.08); }
.cantir-summary-title { font-size: 13px; font-weight: 700; }
.cantir-row-gap { display: inline-flex; align-items: center; gap: 6px; }
.cantir-muted { color: var(--dsw-alias-label-secondary, #64748b); font-size: 11px; }
.cantir-mono { font-family: var(--ds-font-family-code, ui-monospace, monospace); font-size: 11px; }
.cantir-num { font-variant-numeric: tabular-nums; text-align: right; }
.cantir-empty { padding: 12px; text-align: center; color: var(--dsw-alias-label-secondary, #64748b); font-size: 12px; }
.cantir-icon-btn { width: 26px; height: 26px; border-radius: 7px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.28)); background: transparent; color: var(--dsw-alias-label-primary, #0f172a); cursor: pointer; font-size: 13px; }
.cantir-btn { padding: 6px 10px; border-radius: 8px; border: 1px solid var(--dsw-alias-border-l3, rgba(148,163,184,0.32)); background: var(--dsw-alias-bg-layer-2, rgba(148,163,184,0.12)); color: var(--dsw-alias-label-primary, #0f172a); font-size: 11px; font-weight: 600; cursor: pointer; }
.cantir-btn:hover:not(:disabled) { border-color: var(--cantir-cyan); }
.cantir-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.cantir-btn-primary { background: #0891b2; border-color: #06b6d4; color: #ffffff; }
.cantir-btn-primary:hover:not(:disabled) { background: #0e7490; }
.cantir-btn-fin { border-color: rgba(245,158,11,0.55); background: rgba(245,158,11,0.14); }
.cantir-btn-ecom { border-color: rgba(34,211,238,0.55); background: rgba(34,211,238,0.14); }
.cantir-btn.is-signed { border-color: rgba(16,185,129,0.45); background: rgba(16,185,129,0.12); color: var(--cantir-green); }
.cantir-banner { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 7px 12px; font-size: 11px; border-bottom: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.2)); flex: none; }
.cantir-banner.is-ok { background: rgba(16,185,129,0.14); color: var(--cantir-green); }
.cantir-banner.is-info { background: rgba(34,211,238,0.14); color: var(--cantir-cyan); }
.cantir-banner.is-warn { background: rgba(245,158,11,0.14); color: var(--cantir-amber); }
.cantir-banner.is-error { background: rgba(239,68,68,0.14); color: var(--cantir-red); }
.cantir-banner-x { border: none; background: transparent; color: inherit; cursor: pointer; font-size: 14px; }
.cantir-tag { padding: 1px 6px; border-radius: 999px; font-size: 10px; font-weight: 700; font-family: var(--ds-font-family-code, ui-monospace, monospace); }
.cantir-tag.is-pass { background: rgba(16,185,129,0.14); color: var(--cantir-green); border: 1px solid rgba(16,185,129,0.35); }
.cantir-tag.is-info { background: rgba(34,211,238,0.14); color: var(--cantir-cyan); border: 1px solid rgba(34,211,238,0.35); }
.cantir-tag.is-warn { background: rgba(245,158,11,0.14); color: var(--cantir-amber); border: 1px solid rgba(245,158,11,0.35); }
.cantir-tag.is-deny { background: rgba(239,68,68,0.14); color: var(--cantir-red); border: 1px solid rgba(239,68,68,0.35); }
.cantir-tag.is-muted { background: rgba(148,163,184,0.14); color: var(--dsw-alias-label-secondary, #64748b); }

/* Sources & Cleansing */
.cantir-source-list { display: flex; flex-direction: column; gap: 6px; }
.cantir-source-row { display: flex; flex-direction: column; gap: 4px; padding: 6px 8px; border-radius: 7px; border: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.16)); }
.cantir-source-top { display: flex; align-items: center; gap: 6px; justify-content: space-between; }
.cantir-source-name { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex: 1; }
.cantir-engine-tag { padding: 0 5px; border-radius: 4px; font-size: 10px; background: rgba(129,140,248,0.14); color: var(--cantir-indigo); }
.cantir-source-pills { display: flex; flex-wrap: wrap; gap: 4px; }
.cantir-tier-pill, .cantir-access-pill { font-size: 9.5px; font-family: var(--ds-font-family-code, ui-monospace, monospace); padding: 1px 5px; border-radius: 4px; border: 1px solid rgba(148,163,184,0.28); }
.cantir-tier-pill.is-private_never_cross, .cantir-access-pill.is-denied { color: var(--cantir-red); border-color: rgba(239,68,68,0.35); background: rgba(239,68,68,0.09); }
.cantir-tier-pill.is-elevation_gated, .cantir-access-pill.is-gated { color: var(--cantir-amber); border-color: rgba(245,158,11,0.35); background: rgba(245,158,11,0.09); }
.cantir-tier-pill.is-boundary_aggregate, .cantir-access-pill.is-aggregate_only { color: var(--cantir-cyan); border-color: rgba(34,211,238,0.35); background: rgba(34,211,238,0.09); }
.cantir-tier-pill.is-shared_contract, .cantir-access-pill.is-allowed_raw { color: var(--cantir-green); border-color: rgba(16,185,129,0.35); background: rgba(16,185,129,0.09); }
.cantir-kv-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 6px; font-size: 11px; }
.cantir-kv-grid > div { display: flex; flex-direction: column; gap: 2px; }
.cantir-deltas { display: flex; flex-direction: column; gap: 3px; padding: 6px 8px; border-radius: 6px; background: var(--dsw-alias-bg-base, rgba(148,163,184,0.08)); }
.cantir-delta-row { display: flex; justify-content: space-between; gap: 6px; font-size: 11px; }
.cantir-compiled-note { font-size: 11px; color: var(--cantir-green); font-weight: 500; }

/* DE Bridge & Dual-BU Sign-Off */
.cantir-bridge-steps { display: flex; align-items: center; gap: 6px; }
.cantir-bridge-box { flex: 1; display: flex; flex-direction: column; gap: 2px; padding: 8px; border-radius: 8px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.24)); background: var(--dsw-alias-bg-base, rgba(148,163,184,0.06)); }
.cantir-bridge-box.is-cyan { border-color: rgba(34,211,238,0.55); }
.cantir-bridge-box.is-amber { border-color: rgba(245,158,11,0.55); }
.cantir-big-num { font-size: 15px; font-variant-numeric: tabular-nums; }
.cantir-sub-delta { font-size: 10px; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-sub-delta.is-neg, .is-neg { color: var(--cantir-red); font-weight: 600; }
.is-pos { color: var(--cantir-green); font-weight: 600; }
.cantir-arrow { color: var(--dsw-alias-label-secondary, #64748b); font-weight: 700; }
.cantir-pill-row { display: flex; flex-wrap: wrap; gap: 4px; }
.cantir-mini-pill { font-size: 10px; padding: 2px 6px; border-radius: 999px; background: rgba(148,163,184,0.14); color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-table { width: 100%; border-collapse: collapse; font-size: 11px; }
.cantir-table th, .cantir-table td { padding: 5px 4px; border-bottom: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.16)); text-align: left; }
.cantir-table th { color: var(--dsw-alias-label-secondary, #64748b); font-weight: 600; }
.cantir-section-stack { display: flex; flex-direction: column; gap: 8px; }
.cantir-subhead { font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; color: var(--dsw-alias-label-secondary, #64748b); }
.cantir-ticket-card.is-sealed { border-color: rgba(16,185,129,0.5); }
.cantir-formula { margin: 0; font-size: 11px; font-family: var(--ds-font-family-code, ui-monospace, monospace); padding: 6px 8px; border-radius: 6px; background: var(--dsw-alias-bg-base, rgba(148,163,184,0.08)); overflow-wrap: anywhere; }
.cantir-hash-row { display: flex; justify-content: space-between; align-items: center; font-size: 11px; }
.cantir-sign-actions { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
.cantir-receipt-mini { display: flex; flex-direction: column; gap: 2px; padding-top: 4px; border-top: 1px dashed var(--dsw-alias-border-l2, rgba(148,163,184,0.22)); color: var(--cantir-green); }
.cantir-contract-row { display: flex; justify-content: space-between; align-items: center; padding: 4px 0; border-bottom: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.16)); }

/* Red-Team & Audit */
.cantir-probe-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 6px; }
.cantir-probe-btn { padding: 7px 8px; border-radius: 8px; border: 1px solid rgba(239,68,68,0.4); background: rgba(239,68,68,0.08); color: var(--dsw-alias-label-primary, #0f172a); font-size: 11px; font-weight: 600; cursor: pointer; text-align: left; }
.cantir-probe-btn:hover:not(:disabled) { background: rgba(239,68,68,0.16); border-color: var(--cantir-red); }
.cantir-probe-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.cantir-probe-result { padding: 8px 10px; border-radius: 8px; display: flex; flex-direction: column; gap: 4px; }
.cantir-probe-result.is-blocked { background: rgba(16,185,129,0.12); border: 1px solid rgba(16,185,129,0.4); }
.cantir-probe-result.is-alert { background: rgba(239,68,68,0.16); border: 1px solid rgba(239,68,68,0.5); }
.cantir-filter-row { display: inline-flex; gap: 4px; }
.cantir-filter-chip { padding: 2px 7px; border-radius: 999px; border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.28)); background: transparent; color: var(--dsw-alias-label-secondary, #64748b); font-size: 10px; font-weight: 600; cursor: pointer; }
.cantir-filter-chip.is-active { background: rgba(34,211,238,0.16); border-color: var(--cantir-cyan); color: var(--dsw-alias-label-primary, #0f172a); }
.cantir-receipt-list { display: flex; flex-direction: column; gap: 6px; max-height: 360px; overflow-y: auto; }
.cantir-receipt-item { padding: 7px 8px; border-radius: 7px; border-left: 3px solid transparent; background: var(--dsw-alias-bg-base, rgba(148,163,184,0.08)); display: flex; flex-direction: column; gap: 3px; }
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
