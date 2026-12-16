#!/usr/bin/env python3
"""Validate the static Cantir (ContextOx v2) showcase package and README links."""

from __future__ import annotations

from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
EXPECTED_SLIDES = 10
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
TWIN_L_TOKENS = (
    "M0 8H8V24H44V32H0Z",
    "M16 0H60V24H52V8H16Z",
    "#22D3EE",
)
REQUIRED_DECK_HOOKS = (
    "data-progress",
    "data-previous",
    "data-next",
    "data-menu",
    "data-menu-toggle",
    "data-fullscreen",
    "data-motion",
    "data-language-switch",
)
FORBIDDEN_UNVERIFIED_CLAIMS = (
    "完全离线",
    "生产可用",
    "生产级",
    "客户案例",
    "正式 Contract 已发布",
)
MARKDOWN_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HTML_ATTR_RE = re.compile(r"""(?:href|src|srcset)\s*=\s*["']([^"']+)["']""")


class ShowcaseParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.references: list[str] = []
        self.slides = 0
        self.slide_titles: list[str] = []
        self.menu_items = 0
        self.ids: set[str] = set()
        self.hooks: set[str] = set()
        self.duplicate_attrs: list[tuple[str, str]] = []
        self.lang: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        seen: set[str] = set()
        values: dict[str, str | None] = {}
        for key, value in attrs:
            if key in seen:
                self.duplicate_attrs.append((tag, key))
            seen.add(key)
            values[key] = value
            if key in REQUIRED_DECK_HOOKS:
                self.hooks.add(key)
        if tag == "html":
            self.lang = values.get("lang")
        for key in ("href", "src"):
            value = values.get(key)
            if value:
                self.references.append(value)
        element_id = values.get("id")
        if element_id:
            self.ids.add(element_id)
        classes = set((values.get("class") or "").split())
        if tag == "section" and "slide" in classes:
            self.slides += 1
            self.slide_titles.append((values.get("data-title") or "").strip())
        if tag == "button" and "data-slide-index" in values:
            self.menu_items += 1


def strip_markdown_code(text: str) -> str:
    """Remove fenced code blocks and inline code spans before link extraction."""
    without_fences = re.sub(r"```[\s\S]*?```", "", text)
    return re.sub(r"`[^`\n]+`", "", without_fences)


def extract_markdown_local_refs(text: str) -> list[str]:
    cleaned = strip_markdown_code(text)
    refs: list[str] = []
    for match in MARKDOWN_LINK_RE.finditer(cleaned):
        refs.append(match.group(1).strip("<>"))
    for match in HTML_ATTR_RE.finditer(cleaned):
        raw = match.group(1).strip()
        for part in raw.split(","):
            candidate = part.strip().split()[0] if part.strip() else ""
            if candidate:
                refs.append(candidate)
    return refs


def validate_markdown_links(markdown_path: Path, errors: list[str]) -> int:
    if not markdown_path.is_file():
        errors.append(f"missing markdown file: {markdown_path.relative_to(ROOT)}")
        return 0
    text = markdown_path.read_text(encoding="utf-8")
    checked = 0
    for ref in extract_markdown_local_refs(text):
        if ref.startswith(("https://", "http://", "mailto:", "tel:", "data:", "#")):
            continue
        file_part = urlsplit(ref).path
        if not file_part:
            continue
        checked += 1
        target = (markdown_path.parent / file_part).resolve()
        if not target.exists():
            errors.append(
                f"broken local link in {markdown_path.relative_to(ROOT)}: {ref}"
            )
    return checked


