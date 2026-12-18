<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/cantir-logo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/cantir-logo-light.svg">
    <img src="docs/assets/cantir-logo-light.svg" width="460" alt="Cantir — ContextOx v2">
  </picture>
</p>

<h3 align="center">Cross-BU Enterprise Knowledge Base &amp; Federated Decision Harness — Replacing the Heavy Data Middle Platform</h3>

<p align="center">
  Connect read-only to existing enterprise data sources and multimodal docs without moving raw data across departments.<br>
  Turn cross-BU metric conflicts, hidden business rules, and field lineage into audited knowledge contracts.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.14%2B-0F172A?style=flat-square&logo=python&logoColor=22D3EE" alt="Python 3.14+">
  <img src="https://img.shields.io/badge/License-MIT-0F172A?style=flat-square&color=147D64" alt="License: MIT">
  <img src="https://img.shields.io/badge/MCP_Tools-26_Scoped_(%3C6k_chars)-0F172A?style=flat-square&labelColor=0F172A&color=0891B2" alt="26 Scoped MCP Tools">
  <img src="https://img.shields.io/badge/Lockdown-95_Plugins_Disabled_%C2%B7_5%2F5_Telemetry_OFF-0F172A?style=flat-square&labelColor=0F172A&color=4F46E5" alt="95 Plugins Locked Down">
  <img src="https://img.shields.io/badge/Tests-66%2F66_Pass_(0_Warnings)-0F172A?style=flat-square&labelColor=0F172A&color=10B981" alt="66/66 Tests">
  <img src="https://img.shields.io/badge/Local--First-127.0.0.1_Loopback-0F172A?style=flat-square&labelColor=0F172A&color=0284C7" alt="Local-First 127.0.0.1">
  <img src="https://img.shields.io/badge/Knowledge_Core-Zero_Vector_DB_(SQLite_FTS5_BM25)-0F172A?style=flat-square&labelColor=0F172A&color=0E7490" alt="Zero Vector DB">
</p>

<p align="center">
  <a href="https://archerthegoat.github.io/cantir/index-en.html#film"><strong>🎬 Watch Product Intro Film</strong></a> ·
  <a href="https://archerthegoat.github.io/cantir/deck.html"><strong>📄 12-Slide Product Deck</strong></a> ·
  <a href="site/downloads/cantir-v2-product-deck.pdf"><strong>PDF (12p)</strong></a> ·
  <a href="https://archerthegoat.github.io/cantir/presentation-en.html#1"><strong>10-Slide Interactive Deck</strong></a> ·
  <a href="README.md"><strong>简体中文</strong></a> ·
  <a href="https://github.com/archerthegoat/cantir/releases/tag/v1.0.0">v1.0.0 Baseline</a> ·
  <a href="plugins/cantir-ui/README.md">Cordis UI Plugin</a>
</p>

<p align="center">
  <a href="#why-cantir">Why Cantir</a> ·
  <a href="#workbench-preview">Live Workbench &amp; Gallery</a> ·
  <a href="#architecture">Architecture &amp; Capabilities</a> ·
  <a href="#differentiation">Differentiation &amp; Boundaries</a> ·
  <a href="#quickstart">Quickstart</a> ·
  <a href="#verification">Verification &amp; Repo Map</a>
</p>

---

