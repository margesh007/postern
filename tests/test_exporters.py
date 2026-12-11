import csv
import io
import json
import re
import sqlite3
from pathlib import Path

import cedarpy
import jsonschema
import pytest
import rdflib
import yaml
from referencing import Registry, Resource

from postern.exporters import export_all
from postern.exporters.text import dump_yaml
from postern.names import Names, sql_limit

from conftest import build

FIXTURES = Path(__file__).parent / "fixtures"
RDF = rdflib.RDF
OWL = rdflib.OWL
SH = rdflib.Namespace("http://www.w3.org/ns/shacl#")


@pytest.fixture(params=["example", "minimal"])
def estate(request, example, minimal):
    return build(example if request.param == "example" else minimal)


def create_tables(sql: str) -> sqlite3.Connection:
    db = sqlite3.connect(":memory:")
    for chunk in sql.split(";"):
        body = "\n".join(l for l in chunk.splitlines() if not l.strip().startswith("--")).strip()
        if body.startswith("CREATE TABLE"):
            db.execute(body)
    return db


def test_every_export_is_produced_and_stable(estate):
    first, second = export_all(estate), export_all(estate)
    assert first == second
    assert all(text.endswith("\n") or text == "" for text in first.values())


def test_linkml_is_valid_yaml_with_every_class(estate):
    schema = yaml.safe_load(export_all(estate)["meaning/schema.linkml.yaml"])
    names = Names(estate)
    assert set(schema["classes"]) == {names.cls(ot.id) for ot in estate.object_types}
    for ot in estate.object_types:
        attrs = schema["classes"][names.cls(ot.id)]["attributes"]
        pk = attrs[names.slot(ot.id, ot.primary_key)]
        assert pk["identifier"] is True and pk["required"] is True
    assert schema["imports"] == ["linkml:types"]


def test_json_schema_is_valid_and_validates_an_instance(minimal):
    e = build(minimal)
    doc = json.loads(export_all(e)["meaning/schema.json"])
    jsonschema.Draft202012Validator.check_schema(doc)
    order = {"$ref": f"{doc['$id']}#/$defs/Order"}
    registry = Registry().with_resource(doc["$id"], Resource.from_contents(doc))
    validator = jsonschema.Draft202012Validator(order, registry=registry)
    assert not list(validator.iter_errors({"order_id": 7, "customer_id": "c1", "total": 9.5}))
    errors = list(validator.iter_errors({"order_id": "seven", "customer_id": "c1"}))
    assert errors, "a string order_id must be rejected"


def test_owl_and_shacl_parse_as_turtle(estate):
    files = export_all(estate)
    owl = rdflib.Graph().parse(data=files["meaning/ontology.ttl"], format="turtle")
    classes = set(owl.subjects(RDF.type, OWL.Class))
    assert len(classes) == len(estate.object_types)
    props = len(set(owl.subjects(RDF.type, OWL.DatatypeProperty)))
    assert props == sum(len(ot.properties) for ot in estate.object_types)
    assert len(set(owl.subjects(RDF.type, OWL.ObjectProperty))) == len(estate.link_types)
    shapes = rdflib.Graph().parse(data=files["meaning/shapes.ttl"], format="turtle")
    assert len(set(shapes.subjects(RDF.type, SH.NodeShape))) == len(estate.object_types)


def test_sql_loads_and_foreign_keys_point_at_tables(estate):
    sql = export_all(estate)["meaning/schema.sql"]
    db = create_tables(sql)
    tables = {r[0] for r in db.execute("select name from sqlite_master where type='table'")}
    many = sum(1 for lt in estate.link_types if lt.cardinality == "many-to-many")
    assert len(tables) == len(estate.object_types) + many
    assert len(re.findall(r"FOREIGN KEY", sql)) == sum(2 if lt.cardinality == "many-to-many" else 1 for lt in estate.link_types)
    for ref in re.findall(r'REFERENCES "([^"]+)"', sql):
        assert ref in tables


def test_openapi_has_one_operation_per_action(estate):
    doc = json.loads(export_all(estate)["actions/openapi.json"])
    assert doc["openapi"] == "3.1.0"
    ids = [op["post"]["x-postern-id"] for op in doc["paths"].values()]
    assert sorted(ids) == sorted(at.id for at in estate.action_types)
    for op in doc["paths"].values():
        ref = op["post"]["requestBody"]["content"]["application/json"]["schema"]["$ref"]
        assert ref.split("/")[-1] in doc["components"]["schemas"]


def test_openapi_keeps_side_effects_and_flags_hidden_logic(example):
    doc = json.loads(export_all(build(example))["actions/openapi.json"])
    flag = next(op["post"] for op in doc["paths"].values() if op["post"]["x-postern-id"] == "at.raise_safeguarding_flag")
    assert flag["x-postern-side-effects"] == ["notification to the safeguarding team", "email to the named nurse"]
    assert "not visible outside the source platform" in flag["description"]


