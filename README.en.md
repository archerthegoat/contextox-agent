<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/cantir-logo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/cantir-logo-light.svg">
    <img src="docs/assets/cantir-logo-light.svg" width="460" alt="Cantir — ContextOx v2">
  </picture>
</p>

<h3 align="center">Cross-BU Enterprise Knowledge Base &amp; Federated Decision Harness — Replacing the Heavy Data Middle Platform</h3>

<p align="center">
  Connect read-only to existing enterprise databases and multimodal docs without moving raw data across departments.<br>
  Turn cross-BU metric conflicts, hidden business rules, and lineage into audited knowledge contracts.
</p>

<p align="center">
  <code>Cantir · ContextOx v2</code> · <code>Local-First 127.0.0.1</code> · <code>DeepSeek Harness</code> · <code>MIT</code>
</p>

<p align="center">
  <a href="https://archerthegoat.github.io/contextox-agent/index-en.html"><strong>Live Showcase</strong></a> ·
  <a href="README.md"><strong>简体中文</strong></a> ·
  <a href="https://github.com/archerthegoat/contextox-agent/releases/tag/v1.0.0">v1.0.0 Baseline</a> ·
  <a href="plugins/cantir-ui/README.md">Cordis UI Plugin</a>
</p>

<p align="center">
  <a href="#why-cantir">Why Cantir</a> ·
  <a href="#workbench-preview">Live Workbench</a> ·
  <a href="#architecture">Architecture &amp; Capabilities</a> ·
  <a href="#differentiation">Differentiation &amp; Boundaries</a> ·
  <a href="#quickstart">Quickstart</a> ·
  <a href="#verification">Verification &amp; Repo Map</a>
</p>

---

<a id="why-cantir"></a>

## Why Cantir: Why Does One Month of Revenue Read Three Different Numbers?

When Finance and E-commerce meet to decide Q4 budget cuts, both teams walk in with SQL-backed spreadsheets that contradict each other.

Cantir ships with a **reproducible 505,600-row / 11-table synthetic dirty dataset** for a fictional enterprise — **Qinglan Outdoor (青岚轻户外)** (`2025-11` through `2026-11`), centered on the `2026-10` **Finance Budget Cuts × E-commerce Execution** disagreement:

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
- **Policy Conflict**: **V6 members receive a T+30 return exemption**, whereas the unified knowledge model uses a **T+21** return deduction window. Applying T+21 uniformly misprices V6 return risk and risks cutting retention perks for the company's highest-LTV cohort.

> **Blind SQL misses qualitative business red lines; chunked Vector RAG shreds exact thresholds like V5/V6 tiers and T+30 vs. T+21 cutoffs.**
>
> Cantir unifies structured models, business glossaries, and multimodal documents behind an authoritative cross-BU Policy Enforcement Point (PEP) so AI agents surface exact rule conflicts without ever leaking private raw tables.

*Disclosure: The 505,600-row / 11-table Qinglan Outdoor dataset and all figures above are deterministically generated synthetic benchmark data, not customer data or commercial proof.*

---

<a id="workbench-preview"></a>

## Live Workbench Preview (Direction B Same-Screen Collaboration)

Captured from a live local run: **`DeepSeek-V4.1-Flash`** (`deepseek-flash`) reasoning on the left beside the zero-iframe native Knowledge Graph sidecar on the same screen.

<p align="center">
  <img src="docs/assets/cantir-v2-workbench.png" width="960" alt="Cantir v2 Direction B Live Workbench: DeepSeek-V4.1-Flash catching the V6 T+30 vs T+21 return-policy conflict right beside the live 23-node Obsidian Knowledge Graph">
</p>

- **Live Agent Reasoning Beside Live Knowledge**: `DeepSeek-V4.1-Flash` invokes PEP-guarded BM25 `kb_search_knowledge`, catches the **V6 T+30 return exemption vs. unified T+21 model** conflict, and cites the `v1.0.0` governance boundary (no single-BU or chat-only override allowed).
- **Native Same-Screen Right Sidecar (`shell.overlay`)**: Zero page teleporting — browse the **23-node / 68-edge interactive Obsidian Knowledge Graph** (filterable by Models, Business Concepts, Docs/Multimodal, Departments, and Field Layer), search with **SQLite FTS5 BM25**, toggle **Online KB** vs. **Import & Governance**, and resize Split vs. Fullscreen smoothly.
- **2-Entry Left Rail**: Focused on **Knowledge Base** and **Org & Permissions**, paired with RBAC-filtered **Department Workspaces** (`Federation`, `Finance`, `E-commerce`) and a persistent bottom-left simulated identity card (`⌘K`).

---

<a id="architecture"></a>

## Architecture & Core Capabilities

<p align="center">
  <img src="docs/assets/cantir-v2-architecture.svg" width="1040" alt="Cantir (ContextOx v2) 4-Layer Federated Cross-BU Knowledge and Decision Architecture">
</p>

### 1. Direction B AI-Native Workspace Inside `dsh --profile web`

