import json
from pathlib import Path

import jsonschema
import pytest

from postern.errors import ManifestError
from postern.manifest import load_manifest, parse_manifest

from conftest import build


def problems(data) -> list[str]:
    with pytest.raises(ManifestError) as info:
        parse_manifest(data)
    return info.value.problems


def test_example_and_minimal_are_valid(example, minimal):
    e = build(example)
    assert e.fictional is True
    assert len(e.object_types) == 7
    t = build(minimal)
    assert t.get("ot.order").property("total").type == "double"


@pytest.mark.parametrize("value, kind", [(None, "null"), ([], "a list"), ("estate", "a string"), (3, "a number")])
def test_root_must_be_an_object(value, kind):
    assert problems(value) == [f"$: expected an object, got {kind}"]


def test_reports_every_structural_problem_at_once(minimal):
    minimal["manifest_version"] = "9"
    minimal["estate"]["assessed_on"] = "2026-02-30"
    minimal["datasets"][0]["format"] = "excel"
    minimal["people"]["vendor_engineers"] = -1
    minimal["contract"]["exit_clause"] = "yes"
    found = problems(minimal)
    assert len(found) == 5
    assert any("manifest_version" in p for p in found)
    assert any("real date" in p for p in found)
    assert any("must be one of" in p and "excel" in p for p in found)
    assert any("must not be negative" in p for p in found)
    assert any("expected true or false" in p for p in found)


def test_unknown_fields_are_rejected(minimal):
    minimal["datasets"][0]["expor_path"] = "none"
    assert problems(minimal) == ["$.datasets[0].expor_path: unknown field"]


def test_duplicate_ids_across_sections(minimal):
    minimal["groups"][0]["id"] = "ds.raw"
    assert any("duplicate id 'ds.raw', already used by a dataset" in p for p in problems(minimal))


@pytest.mark.parametrize("bad", ["", " spaced id", "-leading", "x" * 129, "naïve"])
def test_invalid_ids(minimal, bad):
    minimal["markings"][0]["id"] = bad
    assert any("$.markings[0].id" in p for p in problems(minimal))


@pytest.mark.parametrize(
    "mutate, expected",
    [
        (lambda d: d["transforms"][0]["inputs"].append("ds.nope"), "refers to unknown dataset 'ds.nope'"),
        (lambda d: d["transforms"][0].update(inputs=["ot.order"]), "'ot.order' is not a dataset"),
        (lambda d: d["object_types"][0].update(backing_dataset="ds.missing"), "unknown dataset 'ds.missing'"),
        (lambda d: d["link_types"][0].update(to="ot.ghost"), "unknown object type 'ot.ghost'"),
        (lambda d: d["action_types"][0]["rules"][0].update(field="colour"), "'colour' is not a property of 'ot.order'"),
        (lambda d: d["groups"][0].update(clearances=["mk.none"]), "unknown marking 'mk.none'"),
        (lambda d: d["groups"][0]["permissions"][0].update(verbs=["apply"]), "'apply' does not apply to a object type"),
        (lambda d: d["groups"][1]["permissions"][1].update(verbs=["view"]), "'view' does not apply to a dataset"),
    ],
)
def test_dangling_and_mistyped_references(minimal, mutate, expected):
    mutate(minimal)
    found = problems(minimal)
    assert any(expected in p for p in found), found


def test_primary_key_must_be_a_property(minimal):
    minimal["object_types"][0]["primary_key"] = "id"
    assert any("'id' is not one of this object type's properties" in p for p in problems(minimal))


def test_foreign_key_rules(minimal):
    link = minimal["link_types"][0]
    link["foreign_key"] = "missing"
    assert any("'missing' is not a property of 'ot.order'" in p for p in problems(minimal))
    link["foreign_key"] = "order_id"  # an integer pointing at a string primary key
    assert any("does not match the primary key" in p for p in problems(minimal))
    del link["foreign_key"]
    assert any("required for a one-to-many link" in p for p in problems(minimal))


def test_many_to_many_takes_a_join_dataset_not_a_foreign_key(minimal):
    minimal["link_types"][0].update(cardinality="many-to-many")
    assert any("has no foreign key" in p for p in problems(minimal))
    del minimal["link_types"][0]["foreign_key"]
    minimal["link_types"][0]["join_dataset"] = "ds.raw"
    build(minimal)


