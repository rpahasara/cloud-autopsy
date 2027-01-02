"""CA-MS-06 Stage 3B-1: the invocation ledger of ``ca-adapter-protocol/0.5`` (adversarial tests).

Synthetic only: issuer, executor and adapter are Python objects in this process (``protocol_v5_fixtures``). No
process, network, account or credential. Expected outcomes come from sections 5.4, 5.5 and 13 of the approved design.

What these tests can show: bytes are accepted only through the invocation that captured them. What they cannot show:
that an adapter called a provider, or that its bytes are fresh. ``LimitationTests`` states this as a test.
"""

import contextlib
import copy
import dataclasses
import io
import itertools
import json
import logging
import sys
import threading
import unittest
from unittest import mock

import protocol_v5_fixtures as X
from cloud_autopsy.core import errors as E
from cloud_autopsy.core import identity as I
from cloud_autopsy.core import invocation_v5 as L
from cloud_autopsy.core import protocol_v3 as P3
from cloud_autopsy.core import protocol_v5 as P5

refusal, BIND = X.refusal, X.BINDINGS["alpha"]


def names(*values):
    return lambda d: X.result(d, [X.bucket(v) for v in values])


def failed(document):
    return X.result(document, [], "failed")


class LedgerTests(unittest.TestCase):
    def assert_refused(self, world, acquisition, data, state=None):
        exc = refusal(world.ledger.accept, acquisition, data)
        self.assertIsInstance(exc, E.PlatformError)
        self.assertEqual(getattr(exc, "reason", None), "binding_inconsistent")
        if state is not None:
            self.assertEqual(world.state(acquisition), state)
        return exc


class AcceptanceTests(LedgerTests):
    def test_the_accepted_value_names_its_invocation_and_claims_nothing_more(self):
        world = X.World()
        acquisition, data = world.attempt()
        value = world.ledger.accept(acquisition, data)
        receipt, job = value.receipt, X.job()
        self.assertEqual((receipt.acquisition_id, receipt.job_digest, receipt.state, receipt.result_size),
                         (acquisition, job.digest, "accepted", len(data)))
        self.assertEqual(receipt.result_digest, L._capture_digest(data))
        self.assertEqual(receipt.credential_reference, "ref-000001")
        self.assertEqual(receipt.acquisition_authenticity, "unverified")
        self.assertIs(value.result.coverage_verified, False)
        self.assertEqual(value.result.coverage_assertion, "adapter_asserted")
        # receipt metadata is not part of the adapter-visible result
        fields = {f.name for f in dataclasses.fields(value.result)}
        self.assertEqual(fields & {f.name for f in dataclasses.fields(receipt)}, set())
        for text in (acquisition, receipt.credential_reference, receipt.result_digest, receipt.job_digest):
            self.assertNotIn(text, repr(value.result))

    def test_authenticity_and_origin_cannot_be_set(self):
        with self.assertRaises(TypeError):
            L.Receipt("a", "b", "accepted", None, None, None, None, acquisition_authenticity="verified")
        with self.assertRaises(TypeError):
            L.PlatformFailure(None, None, origin="adapter")
        receipt = X.World().accepted().receipt
        with self.assertRaises((TypeError, ValueError)):  # depends on the Python version
            dataclasses.replace(receipt, acquisition_authenticity="verified")
        with self.assertRaises(dataclasses.FrozenInstanceError):
            receipt.acquisition_authenticity = "verified"

    def test_capture_digest_vectors(self):
        values = X.VECTORS["capture"]
        self.assertEqual(len({v["digest"] for v in values}), len(values))
        for case in values:
            self.assertEqual(L._capture_digest(case["text"].encode("ascii")), case["digest"])

    def test_acquisition_identifiers_are_new_random_uuids_made_by_the_ledger(self):
        world = X.World()
        found = [world.open() for _ in range(50)]
        self.assertEqual(len(set(found)), 50)
        for value in found:
            self.assertIsNotNone(I.TENANT_ID.fullmatch(value))
            self.assertEqual(value[14], "4")


class SubstitutionTests(LedgerTests):
    def test_output_of_one_attempt_offered_for_the_other(self):
        for first in ("a", "b", None):
            with self.subTest(accepted_first=first):
                world = X.World()
                a, data_a = world.attempt(adapter=names("one"))
                b, data_b = world.attempt(adapter=names("two"))
                if first == "a":
                    world.ledger.accept(a, data_a)
                if first == "b":
                    world.ledger.accept(b, data_b)
                before = world.state(a), world.state(b)
                self.assert_refused(world, b, data_a)
                self.assert_refused(world, a, data_b)
                self.assertEqual((world.state(a), world.state(b)), before)
                one, two = world.ledger.accept(a, data_a), world.ledger.accept(b, data_b)
                self.assertNotEqual(one.result.resources[0].identity.generation,
                                    two.result.resources[0].identity.generation)

    def test_a_complete_attempt_beside_an_empty_or_failed_one(self):
        for other in (lambda d: X.result(d, []), failed):
            world = X.World()
            a, data_a = world.attempt(adapter=names("one"))
            b, data_b = world.attempt(adapter=other)
            self.assert_refused(world, b, data_a, "captured")
            self.assert_refused(world, a, data_b, "captured")
            self.assertEqual(world.ledger.accept(b, data_b).result.resources, ())
            self.assertEqual(len(world.ledger.accept(a, data_a).result.resources), 1)

    def test_the_other_attempt_is_opened_running_failed_or_removed(self):
        world = X.World()
        _a, data = world.attempt()
        opened = world.open()
        self.assertIn("no captured output", self.assert_refused(world, opened, data, "opened").detail)

        def during(request):
            exc = self.assert_refused(world, request.acquisition_id, data, "running")
            self.assertIn("no captured output", exc.detail)
        world.executor.before = during
        running, _ = world.attempt()
        world.executor.before = None
        self.assertEqual(len(world.executor.requests), 2)

        world.executor.alter = lambda done: dataclasses.replace(done, exit_code=1)
        crashed, output = world.attempt()
        self.assertIsNone(output)
        self.assertIn("no captured output", self.assert_refused(world, crashed, data, "failed").detail)
        world.executor.alter = None

        gone, data_gone = world.attempt()
        world.ledger.accept(gone, data_gone)
        world.ledger.remove(gone)
        self.assert_refused(world, gone, data_gone)
        self.assertIsNotNone(world.ledger.accept(running, data))  # byte-identical output: see below

    def test_byte_identical_outputs_are_both_valid_with_their_own_generation(self):
        world = X.World()
        (a, data_a), (b, data_b) = world.attempt(), world.attempt()
        self.assertEqual(data_a, data_b)
        one, two = world.ledger.accept(a, data_a), world.ledger.accept(b, data_b)
        self.assertEqual(one.receipt.result_digest, two.receipt.result_digest)
        self.assertEqual(one.result.resources[0].identity.car, two.result.resources[0].identity.car)
        self.assertNotEqual(one.result.resources[0].identity.key(), two.result.resources[0].identity.key())
        self.assertNotEqual(one.result.resources[0].observation_id, two.result.resources[0].observation_id)

    def test_both_attempts_running_at_once(self):
        world, gate, results = X.World(), threading.Barrier(2, timeout=30), {}
        world.executor.before = lambda _request: gate.wait()
        ids = [world.open(), world.open()]

        def adapter(document):
            return names(threading.current_thread().name)(document)
        world.executor.adapter = adapter
        threads = [threading.Thread(target=lambda a=a: results.update({a: world.ledger.run(a).output}), name=f"n-{n}")
                   for n, a in enumerate(ids)]
        [t.start() for t in threads]
        [t.join(30) for t in threads]
        a, b = ids
        self.assert_refused(world, a, results[b], "captured")
        self.assert_refused(world, b, results[a], "captured")
        for acquisition in ids:
            value = world.ledger.accept(acquisition, results[acquisition])
            self.assertEqual(value.result.resources[0].native["Name"], f"n-{ids.index(acquisition)}")


