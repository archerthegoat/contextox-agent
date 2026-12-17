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
            "/kb/super-admin-quick-confirm",
            "👑 超管一键双边代签（演示快捷）",
            "superAdminQuickConfirm",
            "clickhouse_http",
            "postgres_ro",
            "onWheel:",
        ):
            self.assertNotIn(
                forbidden_ref,
                client_src,
                f"Native Cordis plugin must not contain unsafe DOM, retired bypass, or legacy shell reference: {forbidden_ref}",
            )

        # Hard /max LOC budget invariant (cut 6,100 -> <= 2,800 LOC)
        client_loc = len(client_src.splitlines())
        self.assertLessEqual(
            client_loc,
            2800,
            f"plugins/cantir-ui/client.js must stay <= 2,800 LOC under /max budget (got {client_loc})",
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
            "Cantir · 跨部门企业知识库与协同决策工作台",
            "企业知识库工作台",
        ):
            self.assertIn(token, client_src, f"Missing branding token: {token}")

        # 2. Direction B Native Cordis slots, 3 sidebar panel keys, sidecar split/fullscreen, P0 perf/layout guards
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
            "cantir-decision",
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
            "isHistoricalSseEvent",
            "isHistoricalReplayFocus",
            "createCoalescedRefresher",
            "useMemo",
            "defaultPreviewTableForBu",
            "top: 56px; left: 50%",
            "cantir-toast-close",
            "cantir-hero-brand",
            "BKnynG_titleGroup",
            "useStoreSelector",
            "ttl_hours",
            "z-index: 9999",
            "container-type: inline-size",
            "@container cantir-sidecar",
            "clamp(420px, 56vh, 640px)",
            "calc(100vh - 210px)",
            "☰ 切换目录 / 返回目录",
            "var(--dsw-alias-bg-base",
            "var(--dsw-alias-bg-subtle",
            "var(--dsw-alias-border-l1",
            "var(--dsw-alias-label-primary",
            "var(--dsw-alias-label-secondary",
            "padding: 2px 4px 2px 44px",
            "Preview Notice",
            "Continue",
            "after_seq",
            "createMemoizedSessionsReader",
            "queueMicrotask",
            "passive: false",
            'role: "dialog"',
            '"aria-modal": "true"',
            'role: "separator"',
            ":focus-visible",
            "grid-template-rows: minmax(180px, 38%) minmax(0, 1fr)",
            "min-height: 160px",
            "white-space: nowrap; flex-shrink: 0",
            "--cantir-primary-ink: #042f2e",
        ):
            self.assertIn(slot_marker, client_src, f"Missing Direction B slot/UX marker: {slot_marker}")

        for retired_panel in ("cantir-builder", "cantir-security", "new ResizeObserver", "connection_uri", "duration_hours: hours"):
            self.assertNotIn(
                retired_panel,
                client_src,
                f"client.js must NOT contain retired/broken marker: {retired_panel}",
            )

        # 3. Security Lockdown, Red-Team & 4-Tier PEP markers MUST stay strictly intact (in clean Chinese UI)
        for sec_marker in (
            "只读安全沙箱已锁",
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

        # 4. Exact 11 seeded Chinese table labels & BU-aware Starter Prompt Cards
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
            "applyUiPack",
            "starter_prompts_by_bu",
            "Q4 营销预算压降 20% 怎么砍最保利润？",
            "为何电商报的营收与财务入账差距这么大？",
            "高价值会员权益口径与跨部门红线是什么？",
            "财务总账与营销台账有哪些入账异常？",
            "电商订单与售后表存在哪些数据异常？",
        ):
            self.assertIn(tbl_or_prompt, client_src, f"Missing 11-table / starter prompt marker: {tbl_or_prompt}")

        # 5. KB v2 Redesign + Decision Sidecar markers
        for kb_marker in (
            "📚 上线知识库",
            "📥 导入与治理",
            "🌐 跨部门共享库",
            "💼 财务部知识库",
            "🛒 电商部知识库",
            "/kb/catalog",
            "/kb/search",
            "/kb/graph",
            "include_fields",
            "expand_node_id",
            "/kb/assets",
            "source_upload_id",
            "发布为上线资产",
            "多模态统一元数据",
            "📊 目录与内容",
            "🕸 关联图谱",
            "🔀 上下游血缘",
            "📊 数据模型",
            "📖 业务词典",
            "🗂 文档与多模态",
            "历史版本",
            "元数据 JSON 与合规存证",
            "展开字段层",
            "显示边标注",
            "展开字段",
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
            "基线清洗表尚未编译完成或正在加载对账数据，暂不展示静态估算数值",
            "财务部口径确认",
            "电商部业务确认",
            "/kb/business-confirm",
            "/kb/final-approve",
            "合规存证详情",
            # Cross-BU Decision Sidecar + BOUND_CONTRACT Lock + Dual-Mode Export markers
            "🧭 跨部门决策",
            "/decisions/overview",
            "/decisions/simulate",
            "/decisions/sign",
            "/decisions/drift-check",
            "/export",
            "跨部门口径归因瀑布桥（DA）",
            "预算削减约束仿真器（DS）",
            "双部门会签与执行契约",
            "双十一退货率漂移守卫（Drift Guard）",
            "保护 CH4 私域",
            "保护 V5/V6 VIP",
            "✅ 已生效执行契约",
            "已绑定生效契约 · 需漂移熔断重开",
            "切换方案将作废已完成的单边签字，是否继续？",
            "📄 导出高管决策简报 (.md)",
            "📦 导出 AI 执行契约包 (.json)",
            "排名变化 (电商→财务)",
            "展开渠道投放明细与约束校验",
            "触发高危漂移熔断",
            "模拟双十一 49.5% 退货率冲击",
            "基线清洗表尚未编译完成，请先在「知识库 → 导入与治理」完成编译",
            "cumulative_wan",
            "net_recognized_rev_wan",
            "delta_vs_flat_cut",
            "strategy_summary_zh",
        ):
            self.assertIn(kb_marker, client_src, f"Missing KB/Decision marker: {kb_marker}")

        # 6. Org & Permissions 3 clean tabs, Pending Elevation Queue & SSE events
        for org_sync_marker in (
            "/org/overview",
            "/org/departments",
            "/org/personas",
            "/org/grants",
            "/approve",
            "/reject",
            "待审批提权队列",
            "✅ 批准（24h 脱敏授权）",
            "✕ 驳回",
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

        # 7. Zero undefined CSS className regression guard (prevents stripped CSS regressions!)
        js_part, css_part = client_src.split("stylesheets:", 1)
        used_cls: set[str] = set()
        for m in re.finditer(r'className:\s*(["`])(.*?)\1', js_part):
            for tok in re.findall(r"(cantir-[a-z0-9-]+|is-[a-z0-9-]+)", m.group(2)):
                if not tok.endswith("-") and tok != "cantir-md-h":
                    used_cls.add(tok)
        defined_cls = set(re.findall(r"\.(cantir-[a-z0-9-]+|is-[a-z0-9-]+)", css_part))
        self.assertEqual(
            sorted(used_cls - defined_cls),
            [],
            f"client.js renders undefined CSS classes: {sorted(used_cls - defined_cls)}",
        )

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

function createMockEnv({ pathname = "/bu/federation/", initialSession = [["cantir_pending_panel", "cantir-builder"]], hasPreviewNotice = true, silverReady = true, graph304Mode = false } = {}) {
  const origin = "http://127.0.0.1:8788";
  const fetchCalls = [];
  const navigatedTo = [];
  const windowListeners = new Map();
  const esInstances = [];
  const observers = [];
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

  const sessionMap = new Map(initialSession);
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
    constructor(cb) { this.cb = cb; this.target = null; this.disconnected = false; observers.push(this); }
    observe(target) { this.target = target; }
    disconnect() { this.disconnected = true; }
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
  let pendingGrants = [
    {
      request_id: "grt_pending_1",
      workspace_id: "ws_demo",
      table_name: "ecom_sku_supplier_cost",
      owner_bu: "ecom_bu",
      requester_bu: "fin_bu",
      access_tier: "ELEVATION_GATED",
      reason_zh: "财务 Q4 毛利复核申请脱敏成本分位区间",
      duration_hours: 24,
      status: "pending",
      audit_receipt_id: "aud_req_1",
      created_at: "2026-10-31T10:00:00Z",
    },
    {
      request_id: "grt_pending_2",
      workspace_id: "ws_demo",
      table_name: "ecom_sku_supplier_cost",
      owner_bu: "ecom_bu",
      requester_bu: "fin_bu",
      access_tier: "ELEVATION_GATED",
      reason_zh: "二次测试驳回路径申请",
      duration_hours: 12,
      status: "pending",
      audit_receipt_id: "aud_req_2",
      created_at: "2026-10-31T10:05:00Z",
    },
  ];
  let finKbConfirmed = false;
  let ecomKbConfirmed = false;
  let decisionAdj = {
    adjudication_id: "adj_q4_budget_cut_2026",
    workspace_id: "ws_demo",
    title_zh: "2026 Q4 预算削减 20% 跨部门协同执行契约",
    status: "PENDING_DUAL_SIGN",
    selected_scenario_id: "option_a_roi_protect",
    target_cut_pct: 0.20,
    fin_signed: false,
    fin_signed_by: null,
    fin_signed_at: null,
    fin_comment_zh: "",
    fin_receipt_id: null,
    ecom_signed: false,
    ecom_signed_by: null,
    ecom_signed_at: null,
    ecom_comment_zh: "",
    ecom_receipt_id: null,
    contract_id: null,
    contract_bound_at: null,
    frozen_budget_wan: 0.0,
    drift_reopen_reason_zh: "",
    evidence_view_hash: sha64,
    updated_at: "2026-10-31T12:00:00Z",
  };
  let driftState = {
    guard_id: "grd_q4_return_rate",
    status: "OK",
    breached: false,
    metric_name: "return_rate_pct",
    channel_id: "CH1",
    baseline_month: "2026-10",
    observed_month: "2026-11",
    threshold_pct: 35.0,
    baseline_value: 35.4,
    observed_value: 34.8,
    delta_pct_pts: -0.6,
    threshold_margin: -0.2,
    observation_source: "duckdb_silver_live",
    freeze_budget_wan: 60.0,
    reopen_adjudication: false,
    recommended_action_code: "CONTINUE_MONITORING",
    recommended_action: "退货率处于阈值内",
    channel_observations: [],
    evidence_ref: { contract_version_id: "baseline", view_hash: sha64, query_fingerprint: sha64, k_min: 10, fiscal_month: "2026-11", audit_receipt_id: "aud_dr_0" },
  };
  const makeCheck = (allPassed) => ({
    budget_target_met: true,
    protect_channels_satisfied: allPassed,
    protect_vip_tiers_satisfied: allPassed,
    single_channel_cap_satisfied: true,
    kol_accrual_accounted: true,
    v6_t30_exemption_accounted: true,
    all_passed: allPassed,
    violations: allPassed ? [] : ["受保护渠道 CH4（微信私域）遭到削减"],
  });
  const makeScenarios = (cutPct) => ({
    fiscal_month: "2026-10",
    target_cut_pct: cutPct,
    target_cut_wan: Number((1140 * cutPct).toFixed(2)),
    protect_channels: ["CH4"],
    protect_vip_tiers: ["V5", "V6"],
    max_single_channel_cut_pct: 0.45,
    baseline_spend_wan: 1140.0,
    baseline_gmv_wan: 3200.0,
    baseline_net_rev_wan: 2190.0,
    baseline_cm2_wan: 224.0,
    baseline_net_roi: 1.92,
    recommended_scenario_id: "option_a_roi_protect",
    recommendation_rationale_zh: "方案 A 兼顾 V5/V6 VIP 留存、CH4 私域零削减与达人坑位解约优先。",
    items: [
      {
        scenario_id: "flat_cut",
        label_zh: "一刀切方案",
        strategy_summary_zh: "全渠道等比例均削，破坏高毛利私域与 V5/V6 VIP 留存。",
        is_recommended: false,
        before_total_spend_wan: 1140.0,
        after_total_spend_wan: Number((1140 * (1 - cutPct)).toFixed(2)),
        total_spend_cut_wan: Number((1140 * cutPct).toFixed(2)),
        achieved_cut_pct: Number((cutPct * 100).toFixed(2)),
        projected_gmv_wan: 2680.0,
        delta_gmv_wan: -520.0,
        projected_net_rev_wan: 1860.0,
        delta_net_rev_wan: -330.0,
        projected_cm2_wan: 137.8,
        delta_cm2_wan: -86.2,
        projected_net_roi: 2.04,
        kol_accrual_unwound_wan: 28.0,
        v6_t30_exemption_reserve_wan: 12.4,
        delta_vs_flat_cut: { delta_gmv_wan: 0.0, delta_net_rev_wan: 0.0, delta_cm2_wan: 0.0, delta_net_roi: 0.0 },
        constraints_checked: makeCheck(false),
        allocations: [],
      },
      {
        scenario_id: "option_a_roi_protect",
        label_zh: "方案 A · ROI 与核心客群保护",
        strategy_summary_zh: "优先压降抖音低效坑位与高退货投放，全额保护 CH4 私域与 V5/V6 VIP。",
        is_recommended: true,
        before_total_spend_wan: 1140.0,
        after_total_spend_wan: Number((1140 * (1 - cutPct)).toFixed(2)),
        total_spend_cut_wan: Number((1140 * cutPct).toFixed(2)),
        achieved_cut_pct: Number((cutPct * 100).toFixed(2)),
        projected_gmv_wan: 2810.0,
        delta_gmv_wan: -390.0,
        projected_net_rev_wan: 1962.0,
        delta_net_rev_wan: -228.0,
        projected_cm2_wan: 206.24,
        delta_cm2_wan: -17.76,
        projected_net_roi: 2.15,
        kol_accrual_unwound_wan: 64.0,
        v6_t30_exemption_reserve_wan: 12.4,
        delta_vs_flat_cut: { delta_gmv_wan: 130.0, delta_net_rev_wan: 102.0, delta_cm2_wan: 68.44, delta_net_roi: 0.11 },
        constraints_checked: makeCheck(true),
        allocations: [
          { channel_id: "CH1", before_spend_wan: 540.0, after_spend_wan: 340.0, cut_pct: 37.0, projected_cm2_wan: 42.0 },
          { channel_id: "CH4", before_spend_wan: 80.0, after_spend_wan: 80.0, cut_pct: 0.0, projected_cm2_wan: 180.0 },
        ],
      },
      {
        scenario_id: "option_b_profit_max",
        label_zh: "方案 B · 净利优先",
        strategy_summary_zh: "按边际贡献毛利最大化压缩高退货渠道，允许单渠道达上限。",
        is_recommended: false,
        before_total_spend_wan: 1140.0,
        after_total_spend_wan: Number((1140 * (1 - cutPct)).toFixed(2)),
        total_spend_cut_wan: Number((1140 * cutPct).toFixed(2)),
        achieved_cut_pct: Number((cutPct * 100).toFixed(2)),
        projected_gmv_wan: 2765.0,
        delta_gmv_wan: -435.0,
        projected_net_rev_wan: 1979.0,
        delta_net_rev_wan: -211.0,
        projected_cm2_wan: 216.7,
        delta_cm2_wan: -7.3,
        projected_net_roi: 2.17,
        kol_accrual_unwound_wan: 70.0,
        v6_t30_exemption_reserve_wan: 12.4,
        delta_vs_flat_cut: { delta_gmv_wan: 85.0, delta_net_rev_wan: 119.0, delta_cm2_wan: 78.9, delta_net_roi: 0.13 },
        constraints_checked: makeCheck(true),
        allocations: [],
      },
      {
        scenario_id: "option_c_gmv_floor",
        label_zh: "方案 C · 规模底线",
        strategy_summary_zh: "在预算约束下最小化表观 GMV 回落，兼顾私域零削减。",
        is_recommended: false,
        before_total_spend_wan: 1140.0,
        after_total_spend_wan: Number((1140 * (1 - cutPct)).toFixed(2)),
        total_spend_cut_wan: Number((1140 * cutPct).toFixed(2)),
        achieved_cut_pct: Number((cutPct * 100).toFixed(2)),
        projected_gmv_wan: 2860.0,
        delta_gmv_wan: -340.0,
        projected_net_rev_wan: 1945.0,
        delta_net_rev_wan: -245.0,
        projected_cm2_wan: 195.3,
        delta_cm2_wan: -28.7,
        projected_net_roi: 2.13,
        kol_accrual_unwound_wan: 52.0,
        v6_t30_exemption_reserve_wan: 12.4,
        delta_vs_flat_cut: { delta_gmv_wan: 180.0, delta_net_rev_wan: 85.0, delta_cm2_wan: 57.5, delta_net_roi: 0.09 },
        constraints_checked: makeCheck(true),
        allocations: [],
      },
    ],
    constraints_checked: {
      flat_cut: makeCheck(false),
      option_a_roi_protect: makeCheck(true),
      option_b_profit_max: makeCheck(true),
      option_c_gmv_floor: makeCheck(true),
    },
    evidence_ref: { contract_version_id: "baseline", view_hash: sha64, query_fingerprint: sha64, k_min: 10, fiscal_month: "2026-10", audit_receipt_id: "aud_ds_1" },
  });
  let currentScenarios = makeScenarios(0.20);
  const sampleWaterfall = {
    fiscal_month: "2026-10",
    revenue_bridge: [
      { step_id: "ecom_gmv", label_zh: "电商支付 GMV（去重 + UTC+8 校准）", step_kind: "start", delta_wan: 3200.0, cumulative_wan: 3200.0, share_of_start_pct: 100.0, note_zh: "" },
      { step_id: "platform_coupon", label_zh: "平台及商家补贴优惠券冲减", step_kind: "deduction", delta_wan: -220.0, cumulative_wan: 2980.0, share_of_start_pct: -6.88, note_zh: "" },
      { step_id: "pre_ship_cancel_7d", label_zh: "发货前 7 天取消与秒退", step_kind: "deduction", delta_wan: -340.0, cumulative_wan: 2640.0, share_of_start_pct: -10.63, note_zh: "" },
      { step_id: "ecom_valid_sales", label_zh: "电商有效成交（Valid Orders）", step_kind: "subtotal", delta_wan: 2640.0, cumulative_wan: 2640.0, share_of_start_pct: 82.5, note_zh: "" },
      { step_id: "post_delivery_return_t8_t21", label_zh: "签收后 T+8..T+21 跨期退货冲回", step_kind: "deduction", delta_wan: -390.0, cumulative_wan: 2250.0, share_of_start_pct: -12.19, note_zh: "" },
      { step_id: "in_transit_deferral_3d", label_zh: "月末 3 天在途发货递延（UTC+8 截止）", step_kind: "deduction", delta_wan: -60.0, cumulative_wan: 2190.0, share_of_start_pct: -1.88, note_zh: "" },
      { step_id: "fin_net_recognized_revenue", label_zh: "财务 ASC 606 净确收（Net Recognized Revenue）", step_kind: "end", delta_wan: 2190.0, cumulative_wan: 2190.0, share_of_start_pct: 68.44, note_zh: "" },
    ],
    marketing_bridge: [
      { step_id: "ecom_direct_ad_spend", label_zh: "电商广告后台直投消耗", step_kind: "start", delta_wan: 1000.0, cumulative_wan: 1000.0, share_of_start_pct: 100.0, note_zh: "" },
      { step_id: "fin_kol_agency_accruals", label_zh: "财务权责补计（达人固定坑位费与代理服务费）", step_kind: "addition", delta_wan: 140.0, cumulative_wan: 1140.0, share_of_start_pct: 14.0, note_zh: "" },
      { step_id: "fin_total_accrued_mktg", label_zh: "财务全口径权责营销费", step_kind: "end", delta_wan: 1140.0, cumulative_wan: 1140.0, share_of_start_pct: 114.0, note_zh: "" },
    ],
    ecom_gmv_wan: 3200.0,
    ecom_valid_order_wan: 2640.0,
    fin_net_recognized_rev_wan: 2190.0,
    ecom_direct_ad_spend_wan: 1000.0,
    fin_kol_accrual_wan: 140.0,
    fin_accrued_mktg_wan: 1140.0,
    ecom_gmv_roi: 3.20,
    fin_net_roi: 1.92,
    roi_illusion_gap: -1.28,
    cogs_platform_reverse_wan: 826.0,
    pre_mktg_gross_margin_wan: 1364.0,
    cm2_margin_wan: 224.0,
    v6_t30_exemption_impact: {
      v6_gmv_wan: 480.0,
      v6_sample_count: 1200,
      observed_late_clawback_t22_t28_wan: 8.5,
      historical_late_clawback_rate_pct: 2.58,
      estimated_v6_t30_exemption_reserve_wan: 12.4,
      accounting_treatment_zh: "V6 黑金装备官享有 T+30 退货豁免权益；主收入桥按 T+21 对账，另单列备付敞口 ¥12.40万。",
    },
    ranking_inversion_detected: true,
    suppressed_bucket_count: 0,
    all_suppressed: false,
    channels: [
      {
        channel_id: "CH1", channel_name: "Douyin Live", channel_name_zh: "抖音直播", sample_count: 14000,
        gmv_wan: 1380.0, platform_coupon_wan: -110.0, pre_ship_cancel_7d_wan: -160.0, valid_order_wan: 1110.0,
        post_delivery_return_t8_t21_wan: -260.0, total_return_t21_wan: -420.0, in_transit_deferral_3d_wan: -40.0,
        net_recognized_rev_wan: 810.0, direct_ad_spend_wan: 445.0, kol_accrual_wan: 95.0, accrued_mktg_wan: 540.0,
        cogs_platform_reverse_wan: 360.0, pre_mktg_gross_margin_wan: 450.0, cm2_margin_wan: -90.0,
        return_rate_pct: 30.43, gmv_roi: 3.10, net_roi: 1.50, ecom_rank: 2, fin_rank: 4, rank_shift: -2,
      },
      {
        channel_id: "CH4", channel_name: "WeChat Private Domain", channel_name_zh: "微信私域", sample_count: 5200,
        gmv_wan: 420.0, platform_coupon_wan: -10.0, pre_ship_cancel_7d_wan: -10.0, valid_order_wan: 400.0,
        post_delivery_return_t8_t21_wan: -8.0, total_return_t21_wan: -18.0, in_transit_deferral_3d_wan: -2.0,
        net_recognized_rev_wan: 390.0, direct_ad_spend_wan: 80.0, kol_accrual_wan: 0.0, accrued_mktg_wan: 80.0,
        cogs_platform_reverse_wan: 130.0, pre_mktg_gross_margin_wan: 260.0, cm2_margin_wan: 180.0,
        return_rate_pct: 4.29, gmv_roi: 5.25, net_roi: 4.88, ecom_rank: 1, fin_rank: 1, rank_shift: 0,
      },
    ],
    evidence_ref: { contract_version_id: "baseline", view_hash: sha64, query_fingerprint: sha64, k_min: 10, fiscal_month: "2026-10", audit_receipt_id: "aud_da_1" },
  };
  const sampleUploads = [
    { upload_id: "up_memo_1", filename: "q4_vip_memo.md", bu_id: "ecom_bu", access_tier: "SHARED_CONTRACT", row_count: 0, snippet: "# Q4 VIP 备忘", description: "Q4 VIP 备忘" },
  ];
  const sampleConnections = [
    { connection_id: "conn_1", name: "电商分析只读库", adapter_kind: "clickhouse_http", bu_id: "ecom_bu", host: "127.0.0.1", database: "qinglan_analytics", status_zh: "只读就绪" },
  ];

  async function mockFetch(url, opts) {
    const method = (opts && opts.method) || "GET";
    const body = opts && opts.body ? JSON.parse(opts.body) : null;
    const reqHeaders = (opts && opts.headers) || {};
    const path = url.split("?")[0];
    fetchCalls.push({ url, path, method, body, headers: reqHeaders });

    const okJson = (obj, status = 200, extraHeaders = {}) => ({
      ok: status >= 200 && status < 300,
      status,
      headers: { get: (k) => extraHeaders[String(k).toLowerCase()] || null },
      text: async () => (status === 304 ? "" : JSON.stringify(obj)),
    });
    const notModified = (etag) => ({
      ok: false,
      status: 304,
      headers: { get: (k) => (String(k).toLowerCase() === "etag" ? etag : null) },
      text: async () => "",
    });
    const ifNoneMatch = reqHeaders["If-None-Match"] || reqHeaders["if-none-match"] || null;

    if (path === "/api/cantir/bootstrap") {
      return okJson({
        workspace_id: "ws_demo",
        enterprise_name: "Qinglan Outdoor (青岚轻户外)",
        total_rows: 505600,
        ui_pack: {
          pack_id: "qinglan_outdoor",
          table_labels_zh: { custom_pack_table: "动态场景词典测试表" },
          column_labels_zh: {},
          channel_labels_zh: {},
          audit_tool_labels_zh: {},
          starter_prompts_by_bu: {
            fin_bu: [
              { id: "fin-pack-1", badge: "财务体检", title: "财务总账与营销台账有哪些入账异常？", prompt: "请检查财务收入确认总账与营销补计台账的格式及跨期异常。" },
            ],
          },
        },
      });
    }
    if (path === "/api/workspaces/ws_demo") {
      return okJson({ workspace_id: "ws_demo", enterprise_name: "Qinglan Outdoor (青岚轻户外)", seeded: true, silver_ready: silverReady, total_rows: 505600, business_units: [] });
    }
    if (path === "/api/workspaces/ws_demo/sources") {
      return okJson({ workspace_id: "ws_demo", sources: sampleSources });
    }
    if (path === "/api/workspaces/ws_demo/kb/catalog") {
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
        inbox_uploads: sampleUploads,
        inbox_tables: sampleSources,
      });
    }
    if (path.startsWith("/api/workspaces/ws_demo/kb/assets/") && method === "GET") {
      const aid = path.split("/kb/assets/")[1];
      if (aid === "kba_missing_404") {
        return okJson({ code: "asset_not_found", message_zh: "未找到对应知识资产或当前身份无权访问" }, 404);
      }
      return okJson({
        asset: {
          asset_id: aid, library_scope: "ecom_bu", asset_kind: "glossary", lifecycle: "active_kb",
          title_zh: "远程按需拉取的 VIP 专属口径", summary_zh: "按需详情", content_md: "# 完整正文\n- V6 享 T+30 退货豁免",
          mime_type: "text/markdown", media_svg: "", access_tier: "SHARED_CONTRACT", owner_bu: "ecom_bu",
          bound_tables: ["ods_ch_order_events_raw"], bound_fields: ["vip_tier"], keywords: ["V6"],
          metadata_json: { asset_kind: "glossary" }, version: "v1.0.0",
        },
      });
    }
    if (path.startsWith("/api/workspaces/ws_demo/decisions/") && path.endsWith("/export") && method === "GET") {
      const mode = url.includes("mode=context_pack") ? "context_pack" : "brief";
      if (decisionAdj.status !== "BOUND_CONTRACT" && decisionAdj.status !== "REOPENED_DRIFT") {
        return okJson({ code: "decision_not_exportable", message_zh: "仅已生效或熔断重开契约支持导出" }, 409);
      }
      return okJson({
        workspace_id: "ws_demo",
        adjudication_id: decisionAdj.adjudication_id,
        contract_id: decisionAdj.contract_id || "ctr_q4_2026",
        status: decisionAdj.status,
        mode,
        filename: mode === "brief" ? "cantir-brief-adj_q4_budget_cut_2026.md" : "cantir-context-pack-adj_q4_budget_cut_2026.json",
        content_type: mode === "brief" ? "text/markdown;charset=utf-8" : "application/json;charset=utf-8",
        content: mode === "brief" ? "# 高管决策简报\n方案 A 已生效" : { contract_id: "ctr_q4_2026", mode: "context_pack" },
        memory_md: "# Cantir Decision Memory",
        export_sha256: sha64,
        audit_receipt_id: "aud_exp_1",
      });
    }
    if (url.startsWith("/api/workspaces/ws_demo/decisions/overview")) {
      return okJson({
        workspace_id: "ws_demo",
        workspace_revision: 3,
        silver_ready: silverReady,
        waterfall: silverReady ? sampleWaterfall : null,
        scenarios: silverReady ? currentScenarios : null,
        drift_guard: silverReady ? driftState : null,
        adjudications: [decisionAdj],
        pending_grants: [],
      });
    }
    if (url.startsWith("/api/workspaces/ws_demo/decisions/simulate") && method === "POST") {
      currentScenarios = makeScenarios(body.target_cut_pct || 0.20);
      return okJson({ scenarios: currentScenarios, waterfall: sampleWaterfall, audit_receipt_id: "aud_sim_1" });
    }
    if (url.startsWith("/api/workspaces/ws_demo/decisions/sign") && method === "POST") {
      const effBu = (body && body.actor_bu) || (url.match(/actor_bu=([^&]+)/) || [])[1] || "";
      if (effBu !== body.side) {
        return okJson({ code: "decision_sign_bu_mismatch", message: "仅对应部门身份可签署本部门会签" }, 403);
      }
      if (body.side === "fin_bu") decisionAdj = { ...decisionAdj, status: "FIN_SIGNED", selected_scenario_id: body.scenario_id || decisionAdj.selected_scenario_id, fin_signed: true, fin_receipt_id: "aud_sign_fin" };
      if (body.side === "ecom_bu") decisionAdj = { ...decisionAdj, status: "ECOM_SIGNED", selected_scenario_id: body.scenario_id || decisionAdj.selected_scenario_id, ecom_signed: true, ecom_receipt_id: "aud_sign_ecom" };
      if (decisionAdj.fin_signed && decisionAdj.ecom_signed) decisionAdj = { ...decisionAdj, status: "BOUND_CONTRACT", contract_id: "ctr_q4_2026" };
      return okJson({ adjudication: decisionAdj, audit_receipt_id: body.side === "fin_bu" ? "aud_sign_fin" : "aud_sign_ecom" });
    }
    if (url.startsWith("/api/workspaces/ws_demo/decisions/drift-check") && method === "POST") {
      driftState = {
        ...driftState,
        status: "DRIFT_BREACH_HIGH",
        breached: true,
        observed_value: body.observed_override_pct || 49.5,
        freeze_budget_wan: 60.0,
        recommended_action: "双十一退货率达 49.5%，自动冻结 ¥60万 预算并重开会签",
      };
      decisionAdj = { ...decisionAdj, status: "REOPENED_DRIFT", fin_signed: false, ecom_signed: false };
      return okJson({ drift_guard: driftState, adjudication: decisionAdj, audit_receipt_id: "aud_drift_1" });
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
      const isFinScope = url.includes("library_scope=fin_bu");
      if (graph304Mode) {
        const etag = `W/"rev-3-${isFinScope ? "fin" : "all"}-${hasFields ? "40" : "22"}"`;
        if (ifNoneMatch === etag) {
          return notModified(etag);
        }
        const targetCount = isFinScope ? 8 : (hasFields ? 40 : 22);
        const nodes = Array.from({ length: targetCount }, (_, i) => ({
          id: i < 22 ? `node_${i}` : `field:tbl:f_${i}`,
          kind: i < 22 ? (i === 0 ? "department" : "source_table") : "field",
          label_zh: i < 22 ? `节点_${i}` : `field_${i}`,
          subtitle_zh: isFinScope ? "财务库" : "全局库",
          owner_bu: isFinScope ? "fin_bu" : "ecom_bu",
          library_scope: isFinScope ? "fin_bu" : "shared",
          access_tier: "SHARED_CONTRACT",
          locked: false,
          bound_fields: [],
          metadata_json: {},
        }));
        return okJson({
          workspace_id: "ws_demo",
          include_fields: hasFields,
          nodes,
          edges: [],
          stats: { node_count: nodes.length, edge_count: 0, model_count: 1, glossary_count: 1, doc_count: 1, table_count: isFinScope ? 7 : 21, field_count: hasFields && !isFinScope ? 18 : 0 },
        }, 200, { etag });
      }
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
    if (path === "/api/workspaces/ws_demo/kb/assets" && method === "POST") {
      const created = { asset_id: "kba_custom_1", workspace_id: "ws_demo", lifecycle: "active_kb", version: "v1.0.0", metadata_json: { asset_kind: body.asset_kind }, ...body };
      glossaryAssets = [...glossaryAssets, created];
      return okJson(created, 201);
    }
    if (path === "/api/workspaces/ws_demo/uploads" && method === "POST") {
      return okJson({ upload_id: "up_1", filename: body.filename, table_name: body.filename.endsWith(".csv") ? "upload_promo" : null, row_count: body.filename.endsWith(".csv") ? 2 : 0 }, 201);
    }
    if (path === "/api/workspaces/ws_demo/org/overview") {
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
          { persona_id: "persona_ecom_admin", display_name: "许瑶", title_zh: "电商权限管理员", dept_id: "ecom_bu", actor_bu: "ecom_bu", actor_role: "org_admin", scope_summary_zh: "电商部跨部门脱敏提权审批" },
          { persona_id: "persona_kb_admin", display_name: "陆沉", title_zh: "知识库管理员", dept_id: "federation_mediator", actor_bu: "federation_mediator", actor_role: "kb_admin", scope_summary_zh: "知识库双边确认后终审入库" },
          { persona_id: "persona_fed_officer", display_name: "林岚", title_zh: "数据治理官", dept_id: "federation_mediator", actor_bu: "federation_mediator", actor_role: "federation_mediator", scope_summary_zh: "跨部门聚合治理" },
        ],
        grants: activeGrants,
        pending_grants: pendingGrants,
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
    if (path.startsWith("/api/workspaces/ws_demo/org/grants/") && (path.endsWith("/approve") || path.endsWith("/reject")) && method === "POST") {
      const effBu = (url.match(/actor_bu=([^&]+)/) || [])[1] || "";
      const effRole = (url.match(/actor_role=([^&]+)/) || [])[1] || "";
      const isApprove = path.endsWith("/approve");
      const gid = path.split("/org/grants/")[1].split("/")[0];
      const pg = pendingGrants.find((x) => x.request_id === gid);
      if (!pg) return okJson({ code: "grant_not_found", message_zh: "未找到待审批申请" }, 404);
      if (effRole !== "org_admin" || effBu !== pg.owner_bu || effBu === pg.requester_bu) {
        return okJson({ code: "approver_forbidden", message_zh: "仅资源归属部门 org_admin 且非申请方可审批" }, 403);
      }
      if ("duration_hours" in (body || {}) || "reason_zh" in (body || {})) {
        return okJson({ code: "extra_forbidden", detail: "Use ttl_hours/reason matching GrantDecisionRequest" }, 422);
      }
      pendingGrants = pendingGrants.filter((x) => x.request_id !== gid);
      if (isApprove) {
        activeGrants = [...activeGrants, { grant_id: gid, target_table: pg.table_name, grantee_bu: pg.requester_bu, granted_by: body.approver_name || effBu, reason_zh: pg.reason_zh, status: "active" }];
      }
      return okJson({ grant_id: gid, status: isApprove ? "ACTIVE" : "REVOKED", ttl_hours: body.ttl_hours || 24 }, 200);
    }
    if (path === "/api/workspaces/ws_demo/connections" && method === "POST") {
      if ("connection_uri" in (body || {}) || body.port === 0 || !body.database || body.readonly_mode !== true) {
        return okJson({ code: "extra_forbidden", detail: "DbConnectionCreateRequest requires database, host, readonly_mode=true, no connection_uri/port=0" }, 422);
      }
      const conn = { connection_id: "conn_new_1", name: body.name, adapter_kind: body.adapter_kind, host: body.host, port: body.port ?? null, database: body.database, bu_id: body.bu_id, readonly_mode: true, status: "connected" };
      sampleConnections.push(conn);
      return okJson(conn, 201);
    }
    if (path === "/api/workspaces/ws_demo/org/grants" && method === "POST") {
      if (body.target_table === "ods_ch_order_events_raw") {
        return okJson({ code: "private_never_cross_cannot_elevate", message: "绝密不跨境禁止提权", detail: { audit_receipt_id: "aud_deny_priv" } }, 403);
      }
      const g = { grant_id: "grt_1", target_table: body.target_table, grantee_bu: body.grantee_bu, granted_by: body.granted_by, reason_zh: body.reason_zh, status: "active" };
      activeGrants = [g];
      return okJson(g, 201);
    }
    if (path === "/api/workspaces/ws_demo/org/grants/grt_1" && method === "DELETE") {
      activeGrants = activeGrants.map((g) => ({ ...g, status: "revoked" }));
      return okJson({ grant_id: "grt_1", status: "revoked" }, 200);
    }
    if (path.startsWith("/api/workspaces/ws_demo/org/processes/") && path.endsWith("/warm") && method === "POST") {
      return okJson({ bu_slug: "finance", status: "running" }, 200);
    }
    if (path.endsWith("/preview")) {
      if (url.includes("actor_role=bu_analyst") && url.includes("ods_ch_order_events_raw")) {
        return okJson({
          code: "policy_denied", message_zh: "跨部门 403 拦截", receipt_id: "rcpt_403",
          requested_tier: "PRIVATE_NEVER_CROSS", owner_bu: "ecom_bu", table_name: "ods_ch_order_events_raw",
        }, 403);
      }
      return okJson({
        workspace_id: "ws_demo", table_name: "fin_recognized_rev_gl", stage: url.includes("stage=silver") ? "silver" : "raw",
        access_tier: "BOUNDARY_AGGREGATE", total_rows: 24000,
        columns: [{ name: "fiscal_month", dtype: "VARCHAR" }],
        rows: [{ fiscal_month: "2026-10" }],
        dirty_highlights: [],
        receipt_id: "rcpt_ok_1",
      });
    }
    if (path === "/api/workspaces/ws_demo/kb/pipeline") {
      return okJson({
        workspace_id: "ws_demo", steps: [], uploads: sampleUploads, connections: sampleConnections,
        schema_draft: { ...sampleDraft, fin_confirmed: finKbConfirmed, ecom_confirmed: ecomKbConfirmed },
        business_review: { pushed: true, pushed_sha256: sha64, fin_confirmed: finKbConfirmed, ecom_confirmed: ecomKbConfirmed, confirmations: [] },
        final_approval: { unlocked: finKbConfirmed && ecomKbConfirmed, approved: false, silver_ready: silverReady, schema_locked: true, business_confirmed: finKbConfirmed && ecomKbConfirmed },
        kb_entries: sampleEntries,
        selected_tables: ["ods_ch_order_events_raw", "fin_recognized_rev_gl"],
      });
    }
    if (path === "/api/workspaces/ws_demo/kb/entries") {
      return okJson({ workspace_id: "ws_demo", entries: [...sampleEntries, ...archivedEntries], active_entries: sampleEntries, archived_versions: archivedEntries });
    }
    if (path.includes("/kb/entries/") && path.endsWith("/view-data")) {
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
    if (path.includes("/kb/entries/") && path.endsWith("/views") && method === "POST") {
      const v = { view_id: "view_custom_1", ...body, is_builtin: false };
      savedCustomViews = [v];
      return okJson(v, 201);
    }
    if (path.includes("/views/view_custom_1") && method === "DELETE") {
      savedCustomViews = [];
      return okJson({ view_id: "view_custom_1", deleted: true }, 200);
    }
    if (path === "/api/workspaces/ws_demo/kb/canvas-tables" && method === "PUT") {
      if (!["user_drag", "ai_agent"].includes(body && body.source)) {
        return okJson({ code: "validation_error", message_zh: "source 必须为 user_drag 或 ai_agent" }, 422);
      }
      if ((body.tables || []).includes("fin_company_pnl")) {
        return okJson({ code: "private_table_canvas_forbidden", message_zh: "绝密不跨境表禁止加入跨部门共享画布" }, 403);
      }
      return okJson({ workspace_id: "ws_demo", tables: body.tables, updated_at: "2026-10-01T12:00:00Z" });
    }
    if (path === "/api/workspaces/ws_demo/cleansing/inspect" && method === "POST") {
      const qBu = (url.match(/actor_bu=([^&]+)/) || [])[1] || "";
      if (qBu && body && body.bu_id && qBu !== body.bu_id) return okJson({ code: "actor_bu_conflict", message_zh: "actor_bu 不一致" }, 400);
      return okJson({ workspace_id: "ws_demo", bu_id: body.bu_id, report: { report_id: "rep_1", bu_id: body.bu_id, anomaly_count: 3, anomalies: [] } });
    }
    if (path === "/api/workspaces/ws_demo/cleansing/propose" && method === "POST") {
      const qBu = (url.match(/actor_bu=([^&]+)/) || [])[1] || "";
      if (qBu && body && body.bu_id && qBu !== body.bu_id) return okJson({ code: "actor_bu_conflict", message_zh: "actor_bu 不一致" }, 400);
      return okJson({ plan_id: `plan_${body.bu_id}`, bu_id: body.bu_id, version: 1, status: "compiled", plan_sha256: sha64 });
    }
    if (path === "/api/workspaces/ws_demo/cleansing/plans" && method === "GET") {
      return okJson({
        workspace_id: "ws_demo",
        plans: [{
          plan_id: "plan_ecom_1", bu_id: "ecom_bu", version: 1, status: "compiled", plan_sha256: sha64,
          spec: {
            rules: [{ rule_id: "r1", table_name: "ods_ch_order_events_raw", description: "订单金额由分统一换算为元并去除重复版本" }],
            dry_run_deltas: [{ metric_name: "ecom_gmv_wan", fiscal_month: "2026-10", naive_value_wan: 3420, cleaned_value_wan: 3200, delta_wan: -220 }],
            quarantine_preview_rows: 1280,
            stripped_restricted_columns: ["user_phone"],
          },
          compiled_result: { quarantine_row_count: 1280 },
        }],
      });
    }
    if (path.includes("/clone-draft") && method === "POST") {
      return okJson({ schema_draft: { ...sampleDraft, version: 2, status: "draft" }, selected_tables: ["fin_recognized_rev_gl"] });
    }
    if (path === "/api/workspaces/ws_demo/kb/business-confirm" && method === "POST") {
      const effBu = (url.match(/actor_bu=([^&]+)/) || [])[1] || "";
      const effRole = (url.match(/actor_role=([^&]+)/) || [])[1] || "";
      if (effRole === "super_admin" || effBu !== body.actor_bu) {
        return okJson({ code: "kb_confirm_bu_mismatch", message_zh: "双部门独立口径确认禁止代签" }, 403);
      }
      if (body.actor_bu === "fin_bu") finKbConfirmed = true;
      if (body.actor_bu === "ecom_bu") ecomKbConfirmed = true;
      return okJson({ fin_confirmed: finKbConfirmed, ecom_confirmed: ecomKbConfirmed, final_approval_unlocked: finKbConfirmed && ecomKbConfirmed });
    }
    if (path === "/api/workspaces/ws_demo/kb/super-admin-quick-confirm") {
      return okJson({ code: "endpoint_retired", message_zh: "已移除超管代签接口" }, 404);
    }
    if (path === "/api/workspaces/ws_demo/kb/final-approve" && method === "POST") {
      const effRole = (body && body.actor_role) || "";
      if (effRole !== "kb_admin") {
        return okJson({ code: "final_approve_role_forbidden", message_zh: "仅知识库管理员 (kb_admin) 可执行终审发布入库" }, 403);
      }
      return okJson({ entry: { ...sampleEntries[0], entry_id: "kbe_new_1", version: "v1.0.1" }, audit_receipt: { receipt_id: "aud_fin_1" } });
    }
    if (path === "/api/workspaces/ws_demo/redteam/probe" && method === "POST") {
      return okJson({ probe_kind: body.probe_kind, http_status: 403, leaked_rows: 0, receipt: { receipt_id: "aud_rt_1" } });
    }
    if (path === "/api/workspaces/ws_demo/audit-receipts") {
      return okJson({
        workspace_id: "ws_demo",
        receipts: [{ receipt_id: "aud_1", created_at: "2026-10-01T10:00:00Z", bu_id: "fin_bu", actor_role: "bu_analyst", tool_name: "preview", tool_label_zh: "源表只读样本预览", target_resource: "ods_ch_order_events_raw", resource_label_zh: "电商订单流水原表", requested_tier: "PRIVATE_NEVER_CROSS", decision: "deny", reason_code: "cross_bu_private_denied", detail: "已拦截", detail_zh: "跨部门读取电商用户隐私已被网关拦截" }],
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
    querySelectorAll: (sel) => (sel === '[role="dialog"]' && hasPreviewNotice ? [mockPreviewDialog] : []),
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

  let useMemoCalls = 0;
  const mockReact = {
    Fragment: Symbol("Fragment"),
    Component: class Component { constructor(p) { this.props = p; this.state = {}; } },
    createElement(type, props, ...children) { return { type, props: { ...(props || {}), children } }; },
    useState: (init) => [typeof init === "function" ? init() : init, () => {}],
    useEffect: () => {},
    useMemo: (fn, deps) => { useMemoCalls += 1; assert(Array.isArray(deps), "useMemo must pass explicit dependency array"); return fn(); },
    useCallback: (fn, deps) => { assert(Array.isArray(deps), "useCallback must pass explicit dependency array"); return fn; },
    useRef: (init) => ({ current: init }),
    useSyncExternalStore: (_sub, getSnap) => getSnap(),
  };

  function renderTree(node, depth = 0) {
    if (node == null || typeof node === "boolean" || typeof node === "string" || typeof node === "number") return node;
    if (Array.isArray(node)) return node.map((c) => renderTree(c, depth + 1));
    if (depth > 48) return node;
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
    store, modExports, registeredSlots, fetchCalls, navigatedTo, esInstances, observers, mockLayout,
    sessionStorage, mockTextarea, bodyClasses, cssVars, mockCenterCol, document, sampleUploads, docAssets, renderTree,
    getPreviewNoticeClicked: () => previewNoticeClicked,
    getSendBtnClicked: () => sendBtnClicked,
    getStartSessionCalls: () => startSessionCalls,
    getUseMemoCalls: () => useMemoCalls,
    getLayoutActivePanelId: () => layoutActivePanelId,
    cleanup: () => effectCleanups.forEach((fn) => fn()),
  };
}

const extractText = (node) => {
  if (node == null || typeof node === "boolean") return "";
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(extractText).join(" ");
  if (node.renderedChildren) return extractText(node.renderedChildren);
  return "";
};

const findElements = (node, pred, out = []) => {
  if (node == null || typeof node !== "object") return out;
  if (Array.isArray(node)) {
    for (const item of node) findElements(item, pred, out);
    return out;
  }
  if (pred(node)) out.push(node);
  if (node.renderedChildren) findElements(node.renderedChildren, pred, out);
  return out;
};

(async () => {
  const env = createMockEnv({ pathname: "/bu/federation/" });
  await new Promise((r) => setImmediate(r));
  await new Promise((r) => setImmediate(r));

  // 1. 3 sidebar.panellist entries (kb + decision + org), ZERO main slot hijacks!
  const bySlot = (name) => env.registeredSlots.filter((s) => s.meta.name === name);
  assert.strictEqual(bySlot("main").length, 0, "Direction B must NOT hijack dsh mainPanel");
  assert.deepStrictEqual(bySlot("sidebar.panellist").map((s) => s.meta.id).sort(), ["cantir-decision", "cantir-kb", "cantir-org"]);
  assert.deepStrictEqual(bySlot("sidebar.panellist.trailing").map((s) => s.meta.id).sort(), ["cantir-decision", "cantir-kb", "cantir-org"]);
  assert.strictEqual(bySlot("sidebar.workspaces").length, 1);
  assert.strictEqual(bySlot("sidebar.footer.action").length, 1);
  assert.strictEqual(bySlot("conversation.header.leading").length, 1);
  assert.strictEqual(bySlot("conversation.hero.frame").length, 1);
  assert.strictEqual(bySlot("shell.overlay").length, 1);
  assert.strictEqual(env.document.title, "Cantir · 跨部门企业知识库与协同决策工作台", "document.title must update immediately on load");

  // 2. Boot with stale legacy cantir-builder clears it + Preview Notice dismissed AND dialogObserver NOT left observing body!
  let snap = env.store.getSnapshot();
  assert.strictEqual(snap.sidecarPanel, null, "Boot with invalid legacy panel must land cleanly in pure Chat");
  assert.strictEqual(env.sessionStorage.getItem("cantir_pending_panel"), null, "Stale cantir_pending_panel must be cleared on boot");
  assert.strictEqual(env.getPreviewNoticeClicked(), true, "Preview Notice must be auto-dismissed");
  const activeBodyObservers = env.observers.filter((o) => o.target === env.document.body && !o.disconnected);
  assert.strictEqual(activeBodyObservers.length, 0, "dialogObserver MUST NOT remain active on document.body after Preview Notice dismissal!");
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

  // 3b. P0 FIX: Kill Runaway `audit-receipts` Infinite Loop & SSE Replay Storm!
  const auditCallsBeforeStorm = env.fetchCalls.filter((c) => c.url.includes("/audit-receipts")).length;
  const pipeCallsBeforeStorm = env.fetchCalls.filter((c) => c.url.includes("/kb/pipeline")).length;
  for (let i = 0; i < 40; i += 1) {
    env.esInstances[0].emitEvent("policy_audit_receipt", {
      seq: i + 1, created_at: "2020-01-01T00:00:00Z", payload: { decision: "allow" },
    });
    env.esInstances[0].emitEvent("kb_pipeline_updated", {
      seq: i + 100, created_at: "2020-01-01T00:00:00Z", payload: {},
    });
    env.esInstances[0].emitEvent("silver_views_compiled", {
      seq: i + 200, created_at: "2020-01-01T00:00:00Z", payload: {},
    });
  }
  // Also emit 15 LIVE audit events while Org sidecar is CLOSED -> MUST update counters incrementally with ZERO GET /audit-receipts!
  const totalBeforeLive = env.store.getSnapshot().auditTotalCount;
  for (let i = 0; i < 15; i += 1) {
    env.esInstances[0].emitEvent("policy_audit_receipt", {
      seq: 500 + i, created_at: new Date(Date.now() + 3000).toISOString(), payload: { decision: i % 3 === 0 ? "deny" : "allow" },
    });
  }
  await new Promise((r) => setImmediate(r));
  assert.strictEqual(
    env.fetchCalls.filter((c) => c.url.includes("/audit-receipts")).length,
    auditCallsBeforeStorm,
    "Historical replay storm + live audit events while Org closed MUST fire ZERO GET /audit-receipts requests!"
  );
  assert.strictEqual(
    env.fetchCalls.filter((c) => c.url.includes("/kb/pipeline")).length,
    pipeCallsBeforeStorm,
    "Historical kb_pipeline_updated / silver_views_compiled replay storm MUST NOT spam GET /kb/pipeline!"
  );
  assert.strictEqual(env.store.getSnapshot().auditTotalCount, totalBeforeLive + 15, "Live audit events should update sidebar badge counts incrementally");

  // 3c. P0 FIX: Collision-Free Obsidian Graph Layout (ZERO AABB pill overlaps across dense 18-node graph with fields!)
  const denseNodes = [
    { id: "dept:fed", kind: "department", label_zh: "跨部门协同" },
    { id: "dept:fin", kind: "department", label_zh: "财务部" },
    { id: "dept:ecom", kind: "department", label_zh: "电商部" },
    { id: "m1", kind: "data_model", label_zh: "渠道与商品主数据标准库" },
    { id: "m2", kind: "data_model", label_zh: "财务收入确认与退货口径规范" },
    ...Array.from({ length: 7 }, (_, i) => ({
      id: `t${i}`, kind: "source_table", owner_bu: i < 4 ? "ecom_bu" : "fin_bu", label_zh: `企业核心业务数据源表名称_${i + 1}`, locked: i === 0,
    })),
    { id: "g1", kind: "glossary", label_zh: "V5/V6高价值客群分级定义" },
    { id: "g2", kind: "glossary", label_zh: "财务全口径营销费补计口径" },
    { id: "d1", kind: "doc_multimodal", label_zh: "全渠道履约与数据流转架构图" },
    ...Array.from({ length: 6 }, (_, i) => ({ id: `f${i}`, kind: "field", label_zh: `field_metric_${i}` })),
  ];
  const denseEdges = Array.from({ length: 6 }, (_, i) => ({ id: `ef${i}`, source: "t0", target: `f${i}`, kind: "has_field" }));
  const layoutRes = env.modExports.__computeGraphBaseLayout(denseNodes, denseEdges);
  for (let a = 0; a < denseNodes.length; a += 1) {
    for (let b = a + 1; b < denseNodes.length; b += 1) {
      const idA = denseNodes[a].id;
      const idB = denseNodes[b].id;
      const p1 = layoutRes.pos[idA];
      const p2 = layoutRes.pos[idB];
      const d1 = layoutRes.dims[idA];
      const d2 = layoutRes.dims[idB];
      const overlapX = Math.abs(p2.x - p1.x) < (d1.w + d2.w) / 2 + 20;
      const overlapY = Math.abs(p2.y - p1.y) < (d1.h + d2.h) / 2 + 16;
      assert(!(overlapX && overlapY), `Graph pills overlapped: ${idA} vs ${idB}`);
    }
  }
  assert(layoutRes.bounds.w >= 960 && layoutRes.bounds.h >= 520, "Dynamic graph bounds must fit all layers cleanly");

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

  // 7. Full-Text Search, Obsidian Graph, Asset Publish, 1-Click Upload Promote (`source_upload_id`) & Multimodal Upload
  const searchRes = await env.store.searchKb("V5 V6 VIP");
  assert.strictEqual(searchRes.hits[0].asset_id, "kba_glossary_vip_v5_v6");
  assert(env.fetchCalls.some((c) => c.url.includes("/kb/graph") && c.url.includes("include_fields=false")));
  await env.store.expandGraphNode("table:ods_ch_order_events_raw");
  assert(env.fetchCalls.some((c) => c.url.includes("expand_node_id=table%3Aods_ch_order_events_raw")));
  assert.strictEqual(env.store.getSnapshot().kbGraph.stats.field_count, 1);

  const promoted = await env.store.promoteUploadToAsset(env.sampleUploads[0]);
  assert.strictEqual(promoted.ok, true);
  assert(
    env.fetchCalls.some((c) => c.path === "/api/workspaces/ws_demo/kb/assets" && c.url.includes("actor_bu=") && c.body && c.body.source_upload_id === "up_memo_1"),
    "1-click upload promote MUST pass source_upload_id and actor params to POST /kb/assets"
  );
  const svgUp = await env.store.uploadFile({ filename: "flow.svg", content_text: "<svg></svg>", bu_id: "ecom_bu", kind: "auto", description: "架构图", access_tier: "SHARED_CONTRACT" });
  assert.strictEqual(svgUp.ok, true);

  // 8. SSE History Replay Guard + ALL 5 Live `kb_ui_focus` Fixes (explicit stage, remote asset fetch, graph flags, security, decision!)
  env.store.closeSidecar();
  assert.strictEqual(env.store.getSnapshot().sidecarPanel, null);
  env.esInstances[0].emitEvent("kb_ui_focus", {
    seq: 10,
    created_at: "2020-01-01T00:00:00Z",
    payload: { view: "studio", step: 1, highlight_table: "ods_ch_order_events_raw", message_zh: "历史回放" },
  });
  assert.strictEqual(env.store.getSnapshot().sidecarPanel, null, "Historical SSE replay must NEVER jolt open sidecar!");

  // 8a. Explicit stage="silver" with step: 2 MUST map to Stage ② (`builderStage === 2`) AND load stage=silver (not raw!)
  const prevBeforeFocus = env.fetchCalls.length;
  env.esInstances[0].emitEvent("kb_ui_focus", {
    seq: 201,
    created_at: new Date(Date.now() + 2000).toISOString(),
    payload: { view: "studio", step: 2, stage: "silver", highlight_table: "fin_recognized_rev_gl", message_zh: "核验清洗后财务视图" },
  });
  assert.strictEqual(env.store.getSnapshot().builderStage, 2, "kb_ui_focus(step=2) MUST focus Stage ② (清洗与元数据草案)");
  assert(
    env.fetchCalls.slice(prevBeforeFocus).some((c) => c.url.includes("/sources/fin_recognized_rev_gl/preview") && c.url.includes("stage=silver")),
    "kb_ui_focus with explicit stage=silver and step=2 MUST load stage=silver!"
  );

  // 8b. Remote highlight_asset_id missing from local catalog fetches `/kb/assets/{id}` (unwrapping KbAssetDetailResponse { asset }) & handles view="kb"!
  env.esInstances[0].emitEvent("kb_ui_focus", {
    seq: 202,
    created_at: new Date(Date.now() + 2000).toISOString(),
    payload: { view: "kb", asset_id: "kba_remote_vip", highlight_asset_id: "kba_remote_vip", library_scope: "all", message_zh: "定位远端 VIP 词典" },
  });
  await new Promise((r) => setImmediate(r));
  assert.strictEqual(env.store.getSnapshot().sidecarPanel, "cantir-kb", "kb_ui_focus(view='kb') must open cantir-kb Sidecar");
  assert(env.fetchCalls.some((c) => c.url.includes("/kb/assets/kba_remote_vip")), "Missing highlight_asset_id must fetch /kb/assets/{id}");
  assert.strictEqual(env.store.getSnapshot().selectedKbItem.id, "kba_remote_vip");
  assert(env.store.getSnapshot().fetchedAssetsById.kba_remote_vip, "Wrapped { asset } response must populate fetchedAssetsById");

  // 8c. Graph focus respects include_fields + expand_node_id + highlight_node_id
  env.esInstances[0].emitEvent("kb_ui_focus", {
    seq: 203,
    created_at: new Date(Date.now() + 2000).toISOString(),
    payload: { view: "kb_library", tab: "graph", include_fields: true, expand_node_id: "table:ods_ch_order_events_raw", highlight_node_id: "asset:kba_glossary_vip_v5_v6", message_zh: "AI 正在查阅 VIP 分级图谱" },
  });
  assert.strictEqual(env.store.getSnapshot().sidecarPanel, "cantir-kb");
  assert.strictEqual(env.store.getSnapshot().kbViewTab, "graph");
  assert.strictEqual(env.store.getSnapshot().graphIncludeFields, true);
  assert.strictEqual(env.store.getSnapshot().graphSelectedNodeId, "asset:kba_glossary_vip_v5_v6");

  // 8d. view="security" -> Org audit tab; view="security" + org_tab="matrix" -> Org matrix tab; view="decision" -> Decision Sidecar!
  env.esInstances[0].emitEvent("kb_ui_focus", {
    seq: 204,
    created_at: new Date(Date.now() + 2000).toISOString(),
    payload: { view: "security", org_tab: "matrix", message_zh: "打开待审批提权队列" },
  });
  assert.strictEqual(env.store.getSnapshot().sidecarPanel, "cantir-org");
  assert.strictEqual(env.store.getSnapshot().orgTab, "matrix", "kb_ui_focus(view='security', org_tab='matrix') MUST open Org matrix tab");

  env.esInstances[0].emitEvent("kb_ui_focus", {
    seq: 2041,
    created_at: new Date(Date.now() + 2000).toISOString(),
    payload: { view: "security", message_zh: "演练跨部门权限拦截" },
  });
  assert.strictEqual(env.store.getSnapshot().sidecarPanel, "cantir-org");
  assert.strictEqual(env.store.getSnapshot().orgTab, "audit");

  env.esInstances[0].emitEvent("kb_ui_focus", {
    seq: 205,
    created_at: new Date(Date.now() + 2000).toISOString(),
    payload: { view: "decision", sub_view: "scenarios", scenario_id: "option_a_roi_protect", message_zh: "AI 已完成 20% 预算削减约束仿真" },
  });
  await new Promise((r) => setImmediate(r));
  assert.strictEqual(env.store.getSnapshot().sidecarPanel, "cantir-decision", "kb_ui_focus(view='decision') must open cantir-decision Sidecar!");
  assert.strictEqual(env.store.getSnapshot().decisionFocusSection, "scenarios", "kb_ui_focus(view='decision', sub_view='scenarios') must focus scenarios section!");
  assert.strictEqual(env.store.getSnapshot().decisionScenarioId, "option_a_roi_protect");

  // 8e. NEW `🧭 跨部门决策` Sidecar Full Flow (Real Pydantic Waterfall + Channel + Nested Delta + Strict Dual-BU Sign-off + Drift Guard + BOUND_CONTRACT badge clear!)
  const overlaySlot = bySlot("shell.overlay")[0];
  const decisionTrailingSlot = bySlot("sidebar.panellist.trailing").find((s) => s.meta.id === "cantir-decision");
  let decTree = env.renderTree({ type: overlaySlot.comp, props: {} });
  let decText = extractText(decTree);
  assert(decText.includes("AI 同屏联动：AI 已完成 20% 预算削减约束仿真"), "aiFocusBanner must render visibly inside Sidecar");
  // (a) Real Pydantic WaterfallStep (cumulative_wan + delta_wan), ChannelWaterfallRow (net_recognized_rev_wan), BudgetScenarioResult (delta_vs_flat_cut + strategy_summary_zh)
  assert(decText.includes("¥3,200万") && decText.includes("¥2,980万") && decText.includes("¥2,640万") && decText.includes("¥2,190万"), "Decision Waterfall must render real cumulative_wan Revenue Bridge");
  assert(decText.includes("-220万") && decText.includes("-340万") && decText.includes("-390万") && decText.includes("-60万"), "Decision Waterfall must render real delta_wan Revenue deductions");
  assert(decText.includes("¥1,000万") && decText.includes("¥1,140万") && decText.includes("+140万"), "Decision Waterfall must render real cumulative_wan + delta_wan Marketing Bridge");
  assert(!decText.includes("¥0万"), "Waterfall MUST NEVER render ¥0万 when cumulative_wan is populated!");
  const wfBars = findElements(decTree, (n) => n.props && typeof n.props.className === "string" && n.props.className.includes("cantir-wf-fill"));
  const barWidths = wfBars.map((b) => b.props && b.props.style && b.props.style.width);
  assert(barWidths.includes("100%") && barWidths.includes("68%"), `Waterfall bar widths must be proportional (got ${JSON.stringify(barWidths)})`);
  assert(decText.includes("¥810万") && decText.includes("¥390万"), "Channel table must read net_recognized_rev_wan (never blank)");
  assert(decText.includes("方案 A · ROI 与核心客群保护") && decText.includes("推荐"), "Decision Simulator must compare scenarios side-by-side");
  assert(decText.includes("+68.44万 vs 一刀切") && decText.includes("净确收 +102.00万"), "Scenario card must render nested delta_vs_flat_cut.delta_cm2_wan & delta_net_rev_wan");
  assert(decText.includes("优先压降抖音低效坑位与高退货投放"), "Scenario card must render strategy_summary_zh");

  await env.store.simulateBudgetScenarios({ target_cut_pct: 0.25, protect_ch4: true, protect_vip: true });
  assert(env.fetchCalls.some((c) => c.url.startsWith("/api/workspaces/ws_demo/decisions/simulate") && c.url.includes("actor_bu=") && c.body.target_cut_pct === 0.25));

  // (d) Strict Dual-BU Sign-off Gating: super_admin MUST NOT sign directly and MUST see 1-click switch helper buttons!
  const superSignFin = await env.store.signDecisionContract("adj_q4_budget_cut_2026", "option_a_roi_protect", "fin_bu");
  assert.strictEqual(superSignFin.ok, false, "super_admin MUST be blocked from directly signing fin_bu");
  assert.strictEqual(superSignFin.status, 403);
  const superSignEcom = await env.store.signDecisionContract("adj_q4_budget_cut_2026", "option_a_roi_protect", "ecom_bu");
  assert.strictEqual(superSignEcom.ok, false, "super_admin MUST be blocked from directly signing ecom_bu");
  assert.strictEqual(superSignEcom.status, 403);
  decTree = env.renderTree({ type: overlaySlot.comp, props: {} });
  decText = extractText(decTree);
  assert.strictEqual(findElements(decTree, (n) => n.props && n.props["data-cantir-sign-side"]).length, 0, "super_admin MUST NOT render any direct sign button");
  assert(decText.includes("切换至 💼 财务部（周远）会签") && decText.includes("切换至 🛒 电商部（苏禾）会签"), "super_admin MUST see 1-click switch-to-BU sign helper buttons");

  // Click the 1-click Finance switch helper button -> switches persona to fin_bu & persists cantir-decision!
  const finSwitchBtn = findElements(decTree, (n) => n.props && n.props["data-cantir-switch-sign-side"] === "fin_bu")[0];
  assert(finSwitchBtn && typeof finSwitchBtn.props.onClick === "function", "Finance switch helper button must have onClick");
  await finSwitchBtn.props.onClick();
  assert.strictEqual(env.store.getSnapshot().activePersonaId, "persona_fin_bp");
  assert.strictEqual(env.sessionStorage.getItem("cantir_pending_panel"), "cantir-decision");
  await env.store.refreshDecisions(true);

  // Single-side Finance sign MUST NOT enact contract; Ecom side renders switch button!
  const finSignOk = await env.store.signDecisionContract("adj_q4_budget_cut_2026", "option_a_roi_protect", "fin_bu");
  assert.strictEqual(finSignOk.ok, true, "Finance BP must be allowed to sign fin_bu side");
  decTree = env.renderTree({ type: overlaySlot.comp, props: {} });
  decText = extractText(decTree);
  assert(decText.includes("单边已签 · 待另一部门会签"), "Single-side Finance sign MUST NOT complete contract");
  assert(!decText.includes("✅ 已生效执行契约"), "Single-side sign must not render enacted badge");
  assert(decText.includes("切换至 🛒 电商部（苏禾）会签"), "Finance BP must see 1-click switch helper for Ecom side");

  // Switch to Ecom Ops & sign second independent side -> enacts `✅ 已生效执行契约`!
  await env.store.selectPersona("persona_ecom_ops");
  await env.store.refreshDecisions(true);
  const ecomSignOk = await env.store.signDecisionContract("adj_q4_budget_cut_2026", "option_a_roi_protect", "ecom_bu");
  assert.strictEqual(ecomSignOk.ok, true, "Ecom Ops must be allowed to sign ecom_bu side");
  decText = extractText(env.renderTree({ type: overlaySlot.comp, props: {} }));
  assert(decText.includes("✅ 已生效执行契约") && decText.includes("ctr_q4_2026"), "Dual-BU independent sign-off must transition cleanly to 已生效执行契约");

  // (e) Double-11 49.5% Drift Guard Shock -> Freezes ¥60万, sets `漂移` danger nav badge & Reopens Sign-off (REOPENED_DRIFT)!
  await env.store.runDriftCheck({ observed_month: "2026-11", threshold_pct: 35.0, observed_override_pct: 49.5 });
  decText = extractText(env.renderTree({ type: overlaySlot.comp, props: {} }));
  assert(decText.includes("触发高危漂移熔断") && decText.includes("冻结 ¥60万 预算并重开会签") && decText.includes("熔断重开会签"), "Drift shock must render red breach & reopen sign-off");
  let decBadgeNode = env.renderTree({ type: decisionTrailingSlot.comp, props: { wide: true } });
  assert.strictEqual(extractText(decBadgeNode), "漂移", "Active drift breach must display 漂移 nav badge");
  assert(decBadgeNode.props.className.includes("is-danger"), "Active drift breach nav badge must carry is-danger class");

  // Re-sign BOTH BUs into BOUND_CONTRACT while historical drift_guard.breached === true -> MUST CLEAR `漂移` nav badge & breach alert!
  await env.store.selectPersona("persona_fin_bp");
  await env.store.refreshDecisions(true);
  await env.store.signDecisionContract("adj_q4_budget_cut_2026", "option_a_roi_protect", "fin_bu");
  const afterFinResignText = extractText(env.renderTree({ type: overlaySlot.comp, props: {} }));
  assert(afterFinResignText.includes("✓ 已会签"), "Finance side must display ✓ 已会签 immediately after re-signing post-drift");
  await env.store.selectPersona("persona_ecom_ops");
  await env.store.refreshDecisions(true);
  await env.store.signDecisionContract("adj_q4_budget_cut_2026", "option_a_roi_protect", "ecom_bu");
  assert.strictEqual(env.store.getSnapshot().decisionsOverview.drift_guard.breached, true, "Historical drift_guard.breached remains true");
  assert.strictEqual(env.store.getSnapshot().decisionsOverview.adjudications[0].status, "BOUND_CONTRACT");
  decBadgeNode = env.renderTree({ type: decisionTrailingSlot.comp, props: { wide: true } });
  assert.strictEqual(extractText(decBadgeNode), "已签", "BOUND_CONTRACT MUST clear 漂移 nav badge to 已签 even when historical drift_guard.breached === true");
  assert(!decBadgeNode.props.className.includes("is-danger"), "Cleared nav badge must NOT carry is-danger class");
  decText = extractText(env.renderTree({ type: overlaySlot.comp, props: {} }));
  assert(decText.includes("✅ 已生效执行契约") && decText.includes("✅ 熔断已重签解除"), "Re-signed BOUND_CONTRACT must clear breach state");
  assert(!decText.includes("🔴 熔断重开会签") && !decText.includes("🔴 高危漂移熔断"), "Re-signed BOUND_CONTRACT must NOT retain red breach banners");

  // Restore super_admin persona for subsequent Org/KB tests in `env`
  await env.store.selectPersona("persona_super_admin");
  await env.store.refreshDecisions(true);

  // 9. Org `4 级权限矩阵 (N)` Badge Count + Zero Dev Jargon Sweep + Super-Admin Gating + PEP Cache Invalidation
  env.store.openSidecar("cantir-org", { orgTab: "audit" });
  await env.store.runRedteamProbe("finance_read_ecom_pii");
  const orgAuditText = extractText(env.renderTree({ type: overlaySlot.comp, props: {} }));
  assert(orgAuditText.includes("4 级权限矩阵 (2)"), "4 级权限矩阵 badge MUST display permission_matrix.length (2), NEVER (0)!");
  for (const forbiddenUiText of ["sqlite_fts5_bm25", "DuckDB", "HTTP 403", "Lockdown Active", "local-simulated-bu-actor", "finance_read_ecom_pii", "多形态"]) {
    assert(!orgAuditText.includes(forbiddenUiText), `Rendered Org Audit UI leaked dev jargon: ${forbiddenUiText}`);
  }
  assert(orgAuditText.includes("越权拦截") && orgAuditText.includes("部门分析师"), "Audit log must map decision & role to plain Chinese");

  // Switch to Finance BP -> PEP cache cleared, super-admin creation buttons HIDDEN, and auto-navigates to /bu/finance/!
  env.store.openSidecar("cantir-kb", { kbLifecycle: "active", kbViewTab: "graph" });
  await new Promise((r) => setImmediate(r));
  assert.strictEqual(env.store.getSnapshot().kbGraph.nodes.find((n) => n.id === "table:ods_ch_order_events_raw").locked, false);
  env.store.setKbViewTab("catalog");
  env.store.closeSidecar();
  const graphCallsBeforeSwitch = env.fetchCalls.filter((c) => c.url.includes("/kb/graph")).length;
  await env.store.selectPersona("persona_fin_bp");
  assert(env.navigatedTo.includes("/bu/finance/"), "Picking Finance BP while on Federation must navigate to /bu/finance/ for Chat↔Sidecar coherence");
  assert.strictEqual(env.store.getSnapshot().kbGraph, null, "selectPersona must clear cached kbGraph");
  assert.strictEqual(env.store.getSnapshot().kbViewData, null, "selectPersona must clear cached kbViewData");
  assert.strictEqual(env.store.getSnapshot().decisionsOverview, null, "selectPersona must clear cached decisionsOverview");

  // Verify non-super-admin does NOT see `+ 新建业务部门` / `+ 新增成员`!
  env.store.openSidecar("cantir-org", { orgTab: "members" });
  const finOrgMembersText = extractText(env.renderTree({ type: overlaySlot.comp, props: {} }));
  assert(!finOrgMembersText.includes("+ 新建业务部门"), "Non-super-admin must NOT see + 新建业务部门");
  assert(!finOrgMembersText.includes("+ 新增成员"), "Non-super-admin must NOT see + 新增成员");

  // Verify Finance BP blocked from switching to Ecommerce workspace!
  const navCountBeforeForbidden = env.navigatedTo.length;
  await env.store.switchDepartmentWorkspace("ecommerce");
  assert.strictEqual(env.navigatedTo.length, navCountBeforeForbidden, "Finance BP must NOT be allowed to switch to Ecommerce workspace");

  // Reopen graph as Finance BP -> refetches with fin_bu PEP scope
  env.store.openSidecar("cantir-kb", { kbLifecycle: "active", kbViewTab: "graph" });
  await new Promise((r) => setImmediate(r));
  const finGraphCalls = env.fetchCalls.slice(graphCallsBeforeSwitch).filter((c) => c.url.includes("/kb/graph") && c.url.includes("actor_bu=fin_bu") && c.url.includes("actor_role=bu_analyst"));
  assert(finGraphCalls.length >= 1, "Reopening graph after persona switch must refetch with fin_bu PEP scope");
  assert.strictEqual(env.store.getSnapshot().kbGraph.nodes.find((n) => n.id === "table:ods_ch_order_events_raw").locked, true);

  // Regression (b): fin_bu library empty active_models[] must NOT leak shared models + Catalog Rail toggle renders!
  env.store.setKbViewTab("catalog");
  await env.store.setKbLibraryScope("fin_bu");
  const finCatalogText = extractText(env.renderTree({ type: overlaySlot.comp, props: {} }));
  assert(finCatalogText.includes("📊 数据模型 (0)"), "fin_bu library must display 0 data models when active_models is empty");
  assert(finCatalogText.includes("财务全口径营销费补计口径"), "fin_bu library must render its Finance glossary asset");
  assert(!finCatalogText.includes("渠道与商品主数据标准库"), "fin_bu library must NOT leak shared models via fallback");
  assert(finCatalogText.includes("收起目录") || finCatalogText.includes("切换目录"), "Catalog rail toggle must always be accessible");
  assert(!finCatalogText.includes("sqlite_fts5_bm25") && !finCatalogText.includes("DuckDB"), "Rendered KB UI must contain zero dev jargon");
  await env.store.setKbLibraryScope("all");

  // 9b. 403 Shield + 4-Tier Elevation Grants + Custom View CRUD + Clone/Approve
  assert.strictEqual(env.store.getSnapshot().superAdminMode, false);
  assert.strictEqual(env.store.getSnapshot().previewTable, "fin_recognized_rev_gl");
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
  // Negative assertions: superAdminQuickConfirm is DELETED; super_admin MUST be blocked from Step-3 BU confirm AND non-kb_admin final approve!
  assert.strictEqual(env.store.superAdminQuickConfirm, undefined, "superAdminQuickConfirm proxy-sign helper MUST be deleted");
  const superConfirmDeny = await env.store.confirmBusiness("fin_bu", "approved");
  assert.strictEqual(superConfirmDeny.ok, false, "super_admin MUST be blocked from confirmBusiness");
  assert.strictEqual(superConfirmDeny.status, 403);
  const superFinalApproveDeny = await env.store.finalApproveKb();
  assert.strictEqual(superFinalApproveDeny.status, 403, "super_admin MUST send true actor_role (NOT mapped to kb_admin) and fail 403 on finalApproveKb");
  assert(
    env.fetchCalls.some((c) => c.path === "/api/workspaces/ws_demo/kb/final-approve" && c.body && c.body.actor_role === "super_admin"),
    "finalApproveKb MUST send true actor_role=super_admin without silently spoofing kb_admin"
  );
  // Step-3 BU buttons MUST be disabled for super_admin!
  env.store.openSidecar("cantir-kb", { kbLifecycle: "inbox" });
  env.store.setBuilderStage(3);
  const superStep3Tree = env.renderTree({ type: overlaySlot.comp, props: {} });
  const superStep3ConfirmBtns = findElements(superStep3Tree, (n) => n.props && n.props["data-cantir-kb-confirm-bu"]);
  assert.strictEqual(superStep3ConfirmBtns.length, 2, "Step-3 must render both fin_bu and ecom_bu confirm buttons");
  assert(superStep3ConfirmBtns.every((b) => b.props.disabled === true), "super_admin MUST have BOTH Step-3 BU confirm buttons disabled");
  // Independent dual-BU confirmation + kb_admin final approval succeeds!
  await env.store.selectPersona("persona_fin_bp");
  assert.strictEqual((await env.store.confirmBusiness("fin_bu", "approved")).ok, true, "Finance BP confirms fin_bu side");
  await env.store.selectPersona("persona_ecom_ops");
  assert.strictEqual((await env.store.confirmBusiness("ecom_bu", "approved")).ok, true, "Ecom Ops confirms ecom_bu side");
  await env.store.selectPersona("persona_kb_admin");
  assert.strictEqual((await env.store.finalApproveKb()).ok, true, "kb_admin finalApproveKb succeeds after dual-BU independent confirmation");
  await env.store.selectPersona("persona_super_admin");

  // 10. Full recursive render smoke across ALL slots, ALL 3 sidecars, ALL views, ALL tabs, Lightbox & Identity Popover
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
      env.store.setLightboxAsset(env.docAssets[0]);
      env.renderTree({ type: s.comp, props: {} });
      env.store.setLightboxAsset(null);
      for (const tab of ["graph", "lineage"]) {
        env.store.setKbViewTab(tab);
        env.renderTree({ type: s.comp, props: {} });
      }
      env.store.setKbLifecycle("inbox");
      for (const st of [1, 2, 3]) {
        env.store.setBuilderStage(st);
        const inboxTree = env.renderTree({ type: s.comp, props: {} });
        if (st === 3) {
          const step3LoadingText = extractText(inboxTree);
          assert(
            step3LoadingText.includes("基线清洗表尚未编译完成或正在加载对账数据，暂不展示静态估算数值") && !step3LoadingText.includes("3,200"),
            "KB Inbox Step-3 must render blocked/pending notice while decisionsOverview is still loading"
          );
          await env.store.refreshDecisions(true);
          const step3LiveText = extractText(env.renderTree({ type: s.comp, props: {} }));
          assert(
            step3LiveText.includes("实时引擎核算") && step3LiveText.includes("¥3,200万") && step3LiveText.includes("¥2,640万") && step3LiveText.includes("¥2,190万"),
            "KB Inbox Step-3 must render live backend waterfall values once silver_ready=true"
          );
        }
      }
      env.store.openSidecar("cantir-decision");
      env.renderTree({ type: s.comp, props: {} });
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

  // 11. P0 FIX: Department Workspace switch PERSISTS open Sidecar panel/tab/asset in sessionStorage & restores seamlessly on load!
  env.store.openSidecar("cantir-kb", { kbLifecycle: "active", kbViewTab: "graph" });
  await env.store.switchDepartmentWorkspace("finance", "fin_bu");
  assert.strictEqual(env.sessionStorage.getItem("cantir_pending_panel"), "cantir-kb", "BU switch MUST persist open Sidecar panel!");
  const persistedState = JSON.parse(env.sessionStorage.getItem("cantir_pending_state") || "{}");
  assert.strictEqual(persistedState.kbViewTab, "graph", "BU switch MUST persist active tab inside cantir_pending_state!");
  assert.strictEqual(env.navigatedTo[env.navigatedTo.length - 1], "/bu/finance/");
  env.cleanup();

  // 12. P0 FIX: Fresh boot on `/bu/finance/` with (a) restored Sidecar AND (b) incompatible Ecom persona auto-recovered + Dynamic Finance Hero!
  const finEnv = createMockEnv({
    pathname: "/bu/finance/",
    initialSession: [
      ["cantir_active_persona_id", "persona_ecom_ops"], // impossible Finance + Ecom combo!
      ["cantir_pending_panel", "cantir-decision"],
      ["cantir_pending_state", JSON.stringify({ decisionScenarioId: "option_b_profit_max" })],
    ],
  });
  await new Promise((r) => setImmediate(r));
  await new Promise((r) => setImmediate(r));
  assert.strictEqual(finEnv.store.getSnapshot().activePersonaId, "persona_fin_bp", "Impossible Finance workspace + Ecom persona MUST auto-recover to Finance BP!");
  assert.strictEqual(finEnv.store.getSnapshot().sidecarPanel, "cantir-decision", "Valid cantir_pending_panel MUST restore seamlessly on load!");
  assert.strictEqual(finEnv.store.getSnapshot().decisionScenarioId, "option_b_profit_max", "cantir_pending_state MUST restore exact sub-state!");
  assert.strictEqual(finEnv.sessionStorage.getItem("cantir_pending_panel"), null, "Restored cantir_pending_panel must be cleared AFTER restoring!");
  const finHeroSlot = finEnv.registeredSlots.find((s) => s.meta.name === "conversation.hero.frame");
  const finHeroText = extractText(finEnv.renderTree({ type: finHeroSlot.comp, props: { hero: true, children: [] } }));
  assert(finHeroText.includes("💼 财务部") && finHeroText.includes("财务总账与营销台账有哪些入账异常？"), "Finance Hero must show dynamic Finance badge & ui_pack/executive Finance starter prompts!");
  // Picking Ecom persona while on /bu/finance/ MUST automatically navigate to /bu/ecommerce/ WITHOUT firing wasted pre-nav /sources or /kb/catalog calls!
  const callsBeforeCrossNav = finEnv.fetchCalls.length;
  await finEnv.store.selectPersona("persona_ecom_ops");
  assert.strictEqual(finEnv.navigatedTo[0], "/bu/ecommerce/", "Switching to Ecom persona on /bu/finance/ MUST auto-navigate to /bu/ecommerce/!");
  const wastedPreNavCalls = finEnv.fetchCalls.slice(callsBeforeCrossNav).filter((c) => c.path === "/api/workspaces/ws_demo/sources" || c.path === "/api/workspaces/ws_demo/kb/catalog");
  assert.strictEqual(wastedPreNavCalls.length, 0, "selectPersona MUST NOT fire wasted refreshSources/refreshKbCatalog before cross-BU navigation!");
  // Switching back to super_admin on /bu/finance/ MUST navigate cleanly back to /bu/federation/!
  await finEnv.store.selectPersona("persona_super_admin");
  assert.strictEqual(finEnv.navigatedTo[1], "/bu/federation/", "Switching to super_admin on /bu/finance/ MUST navigate back to /bu/federation/!");
  finEnv.cleanup();

  // 13. Custom department sharing `dsh_bu_scope` (`ecom_bu` vs `dept_supply`) gets ONLY ONE `当前空间` highlight!
  const ecomEnv = createMockEnv({
    pathname: "/bu/ecommerce/",
    initialSession: [["cantir_active_persona_id", "persona_super_admin"], ["cantir_active_dept_id", "ecom_bu"]],
  });
  await new Promise((r) => setImmediate(r));
  await new Promise((r) => setImmediate(r));
  ecomEnv.store.openSidecar("cantir-org", { orgTab: "members" });
  const ecomOrgSlot = ecomEnv.registeredSlots.find((s) => s.meta.name === "shell.overlay");
  const ecomOrgText = extractText(ecomEnv.renderTree({ type: ecomOrgSlot.comp, props: {} }));
  const currentBadges = (ecomOrgText.match(/当前空间/g) || []).length;
  assert.strictEqual(currentBadges, 1, `Expected exactly 1 '当前空间' badge for shared dsh_bu_scope, got ${currentBadges}`);
  // Visible asset count for Finance BP (shared=6, fin_bu=2, ecom_bu=1, all=9) MUST clamp to 8!
  const finVisible = ecomEnv.modExports.__computeVisibleLibraryCounts(
    { library_scope: "fin_bu", library_counts: { all: 9, shared: 6, fin_bu: 2, ecom_bu: 1 } },
    ["all", "shared", "fin_bu"],
    0
  );
  assert.strictEqual(finVisible.all, 8, "Visible '全部' count for Finance BP must reflect permitted scopes (8, not 9)");
  // Verify useMemo was invoked with explicit deps inside ObsidianGraphCanvas!
  assert(env.getUseMemoCalls() > 0, "ObsidianGraphCanvas must memoize layout via React.useMemo");
  // Verify Finance persona CANNOT sign Ecom side of Decision contract!
  await ecomEnv.store.selectPersona("persona_fin_bp");
  const crossSign = await ecomEnv.store.signDecisionContract("adj_q4_budget_cut_2026", "option_a_roi_protect", "ecom_bu");
  assert.strictEqual(crossSign.ok, false, "Finance persona must be blocked from signing Ecom side");
  assert.strictEqual(crossSign.status, 403);
  ecomEnv.cleanup();

  // 14. Regression (b): URL-keyed `{ etag, data }` 304 round-trip for `include_fields=false -> true -> false` AND `setKbLibraryScope` + `revisionByKey`!
  const cacheEnv = createMockEnv({ pathname: "/bu/federation/", graph304Mode: true });
  await new Promise((r) => setImmediate(r));
  await new Promise((r) => setImmediate(r));
  cacheEnv.store.openSidecar("cantir-kb", { kbLifecycle: "active", kbViewTab: "graph" });
  await new Promise((r) => setImmediate(r));
  assert.strictEqual(cacheEnv.store.getSnapshot().kbGraph.nodes.length, 22, "Initial include_fields=false graph must have 22 nodes");

  // Toggle include_fields=true -> 200 with 40 nodes
  await cacheEnv.store.refreshKbGraph(true, null);
  assert.strictEqual(cacheEnv.store.getSnapshot().kbGraph.nodes.length, 40, "include_fields=true graph must have 40 nodes");

  // Toggle back to include_fields=false -> sends If-None-Match, server returns HTTP 304 empty body -> MUST restore exact 22-node graph!
  const callsBefore304 = cacheEnv.fetchCalls.length;
  await cacheEnv.store.refreshKbGraph(false, null);
  const backCall = cacheEnv.fetchCalls.slice(callsBefore304).find((c) => c.url.includes("/kb/graph") && c.url.includes("include_fields=false"));
  assert(backCall && backCall.headers && backCall.headers["If-None-Match"] === 'W/"rev-3-all-22"', "Returning to include_fields=false must send cached ETag If-None-Match");
  assert.strictEqual(cacheEnv.store.getSnapshot().kbGraph.nodes.length, 22, "HTTP 304 on include_fields=false MUST restore exact 22-node graph (NOT stale 40 nodes)!");

  // Switch library scope fin_bu -> all (setKbLibraryScope sets kbGraph:null before refetch!) -> HTTP 304 MUST restore 22-node graph instead of leaving null!
  await cacheEnv.store.setKbLibraryScope("fin_bu");
  assert.strictEqual(cacheEnv.store.getSnapshot().kbGraph.nodes.length, 8, "fin_bu scoped graph must have 8 nodes");
  await cacheEnv.store.setKbLibraryScope("all");
  assert(cacheEnv.store.getSnapshot().kbGraph !== null, "setKbLibraryScope('all') on HTTP 304 MUST NOT leave kbGraph null!");
  assert.strictEqual(cacheEnv.store.getSnapshot().kbGraph.nodes.length, 22, "setKbLibraryScope('all') on HTTP 304 must restore exact 22-node graph!");

  // Verify revisionByKey also restores cached decisionsOverview if cleared to null while workspace_revision is unchanged
  await cacheEnv.store.refreshDecisions();
  assert(cacheEnv.store.getSnapshot().decisionsOverview !== null);
  cacheEnv.store.setState({ decisionsOverview: null });
  await cacheEnv.store.refreshDecisions();
  assert(cacheEnv.store.getSnapshot().decisionsOverview !== null, "revisionByKey match must still restore cached payload when state slot was null");
  cacheEnv.cleanup();

  // 15. Regression (c): `silver_ready: false` renders explicit blocked notice and hides ALL hardcoded fallback figures!
  const uncompiledEnv = createMockEnv({ pathname: "/bu/federation/", silverReady: false });
  await new Promise((r) => setImmediate(r));
  await new Promise((r) => setImmediate(r));
  uncompiledEnv.store.openSidecar("cantir-decision");
  await new Promise((r) => setImmediate(r));
  await new Promise((r) => setImmediate(r));
  const uncompiledOverlay = uncompiledEnv.registeredSlots.find((s) => s.meta.name === "shell.overlay");
  const uncompiledText = extractText(uncompiledEnv.renderTree({ type: uncompiledOverlay.comp, props: {} }));
  assert(uncompiledText.includes("基线清洗表尚未编译完成，请先在「知识库 → 导入与治理」完成编译"), "silver_ready=false MUST render explicit blocked notice");
  for (const forbiddenNum of ["¥3,200万", "¥2,640万", "¥2,190万", "¥1,000万", "¥1,140万", "35.4%"]) {
    assert(!uncompiledText.includes(forbiddenNum), `silver_ready=false MUST NOT render hardcoded fallback figure: ${forbiddenNum}`);
  }
  const uncompiledBadge = uncompiledEnv.registeredSlots.find((s) => s.meta.name === "sidebar.panellist.trailing" && s.meta.id === "cantir-decision");
  assert.strictEqual(extractText(uncompiledEnv.renderTree({ type: uncompiledBadge.comp, props: { wide: true } })), "待编译");

  // 15b. KB Inbox Step-3 bridge MUST render explicit blocked notice (zero hardcoded 3,200 / 2,640 / 2,190) when silver_ready=false OR decisionsOverview is empty!
  uncompiledEnv.store.openSidecar("cantir-kb", { kbLifecycle: "inbox" });
  uncompiledEnv.store.setBuilderStage(3);
  const step3BlockedText = extractText(uncompiledEnv.renderTree({ type: uncompiledOverlay.comp, props: {} }));
  assert(
    step3BlockedText.includes("基线清洗表尚未编译完成或正在加载对账数据，暂不展示静态估算数值"),
    "KB Inbox Step-3 MUST render blocked notice when silver_ready=false"
  );
  for (const forbiddenStep3Num of ["¥3,200万", "3,200", "¥2,640万", "2,640", "¥2,190万", "2,190", "¥1,000万", "¥1,140万"]) {
    assert(!step3BlockedText.includes(forbiddenStep3Num), `KB Inbox Step-3 with silver_ready=false MUST NOT render hardcoded figure: ${forbiddenStep3Num}`);
  }
  uncompiledEnv.store.setState({ decisionsOverview: null });
  const step3EmptyText = extractText(uncompiledEnv.renderTree({ type: uncompiledOverlay.comp, props: {} }));
  assert(
    step3EmptyText.includes("基线清洗表尚未编译完成或正在加载对账数据，暂不展示静态估算数值"),
    "KB Inbox Step-3 MUST render blocked notice when decisionsOverview is empty/null"
  );
  for (const forbiddenStep3Num of ["¥3,200万", "3,200", "¥2,640万", "2,640", "¥2,190万", "2,190", "¥1,000万", "¥1,140万"]) {
    assert(!step3EmptyText.includes(forbiddenStep3Num), `KB Inbox Step-3 with empty decisionsOverview MUST NOT render hardcoded figure: ${forbiddenStep3Num}`);
  }
  uncompiledEnv.cleanup();

  // 16. P0 React #185 Prevention: Memoized `getSessionsSnapshot` stability + `detachLayout` own-property preservation!
  const stableEnv = createMockEnv({ pathname: "/bu/federation/" });
  await new Promise((r) => setImmediate(r));
  await new Promise((r) => setImmediate(r));
  let hostTitle = "10月财务对账分析";
  const unstableHostSvc = {
    list: {
      getSnapshot: () => ({ ids: ["s1"], byId: { s1: { id: "s1", title: hostTitle, blank: false, retainedBy: { mainView: 1 } } } }),
    },
  };
  const memoRead = stableEnv.modExports.__createMemoizedSessionsReader(() => unstableHostSvc);
  const sSnap1 = memoRead();
  const sSnap2 = memoRead();
  assert.strictEqual(sSnap1, sSnap2, "Memoized getSessionsSnapshot MUST return identical reference when ids+titles unchanged (prevents React #185!)");
  hostTitle = "双十一退货漂移分析";
  const sSnap3 = memoRead();
  assert.notStrictEqual(sSnap2, sSnap3, "Memoized getSessionsSnapshot MUST update when session title changes");
  // Verify detachLayout restores own selectPanel rather than deleting it!
  const origFn = () => "orig_own";
  const ownLayout = { selectPanel: origFn };
  stableEnv.store.attachLayout(ownLayout);
  assert.notStrictEqual(ownLayout.selectPanel, origFn);
  stableEnv.store.detachLayout(ownLayout);
  assert.strictEqual(ownLayout.selectPanel, origFn, "detachLayout MUST restore original own selectPanel method instead of deleting it");

  // 17. P0 BOUND_CONTRACT Lock + Executive Waterfall Columns + Expandable Scenario + Wave 3 Dual-Mode Export!
  stableEnv.store.openSidecar("cantir-decision");
  await new Promise((r) => setImmediate(r));
  const sOverlay = stableEnv.registeredSlots.find((s) => s.meta.name === "shell.overlay");
  let sDecTree = stableEnv.renderTree({ type: sOverlay.comp, props: {} });
  let sDecText = extractText(sDecTree);
  assert(sDecText.includes("退货率") && sDecText.includes("CM2") && sDecText.includes("排名变化 (电商→财务)") && sDecText.includes("#2 → #4 ▼"), "Waterfall channel table must include 退货率, CM2, and 排名变化 (电商→财务)");
  // Export buttons MUST be disabled before BOUND_CONTRACT!
  let briefBtn = findElements(sDecTree, (n) => n.props && n.props["data-cantir-export-mode"] === "brief")[0];
  let packBtn = findElements(sDecTree, (n) => n.props && n.props["data-cantir-export-mode"] === "context_pack")[0];
  assert(briefBtn && briefBtn.props.disabled === true && packBtn && packBtn.props.disabled === true, "Dual-Mode Export buttons MUST be disabled before BOUND_CONTRACT");
  // Sign Finance side ONLY (FIN_SIGNED) -> clicking another scenario MUST NOT silently overwrite decisionScenarioId!
  await stableEnv.store.selectPersona("persona_fin_bp");
  await stableEnv.store.refreshDecisions(true);
  await stableEnv.store.signDecisionContract("adj_q4_budget_cut_2026", "option_a_roi_protect", "fin_bu");
  sDecTree = stableEnv.renderTree({ type: sOverlay.comp, props: {} });
  const optBBtn = findElements(sDecTree, (n) => n.props && n.props["data-cantir-scenario-btn"] === "option_b_profit_max")[0];
  assert(optBBtn && optBBtn.props.disabled === false && typeof optBBtn.props.onClick === "function");
  optBBtn.props.onClick();
  assert.strictEqual(stableEnv.store.getSnapshot().decisionScenarioId, "option_a_roi_protect", "FIN_SIGNED click on another scenario MUST ask confirmation instead of silently switching!");
  // Sign Ecom second side -> BOUND_CONTRACT -> scenario selector & simulate button LOCKED, Dual-Mode Export ENABLED!
  await stableEnv.store.selectPersona("persona_ecom_ops");
  await stableEnv.store.refreshDecisions(true);
  await stableEnv.store.signDecisionContract("adj_q4_budget_cut_2026", "option_a_roi_protect", "ecom_bu");
  sDecTree = stableEnv.renderTree({ type: sOverlay.comp, props: {} });
  sDecText = extractText(sDecTree);
  assert(sDecText.includes("已绑定生效契约 · 需漂移熔断重开"), "BOUND_CONTRACT must render lock badge");
  const simBtn = findElements(sDecTree, (n) => n.props && n.props["data-cantir-run-sim"] === "true")[0];
  const scBtns = findElements(sDecTree, (n) => n.props && n.props["data-cantir-scenario-btn"]);
  assert(simBtn && simBtn.props.disabled === true, "BOUND_CONTRACT MUST disable ⚡ 运行仿真 button");
  assert(scBtns.length > 0 && scBtns.every((b) => b.props.disabled === true), "BOUND_CONTRACT MUST disable all scenario selector buttons");
  briefBtn = findElements(sDecTree, (n) => n.props && n.props["data-cantir-export-mode"] === "brief")[0];
  packBtn = findElements(sDecTree, (n) => n.props && n.props["data-cantir-export-mode"] === "context_pack")[0];
  assert(briefBtn.props.disabled === false && packBtn.props.disabled === false, "BOUND_CONTRACT MUST enable BOTH Dual-Mode Export buttons");
  const expBriefRes = await stableEnv.store.exportDecision("adj_q4_budget_cut_2026", "brief");
  const expPackRes = await stableEnv.store.exportDecision("adj_q4_budget_cut_2026", "context_pack");
  assert.strictEqual(expBriefRes.ok, true);
  assert.strictEqual(expPackRes.ok, true);
  assert(stableEnv.fetchCalls.some((c) => c.path === "/api/workspaces/ws_demo/decisions/adj_q4_budget_cut_2026/export" && c.url.includes("mode=brief")));
  assert(stableEnv.fetchCalls.some((c) => c.path === "/api/workspaces/ws_demo/decisions/adj_q4_budget_cut_2026/export" && c.url.includes("mode=context_pack")));

  // 18. P0 Unified Governance: `OrgSidecarView` Pending Elevation Approval Queue (`pending_grants`)!
  await stableEnv.store.selectPersona("persona_super_admin");
  stableEnv.store.openSidecar("cantir-org", { orgTab: "matrix" });
  await new Promise((r) => setImmediate(r));
  let orgMatTree = stableEnv.renderTree({ type: sOverlay.comp, props: {} });
  let orgMatText = extractText(orgMatTree);
  assert(orgMatText.includes("待审批提权队列 (2)") && orgMatText.includes("SKU 采购底价主表"), "Org matrix tab must render pending_grants approval queue");
  let approveBtn = findElements(orgMatTree, (n) => n.props && n.props["data-cantir-approve-grant"] === "grt_pending_1")[0];
  assert(approveBtn && approveBtn.props.disabled === true, "super_admin MUST NOT be allowed to approve ecom_bu pending grant");
  // Switch to owner-BU org_admin (`persona_ecom_admin`) -> approve & reject enabled & fire POST /approve and /reject!
  await stableEnv.store.selectPersona("persona_ecom_admin");
  await stableEnv.store.refreshOrgOverview(true);
  orgMatTree = stableEnv.renderTree({ type: sOverlay.comp, props: {} });
  approveBtn = findElements(orgMatTree, (n) => n.props && n.props["data-cantir-approve-grant"] === "grt_pending_1")[0];
  const rejectBtn = findElements(orgMatTree, (n) => n.props && n.props["data-cantir-reject-grant"] === "grt_pending_2")[0];
  assert(approveBtn && approveBtn.props.disabled === false && rejectBtn && rejectBtn.props.disabled === false, "Owner-BU org_admin MUST have approve and reject buttons enabled");
  const approveRes = await stableEnv.store.approveElevationGrant("grt_pending_1", 24);
  assert.strictEqual(approveRes.ok, true);
  assert(stableEnv.fetchCalls.some((c) => c.path === "/api/workspaces/ws_demo/org/grants/grt_pending_1/approve" && c.body && c.body.ttl_hours === 24 && !("duration_hours" in c.body)));
  const rejectRes = await stableEnv.store.rejectElevationGrant("grt_pending_2", "暂不批准");
  assert.strictEqual(rejectRes.ok, true);
  assert(stableEnv.fetchCalls.some((c) => c.path === "/api/workspaces/ws_demo/org/grants/grt_pending_2/reject" && c.body && c.body.reason === "暂不批准" && !("reason_zh" in c.body)));

  // 19. SSE `after_seq` reconnect + Deduped `/kb/search` + `fetchKbAssetDetail` 404 Error Banner + Orthogonal Lineage SVG!
  stableEnv.esInstances[0].emitEvent("policy_audit_receipt", { seq: 777, created_at: new Date(Date.now() + 2000).toISOString(), payload: { decision: "allow" } });
  assert.strictEqual(stableEnv.store.getLastEventSeq(), 777);
  stableEnv.store.connectSse("ws_demo");
  assert(stableEnv.esInstances[stableEnv.esInstances.length - 1].url.includes("after_seq=777"), "SSE reconnect MUST include ?after_seq=<lastEventSeq>");
  const searchBefore = stableEnv.fetchCalls.filter((c) => c.path === "/api/workspaces/ws_demo/kb/search").length;
  await stableEnv.store.searchKb("V5 V6 VIP");
  await stableEnv.store.searchKb("V5 V6 VIP");
  const searchAfter = stableEnv.fetchCalls.filter((c) => c.path === "/api/workspaces/ws_demo/kb/search").length;
  assert.strictEqual(searchAfter - searchBefore, 1, "Duplicate rapid Enter/debounce searchKb MUST send only ONE /kb/search request");
  await stableEnv.store.fetchKbAssetDetail("kba_missing_404");
  assert(stableEnv.store.getSnapshot().assetErrorsById.kba_missing_404, "404 fetchKbAssetDetail MUST populate assetErrorsById instead of staying stuck loading");
  stableEnv.store.openSidecar("cantir-kb", { kbLifecycle: "active", kbViewTab: "catalog" });
  stableEnv.store.setState({ selectedKbItem: { kind: "glossary", id: "kba_missing_404" } });
  const errAssetTree = stableEnv.renderTree({ type: sOverlay.comp, props: {} });
  assert(findElements(errAssetTree, (n) => n.props && n.props["data-cantir-asset-error"] === "true").length === 1, "Missing asset must render ErrorBanner with retry button");
  // Orthogonal Lineage detour routing for skip-column edge (col 0 -> col 2 never slashes diagonally through col 1!)
  const lineageTree = stableEnv.renderTree({
    type: stableEnv.modExports.__LineageGraphSvg,
    props: {
      lineage: {
        source_nodes: [{ id: "s1", label_zh: "源表", owner_bu: "ecom_bu", row_count: 100 }],
        transform_nodes: [{ id: "t1", label_zh: "4 级密级脱敏与 k>=10 匿名守卫", rules_count: 3 }],
        kb_node: { id: "k1", label_zh: "知识模型", version: "v1.0", field_count: 2 },
        consumer_nodes: [{ id: "c1", label_zh: "财务部" }],
        edges: [{ from: "s1", to: "k1" }],
      },
      onSelectNode: () => {},
    },
  });
  const lineagePaths = findElements(lineageTree, (n) => n.type === "path" && n.props && typeof n.props.d === "string");
  assert(lineagePaths.length === 1 && lineagePaths[0].props.d.includes(" L "), "Skip-column lineage edge MUST route orthogonally around intermediate boxes via L segments");
  // Verify ObsidianGraphCanvas attaches non-passive wheel listener via useEffect (zero passive-wheel warning) & renders 0 default edge labels when unselected!
  const wheelListeners = [];
  const fakeSvgEl = { addEventListener: (ev, fn, opt) => wheelListeners.push({ ev, fn, opt }), removeEventListener: () => {} };
  let refIdx = 0;
  const wheelReact = {
    Component: class Component { constructor(p) { this.props = p; this.state = {}; } },
    createElement: (type, props, ...children) => ({ type, props: { ...(props || {}), children } }),
    useState: (init) => [typeof init === "function" ? init() : init, () => {}],
    useEffect: (fn) => { fn(); },
    useMemo: (fn) => fn(),
    useCallback: (fn) => fn,
    useRef: (init) => ({ current: (++refIdx === 2 ? fakeSvgEl : init) }),
    useSyncExternalStore: (_s, g) => g(),
  };
  const wheelMod = (() => {
    const sb = { window: { __ModuleLoader__: { loaded: null, load(d) { this.loaded = d; } } }, console };
    vm.createContext(sb); vm.runInContext(clientCode, sb, { filename: "client.js" });
    return sb.window.__ModuleLoader__.loaded.factory(() => wheelReact);
  })();
  const graphSnap = {
    kbGraph: {
      nodes: [{ id: "n1", kind: "source_table", label_zh: "表A" }, { id: "n2", kind: "data_model", label_zh: "模型B" }],
      edges: [{ id: "e1", source: "n1", target: "n2", kind: "cleanses_into", label_zh: "只读清洗" }],
    },
    graphSelectedNodeId: null, aiHighlightNodeId: null, graphIncludeFields: false, graphExpandedNodeId: null, kbGraphLoading: false, kbGraphError: null,
  };
  const graphTree = stableEnv.renderTree({ type: wheelMod.__ObsidianGraphCanvas, props: { store: stableEnv.store, snap: graphSnap } });
  assert(wheelListeners.some((w) => w.ev === "wheel" && w.opt && w.opt.passive === false), "ObsidianGraphCanvas MUST attach wheel listener with { passive: false }");
  const defaultEdgeLabels = findElements(graphTree, (n) => n.props && n.props.className === "cantir-graph-edge-label");
  assert.strictEqual(defaultEdgeLabels.length, 0, "ObsidianGraphCanvas MUST hide edge labels by default when no node is hovered/selected");

  // 20. Regression Checks for Defects #3, #4, #6, #7 (DB mount contract, Step 1 BU labels, Decision view_hash/before_spend_wan, HeroFrame zero-wrap on !hero, split-screen <=540px, deferred collapse, top-center dismissible toast)!
  const connRes = await stableEnv.store.createDbConnection({ name: "电商归档库", adapter_kind: "duckdb_local", host: "127.0.0.1", database: ":memory:", readonly_mode: true });
  assert.strictEqual(connRes.ok, true, "createDbConnection MUST match DbConnectionCreateRequest without 422");
  assert(stableEnv.fetchCalls.some((c) => c.path === "/api/workspaces/ws_demo/connections" && c.body && c.body.database === ":memory:" && c.body.host === "127.0.0.1" && !("connection_uri" in c.body) && c.body.port !== 0));
  // Step 1 pool BU label never undefined
  stableEnv.store.openSidecar("cantir-kb", { kbLifecycle: "inbox" });
  stableEnv.store.setBuilderStage(1);
  const step1Text = extractText(stableEnv.renderTree({ type: sOverlay.comp, props: {} }));
  assert(!step1Text.includes("undefined ·"), `Step 1 pool must NEVER render 'undefined ·', got: ${step1Text.slice(0, 200)}`);
  assert(step1Text.includes("电商部 · 审批脱敏可见") || step1Text.includes("财务部 · 仅聚合可见"), "Step 1 pool must render real BU labels");
  // Decision waterfall evidence badge reads view_hash (not —) and split-screen width capped <= 540px on 1440px viewport
  stableEnv.store.openSidecar("cantir-decision", { fullscreen: false });
  await stableEnv.store.refreshDecisions(true);
  const decFixTree = stableEnv.renderTree({ type: sOverlay.comp, props: {} });
  const decFixText = extractText(decFixTree);
  assert(decFixText.includes("存证 aaaaaaaaaaaa…"), "Waterfall badge must read view_hash/query_fingerprint instead of —");
  assert(parseInt(stableEnv.cssVars["--cantir-sidecar-w"], 10) <= 540, `Split-screen --cantir-sidecar-w on 1440px must be <= 540px, got ${stableEnv.cssVars["--cantir-sidecar-w"]}`);
  // HeroFrame (!hero) returns children DIRECTLY (zero wrapper, zero useSyncExternalStore subscription!)
  const heroSlot = stableEnv.registeredSlots.find((s) => s.meta.name === "conversation.hero.frame");
  const sentinelChild = { type: "div", props: { id: "dsh-live-stream" } };
  assert.strictEqual(heroSlot.comp({ hero: false, children: sentinelChild }), sentinelChild, "CantirHeroFrame(!hero) MUST return children directly with zero wrapper!");
  // HeroMark renders clean Cantir title + badge with data-cantir-brand="hero-mark"
  const heroMarkSlot = stableEnv.registeredSlots.find((s) => s.meta.name === "conversation.hero.brand.mark");
  const heroMarkTree = stableEnv.renderTree({ type: heroMarkSlot.comp, props: { size: 34 } });
  assert(extractText(heroMarkTree).includes("Cantir") && extractText(heroMarkTree).includes("跨部门协同工作台"), "CantirHeroMark must render clean Cantir brand title");
  // Toast renders clickable dismiss button
  stableEnv.store.notify("warn", "漂移告警测试");
  const toastTree = stableEnv.renderTree({ type: sOverlay.comp, props: {} });
  const toastClose = findElements(toastTree, (n) => n.props && n.props.className === "cantir-toast-close")[0];
  assert(toastClose && typeof toastClose.props.onClick === "function", "Toast must include dismiss × button");
  toastClose.props.onClick();
  assert.strictEqual(stableEnv.store.getSnapshot().banner, null, "Clicking toast dismiss × must clear banner");
  // 21. Wave A-D Deep Craft & 10 P0 Fix Verification (canvas user_drag + 403 rollback, PRIVATE_NEVER_CROSS block, DirtyPreviewTable, cleansingPlans, Lineage fields, 4-BU permission_matrix, 4-card starters, fullscreen preservation & stale AI banner clear)!
  const prevTables = [...stableEnv.store.getSnapshot().selectedTables];
  const okCanvas = await stableEnv.store.updateCanvasTables(["dim_channel_campaign_map_dirty"], "user_click");
  assert.strictEqual(okCanvas.ok, true, "updateCanvasTables must normalize non-ai source to user_drag (never 422)");
  assert(stableEnv.fetchCalls.some((c) => c.path === "/api/workspaces/ws_demo/kb/canvas-tables" && c.body && c.body.source === "user_drag"));
  const denyCanvas = await stableEnv.store.updateCanvasTables(["dim_channel_campaign_map_dirty", "fin_company_pnl"], "user_click");
  assert.strictEqual(denyCanvas.status, 403);
  assert.deepStrictEqual(Array.from(stableEnv.store.getSnapshot().selectedTables), ["dim_channel_campaign_map_dirty"], "updateCanvasTables MUST roll back selectedTables on 403!");

  // Binary upload uses content_base64 + matching actor_bu (zero 400 actor_bu_conflict & zero binary corruption)
  const binUp = await stableEnv.store.uploadFile({ filename: "q4_budget.xlsx", content_base64: "data:application/vnd.openxmlformats-officedocument.spreadsheetml.sheet;base64,UEsDBAo=", bu_id: stableEnv.store.getEffectiveActor().actorBu, kind: "auto", description: "测试二进制上传", access_tier: "SHARED_CONTRACT" });
  assert.strictEqual(binUp.ok, true);
  assert(stableEnv.fetchCalls.some((c) => c.path === "/api/workspaces/ws_demo/uploads" && c.body && c.body.filename === "q4_budget.xlsx" && typeof c.body.content_base64 === "string" && !("content_text" in c.body) && c.url.includes(`actor_bu=${c.body.bu_id}`)), "Binary upload MUST send content_base64 and matching actor_bu");

  // Step 1 PRIVATE_NEVER_CROSS block + zero nested buttons inside pool items
  stableEnv.store.setState({
    selectedTables: ["dim_channel_campaign_map_dirty"],
    sources: [
      { table_name: "ods_ch_order_events_raw", bu_id: "ecom_bu", access_tier: "PRIVATE_NEVER_CROSS", post_silver_tier: "BOUNDARY_AGGREGATE", row_count: 320000, byte_size: 26214400, format: "parquet", pii_columns: ["user_phone"], access_status: "AGGREGATE_ONLY", silver_compiled: true },
      { table_name: "fin_company_pnl", bu_id: "fin_bu", access_tier: "PRIVATE_NEVER_CROSS", post_silver_tier: "PRIVATE_NEVER_CROSS", row_count: 48, byte_size: 8192, format: "csv", pii_columns: ["company_net_income_wan"], access_status: "DENIED", silver_compiled: false },
    ],
  });
  stableEnv.store.openSidecar("cantir-kb", { kbLifecycle: "inbox" });
  stableEnv.store.setBuilderStage(1);
  const poolTree = stableEnv.renderTree({ type: sOverlay.comp, props: {} });
  const poolText = extractText(poolTree);
  assert(poolText.includes("🔒 绝密禁止入画布") && poolText.includes("+ 加入画布") && poolText.includes("25.0 MB") && poolText.includes("含 1 敏感列"), "Step 1 pool must render rich metadata & block PRIVATE_NEVER_CROSS post_silver_tier");
  const nestedButtons = findElements(poolTree, (n) => n.type === "button" && findElements(n.renderedChildren, (c) => c !== n && c.type === "button").length > 0);
  assert.strictEqual(nestedButtons.length, 0, "UI MUST NEVER render nested <button> inside <button>");

  // DirtyPreviewTable renders amber dirty_highlights + sensitive_stripped + silver_view_name
  const dirtyTree = stableEnv.renderTree({
    type: stableEnv.modExports.__DirtyPreviewTable,
    props: {
      data: {
        total_rows: 320000, silver_view_name: "silver_ecom.event_fact", receipt_id: "aud_prev_9",
        columns: [{ name: "pay_amt_fen", dtype: "BIGINT", sensitive_stripped: false }, { name: "user_phone", dtype: "VARCHAR", sensitive_stripped: true }],
        rows: [{ pay_amt_fen: 19900, user_phone: "***" }],
        dirty_highlights: [{ row_index: 0, column: "pay_amt_fen", badge_zh: "分/元混杂", detail_zh: "原始单位为分" }],
      },
      loading: false,
    },
  });
  const dirtyText = extractText(dirtyTree);
  assert(dirtyText.includes("分/元混杂") && dirtyText.includes("🔒已脱敏") && dirtyText.includes("silver_ecom.event_fact") && dirtyText.includes("aud_prev_9"), "DirtyPreviewTable must render dirty_highlights, stripped badge, silver_view_name, and receipt_id");

  // Step 2 runAutoCleansing scopes single-BU persona to own BU, and super_admin to BOTH BUs with matching actor_bu (zero 400/409!)
  await stableEnv.store.runAutoCleansing();
  assert(stableEnv.fetchCalls.some((c) => c.path === "/api/workspaces/ws_demo/cleansing/inspect" && c.url.includes("actor_bu=ecom_bu") && c.body && c.body.bu_id === "ecom_bu"));
  await stableEnv.store.selectPersona("persona_super_admin");
  await stableEnv.store.runAutoCleansing();
  assert(stableEnv.fetchCalls.some((c) => c.path === "/api/workspaces/ws_demo/cleansing/inspect" && c.url.includes("actor_bu=fin_bu") && c.body && c.body.bu_id === "fin_bu"));
  stableEnv.store.setBuilderStage(2);
  const step2Text = extractText(stableEnv.renderTree({ type: sOverlay.comp, props: {} }));
  assert(step2Text.includes("电商部只读清洗方案 v1") && step2Text.includes("隔离脏数据 1,280 行"), "Step 2 must render snap.cleansingPlans summary");

  // KB Lineage field highlight reads from model.fields (not dead vd.schema_fields) & Model <details> prints compiled_json_schema
  stableEnv.store.openSidecar("cantir-kb", { kbLifecycle: "active", kbViewTab: "lineage" });
  const linText = extractText(stableEnv.renderTree({ type: sOverlay.comp, props: {} }));
  assert(linText.includes("字段血缘高亮：") && linText.includes("渠道编码") && linText.includes("支付GMV"), "KB Lineage must render field highlight chips from selected model.fields");
  stableEnv.store.setKbViewTab("catalog");
  const catModelText = extractText(stableEnv.renderTree({ type: sOverlay.comp, props: {} }));
  assert(catModelText.includes("compiled_json_schema"), "KB Model <details> must include compiled_json_schema");

  // Hero Starter Cards return 4 balanced cards even when ui_pack sends 3 plain strings
  stableEnv.modExports.__applyUiPack({ starter_prompts_by_bu: { ecom_bu: ["请梳理 10 月渠道 GMV 差异", "帮我检索 VIP 退货豁免词典", "按 20% 压降 Q4 预算对比仿真"] } });
  const ecomStarters = stableEnv.modExports.__getStarterPromptsForBu("ecom_bu");
  assert.strictEqual(ecomStarters.length, 4, "Hero starters MUST always pad to 4 balanced cards");

  // True 4-BU permission_matrix rendering (`access_by_bu`)
  stableEnv.store.openSidecar("cantir-org", { orgTab: "matrix" });
  const org4BuText = extractText(stableEnv.renderTree({ type: sOverlay.comp, props: {} }));
  assert(org4BuText.includes("💼 财务部") && org4BuText.includes("🛒 电商部") && org4BuText.includes("🌐 跨部门协同") && org4BuText.includes("👑 超管"), "Org permission matrix must render all 4 BU columns");
  assert(org4BuText.includes("本部门全权") && org4BuText.includes("绝密拦截") && org4BuText.includes("超管脱敏"), "Org permission matrix must render access_by_bu cell pills");

  // Decision Drift Guard renders 4-channel channel_observations comparison table + executive KPI strip
  stableEnv.store.openSidecar("cantir-decision");
  await stableEnv.store.refreshDecisions(true);
  stableEnv.store.setState({
    decisionsOverview: {
      ...stableEnv.store.getSnapshot().decisionsOverview,
      drift_guard: {
        status: "DRIFT_BREACH_HIGH", breached: true, baseline_month: "2026-10", observed_month: "2026-11",
        baseline_value: 28.4, observed_value: 49.5, delta_pct_pts: 21.1, freeze_budget_wan: 60.0,
        channel_observations: [
          { channel_id: "CH1", channel_label_zh: "抖音直播", sample_count: 15200, baseline_value: 30.4, observed_value: 49.5, delta_pct_pts: 19.1, breached: true },
          { channel_id: "CH4", channel_label_zh: "微信私域", sample_count: 5400, baseline_value: 4.3, observed_value: 5.1, delta_pct_pts: 0.8, breached: false },
        ],
      },
    },
  });
  const driftObsText = extractText(stableEnv.renderTree({ type: sOverlay.comp, props: {} }));
  assert(driftObsText.includes("49.5%") && driftObsText.includes("+19.1 pp") && driftObsText.includes("🔴 突破红线") && driftObsText.includes("✓ 正常") && driftObsText.includes("支付 GMV"), "Decision view must render executive KPI strip and drift channel_observations table");

  // Fullscreen preserved across toggleSidecar panel switch & stale aiFocusBanner cleared on manual tab switch
  stableEnv.store.setSidecarFullscreen(true);
  stableEnv.store.setState({ aiFocusBanner: { messageZh: "旧联动横幅", ts: Date.now() } });
  stableEnv.store.toggleSidecar("cantir-org");
  assert.strictEqual(stableEnv.store.getSnapshot().sidecarFullscreen, true, "Switching Sidecar panels via toggleSidecar MUST preserve fullscreen mode");
  assert.strictEqual(stableEnv.store.getSnapshot().aiFocusBanner, null, "Manual Sidecar switch MUST clear stale aiFocusBanner");
  stableEnv.cleanup();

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
