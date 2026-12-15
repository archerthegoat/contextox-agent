# `cantir-ui` — Cantir Cordis UI Plugin for `dsh --profile web`

Zero-dependency, zero-build Cordis UI plugin that transforms DeepSeek Harness (`dsh --profile web`) directly into the white-labeled **Cantir Cross-BU Decision Brain** without forking `deepseek-harness`.

## Architecture

- `package.json`: Declares `"exports": { "./client": "./client.js" }` and `"dsh": { "client": { "platform": "web", "inject": [...] } }`.
- `index.js`: Minimal host Cordis entry activated via `--patch` (`- insert: [{ id: cantir-ui, name: <abs_path>/plugins/cantir-ui/index.js }]`).
- `client.js`: Self-contained `window.__ModuleLoader__.load({ id: "cantir-ui", ... })` React module using `React.createElement` (no JSX build step, no extra npm packages).

## Hooked UI Slots

| Slot | Kind | Priority / ID | Purpose |
|---|---|---|---|
| `sidebar.brand.mark` | `single` | `-10` | Approved Scheme A Twin-L cantilever SVG + `#22D3EE` contract line |
| `sidebar.brand.name` | `single` | `-10` | `Cantir` wordmark + `Cross-BU` pill |
| `conversation.hero.brand.mark` | `single` | `-10` | Replaces DeepSeek `HeroFish` with `Cantir` mark |
| `conversation.hero.frame` | `hoc` | `cantir-hero-frame` | Renders 4 clickable Starter Prompt Cards in hero phase |
| `conversation.header.leading` | `single` | `-10` | Cross-BU OS-isolation switcher (`/bu/finance/`, `/bu/ecommerce/`, `/bu/federation/`), `local-simulated-bu-actor` & Lockdown pills, quick Seed button, and Governance Dock trigger |
| `sidebar.right.pane.tab` + `sidebar.right.pane.tab.title` | `keyed` | `cantir-ui/governance` | Native Right DockKit tab (`kind: cantir-governance`) for Sources & Zone 1 Cleansing, DE Bridge & Dual-BU Sign-Off, and PEP Red-Team & Audit Log |
| `shell.overlay` | `list` | `cantir-governance-drawer` | Seamless toggleable right drawer fallback when no Right DockKit session is active |

## Verification

Run the empirical `dsh --profile web` boot & contract test:

```bash
uv run python -m unittest tests/test_cantir_ui_plugin.py -v
```
