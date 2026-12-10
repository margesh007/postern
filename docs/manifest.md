# The estate manifest

An estate manifest is a JSON file that describes a data and AI estate in platform-neutral terms. It is Postern's only input today. You can write one by hand from an inventory exercise, generate it from your own scripts, or start from `postern example`.

`postern check estate.json` validates it and reports every problem at once, with a JSON path such as `$.datasets[3].format`. Structural problems are reported first; cross-references (for example, a transform that reads a dataset that does not exist) are checked once the structure is valid. Unknown fields are rejected, so a typo cannot be silently ignored. Editors can use [schema/estate-manifest.schema.json](../schema/estate-manifest.schema.json) for completion and basic checks; it cannot express the cross-reference rules.

## Conventions

- **ids** are unique across the whole manifest. They start with a letter or digit and use only letters, digits and `. _ : -` (up to 128 characters). Prefixes such as `ds.`, `ot.`, `at.` are a convention, not a rule.
- **Names** are free text and may use any language. Postern derives ASCII identifiers for each output format and records the mapping in `meaning/names.csv`.
- **Names and other single-line fields** may not contain line breaks or other control characters, because they are written into comments and literals in SQL, Cedar, Turtle and YAML. `description` and `notes` may contain line breaks and tabs. All text must be valid Unicode.
- **Dates** are `YYYY-MM-DD`.
- Lists default to empty and may be left out.

## Top level

| Field | Required | Meaning |
|---|---|---|
| `manifest_version` | yes | Always `"0.1"` for this release |
| `estate` | yes | `name`, `platform`, `assessed_on`; optional `fictional` (true for examples) and `notes` |
| `contract` | yes | See below |
| `people` | yes | `vendor_engineers` and `internal_engineers` (whole numbers), `runbooks` (true if operating runbooks are written down) |
| `markings`, `datasets`, `transforms`, `object_types`, `link_types`, `action_types`, `groups`, `apps`, `ai` | no | Lists of assets, described below |

## contract

| Field | Required | Values |
|---|---|---|
| `term_end` | no | Date the current term ends |
| `retrieval_days` | no | Days after termination during which data can be retrieved |
| `exit_clause` | yes | true or false |
| `exit_plan_tested` | yes | true if an exit has been rehearsed end to end |
| `data_ownership` | yes | `stated`, `disputed` or `silent` |
| `logic_ownership` | yes | Ownership of the ontology, pipelines and logic you built: `stated`, `disputed` or `silent` |

## Assets

| Section | Required fields | Optional fields |
|---|---|---|
| `markings` | `id`, `name`, `propagates` (does it flow to derived data?) | `description` |
| `datasets` | `id`, `name`, `format` (`iceberg`, `parquet`, `delta`, `csv`, `proprietary`, `unknown`), `export_path` (`documented-api`, `manual`, `none`) | `rows`, `size_gb`, `markings`, `columns` (each `name`, `type`) |
| `transforms` | `id`, `name`, `language` (`python`, `java`, `sql`, `visual`, `unknown`), `source_control` (`git`, `platform-only`), `platform_specific_apis`, `incremental`, `outputs` (at least one dataset) | `inputs` |
| `object_types` | `id`, `name`, `primary_key` (one of its properties), `properties` (at least one) | `description`, `backing_dataset`, `markings` |
| `link_types` | `id`, `name`, `from`, `to` (object types), `cardinality` | `foreign_key`, `join_dataset` |
| `action_types` | `id`, `name`, `object_type`, `kind` (`create`, `modify`, `delete`), `logic_visible` | `description`, `parameters` (like properties), `rules` (each `kind` `set` or `require`, `field`, `value`), `side_effects` (free text) |
| `groups` | `id`, `name` | `clearances` (markings), `permissions` (each `resource` and `verbs`), `row_level_rules` |
| `apps` | `id`, `name`, `builder` (`code`, `low-code`, `unknown`), `source_exportable` | `users`, `object_types`, `actions` |
| `ai` | `id`, `name`, `kind` (`agent`, `logic`, `model`), `prompt_exportable`, `model_hosting` (`vendor`, `self-hosted`, `open-weight`), `evaluations` | `tools` (action or object types) |

A **property** has `name` and `type`, and optional `required` and `description`. Types: `string`, `integer`, `double`, `boolean`, `date`, `timestamp`, `json`, `geopoint`, `geoshape`, `media`, `timeseries`, `vector`. The last five have no faithful equivalent in most open formats; see [formats.md](formats.md).

### Links and foreign keys

| Cardinality | `foreign_key` is a property of | It must match the type of |
|---|---|---|
| `one-to-many` | the `to` object type | the `from` type's primary key |
| `many-to-one` | the `from` object type | the `to` type's primary key |
| `one-to-one` | the `from` object type | the `to` type's primary key |
| `many-to-many` | none: use `join_dataset` for the dataset holding the pairs | |

### Permission verbs

| Resource | Verbs |
|---|---|
| object type | `view`, `edit` |
| action type | `apply` |
| dataset | `read`, `write` |

## A minimal manifest

```json
{
  "manifest_version": "0.1",
  "estate": {"name": "My estate", "platform": "Example platform", "assessed_on": "2026-12-10"},
  "contract": {"exit_clause": true, "exit_plan_tested": false, "data_ownership": "stated", "logic_ownership": "silent"},
  "people": {"vendor_engineers": 2, "internal_engineers": 1, "runbooks": false},
  "datasets": [{"id": "ds.orders", "name": "Orders", "format": "parquet", "export_path": "documented-api"}],
  "object_types": [{
    "id": "ot.order", "name": "Order", "backing_dataset": "ds.orders", "primary_key": "order_id",
    "properties": [{"name": "order_id", "type": "string", "required": true}]
  }]
}
```
