# Changelog

## 0.1.0 (unreleased)

First public version.

- Estate manifest 0.1 with a validator that reports every problem at once, and a JSON Schema for editors
- Exit-readiness scoring across nine layers, with reasons for every score and a gap list
- Export bundle: LinkML, JSON Schema, OWL, SHACL, PostgreSQL DDL, OpenAPI 3.1, Cedar schema and policies, effective markings, OpenLineage events, and an evidence report in Markdown and HTML
- `MANIFEST.json` and `SHA256SUMS` for every bundle; `postern verify` re-checks hashes and rebuilds the bundle to compare every byte
- `postern reconcile` for row-by-row and cell-by-cell comparison of two CSV extracts
- A fictional sample estate
- Hardening after an independent review: names may not contain line breaks or control characters, text must be valid Unicode, Cedar policies fail closed when a resource's markings are missing, `verify` fails a bundle it cannot rebuild, checks every SQL constraint and rejects unsafe paths in `MANIFEST.json`, and `export --force` refuses to replace a folder that holds anything other than the bundle
