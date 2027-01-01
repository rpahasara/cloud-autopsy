"""Relationship derivation for AWS Stage 3A (CA-MS-06). Pure; provisional.

``derive(objects, scope)`` returns every 0.4 edge of the earlier types (``relationships_v4.derive``, unchanged) plus EBS
volume ``attached_to`` EC2 instance, with the existing legacy target form (a plain instance ID).

An edge is derived for each identified attachment entry whose state is ``attaching``, ``attached``, ``detaching`` or
``busy``: the provider lists a current attachment record that names the instance (basis ``declared``). The state stays
in the source projection. A ``detached`` entry states that the attachment ended and gives no edge. Neither does an
entry whose instance was observed in another Availability Zone (``specs_stage3a.zone_conflicts``): the two resources
contradict each other. An instance that was not observed stays a dangling reference, with its edge. An edge never
establishes that the instance exists, that an attach or detach completed, that a file system is mounted, or
connectivity, reachability, health or causation.
"""

from . import relationships as RL
from . import relationships_v4 as RL4
from . import specs_stage3a as S3

S = RL.S
EDGE_STATES = tuple(s for s in S3.ATTACHMENT_STATES if s != S3.ENDED)


def derive(objects, scope, conflicts=None):
    """``conflicts`` (None: those of ``objects``) are the contradicted ``(volume, instance)`` pairs."""
    objects = list(objects)
    conflicts = S3.zone_conflicts(objects) if conflicts is None else conflicts
    edges = RL4.derive(objects, scope)
    for type_key, native in objects:
        if type_key != S3.VOLUME or not isinstance(native, dict):
            continue
        uid, entries = S.text(native.get("VolumeId"), S3.VOLUME_ID), native.get("Attachments")
        if uid is None or not isinstance(entries, list):
            continue
        targets = {S.text(a.get("InstanceId"), S.IDS[S.INSTANCE]) for a in entries
                   if isinstance(a, dict) and a.get("State") in EDGE_STATES}
        edges.extend(RL._edge("attached_to", S3.VOLUME, uid, S.INSTANCE, t, "volume.attachments")
                     for t in sorted(t for t in targets if t is not None and (uid, t) not in conflicts))
    edges.sort(key=lambda e: (e["source"]["type"], e["source"]["uid"], e["name"],
                              e["target"].get("uid") or e["target"].get("car")))
    return edges
