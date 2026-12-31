"""CA-MS-06 AWS Stage 2: synthetic Auto Scaling, ELBv2 and RDS acquisition under protocol 0.3 (``restricted-1``).

Synthetic fixtures and deterministic doubles only: no AWS account, SDK, endpoint, credential or database
connection. Every result is produced in-process by ``aws_adapter.adapter_stage2`` and accepted or refused by
the unchanged host validator ``core.protocol_v3`` with the trusted Stage 2 profile bound to the binding.

Expected outcomes come from the owner's Stage 2 GO (D-S2-1 to D-S2-3, provider facts), the protocol 0.3
specification and P-2 coverage rules, and the AWS API references recorded in
``docs/architecture/protocol-0.3/aws-stage2-implementation.md``. They are not taken from implementation output.
The WP4-A 0.3 baseline (``WP4A_BASELINE``) was captured on ``main`` ``2f2c59d`` before any Stage 2 change.
"""

import contextlib
import hashlib
import json
import logging
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
for extra in (REPO / "src", REPO / "tools", Path(__file__).resolve().parent):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import aws_stage2_fixtures as F  # noqa: E402
from cloud_autopsy.app import aws_profile as AP  # noqa: E402
from cloud_autopsy.app import aws_profile_stage2 as P  # noqa: E402
from cloud_autopsy.app import aws_profile_v3 as AV  # noqa: E402
from cloud_autopsy.contracts import canonical  # noqa: E402
from cloud_autopsy.core import errors as E  # noqa: E402
from cloud_autopsy.core import identity as I  # noqa: E402
from cloud_autopsy.core import protocol_v2 as P2  # noqa: E402
from cloud_autopsy.core import protocol_v3 as P3  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import adapter as A  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import adapter_stage2 as A2  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import adapter_v3 as V  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import relationships_stage2 as RL2  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import specs as S  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import specs_stage2 as S2  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import transport as T  # noqa: E402

TENANT = "11111111-1111-4111-8111-111111111111"
BINDING_ID = "22222222-2222-4222-8222-222222222222"
JOB_ID = "33333333-3333-4333-8333-333333333333"
ACCOUNT, OTHER, REGION, VPC, SUBNETS, GROUPS = F.ACCOUNT, F.OTHER, F.REGION, F.VPC, F.SUBNETS, F.GROUPS
I1, I2 = F.I1, F.I2
ASG, LB, TG, DB, INST = S2.ASG, S2.LOAD_BALANCER, S2.TARGET_GROUP, S2.DB_INSTANCE, S.INSTANCE
REG = P.load_registry()
MAN = P.load_manifest(REG)
ALL = tuple(sorted(S2.SPECS))
NEW = tuple(sorted(S2.STAGE2_TYPES))
WINDOW = {"start_raw": "2026-01-01T00:00:00Z", "end_raw": "2026-01-01T00:01:00Z"}
LIMITS = {"max_resources": 2000, "max_output_bytes": 1_048_576, "max_runtime_ms": 120_000}
CT = S.EVENT_SOURCE
LB_T, TG_T = "AWS::ElasticLoadBalancingV2::LoadBalancer", "AWS::ElasticLoadBalancingV2::TargetGroup"
ASG_T, DB_T, INST_T = "AWS::AutoScaling::AutoScalingGroup", "AWS::RDS::DBInstance", "AWS::EC2::Instance"
# WP4-A 0.3 output digests (17 scenarios x 8 job configurations, plus the two WP4A-GPT sources: 138 digests),
# captured on main 2f2c59d before any Stage 2 change; aggregated as sha256 of the sorted JSON map.
WP4A_BASELINE = "8a5384b3af4f9a19d9f182b0363a873f503cdcf0993b85a4d19971d5ff1a695d"


def binding(account=ACCOUNT, region=REGION, partition="aws"):
    return I.Binding(TENANT, BINDING_ID, "aws", partition, (account, region), frozenset())


def caps_for(types, mode, skip=()):
    out = []
    for t in sorted(types):
        for cap in sorted(MAN.capabilities[t]):
            if (cap == "changes" and mode != "watch") or cap in skip or (t, cap) in skip:
                continue
            out.append({"type": t, "capability": cap})
    return out


def job(types=ALL, mode="watch", skip=(), limits=None, window=WINDOW, job_id=JOB_ID, watch_ms=20_000):
    b = binding()
    caps = caps_for(types, mode, skip)
    ops = {S2.SPECS[t].list_operation for t in types}
    for c in caps:
        ops.update(MAN.capabilities[c["type"]][c["capability"]])
    events = any(c["capability"] == "changes" for c in caps)
    return P3.authorize_job(MAN, REG, b, job_id, list(types), sorted(ops), caps, (), limits,
                            acquisition_scope="cluster", mode=mode if events or mode == "scan" else "scan",
                            watch_window_ms=watch_ms if events else 0,
                            grant=P2.ClusterGrant(b.tenant_id, b.binding_id, frozenset(types)),
                            time_window=window if events else None)


def produce(src, document):
    fx = src if "fixture_version" in src else F.fixture(src)
    clock = T.FakeClock()
    tr = T.FixtureTransport(fx, clock)
    return A2.acquire(document, tr, clock, clock.sleep), tr


def run(src=None, j=None):
    """Adapter in-process, then the unchanged 0.3 decoder with the Stage 2 profile bound to the binding."""
    j = j or job()
    doc, tr = produce(F.responses() if src is None else src, j.document)
    raw = A2.encode(doc)
    b = binding()
    return P3.decode_result(raw, j, MAN, REG, b, P.PROFILE.for_binding(b)), doc, raw, tr


def validate(doc, j):
    b = binding()
    return P3.validate_result(json.loads(json.dumps(doc)), j, MAN, REG, b, P.PROFILE.for_binding(b))


def refusal(fn, *args):
    try:
        fn(*args)
    except E.PlatformError as exc:
        return exc
    return None


def cov(acc):
    return {(t, cap): (outcome, basis) for t, _s, cap, outcome, basis in acc.coverage}


def gapset(acc):
    return {(t, cap, reason) for t, _s, cap, reason in acc.gaps}


def natives(doc, type_key):
    field = S2.SPECS[type_key].id_field
    return {r["native"][field]: r["native"] for r in doc["resources"] if r["type"] == type_key}


def edges(doc):
    return {(e["source"]["type"], e["name"], e["target"]["uid"]) for e in doc["relationships"]}


def changes(doc):
    return sorted((c["type"], c["change"], c["effect"], next(iter(c["native"].values()))) for c in doc["changes"])


def guid(n):
    return F.guid(n)


def ctx_for(j=None):
    return A2.Context((j or job()).document)


# --------------------------------------------------------------------------------------------- artefacts

