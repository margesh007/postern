# Export formats and what is lost

Postern writes every layer it can to an open, documented format, and lists what it cannot. All formats are generated from one set of names, so the LinkML class, JSON Schema definition, OWL class and SQL table for an object type line up. `meaning/names.csv` maps every original name to every generated identifier.

## Meaning: object types and links

| File | Format | Checked in the test suite by |
|---|---|---|
| `meaning/schema.linkml.yaml` | [LinkML](https://linkml.io) schema. The reference representation: LinkML's own tools can generate further formats from it | Parsing with PyYAML and checking every class, identifier and required slot |
| `meaning/schema.json` | JSON Schema 2020-12, one `$defs` entry per object type | `check_schema`, then validating a good and a bad instance |
| `meaning/ontology.ttl` | OWL 2 in Turtle: classes, datatype properties, object properties | Parsing with rdflib and counting classes and properties |
| `meaning/shapes.ttl` | SHACL node shapes: datatypes, required values, cardinality | Parsing with rdflib and counting shapes |
| `meaning/schema.sql` | PostgreSQL DDL: one table per object type, a join table per many-to-many link, unique and foreign-key constraints added with `ALTER TABLE` | Parsing every statement with PostgreSQL's own parser (pglast), loading the tables into SQLite, and checking every constraint's name, columns and target. Not yet run against a PostgreSQL server |

Links become a reference attribute on the source class (LinkML, JSON Schema), an object property (OWL), a `sh:class` constraint (SHACL), and a foreign key or join table (SQL). JSON Schema holds linked objects' primary keys, not nested objects.

| Property type | JSON Schema | SQL | What is lost |
|---|---|---|---|
| string, integer, double, boolean, date, timestamp | native types and formats | native types | nothing |
| json | any value | JSONB | the structure is not described |
| geopoint | `{lat, lon}` object | JSONB | spatial indexing must be rebuilt |
| geoshape | GeoJSON geometry object | JSONB | spatial indexing must be rebuilt |
| media | reference string | TEXT | only the reference: media files are copied separately |
| timeseries | reference string | TEXT | only the reference: points are exported separately |
| vector | array of numbers | JSONB | similarity indexes must be rebuilt |

Also lost: display formatting and render hints, and any platform-specific behaviour attached to object types that the manifest does not describe.

## Actions: `actions/openapi.json`

An OpenAPI 3.1 contract with one `POST /actions/{name}` operation per action type. Each request schema holds the parameters, plus the target object's primary key for `modify` and `delete`. The operation records the rules (`x-postern-rules`), the side effects (`x-postern-side-effects`), whether the logic was visible (`x-postern-logic-visible`) and the markings it touches. When the logic was not visible, the description says the rules may be incomplete.

This is a contract to implement, not a working service. Postern does not generate handlers: their behaviour has to be re-implemented and tested against the rules, and side effects such as notifications and webhooks are always re-implemented by hand.

## Permissions: `permissions/`

| File | Contents |
|---|---|
| `schema.cedarschema.json` | A [Cedar](https://www.cedarpolicy.com) schema in the `Postern` namespace: `User`, `Group`, one entity type per object type, `Dataset`, `ActionType`, each resource with a `markings` set; actions `view`, `edit`, `read`, `write`, `apply` |
| `policies.cedar` | One `permit` per group grant, one `forbid` per marking, and a fail-closed `forbid` for any resource whose markings are not supplied, each tagged with a `@postern(...)` annotation |
| `effective-markings.csv` | For every dataset, object type and action type: its own markings, those it inherits through lineage, and the effective set |

The forbid policy denies access to anything carrying a marking unless the caller belongs to a group cleared for it. Cedar applies forbid before permit, so a role grant never overrides a missing clearance, which is how mandatory markings behave on ontology platforms. The test suite validates the policies against the schema with Cedar's own validator and checks real authorisation decisions.

What the destination must still provide: an identity system that places users in groups, and a data layer that attaches each resource's effective markings at request time. Row-level rules that the manifest does not describe are flagged as gaps. Classification banners and other platform-specific access features are not modelled.

### Marking propagation

A marking with `propagates: true` flows from a transform's inputs to all its outputs, repeated until nothing changes (cycles are handled). An object type inherits the propagating markings of its backing dataset; an action type inherits those of its object type.

## Lineage: `lineage/openlineage.jsonl`

One [OpenLineage](https://openlineage.io) `RunEvent` per transform, with its input and output datasets, validated in the test suite against the official 2.0.2 JSON Schema. The events describe the shape of the pipeline graph for an OpenLineage consumer such as Marquez, OpenMetadata or DataHub. They do not claim that a run happened: the event time is the assessment date and the run id is derived from the transform id, so the file is stable.

## Assessment: `assessment/`

| File | Contents |
|---|---|
| `score.json` | The full assessment: layers, every asset with its score and reasons, gaps |
| `gaps.csv` | One row per gap |
| `report.md`, `report.html` | The evidence report, including the SHA-256 of every exported file |

## Integrity files

`MANIFEST.json` lists every file with its SHA-256 and size, the Postern version, and the hash of the source manifest. `SHA256SUMS` lists every file including `MANIFEST.json`, in the format `sha256sum -c` reads. `postern verify` checks both, and also rebuilds the bundle from `source/estate.json` and compares every byte. That catches an edit to any generated file even when both hash lists were updated to match. It cannot catch a consistent rebuild from an edited `source/estate.json`, because hashes are not signatures: to make a bundle tamper-evident, keep the SHA-256 of its `MANIFEST.json`, or a signature over it, somewhere the bundle's author cannot change. A bundle made by a different Postern version fails verification, because it cannot be rebuilt and compared.
