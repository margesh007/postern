"""Load and validate an estate manifest (JSON) into the Portable Estate Model.

The manifest is a trust boundary: it is written by people and other tools, so
every field is checked and every problem is reported at once, with its path.
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from . import model as m
from .errors import ManifestError

MANIFEST_VERSION = "0.1"
ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
# Names end up inside comments and literals in SQL, Cedar, Turtle and YAML, so a
# line break or other control character in a name could change what an export
# means. Multi-line text (descriptions, notes) may contain newlines and tabs only.
LINE_SEPARATORS = (0x2028, 0x2029)


def control_character(text: str, multiline: bool = False) -> str | None:
    """Return the first control character in text, or None."""
    for ch in text:
        code = ord(ch)
        if multiline and ch in "\n\t":
            continue
        if code < 0x20 or 0x7F <= code <= 0x9F or code in LINE_SEPARATORS:
            return ch
    return None

SECTIONS = (
    "markings",
    "datasets",
    "transforms",
    "object_types",
    "link_types",
    "action_types",
    "groups",
    "apps",
    "ai",
)
TOP_LEVEL = {"manifest_version", "estate", "contract", "people", *SECTIONS}


def load_manifest(path: str | Path) -> m.Estate:
    """Read a manifest file and return the validated estate."""
    path = Path(path)
    data = read_json(path)
    return parse_manifest(data, source=str(path))


def read_json(path: Path):
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise ManifestError(["file not found"], source=str(path)) from None
    except UnicodeDecodeError as exc:
        raise ManifestError([f"not UTF-8 text ({exc.reason} at byte {exc.start})"], source=str(path)) from None
    except OSError as exc:
        raise ManifestError([f"cannot read file: {exc.strerror}"], source=str(path)) from None
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ManifestError([f"invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}"], source=str(path)) from None


def canonical_json(data) -> str:
    """Stable JSON text used inside bundles, so the same input always hashes the same."""
    return json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def parse_manifest(data, source: str = "manifest") -> m.Estate:
    """Validate a decoded manifest and build the estate, or raise ManifestError."""
    v = _Validator()
    v.surrogates(data, "$")
    if v.problems:
        raise ManifestError(v.problems, source=source)
    estate = v.estate(data)
    if v.problems:
        raise ManifestError(v.problems, source=source)
    assert estate is not None
    return estate


class _Validator:
    def __init__(self) -> None:
        self.problems: list[str] = []
        self.ids: dict[str, str] = {}

    # -- primitive checks ---------------------------------------------------

    def fail(self, path: str, message: str) -> None:
        self.problems.append(f"{path}: {message}")

    def surrogates(self, value, path: str) -> None:
        """Reject unpaired UTF-16 surrogates anywhere: they cannot be written as UTF-8."""
        if isinstance(value, str):
            if any(0xD800 <= ord(c) <= 0xDFFF for c in value):
                self.fail(path, "contains an unpaired surrogate character, which is not valid text")
        elif isinstance(value, dict):
            for key, item in value.items():
                self.surrogates(key, f"{path} (key)")
                self.surrogates(item, f"{path}.{key}")
        elif isinstance(value, list):
            for i, item in enumerate(value):
                self.surrogates(item, f"{path}[{i}]")

    def text_ok(self, value: str, path: str, multiline: bool = False) -> bool:
        found = control_character(value, multiline)
        if found is None:
            return True
        rule = "only line breaks and tabs are allowed here" if multiline else "names must be a single line of text"
        self.fail(path, f"contains a control character (U+{ord(found):04X}); {rule}")
        return False

    def obj(self, value, path: str, allowed: set[str]) -> dict | None:
        if not isinstance(value, dict):
            self.fail(path, f"expected an object, got {_kind(value)}")
            return None
        for key in sorted(set(value) - allowed):
            self.fail(f"{path}.{key}", "unknown field")
        return value

    def string(self, d: dict, key: str, path: str, required: bool = True, default: str = "", multiline: bool = False) -> str:
        if key not in d or d[key] is None:
            if required:
                self.fail(f"{path}.{key}", "required")
            return default
        value = d[key]
        if not isinstance(value, str):
            self.fail(f"{path}.{key}", f"expected a string, got {_kind(value)}")
            return default
        if required and not value.strip():
            self.fail(f"{path}.{key}", "must not be empty")
        if not self.text_ok(value, f"{path}.{key}", multiline):
            return default
        return value

    def boolean(self, d: dict, key: str, path: str, required: bool = True, default: bool = False) -> bool:
        if key not in d:
            if required:
                self.fail(f"{path}.{key}", "required")
            return default
        value = d[key]
        if not isinstance(value, bool):
            self.fail(f"{path}.{key}", f"expected true or false, got {_kind(value)}")
            return default
        return value

    def integer(self, d: dict, key: str, path: str, required: bool = True) -> int | None:
        if key not in d or d[key] is None:
            if required:
                self.fail(f"{path}.{key}", "required")
            return None
        value = d[key]
        if isinstance(value, bool) or not isinstance(value, int):
            self.fail(f"{path}.{key}", f"expected a whole number, got {_kind(value)}")
            return None
        if value < 0:
            self.fail(f"{path}.{key}", f"must not be negative, got {value}")
            return None
        return value

    def number(self, d: dict, key: str, path: str) -> float | None:
        if key not in d or d[key] is None:
            return None
        value = d[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            self.fail(f"{path}.{key}", f"expected a number, got {_kind(value)}")
            return None
        if value < 0 or value != value or value in (float("inf"), float("-inf")):
            self.fail(f"{path}.{key}", f"must be a finite number of zero or more, got {value}")
            return None
        return float(value)

    def choice(self, d: dict, key: str, path: str, options: tuple[str, ...]) -> str:
        value = self.string(d, key, path)
        if value and value not in options:
            self.fail(f"{path}.{key}", f"must be one of {', '.join(options)}; got {value!r}")
        return value

    def day(self, d: dict, key: str, path: str, required: bool) -> date | None:
        text = self.string(d, key, path, required=required)
        if not text:
            return None
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            try:
                return date.fromisoformat(text)
            except ValueError:
                pass
        self.fail(f"{path}.{key}", f"expected a real date as YYYY-MM-DD, got {text!r}")
        return None

    def strings(self, d: dict, key: str, path: str) -> tuple[str, ...]:
        if key not in d or d[key] is None:
            return ()
        value = d[key]
        if not isinstance(value, list):
            self.fail(f"{path}.{key}", f"expected a list, got {_kind(value)}")
            return ()
        out = []
        for i, item in enumerate(value):
            if not isinstance(item, str) or not item.strip():
                self.fail(f"{path}.{key}[{i}]", f"expected a non-empty string, got {_kind(item)}")
                continue
            if not self.text_ok(item, f"{path}.{key}[{i}]"):
                continue
            if item in out:
                self.fail(f"{path}.{key}[{i}]", f"duplicate entry {item!r}")
                continue
            out.append(item)
        return tuple(out)

    def items(self, d: dict, key: str, path: str) -> list[tuple[str, object]]:
        value = d.get(key)
        if value is None:
            return []
        if not isinstance(value, list):
            self.fail(f"{path}.{key}", f"expected a list, got {_kind(value)}")
            return []
        return [(f"{path}.{key}[{i}]", item) for i, item in enumerate(value)]

    def ident(self, d: dict, path: str, kind: str) -> str:
        value = self.string(d, "id", path)
        if not value:
            return value
        if not ID_PATTERN.fullmatch(value):
            self.fail(f"{path}.id", f"{value!r} is not a valid id (letters, digits and . _ : - only, starting with a letter or digit)")
        elif value in self.ids:
            self.fail(f"{path}.id", f"duplicate id {value!r}, already used by a {self.ids[value]}")
        else:
            self.ids[value] = kind
        return value

    # -- sections -------------------------------------------------------------

    def estate(self, data) -> m.Estate | None:
        root = self.obj(data, "$", TOP_LEVEL)
        if root is None:
            return None
        version = root.get("manifest_version")
        if version != MANIFEST_VERSION:
            self.fail("$.manifest_version", f"expected {MANIFEST_VERSION!r}, got {version!r}")

        info = self.obj(root.get("estate"), "$.estate", {"name", "platform", "assessed_on", "fictional", "notes"}) or {}
        name = self.string(info, "name", "$.estate")
        platform = self.string(info, "platform", "$.estate")
        assessed_on = self.day(info, "assessed_on", "$.estate", required=True)
        fictional = self.boolean(info, "fictional", "$.estate", required=False)
        notes = self.string(info, "notes", "$.estate", required=False, multiline=True)

        contract = self.contract(root.get("contract"))
        people = self.people(root.get("people"))

        markings = [self.marking(p, x) for p, x in self.items(root, "markings", "$")]
        datasets = [self.dataset(p, x) for p, x in self.items(root, "datasets", "$")]
        transforms = [self.transform(p, x) for p, x in self.items(root, "transforms", "$")]
        object_types = [self.object_type(p, x) for p, x in self.items(root, "object_types", "$")]
        link_types = [self.link_type(p, x) for p, x in self.items(root, "link_types", "$")]
        action_types = [self.action_type(p, x) for p, x in self.items(root, "action_types", "$")]
        groups = [self.group(p, x) for p, x in self.items(root, "groups", "$")]
        apps = [self.app(p, x) for p, x in self.items(root, "apps", "$")]
        ai = [self.ai_asset(p, x) for p, x in self.items(root, "ai", "$")]

        if self.problems:
            return None
        estate = m.Estate(
            name=name,
            platform=platform,
            assessed_on=assessed_on,
            contract=contract,
            people=people,
            fictional=fictional,
            notes=notes,
            datasets=tuple(datasets),
            transforms=tuple(transforms),
            object_types=tuple(object_types),
            link_types=tuple(link_types),
            action_types=tuple(action_types),
            markings=tuple(markings),
            groups=tuple(groups),
            apps=tuple(apps),
            ai=tuple(ai),
        )
        self.references(estate)
        return estate

    def contract(self, value) -> m.Contract | None:
        path = "$.contract"
        d = self.obj(value, path, {"term_end", "retrieval_days", "exit_clause", "exit_plan_tested", "data_ownership", "logic_ownership"})
        if d is None:
            return None
        return m.Contract(
            term_end=self.day(d, "term_end", path, required=False),
            retrieval_days=self.integer(d, "retrieval_days", path, required=False),
            exit_clause=self.boolean(d, "exit_clause", path),
            exit_plan_tested=self.boolean(d, "exit_plan_tested", path),
            data_ownership=self.choice(d, "data_ownership", path, m.OWNERSHIP),
            logic_ownership=self.choice(d, "logic_ownership", path, m.OWNERSHIP),
        )

    def people(self, value) -> m.People | None:
        path = "$.people"
        d = self.obj(value, path, {"vendor_engineers", "internal_engineers", "runbooks"})
        if d is None:
            return None
        return m.People(
            vendor_engineers=self.integer(d, "vendor_engineers", path) or 0,
            internal_engineers=self.integer(d, "internal_engineers", path) or 0,
            runbooks=self.boolean(d, "runbooks", path),
        )

    def marking(self, path: str, value) -> m.Marking | None:
        d = self.obj(value, path, {"id", "name", "propagates", "description"})
        if d is None:
            return None
        return m.Marking(
            id=self.ident(d, path, "marking"),
            name=self.string(d, "name", path),
            propagates=self.boolean(d, "propagates", path),
            description=self.string(d, "description", path, required=False, multiline=True),
        )

    def dataset(self, path: str, value) -> m.Dataset | None:
        d = self.obj(value, path, {"id", "name", "format", "export_path", "rows", "size_gb", "markings", "columns"})
        if d is None:
            return None
        columns = []
        names = set()
        for cpath, col in self.items(d, "columns", path):
            c = self.obj(col, cpath, {"name", "type"})
            if c is None:
                continue
            cname = self.string(c, "name", cpath)
            ctype = self.choice(c, "type", cpath, m.PROPERTY_TYPES)
            if cname in names:
                self.fail(f"{cpath}.name", f"duplicate column {cname!r}")
            names.add(cname)
            columns.append(m.Column(cname, ctype))
        return m.Dataset(
            id=self.ident(d, path, "dataset"),
            name=self.string(d, "name", path),
            format=self.choice(d, "format", path, m.DATASET_FORMATS),
            export_path=self.choice(d, "export_path", path, m.EXPORT_PATHS),
            rows=self.integer(d, "rows", path, required=False),
            size_gb=self.number(d, "size_gb", path),
            markings=self.strings(d, "markings", path),
            columns=tuple(columns),
        )

    def transform(self, path: str, value) -> m.Transform | None:
        d = self.obj(value, path, {"id", "name", "language", "source_control", "platform_specific_apis", "incremental", "inputs", "outputs"})
        if d is None:
            return None
        outputs = self.strings(d, "outputs", path)
        if "outputs" not in d:
            self.fail(f"{path}.outputs", "required")
        elif d["outputs"] == []:
            self.fail(f"{path}.outputs", "a transform must produce at least one dataset")
        return m.Transform(
            id=self.ident(d, path, "transform"),
            name=self.string(d, "name", path),
            language=self.choice(d, "language", path, m.TRANSFORM_LANGUAGES),
            source_control=self.choice(d, "source_control", path, m.SOURCE_CONTROL),
            platform_specific_apis=self.boolean(d, "platform_specific_apis", path),
            incremental=self.boolean(d, "incremental", path),
            inputs=self.strings(d, "inputs", path),
            outputs=outputs,
        )

    def properties(self, d: dict, key: str, path: str, required_key: bool) -> tuple[m.Property, ...]:
        if required_key and key not in d:
            self.fail(f"{path}.{key}", "required")
        out = []
        names = set()
        for ppath, raw in self.items(d, key, path):
            p = self.obj(raw, ppath, {"name", "type", "required", "description"})
            if p is None:
                continue
            pname = self.string(p, "name", ppath)
            if pname in names:
                self.fail(f"{ppath}.name", f"duplicate property {pname!r}")
            names.add(pname)
            out.append(
                m.Property(
                    name=pname,
                    type=self.choice(p, "type", ppath, m.PROPERTY_TYPES),
                    required=self.boolean(p, "required", ppath, required=False),
                    description=self.string(p, "description", ppath, required=False, multiline=True),
                )
            )
        return tuple(out)

    def object_type(self, path: str, value) -> m.ObjectType | None:
        d = self.obj(value, path, {"id", "name", "description", "backing_dataset", "primary_key", "properties", "markings"})
        if d is None:
            return None
        props = self.properties(d, "properties", path, required_key=True)
        if "properties" in d and isinstance(d["properties"], list) and not d["properties"]:
            self.fail(f"{path}.properties", "an object type needs at least one property")
        pk = self.string(d, "primary_key", path)
        if pk and props and pk not in {p.name for p in props}:
            self.fail(f"{path}.primary_key", f"{pk!r} is not one of this object type's properties")
        backing = self.string(d, "backing_dataset", path, required=False) or None
        return m.ObjectType(
            id=self.ident(d, path, "object type"),
            name=self.string(d, "name", path),
            description=self.string(d, "description", path, required=False, multiline=True),
            backing_dataset=backing,
            primary_key=pk,
            properties=props,
            markings=self.strings(d, "markings", path),
        )

    def link_type(self, path: str, value) -> m.LinkType | None:
        d = self.obj(value, path, {"id", "name", "from", "to", "cardinality", "foreign_key", "join_dataset"})
        if d is None:
            return None
        return m.LinkType(
            id=self.ident(d, path, "link type"),
            name=self.string(d, "name", path),
            source=self.string(d, "from", path),
            target=self.string(d, "to", path),
            cardinality=self.choice(d, "cardinality", path, m.CARDINALITIES),
            foreign_key=self.string(d, "foreign_key", path, required=False) or None,
            join_dataset=self.string(d, "join_dataset", path, required=False) or None,
        )

    def action_type(self, path: str, value) -> m.ActionType | None:
        d = self.obj(value, path, {"id", "name", "object_type", "kind", "logic_visible", "description", "parameters", "rules", "side_effects"})
        if d is None:
            return None
        rules = []
        for rpath, raw in self.items(d, "rules", path):
            r = self.obj(raw, rpath, {"kind", "field", "value"})
            if r is None:
                continue
            rules.append(
                m.Rule(
                    kind=self.choice(r, "kind", rpath, m.RULE_KINDS),
                    field=self.string(r, "field", rpath),
                    value=self.string(r, "value", rpath),
                )
            )
        return m.ActionType(
            id=self.ident(d, path, "action type"),
            name=self.string(d, "name", path),
            object_type=self.string(d, "object_type", path),
            kind=self.choice(d, "kind", path, m.ACTION_KINDS),
            logic_visible=self.boolean(d, "logic_visible", path),
            description=self.string(d, "description", path, required=False, multiline=True),
            parameters=self.properties(d, "parameters", path, required_key=False),
            rules=tuple(rules),
            side_effects=self.strings(d, "side_effects", path),
        )

    def group(self, path: str, value) -> m.Group | None:
        d = self.obj(value, path, {"id", "name", "clearances", "permissions", "row_level_rules"})
        if d is None:
            return None
        permissions = []
        for ppath, raw in self.items(d, "permissions", path):
            p = self.obj(raw, ppath, {"resource", "verbs"})
            if p is None:
                continue
            verbs = self.strings(p, "verbs", ppath)
            if not verbs:
                self.fail(f"{ppath}.verbs", "list at least one verb")
            permissions.append(m.Permission(resource=self.string(p, "resource", ppath), verbs=verbs))
        return m.Group(
            id=self.ident(d, path, "group"),
            name=self.string(d, "name", path),
            clearances=self.strings(d, "clearances", path),
            permissions=tuple(permissions),
            row_level_rules=self.boolean(d, "row_level_rules", path, required=False),
        )

    def app(self, path: str, value) -> m.App | None:
        d = self.obj(value, path, {"id", "name", "builder", "source_exportable", "users", "object_types", "actions"})
        if d is None:
            return None
        return m.App(
            id=self.ident(d, path, "app"),
            name=self.string(d, "name", path),
            builder=self.choice(d, "builder", path, m.APP_BUILDERS),
            source_exportable=self.boolean(d, "source_exportable", path),
            users=self.integer(d, "users", path, required=False) or 0,
            object_types=self.strings(d, "object_types", path),
            actions=self.strings(d, "actions", path),
        )

    def ai_asset(self, path: str, value) -> m.AIAsset | None:
        d = self.obj(value, path, {"id", "name", "kind", "prompt_exportable", "model_hosting", "evaluations", "tools"})
        if d is None:
            return None
        return m.AIAsset(
            id=self.ident(d, path, "AI asset"),
            name=self.string(d, "name", path),
            kind=self.choice(d, "kind", path, m.AI_KINDS),
            prompt_exportable=self.boolean(d, "prompt_exportable", path),
            model_hosting=self.choice(d, "model_hosting", path, m.MODEL_HOSTING),
            evaluations=self.boolean(d, "evaluations", path),
            tools=self.strings(d, "tools", path),
        )

    # -- cross-references -------------------------------------------------------

    def references(self, e: m.Estate) -> None:
        def ref(path: str, target: str, kinds: tuple[type, ...], label: str) -> object | None:
            item = e.get(target)
            if item is None:
                self.fail(path, f"refers to unknown {label} {target!r}")
                return None
            if not isinstance(item, kinds):
                self.fail(path, f"{target!r} is not a {label}")
                return None
            return item

        for i, ds in enumerate(e.datasets):
            for j, mk in enumerate(ds.markings):
                ref(f"$.datasets[{i}].markings[{j}]", mk, (m.Marking,), "marking")
        for i, tf in enumerate(e.transforms):
            for key, ids in (("inputs", tf.inputs), ("outputs", tf.outputs)):
                for j, ds in enumerate(ids):
                    ref(f"$.transforms[{i}].{key}[{j}]", ds, (m.Dataset,), "dataset")
        for i, ot in enumerate(e.object_types):
            if ot.backing_dataset:
                ref(f"$.object_types[{i}].backing_dataset", ot.backing_dataset, (m.Dataset,), "dataset")
            for j, mk in enumerate(ot.markings):
                ref(f"$.object_types[{i}].markings[{j}]", mk, (m.Marking,), "marking")
        for i, lt in enumerate(e.link_types):
            self.link_references(e, i, lt, ref)
        for i, at in enumerate(e.action_types):
            ot = ref(f"$.action_types[{i}].object_type", at.object_type, (m.ObjectType,), "object type")
            if isinstance(ot, m.ObjectType):
                for j, rule in enumerate(at.rules):
                    if rule.field and ot.property(rule.field) is None:
                        self.fail(f"$.action_types[{i}].rules[{j}].field", f"{rule.field!r} is not a property of {ot.id!r}")
        for i, g in enumerate(e.groups):
            for j, mk in enumerate(g.clearances):
                ref(f"$.groups[{i}].clearances[{j}]", mk, (m.Marking,), "marking")
            for j, perm in enumerate(g.permissions):
                path = f"$.groups[{i}].permissions[{j}]"
                target = ref(f"{path}.resource", perm.resource, (m.ObjectType, m.ActionType, m.Dataset), "object type, action type or dataset")
                if target is None:
                    continue
                kind = {m.ObjectType: "object_type", m.ActionType: "action_type", m.Dataset: "dataset"}[type(target)]
                allowed = m.PERMISSION_VERBS[kind]
                for verb in perm.verbs:
                    if verb not in allowed:
                        self.fail(f"{path}.verbs", f"{verb!r} does not apply to a {kind.replace('_', ' ')}; use {', '.join(allowed)}")
        for i, app in enumerate(e.apps):
            for j, ot in enumerate(app.object_types):
                ref(f"$.apps[{i}].object_types[{j}]", ot, (m.ObjectType,), "object type")
            for j, at in enumerate(app.actions):
                ref(f"$.apps[{i}].actions[{j}]", at, (m.ActionType,), "action type")
        for i, asset in enumerate(e.ai):
            for j, tool in enumerate(asset.tools):
                ref(f"$.ai[{i}].tools[{j}]", tool, (m.ActionType, m.ObjectType), "action type or object type")

    def link_references(self, e: m.Estate, i: int, lt: m.LinkType, ref) -> None:
        path = f"$.link_types[{i}]"
        src = ref(f"{path}.from", lt.source, (m.ObjectType,), "object type")
        dst = ref(f"{path}.to", lt.target, (m.ObjectType,), "object type")
        if lt.join_dataset:
            ref(f"{path}.join_dataset", lt.join_dataset, (m.Dataset,), "dataset")
        if not (isinstance(src, m.ObjectType) and isinstance(dst, m.ObjectType)):
            return
        if lt.cardinality == "many-to-many":
            if lt.foreign_key:
                self.fail(f"{path}.foreign_key", "a many-to-many link has no foreign key; describe the join with join_dataset")
            return
        if lt.join_dataset:
            self.fail(f"{path}.join_dataset", f"only many-to-many links use a join dataset, not {lt.cardinality}")
        # The foreign key lives on the "many" side, or on the source of a one-to-one.
        holder, referenced = (dst, src) if lt.cardinality == "one-to-many" else (src, dst)
        if not lt.foreign_key:
            self.fail(f"{path}.foreign_key", f"required for a {lt.cardinality} link (a property of {holder.id!r})")
            return
        fk = holder.property(lt.foreign_key)
        if fk is None:
            self.fail(f"{path}.foreign_key", f"{lt.foreign_key!r} is not a property of {holder.id!r}")
            return
        pk = referenced.property(referenced.primary_key)
        if pk is not None and fk.type != pk.type:
            self.fail(
                f"{path}.foreign_key",
                f"type {fk.type!r} does not match the primary key {referenced.primary_key!r} of {referenced.id!r}, which is {pk.type!r}",
            )


def _kind(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "a boolean"
    if isinstance(value, (int, float)):
        return "a number"
    if isinstance(value, str):
        return "a string"
    if isinstance(value, list):
        return "a list"
    if isinstance(value, dict):
        return "an object"
    return type(value).__name__
