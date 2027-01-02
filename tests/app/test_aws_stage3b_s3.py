"""CA-MS-06 AWS Stage 3B-2: synthetic S3 bucket inventory under ``ca-adapter-protocol/0.5``.

Synthetic fixtures and deterministic doubles only: no AWS account, SDK, endpoint or credential. Results are produced
in-process by ``aws_adapter.adapter_s3`` and accepted or refused by the 0.5 invocation ledger with the trusted S3
profile. Expected outcomes come from ``docs/architecture/protocol-0.3/aws-stage3b-s3-design.md`` (sections 6 to 13) and
the owner's GO, not from implementation output.
"""

import copy
import dataclasses
import itertools
import json
import logging
import sys
import traceback
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for extra in (REPO / "src", Path(__file__).resolve().parent):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import aws_s3_fixtures as F  # noqa: E402
import protocol_v5_fixtures as X  # noqa: E402
from cloud_autopsy.app import aws_profile_s3 as AP  # noqa: E402
from cloud_autopsy.app import aws_profile_stage3a as AP3A  # noqa: E402
from cloud_autopsy.app import credential_broker as CB  # noqa: E402
from cloud_autopsy.core import errors as E  # noqa: E402
from cloud_autopsy.core import invocation_v5 as L  # noqa: E402
from cloud_autopsy.core import protocol_v2 as P2  # noqa: E402
from cloud_autopsy.core import protocol_v5 as P5  # noqa: E402
from cloud_autopsy.core import registry as R  # noqa: E402
from cloud_autopsy.core import registry_v3 as R3  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import adapter_s3 as A  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import adapter_stage3a as A3A  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import specs as S  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import specs_s3 as S3  # noqa: E402

ACCOUNT, OTHER, REGION, ELSEWHERE, MISSING = F.ACCOUNT, F.OTHER, F.REGION, F.ELSEWHERE, F.MISSING
BUCKET, LIST, INVALID, UNSUPPORTED = F.BUCKET, F.LIST, "invalid_response", "resource_type_unsupported"
bucket, page, pages, bodies, run, names, refusal = F.bucket, F.page, F.pages, F.bodies, F.run, F.names, X.refusal
ALL = ("health", "inventory", "relationships")
GOOD = "ca-synthetic-good"
MATCHING = f"ca-synthetic-{ACCOUNT}-{REGION}-an"


def unit(accepted, capability="inventory"):
    return {c: (outcome, basis) for _t, _s, c, outcome, basis in accepted.coverage}.get(capability)


def gaps(accepted):
    return {reason for *_rest, reason in accepted.gaps}


def scope(account=ACCOUNT, region=REGION):
    return S3.Scope("aws", account, region)


class Base(unittest.TestCase):
    maxDiff = None

    def assert_listing(self, responses, expected, reasons=(), j=None, b=None):
        """A finished listing: exactly these names; ``partial`` with exactly these gaps, or complete without any."""
        accepted, doc = run(responses, j, b)
        self.assertEqual(names(accepted), sorted(expected))
        self.assertEqual(gaps(accepted), set(reasons))
        self.assertEqual(accepted.status, "partial" if reasons else "complete")
        self.assertEqual(unit(accepted), ("partial" if reasons else "complete", "full_scan"))
        self.assertFalse(accepted.coverage_verified)
        return doc

    def assert_failed(self, responses, reason, j=None):
        """A failed listing: one gap, no coverage, and nothing of any page."""
        accepted, doc = run(responses, j)
        self.assertEqual((accepted.status, accepted.resources, accepted.coverage), ("failed", (), ()))
        self.assertEqual(accepted.gaps, ((BUCKET, None, "inventory", reason),))
        return doc

    def assert_host_refuses(self, forge, code=None, responses=None, j=None, b=None):
        """``forge(document)`` changes the adapter's document before its bytes are captured."""
        world = F.World(pages([bucket()]) if responses is None else responses)

        def forged(doc):
            doc = copy.deepcopy(doc)
            out = forge(doc)
            return A.encode(doc if out is None else out)

        world.forge = forged
        acquisition, output = world.attempt(j, b)
        exc = refusal(world.ledger.accept, acquisition, output)
        self.assertIsNotNone(exc, "the forged result was accepted")
        self.assertEqual(world.ledger.receipt(acquisition).state, "rejected")
        if code is not None:
            self.assertEqual(exc.code, code)
        return exc


# --------------------------------------------------------------------------------------------- configuration

class ArtefactTests(unittest.TestCase):
    def test_the_pinned_documents_are_the_approved_ones(self):
        design = (REPO / "docs/architecture/protocol-0.3/aws-stage3b-s3-design.md").read_text(encoding="utf-8")
        registry, manifest = [json.loads(part.split("```")[0]) for part in design.split("```json\n")[1:]]
        self.assertEqual(json.loads(Path(AP.REGISTRY_FILE).read_text(encoding="ascii")), registry)
        self.assertEqual(json.loads(Path(AP.MANIFEST_FILE).read_text(encoding="ascii")), manifest)
        for digest in (AP.APPROVED_REGISTRY_DIGEST, AP.APPROVED_MANIFEST_DIGEST):
            self.assertIn(digest, design)
        self.assertEqual(AP.TRUSTED_CONFIGURATION, (A.ADAPTER_ID, A.ADAPTER_VERSION, F.MANIFEST.digest,
                                                    F.REGISTRY.document_digest))

    def test_the_configuration_is_exactly_one_read_with_one_permission(self):
        m = F.MANIFEST.to_document()
        self.assertEqual((m["contract_version"], m["adapter_id"], m["adapter_version"]),
                         ("ca-adapter-protocol/0.5", "aws-s3", "0.1.0"))
        self.assertEqual((m["resource_types"], m["operations"], m["required_permissions"], m["event_sources"]),
                         ([BUCKET], [LIST], ["s3:ListAllMyBuckets"], []))
        self.assertEqual(m["capabilities"], {BUCKET: {"changes": [], "health": [], "inventory": [LIST],
                                                      "relationships": []}})
        self.assertEqual(m["limits"], {"max_resources": 5000, "max_output_bytes": 1048576, "max_runtime_ms": 120000})
        self.assertEqual((S3.READ_OPERATIONS, S3.PERMISSIONS),
                         ({LIST: ("s3", "ListBuckets")}, {LIST: "s3:ListAllMyBuckets"}))
        self.assertEqual(A.MAX_RESOURCES, m["limits"]["max_resources"])
        r = json.loads(Path(AP.REGISTRY_FILE).read_text(encoding="ascii"))
        self.assertEqual((r["contract_version"], [t["type"] for t in r["types"]]),
                         ("ca-resource-registry/0.3", [BUCKET]))
        self.assertTrue(F.REGISTRY.owner_scoped(BUCKET))

    def test_changed_documents_are_refused_by_their_pins(self):
        with self.assertRaises(ValueError):
            AP.load_registry(expected_digest=AP.APPROVED_MANIFEST_DIGEST)
        with self.assertRaises(ValueError):
            AP.load_manifest(F.REGISTRY, expected_digest=AP.APPROVED_REGISTRY_DIGEST)
        doc = F.MANIFEST.to_document()
        doc["limits"]["max_resources"] = 4999
        other = P5.decode_manifest(doc, F.REGISTRY)
        issuer = X.SyntheticIssuer()
        ledger = L.InvocationLedger(issuer, [L.AdapterConfiguration(other, F.REGISTRY, AP.PROFILE,
                                                                    X.SyntheticExecutor(issuer))])
        b = F.binding()
        j = P5.authorize_job(other, F.REGISTRY, b, F.JOB_ID, [BUCKET], [LIST],
                             [{"type": BUCKET, "capability": "inventory"}], (), None, acquisition_scope="cluster",
                             mode="scan", watch_window_ms=0, grant=F.grant(b), time_window=None)
        self.assertIsNotNone(refusal(ledger.open_invocation, j.to_document(), b, F.grant(b)))
        self.assertEqual(issuer.requests, [])

    def test_older_hosts_and_the_credential_broker_refuse_it(self):
        raw = Path(AP.REGISTRY_FILE).read_bytes()
        self.assertEqual(refusal(R.load, raw).code, E.REGISTRY_VERSION_UNSUPPORTED)
        with self.assertRaises(E.PlatformError):
            P2.decode_manifest(F.MANIFEST.to_document(), F.REGISTRY)
        self.assertIsNone(CB.READ_ACTION.fullmatch("s3:ListAllMyBuckets"))  # correct until its own reviewed change

    def test_files_are_ascii_with_lf(self):
        for path in (AP.__file__, A.__file__, S3.__file__, AP.REGISTRY_FILE, AP.MANIFEST_FILE):
            data = Path(path).read_bytes()
            self.assertTrue(data.isascii() and b"\r" not in data and data.endswith(b"\n"), path)


