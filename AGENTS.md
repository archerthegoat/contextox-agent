# ContextOx Agent Instructions

## Authority and scope

- `开发路径图.md` is the human-controlled product and development authority.
- `docs/架构与迁移报告.md` is the approved architecture, migration,
  failure-state, and acceptance authority.
- Locate the applicable approved phase and contract in that report and its linked
  implementation contracts. Later explicitly approved amendments govern their
  scope; historical N1/v1 rules apply only to their original scope. Historical
  checkpoint status is not current execution evidence.
- For non-trivial work, briefly state the objective, scope, deliverables, and
  material risks. Proceed within the user's existing execution authorization;
  ask only for missing authority or an unresolved material decision.
- Never create, edit, move, replace, or delete `开发路径图.md` without first
  showing the exact content or diff and receiving approval for that exact
  change. Do not edit `docs/架构与迁移报告.md` unless its exact change is also
  explicitly approved.
- Architecture discovery, trade-off selection, interfaces, data contracts, and
  hard-to-reverse decisions remain interactive with the human. Do not freeze
  them from implementation inference.
- Approval remains valid within the aligned scope and conditions. Reconfirm when
  scope, assumptions, risks, deliverables, architecture, or external effects
  change materially.

## Product and runtime boundaries

- Cantir (ContextOx v2) is a local Python service (`cantir` / `contextox`)
  with a 100% native `dsh --profile web` Cordis UI plugin
  (`plugins/cantir-ui/client.js`, Direction B same-screen Sidecar with `知识库`,
  `跨部门决策`, and `组织与权限`; zero outer shell, zero iframe, and zero
  standalone `web/` SPA) acting as a Cross-BU Federated Coordination Harness
  (DE + DA + DS, replacing the cross-BU governance, diagnostic attribution, and
  constraint simulation functions of a centralized data middle platform). CLI
  commands are limited to `doctor`, `start`, `data seed`, `openapi`, and
  necessary local automation entrypoints; the browser Workbench is the primary
  surface.
- Bind the local server and loopback Python MCP Gateway to `127.0.0.1` only. Do
  not add cloud hosting, SSO, remote multi-user collaboration, remote sync,
  deployment, or release behavior. Local Demo BU-role switching is single-host
  simulation (`local-simulated-bu-actor`), never enterprise SSO.
- Cantir owns Workspace/BU Context, Unified Metadata JSON + SQLite FTS5 BM25
  search + Obsidian Knowledge Graph + 4-column Lineage, Materialized Silver
  DuckDB Tables (including pre-aggregated `daily_channel_summary` and
  `monthly_vip_summary` with atomic Blue/Green `.duckdb` swap), declarative
  `ScenarioPack` configs (zero raw SQL), unified SQLite `access_grants` and
  SQLite-backed Cross-BU Decision Adjudications (`DecisionStateStore` + strict
  Dual-BU `/decisions/sign` contract binding, Dual-Mode Export & Double-11
  Drift Guard), data policy/permissions, evidence, persistence, audit, and
  completion semantics.
  The Execution Harness runs via `deepseek-harness-sdk==0.2.3a3` (+ bundled
  `deepseek-harness-runtime-bin==0.2.3a3`) using `dsh --profile web` + mandatory
  declarative Lockdown Patch (disabling 95 web plugins including ALL 5 telemetry
  plugins `session-log-deepseek`, `otel`, `session-telemetry-otel`,
  `desktop-product-telemetry`, and `product-analytics`, unsafe presets
  `preset-ptc`/`preset-minimal`/`preset-cordis`, `includeDefaultRoots: false`,
  and zero coding/shell/fs/web/office/subagent tools) across 3 lazy OS-isolated
  `dsh --profile web` subprocesses (`bu-finance`, `bu-ecommerce`,
  `federation-mediator`) behind a pure-stdlib loopback HTTP/WS reverse proxy,
  with isolated `dsh_home` and ephemeral `HMAC-SHA256` capability tokens in
  `env` calling the loopback Python MCP Gateway (`127.0.0.1/mcp/{bu_scope}`,
  `streamable-http`, exposing 26 PEP-guarded MCP tools scoped per BU — 26 on
  `bu-finance`/`bu-ecommerce` and 22 on `federation-mediator`, each `<6,000`
  chars — plus 3 repo-local skills: `de-semantic-profiler`,
  `da-variance-attribution`, `ds-whatif-sandbox`).
- Authorized v2 core dependencies (subject to dependency gate and locked
  `uv.lock`) are `deepseek-harness-sdk==0.2.3a3` (+
  `deepseek-harness-runtime-bin==0.2.3a3`), `duckdb`, official Python `mcp` SDK,
  and future reviewed read-only DB adapters via the slim `SourceAdapter`
  protocol (unwired ClickHouse/Postgres stubs retired until approved live
  wiring). Hard bans remain strictly in force: never enable `bash`,
  `read/write/edit`, arbitrary file access, LLM-generated arbitrary SQL or
  Python/code execution, source DB writes/mutations, customer private data,
  vector DB/embedding RAG, external graph DB, standalone memory service, queue,
  workflow engine, ORM, Redux, CSS/UI framework, or speculative extension points
  without a new human decision backed by a concrete need.
