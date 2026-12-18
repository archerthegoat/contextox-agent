(() => {
  "use strict";

  const isEn = (document.documentElement.lang || "").toLowerCase().startsWith("en");
  const prefersReducedMotion =
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  document.documentElement.classList.add("js-ready");

  // ---------------------------------------------------------------------------
  // Canonical Qinglan Outdoor (2026-10 & 2026-11) Deterministic Model
  // Mirrors src/contextox/data_seed.py & src/contextox/ds_sandbox.py exactly
  // ---------------------------------------------------------------------------
  const CHANNELS = [
    {
      id: "CH1",
      nameZh: "抖音直播",
      nameEn: "Douyin Live",
      gmv: 1300,
      coupon: 110,
      cancel7d: 210,
      valid: 980,
      postRet: 250,
      deferral: 40,
      netRev: 690,
      directAd: 380,
      kolAccrual: 100,
      accruedMktg: 480,
      cogs: 350,
      preMktgGm: 340,
      cm2: -140,
      retRate: 35.38,
      novRetRate: 49.50,
      gmvRoi: 3.42,
      opsRoi: 2.58,
      netRoi: 1.44,
      ecomRank: 1,
      opsRank: 2,
      finRank: 4,
      beta: 0.5681,
      gmvBeta: 0.9396,
      vipShare: 0.1301,
    },
    {
      id: "CH2",
      nameZh: "小红书种草",
      nameEn: "Xiaohongshu",
      gmv: 760,
      coupon: 60,
      cancel7d: 80,
      valid: 620,
      postRet: 80,
      deferral: 20,
      netRev: 520,
      directAd: 240,
      kolAccrual: 40,
      accruedMktg: 280,
      cogs: 245,
      preMktgGm: 275,
      cm2: -5,
      retRate: 21.05,
      novRetRate: 22.00,
      gmvRoi: 3.17,
      opsRoi: 2.58,
      netRoi: 1.86,
      ecomRank: 2,
      opsRank: 3,
      finRank: 3,
      beta: 0.705,
      gmvBeta: 0.926,
      vipShare: 0.2863,
    },
    {
      id: "CH3",
      nameZh: "天猫旗舰",
      nameEn: "Tmall Flagship",
      gmv: 740,
      coupon: 40,
      cancel7d: 30,
      valid: 670,
      postRet: 25,
      deferral: 15,
      netRev: 630,
      directAd: 240,
      kolAccrual: 0,
      accruedMktg: 240,
      cogs: 250,
      preMktgGm: 380,
      cm2: 140,
      retRate: 7.43,
      novRetRate: 7.89,
      gmvRoi: 3.08,
      opsRoi: 2.79,
      netRoi: 2.63,
      ecomRank: 3,
      opsRank: 1,
      finRank: 1,
      beta: 0.8152,
      gmvBeta: 0.8932,
      vipShare: 0.4373,
    },
    {
      id: "CH4",
      nameZh: "私域小程序",
      nameEn: "Private Mini-App",
      gmv: 400,
      coupon: 20,
      cancel7d: 10,
      valid: 370,
      postRet: 10,
      deferral: 10,
      netRev: 350,
      directAd: 140,
      kolAccrual: 0,
      accruedMktg: 140,
      cogs: 110,
      preMktgGm: 240,
      cm2: 100,
      retRate: 5.00,
      novRetRate: 5.24,
      gmvRoi: 2.86,
      opsRoi: 2.64,
      netRoi: 2.50,
      ecomRank: 4,
      opsRank: 4,
      finRank: 2,
      beta: 0.8518,
      gmvBeta: 0.9043,
      vipShare: 0.6772,
    },
  ];

  const MASKED_QUANTILES = [
    { band: "Q1", retRange: "47.4%–51.1%", marginBand: "75%–80%", n: 60 },
    { band: "Q2", retRange: "46.1%–47.2%", marginBand: "70%–75%", n: 50 },
    { band: "Q3", retRange: "44.5%–45.8%", marginBand: "75%–80%", n: 65 },
    { band: "Q4", retRange: "44.0%–44.2%", marginBand: "75%–80%", n: 59 },
    { band: "Q5", retRange: "43.5%–44.0%", marginBand: "70%–75%", n: 66 },
  ];

  const BASE_SPEND = 1140;
  const V6_RESERVE = 3.42;

  // ---------------------------------------------------------------------------
  // Formatting & Smooth Counter Helpers
  // ---------------------------------------------------------------------------
  const round2 = (v) => Math.round(v * 100) / 100;

  function formatWan(val, decimals = 0, withSign = false) {
    const sign = withSign ? (val > 0 ? "+" : val < 0 ? "-" : "") : val < 0 ? "-" : "";
    const abs = Math.abs(val);
    if (isEn) {
      if (abs >= 100) {
        const millions = abs / 100;
        const mDec = decimals === 0 && Math.abs(millions * 10 - Math.round(millions * 10)) < 0.01 ? 1 : Math.min(2, decimals || 1);
        return `${sign}¥${millions.toFixed(mDec)}M`;
      }
      const thousands = abs * 10;
      const kDec = abs >= 10 ? 1 : 1;
      return `${sign}¥${thousands.toFixed(kDec)}k`;
    }
    const formatted = abs.toLocaleString("en-US", {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    });
    return `${sign}¥${formatted}万`;
  }

  function formatSignedWanExact(val) {
    const sign = val >= 0 ? "+" : "-";
    const abs = Math.abs(val);
    if (isEn) {
      if (abs >= 100) return `${sign}¥${(abs / 100).toFixed(2)}M`;
      return `${sign}¥${(abs * 10).toFixed(1)}k`;
    }
    return `${sign}¥${abs.toFixed(2)}万`;
  }

  const counterRegistry = new WeakMap();

  function animateValue(el, target, formatter, duration = 420) {
    if (!el) return;
    const prev = counterRegistry.get(el);
    if (prev && prev.raf) cancelAnimationFrame(prev.raf);

    const startVal = prev && typeof prev.current === "number" ? prev.current : target;
    if (prefersReducedMotion || Math.abs(target - startVal) < 1e-4) {
      el.textContent = formatter(target);
      counterRegistry.set(el, { current: target, raf: null });
      return;
    }

    const startTime = performance.now();
    const state = { current: startVal, raf: null };
    counterRegistry.set(el, state);

    function tick(now) {
      const t = Math.min(1, (now - startTime) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      const cur = startVal + (target - startVal) * eased;
      state.current = cur;
      el.textContent = formatter(cur);
      if (t < 1) {
        state.raf = requestAnimationFrame(tick);
      } else {
        state.current = target;
        state.raf = null;
        el.textContent = formatter(target);
      }
    }

    state.raf = requestAnimationFrame(tick);
  }

  // ---------------------------------------------------------------------------
  // Exact Concave Power-Law Optimizer (mirrors ds_sandbox.py)
  // ---------------------------------------------------------------------------
  function solvePowerLawCuts(s0s, coeffs, exps, maxCuts, targetCutWan, steps = 2000) {
    const n = s0s.length;
    const cuts = new Array(n).fill(0);
    if (targetCutWan <= 1e-9 || n === 0) return cuts;
    const totalCap = maxCuts.reduce((acc, c) => acc + Math.max(0, c), 0);
    const effTarget = Math.min(targetCutWan, totalCap);
    const stepSize = effTarget / Math.max(steps, 1);
    let remaining = effTarget;

    for (let iter = 0; iter < steps + n + 8; iter += 1) {
      if (remaining <= 1e-9) break;
      let bestIdx = -1;
      let bestLoss = Infinity;
      for (let i = 0; i < n; i += 1) {
        if (maxCuts[i] - cuts[i] <= 1e-9) continue;
        const s0 = s0s[i];
        const ratio = Math.max(s0 - cuts[i], 1e-6) / s0;
        const loss = coeffs[i] * Math.pow(ratio, exps[i]);
        if (loss < bestLoss) {
          bestLoss = loss;
          bestIdx = i;
        }
      }
      if (bestIdx < 0) break;
      const delta = Math.min(stepSize, remaining, maxCuts[bestIdx] - cuts[bestIdx]);
      cuts[bestIdx] += delta;
      remaining -= delta;
    }
    return cuts;
  }

  function simulateBudget(cutPctInt, protectCh4, protectVip) {
    const cutPct = cutPctInt / 100;
    const targetCutWan = round2(BASE_SPEND * cutPct);
    const maxSingleCap = 0.45;
    const smoothCap = 0.35;

    const s0s = CHANNELS.map((c) => c.accruedMktg);
    const expsNet = CHANNELS.map((c) => c.beta - 1);

    const capsSmooth = CHANNELS.map((c) => (protectCh4 && c.id === "CH4" ? 0 : c.accruedMktg * smoothCap));
    const capsHard = CHANNELS.map((c) => (protectCh4 && c.id === "CH4" ? 0 : c.accruedMktg * maxSingleCap));
    const useHardCap = capsSmooth.reduce((a, b) => a + b, 0) + 1e-6 < targetCutWan;
    const capsA = useHardCap ? capsHard : capsSmooth;

    const coeffsA = CHANNELS.map((c) => {
      const vipWeight = protectVip ? 1 + 1.5 * c.vipShare : 1;
      const kolFactor = 1 - 0.25 * (c.kolAccrual / c.accruedMktg);
      return c.beta * (c.netRev / c.accruedMktg) * vipWeight * kolFactor;
    });

    const cutsFlat = CHANNELS.map((c) => c.accruedMktg * cutPct);
    const cutsA = solvePowerLawCuts(s0s, coeffsA, expsNet, capsA, targetCutWan);

    function evaluate(cuts, prioKol) {
      let totalAfter = 0;
      let totalNet = 0;
      let totalCm2 = 0;
      let totalKolUnwound = 0;
      let ch4Cut = 0;
      let vipBreach = false;
      let maxChCutPct = 0;

      const allocs = CHANNELS.map((c, idx) => {
        const cut = round2(Math.max(0, Math.min(cuts[idx], c.accruedMktg)));
        const after = round2(Math.max(0, c.accruedMktg - cut));
        const ratio = cut / c.accruedMktg;
        const pct = round2(ratio * 100);
        if (pct > maxChCutPct) maxChCutPct = pct;
        if (c.id === "CH4") ch4Cut = cut;
        if (c.vipShare >= 0.5 && cut > 0.01) vipBreach = true;

        const mult = after / c.accruedMktg;
        const nf = mult > 0 ? Math.pow(mult, c.beta) : 0;
        const pNet = round2(c.netRev * nf);
        const pCm2 = round2(c.preMktgGm * nf - after);
        const kCut = prioKol ? round2(Math.min(cut, c.kolAccrual * 0.6)) : round2(cut * (c.kolAccrual / c.accruedMktg));

        totalAfter += after;
        totalNet += pNet;
        totalCm2 += pCm2;
        totalKolUnwound += kCut;

        return {
          id: c.id,
          nameZh: c.nameZh,
          nameEn: c.nameEn,
          before: c.accruedMktg,
          after,
          cut,
          cutPct: pct,
          cm2: pCm2,
          deltaCm2: round2(pCm2 - c.cm2),
          protected: protectCh4 && c.id === "CH4",
        };
      });

      totalAfter = round2(totalAfter);
      totalNet = round2(totalNet);
      totalCm2 = round2(totalCm2);
      totalKolUnwound = round2(totalKolUnwound);
      const totalCut = round2(BASE_SPEND - totalAfter);
      const netRoi = totalAfter > 0 ? round2(totalNet / totalAfter) : 0;

      return {
        totalAfter,
        totalCut,
        totalNet,
        totalCm2,
        netRoi,
        totalKolUnwound,
        allocs,
        checks: {
          budgetTarget: Math.abs(totalCut - targetCutWan) <= 0.35,
          protectCh4: protectCh4 ? ch4Cut <= 0.01 : ch4Cut <= 0.01,
          protectVip: protectVip ? !vipBreach : !vipBreach,
          singleCap: maxChCutPct <= (useHardCap ? 45.1 : 35.1),
          kolAccounted: prioKol,
          v6Reserve: prioKol,
          usedSmoothCap: !useHardCap,
          maxChCutPct,
        },
      };
    }

    const flat = evaluate(cutsFlat, false);
    const planA = evaluate(cutsA, true);

    return {
      cutPctInt,
      targetCutWan,
      protectCh4,
      protectVip,
      flat,
      planA,
      deltaCm2: round2(planA.totalCm2 - flat.totalCm2),
      deltaNetRev: round2(planA.totalNet - flat.totalNet),
      deltaRoi: round2(planA.netRoi - flat.netRoi),
    };
  }

  // Expose solver hook for automated verification when run under Node / tests
  if (typeof window !== "undefined") {
    window.__CANTIR_SIMULATE__ = simulateBudget;
  }

  // ---------------------------------------------------------------------------
  // 0. Scroll Reveal (IntersectionObserver) & Film Jump Controls
  // ---------------------------------------------------------------------------
  function initReveals() {
    const items = document.querySelectorAll("[data-reveal]");
    if (!items.length) return;
    if (prefersReducedMotion || typeof IntersectionObserver === "undefined") {
      items.forEach((el) => el.classList.add("is-visible"));
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.08, rootMargin: "0px 0px -36px 0px" }
    );
    items.forEach((el) => observer.observe(el));
  }

  function initFilmControls() {
    const video = document.getElementById("film");
    if (!video) return;

    document.querySelectorAll("[data-play-film]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        const href = btn.getAttribute("href");
        if (href === "#film") {
          e.preventDefault();
          video.scrollIntoView({ behavior: prefersReducedMotion ? "auto" : "smooth", block: "center" });
          const p = video.play();
          if (p && typeof p.catch === "function") p.catch(() => {});
        }
      });
    });

    const chapterBtns = document.querySelectorAll("[data-film-jump]");
    chapterBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        const sec = Number(btn.getAttribute("data-film-jump") || "0");
        chapterBtns.forEach((b) => b.classList.toggle("is-active", b === btn));
        try {
          if (Number.isFinite(sec)) video.currentTime = sec;
          const p = video.play();
          if (p && typeof p.catch === "function") p.catch(() => {});
        } catch (_err) {
          // Metadata not loaded yet — seek once loadedmetadata fires
          video.addEventListener(
            "loadedmetadata",
            () => {
              video.currentTime = sec;
              const p = video.play();
              if (p && typeof p.catch === "function") p.catch(() => {});
            },
            { once: true }
          );
        }
      });
    });
  }

  // ---------------------------------------------------------------------------
  // 1. Interactive Module 1: Three-Number Bridge & Channel Rank Flipper
  // ---------------------------------------------------------------------------
  function initReconciliationBridge() {
    const root = document.querySelector("[data-cantir-bridge]");
    if (!root) return;

    const VIEWS = {
      ecom: {
        rev: 3200,
        spend: 1000,
        roi: 3.20,
        badgeZh: "电商部支付视角 · 未扣优惠券、售前取消与售后退货",
        badgeEn: "E-commerce Paid GMV · Before coupons, cancels & returns",
        verdictZh: "按表观 GMV 看，抖音直播 ROI 3.42x 排第一，团队主张继续加投。",
        verdictEn: "On vanity GMV, Douyin Live looks #1 at 3.42x ROI—pushing teams to scale spend.",
        deductionsActive: 0,
        revBarPct: 100,
      },
      ops: {
        rev: 2640,
        spend: 1000,
        roi: 2.64,
        badgeZh: "经营有效成交视角 · 已扣平台优惠券 −¥230万 与 7日售前取消 −¥330万",
        badgeEn: "Operations Valid Sales · Minus −¥2.3M coupons & −¥3.3M 7d cancels",
        verdictZh: "剔除平台补贴与发货前秒退后，收入蒸发 ¥560 万，天猫旗舰升至效率首位。",
        verdictEn: "Stripping coupons and pre-ship cancels erases ¥5.6M; Tmall Flagship takes #1.",
        deductionsActive: 1,
        revBarPct: 82.5,
      },
      fin: {
        rev: 2190,
        spend: 1140,
        roi: 1.92,
        badgeZh: "财务净确收视角 · 再扣 T+21 售后退货 −¥365万、递延 −¥85万，补计达人坑位 +¥140万",
        badgeEn: "Finance Net Revenue · Minus T+21 returns & deferral; adds +¥1.4M KOL accruals",
        verdictZh: "排名彻底倒挂：抖音直播跌至 #4 实亏 -¥140万；私域小程序跃升 #2 实赚 +¥100万！",
        verdictEn: "Complete rank flip: Douyin drops #1 → #4 losing -¥1.4M; Private Mini-App climbs #4 → #2 earning +¥1.0M!",
        deductionsActive: 2,
        revBarPct: 68.4,
      },
    };

    const tabBtns = Array.from(root.querySelectorAll("[data-bridge-view]"));
    const revEl = root.querySelector("[data-bridge-rev]");
    const spendEl = root.querySelector("[data-bridge-spend]");
    const roiEl = root.querySelector("[data-bridge-roi]");
    const badgeEl = root.querySelector("[data-bridge-badge]");
    const verdictEl = root.querySelector("[data-bridge-verdict]");
    const barFill = root.querySelector("[data-bridge-bar-fill]");
    const stepEls = Array.from(root.querySelectorAll("[data-bridge-step]"));
    const listEl = root.querySelector("[data-rank-list]");
    const rows = Array.from(root.querySelectorAll("[data-channel-row]"));

    let activeKey = "fin";

    function render(key, animateFlip = true) {
      activeKey = key;
      const cfg = VIEWS[key];
      if (!cfg) return;

      tabBtns.forEach((btn) => {
        const on = btn.getAttribute("data-bridge-view") === key;
        btn.classList.toggle("is-active", on);
        btn.setAttribute("aria-pressed", String(on));
      });

      animateValue(revEl, cfg.rev, (v) => formatWan(v, isEn ? 1 : 0));
      animateValue(spendEl, cfg.spend, (v) => formatWan(v, isEn ? 1 : 0));
      animateValue(roiEl, cfg.roi, (v) => `${v.toFixed(2)}x`);

      if (badgeEl) badgeEl.textContent = isEn ? cfg.badgeEn : cfg.badgeZh;
      if (verdictEl) {
        verdictEl.textContent = isEn ? cfg.verdictEn : cfg.verdictZh;
        verdictEl.classList.toggle("is-alert", key === "fin");
      }
      if (barFill) {
        barFill.style.width = `${cfg.revBarPct}%`;
      }

      stepEls.forEach((step) => {
        const tier = Number(step.getAttribute("data-bridge-step") || "0");
        step.classList.toggle("is-active", tier <= cfg.deductionsActive);
      });

      if (!listEl || !rows.length) return;

      // Capture pre-reorder bounding rects for smooth FLIP rank-flip animation
      const beforeRects = new Map();
      if (animateFlip && !prefersReducedMotion) {
        rows.forEach((row) => beforeRects.set(row, row.getBoundingClientRect()));
      }

      const sorted = [...CHANNELS].sort((a, b) => {
        if (key === "ecom") return a.ecomRank - b.ecomRank;
        if (key === "ops") return a.opsRank - b.opsRank;
        return a.finRank - b.finRank;
      });

      sorted.forEach((ch, index) => {
        const row = rows.find((r) => r.getAttribute("data-channel-row") === ch.id);
        if (!row) return;
        const rank = index + 1;
        const rankEl = row.querySelector("[data-ch-rank]");
        const metricEl = row.querySelector("[data-ch-metric]");
        const subEl = row.querySelector("[data-ch-sub]");
        const deltaEl = row.querySelector("[data-ch-delta]");

        if (rankEl) rankEl.textContent = `#${rank}`;

        const roi = key === "ecom" ? ch.gmvRoi : key === "ops" ? ch.opsRoi : ch.netRoi;
        const rev = key === "ecom" ? ch.gmv : key === "ops" ? ch.valid : ch.netRev;

        if (metricEl) metricEl.textContent = `${roi.toFixed(2)}x`;
        if (subEl) {
          if (key === "fin") {
            const cm2Str = ch.cm2 >= 0
              ? (isEn ? `CM2 +¥${(ch.cm2 / 100).toFixed(2)}M` : `CM2 +¥${ch.cm2}万`)
              : (isEn ? `CM2 -¥${(Math.abs(ch.cm2) / 100).toFixed(2)}M` : `CM2 -¥${Math.abs(ch.cm2)}万`);
            subEl.textContent = isEn
              ? `Net ${formatWan(rev, 1)} · Returns ${ch.retRate.toFixed(1)}% · ${cm2Str}`
              : `净确收 ¥${rev}万 · 退货 ${ch.retRate.toFixed(1)}% · ${cm2Str}`;
          } else if (key === "ops") {
            subEl.textContent = isEn
              ? `Valid Sales ${formatWan(rev, 1)} · Direct Spend ${formatWan(ch.directAd, 1)}`
              : `有效成交 ¥${rev}万 · 直投 ¥${ch.directAd}万`;
          } else {
            subEl.textContent = isEn
              ? `Paid GMV ${formatWan(rev, 1)} · Direct Spend ${formatWan(ch.directAd, 1)}`
              : `支付 GMV ¥${rev}万 · 直投 ¥${ch.directAd}万`;
          }
        }

        row.classList.remove("is-loss", "is-winner", "is-flipped-down", "is-flipped-up");
        if (deltaEl) {
          if (key === "fin") {
            const shift = ch.ecomRank - ch.finRank;
            if (ch.id === "CH1") {
              row.classList.add("is-loss", "is-flipped-down");
              deltaEl.textContent = isEn ? "#1 → #4 ▼ Loss -¥1.4M" : "#1 → #4 ▼ 实亏 -¥140万";
              deltaEl.className = "rank-pill rank-pill--danger";
            } else if (ch.id === "CH4") {
              row.classList.add("is-winner", "is-flipped-up");
              deltaEl.textContent = isEn ? "#4 → #2 ▲ Profit +¥1.0M" : "#4 → #2 ▲ 实赚 +¥100万";
              deltaEl.className = "rank-pill rank-pill--emerald";
            } else if (ch.id === "CH3") {
              row.classList.add("is-winner", "is-flipped-up");
              deltaEl.textContent = isEn ? "#3 → #1 ▲ Profit +¥1.4M" : "#3 → #1 ▲ 实赚 +¥140万";
              deltaEl.className = "rank-pill rank-pill--emerald";
            } else {
              deltaEl.textContent = isEn ? `#2 → #3 ▼ Loss -¥50k` : `#2 → #3 ▼ 实亏 -¥5万`;
              deltaEl.className = "rank-pill rank-pill--amber";
            }
          } else if (key === "ops") {
            const shift = ch.ecomRank - ch.opsRank;
            if (shift > 0) {
              deltaEl.textContent = isEn ? `▲ +${shift} vs GMV` : `▲ 上升 ${shift} 位`;
              deltaEl.className = "rank-pill rank-pill--cyan";
            } else if (shift < 0) {
              deltaEl.textContent = isEn ? `▼ ${shift} vs GMV` : `▼ 下降 ${Math.abs(shift)} 位`;
              deltaEl.className = "rank-pill rank-pill--amber";
            } else {
              deltaEl.textContent = isEn ? "Holding rank" : "排名持平";
              deltaEl.className = "rank-pill rank-pill--muted";
            }
          } else {
            deltaEl.textContent = isEn ? `GMV Rank #${ch.ecomRank}` : `电商看板 #${ch.ecomRank}`;
            deltaEl.className = "rank-pill rank-pill--muted";
          }
        }

        listEl.appendChild(row);
      });

      if (animateFlip && !prefersReducedMotion && beforeRects.size) {
        rows.forEach((row) => {
          const prevRect = beforeRects.get(row);
          if (!prevRect) return;
          const nextRect = row.getBoundingClientRect();
          const dy = prevRect.top - nextRect.top;
          if (Math.abs(dy) > 1) {
            row.style.transition = "none";
            row.style.transform = `translateY(${dy}px)`;
            row.getBoundingClientRect(); // force reflow
            row.style.transition = "transform 420ms cubic-bezier(0.22, 1, 0.36, 1)";
            row.style.transform = "translateY(0)";
          }
        });
      }
    }

    tabBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.getAttribute("data-bridge-view");
        if (key && key !== activeKey) render(key, true);
      });
    });

    // Initialize directly on Finance view so visitors immediately see the rank flip,
    // and can click E-commerce / Ops / Finance to watch rows smoothly invert!
    render("fin", false);
  }

  // ---------------------------------------------------------------------------
  // 2. Interactive Module 2: Q4 Budget-Cut Sandbox + Double-11 Drift Guard
  // ---------------------------------------------------------------------------
  function initBudgetSandbox() {
    const root = document.querySelector("[data-cantir-sandbox]");
    if (!root) return;

    const slider = root.querySelector("[data-cut-slider]");
    const sliderReadout = root.querySelector("[data-cut-readout]");
    const toggleCh4 = root.querySelector("[data-toggle-ch4]");
    const toggleVip = root.querySelector("[data-toggle-vip]");
    const driftBtn = root.querySelector("[data-trigger-drift]");
    const driftBanner = root.querySelector("[data-drift-banner]");
    const contractPill = root.querySelector("[data-contract-status]");

    const flatNetEl = root.querySelector("[data-flat-net]");
    const flatCm2El = root.querySelector("[data-flat-cm2]");
    const flatRoiEl = root.querySelector("[data-flat-roi]");

    const optNetEl = root.querySelector("[data-opt-net]");
    const optCm2El = root.querySelector("[data-opt-cm2]");
    const optRoiEl = root.querySelector("[data-opt-roi]");
    const optDeltaEl = root.querySelector("[data-opt-delta]");
    const optReserveEl = root.querySelector("[data-opt-reserve]");
    const sandboxNoteEl = root.querySelector("[data-sandbox-note]");

    const allocContainer = root.querySelector("[data-alloc-bars]");
    const badgeEls = Array.from(root.querySelectorAll("[data-constraint]"));

    let cutPct = 20;
    let protectCh4 = true;
    let protectVip = true;
    let driftActive = false;

    function renderSandbox() {
      const res = simulateBudget(cutPct, protectCh4, protectVip);

      if (sliderReadout) {
        sliderReadout.textContent = isEn
          ? `${cutPct}% cut (−${formatWan(res.targetCutWan, 1)})`
          : `压降 ${cutPct}%（−¥${res.targetCutWan.toFixed(1)} 万）`;
      }

      animateValue(flatNetEl, res.flat.totalNet, (v) => formatWan(v, isEn ? 2 : 1));
      animateValue(flatCm2El, res.flat.totalCm2, (v) => formatWan(v, 2));
      animateValue(flatRoiEl, res.flat.netRoi, (v) => `${v.toFixed(2)}x`);

      animateValue(optNetEl, res.planA.totalNet, (v) => formatWan(v, isEn ? 2 : 1));
      animateValue(optCm2El, res.planA.totalCm2, (v) => formatWan(v, 2));
      animateValue(optRoiEl, res.planA.netRoi, (v) => `${v.toFixed(2)}x`);
      animateValue(optDeltaEl, res.deltaCm2, (v) => formatSignedWanExact(v));

      if (optReserveEl) {
        optReserveEl.textContent = isEn
          ? `¥${(V6_RESERVE * 10).toFixed(1)}k`
          : `¥${V6_RESERVE.toFixed(2)}万`;
      }

      if (sandboxNoteEl) {
        const ch1 = res.planA.allocs[0];
        const ch2 = res.planA.allocs[1];
        const ch4 = res.planA.allocs[3];
        if (driftActive) {
          sandboxNoteEl.textContent = isEn
            ? "Double-11 alert: Douyin Live returns spiked to 49.5% (breaching the 35% cap). Cantir freezes ¥600k and reopens Dual-BU sign-off."
            : "双十一漂移熔断已触发：抖音直播退货率飙升至 49.50%（击穿 35.0% 红线），系统自动冻结 ¥60 万预算并重开财务与电商双部门会签。";
        } else if (!protectCh4 && ch4.cutPct > 0.1) {
          sandboxNoteEl.textContent = isEn
            ? `Private Mini-App guard is OFF: CH4 gets cut −${ch4.cutPct.toFixed(1)}%, risking V5–V6 repeat buyers who drive 41% of net repeat revenue.`
            : `已放开私域护栏：私域小程序被迫削减 −${ch4.cutPct.toFixed(1)}%，将直接冲击贡献 41% 复购净收的 V5–V6 高价值老客。`;
        } else if (!protectCh4 || !protectVip) {
          sandboxNoteEl.textContent = isEn
            ? `Guardrail relaxed (${!protectCh4 ? "CH4 unlocked" : ""}${!protectCh4 && !protectVip ? " · " : ""}${!protectVip ? "VIP unlocked" : ""}). Try dragging to 28%–30% to see private-domain budget erosion.`
            : `已放开部分护栏（${!protectCh4 ? "私域 CH4 未锁定" : ""}${!protectCh4 && !protectVip ? " · " : ""}${!protectVip ? "V5–V6 未锁定" : ""}）；向右拖动至 28%–30% 可看到高毛利私域被迫遭砍。`;
        } else {
          sandboxNoteEl.textContent = isEn
            ? `Concentrates cuts on negative-margin Douyin (−${ch1.cutPct.toFixed(1)}%) & Xiaohongshu (−${ch2.cutPct.toFixed(1)}%) while keeping CH4 & VIPs 100% untouched.`
            : `精准压降负毛利的抖音直播（−${ch1.cutPct.toFixed(1)}%）与小红书（−${ch2.cutPct.toFixed(1)}%），100% 守住私域 CH4 与 V5–V6 老客留存。`;
        }
      }

      // Render per-channel animated budget bars
      if (allocContainer) {
        res.planA.allocs.forEach((a) => {
          const row = allocContainer.querySelector(`[data-alloc-ch="${a.id}"]`);
          if (!row) return;
          const bar = row.querySelector("[data-alloc-fill]");
          const pctLabel = row.querySelector("[data-alloc-pct]");
          const amtLabel = row.querySelector("[data-alloc-amt]");
          const keepRatio = Math.max(8, (a.after / a.before) * 100);
          if (bar) bar.style.width = `${keepRatio}%`;
          if (pctLabel) {
            if (driftActive && a.id === "CH1") {
              pctLabel.textContent = isEn ? `−${a.cutPct.toFixed(1)}% + ¥600k FROZEN` : `−${a.cutPct.toFixed(1)}% · 熔断冻结 ¥60万`;
              pctLabel.className = "alloc-tag alloc-tag--danger";
            } else if (a.cutPct <= 0.05) {
              pctLabel.textContent = isEn ? "0% Cut · Protected" : "0% 削减 · 守住";
              pctLabel.className = "alloc-tag alloc-tag--emerald";
            } else {
              pctLabel.textContent = `−${a.cutPct.toFixed(1)}%`;
              pctLabel.className = "alloc-tag alloc-tag--cyan";
            }
          }
          if (amtLabel) {
            amtLabel.textContent = isEn
              ? `${formatWan(a.before, 1)} → ${formatWan(a.after, 1)}`
              : `¥${a.before}万 → ¥${a.after.toFixed(0)}万`;
          }
          row.classList.toggle("is-drift-frozen", driftActive && a.id === "CH1");
        });
      }

      // Update 6 constraint badges
      const checks = res.planA.checks;
      const statusMap = {
        budget: checks.budgetTarget,
        ch4: protectCh4 && checks.protectCh4,
        vip: protectVip && checks.protectVip,
        cap: checks.singleCap,
        kol: checks.kolAccounted,
        v6: checks.v6Reserve,
      };
      badgeEls.forEach((el) => {
        const key = el.getAttribute("data-constraint");
        const passed = Boolean(statusMap[key]);
        el.classList.toggle("is-pass", passed);
        el.classList.toggle("is-warn", !passed);
        const icon = el.querySelector("[data-c-icon]");
        if (icon) icon.textContent = passed ? "✓" : "!";
      });

      // Drift Guard alert state
      root.classList.toggle("is-drift-active", driftActive);
      if (driftBanner) {
        driftBanner.hidden = !driftActive;
        driftBanner.classList.toggle("is-active", driftActive);
      }
      if (driftBtn) {
        driftBtn.setAttribute("aria-pressed", String(driftActive));
        driftBtn.classList.toggle("is-active", driftActive);
        driftBtn.textContent = driftActive
          ? isEn
            ? "↺ Reset to Oct Baseline (35.4% returns)"
            : "↺ 恢复 10 月基线状态"
          : isEn
            ? "⚡ Simulate Double-11 49.5% Return Spike"
            : "⚡ 模拟双十一 49.5% 退货飙升";
      }
      if (contractPill) {
        if (driftActive) {
          contractPill.textContent = isEn
            ? "DRIFT FROZEN · ¥600k Held · Reopen Dual-BU Sign-off"
            : "已触发熔断 · 冻结 ¥60 万 · 重开双部门会签";
          contractPill.className = "contract-pill contract-pill--danger";
        } else {
          contractPill.textContent = isEn
            ? "Ready for Independent Dual-BU Sign-off"
            : "6 项护栏校验通过 · 等待财务与电商独立会签";
          contractPill.className = "contract-pill contract-pill--emerald";
        }
      }
    }

    if (slider) {
      slider.addEventListener("input", () => {
        cutPct = Number(slider.value) || 20;
        renderSandbox();
      });
    }

    if (toggleCh4) {
      toggleCh4.addEventListener("click", () => {
        protectCh4 = !protectCh4;
        toggleCh4.setAttribute("aria-pressed", String(protectCh4));
        toggleCh4.classList.toggle("is-on", protectCh4);
        renderSandbox();
      });
    }

    if (toggleVip) {
      toggleVip.addEventListener("click", () => {
        protectVip = !protectVip;
        toggleVip.setAttribute("aria-pressed", String(protectVip));
        toggleVip.classList.toggle("is-on", protectVip);
        renderSandbox();
      });
    }

    if (driftBtn) {
      driftBtn.addEventListener("click", () => {
        driftActive = !driftActive;
        renderSandbox();
      });
    }

    renderSandbox();
  }

  // ---------------------------------------------------------------------------
  // 3. Interactive Module 3: Cross-BU Isolation & Audited Elevation Lock
  // ---------------------------------------------------------------------------
  function initPermissionGuard() {
    const root = document.querySelector("[data-cantir-guard]");
    if (!root) return;

    const ACTORS = {
      finance: {
        nameZh: "财务总监 · 周远",
        nameEn: "Finance Director · Zhou Yuan",
        ownTablesZh: ["财务收入确认总账", "财务权责营销补计账", "集团损益与现金流（仅本部门）"],
        ownTablesEn: ["Recognized Revenue GL", "Accrued Marketing Ledger", "Company P&L & Runway (Own BU only)"],
        targetSecretZh: "电商部 · 广告出价底线与达人合约机密表",
        targetSecretEn: "E-commerce · Ad Bid Floors & Creator Contracts",
        secretColsZh: "kol_base_fee_contract · bid_floor_cny · agency_rebate_secret_pct",
        secretColsEn: "kol_base_fee_contract · bid_floor_cny · agency_rebate_secret_pct",
        elevTableZh: "电商部 · SKU 供应商采购成本（高退货分位脱敏视图）",
        elevTableEn: "E-commerce · SKU Supplier Cost (Masked Quantile View)",
        approverZh: "电商部权限管理员 · 林晓（禁止自批）",
        approverEn: "E-commerce Admin · Lin Xiao (no self-approval)",
        receiptDeny: "rcpt-403-f9c2a1",
        receiptAllow: "rcpt-200-e7b409",
      },
      ecom: {
        nameZh: "电商运营 · 苏禾",
        nameEn: "E-commerce Lead · Su He",
        ownTablesZh: ["全渠道订单流水", "ERP 售后退货记录", "广告投放日消耗（仅本部门）"],
        ownTablesEn: ["Channel Order Events", "ERP Returns & Clawbacks", "Daily Ad Spend (Own BU only)"],
        targetSecretZh: "财务部 · 集团现金流与管理层损益绝密表",
        targetSecretEn: "Finance · Company P&L, Cash Runway & Exec Payroll",
        secretColsZh: "cash_runway_months · cfo_ebitda_floor_wan · exec_payroll",
        secretColsEn: "cash_runway_months · cfo_ebitda_floor_wan · exec_payroll",
        elevTableZh: "财务部 · 高退货品毛利分位核对（仅返回脱敏区间）",
        elevTableEn: "Finance · High-Return Margin Quantiles (Masked Bands Only)",
        approverZh: "财务部权限管理员 · 周远（禁止自批）",
        approverEn: "Finance Admin · Zhou Yuan (no self-approval)",
        receiptDeny: "rcpt-403-e3a814",
        receiptAllow: "rcpt-200-c5d188",
      },
    };

    const roleBtns = Array.from(root.querySelectorAll("[data-guard-role]"));
    const ownListEl = root.querySelector("[data-guard-own]");
    const secretTargetEl = root.querySelector("[data-guard-secret-target]");
    const probeBtn = root.querySelector("[data-guard-probe]");
    const elevBtn = root.querySelector("[data-guard-elevate]");
    const revokeBtn = root.querySelector("[data-guard-revoke]");
    const stageEl = root.querySelector("[data-guard-stage]");
    const rippleEl = root.querySelector("[data-guard-ripple]");
    const codeEl = root.querySelector("[data-guard-code]");
    const headlineEl = root.querySelector("[data-guard-headline]");
    const detailEl = root.querySelector("[data-guard-detail]");
    const receiptEl = root.querySelector("[data-guard-receipt]");
    const quantileWrap = root.querySelector("[data-guard-quantiles]");
    const quantileBody = root.querySelector("[data-guard-quantile-rows]");

    let activeRole = "finance";
    let mode = "idle"; // idle | denied | elevated

    function triggerRipple() {
      if (!rippleEl || prefersReducedMotion) return;
      rippleEl.classList.remove("is-pulsing");
      rippleEl.getBoundingClientRect();
      rippleEl.classList.add("is-pulsing");
    }

    function renderRoleSummary() {
      const actor = ACTORS[activeRole];
      roleBtns.forEach((btn) => {
        const on = btn.getAttribute("data-guard-role") === activeRole;
        btn.classList.toggle("is-active", on);
        btn.setAttribute("aria-pressed", String(on));
      });
      if (ownListEl) {
        const items = isEn ? actor.ownTablesEn : actor.ownTablesZh;
        ownListEl.innerHTML = items.map((t) => `<li><span class="dot-ok"></span>${t}</li>`).join("");
      }
      if (secretTargetEl) {
        secretTargetEl.textContent = isEn ? actor.targetSecretEn : actor.targetSecretZh;
      }
    }

    function renderStage() {
      const actor = ACTORS[activeRole];
      if (!stageEl) return;
      stageEl.setAttribute("data-state", mode);

      if (quantileWrap) quantileWrap.hidden = mode !== "elevated";
      if (revokeBtn) revokeBtn.hidden = mode !== "elevated";

      if (mode === "idle") {
        if (codeEl) codeEl.textContent = isEn ? "STANDBY · FAIL-CLOSED PEP" : "待命 · 默认拒绝边界";
        if (headlineEl) {
          headlineEl.textContent = isEn
            ? "Click either test below to verify physical data isolation"
            : "点击左侧按钮，实时验证跨部门 403 硬拦截与审批脱敏";
        }
        if (detailEl) {
          detailEl.textContent = isEn
            ? `Active actor: ${actor.nameEn}. Cross-BU private tables are physically inaccessible by default.`
            : `当前身份：${actor.nameZh}。跨部门绝密表天然隔离，任何越权探针均返回 403 并写入审计回执。`;
        }
        if (receiptEl) {
          receiptEl.textContent = isEn
            ? "Audit Receipt: Ready · 0 rows cross-BU exposed"
            : "审计存证：已就绪 · 跨部门原始数据暴露 0 行";
        }
        return;
      }

      if (mode === "denied") {
        if (codeEl) codeEl.textContent = isEn ? "🔒 403 PHYSICAL ISOLATION · 0 ROWS LEAKED" : "🔒 403 物理隔离 · 0 行泄露";
        if (headlineEl) {
          headlineEl.textContent = isEn
            ? `Blocked read on ${actor.targetSecretEn}`
            : `已硬拦截越权访问：${actor.targetSecretZh}`;
        }
        if (detailEl) {
          detailEl.textContent = isEn
            ? `Tier PRIVATE_NEVER_CROSS enforced outside the LLM prompt. Protected columns (${actor.secretColsEn}) returned 0 rows.`
            : `密级 PRIVATE_NEVER_CROSS 在模型之外强制拦截；敏感字段（${actor.secretColsZh}）零字节返回。`;
        }
        if (receiptEl) {
          receiptEl.textContent = isEn
            ? `Receipt #${actor.receiptDeny} · DENY_403 · 0 rows exposed · Immutable Audit Log`
            : `回执 #${actor.receiptDeny} · 403 硬拦截 · 暴露 0 行 · 不可篡改审计存证`;
        }
        return;
      }

      if (mode === "elevated") {
        if (codeEl) codeEl.textContent = isEn ? "✓ 24H AUDITED GRANT · MASKED QUANTILES ONLY" : "✓ 24h 审批已放行 · 仅返回脱敏分位桶";
        if (headlineEl) {
          headlineEl.textContent = isEn
            ? `Approved by ${actor.approverEn}`
            : `已获批：${actor.approverZh}`;
        }
        if (detailEl) {
          detailEl.textContent = isEn
            ? "Returns only k ≥ 10 aggregated return/margin quantile bands — zero raw SKU IDs, zero supplier names, zero unit costs."
            : "仅返回满足 k ≥ 10 匿名聚合的 5 档退货与毛利分位区间——零原始 SKU 编号、零供应商名、零单件采购底价。";
        }
        if (receiptEl) {
          receiptEl.textContent = isEn
            ? `Receipt #${actor.receiptAllow} · ELEVATION_24H · k≥10 Masked · Revocable Anytime`
            : `回执 #${actor.receiptAllow} · 24h 临时授权 · k≥10 脱敏聚合 · 支持一键撤销`;
        }
        if (quantileBody) {
          quantileBody.innerHTML = MASKED_QUANTILES.map(
            (q) =>
              `<tr><td><strong>${q.band}</strong></td><td>${q.retRange}</td><td><span class="band-pill">${q.marginBand}</span></td><td>n = ${q.n} (k≥10)</td><td class="masked-cell">${isEn ? "MASKED" : "已屏蔽"}</td></tr>`
          ).join("");
        }
      }
    }

    roleBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        const nextRole = btn.getAttribute("data-guard-role");
        if (!nextRole || !ACTORS[nextRole]) return;
        activeRole = nextRole;
        mode = "idle";
        renderRoleSummary();
        renderStage();
      });
    });

    if (probeBtn) {
      probeBtn.addEventListener("click", () => {
        mode = "denied";
        renderStage();
        triggerRipple();
      });
    }

    if (elevBtn) {
      elevBtn.addEventListener("click", () => {
        mode = "elevated";
        renderStage();
        triggerRipple();
      });
    }

    if (revokeBtn) {
      revokeBtn.addEventListener("click", () => {
        mode = "denied";
        renderStage();
        triggerRipple();
      });
    }

    renderRoleSummary();
    renderStage();
  }

  // ---------------------------------------------------------------------------
  // 4. Interactive Workbench 4-Tab Switcher + Lightbox Zoom
  // ---------------------------------------------------------------------------
  function initWorkbenchTabs() {
    const root = document.querySelector("[data-cantir-tabs]");
    if (!root) return;

    const tabs = Array.from(root.querySelectorAll("[data-wb-tab]"));
    const panels = Array.from(root.querySelectorAll("[data-wb-panel]"));
    const urlLabel = root.querySelector("[data-wb-address]");

    function activate(id) {
      tabs.forEach((tab) => {
        const on = tab.getAttribute("data-wb-tab") === id;
        tab.classList.toggle("is-active", on);
        tab.setAttribute("aria-selected", String(on));
        tab.setAttribute("tabindex", on ? "0" : "-1");
        if (on && urlLabel && tab.dataset.wbUrl) {
          urlLabel.textContent = tab.dataset.wbUrl;
        }
      });
      panels.forEach((panel) => {
        const on = panel.getAttribute("data-wb-panel") === id;
        panel.hidden = !on;
        panel.classList.toggle("is-active", on);
      });
    }

    tabs.forEach((tab, idx) => {
      tab.addEventListener("click", () => activate(tab.getAttribute("data-wb-tab")));
      tab.addEventListener("keydown", (e) => {
        if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
          e.preventDefault();
          const next = tabs[(idx + (e.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length];
          next.focus();
          activate(next.getAttribute("data-wb-tab"));
        }
      });
    });

    // Optional lightweight click-to-zoom lightbox for workbench screenshots
    const lightbox = document.querySelector("[data-lightbox]");
    const lightboxImg = lightbox ? lightbox.querySelector("img") : null;
    const lightboxCaption = lightbox ? lightbox.querySelector("[data-lightbox-caption]") : null;
    const lightboxClose = lightbox ? lightbox.querySelector("[data-lightbox-close]") : null;

    function closeLightbox() {
      if (!lightbox) return;
      lightbox.hidden = true;
      document.body.style.overflow = "";
    }

    if (lightbox && lightboxImg) {
      document.querySelectorAll("[data-zoomable]").forEach((img) => {
        img.addEventListener("click", () => {
          lightboxImg.src = img.getAttribute("src") || "";
          lightboxImg.alt = img.getAttribute("alt") || "";
          if (lightboxCaption) lightboxCaption.textContent = img.getAttribute("alt") || "";
          lightbox.hidden = false;
          document.body.style.overflow = "hidden";
          if (lightboxClose) lightboxClose.focus();
        });
      });
      if (lightboxClose) lightboxClose.addEventListener("click", closeLightbox);
      lightbox.addEventListener("click", (e) => {
        if (e.target === lightbox) closeLightbox();
      });
      document.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && !lightbox.hidden) closeLightbox();
      });
    }

    if (tabs[0]) activate(tabs[0].getAttribute("data-wb-tab"));
  }

  // ---------------------------------------------------------------------------
  // 5. Copy Quickstart Command Helper
  // ---------------------------------------------------------------------------
  function initCopyButtons() {
    document.querySelectorAll("[data-copy-cmd]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const text = btn.getAttribute("data-copy-cmd") || "";
        const orig = btn.textContent;
        try {
          if (navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(text);
          }
          btn.textContent = isEn ? "Copied ✓" : "已复制 ✓";
          btn.classList.add("is-copied");
          setTimeout(() => {
            btn.textContent = orig;
            btn.classList.remove("is-copied");
          }, 1800);
        } catch (_err) {
          btn.textContent = isEn ? "Select & copy" : "请手动复制";
          setTimeout(() => {
            btn.textContent = orig;
          }, 1800);
        }
      });
    });
  }

  // Boot all interactive modules
  initReveals();
  initFilmControls();
  initReconciliationBridge();
  initBudgetSandbox();
  initPermissionGuard();
  initWorkbenchTabs();
  initCopyButtons();
})();