class SelectionTests(unittest.TestCase):
    def test_the_adapter_takes_exactly_its_own_jobs(self):
        good = F.job(ALL).to_document()
        A.Context(good)
        bad = [None, [], {}, dict(good, contract_version="ca-adapter-protocol/0.4"), dict(good, kind="result"),
               dict(good, adapter_id="aws-ec2"), dict(good, adapter_version="0.1.1"), dict(good, mode="watch"),
               dict(good, actor_policy="project"), dict(good, acquisition_scope="namespaced"),
               dict(good, sub_scopes=["x"]), dict(good, partition="aws-cn"), dict(good, partition=None),
               dict(good, scope=[ACCOUNT]), dict(good, scope=[ACCOUNT, REGION, "x"]), dict(good, scope=ACCOUNT),
               dict(good, scope=["1234", REGION]), dict(good, scope=[ACCOUNT, "US-EAST-1"]),
               dict(good, scope=[ACCOUNT, "cn-north-1"]), dict(good, scope=[ACCOUNT, "us-gov-west-1"]),
               dict(good, resource_types=[]), dict(good, resource_types=[BUCKET, S.INSTANCE]),
               dict(good, resource_types=[S.INSTANCE]), dict(good, operations=[]),
               dict(good, operations=[LIST, "aws.ec2_describe_instances"]), dict(good, requested_capabilities=[]),
               dict(good, requested_capabilities=None), dict(good, requested_capabilities=["inventory"]),
               dict(good, requested_capabilities=[{"type": BUCKET, "capability": "health"}]),
               dict(good, requested_capabilities=[{"type": BUCKET, "capability": "inventory"}] * 2),
               dict(good, requested_capabilities=[{"type": BUCKET, "capability": "inventory"}, {"type": [], "x": 1}]),
               dict(good, limits=None), dict(good, limits={}),
               dict(good, limits=dict(good["limits"], max_resources="9")),
               dict(good, requested_capabilities=[{"type": BUCKET, "capability": "inventory"},
                                                  {"type": BUCKET, "capability": "changes"}]),
               dict(good, requested_capabilities=[{"type": BUCKET, "capability": "inventory"},
                                                  {"type": S.INSTANCE, "capability": "inventory"}])]
        for document in bad:
            tr = F.transport({})
            with self.assertRaises(ValueError):
                A.acquire(document, tr, lambda: 0, None)
            self.assertEqual(tr.requests, [])

    def test_the_other_aws_adapters_refuse_an_s3_job(self):
        with self.assertRaises(ValueError):
            A3A.acquire_selected(F.job().to_document(), None, None, None)

    def test_profiles_are_not_interchangeable(self):
        b = F.binding()
        for profile in (AP3A.PROFILE, AP3A.PROFILE.for_binding(b), object(), AP.AwsS3Profile):
            with self.assertRaises(TypeError):
                F.World(pages([bucket()]), profile=profile)
        world = F.World(pages([bucket()]), profile=X.Profile("alpha"))  # a 0.5 profile of another provider
        self.assertIsNotNone(refusal(world.open))
        self.assertEqual(world.issuer.requests, [])


# --------------------------------------------------------------------------------------------- inventory

class InventoryTests(Base):
    def test_buckets_of_one_and_several_pages(self):
        self.assert_listing(pages([bucket()]), ["ca-synthetic-a"])
        self.assert_listing(pages([bucket("aaa"), bucket("bbb")], [bucket("ccc")], [bucket("ddd")]),
                            ["aaa", "bbb", "ccc", "ddd"])

    def test_an_empty_listing_is_complete_and_says_none_were_returned(self):
        self.assert_listing(pages([]), [])

    def test_empty_and_short_pages_with_a_token_are_not_the_end(self):
        self.assert_listing(pages([], [bucket("aaa")], [], [bucket("bbb")], []), ["aaa", "bbb"])

    def test_every_page_order_gives_equal_accepted_content(self):
        groups = [[bucket("aaa"), bucket("bbb")], [bucket("ccc")], [], [bucket("ddd")]]
        want = None
        for order in itertools.permutations(groups):
            doc = self.assert_listing(pages(*order), ["aaa", "bbb", "ccc", "ddd"])
            want = want or A.encode(doc)
            self.assertEqual(A.encode(doc), want)

    def test_exactly_two_fields_are_accepted(self):
        accepted, doc = run(pages([bucket()]))
        self.assertEqual([r["native"] for r in doc["resources"]], [{"Name": "ca-synthetic-a", "BucketRegion": REGION}])
        (resource,) = accepted.resources
        self.assertEqual((resource.native, resource.attributes, resource.operation),
                         ({"Name": "ca-synthetic-a", "BucketRegion": REGION}, {"bucket_region": REGION}, LIST))
        for name in ("changes", "relationships", "events", "principals"):
            self.assertEqual(doc[name], [])

    def test_health_and_relationships_are_unsupported_and_cap_the_status(self):
        for caps in (("health", "inventory"), ("inventory", "relationships"), ALL):
            accepted, doc = run(pages([bucket()]), F.job(caps))
            self.assertEqual((accepted.status, doc["gaps"]), ("partial", []))
            self.assertEqual(unit(accepted), ("complete", "full_scan"))
            for c in set(caps) - {"inventory"}:
                self.assertEqual(unit(accepted, c), ("unsupported", "none"))
            accepted, _doc = run(pages([bucket(region=ELSEWHERE)]), F.job(caps))
            self.assertEqual((unit(accepted), gaps(accepted)), (("partial", "full_scan"), {INVALID}))
            self.assertEqual(run({}, F.job(caps))[0].status, "failed")

    def test_changes_cannot_be_requested(self):
        self.assertIsNotNone(refusal(F.job, ("changes", "inventory")))

    def test_authenticity_and_coverage_stay_unverified(self):
        world = F.World(pages([bucket()]))
        accepted = world.accepted()
        self.assertEqual(accepted.receipt.acquisition_authenticity, L.AUTHENTICITY)
        self.assertIn("unverified", L.AUTHENTICITY)
        self.assertEqual((accepted.result.coverage_verified, accepted.result.coverage_assertion),
                         (False, "adapter_asserted"))


# --------------------------------------------------------------------------------------------- identity

