"""Empirical boot & contract verification for `plugins/cantir-ui/` inside `dsh --profile web`."""

from __future__ import annotations

import http.cookiejar
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import unittest
import urllib.request

from deepseek_harness_runtime import bundled_runtime_path

REPO_ROOT = Path(__file__).resolve().parents[1]
PLUGIN_DIR = REPO_ROOT / "plugins" / "cantir-ui"


class TestCantirUiPlugin(unittest.TestCase):
    """Verify `plugins/cantir-ui/` manifest, syntax, 6-step Chinese Studio contract, and live `dsh --profile web` boot."""

    def test_manifest_and_js_syntax(self) -> None:
        pkg_path = PLUGIN_DIR / "package.json"
        index_path = PLUGIN_DIR / "index.js"
        client_path = PLUGIN_DIR / "client.js"
        self.assertTrue(pkg_path.is_file(), "plugins/cantir-ui/package.json missing")
        self.assertTrue(index_path.is_file(), "plugins/cantir-ui/index.js missing")
        self.assertTrue(client_path.is_file(), "plugins/cantir-ui/client.js missing")

        pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
        self.assertEqual(pkg["name"], "cantir-ui")
        self.assertEqual(pkg["exports"]["./client"], "./client.js")
        self.assertEqual(pkg["exports"]["./package.json"], "./package.json")
        self.assertEqual(pkg["dsh"]["client"]["platform"], "web")
        inject_list = pkg["dsh"]["client"]["inject"]
        self.assertIn("@deepseek-ai/dsh-client-ui-renderer", inject_list)
        self.assertIn("@deepseek-ai/dsh-client-ui-conversation", inject_list)
        self.assertIn("@deepseek-ai/dsh-client-ui-sidebar-right", inject_list)

        # Verify valid JS syntax using Node if present on PATH
        node_bin = shutil.which("node")
        if node_bin:
            for js_file in (index_path, client_path):
                res = subprocess.run(
                    [node_bin, "--check", str(js_file)],
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
                self.assertEqual(
                    res.returncode,
                    0,
                    f"node --check failed for {js_file.name}: {res.stderr}",
                )

    def test_cantir_whitelabel_chinese_6step_and_security_contracts(self) -> None:
        client_src = (PLUGIN_DIR / "client.js").read_text(encoding="utf-8")

        # Exact Scheme A Twin-L SVG geometry + #22D3EE contract line + Chinese branding
        for token in (
            'id: "cantir-ui"',
            "0 0 60 32",
            "M0 8H8V24H44V32H0Z",
            "M16 0H60V24H52V8H16Z",
            "#22D3EE",
            "Cantir — 跨部门企业知识库工作台",
            "企业知识库工作台",
        ):
            self.assertIn(token, client_src, f"Missing branding token: {token}")

        # Required Cordis UI slots
        for slot in (
            "sidebar.brand.mark",
            "sidebar.brand.name",
            "conversation.hero.brand.mark",
            "conversation.hero.frame",
            "conversation.header.leading",
            "sidebar.right.pane.tab",
            "sidebar.right.pane.tab.title",
            "shell.overlay",
        ):
            self.assertIn(slot, client_src, f"Missing slot hook: {slot}")

        # Debounced BU navigation lock, session persistence & OS-isolated routes
        for nav_marker in (
            "switchingBu",
            "buNavigationLocked",
            "cantir_dock_open",
            "cantir_active_step",
            "切换中…",
            "/bu/finance/",
            "/bu/ecommerce/",
            "/bu/federation/",
            "跨部门总控",
            "财务部",
            "电商部",
        ):
            self.assertIn(nav_marker, client_src, f"Missing navigation/debounce marker: {nav_marker}")

        # Security Lockdown & Red-Team markers MUST stay intact
        for sec_marker in (
            "local-simulated-bu-actor",
            "Lockdown Active · session-log OFF · 0 coding tools",
            "安全沙箱已锁",
            "安全与审计",
            "finance_read_ecom_pii",
            "finance_read_sku_cost",
            "ecom_read_finance_pnl",
            "forged_hmac_token",
            "k_anonymity_small_bucket",
            "财务越权读电商手机号",
            "财务越权读SKU底价",
            "电商越权读财务总账",
            "伪造签名令牌",
            "k-匿名小样本拦截",
        ):
            self.assertIn(sec_marker, client_src, f"Missing security marker: {sec_marker}")

        # Chinese access tier translations & 4 Starter Prompt Cards
        for ui_marker in (
            "绝密不跨境",
            "审批脱敏可见",
            "仅聚合可见",
            "共享口径",
            "① 查看原库脏数据",
            "② 物理清洗与字段设计",
            "③ 跨部门口径对账",
            "④ 越权隔离安全测试",
        ):
            self.assertIn(ui_marker, client_src, f"Missing Chinese UI marker: {ui_marker}")

        # 6-Step Visual Flowchart & Pipeline Contract Markers
        for flow_marker in (
            "知识库流程",
            "接入与上传",
            "原库预览",
            "清洗重处理",
            "JSON设计",
            "业务确认",
            "终审入库",
            "权限网关已拦截（403）",
            "自动检测并执行只读清洗",
            "清洗前 vs 清洗后样本对比",
            "财务部口径确认",
            "电商部业务确认",
            "高权限终审 · 正式合入知识库",
            "已正式入库 · 企业知识库 v1.0 生效",
            "已生效企业知识库",
            "/api/cantir/bootstrap?auto_seed=true",
            "/uploads",
            "/connections",
            "/preview?actor_bu=",
            "/kb/pipeline",
            "/kb/schema-draft",
            "/kb/push-review",
            "/kb/business-confirm",
            "/kb/final-approve",
            "kb_source_uploaded",
            "kb_connection_added",
            "kb_schema_updated",
            "kb_review_pushed",
            "kb_business_confirmed",
            "kb_entry_published",
            "policy_audit_receipt",
            "silver_views_compiled",
        ):
            self.assertIn(flow_marker, client_src, f"Missing 6-step KB flow marker: {flow_marker}")

        # Visual layout & exact 11 seeded table Chinese label regressions (#74)
        for layout_marker in (
            "cantir-split-open",
            "padding-left: 48px",
            "clamp(460px, 46vw, 560px)",
            "clamp(448px, 45vw, 548px)",
            "← 切回对话",
            "dim_channel_campaign_map_dirty",
            "ecom_ad_creatives_bids",
            "ecom_sku_supplier_cost",
            "ods_ad_spend_daily_raw",
            "ods_ch_order_events_raw",
            "ods_erp_returns_clawbacks_raw",
            "ods_wms_logistics_cost_raw",
            "fin_accrued_mktg_ledger",
            "fin_company_pnl",
            "fin_fixed_cost_payroll",
            "fin_recognized_rev_gl",
        ):
            self.assertIn(layout_marker, client_src, f"Missing visual/table regression marker: {layout_marker}")

    def test_interactive_kb_upgrades_and_fluid_embed_contracts(self) -> None:
        client_src = (PLUGIN_DIR / "client.js").read_text(encoding="utf-8")

        # 1. Default Super-Admin Mode & 1-click isolation toggle + quick confirm
        for super_marker in (
            "cantir_super_admin",
            "superAdminMode",
            "actor_role=",
            "super_admin",
            "bu_analyst",
            "👑 超管权限",
            "🔒 隔离校验",
            "👑 超管一键双边代签（演示快捷）",
            "/kb/super-admin-quick-confirm",
            "👑 超管终审权限已默认开启",
            "陈明（企业超管）",
        ):
            self.assertIn(super_marker, client_src, f"Missing Super-Admin marker: {super_marker}")

        # 2. Always-Visible Existing KB Library View + clone-draft
        for kb_marker in (
            "kb_library",
            "📚 现有知识库",
            "🗺 构建流程",
            "查看现有知识库",
            "/kb/entries",
            "/clone-draft",
            "💬 让 AI 解读/问数",
            "✏️ 基于此库迭代新版本",
        ):
            self.assertIn(kb_marker, client_src, f"Missing KB Library marker: {kb_marker}")

        # 3. Visual Multi-Table Drag-and-Drop Board & Step 4 Draggable Field Designer
        for dnd_marker in (
            "draggable: true",
            "onDragStart",
            "onDragOver",
            "onDrop",
            "可用数据表池",
            "已选入知识库画布",
            "/kb/canvas-tables",
            "从已选源表快速添加字段",
            "✨ AI 推荐关联与字段",
            "💬 让 AI 诊断此表",
            "💬 AI 解读清洗变化",
            "✨ AI 帮我优化字段与口径",
            "💬 AI 生成口径对账说明",
        ):
            self.assertIn(dnd_marker, client_src, f"Missing drag-and-drop / AI CTA marker: {dnd_marker}")

        # 4. Bidirectional Chat <-> Studio SSE Auto-Sync
        for sync_marker in (
            "kb_tables_updated",
            "kb_ui_focus",
            "aiAutoSync",
            "🔗 AI联动:开",
            "✨ AI 正在查看",
            "sendPromptToChat",
            "submitPromptToChat",
            "已与右侧联动",
        ):
            self.assertIn(sync_marker, client_src, f"Missing bidirectional sync marker: {sync_marker}")

        # 5. Fluid Shell Embed Modes (`window.name`) + strict same-origin `postMessage` + Preview Notice dismiss
        for embed_marker in (
            "cantir-embed-chat:",
            "cantir-embed-studio",
            "cantir-dock-fullbleed",
            "ev.origin !== window.location.origin",
            "cantir:chat_ready",
            "cantir:prompt_ack",
            "cantir:studio_state",
            "cantir:send_prompt",
            "cantir:sync_context",
            "cantir:set_active_bu",
            "cantir:set_dock_mode",
            "cantir:set_super_admin",
            "cantir:set_ai_auto_sync",
            "Preview Notice",
            "Continue",
        ):
            self.assertIn(embed_marker, client_src, f"Missing fluid embed-mode marker: {embed_marker}")

    def test_node_vm_hydration_and_bidirectional_sync_smoke(self) -> None:
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary not available on PATH for VM hydration smoke check")

        client_path = (PLUGIN_DIR / "client.js").resolve()
        smoke_script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

const clientCode = fs.readFileSync(process.argv[1], "utf8");

function createMockEnv({ windowName = "", pathname = "/bu/federation/" } = {}) {
  const origin = "http://127.0.0.1:8788";
  const fetchCalls = [];
  const parentMessages = [];
  const windowListeners = new Map();
  const bodyClasses = new Set();
  const esInstances = [];
  let previewNoticeClicked = false;
  let sendBtnClicked = false;

  const mockSendBtn = {
    disabled: false,
    closest: () => null,
    click: () => { sendBtnClicked = true; },
  };
  const mockTextarea = {
    tagName: "TEXTAREA",
    value: "",
    focused: false,
    events: [],
    focus() { this.focused = true; },
    closest: (sel) => (sel === "form" ? { querySelector: () => mockSendBtn } : null),
    dispatchEvent(ev) { this.events.push(ev.type); return true; },
  };
  const mockPreviewContinueBtn = {
    textContent: "Continue",
    click() { previewNoticeClicked = true; },
  };
  const mockPreviewDialog = {
    textContent: "Preview Notice: experimental build",
    querySelectorAll: (sel) => (sel === "button" ? [mockPreviewContinueBtn] : []),
  };

  const sessionMap = new Map();
  const sessionStorage = {
    getItem: (k) => (sessionMap.has(k) ? sessionMap.get(k) : null),
    setItem: (k, v) => sessionMap.set(k, String(v)),
  };

  class MockEventSource {
    constructor(url) {
      this.url = url;
      this.listeners = new Map();
      this.closed = false;
      esInstances.push(this);
    }
    addEventListener(type, fn) {
      if (!this.listeners.has(type)) this.listeners.set(type, []);
      this.listeners.get(type).push(fn);
    }
    emitEvent(type, dataObj) {
      const ev = { type, data: JSON.stringify(dataObj) };
      for (const fn of this.listeners.get(type) || []) fn(ev);
    }
    close() { this.closed = true; }
  }

  class MockMutationObserver {
    constructor(cb) { this.cb = cb; }
    observe() {}
    disconnect() {}
  }

  class MockEvent {
    constructor(type, init) { this.type = type; Object.assign(this, init || {}); }
  }

  const sha64 = "a".repeat(64);
  const sampleSources = [
    { table_name: "ods_ch_order_events_raw", bu_id: "ecom_bu", access_tier: "PRIVATE_NEVER_CROSS", row_count: 320000 },
    { table_name: "fin_recognized_rev_gl", bu_id: "fin_bu", access_tier: "BOUNDARY_AGGREGATE", row_count: 24000 },
    { table_name: "fin_accrued_mktg_ledger", bu_id: "fin_bu", access_tier: "BOUNDARY_AGGREGATE", row_count: 18000 },
    { table_name: "ods_erp_returns_clawbacks_raw", bu_id: "ecom_bu", access_tier: "SHARED_CONTRACT", row_count: 42000 },
  ];
  const sampleEntries = [
    {
      entry_id: "kbe_baseline_channel_sku",
      version: "v1.0.0",
      entity_name_zh: "《青岚轻户外 · 渠道与商品主数据标准库》",
      summary_zh: "统一全渠道编码、活动归属与商品主数据标准",
      source_tables: ["dim_channel_campaign_map_dirty", "ods_ch_order_events_raw"],
      fields: [{ key: "channel_id", label_zh: "渠道编码", json_type: "string", access_tier: "SHARED_CONTRACT", selected: true }],
      schema_sha256: sha64,
      approver_name: "陈明（企业超管）",
      published_at: "2026-10-01T10:00:00Z",
      status: "active",
    },
    {
      entry_id: "kbe_baseline_rev_recognition",
      version: "v1.0.0",
      entity_name_zh: "《青岚轻户外 · 财务收入确认与退货口径规范》",
      summary_zh: "明确 GMV -> 有效成交 -> 财务净确收三数对账规则",
      source_tables: ["fin_recognized_rev_gl", "ods_erp_returns_clawbacks_raw", "ods_ch_order_events_raw"],
      fields: [{ key: "fiscal_month", label_zh: "财务月份", json_type: "string", access_tier: "SHARED_CONTRACT", selected: true }],
      schema_sha256: sha64,
      approver_name: "陈明（企业超管）",
      published_at: "2026-10-01T10:05:00Z",
      status: "active",
    },
  ];
  const sampleDraft = {
    draft_id: "draft_1",
    workspace_id: "ws_demo",
    version: 1,
    schema_sha256: sha64,
    status: "in_review",
    entity_name_zh: "青岚轻户外·跨部门月度经营对账知识条目",
    fields: [
      { key: "fiscal_month", label_zh: "财务月份", json_type: "string", access_tier: "SHARED_CONTRACT", selected: true },
      { key: "fin_net_revenue_wan", label_zh: "财务净确收", json_type: "number", access_tier: "BOUNDARY_AGGREGATE", selected: true },
    ],
    compiled_json_schema: { type: "object", properties: {} },
  };

  async function mockFetch(url, opts) {
    const method = (opts && opts.method) || "GET";
    const body = opts && opts.body ? JSON.parse(opts.body) : null;
    fetchCalls.push({ url, method, body });

    const okJson = (obj, status = 200) => ({
      ok: status >= 200 && status < 300,
      status,
      text: async () => JSON.stringify(obj),
    });

    if (url.startsWith("/api/cantir/bootstrap")) {
      return okJson({ workspace_id: "ws_demo" });
    }
    if (url === "/api/workspaces/ws_demo") {
      return okJson({ workspace_id: "ws_demo", seeded: true, total_rows: 505600, business_units: [] });
    }
    if (url.startsWith("/api/workspaces/ws_demo/sources?")) {
      return okJson({ workspace_id: "ws_demo", sources: sampleSources });
    }
    if (url.includes("/preview?")) {
      if (url.includes("actor_role=bu_analyst") && url.includes("ods_ch_order_events_raw")) {
        return okJson({
          code: "policy_denied",
          message_zh: "跨部门 403 拦截",
          receipt_id: "rcpt_403",
          requested_tier: "PRIVATE_NEVER_CROSS",
          owner_bu: "ecom_bu",
          table_name: "ods_ch_order_events_raw",
        }, 403);
      }
      return okJson({
        workspace_id: "ws_demo",
        table_name: "ods_ch_order_events_raw",
        stage: "raw",
        access_tier: "PRIVATE_NEVER_CROSS",
        total_rows: 320000,
        columns: [{ name: "order_id", dtype: "VARCHAR" }, { name: "user_phone", dtype: "VARCHAR" }],
        rows: [{ order_id: "O-1", user_phone: "[绝密列 · 超管脱敏展示]" }],
        dirty_highlights: [{ row_index: 0, column: "order_id", badge_zh: "分单位", detail_zh: "金额为分" }],
        receipt_id: "rcpt_super_1",
      });
    }
    if (url === "/api/workspaces/ws_demo/kb/pipeline") {
      return okJson({
        workspace_id: "ws_demo",
        steps: [],
        uploads: [],
        connections: [],
        schema_draft: sampleDraft,
        business_review: { pushed: true, pushed_sha256: sha64, fin_confirmed: false, ecom_confirmed: false, confirmations: [] },
        final_approval: { unlocked: false, approved: false },
        kb_entries: sampleEntries,
        selected_tables: ["ods_ch_order_events_raw", "fin_recognized_rev_gl", "fin_accrued_mktg_ledger", "ods_erp_returns_clawbacks_raw"],
      });
    }
    if (url === "/api/workspaces/ws_demo/kb/entries") {
      return okJson({ workspace_id: "ws_demo", entries: sampleEntries });
    }
    if (url === "/api/workspaces/ws_demo/kb/canvas-tables" && method === "PUT") {
      return okJson({ workspace_id: "ws_demo", tables: body.tables, updated_at: "2026-10-01T12:00:00Z" });
    }
    if (url.includes("/clone-draft") && method === "POST") {
      return okJson({ schema_draft: { ...sampleDraft, version: 2, status: "draft" } });
    }
    if (url === "/api/workspaces/ws_demo/kb/super-admin-quick-confirm" && method === "POST") {
      return okJson({ final_approval_unlocked: true });
    }
    return okJson({ connections: [], plans: [], missions: [], contracts: [], receipts: [], total_count: 0, denied_count: 0 });
  }

  const document = {
    title: "DeepSeek Harness",
    head: { appendChild: (n) => n },
    body: {
      classList: {
        toggle: (cls, force) => {
          if (force) bodyClasses.add(cls);
          else bodyClasses.delete(cls);
        },
        has: (cls) => bodyClasses.has(cls),
      },
    },
    createElement: (tag) => ({ tagName: tag.toUpperCase(), setAttribute() {}, parentNode: { removeChild() {} } }),
    querySelectorAll: (sel) => {
      if (sel === '[role="dialog"]') return [mockPreviewDialog];
      return [];
    },
    querySelector: (sel) => {
      if (sel === "[data-composer-input]") return mockTextarea;
      if (sel === "title") return { textContent: "DeepSeek Harness" };
      return null;
    },
  };

  const windowObj = {
    name: windowName,
    location: { pathname, origin, href: origin + pathname },
    parent: windowName ? { postMessage: (msg, targetOrigin) => parentMessages.push({ msg, targetOrigin }) } : null,
    addEventListener: (type, fn) => {
      if (!windowListeners.has(type)) windowListeners.set(type, []);
      windowListeners.get(type).push(fn);
    },
    removeEventListener: (type, fn) => {
      const list = windowListeners.get(type) || [];
      windowListeners.set(type, list.filter((x) => x !== fn));
    },
    dispatchMessage(originVal, dataVal) {
      for (const fn of windowListeners.get("message") || []) {
        fn({ origin: originVal, data: dataVal });
      }
    },
    __ModuleLoader__: {
      loaded: null,
      load(def) { this.loaded = def; },
    },
  };
  if (!windowName) windowObj.parent = windowObj;

  // Lightweight React mock capable of executing functional components for render smoke checks
  const mockReact = {
    Fragment: Symbol("Fragment"),
    Component: class Component { constructor(p) { this.props = p; this.state = {}; } },
    createElement(type, props, ...children) {
      return { type, props: { ...(props || {}), children } };
    },
    useState: (init) => [typeof init === "function" ? init() : init, () => {}],
    useEffect: () => {},
    useRef: (init) => ({ current: init }),
    useSyncExternalStore: (_sub, getSnap) => getSnap(),
  };

  function renderTree(node, depth = 0) {
    if (node == null || typeof node === "boolean" || typeof node === "string" || typeof node === "number") return node;
    if (Array.isArray(node)) return node.map((c) => renderTree(c, depth + 1));
    if (depth > 25) return node;
    if (typeof node.type === "function") {
      if (node.type.prototype && node.type.prototype.render) {
        const inst = new node.type(node.props);
        return renderTree(inst.render(), depth + 1);
      }
      return renderTree(node.type(node.props), depth + 1);
    }
    if (node.props && node.props.children) {
      return { ...node, renderedChildren: renderTree(node.props.children, depth + 1) };
    }
    return node;
  }

  const sandbox = {
    window: windowObj,
    globalThis: windowObj,
    document,
    sessionStorage,
    fetch: mockFetch,
    EventSource: MockEventSource,
    MutationObserver: MockMutationObserver,
    Event: MockEvent,
    InputEvent: MockEvent,
    KeyboardEvent: MockEvent,
    requestAnimationFrame: (fn) => 1,
    cancelAnimationFrame: () => {},
    setTimeout: (fn, delay) => { if ((delay || 0) <= 100) fn(); return 1; },
    clearTimeout: () => {},
    console,
  };
  vm.createContext(sandbox);
  vm.runInContext(clientCode, sandbox, { filename: "client.js" });

  const def = windowObj.__ModuleLoader__.loaded;
  assert(def && def.id === "cantir-ui", "Module did not register cantir-ui");
  const modExports = def.factory((id) => {
    assert.strictEqual(id, "react");
    return mockReact;
  });

  const registeredSlots = new Map();
  const effectCleanups = [];
  const ctx = {
    effect(fn) {
      const cleanup = fn();
      if (typeof cleanup === "function") effectCleanups.push(cleanup);
    },
    slots: {
      inject(_name, fn) { return fn(); },
      register(meta, comp) {
        registeredSlots.set(meta.name, comp);
        return () => {};
      },
    },
    inject() {},
  };

  const store = modExports.apply(ctx);
  return {
    store,
    registeredSlots,
    fetchCalls,
    parentMessages,
    bodyClasses,
    esInstances,
    windowObj,
    document,
    mockTextarea,
    renderTree,
    getPreviewNoticeClicked: () => previewNoticeClicked,
    getSendBtnClicked: () => sendBtnClicked,
    cleanup: () => effectCleanups.forEach((fn) => fn()),
  };
}

(async () => {
  // 1. Standalone mode: Super-Admin default, KB library, Canvas Drag-and-Drop, Clone, Quick Confirm, SSE Sync, Render
  const s1 = createMockEnv({ windowName: "", pathname: "/bu/federation/" });
  await s1.store.hydrate();
  let snap = s1.store.getSnapshot();
  assert.strictEqual(snap.embedMode, "standalone");
  assert.strictEqual(snap.superAdminMode, true, "superAdminMode must default ON");
  assert.strictEqual(snap.kbEntries.length, 2, "Must hydrate 2 baseline Enterprise KBs");
  assert.strictEqual(snap.selectedTables.length, 4, "Must hydrate 4 initial selected canvas tables");
  assert(s1.fetchCalls.some((c) => c.url.includes("/sources?actor_bu=federation_mediator&actor_role=super_admin")));
  assert.strictEqual(s1.getPreviewNoticeClicked(), true, "Preview Notice dialog must be auto-dismissed");

  // Toggle Super-Admin OFF -> triggers bu_analyst preview -> 403 shield
  s1.store.toggleSuperAdminMode(false);
  await new Promise((r) => setImmediate(r));
  snap = s1.store.getSnapshot();
  assert.strictEqual(snap.superAdminMode, false);
  assert(s1.fetchCalls.some((c) => c.url.includes("actor_role=bu_analyst")));
  assert(snap.previewDenied && snap.previewDenied.status === 403, "403 shield must trigger when superAdminMode is OFF");

  // Drag-and-drop canvas tables persistence
  await s1.store.updateCanvasTables(["fin_recognized_rev_gl", "ods_ch_order_events_raw"], "user_drag");
  const putCall = s1.fetchCalls.find((c) => c.url === "/api/workspaces/ws_demo/kb/canvas-tables" && c.method === "PUT");
  assert(putCall && putCall.body.source === "user_drag" && putCall.body.tables[0] === "fin_recognized_rev_gl");

  // Clone KB entry to Step 4 draft
  await s1.store.cloneEntryToDraft("kbe_baseline_rev_recognition");
  assert(s1.fetchCalls.some((c) => c.url.includes("/kb/entries/kbe_baseline_rev_recognition/clone-draft")));
  assert.strictEqual(s1.store.getSnapshot().activeStep, 4);

  // Super-Admin quick dual confirm
  s1.store.toggleSuperAdminMode(true);
  await s1.store.superAdminQuickConfirm(1, "a".repeat(64), "陈明（企业超管）", "ok", false);
  const qcCall = s1.fetchCalls.find((c) => c.url === "/api/workspaces/ws_demo/kb/super-admin-quick-confirm");
  assert(qcCall && qcCall.body.version === 1 && qcCall.body.approver_name === "陈明（企业超管）");

  // SSE kb_ui_focus -> switches to kb_library & highlights entry, then Step 2 & highlights table
  assert(s1.esInstances.length >= 1, "EventSource must connect in standalone mode");
  s1.esInstances[0].emitEvent("kb_ui_focus", {
    seq: 101,
    payload: {
      view: "kb_library",
      step: null,
      highlight_table: null,
      highlight_entry_id: "kbe_baseline_channel_sku",
      message_zh: "AI 已展开现有企业知识库",
    },
  });
  snap = s1.store.getSnapshot();
  assert.strictEqual(snap.dockMode, "kb_library");
  assert.strictEqual(snap.aiHighlightEntryId, "kbe_baseline_channel_sku");
  assert(snap.aiFocusBanner && snap.aiFocusBanner.messageZh.includes("AI 已展开"));

  s1.esInstances[0].emitEvent("kb_ui_focus", {
    seq: 102,
    payload: {
      view: "studio",
      step: 2,
      highlight_table: "ods_ch_order_events_raw",
      message_zh: "AI 正在查看电商订单流水原表",
    },
  });
  snap = s1.store.getSnapshot();
  assert.strictEqual(snap.dockMode, "studio");
  assert.strictEqual(snap.activeStep, 2);
  assert.strictEqual(snap.aiHighlightTable, "ods_ch_order_events_raw");

  // SSE kb_tables_updated
  s1.esInstances[0].emitEvent("kb_tables_updated", {
    seq: 103,
    payload: { tables: ["ods_ch_order_events_raw", "fin_company_pnl"] },
  });
  assert.deepStrictEqual(Array.from(s1.store.getSnapshot().selectedTables), ["ods_ch_order_events_raw", "fin_company_pnl"]);

  // Right Studio -> Center Chat DOM dispatch
  const sentOk = await s1.store.sendPromptToChat("诊断订单表脏数据", { autoSubmit: true });
  assert.strictEqual(sentOk, true);
  assert.strictEqual(s1.mockTextarea.value, "诊断订单表脏数据");
  assert.strictEqual(s1.getSendBtnClicked(), true);

  // Render smoke check across ALL views & ALL 6 steps
  const HeaderComp = s1.registeredSlots.get("conversation.header.leading");
  const HeroComp = s1.registeredSlots.get("conversation.hero.frame");
  const DockComp = s1.registeredSlots.get("shell.overlay");
  s1.renderTree({ type: HeaderComp, props: {} });
  s1.renderTree({ type: HeroComp, props: { hero: true, children: [] } });
  s1.store.setDockMode("kb_library");
  s1.renderTree({ type: DockComp, props: {} });
  s1.store.setDockMode("security");
  s1.renderTree({ type: DockComp, props: {} });
  for (let step = 1; step <= 6; step++) {
    s1.store.setActiveStep(step);
    s1.renderTree({ type: DockComp, props: {} });
  }
  s1.cleanup();

  // 2. Embed Studio mode (`window.name = "cantir-embed-studio"`)
  const s2 = createMockEnv({ windowName: "cantir-embed-studio", pathname: "/bu/federation/" });
  await s2.store.hydrate();
  assert.strictEqual(s2.store.getSnapshot().embedMode, "studio");
  assert.strictEqual(s2.bodyClasses.has("cantir-split-open"), false);
  assert.strictEqual(s2.bodyClasses.has("cantir-embed-studio"), true);
  assert(s2.parentMessages.some((m) => m.msg.type === "cantir:studio_state" && m.targetOrigin === "http://127.0.0.1:8788"));
  assert.strictEqual(s2.registeredSlots.get("conversation.header.leading")(), null, "Header must be hidden in embed-studio");

  // Cross-origin message MUST be rejected
  s2.windowObj.dispatchMessage("https://evil.example", { type: "cantir:set_dock_mode", mode: "security" });
  assert.notStrictEqual(s2.store.getSnapshot().dockMode, "security", "Cross-origin postMessage must be ignored");

  // Same-origin commands from Shell -> Studio
  s2.windowObj.dispatchMessage("http://127.0.0.1:8788", { type: "cantir:set_super_admin", enabled: false });
  assert.strictEqual(s2.store.getSnapshot().superAdminMode, false);
  s2.windowObj.dispatchMessage("http://127.0.0.1:8788", { type: "cantir:set_active_bu", buId: "fin_bu", slug: "finance", labelZh: "财务部" });
  assert.strictEqual(s2.store.getSnapshot().activeBu.buId, "fin_bu");
  assert.strictEqual(s2.store.getSnapshot().previewBu, "fin_bu");
  s2.windowObj.dispatchMessage("http://127.0.0.1:8788", { type: "cantir:set_dock_mode", mode: "kb_library" });
  assert.strictEqual(s2.store.getSnapshot().dockMode, "kb_library");
  s2.windowObj.dispatchMessage("http://127.0.0.1:8788", { type: "cantir:set_ai_auto_sync", enabled: false });
  assert.strictEqual(s2.store.getSnapshot().aiAutoSync, false);

  // submitPromptToChat in embed-studio forwards to parent Shell
  await s2.store.submitPromptToChat("请解读知识库", { autoSubmit: true });
  assert(
    s2.parentMessages.some(
      (m) => m.msg.type === "cantir:send_prompt" && m.msg.prompt === "请解读知识库" && m.msg.autoSubmit === true
    ),
    "embed-studio must forward cantir:send_prompt to parent"
  );
  s2.cleanup();

  // 3. Embed Chat mode (`window.name = "cantir-embed-chat:finance"`)
  const s3 = createMockEnv({ windowName: "cantir-embed-chat:finance", pathname: "/bu/finance/" });
  await s3.store.hydrate();
  assert.strictEqual(s3.store.getSnapshot().embedMode, "chat");
  assert.strictEqual(s3.store.getSnapshot().activeBu.buId, "fin_bu");
  assert.strictEqual(s3.bodyClasses.has("cantir-split-open"), false);
  assert.strictEqual(s3.bodyClasses.has("cantir-embed-chat"), true);
  assert.strictEqual(s3.esInstances.length, 0, "embed-chat should not open redundant SSE stream");
  assert(
    s3.parentMessages.some((m) => m.msg.type === "cantir:chat_ready" && m.msg.buSlug === "finance" && m.msg.buId === "fin_bu"),
    "embed-chat must emit cantir:chat_ready"
  );
  assert.strictEqual(s3.registeredSlots.get("conversation.header.leading")(), null, "Header must be hidden in embed-chat");
  assert.strictEqual(s3.registeredSlots.get("shell.overlay")(), null, "Dock must be hidden in embed-chat");

  // Reject cross-origin send_prompt
  s3.windowObj.dispatchMessage("https://evil.example", { type: "cantir:send_prompt", prompt: "evil", autoSubmit: true });
  assert.strictEqual(s3.mockTextarea.value, "");

  // Accept same-origin sync_context & send_prompt -> emits prompt_ack
  s3.windowObj.dispatchMessage("http://127.0.0.1:8788", {
    type: "cantir:sync_context",
    superAdminMode: true,
    selectedTablesCount: 5,
    kbCount: 3,
    activeStep: 2,
    activeBuLabelZh: "财务部",
  });
  assert.strictEqual(s3.store.getSnapshot().syncedContext.kbCount, 3);

  s3.windowObj.dispatchMessage("http://127.0.0.1:8788", {
    type: "cantir:send_prompt",
    prompt: "财务对账说明",
    autoSubmit: true,
  });
  await new Promise((r) => setImmediate(r));
  assert.strictEqual(s3.mockTextarea.value, "财务对账说明");
  assert(
    s3.parentMessages.some((m) => m.msg.type === "cantir:prompt_ack" && m.msg.ok === true && m.msg.bu === "fin_bu"),
    "embed-chat must post cantir:prompt_ack back to parent"
  );
  s3.cleanup();

  console.log("CANTIR_VM_HYDRATION_SMOKE_PASS");
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""
        res = subprocess.run(
            [node_bin, "-e", smoke_script, str(client_path)],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(
            res.returncode,
            0,
            f"Node VM hydration smoke failed:\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}",
        )
        self.assertIn("CANTIR_VM_HYDRATION_SMOKE_PASS", res.stdout)

    def test_live_dsh_profile_web_boots_cantir_ui_plugin(self) -> None:
        dsh_bin = Path(bundled_runtime_path()).resolve()
        self.assertTrue(dsh_bin.is_file(), f"Bundled dsh binary not found at {dsh_bin}")

        plugin_entry = (PLUGIN_DIR / "index.js").resolve()
        expected_client_js = (PLUGIN_DIR / "client.js").read_text(encoding="utf-8")

        with tempfile.TemporaryDirectory(prefix="cantir_ui_plugin_test_") as td:
            tmp = Path(td)
            dsh_home = tmp / "dsh_home"
            home_dir = tmp / "home"
            dsh_home.mkdir()
            home_dir.mkdir()

            patch_file = tmp / "cantir_plugin_patch.yml"
            patch_file.write_text(
                "- id: ui-brand-official\n"
                "  disabled: true\n"
                "- id: session-log-deepseek\n"
                "  disabled: true\n"
                "- id: otel\n"
                "  disabled: true\n"
                "- id: session-telemetry-otel\n"
                "  disabled: true\n"
                "- id: desktop-product-telemetry\n"
                "  disabled: true\n"
                "- id: product-analytics\n"
                "  disabled: true\n"
                "- insert:\n"
                "    - id: cantir-ui\n"
                f"      name: {plugin_entry}\n",
                encoding="utf-8",
            )

            env = os.environ.copy()
            env["DSH_HOME"] = str(dsh_home)
            env["HOME"] = str(home_dir)

            proc = subprocess.Popen(
                [
                    str(dsh_bin),
                    "--profile",
                    "web",
                    "--patch",
                    str(patch_file),
                    "--no-open",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "0",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                env=env,
                cwd=str(home_dir),
            )

            boot_lines: list[str] = []
            auth_url: str | None = None
            try:
                deadline = time.time() + 20.0
                assert proc.stdout is not None
                while time.time() < deadline:
                    line = proc.stdout.readline()
                    if not line:
                        break
                    boot_lines.append(line.rstrip())
                    m = re.search(r"(http://127\.0\.0\.1:\d+/\?token=[^\s]+)", line)
                    if m:
                        auth_url = m.group(1)
                        break

                self.assertIsNotNone(
                    auth_url,
                    f"dsh --profile web failed to emit auth URL. Output: {boot_lines}",
                )
                for line in boot_lines:
                    low = line.lower()
                    self.assertNotIn("error", low, f"Plugin boot error line: {line}")
                    self.assertNotIn("failed", low, f"Plugin boot failure line: {line}")

                assert auth_url is not None
                cj = http.cookiejar.CookieJar()
                opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
                html_resp = opener.open(auth_url, timeout=10)
                self.assertEqual(html_resp.status, 200)
                html = html_resp.read().decode("utf-8", errors="replace")

                m_boot = re.search(
                    r'globalThis\["__DSH_BOOT__"\]\s*=\s*(\{.*?\});?</script>',
                    html,
                    re.S,
                )
                self.assertIsNotNone(m_boot, "__DSH_BOOT__ payload missing from index.html")
                assert m_boot is not None
                boot_data = json.loads(m_boot.group(1))
                entries = boot_data.get("entries", [])
                by_id = {e["id"]: e for e in entries}

                self.assertIn("cantir-ui", by_id, "cantir-ui missing from __DSH_BOOT__")
                self.assertNotIn(
                    "@deepseek-ai/dsh-client-ui-brand-official",
                    by_id,
                    "ui-brand-official should be disabled when Cantir white-label is active",
                )

                cantir_entry = by_id["cantir-ui"]
                self.assertIn("cantir-ui/client.js", cantir_entry["url"])

                base_url = auth_url.split("/?")[0]
                client_resp = opener.open(f"{base_url}/{cantir_entry['url']}", timeout=10)
                self.assertEqual(client_resp.status, 200)
                served_js = client_resp.read().decode("utf-8")
                self.assertTrue(
                    served_js.startswith(expected_client_js),
                    "Served client.js does not match on-disk plugins/cantir-ui/client.js",
                )
            finally:
                if proc.stdout is not None:
                    proc.stdout.close()
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