def main() -> int:
    errors: list[str] = []
    required_site_files = {
        "index.html",
        "index-en.html",
        "presentation.html",
        "presentation-en.html",
        "presentation.js",
        "styles.css",
        "assets/cantir-mark.svg",
        "assets/cantir-mark-white.svg",
        "assets/cantir-wordmark.svg",
        "assets/favicon.svg",
        "assets/cantir-v2-workbench.png",
    }
    for relative in sorted(required_site_files):
        if not (SITE / relative).is_file():
            errors.append(f"missing required file: site/{relative}")

    # Validate Cantir Twin-L SVG geometry and workbench PNG integrity
    for svg_rel in (
        "assets/cantir-mark.svg",
        "assets/cantir-mark-white.svg",
        "assets/cantir-wordmark.svg",
        "assets/favicon.svg",
    ):
        svg_path = SITE / svg_rel
        if svg_path.is_file():
            svg_text = svg_path.read_text(encoding="utf-8")
            for token in TWIN_L_TOKENS:
                if token not in svg_text:
                    errors.append(f"site/{svg_rel} missing Twin-L brand token: {token}")

    workbench_png = SITE / "assets" / "cantir-v2-workbench.png"
    if workbench_png.is_file():
        header = workbench_png.read_bytes()[:8]
        if header != PNG_SIGNATURE:
            errors.append("site/assets/cantir-v2-workbench.png is not a valid PNG")

    # Parse HTML pages and validate all local references
    parsed: dict[str, ShowcaseParser] = {}
    html_texts: dict[str, str] = {}
    for name in ("index.html", "index-en.html", "presentation.html", "presentation-en.html"):
        path = SITE / name
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        html_texts[name] = text
        parser = ShowcaseParser()
        parser.feed(text)
        parsed[name] = parser
        for tag, attr in parser.duplicate_attrs:
            errors.append(f"duplicate attribute '{attr}' on <{tag}> in site/{name}")

    for name, parser in parsed.items():
        path = SITE / name
        for reference in parser.references:
            if reference.startswith(("https://", "http://", "mailto:", "tel:", "data:", "#")):
                continue
            reference_parts = urlsplit(reference)
            file_part = reference_parts.path
            fragment = reference_parts.fragment
            target = (path.parent / file_part).resolve() if file_part else path
            if not target.is_file():
                errors.append(f"broken reference in site/{name}: {reference}")
                continue
            if fragment and target.suffix == ".html":
                target_parser = parsed.get(target.name)
                if target_parser is None:
                    target_parser = ShowcaseParser()
                    target_parser.feed(target.read_text(encoding="utf-8"))
                    parsed[target.name] = target_parser
                if fragment.isdigit():
                    if int(fragment) < 1 or int(fragment) > target_parser.slides:
                        errors.append(
                            f"out-of-range slide reference in site/{name}: {reference}"
                        )
                elif fragment not in target_parser.ids:
                    errors.append(f"missing fragment in site/{name}: {reference}")

    # Validate entry handoffs
    entry_zh = parsed.get("index.html")
    entry_en = parsed.get("index-en.html")
    if "index.html" in html_texts:
        if "presentation.html#1" not in html_texts["index.html"]:
            errors.append("site/index.html must redirect to presentation.html#1")
        if "index-en.html" not in html_texts["index.html"]:
            errors.append("site/index.html must expose the English entrypoint")
        if "assets/cantir-mark.svg" not in html_texts["index.html"]:
            errors.append("site/index.html must use assets/cantir-mark.svg")
        if entry_zh and entry_zh.slides:
            errors.append("site/index.html must stay a technical handoff, not a slide deck")
    if "index-en.html" in html_texts:
        if "presentation-en.html#1" not in html_texts["index-en.html"]:
            errors.append("site/index-en.html must redirect to presentation-en.html#1")
        if "index.html" not in html_texts["index-en.html"]:
            errors.append("site/index-en.html must expose the Chinese entrypoint")
        if "assets/cantir-mark.svg" not in html_texts["index-en.html"]:
            errors.append("site/index-en.html must use assets/cantir-mark.svg")
        if entry_en and entry_en.slides:
            errors.append("site/index-en.html must stay a technical handoff, not a slide deck")

    # Validate ZH & EN interactive decks
    deck_zh = parsed.get("presentation.html")
    deck_en = parsed.get("presentation-en.html")
    for name, expected_lang in (("presentation.html", "zh-CN"), ("presentation-en.html", "en")):
        deck = parsed.get(name)
        if not deck:
            continue
        if deck.lang != expected_lang:
            errors.append(f'site/{name} must declare lang="{expected_lang}", found {deck.lang!r}')
        if deck.slides != EXPECTED_SLIDES:
            errors.append(
                f"site/{name} must contain {EXPECTED_SLIDES} slides, found {deck.slides}"
            )
        if deck.menu_items != deck.slides:
            errors.append(
                f"site/{name} menu/slide mismatch: {deck.menu_items}/{deck.slides}"
            )
        if any(not title for title in deck.slide_titles):
            errors.append(f"site/{name} has a slide missing non-empty data-title")
        missing_hooks = sorted(set(REQUIRED_DECK_HOOKS) - deck.hooks)
        if missing_hooks:
            errors.append(f"site/{name} missing presentation.js hooks: {', '.join(missing_hooks)}")

    if deck_zh and deck_en and deck_zh.slides != deck_en.slides:
        errors.append(
            f"ZH/EN slide count mismatch: {deck_zh.slides} vs {deck_en.slides}"
        )

    # Validate Cantir v2 domain disclosures and honest boundaries
    zh_copy = "\n".join(
        html_texts[k] for k in ("index.html", "presentation.html") if k in html_texts
    )
    en_copy = "\n".join(
        html_texts[k] for k in ("index-en.html", "presentation-en.html") if k in html_texts
    )
    for forbidden in FORBIDDEN_UNVERIFIED_CLAIMS:
        if forbidden in zh_copy:
            errors.append(f"forbidden unverified claim in Chinese showcase: {forbidden}")

    for required_zh in (
        "Cantir",
        "ContextOx v2",
        "公开合成",
        "505,600",
        "¥3,200万",
        "¥2,640万",
        "¥2,190万",
        "¥1,140万",
        "1.92x",
        "T+21",
        "T+30",
        "V5",
        "V6",
        "assets/cantir-v2-workbench.png",
        "assets/cantir-mark-white.svg",
        "PRIVATE_NEVER_CROSS",
        "ELEVATION_GATED",
        "BOUNDARY_AGGREGATE",
        "SHARED_CONTRACT",
        "uv sync --frozen",
        "uv run cantir doctor",
        "uv run cantir start --host 127.0.0.1 --port 8765",
    ):
        if required_zh not in zh_copy:
            errors.append(f"Chinese Cantir v2 showcase missing required copy: {required_zh}")

    for required_en in (
        "Cantir",
        "ContextOx v2",
        "synthetic",
        "505,600",
        "¥32M",
        "¥26.4M",
        "¥21.9M",
        "1.92x",
        "T+21",
        "T+30",
        "V5",
        "V6",
        "assets/cantir-v2-workbench.png",
        "assets/cantir-mark-white.svg",
        "PRIVATE_NEVER_CROSS",
        "ELEVATION_GATED",
        "BOUNDARY_AGGREGATE",
        "SHARED_CONTRACT",
        "uv sync --frozen",
        "uv run cantir doctor",
        "uv run cantir start --host 127.0.0.1 --port 8765",
        "Switch to Chinese",
    ):
        if required_en not in en_copy:
            errors.append(f"English Cantir v2 showcase missing required copy: {required_en}")

    # Preserve historical v1.0.0 downloads manifest integrity if present
    manifest_path = SITE / "downloads" / "manifest.json"
    manifest_count = 0
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            for entry in manifest.get("files", []):
                relative = entry.get("path")
                if not isinstance(relative, str):
                    errors.append("historical downloads manifest entry has no path")
                    continue
                artifact = ROOT / relative
                if not artifact.is_file():
                    errors.append(f"historical downloads target missing: {relative}")
                    continue
                if artifact.stat().st_size != entry.get("bytes"):
                    errors.append(f"historical downloads byte drift: {relative}")
                if sha256(artifact.read_bytes()).hexdigest() != entry.get("sha256"):
                    errors.append(f"historical downloads sha256 drift: {relative}")
                manifest_count += 1
        except (json.JSONDecodeError, OSError) as error:
            errors.append(f"historical downloads manifest unreadable: {error}")

    # Validate local image/doc links in README.md and README.en.md
    readme_zh_links = validate_markdown_links(ROOT / "README.md", errors)
    readme_en_links = validate_markdown_links(ROOT / "README.en.md", errors)

    if errors:
        print("showcase validation: FAIL")
        for error in errors:
            print(f"- {error}")
        return 1

    print("showcase validation: PASS")
    print("- brand assets: Cantir Twin-L geometry verified across 4 SVGs + live workbench PNG")
    print(f"- Chinese deck: {EXPECTED_SLIDES} slides, {EXPECTED_SLIDES} menu items, all presentation.js hooks")
    print(f"- English deck: {EXPECTED_SLIDES} slides, {EXPECTED_SLIDES} menu items, language switch verified")
    print("- disclosures: 505,600-row synthetic scenario, 4 access tiers, 127.0.0.1 & quickstart verified")
    print(f"- README links: README.md ({readme_zh_links} local refs) & README.en.md ({readme_en_links} local refs) valid")
    if manifest_count:
        print(f"- historical v1.0.0 archive: {manifest_count} download artifacts preserved and SHA-256 verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
