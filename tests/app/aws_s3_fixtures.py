"""Synthetic AWS S3 (``ListBuckets``) fixtures for Stage 3B-2, built in memory. Synthetic data only.

Every identifier and value is invented. Each page and bucket carries **planted canaries** in every member that must not
leave the adapter: owner, creation date, ARN, tokens, request metadata and unknown members. Canary strings contain
``PLANTED``. Member names are those of the SDK-shaped ``ListBuckets`` output.

``SESSION`` is what the synthetic issuer says it observed from the session it issued. It is a fixture value of its own
and is never computed from a binding or a job, so that a session of another account can be represented.
"""

import itertools

import protocol_v5_fixtures as X
from cloud_autopsy.app import aws_profile_s3 as AP
from cloud_autopsy.core import identity as I
from cloud_autopsy.core import invocation_v5 as L
from cloud_autopsy.core import protocol_v2 as P2
from cloud_autopsy.core import protocol_v5 as P5
from cloud_autopsy.worker.adapters.aws_adapter import adapter_s3 as A
from cloud_autopsy.worker.adapters.aws_adapter import specs_s3 as S3
from cloud_autopsy.worker.adapters.aws_adapter import transport as T

ACCOUNT, OTHER, REGION, ELSEWHERE = "111122223333", "444455556666", "us-east-1", "eu-west-1"
SESSION = {"account": "111122223333", "partition": "aws"}
TENANT, OTHER_TENANT, BINDING_ID = X.TENANT, X.OTHER_TENANT, "00000000-0000-4000-8000-0000000000c1"
JOB_ID, OTHER_JOB = X.JOB_ID, X.OTHER_JOB
OWNER = "PLANTED-owner-canonical-id"
CREATED = "2001-02-03T04:05:06.PLANTED"
MISSING = object()
REGISTRY = AP.load_registry()
MANIFEST = AP.load_manifest(REGISTRY)
BUCKET, LIST = S3.BUCKET, S3.LIST_OPERATION


def key(token=None, region=REGION):
    """The exact request key, written out here and not taken from the adapter."""
    return f"s3:ListBuckets?bucket-region={region}&max-buckets=1000&endpoint-region={region}" + \
        ("" if token is None else f"#{token}")


def _put(out, more):
    for name, value in more.items():
        if value is MISSING:
            out.pop(name, None)
        else:
            out[name] = value
    return out


def bucket(name="ca-synthetic-a", region=REGION, **more):
    """One ``Buckets[]`` item; ``MISSING`` removes a member."""
    return _put({"CreationDate": CREATED, "x-unknown": "PLANTED-unknown"},
                {"Name": name, "BucketRegion": region, **more})


def page(items=(), token=None, **more):
    """One response body."""
    out = {"Buckets": list(items), "Owner": {"ID": OWNER, "DisplayName": "PLANTED-display-name"},
           "ResponseMetadata": {"RequestId": "PLANTED-request-id", "HostId": "PLANTED-host-id"}}
    if token is not None:
        out["ContinuationToken"] = token
    return _put(out, dict(more))


def ok(body):
    return {"status": 200, "body": body}


def error(status, code, **headers):
    return {"status": status, "error": code, "headers": headers}


def pages(*groups, region=REGION, **more):
    """Scripted responses for a listing whose pages hold ``groups`` of items, linked by tokens."""
    out, last = {}, len(groups) - 1
    for i, items in enumerate(groups):
        token = None if i == 0 else f"PLANTED-token-{i}"
        out[key(token, region)] = [ok(page(items, None if i == last else f"PLANTED-token-{i + 1}", **more))]
    return out


def bodies(*documents):
    """Scripted responses for complete page bodies. Each one is asked for with the token of the one before it."""
    out, token = {}, None
    for body in documents:
        out.setdefault(key(token), []).append(ok(body))
        token = body.get("ContinuationToken")
    return out


def transport(responses, clock=None):
    return T.FixtureTransport({"fixture_version": T.FIXTURE_VERSION, "synthetic": True, "responses": responses},
                              clock or T.FakeClock())


def binding(account=ACCOUNT, region=REGION, partition="aws", tenant=TENANT, binding_id=BINDING_ID):
    return I.Binding.from_record({"tenant_id": tenant, "binding_id": binding_id, "provider": "aws",
                                  "partition": partition, "scope": [account, region], "sub_scopes": []})


def grant(b):
    return P2.ClusterGrant(b.tenant_id, b.binding_id, frozenset({BUCKET}))


def job(caps=("inventory",), b=None, job_id=JOB_ID, limits=None):
    b = b or binding()
    return P5.authorize_job(MANIFEST, REGISTRY, b, job_id, [BUCKET], [LIST],
                            [{"type": BUCKET, "capability": c} for c in sorted(caps)], (), limits,
                            acquisition_scope="cluster", mode="scan", watch_window_ms=0, grant=grant(b),
                            time_window=None)


def produce(responses, document=None):
    """The adapter alone: ``(document, requests)``."""
    clock = T.FakeClock()
    tr = transport(responses, clock)
    return A.acquire(document or job().to_document(), tr, clock, clock.sleep), tr.requests


class World:
    """One ledger over the trusted S3 configuration, with a synthetic issuer and an executor that runs the adapter."""

    def __init__(self, responses=None, session=None, profile=None, prefix="PLANTED-ref", **limits):
        self.issuer = X.SyntheticIssuer(prefix)
        self.issuer.session = dict(SESSION if session is None else session)
        self.responses, self.requests, self.documents, self.forge = responses or {}, [], [], None
        self.executor = X.SyntheticExecutor(self.issuer, self._adapter)
        self.ledger = L.InvocationLedger(self.issuer, [L.AdapterConfiguration(
            MANIFEST, REGISTRY, profile or AP.PROFILE, self.executor)], **limits)

    def _adapter(self, document):
        doc, requests = produce(self.responses, document)
        self.requests.append(requests)
        self.documents.append(doc)
        return A.encode(doc) if self.forge is None else self.forge(doc)

    def open(self, j=None, b=None):
        b = b or binding()
        return self.ledger.open_invocation((j or job(b=b)).to_document(), b, grant(b))

    def attempt(self, j=None, b=None):
        acquisition = self.open(j, b)
        return acquisition, self.ledger.run(acquisition).output

    def accepted(self, j=None, b=None):
        return self.ledger.accept(*self.attempt(j, b))


def run(responses, j=None, b=None, **kw):
    """Issue, release, acquire, capture and accept: ``(accepted result, adapter document)``."""
    world = World(responses, **kw)
    return world.accepted(j, b).result, world.documents[-1]


def names(accepted):
    return sorted(r.native["Name"] for r in accepted.resources)


def many(count, prefix="ca-synthetic"):
    return [bucket(f"{prefix}-{i:05d}") for i in range(count)]


def split(items, size=1000):
    it = iter(items)
    return list(iter(lambda: list(itertools.islice(it, size)), [])) or [[]]