class ArtefactTests(unittest.TestCase):
    def test_registry_is_separate_pinned_and_keeps_the_ec2_entries(self):
        self.assertEqual(REG.registry_id, "aws-stage2-registry")
        self.assertEqual(REG.digest, P.APPROVED_REGISTRY_DIGEST)
        self.assertEqual(set(REG.types), set(AP.load_registry().types) | set(NEW))
        ec2 = json.loads((Path(AP.REGISTRY_FILE)).read_text(encoding="utf-8"))["types"]
        stage2 = json.loads(Path(P.REGISTRY_FILE).read_text(encoding="utf-8"))["types"]
        self.assertEqual(stage2[:4], ec2)  # the four EC2 entries, unchanged
        self.assertEqual(REG.entry(DB).native_id_path, "DbiResourceId")  # D-S2-2
        self.assertFalse(REG.entry(DB).name_based)

    def test_manifest_is_separate_pinned_and_names_version_0_2_0_of_protocol_0_3(self):
        self.assertEqual(MAN.digest, P.APPROVED_MANIFEST_DIGEST)
        doc = MAN.document
        self.assertEqual((doc["contract_version"], doc["adapter_id"], doc["adapter_version"]),
                         ("ca-adapter-protocol/0.3", "aws-ec2", "0.2.0"))
        self.assertEqual(doc["registry"], {"registry_id": "aws-stage2-registry", "registry_digest": REG.digest})
        self.assertEqual([s["projection"] for s in doc["evidence_sources"]], ["aws.cloudtrail.stage2/0.1"])
        with self.assertRaises(ValueError):
            P.load_manifest(REG, expected_digest=AV.APPROVED_MANIFEST_DIGEST)

    def test_existing_registry_manifests_and_pins_are_unchanged(self):
        self.assertEqual(AP.APPROVED_REGISTRY_DIGEST.rsplit(":", 1)[1],
                         "abcd2b9fa5af0f328367d54b9a90bad0cb97882d3ef88e4250ab2bfe26f29256")
        self.assertEqual(AP.APPROVED_MANIFEST_DIGEST.rsplit(":", 1)[1],
                         "cf9a19fdb2beb37f95ea59b8dd225dbb4d54412e04bb6d61e69af56c44d41252")
        self.assertEqual(AV.APPROVED_MANIFEST_DIGEST.rsplit(":", 1)[1],
                         "cd25e24c18d462838b250b12d076e3f5655d121bf3487cdb4a081511e16e4e69")
        ec2_registry = AP.load_registry()
        self.assertEqual(AV.load_manifest(ec2_registry).document["adapter_version"], "0.1.0")
        self.assertEqual(AP.load_manifest(ec2_registry).resource_types, tuple(sorted(S.SPECS)))

    def test_the_stage2_manifest_does_not_decode_against_the_approved_ec2_registry(self):
        doc = canonical.loads(Path(P.MANIFEST_FILE).read_bytes())
        exc = refusal(P3.decode_manifest, doc, AP.load_registry())
        self.assertIsNotNone(exc)
        self.assertEqual(exc.code, E.REGISTRY_BINDING_MISMATCH)

    def test_the_approved_ec2_profiles_do_not_admit_stage2_projections(self):
        lb = S2.project_load_balancer(F.load_balancer(), S2.Scope("aws", ACCOUNT, REGION))
        self.assertFalse(AP.PROFILE.conforms(LB, lb))
        self.assertFalse(AV.PROFILE.admits_resource(LB, "aws.elbv2_describe_load_balancers", lb))

    def test_permissions_are_exactly_the_ec2_reads_plus_the_five_stage2_reads(self):
        expected = {"cloudtrail:LookupEvents", "ec2:DescribeInstanceStatus", "ec2:DescribeInstances",
                    "ec2:DescribeSecurityGroups", "ec2:DescribeSubnets", "ec2:DescribeVpcs",
                    "autoscaling:DescribeAutoScalingGroups", "elasticloadbalancing:DescribeLoadBalancers",
                    "elasticloadbalancing:DescribeTargetGroups", "elasticloadbalancing:DescribeTargetHealth",
                    "rds:DescribeDBInstances"}
        self.assertEqual(set(MAN.document["required_permissions"]), expected)
        template = P.permission_template(MAN)
        self.assertEqual(set(template["Statement"][0]["Action"]), expected)
        self.assertEqual(template["Statement"][0]["Effect"], "Allow")
        for artefact in (MAN.document["required_permissions"], template["Statement"][0]["Action"],
                         [S2.permission(op) for op in S2.READ_OPERATIONS]):
            self.assertFalse(set(artefact) & S2.FORBIDDEN_ACTIONS)
        self.assertEqual(set(S2.READ_OPERATIONS) - set(S.READ_OPERATIONS), set(S2.STAGE2_OPERATIONS))
        self.assertEqual(len(S2.STAGE2_OPERATIONS), 5)
        for _service, action in S2.READ_OPERATIONS.values():
            self.assertTrue(action.startswith("Describe") or action == "LookupEvents", action)

    def test_stage2_health_is_declared_without_operations(self):
        for t in NEW:
            self.assertEqual(MAN.capabilities[t]["health"], (), t)
            self.assertEqual(MAN.capabilities[t]["changes"], (CT,), t)
        self.assertEqual(MAN.capabilities[TG]["relationships"],
                         ("aws.elbv2_describe_target_groups", S2.TARGET_HEALTH_OPERATION))

    def test_adapter_and_profile_lifecycle_tables_agree_and_admit_requested_only(self):
        adapter = {k: frozenset({(t, c, "requested")}) for k, (t, c) in A2.CHANGE_TABLE.items()}
        self.assertEqual(adapter, P.CHANGE_SEMANTICS)
        effects = {e for claims in P.CHANGE_SEMANTICS.values() for _t, _c, e in claims}
        self.assertEqual(effects, {"requested"})

    def test_version_selection_is_exact(self):
        j = job(types=(LB,), mode="scan", skip=("health",))
        with self.assertRaises(ValueError):
            A2.acquire_selected(dict(j.document, adapter_version="0.3.0"), None, None, None)
        with self.assertRaises(ValueError):
            A2.Context(dict(j.document, adapter_version="0.1.0"))
        with self.assertRaises(ValueError):
            A2.acquire_selected({"contract_version": "ca-adapter-protocol/0.4"}, None, None, None)
        clock = T.FakeClock()
        doc = A2.acquire_selected(j.document, T.FixtureTransport(F.fixture(F.responses()), clock), clock,
                                  clock.sleep)
        self.assertEqual(doc["adapter_version"], "0.2.0")

    def test_the_wp4a_path_is_selected_for_adapter_version_0_1_0(self):
        import test_wp4a_aws_protocol_v3 as W
        j = W.job3()
        outs = []
        for fn in (V.acquire, A2.acquire_selected):
            clock = T.FakeClock()
            outs.append(V.encode(fn(j.document, T.FixtureTransport(W.fixture("watch_changes"), clock), clock,
                                    clock.sleep)))
        self.assertEqual(outs[0], outs[1])

    def test_nothing_in_the_runtime_reaches_the_stage2_path(self):
        for path in (REPO / "src/cloud_autopsy/worker").rglob("*.py"):
            if path.parent.name == "aws_adapter":
                continue
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("adapter_stage2", text, path)
            self.assertNotIn("specs_stage2", text, path)
        def users(needle):
            return {p.relative_to(REPO).as_posix() for p in (REPO / "src").rglob("*.py")
                    if needle in p.read_text(encoding="utf-8")}
        # The trusted Stage 2 profile is imported by tests only, and by the B-1 0.4 profile that extends it
        # (extension documented in the relationship-identity record). The Stage 3A profile extends the B-1 profile
        # (extension documented in the Stage 3A record) and is itself imported by tests only.
        self.assertEqual(users("aws_profile_stage2"), {"src/cloud_autopsy/app/aws_profile_v4.py"})
        self.assertEqual(users("aws_profile_v4"), {"src/cloud_autopsy/app/aws_profile_stage3a.py"})
        self.assertEqual(users("aws_profile_stage3a"), set())

    def test_new_product_source_is_ascii(self):
        for rel in ("src/cloud_autopsy/worker/adapters/aws_adapter/adapter_stage2.py",
                    "src/cloud_autopsy/worker/adapters/aws_adapter/specs_stage2.py",
                    "src/cloud_autopsy/worker/adapters/aws_adapter/relationships_stage2.py",
                    "src/cloud_autopsy/app/aws_profile_stage2.py",
                    "src/cloud_autopsy/core/vectors/ca-resource-registry-0.2-aws-stage2.json",
                    "src/cloud_autopsy/core/vectors/aws-ec2-adapter-manifest-0.3-stage2.json"):
            self.assertTrue((REPO / rel).read_bytes().isascii(), rel)


# --------------------------------------------------------------------------------------------- success

class SuccessTests(unittest.TestCase):
    def test_eight_types_are_accepted_with_reviewed_coverage(self):
        acc, doc, _raw, tr = run()
        self.assertEqual(acc.status, "partial")  # CloudTrail changes are never complete; health unsupported
        c = cov(acc)
        for t in ALL:
            self.assertEqual(c[(t, "inventory")], ("complete", "full_scan"), t)
        for t in NEW:
            self.assertEqual(c[(t, "relationships")], ("complete", "full_scan"), t)
            self.assertEqual(c[(t, "health")], ("unsupported", "none"), t)
            self.assertEqual(c[(t, "changes")], ("partial", "query_window"), t)
            self.assertIn((t, "changes", "continuity_gap"), gapset(acc))
        self.assertEqual(c[(INST, "health")], ("complete", "full_scan"))
        self.assertEqual(len(acc.resources), 10)
        self.assertEqual(doc["principals"], [])
        self.assertIn(f"elasticloadbalancing:DescribeTargetHealth?{F.tg_arn()}", tr.requests)

    def test_projections_hold_only_the_reviewed_fields(self):
        _acc, doc, _raw, _tr = run()
        self.assertEqual(natives(doc, LB)[F.lb_arn()], {
            "LoadBalancerArn": F.lb_arn(), "Type": "application", "Scheme": "internet-facing",
            "State": {"Code": "active"}, "VpcId": VPC, "SecurityGroups": [GROUPS[0]],
            "AvailabilityZones": [{"SubnetId": s, "ZoneName": "us-east-1a"} for s in SUBNETS]})
        self.assertEqual(natives(doc, TG)[F.tg_arn()], {
            "TargetGroupArn": F.tg_arn(), "TargetType": "instance", "Protocol": "HTTP", "Port": 80, "VpcId": VPC,
            "LoadBalancerArns": [F.lb_arn()], "Targets": [{"Id": I1, "State": "healthy", "Port": 80}]})
        self.assertEqual(natives(doc, ASG)[F.asg_arn()], {
            "AutoScalingGroupARN": F.asg_arn(), "MinSize": 1, "MaxSize": 3, "DesiredCapacity": 1,
            "Instances": [{"InstanceId": I1, "LifecycleState": "InService", "HealthStatus": "Healthy"}],
            "TargetGroupARNs": [F.tg_arn()], "VPCZoneIdentifier": ",".join(SUBNETS)})
        self.assertEqual(natives(doc, DB)[F.dbi(1)], {
            "DbiResourceId": F.dbi(1), "DBInstanceArn": F.db_arn(), "Engine": "postgres", "EngineVersion": "16.3",
            "DBInstanceClass": "db.t4g.micro", "DBInstanceStatus": "available", "MultiAZ": False,
            "AvailabilityZone": "us-east-1a",
            "DBSubnetGroup": {"VpcId": VPC, "Subnets": [{"SubnetIdentifier": s} for s in SUBNETS]},
            "VpcSecurityGroups": [{"VpcSecurityGroupId": GROUPS[0]}]})

    def test_relationships_are_the_supported_subset_and_host_derived(self):
        _acc, doc, _raw, _tr = run()
        new_edges = {e for e in edges(doc) if e[0] in NEW}
        self.assertEqual(new_edges, {
            (ASG, "has_member", I1), (ASG, "in_subnet", SUBNETS[0]), (ASG, "in_subnet", SUBNETS[1]),
            (LB, "in_vpc", VPC), (LB, "in_subnet", SUBNETS[0]), (LB, "in_subnet", SUBNETS[1]),
            (LB, "uses_security_group", GROUPS[0]), (TG, "in_vpc", VPC), (TG, "has_target", I1),
            (DB, "in_vpc", VPC), (DB, "in_subnet", SUBNETS[0]), (DB, "in_subnet", SUBNETS[1]),
            (DB, "uses_security_group", GROUPS[0])})
        # B-1: no edge targets an ELBv2 resource (an ARN cannot be a relationship target uid)
        self.assertFalse({e for e in edges(doc) if e[1] in ("registers_with", "attached_to")})
        self.assertEqual(doc["relationships"], RL2.derive([(r["type"], r["native"]) for r in doc["resources"]]))

    def test_empty_listings_are_complete_and_empty(self):
        resp = F.responses(lbs=[], tgs=[], asgs=[], dbs=[], health={})
        acc, doc, _raw, tr = run(resp, job(types=NEW, mode="scan", skip=("health",)))
        self.assertEqual(acc.status, "complete")
        self.assertEqual(doc["resources"], [])
        self.assertTrue(all(v == ("complete", "full_scan") for v in cov(acc).values()))
        self.assertFalse(any("DescribeTargetHealth" in r for r in tr.requests))

    def test_a_scan_without_unsupported_capabilities_is_complete(self):
        acc, _doc, _raw, _tr = run(j=job(mode="scan", skip=("health",)))
        self.assertEqual(acc.status, "complete")
        self.assertEqual(acc.gaps, ())

    def test_requested_unsupported_health_keeps_the_result_partial_without_gaps(self):
        acc, _doc, _raw, _tr = run(j=job(types=NEW, mode="scan"))
        self.assertEqual(acc.status, "partial")
        self.assertEqual(acc.gaps, ())
        self.assertEqual({v for (t, cap), v in cov(acc).items() if cap == "health"}, {("unsupported", "none")})

    def test_replay_is_byte_identical(self):
        self.assertEqual(run()[2], run()[2])


# --------------------------------------------------------------------------------------------- pagination

