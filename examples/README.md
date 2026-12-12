# Examples

The sample estate ships inside the package so that `postern example` works after `pip install`:
[`src/postern/examples/regional-health.json`](../src/postern/examples/regional-health.json).

It describes **Example Regional Health Network**, a fictional estate on a vendor-hosted ontology platform. It is not based on any real organisation's systems or data. It is deliberately mixed: a well-described ontology, some proprietary datasets, a low-code pipeline, two low-code apps with no export, an AI agent whose prompts cannot be read, and a contract with a 30-day retrieval window.

```bash
postern example --out estate.json
postern score estate.json
postern export estate.json --out bundle
postern verify bundle
```
