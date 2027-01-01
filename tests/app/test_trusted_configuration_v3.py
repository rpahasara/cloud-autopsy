"""CA-MS-06: one exact trusted configuration at the ``ca-adapter-protocol/0.3`` boundary.

Two adapter versions share protocol 0.3, WP4-A (``0.1.0``) and AWS Stage 2 (``0.2.0``), each with its own manifest,
registry and trusted profile. A result is validated only under the configuration of its own job. Expected outcomes come
from the owner's GO, not from implementation output. Synthetic fixtures and deterministic doubles only: no AWS account,
SDK, endpoint, credential or database connection.
"""

import dataclasses
import inspect
import itertools
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
for extra in (REPO / "src", REPO / "tools", Path(__file__).resolve().parent):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import test_aws_stage2 as M  # noqa: E402  (helpers only; no test class is re-exported)
import test_aws_stage3a_ebs as X3  # noqa: E402
import test_partition_boundary as PB  # noqa: E402
import test_protocol_v3 as PV  # noqa: E402
import test_relationship_identity as RI  # noqa: E402
import test_wp4a_aws_protocol_v3 as W  # noqa: E402
from cloud_autopsy.app import aws_profile_v3 as AV  # noqa: E402
from cloud_autopsy.core import errors as E  # noqa: E402
from cloud_autopsy.core import protocol_v3 as P3  # noqa: E402
from cloud_autopsy.core import protocol_v4 as P4  # noqa: E402
from cloud_autopsy.core import registry as R  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import adapter_stage2 as A2  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import adapter_v3 as V  # noqa: E402

F, INST = M.F, M.INST
EC2 = tuple(sorted(W.S.SPECS))
REFUSED, UNDECLARED = "not one trusted configuration", "declares no exact trusted configuration"
bind, refusal = RI.binding, RI.refusal


@dataclasses.dataclass(frozen=True)
class Side:
    """One 0.3 adapter version: its manifest, registry, bound profile, job helper and acquisition."""

    name: str
    manifest: object
    registry: object
    profile: object
    job: object
    acquire: object


WP4A = Side("WP4-A", W.MANIFEST3, W.REGISTRY, AV.PROFILE.for_binding(bind()),
            lambda types, mode: W.job3(types=types, mode=mode), V.acquire)
STAGE2 = Side("Stage 2", M.MAN, M.REG, M.P.PROFILE.for_binding(bind()),
              lambda types, mode: M.job(types=types, mode=mode), A2.acquire)
SIDES = ((WP4A, STAGE2), (STAGE2, WP4A))


def produce(side, job, resp):
    clock = M.T.FakeClock()
    return side.acquire(job.document, M.T.FixtureTransport(F.fixture(resp), clock), clock, clock.sleep)


def responses(kind):
    base, denied = F.responses(), [F.err(403, "UnauthorizedOperation")]
    return {"nonempty": base, "empty": F.responses(instances=[]),
            "partial": dict(base, **{"ec2:DescribeInstances": denied}),
            "failed": {k: denied for k in base}}[kind]


def results(side):
    """``(name, job, document)`` of every result kind of one adapter version."""
    jobs = {"EC2 scan": side.job(EC2, "scan"), "EC2 watch": side.job(EC2, "watch"),
            "instances": side.job((INST,), "scan")}
    if side is STAGE2:
        jobs["every type"] = side.job(M.ALL, "scan")
    for name, job in jobs.items():
        for kind in ("nonempty", "empty", "partial", "failed"):
            yield f"{name}, {kind}", job, produce(side, job, responses(kind))
        yield f"{name}, platform failure", job, P3.failed_result(job, "timeout")


def validate(doc, job, manifest, registry, profile):
    return P3.validate_result(json.loads(json.dumps(doc)), job, manifest, registry, bind(), profile)


def decode(doc, job, manifest, registry, profile):
    return P3.decode_result(A2.encode(doc), job, manifest, registry, bind(), profile)


ENTRY_POINTS = (validate, decode)


