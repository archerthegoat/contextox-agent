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
  <a href="README.md">简体中文</a>
</p>

<p align="center">
  <a href="https://archerthegoat.github.io/cantir/index-en.html#film">
    <img src="site/assets/cantir-v2-film-poster.png" width="880" alt="Watch the 50-second Cantir Product Film: from conflicting BU numbers to +¥684.4k extra profit and hard 403 data isolation">
  </a>
</p>

---

## Why Cantir

Same month, same business: E-commerce reports **¥32.0M**, Operations counts **¥26.4M**, and Finance books **¥21.9M**. Worse, the #1 channel on the ad dashboard actually loses **-¥1.4M** once returns and fixed creator fees land.

Teams do not need a six-month data warehouse migration—and they will never hand over private supplier costs or executive P&L tables into a shared pool.

## 3 Immediate Outcomes with Cantir

1. **Align cross-BU definitions in minutes** — Connect read-only without moving source data; surface dirty anomalies and definition gaps automatically, and lock numbers only after both departments sign off independently.
2. **Turn blind budget cuts into `+¥684.4k` (`+¥68.44万`) extra profit** — Hit the exact same 20% marketing reduction while protecting high-margin channels and repeat VIPs; when Double-11 returns spike to `49.5%`, auto-freeze `¥600k` (`¥60万`) and reopen sign-off.
3. **Keep private data strictly inside its boundary** — Finance sees Finance, E-commerce sees E-commerce. Restricted tables fail closed (`403`), cross-BU drilldowns require timed approval with masked outputs, and every step leaves an auditable trail.

---

## Live Product Preview

### 1. Side-by-Side Analysis & Dual-BU Sign-Off
Ask a cross-BU question, inspect traceable numbers and scenarios right beside the conversation, and bind the final call only when both departments confirm independently.

<p align="center">
  <img src="docs/assets/cantir-v2-workbench.png" width="880" alt="Cantir Workbench: conversational reconciliation paired with side-by-side Dual-BU sign-off">
</p>

### 2. Zero-Migration Source Audit & Dirty-Data Highlights
Connect read-only to existing departmental tables, flag physical anomalies like mixed currency units automatically, strip sensitive columns, and block private tables from entering the shared canvas.

<p align="center">
  <img src="docs/assets/cantir-v2-data-pool.png" width="880" alt="Cantir Source Audit: read-only inspection with amber dirty-data highlights and 403 restricted-table isolation">
</p>

### 3. True Channel Profitability, Budget Sandbox & Drift Freeze
Spot channels that look #1 on vanity dashboards yet bleed cash after returns, compare budget-cut scenarios live, and freeze at-risk spend automatically when return rates spike.

<p align="center">
  <img src="docs/assets/cantir-v2-decisions.png" width="880" alt="Cantir Decision Sandbox: channel rank inversion, profit-preserving budget cuts, and automatic drift freeze">
</p>

---

## Run Locally in 3 Lines

```bash
git clone https://github.com/archerthegoat/cantir.git && cd cantir
uv sync
uv run cantir start
```

Open **`http://127.0.0.1:8765/`** in your browser (runs strictly on localhost `127.0.0.1`).

---

<sub>Built-in demo uses the deterministic 505,600-row public synthetic dataset "Qinglan Outdoor"—not real customer data. Automated checks and human workbench acceptance are tracked separately. Open-sourced under the <a href="LICENSE">MIT License</a>.</sub>