> ### 🎬 Cantir v2 Product Intro Film
>
> Watch the end-to-end walkthrough of **505,600-row cross-BU metric conflicts → native Direction B same-screen workbench → 26-tool zero-leakage PEP sandbox → independent Dual-BU sign-off & Double-11 Drift Guard**:
>
> - **Watch Film & Live Showcase Site**: [**https://archerthegoat.github.io/cantir/index-en.html#film**](https://archerthegoat.github.io/cantir/index-en.html#film) ([中文版](https://archerthegoat.github.io/cantir/#film))
> - **12-Slide Editorial Product Deck (Web PPT + 16:9 Vector PDF)**: [**Open 12-Slide Deck**](https://archerthegoat.github.io/cantir/deck.html) · [Full 12p PDF](site/downloads/cantir-v2-product-deck.pdf) · [5p One-Pager PDF](site/downloads/cantir-v2-one-pager-5p.pdf) · [`site/deck.html`](site/deck.html)
> - **10-Slide Interactive Deck**: [**Open Interactive Deck**](https://archerthegoat.github.io/cantir/presentation-en.html#1) · [`site/presentation-en.html`](site/presentation-en.html) · [`site/presentation.html`](site/presentation.html)

---

<a id="why-cantir"></a>

## Why Cantir: Why Does One Month of Revenue Read Three Different Numbers?

When Finance and E-commerce meet to decide Q4 budget cuts, both teams walk in with SQL-backed spreadsheets that contradict each other.

Cantir ships with a **reproducible 505,600-row / 11-table synthetic dirty dataset** for a fictional enterprise — **Qinglan Outdoor (青岚轻户外)** (`2025-11` through `2026-11`), centered on the `2026-10` **Finance Budget Cuts × E-commerce Execution** disagreement, declared via zero-SQL [`src/contextox/scenarios/qinglan.json`](src/contextox/scenarios/qinglan.json):

### 1. Three-Number Revenue Bridge (`2026-10`)

| Department View | Metric Definition | Amount (CNY) | Key Reconciling Delta |
| --- | --- | ---: | --- |
| **E-commerce BU** | Paid GMV | **¥32.0M (`¥3,200万`)** | Includes platform coupons and pre-ship cancellations |
| **Operations** | Valid Orders | **¥26.4M (`¥2,640万`)** | Minus coupons (`-¥2.3M`) and 7-day pre-ship cancels (`-¥3.3M`) |
| **Finance BU** | Net Recognized Revenue (ASC 606) | **¥21.9M (`¥2,190万`)** | Minus post-delivery T+8..21 returns (`-¥3.65M`; total T+21 returns `-¥6.95M`) and 3-day in-transit deferral (`-¥0.85M`) |

### 2. Marketing Spend & ROI Bridge (`2026-10`)

| Department View | Marketing Spend Definition | Spend (CNY) | Implied ROI |
| --- | --- | ---: | ---: |
| **E-commerce BU** | Direct Ad Spend | **¥10.0M (`¥1,000万`)** | **3.20x** (GMV ROI) |
| **Finance BU** | Full-Accrual Marketing (incl. **`+¥1.4M`** KOL slot accruals) | **¥11.4M (`¥1,140万`)** | **1.92x** (Net Revenue ROI) |

### 3. The Hidden Business Context Conflict: V5 / V6 VIP Rules

Even after reconciling the SQL tables, blind automation still makes the wrong budget decision if it ignores business glossary rules and Q4 executive memos:

- **V5** (`annual valid spend ≥ ¥5,000` & `≥ 3` repeat purchases/12m) and **V6** (`annual valid spend ≥ ¥15,000` & `≥ 6` repeat purchases/12m) generate **41%** of repeat net revenue with `< 6%` average returns.
- **Policy Conflict**: **V6 members receive a T+30 return exemption**, whereas the unified knowledge model uses a **T+21** return deduction window. Applying T+21 uniformly misprices V6 return risk and risks cutting retention perks for the company's highest-LTV cohort. On the 505,600-row DuckDB benchmark under a 20% budget cut (`-¥2.28M`), **Recommended Option A** delivers **`¥19.59M`** net recognized revenue, **CM2 `¥2.0619M`** (**`+¥684.4k`** over a flat cut), and **`2.15x`** Net ROI while protecting CH4 private-domain and V5/V6 VIP cohorts (tracking a **`¥34.2k`** V6 T+30 reserve explicitly).

> **Blind SQL misses qualitative business red lines; chunked Vector RAG shreds exact thresholds like V5/V6 tiers and T+30 vs. T+21 cutoffs.**
>
> Cantir unifies structured models, business glossaries, multimodal documents, and deterministic DA/DS simulation behind an authoritative cross-BU Policy Enforcement Point (PEP) so AI agents produce hash-anchored, receipt-backed recommendations for independent Dual-BU sign-off without ever leaking private raw tables.

*Disclosure: The 505,600-row / 11-table Qinglan Outdoor dataset and all figures above are deterministically generated synthetic benchmark data, not real customer data or commercial proof.*

---

<a id="workbench-preview"></a>

## Live Workbench & 4-Surface Interactive Panorama (Direction B Same-Screen Collaboration)

Captured from a real local run: **`DeepSeek-V4.1-Flash`** (`deepseek-flash`) executing a 23-second end-to-end analysis on the left (returning an **80-anchor bundle hash `17adbfc3cc45`** and 7 immutable audit receipts) right beside the zero-iframe native **🧭 Cross-BU Decisions (`跨部门决策`)** Sidecar showing scenario cards, independent Dual-BU sign-off, Dual-Mode Export (`.md`/`.json`), and the Double-11 `49.50%` Drift Guard circuit breaker.

<p align="center">
  <img src="docs/assets/cantir-v2-workbench.png" width="980" alt="Cantir v2 Direction B Live Workbench: DeepSeek-V4.1-Flash 23s run with anchor bundle hash and 7 audit receipts beside the live Cross-BU Decision Sidecar, Dual-BU sign-off, Dual-Mode Export, and Double-11 Drift Guard">
</p>

### 2×2 Interactive Visual Gallery

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/assets/cantir-v2-hero.png"><img src="docs/assets/cantir-v2-hero.png" alt="4-Card Executive Landing: one-click cross-BU reconciliation, constraint simulation, drift guard, and elevation boundary starters"></a>
      <br><sub><strong>1. 4-Card Executive Landing</strong>: Focused 3-entry left rail (📚 Knowledge Base / 🧭 Cross-BU Decisions / 🛡 Org &amp; Permissions), RBAC-filtered department workspaces, and 4 one-click scenario starter cards.</sub>
    </td>
    <td width="50%" valign="top">
      <a href="docs/assets/cantir-v2-data-pool.png"><img src="docs/assets/cantir-v2-data-pool.png" alt="Rich Data Pool and Amber Dirty-Data Highlights: 6-table governance canvas, 403 isolated secret tables, and stripped sensitive columns"></a>
      <br><sub><strong>2. Rich Data Pool &amp; Dirty-Data Audit</strong>: 6-table read-only governance canvas, hard 403 isolation on restricted tables, amber inline badges flagging 60 physical dirty anomalies (<code>分单位</code> fen units), and 2 auto-stripped sensitive columns.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/assets/cantir-v2-decisions.png"><img src="docs/assets/cantir-v2-decisions.png" alt="Multi-Scenario Simulator and 6-Flag Constraint Verification: channel net-ROI rank inversion and Option A CM2 ¥206.2w"></a>
      <br><sub><strong>3. Multi-Scenario Simulator &amp; 6-Flag Constraints</strong>: 4-channel net-ROI rank-inversion table + 20% cut comparison (Recommended Option A: <code>¥19.59M</code> net rev, CM2 <code>¥2.062M</code>, Net ROI <code>2.15x</code>) with 6 green/red constraint verification flags.</sub>
    </td>
    <td width="50%" valign="top">
      <a href="docs/assets/cantir-v2-org-matrix.png"><img src="docs/assets/cantir-v2-org-matrix.png" alt="4-BU Permission Matrix and 24h Elevation Grants across all 11 tables with Finance, E-commerce, and Federation columns"></a>
      <br><sub><strong>4. 4-BU Permission Matrix &amp; 24h Elevation Queue</strong>: Complete 11-table × 4-tier permission matrix across Finance, E-commerce, and Federation, paired with 24-hour BU-admin elevation approvals and immutable security audit stream.</sub>
    </td>
  </tr>
</table>

### 4-Column Orthogonal Field Lineage (`Source Tables → Read-Only Cleansing → KB Entity → Authorized BUs`)

<p align="center">
  <a href="docs/assets/cantir-v2-lineage.png"><img src="docs/assets/cantir-v2-lineage.png" width="900" alt="Cantir v2 4-Column Orthogonal Field Lineage connecting 6 raw source tables through read-only cleansing and k-anonymity guards to governed KPI fields and authorized consuming departments"></a>
</p>

> Click any of the 10 governed KPI fields (`渠道编码`, `电商有效成交额`, `T+21 跨期退货冲减额`, `财务净确收收入`, `财务净口径营销 ROI`, etc.) to highlight its orthogonal lineage across all 6 read-only physical source tables, 11 deterministic cleansing rules, and 4 `k ≥ 10` anonymity guards.

---

<a id="architecture"></a>

## Architecture & Core Capabilities

<p align="center">
  <img src="docs/assets/cantir-v2-architecture.svg" width="1080" alt="Cantir (ContextOx v2) 4-Layer Federated Cross-BU Knowledge and Decision Architecture">
</p>

### Key Engineering Metrics

| Dimension | Cantir v2 Verified Baseline |
| --- | --- |
| **Lean Active Prod Codebase** | **`17,028` LOC** (`-52%` consolidated single-source core after `/max` Waves 1–3; zero standalone SPA, zero frontend build) |
| **Automated Verification** | **`66 / 66`** Python stdlib `unittest` (`-W error::ResourceWarning` **0 warnings**) + `node --check` + `check_showcase.py` |
| **505k Warm Query Latency** | **`3.9 – 10.5 ms`** via Materialized Silver DuckDB pre-aggregates (`daily_channel_summary`, `monthly_vip_summary`) & atomic Blue/Green swap |
| **Scoped MCP Tool Surface** | **`26` PEP-guarded tools** (`26` on BU scopes, `22` on mediator; compact JSON strictly **`< 6,000` chars**) + **`3` repo-locked skills** |
| **Lockdown Isolation** | **`95` upstream web plugins disabled** · **`5 / 5` telemetry plugins OFF** · **`0` shell/fs/coding tools** · `includeDefaultRoots: false` |
| **Declarative Scenario Engine** | Zero-SQL **`ScenarioPack`** ([`qinglan.json`](src/contextox/scenarios/qinglan.json) + [`ai_finops.json`](src/contextox/scenarios/ai_finops.json)) + **6 built-in RBAC personas** (`陈明`/`林岚`/`周远`/`苏禾`/`林晓`/`赵明轩`) |

### 1. Direction B AI-Native Workspace Inside `dsh --profile web`

- Powered by [`plugins/cantir-ui/`](plugins/cantir-ui/README.md) — a 100% native, zero-dependency, zero-build Cordis UI plugin (`React.createElement`) injected directly into DeepSeek Harness Web UI (the legacy standalone `web/` SPA and Vite/npm build pipeline are retired).
- **Zero iframes, zero outer wrapper shell, zero standalone SPA**: live Agent chat, 4-card executive landing, 3-entry sidebar (**📚 Knowledge Base** / **🧭 Cross-BU Decisions** / **🛡 Org & Permissions**), 6 built-in RBAC personas (including E-commerce `org_admin` **林晓** and Knowledge `kb_admin` **赵明轩**, `⌘K`), and the right-hand 3-panel Sidecar share one native browser surface over a pure-stdlib `127.0.0.1` HTTP/WS reverse proxy with strict non-loopback `Host`/`Origin` **403 guard**.

### 2. Unified SQLite Core + 9-Col FTS5 BM25 + Obsidian Graph (Zero Vector DB)

- **Online KB vs. Import & Governance Pool**: `Online KB` exposes only active, approved assets across department-scoped libraries (`Shared`, `Finance`, `E-commerce`); `Import & Governance` runs a 6-step light governance flow with **single-active versioning** and SQLite monotonic triggers preventing silent overwrites.
- **Unified SQLite Core**: Consolidates `access_grants` (24h TTL, asset-owner BU `org_admin` approval only, no self-approval — serving both REST and MCP PEP), `DecisionStateStore` (Dual-BU sign-off state machine with HTTP 409 guards), immutable `PolicyAuditReceipt`, and **9-column SQLite FTS5 BM25** lexical search — preserving exact clauses, thresholds, and identifiers without a vector database.
- **Multimodal & Lineage**: Ingests CSV, Parquet, XLSX (streaming cap), Markdown, PDF, SVG (ElementTree allowlist, script-stripped, XXE-safe), and images; switch seamlessly between Catalog & Live DuckDB Samples, Obsidian Knowledge Graph, and 4-Column Orthogonal Field Lineage.

### 3. Zero-Leakage Cross-BU PEP & 26 Scoped MCP Tools

- **3 Lazy OS-Isolated `dsh --profile web` Subprocesses**: `bu-finance` (`/bu/finance/`), `bu-ecommerce` (`/bu/ecommerce/`), and `federation-mediator` (`/bu/federation/`), each with isolated `DSH_HOME`, LRU idle eviction, and an ephemeral `HMAC-SHA256` capability token injected strictly via process `env` (never written to YAML or disk).
- **Declarative Lockdown Patch**: Disables **95** upstream web plugins and turns **all 5 upstream telemetry/analytics plugins OFF** (`session-log-deepseek`, `otel`, `session-telemetry-otel`, `desktop-product-telemetry`, `product-analytics`). Exposes **0** shell, filesystem, coding, web, office, or subagent tools, and locks **3 local skills** to `skills/` (`de-semantic-profiler`, `da-variance-attribution`, `ds-whatif-sandbox`; `includeDefaultRoots: false`).
- **26 Scoped PEP-Guarded MCP Tools (`127.0.0.1/mcp/{bu_scope}`, `streamable-http`)**:
  - `de_*` (6): dataset discovery, profiling, 8-class anomaly inspection, cleansing proposals, Silver compilation, cross-BU conflict detection;
  - `gov_*` (4): dual-BU decision card submission, approved contracts, raw-table probe, cross-BU grant request;
  - `kb_*` (9): incl. `kb_search_knowledge`, `kb_get_knowledge_graph`, and paginated anchor bundle `kb_get_evidence_bundle`;
  - `da_*` (4): incl. revenue/marketing waterfall, cohort breakdown, and elevation-gated `da_sku_cost_quantile_drilldown`;
  - `ds_*` (3): channel elasticity fit, 4-plan constraint simulation, Double-11 Drift Guard registration;
  - Scoped by least privilege (**26** tools on `bu-finance`/`bu-ecommerce`, **22** on `federation-mediator`), every compact JSON response strictly **`< 6,000` chars** to prevent upstream 8,192-char pruner truncation.
- **4 Access Tiers (`max_tier` Non-Downgrade) & Full-Stack k-Anonymity**:
  - `PRIVATE_NEVER_CROSS`: hard **403 deny** on cross-BU PII, supplier/creator floor prices, company P&L, and payroll;
  - `ELEVATION_GATED`: default 403; requires audited **24h BU-admin grant** with instant revocation;
  - `BOUNDARY_AGGREGATE`: full-stack **`HAVING COUNT(*) >= 10`** (including complementary cell suppression and V6 T+30 views);
  - `SHARED_CONTRACT`: dual-BU signed definitions;
  - `stage=silver` strictly allowlisted to compiled `silver_ecom.*` / `silver_fin.*` tables (uploaded files with `stage=silver` fail closed with `403`); every decision writes an immutable SQLite `PolicyAuditReceipt` before returning.

### 4. Materialized Silver DuckDB Pre-Aggregates, Blue/Green Swap & Declarative `ScenarioPack`

- **Slim Read-Only `SourceAdapter` (Zero Source Mutations)**: Preserves the clean `SourceAdapter` protocol and `DuckDbLocalAdapter` (unwired ClickHouse/Postgres stubs retired until approved live wiring); never mutates source tables.
- **Deterministic Zone 0 → Zone 1 Silver & Millisecond Speed**: Isolates **8 physical dirty-data anomaly classes**, materializes physical `vip_tier` plus pre-aggregated **`silver_ecom.daily_channel_summary`** and **`silver_ecom.monthly_vip_summary`**, and publishes via **atomic Blue/Green `.duckdb` swap** for **`3.9 – 10.5 ms`** warm latencies across 505,600 rows.
- **Cross-Industry Declarative `ScenarioPack` (Zero SQL)**: Config-driven personas, KPIs, and governance guardrails shipped with [`qinglan.json`](src/contextox/scenarios/qinglan.json) and multi-industry template [`ai_finops.json`](src/contextox/scenarios/ai_finops.json).

### 5. Dual-BU Independent Sign-off, Dual-Mode Export & Double-11 Drift Guard

- **Strict Dual-BU Sign-off (`/decisions/sign`)**: Rejects single-side or `super_admin` signing (super-admin quick-confirm bypass removed); only independent Finance + E-commerce sign-off on the same scenario binds `BOUND_CONTRACT`, blocking post-bind rebind/simulation/threshold tampering with HTTP `409`.
- **Dual-Mode Export**: `GET /api/workspaces/{ws_id}/decisions/{id}/export?mode=brief|context_pack` exports an executive Markdown brief (`.md`) and a machine-readable JSON contract + `MEMORY.md` bundle sharing an identical `export_sha256` digest.
- **Double-11 Return-Rate Drift Guard**: When a high-risk channel breaches the `35.0%` return threshold (e.g., CH1 Livestream spiking to `49.50%` in `2026-11`), Cantir trips the circuit breaker, recommends freezing `¥600k` budget, clears signatures, and reopens the contract as `REOPENED_DRIFT`.

---

<a id="differentiation"></a>

## Honest Differentiation & Demo v2 Boundaries

### How Cantir Compares

| Category | Core Strength | Gap in Cross-BU Governance | Cantir (ContextOx v2) Approach |
| --- | --- | --- | --- |
| **Heavy Data Middle Platform** | Centralized warehouse, metric store, and governance team | Slow, monolithic, bottlenecks autonomous business units | **Federated Decision Harness**: preserves BU data sovereignty with Materialized Silver DuckDB pre-aggregates, PEP, and lightweight governance |
| **Traditional Vector RAG** | Semantic similarity retrieval over unstructured prose | Chunking shreds exact V5/V6 thresholds, T+21/T+30 cutoffs, and field lineage | **Unified Metadata JSON + 9-Col SQLite FTS5 BM25 + Knowledge Graph**: exact rule retrieval and lineage with zero Vector DB |
| **Generic Coding Agents** (Codex / Claude Code) | Open-ended software engineering with shell & file access | Relies on coding tools rather than 4-tier cross-BU PEP and dual-BU approval semantics | **Declarative Lockdown Sandbox**: 95 plugins & 5/5 telemetry disabled; only **26** scoped PEP MCP tools (`<6k` chars) + **3** repo-locked skills |
| **BI & Text-to-SQL Tools** | Answering "what is the number?" over an aligned model | Produces conflicting dashboards when definitions disagree | Resolves "**which definition governs & how to cut budget**" first with Silver bridges, DA waterfalls, DS simulations, Dual-BU sign-off & Dual-Mode Export |

### Explicit Demo v2 Boundaries & Verification Status

- **Loopback Only**: Server and MCP gateway bind strictly to `127.0.0.1` (with `Host`/`Origin` guard) — no cloud hosting, remote access, remote sync, or multi-user network collaboration.
- **Local Simulated Personas**: The 6 built-in personas (`local-simulated-bu-actor`) are single-host simulation, not enterprise SSO.
- **Synthetic Benchmark Dataset**: The 505,600-row / 11-table Qinglan Outdoor dataset is deterministically generated synthetic dirty data — not real customer data or commercial proof.
- **Separate Evidence Lanes (Honest Status)**:
  - Automated suite (`66/66` unittest `-W error::ResourceWarning`, `cantir doctor --json`, Lockdown audit, Cordis syntax, showcase checks): **`PASS`**;
  - **Human Workbench Acceptance**: **`PENDING`** (remains pending until recorded by a human for the exact commit);
  - **Multi-Model Red-Team**: **`NOT RUN`**;
  - Lower-level automated checks never imply human acceptance or proven business value.
- **Completion Semantics**: `agent_end`, a single-BU reply, single-side approval, or `super_admin` signing does NOT bind a Cross-BU Contract; only independent Dual-BU `/decisions/sign` (`BOUND_CONTRACT`, with HTTP 409 rebind guard and immutable `PolicyAuditReceipt`, reopenable via Drift Guard `REOPENED_DRIFT`) binds a contract.

---

<a id="quickstart"></a>

## Quickstart (Local Run)

### Prerequisites

- Python **`3.14.7`** (see `.python-version`)
- [UV](https://docs.astral.sh/uv/) (locked `uv.lock`)
- Node.js **`22.19+`** (for `node --check` syntax checks and VM tests on the native Cordis UI plugin; zero npm installs or frontend build pipeline)

### Launch Cantir v2 Locally

```bash
git clone https://github.com/archerthegoat/cantir.git
cd cantir
uv sync --frozen
uv run cantir doctor

# Option A: Deterministic local mode (no API key needed — full KB, BM25, Graph, Lineage, Materialized Silver cleansing, DA waterfall, DS simulation, Dual-Mode Export & PEP 403 sandbox)
uv run cantir start --host 127.0.0.1 --port 8765

# Option B: Live DeepSeek agent mode (default model: deepseek-flash = DeepSeek-V4.1-Flash)
uv run cantir start --host 127.0.0.1 --port 8765 --env-file .env
```

Open **`http://127.0.0.1:8765/`** in your browser (redirects to `/bu/federation/` and lazily spawns isolated Finance & E-commerce processes on demand). Press `Ctrl+C` to stop cleanly and reap all child processes.

<details>
<summary><strong>API Key Resolution &amp; Dataset Seeding Options</strong></summary>

- **Key precedence**: `DEEPSEEK_API_KEY` environment variable → explicit `--env-file <path>` → macOS Keychain. Cantir never auto-loads `.env`; keep local key files `chmod 600` and never commit them.
- **Explicit dataset generation** (auto-seeded on startup, or runnable standalone):
  ```bash
  uv run cantir data seed --output data/generated/finance-ecom-v2 --seed 42
  ```
- **CLI alias**: `uv run cantir` and `uv run contextox` invoke the same entrypoint.

</details>

---

<a id="verification"></a>

## Verification & Repository Map

### Local Verification Commands

```bash
# 1. Locked dependency sync & readiness check (Python, SQLite, DuckDB, MCP, dsh binary, Lockdown Patch & 3 local skills)
uv sync --frozen
uv run cantir doctor --json

# 2. Export canonical OpenAPI JSON Schema (Pydantic single source of truth)
uv run cantir openapi

# 3. Bytecode compile + all 66 Python stdlib tests (strict zero ResourceWarning)
uv run python -m compileall -q src tests
uv run python -W error::ResourceWarning -m unittest discover -s tests -v

# 4. Native Cordis UI plugin syntax check (zero npm deps, zero build)
node --check plugins/cantir-ui/index.js && node --check plugins/cantir-ui/client.js

# 5. Showcase site, media assets & documentation link integrity check
python3 scripts/check_showcase.py
```

### Repository Map

```text
src/contextox/       Lean Python control plane: FastAPI API (api.py), Authoritative PEP (policy.py),
                     26-tool scoped loopback MCP Gateway (mcp_gateway.py), 3-BU isolated dsh pool (runtime.py),
                     stdlib loopback proxy (proxy.py), unified SQLite core (db.py / kb.py / governance.py / store.py),
                     Materialized Silver DuckDB + Blue/Green swap (cleansing.py), DA engine (analytics_duckdb.py),
                     DS constraint simulator & Drift Guard (ds_sandbox.py), declarative ScenarioPacks
                     (scenarios/{qinglan,ai_finops}.json), and slim read-only SourceAdapter (adapters/duckdb_local.py)
plugins/cantir-ui/   Direction B 100% native Cordis UI plugin (pure React.createElement, zero extra deps, zero build,
                     3-panel same-screen Sidecar: 📚 知识库 / 🧭 跨部门决策 / 🛡 组织与权限)
skills/              3 repo-locked local skills (de-semantic-profiler, da-variance-attribution, ds-whatif-sandbox;
                     includeDefaultRoots: false prevents host skill bleed)
tests/               66 Python stdlib tests (Lockdown, PEP 403, token spoofing, k-anonymity, Materialized Silver,
                     DA/DS sandbox, Dual-BU sign-off, Dual-Mode Export, BM25, graph, RBAC, Cordis plugin, E2E)
scripts/             505,600-row synthetic data seeder (generate_demo_data.py) and showcase/link validator (check_showcase.py)
site/                Bilingual showcase landing page, Product Intro Film player & 10-slide interactive deck (GitHub Pages)
docs/                v2 architecture & migration report, SVG/PNG showcase visuals (docs/assets/), and v1 archive (docs/archive/v1/)
```

### Further Reading

- [`plugins/cantir-ui/README.md`](plugins/cantir-ui/README.md) — Direction B native Cordis UI plugin slots and verification
- [`docs/架构与迁移报告.md`](docs/架构与迁移报告.md) — Authoritative v2 architecture, isolation, failure-state, and acceptance report (Chinese)
- [`开发路径图.md`](开发路径图.md) — Human-controlled product and development roadmap (Chinese)
- [`docs/archive/v1/releases/v1.0.0.md`](docs/archive/v1/releases/v1.0.0.md) — Archived `v1.0.0` baseline notes

---

## License & Contributing

- Released under the [**MIT License**](LICENSE).
- Contributions, synthetic cross-BU metric conflict cases, declarative `ScenarioPack` configs, cleansing rules, tests, and UX feedback are welcome via [GitHub Issues](https://github.com/archerthegoat/cantir/issues) or [@archerthegoat](https://github.com/archerthegoat).
- **Security & Privacy Rule**: Never upload API keys, customer/company private data, raw provider payloads, or confidential materials. Submit synthetic or thoroughly redacted examples only.
