"""Exit-readiness scoring.

Each asset gets a portability score from 0 to 100 with the reasons behind it.
Assets roll up into nine layers, and layers into one weighted score. The rules
are a documented heuristic (see docs/scoring.md), not an industry standard:
they make an estate's dependence visible and comparable over time.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import model as m
from .lineage import effective_markings

LAYERS = (
    # key, label, weight
    ("data", "Data", 10),
    ("code", "Code", 10),
    ("meaning", "Meaning (ontology)", 15),
    ("actions", "Actions and business logic", 10),
    ("permissions", "Permissions and markings", 20),
    ("apps", "Apps", 10),
    ("ai", "AI logic and agents", 10),
    ("people", "People and know-how", 5),
    ("contract", "Contract", 10),
)
LAYER_LABELS = {key: label for key, label, _ in LAYERS}
BANDS = ((80, "Ready to leave"), (60, "Leavable with work"), (40, "Dependent"), (0, "Locked in"))
GAP_THRESHOLD = 50
BLOCKING_THRESHOLD = 25


@dataclass
class AssetScore:
    id: str
    name: str
    layer: str
    score: int
    reasons: list[str]
    gap: "Gap | None" = None


@dataclass
class Gap:
    asset_id: str
    asset_name: str
    layer: str
    severity: str  # "blocking" or "major"
    lost: str
    rebuild: str  # "S", "M" or "L"
    guidance: str


@dataclass
class LayerScore:
    key: str
    label: str
    weight: int
    score: int | None
    assets: list[AssetScore] = field(default_factory=list)


@dataclass
class Assessment:
    estate: m.Estate
    layers: list[LayerScore]
    overall: int
    band: str
    gaps: list[Gap]
    runway_days: int | None

    def to_dict(self) -> dict:
        e = self.estate
        return {
            "estate": {
                "name": e.name,
                "platform": e.platform,
                "assessed_on": e.assessed_on.isoformat(),
                "fictional": e.fictional,
            },
            "overall": self.overall,
            "band": self.band,
            "runway_days": self.runway_days,
            "contract": {
                "term_end": e.contract.term_end.isoformat() if e.contract.term_end else None,
                "retrieval_days": e.contract.retrieval_days,
                "exit_clause": e.contract.exit_clause,
                "exit_plan_tested": e.contract.exit_plan_tested,
            },
            "layers": [
                {
                    "key": layer.key,
                    "label": layer.label,
                    "weight": layer.weight,
                    "score": layer.score,
                    "assets": [
                        {"id": a.id, "name": a.name, "score": a.score, "reasons": a.reasons}
                        for a in layer.assets
                    ],
                }
                for layer in self.layers
            ],
            "gaps": [gap.__dict__ for gap in self.gaps],
        }


def band(score: int) -> str:
    for floor, label in BANDS:
        if score >= floor:
            return label
    raise AssertionError("unreachable: scores are never negative")


def clamp(value: float) -> int:
    return int(round(max(0.0, min(100.0, value))))


def assess(estate: m.Estate) -> Assessment:
    marks = effective_markings(estate)
    by_layer: dict[str, list[AssetScore]] = {key: [] for key, _, _ in LAYERS}

    for ds in estate.datasets:
        by_layer["data"].append(_dataset(ds))
    for tf in estate.transforms:
        by_layer["code"].append(_transform(tf))
    for ot in estate.object_types:
        by_layer["meaning"].append(_object_type(estate, ot))
    for lt in estate.link_types:
        by_layer["meaning"].append(_link_type(lt))
    for at in estate.action_types:
        by_layer["actions"].append(_action_type(at))
    for mk in estate.markings:
        by_layer["permissions"].append(_marking(estate, mk, marks))
    for g in estate.groups:
        by_layer["permissions"].append(_group(g))
    for app in estate.apps:
        by_layer["apps"].append(_app(app))
    for asset in estate.ai:
        by_layer["ai"].append(_ai(asset))
    by_layer["people"].append(_people(estate.people))
    by_layer["contract"].append(_contract(estate.contract))

    layers = []
    for key, label, weight in LAYERS:
        assets = sorted(by_layer[key], key=lambda a: a.id)
        score = clamp(sum(a.score for a in assets) / len(assets)) if assets else None
        layers.append(LayerScore(key, label, weight, score, assets))

    scored = [layer for layer in layers if layer.score is not None]
    total_weight = sum(layer.weight for layer in scored)
    overall = clamp(sum(layer.score * layer.weight for layer in scored) / total_weight)

    gaps = [a.gap for layer in layers for a in layer.assets if a.gap is not None]
    order = {"blocking": 0, "major": 1}
    gaps.sort(key=lambda g: (order[g.severity], g.layer, g.asset_id))

    runway = None
    if estate.contract.term_end is not None:
        runway = (estate.contract.term_end - estate.assessed_on).days

    return Assessment(estate, layers, overall, band(overall), gaps, runway)


def _finish(asset_id: str, name: str, layer: str, score: float, reasons: list[str], lost: str, rebuild: str, guidance: str) -> AssetScore:
    value = clamp(score)
    gap = None
    if value < GAP_THRESHOLD:
        severity = "blocking" if value < BLOCKING_THRESHOLD else "major"
        gap = Gap(asset_id, name, layer, severity, lost, rebuild, guidance)
    return AssetScore(asset_id, name, layer, value, reasons, gap)


def _dataset(ds: m.Dataset) -> AssetScore:
    reasons = []
    base = {"iceberg": 100, "parquet": 100, "delta": 95, "csv": 85, "proprietary": 35, "unknown": 20}[ds.format]
    reasons.append(f"stored as {ds.format}")
    factor = {"documented-api": 1.0, "manual": 0.7, "none": 0.2}[ds.export_path]
    reasons.append({"documented-api": "exportable through a documented API", "manual": "export needs manual steps", "none": "no export path recorded"}[ds.export_path])
    if ds.markings:
        reasons.append("dataset-level markings are not carried by file formats; Postern exports them as policies")
    lost = "the data itself" if ds.export_path == "none" else "an open-format copy of the data"
    return _finish(ds.id, ds.name, "data", base * factor, reasons, lost, "L" if ds.export_path == "none" else "M",
                   "Agree an export route with the vendor in writing and land a verified copy in storage you control.")


def _transform(tf: m.Transform) -> AssetScore:
    reasons = []
    score = {"python": 90, "java": 85, "sql": 90, "visual": 35, "unknown": 20}[tf.language]
    reasons.append("built in a visual pipeline builder" if tf.language == "visual" else f"written in {tf.language}")
    if tf.source_control == "platform-only":
        score *= 0.6
        reasons.append("source lives only inside the platform")
    else:
        reasons.append("source is in git")
    if tf.platform_specific_apis:
        score -= 20
        reasons.append("uses platform-specific APIs that need a compatibility shim")
    if tf.incremental:
        score -= 10
        reasons.append("incremental semantics must be re-implemented and re-tested")
    return _finish(tf.id, tf.name, "code", score, reasons, "pipeline logic",
                   "M" if tf.language != "unknown" else "L",
                   "Export or rewrite the logic as code in your own git, then prove equivalence with postern reconcile on real outputs.")


def _object_type(estate: m.Estate, ot: m.ObjectType) -> AssetScore:
    reasons = ["schema exported to LinkML, JSON Schema, OWL and SHACL, and SQL"]
    score = 100.0
    if not ot.description.strip():
        score -= 15
        reasons.append("no description: meaning lives only in people's heads")
    if ot.backing_dataset is None:
        score -= 25
        reasons.append("no backing dataset recorded, so the objects cannot be re-materialised")
    lossy = sorted({p.type for p in ot.properties if p.type in m.LOSSY_PROPERTY_TYPES})
    if lossy:
        score -= min(30, 10 * len(lossy))
        reasons.append(f"platform-specific property types lose fidelity: {', '.join(lossy)}")
    return _finish(ot.id, ot.name, "meaning", score, reasons, "the business meaning of the data", "M",
                   "Record a description and backing dataset, and decide the open representation for each lossy type.")


def _link_type(lt: m.LinkType) -> AssetScore:
    reasons = [f"{lt.cardinality} link exported as a foreign key, join table and object property"]
    score = 100.0
    if lt.cardinality == "many-to-many" and lt.join_dataset is None:
        score -= 30
        reasons.append("many-to-many link with no join dataset recorded: the pairs themselves may not be exportable")
    return _finish(lt.id, lt.name, "meaning", score, reasons, "relationships between objects", "S",
                   "Identify the dataset that stores the link pairs and add it as join_dataset.")


def _action_type(at: m.ActionType) -> AssetScore:
    reasons = ["exported as an OpenAPI operation with parameter schema and rules"]
    score = 50.0
    if at.logic_visible:
        score += 25
        reasons.append("its logic is documented, so handlers can be regenerated")
    else:
        reasons.append("its logic is not visible outside the platform")
    if at.side_effects:
        score -= min(30, 10 * len(at.side_effects))
        reasons.append(f"side effects must be re-implemented by hand: {', '.join(at.side_effects)}")
    else:
        score += 15
        reasons.append("no side effects")
    return _finish(at.id, at.name, "actions", score, reasons, "write-back logic and side effects",
                   "M" if at.logic_visible else "L",
                   "Document the rules and side effects with the people who use this action, then test a re-implementation against them.")


def _marking(estate: m.Estate, mk: m.Marking, marks: dict[str, frozenset[str]]) -> AssetScore:
    reasons = ["exported as a Cedar forbid policy plus an effective-markings table"]
    score = 75.0
    if mk.propagates:
        score -= 30
        reasons.append("propagates through lineage, so every derived dataset needs the label recomputed")
        inherited = sum(1 for asset_id, labels in marks.items() if mk.id in labels)
        reasons.append(f"applies to {inherited} asset(s) after propagation")
    cleared = [g for g in estate.groups if mk.id in g.clearances]
    if not cleared:
        score -= 15
        reasons.append("no group is cleared for it, so nobody can see marked data after export")
    return _finish(mk.id, mk.name, "permissions", score, reasons, "mandatory access control",
                   "M", "Have the system owner and accreditor sign off the exported policy against a test matrix of real users.")


def _group(g: m.Group) -> AssetScore:
    reasons = ["role grants exported as Cedar permit policies"]
    score = 85.0
    if g.row_level_rules:
        score -= 35
        reasons.append("uses row-level rules that are not recorded in the manifest and must be rebuilt")
    return _finish(g.id, g.name, "permissions", score, reasons, "row-level access rules", "M",
                   "Write the row-level rules down and express them as policy conditions or database row security.")


def _app(app: m.App) -> AssetScore:
    reasons = []
    if app.builder == "code" and app.source_exportable:
        score = 80.0
        reasons.append("written as code you can export")
    elif app.builder == "code":
        score = 45.0
        reasons.append("written as code, but the source cannot be exported")
    elif app.source_exportable:
        score = 40.0
        reasons.append("low-code app with an export, which still needs a compatible runtime")
    else:
        score = 10.0 if app.builder == "low-code" else 5.0
        reasons.append("built in a low-code builder with no export: it is a rebuild")
    if app.users:
        reasons.append(f"{app.users} users depend on it")
    return _finish(app.id, app.name, "apps", score, reasons, "the application users work in", "L",
                   "Write a functional specification from the app as it is used today, before you need to leave.")


def _ai(asset: m.AIAsset) -> AssetScore:
    reasons = []
    score = 20.0
    if asset.prompt_exportable:
        score += 35
        reasons.append("prompts and tool bindings can be exported")
    else:
        reasons.append("prompts and tool bindings are not readable outside the platform")
    if asset.evaluations:
        score += 20
        reasons.append("has evaluations, so a replacement can be tested")
    else:
        reasons.append("no evaluations: a replacement cannot be shown to behave the same")
    if asset.model_hosting in ("self-hosted", "open-weight"):
        score += 25
        reasons.append(f"model is {asset.model_hosting}")
    else:
        reasons.append("model is hosted by the vendor")
    return _finish(asset.id, asset.name, "ai", score, reasons, "AI behaviour", "M",
                   "Keep prompts and tool definitions in your own git and build an evaluation set before migrating.")


def _people(p: m.People) -> AssetScore:
    reasons = []
    if p.vendor_engineers == 0:
        share = 70.0
        reasons.append("no vendor engineers embedded")
    else:
        share = 70.0 * p.internal_engineers / (p.internal_engineers + p.vendor_engineers)
        reasons.append(f"{p.internal_engineers} internal and {p.vendor_engineers} vendor engineers")
    score = share + (30 if p.runbooks else 0)
    reasons.append("runbooks are written down" if p.runbooks else "no runbooks: operating knowledge sits with individuals")
    return _finish("_people", "People and know-how", "people", score, reasons, "operating knowledge", "M",
                   "Pair internal staff with vendor engineers and write runbooks for every critical workflow.")


def _contract(c: m.Contract) -> AssetScore:
    reasons = []
    days = c.retrieval_days
    if days is None:
        window = 0
        reasons.append("post-termination retrieval window not recorded")
    else:
        window = 30 if days >= 180 else 20 if days >= 90 else 10 if days >= 30 else 0
        reasons.append(f"{days}-day retrieval window after termination")
    score = window
    if c.exit_clause:
        score += 20
        reasons.append("contract has an exit clause")
    else:
        reasons.append("no exit clause")
    if c.exit_plan_tested:
        score += 25
        reasons.append("exit plan has been tested")
    else:
        reasons.append("exit plan has never been tested")
    score += {"stated": 10, "disputed": 3, "silent": 0}[c.data_ownership]
    reasons.append(f"data ownership: {c.data_ownership}")
    score += {"stated": 15, "disputed": 5, "silent": 0}[c.logic_ownership]
    reasons.append(f"ownership of logic and ontology: {c.logic_ownership}")
    return _finish("_contract", "Contract", "contract", score, reasons, "the right and the time to leave", "M",
                   "Negotiate a longer retrieval window, written export formats and a tested exit plan at the next renewal.")
