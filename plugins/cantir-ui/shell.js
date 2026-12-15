/* Cantir — 0ms Multi-BU Fluid Workbench Shell Controller
 * Zero-dependency loopback controller hosting 3 OS-isolated `dsh --profile web`
 * chat iframes (keep-alive, zero reload) + 1 persistent KB Studio iframe.
 */
(function initCantirFluidShell() {
  "use strict";

  const STORAGE_SPLIT_PCT = "cantir_shell_split_pct";
  const STORAGE_STUDIO_VISIBLE = "cantir_shell_studio_visible";
  const DEFAULT_SPLIT_PCT = 48;
  const MIN_SPLIT_PCT = 30;
  const MAX_SPLIT_PCT = 70;
  const PREWARM_FINANCE_DELAY_MS = 1500;
  const PREWARM_ECOM_DELAY_MS = 2200;
  const FALLBACK_SKELETON_HIDE_MS = 3800;

  const BU_LIST = [
    {
      slug: "federation",
      buId: "federation_mediator",
      labelZh: "跨部门总控",
      src: "/bu/federation/",
      embedName: "cantir-embed-chat:federation",
      accent: "#818CF8",
      tint: "rgba(129, 140, 248, 0.24)",
      shortcut: "Alt+1",
    },
    {
      slug: "finance",
      buId: "fin_bu",
      labelZh: "财务部",
      src: "/bu/finance/",
      embedName: "cantir-embed-chat:finance",
      accent: "#F59E0B",
      tint: "rgba(245, 158, 11, 0.28)",
      shortcut: "Alt+2",
    },
    {
      slug: "ecommerce",
      buId: "ecom_bu",
      labelZh: "电商部",
      src: "/bu/ecommerce/",
      embedName: "cantir-embed-chat:ecommerce",
      accent: "#22D3EE",
      tint: "rgba(34, 211, 238, 0.28)",
      shortcut: "Alt+3",
    },
  ];

  const BU_BY_SLUG = Object.create(null);
  const BU_BY_ID = Object.create(null);
  for (const bu of BU_LIST) {
    BU_BY_SLUG[bu.slug] = bu;
    BU_BY_ID[bu.buId] = bu;
  }

  // ---------------------------------------------------------------------------
  // DOM References
  // ---------------------------------------------------------------------------
  const shellMain = document.getElementById("shell-main");
  const paneChat = document.getElementById("pane-chat");
  const chatStage = document.getElementById("chat-iframe-stage");
  const chatSkeleton = document.getElementById("chat-skeleton");
  const chatSkeletonLabel = document.getElementById("chat-skeleton-label");
  const splitDivider = document.getElementById("split-divider");
  const studioIframe = document.getElementById("iframe-studio");
  const studioSkeleton = document.getElementById("studio-skeleton");
  const dragShield = document.getElementById("drag-shield");

  const buSwitcher = document.getElementById("bu-switcher");
  const buSliderBg = document.getElementById("bu-slider-bg");
  const buAccentBar = document.getElementById("bu-accent-bar");
  const btnSuperAdmin = document.getElementById("btn-super-admin");
  const btnAiLink = document.getElementById("btn-ai-link");
  const btnToggleStudio = document.getElementById("btn-toggle-studio");
  const aiLinkToast = document.getElementById("ai-link-toast");

  const kbCountBadge = document.getElementById("kb-count-badge");
  const stepCountBadge = document.getElementById("step-count-badge");
  const denyCountBadge = document.getElementById("deny-count-badge");

  const buButtons = {
    federation: document.getElementById("bu-btn-federation"),
    finance: document.getElementById("bu-btn-finance"),
    ecommerce: document.getElementById("bu-btn-ecommerce"),
  };

  const buDots = {
    federation: document.getElementById("bu-dot-federation"),
    finance: document.getElementById("bu-dot-finance"),
    ecommerce: document.getElementById("bu-dot-ecommerce"),
  };

  const viewPills = {
    kb_library: document.getElementById("view-pill-kb_library"),
    studio: document.getElementById("view-pill-studio"),
    security: document.getElementById("view-pill-security"),
  };

  // ---------------------------------------------------------------------------
  // Shell Runtime State
  // ---------------------------------------------------------------------------
  const state = {
    activeSlug: "federation",
    superAdminMode: true,
    dockMode: "studio",
    activeStep: 1,
    kbCount: 2,
    selectedTablesCount: 4,
    deniedCount: 0,
    aiAutoSync: true,
    sseStatus: "connecting",
    studioVisible: readBoolStorage(STORAGE_STUDIO_VISIBLE, true),
    splitPct: readNumberStorage(STORAGE_SPLIT_PCT, DEFAULT_SPLIT_PCT, MIN_SPLIT_PCT, MAX_SPLIT_PCT),
    studioReady: false,
    studioSyncedInitial: false,
    pendingStudioDockMode: null,
    pendingStudioSuperAdmin: null,
    pendingStudioAiAutoSync: null,
    prewarmScheduled: false,
    lastAiLinkKey: "",
  };

  const buState = {
    federation: {
      mounted: true,
      warming: true,
      ready: false,
      loadFallbackDone: false,
      iframe: document.getElementById("iframe-chat-federation"),
      fallbackTimer: null,
      prewarmTimer: null,
    },
    finance: {
      mounted: false,
      warming: false,
      ready: false,
      loadFallbackDone: false,
      iframe: null,
      fallbackTimer: null,
      prewarmTimer: null,
    },
    ecommerce: {
      mounted: false,
      warming: false,
      ready: false,
      loadFallbackDone: false,
      iframe: null,
      fallbackTimer: null,
      prewarmTimer: null,
    },
  };

  const pendingPrompts = Object.create(null);
  let aiPulseTimer = null;
  let aiToastTimer = null;
  let studioFallbackTimer = null;

  // ---------------------------------------------------------------------------
  // Safe Storage & Messaging Helpers
  // ---------------------------------------------------------------------------
  function readNumberStorage(key, fallback, minVal, maxVal) {
    try {
      const raw = window.localStorage.getItem(key);
      if (raw === null) return fallback;
      const num = Number(raw);
      if (!Number.isFinite(num)) return fallback;
      return Math.min(maxVal, Math.max(minVal, num));
    } catch (_err) {
      return fallback;
    }
  }

  function readBoolStorage(key, fallback) {
    try {
      const raw = window.localStorage.getItem(key);
      if (raw === null) return fallback;
      return raw !== "0" && raw !== "false";
    } catch (_err) {
      return fallback;
    }
  }

  function writeStorage(key, value) {
    try {
      window.localStorage.setItem(key, String(value));
    } catch (_err) {
      // Ignore storage quota or restricted-mode errors
    }
  }

  function safePost(iframe, payload) {
    if (!iframe || !iframe.contentWindow) return false;
    try {
      iframe.contentWindow.postMessage(payload, window.location.origin);
      return true;
    } catch (_err) {
      return false;
    }
  }

  function buildSyncContextPayload(slug) {
    const bu = BU_BY_SLUG[slug] || BU_BY_SLUG[state.activeSlug] || BU_LIST[0];
    return {
      type: "cantir:sync_context",
      superAdminMode: Boolean(state.superAdminMode),
      selectedTablesCount: Number(state.selectedTablesCount) || 0,
      kbCount: Number(state.kbCount) || 0,
      activeStep: Number(state.activeStep) || 1,
      activeBuLabelZh: bu.labelZh,
    };
  }

  function relayContextToChat(slug) {
    const slot = buState[slug];
    if (!slot || !slot.iframe) return;
    safePost(slot.iframe, buildSyncContextPayload(slug));
  }

  function relayContextToAllReadyChats() {
    for (const bu of BU_LIST) {
      const slot = buState[bu.slug];
      if (slot && slot.mounted && slot.iframe) {
        safePost(slot.iframe, buildSyncContextPayload(bu.slug));
      }
    }
  }

  function extractAiLinkText(data) {
    if (!data || typeof data !== "object") return "";
    if (typeof data.aiLinkMsg === "string" && data.aiLinkMsg.trim()) {
      return data.aiLinkMsg.trim();
    }
    const notice = data.aiLinkNotice;
    if (typeof notice === "string" && notice.trim()) {
      return notice.trim();
    }
    if (notice && typeof notice === "object") {
      const text = notice.message_zh || notice.text || notice.message || "";
      if (typeof text === "string" && text.trim()) return text.trim();
    }
    return "";
  }

  function triggerAiLinkFeedback(messageText) {
    if (btnAiLink) {
      btnAiLink.classList.add("is-pulsing");
      if (aiPulseTimer) clearTimeout(aiPulseTimer);
      aiPulseTimer = setTimeout(() => {
        btnAiLink.classList.remove("is-pulsing");
        aiPulseTimer = null;
      }, 2600);
    }

    if (aiLinkToast && messageText) {
      aiLinkToast.textContent = `✨ ${messageText}`;
      aiLinkToast.classList.add("is-visible");
      if (aiToastTimer) clearTimeout(aiToastTimer);
      aiToastTimer = setTimeout(() => {
        aiLinkToast.classList.remove("is-visible");
        aiToastTimer = null;
      }, 3200);
    }
  }

  // ---------------------------------------------------------------------------
  // Header UI Sync (Sliding Pill, Readiness Dots, Counts, Controls)
  // ---------------------------------------------------------------------------
  function positionActiveBuSlider() {
    const activeBtn = buButtons[state.activeSlug];
    if (!activeBtn || !buSliderBg) return;
    const left = activeBtn.offsetLeft;
    const width = activeBtn.offsetWidth;
    if (width > 0) {
      buSliderBg.style.width = `${width}px`;
      buSliderBg.style.transform = `translateX(${left}px)`;
    }
  }

  function renderBuDot(slug) {
    const dot = buDots[slug];
    const btn = buButtons[slug];
    const slot = buState[slug];
    const bu = BU_BY_SLUG[slug];
    if (!dot || !slot || !bu) return;

    dot.classList.remove("is-warming", "is-ready");
    if (slot.ready) {
      dot.classList.add("is-ready");
      if (btn) btn.title = `${bu.labelZh}独立进程：已就绪（0ms 零刷新瞬切）· 快捷键 ${bu.shortcut}`;
    } else if (slot.warming || slot.mounted) {
      dot.classList.add("is-warming");
      if (btn) btn.title = `${bu.labelZh}独立进程：正在后台预热… · 快捷键 ${bu.shortcut}`;
    } else if (btn) {
      btn.title = `${bu.labelZh}独立进程：悬停预热或点击启动 · 快捷键 ${bu.shortcut}`;
    }
  }

  function renderChatSkeleton() {
    if (!chatSkeleton) return;
    const activeBu = BU_BY_SLUG[state.activeSlug];
    const slot = buState[state.activeSlug];
    const shouldShow = Boolean(slot && !slot.ready && !slot.loadFallbackDone);
    chatSkeleton.classList.toggle("is-hidden", !shouldShow);
    if (shouldShow && chatSkeletonLabel && activeBu) {
      chatSkeletonLabel.textContent = `正在唤醒「${activeBu.labelZh}」独立安全进程…`;
    }
  }

  function renderHeaderState() {
    const activeBu = BU_BY_SLUG[state.activeSlug] || BU_LIST[0];
    document.documentElement.style.setProperty("--active-bu-accent", activeBu.accent);
    document.documentElement.style.setProperty("--active-bu-tint", activeBu.tint);
    if (buAccentBar) {
      buAccentBar.style.background = `linear-gradient(90deg, ${activeBu.accent}, rgba(34, 211, 238, 0.55) 68%, transparent)`;
    }

    for (const bu of BU_LIST) {
      const btn = buButtons[bu.slug];
      if (!btn) continue;
      const isActive = bu.slug === state.activeSlug;
      btn.classList.toggle("is-active", isActive);
      btn.setAttribute("aria-selected", isActive ? "true" : "false");
      renderBuDot(bu.slug);
    }
    positionActiveBuSlider();

    if (btnSuperAdmin) {
      btnSuperAdmin.classList.toggle("is-on", state.superAdminMode);
      btnSuperAdmin.setAttribute("aria-pressed", state.superAdminMode ? "true" : "false");
      btnSuperAdmin.textContent = state.superAdminMode ? "👑 超管权限" : "🛡 隔离校验";
    }

    for (const mode of Object.keys(viewPills)) {
      const pill = viewPills[mode];
      if (!pill) continue;
      const isActive = state.dockMode === mode && state.studioVisible;
      pill.classList.toggle("is-active", isActive);
      pill.setAttribute("aria-selected", isActive ? "true" : "false");
    }

    if (kbCountBadge) {
      kbCountBadge.textContent = String(Math.max(0, Number(state.kbCount) || 0));
    }
    if (stepCountBadge) {
      const stepNum = Math.min(6, Math.max(1, Number(state.activeStep) || 1));
      stepCountBadge.textContent = `${stepNum}/6`;
    }
    if (denyCountBadge) {
      const denied = Math.max(0, Number(state.deniedCount) || 0);
      denyCountBadge.textContent = String(denied);
      denyCountBadge.hidden = denied <= 0;
    }

    if (btnAiLink) {
      btnAiLink.classList.toggle("is-enabled", Boolean(state.aiAutoSync));
      btnAiLink.setAttribute("aria-pressed", state.aiAutoSync ? "true" : "false");
    }

    if (btnToggleStudio) {
      btnToggleStudio.setAttribute("aria-expanded", state.studioVisible ? "true" : "false");
      btnToggleStudio.textContent = state.studioVisible ? "收起右侧" : "显示右侧";
    }
  }

  // ---------------------------------------------------------------------------
  // Split-Pane Layout & Drag Resizer
  // ---------------------------------------------------------------------------
  function applySplitLayout() {
    if (!shellMain || !paneChat || !splitDivider) return;
    shellMain.classList.toggle("is-studio-hidden", !state.studioVisible);
    const pct = Math.min(MAX_SPLIT_PCT, Math.max(MIN_SPLIT_PCT, state.splitPct));
    paneChat.style.flexBasis = `${pct}%`;
    splitDivider.setAttribute("aria-valuenow", String(Math.round(pct)));
  }

  function setStudioVisible(visible) {
    state.studioVisible = Boolean(visible);
    writeStorage(STORAGE_STUDIO_VISIBLE, state.studioVisible ? "1" : "0");
    applySplitLayout();
    renderHeaderState();
  }

  function setupSplitDivider() {
    if (!splitDivider || !shellMain) return;
    let dragging = false;
    let activePointerId = null;

    function updatePctFromClientX(clientX) {
      const rect = shellMain.getBoundingClientRect();
      if (rect.width <= 0) return;
      const rawPct = ((clientX - rect.left) / rect.width) * 100;
      state.splitPct = Math.min(MAX_SPLIT_PCT, Math.max(MIN_SPLIT_PCT, Math.round(rawPct * 10) / 10));
      applySplitLayout();
    }

    function endDrag() {
      if (!dragging) return;
      dragging = false;
      activePointerId = null;
      document.body.classList.remove("is-dragging");
      if (dragShield) dragShield.classList.remove("is-active");
      writeStorage(STORAGE_SPLIT_PCT, state.splitPct);
    }

    splitDivider.addEventListener("pointerdown", (ev) => {
      if (ev.button !== 0 || !state.studioVisible) return;
      ev.preventDefault();
      dragging = true;
      activePointerId = ev.pointerId;
      document.body.classList.add("is-dragging");
      if (dragShield) dragShield.classList.add("is-active");
      try {
        splitDivider.setPointerCapture(ev.pointerId);
      } catch (_err) {
        // Fallback relies on window listeners + drag shield
      }
      updatePctFromClientX(ev.clientX);
    });

    window.addEventListener("pointermove", (ev) => {
      if (!dragging) return;
      if (activePointerId !== null && ev.pointerId !== activePointerId) return;
      updatePctFromClientX(ev.clientX);
    });

    window.addEventListener("pointerup", endDrag);
    window.addEventListener("pointercancel", endDrag);
    window.addEventListener("blur", endDrag);

    splitDivider.addEventListener("dblclick", () => {
      state.splitPct = DEFAULT_SPLIT_PCT;
      writeStorage(STORAGE_SPLIT_PCT, state.splitPct);
      applySplitLayout();
    });

    splitDivider.addEventListener("keydown", (ev) => {
      if (!state.studioVisible) return;
      if (ev.key === "ArrowLeft") {
        ev.preventDefault();
        state.splitPct = Math.max(MIN_SPLIT_PCT, state.splitPct - 2);
      } else if (ev.key === "ArrowRight") {
        ev.preventDefault();
        state.splitPct = Math.min(MAX_SPLIT_PCT, state.splitPct + 2);
      } else if (ev.key === "Home") {
        ev.preventDefault();
        state.splitPct = MIN_SPLIT_PCT;
      } else if (ev.key === "End") {
        ev.preventDefault();
        state.splitPct = MAX_SPLIT_PCT;
      } else {
        return;
      }
      writeStorage(STORAGE_SPLIT_PCT, state.splitPct);
      applySplitLayout();
    });
  }

  // ---------------------------------------------------------------------------
  // 3 Keep-Alive BU Chat Iframes + Smart Background Pre-Warm
  // ---------------------------------------------------------------------------
  function attachChatIframeLoadGuard(slug, iframe) {
    const slot = buState[slug];
    if (!slot || !iframe) return;
    iframe.addEventListener("load", () => {
      if (slot.ready) return;
      if (slot.fallbackTimer) clearTimeout(slot.fallbackTimer);
      slot.fallbackTimer = setTimeout(() => {
        slot.fallbackTimer = null;
        slot.loadFallbackDone = true;
        if (state.activeSlug === slug) {
          renderChatSkeleton();
        }
        // Flush any queued prompt if iframe loaded even before explicit ready event
        if (pendingPrompts[slug]) {
          const queued = pendingPrompts[slug];
          delete pendingPrompts[slug];
          safePost(iframe, {
            type: "cantir:send_prompt",
            prompt: queued.prompt,
            autoSubmit: queued.autoSubmit,
          });
        }
      }, FALLBACK_SKELETON_HIDE_MS);
    });
  }

  function ensureBuMounted(slug) {
    const bu = BU_BY_SLUG[slug];
    const slot = buState[slug];
    if (!bu || !slot) return null;

    if (slot.prewarmTimer) {
      clearTimeout(slot.prewarmTimer);
      slot.prewarmTimer = null;
    }

    if (slot.mounted && slot.iframe) {
      return slot.iframe;
    }

    const iframe = document.createElement("iframe");
    iframe.id = `iframe-chat-${bu.slug}`;
    // CRITICAL: set `name` BEFORE `src` so window.name persists across `dsh` token 302/303 redirects!
    iframe.name = bu.embedName;
    iframe.className = `bu-chat-iframe${state.activeSlug === bu.slug ? " is-active" : ""}`;
    iframe.dataset.buSlug = bu.slug;
    iframe.title = `${bu.labelZh} AI 对话进程`;
    iframe.tabIndex = state.activeSlug === bu.slug ? 0 : -1;
    iframe.setAttribute("aria-hidden", state.activeSlug === bu.slug ? "false" : "true");

    slot.iframe = iframe;
    slot.mounted = true;
    slot.warming = true;
    attachChatIframeLoadGuard(bu.slug, iframe);

    if (chatStage) {
      chatStage.appendChild(iframe);
    }
    iframe.src = bu.src;
    renderBuDot(bu.slug);
    return iframe;
  }

  function scheduleBackgroundPrewarm() {
    if (state.prewarmScheduled) return;
    state.prewarmScheduled = true;

    if (!buState.finance.mounted) {
      buState.finance.prewarmTimer = setTimeout(() => {
        buState.finance.prewarmTimer = null;
        if (!buState.finance.mounted) {
          ensureBuMounted("finance");
        }
      }, PREWARM_FINANCE_DELAY_MS);
    }

    if (!buState.ecommerce.mounted) {
      buState.ecommerce.prewarmTimer = setTimeout(() => {
        buState.ecommerce.prewarmTimer = null;
        if (!buState.ecommerce.mounted) {
          ensureBuMounted("ecommerce");
        }
      }, PREWARM_ECOM_DELAY_MS);
    }
  }

  function switchBu(slug) {
    const targetBu = BU_BY_SLUG[slug];
    if (!targetBu) return;

    const targetIframe = ensureBuMounted(slug);
    state.activeSlug = slug;

    for (const bu of BU_LIST) {
      const slot = buState[bu.slug];
      if (!slot || !slot.iframe) continue;
      const isActive = bu.slug === slug;
      slot.iframe.classList.toggle("is-active", isActive);
      slot.iframe.tabIndex = isActive ? 0 : -1;
      slot.iframe.setAttribute("aria-hidden", isActive ? "false" : "true");
    }

    renderHeaderState();
    renderChatSkeleton();

    // Instantly notify persistent right Studio of active BU (0ms, ZERO reload!)
    safePost(studioIframe, {
      type: "cantir:set_active_bu",
      buId: targetBu.buId,
      slug: targetBu.slug,
      labelZh: targetBu.labelZh,
    });

    // Keep newly visible chat iframe's inline Context Sync pill fresh
    if (buState[slug].ready) {
      relayContextToChat(slug);
    }

    // Move keyboard focus cleanly into the newly active chat iframe
    if (targetIframe && targetIframe.contentWindow) {
      requestAnimationFrame(() => {
        try {
          targetIframe.contentWindow.focus();
        } catch (_err) {
          // Ignore focus restrictions
        }
      });
    }
  }

  // ---------------------------------------------------------------------------
  // Same-Origin `postMessage` Hub (STRICT origin validation on EVERY message!)
  // ---------------------------------------------------------------------------
  function isKnownChatSource(sourceWin, slug) {
    if (!sourceWin) return true;
    const slot = buState[slug];
    if (slot && slot.iframe && slot.iframe.contentWindow) {
      return sourceWin === slot.iframe.contentWindow;
    }
    return false;
  }

  function isStudioSource(sourceWin) {
    if (!sourceWin) return true;
    return Boolean(studioIframe && studioIframe.contentWindow && sourceWin === studioIframe.contentWindow);
  }

  function handleChatReady(data, sourceWin) {
    const bu =
      (typeof data.buSlug === "string" && BU_BY_SLUG[data.buSlug]) ||
      (typeof data.buId === "string" && BU_BY_ID[data.buId]) ||
      null;
    if (!bu) return;
    if (!isKnownChatSource(sourceWin, bu.slug)) return;

    const slot = buState[bu.slug];
    slot.mounted = true;
    slot.warming = false;
    slot.ready = true;
    if (slot.fallbackTimer) {
      clearTimeout(slot.fallbackTimer);
      slot.fallbackTimer = null;
    }

    renderBuDot(bu.slug);
    if (state.activeSlug === bu.slug) {
      renderChatSkeleton();
    }

    // Immediately sync Studio context into the ready chat pane
    relayContextToChat(bu.slug);

    // Flush any prompt queued while this BU was cold-booting
    if (pendingPrompts[bu.slug]) {
      const queued = pendingPrompts[bu.slug];
      delete pendingPrompts[bu.slug];
      safePost(slot.iframe, {
        type: "cantir:send_prompt",
        prompt: queued.prompt,
        autoSubmit: queued.autoSubmit,
      });
    }

    // Start smart background pre-warm 1.5s after Federation chat becomes ready
    if (bu.slug === "federation") {
      scheduleBackgroundPrewarm();
    }
  }

  function handleStudioState(data, sourceWin) {
    if (!isStudioSource(sourceWin)) return;

    const wasReady = state.studioReady;
    state.studioReady = true;
    if (studioFallbackTimer) {
      clearTimeout(studioFallbackTimer);
      studioFallbackTimer = null;
    }
    if (studioSkeleton) {
      studioSkeleton.classList.add("is-hidden");
    }

    // If user interacted with Shell header before Studio finished hydrating, flush overrides once
    let flushedDock = false;
    let flushedSuperAdmin = false;
    let flushedAiSync = false;
    if (!state.studioSyncedInitial) {
      state.studioSyncedInitial = true;
      if (state.activeSlug !== "federation") {
        const curBu = BU_BY_SLUG[state.activeSlug];
        if (curBu) {
          safePost(studioIframe, {
            type: "cantir:set_active_bu",
            buId: curBu.buId,
            slug: curBu.slug,
            labelZh: curBu.labelZh,
          });
        }
      }
      if (state.pendingStudioDockMode !== null) {
        flushedDock = true;
        safePost(studioIframe, { type: "cantir:set_dock_mode", mode: state.pendingStudioDockMode });
        state.pendingStudioDockMode = null;
      }
      if (state.pendingStudioSuperAdmin !== null) {
        flushedSuperAdmin = true;
        safePost(studioIframe, { type: "cantir:set_super_admin", enabled: state.pendingStudioSuperAdmin });
        state.pendingStudioSuperAdmin = null;
      }
      if (state.pendingStudioAiAutoSync !== null) {
        flushedAiSync = true;
        safePost(studioIframe, { type: "cantir:set_ai_auto_sync", enabled: state.pendingStudioAiAutoSync });
        state.pendingStudioAiAutoSync = null;
      }
    }

    if (typeof data.kbCount === "number" && Number.isFinite(data.kbCount)) {
      state.kbCount = data.kbCount;
    } else if (typeof data.kbEntriesCount === "number" && Number.isFinite(data.kbEntriesCount)) {
      state.kbCount = data.kbEntriesCount;
    }

    if (typeof data.selectedTablesCount === "number" && Number.isFinite(data.selectedTablesCount)) {
      state.selectedTablesCount = data.selectedTablesCount;
    } else if (typeof data.selectedCount === "number" && Number.isFinite(data.selectedCount)) {
      state.selectedTablesCount = data.selectedCount;
    }

    if (typeof data.activeStep === "number" && Number.isFinite(data.activeStep)) {
      state.activeStep = Math.min(6, Math.max(1, Math.round(data.activeStep)));
    }

    if (!flushedDock && (data.dockMode === "kb_library" || data.dockMode === "studio" || data.dockMode === "security")) {
      state.dockMode = data.dockMode;
    }

    if (!flushedSuperAdmin && typeof data.superAdminMode === "boolean") {
      state.superAdminMode = data.superAdminMode;
    }

    if (typeof data.deniedCount === "number" && Number.isFinite(data.deniedCount)) {
      state.deniedCount = data.deniedCount;
    } else if (typeof data.denied === "number" && Number.isFinite(data.denied)) {
      state.deniedCount = data.denied;
    }

    if (!flushedAiSync && typeof data.aiAutoSync === "boolean") {
      state.aiAutoSync = data.aiAutoSync;
    }

    if (typeof data.sseStatus === "string") {
      state.sseStatus = data.sseStatus;
    }

    const aiMsg = extractAiLinkText(data);
    if (aiMsg) {
      const msgKey = `${aiMsg}|${data.aiLinkTs || ""}`;
      if (msgKey !== state.lastAiLinkKey) {
        state.lastAiLinkKey = msgKey;
        triggerAiLinkFeedback(aiMsg);
      }
    } else if (!wasReady) {
      state.lastAiLinkKey = "";
    }

    renderHeaderState();
    relayContextToAllReadyChats();
  }

  function handleSendPromptFromStudio(data, sourceWin) {
    if (!isStudioSource(sourceWin)) return;
    if (typeof data.prompt !== "string" || !data.prompt.trim()) return;

    const activeBu = BU_BY_SLUG[state.activeSlug] || BU_LIST[0];
    const autoSubmit = data.autoSubmit !== false;
    const targetIframe = ensureBuMounted(activeBu.slug);
    const slot = buState[activeBu.slug];

    triggerAiLinkFeedback(`已向「${activeBu.labelZh}」发送 AI 协同指令`);

    if (slot && (slot.ready || slot.loadFallbackDone) && targetIframe) {
      safePost(targetIframe, {
        type: "cantir:send_prompt",
        prompt: data.prompt,
        autoSubmit,
      });
      try {
        targetIframe.contentWindow.focus();
      } catch (_err) {
        // ignore
      }
    } else {
      pendingPrompts[activeBu.slug] = { prompt: data.prompt, autoSubmit };
      renderChatSkeleton();
    }
  }

  function handlePromptAck(data) {
    if (data && data.ok === true) {
      triggerAiLinkFeedback("");
    } else if (data && data.ok === false) {
      triggerAiLinkFeedback("对话输入框正在准备中，请稍候重试");
    }
  }

  window.addEventListener("message", (ev) => {
    if (!(ev.origin === window.location.origin)) return;
    if (ev.source === window) return;
    const data = ev.data;
    if (!data || typeof data !== "object" || typeof data.type !== "string") return;

    switch (data.type) {
      case "cantir:chat_ready":
        handleChatReady(data, ev.source);
        break;
      case "cantir:studio_state":
        handleStudioState(data, ev.source);
        break;
      case "cantir:send_prompt":
        handleSendPromptFromStudio(data, ev.source);
        break;
      case "cantir:prompt_ack":
        handlePromptAck(data);
        break;
      default:
        break;
    }
  });

  // ---------------------------------------------------------------------------
  // Header Controls & Keyboard Shortcuts (`Alt+1 / Alt+2 / Alt+3`)
  // ---------------------------------------------------------------------------
  for (const bu of BU_LIST) {
    const btn = buButtons[bu.slug];
    if (!btn) continue;

    btn.addEventListener("click", () => {
      switchBu(bu.slug);
    });

    if (bu.slug !== "federation") {
      const prewarmNow = () => {
        if (!buState[bu.slug].mounted) {
          ensureBuMounted(bu.slug);
        }
      };
      btn.addEventListener("mouseenter", prewarmNow);
      btn.addEventListener("focus", prewarmNow);
    }
  }

  if (btnSuperAdmin) {
    btnSuperAdmin.addEventListener("click", () => {
      state.superAdminMode = !state.superAdminMode;
      if (!state.studioReady) {
        state.pendingStudioSuperAdmin = state.superAdminMode;
      }
      safePost(studioIframe, {
        type: "cantir:set_super_admin",
        enabled: state.superAdminMode,
      });
      renderHeaderState();
      relayContextToAllReadyChats();
    });
  }

  for (const mode of Object.keys(viewPills)) {
    const pill = viewPills[mode];
    if (!pill) continue;
    pill.addEventListener("click", () => {
      state.dockMode = mode;
      if (!state.studioVisible) {
        setStudioVisible(true);
      }
      if (!state.studioReady) {
        state.pendingStudioDockMode = mode;
      }
      safePost(studioIframe, {
        type: "cantir:set_dock_mode",
        mode,
      });
      renderHeaderState();
    });
  }

  if (btnAiLink) {
    btnAiLink.addEventListener("click", () => {
      state.aiAutoSync = !state.aiAutoSync;
      if (!state.studioReady) {
        state.pendingStudioAiAutoSync = state.aiAutoSync;
      }
      safePost(studioIframe, {
        type: "cantir:set_ai_auto_sync",
        enabled: state.aiAutoSync,
      });
      renderHeaderState();
      triggerAiLinkFeedback(state.aiAutoSync ? "AI 实时联动已开启" : "AI 自动跟随已暂停");
    });
  }

  if (btnToggleStudio) {
    btnToggleStudio.addEventListener("click", () => {
      setStudioVisible(!state.studioVisible);
    });
  }

  window.addEventListener("keydown", (ev) => {
    if (!ev.altKey || ev.ctrlKey || ev.metaKey) return;
    if (ev.code === "Digit1" || ev.key === "1") {
      ev.preventDefault();
      switchBu("federation");
    } else if (ev.code === "Digit2" || ev.key === "2") {
      ev.preventDefault();
      switchBu("finance");
    } else if (ev.code === "Digit3" || ev.key === "3") {
      ev.preventDefault();
      switchBu("ecommerce");
    }
  });

  // ---------------------------------------------------------------------------
  // Initial Mount Guards, ResizeObserver & Passive Bootstrap Poll
  // ---------------------------------------------------------------------------
  attachChatIframeLoadGuard("federation", buState.federation.iframe);

  if (studioIframe) {
    studioIframe.addEventListener("load", () => {
      if (state.studioReady) return;
      if (studioFallbackTimer) clearTimeout(studioFallbackTimer);
      studioFallbackTimer = setTimeout(() => {
        studioFallbackTimer = null;
        if (studioSkeleton) studioSkeleton.classList.add("is-hidden");
      }, FALLBACK_SKELETON_HIDE_MS);
    });
  }

  if (typeof ResizeObserver !== "undefined" && buSwitcher) {
    const ro = new ResizeObserver(() => positionActiveBuSlider());
    ro.observe(buSwitcher);
  }
  window.addEventListener("resize", positionActiveBuSlider);

  // Passive read-only bootstrap check (never spawns stopped dsh processes)
  fetch("/api/cantir/bootstrap", { headers: { Accept: "application/json" } })
    .then((res) => (res.ok ? res.json() : null))
    .then((boot) => {
      if (!boot || !Array.isArray(boot.bu_instances)) return;
      for (const inst of boot.bu_instances) {
        const slug = inst && inst.bu_slug;
        if (!slug || !buState[slug]) continue;
        // If another tab already started finance/ecommerce earlier, gently note it via hover/prewarm
        if (inst.status === "running" && slug === "federation" && !buState.federation.ready) {
          buState.federation.warming = true;
          renderBuDot(slug);
        }
      }
    })
    .catch(() => {
      // Non-fatal; iframes drive authoritative readiness
    });

  setupSplitDivider();
  applySplitLayout();
  renderHeaderState();
  renderChatSkeleton();
  requestAnimationFrame(positionActiveBuSlider);
})();
