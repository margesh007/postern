"""Lineage as OpenLineage run events, one COMPLETE event per transform.

The events describe the shape of the pipeline graph, so it can be loaded into
an OpenLineage consumer such as Marquez, OpenMetadata or DataHub. They do not
claim that a run happened: the event time is the assessment date.
"""

from __future__ import annotations

import json
import uuid

from .. import __version__
from .. import model as m
from ..names import Names

SPEC = "https://openlineage.io/spec/2-0-2/OpenLineage.json#/$defs/RunEvent"


def events(estate: m.Estate, names: Names) -> str:
    namespace = f"postern://{names.slug}"
    producer = f"urn:postern:{__version__}"
    when = f"{estate.assessed_on.isoformat()}T00:00:00Z"
    lines = []
    for tf in sorted(estate.transforms, key=lambda t: t.id):
        event = {
            "eventType": "COMPLETE",
            "eventTime": when,
            "producer": producer,
            "schemaURL": SPEC,
            "run": {"runId": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{namespace}/{tf.id}"))},
            "job": {"namespace": namespace, "name": tf.id},
            "inputs": [{"namespace": namespace, "name": ds} for ds in tf.inputs],
            "outputs": [{"namespace": namespace, "name": ds} for ds in tf.outputs],
        }
        lines.append(json.dumps(event, ensure_ascii=False, sort_keys=True))
    return "\n".join(lines) + ("\n" if lines else "")
