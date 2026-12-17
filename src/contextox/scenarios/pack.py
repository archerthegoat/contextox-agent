"""Pydantic ScenarioPack schema and loader — zero raw SQL permitted inside packs."""

from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from contextox.adapters.base import AccessTier
from contextox.models import BuId, KbAssetKind, KbLibraryScope, KbSchemaField, OperatingBuId

_PACKS_DIR = Path(__file__).resolve().parent
_SQL_FRAGMENT_RE = re.compile(
    r"\b(?:SELECT|INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|UNION\s+ALL|PRAGMA)\b",
    re.IGNORECASE,
)

CleansingOpKind = Literal[
    "trim", "cast", "dedupe_by", "map_enum", "quarantine_if",
    "scale_div", "tz_convert", "strip_prefix", "regex_currency",
]


def _reject_raw_sql(value: str, field_name: str) -> str:
    if _SQL_FRAGMENT_RE.search(value):
        raise ValueError(f"Raw SQL is forbidden inside ScenarioPack field {field_name!r}.")
    return value


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CleansingOpSpec(_Strict):
    """Closed-vocabulary deterministic cleansing rule (compiled in Python, zero SQL)."""

    op_id: str
    table_name: str
    op: CleansingOpKind
    column: str
    params: dict[str, Any] = Field(default_factory=dict)
    description_zh: str = ""

    @field_validator("table_name", "column", "op_id")
    @classmethod
    def _safe_ident(cls, value: str) -> str:
        return _reject_raw_sql(value, "identifier")

    @field_validator("params")
    @classmethod
    def _no_sql_in_params(cls, value: dict[str, Any]) -> dict[str, Any]:
        for k, v in value.items():
            _reject_raw_sql(str(k), "params.key")
            if isinstance(v, str):
                _reject_raw_sql(v, f"params.{k}")
        return value


class TableSafeFieldSpec(_Strict):
    key: str
    label_zh: str
    access_tier: AccessTier


class ScenarioTableSpec(_Strict):
    table_name: str
    bu_id: OperatingBuId
    access_tier: AccessTier
    post_silver_tier: AccessTier
    label_zh: str
    pii_columns: list[str] = Field(default_factory=list)
    aliases: list[str] = Field(default_factory=list)
    safe_fields: list[TableSafeFieldSpec] = Field(default_factory=list)


class JoinEdgeSpec(_Strict):
    left_table: str
    right_table: str
    label_zh: str


class DepartmentSpec(_Strict):
    dept_id: str
    slug: str
    name_zh: str
    owner_name: str
    dsh_bu_scope: BuId
    accent_color: str = "#14B8A6"
    description_zh: str = ""


class PersonaSpec(_Strict):
    persona_id: str
    display_name: str
    title_zh: str
    dept_id: str
    actor_bu: BuId
    actor_role: str
    scope_summary_zh: str = ""
    is_default: bool = False


class MetricSpec(_Strict):
    key: str
    label_zh: str
    dtype: str
    access_tier: AccessTier
    column_index: int = 0


class BaselineKbEntrySpec(_Strict):
    entry_id: str
    title_zh: str
    summary_zh: str
    source_tables: list[str]
    merged_at: str
    fields: list[KbSchemaField]


class BaselineKbAssetSpec(_Strict):
    asset_id: str
    asset_kind: KbAssetKind
    library_scope: KbLibraryScope
    access_tier: AccessTier
    owner_bu: BuId
    title_zh: str
    summary_zh: str
    content_md: str
    mime_type: str = "text/markdown"
    media_svg: str = ""
    bound_tables: list[str] = Field(default_factory=list)
    bound_fields: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    domain_zh: str = ""
    version: str = "v1.0.0"
    created_at: str


class DefaultDecisionSpec(_Strict):
    adjudication_id: str
    title_zh: str
    title_template_zh: str
    selected_scenario_id: str
    target_cut_pct: float = Field(gt=0.0, le=1.0)
    simulation_params: dict[str, Any] = Field(default_factory=dict)
    drift_metric_name: str
    drift_channel_id: str
    drift_threshold_pct: float = Field(gt=0.0, le=100.0)
    drift_freeze_budget_wan: float = Field(ge=0.0)


class ScenarioPack(_Strict):
    """Validated declarative scenario pack powering governance, KB, and UI dictionaries."""

    pack_id: str
    version: str = "1.0.0"
    enterprise_name: str
    default_kb_entity_name_zh: str
    default_seeded_canvas_tables: list[str] = Field(default_factory=list)
    departments: list[DepartmentSpec]
    personas: list[PersonaSpec]
    tables: list[ScenarioTableSpec]
    join_edges: list[JoinEdgeSpec] = Field(default_factory=list)
    cleansing_ops: list[CleansingOpSpec] = Field(default_factory=list)
    dimensions: dict[str, dict[str, str]] = Field(default_factory=dict)
    channel_sku_columns: list[MetricSpec] = Field(default_factory=list)
    rev_metrics: list[MetricSpec] = Field(default_factory=list)
    metric_aliases: dict[str, str] = Field(default_factory=dict)
    rev_default_keys: list[str] = Field(default_factory=list)
    baseline_kb_entries: list[BaselineKbEntrySpec] = Field(default_factory=list)
    default_kb_schema_fields: list[KbSchemaField] = Field(default_factory=list)
    baseline_kb_assets: list[BaselineKbAssetSpec] = Field(default_factory=list)
    starter_prompts: dict[str, list[str]] = Field(default_factory=dict)
    default_decision: DefaultDecisionSpec
    golden_assertions: dict[str, Any] = Field(default_factory=dict)

    def table_label_map(self) -> dict[str, str]:
        return {t.table_name: t.label_zh for t in self.tables}

    def table_safe_fields_map(self) -> dict[str, tuple[tuple[str, str, AccessTier], ...]]:
        return {t.table_name: tuple((f.key, f.label_zh, f.access_tier) for f in t.safe_fields) for t in self.tables}

    def canonical_table_policy(self) -> dict[str, tuple[OperatingBuId, AccessTier, tuple[str, ...]]]:
        out: dict[str, tuple[OperatingBuId, AccessTier, tuple[str, ...]]] = {}
        for t in self.tables:
            entry = (t.bu_id, t.access_tier, tuple(t.pii_columns))
            out[t.table_name] = entry
            for alias in t.aliases:
                out[alias] = entry
        return out

    def canonical_post_silver_tier(self) -> dict[str, AccessTier]:
        out: dict[str, AccessTier] = {}
        for t in self.tables:
            out[t.table_name] = t.post_silver_tier
            for alias in t.aliases:
                out[alias] = t.post_silver_tier
        return out


@lru_cache(maxsize=8)
def load_scenario_pack(pack_name: str = "qinglan") -> ScenarioPack:
    safe = re.sub(r"[^a-zA-Z0-9_-]", "", pack_name.strip())
    path = _PACKS_DIR / f"{safe}.json"
    if not path.is_file():
        raise FileNotFoundError(f"ScenarioPack not found: {pack_name!r}")
    return ScenarioPack.model_validate(json.loads(path.read_text(encoding="utf-8")))


def get_default_scenario_pack() -> ScenarioPack:
    return load_scenario_pack("qinglan")


def list_scenario_packs() -> list[str]:
    return sorted(p.stem for p in _PACKS_DIR.glob("*.json"))
