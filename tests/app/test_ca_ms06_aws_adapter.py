"""CA-MS-06 Tier 1 synthetic stage: the AWS EC2 adapter, its trusted profile and the broker contract.

Synthetic fixtures and deterministic doubles only: no AWS account, SDK, endpoint or credential is used, and
nothing here is a real IAM authorization test (that needs a separately authorized sandbox account, V3).
Permission tests below show that the adapter, manifest, registry, profile and broker *represent* only the
approved reads; they do not show what AWS would allow.
"""

import copy
import json
import os
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for extra in (REPO / "src", REPO / "tools"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import aws_fixtures as AF  # noqa: E402
from cloud_autopsy.app import aws_profile as AP  # noqa: E402
from cloud_autopsy.app import credential_broker as CB  # noqa: E402
from cloud_autopsy.app import k8s_profile as KP  # noqa: E402
from cloud_autopsy.contracts import canonical  # noqa: E402
from cloud_autopsy.core import errors as E  # noqa: E402
from cloud_autopsy.core import identity as I  # noqa: E402
from cloud_autopsy.core import protocol_v2 as P2  # noqa: E402
from cloud_autopsy.core import registry as R  # noqa: E402
from cloud_autopsy.worker import isolation as ISO  # noqa: E402
from cloud_autopsy.worker import runtime as RT  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import adapter as A  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import relationships as RL  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import specs as S  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import transport as T  # noqa: E402

TENANT = "11111111-1111-4111-8111-111111111111"
OTHER_TENANT = "99999999-9999-4999-8999-999999999999"
BINDING_ID = "22222222-2222-4222-8222-222222222222"
JOB_ID = "33333333-3333-4333-8333-333333333333"
ACCOUNT, OTHER_ACCOUNT, REGION = AF.ACCOUNT, AF.OTHER, AF.REGION
REGISTRY = AP.load_registry()
MANIFEST = AP.load_manifest(REGISTRY)
ALL = tuple(sorted(S.SPECS))
ISO_REPORT = ISO.check()
MARKER = b"PLANTED"


def binding(tenant=TENANT, binding_id=BINDING_ID, account=ACCOUNT, region=REGION):
    return I.Binding(tenant, binding_id, "aws", "aws", (account, region), frozenset())


def grant(b=None, types=ALL):
    b = b or binding()
    return P2.ClusterGrant(b.tenant_id, b.binding_id, frozenset(types))


def ops_for(types, mode="scan", health=True):
    ops = set()
    for t in types:
        ops.add(S.SPECS[t].list_operation)
        if t == S.INSTANCE:
            if health:
                ops.add(S.STATUS_OPERATION)
            if mode == "watch":
                ops.add(S.EVENT_SOURCE)
    return sorted(ops)


def job(types=ALL, mode="scan", window=0, b=None, limits=None, health=True, job_id=JOB_ID):
    b = b or binding()
    return P2.authorize_job(MANIFEST, REGISTRY, b, job_id, types, ops_for(types, mode, health), (), limits=limits,
                            acquisition_scope="cluster", mode=mode, watch_window_ms=window, grant=grant(b, types))


def run(fixture, j, b=None):
    """Adapter in-process, then the platform's validation. Returns (accepted, raw bytes, transport, clock)."""
    clock = T.FakeClock()
    tr = T.FixtureTransport(fixture if isinstance(fixture, dict) else AF.SCENARIOS[fixture](), clock)
    raw = A.encode(A.acquire(j.document, tr, clock, clock.sleep))
    b = b or binding()
    return P2.decode_result(raw, j, REGISTRY, b, AP.PROFILE.for_binding(b)), raw, tr, clock


def gaps(accepted):
    return sorted((t, r) for t, _s, r in accepted.gaps)


def code(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except E.PlatformError as exc:
        return exc.code
    return None


def doc_of(fixture, j):
    clock = T.FakeClock()
    return A.acquire(j.document, T.FixtureTransport(AF.SCENARIOS[fixture](), clock), clock, clock.sleep)


def validate(doc, j, b=None, profile=None):
    b = b or binding()
    return P2.validate_result(json.loads(json.dumps(doc)), j, REGISTRY, b, profile or AP.PROFILE.for_binding(b))


class ContractTests(unittest.TestCase):
    def test_registry_and_manifest_are_pinned_and_use_existing_contract_versions(self):
        self.assertEqual(REGISTRY.digest, AP.APPROVED_REGISTRY_DIGEST)
        self.assertEqual(MANIFEST.digest, AP.APPROVED_MANIFEST_DIGEST)
        self.assertEqual(json.loads((REPO / "src/cloud_autopsy/core/vectors/ca-resource-registry-0.2-aws-ec2.json")
                                    .read_text(encoding="utf-8"))["contract_version"], R.REGISTRY_VERSION_V2)
        self.assertEqual(MANIFEST.document["contract_version"], P2.PROTOCOL_VERSION)
        self.assertEqual(MANIFEST.document["dependencies"], ["python-stdlib"])
        self.assertEqual(sorted(REGISTRY.types), sorted(S.SPECS))

    def test_only_approved_read_operations_are_represented(self):
        self.assertEqual(set(MANIFEST.operations), set(S.READ_OPERATIONS))
        for op, (service, action) in S.READ_OPERATIONS.items():
            self.assertIn(service, ("ec2", "cloudtrail"))
            self.assertTrue(action.startswith(("Describe", "Lookup")), action)
            self.assertEqual(MANIFEST.operation_permissions[op], (f"{service}:{action}",)
                             if isinstance(MANIFEST.operation_permissions[op], tuple) else [f"{service}:{action}"])
        perms = set(MANIFEST.document["required_permissions"])
        self.assertFalse(perms & S.FORBIDDEN_ACTIONS)
        for t in REGISTRY.types:
            for op in REGISTRY.entry(t).operations:
                self.assertIn(op, S.READ_OPERATIONS)

    def test_write_and_secret_returning_operations_are_refused_by_the_manifest_decoder(self):
        for op in ("aws.ec2_terminate_instances", "aws.ec2_get_password_data", "aws.secretsmanager_get_secret_value",
                   "aws.ec2_describe_instance_attribute"):
            doc = copy.deepcopy(MANIFEST.document)
            doc["operations"] = sorted(doc["operations"] + [op])
            doc["operation_permissions"][op] = ["ec2:TerminateInstances"]
            doc["required_permissions"] = sorted(set(doc["required_permissions"]) | {"ec2:TerminateInstances"})
            with self.subTest(op=op):
                self.assertEqual(code(P2.decode_manifest, doc, REGISTRY), E.MANIFEST_INVALID)

    def test_a_changed_registry_or_manifest_is_not_approved(self):
        doc = json.loads(Path(AP.REGISTRY_FILE).read_text(encoding="utf-8"))
        doc["types"][0]["acquisition"].append("aws.ec2_terminate_instances")
        changed = R.load(canonical.canonical_bytes(doc))
        self.assertNotEqual(changed.digest, AP.APPROVED_REGISTRY_DIGEST)
        self.assertEqual(code(P2.decode_manifest, MANIFEST.document, changed), E.REGISTRY_BINDING_MISMATCH)

    def test_permission_template_lists_exactly_the_manifest_reads(self):
        policy = AP.permission_template(MANIFEST)
        [statement] = policy["Statement"]
        self.assertEqual(statement["Effect"], "Allow")
        self.assertEqual(statement["Action"], sorted(MANIFEST.document["required_permissions"]))
        self.assertNotIn("*", "".join(statement["Action"]))
        self.assertFalse(set(statement["Action"]) & S.FORBIDDEN_ACTIONS)
        self.assertIn("aws:RequestedRegion", statement["Condition"]["StringEquals"])
        checked_in = json.loads((REPO / "docs/platform/ca-ms-06/aws-ec2-read-policy-template.json")
                                .read_text(encoding="utf-8"))
        self.assertEqual(checked_in, policy)

    def test_the_adapter_never_calls_an_operation_outside_the_job(self):
        clock = T.FakeClock()
        tr = T.FixtureTransport(AF.inventory(), clock)
        caller = A.Caller({"operations": ["aws.ec2_describe_vpcs", "aws.ec2_terminate_instances"]}, tr, clock,
                          clock.sleep, 10_000)
        self.assertEqual(caller.allowed, {"aws.ec2_describe_vpcs"})
        for op in ("aws.ec2_terminate_instances", "aws.ec2_describe_instances"):
            with self.assertRaises(A.RequestRefused):
                caller._request(op, None, A.Stream(S.INSTANCE))
        self.assertEqual(tr.requests, [])

    def test_scan_jobs_never_look_up_cloudtrail_and_jobs_without_health_skip_status(self):
        _acc, _raw, tr, _c = run("watch_changes", job(health=False))
        self.assertNotIn("cloudtrail:LookupEvents", tr.requests)
        self.assertNotIn("ec2:DescribeInstanceStatus", tr.requests)

    def test_watch_job_needs_the_event_source_and_scope_is_a_trusted_grant(self):
        b = binding()
        self.assertEqual(code(P2.authorize_job, MANIFEST, REGISTRY, b, JOB_ID, [S.VPC], ["aws.ec2_describe_vpcs"], (),
                              acquisition_scope="cluster", mode="watch", watch_window_ms=1000, grant=grant()),
                         E.JOB_NOT_AUTHORIZED)
        self.assertEqual(code(P2.authorize_job, MANIFEST, REGISTRY, b, JOB_ID, [S.VPC], ["aws.ec2_describe_vpcs"], (),
                              acquisition_scope="cluster"), E.CLUSTER_SCOPE_NOT_GRANTED)
        self.assertEqual(code(P2.authorize_job, MANIFEST, REGISTRY, b, JOB_ID, [S.VPC], ["aws.ec2_describe_vpcs"], (),
                              acquisition_scope="namespaced"), E.JOB_NOT_AUTHORIZED)


class InventoryTests(unittest.TestCase):
    def test_complete_inventory_with_pagination_identity_and_relationships(self):
        acc, raw, tr, _c = run("inventory", job())
        self.assertEqual(acc.status, "complete")
        self.assertEqual(acc.gaps, ())
        self.assertEqual(sorted(t for t, _s, b in acc.coverage if b == "full_scan"), sorted(ALL))
        self.assertEqual(len(acc.resources), 8)
        self.assertIn("ec2:DescribeInstances#page-2", tr.requests)
        cars = sorted(r.identity.car for r in acc.resources)
        self.assertIn(f"car:aws:aws:{ACCOUNT}/{REGION}:aws.ec2.instance:{AF.I1}", cars)
        self.assertTrue(all(c.startswith(f"car:aws:aws:{ACCOUNT}/{REGION}:aws.ec2.") for c in cars))
        names = sorted((e.name, e.source.car.rsplit(":", 1)[1], e.target.car.rsplit(":", 1)[1])
                       for e in acc.relationships)
        self.assertIn(("in_subnet", AF.I2, AF.SUBNETS[1]), names)
        self.assertIn(("uses_security_group", AF.I2, AF.GROUPS[1]), names)
        self.assertIn(("in_vpc", AF.SUBNETS[0], AF.VPC), names)
        self.assertEqual(len(names), 14)
        self.assertTrue(all(e.basis == "declared" for e in acc.relationships))
        self.assertNotIn(MARKER, raw)

    def test_health_signals_and_unknown_is_never_healthy(self):
        acc, _raw, _tr, _c = run("inventory", job())
        health = {r.identity.car.rsplit(":", 1)[1]: (r.attributes.get("instance_status"),
                                                     r.attributes.get("system_status"))
                  for r in acc.resources if r.type_key == S.INSTANCE}
        self.assertEqual(health, {AF.I1: ("ok", "ok"), AF.I2: ("impaired", "ok"), AF.I3: ("unknown", "unknown")})

    def test_health_denied_keeps_inventory_but_withholds_coverage(self):
        acc, _raw, _tr, _c = run("health_denied", job())
        self.assertEqual(acc.status, "partial")
        self.assertEqual(gaps(acc), [(S.INSTANCE, "permission_denied")])
        self.assertNotIn(S.INSTANCE, {t for t, _s, _b in acc.coverage})
        self.assertTrue(all(r.attributes["instance_status"] == "unknown" for r in acc.resources
                            if r.type_key == S.INSTANCE))

    def test_invalid_status_evidence_is_unknown_and_a_gap(self):
        fx = AF.inventory()
        statuses = fx["responses"]["ec2:DescribeInstanceStatus"][0]["body"]["InstanceStatuses"]
        statuses[0]["InstanceStatus"]["Status"] = ["ok"]
        statuses.append(dict(statuses[1], InstanceStatus={"Status": "ok"}))  # conflicts with "impaired"
        acc, _raw, _tr, _c = run(fx, job())
        self.assertEqual(gaps(acc), [(S.INSTANCE, "invalid_response")])
        health = {r.identity.car.rsplit(":", 1)[1]: r.attributes["instance_status"] for r in acc.resources
                  if r.type_key == S.INSTANCE}
        self.assertEqual(health, {AF.I1: "unknown", AF.I2: "unknown", AF.I3: "unknown"})

    def test_partial_permission_and_unsupported_types(self):
        acc, _raw, _tr, _c = run("partial_permission", job())
        self.assertEqual(acc.status, "partial")
        self.assertEqual(gaps(acc), [(S.INSTANCE, "permission_denied")])
        self.assertEqual(len(acc.resources), 5)
        acc, _raw, _tr, _c = run("permission_denied", job([S.INSTANCE]))
        self.assertEqual((acc.status, gaps(acc)), ("failed", [(S.INSTANCE, "permission_denied")]))

    def test_no_deletion_is_ever_inferred_from_an_incomplete_scan(self):
        for name in ("partial_permission", "throttled", "token_repeated", "invalid_items"):
            types = [S.VPC] if name in ("throttled", "token_repeated") else \
                [S.INSTANCE] if name == "invalid_items" else ALL
            acc, _raw, _tr, _c = run(name, job(types))
            with self.subTest(name=name):
                self.assertEqual(acc.changes, ())
                self.assertNotEqual(acc.status, "complete")


class MalformedInputTests(unittest.TestCase):
    """CA-MS-05/G13 lessons: malformed, unhashable or out-of-scope identities never crash or count."""

    def test_unhashable_and_malformed_identifiers_are_refused_without_a_crash(self):
        for value in (["i-0d0000000000000009"], {"id": "x"}, 7, True, None, "i-XYZ", "", "i-0D00000000000001"):
            item = AF.instance(AF.I1)
            item["InstanceId"] = value
            with self.subTest(value=value):
                with self.assertRaises(S.ItemInvalid) as cm:
                    S.project_instance(item, ACCOUNT, REGION, ACCOUNT)
                self.assertEqual(cm.exception.code, "id_invalid")
        for project, field in ((S.project_vpc, "VpcId"), (S.project_subnet, "SubnetId"),
                               (S.project_security_group, "GroupId")):
            for value in (["x"], {"x": 1}, 3, False, None):
                base = {S.project_vpc: AF.vpc(), S.project_subnet: AF.subnet(AF.SUBNETS[0]),
                        S.project_security_group: AF.group(AF.GROUPS[0], "web")}[project]
                item = dict(base, **{field: value})
                with self.subTest(field=field, value=value):
                    with self.assertRaises(S.ItemInvalid):
                        project(item, ACCOUNT, REGION)

    def test_invalid_items_scenario(self):
        acc, raw, _tr, _c = run("invalid_items", job([S.INSTANCE], health=False))
        self.assertEqual(acc.status, "partial")
        self.assertEqual(gaps(acc), [(S.INSTANCE, "invalid_response")])
        self.assertEqual([r.identity.car.rsplit(":", 1)[1] for r in acc.resources], [AF.I1])
        self.assertEqual(acc.coverage, ())
        self.assertEqual(acc.diagnostics["duplicates"], 1)
        self.assertNotIn(MARKER, raw)
        for absent in (AF.iid(0xa), AF.iid(0xb), AF.iid(0xc), AF.iid(0xd)):
            self.assertNotIn(absent.encode(), raw)

    def test_account_and_region_mismatches_are_refused(self):
        item = AF.instance(AF.I1)
        with self.assertRaises(S.ItemInvalid) as cm:
            S.project_instance(item, ACCOUNT, REGION, OTHER_ACCOUNT)
        self.assertEqual(cm.exception.code, "account_mismatch")
        with self.assertRaises(S.ItemInvalid) as cm:
            S.project_instance(item, ACCOUNT, "eu-west-1", ACCOUNT)
        self.assertEqual(cm.exception.code, "region_mismatch")
        b = binding(region="eu-west-1")
        acc, _raw, _tr, _c = run("inventory", job(b=b), b=b)
        self.assertEqual({r.type_key for r in acc.resources}, {S.VPC, S.SECURITY_GROUP})
        self.assertEqual(gaps(acc), [(S.INSTANCE, "invalid_response"), (S.SUBNET, "invalid_response")])

    def test_platform_profile_rejects_out_of_region_zones_and_unbound_bindings(self):
        j = job()
        doc = doc_of("inventory", j)
        inst = next(r for r in doc["resources"] if r["type"] == S.INSTANCE)
        inst["native"]["Placement"]["AvailabilityZone"] = "eu-west-1a"
        self.assertEqual(code(validate, doc, j), E.RESULT_FIELD_NOT_ALLOWED)
        with self.assertRaises(ValueError):
            AP.PROFILE.for_binding(I.Binding(TENANT, BINDING_ID, "aws", "aws", ("not-an-account", REGION), frozenset()))
        self.assertFalse(hasattr(KP.PROFILE, "for_binding"))  # Kubernetes validation path unchanged

    def test_strict_response_decoding(self):
        for body in (b'{"Vpcs": [], "Vpcs": []}', b'{"Vpcs": [NaN]}', b'{"Vpcs": [Infinity]}', b'[]', b'\xff',
                     b'{"Vpcs": ', b" " * (T.MAX_RESPONSE_BYTES + 1)):
            with self.subTest(body=body[:20]):
                with self.assertRaises(T.BodyInvalid):
                    T.strict_loads(body)
        acc, _raw, _tr, _c = run("malformed_body", job([S.VPC]))
        self.assertEqual(gaps(acc), [(S.VPC, "invalid_response")])
        acc, _raw, _tr, _c = run("oversized_response", job([S.VPC]))
        self.assertEqual(gaps(acc), [(S.VPC, "limit_reached")])

    def test_partial_pages_and_missing_item_arrays(self):
        fx = AF.inventory()
        fx["responses"]["ec2:DescribeInstances#page-2"] = [{"status": 200, "body": {"NextToken": None}}]
        acc, _raw, _tr, _c = run(fx, job([S.INSTANCE], health=False))
        self.assertEqual(gaps(acc), [(S.INSTANCE, "invalid_response")])
        self.assertEqual(acc.resources, ())  # a listing that broke mid-way returns nothing from it
        self.assertEqual(acc.status, "failed")

    def test_unscripted_and_unknown_errors_are_typed(self):
        acc, _raw, _tr, _c = run({"fixture_version": T.FIXTURE_VERSION, "synthetic": True, "fixture_id": "x",
                                  "description": "", "responses": {"ec2:DescribeVpcs": [
                                      {"status": 400, "error": "SomethingNew"}]}}, job([S.VPC]))
        self.assertEqual(gaps(acc), [(S.VPC, "adapter_error")])

    def test_planted_sensitive_values_never_reach_any_result(self):
        for name in sorted(AF.SCENARIOS):
            watch = name.startswith("watch")
            j = job(mode="watch", window=20_000) if watch else job()
            clock = T.FakeClock()
            raw = A.encode(A.acquire(j.document, T.FixtureTransport(AF.SCENARIOS[name](), clock), clock, clock.sleep))
            with self.subTest(name=name):
                self.assertNotIn(MARKER, raw)
                for needle in (b"Tags", b"UserData", b"KeyName", b"PrivateIpAddress", b"PublicIpAddress",
                               b"IamInstanceProfile", b"IpPermissions", b"userIdentity", b"CloudTrailEvent",
                               b"arn:aws", b"203.0.113.7", b"198.51.100.10"):
                    self.assertNotIn(needle, raw)

    def test_fields_outside_the_projection_reject_the_whole_result(self):
        j = job()
        for field, value in (("Tags", [{"Key": "k", "Value": "v"}]), ("UserData", "x"), ("KeyName", "k"),
                             ("PrivateIpAddress", "10.0.0.1"), ("IamInstanceProfile", {"Arn": "arn"})):
            doc = doc_of("inventory", j)
            next(r for r in doc["resources"] if r["type"] == S.INSTANCE)["native"][field] = value
            with self.subTest(field=field):
                self.assertEqual(code(validate, doc, j), E.RESULT_FIELD_NOT_ALLOWED)
        doc = doc_of("inventory", j)
        next(r for r in doc["resources"] if r["type"] == S.INSTANCE)["native"]["StatusChecks"]["InstanceStatus"] = "fine"
        self.assertEqual(code(validate, doc, j), E.RESULT_FIELD_NOT_ALLOWED)

    def test_adapter_edges_must_match_platform_derivation(self):
        j = job()
        doc = doc_of("inventory", j)
        doc["relationships"][0]["target"]["uid"] = "subnet-0b0000ff"
        self.assertEqual(code(validate, doc, j), E.RELATIONSHIP_REJECTED)
        self.assertEqual(RL.derive([(S.INSTANCE, {"InstanceId": ["x"]}), (S.SUBNET, "x")]), [])


class TenancyTests(unittest.TestCase):
    def test_cross_tenant_and_cross_binding_jobs_and_results_are_refused(self):
        j = job()
        other = binding(tenant=OTHER_TENANT)
        self.assertEqual(code(P2.decode_job, j.document, MANIFEST, REGISTRY, other, grant=grant(other)),
                         E.JOB_NOT_AUTHORIZED)
        doc = doc_of("inventory", j)
        self.assertEqual(code(validate, doc, j, other), E.RESULT_JOB_MISMATCH)
        doc["tenant_id"] = OTHER_TENANT
        self.assertEqual(code(validate, doc, j), E.RESULT_JOB_MISMATCH)

    def test_other_account_binding_cannot_reuse_a_job(self):
        j = job()
        b2 = binding(account=OTHER_ACCOUNT)
        self.assertEqual(code(P2.decode_job, j.document, MANIFEST, REGISTRY, b2, grant=grant(b2)), E.JOB_NOT_AUTHORIZED)

    def test_identities_come_from_the_binding_only(self):
        b = binding(account=OTHER_ACCOUNT)
        acc, _raw, _tr, _c = run("inventory", job(b=b), b=b)
        self.assertEqual(acc.resources, ())  # every fixture object belongs to the other account: refused
        self.assertEqual(acc.status, "failed")


class ChangeHistoryTests(unittest.TestCase):
    def test_cloudtrail_changes_are_observed_ordered_and_never_continuous(self):
        acc, raw, _tr, clock = run("watch_changes", job(mode="watch", window=20_000))
        self.assertEqual(acc.status, "partial")
        self.assertEqual(gaps(acc), [(S.INSTANCE, "continuity_gap")])
        self.assertIn((S.INSTANCE, None, "full_scan"), acc.coverage)
        self.assertNotIn("event_continuity", {b for _t, _s, b in acc.coverage})
        changes = [(c.change, c.basis, c.sequence, c.identity.car.rsplit(":", 1)[1]) for c in acc.changes]
        self.assertEqual(changes, [("modified", "observed", 1, AF.I3), ("added", "observed", 2, AF.I4)])
        self.assertEqual(acc.diagnostics["duplicates"], 1)
        self.assertGreaterEqual(clock(), 20_000)
        self.assertNotIn(b"PLANTED-actor", raw)

    def test_no_events_is_not_evidence_of_no_change(self):
        fx = AF.watch_changes()
        fx["responses"]["cloudtrail:LookupEvents"] = [{"status": 200, "body": {"Events": []}}]
        acc, _raw, _tr, _c = run(fx, job(mode="watch", window=20_000))
        self.assertEqual(acc.changes, ())
        self.assertEqual(acc.status, "partial")
        self.assertEqual(gaps(acc), [(S.INSTANCE, "continuity_gap")])

    def test_successful_terminate_is_not_a_completed_deletion(self):
        # AWS-GPT-002: an accepted TerminateInstances call starts shutting-down; it does not prove deletion.
        fx = AF.watch_changes()
        fx["responses"]["cloudtrail:LookupEvents"] = [{"status": 200, "body": {"Events": [
            AF.event(AF.eid(5), "TerminateInstances", "2026-01-01T00:00:08.000Z", [AF.I2])]}}]
        acc, _raw, _tr, _c = run(fx, job(mode="watch", window=20_000))
        self.assertEqual([(c.change, c.basis) for c in acc.changes], [("modified", "observed")])
        self.assertIn(AF.I2, {r.identity.car.rsplit(":", 1)[1] for r in acc.resources})  # listing kept as listed
        self.assertNotIn("deleted", set(A.EVENT_CHANGES.values()))

    def test_invalid_cloudtrail_evidence(self):
        acc, raw, _tr, _c = run("watch_invalid_events", job(mode="watch", window=20_000))
        self.assertEqual(gaps(acc), [(S.INSTANCE, "continuity_gap"), (S.INSTANCE, "invalid_response")])
        self.assertNotIn(S.INSTANCE, {t for t, _s, _b in acc.coverage})
        self.assertEqual([(c.change, c.sequence) for c in acc.changes], [("modified", 1), ("modified", 2)])
        self.assertEqual(acc.diagnostics["ordering_anomalies"], 1)
        self.assertNotIn(MARKER, raw)

    def test_cloudtrail_failure_is_a_typed_gap(self):
        fx = AF.watch_changes()
        fx["responses"]["cloudtrail:LookupEvents"] = [{"status": 400, "error": "AccessDeniedException"}]
        acc, _raw, _tr, _c = run(fx, job(mode="watch", window=20_000))
        self.assertEqual(gaps(acc), [(S.INSTANCE, "continuity_gap"), (S.INSTANCE, "permission_denied")])
        self.assertEqual(acc.changes, ())

    def test_continuity_claims_and_unordered_or_actor_changes_are_rejected(self):
        j = job(mode="watch", window=20_000)
        doc = doc_of("watch_changes", j)
        doc["coverage"] = [c if c["type"] != S.INSTANCE else dict(c, basis="event_continuity") for c in doc["coverage"]]
        self.assertEqual(code(validate, doc, j), E.RESULT_INVALID)
        doc = doc_of("watch_changes", j)
        doc["changes"][1]["sequence"] = 1
        self.assertEqual(code(validate, doc, j), E.CHANGE_REJECTED)
        doc = doc_of("watch_changes", j)
        doc["changes"][0]["actor"] = "someone"
        self.assertEqual(code(validate, doc, j), E.CHANGE_REJECTED)
        doc = doc_of("watch_changes", j)
        doc["changes"][0]["native"]["userIdentity"] = {"arn": "x"}
        self.assertEqual(code(validate, doc, j), E.RESULT_FIELD_NOT_ALLOWED)
        doc = doc_of("watch_changes", j)
        doc["changes"][0]["basis"] = "inferred"  # an event-source operation cannot carry an inferred change
        self.assertEqual(code(validate, doc, j), E.RESULT_OUT_OF_SCOPE)


class PaginationRetryTests(unittest.TestCase):
    def test_throttling_retries_with_retry_after_then_succeeds(self):
        acc, _raw, tr, clock = run("throttled_recovers", job([S.VPC]))
        self.assertEqual(acc.status, "complete")
        self.assertEqual(tr.requests, ["ec2:DescribeVpcs", "ec2:DescribeVpcs"])
        self.assertEqual(acc.diagnostics["retry_after_ms"], 2000)
        self.assertGreaterEqual(clock(), 2000)

    def test_retry_budget_is_bounded(self):
        acc, _raw, tr, _c = run("throttled", job([S.VPC]))
        self.assertEqual((acc.status, gaps(acc)), ("failed", [(S.VPC, "throttled")]))
        self.assertEqual(len(tr.requests), A.MAX_ATTEMPTS)
        acc, _raw, tr, _c = run("throttled", job([S.VPC], limits=dict(MANIFEST.limits, max_runtime_ms=3000)))
        self.assertEqual(gaps(acc), [(S.VPC, "throttled")])
        self.assertLess(len(tr.requests), A.MAX_ATTEMPTS)  # the runtime budget stops retries earlier

    def test_server_errors_and_transport_failures(self):
        acc, _raw, tr, _c = run("api_unavailable", job([S.VPC, S.SUBNET]))
        self.assertEqual(gaps(acc), [(S.SUBNET, "timeout"), (S.VPC, "api_unavailable")])
        self.assertEqual(len(tr.requests), 2 * A.MAX_ATTEMPTS)

    def test_retry_after_values_are_bounded_and_validated(self):
        self.assertEqual(A._retry_after_ms({"retry-after": "9999"}), A.MAX_RETRY_AFTER_MS)
        for bad in ("-1", "1.5", "soon", "٣", 5, ""):
            self.assertEqual(A._retry_after_ms({"Retry-After": bad}), 0)

    def test_pagination_tokens(self):
        for name, reason in (("token_repeated", "invalid_response"), ("token_malformed", "invalid_response"),
                             ("token_expired_twice", "resource_version_expired")):
            acc, _raw, _tr, _c = run(name, job([S.VPC]))
            with self.subTest(name=name):
                self.assertEqual(gaps(acc), [(S.VPC, reason)])
                self.assertEqual(acc.resources, ())
        acc, _raw, _tr, _c = run("token_expired", job([S.VPC]))
        self.assertEqual((acc.status, acc.diagnostics["list_restarts"]), ("complete", 1))

    def test_page_count_is_bounded(self):
        responses = {"ec2:DescribeVpcs": [{"status": 200, "body": {"Vpcs": [], "NextToken": "t0"}}]}
        for n in range(A.MAX_PAGES + 2):
            responses[f"ec2:DescribeVpcs#t{n}"] = [{"status": 200, "body": {"Vpcs": [], "NextToken": f"t{n + 1}"}}]
        fx = {"fixture_version": T.FIXTURE_VERSION, "synthetic": True, "fixture_id": "x", "description": "",
              "responses": responses}
        acc, _raw, tr, _c = run(fx, job([S.VPC]))
        self.assertEqual(gaps(acc), [(S.VPC, "limit_reached")])
        self.assertEqual(len(tr.requests), A.MAX_PAGES)

    def test_output_limits(self):
        j = job(mode="watch", window=20_000, limits=dict(MANIFEST.limits, max_output_bytes=6500))
        acc, _raw, _tr, _c = run("watch_changes", j)
        self.assertEqual(acc.changes, ())
        self.assertIn((S.INSTANCE, "limit_reached"), gaps(acc))
        j = job(limits=dict(MANIFEST.limits, max_output_bytes=1000))
        acc, _raw, _tr, _c = run("inventory", j)
        self.assertEqual((acc.status, gaps(acc)), ("failed", [(None, "limit_reached")]))
        tiny = job(limits=dict(MANIFEST.limits, max_output_bytes=100))  # not even a failed result fits
        self.assertEqual(code(run, "inventory", tiny), E.RESULT_LIMIT_EXCEEDED)
        acc, _raw, _tr, _c = run("inventory", job(limits=dict(MANIFEST.limits, max_resources=4)))
        self.assertEqual(len(acc.resources), 4)
        self.assertEqual(acc.status, "partial")


class RuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rt = RT.AdapterRuntime(allow_unsupported_platform=True)

    def test_entry_points_are_fixed_and_name_only_checked_in_fixtures(self):
        aws = {n: e for n, e in RT.APPROVED_ENTRY_POINTS.items() if e.adapter_id == "aws-ec2"}
        self.assertEqual(set(aws), {"aws-ec2-fixture-" + f.replace("_", "-") for f in RT.AWS_FIXTURES})
        for e in aws.values():
            self.assertEqual(os.path.basename(e.script), "aws_ec2_adapter.py")
            self.assertEqual(e.args[0], "fixture")
        self.assertTrue(set(RT.AWS_FIXTURES) <= set(AF.SCENARIOS))
        self.assertEqual(sum(1 for e in RT.APPROVED_ENTRY_POINTS.values() if e.adapter_id == "k8s-core"),
                         len(RT.K8S_FIXTURES))

    def test_checked_in_fixtures_equal_the_generator(self):
        for name in AF.SCENARIOS:
            self.assertEqual((T.FIXTURE_DIR and Path(T.FIXTURE_DIR) / f"{name}.json").read_bytes(), AF.render(name))
        self.assertEqual(sorted(p.stem for p in Path(T.FIXTURE_DIR).glob("*.json")), sorted(AF.SCENARIOS))

    def test_child_process_results_are_validated_by_the_platform(self):
        b = binding()
        prof = AP.PROFILE.for_binding(b)
        expected = {"inventory": ("complete", 8), "partial_permission": ("partial", 5),
                    "permission_denied": ("failed", 0), "throttled": ("failed", 0),
                    "throttled_recovers": ("partial", 1), "health_denied": ("partial", 8),
                    "invalid_items": ("partial", 1), "oversized_response": ("failed", 0)}
        for name, (status, count) in expected.items():
            with self.subTest(name=name):
                report = self.rt.run("aws-ec2-fixture-" + name.replace("_", "-"), job(), REGISTRY, b, prof)
                self.assertIsNone(report.failure, report.rejection_code)
                self.assertEqual((report.result.status, len(report.result.resources)), (status, count))
        report = self.rt.run("aws-ec2-fixture-watch-changes", job(mode="watch", window=20_000), REGISTRY, b, prof)
        self.assertEqual(len(report.result.changes), 2)

    def test_entry_point_for_another_adapter_is_refused(self):
        with self.assertRaises(RT.RuntimeConfigError) as cm:
            self.rt.run("k8s-core-fixture-core-inventory", job(), REGISTRY, binding(), AP.PROFILE)
        self.assertEqual(cm.exception.code, "entry_point_mismatch")

    def test_the_adapter_reads_no_credentials_or_environment(self):
        import ast
        files = sorted((REPO / "src/cloud_autopsy/worker/adapters/aws_adapter").glob("*.py")) + \
            [REPO / "src/cloud_autopsy/worker/adapters/aws_ec2_adapter.py"]
        imported = set()
        for path in files:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imported.update(a.name.split(".")[0] for a in node.names)
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    imported.add(node.module.split(".")[0])
        self.assertLessEqual(imported, {"dataclasses", "datetime", "json", "math", "os", "re", "sys"})
        src = "\n".join(p.read_text(encoding="utf-8") for p in files)
        for needle in ("os.environ", "getenv", "AWS_ACCESS_KEY", "AWS_SECRET", "AWS_SESSION_TOKEN", ".aws/"):
            self.assertNotIn(needle, src)
        self.assertNotIn("AWS_", "".join(RT.child_environment()))

    @unittest.skipUnless(ISO_REPORT.get("available"),
                         f"isolation prerequisites missing on this host: {ISO_REPORT.get('missing')} (NOT verified here)")
    def test_runs_unchanged_under_the_isolation_prototype(self):
        rt = RT.AdapterRuntime(isolation=ISO.DEFAULT_POLICY)
        b = binding()
        report = rt.run("aws-ec2-fixture-watch-changes", job(mode="watch", window=20_000), REGISTRY, b,
                        AP.PROFILE.for_binding(b))
        self.assertIsNone(report.failure, report.rejection_code)
        self.assertEqual(len(report.result.changes), 2)


class BrokerTests(unittest.TestCase):
    def setUp(self):
        self.clock = T.FakeClock(1_000)
        self.target = CB.AwsRoleTarget(f"arn:aws:iam::{ACCOUNT}:role/cloud-autopsy-read", "secretref:ext-id-1")
        self.broker = CB.SyntheticBroker(self.clock, {BINDING_ID: self.target})

    def test_reference_is_per_job_scoped_short_lived_and_holds_no_secret(self):
        j = job()
        ref = self.broker.issue(binding(), j, MANIFEST)
        self.assertRegex(ref.reference, CB.REFERENCE)
        self.assertEqual(ref.actions, CB.job_actions(MANIFEST, j))
        self.assertNotIn("cloudtrail:LookupEvents", ref.actions)  # a scan job gets no CloudTrail permission
        self.assertEqual(ref.session_seconds, CB.MIN_TTL_S)  # the STS session cannot be shorter than 15 min
        self.assertEqual(ref.authorized_until_ms - 1_000, j.limits["max_runtime_ms"] + CB.JOB_GRACE_MS)
        self.assertLess(ref.authorized_until_ms - 1_000, ref.session_seconds * 1000)  # job authorization is shorter
        self.assertEqual(repr(ref), f"CredentialReference({ref.reference}, expires_at_ms={ref.expires_at_ms})")
        self.assertIsNone(ref._secret_material)
        self.assertNotIn("ext-id", repr(ref))
        self.assertIs(self.broker.resolve(ref.reference, j, MANIFEST), ref)
        other_job = job(job_id="44444444-4444-4444-8444-444444444444")
        with self.assertRaises(CB.BrokerError) as cm:
            self.broker.resolve(ref.reference, other_job, MANIFEST)
        self.assertEqual(cm.exception.code, "broker_reference_scope_mismatch")
        self.clock.now = ref.expires_at_ms
        with self.assertRaises(CB.BrokerError) as cm:
            self.broker.resolve(ref.reference, j, MANIFEST)
        self.assertEqual(cm.exception.code, "broker_reference_expired")

    def test_refusals(self):
        j = job()
        cases = [
            (lambda: self.broker.issue(binding(tenant=OTHER_TENANT), j, MANIFEST), "broker_binding_mismatch"),
            (lambda: CB.SyntheticBroker(self.clock, {}).issue(binding(), j, MANIFEST), "broker_target_missing"),
            (lambda: CB.SyntheticBroker(self.clock, {BINDING_ID: CB.AwsRoleTarget(
                f"arn:aws:iam::{OTHER_ACCOUNT}:role/r", "secretref:x")}).issue(binding(), j, MANIFEST),
             "broker_account_mismatch"),
            (lambda: self.broker.issue(I.Binding(TENANT, BINDING_ID, "k8s", "p", ("c",), frozenset()), j, MANIFEST),
             "broker_provider_unsupported"),
            (lambda: CB.LiveBroker().issue(binding(), j, MANIFEST), "broker_live_exchange_unavailable"),
            (lambda: self.broker.resolve("AKIA-not-a-reference", j, MANIFEST), "broker_reference_invalid"),
            (lambda: CB.AwsRoleTarget("arn:aws:iam::000000000000:user/u", "secretref:x"), "broker_target_invalid"),
            (lambda: CB.AwsRoleTarget(f"arn:aws:iam::{ACCOUNT}:role/r", "the-external-id-value"),
             "broker_target_invalid"),
        ]
        for fn, expected in cases:
            with self.subTest(expected=expected):
                with self.assertRaises(CB.BrokerError) as cm:
                    fn()
                self.assertEqual(cm.exception.code, expected)

    def test_forbidden_actions_are_refused(self):
        forged = copy.copy(MANIFEST)
        object.__setattr__(forged, "operation_permissions",
                           dict(MANIFEST.operation_permissions,
                                **{"aws.ec2_describe_instances": ["ec2:DescribeInstances", "ec2:GetPasswordData"]}))
        with self.assertRaises(CB.BrokerError) as cm:
            self.broker.issue(binding(), job(), forged)
        self.assertEqual(cm.exception.code, "broker_action_forbidden")

    def test_revoked_references_never_resolve(self):
        j = job()
        ref = self.broker.issue(binding(), j, MANIFEST)
        self.broker.revoke(ref.reference)
        with self.assertRaises(CB.BrokerError) as cm:
            self.broker.resolve(ref.reference, j, MANIFEST)
        self.assertEqual(cm.exception.code, "broker_reference_unknown")


# ---------------------------------------------------------------------------------------------------------
# Stage 1 review corrections (AWS-GPT-001 to AWS-GPT-004, broker hardening). Synthetic inputs only.
# ---------------------------------------------------------------------------------------------------------

def watch_events(events, window=20_000):
    """A watch job over the standard inventory whose single LookupEvents page holds ``events``."""
    fx = AF.watch_changes()
    fx["responses"]["cloudtrail:LookupEvents"] = [{"status": 200, "body": {"Events": events}}]
    return run(fx, job(mode="watch", window=window))


def window_end_ms(window=20_000):
    """The fake-clock time the adapter passes as the window end (the clock before the LookupEvents call)."""
    _acc, _raw, _tr, clock = watch_events([], window)
    return clock() - 1


def iso_us(micros_since_synthetic_epoch, digits=6):
    whole, frac = divmod(micros_since_synthetic_epoch, 1_000_000)
    base = (A.SYNTHETIC_EPOCH + A.timedelta(seconds=whole)).strftime("%Y-%m-%dT%H:%M:%S")
    return base + ("." + f"{frac:06d}"[:digits] if digits else "") + "Z"


def stop(n, when, iid=None):
    return AF.event(AF.eid(n), "StopInstances", when, [iid or AF.I3])


def event_code(entry):
    try:
        out = A._event(entry, ACCOUNT, REGION, A.window_micros(0), A.window_micros(20_000))
    except S.ItemInvalid as exc:
        return exc.code
    return out if out == A._SKIP else "accepted"


class TimestampTests(unittest.TestCase):
    """AWS-GPT-001: timestamps are parsed UTC values compared numerically at their stated precision."""

    def test_parsing_keeps_the_stated_precision_and_refuses_invalid_calendar_values(self):
        a, b, c = (S.parse_timestamp(v) for v in ("2026-01-01T00:00:10.5Z", "2026-01-01T00:00:10.500Z",
                                                  "2026-01-01T00:00:10Z"))
        self.assertEqual(a.micros, b.micros)
        self.assertEqual(a.micros, c.micros + 500_000)
        self.assertEqual((a.unit, b.unit, c.unit), (100_000, 1_000, 1_000_000))
        self.assertTrue(c.consistent(a) and a.consistent(c))
        self.assertFalse(S.parse_timestamp("2026-01-01T00:00:11Z").consistent(a))
        self.assertEqual(S.parse_timestamp("2026-01-01T00:00:00.000001Z").unit, 1)
        for bad in ("2026-02-30T00:00:00Z", "2026-02-29T00:00:00Z", "2026-13-01T00:00:00Z", "2026-01-01T24:00:00Z",
                    "2026-01-01T00:60:00Z", "2026-01-01T00:00:60Z", "2026-01-01T00:00:00.1234567Z",
                    "2026-01-01T00:00:00+00:00", "2026-01-01T00:00:00.Z", "2026-01-01 00:00:00Z", "", None, 0,
                    ["2026-01-01T00:00:00Z"]):
            with self.subTest(bad=bad):
                self.assertIsNone(S.parse_timestamp(bad))
                self.assertFalse(S.valid_timestamp(bad))
        self.assertTrue(S.valid_timestamp("2028-02-29T23:59:59.999999Z"))

    def test_exact_window_boundaries_and_events_just_outside_through_acquisition(self):
        end = window_end_ms()
        end_us = end * 1000
        cases = [
            (iso_us(end_us, 3), True),                     # exactly the end, millisecond precision
            (iso_us(end_us, 6), True),                     # exactly the end, microsecond precision
            (iso_us(end_us - end_us % 1_000_000, 0), True),  # the whole second that contains the end
            (iso_us(end_us + 1, 6), False),                # one microsecond after the end
            (iso_us(end_us + 1000, 3), False),             # one millisecond after the end
            (iso_us(0, 3), True),                          # exactly the start
            ("2025-12-31T23:59:59.999999Z", False),        # one microsecond before the start
            ("2025-12-31T23:59:59Z", False),               # the whole second that ends at the start
        ]
        for when, inside in cases:
            with self.subTest(when=when):
                acc, raw, _tr, _c = watch_events([stop(1, when)])
                if inside:
                    self.assertEqual([c.change for c in acc.changes], ["modified"])
                    self.assertEqual(gaps(acc), [(S.INSTANCE, "continuity_gap")])
                else:
                    self.assertEqual(acc.changes, ())
                    self.assertEqual(gaps(acc), [(S.INSTANCE, "continuity_gap"), (S.INSTANCE, "invalid_response")])
                self.assertNotIn(MARKER, raw)

    def test_equal_instants_with_different_precision_are_duplicates_not_conflicts(self):
        acc, _raw, _tr, _c = watch_events([stop(1, "2026-01-01T00:00:10.5Z"), stop(1, "2026-01-01T00:00:10.500Z")])
        self.assertEqual([c.change for c in acc.changes], ["modified"])
        self.assertEqual(acc.diagnostics["duplicates"], 1)
        self.assertEqual(gaps(acc), [(S.INSTANCE, "continuity_gap")])
        acc, _raw, _tr, _c = watch_events([stop(1, "2026-01-01T00:00:10.5Z"), stop(1, "2026-01-01T00:00:10.6Z")])
        self.assertEqual(acc.changes, ())  # same event ID, different instants: conflicting evidence withheld
        self.assertIn((S.INSTANCE, "invalid_response"), gaps(acc))

    def test_ordering_is_numeric_and_equal_instants_are_not_anomalies(self):
        # Newest first, as LookupEvents returns them; 10.10 and 10.1 are one instant, 10.05 is earlier.
        events = [stop(3, "2026-01-01T00:00:10.10Z", AF.I1), stop(2, "2026-01-01T00:00:10.1Z", AF.I2),
                  stop(1, "2026-01-01T00:00:10.05Z", AF.I3)]
        acc, _raw, _tr, _c = watch_events(events)
        self.assertEqual(acc.diagnostics["ordering_anomalies"], 0)
        ids = [c.identity.car.rsplit(":", 1)[1] for c in acc.changes]
        self.assertEqual(ids, [AF.I3, AF.I2, AF.I1])  # earliest first; equal instants by event ID (not causal)
        acc, _raw, _tr, _c = watch_events(list(reversed(events)))
        self.assertEqual(acc.diagnostics["ordering_anomalies"], 1)  # 10.05 -> 10.1 only; 10.1 -> 10.10 is equal
        self.assertEqual([c.identity.car.rsplit(":", 1)[1] for c in acc.changes], ids)

    def test_synthetic_clock_and_existing_fixture_behaviour_are_unchanged(self):
        self.assertEqual(A.iso(20_007), "2026-01-01T00:00:20.007Z")
        self.assertEqual(A.window_micros(0), S.parse_timestamp("2026-01-01T00:00:00Z").micros)
        acc, _raw, _tr, clock = run("watch_changes", job(mode="watch", window=20_000))
        self.assertEqual([(c.change, c.sequence) for c in acc.changes], [("modified", 1), ("added", 2)])
        self.assertGreaterEqual(clock(), 20_000)


class CloudTrailConsistencyTests(unittest.TestCase):
    """AWS-GPT-002: outer LookupEvents fields and the embedded record must agree; API calls are not
    completed lifecycle transitions."""

    def test_the_inconsistent_fixture_keeps_only_the_consistent_event(self):
        acc, raw, _tr, _c = run("watch_inconsistent_events", job(mode="watch", window=20_000))
        self.assertEqual([(c.change, c.identity.car.rsplit(":", 1)[1]) for c in acc.changes], [("modified", AF.I3)])
        self.assertEqual(gaps(acc), [(S.INSTANCE, "continuity_gap"), (S.INSTANCE, "invalid_response")])
        self.assertNotIn(S.INSTANCE, {t for t, _s, _b in acc.coverage})
        self.assertNotIn(MARKER, raw)

    def test_each_contradiction_has_a_fixed_refusal_code(self):
        ev = AF.SCENARIOS["watch_inconsistent_events"]()["responses"]["cloudtrail:LookupEvents"][0]["body"]["Events"]
        self.assertEqual([event_code(e) for e in ev],
                         ["accepted", "event_id_mismatch", "event_name_mismatch", "event_time_mismatch",
                          "event_source_mismatch", "event_read_only_mismatch", "event_region_mismatch",
                          "event_error_invalid"])
        base = stop(1, "2026-01-01T00:00:05.000Z")
        outer = [({"EventSource": "s3.amazonaws.com"}, "event_source_mismatch"),
                 ({"ReadOnly": "true"}, "event_read_only_mismatch"), ({"ReadOnly": True}, "event_read_only_invalid"),
                 ({"EventTime": "2026-01-01T00:00:06.000Z"}, "event_time_mismatch"),
                 ({"EventName": ["x"]}, "event_name_invalid"), ({"CloudTrailEvent": None}, "event_record_missing"),
                 ({"CloudTrailEvent": "{\"a\": 1, \"a\": 2}"}, "event_record_malformed")]
        for change, expected in outer:
            with self.subTest(change=change):
                self.assertEqual(event_code(dict(base, **change)), expected)
        inner = [({"recipientAccountId": OTHER_ACCOUNT}, "event_account_mismatch"),
                 ({"eventTime": "2026-01-01T00:00:04Z"}, "event_time_mismatch"),
                 ({"eventTime": None}, "event_time_mismatch"), ({"readOnly": "false"}, "event_read_only_mismatch"),
                 ({"eventType": None}, "event_type_invalid"), ({"errorCode": ""}, "event_error_invalid")]
        for change, expected in inner:
            with self.subTest(change=change):
                self.assertEqual(event_code(AF._with_record(base, **change)), expected)

    def test_legitimate_representation_differences_are_accepted(self):
        base = stop(1, "2026-01-01T00:00:05.999Z")  # the record states whole second 5
        self.assertEqual(event_code(base), "accepted")
        self.assertEqual(event_code(AF._with_record(base, eventTime="2026-01-01T00:00:05.999Z")), "accepted")
        self.assertEqual(event_code(AF._with_record(base, eventType="AwsServiceEvent")), A._SKIP)
        failed = AF.event(AF.eid(2), "StopInstances", "2026-01-01T00:00:05.000Z", [AF.I3], error="Client.Unauthorized")
        self.assertEqual(event_code(failed), A._SKIP)
        read = AF.event(AF.eid(3), "DescribeInstances", "2026-01-01T00:00:05.000Z", [AF.I3], read_only=True)
        self.assertEqual(event_code(read), A._SKIP)
        mutating_read_only = AF.event(AF.eid(4), "StopInstances", "2026-01-01T00:00:05.000Z", [AF.I3], read_only=True)
        self.assertEqual(event_code(mutating_read_only), "event_read_only_mismatch")

    def test_api_calls_map_only_to_the_change_they_support(self):
        self.assertEqual(A.EVENT_CHANGES, {"RunInstances": "added", "TerminateInstances": "modified",
                                           "StartInstances": "modified", "StopInstances": "modified",
                                           "ModifyInstanceAttribute": "modified"})


class HostCoverageTests(unittest.TestCase):
    """AWS-GPT-003: the trusted host refuses AWS coverage claims and projections the adapter cannot support."""

    def setUp(self):
        self.j = job(mode="watch", window=20_000)

    def _doc(self):
        return doc_of("watch_changes", self.j)

    def test_event_continuity_is_refused_with_or_without_gaps(self):
        doc = self._doc()
        doc["gaps"] = [g for g in doc["gaps"] if g["reason"] != "continuity_gap"]
        doc["coverage"] = [dict(c, basis="event_continuity") if c["type"] == S.INSTANCE else c for c in doc["coverage"]]
        doc["status"] = "complete"
        self.assertEqual(code(validate, doc, self.j), E.RESULT_INVALID)
        doc = self._doc()
        doc["gaps"] = [{"type": S.VPC, "sub_scope": None, "reason": "throttled"}]
        doc["coverage"] = [dict(c, basis="event_continuity") if c["type"] == S.INSTANCE else c
                           for c in doc["coverage"] if c["type"] != S.VPC]
        self.assertEqual(code(validate, doc, self.j), E.RESULT_INVALID)

    def test_unsupported_bases_on_other_types_are_refused(self):
        for type_key in (S.VPC, S.SUBNET, S.SECURITY_GROUP):
            for basis in ("event_continuity", "sampled"):
                with self.subTest(type_key=type_key, basis=basis):
                    doc = self._doc()
                    doc["coverage"] = [dict(c, basis=basis) if c["type"] == type_key else c for c in doc["coverage"]]
                    self.assertEqual(code(validate, doc, self.j), E.RESULT_INVALID)

    def test_normal_full_scan_coverage_is_accepted(self):
        acc, _raw, _tr, _c = run("inventory", job())
        self.assertEqual(acc.status, "complete")
        self.assertEqual({b for _t, _s, b in acc.coverage}, {"full_scan"})
        acc, _raw, _tr, _c = run("watch_changes", self.j)
        self.assertEqual(acc.status, "partial")

    def test_kubernetes_profile_keeps_the_generic_checks(self):
        for name in ("admits_resource", "admits_change", "admits_coverage"):
            self.assertIs(getattr(KP.KubernetesProfile, name), getattr(P2.ProviderProfile, name))
        self.assertTrue(KP.PROFILE.admits_coverage("k8s.core.pod", "event_continuity", "watch"))
        self.assertTrue(KP.PROFILE.admits_resource("k8s.core.pod", "k8s.watch_pods", {}))

    def test_change_projections_cannot_masquerade_as_inventory(self):
        doc = self._doc()
        instances = [r for r in doc["resources"] if r["type"] == S.INSTANCE]
        doc["resources"] = [r for r in doc["resources"] if r["type"] != S.INSTANCE] + \
            [{"type": S.INSTANCE, "operation": S.EVENT_SOURCE, "native": {"InstanceId": r["native"]["InstanceId"]}}
             for r in instances]
        doc["relationships"] = [e for e in doc["relationships"] if e["source"]["type"] != S.INSTANCE]
        self.assertEqual(code(validate, doc, self.j), E.RESULT_FIELD_NOT_ALLOWED)
        for operation in (S.EVENT_SOURCE, S.STATUS_OPERATION):
            with self.subTest(operation=operation):
                doc = self._doc()
                for r in doc["resources"]:
                    if r["type"] == S.INSTANCE:
                        r["operation"] = operation  # a full projection, but not from the listing operation
                self.assertEqual(code(validate, doc, self.j), E.RESULT_FIELD_NOT_ALLOWED)
        doc = self._doc()
        for r in doc["resources"]:
            if r["type"] == S.INSTANCE:
                del r["native"]["StatusChecks"]  # an incomplete inventory projection
        self.assertEqual(code(validate, doc, self.j), E.RESULT_FIELD_NOT_ALLOWED)

    def test_changes_must_be_identifier_only_cloudtrail_projections(self):
        doc = self._doc()
        inventory = next(r for r in doc["resources"] if r["type"] == S.INSTANCE)["native"]
        doc["changes"][0]["native"] = dict(inventory)
        self.assertEqual(code(validate, doc, self.j), E.CHANGE_REJECTED)


class DecodingTests(unittest.TestCase):
    """AWS-GPT-004: malformed Unicode and non-finite numbers fail as typed invalid responses."""

    def test_strict_loads_refuses_lone_surrogates_and_non_finite_numbers(self):
        for raw in ('{"a": "\\ud800"}', '{"a": "x\\udfffy"}', '{"\\ud800": 1}', '{"a": ["\\udc00"]}',
                    '{"a": {"b": "\\ud83d"}}', '{"a": 1e400}', '{"a": -1e400}', '{"a": 1' + '0' * 5000 + '}'):
            with self.subTest(raw=raw[:30]):
                with self.assertRaises(T.BodyInvalid):
                    T.strict_loads(raw.encode("ascii"))
                with self.assertRaises(T.BodyInvalid):
                    T.strict_loads(raw)
        self.assertEqual(T.strict_loads(b'{"a": "\\ud83d\\ude00"}')["a"], "\U0001F600")  # a valid pair
        self.assertEqual(T.strict_loads(b'{"a": 1e-400}')["a"], 0.0)  # underflow: numbers are never projected
        with self.assertRaises(T.BodyInvalid):
            T.strict_loads("{\"a\": \"\ud800\"}")  # an unencodable str is refused, not raised as UnicodeError
        with self.assertRaises(T.BodyInvalid):
            T.strict_loads(("[" * 200 + "]" * 200).join(['{"a": ', '}']).encode())

    def test_nested_cloudtrail_record_with_a_lone_surrogate_is_refused_safely(self):
        # An escape inside the embedded record: only that event is refused; the other event is kept.
        ev = stop(1, "2026-01-01T00:00:05.000Z")
        ev["CloudTrailEvent"] = ev["CloudTrailEvent"][:-1] + ', "x": "\\ud800"}'
        acc, raw, _tr, _c = watch_events([ev, stop(2, "2026-01-01T00:00:04.000Z", AF.I1)])
        self.assertEqual(gaps(acc), [(S.INSTANCE, "continuity_gap"), (S.INSTANCE, "invalid_response")])
        self.assertEqual([c.identity.car.rsplit(":", 1)[1] for c in acc.changes], [AF.I1])
        self.assertEqual({t for t, _s, _b in acc.coverage}, {S.VPC, S.SUBNET, S.SECURITY_GROUP})
        self.assertNotIn(b"ud800", raw)
        # A lone surrogate in the outer response body (it held an unencodable character and crashed the reviewed
        # head with UnicodeEncodeError): the whole LookupEvents page is an invalid response; nothing escapes,
        # and the inventory streams are unaffected.
        ev = stop(1, "2026-01-01T00:00:05.000Z")
        ev["CloudTrailEvent"] = ev["CloudTrailEvent"][:-1] + ', "x": "\ud800"}'
        acc, raw, _tr, _c = watch_events([ev, stop(2, "2026-01-01T00:00:04.000Z", AF.I1)])
        self.assertEqual(gaps(acc), [(S.INSTANCE, "continuity_gap"), (S.INSTANCE, "invalid_response")])
        self.assertEqual(acc.changes, ())
        self.assertEqual({t for t, _s, _b in acc.coverage}, {S.VPC, S.SUBNET, S.SECURITY_GROUP})
        self.assertEqual(len([r for r in acc.resources if r.type_key == S.INSTANCE]), 3)
        self.assertNotIn(b"ud800", raw)

    def test_a_malformed_body_affects_only_its_own_stream(self):
        fx = AF.inventory()
        fx["responses"]["ec2:DescribeVpcs"] = [{"status": 200, "raw": '{"Vpcs": [], "Note": "\\ud800"}'}]
        acc, raw, _tr, _c = run(fx, job())
        self.assertEqual(gaps(acc), [(S.VPC, "invalid_response")])
        self.assertEqual({t for t, _s, _b in acc.coverage}, {S.INSTANCE, S.SUBNET, S.SECURITY_GROUP})
        self.assertNotIn(b"ud800", raw)
        fx = AF.inventory()
        fx["responses"]["ec2:DescribeSubnets"] = [{"status": 200, "raw": '{"Subnets": [], "Size": 1e999}'}]
        acc, _raw, _tr, _c = run(fx, job())
        self.assertEqual(gaps(acc), [(S.SUBNET, "invalid_response")])


class BrokerHardeningTests(unittest.TestCase):
    """Synthetic broker: exact operation-to-action mapping, manifest and scope binding, two lifetimes."""

    def setUp(self):
        self.clock = T.FakeClock(1_000)
        self.broker = CB.SyntheticBroker(self.clock, {BINDING_ID: CB.AwsRoleTarget(
            f"arn:aws:iam::{ACCOUNT}:role/cloud-autopsy-read", "secretref:ext-id-1")})

    def _forged(self, **changes):
        forged = copy.copy(MANIFEST)
        for key, value in changes.items():
            object.__setattr__(forged, key, value)
        return forged

    def _code(self, fn):
        try:
            fn()
        except CB.BrokerError as exc:
            return exc.code
        return None

    def test_only_the_approved_action_of_each_operation_is_authorized(self):
        cases = {"substituted read": ["ec2:DescribeVolumes"], "extra read": ["ec2:DescribeVpcs", "ec2:DescribeVolumes"],
                 "no action": [], "pattern-shaped but other service": ["cloudtrail:DescribeTrails"]}
        for label, granted in cases.items():
            with self.subTest(label=label):
                forged = self._forged(operation_permissions=dict(MANIFEST.operation_permissions,
                                                                 **{"aws.ec2_describe_vpcs": granted}))
                self.assertEqual(self._code(lambda: self.broker.issue(binding(), job(), forged)),
                                 "broker_permission_mismatch")
        ref = self.broker.issue(binding(), job(mode="watch", window=1000), MANIFEST)
        self.assertEqual(set(ref.actions), {S.permission(op) for op in S.READ_OPERATIONS})

    def test_manifest_digest_adapter_version_and_scope_are_bound(self):
        j = job()
        self.assertEqual(self._code(lambda: self.broker.issue(binding(), j, self._forged(digest="x"))),
                         "broker_manifest_unapproved")
        moved = copy.copy(j)
        object.__setattr__(moved, "document", dict(j.document, adapter_version="9.9.9"))
        self.assertEqual(self._code(lambda: self.broker.issue(binding(), moved, MANIFEST)), "broker_manifest_mismatch")
        other_region = binding(region="eu-west-1")
        self.assertEqual(self._code(lambda: self.broker.issue(other_region, j, MANIFEST)), "broker_scope_mismatch")

    def test_resolution_is_bound_to_job_manifest_operations_and_lifetime(self):
        j = job()
        ref = self.broker.issue(binding(), j, MANIFEST)
        self.assertEqual(ref.account, ACCOUNT)
        self.assertEqual(ref.region, REGION)
        self.assertIs(self.broker.resolve(ref.reference, j, MANIFEST), ref)
        same_id_other_ops = job(mode="watch", window=1000)  # same job ID, different operations
        self.assertEqual(self._code(lambda: self.broker.resolve(ref.reference, same_id_other_ops, MANIFEST)),
                         "broker_reference_scope_mismatch")
        forged = self._forged(digest="ca-jcs-profile-sha256/0.1-provisional:" + "0" * 64)
        self.assertEqual(self._code(lambda: self.broker.resolve(ref.reference, j, forged)),
                         "broker_reference_scope_mismatch")
        widened = self._forged(operation_permissions=dict(MANIFEST.operation_permissions,
                                                          **{"aws.ec2_describe_vpcs": ["ec2:DescribeVpcs", "ec2:DescribeVolumes"]}))
        self.assertEqual(self._code(lambda: self.broker.resolve(ref.reference, j, widened)),
                         "broker_reference_scope_mismatch")
        self.clock.now = ref.authorized_until_ms - 1
        self.assertIs(self.broker.resolve(ref.reference, j, MANIFEST), ref)
        self.clock.now = ref.authorized_until_ms  # job authorization over; the STS session would still run
        self.assertLess(self.clock.now, 1_000 + ref.session_seconds * 1000)
        self.assertEqual(self._code(lambda: self.broker.resolve(ref.reference, j, MANIFEST)), "broker_reference_expired")

    def test_repeated_issuance_gives_a_new_reference_and_revokes_the_old(self):
        j = job()
        first = self.broker.issue(binding(), j, MANIFEST)
        second = self.broker.issue(binding(), j, MANIFEST)
        self.assertNotEqual(first.reference, second.reference)
        self.assertEqual(self._code(lambda: self.broker.resolve(first.reference, j, MANIFEST)), "broker_reference_unknown")
        self.assertIs(self.broker.resolve(second.reference, j, MANIFEST), second)
        other = self.broker.issue(binding(), job(job_id="44444444-4444-4444-8444-444444444444"), MANIFEST)
        self.assertIs(self.broker.resolve(second.reference, j, MANIFEST), second)  # other jobs are unaffected
        self.assertEqual(self._code(lambda: self.broker.resolve(other.reference, j, MANIFEST)),
                         "broker_reference_scope_mismatch")
        self.broker.revoke(second.reference)
        self.assertEqual(self._code(lambda: self.broker.resolve(second.reference, j, MANIFEST)), "broker_reference_unknown")

    def test_no_secret_material_and_the_live_broker_still_refuses(self):
        ref = self.broker.issue(binding(), job(), MANIFEST)
        text = repr(ref) + str(ref.__dict__.get("_secret_material"))
        for needle in ("ext-id", "AKIA", "ASIA", "secret"):
            self.assertNotIn(needle, repr(ref))
        self.assertIsNone(ref._secret_material)
        self.assertIn(ref.reference, text)
        self.assertEqual(self._code(lambda: CB.LiveBroker().issue(binding(), job(), MANIFEST)),
                         "broker_live_exchange_unavailable")


if __name__ == "__main__":
    unittest.main()