- The Authoritative Policy Enforcement Point (PEP) lives in Python/SQLite/DuckDB
  outside the LLM prompt (never relying on `dsh` `ctx.approval` for MCP tools).
  Every persisted object and object-level operation must enforce
  `(workspace_id, bu_id, actor_role)`, the 4 access tiers (`PRIVATE_NEVER_CROSS`,
  `ELEVATION_GATED`, `BOUNDARY_AGGREGATE`, `SHARED_CONTRACT`), k-anonymity
  (`HAVING COUNT(*) >= k`), and immutable `PolicyAuditReceipt`. Account-level
  `doctor`, workspace creation, and workspace listing may omit it only where the
  approved contract says so.
- Demo v1 assumes enterprises already have raw data collection channels and
  heterogeneous multi-DBs (ClickHouse, Postgres, DuckDB/Parquet/CSV/XLSX) and
  connects read-only via `SourceAdapter` without rebuilding collection pipelines
  (optional collection reconstruction is deferred to V1+/V2). Before cross-BU
  semantic alignment, apply deterministic, auditable Physical Data Cleansing &
  Knowledge-Structure Alignment compiled into Materialized Silver DuckDB
  `TABLE`s (`silver_ecom.*` / `silver_fin.*`, strictly read-only toward source
  DBs and never mutating source tables). Keep parsing,
  profiling, cleansing, source revisions, evidence references, and failure
  states deterministic and bounded; never enumerate arbitrary paths or cross
  Workspace/BU boundaries. Enterprise-scale Demo datasets (100k–500k+ rows) are
  populated via reproducible generators or permissive public-dataset adapters
  into gitignored local storage — never toy 6-row CSVs, private customer data,
  or large raw binaries in Git.

## Python, API, and frontend

- Use the approved Python version and UV for the virtual environment,
  dependencies, and lockfile. Use FastAPI/Pydantic/Uvicorn and authorized v2
  dependencies (`deepseek-harness-sdk==0.2.3a3`,
  `deepseek-harness-runtime-bin==0.2.3a3`, `duckdb`, official Python `mcp` SDK,
  and reviewed read-only DB adapters) only at the exact reviewed versions in the
  active checkpoint manifest and locked `uv.lock`.
- Pydantic models are the single source of truth for HTTP JSON, SSE envelopes,
  forms, events, errors, and Contract/Decision objects. Export the canonical
  OpenAPI JSON Schema via `cantir openapi` / `/openapi.json` without hand-edited
  schema duplicates.
- The primary Workbench UI is the zero-build, zero-extra-npm-dependency native
  `dsh --profile web` Cordis UI plugin (`plugins/cantir-ui/index.js` +
  `plugins/cantir-ui/client.js`, pure `React.createElement`; standalone legacy
  `web/` SPA and Vite/npm build pipeline retired). Keep UI states explicit and
  accessible: loading, empty, partial, blocked, failed, cancelled, stale,
  conflict, and not implemented.
- Keep frontend/plugin runtime dependencies at zero beyond the host `dsh` React
  runtime. If any npm dependency or lockfile change is ever proposed in the
  future, review exact versions, transitive packages, licenses, release notes,
  lifecycle scripts, integrity, and lockfile diff first, and install with
  `--ignore-scripts`; never run a lifecycle script unless separately approved.
- Prefer Python standard library and small explicit modules. Use standard
  library tests (`unittest`) unless a test dependency is explicitly approved; do
  not introduce unapproved Agent frameworks.

## State, safety, and privacy

- Fail closed on unknown Workspace, BU scope, capability token, tier/elevation
  grant, identity, source freshness, cleansing plan version, proposal/contract
  version/hash, terminal receipt, or side-effect outcome.
- `agent_end`, single-BU reply, single-side approval, and single-actor or
  `super_admin` signing are never Cross-BU Contract completion. Only independent
  Dual-BU sign-off (`/decisions/sign` -> `BOUND_CONTRACT`, with HTTP 409 rebind
  guard and immutable `PolicyAuditReceipt` evidence, reopenable only via Drift
  Guard `REOPENED_DRIFT`) can bind a Cross-BU Contract.
- Keep `partial`, `blocked`, `failed`, `cancelled`, `NOT RUN`, `PENDING`, and
  `PASS` distinct. Never infer a higher-level PASS from a lower-level check.
- Never write secrets, customer/company private data, raw provider payloads,
  private evaluator data, or sensitive log bodies to Git, prompts, normal logs,
  tests, or audit exports. Do not read `.env` contents. Upstream `dsh` telemetry
  (`session-log-deepseek`, `otel`, `session-telemetry-otel`,
  `desktop-product-telemetry`, `product-analytics`) must remain disabled so
  session logs and product analytics never upload to external providers.