def test_cedar_policies_validate_against_the_schema(estate):
    files = export_all(estate)
    result = cedarpy.validate_policies(files["permissions/policies.cedar"], files["permissions/schema.cedarschema.json"])
    assert result.validation_passed, [str(e) for e in result.errors]


def decide(files, user_groups, action, resource_type, resource_id, markings):
    entities = [{"uid": {"type": "Postern::User", "id": "u"}, "attrs": {}, "parents": [{"type": "Postern::Group", "id": g} for g in user_groups]}]
    entities += [{"uid": {"type": "Postern::Group", "id": g}, "attrs": {}, "parents": []} for g in user_groups]
    entities.append({"uid": {"type": f"Postern::{resource_type}", "id": resource_id}, "attrs": {"markings": sorted(markings)}, "parents": []})
    request = {
        "principal": 'Postern::User::"u"',
        "action": f'Postern::Action::"{action}"',
        "resource": f'Postern::{resource_type}::"{resource_id}"',
        "context": {},
    }
    return cedarpy.is_authorized(request, files["permissions/policies.cedar"], entities, files["permissions/schema.cedarschema.json"]).allowed


def test_cedar_decisions_match_the_manifest(example):
    files = export_all(build(example))
    pii = {"mk.patient_identifiable"}
    # Clinicians may view patients, and are cleared for patient-identifiable data.
    assert decide(files, ["grp.clinicians"], "view", "Patient", "p1", pii)
    # Clinicians have no grant on safeguarding flags.
    assert not decide(files, ["grp.clinicians"], "view", "SafeguardingFlag", "f1", pii | {"mk.safeguarding"})
    # The safeguarding team has the grant and both clearances.
    assert decide(files, ["grp.safeguarding_team"], "view", "SafeguardingFlag", "f1", pii | {"mk.safeguarding"})
    # Analysts may read the beds dataset, which carries only the operational marking.
    assert decide(files, ["grp.analysts"], "read", "Dataset", "ds.beds", {"mk.operational"})
    # A grant never overrides a missing clearance: analysts are not cleared for patient data.
    assert not decide(files, ["grp.analysts"], "read", "Dataset", "ds.beds", {"mk.operational", "mk.patient_identifiable"})
    # Only bed managers may apply "assign bed".
    assert decide(files, ["grp.bed_managers"], "apply", "ActionType", "at.assign_bed", pii)
    assert not decide(files, ["grp.clinicians"], "apply", "ActionType", "at.assign_bed", pii)


def test_marking_with_no_cleared_group_denies_everyone(minimal):
    minimal["groups"][0]["clearances"] = []
    files = export_all(build(minimal))
    assert not decide(files, ["grp.sales"], "view", "Order", "o1", {"mk.secret"})
    assert decide(files, ["grp.sales"], "view", "Order", "o1", set())


def test_effective_markings_table(example):
    rows = list(csv.DictReader(io.StringIO(export_all(build(example))["permissions/effective-markings.csv"])))
    patient = next(r for r in rows if r["postern_id"] == "ot.patient")
    assert patient["direct_markings"] == "" and patient["inherited_markings"] == "mk.patient_identifiable"
    occupancy = next(r for r in rows if r["postern_id"] == "ds.bed_occupancy")
    # Operational does not propagate; patient-identifiable does, via admissions.
    assert occupancy["effective_markings"] == "mk.patient_identifiable"


def test_openlineage_events_match_the_official_spec(estate):
    spec = json.loads((FIXTURES / "OpenLineage-2-0-2.json").read_text(encoding="utf-8"))
    registry = Registry().with_resource(spec["$id"], Resource.from_contents(spec))
    validator = jsonschema.Draft202012Validator({"$ref": spec["$id"] + "#/$defs/RunEvent"}, registry=registry)
    lines = export_all(estate)["lineage/openlineage.jsonl"].splitlines()
    assert len(lines) == len(estate.transforms)
    for line in lines:
        assert not list(validator.iter_errors(json.loads(line)))


def test_yaml_writer_round_trips_awkward_values():
    data = {"a": "colon: and # hash", "yes": "no", "b": ["", "x\ny", {"k": None, "z": True}], "c": {}, "d": [], "e": 1.5, "f": "Ünïcode 估值"}
    assert yaml.safe_load(dump_yaml(data)) == data


