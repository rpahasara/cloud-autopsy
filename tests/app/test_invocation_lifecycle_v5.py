"""CA-MS-06 Stage 3B-1, lifecycle hardening of the 0.5 invocation ledger: giving up, interruption, reservation, text.

Synthetic only, like ``test_invocation_v5``. Interruptions are raised at every line of the ledger in turn, by
``sys.monitoring``, so the result does not depend on timing. Lines that only enter or leave a lock or a ``try`` are left
out: an exception raised by the monitor there would keep the lock. No real signal
was seen to do that; the implementation record has the numbers.
"""

import contextlib
import dataclasses
import inspect
import itertools
import linecache
import random
import sys
import threading
import unittest
from unittest import mock

import protocol_v5_fixtures as X
from cloud_autopsy.core import errors as E
from cloud_autopsy.core import invocation_v5 as L
from cloud_autopsy.core import protocol_v3 as P3
from cloud_autopsy.core import protocol_v5 as P5

refusal, BIND = X.refusal, X.BINDINGS["alpha"]
PROVIDER_REASONS = {"api_unavailable", "continuity_gap", "invalid_response", "permission_denied",
                    "resource_type_unsupported", "resource_version_expired", "throttled"}


def ledger_code():
    """Every code object of the ledger module, with those nested in them."""
    found = [f.__code__ for f in vars(L).values() if inspect.isfunction(f) and f.__module__ == L.__name__]
    for cls in (L.InvocationLedger, L._Entry):
        for value in vars(cls).values():
            value = getattr(value, "__func__", None) or getattr(value, "fget", None) or value
            if inspect.isfunction(value):
                found.append(value.__code__)
    for code in found:
        found.extend(c for c in code.co_consts if inspect.iscode(c))
    return found


def interrupted(call, *points):
    """Run ``call`` and raise ``KeyboardInterrupt`` at the given line events of the ledger, each counted from the one
    before. Returns ``(value or None, lines that were hit)``."""
    left, count, hit, thread = list(points), [0], [], threading.get_ident()
    monitor, tool = sys.monitoring, 4

    def line(code, number):
        if not left or threading.get_ident() != thread:
            return
        text = linecache.getline(L.__file__, number).strip()
        if text.startswith("with ") or text == "try:":
            return
        count[0] += 1
        if count[0] == left[0]:
            left.pop(0)
            count[0] = 0
            hit.append(f"{code.co_name}: {text}")
            raise KeyboardInterrupt
    monitor.use_tool_id(tool, "interruptions")
    try:
        monitor.register_callback(tool, monitor.events.LINE, line)
        for code in CODE:
            monitor.set_local_events(tool, code, monitor.events.LINE)
        try:
            return call(), hit
        except KeyboardInterrupt:
            return None, hit
    finally:
        for code in CODE:
            monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.LINE, None)
        monitor.free_tool_id(tool)


CODE = ledger_code()


@contextlib.contextmanager
def prepared():
    """The one manifest and the one job of these tests are validated once, not for each of hundreds of ledgers. This
    happens outside the ledger module, before anything that is interrupted here."""
    job, manifests = X.job(), {m.digest: m for m in X.MANIFESTS.values()}
    with mock.patch.object(X, "job", lambda: job), mock.patch.object(P5, "decode_job", lambda *_a, **_k: job), \
            mock.patch.object(P5, "decode_manifest", lambda doc, _r: manifests[P5.canonical.digest(doc)]):
        yield


class LifecycleTests(unittest.TestCase):
    def refused(self, call, *args):
        exc = refusal(call, *args)
        self.assertIsInstance(exc, E.PlatformError)
        self.assertEqual(getattr(exc, "reason", None), "binding_inconsistent")
        return exc

    def free(self, world):
        """No lock is left behind."""
        self.assertFalse(world.ledger._lock.locked())
        self.assertFalse(any(entry.busy.locked() for entry in world.ledger._entries.values()))

    def clear(self, world):
        """Everything that is left can be given up and removed."""
        self.free(world)
        for receipt in world.ledger.unfinished():
            self.assertIn(world.ledger.abandon(receipt.acquisition_id).state, ("abandoned", "failed"))
        self.assertEqual(world.ledger.unfinished(), ())
        for acquisition in list(world.ledger._entries):
            world.ledger.remove(acquisition)
        self.assertEqual(world.ledger._entries, {})

    def never_again(self, world, reference):
        """The issuer hands out ``reference`` once more: it is not accepted for another invocation."""
        world.issuer.alter_release = world.executor.alter = world.executor.before = world.executor.adapter = None
        world.issuer.fixed = reference
        before = len(world.executor.requests)
        acquisition = world.open()
        exc, outcome = None, None
        try:
            outcome = world.ledger.run(acquisition)
        except E.PlatformError as error:
            exc = error
        world.issuer.fixed = None
        self.assertEqual(len(world.executor.requests), before, "an executor was started")
        if exc is None:
            self.assertEqual(outcome.failure, "credentials_refused")
            return "refused"
        self.assertIn("unaccounted", exc.detail)
        self.assertEqual(world.state(acquisition), "opened")
        return "paused"


