"""Invocation ledger for ``ca-adapter-protocol/0.5``: a result is accepted only through the run that produced it.

Provisional; synthetic evidence only; in memory only; connected to no runtime, worker, broker or storage.

Two attempts of one job share every identifier in a result. The ledger therefore keeps one entry per invocation and
links its parts itself: the exact job, the credential references, the session and the captured bytes. No function
takes a result together with a job, a record, a reference or an executor, and none registers bytes as captured.

**Trust root.** Issuer and adapter table are fixed when the ledger is constructed. Whoever does
that is trusted, and so are the issuer and the executors. An executor that returns foreign bytes cannot be noticed.

**Lifecycle.** ``open_invocation`` authorizes the job and fixes every input. ``run`` asks the issuer for credentials,
lets the trusted profile judge the session, and only then starts the executor, once. After a clean end it fixes digest
and size of the output before anything parses it. ``accept`` checks the association again, compares the offered bytes
with the captured ones, and only then parses them. A broken association rejects the invocation whatever bytes are
offered.

    opened -> running -> captured -> accepted | rejected          opened | running -> failed

A state never goes back. Any refusal, error or interruption before capture ends in ``failed``. Parallel invocations of
one job are allowed and independent: which attempt counts for the job is decided by the job lease, not here.

**Credential references.** The *expected* reference is the issuer's own answer, kept before the executor starts. Job,
binding, adapter and result hold none. It is compared with the issuer's later release record and with the executor's
own record of what it used. This finds a mix-up between invocations. It does not find an issuer and an executor that
are wrong in the same way, and it does not say what a credential gives access to.

**What acceptance establishes.** These bytes were the output of this invocation for exactly this job. It does **not**
establish that a provider was called, or that the bytes are fresh: an adapter can print what it stored earlier. A
digest or a repeated identifier would not show that either. ``Receipt.acquisition_authenticity`` is ``unverified``,
and ``coverage_verified`` of every result is false.

**Receipts** are host metadata, kept apart from the adapter-visible result. They are not accepted as input anywhere,
and the ledger has no export or import. Replay works while the process and the entry exist. Durable receipts, and one
accepted result per acquisition in storage, are open (CA-MS-08).
"""

import hashlib
import re
import threading
import uuid
from dataclasses import dataclass, field
from types import MappingProxyType

from . import errors as E
from . import identity as I
from . import protocol_v2 as P2
from . import protocol_v5 as P5
from .errors import PlatformError

CAPTURE_ALGORITHM = "ca-host-capture-sha256/0.1"
AUTHENTICITY = "unverified"
OPENED, RUNNING, CAPTURED, ACCEPTED, REJECTED, FAILED = STATES = (
    "opened", "running", "captured", "accepted", "rejected", "failed")
TRANSITIONS = frozenset({(OPENED, RUNNING), (OPENED, FAILED), (RUNNING, CAPTURED), (RUNNING, FAILED),
                         (CAPTURED, ACCEPTED), (CAPTURED, REJECTED)})
FINAL_STATES = frozenset({ACCEPTED, REJECTED, FAILED})
# Why an invocation has no acceptable output, and the protocol gap reason of the platform's own failed result. The
# execution statuses are those of the process runtime. No gap reason claims a cause that was not observed.
EXECUTION_FAILURES = ("timeout", "output_limit", "spawn_failed", "orphaned_output", "isolation_unavailable",
                      "workdir_limit")
FAILURE_GAPS = MappingProxyType(dict(
    dict.fromkeys(EXECUTION_FAILURES, "adapter_error"), timeout="timeout", output_limit="limit_reached",
    workdir_limit="limit_reached", exit_nonzero="adapter_error", cleanup_failed="adapter_error",
    execution_invalid="adapter_error", executor_error="adapter_error", credentials_refused="adapter_error",
    release_unknown="adapter_error", session_refused="adapter_error", interrupted="adapter_error",
    rejected="adapter_error"))
MAX_ENTRIES = 1024         # PROVISIONAL: live entries
MAX_INVOCATIONS = 65_536   # PROVISIONAL: invocations ever opened; removal does not give any back
MAX_SESSION_ATTRIBUTES = 16
MAX_SESSION_TEXT = 256