class PaginationTests(unittest.TestCase):
    def test_each_operation_follows_its_own_token_field(self):
        lb2, tg2, asg2 = F.lb_arn("api", 2), F.tg_arn("api-tg", 2), F.asg_arn("api-asg", 2)
        resp = F.responses(health={F.tg_arn(): [F.target(I1)], tg2: [F.target(I2)]})
        resp.update({
            "elasticloadbalancing:DescribeLoadBalancers": [F.ok({"LoadBalancers": [F.load_balancer()],
                                                                 "NextMarker": "m1"})],
            "elasticloadbalancing:DescribeLoadBalancers#m1": [F.ok({"LoadBalancers": [F.load_balancer(lb2)]})],
            "elasticloadbalancing:DescribeTargetGroups": [F.ok({"TargetGroups": [F.target_group()],
                                                                "NextMarker": "m2"})],
            "elasticloadbalancing:DescribeTargetGroups#m2": [F.ok({"TargetGroups": [F.target_group(tg2)]})],
            "autoscaling:DescribeAutoScalingGroups": [F.ok({"AutoScalingGroups": [F.asg()], "NextToken": "t1"})],
            "autoscaling:DescribeAutoScalingGroups#t1": [F.ok({"AutoScalingGroups": [F.asg(asg2)]})],
            "rds:DescribeDBInstances": [F.ok({"DBInstances": [F.db_instance()], "Marker": "r1"})],
            "rds:DescribeDBInstances#r1": [F.ok({"DBInstances": [F.db_instance(F.dbi(2), "billing")]})]})
        acc, doc, _raw, tr = run(resp, job(types=NEW, mode="scan", skip=("health",)))
        self.assertEqual(acc.status, "complete")
        self.assertEqual({t: len(natives(doc, t)) for t in NEW}, {t: 2 for t in NEW})
        for key in ("elasticloadbalancing:DescribeLoadBalancers#m1", "elasticloadbalancing:DescribeTargetGroups#m2",
                    "autoscaling:DescribeAutoScalingGroups#t1", "rds:DescribeDBInstances#r1"):
            self.assertIn(key, tr.requests)

    def test_a_repeated_token_makes_the_listing_unknown(self):
        resp = F.responses()
        resp["rds:DescribeDBInstances"] = [F.ok({"DBInstances": [F.db_instance()], "Marker": "r1"})]
        resp["rds:DescribeDBInstances#r1"] = [F.ok({"DBInstances": [], "Marker": "r1"})]
        acc, doc, _raw, _tr = run(resp, job(types=NEW, mode="scan", skip=("health",)))
        self.assertEqual(cov(acc)[(DB, "inventory")], ("unknown", "none"))
        self.assertIn((DB, "inventory", "invalid_response"), gapset(acc))
        self.assertEqual(natives(doc, DB), {})
        self.assertEqual(cov(acc)[(LB, "inventory")], ("complete", "full_scan"))

    def test_too_many_pages_is_limit_reached(self):
        resp = F.responses()
        resp["autoscaling:DescribeAutoScalingGroups"] = [F.ok({"AutoScalingGroups": [], "NextToken": "p0"})]
        for n in range(A.MAX_PAGES):
            resp[f"autoscaling:DescribeAutoScalingGroups#p{n}"] = [F.ok({"AutoScalingGroups": [],
                                                                          "NextToken": f"p{n + 1}"})]
        acc, _doc, _raw, _tr = run(resp, job(types=(ASG,), mode="scan", skip=("health",)))
        self.assertIn((ASG, "inventory", "limit_reached"), gapset(acc))
        self.assertEqual((acc.status, acc.coverage, acc.resources), ("failed", (), ()))  # nothing was acquired


# --------------------------------------------------------------------------------------------- scope

class ScopeTests(unittest.TestCase):
    SCOPE = S2.Scope("aws", ACCOUNT, REGION)

    def code(self, fn, item):
        try:
            fn(item, self.SCOPE)
        except S.ItemInvalid as exc:
            return exc.code
        return None

    def test_arns_of_another_account_region_or_partition_are_refused(self):
        cases = {F.lb_arn(account=OTHER): "account_mismatch", F.lb_arn(region="eu-west-1"): "region_mismatch",
                 F.lb_arn(partition="aws-cn"): "partition_mismatch"}
        for arn, code in cases.items():
            self.assertEqual(self.code(S2.project_load_balancer, F.load_balancer(arn)), code, arn)
            acc, doc, _raw, _tr = run(F.responses(lbs=[F.load_balancer(arn)]),
                                      job(types=(LB,), mode="scan", skip=("health",)))
            self.assertEqual(natives(doc, LB), {})
            self.assertEqual(cov(acc)[(LB, "inventory")], ("partial", "full_scan"))
            self.assertIn((LB, "inventory", "invalid_response"), gapset(acc))

    def test_referenced_arns_must_be_in_scope_too(self):
        self.assertEqual(self.code(S2.project_target_group, F.target_group(lbs=[F.lb_arn(account=OTHER)])),
                         "account_mismatch")
        self.assertEqual(self.code(S2.project_asg, F.asg(tgs=[F.tg_arn(region="eu-west-1")])), "region_mismatch")
        self.assertEqual(self.code(S2.project_db_instance, F.db_instance(arn=F.db_arn(account=OTHER))),
                         "account_mismatch")

    def test_invalid_identifiers_are_refused(self):
        self.assertEqual(self.code(S2.project_load_balancer,
                                   dict(F.load_balancer(), LoadBalancerArn="arn:aws:elasticloadbalancing:x")),
                         "id_invalid")
        self.assertEqual(self.code(S2.project_db_instance, F.db_instance("db-lowercase")), "id_invalid")
        self.assertEqual(self.code(S2.project_db_instance, dict(F.db_instance(), DbiResourceId=7)), "id_invalid")
        bad_asg = F.asg(arn=f"arn:aws:autoscaling:{REGION}:{ACCOUNT}:autoScalingGroup:nouuid:autoScalingGroupName/a")
        self.assertEqual(self.code(S2.project_asg, bad_asg), "id_invalid")
        self.assertEqual(self.code(S2.project_asg, F.asg(arn=F.asg_arn("has space"))), "id_invalid")
        for value in ([F.lb_arn()], {"a": 1}, None, True, 3):
            self.assertEqual(self.code(S2.project_load_balancer, dict(F.load_balancer(), LoadBalancerArn=value)),
                             "id_invalid")

    def test_names_and_types_must_agree_with_the_arn(self):
        self.assertEqual(self.code(S2.project_load_balancer, F.load_balancer(kind="network")), "field_invalid")
        self.assertEqual(self.code(S2.project_asg, dict(F.asg(), AutoScalingGroupName="other")), "field_invalid")
        self.assertEqual(self.code(S2.project_target_group, dict(F.target_group(), TargetGroupName="x")),
                         "field_invalid")
        self.assertEqual(self.code(S2.project_db_instance, dict(F.db_instance(), DBInstanceIdentifier="x")),
                         "field_invalid")
        self.assertIsNone(self.code(S2.project_db_instance, dict(F.db_instance(), DBInstanceIdentifier="ORDERS")))

    def test_zones_outside_the_region_are_refused(self):
        self.assertEqual(self.code(S2.project_load_balancer, F.load_balancer(zone="eu-west-1a")), "region_mismatch")
        self.assertEqual(self.code(S2.project_db_instance, F.db_instance(zone="eu-west-1a")), "region_mismatch")

    def test_the_host_refuses_an_out_of_scope_arn_and_an_unbound_profile(self):
        j = job(types=(LB,), mode="scan", skip=("health",))
        _acc, doc, _raw, _tr = run(j=j)
        tampered = json.loads(json.dumps(doc))
        native = tampered["resources"][0]["native"]
        native["LoadBalancerArn"] = F.lb_arn(account=OTHER)
        exc = refusal(validate, tampered, j)
        self.assertIsNotNone(exc)
        b = binding()
        exc = refusal(P3.validate_result, doc, j, MAN, REG, b, P.PROFILE)
        self.assertEqual(exc.reason, "binding_inconsistent")
        tampered = json.loads(json.dumps(doc))
        tampered["resources"][0]["native"]["AvailabilityZones"][0]["ZoneName"] = "eu-west-1a"
        self.assertEqual(refusal(validate, tampered, j).code, E.RESULT_FIELD_NOT_ALLOWED)

    def test_the_profile_refuses_a_binding_without_a_valid_scope(self):
        with self.assertRaises(ValueError):
            P.PROFILE.for_binding(I.Binding(TENANT, BINDING_ID, "aws", "aws", (ACCOUNT,), frozenset()))
        with self.assertRaises(ValueError):
            P.PROFILE.for_binding(binding(partition="not a partition"))


# --------------------------------------------------------------------------------------------- responses

