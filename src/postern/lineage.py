"""Lineage and marking propagation.

Mandatory markings on many platforms flow from a source dataset to everything
derived from it. File formats drop that rule, so Postern recomputes it: the
result is the set of markings each dataset, object type and action type must
carry in the destination system.
"""

from __future__ import annotations

from . import model as m


def effective_markings(estate: m.Estate) -> dict[str, frozenset[str]]:
    propagating = {mk.id for mk in estate.markings if mk.propagates}
    labels: dict[str, set[str]] = {ds.id: set(ds.markings) for ds in estate.datasets}

    # Fixed point: repeat until nothing changes, which also handles cycles.
    changed = True
    while changed:
        changed = False
        for tf in sorted(estate.transforms, key=lambda t: t.id):
            inherited = set()
            for source in tf.inputs:
                inherited |= labels[source] & propagating
            for target in tf.outputs:
                missing = inherited - labels[target]
                if missing:
                    labels[target] |= missing
                    changed = True

    for ot in estate.object_types:
        own = set(ot.markings)
        if ot.backing_dataset:
            own |= labels[ot.backing_dataset] & propagating
        labels[ot.id] = own
    for at in estate.action_types:
        labels[at.id] = set(labels[at.object_type])
    return {asset_id: frozenset(found) for asset_id, found in labels.items()}


def inherited_only(estate: m.Estate, asset_id: str, effective: dict[str, frozenset[str]]) -> frozenset[str]:
    item = estate.get(asset_id)
    direct = set(getattr(item, "markings", ()))
    return frozenset(effective[asset_id] - direct)