- Do not copy legacy or fixture files unless the publication manifest marks the
  exact file `allow` and source/destination hashes are verified.
- Do not retry an external side effect when its outcome is unknown; reconcile
  it first. No source DB writes or external writes are permitted in Demo
  v0.1–v0.4 except the approved Git branch/commit/push/merge lifecycle and
  explicitly authorized model provider calls.

## Verification and acceptance

- Work backward from user-visible behavior and failure claims. Use the smallest
  public-seam checks that can falsify the current checkpoint, including
  boundaries, state transitions, crashes, partial failure, and downstream
  effects where relevant.
- Intermediate commits use the necessary checks for their changed behavior.
  At integration or delivery, run applicable combined checks and required project
  gates. Reuse still-applicable evidence; expand or repeat checks only for new
  changes, failures, or concrete unresolved risks.
- Keep static checks, automated tests, builds, runtime readback, external
  effects, real-model runs, browser inspection, human acceptance, and user
  value evidence as separate lanes. Tests and builds do not prove product
  behavior; browser inspection does not prove real-model behavior.
- v2 Federated Harness delivery checkpoints must verify, at minimum: locked UV
  sync (`uv sync --frozen`); Python compile (`compileall`) and nonzero
  standard-library `unittest` suite (including `test_da_ds_sandbox.py` and
  `test_cantir_ui_plugin.py`); `cantir doctor --json` (including `dsh` binary,
  `duckdb`, `mcp`, SQLite, and 3 local skill bundles readiness); declarative
  `dsh --profile web` Lockdown Patch checks (95 disabled web plugins, all 5
  telemetry plugins OFF, `includeDefaultRoots: false`, zero coding/shell/fs
  tools exposed); cross-BU zero-leakage, token-spoofing, and strict Dual-BU
  `/decisions/sign` negative tests, k-anonymity guards, and deterministic
  read-only Materialized Silver DuckDB table checks; native Cordis UI plugin
  syntax check (`node --check plugins/cantir-ui/{index,client}.js`); canonical
  OpenAPI JSON schema export check (`cantir openapi` / `/openapi.json`); an
  outside-repository temporary-data runtime smoke for health, OpenAPI, SSE,
  loopback 26-tool scoped MCP PEP (`<6,000` chars), and Dual-BU `/decisions/*`
  (incl. Dual-Mode Export); showcase & doc-link
  validation (`python3 scripts/check_showcase.py`); `git diff --check`; a
  sensitive-pattern scan; and an explicit scope check.
- Human Workbench acceptance remains `PENDING` until a human records `PASS` for
  the exact commit/build. Automated checks may report evidence and limits but
  must not record human acceptance.

## Human-controlled roadmap

- `开发路径图.md` is not an automatically maintained status document. Do not
  synchronize it from code, tests, task results, or priorities.
- If the roadmap is missing or stale, report the condition and propose an exact
  diff; do not write it. At the end of a development path, review for drift and
  keep any proposed update pending human approval.

## Git and delivery

- Verify repository root, working tree, current/default branches, remotes,
  upstream tracking, and local/remote divergence before repository work.
- Preserve unrelated changes. Never broadly stage, reset, clean, force-push,
  rewrite shared history, or delete branches. Stage explicit owned paths only.
- Retire `codex/*` branch naming completely. Use `v2/<short-purpose>` for v2
  refactor milestones, and `feat/<short-purpose>`, `fix/<short-purpose>`, or
  `docs/<short-purpose>` for general slices. Leave legacy `codex/*` branches
  untouched/ignored; preserve the `v1.0.0` tag as the historical baseline;
  archive legacy v1 docs cleanly to `docs/archive/v1/` on the `v2/` branch. Keep
  checkpoints small, coherent, independently verifiable, and reversible.
- Start v2 refactor slices from verified `main` (with `v1.0.0` preserved),
  commit approved controlled-doc diffs, legacy archive/cleanup, and feature
  slices as separate reversible checkpoints on `v2/*` branches, and verify
  latest remote `main` before any authorized merge. Historical N1 lifecycle
  rules apply only to N1.
- Local checkpoint commits for approved changes follow the global slice cadence
  and need no separate approval. Branch push, merge, and main push require scope
  approval, which remains valid while its scope and conditions are unchanged.
  These actions do not authorize release, deployment, tagging, destructive
  migration, GitHub metadata edits, or human acceptance unless separately
  included in the approved plan.
- Before merging, verify source and target commits, required checks, review
  findings, migrations, rollback, conflicts, latest remote state, and unrelated
  changes. Resolve mechanical conflicts within approved behavior and rerun affected
  checks; failed required checks keep the merge pending. Reconfirm when resolution
  changes intended behavior, scope, target, or history.
- Intermediate checkpoints report the completed slice, relevant checks, commit,
  and new blockers. At closeout, report exact files, runtime evidence, unresolved
  risks, rollback boundary, branch/remote state, and acceptance status, scaled to
  the task.
