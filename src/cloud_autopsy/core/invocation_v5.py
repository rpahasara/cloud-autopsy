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
    opened | captured -> abandoned

A state never goes back. Any refusal, error or interruption before capture ends in ``failed``. Parallel invocations of
one job are allowed and independent: which attempt counts for the job is decided by the job lease, not here.

``rejected`` means that the captured output cannot be accepted: the evidence is invalid, the association is broken, or
the trusted boundary could not be validated. ``Receipt.rejection`` says which. ``abandoned`` is the host's own
decision. None of them is evidence that the provider failed, and neither is a platform-made failure.

**Giving up.** ``abandon`` ends an invocation that was opened but not run, or whose captured output is not wanted or
was lost. An invocation that is being executed cannot be abandoned: there is no cancellation here. ``unfinished``
lists what is left, also an invocation whose opening was interrupted before its identifier reached the caller.

**Credential references.** The *expected* reference is the issuer's own answer, kept before the executor starts. Job,
binding, adapter and result hold none. It is compared with the issuer's later release record and with the executor's
own record of what it used. This finds a mix-up between invocations. It does not find an issuer and an executor that
are wrong in the same way, and it does not say what a credential gives access to.

**One reference serves one invocation.** Every reference the ledger learns of is used up for good, whether it was
issued, released or used. Before the issuer is asked, and again before the executor starts, the ledger notes that an
answer is due. Only a legible answer clears the note; ``None`` from ``issue`` says that nothing was issued. An
interruption, an exception, or an answer that is not legible leaves it: a reference may then have been issued or used
that the ledger does not know. Nothing in the issuer interface can tell afterwards what it was. Therefore

* this ledger starts no further executor. ``run`` is refused, and ``unaccounted`` names the invocations at fault;
* captured output is still accepted if its own reference was issued before the gap, and rejected otherwise.

There is no way to continue with the same ledger. A new one knows none of the used references and identifiers.

A reference that turns up in the records of a run that was under way when the same reference was issued to another
invocation rejects that one too: which of them had it first cannot be told. An acceptance is never taken back, also
not when an older run that was still under way turns out to have used the same reference.

Every public method may be called from several threads, and from the issuer, executor and profile. None may be called
from a signal handler, which could interrupt the thread that holds the lock.

**What acceptance establishes.** These bytes were the output of this invocation for exactly this job. It does **not**
establish that a provider was called, or that the bytes are fresh: an adapter can print what it stored earlier. A
digest or a repeated identifier would not show that either. ``Receipt.acquisition_authenticity`` is ``unverified``,
and ``coverage_verified`` of every result is false.