class ResponseTests(unittest.TestCase):
    def one(self, key, responses, t, j=None):
        resp = F.responses()
        resp[key] = responses
        return run(resp, j or job(types=NEW, mode="scan", skip=("health",)))

    def test_malformed_bodies_are_invalid_response(self):
        bodies = {"malformed": {"status": 200, "raw": "{\"LoadBalancers\": ["},
                  "duplicate keys": {"status": 200, "raw": "{\"LoadBalancers\": [], \"LoadBalancers\": []}"},
                  "lone surrogate": {"status": 200, "raw": "{\"LoadBalancers\": [], \"x\": \"\\ud800\"}"},
                  "non-finite": {"status": 200, "raw": "{\"LoadBalancers\": [], \"x\": 1e400}"},
                  "NaN": {"status": 200, "raw": "{\"LoadBalancers\": [], \"x\": NaN}"},
                  "missing items": F.ok({"Other": []}), "not an array": F.ok({"LoadBalancers": {}})}
        for name, body in bodies.items():
            acc, doc, _raw, _tr = self.one("elasticloadbalancing:DescribeLoadBalancers", [body], LB)
            self.assertEqual(cov(acc)[(LB, "inventory")], ("unknown", "none"), name)
            self.assertIn((LB, "inventory", "invalid_response"), gapset(acc), name)
            self.assertEqual(cov(acc)[(DB, "inventory")], ("complete", "full_scan"), name)

    def test_items_that_are_not_objects_are_refused(self):
        acc, doc, _raw, _tr = self.one("rds:DescribeDBInstances",
                                       [F.ok({"DBInstances": ["x", 1, None, F.db_instance()]})], DB)
        self.assertEqual(len(natives(doc, DB)), 1)
        self.assertEqual(cov(acc)[(DB, "inventory")], ("partial", "full_scan"))

    def test_denial_is_permission_denied_and_never_retried(self):
        acc, doc, _raw, tr = self.one("rds:DescribeDBInstances", [F.err(403, "AccessDenied")] * 4, DB)
        self.assertEqual(cov(acc)[(DB, "inventory")], ("unknown", "none"))
        self.assertIn((DB, "inventory", "permission_denied"), gapset(acc))
        self.assertEqual(tr.requests.count("rds:DescribeDBInstances"), 1)
        self.assertEqual(cov(acc)[(ASG, "inventory")], ("complete", "full_scan"))

    def test_documented_throttling_is_retried_then_succeeds(self):
        # ThrottlingException is documented for ELB, RDS and Auto Scaling; HTTP 400 is the Auto Scaling common
        # error status. The fixture's status, code and Retry-After header are a synthetic SDK-shaped rendering.
        acc, doc, _raw, tr = self.one("autoscaling:DescribeAutoScalingGroups",
                                      [F.err(400, "ThrottlingException", {"Retry-After": "2"}),
                                       F.ok({"AutoScalingGroups": [F.asg()]})], ASG)
        self.assertEqual(cov(acc)[(ASG, "inventory")], ("complete", "full_scan"))
        self.assertEqual(tr.requests.count("autoscaling:DescribeAutoScalingGroups"), 2)
        self.assertEqual(doc["diagnostics"]["retry_after_ms"], 2000)

    def test_retry_exhaustion_is_throttled(self):
        for key, t in (("elasticloadbalancing:DescribeTargetGroups", TG), ("rds:DescribeDBInstances", DB)):
            acc, _doc, _raw, tr = self.one(key, [F.err(400, "ThrottlingException")] * A.MAX_ATTEMPTS, t)
            self.assertIn((t, "inventory", "throttled"), gapset(acc))
            self.assertEqual(tr.requests.count(key), A.MAX_ATTEMPTS)

    def test_server_errors_are_api_unavailable(self):
        acc, _doc, _raw, _tr = self.one("elasticloadbalancing:DescribeLoadBalancers",
                                        [F.err(503, "ServiceUnavailable")] * A.MAX_ATTEMPTS, LB)
        self.assertIn((LB, "inventory", "api_unavailable"), gapset(acc))

    def test_the_runtime_budget_ends_acquisition_with_timeout(self):
        resp = F.responses()
        resp["elasticloadbalancing:DescribeLoadBalancers"] = [F.err(400, "ThrottlingException",
                                                                    {"Retry-After": "30"})] * 4
        limits = dict(LIMITS, max_runtime_ms=20_000)
        acc, _doc, _raw, _tr = run(resp, job(types=NEW, mode="scan", skip=("health",), limits=limits))
        reasons = {r for t, cap, r in gapset(acc)}
        self.assertTrue({"timeout", "throttled"} & reasons)
        self.assertNotEqual(acc.status, "complete")

    def test_the_resource_limit_is_limit_reached(self):
        acc, doc, _raw, _tr = run(j=job(types=NEW, mode="scan", skip=("health",),
                                        limits=dict(LIMITS, max_resources=2)))
        self.assertEqual(len(doc["resources"]), 2)
        self.assertTrue({(t, "inventory", "limit_reached") for t in NEW} & gapset(acc))
        self.assertNotEqual(acc.status, "complete")

    def test_the_output_byte_limit_drops_events_then_fails(self):
        events = [F.event(guid(n), F.ELB, "ModifyTargetGroup", resources=[(TG_T, F.tg_arn())]) for n in range(1, 40)]
        j = job(types=(TG,), skip=("health",))
        full = run(F.responses(events=events), j)[1]
        size = len(A2.encode(full))
        j_small = job(types=(TG,), skip=("health",), limits=dict(LIMITS, max_output_bytes=size - 200))
        acc, doc, _raw, _tr = run(F.responses(events=events), j_small)
        self.assertEqual((doc["events"], doc["changes"]), ([], []))
        self.assertEqual(cov(acc)[(TG, "changes")], ("unknown", "none"))
        failed = A2.encode(V.failed(j.document, A2.Context(j.document), "limit_reached"))
        j_tiny = job(types=(TG,), skip=("health",), limits=dict(LIMITS, max_output_bytes=len(failed) + 40))
        acc, doc, _raw, _tr = run(F.responses(events=events), j_tiny)
        self.assertEqual(acc.status, "failed")
        self.assertIn((None, None, "limit_reached"), gapset(acc))


# --------------------------------------------------------------------------------------------- states

class StateTests(unittest.TestCase):
    SCOPE = S2.Scope("aws", ACCOUNT, REGION)

    def code(self, fn, item):
        try:
            fn(item, self.SCOPE)
        except S.ItemInvalid as exc:
            return exc.code
        return None

    def test_documented_load_balancer_states_are_metadata_not_health(self):
        for state in S2.LB_STATES:
            acc, doc, _raw, _tr = run(F.responses(lbs=[F.load_balancer(state=state)]), job(types=(LB,), mode="scan"))
            self.assertEqual(natives(doc, LB)[F.lb_arn()]["State"], {"Code": state})
            self.assertEqual(cov(acc)[(LB, "health")], ("unsupported", "none"))

    def test_unknown_enumerations_refuse_the_item(self):
        self.assertEqual(self.code(S2.project_load_balancer, F.load_balancer(state="migrating")), "state_unknown")
        self.assertEqual(self.code(S2.project_db_instance, F.db_instance(status="frobnicating")), "state_unknown")
        self.assertEqual(self.code(S2.project_asg, F.asg(members=((I1, "Hovering", "Healthy"),))), "state_unknown")
        self.assertEqual(self.code(S2.project_asg, F.asg(members=((I1, "InService", "Degraded"),))), "state_unknown")
        self.assertEqual(self.code(S2.project_load_balancer, dict(F.load_balancer(), Scheme="public")),
                         "field_invalid")
        self.assertEqual(self.code(S2.project_target_group, F.target_group(target_type="container")),
                         "field_invalid")
        acc, doc, _raw, _tr = run(F.responses(dbs=[F.db_instance(status="frobnicating")]),
                                  job(types=(DB,), mode="scan", skip=("health",)))
        self.assertEqual(natives(doc, DB), {})
        self.assertIn((DB, "inventory", "invalid_response"), gapset(acc))

    def test_every_documented_rds_status_is_accepted(self):
        self.assertEqual(len(S2.RDS_STATUSES), 35)
        for status in S2.RDS_STATUSES:
            self.assertIsNone(self.code(S2.project_db_instance, F.db_instance(status=status)), status)

    def test_target_health_states_and_reasons_follow_the_reference(self):
        accepted = [("healthy", None), ("initial", "Elb.RegistrationInProgress"), ("unhealthy", "Target.Timeout"),
                    ("unused", "Target.NotRegistered"), ("draining", "Target.DeregistrationInProgress"),
                    ("unavailable", "Target.HealthCheckDisabled"), ("unhealthy.draining", None)]
        for state, reason in accepted:
            self.assertEqual(S2.project_target(F.target(I1, state, reason))["State"], state)
        refused = [("warming", None), ("healthy", "Target.Timeout"), ("unused", "Elb.InitialHealthChecking"),
                   ("initial", "Made.Up")]
        for state, reason in refused:
            with self.assertRaises(S.ItemInvalid, msg=(state, reason)):
                S2.project_target(F.target(I1, state, reason))

    def test_an_unknown_target_state_withholds_that_target(self):
        health = {F.tg_arn(): [F.target(I1), F.target(I2, "warming")]}
        acc, doc, _raw, _tr = run(F.responses(health=health), job(types=(TG,), mode="scan", skip=("health",)))
        self.assertEqual([t["Id"] for t in natives(doc, TG)[F.tg_arn()]["Targets"]], [I1])
        self.assertEqual(cov(acc)[(TG, "relationships")], ("partial", "full_scan"))
        self.assertIn((TG, "relationships", "invalid_response"), gapset(acc))
        self.assertEqual(cov(acc)[(TG, "inventory")], ("complete", "full_scan"))


# --------------------------------------------------------------------------------------------- RDS identity

def rds_job(skip=("health",)):
    return job(types=(DB,), skip=skip)


def rds_event(n, name, response=None, resources=((DB_T, "orders"),), **kw):
    return F.event(guid(n), F.RDS, name, resources=list(resources), response=response, **kw)