def declaring(side, value):
    """Test-only: ``side``'s profile with another declaration."""
    base = type(side.profile)
    return type("Declaring", (base,), {"trusted_configuration": lambda self: value})().for_binding(bind())


class Base(unittest.TestCase):
    case = ""  # the result kind under test, for failure messages

    def assert_refused(self, text, *args):
        for entry in ENTRY_POINTS:
            exc = refusal(entry, *args)
            self.assertEqual((getattr(exc, "code", None), getattr(exc, "reason", None)),
                             (E.RESULT_INVALID, "binding_inconsistent"), (self.case, entry.__name__))
            self.assertIn(text, str(exc), self.case)


class SubstitutionTests(Base):
    """Each part of the configuration is substituted alone, in both directions, for every result kind."""

    def each(self):
        for own, other in SIDES:
            for name, job, doc in results(own):
                self.case = f"{own.name}: {name}"
                yield own, other, job, doc

    def test_the_own_configuration_is_accepted(self):
        seen = {}
        for own, _other, job, doc in self.each():
            for entry in ENTRY_POINTS:
                accepted = entry(doc, job, own.manifest, own.registry, own.profile)
                self.assertEqual(accepted.status, doc["status"], self.case)
                self.assertIs(accepted.coverage_verified, False)
            seen.setdefault(own.name, set()).add(doc["status"])
        self.assertEqual(seen, {s.name: {"complete", "partial", "failed"} for s, _o in SIDES})  # no kind is missing

    def test_another_profile_is_refused(self):
        for own, other, job, doc in self.each():
            self.assert_refused(REFUSED, doc, job, own.manifest, own.registry, other.profile)

    def test_another_registry_is_refused(self):
        for own, other, job, doc in self.each():
            self.assert_refused(REFUSED, doc, job, own.manifest, other.registry, own.profile)
            self.assert_refused(REFUSED, doc, job, own.manifest, other.registry, other.profile)

    def test_another_manifest_is_refused(self):
        for own, other, job, doc in self.each():
            for registry, profile in itertools.product((own.registry, other.registry), (own.profile, other.profile)):
                for entry in ENTRY_POINTS:
                    exc = refusal(entry, doc, job, other.manifest, registry, profile)
                    self.assertEqual(getattr(exc, "code", None), E.RESULT_JOB_MISMATCH, self.case)

    def test_another_adapter_is_refused_although_job_and_result_agree(self):
        for own, other, job, doc in self.each():
            for field, value in (("adapter_version", other.manifest.document["adapter_version"]),
                                 ("adapter_version", "0.1"), ("adapter_id", "aws-other")):
                forged_job = dataclasses.replace(job, document=dict(job.document, **{field: value}))
                self.assert_refused(REFUSED, dict(doc, **{field: value}), forged_job, own.manifest, own.registry,
                                    own.profile)

    def test_a_job_that_names_another_registry_is_refused(self):
        for own, other, job, doc in self.each():
            forged_job = dataclasses.replace(job, document=dict(job.document, registry_digest=other.registry.digest))
            for registry in (own.registry, other.registry):
                self.assert_refused(REFUSED, doc, forged_job, own.manifest, registry, own.profile)


