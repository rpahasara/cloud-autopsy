"""In-cluster agent foundation for the Kubernetes adapter (CA-MS-05 P6, ING-006). Tier 1: synthetic only.

Responsibilities (one process, one binding):

1. **Configuration** (``ca-k8s-agent-config/0.1``, ``load_config``): the platform URL and its CA, the agent's
   client certificate and key, the agent ID, the tenant and binding the agent serves (``binding``), the
   cluster API endpoint (``server``, ``ca_file``, ``token_file``) and the ``mode``. Unknown fields are refused.
   Secrets stay in files; the config holds paths only.
2. **Outbound only.** The agent never listens: it opens client connections to the platform (mutual TLS,
   verified server certificate, TLS 1.2 or later) and to the Kubernetes API (the collector's verified-TLS
   ``HttpsTransport``). There is no server, listener, port or callback in this module.
3. **Scheduling interface** (pull): ``POST /v1/agent/assignments/claim`` returns at most one
   ``ca-adapter-protocol/0.2`` job (HTTP 200) or none (HTTP 204); the agent acquires it through the adapter
   with the live transport and ``POST /v1/agent/results`` the result document. The platform identifies the
   agent by its client certificate, hands it only jobs of its own binding, and validates every result with
   ``protocol_v2`` and the trusted profile before anything is stored (``AgentGateway``).
4. **Bounded transfer**: a claim response is at most ``MAX_ASSIGNMENT_BYTES``; a result at most the job's
   ``max_output_bytes`` (otherwise the adapter itself degrades it to a typed ``limit_reached`` result).
5. **Assignment checks before acquisition** (CA5-GPT-004): every claimed assignment is checked against the
   agent's own tenant and binding and the protocol's shape and bounds (``check_assignment``); a malformed or
   out-of-scope assignment is refused (``assignment_invalid``, ``assignment_out_of_scope``) and nothing is
   acquired or submitted.
6. **Delivery semantics**: ``202`` accepted; ``200`` an identical result was already accepted from this agent
   (an at-least-once redelivery); ``409`` a **different** result was already accepted for the job
   (``result_conflict``, final, never counted as delivered); ``410`` the assignment's lease expired
   (``lease_expired``, final); any other refusal is final too. Only an unreachable platform is retried:
   exponentially with full jitter (seeded RNG, injected clock), bounded by ``max_backoff_s`` and the job's
   runtime, then the result is dropped (the platform's lease expires and the job is retried: at-least-once).
7. **Shutdown**: ``stop()`` sets an event; the loop finishes the current step and exits. A job in flight is
   bounded by its own deadline.

Modes. Only ``loopback`` is implemented and enabled: the platform URL and the cluster API server must be on
the loopback interface (the collector's ``check_server`` boundary stays effective). ``in_cluster`` (service
account token, in-cluster API address, non-loopback platform) is designed (see the CA-MS-05 implementation
record, agent section) and refused here with ``mode_not_authorized``: activating it is a boundary change
for a Tier 2 GO.

Enrolment (design only, not implemented): a one-time, short-lived enrolment token issued to an
authenticated tenant administrator; the agent generates its key locally and submits a CSR with that token
over verified TLS; the platform's enrolment CA issues a short-lived client certificate bound to
(tenant, binding, agent ID); renewal before expiry over the established mTLS channel; revocation by binding.
No enrolment endpoint, CA or registration exists in this milestone; tests use ephemeral test certificates.

``AgentGateway`` is an **in-memory** Tier 1 model of the platform side (assignment, lease and result
handling), not a production gateway: its pending jobs, leases and accepted results live in one process and
are lost on restart. A production gateway would be backed by the PostgreSQL queue's durable leases
(``db.queue.claim``/``complete``, stale-lease refusal at the database), which this milestone does not wire to
agents. What the model does establish is the authorization rule set that such a gateway must keep.
"""

import hashlib
import http.client
import json
import random
import re
import ssl
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from ..collector import client as CC
from ..core import protocol_v2 as P2
from ..worker.adapters.k8s_adapter import adapter as KA
from ..worker.adapters.k8s_adapter import continuity as KC
from ..worker.adapters.k8s_adapter import specs as KS