REFERENCE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/+=@-]{0,255}", re.ASCII)
SESSION_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}", re.ASCII)


# ------------------------------------------------------------------------------- what issuer and executor exchange

@dataclass(frozen=True)
class IssueRequest:
    """What the ledger asks the trusted issuer for. ``job_bytes`` is the exact authorized job."""
    acquisition_id: str
    job_digest: str
    tenant_id: str
    job_bytes: bytes = field(repr=False)


@dataclass(frozen=True)
class IssuedCredentials:
    """The issuer's answer. ``session`` is what the issuer observed of the session itself, never a copy of the
    binding. No secret is in it."""
    reference: str = field(repr=False)
    acquisition_id: str
    job_digest: str
    tenant_id: str
    session: dict = field(repr=False)


@dataclass(frozen=True)
class ReleaseRecord:
    """The issuer's record that it handed the credentials of ``reference`` to an invocation."""
    reference: str = field(repr=False)
    acquisition_id: str
    job_digest: str
    tenant_id: str


@dataclass(frozen=True)
class ExecutionRequest:
    """What the executor gets. It fetches the credentials from the issuer by ``acquisition_id`` and is not told which
    reference the ledger expects. Only ``job_bytes`` may reach the adapter."""
    acquisition_id: str
    job_digest: str
    tenant_id: str
    max_runtime_ms: int
    max_output_bytes: int
    job_bytes: bytes = field(repr=False)


@dataclass(frozen=True)
class Execution:
    """The executor's own record of one run. ``used_reference`` is the reference it gave to the process, or ``None``."""
    status: str
    exit_code: object
    workdir_removed: bool
    used_reference: object = field(repr=False)
    output: bytes = field(repr=False)


class CredentialIssuer:
    """Trusted interface. ``releases`` returns every release recorded for one invocation, in order."""

    def issue(self, request):
        raise NotImplementedError

    def releases(self, acquisition_id):
        raise NotImplementedError


class Executor:
    """Trusted interface: run one adapter once and report what happened."""

    def execute(self, request):
        raise NotImplementedError


@dataclass(frozen=True)
class AdapterConfiguration:
    """One row of the ledger's fixed table: everything trusted about one adapter version."""
    manifest: P5.Manifest
    registry: object
    profile: P5.ProviderProfileV5
    executor: Executor = field(repr=False)


# ------------------------------------------------------------------------------------- what the ledger returns

@dataclass(frozen=True)
class Receipt:
    """Trusted host metadata of one invocation. It is not part of any result, and no function accepts one."""
    acquisition_id: str
    job_digest: str
    state: str
    result_digest: object                        # None unless output was captured
    result_size: object
    credential_reference: object = field(repr=False)
    failure: object
    acquisition_authenticity: str = field(default=AUTHENTICITY, init=False)


@dataclass(frozen=True)
class AcceptedAcquisition:
    """An accepted result and, kept apart from it, the receipt of the invocation it came from."""
    result: object
    receipt: Receipt


@dataclass(frozen=True)
class PlatformFailure:
    """The platform's own failed result for an invocation without acceptable output. No adapter byte is in it."""
    result: object
    receipt: Receipt
    origin: str = field(default="platform", init=False)


@dataclass(frozen=True)
class RunOutcome:
    """``output`` is the captured bytes in state ``captured`` and ``None`` in state ``failed``."""
    acquisition_id: str
    state: str
    failure: object
    output: object = field(repr=False)


@dataclass(frozen=True)
class _Inputs:
    """Everything fixed at opening."""
    job: P5.Job
    binding: I.Binding
    grant: object
    configuration: AdapterConfiguration
    profile: P5.ProviderProfileV5
    declared: tuple


_UNEXPECTED = (P5.P3.Refusal, E.RESULT_INVALID, "shape_invalid: the result could not be validated", "shape_invalid")