class ChangedBytesTests(LedgerTests):
    def test_every_change_of_the_bytes_is_refused_and_changes_nothing(self):
        world = X.World()
        acquisition, data = world.attempt(adapter=names("one", "two"))
        document = json.loads(data)
        changed = {
            "one byte": data[:-2] + b" " + data[-1:], "first byte": b" " + data[1:], "added": data + b"\n",
            "added in front": b" " + data, "removed": data[:-1], "empty": b"", "same length": b"x" * len(data),
            "other spelling": json.dumps(document).encode("ascii"),
            "status": X.encode(dict(document, status="partial")), "name": data.replace(b"two", b"tw0"),
            "gap": X.encode(dict(document, gaps=[{"type": None, "sub_scope": None, "capability": None,
                                                  "reason": "timeout"}])),
            "order": X.encode(dict(document, resources=document["resources"][::-1]))}
        self.assertEqual(json.loads(changed["other spelling"]), document)
        for state in ("captured", "accepted"):
            for what, value in changed.items():
                with self.subTest(what, state=state):
                    self.assertNotEqual(value, data)
                    exc = self.assert_refused(world, acquisition, value, state)
                    self.assertEqual(exc.code, E.RESULT_JOB_MISMATCH)
            self.assertEqual(len(world.ledger.accept(acquisition, data).result.resources), 2)

    def test_only_plain_bytes_are_taken(self):
        class Bytes(bytes):
            pass
        world = X.World()
        acquisition, data = world.attempt()
        for value in (bytearray(data), memoryview(data), data.decode("ascii"), json.loads(data), None, Bytes(data), 1):
            self.assert_refused(world, acquisition, value, "captured")
        world.executor.alter = lambda done: dataclasses.replace(done, output=bytearray(done.output))
        other = world.open()
        self.assertEqual(world.ledger.run(other).failure, "execution_invalid")

    def test_every_single_byte_position(self):
        world = X.World()
        acquisition, data = world.attempt()
        for n in range(0, len(data), 7):
            self.assert_refused(world, acquisition, data[:n] + bytes([data[n] ^ 1]) + data[n + 1:])
        self.assertIsNotNone(world.ledger.accept(acquisition, data))


class CredentialReferenceTests(LedgerTests):
    def broken(self, world, acquisition, data):
        """The association is broken: refused for any bytes, and for good."""
        first = self.assert_refused(world, acquisition, data, "rejected")
        again = self.assert_refused(world, acquisition, data, "rejected")
        self.assertEqual((first.code, first.detail), (again.code, again.detail))
        return first

    def test_issued_released_and_used_reference_each_different_or_missing(self):
        other = "ref-999999"

        def released(**change):
            return lambda world: setattr(world.issuer, "alter_release", lambda records: [
                dataclasses.replace(records[0], **change)])

        def used(value):
            return lambda world: setattr(world.executor, "alter",
                                         lambda done: dataclasses.replace(done, used_reference=value))

        def issued(world):
            # the ledger is told another reference than the one that is later released and used
            world.issuer.alter_issue = lambda answer: dataclasses.replace(answer, reference=other)

        class Text(str):
            pass
        cases = {"released": released(reference=other), "used": used(other), "issued": issued,
                 "released missing": released(reference=None), "used missing": used(None), "used empty": used(""),
                 "used list": used(["ref-000001"]), "used subclass": used(Text("ref-000001")),
                 "no release": lambda w: setattr(w.issuer, "alter_release", lambda _r: []),
                 "released twice": lambda w: setattr(w.issuer, "alter_release", lambda r: r * 2),
                 "release is no record": lambda w: setattr(w.issuer, "alter_release", lambda r: ["ref-000001"]),
                 "release for another acquisition": released(acquisition_id=X.OTHER_JOB),
                 "release for another job digest": released(job_digest=X.job(limits={
                     "max_resources": 1, "max_output_bytes": 1000, "max_runtime_ms": 1000}).digest),
                 "release for another tenant": released(tenant_id=X.OTHER_TENANT)}
        for name, arrange in cases.items():
            with self.subTest(name):
                world = X.World()
                arrange(world)
                acquisition, data = world.attempt()
                self.assertIsNotNone(data)
                self.broken(world, acquisition, data)

    def test_a_second_real_release_is_noticed(self):
        world = X.World()
        world.executor.before = lambda request: world.issuer.release(request.acquisition_id)
        self.broken(world, *world.attempt())

    def test_two_references_swapped_between_two_attempts(self):
        world = X.World()
        a, b = world.open(), world.open()
        world.issuer.alter_issue = lambda answer: answer
        data_a = world.ledger.run(a).output
        # the executor of b uses what was issued for a
        world.executor.alter = lambda done: dataclasses.replace(done, used_reference="ref-000001")
        data_b = world.ledger.run(b).output
        self.broken(world, b, data_b)
        self.assertEqual(world.ledger.accept(a, data_a).receipt.state, "accepted")

    def test_one_reference_never_serves_two_invocations(self):
        for remove in (False, True):
            with self.subTest(removed=remove):
                world = X.World()
                first, data = world.attempt()
                world.ledger.accept(first, data)
                if remove:
                    world.ledger.remove(first)
                world.issuer.alter_issue = lambda answer: dataclasses.replace(answer, reference="ref-000001")
                second = world.open()
                self.assertEqual(world.ledger.run(second).failure, "credentials_refused")
                self.assertEqual(len(world.executor.requests), 1)

    def test_a_reference_of_a_refused_answer_is_used_up_as_well(self):
        world = X.World()
        world.issuer.alter_issue = lambda answer: dataclasses.replace(answer, tenant_id=X.OTHER_TENANT)
        self.assertEqual(world.ledger.run(world.open()).failure, "credentials_refused")
        world.issuer.alter_issue = lambda answer: dataclasses.replace(answer, reference="ref-000001")
        self.assertEqual(world.ledger.run(world.open()).failure, "credentials_refused")
        self.assertEqual(world.executor.requests, [])

    def test_a_reference_released_to_or_used_by_another_run_is_used_up(self):
        """Also when that run was refused for it, or failed."""
        def release(world):
            world.issuer.alter_release = lambda r: [dataclasses.replace(r[0], reference="ref-stolen")]

        def use(world):
            world.executor.alter = lambda done: dataclasses.replace(done, used_reference="ref-stolen")

        def use_and_fail(world):
            world.executor.alter = lambda done: dataclasses.replace(done, used_reference="ref-stolen", exit_code=1)

        def release_and_raise(world):
            release(world)

            def fail(_document):
                raise RuntimeError("x")
            world.executor.adapter = fail

        def release_and_interrupt(world):
            release(world)

            def stop(_document):
                raise KeyboardInterrupt
            world.executor.adapter = stop
        for arrange in (release, use, use_and_fail, release_and_raise, release_and_interrupt):
            with self.subTest(arrange.__name__):
                world = X.World()
                arrange(world)
                with contextlib.suppress(KeyboardInterrupt):
                    world.attempt()
                world.issuer.alter_release = world.executor.alter = world.executor.adapter = None
                world.issuer.alter_issue = lambda a: dataclasses.replace(a, reference="ref-stolen")
                self.assertEqual(world.ledger.run(world.open()).failure, "credentials_refused")
                self.assertEqual(len(world.executor.requests), 1)

    def test_an_answer_for_something_else_or_of_another_shape_never_starts_the_executor(self):
        class Text(str):
            pass
        replace = dataclasses.replace
        cases = {"acquisition": lambda a: replace(a, acquisition_id=X.OTHER_JOB),
                 "job digest": lambda a: replace(a, job_digest=a.job_digest[:-1] + "x"),
                 "tenant": lambda a: replace(a, tenant_id=X.OTHER_TENANT),
                 "tenant type": lambda a: replace(a, tenant_id=Text(a.tenant_id)),
                 "nothing": lambda a: None, "a dictionary": dataclasses.asdict, "a text": lambda a: a.reference}
        for value in (None, "", " ref", "ref\n", "ref 1", "r" * 257, "\u00e9", 1, ["ref-1"], b"ref-1", Text("ref-1")):
            cases[f"reference {value!r}"[:30]] = lambda a, value=value: replace(a, reference=value)
        for name, alter in cases.items():
            with self.subTest(name):
                world = X.World()
                world.issuer.alter_issue = alter
                acquisition = world.open()
                self.assertEqual(world.ledger.run(acquisition).failure, "credentials_refused")
                self.assertEqual((world.executor.requests, world.issuer.log), ([], []))
                self.assertEqual(world.state(acquisition), "failed")

    def test_revoked_before_and_after_the_run(self):
        world = X.World()
        world.issuer.revoked.add("ref-000001")
        acquisition = world.open()
        outcome = world.ledger.run(acquisition)
        self.assertEqual((outcome.state, outcome.failure, outcome.output), ("failed", "executor_error", None))
        self.assertEqual(world.executor.adapter_inputs, [])
        second, data = world.attempt()
        world.issuer.revoked.add("ref-000002")
        self.assertEqual(world.ledger.accept(second, data).receipt.state, "accepted")  # a capture is not undone

    def test_the_executor_is_not_told_which_reference_is_expected(self):
        world = X.World()
        world.attempt()
        request = world.executor.requests[0]
        self.assertEqual({f.name for f in dataclasses.fields(request)}, {
            "acquisition_id", "job_digest", "tenant_id", "max_runtime_ms", "max_output_bytes", "job_bytes"})
        self.assertNotIn("ref-", repr(dataclasses.astuple(request)))
        self.assertNotIn("owner", repr(request))

    def test_the_association_is_checked_before_the_bytes(self):
        world = X.World()
        world.executor.alter = lambda done: dataclasses.replace(done, used_reference=None)
        acquisition, data = world.attempt()
        exc = self.assert_refused(world, acquisition, b"other", "rejected")
        self.assertIn("reference", exc.detail)
        self.assertEqual(self.assert_refused(world, acquisition, data, "rejected").detail, exc.detail)


