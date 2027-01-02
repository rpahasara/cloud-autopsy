"""Synthetic parts for ``ca-adapter-protocol/0.5``: two invented providers, a credential issuer and an executor.

Everything here runs in the test process. There is no provider, endpoint, credential, process or network. The issuer
invents its references and the session attributes, which are fixture values of their own and never a copy of a binding,
so that a wrong account can be represented. They show nothing about real credentials.
"""

import copy
import itertools
import json
import re
import sys
import threading
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from cloud_autopsy.contracts import canonical  # noqa: E402
from cloud_autopsy.core import errors as E  # noqa: E402
from cloud_autopsy.core import identity as I  # noqa: E402
from cloud_autopsy.core import invocation_v5 as L  # noqa: E402
from cloud_autopsy.core import protocol_v2 as P2  # noqa: E402
from cloud_autopsy.core import protocol_v3 as P3  # noqa: E402
from cloud_autopsy.core import protocol_v5 as P5  # noqa: E402
from cloud_autopsy.core import registry_v3 as R3  # noqa: E402

VECTOR_DIR = REPO / "src" / "cloud_autopsy" / "core" / "vectors"


def vector(name):
    return json.loads((VECTOR_DIR / name).read_text(encoding="ascii"))


VECTORS = vector("ca-invocation-0.5.json")
LIFECYCLE = vector("ca-invocation-lifecycle-0.5.json")
REGISTRY_DOCS = {k: vector(name) for k, name in VECTORS["registries"].items()}
MANIFEST_DOCS = {k: vector(name) for k, name in VECTORS["manifests"].items()}
REGISTRIES = {k: R3.from_document(doc) for k, doc in REGISTRY_DOCS.items()}
MANIFESTS = {k: P5.decode_manifest(doc, REGISTRIES[k]) for k, doc in MANIFEST_DOCS.items()}
BINDINGS = {k: I.Binding.from_record(doc) for k, doc in VECTORS["bindings"].items()}
TENANT, BINDING_ID = BINDINGS["alpha"].tenant_id, BINDINGS["alpha"].binding_id
OTHER_TENANT = "00000000-0000-4000-8000-0000000000f1"
JOB_ID, OTHER_JOB = "00000000-0000-4000-8000-0000000000a1", "00000000-0000-4000-8000-0000000000a2"
BUCKET, NODE, NETWORK, GROUP = "alpha.store.bucket", "alpha.compute.node", "alpha.net.network", "alpha.compute.group"
ARCHIVE, TASK = "beta.store.archive", "beta.run.task"
OWNED = {"alpha": BUCKET, "beta": ARCHIVE}
LIST = {BUCKET: "alpha.list_buckets", NODE: "alpha.list_nodes", NETWORK: "alpha.list_networks",
        GROUP: "alpha.list_groups", ARCHIVE: "beta.list_archives", TASK: "beta.list_tasks"}
AUDIT = "alpha.audit_log"
RULE = "acquisition-scoped/0.1"
WINDOW = {"start_raw": "2026-01-01T08:00:00Z", "end_raw": "2026-01-01T10:00:00Z"}
FIELDS = {BUCKET: {"Name", "Zone"}, NODE: {"NodeId", "NetworkId"}, NETWORK: {"NetworkId"},
          GROUP: {"Name", "CreatedAt"}, ARCHIVE: {"Name", "Zone"}, TASK: {"TaskId"}}


def sessions(binding):
    """What a correct synthetic session of ``binding`` looks like; spelled per provider, as an issuer observes it."""
    return {"alpha": {"owner": "owner-0001", "partition": "synthetic"},
            "beta": {"organisation": "org-01", "project": "project-01", "partition": "synthetic"}}[binding.provider]