class _Entry:
    __slots__ = ("inputs", "state", "claim", "issued", "releases", "used", "digest", "size", "failure", "refusal",
                 "verdict")

    def __init__(self, inputs):
        self.inputs, self.state, self.claim = inputs, OPENED, None
        self.issued = self.used = self.digest = self.size = self.failure = self.refusal = self.verdict = None
        self.releases = ()


def _refuse(detail):
    """A fixed text only: never a reference, a digest, an identifier or a byte of a result."""
    return P5.P3._refuse(E.RESULT_JOB_MISMATCH, "binding_inconsistent", detail)


def _capture_digest(data):
    return CAPTURE_ALGORITHM + ":" + hashlib.sha256(data).hexdigest()


def _plain(value, pattern):
    return type(value) is str and pattern.fullmatch(value) is not None


def _session(value):
    """The session attributes as sorted pairs, or ``None`` when they are not a small map of plain text."""
    if type(value) is not dict or not 1 <= len(value) <= MAX_SESSION_ATTRIBUTES:
        return None
    for name, text in value.items():
        if not _plain(name, SESSION_NAME) or type(text) is not str or not 1 <= len(text) <= MAX_SESSION_TEXT or \
                not text.isprintable():
            return None
    return tuple(sorted(value.items()))


def _grant(grant):
    if grant is None:
        return None
    if type(grant) is not P2.ClusterGrant:
        raise P5.P3._refuse(E.JOB_NOT_AUTHORIZED, "shape_invalid", "a cluster grant is trusted configuration")
    try:
        types = frozenset(grant.resource_types)
    except TypeError:
        types = None
    if types is None:
        raise P5.P3._refuse(E.JOB_NOT_AUTHORIZED, "shape_invalid", "a cluster grant names a set of types")
    return P2.ClusterGrant(grant.tenant_id, grant.binding_id, types)