class ReusedJobTests(LedgerTests):
    def variants(self):
        """Other configurations under the same job ID, each a valid job of its own."""
        small = {"max_resources": 5, "max_output_bytes": 4096, "max_runtime_ms": 1000}
        base = dict(types=(X.NODE,), caps=("inventory",))
        out = {"limits": X.job(**base, limits=small), "types": X.job((X.NODE, X.NETWORK)),
               "operations": X.job((X.NODE, X.NETWORK), ops=[X.LIST[X.NODE], X.LIST[X.NETWORK]]),
               "capabilities": X.job((X.NODE,), ("inventory", "relationships")),
               "mode, time window": X.job((X.NODE,), ("changes", "inventory"), mode="watch")}
        return X.job(**base), out

    def test_the_same_identifier_with_another_configuration_is_refused_at_opening(self):
        base, others = self.variants()
        for removed in (False, True):
            for name, other in others.items():
                with self.subTest(name, removed=removed):
                    world = X.World()
                    acquisition, data = world.attempt(base)
                    world.ledger.accept(acquisition, data)
                    if removed:
                        world.ledger.remove(acquisition)
                    self.assertEqual(refusal(world.open, other).reason, "binding_inconsistent")
                    self.assertEqual(len(world.issuer.requests), 1)
                    self.assertIsNotNone(world.open(base))  # the same configuration may run again

    def test_the_same_identifier_with_another_registry_and_manifest_is_refused(self):
        """Two configurations in one ledger, each valid for its own job."""
        registry_doc = copy.deepcopy(X.REGISTRY_DOCS["alpha"])
        registry_doc["types"][0]["normalized_attributes"] = []
        registry = X.R3.from_document(registry_doc)
        manifest_doc = dict(copy.deepcopy(X.MANIFEST_DOCS["alpha"]), adapter_version="0.2.0")
        manifest_doc["registry"]["registry_digest"] = registry.document_digest
        manifest = P5.decode_manifest(manifest_doc, registry)
        other = X.job(manifest=manifest, registry=registry)
        for first in ("old", "new"):
            world = X.World()
            profile = X.Profile("alpha")
            profile.configuration = ("synthetic-alpha", "0.2.0", manifest.digest, registry.document_digest)
            ledger = L.InvocationLedger(world.issuer, world.configurations + [
                L.AdapterConfiguration(manifest, registry, profile, world.executor)])
            jobs = [X.job(), other] if first == "old" else [other, X.job()]
            ledger.open_invocation(jobs[0].to_document(), BIND, X.grant(BIND))
            exc = refusal(ledger.open_invocation, jobs[1].to_document(), BIND, X.grant(BIND))
            self.assertIn("already names another configuration", exc.detail)
            renamed = dict(jobs[1].to_document(), job_id=X.OTHER_JOB)
            self.assertIsNotNone(ledger.open_invocation(renamed, BIND, X.grant(BIND)))

    def test_time_windows_and_watch_windows_count(self):
        world = X.World()
        watch = X.job((X.NODE,), ("changes", "inventory"), mode="watch")
        world.open(watch)
        other = dict(X.WINDOW, end_raw="2026-01-01T09:30:00Z")
        for field, value in (("watch_window_ms", 2000), ("time_window", other)):
            document = dict(watch.to_document(), **{field: value})
            exc = refusal(world.ledger.open_invocation, document, BIND, X.grant(BIND))
            self.assertEqual(exc.reason, "binding_inconsistent")

    def test_another_binding_scope_manifest_registry_or_actor_policy_is_refused(self):
        world = X.World()
        world.open()
        other = dataclasses.replace(BIND, binding_id=X.OTHER_JOB, scope=("owner-0001", "zone-b"))
        self.assertEqual(refusal(world.open, X.job(binding=other), other).reason, "binding_inconsistent")
        for field, value in (("registry_digest", X.REGISTRIES["beta"].document_digest), ("actor_policy", "project"),
                             ("manifest_digest", X.MANIFESTS["beta"].digest), ("adapter_version", "0.1.1"),
                             ("scope", ["owner-0002", "zone-a"]), ("partition", "other"), ("sub_scopes", ["x"]),
                             ("tenant_id", X.OTHER_TENANT), ("binding_id", X.OTHER_JOB), ("kind", "result"),
                             ("adapter_id", "synthetic-beta"), ("acquisition_scope", "namespace"),
                             ("contract_version", "ca-adapter-protocol/0.4")):
            with self.subTest(field):
                document = dict(X.job().to_document(), **{field: value})
                exc = refusal(world.ledger.open_invocation, document, BIND, X.grant(BIND))
                self.assertIsInstance(exc, E.PlatformError)
        self.assertEqual(world.issuer.requests, [])

    def test_two_separate_ledgers_do_not_accept_each_others_output(self):
        base, others = self.variants()
        one = X.World()
        a, data_a = one.attempt(base)
        for name, other in others.items():
            with self.subTest(name):
                two = X.World()
                b, data_b = two.attempt(other)
                if data_a != data_b:
                    self.assert_refused(one, a, data_b, "captured")
                    self.assert_refused(two, b, data_a, "captured")
                self.assert_refused(two, a, data_a)
                self.assert_refused(one, b, data_b)

    def test_one_identifier_in_two_tenants(self):
        world, other = X.World(), dataclasses.replace(BIND, tenant_id=X.OTHER_TENANT)
        small = {"max_resources": 5, "max_output_bytes": 4096, "max_runtime_ms": 1000}
        one = world.accepted(X.job())
        two = world.accepted(X.job(binding=other, limits=small), binding=other)
        self.assertNotEqual(one.result.resources[0].identity.key(), two.result.resources[0].identity.key())
        self.assertEqual(one.result.resources[0].identity.tenant_id, X.TENANT)
        self.assertEqual(two.result.resources[0].identity.tenant_id, X.OTHER_TENANT)

    def test_the_callers_job_object_has_no_effect_after_opening(self):
        world, document = X.World(), X.job().to_document()
        acquisition = world.ledger.open_invocation(document, BIND, X.grant(BIND))
        document["limits"]["max_resources"] = 1
        document["requested_capabilities"].clear()
        document.clear()
        data = world.ledger.run(acquisition).output
        self.assertEqual(world.executor.requests[0].job_bytes, X.job().encoded)
        self.assertEqual(world.ledger.accept(acquisition, data).receipt.job_digest, X.job().digest)


class ReplayTests(LedgerTests):
    def test_replay_through_the_original_entry(self):
        world = X.World()
        a, data_a = world.attempt(adapter=names("one"))
        b, data_b = world.attempt(X.job(job_id=X.OTHER_JOB), names("one", "two"))
        first = {a: world.ledger.accept(a, data_a), b: world.ledger.accept(b, data_b)}
        world.attempt(adapter=names("three"))
        world.accepted(adapter=names("one"))
        counts = len(world.issuer.requests), len(world.executor.requests), len(world.ledger._entries)
        for acquisition, data in ((a, data_a), (b, data_b), (b, data_b), (a, bytes(data_a)), (a, data_a)):
            again = world.ledger.accept(acquisition, data)
            self.assertEqual(again, first[acquisition])
            self.assertEqual([r.identity for r in again.result.resources],
                             [r.identity for r in first[acquisition].result.resources])
        self.assertEqual((len(world.issuer.requests), len(world.executor.requests), len(world.ledger._entries)), counts)

    def test_a_changed_returned_value_does_not_change_the_replay(self):
        world = X.World()
        acquisition, data = world.attempt()
        value = world.ledger.accept(acquisition, data)
        expected = copy.deepcopy(value)
        value.result.resources[0].native.clear()
        value.result.diagnostics.clear()
        self.assertEqual(world.ledger.accept(acquisition, data), expected)

    def test_no_replay_after_removal_or_in_a_new_ledger(self):
        world = X.World()
        acquisition, data = world.attempt()
        world.ledger.accept(acquisition, data)
        self.assert_refused(X.World(), acquisition, data)
        world.ledger.remove(acquisition)
        self.assert_refused(world, acquisition, data)
        for call in (world.ledger.receipt, world.ledger.failure, world.ledger.remove, world.ledger.run):
            self.assertEqual(refusal(call, acquisition).reason, "binding_inconsistent")