class IdentityTests(Base):
    def identity(self, b=None, job_id=F.JOB_ID, world=None, **item):
        b = b or F.binding()
        region = b.scope[1]
        world = world or F.World()
        world.issuer.session = {"account": b.scope[0], "partition": b.partition}  # another correct fixture session
        world.responses = pages([bucket(region=region, **item)], region=region)
        accepted = world.accepted(F.job(b=b, job_id=job_id), b)
        return accepted.result.resources[0]

    def test_the_identity_is_partition_account_and_name_without_the_region(self):
        resource = self.identity()
        self.assertEqual(resource.identity.car, f"car:aws:aws:{ACCOUNT}:aws.s3.bucket:ca-synthetic-a")
        for value in (resource.identity.car, resource.identity.generation, repr(resource.identity)):
            self.assertNotIn(REGION, value)

    def test_one_name_under_two_regional_bindings_is_one_car_and_two_generations(self):
        a = self.identity().identity
        b = self.identity(F.binding(region=ELSEWHERE, binding_id="00000000-0000-4000-8000-0000000000c2")).identity
        self.assertEqual(a.car, b.car)
        self.assertNotEqual(a.generation, b.generation)
        self.assertNotEqual(a.key(), b.key())

    def test_every_acquisition_has_its_own_generation(self):
        world = F.World()
        seen = [self.identity(world=world, job_id=j).identity for j in (F.JOB_ID, F.JOB_ID, F.OTHER_JOB)]
        self.assertEqual(len({i.car for i in seen}), 1)
        self.assertEqual(len({i.generation for i in seen}), 3)

    def test_the_generation_is_the_hosts_and_takes_nothing_from_aws(self):
        world = F.World(pages([bucket("aaa", CreationDate="2020-01-01T00:00:00Z"),
                               bucket("bbb", CreationDate="2021-01-01T00:00:00Z")]))
        accepted = world.accepted()
        expected = P5.acquisition_generation(F.TENANT, F.BINDING_ID, F.JOB_ID, accepted.receipt.acquisition_id, BUCKET)
        self.assertEqual({r.identity.generation for r in accepted.result.resources}, {expected})
        self.assertNotIn(expected.encode(), A.encode(world.documents[0]))

    def test_tenants_and_accounts_are_separate(self):
        a = self.identity().identity
        b = self.identity(F.binding(tenant=F.OTHER_TENANT)).identity
        c = self.identity(F.binding(account=OTHER)).identity
        self.assertEqual(a.car, b.car)
        self.assertEqual((a.key()[0], b.key()[0]), (F.TENANT, F.OTHER_TENANT))
        self.assertNotEqual(a.car, c.car)
        self.assertEqual(len({i.generation for i in (a, b, c)}), 3)

    def test_the_profile_rule_is_the_account_segment_only(self):
        profile = AP.PROFILE.for_binding(F.binding())
        self.assertEqual(profile.host_identity(BUCKET), (1, "acquisition-scoped/0.1"))
        for other in (S.INSTANCE, "aws.s3", "", None):
            self.assertIsNone(profile.host_identity(other))


# --------------------------------------------------------------------------------------------- ownership

class SessionTests(Base):
    def assert_session_refused(self, session, b=None):
        b = b or F.binding()
        world = F.World(pages([bucket(region=b.scope[1])], region=b.scope[1]), session=session)
        acquisition = world.open(F.job(b=b), b)
        outcome = world.ledger.run(acquisition)
        self.assertIsNone(outcome.output)
        self.assertEqual(world.ledger.receipt(acquisition).state, "failed")
        self.assertEqual((world.requests, world.executor.requests), ([], []), "the adapter was started")
        for shown in (repr(outcome), repr(world.ledger.receipt(acquisition))):
            self.assertNotIn(OTHER, shown)

    def test_the_session_of_another_account_or_partition_never_starts_the_adapter(self):
        good = F.SESSION
        for session in (dict(good, account=OTHER), dict(good, partition="aws-cn"), dict(good, partition=""),
                        dict(good, account=""), dict(good, account=ACCOUNT[:-1]), dict(good, account=ACCOUNT + "0"),
                        dict(good, account=ACCOUNT + "\n"), dict(good, account=" " + ACCOUNT),
                        dict(good, account="\uff11" + ACCOUNT[1:]), {"account": ACCOUNT}, {"partition": "aws"}, {},
                        dict(good, region=REGION), dict(good, arn="PLANTED"), {"Account": ACCOUNT, "partition": "aws"}):
            with self.subTest(session=session):
                self.assert_session_refused(session)

    def test_the_bound_account_decides_and_not_the_usual_one(self):
        self.assert_session_refused(F.SESSION, F.binding(account=OTHER))
        b = F.binding(account=OTHER)
        accepted, _doc = run(pages([bucket()]), b=b, session={"account": OTHER, "partition": "aws"})
        self.assertEqual(accepted.resources[0].identity.car.split(":")[3], OTHER)

    def test_the_profile_itself_judges_only_when_it_is_bound_to_that_binding(self):
        b, profile = F.binding(), AP.PROFILE.for_binding(F.binding())
        self.assertIs(profile.admits_session(b, dict(F.SESSION)), True)
        self.assertFalse(AP.PROFILE.admits_session(b, dict(F.SESSION)))
        for other in (F.binding(account=OTHER), F.binding(region=ELSEWHERE)):
            self.assertFalse(profile.admits_session(other, dict(F.SESSION)))

    def test_a_session_that_is_exchanged_after_the_run_is_not_what_is_judged(self):
        world = F.World(pages([bucket()]))
        acquisition, output = world.attempt()
        world.issuer.session = dict(F.SESSION, account=OTHER)
        self.assertEqual(world.ledger.accept(acquisition, output).result.status, "complete")

    def test_bindings_the_profile_cannot_represent(self):
        for b in (F.binding(partition="aws-cn", region="cn-north-1"), F.binding(partition="aws-us-gov"),
                  F.binding(partition="aws-cn"), F.binding(region="cn-north-1"), F.binding(region="us-gov-west-1"),
                  F.binding(account="1234"), F.binding(region="US-EAST-1"), X.BINDINGS["alpha"],
                  dataclasses.replace(F.binding(), provider="alpha")):
            with self.assertRaises(ValueError):
                AP.PROFILE.for_binding(b)


class OwnerTests(Base):
    def listing(self, *owners):
        documents = []
        for i, owner in enumerate(owners):
            token = None if i == len(owners) - 1 else f"PLANTED-token-{i}"
            documents.append(page([bucket(f"ca-{i}")], token, Owner=owner))
        return bodies(*documents)

    def test_equal_or_absent_owners_have_no_effect(self):
        one = {"ID": F.OWNER}
        for owners in ((one, one), (one, MISSING), (MISSING, one), (None, one, None), ({}, one), ({"ID": None}, one),
                       (MISSING, MISSING), (dict(one, DisplayName="PLANTED-x"), dict(one, DisplayName="PLANTED-y")),
                       (dict(one, DisplayName=7), one), ({"ID": "x" * 256}, {"ID": "x" * 256})):
            with self.subTest(owners=owners):
                self.assert_listing(self.listing(*owners), [f"ca-{i}" for i in range(len(owners))])

    def test_contradicting_or_malformed_owners_refuse_the_whole_listing(self):
        one, two = {"ID": F.OWNER}, {"ID": "PLANTED-second-owner"}
        for owners in ((one, two), (two, one), (one, MISSING, two), (one, one, two), (one, {"ID": F.OWNER.upper()}),
                       ({"ID": ""}, one), (one, {"ID": ""}), ({"ID": 7},), (one, {"ID": ["x"]}), ("owner",),
                       (one, []), (False,), (one, 0), ({"ID": "has space"},), ({"ID": "x" * 257},),
                       ({"ID": F.OWNER + "\n"},), ({"ID": "\u00e9"},), ({"ID": False},)):
            with self.subTest(owners=owners):
                doc = self.assert_failed(self.listing(*owners), INVALID)
                self.assertNotIn("PLANTED", json.dumps(doc))

    def test_the_refusal_does_not_say_why(self):
        one, two = {"ID": F.OWNER}, {"ID": "PLANTED-second-owner"}
        contradiction = run(self.listing(one, two))[1]
        prefix = run(bodies(page([bucket()], "PLANTED-token"), page([bucket()], Prefix="x")))[1]
        self.assertEqual(contradiction, prefix)


# --------------------------------------------------------------------------------------------- items

class RegionTests(Base):
    def test_only_the_bound_region_is_admitted(self):
        for region in (MISSING, None, "", ELSEWHERE, "US-EAST-1", "us-east-1 ", "us-east-1\n", "EU", "us-east-2", 1,
                       [REGION], {"x": REGION}, True):
            with self.subTest(region=region):
                self.assert_listing(pages([bucket(BucketRegion=region), bucket(GOOD)]), [GOOD], [INVALID])

    def test_the_old_location_name_is_not_translated(self):
        b = F.binding(region=ELSEWHERE)
        self.assert_listing(pages([bucket(BucketRegion="EU"), bucket(GOOD, ELSEWHERE)], region=ELSEWHERE), [GOOD],
                            [INVALID], b=b)