class InvocationLedger:
    """See the module text. Every public method is safe to call from several threads."""

    __slots__ = ("_issuer", "_table", "_max_entries", "_max_invocations", "_lock", "_entries", "_used_ids",
                 "_used_references", "_job_digests")

    def __setattr__(self, name, value):
        if hasattr(self, name):
            raise AttributeError("the parts of a ledger are fixed at construction")
        object.__setattr__(self, name, value)

    def __init__(self, issuer, configurations, *, max_entries=MAX_ENTRIES, max_invocations=MAX_INVOCATIONS):
        if not isinstance(issuer, CredentialIssuer):
            raise TypeError("a trusted credential issuer is required")
        table = {}
        for row in configurations:
            if type(row) is not AdapterConfiguration or type(row.manifest) is not P5.Manifest or \
                    not isinstance(row.profile, P5.ProviderProfileV5) or not isinstance(row.executor, Executor):
                raise TypeError("a ledger configuration is an AdapterConfiguration of trusted 0.5 parts")
            P5.decode_manifest(row.manifest.to_document(), row.registry)  # the manifest belongs to this registry
            key = (row.manifest.adapter_id, row.manifest.adapter_version)
            if key in table:
                raise ValueError("an adapter version is configured twice")
            table[key] = row
        for value in (max_entries, max_invocations):
            if type(value) is not int or value < 1:
                raise ValueError("ledger limits are positive integers")
        self._issuer, self._table = issuer, MappingProxyType(table)
        self._max_entries, self._max_invocations = max_entries, max_invocations
        self._lock = threading.Lock()
        self._entries = {}
        # These outlive a removed entry, so nothing in them can be used a second time.
        self._used_ids, self._used_references, self._job_digests = set(), set(), {}

    # ---------------------------------------------------------------------------------------------- open

    def open_invocation(self, job_document, binding, grant=None):
        """Authorize one invocation of ``job_document`` and fix every input. Returns its new ``acquisition_id``."""
        key = tuple(job_document.get(n) for n in ("adapter_id", "adapter_version")) \
            if isinstance(job_document, dict) else None
        row = self._table.get(key) if key is not None and all(type(v) is str for v in key) else None
        if row is None:
            raise P5.P3._refuse(E.JOB_NOT_AUTHORIZED, "binding_inconsistent", "no trusted configuration for the job")
        if type(binding) is not I.Binding:
            raise P5.P3._refuse(E.JOB_NOT_AUTHORIZED, "binding_inconsistent", "a trusted binding is required")
        grant = _grant(grant)
        job = P5.decode_job(job_document, row.manifest, row.registry, binding, grant=grant)
        profile, refusal = self._outcome(row.profile.for_binding, binding)
        if refusal is None:
            declared, refusal = self._outcome(P5.trusted_boundary, job, row.manifest, row.registry, binding, profile)
        if refusal is not None:
            raise self._again(refusal) if refusal is not _UNEXPECTED else \
                P5.P3._refuse(E.JOB_NOT_AUTHORIZED, "binding_inconsistent",
                              "the binding does not fit its provider profile")
        inputs = _Inputs(job, binding, grant, row, profile, declared)
        new = str(uuid.uuid4())
        with self._lock:
            if len(self._entries) >= self._max_entries or len(self._used_ids) >= self._max_invocations:
                raise P5.P3._refuse(E.JOB_NOT_AUTHORIZED, "limit_exceeded", "the invocation ledger is full")
            if new in self._used_ids:
                raise P5.P3._refuse(E.JOB_NOT_AUTHORIZED, "binding_inconsistent", "acquisition identifier is not new")
            if self._job_digests.get((job.tenant_id, job.job_id), job.digest) != job.digest:
                raise P5.P3._refuse(E.JOB_NOT_AUTHORIZED, "binding_inconsistent",
                                    "the job identifier already names another configuration")
            self._used_ids.add(new)
            self._job_digests[(job.tenant_id, job.job_id)] = job.digest
            self._entries[new] = _Entry(inputs)
        return new

    # ----------------------------------------------------------------------------------------------- run

    def run(self, acquisition_id):
        """Issue, check, execute once and capture. A failure is reported as an outcome; it is never an output."""
        entry, claim = None, object()
        try:
            with self._lock:
                entry = self._find(acquisition_id)
                if entry.state != OPENED or entry.claim is not None:
                    raise _refuse("the invocation was already run")
                entry.claim = claim
            failure = self._credentials(acquisition_id, entry)
            if failure is None:
                with self._lock:
                    self._move(entry, RUNNING)
                failure, output = self._execute(acquisition_id, entry)
            if failure is not None:
                return self._fail(acquisition_id, entry, failure)
            return RunOutcome(acquisition_id, CAPTURED, None, output)
        finally:
            # An interruption, or an error nothing above expected, never leaves an entry that could still be captured.
            with self._lock:
                if entry is not None and entry.claim is claim and entry.state in (OPENED, RUNNING):
                    entry.failure = "interrupted"
                    self._move(entry, FAILED)

    def _credentials(self, acquisition_id, entry):
        job = entry.inputs.job
        try:
            issued = self._issuer.issue(IssueRequest(acquisition_id, job.digest, job.tenant_id, job.encoded))
        except Exception:  # noqa: BLE001 - the issuer's text may hold a secret: it is neither kept nor shown
            return "credentials_refused"
        if type(issued) is not IssuedCredentials or not _plain(issued.reference, REFERENCE):
            return "credentials_refused"
        with self._lock:
            known = issued.reference in self._used_references
            self._used_references.add(issued.reference)
        if known or not self._names(issued, acquisition_id, job):
            return "credentials_refused"  # one reference serves one invocation, also after a removal or a mix-up
        session = _session(issued.session)
        entry.issued = (issued.reference, session)
        return None if self._admitted(entry) else "session_refused"

    @staticmethod
    def _names(record, acquisition_id, job):
        stated = (record.acquisition_id, record.job_digest, record.tenant_id)
        return all(type(v) is str for v in stated) and stated == (acquisition_id, job.digest, job.tenant_id)

    @staticmethod
    def _admitted(entry):
        session = entry.issued[1]
        if session is None:
            return False
        try:
            return entry.inputs.profile.admits_session(entry.inputs.binding, dict(session)) is True
        except MemoryError:
            raise  # says nothing about the session
        except Exception:  # noqa: BLE001 - a profile that cannot judge a session does not admit it
            return False

    def _execute(self, acquisition_id, entry):
        """``(failure, None)``, or ``(None, output)`` after the entry was moved to ``captured``."""
        job = entry.inputs.job
        limits = job.to_document()["limits"]
        request = ExecutionRequest(acquisition_id, job.digest, job.tenant_id, limits["max_runtime_ms"],
                                   limits["max_output_bytes"], job.encoded)
        done, raised = None, False
        try:
            done = entry.inputs.configuration.executor.execute(request)
        except Exception:  # noqa: BLE001 - see above
            raised = True
        finally:  # also when the run is interrupted
            releases = self._reserve(acquisition_id, done)
        if raised:
            return "executor_error", None
        if type(done) is not Execution or type(done.status) is not str or type(done.output) is not bytes:
            return "execution_invalid", None
        if done.status != "exited":
            return (done.status if done.status in EXECUTION_FAILURES else "execution_invalid"), None
        if type(done.exit_code) is not int or done.exit_code != 0:
            return "exit_nonzero", None
        if done.workdir_removed is not True:
            return "cleanup_failed", None
        if len(done.output) > limits["max_output_bytes"]:
            return "output_limit", None
        if releases is None:
            return "release_unknown", None
        digest, size = _capture_digest(done.output), len(done.output)
        with self._lock:
            entry.digest, entry.size, entry.releases, entry.used = digest, size, releases, done.used_reference
            self._move(entry, CAPTURED)
        return None, done.output

    def _reserve(self, acquisition_id, done):
        """The issuer's release records, or ``None`` when it gives none. Whatever was released to this run or used by
        it is never accepted for another invocation, also when this run failed or used the wrong reference."""
        try:
            releases = tuple(self._issuer.releases(acquisition_id))
        except Exception:  # noqa: BLE001 - see above
            releases = None
        found = [r.reference for r in releases or () if type(r) is ReleaseRecord]
        found += [done.used_reference] if type(done) is Execution else []
        with self._lock:
            self._used_references.update(r for r in found if _plain(r, REFERENCE))
        return releases

    def _fail(self, acquisition_id, entry, failure):
        with self._lock:
            entry.failure = failure
            self._move(entry, FAILED)
        return RunOutcome(acquisition_id, FAILED, failure, None)

    # -------------------------------------------------------------------------------------------- accept

    def accept(self, acquisition_id, data):
        """Accept ``data`` only as the captured output of this invocation. The same call gives the same answer for as
        long as the entry exists. Other bytes are refused and change nothing."""
        with self._lock:
            entry = self._find(acquisition_id)
            if entry.state not in (CAPTURED, ACCEPTED, REJECTED):
                raise _refuse("the invocation has no captured output")
            refusal = entry.refusal
        if refusal is not None:
            raise self._again(refusal)
        # The order is part of the contract: association, trusted configuration and session, bytes; only then parsing.
        self._decide(entry, self._association, acquisition_id, entry)
        if type(data) is not bytes or len(data) != entry.size or _capture_digest(data) != entry.digest:
            raise _refuse("the bytes are not the captured output of this invocation")
        i = entry.inputs
        accepted = self._decide(entry, P5._accept, data, i.job, i.configuration.manifest, i.configuration.registry,
                                i.binding, i.grant, i.profile, i.declared, acquisition_id)
        verdict = hashlib.sha256(repr(accepted).encode("utf-8", "backslashreplace")).digest()
        with self._lock:
            if self._find(acquisition_id) is entry and entry.state == CAPTURED:
                entry.verdict = verdict
                self._move(entry, ACCEPTED)
            if entry.state == REJECTED:  # decided by another thread in the meantime
                raise self._again(entry.refusal)
            if entry.verdict != verdict:
                raise _refuse("the result differs from the one this invocation was decided with")
            return AcceptedAcquisition(accepted, self._receipt(acquisition_id, entry))

    def _decide(self, entry, check, *args):
        """One deciding check: whatever it raises rejects a captured invocation, without showing any content."""
        value, refusal = self._outcome(check, *args)
        if refusal is not None:
            self._reject(entry, refusal)
            raise self._again(refusal)
        return value

    @staticmethod
    def _outcome(call, *args):
        """``(value, None)`` or ``(None, refusal)``. A refusal is kept as plain values and raised again elsewhere: the
        original exception leads, through its context, to the bytes that were refused. Running out of memory is no
        verdict about anything and passes through."""
        try:
            return call(*args), None
        except MemoryError:
            raise
        except PlatformError as exc:
            return None, (type(exc), exc.code, exc.detail, getattr(exc, "reason", None))
        except Exception:  # noqa: BLE001 - nothing a result or a profile provokes may escape with its content
            return None, _UNEXPECTED

    def _association(self, acquisition_id, entry):
        """The credential references, the trusted configuration and the session, before any byte is looked at."""
        job, expected = entry.inputs.job, entry.issued[0]
        if len(entry.releases) != 1 or type(entry.releases[0]) is not ReleaseRecord:
            raise _refuse("credentials were not released exactly once to this invocation")
        release = entry.releases[0]
        if not self._names(release, acquisition_id, job):
            raise _refuse("the release names another invocation")
        if type(release.reference) is not str or release.reference != expected:
            raise _refuse("released and issued credential reference differ")
        if type(entry.used) is not str or entry.used != expected:
            raise _refuse("used and issued credential reference differ")
        i = entry.inputs
        if P5.trusted_boundary(job, i.configuration.manifest, i.configuration.registry, i.binding,
                               i.profile) != i.declared:
            raise _refuse("the trusted profile changed after the invocation was opened")
        if not self._admitted(entry):
            raise _refuse("the trusted profile does not admit the session")

    def _reject(self, entry, refusal):
        """The first verdict stands. A later refusal of an accepted entry is reported and changes nothing."""
        with self._lock:
            if entry.state == CAPTURED:
                entry.refusal, entry.failure = refusal, "rejected"
                self._move(entry, REJECTED)

    @staticmethod
    def _again(refusal):
        kind, code, detail, reason = refusal
        if reason is None:
            return kind(code, detail)
        return P5.P3._refuse(code, reason, detail[len(reason) + 2:])  # the detail of a refusal starts with its reason

    # ------------------------------------------------------------------------------------------- reading

    def failure(self, acquisition_id):
        """The platform's own failed result of a ``failed`` or ``rejected`` invocation; the same on every call."""
        with self._lock:
            entry = self._find(acquisition_id)
            if entry.state not in (FAILED, REJECTED):
                raise _refuse("the invocation has not failed")
            receipt = self._receipt(acquisition_id, entry, with_result=False)
            return PlatformFailure(P5._platform_failed(entry.inputs.job, FAILURE_GAPS[entry.failure]), receipt)

    def receipt(self, acquisition_id):
        with self._lock:
            return self._receipt(acquisition_id, self._find(acquisition_id))

    def remove(self, acquisition_id):
        """Forget a finished invocation. Its identifier, its reference and its job's configuration stay reserved."""
        with self._lock:
            if self._find(acquisition_id).state not in FINAL_STATES:
                raise _refuse("the invocation is not finished")
            del self._entries[acquisition_id]

    @staticmethod
    def _receipt(acquisition_id, entry, with_result=True):
        with_result = with_result and entry.state in (CAPTURED, ACCEPTED, REJECTED)
        return Receipt(acquisition_id, entry.inputs.job.digest, entry.state, entry.digest if with_result else None,
                       entry.size if with_result else None, entry.issued[0] if entry.issued else None, entry.failure)

    # -------------------------------------------------------------------------------------- lock is held

    def _find(self, acquisition_id):
        entry = self._entries.get(acquisition_id) if type(acquisition_id) is str else None
        if entry is None:
            raise _refuse("the invocation is not known to this ledger")
        return entry

    @staticmethod
    def _move(entry, state):
        if (entry.state, state) not in TRANSITIONS:
            raise AssertionError("an invocation never leaves its order of states")
        entry.state = state