class StateTests(LedgerTests):
    def entry(self, state):
        """A world with one entry in ``state``, reached through the public calls."""
        world = X.World()
        if state == "rejected":
            acquisition, data = world.attempt(adapter=b'{"not":"a result"}')
            self.assertIsNotNone(refusal(world.ledger.accept, acquisition, data))
        elif state == "failed":
            world.executor.alter = lambda done: dataclasses.replace(done, status="timeout")
            acquisition, _none = world.attempt()
            data = b"{}"
            world.executor.alter = None
        elif state == "opened":
            acquisition, data = world.open(), b"{}"
        else:
            acquisition, data = world.attempt()
            if state == "accepted":
                world.ledger.accept(acquisition, data)
            elif state == "abandoned":
                world.ledger.abandon(acquisition)
        if state != "running":
            self.assertEqual(world.state(acquisition), state)
        return world, acquisition, data

    def test_the_states_and_transitions_are_the_approved_ones(self):
        states, added = X.VECTORS["states"], X.LIFECYCLE["states"]
        states = {"all": states["all"] + added["added"], "allowed": states["allowed"] + added["allowed"],
                  "final": states["final"] + added["final"]}
        self.assertEqual(L.STATES, tuple(states["all"]))
        self.assertEqual(L.TRANSITIONS, {tuple(p) for p in states["allowed"]})
        self.assertEqual(L.FINAL_STATES, set(states["final"]))
        self.assertFalse({(s, "abandoned") for s in added["never_from"]} & L.TRANSITIONS)
        for pair in itertools.product(states["all"], repeat=2):
            entry = L._Entry(None)
            entry.status = entry.status._replace(state=pair[0])
            with self.subTest(pair):
                if list(pair) in states["allowed"]:
                    L.InvocationLedger._move(entry, pair[1])
                    self.assertEqual(entry.state, pair[1])
                else:
                    with self.assertRaises(AssertionError):
                        L.InvocationLedger._move(entry, pair[1])
                    self.assertEqual(entry.state, pair[0])

    def test_every_call_in_every_state(self):
        """Which public call is possible in which state; every other one is refused and changes nothing."""
        possible = {"run": {"opened"}, "accept": {"captured", "accepted"},
                    "failure": {"failed", "rejected", "abandoned"}, "abandon": {"opened", "captured"},
                    "remove": {"accepted", "rejected", "failed", "abandoned"},
                    "receipt": set(L.STATES) - {"running"}}
        for state, call in itertools.product(set(L.STATES) - {"running"}, possible):
            with self.subTest(state=state, call=call):
                world, acquisition, data = self.entry(state)
                args = (acquisition, data) if call == "accept" else (acquisition,)
                exc = refusal(getattr(world.ledger, call), *args)
                if state in possible[call]:
                    self.assertIsNone(exc)
                else:
                    self.assertIsInstance(exc, E.PlatformError)
                    self.assertEqual(world.state(acquisition), state)

    def test_every_call_while_running(self):
        world, found = X.World(), {}

        def during(request):
            a = request.acquisition_id
            found["state"] = world.state(a)
            for name, args in (("run", ()), ("accept", (b"{}",)), ("failure", ()), ("remove", ()), ("abandon", ())):
                found[name] = refusal(getattr(world.ledger, name), a, *args)
            found["after"] = world.state(a)
        world.executor.before = during
        acquisition, data = world.attempt()
        self.assertEqual((found.pop("state"), found.pop("after")), ("running", "running"))
        for name, exc in found.items():
            self.assertEqual(exc.reason, "binding_inconsistent", name)
        self.assertEqual(len(world.executor.requests), 1)
        self.assertEqual(world.ledger.accept(acquisition, data).receipt.state, "accepted")

    def test_while_credentials_are_being_issued_the_entry_cannot_be_run_again(self):
        world, found = X.World(), []
        world.issuer.alter_issue = lambda a: (found.append(refusal(world.ledger.run, a.acquisition_id)), a)[1]
        self.assertIsNotNone(world.accepted())
        self.assertEqual(found[0].reason, "binding_inconsistent")

    def test_the_result_is_running_before_the_executor_starts(self):
        world, seen = X.World(), []
        world.executor.before = lambda request: seen.append(world.state(request.acquisition_id))
        world.attempt()
        self.assertEqual(seen, ["running"])

    def test_every_unclean_end(self):
        def done(**change):
            return lambda value: dataclasses.replace(value, **change)
        cases = {name: done(status=name) for name in L.EXECUTION_FAILURES}
        cases.update({"exit_nonzero": done(exit_code=1), "cleanup_failed": done(workdir_removed=False)})
        more = [("exit_nonzero", done(exit_code=v)) for v in (None, True, False, "0", -9, 0.0)] + \
               [("cleanup_failed", done(workdir_removed=v)) for v in (None, 1, "yes")] + \
               [("execution_invalid", done(status=v)) for v in ("", "ok", "EXITED", None, 1, [])] + \
               [("execution_invalid", lambda _v: None), ("execution_invalid", lambda v: v.output),
                ("execution_invalid", done(output=None)), ("execution_invalid", done(output="{}"))]
        for failure, alter in list(cases.items()) + more:
            with self.subTest(failure):
                world = X.World()
                acquisition, good = world.attempt()
                world.executor.alter = alter
                bad = world.open()
                outcome = world.ledger.run(bad)
                self.assertEqual((outcome.state, outcome.failure, outcome.output), ("failed", failure, None))
                self.assert_refused(world, bad, good, "failed")
                self.assertEqual(refusal(world.ledger.run, bad).reason, "binding_inconsistent")
                self.assertEqual(len(world.executor.requests), 2)
                self.assertIsNone(world.ledger.receipt(bad).result_digest)
                self.assertIsNotNone(world.ledger.accept(acquisition, good))

    def test_output_over_the_limit(self):
        limits = {"max_resources": 5, "max_output_bytes": 2000, "max_runtime_ms": 1000}
        for size, failure in ((2000, None), (2001, "output_limit")):
            world = X.World()
            acquisition = world.open(X.job(limits=limits))
            world.executor.adapter = lambda _d: b" " * size
            self.assertEqual(world.ledger.run(acquisition).failure, failure)
        self.assertEqual(world.executor.requests[0].max_output_bytes, 2000)
        self.assertEqual(world.executor.requests[0].max_runtime_ms, 1000)

    def test_exceptions_and_interruptions(self):
        def raising(error):
            def run(*_args):
                raise error
            return run
        errors = (RuntimeError("canary"), KeyboardInterrupt(), SystemExit(), MemoryError())
        for where, error in itertools.product(("issue", "release record", "before", "adapter"), errors):
            with self.subTest(where, error=type(error).__name__):
                world = X.World()
                target, name = {"issue": (world.issuer, "alter_issue"), "before": (world.executor, "before"),
                                "release record": (world.issuer, "alter_release"),
                                "adapter": (world.executor, "adapter")}[where]
                setattr(target, name, raising(error))
                acquisition = world.open()
                if isinstance(error, Exception):
                    outcome = world.ledger.run(acquisition)
                    self.assertEqual((outcome.state, outcome.output), ("failed", None))
                    self.assertEqual(outcome.failure, {"issue": "credentials_refused", "release record":
                                                       "release_unknown"}.get(where, "executor_error"))
                else:
                    with self.assertRaises(type(error)):
                        world.ledger.run(acquisition)
                    self.assertEqual(world.ledger.receipt(acquisition).failure, "interrupted")
                self.assertEqual(world.state(acquisition), "failed")
                setattr(target, name, None)
                self.assertEqual(refusal(world.ledger.run, acquisition).reason, "binding_inconsistent")

    def test_an_interruption_in_the_ledgers_own_steps_before_capture(self):
        steps = ("_credentials", "_names", "_admitted", "_execute", "_reserve")
        for step in steps:
            with self.subTest(step):
                world = X.World()
                acquisition = world.open()
                with mock.patch.object(L.InvocationLedger, step, side_effect=KeyboardInterrupt()):
                    with self.assertRaises(KeyboardInterrupt):
                        world.ledger.run(acquisition)
                receipt = world.ledger.receipt(acquisition)
                self.assertEqual((receipt.state, receipt.failure), ("failed", "interrupted"))
                self.assertIsNone(receipt.result_digest)
                world.ledger.remove(acquisition)

    def test_running_out_of_memory_is_no_verdict(self):
        for target, name in ((P3, "_parse_result"), (X.Profile, "admits_session")):
            world = X.World()
            acquisition, data = world.attempt()
            with mock.patch.object(target, name, side_effect=MemoryError()):
                with self.assertRaises(MemoryError):
                    world.ledger.accept(acquisition, data)
            self.assertEqual(world.state(acquisition), "captured")
            self.assertIsNotNone(world.ledger.accept(acquisition, data))

    def test_an_interruption_during_acceptance_leaves_the_capture_usable(self):
        world = X.World()
        acquisition, data = world.attempt()
        with mock.patch.object(P5, "_accept", side_effect=KeyboardInterrupt()):
            with self.assertRaises(KeyboardInterrupt):
                world.ledger.accept(acquisition, data)
        self.assertEqual(world.state(acquisition), "captured")
        self.assertIsNotNone(world.ledger.accept(acquisition, data))

    def test_an_unfinished_entry_keeps_its_place_until_it_is_abandoned_and_removed(self):
        world = X.World(max_entries=2)
        world.open()
        world.attempt()
        self.assertEqual(refusal(world.open).reason, "limit_exceeded")
        for acquisition in list(world.ledger._entries):
            self.assertIsNotNone(refusal(world.ledger.remove, acquisition))
            world.ledger.abandon(acquisition)
            self.assertEqual(refusal(world.open).reason, "limit_exceeded")  # abandoning alone frees nothing
        for acquisition in list(world.ledger._entries):
            world.ledger.remove(acquisition)
        self.assertIsNotNone(world.accepted())

    def test_rejected_output_stays_rejected_with_the_same_refusal(self):
        bad = {"not json": b"{", "not utf-8": b"\xff", "not a result": b"{}", "empty": b"",
               "duplicate key": b'{"a":1,"a":2}', "number": b"1", "deep": b"[" * 500 + b"]" * 500,
               "field": lambda d: X.result(d, [dict(X.bucket(), extra=1)]),
               "other job": lambda d: dict(X.result(d, [X.bucket()]), job_id=X.OTHER_JOB),
               "0.4": lambda d: dict(X.result(d, [X.bucket()]), contract_version="ca-adapter-protocol/0.4"),
               "twice": names("one", "one"), "type": lambda d: X.result(d, [X.node()])}
        for name, adapter in bad.items():
            with self.subTest(name):
                world = X.World()
                acquisition, data = world.attempt(adapter=adapter)
                first = refusal(world.ledger.accept, acquisition, data)
                self.assertIsInstance(first, E.PlatformError)
                self.assertEqual(world.state(acquisition), "rejected")
                for offered in (data, b"{}", X.encode(names("one")(X.job().to_document()))):
                    again = refusal(world.ledger.accept, acquisition, offered)
                    one, two = [(type(e), e.code, e.detail, str(e), getattr(e, "reason", None)) for e in (first, again)]
                    self.assertEqual(one, two)
                    self.assertIsNot(again, first)

    def test_an_unexpected_error_in_a_deciding_check_rejects_without_its_content(self):
        for target, name in ((P3, "_validate_result"), (X.Profile, "trusted_configuration"), (X.Profile, "conforms")):
            with self.subTest(name):
                world = X.World()
                acquisition, data = world.attempt()
                with mock.patch.object(target, name, side_effect=ValueError("canary-content")):
                    exc = refusal(world.ledger.accept, acquisition, data)
                self.assertEqual(exc.code, E.RESULT_INVALID)
                self.assertNotIn("canary", str(exc))
                self.assertEqual(world.state(acquisition), "rejected")
                self.assertIsNotNone(refusal(world.ledger.accept, acquisition, data))

    def test_removal_keeps_identifier_reference_and_job_reserved(self):
        world = X.World(max_entries=1)
        acquisition, data = world.attempt()
        world.ledger.accept(acquisition, data)
        world.ledger.remove(acquisition)
        with mock.patch.object(L.uuid, "uuid4", return_value=acquisition):
            self.assertEqual(refusal(world.open).reason, "binding_inconsistent")
        self.assertIn("ref-000001", world.ledger._used_references)
        self.assertEqual(refusal(world.open, X.job(limits={"max_resources": 1, "max_output_bytes": 999,
                                                           "max_runtime_ms": 999})).reason, "binding_inconsistent")
        self.assertIsNotNone(world.open())

    def test_a_duplicate_random_identifier_is_refused(self):
        world = X.World()
        acquisition, data = world.attempt()
        with mock.patch.object(L.uuid, "uuid4", return_value=acquisition):
            self.assertEqual(refusal(world.open).reason, "binding_inconsistent")
        self.assertIsNotNone(world.ledger.accept(acquisition, data))

    def test_a_full_ledger_refuses_and_never_evicts(self):
        world = X.World(max_entries=2)
        first, data = world.attempt()
        world.open()
        self.assertEqual(refusal(world.open).reason, "limit_exceeded")
        self.assertIsNotNone(world.ledger.accept(first, data))
        self.assertEqual(refusal(world.open).reason, "limit_exceeded")
        world.ledger.remove(first)
        self.assertIsNotNone(world.open())
        lifetime = X.World(max_entries=5, max_invocations=2)
        for _ in range(2):
            acquisition, data = lifetime.attempt()
            lifetime.ledger.accept(acquisition, data)
            lifetime.ledger.remove(acquisition)
        self.assertEqual(refusal(lifetime.open).reason, "limit_exceeded")
        for bad in (0, -1, True, 1.0, None, "5"):
            for name in ("max_entries", "max_invocations", "max_references"):
                with self.assertRaises(ValueError):
                    X.World(**{name: bad})

    def test_unknown_identifiers(self):
        world = X.World()
        for value in (None, "", X.JOB_ID, 1, [], {}, b"x", ("a",)):
            for call, args in ((world.ledger.run, ()), (world.ledger.accept, (b"{}",)), (world.ledger.failure, ()),
                               (world.ledger.receipt, ()), (world.ledger.remove, ()), (world.ledger.abandon, ())):
                self.assertEqual(refusal(call, value, *args).reason, "binding_inconsistent")