class RdsIdentityTests(unittest.TestCase):
    def identity(self, acc):
        return {o.native["DbiResourceId"]: o.identity.key() for o in acc.resources if o.type_key == DB}

    def test_rename_keeps_the_identity_and_changes_the_alias(self):
        before = run(F.responses(dbs=[F.db_instance(F.dbi(1), "orders")]), rds_job())[0]
        after = run(F.responses(dbs=[F.db_instance(F.dbi(1), "orders-v2")]), rds_job())[0]
        self.assertEqual(self.identity(before), self.identity(after))
        arns = [o.attributes["db_instance_arn"] for acc in (before, after) for o in acc.resources]
        self.assertEqual(arns, [F.db_arn("orders"), F.db_arn("orders-v2")])

    def test_recreation_with_the_same_name_and_arn_is_a_different_resource(self):
        first = run(F.responses(dbs=[F.db_instance(F.dbi(1), "orders")]), rds_job())[0]
        again = run(F.responses(dbs=[F.db_instance(F.dbi(2), "orders")]), rds_job())[0]
        self.assertNotEqual(set(self.identity(first).values()), set(self.identity(again).values()))

    def test_an_event_binds_only_through_the_stated_immutable_id(self):
        ev = rds_event(1, "ModifyDBInstance", {"dbiResourceId": F.dbi(1), "dBInstanceArn": F.db_arn()})
        acc, doc, _raw, _tr = run(F.responses(events=[ev]), rds_job())
        self.assertEqual(changes(doc), [(DB, "modified", "requested", F.dbi(1))])

    def test_rename_event_binds_to_the_same_identity(self):
        ev = rds_event(1, "ModifyDBInstance", {"dbiResourceId": F.dbi(1), "dBInstanceArn": F.db_arn("orders-v2")},
                       resources=((DB_T, F.db_arn("orders")),))
        acc, doc, _raw, _tr = run(F.responses(events=[ev]), rds_job())
        self.assertEqual(changes(doc), [(DB, "modified", "requested", F.dbi(1))])

    def test_name_or_arn_only_events_are_kept_without_change(self):
        events = [rds_event(1, "RebootDBInstance"), rds_event(2, "StopDBInstance", resources=((DB_T, F.db_arn()),)),
                  rds_event(3, "ModifyDBInstance", {"dBInstanceArn": F.db_arn()}),
                  rds_event(4, "ModifyDBInstance", {"dbiResourceId": F.dbi(1)})]  # no scope assertion
        acc, doc, _raw, _tr = run(F.responses(events=events), rds_job())
        self.assertEqual(len(doc["events"]), 4)
        self.assertEqual(doc["changes"], [])
        self.assertEqual(doc["refusals"]["event_unresolved"], 0)  # kept, not withheld
        ctx = ctx_for(rds_job())
        refs = A2.project_event(events[0], ctx)["content"][5]
        self.assertEqual(refs, ((DB, (), (), (), 1),))

    def test_a_reused_arn_never_binds_a_historical_event_to_the_new_instance(self):
        dbs = [F.db_instance(F.dbi(2), "orders")]  # recreated: same name and ARN, new DbiResourceId
        events = [rds_event(1, "DeleteDBInstance", {"dbiResourceId": F.dbi(1), "dBInstanceArn": F.db_arn()}),
                  rds_event(2, "ModifyDBInstance", resources=((DB_T, F.db_arn()),))]
        acc, doc, _raw, _tr = run(F.responses(dbs=dbs, events=events), rds_job())
        self.assertEqual(changes(doc), [(DB, "deleted", "requested", F.dbi(1))])
        self.assertNotIn(F.dbi(2), json.dumps(doc["changes"]))

    def test_conflicting_scope_assertions_contest_the_binding(self):
        foreign = rds_event(1, "ModifyDBInstance", {"dbiResourceId": F.dbi(1),
                                                    "dBInstanceArn": F.db_arn(account=OTHER)})
        contested = rds_event(2, "ModifyDBInstance", {"dbiResourceId": F.dbi(1), "dBInstanceArn": F.db_arn()},
                              resources=((DB_T, F.db_arn(account=OTHER)),))
        acc, doc, _raw, _tr = run(F.responses(events=[foreign, contested]), rds_job())
        self.assertEqual(doc["changes"], [])
        self.assertEqual(doc["refusals"]["event_resource_out_of_scope"], 2)
        self.assertIn((DB, "changes", "invalid_response"), gapset(acc))
        self.assertEqual(len(doc["events"]), 2)

    def test_conflicting_deliveries_of_one_event_are_withheld(self):
        a = rds_event(1, "ModifyDBInstance", {"dbiResourceId": F.dbi(1), "dBInstanceArn": F.db_arn()})
        b = rds_event(1, "ModifyDBInstance", {"dbiResourceId": F.dbi(2), "dBInstanceArn": F.db_arn()})
        acc, doc, _raw, _tr = run(F.responses(events=[a, b]), rds_job())
        self.assertEqual((doc["events"], doc["changes"]), ([], []))
        self.assertEqual(doc["refusals"]["event_conflicting_duplicate"], 2)

    def test_a_malformed_stated_id_refuses_the_event(self):
        ev = rds_event(1, "ModifyDBInstance", {"dbiResourceId": "orders", "dBInstanceArn": F.db_arn()})
        acc, doc, _raw, _tr = run(F.responses(events=[ev]), rds_job())
        self.assertEqual(doc["events"], [])
        self.assertEqual(doc["refusals"]["event_record_inconsistent"], 1)

    def test_a_name_matching_a_listed_instance_is_not_evidence(self):
        ev = rds_event(1, "DeleteDBInstance", resources=((DB_T, "orders"), (DB_T, F.db_arn())))
        acc, doc, _raw, _tr = run(F.responses(events=[ev]), rds_job())
        self.assertEqual(doc["changes"], [])
        self.assertIn(F.dbi(1), natives(doc, DB))


# --------------------------------------------------------------------------------------------- engines

class EngineTests(unittest.TestCase):
    SCOPE = S2.Scope("aws", ACCOUNT, REGION)

    def code(self, engine):
        try:
            S2.project_db_instance(F.db_instance(engine=engine), self.SCOPE)
        except S.ItemInvalid as exc:
            return exc.code
        return None

    def test_the_official_allowlist_is_accepted(self):
        self.assertEqual(set(S2.ENGINES), {"mysql", "postgres", "mariadb", "oracle-ee", "oracle-ee-cdb", "oracle-se2",
                                           "oracle-se2-cdb", "sqlserver-ee", "sqlserver-se", "sqlserver-ex",
                                           "sqlserver-web", "sqlserver-dev-ee", "db2-ae", "db2-ce", "db2-se"})
        for engine in S2.ENGINES:
            self.assertIsNone(self.code(engine), engine)

    def test_excluded_and_unknown_engines_are_never_projected(self):
        for engine in ("aurora-mysql", "aurora-postgresql", "aurora", "custom-oracle-ee", "custom-sqlserver-se",
                       "neptune", "docdb"):
            self.assertEqual(self.code(engine), "engine_excluded", engine)
        for engine in ("mysql-turbo", "Postgres", "", "postgresql", "oracle", "sqlserver", "db2"):
            self.assertEqual(self.code(engine), "engine_unknown", engine)
        self.assertEqual(self.code(None), "engine_unknown")

    def test_an_excluded_engine_makes_inventory_partial_as_unsupported(self):
        dbs = [F.db_instance(), F.db_instance(F.dbi(2), "graph", engine="neptune"),
               F.db_instance(F.dbi(3), "clustered", engine="aurora-postgresql")]
        acc, doc, _raw, _tr = run(F.responses(dbs=dbs), rds_job())
        self.assertEqual(set(natives(doc, DB)), {F.dbi(1)})
        self.assertEqual(cov(acc)[(DB, "inventory")], ("partial", "full_scan"))
        self.assertIn((DB, "inventory", "resource_type_unsupported"), gapset(acc))
        self.assertNotIn((DB, "inventory", "invalid_response"), gapset(acc))

    def test_the_host_refuses_an_engine_outside_the_allowlist(self):
        j = rds_job()
        _acc, doc, _raw, _tr = run(j=j)
        tampered = json.loads(json.dumps(doc))
        next(r for r in tampered["resources"] if r["type"] == DB)["native"]["Engine"] = "aurora-mysql"
        self.assertEqual(refusal(validate, tampered, j).code, E.RESULT_FIELD_NOT_ALLOWED)


# --------------------------------------------------------------------------------------------- target groups

class TargetGroupTests(unittest.TestCase):
    def tg_job(self):
        return job(types=(TG,), mode="scan", skip=("health",))

    def test_non_instance_target_groups_withhold_targets(self):
        for kind in ("ip", "lambda", "alb"):
            tg = F.target_group(target_type=kind, protocol=None if kind == "lambda" else "HTTP",
                                vpc=None if kind == "lambda" else VPC)
            acc, doc, raw, tr = run(F.responses(tgs=[tg], health={}), self.tg_job())
            native = natives(doc, TG)[F.tg_arn()]
            self.assertNotIn("Targets", native, kind)
            self.assertEqual(native["TargetType"], kind)
            self.assertFalse(any("DescribeTargetHealth" in r for r in tr.requests), kind)
            self.assertEqual(cov(acc)[(TG, "inventory")], ("complete", "full_scan"), kind)
            self.assertEqual(cov(acc)[(TG, "relationships")], ("partial", "full_scan"), kind)
            self.assertIn((TG, "relationships", "resource_type_unsupported"), gapset(acc), kind)

    def test_ip_targets_in_an_instance_group_are_withheld(self):
        health = {F.tg_arn(): [F.target(I1), F.target("198.51.100.78")]}
        acc, doc, raw, _tr = run(F.responses(health=health), self.tg_job())
        self.assertEqual([t["Id"] for t in natives(doc, TG)[F.tg_arn()]["Targets"]], [I1])
        self.assertNotIn(b"198.51.100.78", raw)
        self.assertIn((TG, "relationships", "invalid_response"), gapset(acc))

    def test_failed_or_denied_health_queries_affect_only_relationships(self):
        for responses, reason in (((F.err(500, "HealthUnavailable"),) * A.MAX_ATTEMPTS, "api_unavailable"),
                                  ((F.err(403, "AccessDenied"),), "permission_denied"),
                                  ((F.err(400, "ThrottlingException"),) * A.MAX_ATTEMPTS, "throttled")):
            acc, doc, _raw, _tr = run(F.responses(health={F.tg_arn(): responses}), self.tg_job())
            self.assertNotIn("Targets", natives(doc, TG)[F.tg_arn()], reason)
            self.assertEqual(cov(acc)[(TG, "relationships")], ("partial", "full_scan"), reason)
            self.assertIn((TG, "relationships", reason), gapset(acc), reason)
            self.assertEqual(cov(acc)[(TG, "inventory")], ("complete", "full_scan"), reason)
            self.assertNotIn((TG, "has_target", I1), edges(doc))

    def test_the_documented_call_bound_skips_further_groups(self):
        tgs = [F.target_group(), F.target_group(F.tg_arn("api-tg", 2))]
        with mock.patch.object(A2, "MAX_HEALTH_CALLS", 1):
            acc, doc, _raw, tr = run(F.responses(tgs=tgs), self.tg_job())
        self.assertEqual(sum("DescribeTargetHealth" in r for r in tr.requests), 1)
        self.assertEqual(sum("Targets" in n for n in natives(doc, TG).values()), 1)
        self.assertIn((TG, "relationships", "limit_reached"), gapset(acc))
        self.assertEqual(A2.MAX_HEALTH_CALLS, 50)

    def test_an_observed_empty_instance_group_is_complete(self):
        acc, doc, _raw, _tr = run(F.responses(health={F.tg_arn(): []}), self.tg_job())
        self.assertEqual(natives(doc, TG)[F.tg_arn()]["Targets"], [])
        self.assertEqual(cov(acc)[(TG, "relationships")], ("complete", "full_scan"))

    def test_duplicate_and_conflicting_target_entries(self):
        same = {F.tg_arn(): [F.target(I1), F.target(I1)]}
        acc, doc, _raw, _tr = run(F.responses(health=same), self.tg_job())
        self.assertEqual(len(natives(doc, TG)[F.tg_arn()]["Targets"]), 1)
        self.assertEqual(doc["diagnostics"]["duplicates"], 1)
        conflict = {F.tg_arn(): [F.target(I1), F.target(I1, "unhealthy", "Target.Timeout")]}
        acc, doc, _raw, _tr = run(F.responses(health=conflict), self.tg_job())
        self.assertEqual(natives(doc, TG)[F.tg_arn()]["Targets"], [])
        self.assertIn((TG, "relationships", "invalid_response"), gapset(acc))

    def test_no_health_call_without_requested_relationships(self):
        acc, doc, _raw, tr = run(j=job(types=(TG,), mode="scan", skip=("health", "relationships")))
        self.assertFalse(any("DescribeTargetHealth" in r for r in tr.requests))
        self.assertNotIn("Targets", natives(doc, TG)[F.tg_arn()])

    def test_the_host_refuses_targets_on_a_non_instance_group(self):
        j = self.tg_job()
        _acc, doc, _raw, _tr = run(F.responses(tgs=[F.target_group(target_type="ip")], health={}), j)
        tampered = json.loads(json.dumps(doc))
        tampered["resources"][0]["native"]["Targets"] = [{"Id": I1, "State": "healthy"}]
        self.assertEqual(refusal(validate, tampered, j).code, E.RESULT_FIELD_NOT_ALLOWED)