CONFIG_VERSION = "ca-k8s-agent-config/0.1"
MODES = ("loopback", "in_cluster")
ENABLED_MODES = ("loopback",)
MAX_ASSIGNMENT_BYTES = 1_048_576
MAX_REPLY_BYTES = 65_536
MAX_RESULT_BYTES = P2.P1.CEILINGS["max_output_bytes"]  # the protocol ceiling for one result document
MAX_GATEWAY_PENDING = 10_000
LEASE_MARGIN_MS = 30_000
ADAPTER_ID = "k8s-core"
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.ASCII)
USER_AGENT = "cloud-autopsy-k8s-agent/0.1"
CLAIM_PATH = "/v1/agent/assignments/claim"
RESULT_PATH = "/v1/agent/results"
_CONFIG = {"config_version", "agent_id", "mode", "binding", "platform", "cluster", "limits"}
_BINDING = {"tenant_id", "binding_id"}
_PLATFORM = {"url", "ca_file", "client_cert_file", "client_key_file"}
_CLUSTER = {"server", "ca_file", "token_file"}
_LIMITS = {"max_backoff_s", "max_consecutive_failures", "request_timeout_s"}


class AgentError(Exception):
    """A refused configuration or a failed platform exchange. ``code`` is fixed and safe to log."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class AgentConfig:
    agent_id: str
    mode: str
    tenant_id: str
    binding_id: str
    platform_url: str
    platform_ca_file: str
    client_cert_file: str
    client_key_file: str
    cluster_server: str
    cluster_ca_file: str
    cluster_token_file: str
    max_backoff_s: int
    max_consecutive_failures: int
    request_timeout_s: int


def _loopback_https(url, code):
    try:
        return CC.check_server(url)
    except CC.CollectorError as exc:
        raise AgentError(code if exc.code == "server_not_loopback" else "config_invalid") from None


def load_config(doc):
    """Validate an agent configuration document; refuse every mode but ``loopback``."""
    if not isinstance(doc, dict) or set(doc) != _CONFIG or doc.get("config_version") != CONFIG_VERSION:
        raise AgentError("config_invalid")
    if doc["mode"] not in MODES:
        raise AgentError("config_invalid")
    if doc["mode"] not in ENABLED_MODES:
        raise AgentError("mode_not_authorized")
    p, c, lim, bnd = doc["platform"], doc["cluster"], doc["limits"], doc["binding"]
    if not (isinstance(p, dict) and set(p) == _PLATFORM and isinstance(c, dict) and set(c) == _CLUSTER
            and isinstance(lim, dict) and set(lim) == _LIMITS and isinstance(bnd, dict) and set(bnd) == _BINDING):
        raise AgentError("config_invalid")
    if not all(isinstance(v, str) and UUID.fullmatch(v) for v in bnd.values()):
        raise AgentError("config_invalid")
    if not isinstance(doc["agent_id"], str) or not P2.P1.ADAPTER_ID.fullmatch(doc["agent_id"]):
        raise AgentError("config_invalid")
    if not all(isinstance(v, str) and v for v in list(p.values()) + list(c.values())):
        raise AgentError("config_invalid")
    _loopback_https(p["url"], "platform_not_loopback")
    _loopback_https(c["server"], "cluster_not_loopback")
    bounds = {"max_backoff_s": (1, 3600), "max_consecutive_failures": (1, 1000), "request_timeout_s": (1, 120)}
    for name, (lo, hi) in bounds.items():
        v = lim[name]
        if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
            raise AgentError("config_invalid")
    return AgentConfig(doc["agent_id"], doc["mode"], bnd["tenant_id"], bnd["binding_id"], p["url"], p["ca_file"], p["client_cert_file"],
                       p["client_key_file"], c["server"], c["ca_file"], c["token_file"], lim["max_backoff_s"],
                       lim["max_consecutive_failures"], lim["request_timeout_s"])


_JOB_FIELDS = {"contract_version", "kind", "job_id", "tenant_id", "binding_id", "adapter_id", "resource_types",
               "sub_scopes", "acquisition_scope", "mode", "limits"}


def check_assignment(job, config):
    """Refuse a claimed assignment before any acquisition (CA5-GPT-004). Returns the job; raises ``AgentError``.

    ``assignment_invalid``: not a well-formed, bounded ``ca-adapter-protocol/0.2`` job document.
    ``assignment_out_of_scope``: another tenant, binding or adapter, or a resource type this agent's adapter
    does not declare. The platform has already authorized the job; this is the agent's own boundary, so a
    compromised or misrouted platform reply cannot make the agent acquire outside its binding."""
    if not isinstance(job, dict) or not _JOB_FIELDS <= set(job):
        raise AgentError("assignment_invalid")
    if job["contract_version"] != P2.PROTOCOL_VERSION or job["kind"] != "job":
        raise AgentError("assignment_invalid")
    if not all(isinstance(job[k], str) and UUID.fullmatch(job[k]) for k in ("job_id", "tenant_id", "binding_id")):
        raise AgentError("assignment_invalid")
    types, subs, lim = job["resource_types"], job["sub_scopes"], job["limits"]
    if not (isinstance(types, list) and 1 <= len(types) <= len(KS.SPECS) and all(isinstance(t, str) for t in types)):
        raise AgentError("assignment_invalid")
    if not (isinstance(subs, list) and len(subs) <= 256 and all(isinstance(n, str) and P2.K8S_NAME.fullmatch(n)
                                                                for n in subs)):
        raise AgentError("assignment_invalid")
    if job["acquisition_scope"] not in ("namespaced", "cluster") or job["mode"] not in ("scan", "watch"):
        raise AgentError("assignment_invalid")
    if not isinstance(lim, dict):
        raise AgentError("assignment_invalid")
    for name, ceiling in P2.P1.CEILINGS.items():
        v = lim.get(name)
        if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= ceiling:
            raise AgentError("assignment_invalid")
    if (job["tenant_id"], job["binding_id"]) != (config.tenant_id, config.binding_id):
        raise AgentError("assignment_out_of_scope")
    if job["adapter_id"] != ADAPTER_ID or not set(types) <= set(KS.SPECS):
        raise AgentError("assignment_out_of_scope")
    namespaced = {KS.SPECS[t].namespaced for t in types}
    if (job["acquisition_scope"] == "namespaced") != (namespaced == {True}) or (
            job["acquisition_scope"] == "namespaced" and not subs) or (
            job["acquisition_scope"] == "cluster" and subs):
        raise AgentError("assignment_out_of_scope")
    return job


class CollectorTransport:
    """The adapter transport interface over the collector's verified, loopback-only ``HttpsTransport``.

    The collector transport does not expose response headers, so ``Retry-After`` is not available here and
    the adapter's bounded default wait applies to 429 responses (a recorded CA-MS-05 limitation).
    """

    def __init__(self, https, idle_timeout_s=10.0):
        self._https, self._idle = https, idle_timeout_s

    def get(self, path):
        try:
            status, body = self._https.get(path)
        except CC.CollectorError as exc:
            raise KC.TransportFailure("timeout" if exc.code == "timeout" else "connection") from None
        return status, {}, body

    def watch(self, path):
        try:
            status, stream = self._https.open_stream(path, self._idle)
        except CC.CollectorError as exc:
            raise KC.TransportFailure("timeout" if exc.code == "timeout" else "connection") from None
        return _CollectorWatch(status, stream)


class _CollectorWatch:
    def __init__(self, status, stream):
        self.status, self.headers, self._stream = status, {}, stream

    def next_line(self, max_bytes):
        try:
            line = self._stream.readline(max_bytes + 1)
        except CC.CollectorError as exc:
            raise KC.TransportFailure("idle" if exc.code == "timeout" else "connection") from None
        if not line:
            return None
        if len(line) > max_bytes and not line.endswith(b"\n"):
            raise KC.TransportFailure("too_long")
        return line.rstrip(b"\r\n")

    def close(self):
        if self._stream is not None:
            self._stream.close()


class PlatformClient:
    """Outbound mutual-TLS client to the platform. Never listens; one connection per request."""

    def __init__(self, config):
        self.host, self.port = _loopback_https(config.platform_url, "platform_not_loopback")
        try:
            ctx = ssl.create_default_context(cafile=str(Path(config.platform_ca_file)))
            ctx.load_cert_chain(str(Path(config.client_cert_file)), str(Path(config.client_key_file)))
        except (OSError, ssl.SSLError):
            raise AgentError("credentials_unreadable") from None
        ctx.check_hostname = True
        ctx.verify_mode = ssl.CERT_REQUIRED
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        self._ctx, self._timeout = ctx, config.request_timeout_s

    def __repr__(self):
        return f"PlatformClient({self.host}:{self.port})"

    def _post(self, path, body, limit):
        con = http.client.HTTPSConnection(self.host, self.port, context=self._ctx, timeout=self._timeout)
        try:
            con.request("POST", path, body=body, headers={"Content-Type": "application/json",
                                                          "User-Agent": USER_AGENT})
            response = con.getresponse()
            data = response.read(limit + 1)
        except (TimeoutError, ssl.SSLError, ConnectionError, OSError, http.client.HTTPException):
            raise AgentError("platform_unavailable") from None
        finally:
            con.close()
        if len(data) > limit:
            raise AgentError("platform_reply_too_large")
        return response.status, data

    def claim(self):
        status, data = self._post(CLAIM_PATH, b"{}", MAX_ASSIGNMENT_BYTES)
        if status == 204:
            return None
        if status != 200:
            raise AgentError("platform_refused")
        try:
            job = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise AgentError("assignment_invalid") from None
        if not isinstance(job, dict) or job.get("contract_version") != P2.PROTOCOL_VERSION or job.get("kind") != "job":
            raise AgentError("assignment_invalid")
        return job

    def submit(self, result_bytes):
        """202 accepted, 200 identical duplicate; every other answer is a typed refusal (``AgentError``)."""
        status, _ = self._post(RESULT_PATH, result_bytes, MAX_REPLY_BYTES)
        if status in (200, 202):
            return status
        raise AgentError({409: "result_conflict", 410: "lease_expired", 413: "result_too_large"}
                         .get(status, "result_refused"))


class Agent:
    """The agent loop. ``platform`` has ``claim()``/``submit(bytes)``; ``transport`` is the cluster transport."""

    def __init__(self, config, platform, transport, clock, sleep, seed=0):
        self.config, self.platform, self.transport = config, platform, transport
        self.clock, self.sleep = clock, sleep  # clock(): milliseconds; sleep(ms)
        self._rng = random.Random(seed)
        self._stop = threading.Event()
        self.failures = 0
        self.log = []  # (event, fixed code) pairs only: never job content, tokens or paths

    def stop(self):
        self._stop.set()

    def _backoff_ms(self):
        cap = self.config.max_backoff_s * 1000
        return self._rng.randint(0, min(cap, 1000 * 2 ** min(self.failures, 20)))

    def step(self):
        """One claim / acquire / submit cycle. Returns ``"idle"``, ``"done"`` or ``"error"``."""
        try:
            job = self.platform.claim()
        except AgentError as exc:
            return self._failed(exc.code)
        if job is None:
            self.failures = 0
            self.log.append(("idle", "no_assignment"))
            return "idle"
        try:
            check_assignment(job, self.config)
        except AgentError as exc:
            self.failures += 1  # a platform that keeps sending refused assignments reaches the failure limit
            self.log.append(("assignment_refused", exc.code))
            return "refused"
        try:
            result = KA.acquire(job, self.transport, self.clock, self.sleep)
        except (ValueError, KeyError, TypeError):
            result = KA.failed(job, "adapter_error")
        data = KA.encode(result)
        if len(data) > job["limits"]["max_output_bytes"]:
            data = KA.encode(KA.failed(job, "limit_reached"))
        deadline = self.clock() + job["limits"]["max_runtime_ms"]
        while True:
            try:
                status = self.platform.submit(data)
                self.failures = 0
                self.log.append(("submitted" if status == 202 else "duplicate_confirmed", result["status"]))
                return "done"
            except AgentError as exc:
                self.failures += 1
                self.log.append(("submit_failed", exc.code))
                if exc.code != "platform_unavailable":  # refused by the platform: retrying cannot help
                    self.log.append(("result_rejected", exc.code))
                    return "error"
                wait = self._backoff_ms()
                if self._stop.is_set() or self.clock() + wait >= deadline:
                    self.log.append(("result_dropped", "deadline"))
                    return "error"
                self.sleep(wait)

    def _failed(self, code):
        self.failures += 1
        self.log.append(("claim_failed", code))
        return "error"

    def run(self, max_steps=None):
        """Loop until ``stop()``, ``max_steps`` or too many consecutive failures. Returns the exit reason."""
        steps = 0
        while not self._stop.is_set():
            if max_steps is not None and steps >= max_steps:
                return "max_steps"
            outcome = self.step()
            steps += 1
            if self.failures >= self.config.max_consecutive_failures:
                self.log.append(("stopped", "failure_limit"))
                return "failure_limit"
            if outcome in ("idle", "error", "refused") and not self._stop.is_set():
                self.sleep(1000 if outcome == "idle" else self._backoff_ms())
        self.log.append(("stopped", "shutdown"))
        return "shutdown"


class AgentGateway:
    """Platform-side assignment and result handling for enrolled agents. **In-memory Tier 1 model.**

    ``enrolled`` maps an agent identity (the verified client-certificate subject) to its trusted binding.
    Rules (CA5-GPT-004):

    * an agent is handed only jobs whose tenant **and** binding are its own; a lease lasts the job's
      ``max_runtime_ms`` plus ``LEASE_MARGIN_MS`` and an expired lease returns the job to the pending set;
    * a result is bounded (``MAX_RESULT_BYTES`` before parsing, the job's ``max_output_bytes`` after), must name
      a well-formed job ID, must come from the agent holding a current lease, and is validated with
      ``protocol_v2`` against that job and the trusted profile before it is kept;
    * a repeated submission is checked for ownership first: another agent gets ``403``; the same agent with the
      identical document gets ``200 duplicate``; a different document gets ``409 result_conflict``;
    * the pending set is bounded (``max_pending``).

    It is not durable and not a production gateway (see the module docstring).
    """

    def __init__(self, registry, profile, enrolled, clock=None, max_pending=MAX_GATEWAY_PENDING):
        self.registry, self.profile, self.enrolled = registry, profile, dict(enrolled)
        self.clock = clock or (lambda: time.monotonic_ns() // 1_000_000)
        self.max_pending = max_pending
        self.pending = []     # (tenant_id, binding_id, Job)
        self.leased = {}      # job_id -> (agent identity, Job, lease expiry ms)
        self.accepted = {}    # job_id -> AcceptedResult
        self._owners = {}     # job_id -> (agent identity, sha256 of the accepted document)

    def offer(self, job):
        if len(self.pending) >= self.max_pending:
            raise ValueError("gateway_full")
        self.pending.append((job.tenant_id, job.binding_id, job))

    def _reclaim(self):
        now = self.clock()
        for job_id, (_agent, job, expires) in list(self.leased.items()):
            if expires <= now:
                del self.leased[job_id]
                self.pending.insert(0, (job.tenant_id, job.binding_id, job))

    def claim(self, agent_identity):
        binding = self.enrolled.get(agent_identity)
        if binding is None:
            return 403, None
        self._reclaim()
        for i, (tenant_id, binding_id, job) in enumerate(self.pending):
            if (tenant_id, binding_id) == (binding.tenant_id, binding.binding_id):
                del self.pending[i]
                expires = self.clock() + job.document["limits"]["max_runtime_ms"] + LEASE_MARGIN_MS
                self.leased[job.job_id] = (agent_identity, job, expires)
                return 200, job.document
        return 204, None

    def submit(self, agent_identity, data):
        binding = self.enrolled.get(agent_identity)
        if binding is None:
            return 403, "agent_not_enrolled"
        if not isinstance(data, (bytes, bytearray)) or len(data) > MAX_RESULT_BYTES:
            return 413, "result_too_large"
        try:
            doc = json.loads(bytes(data).decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return 400, "result_invalid"
        job_id = doc.get("job_id") if isinstance(doc, dict) else None
        if not isinstance(job_id, str) or not UUID.fullmatch(job_id):
            return 400, "result_invalid"
        digest = hashlib.sha256(bytes(data)).hexdigest()
        if job_id in self._owners:
            owner, accepted_digest = self._owners[job_id]
            if owner != agent_identity:
                return 403, "job_not_assigned"
            return (200, "duplicate") if digest == accepted_digest else (409, "result_conflict")
        lease = self.leased.get(job_id)
        if lease is None or lease[0] != agent_identity:
            return 403, "job_not_assigned"
        if lease[2] <= self.clock():
            self._reclaim()
            return 410, "lease_expired"
        job = lease[1]
        if len(data) > job.document["limits"]["max_output_bytes"]:
            return 413, "result_too_large"
        try:
            result = P2.decode_result(bytes(data), job, self.registry, binding, self.profile)
        except P2.ProtocolError as exc:
            return 422, exc.code
        self.accepted[job_id] = result
        self._owners[job_id] = (agent_identity, digest)
        del self.leased[job_id]
        return 202, "accepted"
