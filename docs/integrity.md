# Integrity, legal position and the road to connectors

*This page reports what public sources say and how the project behaves. It is not legal advice. Anyone using Postern against a real platform should take their own legal advice first.*

## What Postern does and does not do

| Postern does | Postern does not |
|---|---|
| Read an estate manifest that you write or generate | Connect to any platform (no connector exists in v0.1) |
| Run entirely on your machine, with no network access | Send telemetry, call home or need an account |
| Write open-format files into a folder you choose | Hold, upload or see your data |
| List what it cannot export, as gaps | Decompile, scrape or probe undocumented interfaces |
| Say which exit-plan questions its report helps answer | Certify compliance, or give legal, regulatory or audit advice |

The "no network access" claim is checked by a test that scans every module's imports and fails if any imports a network library.

## Why there is no platform connector yet

The useful thing to build next is a connector that reads an estate from a platform's documented APIs and writes the manifest automatically. For the platform with the deepest lock-in and the clearest public exit cases, Palantir Foundry, the public documentation describes a REST API and an Apache-2.0 Python SDK that cover datasets, ontology types, schedules, markings and groups. So the technical path is documented.

The obstacle is contractual. Palantir's standard terms, as published on the UK G-Cloud 15 marketplace (uploaded in January 2026), say, in summary:

| Clause | What it says |
|---|---|
| §1.3 | "Customer Data" includes "transformation code, business logic" and other content the customer creates; Palantir does not claim ownership of it |
| §5.1 | The customer owns its Customer Data |
| §5.3(f) | No reverse engineering, except where the law forbids the restriction, and then only upon prior written notice |
| §5.3(m) | The customer will not, and will not allow any third party to, use, access, evaluate or view "Palantir Technology" (defined to include the service, its documentation, software and APIs) for the purpose of creating anything that "competes with or performs functions similar to" it |
| §8.3 | After termination, if the customer asks, access for 30 days solely to retrieve Customer Data |

Source: [Palantir terms and conditions on G-Cloud 15 (PDF)](https://assets.applytosupply.digitalmarketplace.service.gov.uk/g-cloud-15/documents/92736/548190771584049-terms-and-conditions-2026-01-29-1208.pdf). Negotiated contracts, especially government ones, may differ in either direction.

Ownership favours the customer; §5.3(m) is the open question. A connector that helps a customer retrieve and verify its own data, logic and permissions could be argued to fall within its rights, or to "perform functions similar" to the platform. That is a question for a lawyer, not for a code change.

## The rules the project follows

1. **Develop only from public documentation, open-source SDKs and mock servers.** Never against a tenant licensed to someone else.
2. **Test against a real tenant only with the customer's written authorisation, under the customer's own licence.**
3. **The customer runs the tool, in its own environment, for its own purpose of retrieving its own data.** Project contributors do not operate customer accounts.
4. **Keep each customer's material separate.** Nothing learned in one customer's environment is reused in another's. (In *Oracle v. Rimini Street*, cross-use of one client's environment for others was central to the earlier findings against the support provider.)
5. **Use documented interfaces only.** No decompilation, no undocumented endpoints, no scraping of the user interface.
6. **Make no comparative security or capability claims** that cannot be shown to be true.
7. **Say what is lost.** Anything that cannot be exported is reported as a gap, never dropped.

## Questions a lawyer must answer before a connector ships

1. Is a clause like §5.3(m) enforceable, under English and New York law, against a customer whose purpose is retrieving its own Customer Data to test or execute an exit?
2. Can the platform enforce it against a tool's authors directly, or only through the customer?
3. Does a customer-run, open-source tool breach a "no use for the benefit of third parties" or service-bureau restriction?
4. Is public platform documentation "public domain" for the confidentiality clause, or could using it to design a tool be treated as misuse?
5. Do negotiated exit, step-in and migration clauses override the general restrictions for exit purposes?
6. Does EU Data Act Chapter VI (cloud switching) apply to a vendor-hosted platform, and do "exportable data and digital assets" and "metadata" include ontology, lineage and permissions? Could the custom-built exemption apply?
7. Could a restriction on switching tools be challenged under competition law (UK Competition Act Chapter II, Art. 102 TFEU)?
8. Is building an API-compatible back end lawful, given *SAS Institute v World Programming* and *Google v. Oracle*, in light of the contract terms?
9. Who is a data processor when the tool runs only in the customer's environment, and what changes if support comes from another country?
10. What liability follows from exit plans and evidence that a regulated firm files with its regulator?
11. Are any contributors former employees of a platform vendor, with confidentiality or non-solicitation duties?
12. Do exported markings, ontology names or defence-customer outputs carry export-control or classification handling duties?

## What the case law suggests (for context only)

- *Oracle v. Rimini Street* (9th Cir., 16 December 2024): "mere interoperability isn't enough" to make software a derivative work ([opinion, PDF](https://cdn.ca9.uscourts.gov/datastore/opinions/2024/12/16/23-16038.pdf)). The earlier rounds found liability for copying Oracle software onto the support provider's own systems and for cross-use between clients.
- UK Copyright, Designs and Patents Act 1988, s.50B: a lawful user may decompile for interoperability, and contract terms to the contrary are void, but only where the information is not "readily available" ([legislation.gov.uk](https://www.legislation.gov.uk/ukpga/1988/48/section/50B)). Where interfaces are publicly documented, decompilation is neither permitted nor needed.

## Roadmap for connectors

| Step | Condition to start |
|---|---|
| Written legal opinion on the questions above | Before any connector code |
| Mock API server from the open-source SDK's typed models, and fixtures | After the opinion |
| Read-only connector producing an estate manifest from documented endpoints, with least-privilege scopes, run by the customer | A design partner authorises testing in its own tenant |
| Adapters for other platforms, including European ones | Their export interfaces have been researched |