class NameTests(Base):
    ADMITTED = ("abc", "a" * 63, "a.b", "my.bucket-1", "1ab", "0-0", "a--b", "192.168.5", "192.168.5.4.1", "1.2.3.a",
                "ca-an1", "can", MATCHING, "x-an-x", "xn-a", "sthree", "amzn-s3-demo", "s3alias", "x-s3", "mrapx")
    UNSUPPORTED = ("foo-an", f"foo-{ACCOUNT}-an", f"foo-{REGION}-an", f"foo-{ACCOUNT[1:]}-{REGION}-an",
                   f"{ACCOUNT}-{REGION}-an", "foo-1234567890123-us-east-1-an", "xn--abc", "sthree-abc",
                   "sthree-configurator", "amzn-s3-demo-bucket", "foo-s3alias", "foo--ol-s3", "foo.mrap", "foo--x-s3",
                   "foo--table-s3", f"xn--x-{ACCOUNT}-{REGION}-an", "foo--use1-az4--x-s3")
    CONTRADICTING = (f"foo-{OTHER}-{REGION}-an", f"foo-{ACCOUNT}-{ELSEWHERE}-an", f"foo-{OTHER}-{ELSEWHERE}-an",
                     f"foo-{ACCOUNT}-us-gov-west-1-an", f"foo-{OTHER}-eusc-de-east-1-an",
                     f"foo-{ACCOUNT}-us-iso-east-1-an",
                     f"xn--x-{OTHER}-{REGION}-an")
    OLD = ("Abc", "a_b", "ABC", "a" * 64, "a" * 255, "_ab", "Abc.", "My_Old.Bucket", "-Ab")
    INVALID_EVERYWHERE = ("", "a", "ab", "a" * 256, "A" * 256, "-ab", "ab-", ".ab", "ab.", "a..b", "192.168.5.4",
                          "1.1.1.1", "999.999.999.999", "abc\n", "\nabc", "abc ", "a b", "a/b", "a:b", "ab\u00e9",
                          "abc\u0000", "a\tb", "\uff41bc", "abc\u2028", "a\u0301bc", "ab$")

    def assert_name(self, name, reason, region=REGION):
        b = F.binding(region=region)
        responses = pages([bucket(name, region), bucket(GOOD, region)], region=region)
        admitted = [name] if reason is None else []
        self.assert_listing(responses, [GOOD] + admitted, [] if reason is None else [reason], b=b)
        profile = AP.PROFILE.for_binding(b)
        self.assertIs(profile.conforms(BUCKET, {"Name": name, "BucketRegion": region}), reason is None)
        if reason is not None:  # the host refuses the name whatever the adapter does
            def forge(doc):
                doc["resources"][0]["native"]["Name"] = name
            self.assert_host_refuses(forge, responses=pages([bucket(GOOD, region)], region=region), b=b)

    def test_admitted_names(self):
        for name in self.ADMITTED:
            with self.subTest(name=name):
                self.assert_name(name, None)

    def test_reserved_names_are_unsupported(self):
        for name in self.UNSUPPORTED:
            with self.subTest(name=name):
                self.assert_name(name, UNSUPPORTED)

    def test_a_name_of_another_account_or_region_contradicts_the_binding(self):
        for name in self.CONTRADICTING:
            with self.subTest(name=name):
                self.assert_name(name, INVALID)
        self.assert_name(MATCHING, INVALID, ELSEWHERE)  # the same name, seen from another binding

    def test_old_names_are_unsupported_where_they_can_exist_and_invalid_elsewhere(self):
        for name in self.OLD:
            with self.subTest(name=name):
                self.assert_name(name, UNSUPPORTED)
                self.assert_name(name, INVALID, ELSEWHERE)

    def test_everything_else_is_invalid(self):
        for name in self.INVALID_EVERYWHERE:
            with self.subTest(name=name):
                self.assert_name(name, INVALID)
                self.assert_name(name, INVALID, ELSEWHERE)

    def test_names_that_are_not_strings_and_items_that_are_not_objects(self):
        for item in (bucket(Name=MISSING), bucket(Name=None), bucket(Name=7), bucket(Name=["abc"]), bucket(Name={}),
                     bucket(Name=True), {}, None, "abc", 7, ["abc"], True):
            with self.subTest(item=item):
                self.assert_listing(pages([item, bucket(GOOD)]), [GOOD], [INVALID])

    def test_names_are_compared_exactly(self):
        self.assert_listing(pages([bucket("abc"), bucket("ABC")]), ["abc"], [UNSUPPORTED])
        doc = self.assert_listing(pages([bucket("abc"), bucket("ab-c"), bucket("ab.c")]), ["ab-c", "ab.c", "abc"])
        self.assertEqual(doc["diagnostics"]["duplicates"], 0)

    def test_a_matching_suffix_proves_nothing(self):
        world = F.World(pages([bucket(MATCHING)]), session=dict(F.SESSION, account=OTHER))
        acquisition = world.open()
        self.assertIsNone(world.ledger.run(acquisition).output)
        self.assertEqual(world.requests, [])
        self.assert_listing(pages([bucket(MATCHING, region=MISSING)]), [], [INVALID])

    def test_every_reason_is_a_fixed_code_with_a_protocol_gap(self):
        self.assertLessEqual(set(S3.REASONS.values()), {INVALID, UNSUPPORTED})
        found = {S3.name_problem(n, scope()) for n in
                 self.ADMITTED + self.UNSUPPORTED + self.CONTRADICTING + self.OLD + self.INVALID_EVERYWHERE}
        self.assertEqual(found, {None, "name_reserved", "name_contradicts_scope", "name_old_form", "name_invalid"})


class EvidenceTests(Base):
    ARN = "arn:aws:s3express:us-east-1:111122223333:bucket/PLANTED"

    def test_a_bucket_arn_marks_an_unsupported_kind(self):
        for arn in (self.ARN, "", 7, [], False):
            self.assert_listing(pages([bucket(BucketArn=arn), bucket(GOOD)]), [GOOD], [UNSUPPORTED])
        self.assert_listing(pages([bucket(BucketArn=None), bucket(GOOD)]), ["ca-synthetic-a", GOOD])

    def assert_group(self, items, expected, reasons, duplicates):
        """The same outcome in every order, on one page and on pages of their own."""
        outputs = set()
        for order in itertools.permutations(list(items) + [bucket(GOOD)]):
            for groups in ([list(order)], [[i] for i in order]):
                doc = self.assert_listing(pages(*groups), [GOOD] + expected, reasons)
                self.assertEqual(doc["diagnostics"]["duplicates"], duplicates)
                outputs.add(A.encode(doc))
        self.assertEqual(len(outputs), 1)

    def test_an_equal_repetition_keeps_one_entry_and_is_never_complete(self):
        self.assert_group([bucket(), bucket()], ["ca-synthetic-a"], [INVALID], 1)
        self.assert_group([bucket()] * 3, ["ca-synthetic-a"], [INVALID], 2)
        reordered = dict(reversed(list(bucket().items())))
        self.assertNotEqual(json.dumps(bucket()), json.dumps(reordered))
        raw = json.dumps(page([bucket(), reordered]))  # the fixture transport would sort the members of a ``body``
        doc = self.assert_listing({F.key(): [{"status": 200, "raw": raw}]}, ["ca-synthetic-a"], [INVALID])
        self.assertEqual(doc["diagnostics"]["duplicates"], 1)

    def test_any_difference_keeps_none(self):
        for other in (bucket(CreationDate="2009-01-01T00:00:00Z"), bucket(CreationDate=MISSING),
                      bucket(CreationDate=None), bucket(unknown="x"), bucket(**{"x-unknown": MISSING}),
                      bucket(BucketArn=None)):
            with self.subTest(other=other):
                self.assert_group([bucket(), other], [], [INVALID], 0)
                self.assert_group([bucket(), bucket(), other], [], [INVALID], 0)
        self.assert_group([bucket(n=1), bucket(n=True)], [], [INVALID], 0)
        self.assert_group([bucket(n=1), bucket(n=1.0)], [], [INVALID], 0)

    def test_an_unusable_twin_is_compared_before_it_is_left_out(self):
        for other in (bucket(region=ELSEWHERE), bucket(region=MISSING), bucket(region=None)):
            self.assert_group([bucket(), other], [], [INVALID], 0)
        self.assert_group([bucket(), bucket(BucketArn=self.ARN)], [], [INVALID, UNSUPPORTED], 0)

    def test_repeated_unusable_entries(self):
        self.assert_group([bucket(region=None)] * 2, [], [INVALID], 1)
        self.assert_group([bucket("foo-an")] * 2, [], [INVALID, UNSUPPORTED], 1)

    def test_a_problem_of_one_name_does_not_touch_another(self):
        self.assert_listing(pages([bucket("aaa"), bucket("bbb"), bucket("bbb", n=1), bucket("ccc", ELSEWHERE)],
                                  [bucket("ddd"), bucket("ddd"), bucket("foo-an")]), ["aaa", "ddd"],
                            [INVALID, UNSUPPORTED])

    def test_nothing_usable_is_partial_and_not_an_empty_complete_listing(self):
        for item, reason in ((bucket(region=ELSEWHERE), INVALID), (bucket("foo-an"), UNSUPPORTED), (None, INVALID)):
            self.assert_listing(pages([item]), [], [reason])