class AbandonTests(LifecycleTests):
    def test_an_opened_and_a_captured_invocation(self):
        for captured in (False, True):
            with self.subTest(captured=captured):
                world = X.World()
                acquisition, data = world.attempt() if captured else (world.open(), b"{}")
                before = world.ledger.receipt(acquisition)
                receipt = world.ledger.abandon(acquisition)
                self.assertEqual(receipt, dataclasses.replace(before, state="abandoned", failure="abandoned"))
                self.assertEqual(receipt.result_digest is not None, captured)
                self.assertIsNone(receipt.rejection)
                self.assertEqual(receipt, world.ledger.receipt(acquisition))
                self.refused(world.ledger.accept, acquisition, data)
                self.refused(world.ledger.run, acquisition)
                self.refused(world.ledger.abandon, acquisition)
                self.assertEqual(receipt, world.ledger.receipt(acquisition))
                self.assertEqual(len(world.executor.requests), int(captured))
                world.ledger.remove(acquisition)
                self.refused(world.ledger.receipt, acquisition)

    def test_finished_invocations_stay_what_they_are(self):
        world = X.World()
        accepted, data = world.attempt()
        value = world.ledger.accept(accepted, data)
        rejected, bad = world.attempt(adapter=b"{")
        self.assertIsNotNone(refusal(world.ledger.accept, rejected, bad))
        world.executor.adapter, world.issuer.alter_issue = None, lambda _a: None
        failed, _ = world.attempt()
        for acquisition in (accepted, rejected, failed):
            receipt = world.ledger.receipt(acquisition)
            self.refused(world.ledger.abandon, acquisition)
            self.assertEqual(world.ledger.receipt(acquisition), receipt)
        self.assertEqual(world.ledger.accept(accepted, data), value)

    def test_everything_used_up_stays_used_up(self):
        world = X.World()
        acquisition, _data = world.attempt()
        reference = world.ledger.receipt(acquisition).credential_reference
        world.ledger.abandon(acquisition)
        for removed in (False, True):
            if removed:
                world.ledger.remove(acquisition)
            with mock.patch.object(L.uuid, "uuid4", return_value=acquisition):
                self.refused(world.open)
            self.refused(world.open, X.job(limits={"max_resources": 1, "max_output_bytes": 999,
                                                   "max_runtime_ms": 999}))
            self.assertEqual(self.never_again(world, reference), "refused")
        self.assertIsNotNone(world.accepted())

    def test_not_while_it_is_being_executed(self):
        """From inside the issuer, the profile, the executor and the adapter, and from another thread."""
        world, seen = X.World(), []

        def attempt(where):
            acquisition = world.ledger.unfinished()[0].acquisition_id
            other = []
            thread = threading.Thread(target=lambda: other.append(refusal(world.ledger.abandon, acquisition)))
            thread.start()
            thread.join(30)
            for exc in (refusal(world.ledger.abandon, acquisition), *other):
                seen.append((where, str(exc), world.state(acquisition)))

        def issue(answer):
            attempt("issue")
            return answer

        def release(records):
            attempt("releases")
            return records

        def admits(profile, binding, session):
            attempt("session")
            return True
        world.issuer.alter_issue, world.issuer.alter_release = issue, release
        world.executor.before = lambda _request: attempt("executor")
        with mock.patch.object(X.Profile, "admits_session", admits):
            acquisition, data = world.attempt()
        self.assertEqual({(w, s) for w, _t, s in seen}, {("issue", "opened"), ("session", "opened"),
                                                         ("executor", "running"), ("releases", "running")})
        self.assertEqual(len(seen), 8)
        self.assertEqual({t for _w, t, _s in seen},
                         {"result_job_mismatch: binding_inconsistent: the invocation is being executed"})
        self.assertEqual(world.ledger.accept(acquisition, data).receipt.state, "accepted")

    def test_abandoned_after_the_claim_and_before_the_start(self):
        world = X.World()
        acquisition = world.open()
        entry = world.ledger._entries[acquisition]

        class Late:
            """The lock of the run, with an abandonment just before it is taken."""
            def __init__(self):
                self.lock = threading.Lock()
                self.locked = self.lock.locked

            def __enter__(self):
                world.ledger.abandon(acquisition)
                return self.lock.__enter__()

            def __exit__(self, *args):
                return self.lock.__exit__(*args)
        entry.busy = Late()
        self.assertIn("abandoned", self.refused(world.ledger.run, acquisition).detail)
        self.assertEqual((world.issuer.requests, world.executor.requests), ([], []))
        self.assertEqual(world.state(acquisition), "abandoned")

    def test_abandoned_while_its_output_is_validated(self):
        world = X.World()
        acquisition, data = world.attempt()
        real = P5._accept

        def accept(*args):
            value = real(*args)
            world.ledger.abandon(acquisition)
            return value
        with mock.patch.object(P5, "_accept", accept):
            self.refused(world.ledger.accept, acquisition, data)
        self.assertEqual(world.state(acquisition), "abandoned")
        self.refused(world.ledger.accept, acquisition, data)

    def test_the_list_of_unfinished_invocations(self):
        world = X.World()
        first, second = world.open(), world.open()
        third, data = world.attempt()
        self.assertEqual([(r.acquisition_id, r.state) for r in world.ledger.unfinished()],
                         [(first, "opened"), (second, "opened"), (third, "captured")])
        self.assertIsInstance(world.ledger.unfinished(), tuple)
        self.assertEqual(world.ledger.unfinished()[2], world.ledger.receipt(third))
        world.ledger.accept(third, data)
        world.ledger.abandon(first)
        self.assertEqual([r.acquisition_id for r in world.ledger.unfinished()], [second])

    def test_parallel_invocations_are_untouched(self):
        world = X.World()
        a, data_a = world.attempt()
        b, data_b = world.attempt()
        world.ledger.abandon(a)
        self.refused(world.ledger.accept, a, data_b)
        self.assertEqual(world.ledger.accept(b, data_b).receipt.state, "accepted")
        self.assertEqual(data_a, data_b)  # equal bytes do not help the abandoned one


class RejectionTests(LifecycleTests):
    def rejection(self, world, acquisition, data):
        self.assertIsInstance(refusal(world.ledger.accept, acquisition, data), E.PlatformError)
        receipt = world.ledger.receipt(acquisition)
        self.assertEqual((receipt.state, receipt.failure), ("rejected", "rejected"))
        value = world.ledger.failure(acquisition)
        self.assertEqual(value.receipt.rejection, receipt.rejection)
        self.assertEqual(value.result.gaps, ((None, None, None, "adapter_error"),))
        return receipt.rejection

    def test_invalid_evidence(self):
        for adapter in (b"{", b"{}", lambda d: dict(X.result(d, [X.bucket()]), job_id=X.OTHER_JOB),
                        lambda d: X.result(d, [X.bucket()] * 2), lambda d: X.result(d, [X.node()])):
            world = X.World()
            self.assertEqual(self.rejection(world, *world.attempt(adapter=adapter)), "evidence_invalid")

    def test_a_broken_association(self):
        for arrange in (lambda w: setattr(w.issuer, "alter_release", lambda r: r * 2),
                        lambda w: setattr(w.issuer, "alter_release", lambda r: []),
                        lambda w: setattr(w.executor, "alter",
                                          lambda d: dataclasses.replace(d, used_reference="ref-other"))):
            world = X.World()
            arrange(world)
            self.assertEqual(self.rejection(world, *world.attempt()), "association_broken")

    def test_a_trusted_boundary_that_is_refused_or_cannot_be_validated(self):
        def profile(world, acquisition):
            return world.ledger._entries[acquisition].inputs.profile
        changes = {"session": lambda p: setattr(p, "admit", False),
                   "configuration": lambda p: setattr(p, "configuration", ("a", "b", "c", "d")),
                   "rules": lambda p: setattr(p, "rules", {})}
        for name, change in changes.items():
            with self.subTest(name):
                world = X.World()
                acquisition, data = world.attempt()
                change(profile(world, acquisition))
                self.assertEqual(self.rejection(world, acquisition, data), "boundary_failed")
        errors = (RuntimeError("x"), ValueError("x"), E.ProtocolError(E.RESULT_INVALID, "x"),
                  P3._refuse(E.RESULT_INVALID, "shape_invalid", "x"))
        for name, error in itertools.product(("conforms", "admits_resource", "host_identity", "admits_coverage",
                                              "admits_session"), errors):
            with self.subTest(name, error=type(error).__name__):
                world = X.World()
                acquisition, data = world.attempt()
                with mock.patch.object(X.Profile, name, side_effect=error):
                    self.assertEqual(self.rejection(world, acquisition, data), "boundary_failed")
        world = X.World()
        acquisition, data = world.attempt()
        with mock.patch.object(P3, "_parse_result", side_effect=RecursionError()):
            self.assertEqual(self.rejection(world, acquisition, data), "boundary_failed")

    def test_a_profile_that_changes_while_the_evidence_is_read(self):
        """Also where the older rules notice it first and refuse it in the same way as evidence."""
        parse, beta = P3._parse_result, X.BINDINGS["beta"]
        for name, value in (("configuration", ("a", "b", "c", "d")), ("binding", beta), ("binding", None),
                            ("binding", dataclasses.replace(BIND, partition="other")), ("provider", "beta"),
                            ("protocols", ()), ("rules", {}), ("admit", False)):
            with self.subTest(name):
                world = X.World()
                acquisition, data = world.attempt(adapter=b"{}" if name == "admit" else None)
                profile = world.ledger._entries[acquisition].inputs.profile

                def change(*args):
                    setattr(profile, name, value)
                    return parse(*args)
                with mock.patch.object(P3, "_parse_result", change):
                    self.assertEqual(self.rejection(world, acquisition, data), "boundary_failed")

    def test_a_boundary_that_fails_once_while_the_evidence_is_read(self):
        """It is back to normal when the label is given; the refusal itself says what it was about."""
        world, parse = X.World(), P3._parse_result
        acquisition, data = world.attempt()
        profile = world.ledger._entries[acquisition].inputs.profile

        def change(*args):
            good, profile.rules = profile.rules, {}
            real = X.Profile.host_identity

            def once(target, type_key):
                value = real(target, type_key)
                target.rules = good
                return value
            patch = mock.patch.object(X.Profile, "host_identity", once)
            patch.start()
            self.addCleanup(patch.stop)
            return parse(*args)
        with mock.patch.object(P3, "_parse_result", change):
            self.assertEqual(self.rejection(world, acquisition, data), "boundary_failed")

    def test_running_out_of_memory_is_no_verdict_and_shows_no_text(self):
        world = X.World()
        acquisition, data = world.attempt()
        with mock.patch.object(P3, "_parse_result", side_effect=MemoryError("canary")):
            with self.assertRaises(MemoryError) as caught:
                world.ledger.accept(acquisition, data)
        self.assertEqual(caught.exception.args, ())
        ProfileTextTests.clean(self, caught.exception, "parse")
        self.assertEqual(world.state(acquisition), "captured")
        self.assertEqual(world.ledger.accept(acquisition, data).receipt.state, "accepted")

    def test_a_native_value_that_is_no_object_is_invalid_evidence(self):
        """The profile would fail on it; it is not asked."""
        for native in ([{}], "x", 1, None, True):
            world = X.World()
            attempt = world.attempt(adapter=lambda d: X.result(d, [dict(X.bucket(), native=native)]))
            self.assertEqual(self.rejection(world, *attempt), "evidence_invalid")
            self.assertEqual(refusal(world.ledger.accept, *attempt).code, E.NATIVE_OBJECT_INVALID)
            change = dict(X.change(X.NODE, {"NodeId": "node-1", "NetworkId": "net-1"}), native=native)
            world = X.World(allow=True)
            attempt = world.attempt(X.job((X.NODE,), ("changes", "inventory", "relationships"), mode="watch"),
                                    lambda d: dict(ProfileTextTests.adapter(d), changes=[change]))
            self.assertEqual(self.rejection(world, *attempt), "evidence_invalid")

    def test_the_vectors_and_no_reason_that_describes_a_provider(self):
        self.assertEqual(set(L.REJECTIONS), set(X.LIFECYCLE["rejections"]))
        used = set(L.FAILURE_GAPS.values())
        self.assertEqual(used, set(X.LIFECYCLE["platform_failure"]["gap_reasons_used"]))
        self.assertFalse(used & PROVIDER_REASONS)
        self.assertEqual(used | PROVIDER_REASONS, set(P3.GAP_REASONS))
        self.assertEqual(L.MAX_RELEASES, X.LIFECYCLE["limits"]["max_releases"])

    def test_a_platform_failure_establishes_no_provider_failure(self):
        world = X.World()
        acquisition = world.open()
        world.ledger.abandon(acquisition)
        value = world.ledger.failure(acquisition)
        self.assertEqual(value, world.ledger.failure(acquisition))
        self.assertEqual((value.provider_failure, value.origin), ("not_established", "platform"))
        self.assertEqual((value.receipt.state, value.receipt.failure), ("abandoned", "abandoned"))
        self.assertEqual((value.result.status, value.result.resources, value.result.coverage), ("failed", (), ()))
        self.assertIs(value.result.coverage_verified, False)
        with self.assertRaises(TypeError):
            L.PlatformFailure(value.result, value.receipt, provider_failure="established")
        captured, _ = world.attempt()
        world.ledger.abandon(captured)
        self.assertIsNone(world.ledger.failure(captured).receipt.result_digest)