**Receipts** are host metadata, kept apart from the adapter-visible result. They are not accepted as input anywhere,
and the ledger has no export or import. Replay works while the process and the entry exist. Durable receipts, and one
accepted result per acquisition in storage, are open (CA-MS-08).
"""

import hashlib
import itertools
import re
import threading
import uuid
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import NamedTuple

from . import errors as E
from . import identity as I
from . import protocol_v2 as P2
from . import protocol_v5 as P5
from .errors import PlatformError

CAPTURE_ALGORITHM = "ca-host-capture-sha256/0.1"
AUTHENTICITY = "unverified"
OPENED, RUNNING, CAPTURED, ACCEPTED, REJECTED, FAILED, ABANDONED = STATES = (
    "opened", "running", "captured", "accepted", "rejected", "failed", "abandoned")
TRANSITIONS = frozenset({(OPENED, RUNNING), (OPENED, FAILED), (RUNNING, CAPTURED), (RUNNING, FAILED),
                         (CAPTURED, ACCEPTED), (CAPTURED, REJECTED), (OPENED, ABANDONED), (CAPTURED, ABANDONED)})
FINAL_STATES = frozenset({ACCEPTED, REJECTED, FAILED, ABANDONED})
# Why captured output was rejected. The last one covers every check that could not be completed.
EVIDENCE_INVALID, ASSOCIATION_BROKEN, BOUNDARY_FAILED = REJECTIONS = (
    "evidence_invalid", "association_broken", "boundary_failed")
# Why an invocation has no acceptable output, and the protocol gap reason of the platform's own failed result. The
# execution statuses are those of the process runtime. ``adapter_error`` is the least specific reason the protocol has;
# none of the reasons that describe a provider is ever used. The receipt holds the exact cause.
EXECUTION_FAILURES = ("timeout", "output_limit", "spawn_failed", "orphaned_output", "isolation_unavailable",
                      "workdir_limit")
FAILURE_GAPS = MappingProxyType(dict(
    dict.fromkeys(EXECUTION_FAILURES, "adapter_error"), timeout="timeout", output_limit="limit_reached",
    workdir_limit="limit_reached", exit_nonzero="adapter_error", cleanup_failed="adapter_error",
    execution_invalid="adapter_error", executor_error="adapter_error", credentials_refused="adapter_error",
    reference_unaccounted="adapter_error", release_unknown="adapter_error", session_refused="adapter_error",
    interrupted="adapter_error", rejected="adapter_error", abandoned="adapter_error"))
MAX_ENTRIES = 1024         # PROVISIONAL: live entries
MAX_INVOCATIONS = 65_536   # PROVISIONAL: invocations ever opened; removal does not give any back
MAX_REFERENCES = 131_072   # PROVISIONAL: credential references ever used up; removal does not give any back
MAX_RELEASES = 16          # PROVISIONAL: release records read for one invocation; one is correct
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
    """Trusted interface. ``releases`` returns every release recorded for one invocation, in order. The ledger reads
    them once, after the run, and no more than ``MAX_RELEASES`` of them.

    ``issue`` returns ``IssuedCredentials``, or ``None`` when nothing was issued. An exception does not say whether
    something was issued, and neither does any other answer: the ledger then starts no further executor."""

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
    rejection: object = None                     # one of REJECTIONS in state ``rejected``
    acquisition_authenticity: str = field(default=AUTHENTICITY, init=False)


@dataclass(frozen=True)
class AcceptedAcquisition:
    """An accepted result and, kept apart from it, the receipt of the invocation it came from."""
    result: object
    receipt: Receipt


@dataclass(frozen=True)
class PlatformFailure:
    """The platform's own failed result for an invocation without acceptable output. No adapter byte is in it, and it
    is no evidence about the provider."""
    result: object
    receipt: Receipt
    origin: str = field(default="platform", init=False)
    provider_failure: str = field(default="not_established", init=False)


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


class _Refused(NamedTuple):
    """A refusal as plain values. ``undecided``: it is about the trusted boundary, not about the evidence."""
    kind: type
    code: str
    detail: str
    reason: object
    undecided: bool


_UNEXPECTED = _Refused(P5.P3.Refusal, E.RESULT_INVALID, "shape_invalid: the result could not be validated",
                       "shape_invalid", True)


class _Capture(NamedTuple):
    digest: str
    size: int
    releases: tuple
    used: object


class _Status(NamedTuple):
    """Replaced as a whole, so that an interruption never leaves a state without what belongs to it."""
    state: str = OPENED
    failure: object = None
    refusal: object = None
    rejection: object = None
    capture: object = None


class _Entry:
    """``busy`` is held for exactly as long as the one run of the invocation is under way, whatever ends it. ``since``
    and ``received`` are positions in the order of events: when the last answer became due, and when the reference
    of this invocation was recorded. ``lost``: an answer came and was not legible."""
    __slots__ = ("inputs", "status", "claimed", "busy", "since", "received", "lost", "issued", "contested", "verdict")

    def __init__(self, inputs):
        self.inputs, self.status, self.claimed, self.busy = inputs, _Status(), False, threading.Lock()
        self.issued = self.verdict = None
        self.since = self.received = 0
        self.lost = self.contested = False

    @property
    def state(self):
        return self.status.state


def _refuse(detail):
    """A fixed text only: never a reference, a digest, an identifier or a byte of a result."""
    return P5.P3._refuse(E.RESULT_JOB_MISMATCH, "binding_inconsistent", detail)


def _capture_digest(data):
    return CAPTURE_ALGORITHM + ":" + hashlib.sha256(data).hexdigest()


def _plain(value, pattern):
    return type(value) is str and pattern.fullmatch(value) is not None


def _legible(record):
    return type(record) is ReleaseRecord and _plain(record.reference, REFERENCE) and all(
        type(v) is str and len(v) <= MAX_SESSION_TEXT
        for v in (record.acquisition_id, record.job_digest, record.tenant_id))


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

    __slots__ = ("_issuer", "_table", "_max_entries", "_max_invocations", "_max_references", "_lock",
                 "_entries", "_used_ids", "_used_references", "_job_digests", "_unsettled", "_order")

    def __setattr__(self, name, value):
        if hasattr(self, name):
            raise AttributeError("the parts of a ledger are fixed at construction")
        object.__setattr__(self, name, value)

    def __init__(self, issuer, configurations, *, max_entries=MAX_ENTRIES, max_invocations=MAX_INVOCATIONS,
                 max_references=MAX_REFERENCES):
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
        for value in (max_entries, max_invocations, max_references):
            if type(value) is not int or value < 1:
                raise ValueError("ledger limits are positive integers")
        self._issuer, self._table = issuer, MappingProxyType(table)
        self._max_entries, self._max_invocations, self._max_references = max_entries, max_invocations, max_references
        self._lock = threading.Lock()
        self._entries = {}
        # These outlive a removed entry, so nothing in them can be used a second time. A reference maps to the
        # invocation it was issued to, if any.
        self._used_ids, self._used_references, self._job_digests = set(), {}, {}
        self._unsettled = {}  # invocations with an answer of the issuer due or lost, also after their removal
        self._order = itertools.count(1)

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
        profile, refusal = self._outcome(P5._ask, lambda: row.profile.for_binding(binding))
        if refusal is None:
            declared, refusal = self._outcome(P5._trusted_boundary, job, row.manifest, row.registry, binding, profile)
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
            # In this order an interruption can lose an identifier or a place, but never frees one.
            self._used_ids.add(new)
            self._job_digests[(job.tenant_id, job.job_id)] = job.digest
            self._entries[new] = _Entry(inputs)
        return new

    # ----------------------------------------------------------------------------------------------- run

    def run(self, acquisition_id):
        """Issue, check, execute once and capture. A failure is reported as an outcome; it is never an output. After an
        earlier reference was lost, the call is refused and the invocation stays ``opened``."""
        with self._lock:
            entry = self._runnable(acquisition_id)
            if self._gaps():
                raise _refuse("a credential reference of an earlier invocation is unaccounted for")
            if len(self._used_references) >= self._max_references:
                raise P5.P3._refuse(E.JOB_NOT_AUTHORIZED, "limit_exceeded", "the invocation ledger is full")
            entry.claimed = True
        with entry.busy:
            try:
                return self._run(acquisition_id, entry)
            finally:
                # An interruption, or an error nothing above expected, leaves nothing that could still be captured.
                with self._lock:
                    if entry.state in (OPENED, RUNNING):
                        self._move(entry, FAILED, failure="interrupted")

    def _run(self, acquisition_id, entry):
        with self._lock:
            if entry.state != OPENED:
                raise _refuse("the invocation was abandoned")
        failure = self._credentials(acquisition_id, entry)
        if failure is None:
            with self._lock:
                if self._gaps():  # lost since the check in ``run``: it may have been this reference
                    failure = "reference_unaccounted"
                else:
                    entry.since = next(self._order)
                    self._unsettled[acquisition_id] = entry
                    self._move(entry, RUNNING)
        if failure is None:
            failure, output = self._execute(acquisition_id, entry)
        if failure is not None:
            with self._lock:
                self._move(entry, FAILED, failure=failure)
            return RunOutcome(acquisition_id, FAILED, failure, None)
        return RunOutcome(acquisition_id, CAPTURED, None, output)

    def _credentials(self, acquisition_id, entry):
        job = entry.inputs.job
        with self._lock:
            entry.since = next(self._order)
            self._unsettled[acquisition_id] = entry
        try:
            issued, answered = self._issuer.issue(
                IssueRequest(acquisition_id, job.digest, job.tenant_id, job.encoded)), True
        except Exception:  # noqa: BLE001 - the issuer's text may hold a secret: it is neither kept nor shown
            issued, answered = None, False
        legible = type(issued) is IssuedCredentials and _plain(issued.reference, REFERENCE)
        with self._lock:
            fresh = legible and issued.reference not in self._used_references and \
                len(self._used_references) < self._max_references
            if fresh:
                received = next(self._order)
                self._used_references[issued.reference] = acquisition_id
                entry.received = received  # in this order an interruption can leave a gap, but never hide one
            if legible or answered and issued is None:
                del self._unsettled[acquisition_id]
            else:
                entry.lost = True
        if not fresh or not self._names(issued, acquisition_id, job):
            return "credentials_refused"  # one reference serves one invocation, also after a removal or a mix-up
        session = _session(issued.session)
        entry.issued = (issued.reference, session)
        return None if self._admitted(entry) else "session_refused"

    def _gaps(self):
        """Invocations of which an answer of the issuer is lost for good. The lock is held."""
        return [(a, entry) for a, entry in self._unsettled.items()
                if (entry.lost or not entry.busy.locked()) and entry.received <= entry.since]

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
            return P5._guarded(entry.inputs.profile).admits_session(entry.inputs.binding, dict(session)) is True
        except P5._ProfileFailure:  # a profile that cannot judge a session does not admit it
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
            releases = self._reserve(acquisition_id, entry, done)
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
        capture = _Capture(_capture_digest(done.output), len(done.output), releases,
                           done.used_reference if _plain(done.used_reference, REFERENCE) else None)
        with self._lock:
            self._move(entry, CAPTURED, capture=capture)
        return None, done.output

    def _reserve(self, acquisition_id, entry, done):
        """The issuer's release records: ``None`` when it gives none, empty when they are not legible. Every reference
        in them, and the one the executor states, is used up, also when this run failed or used the wrong one."""
        try:
            records = tuple(itertools.islice(self._issuer.releases(acquisition_id), MAX_RELEASES + 1))
        except Exception:  # noqa: BLE001 - see above
            records = None
        found = [r.reference for r in records or () if type(r) is ReleaseRecord and _plain(r.reference, REFERENCE)]
        complete = records is not None and len(found) == len(records) <= MAX_RELEASES
        stated = done.used_reference if type(done) is Execution else None
        if _plain(stated, REFERENCE):
            found.append(stated)
        elif stated is not None:
            complete = False
        with self._lock:
            self._use_up(found, entry)
            if complete:
                del self._unsettled[acquisition_id]
            else:
                entry.lost = True
        return records if records is None or len(records) <= MAX_RELEASES and all(map(_legible, records)) else ()

    def _use_up(self, references, entry):
        """A reference without a place is not lost: it was compared with all others, and a ledger that is full issues
        nothing any more. The lock is held."""
        for reference in references:
            if reference not in self._used_references:
                if len(self._used_references) >= self._max_references:
                    continue
                self._used_references[reference] = None
            other = self._entries.get(self._used_references[reference])
            if other is not None and other is not entry and other.received > entry.since:
                other.contested = True

    # -------------------------------------------------------------------------------------------- accept

    def accept(self, acquisition_id, data):
        """Accept ``data`` only as the captured output of this invocation. The same call gives the same answer for as
        long as the entry exists. Other bytes are refused and change nothing."""
        with self._lock:
            entry = self._find(acquisition_id)
            if entry.state not in (CAPTURED, ACCEPTED, REJECTED):
                raise _refuse("the invocation has no captured output")
            refusal, capture = entry.status.refusal, entry.status.capture
        if refusal is not None:
            raise self._again(refusal)
        # The order is part of the contract: association, trusted configuration and session, bytes; only then parsing.
        self._decide(entry, ASSOCIATION_BROKEN, self._association, acquisition_id, entry, capture)
        self._decide(entry, BOUNDARY_FAILED, self._boundary, entry)
        if type(data) is not bytes or len(data) != capture.size or _capture_digest(data) != capture.digest:
            raise _refuse("the bytes are not the captured output of this invocation")
        i = entry.inputs
        accepted = self._decide(entry, EVIDENCE_INVALID, P5._accept, data, i.job, i.configuration.manifest,
                                i.configuration.registry, i.binding, i.grant, i.profile, i.declared, acquisition_id)
        verdict = hashlib.sha256(repr(accepted).encode("utf-8", "backslashreplace")).digest()
        with self._lock:
            if self._find(acquisition_id) is entry and entry.state == CAPTURED:
                # Once more: the records of another run may have come in while the bytes were validated.
                _none, refusal = self._outcome(self._alone, entry)
                if refusal is None:
                    entry.verdict = verdict
                    self._move(entry, ACCEPTED)
                else:
                    self._move(entry, REJECTED, failure="rejected", refusal=refusal, rejection=ASSOCIATION_BROKEN)
            if entry.state == REJECTED:  # decided by another thread in the meantime
                raise self._again(entry.status.refusal)
            if entry.state != ACCEPTED:
                raise _refuse("the invocation was abandoned in the meantime")
            if entry.verdict != verdict:
                raise _refuse("the result differs from the one this invocation was decided with")
            return AcceptedAcquisition(accepted, self._receipt(acquisition_id, entry))

    def _decide(self, entry, rejection, check, *args):
        """One deciding check: whatever it raises rejects a captured invocation, without showing any content."""
        value, refusal = self._outcome(check, *args)
        if refusal is not None:
            # The older rules check parts of the boundary too, and refuse them like evidence.
            undecided = refusal.undecided or rejection == EVIDENCE_INVALID and \
                self._outcome(self._boundary, entry)[1] is not None
            self._reject(entry, refusal, BOUNDARY_FAILED if undecided else rejection)
            raise self._again(refusal)
        return value

    @staticmethod
    def _outcome(call, *args):
        """``(value, None)`` or ``(None, refusal)``. A refusal is kept as plain values and raised again elsewhere: the
        original exception leads, through its context, to the bytes that were refused. Running out of memory is no
        verdict about anything and passes through, without what the original exception holds."""
        try:
            return call(*args), None
        except MemoryError:
            pass
        except PlatformError as exc:  # raised by the host's own rules: what a profile raises was replaced before
            return None, _Refused(type(exc), exc.code, exc.detail, getattr(exc, "reason", None),
                                  isinstance(exc, P5._BoundaryRefusal))
        except Exception:  # noqa: BLE001 - nothing a result or a profile provokes may escape with its content
            return None, _UNEXPECTED
        raise MemoryError

    def _association(self, acquisition_id, entry, capture):
        """The three credential references and the issuer's record, before any byte is looked at."""
        job, expected = entry.inputs.job, entry.issued[0]
        if len(capture.releases) != 1:
            raise _refuse("credentials were not released exactly once to this invocation")
        release = capture.releases[0]
        if not self._names(release, acquisition_id, job):
            raise _refuse("the release names another invocation")
        if release.reference != expected:
            raise _refuse("released and issued credential reference differ")
        if type(capture.used) is not str or capture.used != expected:
            raise _refuse("used and issued credential reference differ")
        with self._lock:
            self._alone(entry)

    def _alone(self, entry):
        """No other invocation may have had the reference. The lock is held; an acceptance stands."""
        if entry.state != ACCEPTED and (entry.contested or any(
                other is not entry and entry.received > other.since for _a, other in self._gaps())):
            raise _refuse("the credential reference may have served another invocation before")

    def _boundary(self, entry):
        """The trusted configuration and the session, before any byte is looked at."""
        i = entry.inputs
        if P5._trusted_boundary(i.job, i.configuration.manifest, i.configuration.registry, i.binding,
                               i.profile) != i.declared:
            raise _refuse("the trusted profile changed after the invocation was opened")
        if not self._admitted(entry):
            raise _refuse("the trusted profile does not admit the session")

    def _reject(self, entry, refusal, rejection):
        """The first verdict stands. A later refusal of an accepted entry is reported and changes nothing."""
        with self._lock:
            if entry.state == CAPTURED:
                self._move(entry, REJECTED, failure="rejected", refusal=refusal, rejection=rejection)

    @staticmethod
    def _again(refusal):
        kind, code, detail, reason, _undecided = refusal
        if reason is None:
            return kind(code, detail)
        return P5.P3._refuse(code, reason, detail[len(reason) + 2:])  # the detail of a refusal starts with its reason

    # ------------------------------------------------------------------------------------------- giving up

    def abandon(self, acquisition_id):
        """Give up an unfinished invocation, on the host's decision alone. Returns its receipt. Its output can never
        be accepted, and everything it used up stays used up. An invocation that is being executed is refused."""
        with self._lock:
            entry = self._find(acquisition_id)
            if entry.busy.locked():
                raise _refuse("the invocation is being executed")
            if entry.state in FINAL_STATES:
                raise _refuse("the invocation is finished")
            if entry.state == RUNNING:  # its run is over, and an interruption kept it from saying so
                self._move(entry, FAILED, failure="interrupted")
            else:
                self._move(entry, ABANDONED, failure="abandoned")
            return self._receipt(acquisition_id, entry)

    def unfinished(self):
        """The receipts of all invocations that are not in a final state, oldest first."""
        with self._lock:
            return tuple(self._receipt(a, entry) for a, entry in self._entries.items()
                         if entry.state not in FINAL_STATES)

    def unaccounted(self):
        """The invocations of which a credential reference was lost, also after their removal. While there is one,
        ``run`` is refused, and that never ends: see the module text."""
        with self._lock:
            return tuple(a for a, _entry in self._gaps())

    # ------------------------------------------------------------------------------------------- reading

    def failure(self, acquisition_id):
        """The platform's own failed result of a ``failed``, ``rejected`` or ``abandoned`` invocation; the same on every
        call. It states that there is no acceptable output, never that the provider failed."""
        with self._lock:
            entry = self._find(acquisition_id)
            if entry.state not in (FAILED, REJECTED, ABANDONED):
                raise _refuse("the invocation has not failed")
            receipt = self._receipt(acquisition_id, entry, with_result=False)
            return PlatformFailure(P5._platform_failed(entry.inputs.job, FAILURE_GAPS[entry.status.failure]), receipt)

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
        state, failure, _refusal, rejection, capture = entry.status
        shown = capture if with_result and capture is not None else _Capture(None, None, (), None)
        return Receipt(acquisition_id, entry.inputs.job.digest, state, shown.digest, shown.size,
                       entry.issued[0] if entry.issued else None, failure, rejection)

    # -------------------------------------------------------------------------------------- lock is held

    def _find(self, acquisition_id):
        entry = self._entries.get(acquisition_id) if type(acquisition_id) is str else None
        if entry is None:
            raise _refuse("the invocation is not known to this ledger")
        return entry

    def _runnable(self, acquisition_id):
        entry = self._find(acquisition_id)
        if entry.state != OPENED or entry.claimed:
            raise _refuse("the invocation was already run")
        return entry

    @staticmethod
    def _move(entry, state, **more):
        if (entry.state, state) not in TRANSITIONS:
            raise AssertionError("an invocation never leaves its order of states")
        entry.status = entry.status._replace(state=state, **more)
