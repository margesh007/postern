import pytest

from postern.lineage import effective_markings
from postern.scoring import BANDS, assess, band

from conftest import build


@pytest.mark.parametrize("score, expected", [(100, "Ready to leave"), (80, "Ready to leave"), (79, "Leavable with work"), (60, "Leavable with work"), (59, "Dependent"), (40, "Dependent"), (39, "Locked in"), (0, "Locked in")])
def test_band_boundaries(score, expected):
    assert band(score) == expected
    assert [b for _, b in BANDS] == ["Ready to leave", "Leavable with work", "Dependent", "Locked in"]


def layer(a, key):
    return next(l for l in a.layers if l.key == key)


def asset(a, asset_id):
    return next(x for l in a.layers for x in l.assets if x.id == asset_id)


def test_minimal_estate_scores_by_hand(minimal):
    a = assess(build(minimal))
    # Datasets: csv 85, parquet 100, parquet 100 -> mean 95
    assert layer(a, "data").score == 95
    # SQL in git with no shim and no incremental logic -> 90
    assert layer(a, "code").score == 90
    # Two fully described object types and one link -> 100
    assert layer(a, "meaning").score == 100
    # Visible logic (+25) and no side effects (+15) on a base of 50 -> 90
    assert layer(a, "actions").score == 90
    # Propagating marking: 75 - 30 = 45; two plain groups at 85 -> mean 71.67
    assert layer(a, "permissions").score == 72
    assert layer(a, "apps").score is None and layer(a, "ai").score is None
    # 70 * 1/2 + 30 for runbooks
    assert layer(a, "people").score == 65
    # 90 days -> 20; exit clause 20; untested 0; data stated 10; logic silent 0
    assert layer(a, "contract").score == 50
    weights = {"data": 10, "code": 10, "meaning": 15, "actions": 10, "permissions": 20, "people": 5, "contract": 10}
    scores = {"data": 95, "code": 90, "meaning": 100, "actions": 90, "permissions": 72, "people": 65, "contract": 50}
    expected = round(sum(scores[k] * w for k, w in weights.items()) / sum(weights.values()))
    assert a.overall == expected
    assert a.runway_days == 365


@pytest.mark.parametrize("days, points", [(None, 0), (0, 0), (29, 0), (30, 10), (89, 10), (90, 20), (179, 20), (180, 30), (3650, 30)])
def test_retrieval_window_thresholds(minimal, days, points):
    minimal["contract"].update(retrieval_days=days, exit_clause=False, data_ownership="silent", logic_ownership="silent")
    assert asset(assess(build(minimal)), "_contract").score == points


def test_people_without_vendor_engineers(minimal):
    minimal["people"] = {"vendor_engineers": 0, "internal_engineers": 0, "runbooks": False}
    assert asset(assess(build(minimal)), "_people").score == 70


def test_gaps_are_flagged_below_fifty(minimal):
    minimal["datasets"][2].update(format="proprietary", export_path="none")
    a = assess(build(minimal))
    gap = next(g for g in a.gaps if g.asset_id == "ds.customers")
    assert gap.severity == "blocking" and gap.rebuild == "L" and gap.lost == "the data itself"
    assert all(g.severity in ("blocking", "major") for g in a.gaps)


def test_scoring_is_deterministic(example):
    first = assess(build(example)).to_dict()
    second = assess(build(example)).to_dict()
    assert first == second


def test_scores_stay_in_range(example):
    for l in assess(build(example)).layers:
        for x in l.assets:
            assert 0 <= x.score <= 100 and x.reasons


def test_markings_propagate_through_lineage_and_cycles(minimal):
    # ds.raw (secret) -> tf.orders -> ds.orders -> object type Order and its action
    marks = effective_markings(build(minimal))
    assert marks["ds.orders"] == {"mk.secret"}
    assert marks["ot.order"] == {"mk.secret"}
    assert marks["at.cancel"] == {"mk.secret"}
    assert marks["ot.customer"] == frozenset()
    # A cycle back into the raw data must terminate.
    minimal["transforms"].append({"id": "tf.loop", "name": "Loop", "language": "sql", "source_control": "git", "platform_specific_apis": False, "incremental": False, "inputs": ["ds.orders"], "outputs": ["ds.raw", "ds.customers"]})
    marks = effective_markings(build(minimal))
    assert marks["ds.customers"] == {"mk.secret"}


def test_non_propagating_markings_stay_put(minimal):
    minimal["markings"][0]["propagates"] = False
    marks = effective_markings(build(minimal))
    assert marks["ds.raw"] == {"mk.secret"} and marks["ds.orders"] == frozenset()