class InterruptionTests(LifecycleTests):
    def test_every_line_of_opening(self):
        kept = set()
        for n in itertools.count(1):
            world = X.World(max_entries=1)
            acquisition, hit = interrupted(world.open, n)
            if not hit:
                break
            with self.subTest(hit[0]):
                self.assertIsNone(acquisition)
                ids = set(world.ledger._used_ids)
                left = world.ledger.unfinished()
                self.assertLessEqual({r.acquisition_id for r in left}, ids)
                self.assertTrue(all(r.job_digest == X.job().digest for r in left))  # the host can tell what it was
                kept.add((len(ids), len(world.ledger._job_digests), len(left)))
                self.clear(world)
                for used in ids:
                    with mock.patch.object(L.uuid, "uuid4", return_value=used):
                        self.refused(world.open)
                self.assertIsNotNone(world.accepted())
        self.assertGreater(n, 15)
        self.assertEqual(kept, {(0, 0, 0), (1, 0, 0), (1, 1, 0), (1, 1, 1)})

    def run_interrupted(self, *points):
        world = X.World()
        acquisition = world.open()
        outcome, hit = interrupted(lambda: world.ledger.run(acquisition), *points)
        return world, acquisition, outcome, hit

    def after_an_interrupted_run(self, world, acquisition, hit, removed=True):
        self.free(world)
        state = world.state(acquisition)
        started = len(world.executor.requests)
        self.assertIn(state, ("opened", "running", "captured", "failed"))
        receipt = world.ledger.receipt(acquisition)
        self.assertEqual((receipt.result_digest is not None, receipt.failure is not None),
                         (state == "captured", state == "failed"))
        exc = refusal(world.ledger.accept, acquisition, b"{}")
        self.assertIsNotNone(exc)
        outcome = None
        if state == "opened" and not world.ledger._entries[acquisition].claimed:
            self.assertEqual(world.issuer.requests, [])  # interrupted before anything happened: it can still run
        else:
            self.refused(world.ledger.run, acquisition)
        self.assertEqual(len(world.executor.requests), started)
        issued = [answer.reference for answer in world.issuer.issued.values()]
        if issued:
            outcome = self.never_again(world, issued[0])
        elif world.ledger._unsettled:  # the issuer was about to be asked: that it was not cannot be told
            outcome = "paused"
            self.assertIn("unaccounted", self.refused(world.ledger.run, world.open()).detail)
        self.clear(world)
        if not removed:
            return state, outcome
        if issued:  # also when the interrupted invocation is gone
            self.assertEqual(self.never_again(world, issued[0]), outcome)
            self.clear(world)
        if outcome != "paused":
            self.assertIsNotNone(world.accepted(), hit)
        return state, outcome

    def test_every_line_of_a_run(self):
        seen = set()
        for n in itertools.count(1):
            world, acquisition, _outcome, hit = self.run_interrupted(n)
            if not hit:
                break
            with self.subTest(hit[0]):
                seen.add(self.after_an_interrupted_run(world, acquisition, hit))
        self.assertGreater(n, 60)
        self.assertEqual(seen, {("opened", None), ("failed", None), ("failed", "paused"), ("failed", "refused"),
                                ("captured", "refused")})

    def test_every_second_interruption_while_the_first_is_handled(self):
        with prepared():
            self.every_pair()

    def every_pair(self):
        seen, pairs = set(), 0
        for n in itertools.count(1):
            for m in itertools.count(1):
                world, acquisition, _outcome, hit = self.run_interrupted(n, m)
                if len(hit) < 2:
                    break
                pairs += 1
                with self.subTest(hit):
                    seen.add(self.after_an_interrupted_run(world, acquisition, hit, removed=False)[0])
            if not hit:
                break
        self.assertGreater(pairs, 150)
        self.assertEqual(seen, {"opened", "running", "failed", "captured"})

    def test_an_interrupted_run_that_could_not_say_so_ends_as_failed(self):
        """Never as abandoned: ``running`` has no transition to it."""
        world = X.World()
        acquisition = world.open()
        entry = world.ledger._entries[acquisition]
        with mock.patch.object(L.InvocationLedger, "_execute", side_effect=KeyboardInterrupt()):
            real = L.InvocationLedger._move

            def move(target, state, **more):
                if state == "failed":
                    raise KeyboardInterrupt
                real(target, state, **more)
            with mock.patch.object(L.InvocationLedger, "_move", staticmethod(move)):
                with self.assertRaises(KeyboardInterrupt):
                    world.ledger.run(acquisition)
        self.assertEqual((entry.state, entry.busy.locked()), ("running", False))
        receipt = world.ledger.abandon(acquisition)
        self.assertEqual((receipt.state, receipt.failure), ("failed", "interrupted"))
        self.assertEqual(world.ledger.unaccounted(), (acquisition,))  # giving up settles nothing

    def test_every_line_of_acceptance(self):
        states = set()
        for n in itertools.count(1):
            world = X.World()
            acquisition, data = world.attempt()
            _value, hit = interrupted(lambda: world.ledger.accept(acquisition, data), n)
            if not hit:
                break
            with self.subTest(hit[0]):
                self.free(world)
                states.add(world.state(acquisition))
                value = world.ledger.accept(acquisition, data)
                self.assertEqual(value, world.ledger.accept(acquisition, data))
                self.assertEqual(value.receipt.state, "accepted")
        self.assertGreater(n, 40)
        self.assertEqual(states, {"captured", "accepted"})

    def test_every_line_of_a_rejection(self):
        for n in itertools.count(1):
            world = X.World()
            acquisition, data = world.attempt(adapter=b"{")
            expected = None
            try:
                _value, hit = interrupted(lambda: world.ledger.accept(acquisition, data), n)
            except E.PlatformError as exc:
                expected, hit = exc, []
            if not hit:
                break
            with self.subTest(hit[0]):
                self.free(world)
                state = world.state(acquisition)
                receipt = world.ledger.receipt(acquisition)
                self.assertEqual(state == "rejected", receipt.rejection is not None)
                self.assertEqual(state == "rejected", receipt.failure is not None)
                self.assertEqual(refusal(world.ledger.accept, acquisition, data).reason, "shape_invalid")
        self.assertEqual(expected.reason, "shape_invalid")
        self.assertGreater(n, 30)

    def test_every_line_of_giving_up_and_removing(self):
        for name, final in (("abandon", "abandoned"), ("remove", None)):
            for n in itertools.count(1):
                world = X.World()
                acquisition, _data = world.attempt()
                if name == "remove":
                    world.ledger.abandon(acquisition)
                _value, hit = interrupted(lambda: getattr(world.ledger, name)(acquisition), n)
                if not hit:
                    break
                with self.subTest(name, line=hit[0]):
                    self.free(world)
                    if acquisition in world.ledger._entries:
                        receipt = world.ledger.receipt(acquisition)
                        self.assertEqual(receipt.state == "abandoned", receipt.failure == "abandoned")
                    self.clear(world)
                    self.assertEqual(self.never_again(world, "ref-000001"), "refused")
            self.assertGreater(n, 3)

    def test_a_reference_that_was_recorded_before_the_interruption_is_not_lost(self):
        for n in itertools.count(1):
            world, acquisition, _outcome, hit = self.run_interrupted(n)
            self.assertTrue(hit, "the line was not found")
            if hit[0] == "_credentials: if legible or answered and issued is None:":
                break
        self.assertEqual((world.state(acquisition), world.ledger._used_references),
                         ("failed", {"ref-000001": acquisition}))
        self.assertEqual(world.ledger.unaccounted(), ())
        self.assertEqual(self.never_again(world, "ref-000001"), "refused")
        self.assertIsNotNone(world.accepted())

    def test_a_lost_answer_counts_before_the_run_is_over(self):
        """Another thread may ask between the lost answer and the end of the run that lost it."""
        for name in ("alter_issue", "alter_release"):
            with self.subTest(name):
                world, seen, real = X.World(), [], L.InvocationLedger._move
                setattr(world.issuer, name, mock.Mock(side_effect=RuntimeError("x")))
                acquisition = world.open()

                def move(entry, state, **more):
                    if state == "failed":
                        seen.append((entry.busy.locked(), [a for a, _entry in world.ledger._gaps()]))
                    real(entry, state, **more)
                with mock.patch.object(L.InvocationLedger, "_move", staticmethod(move)):
                    self.assertEqual(world.ledger.run(acquisition).state, "failed")
                self.assertEqual(seen, [(True, [acquisition])])

    def test_after_a_lost_answer_nothing_is_issued_and_captured_output_is_still_accepted(self):
        world = X.World()
        captured, data = world.attempt()
        world.issuer.alter_issue = mock.Mock(side_effect=KeyboardInterrupt())
        lost = world.open()
        with self.assertRaises(KeyboardInterrupt):
            world.ledger.run(lost)
        world.issuer.alter_issue = None
        world.ledger.remove(lost)
        self.assertEqual(world.ledger.unaccounted(), (lost,))
        asked = len(world.issuer.requests)
        for _ in range(3):
            self.assertIn("unaccounted", self.refused(world.ledger.run, world.open()).detail)
        self.assertEqual(len(world.issuer.requests), asked)
        self.assertEqual(world.ledger.accept(captured, data).receipt.state, "accepted")
        self.clear_keeps_the_rest(world, captured, data)

    def clear_keeps_the_rest(self, world, captured, data):
        for receipt in world.ledger.unfinished():
            world.ledger.abandon(receipt.acquisition_id)
        self.assertIsNotNone(world.ledger.accept(captured, data))

    def stopped(self, world, acquisition):
        """No further executor is started, whatever the issuer says later, also after the removal."""
        asked, started = len(world.issuer.requests), len(world.executor.requests)
        world.issuer.alter_issue = world.issuer.alter_release = None
        for removed in (False, True):
            if removed:
                world.ledger.remove(acquisition)
            self.assertEqual(world.ledger.unaccounted(), (acquisition,))
            waiting = world.open()
            self.assertIn("unaccounted", self.refused(world.ledger.run, waiting).detail)
            self.assertEqual(world.state(waiting), "opened")
        self.assertEqual((len(world.issuer.requests), len(world.executor.requests)), (asked, started))

    def test_an_issuer_that_says_no_does_not_stop_the_ledger(self):
        world = X.World()
        world.issuer.alter_issue = lambda _a: None
        self.assertEqual(world.ledger.run(world.open()).failure, "credentials_refused")
        world.issuer.alter_issue = lambda a: dataclasses.replace(a, tenant_id="other")  # legible: it is used up
        self.assertEqual(world.ledger.run(world.open()).failure, "credentials_refused")
        world.issuer.alter_issue, world.issuer.fixed = None, "ref-000001"  # known already: nothing is lost
        self.assertIsNotNone(world.ledger.run(world.open()).output)
        self.assertEqual(world.ledger.run(world.open()).failure, "credentials_refused")
        world.issuer.fixed = None
        self.assertEqual(world.ledger.unaccounted(), ())
        self.assertIsNotNone(world.accepted())

    def test_an_answer_that_is_lost_or_not_legible_stops_the_ledger(self):
        class Sub(L.IssuedCredentials):
            pass
        cases = {name: mock.Mock(side_effect=error) for name, error in
                 (("error", RuntimeError("x")), ("timeout", TimeoutError()), ("memory", MemoryError()))}
        cases.update(mapping=lambda a: {"reference": a.reference}, text=lambda a: a.reference, false=lambda a: False,
                     subclass=lambda a: Sub(**{f.name: getattr(a, f.name) for f in dataclasses.fields(a)}),
                     blank=lambda a: dataclasses.replace(a, reference=" " + a.reference),
                     missing=lambda a: dataclasses.replace(a, reference=None))
        for name, alter in cases.items():
            with self.subTest(name):
                world = X.World()
                world.issuer.alter_issue = alter
                acquisition = world.open()
                self.assertEqual(world.ledger.run(acquisition).failure, "credentials_refused")
                self.assertEqual(world.executor.requests, [])
                self.stopped(world, acquisition)