class ConcurrencyTests(LedgerTests):
    def together(self, count, call):
        """``count`` threads that call at the same moment; returns results and refusals."""
        gate, out, lock = threading.Barrier(count, timeout=30), [], threading.Lock()

        def work(n):
            gate.wait()
            try:
                value = call(n)
            except E.PlatformError as exc:
                value = exc
            with lock:
                out.append(value)
        interval = sys.getswitchinterval()
        sys.setswitchinterval(1e-6)
        try:
            threads = [threading.Thread(target=work, args=(n,)) for n in range(count)]
            [t.start() for t in threads]
            [t.join(60) for t in threads]
        finally:
            sys.setswitchinterval(interval)
        self.assertEqual(len(out), count)
        return out

    def test_concurrent_runs_of_one_entry_start_the_executor_once(self):
        for _ in range(20):
            world = X.World()
            acquisition = world.open()
            out = self.together(8, lambda _n: world.ledger.run(acquisition))
            self.assertEqual(sum(isinstance(v, L.RunOutcome) for v in out), 1)
            self.assertEqual((len(world.executor.requests), len(world.issuer.requests)), (1, 1))

    def test_concurrent_acceptance_has_one_verdict(self):
        for adapter, kind in ((None, L.AcceptedAcquisition), (b"{}", E.PlatformError)):
            for _ in range(10):
                world = X.World()
                acquisition, data = world.attempt(adapter=adapter)
                out = self.together(8, lambda _n: world.ledger.accept(acquisition, data))
                self.assertTrue(all(isinstance(v, kind) for v in out))
                self.assertEqual(len({str(v) for v in out}), 1)

    def test_right_and_wrong_bytes_at_once(self):
        for _ in range(10):
            world = X.World()
            acquisition, data = world.attempt()
            out = self.together(8, lambda n: world.ledger.accept(acquisition, data if n % 2 else b"{}"))
            self.assertEqual(sum(isinstance(v, L.AcceptedAcquisition) for v in out), 4)
            self.assertEqual(world.state(acquisition), "accepted")

    def test_concurrent_opening_respects_limits_and_configurations(self):
        world = X.World(max_entries=5)
        out = self.together(16, lambda _n: world.open())
        self.assertEqual(sum(isinstance(v, str) for v in out), 5)
        world = X.World()
        jobs = [X.job(limits={"max_resources": n + 1, "max_output_bytes": 4096, "max_runtime_ms": 1000})
                for n in range(8)]
        out = self.together(8, lambda n: world.open(jobs[n]))
        self.assertEqual(sum(isinstance(v, str) for v in out), 1)

    def test_one_reference_for_concurrent_invocations_is_used_once(self):
        for _ in range(10):
            world = X.World()
            world.issuer.alter_issue = lambda a: dataclasses.replace(a, reference="ref-same")
            ids = [world.open() for _ in range(8)]
            out = self.together(8, lambda n: world.ledger.run(ids[n]))
            self.assertEqual(sum(v.failure != "credentials_refused" for v in out), 1)
            self.assertEqual(len(world.executor.requests), 1)

    def test_removal_during_acceptance(self):
        for _ in range(10):
            world = X.World()
            acquisition, data = world.attempt()
            world.ledger.accept(acquisition, data)
            out = self.together(6, lambda n: world.ledger.remove(acquisition) if n == 0 else
                                world.ledger.accept(acquisition, data))
            self.assertFalse([v for v in out if not (v is None or isinstance(v, (L.AcceptedAcquisition,
                                                                                 E.PlatformError)))])
            self.assert_refused(world, acquisition, data)


    def during_validation(self, world, action):
        """Run ``action`` after the result was validated and before the verdict is recorded."""
        real = P5._accept

        def accept(*args):
            value = real(*args)
            with mock.patch.object(P5, "_accept", real):
                action()
            return value
        return mock.patch.object(P5, "_accept", accept)

    def test_an_entry_removed_during_a_replay_gives_no_result(self):
        world = X.World()
        acquisition, data = world.attempt()
        world.ledger.accept(acquisition, data)
        with self.during_validation(world, lambda: world.ledger.remove(acquisition)):
            self.assert_refused(world, acquisition, data)

    def test_an_entry_rejected_during_acceptance_gives_the_recorded_refusal(self):
        world = X.World()
        acquisition, data = world.attempt()
        profile, found = world.ledger._entries[acquisition].inputs.profile, []

        def reject():
            profile.admit = False
            found.append(refusal(world.ledger.accept, acquisition, data))
        with self.during_validation(world, reject):
            exc = refusal(world.ledger.accept, acquisition, data)
        self.assertIn("session", exc.detail)
        self.assertEqual(str(exc), str(found[0]))
        self.assertEqual(world.state(acquisition), "rejected")

    def test_a_replay_with_another_outcome_is_refused(self):
        world = X.World()
        acquisition, data = world.attempt()
        value = world.ledger.accept(acquisition, data)
        other = dataclasses.replace(value.result, resources=())
        with mock.patch.object(P5, "_accept", return_value=other):
            self.assertIn("differs", self.assert_refused(world, acquisition, data, "accepted").detail)
        self.assertEqual(world.ledger.accept(acquisition, data), value)