# --------------------------------------------------------------------------------------------- listing

class ResponseTests(Base):
    def test_a_page_that_is_not_what_was_asked_for_refuses_the_listing(self):
        for change in ({"Buckets": MISSING}, {"Buckets": None}, {"Buckets": {}}, {"Buckets": "x"}, {"Buckets": 0},
                       {"Buckets": False}, {"Prefix": ""}, {"Prefix": "ca-"}, {"Prefix": 0}, {"Prefix": []}):
            with self.subTest(change=change):
                self.assert_failed(bodies(page([bucket()], **change)), INVALID)
                self.assert_failed(bodies(page([bucket("aaa")], "PLANTED-t"), page([bucket()], **change)), INVALID)
                self.assert_failed(bodies(page([bucket("aaa")], "PLANTED-t", **change), page([bucket()])), INVALID)
        self.assert_listing(bodies(page([bucket()], Prefix=None)), ["ca-synthetic-a"])

    def test_more_items_than_asked_for_refuse_the_listing(self):
        self.assert_listing(pages(F.many(1000)), [b["Name"] for b in F.many(1000)])
        self.assert_failed(pages(F.many(1001)), INVALID)
        self.assert_failed(pages([bucket()], F.many(1001)), INVALID)
        self.assert_failed(pages([None] * 1001), INVALID)

    def test_malformed_bodies(self):
        good = json.dumps(page([bucket()]))
        for raw in ("", "{", "[]", "null", '{"Buckets":[],"Buckets":[]}', '{"Buckets":[NaN]}', '{"Buckets":[1e999]}',
                    '{"Buckets":["\\ud800"]}', good + "x", "[" * 5000, "<ListAllMyBucketsResult/>"):
            with self.subTest(raw=raw[:30]):
                self.assert_failed({F.key(): [{"status": 200, "raw": raw}]}, INVALID)

    def test_an_oversized_page_is_a_limit(self):
        self.assert_failed({F.key(): [{"status": 200, "body": page([bucket()]), "pad": 262_144}]}, "limit_reached")
        self.assert_failed(dict(pages([bucket()], [bucket("bbb")]), **{
            F.key("PLANTED-token-1"): [{"status": 200, "body": page([bucket("bbb")]), "pad": 262_144}]}),
            "limit_reached")


class PaginationTests(Base):
    def test_malformed_tokens_refuse_the_listing(self):
        for token in (None, "", "x" * 1025, 7, 0, False, True, ["t"], {}, "a b", "t\n", "\u00e9", "a#b", "a?b", "a&b"):
            with self.subTest(token=token):
                self.assert_failed(bodies(page([bucket()], ContinuationToken=token)), INVALID)
                self.assert_failed(bodies(page([bucket()], "PLANTED-t"),
                                          page([bucket("bbb")], ContinuationToken=token)), INVALID)
        self.assert_listing(bodies(page([bucket()], "x" * 1024), page([bucket("bbb")])), ["bbb", "ca-synthetic-a"])

    def test_a_repeated_token_refuses_the_listing(self):
        for tokens in (("t1", "t1"), ("t1", "t2", "t1"), ("t1", "t2", "t2")):
            documents = [page([bucket(f"ca-{i}")], t) for i, t in enumerate(tokens)] + [page([bucket()])]
            self.assert_failed(bodies(*documents), INVALID)

    def test_fifty_pages_are_read_and_a_fifty_first_is_a_limit(self):
        for count, good in ((50, True), (51, False)):
            groups = [[bucket(f"ca-{i:03d}")] for i in range(count)]
            if good:
                self.assert_listing(pages(*groups), [g[0]["Name"] for g in groups])
            else:
                self.assert_failed(pages(*groups), "limit_reached")
                self.assertEqual(len(F.produce(pages(*groups))[1]), 50)

    def test_a_failure_on_a_later_page_keeps_nothing(self):
        for answer, reason in ((F.error(403, "AccessDenied"), "permission_denied"),
                               (F.error(400, "InvalidArgument"), "adapter_error"),
                               (F.error(500, "InternalError"), "api_unavailable"), ({"fail": "timeout"}, "timeout")):
            responses = pages([bucket("aaa")], [bucket("bbb")], [bucket("ccc")])
            responses[F.key("PLANTED-token-2")] = [answer] * 4
            self.assert_failed(responses, reason)

    def test_an_expired_token_is_about_credentials_and_never_restarts(self):
        for code in ("ExpiredToken", "InvalidToken", "TokenRefreshRequired"):
            for status in (400, 403):
                responses = pages([bucket("aaa")], [bucket("bbb")])
                responses[F.key()] *= 2  # a restart would find the first page again
                responses[F.key("PLANTED-token-1")].insert(0, F.error(status, code))
                self.assert_failed(responses, "permission_denied")
                self.assertEqual(F.produce(copy.deepcopy(responses))[1], [F.key(), F.key("PLANTED-token-1")])
        for code in ("InvalidNextToken", "InvalidPaginationToken"):  # the expired page tokens of other services
            responses = pages([bucket("aaa")], [bucket("bbb")])
            responses[F.key()] *= 2
            responses[F.key("PLANTED-token-1")].insert(0, F.error(400, code))
            self.assert_failed(responses, "adapter_error")