- Powered by [`plugins/cantir-ui/`](plugins/cantir-ui/README.md) — a zero-dependency, zero-build native Cordis plugin injected directly into DeepSeek Harness Web UI.
- **Zero iframes, zero outer wrapper shell**: live Agent chat, trajectories, department workspaces, and the right-hand Knowledge / Org sidecar share one native browser surface over a pure-stdlib `127.0.0.1` HTTP/WS prefix proxy.

### 2. Unified Metadata JSON + SQLite FTS5 BM25 + Multimodal KB (Zero Vector DB)

- **Online KB vs. Import & Governance Pool**: `Online KB` exposes only active, approved assets across department-scoped libraries (`Shared`, `Finance`, `E-commerce`); `Import & Governance` runs a 3-stage light governance workflow with **single-active versioning**.
- **Three Asset Shapes Under One Contract**: Structured Data Models, Business Glossaries (V5/V6 rules, 3-number bridges), and Multimodal Docs (Markdown, SVG, PDF, images) are wrapped in standardized **Metadata JSON** and indexed via **SQLite FTS5 BM25** — preserving exact clauses, thresholds, and identifiers without a vector database.
- **Bidirectional Graph, Lineage & Live DuckDB Views**: Inspect Catalog & Live DuckDB Data Previews, the interactive **Obsidian Knowledge Graph**, and **4-column field-level lineage** side by side with the live agent.

### 3. Zero-Leakage Cross-BU PEP & OS Process Isolation

- **3 OS-Isolated `dsh` Subprocesses**: `bu-finance` (`/bu/finance/`), `bu-ecommerce` (`/bu/ecommerce/`), and `federation-mediator` (`/bu/federation/`), each with its own `DSH_HOME` and session store.
- **Declarative Lockdown Patch**: Disables **95** upstream web plugins (`68` in SDK profile) and turns **all 5 upstream telemetry/analytics plugins OFF** (`session-log-deepseek`, `otel`, `session-telemetry-otel`, `desktop-product-telemetry`, `product-analytics`, plus feedback/session-log UI modules). Exposes **0** shell, filesystem, coding, web, office, or subagent tools, and locks local skills to the repository `skills/` directory (`includeDefaultRoots: false`).
- **Authoritative Python PEP Outside the LLM Prompt**: Each subprocess receives an ephemeral `HMAC-SHA256` capability token strictly via process `env` (never written to YAML or disk) and calls the loopback MCP Gateway (`127.0.0.1/mcp/{bu_scope}`, `streamable-http`), exposing **16 PEP-guarded MCP tools** (`de_*` 6, `gov_*` 3, `kb_*` 7).
- **4 Access Tiers + Immutable Audit**:
  - `PRIVATE_NEVER_CROSS`: hard **403 deny** on cross-BU PII, supplier unit costs, company P&L, and payroll;
  - `ELEVATION_GATED`: audited temporary grants for controlled elevation;
  - `BOUNDARY_AGGREGATE`: enforced **k-anonymity floor (`HAVING COUNT(*) >= 10`)**;
  - `SHARED_CONTRACT`: dual-BU approved definitions;
  - Every allow, deny, redact, or suppression decision writes an immutable SQLite `PolicyAuditReceipt` before returning.

### 4. Read-Only Multi-DB `SourceAdapter` + Manual Uploads + 8-Class Physical Cleansing

- **Zero Source DB Mutations**: Connects read-only to existing enterprise databases via `SourceAdapter` (read-only **DuckDB** and **ClickHouse** adapters implemented; extensible to read-only **PostgreSQL**) plus manual CSV, Parquet, Markdown, SVG, and image uploads.
- **Deterministic Zone 0 → Zone 1 Silver Views**: Audits and cleanses **8 physical dirty-data anomaly classes** (duplicate order versions, fen/yuan & mixed Finance currency strings, UTC-to-Asia/Shanghai month-boundary bleed, dirty statuses/QA pollution & accrual netting, join-key format drift, duplicate return webhooks, orphan campaign mappings, and PII/restricted column stripping) without ever touching source tables.

---

<a id="differentiation"></a>

## Honest Differentiation & Demo v2 Boundaries

### How Cantir Compares

| Category | Core Strength | Gap in Cross-BU Governance | Cantir (ContextOx v2) Approach |
| --- | --- | --- | --- |
| **Heavy Data Middle Platform** | Centralized warehouse, metric store, and governance team | Slow, monolithic, bottlenecks autonomous business units | **Federated Decision Harness**: preserves BU data sovereignty with read-only Silver views, PEP, and lightweight governance |
| **Traditional Vector RAG** | Semantic similarity retrieval over unstructured prose | Chunking shreds exact V5/V6 thresholds, T+21/T+30 cutoffs, and field lineage | **Unified Metadata JSON + SQLite FTS5 BM25 + Knowledge Graph**: exact rule retrieval and lineage with zero Vector DB |
| **Generic Coding Agents** (Codex / Claude Code) | Open-ended software engineering with shell & file access | Relies on coding tools rather than 4-tier cross-BU PEP and dual-BU approval semantics | **Declarative Lockdown Sandbox**: zero shell/fs/telemetry tools; only 16 PEP-audited MCP governance and retrieval tools |
| **BI & Text-to-SQL Tools** | Answering "what is the number?" over an aligned model | Produces conflicting dashboards when definitions disagree | Resolves "**which definition should govern**" first with cleansing bridges, glossaries, and dual-BU contracts |