class SessionTests(LedgerTests):
    GOOD = {"owner": "owner-0001", "partition": "synthetic"}

    def test_a_refused_session_never_starts_the_executor_and_releases_nothing(self):
        class Text(str):
            pass

        class Map(dict):
            pass
        good = self.GOOD
        bad = [dict(good, owner="owner-0002"), dict(good, partition="other"), {"owner": "owner-0001"},
               dict(good, zone="zone-a"), {}, None, [], "owner-0001", list(good.items()), Map(good),
               dict(good, owner=None), dict(good, owner=1), dict(good, owner=["owner-0001"]), dict(good, owner=""),
               dict(good, owner="x" * 257), dict(good, owner="owner-0001\n"), dict(good, owner=Text("owner-0001")),
               dict(good, owner="\u202eowner"), {**good, 1: "x"}, {**good, "Owner": "x"}, {**good, "": "x"},
               {**good, "a" * 65: "x"}, {f"n{n}": "x" for n in range(17)}]
        for session in bad:
            with self.subTest(repr(session)[:50]):
                world = X.World()
                # {} and None must reach the ledger as they are
                world.issuer.alter_issue = lambda a: dataclasses.replace(a, session=session)
                acquisition = world.open()
                outcome = world.ledger.run(acquisition)
                self.assertEqual((outcome.state, outcome.failure), ("failed", "session_refused"))
                self.assertEqual((world.executor.requests, world.issuer.log), ([], []))

    def test_a_malformed_session_is_refused_even_if_the_profile_would_admit_it(self):
        good = self.GOOD
        for session in ({}, None, [], dict(good, owner=""), dict(good, owner="x" * 257), dict(good, owner=1),
                        dict(good, owner="a\nb"), dict(good, Owner="x"), {f"n{n}": "x" for n in range(17)}):
            world = X.World()
            world.profiles["alpha"].admit = True
            world.issuer.alter_issue = lambda a: dataclasses.replace(a, session=session)
            self.assertEqual(world.ledger.run(world.open()).failure, "session_refused")
            self.assertEqual(world.executor.requests, [])
        for session in (dict(good, owner="x" * 256), {f"n{n}": "x" for n in range(16)}):
            world = X.World()
            world.profiles["alpha"].admit = True
            world.issuer.session = session
            self.assertIsNotNone(world.accepted())

    def test_the_profiles_answer_must_be_exactly_true(self):
        for answer in (False, 0, 1, "yes", [True], object()):
            world = X.World()
            world.profiles["alpha"].admit = answer
            acquisition = world.open()
            self.assertEqual(world.ledger.run(acquisition).failure, "session_refused")
            self.assertEqual(world.executor.requests, [])
        world = X.World()
        with mock.patch.object(X.Profile, "admits_session", return_value=None):
            self.assertEqual(world.ledger.run(world.open()).failure, "session_refused")
        with mock.patch.object(X.Profile, "admits_session", side_effect=KeyError("canary")):
            self.assertEqual(world.ledger.run(world.open()).failure, "session_refused")
        self.assertEqual(world.executor.requests, [])

    def test_the_default_profile_admits_no_session(self):
        world = X.World()
        with mock.patch.object(X.Profile, "admits_session", P5.ProviderProfileV5.admits_session):
            self.assertEqual(world.ledger.run(world.open()).failure, "session_refused")

    def test_the_session_is_not_taken_from_the_binding(self):
        """Another owner's credentials under this binding: refused, because the issuer's observation differs."""
        other = dataclasses.replace(BIND, binding_id=X.OTHER_JOB, scope=("owner-0002", "zone-a"))
        world = X.World()
        acquisition = world.open(X.job(binding=other), other)
        self.assertEqual(world.ledger.run(acquisition).failure, "session_refused")

    def test_the_check_is_repeated_in_accept(self):
        world = X.World()
        acquisition, data = world.attempt()
        world.ledger._entries[acquisition].inputs.profile.admit = False
        self.assertIn("session", self.assert_refused(world, acquisition, data, "rejected").detail)

    def test_later_changes_of_the_issuers_session_object_have_no_effect(self):
        session = dict(self.GOOD)
        world = X.World()
        world.issuer.session = session
        acquisition, data = world.attempt()
        session["owner"] = "owner-0002"
        self.assertIsNotNone(world.ledger.accept(acquisition, data))

    def test_a_profile_cannot_change_the_recorded_session(self):
        world, seen = X.World(), []

        def admits(_self, _binding, session):
            seen.append(dict(session))
            session.clear()
            return True
        with mock.patch.object(X.Profile, "admits_session", admits):
            world.accepted()
        self.assertEqual(seen, [self.GOOD] * 2)