# --------------------------------------------------------------------------------------------- B-2 correction

def forge_complete(doc, units=((TG, "relationships"),)):
    """The B-2 forgery: claim ``complete`` for the given units, drop their gaps and restate the status."""
    forged = json.loads(json.dumps(doc))
    for c in forged["coverage"]:
        if (c["type"], c["capability"]) in units:
            c["outcome"], c["basis"] = "complete", "full_scan"
    forged["gaps"] = [g for g in forged["gaps"] if (g["type"], g["capability"]) not in units]
    statuses = {c["outcome"] for c in forged["coverage"]}
    forged["status"] = "complete" if statuses == {"complete"} and not forged["gaps"] else "partial"
    return forged


class B2CorrectionTests(unittest.TestCase):
    """B-2 (Stage 2 security GO): a complete target-group relationships claim is refused when the accepted evidence
    shows that member discovery was incomplete. Three classes of case are separated:

    * host-refusable: the received projection itself contradicts the claim (non-instance type, missing ``Targets``,
      a list at the bound, contradictory entries, malformed records, missing operation authorization);
    * adapter-assertion only: an adapter that withholds a target and drops its gap leaves a well-formed list, which
      the host cannot tell from a full one (withheld, conflicting or malformed provider entries);
    * future evidence boundary: proving that a well-formed list is the provider's whole answer (no omission, no
      fabrication) needs independently verified acquisition; ``coverage_verified`` stays false.
    """

    def tg_job(self):
        return job(types=(TG,), mode="scan", skip=("health",))

    def refused(self, doc, j=None):
        exc = refusal(validate, doc, j or self.tg_job())
        self.assertIsNotNone(exc, "the forged complete claim was accepted")
        return exc

    def assert_b2_refusal(self, doc, j=None):
        exc = self.refused(doc, j)
        self.assertEqual((exc.code, exc.reason), (E.RESULT_INVALID, "coverage_outcome_invalid"))
        self.assertIn("incomplete relationship evidence", str(exc))

    def test_01_02_03_non_instance_groups_cannot_claim_complete(self):
        for kind in ("ip", "lambda", "alb"):
            tg = F.target_group(target_type=kind, protocol=None if kind == "lambda" else "HTTP",
                                vpc=None if kind == "lambda" else VPC)
            acc, doc, _raw, _tr = run(F.responses(tgs=[tg], health={}), self.tg_job())
            self.assertEqual(cov(acc)[(TG, "relationships")], ("partial", "full_scan"), kind)  # truthful claim kept
            self.assert_b2_refusal(forge_complete(doc))

    def test_04_instance_group_without_member_evidence(self):
        _acc, doc, _raw, _tr = run(j=self.tg_job())
        forged = forge_complete(doc)
        del forged["resources"][0]["native"]["Targets"]
        self.assertEqual(self.refused(forged).code, E.RELATIONSHIP_REJECTED)  # its edge no longer derives
        forged["relationships"] = [e for e in forged["relationships"] if e["name"] != "has_target"]
        self.assert_b2_refusal(forged)
        partial = json.loads(json.dumps(doc))
        del partial["resources"][0]["native"]["Targets"]
        partial["relationships"] = [e for e in partial["relationships"] if e["name"] != "has_target"]
        for c in partial["coverage"]:
            if c["capability"] == "relationships":
                c["outcome"] = "partial"
        partial["gaps"].append({"type": TG, "sub_scope": None, "capability": "relationships",
                                "reason": "permission_denied"})
        partial["status"] = "partial"
        self.assertIsNone(refusal(validate, partial, self.tg_job()))  # the same evidence, claimed truthfully

    def test_05_failed_target_health_then_forged_completeness(self):
        for responses in ((F.err(403, "AccessDenied"),), (F.err(500, "HealthUnavailable"),) * A.MAX_ATTEMPTS,
                          (F.err(400, "ThrottlingException"),) * A.MAX_ATTEMPTS):
            _acc, doc, _raw, _tr = run(F.responses(health={F.tg_arn(): responses}), self.tg_job())
            self.assertNotIn("Targets", doc["resources"][0]["native"])
            self.assert_b2_refusal(forge_complete(doc))

    def test_06_call_cap_exhaustion(self):
        tgs = [F.target_group(), F.target_group(F.tg_arn("api-tg", 2))]
        with mock.patch.object(A2, "MAX_HEALTH_CALLS", 1):
            acc, doc, _raw, _tr = run(F.responses(tgs=tgs), self.tg_job())
        self.assertIn((TG, "relationships", "limit_reached"), gapset(acc))
        self.assert_b2_refusal(forge_complete(doc))

    def test_07_malformed_target_records(self):
        # host-refusable: a malformed record in the accepted projection fails the allowlist
        _acc, doc, _raw, _tr = run(j=self.tg_job())
        for bad in ({"Id": "10.0.1.10", "State": "healthy"}, {"Id": I1, "State": "warming"},
                    {"Id": I1, "State": "healthy", "Description": "x"}, {"State": "healthy"}, "i-0123"):
            forged = forge_complete(doc)
            forged["resources"][0]["native"]["Targets"] = [bad]
            self.assertEqual(self.refused(forged).code, E.RESULT_FIELD_NOT_ALLOWED, bad)
        # adapter-assertion only: a malformed provider entry withheld by the adapter leaves a well-formed list
        health = {F.tg_arn(): [F.target(I1), {"Target": {"Id": 7}, "TargetHealth": {"State": "healthy"}}]}
        acc, doc, _raw, _tr = run(F.responses(health=health), self.tg_job())
        self.assertIn((TG, "relationships", "invalid_response"), gapset(acc))
        self.assertIsNone(refusal(validate, forge_complete(doc), self.tg_job()))

    def test_08_withheld_or_conflicting_targets(self):
        # host-refusable: contradictory readings for one (Id, Port) in the accepted projection
        _acc, doc, _raw, _tr = run(j=self.tg_job())
        forged = forge_complete(doc)
        forged["resources"][0]["native"]["Targets"] = [{"Id": I1, "State": "healthy", "Port": 80},
                                                       {"Id": I1, "State": "unhealthy", "Port": 80}]
        self.assert_b2_refusal(forged)
        # one instance on two ports is not a contradiction
        legit = json.loads(json.dumps(doc))
        legit["resources"][0]["native"]["Targets"] = [{"Id": I1, "State": "healthy", "Port": 80},
                                                      {"Id": I1, "State": "healthy", "Port": 8080}]
        self.assertIsNone(refusal(validate, legit, self.tg_job()))
        # adapter-assertion only: withheld (IP) and conflicting entries are dropped by the adapter with a gap;
        # a forger that also drops the gap leaves a list the host cannot tell from a full one
        for health in ({F.tg_arn(): [F.target(I1), F.target("198.51.100.78")]},
                       {F.tg_arn(): [F.target(I1), F.target(I2), F.target(I2, "unhealthy", "Target.Timeout")]}):
            acc, doc, _raw, _tr = run(F.responses(health=health), self.tg_job())
            self.assertIn((TG, "relationships", "invalid_response"), gapset(acc))
            self.assertEqual([t["Id"] for t in doc["resources"][0]["native"]["Targets"]], [I1])
            self.assertIsNone(refusal(validate, forge_complete(doc), self.tg_job()))

    def test_09_truncated_membership(self):
        health = {F.tg_arn(): [F.target(I1), F.target(I2), F.target("i-0c000000000000003")]}
        with mock.patch.object(S2, "MAX_TARGETS", 2):
            acc, doc, _raw, _tr = run(F.responses(health=health), self.tg_job())
            self.assertEqual(len(doc["resources"][0]["native"]["Targets"]), 2)
            self.assertIn((TG, "relationships", "limit_reached"), gapset(acc))
            self.assert_b2_refusal(forge_complete(doc))
            # a list exactly at the bound cannot be told from a truncated one: fail closed, truthfully
            acc, doc, _raw, _tr = run(F.responses(health={F.tg_arn(): [F.target(I1), F.target(I2)]}), self.tg_job())
            self.assertEqual(cov(acc)[(TG, "relationships")], ("partial", "full_scan"))
            self.assertIn((TG, "relationships", "limit_reached"), gapset(acc))
            self.assert_b2_refusal(forge_complete(doc))
        self.assertEqual(S2.MAX_TARGETS, 1000)

    def test_10_observed_empty_instance_group_is_complete(self):
        acc, doc, _raw, _tr = run(F.responses(health={F.tg_arn(): []}), self.tg_job())
        self.assertEqual(doc["resources"][0]["native"]["Targets"], [])
        self.assertEqual(cov(acc)[(TG, "relationships")], ("complete", "full_scan"))
        self.assertEqual(acc.status, "complete")
        self.assertFalse(acc.coverage_verified)

    def test_11_fully_observed_instance_group_is_complete(self):
        acc, doc, _raw, _tr = run(F.responses(health={F.tg_arn(): [F.target(I1), F.target(I2)]}), self.tg_job())
        self.assertEqual(cov(acc)[(TG, "relationships")], ("complete", "full_scan"))
        self.assertEqual({e for e in edges(doc) if e[1] == "has_target"},
                         {(TG, "has_target", I1), (TG, "has_target", I2)})
        self.assertFalse(acc.coverage_verified)

    def test_12_13_mixed_groups_keep_valid_partial_edges(self):
        ok, ip, denied = F.tg_arn("ok-tg", 1), F.tg_arn("ip-tg", 2), F.tg_arn("dn-tg", 3)
        tgs = [F.target_group(ok), F.target_group(ip, target_type="ip"), F.target_group(denied)]
        health = {ok: [F.target(I1)], denied: (F.err(403, "AccessDenied"),)}
        acc, doc, _raw, _tr = run(F.responses(tgs=tgs, health=health), self.tg_job())
        self.assertEqual(cov(acc)[(TG, "relationships")], ("partial", "full_scan"))
        self.assertTrue({(TG, "relationships", "resource_type_unsupported"),
                         (TG, "relationships", "permission_denied")} <= gapset(acc))
        self.assertIn((TG, "has_target", I1), edges(doc))
        self.assertEqual(len([e for e in acc.relationships if e.name == "has_target"]), 1)  # kept by the host
        self.assertEqual(len([e for e in acc.relationships if e.name == "in_vpc"]), 3)
        self.assert_b2_refusal(forge_complete(doc))

    def test_14_missing_operation_authorization(self):
        b = binding()
        caps = [{"type": TG, "capability": "inventory"}, {"type": TG, "capability": "relationships"}]
        j = P3.authorize_job(MAN, REG, b, JOB_ID, [TG], ["aws.elbv2_describe_target_groups"], caps, (), None,
                             acquisition_scope="cluster", mode="scan", watch_window_ms=0,
                             grant=P2.ClusterGrant(b.tenant_id, b.binding_id, frozenset({TG})), time_window=None)
        with self.assertRaises(ValueError):
            A2.Context(j.document)  # the adapter does not run without DescribeTargetHealth
        _acc, doc, _raw, _tr = run(F.responses(health={F.tg_arn(): []}), self.tg_job())
        forged = forge_complete(doc)
        forged["resources"][0]["native"]["Targets"] = []
        forged["job_id"] = j.document["job_id"]
        exc = refusal(validate, forged, j)
        self.assertIsNotNone(exc)
        self.assertEqual(exc.reason, "coverage_outcome_invalid")
        self.assertIn("every required operation", str(exc))

    def test_the_predicate_preserves_existing_profiles_and_other_types(self):
        self.assertTrue(P3.ProviderProfileV3().relationships_observed(INST, {}))  # increment-1 rule unchanged
        self.assertTrue(AV.PROFILE.relationships_observed(INST, {"InstanceId": I1}))
        profile = P.PROFILE.for_binding(binding())
        _acc, doc, _raw, _tr = run()
        for r in doc["resources"]:
            expected = r["type"] != TG or "Targets" in r["native"]
            self.assertEqual(profile.relationships_observed(r["type"], r["native"]), expected, r["type"])

    def test_coverage_is_never_marked_verified(self):
        for _name, resp, j in scenarios():
            self.assertFalse(run(resp, j)[0].coverage_verified)