class Profile(P5.ProviderProfileV5):
    """A trusted synthetic profile. ``allow`` makes it admit every change, edge and event, so that a test shows what
    the protocol refuses by itself. Attributes can be changed to represent a profile that changes after opening."""

    def __init__(self, name, allow=False, binding=None):
        self.provider, self.allow, self.binding = name, allow, binding
        self.rules = {k: tuple(v) for k, v in VECTORS["host_identity_rules"][name].items()}
        m = MANIFESTS[name]
        self.configuration = (m.adapter_id, m.adapter_version, m.digest, REGISTRIES[name].document_digest)
        self.edges, self.calls, self.seen, self.admit = None, [], [], None

    def for_binding(self, binding):
        if binding.provider != self.provider:
            raise ValueError("other provider")
        bound = copy.copy(self)
        bound.binding, bound.calls, bound.seen = binding, self.calls, self.seen
        return bound

    def bound_scope(self):
        return self.binding.scope if self.binding else None

    def bound_partition(self):
        return self.binding.partition if self.binding else None

    def trusted_configuration(self):
        self.calls.append("configuration")
        return self.configuration

    def host_identity(self, type_key):
        return self.rules.get(type_key)

    def admits_session(self, binding, session):
        self.calls.append("session")
        if self.admit is not None:
            return self.admit
        want = {"alpha": {"owner": binding.scope[0], "partition": binding.partition},
                "beta": {"organisation": binding.scope[0], "project": binding.scope[1],
                         "partition": binding.partition}}[self.provider]
        return session == want

    def conforms(self, type_key, native):
        self.calls.append("conforms")
        self.seen.append(native)
        return set(native) == FIELDS[type_key]

    def admits_resource(self, type_key, operation, native):
        return operation == LIST[type_key]

    def derive(self, objects):
        if self.edges is not None:
            return copy.deepcopy(self.edges)
        return [edge(NODE, n["NodeId"], "in_network", NETWORK, uid=n["NetworkId"])
                for t, n in objects if t == NODE]

    def admits_change(self, type_key, operation, native):
        return self.allow

    def state_supports(self, type_key, change, effect, resource_native):
        return self.allow

    def admits_event(self, source, operation, service, name, outcome):
        return self.allow

    def event_conforms(self, source, native):
        return self.allow

    def event_id_pattern(self, id_scheme):
        return re.compile(r"ev-[0-9]{1,8}")

    def occurrence_kinds(self, source):
        return ("alpha.audit.event_time",)

    def change_semantics(self, source, service, name, outcome):
        types = (NODE, BUCKET)
        return frozenset((t, c, e) for t in types for c in ("added", "deleted", "modified")
                         for e in ("requested", "transitioned")) if self.allow else frozenset()

    def car_target_native(self, type_key, native_id):
        return self.allow


def edge(source_type, source_uid, name, target_type, uid=None, car=None):
    target = {"type": target_type, "car": car} if car is not None else \
        {"type": target_type, "uid": uid, "name": None, "namespace": None}
    return {"name": name, "source": {"type": source_type, "uid": source_uid}, "target": target, "basis": "observed",
            "evidence": "networkId"}


def event(key="e1", number=1):
    return {"event_key": key, "operation": AUDIT, "scope": ["owner-0001", "zone-a"], "native": {},
            "provider_event": {"id_scheme": "alpha.audit.event_id", "id": f"ev-{number}", "status": "present"},
            "api": {"service": "compute", "name": "Create", "outcome": "accepted"},
            "time": {"occurred": {"raw": "2026-01-01T09:00:00Z", "timestamp_kind": "alpha.audit.event_time"},
                     "recorded": None, "observed": {"lower_ms": 1767258000000, "upper_ms": 1767258000001}},
            "actor": {"availability": "unavailable", "attribution": None, "kind": "unknown", "principal": None,
                      "issuer": None, "via_service": False}, "provenance": {"page": 1, "position": 0}}