def test_names_are_ascii_unique_and_sql_safe(minimal):
    minimal["object_types"][0]["name"] = "Пользователь"  # no ASCII letters: falls back to the id
    minimal["object_types"][1]["name"] = "User"  # reserved Cedar entity name
    minimal["object_types"].append(
        {"id": "ot.dup", "name": "user", "primary_key": "a" * 80, "properties": [{"name": "a" * 80, "type": "string"}, {"name": "a" * 80 + "!", "type": "string"}]}
    )
    e = build(minimal)
    names = Names(e)
    assert names.cls("ot.customer") == "OtCustomer"
    assert names.cls("ot.order") not in ("User", "Group")
    assert len({names.cls(ot.id) for ot in e.object_types}) == 3
    cols = [names.column("ot.dup", p.name) for p in e.get("ot.dup").properties]
    assert len(set(cols)) == 2 and all(len(c) <= 63 for c in cols)
    create_tables(export_all(e)["meaning/schema.sql"])
    result = cedarpy.validate_policies(export_all(e)["permissions/policies.cedar"], export_all(e)["permissions/schema.cedarschema.json"])
    assert result.validation_passed, [str(x) for x in result.errors]


def test_sql_limit():
    assert sql_limit("short") == "short"
    long = "x" * 100
    assert len(sql_limit(long)) == 63 and sql_limit(long) != sql_limit(long + "y")


def test_full_sql_parses_with_the_postgresql_parser(estate):
    import pglast

    sql = export_all(estate)["meaning/schema.sql"]
    statements = pglast.parse_sql(sql)
    assert len(statements) == sql.count(";")


def test_constraint_names_are_unique_and_unique_constraints_not_repeated(minimal):
    minimal["object_types"][1]["properties"].append({"name": "alt_customer_id", "type": "string"})
    minimal["link_types"] = [
        {"id": "lt.a", "name": "Primary customer", "from": "ot.order", "to": "ot.customer", "cardinality": "one-to-one", "foreign_key": "customer_id"},
        {"id": "lt.b", "name": "Same key again", "from": "ot.order", "to": "ot.customer", "cardinality": "one-to-one", "foreign_key": "customer_id"},
        {"id": "lt.c", "name": "Other key", "from": "ot.order", "to": "ot.customer", "cardinality": "many-to-one", "foreign_key": "alt_customer_id"},
    ]
    sql = export_all(build(minimal))["meaning/schema.sql"]
    names = re.findall(r'ADD CONSTRAINT "([^"]+)"', sql)
    assert len(names) == len(set(names)), names
    assert sql.count("UNIQUE (") == 1


def test_object_type_named_action_gives_a_valid_cedar_schema(minimal):
    minimal["object_types"][0]["name"] = "Action"
    files = export_all(build(minimal))
    result = cedarpy.validate_policies(files["permissions/policies.cedar"], files["permissions/schema.cedarschema.json"])
    assert result.validation_passed, [str(e) for e in result.errors]


def test_openapi_request_schemas_never_collide(minimal):
    minimal["object_types"][0]["name"] = "Order cancel"
    minimal["action_types"] = [
        {"id": "at.one", "name": "Order", "object_type": "ot.customer", "kind": "create", "logic_visible": True},
        {"id": "at.cancel", "name": "Cancel order", "object_type": "ot.order", "kind": "modify", "logic_visible": True,
         "parameters": [{"name": "target", "type": "string", "required": True}, {"name": "postern_target", "type": "string", "required": True}]},
    ]
    doc = json.loads(export_all(build(minimal))["actions/openapi.json"])
    refs = [op["post"]["requestBody"]["content"]["application/json"]["schema"]["$ref"] for op in doc["paths"].values()]
    assert len(set(refs)) == 2 == len(doc["components"]["schemas"])
    for schema in doc["components"]["schemas"].values():
        assert len(schema["required"]) == len(set(schema["required"]))
        assert set(schema["required"]) <= set(schema["properties"])
        jsonschema.Draft202012Validator.check_schema(schema)


def test_cedar_fails_closed_when_a_resource_has_no_markings_attribute(minimal):
    files = export_all(build(minimal))
    request = {"principal": 'Postern::User::"u"', "action": 'Postern::Action::"view"', "resource": 'Postern::Order::"o1"', "context": {}}
    entities = [
        {"uid": {"type": "Postern::User", "id": "u"}, "attrs": {}, "parents": [{"type": "Postern::Group", "id": "grp.guests"}]},
        {"uid": {"type": "Postern::Group", "id": "grp.guests"}, "attrs": {}, "parents": []},
    ]
    # The order entity is not supplied, so its markings are unknown: access must be denied.
    assert not cedarpy.is_authorized(request, files["permissions/policies.cedar"], entities).allowed


def test_cedar_is_valid_for_an_estate_with_markings_but_no_resources(minimal):
    for key in ("datasets", "transforms", "object_types", "link_types", "action_types", "groups"):
        minimal[key] = []
    files = export_all(build(minimal))
    result = cedarpy.validate_policies(files["permissions/policies.cedar"], files["permissions/schema.cedarschema.json"])
    assert result.validation_passed, [str(e) for e in result.errors]