# --------------------------------------------------------------------------------------------- auto scaling

class AutoScalingTests(unittest.TestCase):
    SCOPE = S2.Scope("aws", ACCOUNT, REGION)

    def test_group_health_is_unsupported_and_never_derived(self):
        members = ((I1, "InService", "Unhealthy"), (I2, "Terminating", "Healthy"))
        acc, doc, _raw, _tr = run(F.responses(asgs=[F.asg(members=members, sizes=(2, 4, 2))]),
                                  job(types=(ASG,), mode="scan"))
        self.assertEqual(cov(acc)[(ASG, "health")], ("unsupported", "none"))
        native = natives(doc, ASG)[F.asg_arn()]
        self.assertEqual([m["HealthStatus"] for m in native["Instances"]], ["Unhealthy", "Healthy"])
        self.assertNotIn("Status", native)

    def test_capacity_bounds(self):
        for sizes in ((3, 1, 2), (1, 3, 4), (-1, 3, 1), (1, 3, True), (1, 100_001, 1)):
            with self.assertRaises(S.ItemInvalid, msg=sizes):
                S2.project_asg(F.asg(sizes=sizes), self.SCOPE)

    def test_target_group_associations_are_attributes_not_edges(self):
        acc, doc, _raw, _tr = run(j=job(types=(ASG,), mode="scan", skip=("health",)))
        self.assertEqual(natives(doc, ASG)[F.asg_arn()]["TargetGroupARNs"], [F.tg_arn()])
        self.assertEqual({e[1] for e in edges(doc)}, {"has_member", "in_subnet"})
        self.assertEqual(cov(acc)[(ASG, "relationships")], ("complete", "full_scan"))

    def test_duplicate_members_and_invalid_subnets_are_refused(self):
        with self.assertRaises(S.ItemInvalid):
            S2.project_asg(F.asg(members=((I1, "InService", "Healthy"), (I1, "InService", "Healthy"))), self.SCOPE)
        with self.assertRaises(S.ItemInvalid):
            S2.project_asg(dict(F.asg(), VPCZoneIdentifier="subnet-0b000001,not-a-subnet"), self.SCOPE)


# --------------------------------------------------------------------------------------------- events

def elb_event(n, name, arns=(F.lb_arn(),), kind=LB_T, **kw):
    return F.event(guid(n), F.ELB, name, resources=[(kind, a) for a in arns], **kw)


class EventTests(unittest.TestCase):
    def test_accepted_calls_support_requested_changes_only(self):
        events = [elb_event(1, "CreateLoadBalancer"), elb_event(2, "DeleteLoadBalancer"),
                  elb_event(3, "SetSubnets"), elb_event(4, "DeleteTargetGroup", (F.tg_arn(),), TG_T),
                  F.event(guid(5), F.AUTOSCALING, "DeleteAutoScalingGroup", resources=[(ASG_T, "web-asg")],
                          embedded=[{"ARN": F.asg_arn(), "accountId": ACCOUNT, "type": ASG_T}])]
        acc, doc, _raw, _tr = run(F.responses(events=events))
        self.assertEqual(changes(doc), sorted([
            (LB, "added", "requested", F.lb_arn()), (LB, "deleted", "requested", F.lb_arn()),
            (LB, "modified", "requested", F.lb_arn()), (TG, "deleted", "requested", F.tg_arn()),
            (ASG, "deleted", "requested", F.asg_arn())]))
        self.assertTrue(all(c["basis"] == "observed" and c["state_version"] is None for c in doc["changes"]))
        self.assertIn(F.lb_arn(), natives(doc, LB))  # a requested deletion is not a completed one
        for t in NEW:
            self.assertEqual(cov(acc)[(t, "changes")], ("partial", "query_window"))

    def test_a_failed_call_is_an_event_without_change(self):
        acc, doc, _raw, _tr = run(F.responses(events=[elb_event(1, "DeleteLoadBalancer", error="AccessDenied")]))
        self.assertEqual([e["api"]["outcome"] for e in doc["events"]], ["failed"])
        self.assertEqual(doc["changes"], [])

    def test_a_multi_resource_event_changes_only_its_reviewed_type(self):
        ev = F.event(guid(1), F.ELB, "RegisterTargets", resources=[(TG_T, F.tg_arn()), (INST_T, I1), (INST_T, I2),
                                                                     (LB_T, F.lb_arn())])
        acc, doc, _raw, _tr = run(F.responses(events=[ev]))
        self.assertEqual(changes(doc), [(TG, "modified", "requested", F.tg_arn())])

    def test_names_are_never_resolved(self):
        events = [elb_event(1, "SetSubnets", ("web",)), elb_event(2, "ModifyTargetGroup", ("web-tg",), TG_T),
                  F.event(guid(3), F.AUTOSCALING, "UpdateAutoScalingGroup", resources=[(ASG_T, "web-asg")])]
        acc, doc, _raw, _tr = run(F.responses(events=events))
        self.assertEqual(len(doc["events"]), 3)
        self.assertEqual(doc["changes"], [])

    def test_out_of_scope_and_contested_arns(self):
        foreign = elb_event(1, "SetSubnets", (F.lb_arn(account=OTHER),))
        contested = F.event(guid(2), F.AUTOSCALING, "UpdateAutoScalingGroup",
                            embedded=[{"ARN": F.asg_arn(), "accountId": OTHER, "type": ASG_T}])
        acc, doc, _raw, _tr = run(F.responses(events=[foreign, contested]))
        self.assertEqual(doc["changes"], [])
        self.assertEqual(doc["refusals"]["event_resource_out_of_scope"], 2)
        self.assertIn((ASG, "changes", "invalid_response"), gapset(acc))
        self.assertNotIn((LB, "changes", "invalid_response"), gapset(acc))

    def test_malformed_references_refuse_the_event(self):
        events = [elb_event(1, "SetSubnets", ("arn:aws:elasticloadbalancing:broken",)),
                  F.event(guid(2), F.ELB, "SetSubnets", resources=[(LB_T, "")])]
        acc, doc, _raw, _tr = run(F.responses(events=events))
        self.assertEqual(doc["events"], [])
        self.assertEqual(doc["refusals"]["event_record_inconsistent"], 2)
        self.assertIn((LB, "changes", "invalid_response"), gapset(acc))

    def test_identical_deliveries_are_kept_and_consolidated_by_the_host(self):
        ev = elb_event(1, "SetSubnets")
        acc, doc, _raw, _tr = run(F.responses(events=[ev, ev]))
        self.assertEqual(len(doc["events"]), 2)
        self.assertEqual(len(doc["changes"]), 1)
        self.assertEqual(doc["diagnostics"]["duplicates"], 1)
        self.assertEqual(acc.host_counters["events_collapsed"], 1)
        self.assertEqual(len(acc.events), 1)
        self.assertEqual(len(acc.events[0].deliveries), 2)

    def test_conflicting_deliveries_are_withheld(self):
        a, b = elb_event(1, "SetSubnets"), elb_event(1, "SetSubnets", (F.lb_arn("api", 2),))
        acc, doc, _raw, _tr = run(F.responses(events=[a, b]))
        self.assertEqual((doc["events"], doc["changes"]), ([], []))
        self.assertEqual(doc["refusals"]["event_conflicting_duplicate"], 2)

    def test_no_deletion_is_inferred_from_absence(self):
        acc, doc, _raw, _tr = run(F.responses(lbs=[], tgs=[], asgs=[], dbs=[], health={}))
        self.assertEqual(doc["changes"], [])

    def test_events_of_unrequested_change_types_are_outside_the_projection(self):
        j = job(types=(DB, LB), skip=("health", (LB, "changes")))
        acc, doc, _raw, _tr = run(F.responses(events=[elb_event(1, "SetSubnets")]), j)
        self.assertEqual(doc["events"], [])

    def test_a_mutating_call_recorded_read_only_is_refused(self):
        acc, doc, _raw, _tr = run(F.responses(events=[elb_event(1, "SetSubnets", read_only=True)]))
        self.assertEqual(doc["events"], [])
        self.assertEqual(doc["refusals"]["event_record_inconsistent"], 1)

    def test_the_host_refuses_changes_outside_the_reviewed_table(self):
        j = job()
        _acc, doc, _raw, _tr = run(F.responses(events=[elb_event(1, "CreateLoadBalancer")]), j)
        for change, effect in (("deleted", "requested"), ("added", "transitioned"), ("added", "observed_state")):
            tampered = json.loads(json.dumps(doc))
            tampered["changes"][0].update(change=change, effect=effect)
            self.assertIsNotNone(refusal(validate, tampered, j), (change, effect))
        tampered = json.loads(json.dumps(doc))
        tampered["changes"][0]["native"]["DNSName"] = "x"
        self.assertIsNotNone(refusal(validate, tampered, j))
        tampered = json.loads(json.dumps(doc))
        tampered["changes"][0].update(event_key=None, effect="observed_state", operation=MAN.capabilities[LB][
            "inventory"][0])
        self.assertIsNotNone(refusal(validate, tampered, j))

    def test_the_host_refuses_complete_changes_and_health_for_stage2_types(self):
        j = job()
        _acc, doc, _raw, _tr = run(j=j)
        for t, cap, outcome, basis in ((LB, "changes", "complete", "event_continuity"),
                                       (DB, "health", "complete", "full_scan"),
                                       (ASG, "health", "unknown", "none")):
            tampered = json.loads(json.dumps(doc))
            for c in tampered["coverage"]:
                if (c["type"], c["capability"]) == (t, cap):
                    c["outcome"], c["basis"] = outcome, basis
            tampered["gaps"] = [g for g in tampered["gaps"] if (g["type"], g["capability"]) != (t, cap)] + (
                [{"type": t, "sub_scope": None, "capability": cap, "reason": "adapter_error"}]
                if outcome == "unknown" else [])
            self.assertIsNotNone(refusal(validate, tampered, j), (t, cap, outcome))

    def test_actors_are_withheld_and_the_principal_channel_is_empty(self):
        acc, doc, _raw, _tr = run(F.responses(events=[elb_event(1, "SetSubnets")]))
        actor = doc["events"][0]["actor"]
        self.assertEqual(actor, {"availability": "withheld", "attribution": "provider_recorded", "kind": "unknown",
                                 "principal": None, "issuer": None, "via_service": False})
        self.assertEqual(doc["principals"], [])
        self.assertEqual(doc["events"][0]["native"], {})


