"""Exporters: turn the Portable Estate Model into open, vendor-neutral formats."""

from __future__ import annotations

from .. import model as m
from ..names import Names
from . import cedar, lineage, openapi, semantic, sql

# Relative path in the bundle -> function producing its text.
EXPORTS = {
    "meaning/schema.linkml.yaml": semantic.linkml,
    "meaning/schema.json": semantic.json_schema,
    "meaning/ontology.ttl": semantic.owl,
    "meaning/shapes.ttl": semantic.shacl,
    "meaning/schema.sql": sql.ddl,
    "meaning/names.csv": semantic.names_table,
    "actions/openapi.json": openapi.openapi,
    "permissions/schema.cedarschema.json": cedar.schema,
    "permissions/policies.cedar": cedar.policies,
    "permissions/effective-markings.csv": cedar.effective_markings_table,
    "lineage/openlineage.jsonl": lineage.events,
}


def export_all(estate: m.Estate) -> dict[str, str]:
    """Return every exported file as {relative path: text}, in a stable order."""
    names = Names(estate)
    return {path: make(estate, names) for path, make in EXPORTS.items()}
