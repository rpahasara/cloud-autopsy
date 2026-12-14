"""In-cluster agent foundation for the Kubernetes adapter (CA-MS-05 P6, ING-006). Tier 1: synthetic only.

Responsibilities (one process, one binding):

1. **Configuration** (``ca-k8s-agent-config/0.1``, ``load_config``): the platform URL and its CA, the agent's
   client certificate and key, the agent ID, the cluster API endpoint (``server``, ``ca_file``, ``token_file``)
   and the ``mode``. Unknown fields are refused. Secrets stay in files; the config holds paths only.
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
5. **Failure recovery**: platform errors back off exponentially with full jitter (seeded RNG, injected
   clock), bounded by ``max_backoff_s``; a result that cannot be delivered is retried within the job's
   runtime, then dropped (the platform's lease expires and the job is retried: at-least-once).
6. **Shutdown**: ``stop()`` sets an event; the loop finishes the current step and exits. A job in flight is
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
"""

import http.client
import json
import random
import ssl
import threading
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from ..collector import client as CC
from ..core import protocol_v2 as P2
from ..worker.adapters.k8s_adapter import adapter as KA
from ..worker.adapters.k8s_adapter import continuity as KC

CONFIG_VERSION = "ca-k8s-agent-config/0.1"
MODES = ("loopback", "in_cluster")
ENABLED_MODES = ("loopback",)
MAX_ASSIGNMENT_BYTES = 1_048_576
MAX_REPLY_BYTES = 65_536
USER_AGENT = "cloud-autopsy-k8s-agent/0.1"
CLAIM_PATH = "/v1/agent/assignments/claim"
RESULT_PATH = "/v1/agent/results"
_CONFIG = {"config_version", "agent_id", "mode", "platform", "cluster", "limits"}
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
    p, c, lim = doc["platform"], doc["cluster"], doc["limits"]
    if not (isinstance(p, dict) and set(p) == _PLATFORM and isinstance(c, dict) and set(c) == _CLUSTER
            and isinstance(lim, dict) and set(lim) == _LIMITS):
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
    return AgentConfig(doc["agent_id"], doc["mode"], p["url"], p["ca_file"], p["client_cert_file"],
                       p["client_key_file"], c["server"], c["ca_file"], c["token_file"], lim["max_backoff_s"],
                       lim["max_consecutive_failures"], lim["request_timeout_s"])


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
        status, _ = self._post(RESULT_PATH, result_bytes, MAX_REPLY_BYTES)
        if status not in (200, 202, 409):  # 409: already accepted (an at-least-once redelivery)
            raise AgentError("result_refused")
        return status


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
            result = KA.acquire(job, self.transport, self.clock, self.sleep)
        except (ValueError, KeyError, TypeError):
            result = KA.failed(job, "adapter_error")
        data = KA.encode(result)
        deadline = self.clock() + job["limits"]["max_runtime_ms"]
        while True:
            try:
                self.platform.submit(data)
                self.failures = 0
                self.log.append(("submitted", result["status"]))
                return "done"
            except AgentError as exc:
                self.failures += 1
                self.log.append(("submit_failed", exc.code))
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
            if outcome in ("idle", "error") and not self._stop.is_set():
                self.sleep(self._backoff_ms() if outcome == "error" else 1000)
        self.log.append(("stopped", "shutdown"))
        return "shutdown"


class AgentGateway:
    """Platform-side assignment and result handling for enrolled agents (in-memory; Tier 1 foundation).

    ``enrolled`` maps an agent identity (the verified client-certificate subject) to its trusted binding.
    An agent is handed only jobs of its own binding, and a result is validated with ``protocol_v2`` against
    the job it answers and the trusted provider profile before it is kept. Accepted results are retained
    in memory for the tests; persistence goes through the platform worker's queue transaction.
    """

    def __init__(self, registry, profile, enrolled):
        self.registry, self.profile, self.enrolled = registry, profile, dict(enrolled)
        self.pending = []     # (binding_id, Job)
        self.leased = {}      # job_id -> (agent identity, Job)
        self.accepted = {}    # job_id -> AcceptedResult

    def offer(self, job):
        self.pending.append((job.binding_id, job))

    def claim(self, agent_identity):
        binding = self.enrolled.get(agent_identity)
        if binding is None:
            return 403, None
        for i, (binding_id, job) in enumerate(self.pending):
            if binding_id == binding.binding_id:
                del self.pending[i]
                self.leased[job.job_id] = (agent_identity, job)
                return 200, job.document
        return 204, None

    def submit(self, agent_identity, data):
        binding = self.enrolled.get(agent_identity)
        if binding is None:
            return 403, "agent_not_enrolled"
        try:
            doc = json.loads(data.decode("utf-8"))
            job_id = doc["job_id"]
        except (UnicodeDecodeError, ValueError, KeyError, TypeError):
            return 400, "result_invalid"
        if job_id in self.accepted:
            return 409, "already_accepted"
        lease = self.leased.get(job_id)
        if lease is None or lease[0] != agent_identity:
            return 403, "job_not_assigned"
        try:
            result = P2.decode_result(data, lease[1], self.registry, binding, self.profile)
        except P2.ProtocolError as exc:
            return 422, exc.code
        self.accepted[job_id] = result
        del self.leased[job_id]
        return 202, "accepted"
