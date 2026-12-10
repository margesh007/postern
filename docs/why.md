# Why Postern exists

*Research cut-off: 10 December 2026. Every figure links to its source. Where a source could only be read as a search summary, it says so.*

## Open at the bottom, closed at the top

A Palantir-style deployment is a stack, and the lock-in sits in its upper layers.

| Layer | What it holds | Open format? | Difficulty of leaving |
|---|---|---|---|
| Data | Raw and transformed tables | Yes: Parquet, Iceberg | Low; volume and egress are the constraints |
| Code | Transforms and functions | Open languages, platform-specific APIs | Low to medium; needs a shim |
| Meaning | Object types, links | A user-interface JSON export with an unstable schema; no OWL or RDF | Medium; must be translated |
| Actions | Write-back, validation, side effects | None | High; rebuilt by hand |
| Permissions | Markings, roles, restricted views | None that models lineage propagation | High; the most consequential if wrong |
| Apps | Low-code applications | None found | Very high; a rewrite |
| AI logic | Logic graphs, agent prompts and tools | Metadata only | Very high |
| People | Vendor engineers on site | n/a | High; know-how leaves with them |
| Contract | Multi-year agreements, short retrieval windows | n/a | Sets the timetable for everything else |

Sources for the platform rows: Palantir's [interoperability documentation](https://www.palantir.com/docs/foundry/architecture-center/interoperability) (data in open formats by default), its [ontology export documentation](https://www.palantir.com/docs/foundry/ontology-manager/export-import/) (users "should not depend on the exported JSON schema as it may change over time"), and its [agent API documentation](https://www.palantir.com/docs/foundry/api/v2/aip-agents-v2-resources/agents/get-agent/) (a preview endpoint returning metadata, not prompts).

The fair reading is that both sides are right about different layers. Palantir is right that the data is open. Its critics are right that the meaning, logic and permissions are not. Constellation Research's Larry Dignan calls ontology "a gentler form of lock-in" and writes that "enterprises need to avoid owning the data and renting the systems that give it meaning for AI" ([Constellation Research](https://www.constellationr.com/insights/news/data-ontology-kinder-gentler-form-lock)).

## Public exits and refusals

| Case | Outcome | Source |
|---|---|---|
| NHS England Federated Data Platform | Not cut short; Palantir's contract to end in 2029, "a bridge, not the destination"; formal procurement of a replacement from the second half of 2027, expected to take 18 months | [The Next Web](https://thenextweb.com/news/uk-to-end-palantirs-nhs-data-platform-contract-in-2029-not-now) |
| North Rhine-Westphalia police | Replacing Palantir with Celonis; Palantir runs until October 2027 | [Anadolu](https://aa.com.tr/en/europe/german-police-in-western-state-to-replace-us-based-palantir-with-domestic-software/4137826) |
| German domestic intelligence (BfV) | Bought ChapsVision ArgonOS instead of Palantir | [heise](https://heise.de/-11293717) |
| Bundeswehr | Excluded Palantir from a planned military cloud; vendor staff operating systems "out of the question" | [Anadolu](https://aa.com.tr/en/europe/german-army-excludes-us-tech-firm-palantir-from-cloud-project-over-data-security-concerns/3921703) |
| French domestic intelligence (DGSI) | Moving to ChapsVision; the vendor estimates 12 to 18 months | [tech.eu](https://tech.eu/2026/07/29/we-are-a-very-different-company-to-palantir-says-its-discreet-french-replacement/) |
| Swiss army | Rejected Palantir five times, three of them over control of data | [Swissinfo](https://swissinfo.ch/eng/best-of-srg-content/swiss-army-rejected-us-tech-firm-palantir-on-five-occasions/92238602) |
| NYPD (2017) | Left for an in-house system; the dispute was over exported analysis, not raw data | [BuzzFeed News](https://www.buzzfeednews.com/article/williamalden/theres-a-fight-brewing-between-the-nypd-and-silicon-valley) |

Two absences stand out. In none of these cases did a neutral third party assess, extract or verify what could be moved: the incumbent kept running, the replacement vendor did the migration, or the customer built its own. And none published a total cost of leaving. That is the gap Postern is built for, but it also means demand for a neutral tool is inferred from these cases, not proven.

## Rules that ask organisations to prove they could leave

| Rule | What it asks | Source |
|---|---|---|
| EU DORA Art. 28(8), with RTS 2024/1773 (applies from 17 January 2025) | Documented, tested, periodically reviewed exit strategies for ICT services supporting critical or important functions | [DORA](https://eur-lex.europa.eu/eli/reg/2022/2554/oj), [RTS](https://eur-lex.europa.eu/eli/reg_del/2024/1773/oj) |
| PRA SS2/21 (UK banks and insurers) | Stressed and non-stressed exit plans for material outsourcing | [Bank of England](https://www.bankofengland.co.uk/prudential-regulation/publication/2021/march/outsourcing-and-third-party-risk-management-ss) |
| RBI IT Outsourcing Master Direction (from 1 October 2023) | "A clear exit strategy" and cloud exit plans for Indian banks and NBFCs | [RBI](https://www.rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=12486) |
| UK Sourcing Playbook (updated 5 November 2026) | Contracts should require an exit plan; data warranted back in specified formats | [GOV.UK](https://www.gov.uk/government/publications/the-sourcing-and-consultancy-playbooks/the-sourcing-playbook-html) |
| EU Data Act Chapter VI | Cloud switching rights; from 12 January 2027 providers may no longer charge switching fees (early-termination fees are treated separately). Whether it covers a vendor-hosted ontology platform, and whether "metadata" includes ontology and permissions, is untested | [Regulation 2023/2854](https://eur-lex.europa.eu/eli/reg/2023/2854/oj) |

The DORA and PRA texts were not re-read for this summary; the links point to the official texts.

## Dates to watch

| Date | Event |
|---|---|
| January 2027 | NHS FDP replacement market engagement begins ([NHS England](https://www.england.nhs.uk/digitaltechnology/nhs-federated-data-platform/security-privacy/contract-explainer/)) |
| 12 January 2027 | EU Data Act switching-charge ban takes full effect |
| October 2027 | North Rhine-Westphalia's Palantir contract ends |
| Second half of 2027 | NHS FDP formal re-procurement, expected to take about 18 months |
| 2029 | NHS FDP contract ends ([The Next Web](https://thenextweb.com/news/uk-to-end-palantirs-nhs-data-platform-contract-in-2029-not-now)); the UK MOD's three-year Palantir agreement, which started on 1 April 2026, runs out ([The Register](https://www.theregister.com/2026/01/28/mod_palantir_deal/)) |

## A correction

Some coverage describes a £24.9m NHS England contract as the cost of "managing an exit from Palantir". It was not. It was a 12-month "Palantir Foundry Transition & Exit Contract" (June 2023 to June 2024) awarded to Palantir to move its own Covid-era products onto the then-planned Federated Data Platform ([HSJ](https://www.hsj.co.uk/technology-and-innovation/palantir-awarded-25m-nhse-deal-to-transition-to-federated-data-platform/7035035.article); [Digital Health](https://www.digitalhealth.net/2023/06/nhs-england-awards-25-million-contract-to-palantir-to-transition-to-fdp/)). No public figure for the cost of leaving Palantir was found.
