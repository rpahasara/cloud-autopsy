"""Shared synthetic setup for the CA-MS-05 Kubernetes adapter tests. Synthetic data only."""

import copy
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for extra in (REPO / "src", REPO / "tools"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from cloud_autopsy.app import k8s_profile as KP  # noqa: E402
from cloud_autopsy.core import identity as I  # noqa: E402
from cloud_autopsy.core import protocol_v2 as P2  # noqa: E402
from cloud_autopsy.worker.adapters.k8s_adapter import adapter as A  # noqa: E402
from cloud_autopsy.worker.adapters.k8s_adapter import continuity as C  # noqa: E402
from cloud_autopsy.worker.adapters.k8s_adapter import fixtures as F  # noqa: E402
from cloud_autopsy.worker.adapters.k8s_adapter import specs as S  # noqa: E402

TENANT = "11111111-1111-4111-8111-111111111111"
OTHER_TENANT = "99999999-9999-4999-8999-999999999999"
BINDING_ID = "22222222-2222-4222-8222-222222222222"
JOB_ID = "33333333-3333-4333-8333-333333333333"
CLUSTER = ("c1a55e00-0000-4000-8000-000000000001",)
REGISTRY = KP.load_registry()
MANIFEST = KP.load_manifest(REGISTRY)
PROFILE = KP.PROFILE
NAMESPACED_TYPES = tuple(sorted(t for t, s in S.SPECS.items() if s.namespaced))
POD, NODE, SVC, PVC = "k8s.core.pod", "k8s.core.node", "k8s.core.service", "k8s.core.persistentVolumeClaim"
DEP, RS, STS, DS = "k8s.apps.deployment", "k8s.apps.replicaSet", "k8s.apps.statefulSet", "k8s.apps.daemonSet"
JOB, ING, HPA = "k8s.batch.job", "k8s.networking.ingress", "k8s.autoscaling.horizontalPodAutoscaler"


def binding(tenant=TENANT, binding_id=BINDING_ID, partition="fixture-synthetic", subs=("team-a", "team-b")):
    return I.Binding(tenant, binding_id, "k8s", partition, CLUSTER, frozenset(subs))


def ops_for(types, mode):
    ops = []
    for t in types:
        s = S.SPECS[t]
        ops.append(s.list_operation)
        if mode == "watch":
            ops.append(s.watch_operation)
    return ops


def job(types, subs=("team-a",), mode="scan", window=0, scope="namespaced", grant=None, b=None, limits=None,
        job_id=JOB_ID):
    b = b or binding()
    return P2.authorize_job(MANIFEST, REGISTRY, b, job_id, types, ops_for(types, mode), subs,
                            limits=limits, acquisition_scope=scope, mode=mode, watch_window_ms=window, grant=grant)


def grant(b=None, types=(NODE,)):
    b = b or binding()
    return P2.ClusterGrant(b.tenant_id, b.binding_id, frozenset(types))


def acquire(fixture_doc, j, limits=None):
    """Run the adapter in-process against a fixture; returns (result document, transport)."""
    clock = F.FakeClock()
    transport = F.FixtureTransport(fixture_doc, clock)
    return A.acquire(j.document, transport, clock, clock.sleep, limits=limits), transport


def validate(doc, j, b=None):
    return P2.validate_result(json.loads(json.dumps(doc)), j, REGISTRY, b or binding(), PROFILE)


def scenario(name):
    import k8s_fixtures  # tools/k8s_fixtures.py
    return k8s_fixtures.SCENARIOS[name]()


def team(ns="team-a", rv="1000"):
    import k8s_fixtures
    return k8s_fixtures.team(ns, rv)


def clone(value):
    return copy.deepcopy(value)
