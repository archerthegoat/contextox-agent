"""Empirical boot & contract verification for 100% Native Direction B `plugins/cantir-ui/` inside `dsh --profile web`."""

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
    """Verify 100% native Direction B `plugins/cantir-ui/` manifest, syntax, contracts, VM smoke, and live `dsh --profile web` boot."""

    def test_zero_outer_shell_manifest_and_js_syntax(self) -> None:
        pkg_path = PLUGIN_DIR / "package.json"
        index_path = PLUGIN_DIR / "index.js"
        client_path = PLUGIN_DIR / "client.js"
        self.assertTrue(pkg_path.is_file(), "plugins/cantir-ui/package.json missing")
        self.assertTrue(index_path.is_file(), "plugins/cantir-ui/index.js missing")
        self.assertTrue(client_path.is_file(), "plugins/cantir-ui/client.js missing")

        # Strict zero outer shell / zero iframe artifacts invariant
        for forbidden_file in ("shell.html", "shell.js", "workbench.js"):
            self.assertFalse(
                (PLUGIN_DIR / forbidden_file).exists(),
                f"Legacy outer-shell artifact must not exist: plugins/cantir-ui/{forbidden_file}",
            )

        client_src = client_path.read_text(encoding="utf-8")
        for forbidden_ref in (
            "<iframe",
            'createElement("iframe"',
            "postMessage",
            "dangerouslySetInnerHTML",
            "innerHTML",
            "eval(",
            "new Function",
            "cantir-embed-chat:",
            "cantir-embed-studio",
            "/workbench/",
        ):
            self.assertNotIn(
                forbidden_ref,
                client_src,
                f"Native Cordis plugin must not contain unsafe DOM or legacy shell reference: {forbidden_ref}",
            )

        # Clean business language invariant: zero low-level process/jargon strings
        for forbidden_jargon in (
            "切视角(0ms)",
            "进进程",
            "PID",
            "切入该部门对话",
            "OS 子进程",
            "dsh --profile web",
        ):
            self.assertNotIn(
                forbidden_jargon,
                client_src,
                f"Primary UI must remain clean business Chinese (found forbidden jargon: {forbidden_jargon})",
            )

        pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
        self.assertEqual(pkg["name"], "cantir-ui")
        self.assertEqual(pkg["exports"]["./client"], "./client.js")
        self.assertEqual(pkg["exports"]["./package.json"], "./package.json")
        self.assertEqual(pkg["dsh"]["client"]["platform"], "web")
        inject_list = pkg["dsh"]["client"]["inject"]
        for required_dep in (
            "@deepseek-ai/dsh-client-ui-renderer",
            "@deepseek-ai/dsh-client-ui-slots",
            "@deepseek-ai/dsh-client-ui-layout",
            "@deepseek-ai/dsh-client-ui-sidebar",
            "@deepseek-ai/dsh-client-ui-conversation",
            "@deepseek-ai/dsh-client-ui-sidebar-right",
        ):
            self.assertIn(required_dep, inject_list, f"Missing required dsh client inject: {required_dep}")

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

    def test_direction_b_native_cordis_contracts_and_security_invariants(self) -> None:
        client_src = (PLUGIN_DIR / "client.js").read_text(encoding="utf-8")

        # 1. Exact Scheme A Twin-L SVG geometry + #22D3EE contract line + Chinese branding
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

        # 2. Direction B Native Cordis slots, ONLY 2 sidebar panel keys, sidecar split/fullscreen, bugfix guards
        for slot_marker in (
            "sidebar.brand.mark",
            "sidebar.brand.name",
            "conversation.hero.brand.mark",
            "conversation.hero.frame",
            "conversation.header.leading",
            "sidebar.panellist",
            "sidebar.panellist.trailing",
            "sidebar.workspaces",
            "sidebar.footer.action",
            "shell.overlay",
            "cantir-kb",
            "cantir-org",
            "cantir-sidecar-open",
            "cantir-sidecar-fullscreen",
            "cantir-sidecar-resizer",
            "⛶ 全屏",
            "◫ 分屏",
            "✕ 收起",
            "+ 新建专题对话",
            "切换模拟身份",
            "管理部门与权限 →",
            "sseOpenedAt",
            "isHistoricalReplayFocus",
            "defaultPreviewTableForBu",
            "top: 12px; right: 16px",
            "var(--dsw-alias-bg-base",
            "var(--dsw-alias-bg-subtle",
            "var(--dsw-alias-border-l1",
            "var(--dsw-alias-label-primary",
            "var(--dsw-alias-label-secondary",
            "padding: 2px 4px 2px 44px",
            "Preview Notice",
            "Continue",
        ):
            self.assertIn(slot_marker, client_src, f"Missing Direction B slot/UX marker: {slot_marker}")

        for retired_panel in ("cantir-builder", "cantir-security"):
            self.assertNotIn(
                retired_panel,
                client_src,
                f"Direction B sidebar must only have 2 entries (found retired panel id: {retired_panel})",
            )

        # 3. Security Lockdown, Red-Team & 4-Tier PEP markers MUST stay strictly intact
        for sec_marker in (
            "local-simulated-bu-actor",
            "Lockdown Active · session-log OFF · 0 coding tools",
            "安全沙箱已锁",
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
            "绝密不跨境",
            "审批脱敏可见",
            "仅聚合可见",
            "共享口径",
            "权限网关已拦截（403）",
            "🔒 绝密不可提权",
            "验证 403 拦截",
        ):
            self.assertIn(sec_marker, client_src, f"Missing security/PEP marker: {sec_marker}")

        # 4. Exact 11 seeded Chinese table labels & 4 Chinese Starter Prompt Cards
        for tbl_or_prompt in (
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
            "① 查看原库脏数据",
            "② 物理清洗与字段设计",
            "③ 跨部门口径对账",
            "④ 越权隔离安全测试",
        ):
            self.assertIn(tbl_or_prompt, client_src, f"Missing 11-table / starter prompt marker: {tbl_or_prompt}")

        # 5. KB v2 Redesign (Department Libraries x 2 Lifecycles x 3 Views + BM25 + Obsidian Graph + Multimodal Upload)
        for kb_marker in (
            "📚 上线知识库",
            "📥 导入与治理",
            "🌐 跨部门共享库",
            "💼 财务部知识库",
            "🛒 电商部知识库",
            "/kb/catalog",
            "/kb/search",
            "sqlite_fts5_bm25",
            "/kb/graph",
            "include_fields=",
            "expand_node_id=",
            "/kb/assets",
            "📊 目录与内容",
            "🕸 关联图谱",
            "🔀 上下游血缘",
            "📊 数据模型",
            "📖 业务词典",
            "🗂 文档与多模态",
            "历史版本",
            "元数据 JSON 与合规存证",
            "展开字段层",
            "双击展开字段",
            "💬 问 AI 此节点",
            "💬 让左侧 AI 分析此资产",
            "✨ AI 分析当前视图",
            "+ 新建自定义视图",
            "/view-data",
            "/views",
            "/clone-draft",
            "✏️ 迭代新版本",
            "data:image/svg+xml",
            ".csv,.xlsx,.json,.md,.txt,.pdf,.png,.jpg,.jpeg,.webp,.svg",
            "+ 发布为业务词典/文档",
            "① 选表与预览",
            "② 清洗与元数据草案",
            "③ 口径核对与入库",
            "✨ 让左侧 AI 诊断脏数据并起草方案",
            "✨ AI 优化字段",
            "draggable: true",
            "onDragStart",
            "onDragOver",
            "onDrop",
            "/kb/canvas-tables",
            "¥3,200万",
            "¥2,640万",
            "¥2,190万",
            "¥1,000万",
            "¥1,140万",
            "财务部口径确认",
            "电商部业务确认",
            "👑 超管一键双边代签（演示快捷）",
            "/kb/super-admin-quick-confirm",
            "/kb/final-approve",
            "合规存证详情",
        ):
            self.assertIn(kb_marker, client_src, f"Missing KB v2 marker: {kb_marker}")

        # 6. Org & Permissions 3 clean tabs & SSE events
        for org_sync_marker in (
            "/org/overview",
            "/org/departments",
            "/org/personas",
            "/org/grants",
            "部门与成员",
            "4 级权限矩阵",
            "安全审计与越权演练",
            "+ 新建业务部门",
            "+ 新增成员",
            "以此身份体验",
            "+ 签发临时脱敏授权",
            "撤销授权",
            "kb_catalog_updated",
            "kb_ui_focus",
            "kb_tables_updated",
            "org_updated",
            "kb_views_updated",
            "policy_audit_receipt",
            "silver_views_compiled",
        ):
            self.assertIn(org_sync_marker, client_src, f"Missing Org/SSE marker: {org_sync_marker}")

    def test_node_vm_direction_b_sidecar_bm25_graph_workspaces_and_bugfixes_smoke(self) -> None:
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary not available on PATH for VM smoke check")

        client_path = (PLUGIN_DIR / "client.js").resolve()
        smoke_script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

