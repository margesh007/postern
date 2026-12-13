# Contributing to Postern

Thank you for helping. Postern is small on purpose; contributions that keep it honest, deterministic and dependency-free are the most welcome.

## Setting up

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[test]"
pytest
```

## What a good change looks like

- **It comes with a test** that fails without the change. Tests use the real tools where they exist: Cedar policies are validated with cedarpy, Turtle is parsed with rdflib, lineage events are checked against the OpenLineage JSON Schema, SQL is loaded into SQLite.
- **It keeps exports deterministic.** Run `postern export` twice on the same manifest and compare: the bytes must be identical.
- **It keeps the docs true.** A change to scoring changes `docs/scoring.md` in the same pull request. A change to the manifest changes `docs/manifest.md` and `schema/estate-manifest.schema.json`.
- **It adds no runtime dependency.** Test-only libraries go in the `test` extra.
- **It adds no network access** to `src/postern`; a test enforces this.

## Out of scope for now

Platform connectors, scrapers and anything that uses undocumented interfaces. The reasons, and the conditions under which a connector would be accepted, are in [docs/integrity.md](docs/integrity.md). Please open an issue to discuss before writing one.

## Reporting a problem

Open an issue with the manifest (or a minimal, non-sensitive version of it), the command you ran and the output. Never post real customer data, credentials or anything classified.