class SameTypesTests(Base):
    """Documents with exactly the same resource types are told apart too: types decide nothing."""

    def test_an_equivalent_registry_with_another_digest_is_refused(self):
        for side in (WP4A, STAGE2):
            path = AV.AP.REGISTRY_FILE if side is WP4A else M.P.REGISTRY_FILE
            document = json.loads(Path(path).read_text(encoding="utf-8"))
            twin = R.from_document(dict(document, registry_id=document["registry_id"] + "-twin"))
            self.assertEqual(twin.types, side.registry.types)
            for _name, job, doc in results(side):
                self.assert_refused(REFUSED, doc, job, side.manifest, twin, side.profile)
            for broken in (None, object()):
                self.assert_refused(REFUSED, doc, job, side.manifest, broken, side.profile)

    def test_the_approved_profile_refuses_every_synthetic_manifest(self):
        own = PV.binding()  # the binding of the 0.3 host vectors
        for manifest, configuration in ((PV.NOID_MANIFEST, PV.NOID_CONFIGURATION),
                                        (PV.CONT_MANIFEST, PV.CONT_CONFIGURATION),
                                        (PV.NOHEALTH_MANIFEST, PV.NOHEALTH_CONFIGURATION)):
            self.assertEqual(configuration[2], manifest.digest)
            ops = (PV.LIST, PV.EVENTS) if manifest is PV.NOHEALTH_MANIFEST else (PV.LIST, PV.STATUS, PV.EVENTS)
            job = PV.job(manifest=manifest, ops=ops)
            doc = P3.failed_result(job, "timeout")
            exact = declaring(WP4A, configuration).for_binding(own)
            for entry in (P3.validate_result, lambda d, *args: P3.decode_result(A2.encode(d), *args)):
                self.assertEqual(entry(doc, job, manifest, W.REGISTRY, own, exact).status, "failed")
                exc = refusal(entry, doc, job, manifest, W.REGISTRY, own, AV.PROFILE.for_binding(own))
                self.assertEqual((exc.code, exc.reason), (E.RESULT_INVALID, "binding_inconsistent"))
                self.assertIn(REFUSED, str(exc))
        for path in (PB.STAGE2, PB.WP4A):  # the multi-partition test manifests: one literal pin each
            self.assertEqual(path.profiles["aws-cn"].trusted_configuration()[2], path.manifests["aws-cn"].digest)
            self.assertNotEqual(path.profile.trusted_configuration()[2], path.manifests["aws-cn"].digest)


class DeclarationTests(Base):
    def setUp(self):
        self.cases = []
        for side in (WP4A, STAGE2):
            job = side.job((INST,), "scan")
            self.cases.append((side, job, produce(side, job, responses("empty"))))

    def test_each_approved_profile_names_exactly_its_own_documents(self):
        for side, version in ((WP4A, "0.1.0"), (STAGE2, "0.2.0")):
            d = side.manifest.document
            self.assertEqual(d["adapter_version"], version)
            self.assertEqual(side.profile.trusted_configuration(),
                             (d["adapter_id"], version, side.manifest.digest, side.registry.digest))
        every = {p.trusted_configuration() for p in (AV.PROFILE, M.P.PROFILE, RI.AP4.PROFILE, X3.AP.PROFILE)}
        self.assertEqual(len(every), 4)

    def test_a_missing_declaration_is_refused(self):
        self.assertIsNone(P3.ProviderProfileV3().trusted_configuration())  # deny by default
        for side, job, doc in self.cases:
            silent = type("Silent", (type(side.profile),),
                          {"trusted_configuration": P3.ProviderProfileV3.trusted_configuration})().for_binding(bind())
            self.assert_refused(UNDECLARED, doc, job, side.manifest, side.registry, silent)

    def test_a_malformed_declaration_is_refused_even_when_it_would_compare_equal(self):
        class AnyText(str):
            __hash__ = str.__hash__

            def __eq__(self, other):
                return True

            def __ne__(self, other):
                return False

        class AnyTuple(tuple):
            __hash__ = tuple.__hash__

            def __eq__(self, other):
                return True

            def __ne__(self, other):
                return False

        for side, job, doc in self.cases:
            good = side.profile.trusted_configuration()
            for value in (None, (), good[:3], good + ("",), list(good), dict(enumerate(good)), "".join(good), 4, True,
                          mock.ANY, (mock.ANY,) * 4, AnyTuple(good), *(
                              good[:n] + (bad,) + good[n + 1:] for n in range(4)
                              for bad in (None, 1, good[n].encode(), (good[n],), mock.ANY, AnyText("x")))):
                with self.subTest(side=side.name, value=repr(value)[:60]):
                    self.assert_refused(UNDECLARED, doc, job, side.manifest, side.registry, declaring(side, value))

    def test_a_wellformed_declaration_matches_exactly_and_has_no_wildcard(self):
        for (side, job, doc), other in zip(self.cases, (STAGE2, WP4A)):
            good = side.profile.trusted_configuration()
            self.assertEqual(validate(doc, job, side.manifest, side.registry, declaring(side, tuple(good))).status,
                             "complete")
            for n in range(4):
                near = {"", "*", good[n] + " ", good[n][:-1], good[n].upper()} - {good[n]}  # a version has no case
                if n:  # both versions have one adapter id
                    near.add(other.profile.trusted_configuration()[n])
                for bad in near:
                    with self.subTest(side=side.name, field=n, value=bad[-12:]):
                        self.assert_refused(REFUSED, doc, job, side.manifest, side.registry,
                                            declaring(side, good[:n] + (bad,) + good[n + 1:]))