class FrozenInputTests(LedgerTests):
    def test_a_profile_that_changes_after_opening(self):
        other = ("synthetic-alpha", "0.1.0", X.MANIFESTS["alpha"].digest, "other")
        changes = {"rules": {}, "configuration": other, "provider": "beta", "protocols": ("ca-adapter-protocol/0.4",),
                   "binding": dataclasses.replace(BIND, scope=("owner-0002", "zone-a"))}
        for (name, value), accepted in itertools.product(changes.items(), (False, True)):
            with self.subTest(name, accepted=accepted):
                world = X.World()
                acquisition, data = world.attempt()
                if accepted:
                    world.ledger.accept(acquisition, data)
                setattr(world.ledger._entries[acquisition].inputs.profile, name, value)
                self.assert_refused(world, acquisition, data, "accepted" if accepted else "rejected")

    def test_another_valid_rule_after_opening_is_not_used(self):
        beta = X.BINDINGS["beta"]
        world = X.World()
        acquisition, data = world.attempt(X.job((X.ARCHIVE,)))
        world.ledger._entries[acquisition].inputs.profile.rules = {X.ARCHIVE: (1, X.RULE)}
        self.assertEqual(len(beta.scope), 3)  # one leading segment would be valid as well
        self.assert_refused(world, acquisition, b"other bytes", "rejected")  # noticed before the bytes are compared

    def test_another_valid_rule_between_the_two_checks_is_noticed_too(self):
        world, parse = X.World(), P3._parse_result
        acquisition, data = world.attempt(X.job((X.ARCHIVE,)))
        profile = world.ledger._entries[acquisition].inputs.profile

        def change(*args):
            profile.rules = {X.ARCHIVE: (1, X.RULE)}
            return parse(*args)
        with mock.patch.object(P3, "_parse_result", change):
            self.assert_refused(world, acquisition, data, "rejected")

    def test_a_grant_changed_or_withdrawn_after_opening(self):
        types = {X.BUCKET}
        grant = X.P2.ClusterGrant(BIND.tenant_id, BIND.binding_id, types)
        world = X.World()
        document = X.job().to_document()
        acquisition = world.ledger.open_invocation(document, BIND, grant)
        data = world.ledger.run(acquisition).output
        types.clear()
        self.assertIsNotNone(world.ledger.accept(acquisition, data))
        for bad in ({"tenant_id": BIND.tenant_id}, "grant", None, grant,
                    dataclasses.replace(X.grant(BIND), tenant_id=X.OTHER_TENANT), X.grant(BIND, [X.NODE])):
            self.assertIn(refusal(world.ledger.open_invocation, document, BIND, bad).code,
                          (E.JOB_NOT_AUTHORIZED, E.CLUSTER_SCOPE_NOT_GRANTED))

    def test_the_inputs_are_immutable_values(self):
        world = X.World()
        entry = world.ledger._entries[world.open()]
        for name in ("job", "binding", "grant", "configuration", "profile", "declared"):
            with self.assertRaises(dataclasses.FrozenInstanceError):
                setattr(entry.inputs, name, None)
        self.assertEqual(entry.inputs.declared[1:], (BIND.scope, BIND.partition, ((X.BUCKET, 1, X.RULE),)))


    def test_errors_of_trusted_parts_while_opening_are_refusals_without_their_text(self):
        world, document = X.World(), X.job().to_document()
        for name in ("for_binding", "host_identity", "bound_scope", "bound_partition", "trusted_configuration"):
            for error in (RuntimeError("canary"), ValueError("canary"), KeyError("canary")):
                with self.subTest(name), mock.patch.object(X.Profile, name, side_effect=error):
                    exc = refusal(world.ledger.open_invocation, document, BIND, X.grant(BIND))
                    self.assertEqual((exc.code, exc.reason), (E.JOB_NOT_AUTHORIZED, "binding_inconsistent"))
                    self.assertNotIn("canary", str(exc))
                    self.assertIsNone(exc.__context__)
        for types in (None, 1, [[]], [{}]):
            bad = X.P2.ClusterGrant(BIND.tenant_id, BIND.binding_id, types)
            self.assertEqual(refusal(world.ledger.open_invocation, document, BIND, bad).code, E.JOB_NOT_AUTHORIZED)
        self.assertEqual((world.ledger._entries, world.issuer.requests), ({}, []))


class TrustRootTests(LedgerTests):
    def test_the_parts_are_fixed_at_construction(self):
        world = X.World()
        with self.assertRaises(TypeError):
            world.ledger._table[("synthetic-alpha", "0.1.0")] = None
        for name in ("_issuer", "_table", "_max_entries", "_entries", "_used_ids", "other"):
            with self.assertRaises(AttributeError):
                setattr(world.ledger, name, None)
        other = X.SyntheticExecutor(world.issuer, names("foreign"))
        world.configurations[0] = dataclasses.replace(world.configurations[0], executor=other)
        world.configurations.clear()
        self.assertEqual(world.accepted().result.status, "complete")
        self.assertEqual(other.requests, [])
        with self.assertRaises(dataclasses.FrozenInstanceError):
            next(iter(world.ledger._table.values())).executor = other

    def test_construction_needs_trusted_parts(self):
        world = X.World()
        row = world.configurations[0]
        for issuer in (None, object(), world.executor):
            with self.assertRaises(TypeError):
                L.InvocationLedger(issuer, [row])
        replace = dataclasses.replace
        for bad in (None, (), (row.manifest, row.registry, row.profile, row.executor),
                    replace(row, manifest=X.MANIFEST_DOCS["alpha"]), replace(row, profile=None),
                    replace(row, executor=lambda request: None)):
            with self.assertRaises(TypeError):
                L.InvocationLedger(world.issuer, [bad])
        with self.assertRaises(ValueError):
            L.InvocationLedger(world.issuer, [row, row])
        self.assertIsInstance(refusal(L.InvocationLedger, world.issuer, [replace(row, registry=X.REGISTRIES["beta"])]),
                              E.PlatformError)

    def test_a_job_without_a_configuration(self):
        world = X.World()
        ledger = L.InvocationLedger(world.issuer, world.configurations[1:])
        for document in (X.job().to_document(), None, [], {}, {"adapter_id": [], "adapter_version": {}}, "x"):
            self.assertEqual(refusal(ledger.open_invocation, document, BIND, X.grant(BIND)).code, E.JOB_NOT_AUTHORIZED)

    def test_the_binding_must_be_the_trusted_type_and_fit(self):
        world, document = X.World(), X.job().to_document()
        for bad in (None, BIND.to_record(), X.BINDINGS["beta"],
                    dataclasses.replace(BIND, scope=("owner-0002", "zone-a")),
                    dataclasses.replace(BIND, tenant_id=X.OTHER_TENANT)):
            self.assertIsInstance(refusal(world.ledger.open_invocation, document, bad, X.grant(BIND)), E.PlatformError)
        self.assertEqual(world.issuer.requests, [])


class PlatformFailureTests(LedgerTests):
    def check(self, world, acquisition, reason, failure):
        value = world.ledger.failure(acquisition)
        self.assertEqual(value, world.ledger.failure(acquisition))
        result, receipt = value.result, value.receipt
        self.assertEqual((result.status, result.job_id, value.origin), ("failed", X.JOB_ID, "platform"))
        self.assertEqual(result.gaps, ((None, None, None, reason),))
        for name in ("resources", "events", "quarantined_events", "changes", "quarantined_changes", "relationships",
                     "coverage"):
            self.assertEqual(getattr(result, name), ())
        self.assertEqual({*result.diagnostics.values(), *result.refusals.values(), *result.host_counters.values()}, {0})
        self.assertIs(result.coverage_verified, False)
        self.assertEqual((receipt.result_digest, receipt.result_size, receipt.failure), (None, None, failure))
        return value

    def test_every_reason_has_a_fixed_gap(self):
        self.assertTrue(set(L.FAILURE_GAPS.values()) <= set(P3.GAP_REASONS))
        with self.assertRaises(TypeError):
            L.FAILURE_GAPS["x"] = "timeout"
        for failure in L.EXECUTION_FAILURES:
            world = X.World()
            world.executor.alter = lambda done: dataclasses.replace(done, status=failure)
            acquisition, _ = world.attempt()
            self.check(world, acquisition, L.FAILURE_GAPS[failure], failure)

    def test_the_process_runtimes_failures_have_the_same_gaps(self):
        from cloud_autopsy.worker import runtime as W
        self.assertEqual({k: L.FAILURE_GAPS[k] for k in W.FAILURE_GAPS}, W.FAILURE_GAPS)

    def test_refused_credentials_sessions_and_results(self):
        world = X.World()
        world.issuer.alter_issue = lambda a: None
        acquisition = world.open()
        world.ledger.run(acquisition)
        self.check(world, acquisition, "adapter_error", "credentials_refused")
        world = X.World()
        world.issuer.session = {"owner": "canary-owner"}
        acquisition = world.open()
        world.ledger.run(acquisition)
        self.assertNotIn("canary", repr(self.check(world, acquisition, "adapter_error", "session_refused")))
        world = X.World()
        acquisition, data = world.attempt(adapter=lambda d: dict(X.result(d, [X.bucket("canary-name")]), extra=1))
        self.assertIsNotNone(refusal(world.ledger.accept, acquisition, data))
        self.assertNotIn("canary", repr(self.check(world, acquisition, "adapter_error", "rejected")))

    def test_an_adapters_own_failed_result_is_not_marked_as_platform_made(self):
        world = X.World()
        acquisition, data = world.attempt(adapter=failed)
        value = world.ledger.accept(acquisition, data)
        self.assertEqual(value.result.status, "failed")
        self.assertIsNotNone(value.receipt.result_digest)
        self.assertFalse(hasattr(value, "origin"))
        self.assertIsNotNone(refusal(world.ledger.failure, acquisition))


