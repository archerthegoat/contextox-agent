<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/cantir-logo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/cantir-logo-light.svg">
    <img src="docs/assets/cantir-logo-light.svg" width="460" alt="Cantir — Cross-BU Decision Workbench">
  </picture>
</p>

<h3 align="center">Skip the heavy data platform.<br>Align cross-BU numbers in minutes, turn budget cuts into verified profit gains, and keep private data strictly isolated.</h3>

<p align="center">
  <a href="https://archerthegoat.github.io/cantir/index-en.html#film"><strong>🎬 Watch 50s Product Film</strong></a> &nbsp;·&nbsp;
  <a href="https://archerthegoat.github.io/cantir/index-en.html"><strong>🌐 Try Live Interactive Showcase</strong></a> &nbsp;·&nbsp;
  <a href="CONTRIBUTING.md"><strong>🤝 Contributing</strong></a> &nbsp;·&nbsp;
  <a href="README.md">简体中文</a>
</p>

<p align="center">
  <a href="https://archerthegoat.github.io/cantir/index-en.html#film">
    <img src="site/assets/cantir-v2-film-poster.png" width="880" alt="Watch the 50-second Cantir Product Demo Film: prompt-driven cross-BU reconciliation, +¥684.4k extra profit, and hard 403 data isolation">
  </a>
</p>

---

## Why Cantir

Same month, same business: E-commerce reports **¥32.0M**, Operations counts **¥26.4M**, and Finance books **¥21.9M**. Worse, the #1 channel on the ad dashboard actually loses **-¥1.4M** once returns and fixed creator fees land.

Teams do not have six months to rebuild a centralized data warehouse before next quarter's budget review—and Finance or E-commerce will never dump confidential supplier prices or executive P&L tables into a shared pool.

**Cantir** is a local-first Cross-BU Decision Workbench (Python backend + side-by-side interactive workbench UI) that connects read-only to departmental tables and takes teams end-to-end from **source profiling → metric reconciliation → constrained budget simulation → dual-BU sign-off → drift freeze** with zero private data leakage.

---

## What Cantir Can Do

### 1. Zero-Migration Read-Only Profiling & Dirty-Data Detection
- **Connect in place, never mutate sources**: Mount departmental tables and business files strictly read-only without moving data or writing back to source databases.
- **Automatic physical anomaly flagging**: Instantly highlight mixed currency units (cents vs. yuan), UTC month-boundary drift, and test/stress junk rows during sample preview while stripping PII columns automatically.
- **Pre-canvas restricted isolation**: Private tables are blocked from entering the shared modeling canvas by default.

### 2. Unified Knowledge Graph & 4-Column Field Lineage
- **Shared semantic catalog**: Capture scattered metric definitions, cleansing rules, and meeting decisions into one searchable cross-BU knowledge base.
- **Click-to-trace 4-column lineage**: Click any field to highlight its full path across `Source Table → Cleansing Rule → Business Metric → Decision Card` before changing any definition.

### 3. Three-Number Reconciliation & Channel Profit Attribution
- **Bridge all three departmental views on one screen**: Trace every adjustment from Paid GMV (`¥32.0M`) → Post-Coupon Operations (`¥26.4M`) → Net Recognized Revenue after returns (`¥21.9M`).
- **Expose vanity-ROI inversions**: Factor in returns, accrued marketing fees, and fixed creator retainers to uncover channels that rank #1 on gross ROI yet lose `-¥1.4M` in real contribution margin (CM2).

### 4. Constrained Budget-Cut Sandbox & Peak-Season Drift Freeze
- **Compare budget scenarios with live guardrails**: Simulate `10%–30%` marketing reductions side-by-side (`Flat Cut` counterexample vs. `Plan A / B / C`) across 6 live business constraints (cut target, private-domain CH4 protection, V5/V6 VIP retention, single-channel cap, accrued clawback, and return-exemption reserve). At an identical 20% reduction, Plan A preserves **`+¥684.4k` (`+¥68.44万`)** more net contribution margin than a flat cut.
- **Automatic Double-11 return-rate freeze**: Continuously check next-month return drift; if a live-stream channel spikes to `49.5%` (breaching the `35%` redline), Cantir flags a critical alert, recommends freezing **`¥600k` (`¥60万`)** of at-risk spend, and reopens Dual-BU sign-off without mutating external ad systems.

### 5. Dual-BU Independent Sign-Off & Dual-Mode Export
- **No unilateral binding**: Cross-BU budget contracts only lock after Finance and E-commerce each sign off independently—single-BU approvals and admin overrides are rejected server-side.
- **Ready for humans and downstream agents**: Export a bound contract as an **Executive Decision Brief (`.md`)** for leadership or a structured **Execution Context Pack (`.json`)** for downstream workflows.