class ReservationTests(LifecycleTests):
    def test_released_to_a_running_invocation_and_then_issued_to_another(self):
        """Which of the two had it first cannot be told, so neither is accepted."""
        for accepted_before in (False, True):
            with self.subTest(accepted_before=accepted_before):
                world, other = X.World(), []
                first = world.open()
                world.issuer.alter_release = lambda rs: [dataclasses.replace(r, reference="ref-shared") for r in rs]

                def during(_request):
                    world.executor.before, world.issuer.fixed = None, "ref-shared"
                    other.extend(world.attempt())
                    if accepted_before:
                        other.append(world.ledger.accept(*other))
                world.executor.before = during
                data = world.ledger.run(first).output
                self.assertIsNotNone(refusal(world.ledger.accept, first, data))
                self.assertEqual(world.ledger.receipt(first).rejection, "association_broken")
                if accepted_before:  # a verdict stands, and its replay is the same
                    self.assertEqual(world.ledger.accept(*other[:2]), other[2])
                else:
                    self.assertIn("served another", self.refused(world.ledger.accept, *other).detail)
                    self.assertEqual(world.ledger.receipt(other[0]).rejection, "association_broken")
                self.assertEqual(self.never_again(world, "ref-shared"), "refused")

    def test_contested_while_its_output_is_validated(self):
        world, other = X.World(), []
        started, finish = threading.Event(), threading.Event()
        first = world.open()
        second = world.open()
        world.issuer.alter_release = lambda rs: [dataclasses.replace(r, reference="ref-000002") for r in rs]

        def wait(request):
            if request.acquisition_id == first:
                started.set()
                finish.wait(30)
        world.executor.before = wait
        thread = threading.Thread(target=lambda: other.append(world.ledger.run(first)))
        thread.start()
        self.assertTrue(started.wait(30))
        data = world.ledger.run(second).output
        real = P5._accept

        def accept(*args):
            value = real(*args)
            finish.set()
            thread.join(30)
            return value
        with mock.patch.object(P5, "_accept", accept):
            self.assertIn("served another", self.refused(world.ledger.accept, second, data).detail)
        self.assertFalse(thread.is_alive())
        self.assertEqual(world.state(second), "rejected")

    def test_a_reference_that_was_certainly_issued_first_stays_valid(self):
        world = X.World()
        first, data = world.attempt()
        world.executor.alter = lambda d: dataclasses.replace(d, used_reference="ref-000001")
        second, bad = world.attempt()
        self.refused(world.ledger.accept, second, bad)
        self.assertEqual(world.ledger.accept(first, data).receipt.state, "accepted")

    def test_release_records_that_may_hide_a_reference(self):
        class Sub(L.ReleaseRecord):
            pass

        def failing(rs):
            yield dataclasses.replace(rs[0], reference="ref-hidden")
            raise RuntimeError("canary")

        def hidden(**change):
            return lambda rs: [rs[0], dataclasses.replace(rs[0], **change)]
        cases = {"a mapping": lambda rs: [rs[0], {"reference": "ref-hidden"}], "fails half way": failing,
                 "raises": mock.Mock(side_effect=RuntimeError("canary")), "none": lambda _rs: None,
                 "a number": lambda _rs: 7, "text": lambda _rs: "ref-hidden",
                 "subclass": lambda rs: [Sub(**vars(rs[0]))], "no reference": hidden(reference=None),
                 "blank before it": hidden(reference=" ref-hidden"), "too long": hidden(reference="r" * 257),
                 "too many": lambda rs: [dataclasses.replace(rs[0], reference=f"r{n}") for n in range(17)]}
        for name, alter in cases.items():
            with self.subTest(name):
                world, asked = X.World(), []
                earlier, earlier_data = world.attempt()
                world.issuer.alter_release = lambda rs, alter=alter: (asked.append(1), alter(rs))[1]
                acquisition, data = world.attempt()
                if data is not None:
                    self.refused(world.ledger.accept, acquisition, data)
                    self.assertEqual(world.ledger.receipt(acquisition).rejection, "association_broken")
                else:
                    self.assertEqual(world.ledger.receipt(acquisition).failure, "release_unknown")
                self.stopped(world, acquisition)
                self.assertEqual(len(asked), 1)  # the records are read once, as approved
                self.assertEqual(world.ledger.accept(earlier, earlier_data).receipt.state, "accepted")

    stopped = InterruptionTests.stopped

    def test_release_records_with_a_legible_reference_and_another_fault(self):
        """They reject the invocation. The reference is known and used up, so nothing stops."""
        for name, change in {"long name": {"acquisition_id": "a" * 257}, "no name": {"tenant_id": None},
                             "digest is bytes": {"job_digest": b"x"}}.items():
            for alone in (False, True):
                with self.subTest(name, alone=alone):
                    world = X.World()
                    world.issuer.alter_release = lambda rs: ([] if alone else rs) + [
                        dataclasses.replace(rs[0], reference="ref-seen", **change)]
                    acquisition, data = world.attempt()
                    self.assertEqual(world.ledger._entries[acquisition].status.capture.releases, ())  # nothing odd kept
                    self.refused(world.ledger.accept, acquisition, data)
                    self.assertEqual(world.ledger.receipt(acquisition).rejection, "association_broken")
                    self.assertEqual(world.ledger.unaccounted(), ())
                    self.assertEqual(self.never_again(world, "ref-seen"), "refused")
                    self.assertIsNotNone(world.accepted())

    def lose(self, world):
        """One more invocation, which really uses ``ref-shared``, and of which the issuer gives no record."""
        world.issuer.alter_release, before = mock.Mock(side_effect=RuntimeError("x")), world.issuer.alter_release
        world.executor.alter = lambda d: dataclasses.replace(d, used_reference=None)
        acquisition = world.open()
        self.assertEqual(world.ledger.run(acquisition).failure, "release_unknown")
        world.issuer.alter_release, world.executor.alter = before, None
        return acquisition

    def test_a_record_lost_while_another_invocation_is_issued(self):
        """That one is past the check in ``run``: it does not start either."""
        for lost in ("release", "issue"):
            with self.subTest(lost):
                world, late = X.World(), []

                def during(answer):
                    world.issuer.alter_issue = None
                    if lost == "release":
                        late.append(self.lose(world))
                        started.append(len(world.executor.requests))
                    else:
                        world.issuer.alter_issue = mock.Mock(side_effect=RuntimeError("x"))
                        late.append(world.open())
                        world.ledger.run(late[0])
                        started.append(0)
                    return answer
                started = []
                world.issuer.alter_issue = during
                acquisition = world.open()
                self.assertEqual(world.ledger.run(acquisition).failure, "reference_unaccounted")
                self.assertEqual(world.ledger.failure(acquisition).result.gaps, ((None, None, None, "adapter_error"),))
                self.assertEqual([len(world.executor.requests)], started)
                self.assertEqual(world.ledger.unaccounted(), tuple(late))

    def test_a_record_lost_by_an_invocation_that_was_under_way_first(self):
        """B is issued its reference while A runs, and A's record is then lost: B may have A's reference. C was issued
        its own before A started."""
        for accepted_before in (False, True):
            with self.subTest(accepted_before=accepted_before):
                world, b, kept = X.World(), [], []
                c = world.attempt()

                def during(_request):
                    world.executor.before = None
                    b.extend(world.attempt())
                    if accepted_before:
                        kept.append(world.ledger.accept(*b))
                    world.issuer.alter_release = mock.Mock(side_effect=RuntimeError("x"))
                world.executor.before = during
                a = world.open()
                self.assertEqual(world.ledger.run(a).failure, "release_unknown")
                world.ledger.remove(a)
                if accepted_before:
                    self.assertEqual(world.ledger.accept(*b), kept[0])
                else:
                    first = self.refused(world.ledger.accept, *b)
                    self.assertIn("served another", first.detail)
                    self.assertEqual(str(self.refused(world.ledger.accept, *b)), str(first))
                    self.assertEqual(world.ledger.receipt(b[0]).rejection, "association_broken")
                self.assertEqual(world.ledger.accept(*c).receipt.state, "accepted")

    def test_contested_at_the_last_moment_is_a_recorded_rejection(self):
        world = X.World()
        acquisition, data = world.attempt()
        entry, real = world.ledger._entries[acquisition], P5._accept

        def accept(*args):
            value = real(*args)
            entry.contested = True
            return value
        with mock.patch.object(P5, "_accept", accept):
            first = self.refused(world.ledger.accept, acquisition, data)
        receipt = world.ledger.receipt(acquisition)
        self.assertEqual((receipt.state, receipt.failure, receipt.rejection),
                         ("rejected", "rejected", "association_broken"))
        self.assertEqual(str(self.refused(world.ledger.accept, acquisition, data)), str(first))

    def test_an_issuer_that_raises_for_one_job_while_another_runs(self):
        """The price of not guessing: an exception does not say that nothing was issued. ``None`` does."""
        for answer, accepted in ((mock.Mock(side_effect=PermissionError("x")), False), (lambda _a: None, True)):
            world = X.World()
            attempts = []

            def during(issued):
                world.issuer.alter_issue = None
                attempts.append(world.attempt())
                return answer(issued)
            world.issuer.alter_issue = during
            refused = world.open()
            self.assertEqual(world.ledger.run(refused).failure, "credentials_refused")
            self.assertEqual(world.ledger.unaccounted(), () if accepted else (refused,))
            if accepted:
                self.assertEqual(world.ledger.accept(*attempts[0]).receipt.state, "accepted")
            else:
                self.refused(world.ledger.accept, *attempts[0])
                self.assertEqual(world.ledger.receipt(attempts[0][0]).rejection, "association_broken")

    def test_an_odd_used_reference_is_not_kept(self):
        for used in ("r" * 1_000_000, ["ref-000001"], b"ref-000001", " ref-000001"):
            world = X.World()
            world.executor.alter = lambda d: dataclasses.replace(d, used_reference=used)
            acquisition, data = world.attempt()
            self.assertIsNone(world.ledger._entries[acquisition].status.capture.used)
            self.refused(world.ledger.accept, acquisition, data)
            self.stopped(world, acquisition)  # it used something that the ledger cannot read

    def test_legible_references_are_used_up_beside_illegible_ones(self):
        world = X.World()
        world.issuer.alter_release = lambda rs: [dataclasses.replace(rs[0], reference="ref-seen"), None]
        world.attempt()
        self.assertIn("ref-seen", world.ledger._used_references)

    def test_an_endless_answer_is_read_only_so_far(self):
        world, read = X.World(), []

        def endless(rs):
            for n in itertools.count():
                read.append(n)
                yield dataclasses.replace(rs[0], reference=f"r{n}")
        world.issuer.alter_release = endless
        world.attempt()
        self.assertEqual(len(read), L.MAX_RELEASES + 1)
        for _ in range(5):
            self.refused(world.ledger.run, world.open())
        self.assertLessEqual(len(world.ledger._used_references), L.MAX_RELEASES + 2)

    def test_the_number_of_kept_references_is_bounded(self):
        for limit in range(1, 8):
            with self.subTest(limit=limit):
                world = X.World(max_references=limit)
                count = itertools.count()
                world.issuer.alter_release = lambda rs: rs + [
                    dataclasses.replace(rs[0], reference=f"extra-{next(count)}") for _ in range(3)]
                for _ in range(12):
                    with contextlib.suppress(E.PlatformError):
                        world.ledger.run(world.open())
                    self.assertLessEqual(len(world.ledger._used_references), limit)
                self.assertEqual(len(world.ledger._used_references), limit)
                asked = len(world.issuer.requests)
                self.assertEqual(refusal(world.ledger.run, world.open()).reason, "limit_exceeded")
                self.assertEqual(world.ledger.unaccounted(), ())  # a full ledger has lost nothing
                self.assertEqual(len(world.issuer.requests), asked)

    def test_a_full_store_loses_no_reference_silently(self):
        world = X.World(max_references=1)
        acquisition, data = world.attempt()  # exactly one place, for the one correct reference
        self.assertEqual(world.ledger.accept(acquisition, data).receipt.state, "accepted")
        self.assertEqual(refusal(world.ledger.run, world.open()).reason, "limit_exceeded")
        world = X.World(max_references=2)
        world.executor.before = lambda _r: (setattr(world.executor, "before", None), inner.append(world.attempt()[1]))
        inner = []
        outer = world.ledger.run(world.open())
        self.assertIsNotNone(outer.output)
        self.assertIsNotNone(inner[0])
        world = X.World(max_references=1)
        world.issuer.alter_issue = None
        late = []

        def during(_request):
            world.executor.before = None
            late.append(refusal(world.ledger.run, world.open()))
        world.executor.before = during
        self.assertIsNotNone(world.attempt()[1])
        self.assertEqual(late[0].reason, "limit_exceeded")

    def test_a_reference_that_finds_no_place_is_refused(self):
        """Two issuances at once compete for the last place."""
        world, inner = X.World(max_references=1), []

        def nested(answer):
            world.issuer.alter_issue = None
            inner.extend(world.attempt())
            return answer
        world.issuer.alter_issue = nested
        self.assertEqual(world.ledger.run(world.open()).failure, "credentials_refused")
        self.assertEqual(world.ledger.unaccounted(), ())
        self.assertEqual(world.ledger.accept(*inner).receipt.state, "accepted")  # the other one is not to blame
        self.assertEqual(len(world.executor.requests), 1)