class ErrorTests(Base):
    def requests(self, responses):
        return len(F.produce(copy.deepcopy(responses))[1])

    def test_denial_is_final(self):
        for status, code in ((403, "AccessDenied"), (403, "SomethingNew"), (403, "SlowDown"), (403, None),
                             (400, "ExpiredToken"), (400, "InvalidToken"), (400, "TokenRefreshRequired"),
                             (500, "ExpiredToken"), (403, "SignatureDoesNotMatch"), (403, "AllAccessDisabled")):
            responses = {F.key(): [F.error(status, code), F.ok(page([bucket()]))]}
            self.assert_failed(copy.deepcopy(responses), "permission_denied")
            self.assertEqual(self.requests(responses), 1)

    def test_throttling_and_outages_are_retried_within_the_budget(self):
        for answer, reason in ((F.error(503, "SlowDown"), "throttled"), (F.error(400, "Throttling"), "throttled"),
                               (F.error(429, "Other"), "throttled"),
                               (F.error(400, "RequestLimitExceeded"), "throttled"),
                               (F.error(500, "InternalError"), "api_unavailable"),
                               (F.error(503, "ServiceUnavailable"), "api_unavailable"),
                               (F.error(500, "AccessDenied"), "api_unavailable"),
                               ({"fail": "connection"}, "api_unavailable"), ({"fail": "timeout"}, "timeout")):
            for failures in range(1, 4):
                responses = {F.key(): [answer] * failures + [F.ok(page([bucket()]))]}
                self.assert_listing(copy.deepcopy(responses), ["ca-synthetic-a"])
            responses = {F.key(): [answer] * 4 + [F.ok(page([bucket()]))]}
            self.assert_failed(copy.deepcopy(responses), reason)
            self.assertEqual(self.requests(responses), 4)

    def test_the_wait_asked_for_is_reported_and_kept(self):
        slow = F.error(503, "SlowDown", **{"Retry-After": "7"})
        doc = self.assert_listing({F.key(): [slow, F.ok(page([bucket()]))]}, ["ca-synthetic-a"])
        self.assertEqual(doc["diagnostics"]["retry_after_ms"], 7000)
        plain, hinted = F.error(503, "SlowDown"), F.error(503, "SlowDown", **{"Retry-After": "1"})
        for answers, waits, reported in (([slow], [7000], 7000), ([plain] * 3, [200, 400, 800], 0),
                                         ([F.error(500, "InternalError")] * 3, [200, 400, 800], 0),
                                         ([slow, hinted], [7000, 1000], 7000), ([hinted, slow], [1000, 7000], 7000)):
            clock, slept = F.T.FakeClock(), []
            tr = F.transport({F.key(): answers + [F.ok(page([bucket()]))]}, clock)
            doc = A.acquire(F.job().to_document(), tr, clock, lambda ms: (slept.append(ms), clock.sleep(ms)))
            self.assertEqual((slept, doc["diagnostics"]["retry_after_ms"]), (waits, reported))

    def test_redirects_and_other_client_errors_are_final_and_never_followed(self):
        for status, code in ((301, "PermanentRedirect"), (307, "TemporaryRedirect"), (302, None), (304, None),
                             (400, "InvalidArgument"), (400, "AuthorizationHeaderMalformed"), (404, "NoSuchBucket"),
                             (400, "InvalidRegion"), (409, "OperationAborted"), (200, "InternalError"), (204, None),
                             (301, "SlowDown"), (307, "SlowDown"), (301, "AccessDenied"), (307, "ExpiredToken"),
                             (302, "InternalError"), (400, "AccessDenied"), (400, "UnauthorizedOperation")):
            answer = F.error(status, code, Location="https://PLANTED.example.invalid/")
            responses = {F.key(): [answer, F.ok(page([bucket()]))]}
            self.assert_failed(copy.deepcopy(responses), "adapter_error")
            self.assertEqual(self.requests(responses), 1)


class RequestTests(Base):
    def test_every_request_has_the_region_filter_the_page_size_and_the_regional_endpoint(self):
        for region in (REGION, ELSEWHERE):
            groups = [[bucket("aaa", region)], [bucket("bbb", region)], [bucket("ccc", region)]]
            doc, requests = F.produce(pages(*groups, region=region), F.job(b=F.binding(region=region)).to_document())
            self.assertEqual(doc["status"], "complete")
            subject = f"s3:ListBuckets?bucket-region={region}&max-buckets=1000&endpoint-region={region}"
            self.assertEqual(requests, [subject, subject + "#PLANTED-token-1", subject + "#PLANTED-token-2"])

    def test_no_other_operation_and_no_prefix_is_ever_sent(self):
        for responses in (pages([bucket(region=ELSEWHERE), bucket(BucketArn="x")], [bucket()]), {},
                          {F.key(): [F.error(301, "PermanentRedirect")]}, {F.key(): [F.error(403, "AccessDenied")]}):
            for request in F.produce(responses, F.job(ALL).to_document())[1]:
                self.assertTrue(request.startswith("s3:ListBuckets?bucket-region="), request)
                self.assertNotIn("prefix", request.lower())


class LimitTests(Base):
    def test_the_resource_limit(self):
        for count in (4999, 5000, 5001):
            accepted, _doc = run(pages(*F.split(F.many(count))))
            self.assertEqual(len(accepted.resources), min(count, 5000))
            self.assertEqual((accepted.status, gaps(accepted)),
                             ("complete", set()) if count <= 5000 else ("partial", {"limit_reached"}))

    def test_a_jobs_own_lower_limit_cuts_deterministically(self):
        limits = {"max_resources": 2, "max_output_bytes": 1048576, "max_runtime_ms": 120000}
        items = [bucket(n) for n in ("ccc", "aaa", "bbb")]
        for order in itertools.permutations(items):
            self.assert_listing(pages(list(order)), ["aaa", "bbb"], ["limit_reached"], F.job(limits=limits))
        self.assert_listing(pages(items[:2]), ["aaa", "ccc"], j=F.job(limits=limits))

    def test_the_output_limit_fails_instead_of_cutting_silently(self):
        size = len(A.encode(F.produce(pages(F.many(10)))[0]))
        for limit, good in ((size, True), (size - 1, False)):
            j = F.job(limits={"max_resources": 5000, "max_output_bytes": limit, "max_runtime_ms": 120000})
            if good:
                self.assert_listing(pages(F.many(10)), [b["Name"] for b in F.many(10)], j=j)
            else:
                self.assert_failed(pages(F.many(10)), "limit_reached", j)

    def test_the_largest_result_fits_the_approved_limit(self):
        items = [bucket(f"{i:04d}" + "x" * 59) for i in range(5000)]
        accepted, doc = run(pages(*F.split(items)))
        self.assertEqual((accepted.status, len(accepted.resources)), ("complete", 5000))
        self.assertLess(len(A.encode(doc)), 1048576)

    def test_the_runtime_limit(self):
        limits = {"max_resources": 5000, "max_output_bytes": 1048576, "max_runtime_ms": 2003}
        self.assert_listing(pages([bucket()], [bucket("bbb")], [bucket("ccc")]), ["bbb", "ca-synthetic-a", "ccc"],
                            j=F.job(limits=limits))
        groups = [[bucket(f"ca-{i}")] for i in range(4)]
        self.assert_failed(pages(*groups), "timeout", F.job(limits=limits))
        slow = {F.key(): [F.error(503, "SlowDown"), F.ok(page([bucket()]))]}
        self.assert_failed(slow, "throttled", F.job(limits=limits))  # no time left for the wait


# --------------------------------------------------------------------------------------------- host