class OrderTests(LedgerTests):
    def test_association_before_parsing_and_boundary_before_resources(self):
        world = X.World()
        acquisition, data = world.attempt()
        calls = world.profiles["alpha"].calls
        calls.clear()
        parse, digest = P3._parse_result, L._capture_digest
        with mock.patch.object(P3, "_parse_result", lambda *a: (calls.append("parse"), parse(*a))[1]), \
                mock.patch.object(L, "_capture_digest", lambda d: (calls.append("digest"), digest(d))[1]):
            world.ledger.accept(acquisition, data)
        self.assertEqual(calls, ["configuration", "session", "digest", "parse", "configuration", "conforms"])

    def test_wrong_bytes_are_never_parsed_and_a_broken_boundary_reads_no_resource(self):
        world = X.World()
        acquisition, data = world.attempt()
        with mock.patch.object(P3, "_parse_result", side_effect=AssertionError("parsed")):
            self.assert_refused(world, acquisition, data + b" ", "captured")
        calls = world.profiles["alpha"].calls
        profile = world.ledger._entries[acquisition].inputs.profile
        parse = P3._parse_result

        def change(*args):
            profile.configuration = None  # a profile that changes between the two checks
            return parse(*args)
        calls.clear()
        with mock.patch.object(P3, "_parse_result", change):
            self.assert_refused(world, acquisition, data, "rejected")
        self.assertNotIn("conforms", calls)

    def test_the_session_is_judged_before_the_executor_starts(self):
        world, order = X.World(), []
        world.executor.before = lambda _r: order.append(list(world.profiles["alpha"].calls))
        world.attempt()
        self.assertEqual(order[0].count("session"), 1)

    def test_digest_and_size_are_taken_before_the_output_is_returned_or_parsed(self):
        world = X.World()
        with mock.patch.object(P3, "_parse_result", side_effect=AssertionError("parsed")):
            acquisition, data = world.attempt(adapter=b"not json at all")
        receipt = world.ledger.receipt(acquisition)
        self.assertEqual((receipt.state, receipt.result_digest, receipt.result_size),
                         ("captured", L._capture_digest(data), len(data)))


class PrivacyTests(LedgerTests):
    def test_the_adapter_sees_the_job_and_nothing_else(self):
        world = X.World()
        acquisition, _data = world.attempt()
        self.assertEqual(world.executor.adapter_inputs, [X.job().encoded])
        text = world.executor.adapter_inputs[0].decode("ascii")
        receipt = world.ledger.receipt(acquisition)
        for secret in (acquisition, receipt.credential_reference, receipt.job_digest, receipt.result_digest, "session"):
            self.assertNotIn(secret, text)

    def test_canaries_are_in_no_refusal_outcome_representation_or_log(self):
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        root = logging.getLogger()
        root.addHandler(handler)
        level = root.level
        root.setLevel(1)
        output = io.StringIO()
        try:
            with mock.patch.object(sys, "stdout", output), mock.patch.object(sys, "stderr", output):
                texts = self.provoke()
        finally:
            root.removeHandler(handler)
            root.setLevel(level)
        self.assertGreater(len(texts), 20)
        for text in texts + [stream.getvalue(), output.getvalue()]:
            self.assertNotIn("canary", text.lower())

    def test_malformed_output_cannot_be_reached_through_the_refusal(self):
        """A parser's own exception carries the whole text it was given."""
        for data in (b'{"canary": ', b'{"canary": 1} x', b'{"canary": 1, "canary": 2}', b'\xff canary', b'["canary"]'):
            world = X.World()
            acquisition, output = world.attempt(adapter=data)
            self.assertEqual(output, data)
            for _ in range(2):
                exc, seen = refusal(world.ledger.accept, acquisition, data), 0
                self.assertEqual(world.state(acquisition), "rejected")
                while exc is not None:
                    self.assertNotIn("canary", str(vars(exc)) + repr(exc.args))
                    exc, seen = exc.__cause__ or exc.__context__, seen + 1
                self.assertEqual(seen, 1)

    def provoke(self):
        """Every kind of refusal with canaries in the reference, the session, the bytes and the exceptions."""
        texts = []

        def note(value):
            if isinstance(value, BaseException):
                texts.extend([str(value), repr(value), repr(value.args), str(value.__cause__)])
                self.assertIsNone(value.__cause__)
                while value is not None:  # nothing that refused the bytes leads back to them
                    self.assertNotIn("canary", str(vars(value)))
                    value = value.__context__
            else:
                texts.append(repr(value))

        def world(**more):
            w = X.World(prefix="canary", **more)
            return w
        w = world()
        a, data = w.attempt(adapter=names("one"))
        note(w.ledger.receipt(a))
        note(w.issuer.issued[a])
        note(w.issuer.log[0])
        note(w.executor.requests[0])
        note(refusal(w.ledger.accept, a, b'{"canary":1}'))
        note(w.ledger.accept(a, data).receipt)
        w.executor.adapter = b"canary"
        b = w.open()
        w.executor.adapter = lambda _d: b'{"canary": "canary"}'
        outcome = w.ledger.run(b)
        note(outcome)
        note(refusal(w.ledger.accept, b, outcome.output))
        note(w.ledger.failure(b))
        for adapter in (lambda d: X.result(d, [X.bucket("canary", "canary")], extra="canary"),
                        lambda d: X.result(d, [dict(X.bucket("x"), native={"canary": "canary"})]),
                        lambda d: dict(X.result(d, [X.bucket("x")]), status="canary"),
                        lambda d: X.result(d, [dict(X.bucket("x"), type="canary.a.b")])):
            c, data = w.attempt(adapter=adapter)
            note(refusal(w.ledger.accept, c, data))
        for target, name in (("issuer", "alter_issue"), ("executor", "before"), ("issuer", "alter_release")):
            def fail(*_args):
                raise RuntimeError("canary")
            setattr(w.executor if target == "executor" else w.issuer, name, fail)
            d = w.open()
            note(w.ledger.run(d))
            note(w.ledger.failure(d))
            w = world()  # the ledger of an issuer that gave no answer runs nothing any more
        w.issuer.session = {"owner": "canary"}
        e = w.open()
        note(w.ledger.run(e))
        w.issuer.session = None
        w.executor.alter = lambda done: dataclasses.replace(done, used_reference="canary-other")
        f, data = w.attempt(adapter=names("one"))
        note(refusal(w.ledger.accept, f, data))
        for bad in ({"canary": 1}, "canary", dict(X.job().to_document(), job_id="canary")):
            note(refusal(w.ledger.open_invocation, bad, BIND, X.grant(BIND)))
        note(refusal(w.ledger.receipt, "canary"))
        return texts


class LimitationTests(LedgerTests):
    def test_an_adapter_that_repeats_an_old_output_is_not_detected(self):
        """An open limitation, stated on purpose: association is no proof that anything was acquired."""
        world, stored = X.World(), []

        def adapter(document):
            stored.append(X.encode(names("old")(document))) if not stored else None
            return stored[0]
        first, second = world.accepted(adapter=adapter), world.accepted(adapter=adapter)
        self.assertEqual(first.receipt.result_digest, second.receipt.result_digest)
        for value in (first, second):
            self.assertEqual(value.receipt.acquisition_authenticity, "unverified")
            self.assertIs(value.result.coverage_verified, False)

    def test_an_issuer_and_an_executor_that_are_wrong_in_the_same_way_are_not_detected(self):
        world = X.World()
        world.issuer.alter_issue = lambda a: dataclasses.replace(a, reference="ref-wrong")
        world.issuer.alter_release = lambda r: [dataclasses.replace(r[0], reference="ref-wrong")]
        world.executor.alter = lambda done: dataclasses.replace(done, used_reference="ref-wrong")
        self.assertEqual(world.accepted().receipt.acquisition_authenticity, "unverified")


if __name__ == "__main__":
    unittest.main()
