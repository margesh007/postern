import copy
import json
from importlib import resources

import pytest

from postern.manifest import parse_manifest


def example_data() -> dict:
    text = resources.files("postern.examples").joinpath("regional-health.json").read_text(encoding="utf-8")
    return json.loads(text)


def minimal_data() -> dict:
    """The smallest interesting estate: two linked object types, one marking, one group."""
    return {
        "manifest_version": "0.1",
        "estate": {"name": "Tiny estate", "platform": "Test platform", "assessed_on": "2026-12-10"},
        "contract": {
            "term_end": "2027-12-10",
            "retrieval_days": 90,
            "exit_clause": True,
            "exit_plan_tested": False,
            "data_ownership": "stated",
            "logic_ownership": "silent",
        },
        "people": {"vendor_engineers": 1, "internal_engineers": 1, "runbooks": True},
        "markings": [{"id": "mk.secret", "name": "Secret", "propagates": True}],
        "datasets": [
            {"id": "ds.raw", "name": "Raw", "format": "csv", "export_path": "documented-api", "markings": ["mk.secret"]},
            {"id": "ds.orders", "name": "Orders", "format": "parquet", "export_path": "documented-api"},
            {"id": "ds.customers", "name": "Customers", "format": "parquet", "export_path": "documented-api"},
        ],
        "transforms": [
            {
                "id": "tf.orders",
                "name": "Build orders",
                "language": "sql",
                "source_control": "git",
                "platform_specific_apis": False,
                "incremental": False,
                "inputs": ["ds.raw"],
                "outputs": ["ds.orders"],
            }
        ],
        "object_types": [
            {
                "id": "ot.customer",
                "name": "Customer",
                "description": "A customer.",
                "backing_dataset": "ds.customers",
                "primary_key": "customer_id",
                "properties": [{"name": "customer_id", "type": "string", "required": True}],
            },
            {
                "id": "ot.order",
                "name": "Order",
                "description": "An order.",
                "backing_dataset": "ds.orders",
                "primary_key": "order_id",
                "properties": [
                    {"name": "order_id", "type": "integer", "required": True},
                    {"name": "customer_id", "type": "string", "required": True},
                    {"name": "total", "type": "double"},
                ],
            },
        ],
        "link_types": [
            {"id": "lt.customer_orders", "name": "Orders", "from": "ot.customer", "to": "ot.order", "cardinality": "one-to-many", "foreign_key": "customer_id"}
        ],
        "action_types": [
            {
                "id": "at.cancel",
                "name": "Cancel order",
                "object_type": "ot.order",
                "kind": "modify",
                "logic_visible": True,
                "parameters": [{"name": "reason", "type": "string", "required": True}],
                "rules": [{"kind": "set", "field": "total", "value": "0"}],
            }
        ],
        "groups": [
            {
                "id": "grp.sales",
                "name": "Sales",
                "clearances": ["mk.secret"],
                "permissions": [
                    {"resource": "ot.order", "verbs": ["view", "edit"]},
                    {"resource": "ot.customer", "verbs": ["view"]},
                    {"resource": "at.cancel", "verbs": ["apply"]},
                ],
            },
            {"id": "grp.guests", "name": "Guests", "permissions": [{"resource": "ot.order", "verbs": ["view"]}, {"resource": "ds.customers", "verbs": ["read"]}]},
        ],
        "apps": [],
        "ai": [],
    }


@pytest.fixture
def example():
    return example_data()


@pytest.fixture
def minimal():
    return minimal_data()


def build(data):
    return parse_manifest(copy.deepcopy(data))