class HostRefusalTests(Base):
    """What the host refuses whatever the adapter prints."""

    def native(self, **change):
        def forge(doc):
            F._put(doc["resources"][0]["native"], change)
        return forge

    def test_forged_natives(self):
        for change in ({"BucketRegion": ELSEWHERE}, {"BucketRegion": None}, {"BucketRegion": MISSING},
                       {"BucketRegion": [REGION]}, {"Name": MISSING}, {"Name": None}, {"Name": 7}, {"Name": ["x"]},
                       {"Name": f"foo-{OTHER}-{REGION}-an"}, {"CreationDate": F.CREATED}, {"Owner": {"ID": "x"}},
                       {"BucketArn": "x"}, {"Region": REGION}, {"Account": OTHER}, {"generation": "a1.x"}):
            with self.subTest(change=change):
                self.assert_host_refuses(self.native(**change))

    def test_forged_resources(self):
        def item(**change):
            return lambda doc: F._put(doc["resources"][0], change)

        for forge in (item(operation="aws.ec2_describe_instances"), item(operation="aws.s3_head_bucket"),
                      item(type=S.INSTANCE), item(generation="a1.x"), item(identity={"car": "x"}), item(native=[]),
                      item(native=None), item(native="x"), lambda d: d["resources"].append(d["resources"][0]),
                      lambda d: d["resources"].append(None)):
            self.assert_host_refuses(lambda doc, f=forge: f(doc) and None)

    def test_forged_scope_and_association(self):
        for name, value in (("tenant_id", F.OTHER_TENANT), ("binding_id", "00000000-0000-4000-8000-0000000000c9"),
                            ("job_id", F.OTHER_JOB), ("adapter_id", "aws-ec2"), ("adapter_version", "0.1.1"),
                            ("manifest_digest", AP.APPROVED_REGISTRY_DIGEST),
                            ("contract_version", "ca-adapter-protocol/0.4"), ("acquisition_id", "x"),
                            ("registry_digest", AP.APPROVED_REGISTRY_DIGEST), ("scope", [OTHER, REGION])):
            self.assert_host_refuses(lambda doc, n=name, v=value: doc.update({n: v}))

    def test_no_edge_event_or_change_is_ever_accepted(self):
        uid = "ca-synthetic-a"
        edges = [{"name": n, "source": {"type": s, "uid": uid},
                  "target": {"type": t, "uid": uid, "name": None, "namespace": None}, "basis": "observed",
                  "evidence": "name"} for n in ("attached_to", "in_network") for s in (BUCKET, S.INSTANCE)
                 for t in (BUCKET, S.INSTANCE)]
        for edge in edges:
            for caps in (("inventory",), ALL):
                self.assert_host_refuses(lambda doc, e=edge: doc["relationships"].append(e), j=F.job(caps))
        native = {"Name": uid, "BucketRegion": REGION}
        for change in ("added", "deleted", "modified"):
            self.assert_host_refuses(lambda doc, c=change: doc["changes"].append(
                dict(X.change(BUCKET, native, LIST), change=c)))
        self.assert_host_refuses(lambda doc: doc["events"].append(dict(X.event(), operation=LIST)))
        self.assert_host_refuses(lambda doc: doc["principals"].append({}))

    def test_forged_completeness(self):
        """A completeness claim that the status, the coverage or the gaps of the document contradict is refused. The
        counters in its diagnostics are not evidence and are not compared."""
        withheld = pages([bucket(), bucket("bbb", ELSEWHERE)])

        def claim(**change):
            return lambda doc: doc["coverage"][0].update(change)

        # partial evidence called complete while the gap is still there
        self.assert_host_refuses(claim(outcome="complete"), responses=withheld)
        self.assert_host_refuses(lambda d: (d.update(status="complete"), d["coverage"][0].update(outcome="complete"))
                                 and None, responses=withheld)
        self.assert_host_refuses(lambda d: d.update(status="complete"), responses=withheld)
        # a gap that is dropped, with the outcome left
        self.assert_host_refuses(lambda d: d.update(gaps=[]), responses=withheld)
        # a failed listing turned into an empty complete one
        self.assert_host_refuses(lambda d: d.update(status="complete"), responses={})
        self.assert_host_refuses(lambda d: d.update(status="complete", coverage=[
            {"type": BUCKET, "sub_scope": None, "capability": "inventory", "outcome": "complete",
             "basis": "full_scan"}]), responses={})
        # evidence or coverage beside a failure
        self.assert_host_refuses(lambda d: d.update(status="failed", gaps=[
            {"type": BUCKET, "sub_scope": None, "capability": "inventory", "reason": "timeout"}]))
        # a missing, repeated or invented unit
        self.assert_host_refuses(lambda d: d.update(coverage=[]))
        self.assert_host_refuses(lambda d: d.update(coverage=d["coverage"] * 2))
        self.assert_host_refuses(claim(capability="health"))
        self.assert_host_refuses(claim(sub_scope=REGION))
        for outcome, basis in (("complete", "none"), ("complete", "query_window"), ("complete", "event_continuity"),
                               ("unsupported", "none"), ("unknown", "none"), ("partial", "full_scan"),
                               ("sampled", "sampled")):
            self.assert_host_refuses(claim(outcome=outcome, basis=basis))
            if (outcome, basis) != ("partial", "full_scan"):  # also as an honest-looking partial result with a gap
                self.assert_host_refuses(lambda d, o=outcome, b=basis: (
                    d.update(status="partial"), d["coverage"][0].update(outcome=o, basis=b)) and None,
                    responses=withheld)
        # an estimate without any gap, which the protocol alone would admit
        self.assert_host_refuses(lambda d: (d.update(status="partial"), d["coverage"][0].update(
            outcome="sampled", basis="sampled")) and None)

    def test_health_and_relationships_admit_only_unsupported(self):
        for capability, outcome, basis in itertools.product(
                ("health", "relationships"), ("complete", "partial", "unknown"), ("full_scan", "none")):
            def forge(doc, c=capability, o=outcome, b=basis):
                for item in doc["coverage"]:
                    if item["capability"] == c:
                        item.update(outcome=o, basis=b)
                doc["gaps"] = [] if o == "complete" else [{"type": BUCKET, "sub_scope": None, "capability": c,
                                                          "reason": "timeout"}]
            self.assert_host_refuses(forge, j=F.job(ALL))

    def test_what_the_host_cannot_detect_is_recorded(self):
        """Open limitation: a well-formed bucket that the adapter invents or leaves out, with a matching claim."""
        world = F.World(pages([bucket("aaa"), bucket("bbb")]))

        def forged(doc):
            doc["resources"] = [dict(doc["resources"][0], native={"Name": "invented", "BucketRegion": REGION})]
            return A.encode(doc)

        world.forge = forged
        accepted = world.accepted()
        self.assertEqual((names(accepted.result), accepted.result.status), (["invented"], "complete"))
        self.assertFalse(accepted.result.coverage_verified)
        self.assertEqual(accepted.receipt.acquisition_authenticity, L.AUTHENTICITY)

    def test_an_unbound_profile_admits_nothing(self):
        native = {"Name": "ca-synthetic-a", "BucketRegion": REGION}
        self.assertFalse(AP.PROFILE.conforms(BUCKET, native))
        self.assertEqual((AP.PROFILE.bound_scope(), AP.PROFILE.bound_partition()), (None, None))
        bound = AP.PROFILE.for_binding(F.binding())
        self.assertTrue(bound.conforms(BUCKET, native))
        for args in ((S.INSTANCE, native), (BUCKET, dict(native, CreationDate="x")), (BUCKET, {"Name": "abc"}),
                     (BUCKET, None)):
            self.assertFalse(bound.conforms(*args))
        self.assertTrue(bound.admits_resource(BUCKET, LIST, native))
        for args in ((S.INSTANCE, LIST, native), (BUCKET, "aws.s3_head_bucket", native),
                     (BUCKET, LIST, {"Name": "ca-synthetic-a"}), (BUCKET, LIST, dict(native, CreationDate="x")),
                     (BUCKET, LIST, None)):
            self.assertFalse(bound.admits_resource(*args))
        self.assertFalse(bound.admits_change(BUCKET, LIST, native))
        self.assertFalse(bound.admits_event("x", LIST, "s3", "CreateBucket", "accepted"))
        self.assertFalse(bound.car_target_native(BUCKET, "ca-synthetic-a"))
        self.assertFalse(bound.health_observed(BUCKET, native))
        self.assertEqual(bound.derive([(BUCKET, native)]), [])


# --------------------------------------------------------------------------------------------- association

