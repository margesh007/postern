# Postern

**Know you can leave.**

Postern shows how dependent an organisation is on its data and AI platform, and keeps a verified copy of what that platform knows (the data model, the business logic and the permissions) in open formats the organisation owns, inside its own walls.

A postern is the small gate in a castle wall: the way out that does not depend on the main gate.

> **Status: v0.1, an early open-source release.** Postern works from an *estate manifest*, a structured inventory of a platform estate. It does not yet connect to any platform directly; see [Integrity](#integrity) for why. The sample estate in this repository is fictional.

## Why this exists

Modern data platforms are open at the bottom and closed at the top. Palantir's own architecture documentation says transformed data is accessible by default in open formats such as Apache Iceberg and Parquet ([Palantir](https://www.palantir.com/docs/foundry/architecture-center/interoperability)). What is hard to move sits above the data: the ontology that says what the data means, the actions that write back, the security markings, the low-code apps and the AI logic. Constellation Research calls ontology "a gentler form of lock-in" and warns that "enterprises need to avoid owning the data and renting the systems that give it meaning for AI" ([Constellation Research](https://www.constellationr.com/insights/news/data-ontology-kinder-gentler-form-lock)).

Exit decisions are being made now, and they are slow:

- In November 2026 the UK government decided to end Palantir's contract for NHS England's Federated Data Platform in 2029 rather than cut it short, calling the extension "a bridge, not the destination". Formal procurement of a replacement begins in the second half of 2027 and is expected to take 18 months ([The Next Web](https://thenextweb.com/news/uk-to-end-palantirs-nhs-data-platform-contract-in-2029-not-now)).
- North Rhine-Westphalia's police chose Celonis to replace Palantir, with Palantir running alongside until October 2027 for an orderly transition ([Anadolu](https://aa.com.tr/en/europe/german-police-in-western-state-to-replace-us-based-palantir-with-domestic-software/4137826)).
- France's domestic intelligence service is moving to ChapsVision, which estimates 12 to 18 months to migrate ([tech.eu](https://tech.eu/2026/07/29/we-are-a-very-different-company-to-palantir-says-its-discreet-french-replacement/)).

In the public cases we reviewed, the migration work was done by the incumbent vendor, the replacement vendor or the customer itself; none described a neutral third party checking what could be moved, and none published a total cost of leaving. Meanwhile Palantir's standard terms, as published on the UK G-Cloud 15 marketplace, define the customer's data to include its "transformation code, business logic", and, if the customer asks, give 30 days after termination to retrieve it ([terms, PDF](https://assets.applytosupply.digitalmarketplace.service.gov.uk/g-cloud-15/documents/92736/548190771584049-terms-and-conditions-2026-01-29-1208.pdf)).

Thirty days is not long enough to extract, translate and verify a complex estate. Postern's answer is to do that work continuously, while the contract is still running, and to prove it every time.

More context and sources: [docs/why.md](docs/why.md).

## What it does

| Command | What it does |
|---|---|
| `postern example` | Prints a fictional sample estate manifest to start from |
| `postern check estate.json` | Validates a manifest and reports every problem at once, with its path |
| `postern score estate.json` | Scores exit readiness across nine layers, lists the gaps and what each one loses |
| `postern export estate.json --out bundle` | Writes the open-format export bundle, the evidence report and SHA-256 hashes |
| `postern verify bundle` | Re-checks every hash, rebuilds the bundle from its source and compares every byte, and tests the exports |
| `postern reconcile old.csv new.csv --key id` | Compares two extracts of a table row by row and cell by cell |

The export bundle contains:

| Layer | Open formats |
|---|---|
| Meaning (object types and links) | [LinkML](https://linkml.io), JSON Schema 2020-12, OWL 2 and SHACL (Turtle), PostgreSQL DDL, and a names crosswalk |
| Actions and business logic | OpenAPI 3.1 contract with parameters, rules and side effects |
| Permissions and markings | [Cedar](https://www.cedarpolicy.com) schema and policies, and every asset's effective markings after lineage propagation |
| Lineage | [OpenLineage](https://openlineage.io) run events |
| Assessment | Scores (JSON), gaps (CSV), and an evidence report (Markdown and HTML) |

Every file in the bundle is listed with its SHA-256 in `MANIFEST.json` and in a `SHA256SUMS` file that standard tools can check (`sha256sum -c SHA256SUMS`).

## Quickstart

Requires Python 3.10 or later. Postern has no runtime dependencies.

```bash
git clone <this repository> postern && cd postern
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install .

postern example --out estate.json
postern score estate.json
postern export estate.json --out bundle
postern verify bundle
```

Output of `postern score` on the fictional sample estate:

```text
Example Regional Health Network (fictional example)
Assessed 2026-12-10 on Proprietary ontology platform (vendor-hosted)

Exit readiness  60/100  Leavable with work

  Layer                        Weight  Score
  Data                             10     61  ############........
  Code                             10     55  ###########.........
  Meaning (ontology)               15     94  ###################.
  Actions and business logic       10     62  ############........
  Permissions and markings         20     67  #############.......
  Apps                             10     33  #######.............
  AI logic and agents              10     60  ############........
  People and know-how               5     23  #####...............
  Contract                         10     45  #########...........

Contract: term ends 2029-03-31 (842 days); 30-day retrieval window; exit plan never tested.

13 gaps (8 blocking, 5 major)
  blocking  ai.discharge_drafter         Discharge summary drafter: AI behaviour (rebuild M)
  blocking  app.bed_board                Bed board: the application users work in (rebuild L)
  ...
```

And of `postern verify bundle`:

```text
  PASS  manifest         Postern 0.1.0 bundle, 17 files listed
  PASS  file hashes      all 17 files match MANIFEST.json and no files were added
  PASS  SHA256SUMS       agrees with every file, including MANIFEST.json
  PASS  source manifest  valid, Example Regional Health Network
  PASS  rebuild          a fresh build from source/estate.json matches all 19 files byte for byte
  PASS  coverage         all 42 assets are scored
  PASS  SQL schema       tables load in SQLite; 9 constraints have unique names and point at real columns
  PASS  JSON files       every .json and .jsonl file parses
  PASS  policies         3 marking and 14 grant policies present

bundle verified
```

`verify` shows that every file is intact and is exactly what Postern produces from the included `source/estate.json`. It does not show who made the bundle: anyone with Postern can build a consistent bundle from an edited manifest. To make a bundle tamper-evident, record the SHA-256 of its `MANIFEST.json` (or sign it) somewhere its author cannot change, such as your change-management system. A bundle made by a different Postern version fails `verify`, because it cannot be rebuilt and compared.

## How the score works

Each asset (dataset, transform, object type, link, action, marking, group, app, AI asset) gets a portability score from 0 to 100, with the reasons. Assets roll up into nine layers, and the layers into one weighted score. Permissions carry the most weight (20) because they are the most consequential thing to get wrong after a move. Anything below 50 is a gap; below 25 it is blocking.

The rules are a published heuristic, not an industry standard. They exist to make dependence visible and comparable from one quarter to the next. Every rule is in [docs/scoring.md](docs/scoring.md), and changing one is a reviewed code change with a test.

## Design principles

- **Runs inside your environment.** Postern reads the files you give it and writes a folder. It needs no account, no server and no network access. A test scans the package's imports and fails if any module imports a network library.
- **Deterministic.** The same manifest always produces the same bytes, so a bundle can be rebuilt and compared at any time, by anyone.
- **Open formats only.** Every output has a public specification and open-source tooling. The exports are checked in the test suite with the real tools: Cedar policies with [cedarpy](https://pypi.org/project/cedarpy/), Turtle with rdflib, OpenLineage events against the official 2.0.2 JSON Schema, the SQL with PostgreSQL's own parser (through [pglast](https://pypi.org/project/pglast/)) with its tables also loaded into SQLite. The SQL has not yet been run against a PostgreSQL server.
- **Honest about loss.** What cannot be exported is listed as a gap with what is lost, never silently dropped.

## Integrity

- **Not affiliated with any vendor.** Postern is an independent project. It is not affiliated with, endorsed by or sponsored by Palantir Technologies or any other company named here. Product names are used only to describe context.
- **No platform connector yet, on purpose.** Platform terms of service can restrict how customers let third parties use a platform. Palantir's standard terms, for example, say the customer will not allow any third party to use or view "Palantir Technology" (which the terms define to include its documentation and APIs) to create anything that "competes with or performs functions similar to" it. A connector will be added only after a lawyer has reviewed that question and a customer has authorised testing in its own environment, and it will use documented interfaces only. The plan and the open legal questions are in [docs/integrity.md](docs/integrity.md).
- **No reverse engineering.** Postern does not and will not decompile, scrape or probe undocumented interfaces.
- **Not legal, regulatory or audit advice.** The evidence report says which questions it can help answer under rules such as DORA or PRA SS2/21. It does not show compliance with them.
- **The sample estate is fictional.** It is not based on any real organisation's systems or data.

## Documentation

| Document | Contents |
|---|---|
| [docs/why.md](docs/why.md) | The problem, the public exit cases and the deadlines, with sources |
| [docs/manifest.md](docs/manifest.md) | Every field of the estate manifest |
| [docs/scoring.md](docs/scoring.md) | Every scoring rule and weight |
| [docs/formats.md](docs/formats.md) | How each asset maps to each open format, and what is lost |
| [docs/integrity.md](docs/integrity.md) | Legal position, development rules and the roadmap for connectors |
| [schema/estate-manifest.schema.json](schema/estate-manifest.schema.json) | JSON Schema for the manifest, for editor support |

## Roadmap

- **v0.2: a platform connector,** gated on a legal opinion and a design partner, as described in [docs/integrity.md](docs/integrity.md). It would produce an estate manifest from documented APIs, read-only, run by the customer.
- **A reference landing zone:** the exported schema, policies and lineage running on open-source components (Iceberg, PostgreSQL, a Cedar or OPA policy engine, an OpenLineage store).
- **Adapters for other platforms,** including the newer European ones, so that buyers moving to them do not swap one lock-in for another.

None of these exists yet.

## Development

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[test]"
pytest
```

The test suite has 134 tests. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Website

`site/` is a static website for the project. Everything it shows about the sample estate (scores, gaps, file hashes, terminal output, policy excerpts) is generated from Postern's real output by `scripts/build_site_data.py`, and a test fails if that data is out of date. Open `site/index.html` locally, or publish it with GitHub Pages: the workflow in `.github/workflows/pages.yml` deploys it once Pages is set to "GitHub Actions" in the repository settings. To link the site to the repository, run `python scripts/build_site_data.py --repo-url https://github.com/<you>/postern`.

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
