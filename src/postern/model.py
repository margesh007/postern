"""The Portable Estate Model: a platform-neutral description of a data and AI estate.

Every Postern feature works from this model. Adapters (today only the JSON
estate manifest) produce it; scoring and the exporters consume it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

# Property types Postern understands. The last five are common on ontology
# platforms but have no faithful equivalent in most open formats.
PROPERTY_TYPES = (
    "string",
    "integer",
    "double",
    "boolean",
    "date",
    "timestamp",
    "json",
    "geopoint",
    "geoshape",
    "media",
    "timeseries",
    "vector",
)
LOSSY_PROPERTY_TYPES = frozenset({"geopoint", "geoshape", "media", "timeseries", "vector"})

DATASET_FORMATS = ("iceberg", "parquet", "delta", "csv", "proprietary", "unknown")
EXPORT_PATHS = ("documented-api", "manual", "none")
TRANSFORM_LANGUAGES = ("python", "java", "sql", "visual", "unknown")
SOURCE_CONTROL = ("git", "platform-only")
CARDINALITIES = ("one-to-one", "one-to-many", "many-to-one", "many-to-many")
ACTION_KINDS = ("create", "modify", "delete")
RULE_KINDS = ("set", "require")
APP_BUILDERS = ("code", "low-code", "unknown")
AI_KINDS = ("agent", "logic", "model")
MODEL_HOSTING = ("vendor", "self-hosted", "open-weight")
OWNERSHIP = ("stated", "disputed", "silent")

# Which permission verbs apply to which kind of resource.
PERMISSION_VERBS = {
    "object_type": ("view", "edit"),
    "action_type": ("apply",),
    "dataset": ("read", "write"),
}


@dataclass(frozen=True)
class Column:
    name: str
    type: str


@dataclass(frozen=True)
class Dataset:
    id: str
    name: str
    format: str
    export_path: str
    rows: int | None = None
    size_gb: float | None = None
    markings: tuple[str, ...] = ()
    columns: tuple[Column, ...] = ()


@dataclass(frozen=True)
class Transform:
    id: str
    name: str
    language: str
    source_control: str
    platform_specific_apis: bool
    incremental: bool
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]


@dataclass(frozen=True)
class Property:
    name: str
    type: str
    required: bool = False
    description: str = ""


@dataclass(frozen=True)
class ObjectType:
    id: str
    name: str
    primary_key: str
    properties: tuple[Property, ...]
    description: str = ""
    backing_dataset: str | None = None
    markings: tuple[str, ...] = ()

    def property(self, name: str) -> Property | None:
        for prop in self.properties:
            if prop.name == name:
                return prop
        return None


@dataclass(frozen=True)
class LinkType:
    id: str
    name: str
    source: str
    target: str
    cardinality: str
    foreign_key: str | None = None
    join_dataset: str | None = None


@dataclass(frozen=True)
class Rule:
    kind: str
    field: str
    value: str


@dataclass(frozen=True)
class ActionType:
    id: str
    name: str
    object_type: str
    kind: str
    logic_visible: bool
    parameters: tuple[Property, ...] = ()
    rules: tuple[Rule, ...] = ()
    side_effects: tuple[str, ...] = ()
    description: str = ""


@dataclass(frozen=True)
class Marking:
    id: str
    name: str
    propagates: bool
    description: str = ""


@dataclass(frozen=True)
class Permission:
    resource: str
    verbs: tuple[str, ...]


@dataclass(frozen=True)
class Group:
    id: str
    name: str
    clearances: tuple[str, ...] = ()
    permissions: tuple[Permission, ...] = ()
    row_level_rules: bool = False


@dataclass(frozen=True)
class App:
    id: str
    name: str
    builder: str
    source_exportable: bool
    users: int = 0
    object_types: tuple[str, ...] = ()
    actions: tuple[str, ...] = ()


@dataclass(frozen=True)
class AIAsset:
    id: str
    name: str
    kind: str
    prompt_exportable: bool
    model_hosting: str
    evaluations: bool
    tools: tuple[str, ...] = ()


@dataclass(frozen=True)
class Contract:
    exit_clause: bool
    exit_plan_tested: bool
    data_ownership: str
    logic_ownership: str
    term_end: date | None = None
    retrieval_days: int | None = None


@dataclass(frozen=True)
class People:
    vendor_engineers: int
    internal_engineers: int
    runbooks: bool


@dataclass(frozen=True)
class Estate:
    name: str
    platform: str
    assessed_on: date
    contract: Contract
    people: People
    fictional: bool = False
    notes: str = ""
    datasets: tuple[Dataset, ...] = ()
    transforms: tuple[Transform, ...] = ()
    object_types: tuple[ObjectType, ...] = ()
    link_types: tuple[LinkType, ...] = ()
    action_types: tuple[ActionType, ...] = ()
    markings: tuple[Marking, ...] = ()
    groups: tuple[Group, ...] = ()
    apps: tuple[App, ...] = ()
    ai: tuple[AIAsset, ...] = ()
    _index: dict = field(default_factory=dict, compare=False, repr=False)

    def __post_init__(self) -> None:
        index = {}
        for section in (
            self.datasets,
            self.transforms,
            self.object_types,
            self.link_types,
            self.action_types,
            self.markings,
            self.groups,
            self.apps,
            self.ai,
        ):
            for item in section:
                index[item.id] = item
        object.__setattr__(self, "_index", index)

    def get(self, asset_id: str):
        return self._index.get(asset_id)

    def all_ids(self) -> list[str]:
        return sorted(self._index)

    def object_type(self, asset_id: str) -> ObjectType:
        item = self._index[asset_id]
        assert isinstance(item, ObjectType)
        return item