class ConcurrencyTests(LifecycleTests):
    def race(self, *calls):
        barrier, results = threading.Barrier(len(calls)), [None] * len(calls)

        def work(n, call):
            barrier.wait(30)
            try:
                results[n] = ("ok", call())
            except E.PlatformError as exc:
                results[n] = ("refused", exc)
        threads = [threading.Thread(target=work, args=(n, c)) for n, c in enumerate(calls)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
            self.assertFalse(thread.is_alive())
        return results

    def setUp(self):
        before = sys.getswitchinterval()
        sys.setswitchinterval(1e-6)
        self.addCleanup(sys.setswitchinterval, before)
        self.enterContext(prepared())  # the races are about the ledger; validation in eight threads only slows them

    def test_abandon_against_run(self):
        for _ in range(150):
            world = X.World()
            a = world.open()
            run, gave_up = self.race(lambda: world.ledger.run(a), lambda: world.ledger.abandon(a))
            self.free(world)
            state = world.state(a)
            if run[0] == "refused":
                self.assertEqual((gave_up[0], state, world.executor.requests), ("ok", "abandoned", []))
            elif gave_up[0] == "ok":  # after the run
                self.assertEqual((gave_up[1].state, state), ("abandoned", "abandoned"))
                self.assertIsNotNone(gave_up[1].result_digest)
                self.refused(world.ledger.accept, a, run[1].output)
            else:
                self.assertEqual(state, "captured")
                self.assertIsNotNone(world.ledger.accept(a, run[1].output))

    def test_abandon_against_accept_and_remove(self):
        for _ in range(100):
            world = X.World()
            a, data = world.attempt()
            accept, gave_up, remove = self.race(lambda: world.ledger.accept(a, data), lambda: world.ledger.abandon(a),
                                                lambda: world.ledger.remove(a))
            self.assertEqual([accept[0], gave_up[0]].count("ok") <= 1, True)
            if remove[0] == "ok":
                self.refused(world.ledger.receipt, a)
            else:
                self.assertEqual(world.state(a), "accepted" if accept[0] == "ok" else "abandoned")
            self.assertEqual(self.never_again(world, "ref-000001"), "refused")

    def test_one_of_many_wins(self):
        for _ in range(40):
            world = X.World()
            a, _data = world.attempt()
            results = self.race(*[lambda: world.ledger.abandon(a)] * 8)
            self.assertEqual(sum(r[0] == "ok" for r in results), 1)

    def test_everything_at_once(self):
        """Many threads on few invocations. Whatever happens: states never go back, every invocation is executed once
        at most, and everything can be cleared in the end."""
        sys.setswitchinterval(1e-3)
        world = X.World(max_entries=64)
        order = {"opened": 0, "running": 1, "captured": 2, "accepted": 3, "rejected": 3, "failed": 3, "abandoned": 3}
        shared, accepted, problems = [], [], []

        def work(seed):
            pick = random.Random(seed)
            outputs, last = {}, {}
            for _ in range(120):
                with contextlib.suppress(E.PlatformError):
                    action = pick.choice(("open", "run", "run", "accept", "accept", "abandon", "remove", "look"))
                    if action == "open" or not shared:
                        shared.append(world.open())
                        continue
                    a = pick.choice(shared[-6:])
                    if action == "run":
                        outputs[a] = world.ledger.run(a).output
                    elif action == "accept":
                        value = world.ledger.accept(a, outputs.get(a, b"{}"))
                        accepted.append((a, value.receipt.credential_reference))
                    elif action == "look":
                        receipt = world.ledger.receipt(a)
                        rank = order[receipt.state]
                        if rank < last.get(a, (0, ""))[0] or (last.get(a, (0, ""))[0] == 3 and
                                                              last[a][1] != receipt.state):
                            problems.append((last[a], receipt.state))
                        last[a] = rank, receipt.state
                    else:
                        getattr(world.ledger, action)(a)
        threads = [threading.Thread(target=work, args=(n,)) for n in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
            self.assertFalse(thread.is_alive())
        self.assertEqual(problems, [])
        self.assertGreater(len(set(accepted)), 5)
        self.assertEqual(len({a for a, _r in accepted}), len({r for _a, r in accepted}))
        self.assertEqual(len(world.executor.requests), len({r.acquisition_id for r in world.executor.requests}))
        self.assertEqual(world.ledger._unsettled, {})
        self.clear(world)


    def test_an_issuer_that_hands_references_out_twice_and_loses_records(self):
        """Whatever the order: of all invocations that were given one reference, one at most is accepted, and a run
        never starts after its ledger has stopped."""
        sys.setswitchinterval(1e-3)  # long enough to meet every order; the shortest one takes minutes on a busy host
        outcomes = set()
        for seed in range(60):
            world, pick, accepted, started_late = X.World(), random.Random(seed), [], []
            world.issuer.fixed = lambda: f"ref-{pick.randrange(12)}"

            def release(records):
                if seed % 2 and pick.random() < 0.1:
                    raise RuntimeError("x")
                return records
            world.issuer.alter_release = release

            def work():
                for _ in range(6):
                    with contextlib.suppress(E.PlatformError):
                        stopped = bool(world.ledger.unaccounted())
                        acquisition, data = world.attempt()
                        started_late.extend([acquisition] if stopped else [])
                        accepted.append(world.ledger.accept(acquisition, data).receipt.credential_reference)
            self.race(*[work] * 4)
            self.assertEqual(len(accepted), len(set(accepted)))
            self.assertEqual(started_late, [])
            self.free(world)
            outcomes.add((bool(accepted), bool(world.ledger.unaccounted())))
        self.assertLessEqual({(True, False), (True, True)}, outcomes)


class ProfileTextTests(LifecycleTests):
    """A trusted profile that raises, with a native value, a reference and a session detail in the text."""
    TEXT = "canary ca-synthetic-a ref-000001 owner-0001"
    METHODS = sorted(n for n in dir(P5.ProviderProfileV5) if not n.startswith("_") and
                     callable(getattr(P5.ProviderProfileV5, n)))

    def errors(self):
        text = self.TEXT

        class Odd(E.PlatformError):
            def __init__(self):
                super().__init__(E.RESULT_INVALID, text)
                self.reason = text

        class Other(E.ProtocolError):
            def __init__(self, one, two, three):
                super().__init__(E.RESULT_INVALID, text)
        return {"protocol": E.ProtocolError(E.RESULT_INVALID, text), "registry": E.RegistryError(
            E.NATIVE_OBJECT_INVALID, text), "refusal": P3._refuse(E.RESULT_INVALID, "shape_invalid", text),
            "boundary": P5._inconsistent(text), "odd reason": Odd(), "odd constructor": Other(1, 2, 3),
            "value": ValueError(text), "key": KeyError(text), "assertion": AssertionError(text),
            "memory": MemoryError(text), "stop": StopIteration(text)}

    def job(self):
        return X.job((X.NODE,), ("changes", "inventory", "relationships"), mode="watch")

    @staticmethod
    def adapter(d):
        coverage = [dict(c, sub_scope=None, outcome="partial", basis="query_window") if c["capability"] == "changes"
                    else dict(c, sub_scope=None, outcome="complete", basis="full_scan")
                    for c in d["requested_capabilities"]]
        node = {"NodeId": "node-1", "NetworkId": "net-1"}
        gaps = [{"type": X.NODE, "sub_scope": None, "capability": "changes", "reason": "timeout"}]
        return X.result(d, [X.node()], "partial", coverage=coverage, events=[X.event()], gaps=gaps,
                        changes=[X.change(X.NODE, node)],
                        relationships=[X.edge(X.NODE, "node-1", "in_network", X.NETWORK, uid="net-1")])

    def clean(self, exc, where):
        """Neither the exception nor anything it leads to holds the text."""
        seen = 0
        while exc is not None:
            seen += 1
            for value in (str(exc), repr(exc), repr(exc.args), repr(vars(exc))):
                self.assertNotIn("canary", value, where)
            exc = exc.__cause__ or exc.__context__
        self.assertLess(seen, 3)

    def provoke(self, method, patched, stage):
        """The exception that leaves the ledger when ``method`` of the profile misbehaves during ``stage``."""
        world = X.World(allow=True)
        world.executor.adapter = self.adapter
        job = self.job()
        reached = []

        def call(*args):
            reached.append(1)
            return patched()
        patch = mock.patch.object(X.Profile, method, lambda _self, *args: call(*args))
        acquisition = data = None
        if stage != "open":
            acquisition = world.open(job)
        if stage == "accept":
            data = world.ledger.run(acquisition).output
            self.assertIsNotNone(data)
        with patch:
            try:
                value = {"open": lambda: world.open(job), "run": lambda: world.ledger.run(acquisition),
                         "accept": lambda: world.ledger.accept(acquisition, data)}[stage]()
                exc = None
            except Exception as error:  # noqa: BLE001 - its type is what is tested
                value, exc = None, error
        for receipt in [world.ledger.receipt(a) for a in world.ledger._entries]:
            self.assertNotIn("canary", repr(receipt))
        self.assertNotIn("canary", repr(value))
        return exc, bool(reached), world, acquisition

    def test_the_plain_case_is_accepted(self):
        world = X.World(allow=True)
        value = world.accepted(self.job(), self.adapter)
        self.assertEqual((len(value.result.changes), len(value.result.relationships)), (1, 1))

    def test_no_text_of_any_exception_gets_out(self):
        reached = {"open": set(), "run": set(), "accept": set()}
        for method, stage in itertools.product(self.METHODS, reached):
            for name, error in self.errors().items():
                def raising(error=error):
                    raise error
                with self.subTest(method=method, stage=stage, error=name):
                    exc, hit, world, acquisition = self.provoke(method, raising, stage)
                    if not hit:  # this stage does not ask that method, whatever it would raise
                        break
                    reached[stage].add(method)
                    if name == "memory":
                        self.assertIs(type(exc), MemoryError)
                        self.assertEqual(exc.args, ())
                        self.clean(exc, method)
                        continue
                    if stage == "run":  # a profile that cannot judge a session does not admit it
                        self.assertIsNone(exc)
                        self.assertEqual(world.ledger.receipt(acquisition).failure, "session_refused")
                        continue
                    self.assertIsInstance(exc, E.PlatformError)
                    self.clean(exc, method)
                    if stage == "accept":
                        self.assertEqual(world.ledger.receipt(acquisition).rejection, "boundary_failed")
                        self.clean(refusal(world.ledger.accept, acquisition, b"{}"), method)
        self.assertEqual(reached["open"], {"for_binding", "bound_scope", "bound_partition", "trusted_configuration",
                                           "host_identity"})
        self.assertEqual(reached["run"], {"admits_session"})
        self.assertLessEqual({"conforms", "derive", "admits_resource", "admits_change", "admits_coverage",
                              "admits_event", "change_semantics", "event_conforms", "event_id_pattern",
                              "occurrence_kinds", "recording_kinds", "records_actors", "time_invariants",
                              "admits_session", "host_identity", "trusted_configuration", "bound_scope",
                              "bound_partition"}, reached["accept"])

    def test_an_answer_that_fails_later_or_is_no_plain_value(self):
        text = self.TEXT

        def lazy():
            yield 1
            raise E.ProtocolError(E.RESULT_INVALID, text)

        class Tricky:
            def __bool__(self):
                raise E.ProtocolError(E.RESULT_INVALID, text)
            __iter__ = __eq__ = __contains__ = __bool__
            __hash__ = None

        class Strings(tuple):
            def __iter__(self):
                raise E.ProtocolError(E.RESULT_INVALID, text)
        for method in ("conforms", "derive", "admits_resource", "change_semantics", "recording_kinds",
                       "event_id_pattern", "trusted_configuration", "host_identity", "bound_scope"):
            for answer in (lazy, Tricky, Strings):
                with self.subTest(method, answer=answer.__name__):
                    exc, hit, world, acquisition = self.provoke(method, answer, "accept")
                    self.assertTrue(hit)
                    self.assertIsInstance(exc, E.PlatformError)
                    self.clean(exc, method)
                    self.assertEqual(world.ledger.receipt(acquisition).rejection, "boundary_failed")

    def test_a_value_deep_inside_an_answer_and_lazy_attributes(self):
        text = self.TEXT

        class Tricky:
            def __eq__(self, other):
                raise E.ProtocolError(E.RESULT_INVALID, text)
            __hash__ = object.__hash__

        def lazy():
            raise E.ProtocolError(E.RESULT_INVALID, text)
            yield
        for method in ("bound_scope", "recording_kinds", "occurrence_kinds", "change_semantics", "derive",
                       "trusted_configuration", "host_identity"):
            for answer in (lambda: (Tricky(),) * 3, lambda: [[Tricky()]], lambda: {"a": [Tricky()]},
                           lambda: {Tricky(): 1}, lambda: (lazy(),), lambda: frozenset({Tricky()})):
                with self.subTest(method):
                    exc, hit, world, acquisition = self.provoke(method, answer, "accept")
                    self.assertTrue(hit)
                    self.assertIsInstance(exc, E.PlatformError)
                    self.clean(exc, method)
                    self.assertEqual(world.ledger.receipt(acquisition).rejection, "boundary_failed")
        class Late(tuple):
            """Harmless while it is read, and not when it is used."""
            def __eq__(self, other):
                raise E.ProtocolError(E.RESULT_INVALID, text)
            __ne__ = __contains__ = __add__ = __eq__
            __hash__ = tuple.__hash__
        for method in ("bound_scope", "recording_kinds", "trusted_configuration"):
            for answer in (lambda: Late("abcd"), lambda: [Late("abcd")], lambda: (iter("a"),)):
                exc, hit, world, acquisition = self.provoke(method, answer, "accept")
                self.assertTrue(hit)
                self.clean(exc, method)
                self.assertEqual(world.ledger.receipt(acquisition).rejection, "boundary_failed")

        class Evil(dict):
            def __iter__(self):
                raise E.ProtocolError(E.RESULT_INVALID, text)
            __contains__ = __len__ = keys = __iter__
        for method, answer in (("recording_kinds", lambda: P5.MappingProxyType(Evil(a=1))),
                               ("recording_kinds", lambda: [P5.MappingProxyType(Evil(a=1))]),
                               ("recording_kinds", lambda: Evil(a=1))):
            exc, hit, world, acquisition = self.provoke(method, answer, "accept")
            self.assertTrue(hit)
            self.clean(exc, method)
            self.assertEqual(world.ledger.receipt(acquisition).rejection, "boundary_failed")
        for name, value in (("protocols", lazy), ("protocols", lambda: (Tricky(),)), ("provider", Tricky)):
            world = X.World()
            acquisition, data = world.attempt()
            bound = world.ledger._entries[acquisition].inputs.profile
            setattr(bound, name, value())
            self.clean(refusal(world.ledger.accept, acquisition, data), name)
            self.assertEqual(world.ledger.receipt(acquisition).rejection, "boundary_failed")
            setattr(bound, name, value())
            args = (X.job(), X.MANIFESTS["alpha"], X.REGISTRIES["alpha"], BIND, bound)
            self.clean(self.refused(P5.trusted_boundary, *args), name)

        class Lookup(X.Profile):
            armed = False

            def __getattribute__(self, name):
                if name == "for_binding" and type(self).armed:
                    raise RuntimeError(text)
                return object.__getattribute__(self, name)
        world = X.World(profiles={"alpha": Lookup("alpha")})
        with mock.patch.object(Lookup, "armed", True):
            self.clean(self.refused(world.open), "for_binding")

    def test_plain_answers_of_every_kind_still_work(self):
        world = X.World(allow=True)
        world.executor.adapter = self.adapter
        edges = [X.edge(X.NODE, "node-1", "in_network", X.NETWORK, uid="net-1")]
        pattern = P5.re.compile("x")
        for method, answer in (("derive", lambda: iter(edges)), ("derive", lambda: tuple(edges)),
                               ("conforms", lambda: pattern.match("x")), ("recording_kinds", lambda: iter(())),
                               ("recording_kinds", lambda: {"a": 1}), ("recording_kinds", lambda: {"a": 1}.keys()),
                               ("recording_kinds", lambda: {"a": "b"}.values()),
                               ("recording_kinds", lambda: P5.MappingProxyType({"a": (1, None, True)}))):
            with self.subTest(method), mock.patch.object(X.Profile, method, lambda _self, *a: answer()):
                self.assertIsNotNone(world.accepted(self.job()))

    def test_attributes_and_the_public_boundary_rules(self):
        text = self.TEXT

        class Bad(X.Profile):
            armed = False

            @property
            def protocols(self):
                if self.armed:
                    raise E.ProtocolError(E.RESULT_INVALID, text)
                return (P5.PROTOCOL_VERSION,)
        world = X.World(profiles={"alpha": Bad("alpha")})
        acquisition, data = world.attempt()
        with mock.patch.object(Bad, "armed", True):
            self.clean(self.refused(world.open), "open")
            self.clean(refusal(world.ledger.accept, acquisition, data), "accept")
        self.assertEqual(world.ledger.receipt(acquisition).rejection, "boundary_failed")
        args = (X.job(), X.REGISTRIES["alpha"], BIND, X.Profile("alpha").for_binding(BIND))
        with mock.patch.object(X.Profile, "host_identity", lambda *_a: [1, P5.R3.GENERATION_RULE]):
            self.refused(P5.identity_rules, *args)  # a list is no rule
        for error in self.errors().values():
            if isinstance(error, MemoryError):
                continue
            with mock.patch.object(X.Profile, "host_identity", side_effect=error):
                for exc in (refusal(P5.identity_rules, *args),
                            refusal(P5.trusted_boundary, args[0], X.MANIFESTS["alpha"], *args[1:])):
                    self.assertEqual((exc.code, exc.reason), (E.RESULT_INVALID, "binding_inconsistent"))
                    self.clean(exc, "direct")

    def test_no_other_part_of_the_ledger_shows_a_text_it_was_given(self):
        for part in ("issue", "releases", "executor"):
            for error in self.errors().values():
                world = X.World()
                target = {"issue": (world.issuer, "alter_issue"), "releases": (world.issuer, "alter_release"),
                          "executor": (world.executor, "alter")}[part]
                setattr(*target, mock.Mock(side_effect=error))
                acquisition = world.open()
                outcome = world.ledger.run(acquisition)
                self.assertEqual(outcome.state, "failed")
                self.assertNotIn("canary", repr((outcome, world.ledger.receipt(acquisition),
                                                 world.ledger.failure(acquisition))))

    def test_the_guard_covers_every_method_of_the_interface(self):
        profile = X.Profile("alpha").for_binding(BIND)
        guarded = P5._guarded(profile)
        self.assertIs(P5._guarded(guarded), guarded)
        self.assertIsInstance(guarded, P5.ProviderProfileV5)
        self.assertEqual((guarded.provider, guarded.protocols), (profile.provider, profile.protocols))
        for method in self.METHODS:
            with mock.patch.object(X.Profile, method, side_effect=E.ProtocolError(E.RESULT_INVALID, self.TEXT)):
                with self.assertRaises(P5._ProfileFailure) as caught:
                    getattr(guarded, method)()
            self.clean(caught.exception, method)
        other = object()
        self.assertIs(P5._guarded(other), other)
        self.assertFalse(inspect.isgeneratorfunction(P5._answer))


if __name__ == "__main__":
    unittest.main()