class AttemptTests(Base):
    """The attempt boundaries of the 0.5 ledger, with S3 output."""

    def test_output_of_one_attempt_is_not_accepted_for_another(self):
        world = F.World()
        world.responses = pages([bucket("aaa")])
        first, output_1 = world.attempt()
        world.responses = pages([bucket("bbb")])
        second, output_2 = world.attempt()
        self.assertIsNotNone(refusal(world.ledger.accept, first, output_2))
        self.assertIsNotNone(refusal(world.ledger.accept, second, output_1))

    def test_equal_listings_of_two_attempts_stay_two_acquisitions(self):
        world = F.World(pages([bucket()]))
        first, output_1 = world.attempt()
        second, output_2 = world.attempt()
        self.assertEqual(output_1, output_2)  # the adapter does not know its attempt
        a = world.ledger.accept(first, output_1).result.resources[0]
        b = world.ledger.accept(second, output_2).result.resources[0]
        self.assertEqual(a.identity.car, b.identity.car)
        self.assertNotEqual(a.identity.generation, b.identity.generation)
        self.assertNotEqual(a.observation_id, b.observation_id)

    def test_a_replay_gives_the_same_generation_and_never_a_second_run(self):
        world = F.World(pages([bucket()]))
        acquisition, output = world.attempt()
        a = world.ledger.accept(acquisition, output).result
        b = world.ledger.accept(acquisition, output).result
        self.assertEqual(a, b)
        self.assertIsNotNone(refusal(world.ledger.run, acquisition))
        self.assertEqual(len(world.requests), 1)

    def test_changed_bytes_and_foreign_ledgers_are_refused(self):
        world = F.World(pages([bucket()]))
        acquisition, output = world.attempt()
        other = F.World(pages([bucket()]), prefix="PLANTED-other")
        self.assertIsNotNone(refusal(other.ledger.accept, acquisition, output))
        self.assertIsNotNone(refusal(world.ledger.accept, acquisition, output + b" "))

    def assert_association_broken(self, world):
        acquisition, output = world.attempt()
        self.assertEqual(refusal(world.ledger.accept, acquisition, output).code, E.RESULT_JOB_MISMATCH)
        receipt = world.ledger.receipt(acquisition)
        self.assertEqual((receipt.state, receipt.rejection), ("rejected", L.ASSOCIATION_BROKEN))

    def assert_never_started(self, world, acquisition, started=0):
        self.assertIsNone(world.ledger.run(acquisition).output)
        self.assertEqual(world.ledger.receipt(acquisition).state, "failed")
        self.assertEqual((len(world.requests), len(world.executor.requests)), (started, started))

    def test_wrong_credentials_of_the_right_account_are_refused(self):
        """The issuer released, or the executor used, another reference than the one of this attempt."""
        world = F.World(pages([bucket()]))
        world.issuer.alter_release = lambda found: [dataclasses.replace(r, reference="PLANTED-wrong") for r in found]
        self.assert_association_broken(world)
        world = F.World(pages([bucket()]))
        world.executor.alter = lambda done: dataclasses.replace(done, used_reference="PLANTED-wrong")
        self.assert_association_broken(world)

    def test_credentials_released_for_another_tenant_job_or_attempt_are_refused(self):
        for change in ({"tenant_id": F.OTHER_TENANT}, {"job_digest": F.MANIFEST.digest},
                       {"acquisition_id": "00000000-0000-4000-8000-0000000000ff"}):
            world = F.World(pages([bucket()]))
            world.issuer.alter_release = lambda found, c=change: [dataclasses.replace(r, **c) for r in found]
            self.assert_association_broken(world)

    def test_credentials_issued_for_another_tenant_or_job_never_start_the_adapter(self):
        for change in ({"tenant_id": F.OTHER_TENANT}, {"job_digest": F.MANIFEST.digest},
                       {"acquisition_id": "00000000-0000-4000-8000-0000000000ff"}):
            world = F.World(pages([bucket()]))
            world.issuer.alter_issue = lambda answer, c=change: dataclasses.replace(answer, **c)
            self.assert_never_started(world, world.open())

    def test_one_reference_never_serves_two_tenants(self):
        world = F.World(pages([bucket()]))
        world.issuer.fixed = "PLANTED-shared"
        self.assertEqual(world.accepted().result.status, "complete")
        b = F.binding(tenant=F.OTHER_TENANT)
        self.assert_never_started(world, world.open(F.job(b=b, job_id=F.OTHER_JOB), b), started=1)

    def test_a_grant_or_binding_of_another_tenant_is_refused(self):
        world, b = F.World(pages([bucket()])), F.binding()
        other = F.binding(tenant=F.OTHER_TENANT)
        document = F.job(b=b).to_document()
        for binding, grant in ((other, F.grant(other)), (b, F.grant(other)), (other, F.grant(b)),
                               (F.binding(region=ELSEWHERE), F.grant(b)), (F.binding(account=OTHER), F.grant(b))):
            self.assertIsNotNone(refusal(world.ledger.open_invocation, document, binding, grant))
        self.assertEqual(world.requests, [])

    def test_the_adapter_learns_nothing_about_its_attempt(self):
        world = F.World(pages([bucket()]))
        accepted = world.accepted()
        given = b"".join(world.executor.adapter_inputs)
        for secret in (accepted.receipt.acquisition_id, accepted.receipt.credential_reference, "PLANTED"):
            self.assertNotIn(secret.encode(), given)


# --------------------------------------------------------------------------------------------- privacy

class PrivacyTests(Base):
    WITHHELD = [bucket("planted-withheld-an"), bucket("PLANTED_old"), bucket("planted-else", ELSEWHERE),
                bucket("planted-twin"), bucket("planted-twin", n=1), bucket("planted-dir", BucketArn="arn:PLANTED"),
                bucket(f"planted-{OTHER}-{REGION}-an"), "PLANTED", bucket(Name=["PLANTED"])]

    def scenarios(self):
        yield pages(self.WITHHELD, [bucket(GOOD)], self.WITHHELD)
        yield pages([bucket("planted-lost")], [None] * 1001)
        yield bodies(page([bucket("planted-lost")], "PLANTED-t"), page([bucket()], Owner={"ID": "PLANTED-two"}))
        yield {F.key(): [F.error(400, "PLANTED-code", message="PLANTED-message")]}
        yield {F.key(): [{"status": 200, "raw": '{"Buckets":"PLANTED'}]}
        yield {F.key(): [F.error(301, "PLANTED", Location="https://PLANTED.example.invalid")]}

    def test_no_canary_reaches_bytes_results_refusals_or_logs(self):
        records = []
        handler = logging.Handler()
        handler.emit = lambda record: records.append(record)
        root = logging.getLogger()
        level = root.level
        root.addHandler(handler)
        root.setLevel(1)
        try:
            for responses in self.scenarios():
                world = F.World(responses)
                acquisition, output = world.attempt(F.job(ALL))
                accepted = world.ledger.accept(acquisition, output)
                shown = output.decode("utf-8") + repr(accepted.result) + repr(accepted.receipt) + repr(accepted)
                self.assertNotIn("planted", shown.lower())
                self.assertNotIn(ACCOUNT, output.decode("utf-8"))  # the session value is not in the result either
        finally:
            root.removeHandler(handler)
            root.setLevel(level)
        self.assertEqual(records, [])

    def test_host_refusals_never_quote_a_name(self):
        def forge(name):
            return lambda doc: doc["resources"][0]["native"].update(Name=name)

        for name in ("planted-name-an", "PLANTED name", f"planted-{OTHER}-{REGION}-an"):
            exc = self.assert_host_refuses(forge(name))
            shown = "".join(traceback.format_exception(exc)).lower()
            self.assertNotIn(name.lower(), shown)
            self.assertNotIn(OTHER, shown)

    def test_a_refused_job_shows_no_values(self):
        doc = dict(F.job().to_document(), scope=["PLANTED", "PLANTED"], adapter_id="PLANTED")
        for bad in (doc, dict(doc, adapter_id="aws-s3")):
            with self.assertRaises(ValueError) as cm:
                A.Context(bad)
            self.assertNotIn("PLANTED", str(cm.exception))

    def test_reasons_are_counted_by_fixed_codes(self):
        admitted, reasons = S3.admit(self.WITHHELD, scope())
        self.assertEqual(admitted, {})
        self.assertLessEqual(set(reasons), set(S3.REASONS))
        self.assertNotIn("planted", repr(reasons).lower())


# --------------------------------------------------------------------------------------------- activation

class ActivationTests(unittest.TestCase):
    def users(self, needle):
        return {p.relative_to(REPO / "src/cloud_autopsy").as_posix() for p in (REPO / "src").rglob("*.py")
                if needle in p.read_text(encoding="utf-8")}

    def test_s3_is_not_reachable_from_the_worker_scheduler_agent_broker_or_runtime(self):
        base, profile = "worker/adapters/aws_adapter/", "app/aws_profile_s3.py"
        self.assertEqual(self.users("adapter_s3"), set())
        self.assertEqual(self.users("aws_profile_s3"), set())
        self.assertEqual(self.users("specs_s3"), {base + "adapter_s3.py", profile})
        self.assertEqual(self.users("aws.s3_list_buckets"), {base + "specs_s3.py"})
        self.assertEqual(self.users("ListAllMyBuckets"), {base + "specs_s3.py"})
        self.assertEqual(self.users("aws-s3"), {base + "adapter_s3.py", profile})


if __name__ == "__main__":
    unittest.main()