### 6. 4-Tier Physical Isolation, Timed Masked Elevation & Red-Team Audits
- **Server-enforced access control**: Enforce 4 explicit access tiers (`PRIVATE_NEVER_CROSS`, `ELEVATION_GATED`, `BOUNDARY_AGGREGATE`, `SHARED_CONTRACT`) plus k-anonymity (`k ≥ 10`) outside the prompt.
- **Built-in red-team drills & immutable receipts**: Run one-click cross-BU intrusion checks confirming hard **`403` (0 rows leaked)** enforcement; request 24-hour timed masked quantile elevation with instant one-click revocation, backed by searchable audit receipts.

---

## Who Uses Cantir

| Role | Everyday Friction | How Cantir Helps |
|---|---|---|
| **Finance Lead / FP&A** | Ad dashboards never reconcile with recognized P&L; private ledgers cannot leave Finance | Reconcile the exact revenue bridge without exposing confidential P&L tables, then sign off independently on margin-verified plans |
| **E-Commerce / Growth Lead** | Asked to cut 20% budget fast without crushing high-margin private channels or VIP retention | Simulate constrained cuts live, quantify exact CM2 upside vs. flat cuts, and trigger spend freezes automatically when returns spike |
| **Data Governance & Analytics** | Endless ad-hoc definition debates without budget or time for a heavy data middle platform | Stand up read-only profiling, dirty-cell highlights, 4-column lineage, and 4-tier access enforcement locally in minutes |

---

## Live Product Preview

### 1. Side-by-Side Analysis & Dual-BU Sign-Off
Ask a cross-BU question, inspect traceable evidence fingerprints and budget comparisons right beside the conversation, and bind the contract only after both departments confirm independently.

<p align="center">
  <img src="docs/assets/cantir-v2-workbench.png" width="880" alt="Cantir Workbench: conversational reconciliation paired with side-by-side Dual-BU sign-off">
</p>

### 2. Zero-Migration Source Audit & Dirty-Data Highlights
Inspect departmental tables in place with amber highlights for mixed currency units, UTC month shifts, and junk rows, while stripping PII and blocking private tables from the canvas.

<p align="center">
  <img src="docs/assets/cantir-v2-data-pool.png" width="880" alt="Cantir Source Audit: read-only inspection with amber dirty-data highlights and 403 restricted-table isolation">
</p>

### 3. Multi-Scenario Budget Sandbox & Drift Freeze
Compare flat cuts against optimized plans with 6 live constraint guardrails, and trigger peak-season return-rate drift freezes that reopen Dual-BU sign-off automatically.

<p align="center">
  <img src="docs/assets/cantir-v2-decisions.png" width="880" alt="Cantir Decision Sandbox: multi-plan CM2 comparison, 6 business guardrails, and automatic drift freeze">
</p>

### 4. 4-Tier Permission Matrix & Live Red-Team Audits
Manage departmental roles and 4-tier data boundaries in one place, run live `403` isolation probes (0 rows leaked), and inspect every allow/deny audit receipt in real time.

<p align="center">
  <img src="docs/assets/cantir-v2-org-matrix.png" width="880" alt="Cantir Organization & Governance: 4-tier permission matrix, live 403 red-team probes, and audit receipts">
</p>

---

## Quick Start Locally

Prerequisites: Python `3.14` + [UV](https://docs.astral.sh/uv/)

```bash
git clone https://github.com/archerthegoat/cantir.git && cd cantir
uv sync
uv run cantir start
```

Open **`http://127.0.0.1:8765/`** in your browser (runs strictly on localhost `127.0.0.1`).

Useful local CLI commands:
- `uv run cantir doctor --json` — Verify local Python, database, and runtime readiness
- `uv run cantir data seed` — Regenerate the built-in 505,600-row public synthetic benchmark dataset
- `uv run cantir openapi` — Export the canonical HTTP OpenAPI schema

---

## Contributing

Contributions are warmly welcomed! Great places to start include:

- **New industry scenario packs** using reproducible public synthetic datasets
- **Read-only `SourceAdapter` connectors** for additional databases and file formats
- **Workbench UI & lineage refinements** (keeping zero external frontend build dependencies)
- **Boundary security tests & bilingual docs**

Run the local verification suite before opening a PR:
```bash
uv sync --frozen
uv run python -W error::ResourceWarning -m unittest discover -s tests
python3 scripts/check_showcase.py
```

See **[CONTRIBUTING.md](CONTRIBUTING.md)** for full setup instructions, repository layout, coding guardrails, and PR checklist.

---

<sub>Built-in demo uses the deterministic 505,600-row public synthetic dataset "Qinglan Outdoor"—not real customer data. Automated checks and human workbench acceptance are tracked separately. Open-sourced under the <a href="LICENSE">MIT License</a>.</sub>
