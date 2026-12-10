# Postern

**Know you can leave.**

Postern will show how dependent an organisation is on its data and AI platform, and keep a verified copy of what that platform knows (the data model, the business logic and the permissions) in open formats the organisation owns, inside its own walls.

A postern is the small gate in a castle wall: the way out that does not depend on the main gate.

> **Status: work in progress.** This first part defines the *estate manifest*, a platform-neutral inventory of a data and AI estate, and the exit-readiness scoring. The sample estate is fictional.

## Why

Modern data platforms are open at the bottom and closed at the top. The data is usually stored in open formats; what is hard to move sits above it: the ontology that says what the data means, the actions that write back, the security markings, the low-code apps and the AI logic. Postern makes that dependence visible and measurable. Background and sources: [docs/why.md](docs/why.md).

## What is here so far

- **The estate manifest** ([docs/manifest.md](docs/manifest.md), [schema](schema/estate-manifest.schema.json)): datasets, transforms, object types, links, actions, markings, groups, apps, AI assets, the contract and the people. The validator reports every problem at once, with its path.
- **Exit-readiness scoring** ([docs/scoring.md](docs/scoring.md)): every asset scored from 0 to 100 with its reasons, rolled up into nine weighted layers and a list of gaps.

```python
from postern.manifest import load_manifest
from postern.scoring import assess

a = assess(load_manifest("src/postern/examples/regional-health.json"))
print(a.overall, a.band)        # 60 Leavable with work
for gap in a.gaps:
    print(gap.severity, gap.asset_id, gap.lost)
```

## Development

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[test]"
pytest
```

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE). Postern is independent and not affiliated with any platform vendor.