def test_transform_needs_outputs(minimal):
    minimal["transforms"][0]["outputs"] = []
    assert any("at least one dataset" in p for p in problems(minimal))


def test_empty_sections_and_optional_fields(minimal):
    for key in ("markings", "datasets", "transforms", "object_types", "link_types", "action_types", "groups", "apps", "ai"):
        minimal.pop(key)
    minimal["contract"].pop("term_end")
    minimal["contract"].pop("retrieval_days")
    e = build(minimal)
    assert e.object_types == () and e.contract.term_end is None


def test_unicode_names_are_kept(minimal):
    minimal["object_types"][0]["name"] = "Клиент"
    minimal["estate"]["name"] = "Ünïcode 估值"
    e = build(minimal)
    assert e.get("ot.customer").name == "Клиент"


def test_booleans_are_not_numbers(minimal):
    minimal["people"]["internal_engineers"] = True
    assert any("expected a whole number, got a boolean" in p for p in problems(minimal))


def test_load_manifest_errors(tmp_path):
    with pytest.raises(ManifestError, match="file not found"):
        load_manifest(tmp_path / "missing.json")
    bad = tmp_path / "bad.json"
    bad.write_text('{"manifest_version": "0.1",', encoding="utf-8")
    with pytest.raises(ManifestError, match="invalid JSON at line 1"):
        load_manifest(bad)
    latin = tmp_path / "latin.json"
    latin.write_bytes(b'{"a": "caf\xe9"}')
    with pytest.raises(ManifestError, match="not UTF-8"):
        load_manifest(latin)


def test_byte_order_mark_is_accepted(tmp_path, minimal):
    path = tmp_path / "bom.json"
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps(minimal).encode("utf-8"))
    assert load_manifest(path).name == "Tiny estate"


def test_manifest_json_schema_accepts_the_example(example, minimal):
    schema = json.loads((Path(__file__).parents[1] / "schema" / "estate-manifest.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.validate(example, schema)
    jsonschema.validate(minimal, schema)
    minimal["datasets"][0]["expor_path"] = "none"
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(minimal, schema)


def test_minimal_manifest_in_the_docs_is_valid():
    text = (Path(__file__).parents[1] / "docs" / "manifest.md").read_text(encoding="utf-8")
    block = text.split("## A minimal manifest", 1)[1].split("```json", 1)[1].split("```", 1)[0]
    estate = parse_manifest(json.loads(block))
    assert estate.name == "My estate"


@pytest.mark.parametrize(
    "path, value",
    [
        (("markings", 0, "name"), "Secret\rpermit (principal, action, resource);//"),
        (("estate", "name"), "Tiny\nDROP TABLE customer;"),
        (("object_types", 0, "name"), "Customer\u2028x"),
        (("action_types", 0, "side_effects"), ["email\nsomeone"]),
        (("datasets", 0, "name"), "Raw\x00"),
    ],
)
def test_control_characters_are_rejected_in_names(minimal, path, value):
    target = minimal
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    assert any("control character" in p for p in problems(minimal))


def test_descriptions_may_span_lines_but_not_hold_other_controls(minimal):
    minimal["object_types"][0]["description"] = "Line one.\nLine two.\tTabbed."
    build(minimal)
    minimal["object_types"][0]["description"] = "bad\x07bell"
    assert any("control character" in p for p in problems(minimal))


def test_lone_surrogates_are_rejected_anywhere(minimal):
    minimal["estate"]["notes"] = "\ud800"
    assert any("unpaired surrogate" in p for p in problems(minimal))


def test_ids_with_trailing_newline_are_rejected(minimal):
    minimal["markings"][0]["id"] = "mk.secret\n"
    assert any("$.markings[0].id" in p for p in problems(minimal))


def test_json_schema_also_rejects_control_characters_in_names(minimal):
    schema = json.loads((Path(__file__).parents[1] / "schema" / "estate-manifest.schema.json").read_text(encoding="utf-8"))
    minimal["estate"]["name"] = "Tiny\nDROP TABLE customer;"
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(minimal, schema)
