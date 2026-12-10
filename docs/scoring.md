# How Postern scores exit readiness

Postern scores how ready an estate is to leave its platform. The score is a **published heuristic**, not an industry standard, a certification or an audit opinion. Its job is to make dependence visible, to show where it comes from, and to let the same estate be compared from one quarter to the next. The rules below are exactly what `src/postern/scoring.py` does; a change to either must change both, with a test.

## From assets to one number

1. Every asset in the manifest gets a score from 0 to 100, with the reasons that produced it. Scores are clamped to 0 to 100 and rounded to whole numbers.
2. A layer's score is the plain average of its assets' scores. A layer with no assets (for example, an estate with no AI) is "n/a" and left out.
3. The overall score is the weighted average of the layers that have a score, using the weights below, re-normalised over the layers present.

| Layer | Weight | Assets in it |
|---|---:|---|
| Data | 10 | datasets |
| Code | 10 | transforms |
| Meaning (ontology) | 15 | object types and link types |
| Actions and business logic | 10 | action types |
| Permissions and markings | 20 | markings and groups |
| Apps | 10 | apps |
| AI logic and agents | 10 | AI assets |
| People and know-how | 5 | the `people` section |
| Contract | 10 | the `contract` section |

Permissions weigh most because a mistake there is the most consequential thing that can happen after a move: data reaches people who should not see it, or the people who need it lose access.

| Overall score | Band |
|---|---|
| 80 to 100 | Ready to leave |
| 60 to 79 | Leavable with work |
| 40 to 59 | Dependent |
| 0 to 39 | Locked in |

An asset scoring **below 50** is a **gap**; below **25** the gap is **blocking**, otherwise **major**. Each gap names what would be lost, a rough rebuild size (S, M or L) and what to do about it.

## Asset rules

### Datasets

| Format | Base | | Export path | Multiplier |
|---|---:|---|---|---:|
| iceberg, parquet | 100 | | documented-api | 1.0 |
| delta | 95 | | manual | 0.7 |
| csv | 85 | | none | 0.2 |
| proprietary | 35 | | | |
| unknown | 20 | | | |

Score = base × multiplier. Dataset-level markings are noted in the reasons: file formats do not carry them, so Postern exports them as policies instead. Rebuild size is L when there is no export path, otherwise M.

### Transforms

Start from the language: python 90, sql 90, java 85, visual (a low-code pipeline builder) 35, unknown 20. Then:

- source only inside the platform (not in git): × 0.6
- uses platform-specific APIs that need a compatibility shim: −20
- incremental (its semantics must be re-implemented and re-tested): −10

### Object types

Start at 100. Then:

- no description: −15
- no backing dataset recorded: −25
- platform-specific property types (geopoint, geoshape, media, timeseries, vector): −10 for each distinct type, at most −30

### Link types

100, or 70 for a many-to-many link with no join dataset recorded.

### Action types

Start at 50. Logic documented and visible: +25. No side effects: +15; otherwise −10 for each side effect, at most −30. Rebuild size is M when the logic is visible, otherwise L.

### Markings

Start at 75. A marking that propagates through lineage: −30, because every derived dataset needs the label recomputed. No group cleared for it: −15. The reasons also report how many assets carry the marking after propagation.

### Groups

85, or 50 if the group uses row-level rules that the manifest cannot describe.

### Apps

| Builder | Source exportable | Score |
|---|---|---:|
| code | yes | 80 |
| code | no | 45 |
| low-code or unknown | yes | 40 |
| low-code | no | 10 |
| unknown | no | 5 |

The number of users is shown in the reasons but does not change the score.

### AI assets

Start at 20. Prompts and tool bindings exportable: +35. Has evaluations: +20. Model self-hosted or open-weight: +25.

### People

With no vendor engineers embedded: 70. Otherwise 70 × internal ÷ (internal + vendor). Written runbooks: +30.

### Contract

| Post-termination retrieval window | Points |
|---|---:|
| 180 days or more | 30 |
| 90 to 179 days | 20 |
| 30 to 89 days | 10 |
| under 30 days, or not recorded | 0 |

Then: exit clause +20; exit plan tested +25; data ownership stated +10, disputed +3, silent 0; ownership of logic and ontology stated +15, disputed +5, silent 0.

The report also shows the days left in the contract term on the assessment date.

## Known limits

- The score is only as good as the manifest. An estate described optimistically will score optimistically.
- Plain averages treat a small dataset and a large one alike. Size and user counts are shown, not weighted.
- The thresholds and weights are judgement. They are stated here so they can be argued with.
