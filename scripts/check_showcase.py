#!/usr/bin/env python3
"""Validate the Cantir interactive showcase package, pure brand SVGs, media, and README links."""

from __future__ import annotations

from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
DOCS_ASSETS = ROOT / "docs" / "assets"
EXPECTED_SLIDES = 10
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
TWIN_L_TOKENS = (
    "M0 8H8V24H44V32H0Z",
    "M16 0H60V24H52V8H16Z",
    "#22D3EE",
)
REQUIRED_INTERACTIVE_HOOKS = (
    "data-cantir-bridge",
    "data-cantir-sandbox",
    "data-cantir-guard",
    "data-cantir-tabs",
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
FORBIDDEN_STOREFRONT_BRAND = re.compile(r"contextox(?:\s*v2)?", re.IGNORECASE)
FORBIDDEN_README_EXPOSURES = (
    "cantir-v2-architecture.svg",
    "src/contextox/",
    "26 Scoped MCP Tools",
    "95_Plugins",
    "17,028",
)
LIVE_SCREENSHOT_NAMES = (
    "cantir-v2-workbench.png",
    "cantir-v2-hero.png",
    "cantir-v2-data-pool.png",
    "cantir-v2-decisions.png",
    "cantir-v2-org-matrix.png",
    "cantir-v2-lineage.png",
)
SOCIAL_PREVIEW_NAME = "cantir-social-preview.png"
FILM_VIDEO_REL = "assets/cantir-v2-product-film.mp4"
FILM_POSTER_REL = "assets/cantir-v2-film-poster.png"
MARKDOWN_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HTML_ATTR_RE = re.compile(r"""(?:href|src|srcset|poster)\s*=\s*["']([^"']+)["']""")


class ShowcaseParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.references: list[str] = []
        self.slides = 0
        self.slide_titles: list[str] = []
        self.menu_items = 0
        self.ids: set[str] = set()
        self.hooks: set[str] = set()
        self.interactive_hooks: set[str] = set()
        self.duplicate_attrs: list[tuple[str, str]] = []
        self.lang: str | None = None
        self.has_video = False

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
            if key in REQUIRED_INTERACTIVE_HOOKS:
                self.interactive_hooks.add(key)
        if tag == "html":
            self.lang = values.get("lang")
        if tag == "video":
            self.has_video = True
        for key in ("href", "src", "poster"):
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
    rel = markdown_path.relative_to(ROOT)
    for forbidden in FORBIDDEN_UNVERIFIED_CLAIMS:
        if forbidden in text:
            errors.append(f"forbidden unverified claim in {rel}: {forbidden}")
    if FORBIDDEN_STOREFRONT_BRAND.search(text):
        errors.append(f"storefront README must use pure Cantir branding (found ContextOx reference in {rel})")
    for internal_token in FORBIDDEN_README_EXPOSURES:
        if internal_token in text:
            errors.append(f"storefront README must not expose internal token '{internal_token}' in {rel}")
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
            errors.append(f"broken local link in {rel}: {ref}")
    return checked


def validate_png(path: Path, label: str, errors: list[str]) -> None:
    if not path.is_file():
        errors.append(f"missing PNG asset: {label}")
        return
    if path.read_bytes()[:8] != PNG_SIGNATURE:
        errors.append(f"{label} is not a valid PNG")


def validate_brand_svg(svg_path: Path, label: str, *, forbid_contextox: bool, errors: list[str]) -> None:
    if not svg_path.is_file():
        errors.append(f"missing brand SVG: {label}")
        return
    svg_text = svg_path.read_text(encoding="utf-8")
    try:
        ET.fromstring(svg_text)
    except ET.ParseError as exc:
        errors.append(f"{label} XML parse error: {exc}")
    for token in TWIN_L_TOKENS:
        if token not in svg_text:
            errors.append(f"{label} missing Twin-L brand token: {token}")
    if forbid_contextox and FORBIDDEN_STOREFRONT_BRAND.search(svg_text):
        errors.append(f"{label} must NOT contain CONTEXTOX / ContextOx v2 badge or text")


def main() -> int:
    errors: list[str] = []
    required_site_files = {
        "index.html",
        "index-en.html",
        "interactive.js",
        "presentation.html",
        "presentation-en.html",
        "presentation.js",
        "styles.css",
        "assets/cantir-mark.svg",
        "assets/cantir-mark-white.svg",
        "assets/cantir-wordmark.svg",
        "assets/favicon.svg",
        f"assets/{SOCIAL_PREVIEW_NAME}",
        FILM_VIDEO_REL,
        FILM_POSTER_REL,
        *(f"assets/{name}" for name in LIVE_SCREENSHOT_NAMES),
    }
    for relative in sorted(required_site_files):
        if not (SITE / relative).is_file():
            errors.append(f"missing required file: site/{relative}")

    # Validate pure Cantir Twin-L SVG geometry & zero CONTEXTOX v2 in brand logos
    validate_brand_svg(DOCS_ASSETS / "cantir-logo-light.svg", "docs/assets/cantir-logo-light.svg", forbid_contextox=True, errors=errors)
    validate_brand_svg(DOCS_ASSETS / "cantir-logo-dark.svg", "docs/assets/cantir-logo-dark.svg", forbid_contextox=True, errors=errors)
    validate_brand_svg(SITE / "assets/cantir-wordmark.svg", "site/assets/cantir-wordmark.svg", forbid_contextox=True, errors=errors)
    for svg_rel in ("assets/cantir-mark.svg", "assets/cantir-mark-white.svg", "assets/favicon.svg"):
        validate_brand_svg(SITE / svg_rel, f"site/{svg_rel}", forbid_contextox=True, errors=errors)

    # Validate all live screenshots, social preview, and film poster PNGs
    for png_name in (*LIVE_SCREENSHOT_NAMES, SOCIAL_PREVIEW_NAME):
        validate_png(SITE / "assets" / png_name, f"site/assets/{png_name}", errors)
        validate_png(DOCS_ASSETS / png_name, f"docs/assets/{png_name}", errors)
    validate_png(SITE / FILM_POSTER_REL, f"site/{FILM_POSTER_REL}", errors)

    # Validate Product Intro Film MP4 container header
    film_mp4 = SITE / FILM_VIDEO_REL
    if film_mp4.is_file():
        header = film_mp4.read_bytes()[:16]
        if len(header) < 12 or b"ftyp" not in header[4:12]:
            errors.append(f"site/{FILM_VIDEO_REL} is not a valid MP4 (missing ftyp header)")

    # Parse HTML pages and validate references, pure branding, and video embeds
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
        if FORBIDDEN_STOREFRONT_BRAND.search(text):
            errors.append(f"site/{name} must use pure Cantir branding (found ContextOx reference)")
        if f"assets/{SOCIAL_PREVIEW_NAME}" not in text:
            errors.append(f"site/{name} must reference assets/{SOCIAL_PREVIEW_NAME} for social cards")
        if not parser.has_video or FILM_VIDEO_REL not in text or FILM_POSTER_REL not in text:
            errors.append(
                f"site/{name} must embed <video> player with {FILM_VIDEO_REL} and {FILM_POSTER_REL}"
            )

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
                        errors.append(f"out-of-range slide reference in site/{name}: {reference}")
                elif fragment not in target_parser.ids:
                    errors.append(f"missing fragment in site/{name}: {reference}")

    # Validate bilingual living interactive showcase landing pages
    for name, expected_lang, sibling in (
        ("index.html", "zh-CN", "index-en.html"),
        ("index-en.html", "en", "index.html"),
    ):
        page = parsed.get(name)
        text = html_texts.get(name, "")
        if not page:
            continue
        if page.lang != expected_lang:
            errors.append(f'site/{name} must declare lang="{expected_lang}", found {page.lang!r}')
        if sibling not in text:
            errors.append(f"site/{name} must link to sibling language page {sibling}")
        if "assets/cantir-mark.svg" not in text:
            errors.append(f"site/{name} must use assets/cantir-mark.svg")
        if "interactive.js" not in text:
            errors.append(f"site/{name} must load interactive.js")
        if "film" not in page.ids:
            errors.append(f'site/{name} must expose id="film" on its embedded product film player')
        if page.slides:
            errors.append(f"site/{name} must be the interactive product landing page, not a slide deck")
        missing_interactive = sorted(set(REQUIRED_INTERACTIVE_HOOKS) - page.interactive_hooks)
        if missing_interactive:
            errors.append(
                f"site/{name} missing required interactive showcase hooks: {', '.join(missing_interactive)}"
            )

    # Validate ZH & EN interactive presentation decks remain well-formed
    deck_zh = parsed.get("presentation.html")
    deck_en = parsed.get("presentation-en.html")
    for name, expected_lang in (("presentation.html", "zh-CN"), ("presentation-en.html", "en")):
        deck = parsed.get(name)
        if not deck:
            continue
        if deck.lang != expected_lang:
            errors.append(f'site/{name} must declare lang="{expected_lang}", found {deck.lang!r}')
        if deck.slides != EXPECTED_SLIDES:
            errors.append(f"site/{name} must contain {EXPECTED_SLIDES} slides, found {deck.slides}")
        if deck.menu_items != deck.slides:
            errors.append(f"site/{name} menu/slide mismatch: {deck.menu_items}/{deck.slides}")
        if any(not title for title in deck.slide_titles):
            errors.append(f"site/{name} has a slide missing non-empty data-title")
        missing_hooks = sorted(set(REQUIRED_DECK_HOOKS) - deck.hooks)
        if missing_hooks:
            errors.append(f"site/{name} missing presentation.js hooks: {', '.join(missing_hooks)}")

    if deck_zh and deck_en and deck_zh.slides != deck_en.slides:
        errors.append(f"ZH/EN slide count mismatch: {deck_zh.slides} vs {deck_en.slides}")

    # Validate disclosures, live screenshots, and forbidden claims on main interactive showcase
    zh_index = html_texts.get("index.html", "")
    en_index = html_texts.get("index-en.html", "")
    zh_all = "\n".join(html_texts[k] for k in ("index.html", "presentation.html") if k in html_texts)
    for forbidden in FORBIDDEN_UNVERIFIED_CLAIMS:
        if forbidden in zh_all:
            errors.append(f"forbidden unverified claim in Chinese showcase: {forbidden}")

    required_shots = tuple(f"assets/{name}" for name in LIVE_SCREENSHOT_NAMES)
    for required_zh in (
        "Cantir",
        "公开合成",
        "505,600",
        "¥3,200万",
        "¥2,640万",
        "¥2,190万",
        "¥1,140万",
        "1.92x",
        "+¥68.44",
        "49.5%",
        "¥60 万",
        "403",
        "T+21",
        "T+30",
        "V5",
        "V6",
        *required_shots,
        FILM_VIDEO_REL,
        FILM_POSTER_REL,
        "PRIVATE_NEVER_CROSS",
        "ELEVATION_GATED",
        "BOUNDARY_AGGREGATE",
        "SHARED_CONTRACT",
        "uv sync",
        "uv run cantir start",
    ):
        if required_zh not in zh_index:
            errors.append(f"site/index.html missing required copy: {required_zh}")

    for required_en in (
        "Cantir",
        "synthetic",
        "505,600",
        "¥32.0M",
        "¥26.4M",
        "¥21.9M",
        "¥11.4M",
        "1.92x",
        "+¥684.4k",
        "49.5%",
        "403",
        "T+21",
        "T+30",
        "V5",
        "V6",
        *required_shots,
        FILM_VIDEO_REL,
        FILM_POSTER_REL,
        "PRIVATE_NEVER_CROSS",
        "ELEVATION_GATED",
        "BOUNDARY_AGGREGATE",
        "SHARED_CONTRACT",
        "uv sync",
        "uv run cantir start",
        "Switch to Chinese",
    ):
        if required_en not in en_index:
            errors.append(f"site/index-en.html missing required copy: {required_en}")

    # Preserve historical v1.0.0 downloads manifest integrity (all 18 files untouched)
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

    # Validate local image/doc links and purity in README.md and README.en.md
    readme_zh_links = validate_markdown_links(ROOT / "README.md", errors)
    readme_en_links = validate_markdown_links(ROOT / "README.en.md", errors)

    if errors:
        print("showcase validation: FAIL")
        for error in errors:
            print(f"- {error}")
        return 1

    print("showcase validation: PASS")
    print(
        f"- pure Cantir brand: Twin-L geometry verified across 6 SVGs (zero CONTEXTOX v2), "
        f"{len(LIVE_SCREENSHOT_NAMES)} live PNGs, social preview, MP4 film & poster"
    )
    print(
        "- interactive showcase: index.html & index-en.html verified "
        f"({', '.join(REQUIRED_INTERACTIVE_HOOKS)}) + interactive.js + #film embed"
    )
    print(f"- presentation decks: ZH & EN ({EXPECTED_SLIDES} slides each, pure Cantir branding)")
    print(f"- README links: README.md ({readme_zh_links} local refs) & README.en.md ({readme_en_links} local refs) valid")
    if manifest_count:
        print(f"- historical v1.0.0 archive: {manifest_count} download artifacts preserved and SHA-256 verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