class OrderTests(Base):
    def test_no_evidence_is_read_before_the_refusal(self):
        def read(self, *args):
            raise AssertionError("evidence was interpreted")

        evidence = ("conforms", "derive", "admits_resource", "admits_change", "admits_event", "event_conforms",
                    "event_id_pattern", "records_actors", "change_semantics", "state_supports", "admits_coverage",
                    "health_observed", "relationships_observed", "occurrence_required", "occurrence_kinds",
                    "recording_kinds", "clock_domains", "time_invariants")
        for own, other in SIDES:
            blind = type("Blind", (type(other.profile),), dict.fromkeys(evidence, read))().for_binding(bind())
            for name, job, doc in results(own):
                with self.subTest(f"{own.name}: {name}"):
                    self.assert_refused(REFUSED, doc, job, own.manifest, own.registry, blind)
            bad = dict(doc, status="invented", resources=[{"type": "x"}], coverage="none", gaps=None)
            self.assert_refused(REFUSED, bad, job, own.manifest, own.registry, other.profile)

    def test_partition_and_scope_are_still_checked_on_their_own(self):
        for side, job in ((WP4A, WP4A.job((INST,), "scan")), (STAGE2, STAGE2.job((INST,), "scan"))):
            doc = P3.failed_result(job, "timeout")
            unbound = type(side.profile)()
            self.assertEqual(unbound.trusted_configuration(), side.profile.trusted_configuration())
            for profile in (unbound, unbound.for_binding(bind(partition="aws-cn")),
                            unbound.for_binding(bind(account=M.OTHER))):
                exc = refusal(validate, doc, job, side.manifest, side.registry, profile)
                self.assertEqual(exc.reason, "binding_inconsistent")
                self.assertIn("profile is not bound", str(exc))


class IndependenceTests(Base):
    """The 0.3 and the 0.4 check are separate: each refuses with the other one removed."""

    def test_neither_boundary_relies_on_the_other(self):
        job3 = WP4A.job((INST,), "scan")
        doc3 = P3.failed_result(job3, "timeout")
        job4 = X3.job((INST,), skip=())
        doc4 = P4.failed_result(job4, "timeout")

        def outcome3():
            return refusal(validate, doc3, job3, WP4A.manifest, WP4A.registry, STAGE2.profile)

        def outcome4():
            return refusal(P4.validate_result, doc4, job4, X3.MAN, X3.REG, bind(), RI.AP4.PROFILE.for_binding(bind()))
        for module in (P3, P4):
            with mock.patch.object(module, "_exact_configuration", lambda *args: None):
                self.assertEqual((outcome3() is None, outcome4() is None), (module is P3, module is P4))
        self.assertIsNotNone(outcome3())
        self.assertIsNotNone(outcome4())

    def test_a_version_cannot_leave_its_boundary_out(self):
        boundary = inspect.signature(P3._validate_result).parameters["boundary"]
        self.assertEqual((boundary.default, boundary.kind), (inspect.Parameter.empty, inspect.Parameter.KEYWORD_ONLY))


if __name__ == "__main__":
    unittest.main()