# --------------------------------------------------------------------------------------------- privacy

def scenarios():
    yield "success", F.responses(events=[elb_event(1, "SetSubnets"),
                                         rds_event(2, "ModifyDBInstance", {"dbiResourceId": F.dbi(1),
                                                                           "dBInstanceArn": F.db_arn()}),
                                         elb_event(3, "DeleteLoadBalancer", error="AccessDenied")]), job()
    yield "ip targets", F.responses(health={F.tg_arn(): [F.target("198.51.100.78"), F.target(I1)]}), job()
    yield "lambda", F.responses(tgs=[F.target_group(target_type="lambda", protocol=None, vpc=None)], health={}), job()
    yield "excluded engine", F.responses(dbs=[F.db_instance(engine="aurora-mysql")]), job()
    yield "denied", dict(F.responses(), **{"rds:DescribeDBInstances": [F.err(403, "AccessDenied")]}), job()


class PrivacyTests(unittest.TestCase):
    def assert_clean(self, text, where):
        for canary in F.CANARY_VALUES:
            self.assertNotIn(canary, text, f"{canary} in {where}")

    def test_no_canary_reaches_bytes_evidence_diagnostics_or_refusal_counters(self):
        for name, resp, j in scenarios():
            acc, doc, raw, _tr = run(resp, j)
            self.assert_clean(raw.decode("utf-8"), name)
            self.assert_clean(repr(acc), name)
            self.assert_clean(json.dumps(doc["diagnostics"]) + json.dumps(doc["refusals"]), name)

    def test_no_forbidden_field_name_is_projected(self):
        forbidden = {"DNSName", "CanonicalHostedZoneId", "LoadBalancerAddresses", "Endpoint", "MasterUsername",
                     "MasterUserSecret", "KmsKeyId", "MonitoringRoleArn", "CACertificateIdentifier",
                     "CertificateDetails", "TagList", "Tags", "DBName", "PubliclyAccessible", "HealthCheckPath",
                     "Matcher", "LaunchTemplate", "LoadBalancerNames", "ServiceLinkedRoleARN", "Description",
                     "Reason", "Status", "requestParameters", "responseElements", "userIdentity"}
        _acc, doc, raw, _tr = run(F.responses(events=[elb_event(1, "SetSubnets")]))
        found = set()

        def walk(node):
            if isinstance(node, dict):
                found.update(node)
                for v in node.values():
                    walk(v)
            elif isinstance(node, list):
                for v in node:
                    walk(v)
        walk(doc)
        self.assertFalse(found & (forbidden - {"Reason"}))
        for target in natives(doc, TG)[F.tg_arn()]["Targets"]:
            self.assertLessEqual(set(target), {"Id", "Port", "State", "Reason"})

    def test_host_refusals_and_adapter_errors_carry_no_canary(self):
        j = job()
        _acc, doc, _raw, _tr = run(j=j)
        tampered = json.loads(json.dumps(doc))
        next(r for r in tampered["resources"] if r["type"] == DB)["native"]["MasterUsername"] = "PLANTED-admin"
        exc = refusal(validate, tampered, j)
        self.assertIsNotNone(exc)
        self.assert_clean(str(exc) + repr(exc), "host refusal")
        bad = dict(j.document, scope=["PLANTED-account", REGION])
        with self.assertRaises(ValueError) as ctx:
            A2.Context(bad)
        self.assert_clean(str(ctx.exception), "adapter error")
        with self.assertRaises(S.ItemInvalid) as ctx:
            S2.project_db_instance(dict(F.db_instance(), DbiResourceId="PLANTED-id"), S2.Scope("aws", ACCOUNT, REGION))
        self.assert_clean(str(ctx.exception), "projection error")

    def test_nothing_is_logged(self):
        with self.assertNoLogs(level="DEBUG"):
            for _name, resp, j in scenarios():
                run(resp, j)


# --------------------------------------------------------------------------------------------- coverage

class CoverageIndependenceTests(unittest.TestCase):
    def test_each_unit_is_reported_independently(self):
        resp = F.responses(health={F.tg_arn(): (F.err(403, "AccessDenied"),)})
        resp["rds:DescribeDBInstances"] = [F.err(403, "AccessDenied")]
        resp["ec2:DescribeInstanceStatus"] = [F.err(403, "AccessDenied")]
        acc, _doc, _raw, _tr = run(resp)
        c = cov(acc)
        self.assertEqual(c[(DB, "inventory")], ("unknown", "none"))
        self.assertEqual(c[(DB, "relationships")], ("unknown", "none"))
        self.assertEqual(c[(TG, "inventory")], ("complete", "full_scan"))
        self.assertEqual(c[(TG, "relationships")], ("partial", "full_scan"))
        self.assertEqual(c[(INST, "inventory")], ("complete", "full_scan"))
        self.assertEqual(c[(INST, "health")], ("unknown", "none"))
        self.assertEqual(c[(LB, "relationships")], ("complete", "full_scan"))
        self.assertEqual(c[(ASG, "inventory")], ("complete", "full_scan"))

    def test_a_failed_event_lookup_makes_every_requested_changes_unit_unknown(self):
        resp = F.responses()
        resp["cloudtrail:LookupEvents"] = [F.err(403, "AccessDenied")]
        acc, _doc, _raw, _tr = run(resp)
        for t in ALL:
            if (t, "changes") in cov(acc):
                self.assertEqual(cov(acc)[(t, "changes")], ("unknown", "none"), t)
                self.assertIn((t, "changes", "permission_denied"), gapset(acc))

    def test_every_result_validates_through_the_unchanged_decoder(self):
        for _name, resp, j in scenarios():
            acc, _doc, raw, _tr = run(resp, j)
            b = binding()
            self.assertEqual(P3.decode_result(raw, j, MAN, REG, b, P.PROFILE.for_binding(b)), acc)


# --------------------------------------------------------------------------------------------- baselines

class BaselineTests(unittest.TestCase):
    def test_wp4a_outputs_are_byte_identical_to_the_pre_stage2_baseline(self):
        import aws_fixtures as AF
        import test_wp4a_aws_protocol_v3 as W
        limits = W.LIMITS
        configs = {
            "scan-all": lambda: W.job3(mode="scan"), "scan-nohealth": lambda: W.job3(mode="scan", health=False),
            "scan-norel": lambda: W.job3(mode="scan", relationships=False), "watch-all": lambda: W.job3(),
            "watch-instance": lambda: W.job3(types=(S.INSTANCE,)),
            "scan-limit-resources": lambda: W.job3(mode="scan", limits=dict(limits, max_resources=3)),
            "watch-limit-bytes": lambda: W.job3(limits=dict(limits, max_output_bytes=4000)),
            "watch-limit-runtime": lambda: W.job3(limits=dict(limits, max_runtime_ms=21_000)),
        }
        out = {}
        for name in sorted(AF.SCENARIOS):
            for cfg in sorted(configs):
                doc, _ = W.produce(name, configs[cfg]().document)
                out[f"{name}/{cfg}"] = hashlib.sha256(V.encode(doc)).hexdigest()
        doc, _ = W.produce(W.fx([W.ev(1, ids=(W.I1, W.arn(W.OTHER, W.REGION, W.I1)))]), W.job3().document)
        out["gpt001-contested/watch-all"] = hashlib.sha256(V.encode(doc)).hexdigest()
        doc, _ = W.produce(W.threshold_source(), W.job3(types=(S.INSTANCE,), window=W.GPT002_WINDOW).document)
        out["gpt002-threshold/watch-instance"] = hashlib.sha256(V.encode(doc)).hexdigest()
        self.assertEqual(len(out), 138)
        agg = hashlib.sha256(json.dumps(out, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        self.assertEqual(agg, WP4A_BASELINE)

    def test_the_shared_caller_defaults_keep_the_0_2_request_shape(self):
        calls = []

        class Recorder:
            def call(self, service, action, token=None):
                calls.append((service, action, token))
                return T.Response(200, b'{"Vpcs": []}')
        caller = A.Caller({"operations": ["aws.ec2_describe_vpcs"]}, Recorder(), lambda: 0, lambda ms: None, 10)
        self.assertEqual(caller.pages("aws.ec2_describe_vpcs", A.Stream(S.VPC), "Vpcs"), [[]])
        self.assertEqual(calls, [("ec2", "DescribeVpcs", None)])
        with self.assertRaises(A.RequestRefused):
            caller.pages("aws.rds_describe_db_instances", A.Stream(S.VPC), "DBInstances")


if __name__ == "__main__":
    unittest.main()