def change(type_key, native, operation=AUDIT, event_key="e1", effect="requested"):
    return {"type": type_key, "operation": operation, "event_key": event_key, "change": "added", "effect": effect,
            "basis": "observed", "segment": 0, "sequence": 1, "state_version": None, "native": native}


# --------------------------------------------------------------------------------------------- jobs and results

def grant(binding, types=None):
    return P2.ClusterGrant(binding.tenant_id, binding.binding_id,
                           frozenset(types or MANIFESTS[binding.provider].to_document()["resource_types"]))


def job(types=(BUCKET,), caps=("inventory",), name=None, binding=None, job_id=JOB_ID, limits=None, mode="scan",
        manifest=None, registry=None, ops=None, **more):
    """An authorized 0.5 job. ``caps`` are requested for every type that declares operations for them."""
    name = name or types[0].split(".")[0]
    b = binding or BINDINGS[name]
    declared = MANIFEST_DOCS[name]["capabilities"]
    requested = [{"type": t, "capability": c} for t in sorted(types) for c in sorted(caps)
                 if c == "inventory" or declared[t][c]]
    if ops is None:
        ops = sorted({LIST[t] for t in types} | {o for r in requested for o in declared[r["type"]][r["capability"]]})
    watch = mode == "watch"
    return P5.authorize_job(manifest or MANIFESTS[name], registry or REGISTRIES[name], b, job_id, sorted(types), ops,
                            requested, (), limits, acquisition_scope="cluster", mode=mode,
                            watch_window_ms=1000 if watch else 0, grant=grant(b),
                            time_window=WINDOW if watch else None, **more)


def bucket(name="ca-synthetic-a", zone="zone-a", type_key=BUCKET):
    return {"type": type_key, "operation": LIST[type_key], "native": {"Name": name, "Zone": zone}}


def archive(name="ca-synthetic-a"):
    return bucket(name, "zone-b", ARCHIVE)


def node(n=1, network="net-1"):
    return {"type": NODE, "operation": LIST[NODE], "native": {"NodeId": f"node-{n}", "NetworkId": network}}


def result(document, resources=(), status="complete", outcome=None, gaps=(), coverage=None, **more):
    """A well-formed 0.5 result for a job document, as an adapter would print it."""
    outcome = outcome or {"complete": ("complete", "full_scan"), "partial": ("partial", "full_scan"),
                          "failed": None}[status]
    if coverage is None:
        coverage = [] if outcome is None else [
            dict(c, sub_scope=None, outcome=outcome[0], basis=outcome[1]) for c in document["requested_capabilities"]]
    gaps = list(gaps) or ([] if status == "complete" else
                          [{"type": None, "sub_scope": None, "capability": None, "reason": "timeout"}])
    doc = {"contract_version": P5.PROTOCOL_VERSION, "kind": "result", "status": status,
           "resources": list(resources), "coverage": coverage, "gaps": gaps, "changes": [], "relationships": [],
           "events": [], "principals": [], "diagnostics": dict.fromkeys(P3.DIAGNOSTICS, 0),
           "refusals": dict.fromkeys(P3.REFUSAL_CODES, 0)}
    doc.update({k: document[k] for k in ("job_id", "tenant_id", "binding_id", "adapter_id", "adapter_version",
                                         "manifest_digest")})
    return dict(doc, **more)


def encode(doc):
    return canonical.canonical_bytes(doc)


# ------------------------------------------------------------------------------------- synthetic issuer, executor