### Explicit Demo v2 Boundaries

- **Loopback Only**: The server and MCP gateway bind strictly to `127.0.0.1` — no cloud hosting, remote access, remote sync, or multi-user network collaboration.
- **Local Simulated Personas**: Department/role switching (`local-simulated-bu-actor`) is single-host simulation, not enterprise SSO.
- **Synthetic Benchmark Dataset**: The 505,600-row / 11-table Qinglan Outdoor dataset is deterministically generated synthetic dirty data — not real customer proof.
- **Separate Evidence Lanes**: Automated tests, builds, browser inspection, real-model runs, human Workbench acceptance (`PENDING` until recorded by a human for the exact commit), and user value remain strictly separate lanes.
- **Completion Semantics**: `agent_end`, a single-BU reply, or single-side approval does NOT complete a Mission or publish a Cross-BU Contract; Dual-BU cryptographic approval receipts and evidence anchors are required.

---

<a id="quickstart"></a>

## Quickstart (Local Run)

### Prerequisites

- Python **`3.14.7`** (see `.python-version`)
- [UV](https://docs.astral.sh/uv/) (locked `uv.lock`)
- Node.js **`22.19+`** (for Cordis plugin checks and optional static frontend verification)

### Launch Cantir v2 Locally

```bash
git clone https://github.com/archerthegoat/contextox-agent.git
cd contextox-agent
uv sync --frozen
uv run cantir doctor

# Option A: Offline / deterministic local mode (no API key needed — full KB, BM25, Graph, Cleansing & PEP 403 sandbox)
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
# 1. Readiness check (Python, SQLite, DuckDB, MCP, dsh binary & Lockdown Patch)
uv run cantir doctor

# 2. Bytecode compile + full Python stdlib test suite (Lockdown, PEP 403, k-anonymity, Cleansing, BM25, Graph, Plugin, E2E)
uv run python -m compileall -q src tests
uv run python -m unittest discover -s tests -v

# 3. Native Cordis UI plugin syntax check
node --check plugins/cantir-ui/index.js && node --check plugins/cantir-ui/client.js

# 4. OpenAPI-to-TypeScript zero-drift check, typecheck, frontend tests, and Vite build
npm --prefix web ci --ignore-scripts
npm --prefix web run check:api
npm --prefix web run typecheck
npm --prefix web test
npm --prefix web run build

# 5. Showcase site & documentation link integrity check
python3 scripts/check_showcase.py
```

### Repository Map

```text
src/contextox/       Python control plane: FastAPI API, Authoritative PEP, Loopback MCP Gateway,
                     3-BU isolated dsh runtime, SQLite/FTS5 BM25 store, Zone 1 cleansing & SourceAdapters
plugins/cantir-ui/   Direction B native Cordis UI plugin (zero extra deps, zero build, same-screen Sidecar & Graph)
skills/              Repo-locked agent skills (e.g. skills/de-semantic-profiler/SKILL.md; zero host skill bleed)
tests/               Python stdlib test suite (Lockdown, PEP 403, cleansing, BM25, graph, RBAC, plugin, E2E)
scripts/             Synthetic data seeder, OpenAPI generator, showcase validator, and release helpers
site/                Bilingual interactive showcase website (GitHub Pages)
web/                 React + TypeScript OpenAPI contract checks and legacy standalone SPA fallback
docs/                v2 architecture & migration report, SVG/PNG visuals (docs/assets/), and v1 archive (docs/archive/v1/)
```

### Further Reading

- [`plugins/cantir-ui/README.md`](plugins/cantir-ui/README.md) — Direction B native Cordis UI plugin slots and verification
- [`docs/架构与迁移报告.md`](docs/架构与迁移报告.md) — Authoritative v2 architecture, isolation, failure-state, and acceptance report (Chinese)
- [`开发路径图.md`](开发路径图.md) — Human-controlled product and development roadmap (Chinese)
- [`docs/archive/v1/releases/v1.0.0.md`](docs/archive/v1/releases/v1.0.0.md) — Archived `v1.0.0` baseline notes

---

## License & Contributing

- Released under the [**MIT License**](LICENSE).
- Contributions, synthetic cross-BU metric conflict cases, cleansing rules, tests, and UX feedback are welcome via [GitHub Issues](https://github.com/archerthegoat/contextox-agent/issues) or [@archerthegoat](https://github.com/archerthegoat).
- **Security & Privacy Rule**: Never upload API keys, customer/company private data, raw provider payloads, or confidential materials. Submit synthetic or thoroughly redacted examples only.