const clientCode = fs.readFileSync(process.argv[1], "utf8");

function createMockEnv({ pathname = "/bu/federation/" } = {}) {
  const origin = "http://127.0.0.1:8788";
  const fetchCalls = [];
  const navigatedTo = [];
  const windowListeners = new Map();
  const esInstances = [];
  let previewNoticeClicked = false;
  let sendBtnClicked = false;
  let startSessionCalls = 0;
  let openedSessions = [];

  const mockSendBtn = { disabled: false, closest: () => null, click: () => { sendBtnClicked = true; } };
  const mockTextarea = {
    tagName: "TEXTAREA",
    value: "",
    focused: false,
    events: [],
    focus() { this.focused = true; },
    closest: (sel) => (sel === "form" ? { querySelector: () => mockSendBtn } : null),
    dispatchEvent(ev) { this.events.push(ev.type); return true; },
  };
  const mockPreviewContinueBtn = { textContent: "Continue", click() { previewNoticeClicked = true; } };
  const mockPreviewDialog = {
    textContent: "Preview Notice: experimental build",
    querySelectorAll: (sel) => (sel === "button" ? [mockPreviewContinueBtn] : []),
  };

  const sessionMap = new Map([["cantir_pending_panel", "cantir-builder"]]);
  const sessionStorage = {
    getItem: (k) => (sessionMap.has(k) ? sessionMap.get(k) : null),
    setItem: (k, v) => sessionMap.set(k, String(v)),
    removeItem: (k) => sessionMap.delete(k),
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

  class MockResizeObserver {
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
    { table_name: "ecom_sku_supplier_cost", bu_id: "ecom_bu", access_tier: "ELEVATION_GATED", row_count: 1500 },
    { table_name: "fin_recognized_rev_gl", bu_id: "fin_bu", access_tier: "BOUNDARY_AGGREGATE", row_count: 24000 },
    { table_name: "fin_accrued_mktg_ledger", bu_id: "fin_bu", access_tier: "BOUNDARY_AGGREGATE", row_count: 18000 },
    { table_name: "dim_channel_campaign_map_dirty", bu_id: "ecom_bu", access_tier: "SHARED_CONTRACT", row_count: 420 },
  ];
  const sampleEntries = [
    {
      entry_id: "kbe_baseline_channel_sku",
      version: "v1.0.0",
      title_zh: "《青岚轻户外 · 渠道与商品主数据标准库》",
      entity_name_zh: "《青岚轻户外 · 渠道与商品主数据标准库》",
      summary_zh: "统一全渠道编码、活动归属与商品主数据标准",
      source_tables: ["dim_channel_campaign_map_dirty", "ods_ch_order_events_raw"],
      fields: [
        { key: "channel_id", label_zh: "渠道编码", json_type: "string", access_tier: "SHARED_CONTRACT", selected: true, source_mapping: "dim_channel_campaign_map_dirty.channel_id", formula_zh: "统一标准码" },
        { key: "gmv_paid_wan", label_zh: "支付GMV", json_type: "number", access_tier: "BOUNDARY_AGGREGATE", selected: true, source_mapping: "ods_ch_order_events_raw.pay_amount_fen", formula_zh: "SUM/100/10000" },
      ],
      schema_sha256: sha64,
      approved_by: "陈明（企业超管）",
      approver_name: "陈明（企业超管）",
      audit_receipt_id: "aud_base_1",
      business_confirmers: [],
      compiled_json_schema: { type: "object", properties: { channel_id: { type: "string" } } },
      status: "active",
    },
    {
      entry_id: "kbe_baseline_rev_recognition",
      version: "v1.0.0",
      title_zh: "《青岚轻户外 · 财务收入确认与退货口径规范》",
      entity_name_zh: "《青岚轻户外 · 财务收入确认与退货口径规范》",
      summary_zh: "明确 GMV -> 有效成交 -> 财务净确收三数对账规则",
      source_tables: ["fin_recognized_rev_gl", "ods_erp_returns_clawbacks_raw", "ods_ch_order_events_raw"],
      fields: [{ key: "fiscal_month", label_zh: "财务月份", json_type: "string", access_tier: "SHARED_CONTRACT", selected: true }],
      schema_sha256: sha64,
      approved_by: "陈明（企业超管）",
      approver_name: "陈明（企业超管）",
      audit_receipt_id: "aud_base_2",
      business_confirmers: [],
      compiled_json_schema: { type: "object", properties: {} },
      status: "active",
    },
  ];
  const archivedEntries = [
    { ...sampleEntries[0], entry_id: "kbe_old_v09", version: "v0.9.0", status: "archived" },
  ];
  let glossaryAssets = [
    {
      asset_id: "kba_glossary_vip_v5_v6",
      library_scope: "ecom_bu",
      asset_kind: "glossary",
      lifecycle: "active_kb",
      title_zh: "青岚会员 VIP 分级定义（V5 / V6 高价值客群口径）",
      summary_zh: "V5 资深露营家与 V6 黑金装备官分级标准",
      content_md: "# VIP 分级\n\n| 等级 | 门槛 | 权益 |\n| --- | --- | --- |\n| **V5** | ≥ ¥5,000 | 92 折专属券 |\n| **V6** | ≥ ¥15,000 | T+30 退货豁免 |",
      mime_type: "text/markdown",
      media_svg: "",
      access_tier: "SHARED_CONTRACT",
      owner_bu: "ecom_bu",
      bound_tables: ["ods_ch_order_events_raw"],
      bound_fields: ["sku_key", "channel_id", "gmv_paid_wan"],
      keywords: ["V5", "V6", "VIP"],
      metadata_json: { asset_kind: "glossary", version: "v1.0.0" },
      version: "v1.0.0",
    },
  ];
  const docAssets = [
    {
      asset_id: "kba_multimodal_channel_arch",
      library_scope: "shared",
      asset_kind: "doc_multimodal",
      lifecycle: "active_kb",
      title_zh: "青岚多渠道履约与数据流转架构示意图.svg",
      summary_zh: "全渠道履约架构图",
      content_md: "展示抖音/天猫/小红书到财务总账的只读流转。",
      mime_type: "image/svg+xml",
      media_svg: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 80"><rect width="200" height="80" fill="#0f172a"/></svg>',
      access_tier: "SHARED_CONTRACT",
      owner_bu: "federation_mediator",
      bound_tables: ["ods_ch_order_events_raw", "fin_recognized_rev_gl"],
      bound_fields: ["channel_id"],
      keywords: ["架构图"],
      metadata_json: { asset_kind: "doc_multimodal", mime_type: "image/svg+xml" },
      version: "v1.0.0",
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
  let savedCustomViews = [];
  let activeGrants = [];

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
      return okJson({ workspace_id: "ws_demo", enterprise_name: "Qinglan Outdoor (青岚轻户外)", total_rows: 505600 });
    }
    if (url === "/api/workspaces/ws_demo") {
      return okJson({ workspace_id: "ws_demo", enterprise_name: "Qinglan Outdoor (青岚轻户外)", seeded: true, total_rows: 505600, business_units: [] });
    }
    if (url.startsWith("/api/workspaces/ws_demo/sources?")) {
      return okJson({ workspace_id: "ws_demo", sources: sampleSources });
    }
    if (url.startsWith("/api/workspaces/ws_demo/kb/catalog")) {
      const isFinScope = url.includes("library_scope=fin_bu");
      return okJson({
        workspace_id: "ws_demo",
        actor_bu: url.includes("actor_bu=fin_bu") ? "fin_bu" : "federation_mediator",
        actor_role: url.includes("actor_role=bu_analyst") ? "bu_analyst" : "super_admin",
        library_scope: isFinScope ? "fin_bu" : "all",
        library_counts: { all: sampleEntries.length + glossaryAssets.length + docAssets.length, shared: 3, fin_bu: 1, ecom_bu: 1 },
        active_models: isFinScope ? [] : sampleEntries,
        archived_models: isFinScope ? [] : archivedEntries,
        glossary_assets: isFinScope ? [{
          asset_id: "kba_glossary_mktg_accrual", library_scope: "fin_bu", asset_kind: "glossary", lifecycle: "active_kb",
          title_zh: "财务全口径营销费补计口径", summary_zh: "财务部专属口径", content_md: "- 补计 ¥140万",
          mime_type: "text/markdown", media_svg: "", access_tier: "BOUNDARY_AGGREGATE", owner_bu: "fin_bu",
          bound_tables: ["fin_accrued_mktg_ledger"], bound_fields: ["accrued_mktg_wan"], keywords: ["营销"],
          metadata_json: { asset_kind: "glossary" }, version: "v1.0.0",
        }] : glossaryAssets,
        doc_multimodal_assets: isFinScope ? [] : docAssets,
        inbox_uploads: [],
        inbox_tables: sampleSources,
      });
    }
    if (url.startsWith("/api/workspaces/ws_demo/kb/search")) {
      return okJson({
        workspace_id: "ws_demo",
        query: "V5 V6 VIP",
        engine: "sqlite_fts5_bm25",
        total_hits: 1,
        hits: [{
          asset_id: "kba_glossary_vip_v5_v6",
          asset_kind: "glossary",
          library_scope: "ecom_bu",
          title_zh: "青岚会员 VIP 分级定义（V5 / V6 高价值客群口径）",
          summary_zh: "V5 资深露营家与 V6 黑金装备官分级标准",
          snippet_zh: "V5 年消费≥5000，V6 年消费≥15000 享 T+30 退货豁免",
          score: 105.5,
          access_tier: "SHARED_CONTRACT",
          owner_bu: "ecom_bu",
          bound_tables: ["ods_ch_order_events_raw"],
          bound_fields: ["channel_id"],
          metadata_json: {},
        }],
        receipt_id: "aud_bm25_1",
      });
    }
    if (url.startsWith("/api/workspaces/ws_demo/kb/graph")) {
      const hasFields = url.includes("include_fields=true") || url.includes("expand_node_id=");
      const isFinAnalyst = url.includes("actor_bu=fin_bu") && url.includes("actor_role=bu_analyst");
      const nodes = [
        { id: "dept:ecom_bu", kind: "department", label_zh: "电商部", subtitle_zh: "电商数据域", owner_bu: "ecom_bu", library_scope: "ecom_bu", access_tier: "SHARED_CONTRACT", locked: false, bound_fields: [], metadata_json: {} },
        { id: "model:kbe_baseline_channel_sku", kind: "data_model", label_zh: "渠道主数据标准库", subtitle_zh: "v1.0.0", owner_bu: "federation_mediator", library_scope: "shared", access_tier: "SHARED_CONTRACT", locked: false, bound_fields: ["channel_id"], metadata_json: {}, entry_id: "kbe_baseline_channel_sku" },
        { id: "table:ods_ch_order_events_raw", kind: "source_table", label_zh: "电商订单流水原表", subtitle_zh: "320,000 行", owner_bu: "ecom_bu", library_scope: "ecom_bu", access_tier: "PRIVATE_NEVER_CROSS", locked: isFinAnalyst, bound_fields: ["channel_id"], metadata_json: {}, table_name: "ods_ch_order_events_raw" },
        { id: "asset:kba_glossary_vip_v5_v6", kind: "glossary", label_zh: "V5/V6 VIP 分级定义", subtitle_zh: "业务词典", owner_bu: "ecom_bu", library_scope: "ecom_bu", access_tier: "SHARED_CONTRACT", locked: false, bound_fields: ["channel_id"], metadata_json: {}, asset_id: "kba_glossary_vip_v5_v6" },
        { id: "asset:kba_multimodal_channel_arch", kind: "doc_multimodal", label_zh: "多渠道履约架构图", subtitle_zh: "SVG", owner_bu: "federation_mediator", library_scope: "shared", access_tier: "SHARED_CONTRACT", locked: false, bound_fields: [], metadata_json: {}, asset_id: "kba_multimodal_channel_arch" },
      ];
      const edges = [
        { id: "e1", source: "table:ods_ch_order_events_raw", target: "model:kbe_baseline_channel_sku", kind: "cleanses_into", label_zh: "只读清洗", dashed: false },
        { id: "e2", source: "asset:kba_glossary_vip_v5_v6", target: "table:ods_ch_order_events_raw", kind: "defines_concept", label_zh: "定义客群口径", dashed: false },
        { id: "e3", source: "asset:kba_multimodal_channel_arch", target: "model:kbe_baseline_channel_sku", kind: "documents", label_zh: "架构说明", dashed: false },
      ];
      if (hasFields) {
        nodes.push({ id: "field:ods_ch_order_events_raw:channel_id", kind: "field", label_zh: "channel_id", subtitle_zh: "渠道编码", owner_bu: "ecom_bu", library_scope: "ecom_bu", access_tier: "SHARED_CONTRACT", locked: false, bound_fields: [], metadata_json: {} });
        edges.push({ id: "e4", source: "table:ods_ch_order_events_raw", target: "field:ods_ch_order_events_raw:channel_id", kind: "has_field", label_zh: "包含字段", dashed: false });
      }
      return okJson({
        workspace_id: "ws_demo",
        include_fields: hasFields,
        nodes,
        edges,
        stats: { node_count: nodes.length, edge_count: edges.length, model_count: 1, glossary_count: 1, doc_count: 1, table_count: 1, field_count: hasFields ? 1 : 0 },
      });
    }
    if (url === "/api/workspaces/ws_demo/kb/assets" && method === "POST") {
      const created = { asset_id: "kba_custom_1", workspace_id: "ws_demo", lifecycle: "active_kb", version: "v1.0.0", metadata_json: { asset_kind: body.asset_kind }, ...body };
      glossaryAssets = [...glossaryAssets, created];
      return okJson(created, 201);
    }
    if (url === "/api/workspaces/ws_demo/uploads" && method === "POST") {
      return okJson({ upload_id: "up_1", filename: body.filename, table_name: body.filename.endsWith(".csv") ? "upload_promo" : null, row_count: body.filename.endsWith(".csv") ? 2 : 0 }, 201);
    }
    if (url === "/api/workspaces/ws_demo/org/overview") {
      return okJson({
        workspace_id: "ws_demo",
        enterprise_name: "Qinglan Outdoor (青岚轻户外)",
        departments: [
          { dept_id: "federation_mediator", slug: "federation", name_zh: "跨部门协同", owner_name: "林岚", dsh_bu_scope: "federation_mediator", accent_color: "#818CF8", table_count: 11, kb_count: 2 },
          { dept_id: "fin_bu", slug: "finance", name_zh: "财务部", owner_name: "周远", dsh_bu_scope: "fin_bu", accent_color: "#F59E0B", table_count: 4, kb_count: 1 },
          { dept_id: "ecom_bu", slug: "ecommerce", name_zh: "电商部", owner_name: "苏禾", dsh_bu_scope: "ecom_bu", accent_color: "#22D3EE", table_count: 7, kb_count: 2 },
          { dept_id: "dept_supply", slug: "supply", name_zh: "供应链中心", owner_name: "顾城", dsh_bu_scope: "ecom_bu", accent_color: "#10B981", table_count: 2, kb_count: 1 },
        ],
        personas: [
          { persona_id: "persona_super_admin", display_name: "陈明", title_zh: "超级管理员", dept_id: "federation_mediator", actor_bu: "federation_mediator", actor_role: "super_admin", scope_summary_zh: "可管理全部部门与知识库", is_default: true },
          { persona_id: "persona_fin_bp", display_name: "周远", title_zh: "财务分析 BP", dept_id: "fin_bu", actor_bu: "fin_bu", actor_role: "bu_analyst", scope_summary_zh: "仅财务部数据与口径确认" },
          { persona_id: "persona_ecom_ops", display_name: "苏禾", title_zh: "电商数据运营", dept_id: "ecom_bu", actor_bu: "ecom_bu", actor_role: "bu_analyst", scope_summary_zh: "仅电商部数据与活动分析" },
          { persona_id: "persona_fed_officer", display_name: "林岚", title_zh: "数据治理官", dept_id: "federation_mediator", actor_bu: "federation_mediator", actor_role: "federation_mediator", scope_summary_zh: "跨部门聚合治理" },
        ],
        grants: activeGrants,
        permission_matrix: [
          {
            table_name: "ods_ch_order_events_raw", owner_bu: "ecom_bu", access_tier: "PRIVATE_NEVER_CROSS", row_count: 320000,
            access_by_bu: {
              fin_bu: { effect: "denied", label_zh: "绝密拦截", can_grant: false },
              ecom_bu: { effect: "owner", label_zh: "本部门全权", can_grant: false },
              federation_mediator: { effect: "denied", label_zh: "绝密拦截", can_grant: false },
              super_admin: { effect: "super_admin_masked", label_zh: "超管脱敏", can_grant: false },
            },
          },
          {
            table_name: "ecom_sku_supplier_cost", owner_bu: "ecom_bu", access_tier: "ELEVATION_GATED", row_count: 1500,
            access_by_bu: {
              fin_bu: activeGrants.some((g) => g.status === "active")
                ? { effect: "elevated", label_zh: "已脱敏授权", grant_id: "grt_1", can_grant: false }
                : { effect: "denied", label_zh: "需审批提权", can_grant: true },
              ecom_bu: { effect: "owner", label_zh: "本部门全权", can_grant: false },
              federation_mediator: { effect: "denied", label_zh: "需审批提权", can_grant: true },
              super_admin: { effect: "super_admin_masked", label_zh: "超管脱敏", can_grant: false },
            },
          },
        ],
      });
    }
    if (url === "/api/workspaces/ws_demo/org/grants" && method === "POST") {
      if (body.target_table === "ods_ch_order_events_raw") {
        return okJson({ code: "private_never_cross_cannot_elevate", message: "绝密不跨境禁止提权", detail: { audit_receipt_id: "aud_deny_priv" } }, 403);
      }
      const g = { grant_id: "grt_1", target_table: body.target_table, grantee_bu: body.grantee_bu, granted_by: body.granted_by, reason_zh: body.reason_zh, status: "active" };
      activeGrants = [g];
      return okJson(g, 201);
    }
    if (url === "/api/workspaces/ws_demo/org/grants/grt_1" && method === "DELETE") {
      activeGrants = activeGrants.map((g) => ({ ...g, status: "revoked" }));
      return okJson({ grant_id: "grt_1", status: "revoked" }, 200);
    }
    if (url.startsWith("/api/workspaces/ws_demo/org/processes/") && url.endsWith("/warm") && method === "POST") {
      return okJson({ bu_slug: "finance", status: "running" }, 200);
    }
    if (url.includes("/preview?")) {
      if (url.includes("actor_role=bu_analyst") && url.includes("ods_ch_order_events_raw")) {
        return okJson({
          code: "policy_denied", message_zh: "跨部门 403 拦截", receipt_id: "rcpt_403",
          requested_tier: "PRIVATE_NEVER_CROSS", owner_bu: "ecom_bu", table_name: "ods_ch_order_events_raw",
        }, 403);
      }
      return okJson({
        workspace_id: "ws_demo", table_name: "fin_recognized_rev_gl", stage: "raw",
        access_tier: "BOUNDARY_AGGREGATE", total_rows: 24000,
        columns: [{ name: "fiscal_month", dtype: "VARCHAR" }],
        rows: [{ fiscal_month: "2026-10" }],
        dirty_highlights: [],
        receipt_id: "rcpt_ok_1",
      });
    }
    if (url === "/api/workspaces/ws_demo/kb/pipeline") {
      return okJson({
        workspace_id: "ws_demo", steps: [], uploads: [], connections: [],
        schema_draft: sampleDraft,
        business_review: { pushed: true, pushed_sha256: sha64, fin_confirmed: false, ecom_confirmed: false, confirmations: [] },
        final_approval: { unlocked: true, approved: false, silver_ready: true, schema_locked: true, business_confirmed: false },
        kb_entries: sampleEntries,
        selected_tables: ["ods_ch_order_events_raw", "fin_recognized_rev_gl"],
      });
    }
    if (url === "/api/workspaces/ws_demo/kb/entries") {
      return okJson({ workspace_id: "ws_demo", entries: [...sampleEntries, ...archivedEntries], active_entries: sampleEntries, archived_versions: archivedEntries });
    }
    if (url.includes("/kb/entries/") && url.includes("/view-data")) {
      return okJson({
        workspace_id: "ws_demo", entry_id: "kbe_baseline_channel_sku", entity_name_zh: sampleEntries[0].entity_name_zh,
        data_columns: [
          { key: "channel_id", label_zh: "渠道编码", dtype: "VARCHAR", access_tier: "SHARED_CONTRACT" },
          { key: "gmv_paid_wan", label_zh: "支付GMV(万)", dtype: "DOUBLE", access_tier: "BOUNDARY_AGGREGATE" },
        ],
        data_rows: [{ channel_id: "CH_DOUYIN", gmv_paid_wan: 1420.5 }],
        lineage: {
          source_nodes: [{ id: "src:ods", table_name: "ods_ch_order_events_raw", label_zh: "电商订单流水原表", owner_bu: "ecom_bu", access_tier: "PRIVATE_NEVER_CROSS", row_count: 320000 }],
          transform_nodes: [{ id: "tr:silver", label_zh: "只读物理清洗", rules_count: 5 }],
          kb_node: { id: "kb:kbe_baseline_channel_sku", label_zh: "渠道主数据标准库", version: "v1.0.0", field_count: 2 },
          consumer_nodes: [{ id: "bu:fin", label_zh: "财务部", access_label: "聚合可见" }],
          edges: [
            { from: "src:ods", to: "tr:silver", label_zh: "只读抽取" },
            { from: "tr:silver", to: "kb:kbe_baseline_channel_sku", label_zh: "标准建模" },
            { from: "kb:kbe_baseline_channel_sku", to: "bu:fin", label_zh: "受控授权" },
          ],
        },
        saved_views: [{ view_id: "view_builtin_table", name_zh: "数据表", view_type: "table", is_builtin: true }, ...savedCustomViews],
        receipt_id: "aud_vd_1",
      });
    }
    if (url.includes("/kb/entries/") && url.endsWith("/views") && method === "POST") {
      const v = { view_id: "view_custom_1", ...body, is_builtin: false };
      savedCustomViews = [v];
      return okJson(v, 201);
    }
    if (url.includes("/views/view_custom_1") && method === "DELETE") {
      savedCustomViews = [];
      return okJson({ view_id: "view_custom_1", deleted: true }, 200);
    }
    if (url === "/api/workspaces/ws_demo/kb/canvas-tables" && method === "PUT") {
      return okJson({ workspace_id: "ws_demo", tables: body.tables, updated_at: "2026-10-01T12:00:00Z" });
    }
    if (url.includes("/clone-draft") && method === "POST") {
      return okJson({ schema_draft: { ...sampleDraft, version: 2, status: "draft" }, selected_tables: ["fin_recognized_rev_gl"] });
    }
    if (url === "/api/workspaces/ws_demo/kb/super-admin-quick-confirm" && method === "POST") {
      return okJson({ final_approval_unlocked: true });
    }
    if (url === "/api/workspaces/ws_demo/kb/final-approve" && method === "POST") {
      return okJson({ entry: { ...sampleEntries[0], entry_id: "kbe_new_1", version: "v1.0.1" }, audit_receipt: { receipt_id: "aud_fin_1" } });
    }
    if (url === "/api/workspaces/ws_demo/redteam/probe" && method === "POST") {
      return okJson({ probe_kind: body.probe_kind, http_status: 403, leaked_rows: 0, receipt: { receipt_id: "aud_rt_1" } });
    }
    if (url.startsWith("/api/workspaces/ws_demo/audit-receipts")) {
      return okJson({
        workspace_id: "ws_demo",
        receipts: [{ receipt_id: "aud_1", created_at: "2026-10-01T10:00:00Z", bu_id: "fin_bu", actor_role: "bu_analyst", tool_name: "preview", target_resource: "ods_ch_order_events_raw", requested_tier: "PRIVATE_NEVER_CROSS", decision: "deny", reason_code: "cross_bu_private_denied", detail: "已拦截" }],
        total_count: 1,
        denied_count: 1,
      });
    }
    return okJson({ plans: [], receipts: [], total_count: 0, denied_count: 0 });
  }

  const bodyClasses = new Set();
  const mockSidebarCol = { getBoundingClientRect: () => ({ width: 280 }) };
  const mockCenterCol = { attrs: {}, previousElementSibling: mockSidebarCol, setAttribute(k, v) { this.attrs[k] = v; } };
  const mockRightbarCol = { previousElementSibling: mockCenterCol };
  const cssVars = {};

  const document = {
    title: "DeepSeek Harness",
    head: { appendChild: (n) => n },
    documentElement: { style: { setProperty: (k, v) => { cssVars[k] = v; } } },
    body: {
      classList: {
        toggle: (cls, force) => {
          if (force === true) bodyClasses.add(cls);
          else if (force === false) bodyClasses.delete(cls);
          else if (bodyClasses.has(cls)) bodyClasses.delete(cls);
          else bodyClasses.add(cls);
        },
        has: (cls) => bodyClasses.has(cls),
      },
    },
    createElement: (tag) => ({ tagName: tag.toUpperCase(), setAttribute() {}, parentNode: { removeChild() {} } }),
    querySelectorAll: (sel) => (sel === '[role="dialog"]' ? [mockPreviewDialog] : []),
    querySelector: (sel) => {
      if (sel === "[data-composer-input]") return mockTextarea;
      if (sel === "[data-rightbar-col]") return mockRightbarCol;
      if (sel === "title") return { textContent: "DeepSeek Harness" };
      return null;
    },
  };

  const windowObj = {
    innerWidth: 1440,
    location: { pathname, origin, href: origin + pathname, assign: (p) => navigatedTo.push(p) },
    addEventListener: (type, fn) => {
      if (!windowListeners.has(type)) windowListeners.set(type, []);
      windowListeners.get(type).push(fn);
    },
    removeEventListener: (type, fn) => {
      windowListeners.set(type, (windowListeners.get(type) || []).filter((x) => x !== fn));
    },
    __ModuleLoader__: { loaded: null, load(def) { this.loaded = def; } },
  };

  const mockReact = {
    Fragment: Symbol("Fragment"),
    Component: class Component { constructor(p) { this.props = p; this.state = {}; } },
    createElement(type, props, ...children) { return { type, props: { ...(props || {}), children } }; },
    useState: (init) => [typeof init === "function" ? init() : init, () => {}],
    useEffect: () => {},
    useRef: (init) => ({ current: init }),
    useSyncExternalStore: (_sub, getSnap) => getSnap(),
  };

  function renderTree(node, depth = 0) {
    if (node == null || typeof node === "boolean" || typeof node === "string" || typeof node === "number") return node;
    if (Array.isArray(node)) return node.map((c) => renderTree(c, depth + 1));
    if (depth > 30) return node;
    if (typeof node.type === "function") {
      if (node.type.prototype && node.type.prototype.render) {
        const inst = new node.type(node.props);
        return renderTree(inst.render(), depth + 1);
      }
      return renderTree(node.type(node.props), depth + 1);
    }
    if (node.props && node.props.children) return { ...node, renderedChildren: renderTree(node.props.children, depth + 1) };
    return node;
  }

  let layoutActivePanelId = null;
  const mockLayout = {
    panelInfo: { getSnapshot: () => ({ activePanelId: layoutActivePanelId }), subscribe: () => () => {} },
    selectPanel(panelId) { layoutActivePanelId = panelId; },
  };
  const mockUiWorkspace = {
    startSession: () => { startSessionCalls += 1; },
    openSession: (sid) => { openedSessions.push(sid); },
  };
  const mockSessionsSnap = { ids: ["sess_1"], byId: { sess_1: { id: "sess_1", title: "10月财务对账分析", blank: false, retainedBy: { mainView: 1 } } } };
  const mockSessions = { list: { getSnapshot: () => mockSessionsSnap, subscribe: () => () => {} } };

  const sandbox = {
    window: windowObj, globalThis: windowObj, document, sessionStorage,
    fetch: mockFetch, EventSource: MockEventSource, MutationObserver: MockMutationObserver, ResizeObserver: MockResizeObserver,
    Event: MockEvent, InputEvent: MockEvent, KeyboardEvent: MockEvent,
    requestAnimationFrame: () => 1, cancelAnimationFrame: () => {},
    setTimeout: (fn, delay) => { if ((delay || 0) <= 100) fn(); return 1; },
    clearTimeout: () => {}, console,
  };
  vm.createContext(sandbox);
  vm.runInContext(clientCode, sandbox, { filename: "client.js" });

  const def = windowObj.__ModuleLoader__.loaded;
  assert(def && def.id === "cantir-ui", "Module did not register cantir-ui");
  const modExports = def.factory((id) => { assert.strictEqual(id, "react"); return mockReact; });

  const registeredSlots = [];
  const effectCleanups = [];
  const ctx = {
    layout: mockLayout,
    get: (k) => (k === "layout" ? mockLayout : null),
    effect(fn) {
      const cleanup = fn();
      if (typeof cleanup === "function") effectCleanups.push(cleanup);
    },
    slots: {
      inject(_name, fn) { return fn(); },
      register(meta, comp) { registeredSlots.push({ meta, comp }); return () => {}; },
    },
    inject(deps, fn) {
      if (deps.includes("uiWorkspace")) fn({ uiWorkspace: mockUiWorkspace, effect: () => {} });
      if (deps.includes("sessions")) fn({ sessions: mockSessions, effect: () => {} });
    },
  };

  const store = modExports.apply(ctx);
  return {
    store, modExports, registeredSlots, fetchCalls, navigatedTo, esInstances, mockLayout,
    sessionStorage, mockTextarea, bodyClasses, cssVars, mockCenterCol, renderTree,
    getPreviewNoticeClicked: () => previewNoticeClicked,
    getSendBtnClicked: () => sendBtnClicked,
    getStartSessionCalls: () => startSessionCalls,
    getLayoutActivePanelId: () => layoutActivePanelId,
    cleanup: () => effectCleanups.forEach((fn) => fn()),
  };
}

(async () => {
  const env = createMockEnv({ pathname: "/bu/federation/" });
  await new Promise((r) => setImmediate(r));
  await new Promise((r) => setImmediate(r));

  // 1. ONLY 2 sidebar.panellist entries, ZERO main slot hijacks, sidebar.workspaces + footer + overlay registered!
  const bySlot = (name) => env.registeredSlots.filter((s) => s.meta.name === name);
  assert.strictEqual(bySlot("main").length, 0, "Direction B must NOT hijack dsh mainPanel");
  assert.deepStrictEqual(bySlot("sidebar.panellist").map((s) => s.meta.id).sort(), ["cantir-kb", "cantir-org"]);
  assert.deepStrictEqual(bySlot("sidebar.panellist.trailing").map((s) => s.meta.id).sort(), ["cantir-kb", "cantir-org"]);
  assert.strictEqual(bySlot("sidebar.workspaces").length, 1);
  assert.strictEqual(bySlot("sidebar.footer.action").length, 1);
  assert.strictEqual(bySlot("conversation.header.leading").length, 1);
  assert.strictEqual(bySlot("conversation.hero.frame").length, 1);
  assert.strictEqual(bySlot("shell.overlay").length, 1);

  // 2. Default boot: pure native AI Chat (sidecar CLOSED even if stale cantir_pending_panel existed!) + Preview Notice dismissed
  let snap = env.store.getSnapshot();
  assert.strictEqual(snap.sidecarPanel, null, "Boot must land cleanly in pure Chat with sidecar CLOSED");
  assert.strictEqual(env.sessionStorage.getItem("cantir_pending_panel"), null, "Stale cantir_pending_panel must be cleared on boot");
  assert.strictEqual(env.getPreviewNoticeClicked(), true, "Preview Notice must be auto-dismissed");
  assert(snap.kbCatalog && snap.kbCatalog.glossary_assets.length === 1 && snap.kbCatalog.archived_models.length === 1);

  // 3. React #185 fix: referentially stable getSnapshot & no-op setState guard
  const ref1 = env.store.getSnapshot();
  const ref2 = env.store.getSnapshot();
  assert.strictEqual(ref1, ref2, "getSnapshot must return exact cached reference");
  let notifyCount = 0;
  const unsub = env.store.subscribe(() => { notifyCount += 1; });
  env.store.setState({ sidecarPanel: null, sidecarFullscreen: false });
  assert.strictEqual(notifyCount, 0, "No-op setState must NOT trigger subscriber loop");
  unsub();

  // 4. Direction B Same-Screen Sidecar: clicking sidebar `知识库` via layout.selectPanel opens sidecar WITHOUT replacing Chat!
  env.mockLayout.selectPanel("cantir-kb");
  assert.strictEqual(env.store.getSnapshot().sidecarPanel, "cantir-kb");
  assert.strictEqual(env.getLayoutActivePanelId(), null, "dsh MainPanel must remain on live AI Chat (null)");
  assert.strictEqual(env.bodyClasses.has("cantir-sidecar-open"), true);
  assert.strictEqual(env.mockCenterCol.attrs["data-cantir-center-col"], "true");

  // 5. Fullscreen toggle + ZERO Teleporting (`askAiFromSidecar` drops Fullscreen -> Split, KEEPS KB & Graph OPEN!)
  await env.store.setKbViewTab("graph");
  env.store.setSidecarFullscreen(true);
  assert.strictEqual(env.bodyClasses.has("cantir-sidecar-fullscreen"), true);
  const asked = await env.store.askAiFromSidecar("请分析 V5/V6 VIP 分级节点");
  assert.strictEqual(asked, true);
  assert.strictEqual(env.store.getSnapshot().sidecarPanel, "cantir-kb", "askAiFromSidecar must NEVER close KB!");
  assert.strictEqual(env.store.getSnapshot().kbViewTab, "graph", "askAiFromSidecar must preserve exact active Graph view!");
  assert.strictEqual(env.store.getSnapshot().sidecarFullscreen, false, "askAiFromSidecar must drop from Fullscreen to Split-Pane!");
  assert.strictEqual(env.mockTextarea.value, "请分析 V5/V6 VIP 分级节点");
  assert.strictEqual(env.getSendBtnClicked(), true);

  // 6. Permitted Department Workspaces dynamically filtered per identity + `+ 新建专题对话`
  const depts = env.store.getSnapshot().orgOverview.departments;
  const personas = env.store.getSnapshot().orgOverview.personas;
  const byId = Object.fromEntries(personas.map((p) => [p.persona_id, p]));
  assert.strictEqual(env.modExports.__getPermittedDepartments(byId.persona_super_admin, depts).length, 4, "Super admin sees all + custom depts");
  assert.deepStrictEqual(
    Array.from(env.modExports.__getPermittedDepartments(byId.persona_fin_bp, depts).map((d) => d.dept_id).sort()),
    ["federation_mediator", "fin_bu"],
    "Finance BP sees ONLY Finance + Federation"
  );
  assert.deepStrictEqual(
    Array.from(env.modExports.__getPermittedDepartments(byId.persona_ecom_ops, depts).map((d) => d.dept_id).sort()),
    ["dept_supply", "ecom_bu", "federation_mediator"],
    "Ecom Ops sees ONLY Ecom + Federation (no Finance)"
  );
  assert.deepStrictEqual(
    Array.from(env.modExports.__getPermittedDepartments(byId.persona_fed_officer, depts).map((d) => d.dept_id)),
    ["federation_mediator"],
    "Governance officer sees Federation"
  );
  assert.strictEqual(env.store.startNewDepartmentSession(), true);
  assert.strictEqual(env.getStartSessionCalls(), 1);

  // 7. BM25 Search, Obsidian Graph (include_fields=false default + expand_node_id), Asset Publish & Multimodal Upload
  const searchRes = await env.store.searchKb("V5 V6 VIP");
  assert.strictEqual(searchRes.engine, "sqlite_fts5_bm25");
  assert.strictEqual(searchRes.hits[0].asset_id, "kba_glossary_vip_v5_v6");
  assert(env.fetchCalls.some((c) => c.url.includes("/kb/graph") && c.url.includes("include_fields=false")));
  await env.store.expandGraphNode("table:ods_ch_order_events_raw");
  assert(env.fetchCalls.some((c) => c.url.includes("expand_node_id=table%3Aods_ch_order_events_raw")));
  assert.strictEqual(env.store.getSnapshot().kbGraph.stats.field_count, 1);

  const assetRes = await env.store.createKbAsset({
    title_zh: "大促退货豁免口径", asset_kind: "glossary", library_scope: "shared",
    summary_zh: "大促豁免说明", content_md: "- 规则 1", access_tier: "SHARED_CONTRACT",
    owner_bu: "federation_mediator", bound_tables: ["ods_ch_order_events_raw"], bound_fields: ["channel_id"],
    keywords: ["豁免"], mime_type: "text/markdown", media_svg: "",
  });
  assert.strictEqual(assetRes.ok, true);
  const svgUp = await env.store.uploadFile({ filename: "flow.svg", content_text: "<svg></svg>", bu_id: "ecom_bu", kind: "auto", description: "架构图", access_tier: "SHARED_CONTRACT" });
  assert.strictEqual(svgUp.ok, true);

  // 8. SSE History Replay Guard vs Live `kb_ui_focus`
  env.store.closeSidecar();
  assert.strictEqual(env.store.getSnapshot().sidecarPanel, null);
  env.esInstances[0].emitEvent("kb_ui_focus", {
    seq: 10,
    created_at: "2020-01-01T00:00:00Z",
    payload: { view: "studio", step: 1, highlight_table: "ods_ch_order_events_raw", message_zh: "历史回放" },
  });
  assert.strictEqual(env.store.getSnapshot().sidecarPanel, null, "Historical SSE replay must NEVER jolt open sidecar!");

  env.esInstances[0].emitEvent("kb_ui_focus", {
    seq: 202,
    created_at: new Date(Date.now() + 2000).toISOString(),
    payload: { view: "kb_library", tab: "graph", highlight_node_id: "asset:kba_glossary_vip_v5_v6", message_zh: "AI 正在查阅 VIP 分级图谱" },
  });
  assert.strictEqual(env.store.getSnapshot().sidecarPanel, "cantir-kb", "Live SSE focus opens right sidecar in split-pane");
  assert.strictEqual(env.store.getSnapshot().sidecarFullscreen, false);
  assert.strictEqual(env.store.getSnapshot().kbViewTab, "graph");
  assert.strictEqual(env.store.getSnapshot().graphSelectedNodeId, "asset:kba_glossary_vip_v5_v6");

  // 9. Regression checks: (a) cross-persona PEP cache invalidation on kbGraph/kbViewData/compare*, (b) empty active_models[] in dept library filter
  env.store.openSidecar("cantir-kb", { kbLifecycle: "active", kbViewTab: "graph" });
  await new Promise((r) => setImmediate(r));
  assert.strictEqual(
    env.store.getSnapshot().kbGraph.nodes.find((n) => n.id === "table:ods_ch_order_events_raw").locked,
    false,
    "Super admin graph must start unlocked"
  );
  env.store.setKbViewTab("catalog");
  env.store.closeSidecar();
  const graphCallsBeforeSwitch = env.fetchCalls.filter((c) => c.url.includes("/kb/graph")).length;
  await env.store.selectPersona("persona_fin_bp");
  assert.strictEqual(env.store.getSnapshot().kbGraph, null, "selectPersona must clear cached kbGraph to avoid cross-persona PEP leak");
  assert.strictEqual(env.store.getSnapshot().kbViewData, null, "selectPersona must clear cached kbViewData");
  assert.strictEqual(env.store.getSnapshot().compareRaw, null, "selectPersona must clear cached compareRaw");
  assert.strictEqual(env.store.getSnapshot().compareSilver, null, "selectPersona must clear cached compareSilver");
  env.store.openSidecar("cantir-kb", { kbLifecycle: "active", kbViewTab: "graph" });
  await new Promise((r) => setImmediate(r));
  const finGraphCalls = env.fetchCalls.slice(graphCallsBeforeSwitch).filter((c) => c.url.includes("/kb/graph") && c.url.includes("actor_bu=fin_bu") && c.url.includes("actor_role=bu_analyst"));
  assert(finGraphCalls.length >= 1, "Reopening graph after persona switch must refetch with fin_bu PEP scope");
  assert.strictEqual(
    env.store.getSnapshot().kbGraph.nodes.find((n) => n.id === "table:ods_ch_order_events_raw").locked,
    true,
    "fin_bu graph must reflect PEP locked=true on Ecom PRIVATE_NEVER_CROSS table"
  );

  // Regression (b): Department Library scope returning active_models: [] must NOT leak shared models from snap.kbEntries!
  env.store.setKbViewTab("catalog");
  await env.store.setKbLibraryScope("fin_bu");
  assert.strictEqual(env.store.getSnapshot().kbGraph, null, "setKbLibraryScope must clear cached kbGraph");
  assert.strictEqual(env.store.getSnapshot().kbCatalog.active_models.length, 0);
  const extractText = (node) => {
    if (node == null || typeof node === "boolean") return "";
    if (typeof node === "string" || typeof node === "number") return String(node);
    if (Array.isArray(node)) return node.map(extractText).join(" ");
    if (node.renderedChildren) return extractText(node.renderedChildren);
    return "";
  };
  const overlaySlot = bySlot("shell.overlay")[0];
  const finCatalogText = extractText(env.renderTree({ type: overlaySlot.comp, props: {} }));
  assert(finCatalogText.includes("📊 数据模型 (0)"), "fin_bu library must display 0 data models when active_models is empty");
  assert(finCatalogText.includes("财务全口径营销费补计口径"), "fin_bu library must render its Finance glossary asset");
  assert(!finCatalogText.includes("渠道与商品主数据标准库"), "fin_bu library must NOT leak shared models via fallback");
  env.store.setKbViewTab("graph");
  await new Promise((r) => setImmediate(r));
  assert(env.fetchCalls.some((c) => c.url.includes("/kb/graph") && c.url.includes("library_scope=fin_bu")), "Opening graph after library scope change must refetch scoped graph");
  await env.store.setKbLibraryScope("all");

  // 9b. Identity switch + 403 Shield + 4-Tier Elevation Grants + Custom View CRUD + Clone/Approve + Redteam
  assert.strictEqual(env.store.getSnapshot().superAdminMode, false);
  assert.strictEqual(env.store.getSnapshot().previewTable, "fin_recognized_rev_gl", "Finance persona must default to Finance table, NOT Ecom table!");
  await env.store.loadPreview("ods_ch_order_events_raw", "raw");
  assert(env.store.getSnapshot().previewDenied && env.store.getSnapshot().previewDenied.status === 403);

  await env.store.selectPersona("persona_super_admin");
  const privDeny = await env.store.issueElevationGrant("ods_ch_order_events_raw", "fin_bu");
  assert.strictEqual(privDeny.status, 403);
  const elevOk = await env.store.issueElevationGrant("ecom_sku_supplier_cost", "fin_bu");
  assert.strictEqual(elevOk.status, 201);
  await env.store.revokeElevationGrant("grt_1");
  await env.store.createKbView("kbe_baseline_channel_sku", { name_zh: "财务聚合视图", view_type: "board", group_by: "access_tier", filter_tier: "BOUNDARY_AGGREGATE", visible_columns: ["channel_id"] });
  await env.store.deleteKbView("kbe_baseline_channel_sku", "view_custom_1");
  await env.store.cloneEntryToDraft("kbe_baseline_rev_recognition");
  assert.strictEqual(env.store.getSnapshot().kbLifecycle, "inbox");
  assert.strictEqual(env.store.getSnapshot().builderStage, 2);
  await env.store.superAdminQuickConfirm();
  await env.store.finalApproveKb();
  await env.store.runRedteamProbe("finance_read_ecom_pii");

  // 10. Full recursive render smoke across ALL slots, BOTH sidecars, ALL views, ALL tabs, & Identity Popover
  for (const s of env.registeredSlots) {
    if (s.meta.name === "conversation.hero.frame") env.renderTree({ type: s.comp, props: { hero: true, children: [] } });
    else if (s.meta.name === "sidebar.workspaces" || s.meta.name === "sidebar.footer.action") {
      env.renderTree({ type: s.comp, props: { wide: true } });
      env.renderTree({ type: s.comp, props: { wide: false } });
    } else if (s.meta.name === "sidebar.panellist") {
      env.renderTree({ type: s.comp, props: { size: 16 } });
    } else if (s.meta.name === "sidebar.panellist.trailing") {
      env.renderTree({ type: s.comp, props: { wide: true } });
    } else if (s.meta.name === "shell.overlay") {
      env.store.openSidecar("cantir-kb", { kbLifecycle: "active", kbViewTab: "catalog" });
      for (const item of [
        { kind: "data_model", id: "kbe_baseline_channel_sku" },
        { kind: "glossary", id: "kba_glossary_vip_v5_v6" },
        { kind: "doc_multimodal", id: "kba_multimodal_channel_arch" },
      ]) {
        env.store.selectKbItem(item.kind, item.id);
        env.renderTree({ type: s.comp, props: {} });
      }
      for (const tab of ["graph", "lineage"]) {
        env.store.setKbViewTab(tab);
        env.renderTree({ type: s.comp, props: {} });
      }
      env.store.setKbLifecycle("inbox");
      for (const st of [1, 2, 3]) {
        env.store.setBuilderStage(st);
        env.renderTree({ type: s.comp, props: {} });
      }
      env.store.openSidecar("cantir-org");
      for (const tab of ["members", "matrix", "audit"]) {
        env.store.setOrgTab(tab);
        env.renderTree({ type: s.comp, props: {} });
      }
      env.store.setIdentityMenuOpen(true);
      env.renderTree({ type: s.comp, props: {} });
      env.store.setIdentityMenuOpen(false);
    } else {
      env.renderTree({ type: s.comp, props: {} });
    }
  }

  // 11. Department Workspace switch lands cleanly in Chat (clears sidecar & pending panel, sets Finance default table!)
  env.store.openSidecar("cantir-kb");
  await env.store.switchDepartmentWorkspace("finance");
  assert.strictEqual(env.store.getSnapshot().sidecarPanel, null, "BU switch must land cleanly in Chat");
  assert.strictEqual(env.store.getSnapshot().previewTable, "fin_recognized_rev_gl", "Finance switch must reset previewTable to Finance table");
  assert.strictEqual(env.sessionStorage.getItem("cantir_pending_panel"), null);
  assert.deepStrictEqual(env.navigatedTo, ["/bu/finance/"]);

  env.cleanup();
  console.log("CANTIR_DIRECTION_B_VM_SMOKE_PASS");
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
            f"Node VM Direction B smoke failed:\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}",
        )
        self.assertIn("CANTIR_DIRECTION_B_VM_SMOKE_PASS", res.stdout)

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
                    self.assertNotIn("warn", low, f"Plugin boot warning line: {line}")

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
                self.assertIn("@deepseek-ai/dsh-client-ui-layout", by_id)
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