class SyntheticIssuer(L.CredentialIssuer):
    """Invents one reference per invocation. ``alter`` hooks misrepresent its answers or its release records. With
    ``fixed`` it really issues and releases that one reference, again and again, or what that function gives."""

    def __init__(self, prefix="ref"):
        self.numbers, self.lock = itertools.count(1), threading.Lock()
        self.prefix, self.requests, self.issued, self.log, self.revoked = prefix, [], {}, [], set()
        self.session, self.alter_issue, self.alter_release, self.fixed = None, None, None, None

    def issue(self, request):
        with self.lock:
            number = next(self.numbers)
        self.requests.append(request)
        document = json.loads(request.job_bytes)
        provider = document["adapter_id"].rsplit("-", 1)[1]
        session = sessions(BINDINGS[provider]) if self.session is None else self.session
        answer = L.IssuedCredentials((self.fixed() if callable(self.fixed) else self.fixed) or
                                     f"{self.prefix}-{number:06d}", request.acquisition_id, request.job_digest,
                                     request.tenant_id, session)
        self.issued[request.acquisition_id] = answer
        return self.alter_issue(answer) if self.alter_issue else answer

    def release(self, acquisition_id):
        """Hand the credentials to an executor: recorded first, and refused when they were revoked."""
        answer = self.issued[acquisition_id]
        if answer.reference in self.revoked:
            raise PermissionError("revoked " + answer.reference)
        record = L.ReleaseRecord(answer.reference, acquisition_id, answer.job_digest, answer.tenant_id)
        self.log.append(record)
        return answer.reference

    def releases(self, acquisition_id):
        found = [r for r in self.log if r.acquisition_id == acquisition_id]
        return self.alter_release(found) if self.alter_release else found


class SyntheticExecutor(L.Executor):
    """Runs a Python function in place of an adapter. ``adapter(job document) -> bytes or document``."""

    def __init__(self, issuer, adapter=None):
        self.issuer, self.adapter, self.alter, self.before = issuer, adapter, None, None
        self.requests, self.adapter_inputs = [], []

    def execute(self, request):
        self.requests.append(request)
        if self.before is not None:
            self.before(request)
        reference = self.issuer.release(request.acquisition_id)
        self.adapter_inputs.append(request.job_bytes)
        out = (self.adapter or default_adapter)(json.loads(request.job_bytes))
        done = L.Execution("exited", 0, True, reference, out if isinstance(out, bytes) else encode(out))
        return self.alter(done) if self.alter else done


def default_adapter(document):
    resources = [bucket() if t == BUCKET else archive() if t == ARCHIVE else node() for t in document["resource_types"]
                 if t in (BUCKET, ARCHIVE, NODE)]
    return result(document, resources)


class World:
    """One ledger with its issuer, executors and profiles for both synthetic providers."""

    def __init__(self, allow=False, adapter=None, prefix="ref", profiles=None, **limits):
        self.issuer = SyntheticIssuer(prefix)
        self.executor = SyntheticExecutor(self.issuer, adapter)
        self.profiles = {k: Profile(k, allow) for k in MANIFESTS}
        self.profiles.update(profiles or {})
        self.configurations = [L.AdapterConfiguration(MANIFESTS[k], REGISTRIES[k], self.profiles[k], self.executor)
                               for k in MANIFESTS]
        self.ledger = L.InvocationLedger(self.issuer, self.configurations, **limits)

    def open(self, j=None, binding=None):
        j = j or job()
        b = binding or BINDINGS["beta" if j.to_document()["adapter_id"] == "synthetic-beta" else "alpha"]
        return self.ledger.open_invocation(j.to_document(), b, grant(b))

    def attempt(self, j=None, adapter=None, binding=None):
        """Open and run; returns ``(acquisition_id, output)``, with ``None`` as the output of a failed run."""
        acquisition = self.open(j, binding)
        if adapter is not None:
            self.executor.adapter = adapter if callable(adapter) else lambda _d: adapter
        return acquisition, self.ledger.run(acquisition).output

    def accepted(self, j=None, adapter=None, binding=None):
        return self.ledger.accept(*self.attempt(j, adapter, binding))

    def state(self, acquisition):
        return self.ledger.receipt(acquisition).state


def refusal(fn, *args, **kw):
    """The platform error of a call, or ``None`` when it was not refused."""
    try:
        fn(*args, **kw)
    except E.PlatformError as exc:
        return exc
    return None
