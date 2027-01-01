"""CA-MS-06 B-1: canonical relationship identity under ``ca-adapter-protocol/0.4`` (restricted increment).

Synthetic fixtures and deterministic doubles only: no AWS account, SDK, endpoint, credential or database
connection. 0.4 results are produced in-process by ``aws_adapter.adapter_v4`` (adapter 0.3.0) and accepted or
refused by ``core.protocol_v4`` with the trusted 0.4 AWS profile bound to the binding.

Expected outcomes come from the owner's B-1 GO (Option 2: CAR-based relationship targets; exact version
selection; scope and tenant isolation; dangling references; the two restored relationships), the identity
grammar (``core.identity``), the 0.3 specification and the Stage 2 record. They are not taken from
implementation output. ``STAGE2_03_BASELINE`` was captured on ``main`` ``03926c7`` (PR #70 merged) before any
0.4 change; the CAR strings in ``ca-relationship-target-0.4.json`` are spelled by hand from the grammar.
"""

import ast
import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
for extra in (REPO / "src", REPO / "tools", Path(__file__).resolve().parent):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import test_aws_stage2 as M  # noqa: E402  (helpers only; its test classes are not re-exported here)
from cloud_autopsy.app import aws_profile_v4 as AP4  # noqa: E402
from cloud_autopsy.core import errors as E  # noqa: E402
from cloud_autopsy.core import identity as I  # noqa: E402
from cloud_autopsy.core import protocol as P1  # noqa: E402
from cloud_autopsy.core import protocol_v2 as P2  # noqa: E402
from cloud_autopsy.core import protocol_v3 as P3  # noqa: E402
from cloud_autopsy.core import protocol_v4 as P4  # noqa: E402
from cloud_autopsy.core import registry as R  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import adapter_stage2 as A2  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import adapter_v4 as A4  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import car as C  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import relationships_v4 as RL4  # noqa: E402

F, T, S, S2 = M.F, M.T, M.S, M.S2
ASG, LB, TG, DB, INST, SUBNET = M.ASG, M.LB, M.TG, M.DB, M.INST, S.SUBNET
ACCOUNT, REGION, I1, I2 = M.ACCOUNT, M.REGION, M.I1, M.I2
REG3, MAN3 = M.REG, M.MAN
REG4 = AP4.load_registry()
MAN4 = AP4.load_manifest(REG4)
VECTOR_DIR = REPO / "src" / "cloud_autopsy" / "core" / "vectors"
VECTORS = json.loads((VECTOR_DIR / "ca-relationship-target-0.4.json").read_text(encoding="ascii"))
IDENTITY_VECTORS = json.loads((VECTOR_DIR / VECTORS["identity_vectors"]).read_text(encoding="utf-8"))
BINDINGS = {k: I.Binding.from_record(b) for k, b in IDENTITY_VECTORS["bindings"].items()}
REGISTRIES = {"aws-rel04": REG4,
              "synthetic": R.load((VECTOR_DIR / VECTORS["registries"]["synthetic"]).read_bytes())}
# Stage 2 protocol 0.3 output digests (9 response sets x 5 job configurations = 45), captured on main 03926c7
# before any 0.4 change; aggregated as sha256 of the sorted, compact JSON map.
STAGE2_03_BASELINE = "d0c06c6d9aa06df8e731b305ccfb2d7863e8ad524f4f34fd168589cbcf10d73a"


def binding(account=ACCOUNT, region=REGION, partition="aws", tenant=M.TENANT, binding_id=M.BINDING_ID):
    return I.Binding(tenant, binding_id, "aws", partition, (account, region), frozenset())


def job4(types=M.ALL, mode="watch", skip=(), limits=None, window=M.WINDOW, job_id=M.JOB_ID, watch_ms=20_000):
    """The Stage 2 job helper under 0.4: the same capabilities and operations from the 0.4 manifest."""
    b = binding()
    caps = []
    for t in sorted(types):
        for cap in sorted(MAN4.capabilities[t]):
            if (cap == "changes" and mode != "watch") or cap in skip or (t, cap) in skip:
                continue
            caps.append({"type": t, "capability": cap})
    ops = {S2.SPECS[t].list_operation for t in types}
    for c in caps:
        ops.update(MAN4.capabilities[c["type"]][c["capability"]])
    events = any(c["capability"] == "changes" for c in caps)
    return P4.authorize_job(MAN4, REG4, b, job_id, list(types), sorted(ops), caps, (), limits,
                            acquisition_scope="cluster", mode=mode if events or mode == "scan" else "scan",
                            watch_window_ms=watch_ms if events else 0,
                            grant=P2.ClusterGrant(b.tenant_id, b.binding_id, frozenset(types)),
                            time_window=window if events else None)


def produce4(src, document, fn=None):
    fx = src if "fixture_version" in src else F.fixture(src)
    clock = T.FakeClock()
    tr = T.FixtureTransport(fx, clock)
    return (fn or A4.acquire)(document, tr, clock, clock.sleep)


def run4(src=None, j=None):
    j = j or job4()
    doc = produce4(F.responses() if src is None else src, j.document)
    raw = A4.encode(doc)
    b = binding()
    return P4.decode_result(raw, j, MAN4, REG4, b, AP4.PROFILE.for_binding(b)), doc, raw


def validate4(doc, j, b=None, profile=None):
    b = b or binding()
    profile = profile or AP4.PROFILE.for_binding(b)
    return P4.validate_result(json.loads(json.dumps(doc)), j, MAN4, REG4, b, profile)


def refusal(fn, *args):
    try:
        fn(*args)
    except E.PlatformError as exc:
        return exc
    return None


def host_car(type_key, native, b=None):
    """The host formatter's CAR (``identity.make_identity`` under the trusted binding)."""
    return I.make_identity(b or binding(), type_key, native).car


def car_edges(doc):
    return {(e["source"]["type"], e["name"], e["target"]["car"]) for e in doc["relationships"] if "car" in e["target"]}


def cov(acc):
    return {(t, cap): (outcome, basis) for t, _s, cap, outcome, basis in acc.coverage}


def without_car_edges(doc):
    out = json.loads(json.dumps(doc))
    out["relationships"] = [e for e in out["relationships"] if "car" not in e["target"]]
    return out


# The Stage 2 baseline scenarios (the same sets as the capture script, recorded in the implementation note).
RESPONSES = {
    "default": lambda: F.responses(),
    "empty": lambda: F.responses(lbs=[], tgs=[], asgs=[], dbs=[], health={}),
    "ip-targets": lambda: F.responses(health={F.tg_arn(): [F.target("198.51.100.78"), F.target(I1)]}),
    "lambda-tg": lambda: F.responses(tgs=[F.target_group(target_type="lambda", protocol=None, vpc=None)], health={}),
    "excluded-engine": lambda: F.responses(dbs=[F.db_instance(), F.db_instance(F.dbi(2), "graph", engine="neptune")]),
    "rds-denied": lambda: dict(F.responses(), **{"rds:DescribeDBInstances": [F.err(403, "AccessDenied")]}),
    "health-denied": lambda: F.responses(health={F.tg_arn(): (F.err(403, "AccessDenied"),)}),
    "multi-tg-asg": lambda: F.responses(
        tgs=[F.target_group(), F.target_group(F.tg_arn("api-tg", 2), lbs=[F.lb_arn(), F.lb_arn("api", 2)])],
        lbs=[F.load_balancer(), F.load_balancer(F.lb_arn("api", 2))],
        asgs=[F.asg(tgs=[F.tg_arn(), F.tg_arn("api-tg", 2)])],
        health={F.tg_arn(): [F.target(I1)], F.tg_arn("api-tg", 2): [F.target(I2)]}),
    "events": lambda: F.responses(events=[M.elb_event(1, "SetSubnets"),
                                          M.rds_event(2, "ModifyDBInstance", {"dbiResourceId": F.dbi(1),
                                                                              "dBInstanceArn": F.db_arn()}),
                                          M.elb_event(3, "DeleteLoadBalancer", error="AccessDenied")]),
}
JOBS = {
    "watch-all": {},
    "scan-all": {"mode": "scan"},
    "scan-nohealth": {"mode": "scan", "skip": ("health",)},
    "scan-new-norel": {"types": M.NEW, "mode": "scan", "skip": ("health", "relationships")},
    "scan-tg-asg": {"types": (TG, ASG, LB), "mode": "scan", "skip": ("health",)},
}


# --------------------------------------------------------------------------------------------- compatibility

class CompatibilityTests(unittest.TestCase):
    def test_stage2_03_outputs_match_the_pre_implementation_baseline(self):
        digests = {}
        for r in sorted(RESPONSES):
            for j in sorted(JOBS):
                doc, _tr = M.produce(RESPONSES[r](), M.job(**JOBS[j]).document)
                digests[f"{r}/{j}"] = hashlib.sha256(A2.encode(doc)).hexdigest()
        self.assertEqual(len(digests), 45)
        aggregate = hashlib.sha256(json.dumps(digests, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        self.assertEqual(aggregate, STAGE2_03_BASELINE)

    def test_pinned_stage2_documents_are_unchanged_and_04_documents_differ_only_as_declared(self):
        self.assertEqual(M.P.load_registry().digest, M.P.APPROVED_REGISTRY_DIGEST)
        self.assertEqual(M.P.load_manifest(M.P.load_registry()).digest, M.P.APPROVED_MANIFEST_DIGEST)
        r3 = json.loads(Path(M.P.REGISTRY_FILE).read_text(encoding="utf-8"))
        r4 = json.loads(Path(AP4.REGISTRY_FILE).read_text(encoding="utf-8"))
        self.assertEqual((r3["registry_id"], r4["registry_id"]),
                         ("aws-stage2-registry", "aws-relationship-identity-registry"))
        e3, e4 = ({e["type"]: e for e in r["types"]} for r in (r3, r4))
        self.assertEqual(set(e3), set(e4))
        for t in e3:
            added = [x for x in e4[t]["relationships"] if x not in e3[t]["relationships"]]
            expected = {ASG: [{"name": "registers_with", "target": TG, "cardinality": "many"}],
                        TG: [{"name": "attached_to", "target": LB, "cardinality": "many"}]}.get(t, [])
            self.assertEqual(added, expected, t)
            self.assertEqual(dict(e3[t], relationships=None), dict(e4[t], relationships=None), t)
        m3 = json.loads(Path(M.P.MANIFEST_FILE).read_text(encoding="utf-8"))
        m4 = json.loads(Path(AP4.MANIFEST_FILE).read_text(encoding="utf-8"))
        self.assertEqual(sorted(k for k in m3 if m3[k] != m4[k]), ["adapter_version", "contract_version", "registry"])
        self.assertEqual((m4["contract_version"], m4["adapter_version"]), (P4.PROTOCOL_VERSION, "0.3.0"))
        self.assertEqual(m4["registry"]["registry_digest"], REG4.digest)
        self.assertEqual(MAN4.digest, AP4.APPROVED_MANIFEST_DIGEST)

    def test_pins_refuse_a_changed_document(self):
        with self.assertRaises(ValueError):
            AP4.load_registry(expected_digest=M.P.APPROVED_REGISTRY_DIGEST)
        with self.assertRaises(ValueError):
            AP4.load_manifest(REG4, expected_digest=M.P.APPROVED_MANIFEST_DIGEST)

    def test_exact_version_dispatch_without_fallback(self):
        self.assertIs(P4.select_protocol({"contract_version": P1.PROTOCOL_VERSION}), P1)
        self.assertIs(P4.select_protocol({"contract_version": P2.PROTOCOL_VERSION}), P2)
        self.assertIs(P4.select_protocol(MAN3.document), P3)
        self.assertIs(P4.select_protocol(MAN4.document), P4)
        for bad in ("ca-adapter-protocol/0.5", "ca-adapter-protocol/0.4.0", "ca-adapter-protocol/0.40",
                    "ca-adapter-protocol/0.4 ", "CA-ADAPTER-PROTOCOL/0.4", None, 0.4):
            self.assertEqual(refusal(P4.select_protocol, {"contract_version": bad}).code,
                             E.PROTOCOL_VERSION_MISMATCH, bad)
        self.assertEqual(refusal(P4.select_protocol, ["ca-adapter-protocol/0.4"]).code, E.PROTOCOL_VERSION_MISMATCH)
        self.assertEqual(refusal(P3.select_protocol, MAN4.document).code, E.PROTOCOL_VERSION_MISMATCH)

    def test_manifests_and_jobs_are_not_interchangeable(self):
        b = binding()
        grant = P2.ClusterGrant(b.tenant_id, b.binding_id, frozenset(M.ALL))
        self.assertEqual(refusal(P4.decode_manifest, MAN3.document, REG3).code, E.PROTOCOL_VERSION_MISMATCH)
        self.assertEqual(refusal(P3.decode_manifest, MAN4.document, REG4).code, E.PROTOCOL_VERSION_MISMATCH)
        j3, j4 = M.job(), job4()
        self.assertEqual(refusal(P4.decode_job, j3.document, MAN3, REG3, b, grant).code, E.PROTOCOL_VERSION_MISMATCH)
        self.assertEqual(refusal(P3.decode_job, j4.document, MAN4, REG4, b, grant).code, E.PROTOCOL_VERSION_MISMATCH)
        self.assertEqual(refusal(P4.decode_job, dict(j3.document, contract_version=P4.PROTOCOL_VERSION), MAN3,
                                 REG3, b, grant).code, E.JOB_NOT_AUTHORIZED)
        self.assertEqual(refusal(P3.decode_job, dict(j4.document, contract_version=P3.PROTOCOL_VERSION), MAN4,
                                 REG4, b, grant).code, E.JOB_NOT_AUTHORIZED)
        for authorize, manifest, registry in ((P4.authorize_job, MAN3, REG3), (P3.authorize_job, MAN4, REG4)):
            exc = refusal(lambda: authorize(manifest, registry, b, M.JOB_ID, [INST], ["aws.ec2_describe_instances"],
                                            [{"type": INST, "capability": "inventory"}], (), None, grant=grant))
            self.assertEqual(exc.code, E.JOB_NOT_AUTHORIZED)
        self.assertEqual(P4.decode_job(j4.document, MAN4, REG4, b, grant).document, j4.document)

    def test_results_and_profiles_are_bound_to_one_version(self):
        b = binding()
        j3, j4 = M.job(), job4()
        _a3, doc3, _r3, _t3 = M.run(j=j3)
        _a4, doc4, _r4 = run4(j=j4)
        self.assertEqual(refusal(P3.validate_result, doc4, j4, MAN4, REG4, b, AP4.PROFILE.for_binding(b)).code,
                         E.PROTOCOL_VERSION_MISMATCH)
        self.assertEqual(refusal(P4.validate_result, doc3, j3, MAN3, REG3, b, AP4.PROFILE.for_binding(b)).code,
                         E.PROTOCOL_VERSION_MISMATCH)
        relabelled = dict(doc3, contract_version=P4.PROTOCOL_VERSION)
        self.assertEqual(refusal(P4.validate_result, relabelled, j3, MAN3, REG3, b, AP4.PROFILE.for_binding(b)).code,
                         E.RESULT_JOB_MISMATCH)
        self.assertEqual(refusal(validate4, doc4, j4, b, M.P.PROFILE.for_binding(b)).code, E.RESULT_INVALID)
        self.assertEqual(refusal(P3.validate_result, doc3, j3, MAN3, REG3, b, AP4.PROFILE.for_binding(b)).code,
                         E.RESULT_INVALID)
        self.assertEqual(AP4.PROFILE.protocols, (P4.PROTOCOL_VERSION,))
        self.assertEqual(M.P.PROFILE.protocols, (P3.PROTOCOL_VERSION,))
        self.assertEqual(P4.ProviderProfileV4().car_target_native(INST, I1), False)  # deny by default

    def test_03_never_accepts_canonical_targets(self):
        j3 = M.job()
        _acc, doc3, _raw, _tr = M.run(j=j3)
        forged = json.loads(json.dumps(doc3))
        forged["relationships"].append(RL4._car_edge("registers_with", ASG, F.asg_arn(), TG,
                                                     host_car(TG, F.tg_arn()), "autoScalingGroup.targetGroupARNs"))
        exc = refusal(M.validate, forged, j3)
        self.assertEqual((exc.code, exc.reason), (E.RELATIONSHIP_REJECTED, "shape_invalid"))
        self.assertEqual(P3.PROTOCOL_VERSION, "ca-adapter-protocol/0.3")
        with self.assertRaises(ValueError):
            A2.acquire_selected(dict(job4().document), None, None, None)

    def test_adapter_selection_is_exact(self):
        j3, j4 = M.job(), job4()
        self.assertEqual(A4.encode(produce4(F.responses(), j3.document, A4.acquire_selected)),
                         A2.encode(M.produce(F.responses(), j3.document)[0]))
        self.assertEqual(produce4(F.responses(), j4.document, A4.acquire_selected)["contract_version"],
                         P4.PROTOCOL_VERSION)
        for bad in (dict(j4.document, adapter_version="0.2.0"), dict(j3.document, adapter_version="0.3.0"),
                    dict(j4.document, contract_version="ca-adapter-protocol/0.5"), None, []):
            with self.assertRaises(ValueError):
                A4.acquire_selected(bad, None, None, None)
        with self.assertRaises(ValueError):
            A4.Context(j3.document)
        with self.assertRaises(ValueError):
            A2.Context(j4.document)

    def test_04_output_is_the_stage2_output_plus_canonical_edges(self):
        b = binding()
        for r in sorted(RESPONSES):
            for name in sorted(JOBS):
                j3, j4 = M.job(**JOBS[name]), job4(**JOBS[name])
                doc3, _tr = M.produce(RESPONSES[r](), j3.document)
                doc4 = produce4(RESPONSES[r](), j4.document)
                self.assertEqual((doc4["contract_version"], doc4["adapter_version"], doc4["manifest_digest"]),
                                 (P4.PROTOCOL_VERSION, "0.3.0", MAN4.digest))
                normal = dict(without_car_edges(doc4), contract_version=P3.PROTOCOL_VERSION, adapter_version="0.2.0",
                              manifest_digest=MAN3.digest)
                self.assertEqual(normal, doc3, f"{r}/{name}")
                P4.decode_result(A4.encode(doc4), j4, MAN4, REG4, b, AP4.PROFILE.for_binding(b))

    def test_platform_failed_result(self):
        j4 = job4(mode="scan")
        doc = P4.failed_result(j4, "timeout")
        self.assertEqual(doc["contract_version"], P4.PROTOCOL_VERSION)
        self.assertEqual(validate4(doc, j4).status, "failed")
        self.assertEqual(P3.failed_result(M.job(mode="scan"), "timeout")["contract_version"], P3.PROTOCOL_VERSION)


# --------------------------------------------------------------------------------------------- formatter

class CarFormatterEquivalenceTests(unittest.TestCase):
    """The bounded adapter-side formatter equals the host formatter inside its domain and refuses the rest."""

    def assert_same(self, parts):
        self.assertEqual(C.format_car(*parts), I.format_car(*parts), parts)
        self.assertEqual(I.parse_car(C.format_car(*parts)), (parts[0], parts[1], tuple(parts[2]), parts[3], parts[4]))

    def test_vectors(self):
        for case in VECTORS["valid"]:
            self.assert_same(I.parse_car(case["car"]))

    def test_every_printable_ascii_character(self):
        for code in range(0x21, 0x7F):
            self.assert_same(("aws", "aws", (ACCOUNT, REGION), INST, f"x{chr(code)}y"))
            self.assert_same(("aws", f"p{chr(code)}", (f"s{chr(code)}",), TG, "n"))

    def test_generated_arns(self):
        for partition in ("aws", "aws-us-gov", "aws-cn"):
            for region in ("us-east-1", "eu-west-1", "us-gov-west-1"):
                for n in (1, 2, 0xABCDEF):
                    for arn, t in ((F.tg_arn("t-g", n, ACCOUNT, region, partition), TG),
                                   (F.lb_arn("l", n, ACCOUNT, region, "net", partition), LB),
                                   (F.asg_arn("a.b_c-d", n, ACCOUNT, region), ASG)):
                        self.assert_same(("aws", partition, (ACCOUNT, region), t, arn))

    def test_out_of_domain_inputs_are_refused_never_respelled(self):
        ok = ("aws", "aws", (ACCOUNT, REGION), INST, I1)
        bad = [("aws", "aws", (ACCOUNT, REGION), INST, "caf\u00e9"), ("aws", "aws", (ACCOUNT, REGION), INST, "a b"),
               ("aws", "aws", (ACCOUNT, REGION), INST, "a\tb"), ("aws", "aws", (ACCOUNT, REGION), INST, ""),
               ("aws", "aws", (ACCOUNT, REGION), INST, "x" * 513), ("aws", "aws", (ACCOUNT, REGION), INST, None),
               ("aws", "aws", (ACCOUNT, REGION), "gcp.compute.instance", "1"), ("Aws", "aws", (ACCOUNT,), INST, "i"),
               ("aws", "aws", (), INST, "i"), ("aws", "aws", ("s",) * 9, INST, "i"), ("aws", "aws", [ACCOUNT], INST, "i"),
               ("aws", "aws", (ACCOUNT, REGION), "aws.Bad", "i"), ("aws", "aws", (ACCOUNT, REGION), INST, "%" * 400)]
        C.format_car(*ok)
        for parts in bad:
            with self.assertRaises(ValueError, msg=repr(parts)):
                C.format_car(*parts)

    def test_the_host_rebuilds_rather_than_trusts_the_adapter_spelling(self):
        def lowercase_hex(*parts):
            return I.format_car(*parts).replace("%3A", "%3a")
        with mock.patch.object(RL4.C, "format_car", side_effect=lowercase_hex):
            j = job4(types=(ASG, TG, LB), mode="scan", skip=("health",))
            doc = produce4(F.responses(), j.document)
            self.assertTrue(any("%3a" in e["target"].get("car", "") for e in doc["relationships"]))
            exc = refusal(validate4, doc, j)
        self.assertEqual(exc.code, E.RELATIONSHIP_REJECTED)
        self.assertIn("identity_encoding_invalid", str(exc))

    def test_isolated_adapter_modules_import_no_trusted_code(self):
        package = REPO / "src" / "cloud_autopsy" / "worker" / "adapters" / "aws_adapter"
        for name in ("car.py", "relationships_v4.py", "adapter_v4.py"):
            tree = ast.parse((package / name).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    self.assertLessEqual(node.level, 1, name)
                    self.assertFalse((node.module or "").startswith("cloud_autopsy"), name)
                elif isinstance(node, ast.Import):
                    self.assertTrue(all(a.name in ("re",) for a in node.names), name)


# --------------------------------------------------------------------------------------------- vectors

def resolve(case):
    b = BINDINGS[case["binding"]]
    native_ok = (AP4.PROFILE.for_binding(b).car_target_native if case["registry"] == "aws-rel04"
                 else (lambda _t, _n: True))  # compatibility evidence: no Azure, GCP or 0.4 K8s provider check
    return P4.resolve_car_target(case["car"], case["type"], REGISTRIES[case["registry"]], b,
                                 frozenset(case.get("job_sub_scopes", ())), case.get("source_sub"), native_ok)


class ConformanceVectorTests(unittest.TestCase):
    def test_vector_file_is_ascii_lf_and_labelled(self):
        raw = (VECTOR_DIR / "ca-relationship-target-0.4.json").read_bytes()
        raw.decode("ascii")
        self.assertNotIn(b"\r", raw)
        self.assertIn("compatibility evidence", VECTORS["status"])
        self.assertEqual((len(VECTORS["valid"]), len(VECTORS["invalid"])), (10, 27))
        for case in VECTORS["valid"]:
            aws = case["registry"] == "aws-rel04"
            self.assertEqual(case["evidence"], "aws" if aws else "compatibility", case["id"])

    def test_valid_vectors(self):
        for case in VECTORS["valid"]:
            b = BINDINGS[case["binding"]]
            ident = resolve(case)
            self.assertEqual((ident.car, ident.tenant_id, ident.binding_id, ident.type_key, ident.generation),
                             (case["car"], b.tenant_id, b.binding_id, case["type"], None), case["id"])

    def test_invalid_vectors(self):
        for case in VECTORS["invalid"]:
            exc = refusal(resolve, case)
            self.assertIsNotNone(exc, case["id"])
            self.assertEqual(exc.code, case["error"], case["id"])
            self.assertIn(case["detail"], str(exc), case["id"])
            if isinstance(case["car"], str):
                self.assertNotIn(case["car"], str(exc), case["id"])  # refusals never echo the identifier
            self.assertNotIn("PLANTED", str(exc), case["id"])

    def test_a_car_does_not_establish_tenant(self):
        car = "car:k8s:kind-synthetic:c0ffee00-0000-4000-8000-000000000001/payments:k8s.core.pod:" \
              "7d0f6c2e-0000-4000-8000-000000000101"
        case = {"registry": "synthetic", "type": "k8s.core.pod", "car": car, "source_sub": "payments",
                "job_sub_scopes": ["payments"]}
        a, b = resolve(dict(case, binding="k8s-a")), resolve(dict(case, binding="k8s-b"))
        self.assertEqual(a.car, b.car)
        self.assertNotEqual(a.key(), b.key())
        self.assertNotEqual(a.tenant_id, b.tenant_id)

    def test_legacy_and_canonical_targets_name_the_same_identity(self):
        b = BINDINGS["aws-use1"]
        legacy = I.make_identity(b, INST, "i-0abc123def4567890")
        canonical = resolve({"registry": "aws-rel04", "binding": "aws-use1", "type": INST,
                             "car": "car:aws:aws:000000000000/us-east-1:aws.ec2.instance:i-0abc123def4567890"})
        self.assertEqual(legacy, canonical)
        self.assertEqual(legacy.key(), canonical.key())

    def test_resolution_is_deterministic(self):
        for case in VECTORS["valid"]:
            self.assertEqual(resolve(case), resolve(case))


# --------------------------------------------------------------------------------------------- results

class RestoredRelationshipTests(unittest.TestCase):
    def test_restored_edges_are_derived_accepted_and_resolved(self):
        acc, doc, _raw = run4()
        self.assertEqual(car_edges(doc), {(ASG, "registers_with", host_car(TG, F.tg_arn())),
                                          (TG, "attached_to", host_car(LB, F.lb_arn()))})
        present = {r.identity.car: r.identity for r in acc.resources}
        restored = [e for e in acc.relationships if e.name in ("registers_with", "attached_to")]
        self.assertEqual(len(restored), 2)
        for edge in restored:
            self.assertIs(present.get(edge.target.car), edge.target)  # the result's own resource identity
            self.assertEqual((edge.basis, edge.target_name), ("declared", None))
        self.assertEqual(P4.dangling(acc), ())
        self.assertEqual(cov(acc)[(ASG, "relationships")][0], "complete")

    def test_several_targets(self):
        acc, doc, _raw = run4(RESPONSES["multi-tg-asg"]())
        tg1, tg2, lb1, lb2 = F.tg_arn(), F.tg_arn("api-tg", 2), F.lb_arn(), F.lb_arn("api", 2)
        self.assertEqual(car_edges(doc), {(ASG, "registers_with", host_car(TG, tg1)),
                                          (ASG, "registers_with", host_car(TG, tg2)),
                                          (TG, "attached_to", host_car(LB, lb1)),
                                          (TG, "attached_to", host_car(LB, lb2))})
        self.assertEqual(sum(1 for e in acc.relationships if e.name == "attached_to"), 3)  # tg1->lb1, tg2->lb1, lb2

    def test_supported_subset_and_no_connectivity_inference(self):
        _acc, doc, _raw = run4()
        names = {(e["source"]["type"], e["name"]) for e in doc["relationships"]}
        self.assertLessEqual(names, {(s, n) for s, rules in RL4.RL2.RULES.items() for n, *_ in rules}
                             | {(ASG, "registers_with"), (TG, "attached_to")})
        self.assertFalse({e["basis"] for e in doc["relationships"]} - {"declared"})
        self.assertFalse(any(e["source"]["type"] == LB and e["name"] == "has_target" for e in doc["relationships"]))

    def test_reference_lists_out_of_scope_never_become_edges(self):
        for other in (F.tg_arn(account=M.OTHER), F.tg_arn(region="eu-west-1"), F.tg_arn(partition="aws-cn")):
            _acc, doc, _raw = run4(F.responses(asgs=[F.asg(tgs=[F.tg_arn(), other])]))
            self.assertNotIn(other.replace(":", "%3A").replace("/", "%2F"), json.dumps(doc))
            self.assertFalse(any(e["name"] == "registers_with" and e["source"]["uid"] == F.asg_arn()
                                 for e in doc["relationships"]))  # the whole group is refused, not trimmed


class DanglingReferenceTests(unittest.TestCase):
    def test_target_type_not_requested(self):
        j = job4(types=(ASG, INST, SUBNET), mode="scan", skip=("health",))
        acc, doc, _raw = run4(j=j)
        self.assertEqual(car_edges(doc), {(ASG, "registers_with", host_car(TG, F.tg_arn()))})
        # Legacy uid targets that name no resource of the result (in_vpc, uses_security_group here) were already
        # accepted references under 0.2 and 0.3; the canonical one is the new case.
        (edge,) = [e for e in P4.dangling(acc) if e.name == "registers_with"]
        self.assertEqual((edge.name, edge.target_type, edge.target.car), ("registers_with", TG, host_car(TG, F.tg_arn())))
        self.assertEqual(edge.target, I.make_identity(binding(), TG, F.tg_arn()))
        self.assertFalse({r.type_key for r in acc.resources} - {ASG, INST, SUBNET})  # no resource is created
        self.assertFalse({t for t, _s, _c, _o, _b in acc.coverage} - {ASG, INST, SUBNET})  # no coverage unit
        self.assertNotIn(TG, {c.type_key for c in acc.changes})

    def test_target_absent_from_the_listing(self):
        missing = F.tg_arn("gone-tg", 9)
        acc, doc, _raw = run4(F.responses(asgs=[F.asg(tgs=[F.tg_arn(), missing])]))
        self.assertIn((ASG, "registers_with", host_car(TG, missing)), car_edges(doc))
        self.assertEqual([e.target.car for e in P4.dangling(acc) if e.name == "registers_with"],
                         [host_car(TG, missing)])
        self.assertNotIn(host_car(TG, missing), {r.identity.car for r in acc.resources})

    def test_dangling_references_do_not_change_status_or_coverage(self):
        missing = F.tg_arn("gone-tg", 9)
        base, _d, _r = run4()
        acc, _doc, _raw = run4(F.responses(asgs=[F.asg(tgs=[F.tg_arn(), missing])]))
        self.assertEqual((acc.status, acc.coverage, acc.gaps), (base.status, base.coverage, base.gaps))


class CanonicalTargetRefusalTests(unittest.TestCase):
    """Result-level negative vectors: each forgery of an accepted 0.4 result is refused."""

    @classmethod
    def setUpClass(cls):
        cls.j = job4(types=(ASG, TG, LB, INST, SUBNET), mode="scan", skip=("health",))
        _acc, cls.doc, _raw = run4(j=cls.j)

    def forged(self, change):
        doc = json.loads(json.dumps(self.doc))
        edge = next(e for e in doc["relationships"] if e["name"] == "registers_with")
        change(doc, edge)
        return refusal(validate4, doc, self.j)

    def assert_refused(self, change, code, detail):
        exc = self.forged(change)
        self.assertIsNotNone(exc, detail)
        self.assertEqual(exc.code, code, detail)
        self.assertIn(detail, str(exc))

    def test_baseline_is_accepted(self):
        self.assertIsNone(refusal(validate4, self.doc, self.j))

    def test_scope_and_native_contradictions(self):
        other = F.tg_arn(account=M.OTHER)
        cases = [
            (lambda d, e: e["target"].update(car=host_car(TG, other, binding(account=M.OTHER))), E.RESULT_OUT_OF_SCOPE,
             "scope is outside the binding"),
            (lambda d, e: e["target"].update(car=host_car(TG, F.tg_arn(region="eu-west-1"),
                                                          binding(region="eu-west-1"))),
             E.RESULT_OUT_OF_SCOPE, "scope is outside the binding"),
            (lambda d, e: e["target"].update(car=host_car(TG, F.tg_arn(partition="aws-cn"),
                                                          binding(partition="aws-cn"))),
             E.RESULT_OUT_OF_SCOPE, "provider or partition"),
            (lambda d, e: e["target"].update(car=host_car(TG, other)), E.RELATIONSHIP_REJECTED, "native identifier"),
            (lambda d, e: e["target"].update(car=host_car(TG, F.lb_arn())), E.RELATIONSHIP_REJECTED,
             "native identifier"),
            (lambda d, e: e["target"].update(type=LB), E.RELATIONSHIP_REJECTED, "not declared"),
            (lambda d, e: e.update(name="attached_to", target={"type": LB, "car": e["target"]["car"]}),
             E.RELATIONSHIP_REJECTED, "not declared"),
            (lambda d, e: e["target"].update(car=e["target"]["car"].replace("%3A", "%3a")), E.RELATIONSHIP_REJECTED,
             "identity_encoding_invalid"),
            (lambda d, e: e["target"].update(car=e["target"]["car"] + "a" * 1100), E.RELATIONSHIP_REJECTED,
             "exceeds 1024 bytes"),
            (lambda d, e: e["target"].update(car=host_car(TG, F.tg_arn("other-tg", 7))), E.RELATIONSHIP_REJECTED,
             "not derivable"),
        ]
        for change, code, detail in cases:
            self.assert_refused(change, code, detail)

    def test_type_mismatch_between_target_and_car(self):
        def change(d, e):
            e.update(name="registers_with", target={"type": TG, "car": host_car(LB, F.lb_arn())})
        self.assert_refused(change, E.RELATIONSHIP_REJECTED, "does not agree")

    def test_target_forms(self):
        car = host_car(TG, F.tg_arn())
        for target, detail in (({"type": TG, "car": car, "uid": None, "name": None, "namespace": None}, "exactly one form"),
                               ({"type": TG, "car": car, "uid": None}, "exactly one form"),
                               ({"type": TG}, "exactly one form"), ({"car": car}, "exactly one form"),
                               ({"type": TG, "car": None}, "strings"), ({"type": TG, "car": ["x"]}, "strings"),
                               ([TG, car], "must be an object"), (None, "must be an object")):
            self.assert_refused(lambda d, e, t=target: e.update(target=t), E.RELATIONSHIP_REJECTED, detail)

    def test_unsupported_declarations_and_sources(self):
        self.assert_refused(lambda d, e: e.update(name="routes_to"), E.RELATIONSHIP_REJECTED, "not declared")
        self.assert_refused(lambda d, e: e["source"].update(uid=F.asg_arn("other-asg", 5)), E.RELATIONSHIP_REJECTED,
                            "source is not a resource")
        self.assert_refused(lambda d, e: e["source"].update(type=LB, uid=F.lb_arn()), E.RELATIONSHIP_REJECTED,
                            "not declared")
        self.assert_refused(lambda d, e: e.update(basis="observed"), E.RELATIONSHIP_REJECTED, "not derivable")
        self.assert_refused(lambda d, e: e.update(basis="guessed"), E.RELATIONSHIP_REJECTED, "basis or evidence")
        self.assert_refused(lambda d, e: e.update(evidence="Bad Evidence"), E.RELATIONSHIP_REJECTED,
                            "basis or evidence")
        self.assert_refused(lambda d, e: e.update(extra=1), E.RELATIONSHIP_REJECTED, "exactly")

    def test_duplicates_by_identity_not_spelling(self):
        self.assert_refused(lambda d, e: d["relationships"].append(dict(e)), E.RELATIONSHIP_REJECTED, "duplicate")

        def legacy_and_canonical(d, _e):
            member = next(x for x in d["relationships"] if x["name"] == "has_member")
            d["relationships"].append(dict(member, target={"type": INST, "car": host_car(INST, member["target"]["uid"])}))
        self.assert_refused(legacy_and_canonical, E.RELATIONSHIP_REJECTED, "duplicate")

    def test_canonical_form_for_a_legacy_derived_edge_is_not_derivable(self):
        def change(d, _e):
            member = next(x for x in d["relationships"] if x["name"] == "has_member")
            member["target"] = {"type": INST, "car": host_car(INST, member["target"]["uid"])}
        self.assert_refused(change, E.RELATIONSHIP_REJECTED, "not derivable")

    def test_cross_tenant_and_binding_substitution(self):
        other_tenant = "44444444-4444-4444-8444-444444444444"
        exc = refusal(validate4, dict(self.doc, tenant_id=other_tenant), self.j)
        self.assertEqual(exc.code, E.RESULT_JOB_MISMATCH)
        exc = refusal(validate4, self.doc, self.j, binding(tenant=other_tenant))
        self.assertEqual(exc.code, E.RESULT_JOB_MISMATCH)
        for b in (binding(account=M.OTHER), binding(region="eu-west-1"), binding(partition="aws-cn")):
            exc = refusal(validate4, self.doc, self.j, b, AP4.PROFILE.for_binding(b))
            self.assertEqual(exc.code, E.RESULT_JOB_MISMATCH)
        b = binding()
        exc = refusal(validate4, self.doc, self.j, b, AP4.PROFILE.for_binding(binding(account=M.OTHER)))
        self.assertEqual(exc.code, E.RESULT_INVALID)
        exc = refusal(validate4, self.doc, self.j, b, AP4.PROFILE)  # unbound profile
        self.assertEqual(exc.code, E.RESULT_INVALID)

    def test_results_are_deterministic(self):
        a, doc_a, raw_a = run4(j=self.j)
        b, doc_b, raw_b = run4(j=self.j)
        self.assertEqual(raw_a, raw_b)
        self.assertEqual(a.relationships, b.relationships)


# --------------------------------------------------------------------------------------------- B-2

class B2PreservationTests(unittest.TestCase):
    def tg_job(self):
        return job4(types=(TG,), mode="scan", skip=("health",))

    def assert_b2_refusal(self, doc, j):
        exc = refusal(validate4, doc, j)
        self.assertIsNotNone(exc, "the forged complete claim was accepted")
        self.assertEqual((exc.code, exc.reason), (E.RESULT_INVALID, "coverage_outcome_invalid"))
        self.assertIn("incomplete relationship evidence", str(exc))

    def test_incomplete_target_group_evidence_still_refuses_complete(self):
        for responses in ((F.err(403, "AccessDenied"),), (F.err(500, "HealthUnavailable"),) * M.A.MAX_ATTEMPTS):
            acc, doc, _raw = run4(F.responses(health={F.tg_arn(): responses}), self.tg_job())
            self.assertNotIn("Targets", doc["resources"][0]["native"])
            self.assertNotEqual(cov(acc)[(TG, "relationships")][0], "complete")
            self.assertIn((TG, "attached_to", host_car(LB, F.lb_arn())), car_edges(doc))  # valid partial edge kept
            self.assert_b2_refusal(M.forge_complete(doc), self.tg_job())

    def test_non_instance_groups_still_refuse_complete(self):
        for kind in ("ip", "lambda", "alb"):
            tg = F.target_group(target_type=kind, protocol=None if kind == "lambda" else "HTTP",
                                vpc=None if kind == "lambda" else M.VPC)
            acc, doc, _raw = run4(F.responses(tgs=[tg], health={}), self.tg_job())
            self.assertEqual(cov(acc)[(TG, "relationships")], ("partial", "full_scan"), kind)
            self.assert_b2_refusal(M.forge_complete(doc), self.tg_job())

    def test_missing_reference_lists_refuse_complete(self):
        bound = AP4.PROFILE.for_binding(binding())
        for type_key, field, name in ((ASG, "TargetGroupARNs", "registers_with"),
                                      (TG, "LoadBalancerArns", "attached_to")):
            j = job4(types=(type_key,), mode="scan", skip=("health",))
            acc, doc, _raw = run4(j=j)
            self.assertEqual(cov(acc)[(type_key, "relationships")][0], "complete", type_key)
            forged = json.loads(json.dumps(doc))
            del forged["resources"][0]["native"][field]
            forged["relationships"] = [e for e in forged["relationships"] if e["name"] != name]
            # F-1: the 0.4 inventory rule admits a projection without its reference list (the adapter leaves an
            # absent provider field out), so the refusal now comes from the profile predicate: a complete
            # relationships claim over an absent list is contradicted (absence is never "no references").
            # Before F-1 the same forgery was refused earlier, as result_field_not_allowed.
            exc = refusal(validate4, forged, j)
            self.assertEqual(exc.code, E.RESULT_INVALID, type_key)
            self.assertIn("contradicted by incomplete relationship evidence", str(exc), type_key)
            native = forged["resources"][0]["native"]
            self.assertFalse(bound.relationships_observed(type_key, native), type_key)
            self.assertTrue(bound.relationships_observed(type_key, doc["resources"][0]["native"]), type_key)

    def test_observed_empty_reference_lists_are_complete(self):
        acc, doc, _raw = run4(F.responses(asgs=[F.asg(tgs=[])], tgs=[F.target_group(lbs=[])]),
                              job4(types=(ASG, TG), mode="scan", skip=("health",)))
        self.assertEqual(car_edges(doc), set())
        self.assertEqual(cov(acc)[(ASG, "relationships")][0], "complete")
        self.assertEqual(cov(acc)[(TG, "relationships")][0], "complete")

    def test_stage2_predicate_is_preserved(self):
        bound4 = AP4.PROFILE.for_binding(binding())
        bound3 = M.P.PROFILE.for_binding(binding())
        samples = [(TG, dict(F.target_group(), Targets=[])), (TG, dict(F.target_group(), Targets=[{"Id": I1}] * 2)),
                   (TG, F.target_group()), (TG, dict(F.target_group(target_type="ip"), Targets=[])),
                   (ASG, F.asg()), (INST, {"InstanceId": I1}), (DB, {"DbiResourceId": F.dbi(1)})]
        for type_key, native in samples:
            if bound4.relationships_observed(type_key, native):
                self.assertTrue(bound3.relationships_observed(type_key, native), type_key)
        self.assertEqual(bound4.relationships_observed(TG, dict(F.target_group(), Targets=[])),
                         bound3.relationships_observed(TG, dict(F.target_group(), Targets=[])))

    def test_coverage_is_never_marked_verified(self):
        for r in ("default", "health-denied", "multi-tg-asg"):
            self.assertFalse(run4(RESPONSES[r]())[0].coverage_verified)


# --------------------------------------------------------------------------------------------- F-1

MISSING = object()


def raw_asg(targets, arn=None):
    """A raw ``DescribeAutoScalingGroups`` item; ``targets`` is the ``TargetGroupARNs`` value or ``MISSING``."""
    item = F.asg(arn=arn)
    if targets is MISSING:
        del item["TargetGroupARNs"]
    else:
        item["TargetGroupARNs"] = targets
    return item


def raw_tg(balancers, arn=None):
    """A raw ``DescribeTargetGroups`` item; ``balancers`` is the ``LoadBalancerArns`` value or ``MISSING``."""
    item = F.target_group(arn=arn)
    if balancers is MISSING:
        del item["LoadBalancerArns"]
    else:
        item["LoadBalancerArns"] = balancers
    return item


class ReferenceEvidenceTests(unittest.TestCase):
    """F-1: missing versus explicitly empty reference lists, from raw synthetic provider responses."""

    REL = job4(types=(ASG, TG, LB, INST, SUBNET), mode="scan", skip=("health",))

    def acquire(self, j=None, **responses):
        j = j or self.REL
        doc = produce4(F.responses(**responses), j.document)
        return validate4(doc, j), doc

    def native(self, doc, type_key, uid):
        field = S2.SPECS[type_key].id_field
        return next(r["native"] for r in doc["resources"] if r["type"] == type_key and r["native"][field] == uid)

    def gaps(self, doc):
        return {(g["type"], g["capability"], g["reason"]) for g in doc["gaps"]}

    def test_a_missing_list_is_not_an_observed_empty_list(self):
        for type_key, field, kw, uid in ((ASG, "TargetGroupARNs", {"asgs": [raw_asg(MISSING)]}, F.asg_arn()),
                                         (TG, "LoadBalancerArns", {"tgs": [raw_tg(MISSING)]}, F.tg_arn())):
            acc, doc = self.acquire(**kw)
            self.assertNotIn(field, self.native(doc, type_key, uid), type_key)  # kept, never read as []
            self.assertEqual(cov(acc)[(type_key, "inventory")][0], "complete", type_key)  # the resource stays
            self.assertEqual(cov(acc)[(type_key, "relationships")], ("partial", "full_scan"), type_key)
            self.assertIn((type_key, "relationships", "invalid_response"), self.gaps(doc), type_key)
            self.assertEqual(acc.status, "partial", type_key)
            self.assertFalse(any(e["source"]["uid"] == uid and "car" in e["target"] for e in doc["relationships"]))
            forged = M.forge_complete(doc, ((type_key, "relationships"),))
            exc = refusal(validate4, forged, self.REL)  # a complete claim is refused by the host
            self.assertEqual(exc.code, E.RESULT_INVALID, type_key)
            self.assertIn("contradicted by incomplete relationship evidence", str(exc), type_key)

    def test_an_explicitly_empty_list_stays_complete(self):
        acc, doc = self.acquire(asgs=[raw_asg([])], tgs=[raw_tg([])])
        self.assertEqual(self.native(doc, ASG, F.asg_arn())["TargetGroupARNs"], [])
        self.assertEqual(self.native(doc, TG, F.tg_arn())["LoadBalancerArns"], [])
        self.assertEqual((acc.status, car_edges(doc)), ("complete", set()))
        self.assertEqual(cov(acc)[(ASG, "relationships")][0], "complete")
        self.assertEqual(cov(acc)[(TG, "relationships")][0], "complete")

    def test_valid_lists_keep_their_edges(self):
        acc, doc = self.acquire(asgs=[raw_asg([F.tg_arn()])], tgs=[raw_tg([F.lb_arn()])])
        self.assertEqual(car_edges(doc), {(ASG, "registers_with", host_car(TG, F.tg_arn())),
                                          (TG, "attached_to", host_car(LB, F.lb_arn()))})
        self.assertEqual(acc.status, "complete")

    def test_null_malformed_duplicate_over_bound_and_out_of_scope_lists_refuse_the_item(self):
        tgs17 = [F.tg_arn("t", n) for n in range(1, 18)]
        lbs17 = [F.lb_arn("l", n) for n in range(1, 18)]
        asg_cases = (None, F.tg_arn(), {"x": 1}, [F.tg_arn(), 7], [F.tg_arn(), F.tg_arn()], tgs17,
                     [F.tg_arn(account=M.OTHER)], [F.tg_arn(region="eu-west-1")], [F.tg_arn(partition="aws-cn")])
        tg_cases = (None, F.lb_arn(), {"x": 1}, [F.lb_arn(), 7], [F.lb_arn(), F.lb_arn()], lbs17,
                    [F.lb_arn(account=M.OTHER)], [F.lb_arn(region="eu-west-1")], [F.lb_arn(partition="aws-cn")])
        for type_key, cases, build in ((ASG, asg_cases, lambda v: {"asgs": [raw_asg(v)]}),
                                       (TG, tg_cases, lambda v: {"tgs": [raw_tg(v)]})):
            for value in cases:
                acc, doc = self.acquire(**build(value))
                self.assertFalse([r for r in doc["resources"] if r["type"] == type_key], repr(value))
                self.assertEqual(cov(acc)[(type_key, "inventory")][0], "partial", repr(value))
                self.assertEqual(cov(acc)[(type_key, "relationships")][0], "partial", repr(value))
                self.assertIn((type_key, "relationships", "invalid_response"), self.gaps(doc), repr(value))

    def test_lists_at_the_bound_are_observed_lists(self):
        tgs16 = [F.tg_arn("t", n) for n in range(1, 17)]
        lbs16 = [F.lb_arn("l", n) for n in range(1, 17)]
        acc, doc = self.acquire(asgs=[raw_asg(tgs16)], tgs=[raw_tg(lbs16)])
        self.assertEqual(S2.MAX_REFS, 16)
        self.assertEqual(sum(1 for _s, n, _c in car_edges(doc) if n == "registers_with"), 16)
        self.assertEqual(sum(1 for _s, n, _c in car_edges(doc) if n == "attached_to"), 16)
        self.assertEqual(acc.status, "complete")  # the provider returns the whole list; nothing is truncated here

    def test_mixed_valid_resources_and_incomplete_reference_evidence(self):
        other = F.asg_arn("other-asg", 2)
        acc, doc = self.acquire(asgs=[raw_asg([F.tg_arn()]), raw_asg(MISSING, arn=other)],
                                tgs=[raw_tg([F.lb_arn()]), raw_tg(MISSING, arn=F.tg_arn("api-tg", 2))])
        self.assertEqual({r["native"].get("AutoScalingGroupARN") for r in doc["resources"] if r["type"] == ASG},
                         {F.asg_arn(), other})
        self.assertEqual(car_edges(doc), {(ASG, "registers_with", host_car(TG, F.tg_arn())),
                                          (TG, "attached_to", host_car(LB, F.lb_arn()))})
        self.assertEqual(cov(acc)[(ASG, "relationships")][0], "partial")
        self.assertEqual(cov(acc)[(TG, "relationships")][0], "partial")
        self.assertEqual(cov(acc)[(ASG, "inventory")][0], "complete")
        forged = M.forge_complete(doc, ((ASG, "relationships"), (TG, "relationships")))
        self.assertEqual(refusal(validate4, forged, self.REL).code, E.RESULT_INVALID)

    def test_without_the_relationships_capability_a_missing_list_is_inventory_only(self):
        j = job4(types=(ASG, TG), mode="scan", skip=("health", "relationships"))
        acc, doc = self.acquire(j, asgs=[raw_asg(MISSING)], tgs=[raw_tg(MISSING)])
        self.assertEqual((acc.status, doc["relationships"], doc["gaps"]), ("complete", [], []))
        self.assertNotIn("TargetGroupARNs", self.native(doc, ASG, F.asg_arn()))

    def test_the_03_projection_and_output_are_unchanged(self):
        self.assertEqual(S2.project_asg(raw_asg(MISSING), S2.Scope("aws", ACCOUNT, REGION))["TargetGroupARNs"], [])
        self.assertEqual(S2.project_target_group(raw_tg(MISSING), S2.Scope("aws", ACCOUNT, REGION))["LoadBalancerArns"],
                         [])
        j3 = M.job(types=(ASG, TG), mode="scan", skip=("health",))
        acc3, doc3, _raw, _tr = M.run(F.responses(asgs=[raw_asg(MISSING)], tgs=[raw_tg(MISSING)]), j3)
        self.assertEqual(acc3.status, "complete")  # pinned 0.3 behaviour (no restored edges in 0.3)

    def test_the_host_cannot_detect_an_adapter_that_reads_absence_as_empty(self):
        # Depends on truthful acquisition: an adapter that spells an absent field as [] produces a projection the
        # host cannot tell from an observed empty list. Recorded as a limitation, not hidden.
        with mock.patch.object(A4.Context, "project", lambda self, t, item: S2.PROJECTORS[t](item, self.scope)), \
                mock.patch.object(A4.Context, "relationship_gaps", lambda self, stream: []):
            acc, _doc = self.acquire(asgs=[raw_asg(MISSING)])
        self.assertEqual(acc.status, "complete")

    def test_profile_and_adapter_agree_on_the_reference_lists(self):
        self.assertEqual(RL4.REFERENCE_FIELDS, AP4.REFERENCE_LISTS)
        bound = AP4.PROFILE.for_binding(binding())
        native = S2.project_asg(F.asg(), S2.Scope("aws", ACCOUNT, REGION))
        op = S2.SPECS[ASG].list_operation
        self.assertTrue(bound.admits_resource(ASG, op, native))
        partial = dict(native)
        del partial["TargetGroupARNs"]
        self.assertTrue(bound.admits_resource(ASG, op, partial))
        self.assertFalse(M.P.PROFILE.for_binding(binding()).admits_resource(ASG, op, partial))  # 0.3 unchanged
        for required in S2.INVENTORY_FIELDS[ASG] - {"TargetGroupARNs"}:
            self.assertFalse(bound.admits_resource(ASG, op, {k: v for k, v in partial.items() if k != required}))
        self.assertFalse(bound.admits_resource(ASG, S2.SPECS[TG].list_operation, partial))


# --------------------------------------------------------------------------------------------- F-2

class PartitionBoundaryTests(unittest.TestCase):
    """F-2: a profile bound to another partition (same account and region) never validates a 0.4 result."""

    CN = S2.Scope("aws-cn", ACCOUNT, REGION)

    def cases(self):
        rel = job4(types=(ASG, TG, LB, INST, SUBNET), mode="scan", skip=("health",))
        norel = job4(types=(ASG, TG, LB), mode="scan", skip=("health", "relationships"))
        empty = F.responses(asgs=[F.asg(tgs=[])], tgs=[F.target_group(lbs=[])])
        legacy = job4(types=(INST, SUBNET, M.S.VPC, M.S.SECURITY_GROUP), mode="scan", skip=("health",))
        out = []
        for label, j, src in (("car", rel, None), ("no-relationships", norel, None), ("empty-lists", rel, empty),
                              ("legacy-only", legacy, None)):
            _acc, doc, _raw = run4(src, j)
            out.append((label, j, doc))
        return out

    @staticmethod
    def to_cn(doc):
        text = json.dumps(doc).replace("arn:aws:", "arn:aws-cn:").replace("arn%3Aaws%3A", "arn%3Aaws-cn%3A")
        return json.loads(text)

    def test_a_partition_mismatched_profile_is_refused(self):
        cn = AP4.AwsProfileV4(self.CN)
        self.assertEqual(cn.bound_scope(), AP4.PROFILE.for_binding(binding()).bound_scope())  # the old blind spot
        for label, j, doc in self.cases():
            self.assertIsNone(refusal(validate4, doc, j), label)
            for candidate in (doc, self.to_cn(doc), without_car_edges(self.to_cn(doc))):
                exc = refusal(validate4, candidate, j, binding(), cn)
                self.assertEqual(exc.code, E.RESULT_INVALID, label)
                self.assertIn("partition", str(exc), label)

    def test_contradictory_arn_partitions_are_refused_by_the_correct_profile(self):
        for label, j, doc in self.cases():
            if label == "legacy-only":
                continue  # EC2 identifiers carry no partition
            self.assertEqual(refusal(validate4, self.to_cn(doc), j).code, E.RESULT_FIELD_NOT_ALLOWED, label)

    def test_contradictory_binding_manifest_and_profile_combinations(self):
        _label, j, doc = self.cases()[0]
        cn_binding = binding(partition="aws-cn")
        self.assertEqual(refusal(validate4, doc, j, cn_binding, AP4.PROFILE.for_binding(cn_binding)).code,
                         E.RESULT_JOB_MISMATCH)  # binding vs job
        self.assertEqual(refusal(validate4, doc, j, cn_binding, AP4.AwsProfileV4(self.CN)).code, E.RESULT_JOB_MISMATCH)
        self.assertEqual(refusal(validate4, doc, j, binding(), AP4.PROFILE).code, E.RESULT_INVALID)  # unbound
        self.assertIsNone(AP4.PROFILE.bound_partition())
        self.assertEqual(AP4.PROFILE.for_binding(binding()).bound_partition(), "aws")
        self.assertIsNone(P4.ProviderProfileV4().bound_partition())  # deny by default

        class NotV4(M.P.AwsProfileStage2):  # a 0.3 profile that claims 0.4 without the 0.4 interface
            protocols = (P4.PROTOCOL_VERSION,)
        exc = refusal(validate4, doc, j, binding(), NotV4(S2.Scope("aws", ACCOUNT, REGION)))
        self.assertEqual(exc.code, E.RESULT_INVALID)
        self.assertIn("0.4 provider profile", str(exc))
        self.assertEqual(refusal(validate4, doc, j, binding(), M.P.PROFILE.for_binding(binding())).code,
                         E.RESULT_INVALID)  # the Stage 2 profile is 0.3-only

    def test_the_03_boundary_refuses_a_partition_mismatched_profile(self):
        # Changed expectation: this case was pinned as accepted (test_the_03_boundary_is_unchanged) while the
        # inherited 0.3 weakness awaited an owner decision. The defect is corrected; test_partition_boundary.py
        # covers the 0.3 paths in full.
        j3 = M.job(types=(ASG, TG, LB), mode="scan", skip=("health", "relationships"))
        _acc, doc3, _raw, _tr = M.run(None, j3)
        for candidate in (doc3, self.to_cn(doc3)):
            exc = refusal(P3.validate_result, candidate, j3, MAN3, REG3, binding(), M.P.AwsProfileStage2(self.CN))
            self.assertEqual((exc.code, exc.reason), (E.RESULT_INVALID, "binding_inconsistent"))
            self.assertIn("partition", str(exc))

    def test_the_04_partition_check_stands_on_its_own(self):
        # The shared 0.3 boundary now makes the same comparison first; the 0.4 layer must not depend on it.
        b = binding()
        self.assertIsNone(P4._partition_boundary(b, AP4.PROFILE.for_binding(b)))
        for profile in (AP4.PROFILE, AP4.AwsProfileV4(self.CN)):
            exc = refusal(P4._partition_boundary, b, profile)
            self.assertEqual((exc.code, exc.reason), (E.RESULT_INVALID, "binding_inconsistent"))


# --------------------------------------------------------------------------------------------- F-3

class IdentityDuplicateTests(unittest.TestCase):
    """F-3: duplicates are compared by resolved identity; unresolved name references keep their names."""

    def edge(self, target, name=None, rel="has_member", target_type=INST):
        source = I.make_identity(binding(), ASG, F.asg_arn())
        return P4.AcceptedEdge(rel, source, target_type, target, name, "declared", "autoScalingGroup.instances")

    def test_edge_keys(self):
        i1, i2 = I.make_identity(binding(), INST, I1), I.make_identity(binding(), INST, I2)
        key = P4._edge_key
        self.assertEqual(key(self.edge(i1)), key(self.edge(i1)))  # identical canonical edges
        self.assertEqual(key(self.edge(i1)), key(self.edge(I.make_identity(binding(), INST, I1))))  # legacy/canonical
        self.assertEqual(key(self.edge(i1, "node-a")), key(self.edge(i1, "node-b")))  # differing optional names
        self.assertEqual(key(self.edge(i1, "node-a")), key(self.edge(i1)))
        self.assertNotEqual(key(self.edge(i1)), key(self.edge(i2)))  # different identities
        self.assertNotEqual(key(self.edge(None, "a")), key(self.edge(None, "b")))  # distinct unresolved names
        self.assertEqual(key(self.edge(None, "a")), key(self.edge(None, "a")))
        self.assertNotEqual(key(self.edge(None, "a")), key(self.edge(i1, "a")))  # resolved is never unresolved
        other_tenant = I.make_identity(binding(tenant="44444444-4444-4444-8444-444444444444"), INST, I1)
        self.assertNotEqual(key(self.edge(i1)), key(self.edge(other_tenant)))

    class Extra(AP4.AwsProfileV4):
        """Test-only: the 0.4 AWS derivation plus fixed extra edges (synthetic, never used outside tests)."""

        extra = ()

        def derive(self, objects):
            return super().derive(objects) + [json.loads(json.dumps(e)) for e in self.extra]

    def outcome(self, make_extra):
        j = job4(types=(ASG, TG, LB, INST, SUBNET), mode="scan", skip=("health",))
        _acc, doc, _raw = run4(j=j)
        member = next(e for e in doc["relationships"] if e["name"] == "has_member")
        canonical = next(e for e in doc["relationships"] if e["name"] == "registers_with")
        extra = make_extra(member, canonical)
        profile = type("P", (self.Extra,), {"extra": extra})(S2.Scope("aws", ACCOUNT, REGION))
        doc = json.loads(json.dumps(doc))
        doc["relationships"] += json.loads(json.dumps(extra))
        return refusal(validate4, doc, j, binding(), profile), doc, j, profile

    @staticmethod
    def named(edge, name):
        return dict(edge, target=dict(edge["target"], name=name))

    def test_resolved_targets_with_differing_optional_names_are_one_edge(self):
        for extra in (lambda m, c: [self.named(m, "node-a")],
                      lambda m, c: [self.named(m, "node-a"), self.named(m, "node-b")]):
            exc, *_ = self.outcome(extra)
            self.assertEqual(exc.code, E.RELATIONSHIP_REJECTED)
            self.assertIn("duplicate", str(exc))

    def test_legacy_and_canonical_forms_of_one_identity_are_one_edge(self):
        def canonical_member(m, _c):
            return [dict(m, target={"type": INST, "car": host_car(INST, m["target"]["uid"])})]
        for extra in (canonical_member,
                      lambda m, c: [self.named(m, "node-a"),
                                    dict(m, target={"type": INST, "car": host_car(INST, m["target"]["uid"])})]):
            exc, *_ = self.outcome(extra)
            self.assertEqual(exc.code, E.RELATIONSHIP_REJECTED)
            self.assertIn("duplicate", str(exc))

    def test_distinct_unresolved_name_references_are_kept(self):
        def unresolved(m, c):
            return [dict(m, target={"type": INST, "uid": None, "name": "a", "namespace": None}),
                    dict(m, target={"type": INST, "uid": None, "name": "b", "namespace": None}),
                    dict(c, target={"type": TG, "uid": None, "name": "web-tg", "namespace": None})]
        exc, doc, j, profile = self.outcome(unresolved)
        self.assertIsNone(exc)
        acc = validate4(doc, j, binding(), profile)
        names = sorted((e.name, e.target_name) for e in acc.relationships if e.target is None)
        self.assertEqual(names, [("has_member", "a"), ("has_member", "b"), ("registers_with", "web-tg")])
        exc, *_ = self.outcome(lambda m, c: unresolved(m, c) + [unresolved(m, c)[0]])
        self.assertEqual(exc.code, E.RELATIONSHIP_REJECTED)  # the same unresolved name twice is a duplicate


# --------------------------------------------------------------------------------------------- privacy

class PrivacyTests(unittest.TestCase):
    def scenarios(self):
        for name, resp, _j in M.scenarios():
            yield name, resp, job4()

    def assert_clean(self, text, where):
        for canary in F.CANARY_VALUES:
            self.assertNotIn(canary, text, f"{canary} in {where}")

    def test_no_canary_reaches_bytes_identifiers_or_accepted_results(self):
        for name, resp, j in self.scenarios():
            acc, doc, raw = run4(resp, j)
            self.assert_clean(raw.decode("utf-8"), name)
            self.assert_clean(repr(acc), name)
            for edge in acc.relationships:
                self.assert_clean(edge.target.car if edge.target else "", name)

    def test_canonical_identifiers_carry_only_reviewed_identifiers(self):
        acc, doc, _raw = run4(RESPONSES["multi-tg-asg"]())
        for e in doc["relationships"]:
            if "car" in e["target"]:
                provider, partition, scope, type_key, native = I.parse_car(e["target"]["car"])
                self.assertEqual((provider, partition, scope, type_key), ("aws", "aws", (ACCOUNT, REGION),
                                                                          e["target"]["type"]))
                self.assertTrue(S2.ARNS[type_key].fullmatch(native), native)

    def test_restricted_1_is_unchanged(self):
        acc, doc, _raw = run4(RESPONSES["events"]())
        self.assertEqual(doc["principals"], [])
        self.assertTrue(doc["events"])
        for event in doc["events"]:
            self.assertEqual(event["actor"]["availability"], "withheld")
            self.assertIsNone(event["actor"]["principal"])
        self.assertEqual(acc.acceptance_profile, P3.ACCEPTANCE_PROFILE)
        self.assertEqual(acc.coverage_assertion, P3.COVERAGE_ASSERTION)
        self.assertEqual(job4().document["actor_policy"], "withhold")

    def test_nothing_is_logged(self):
        with self.assertNoLogs(level="DEBUG"):
            for _name, resp, j in self.scenarios():
                run4(resp, j)


# --------------------------------------------------------------------------------------------- activation

class ActivationTests(unittest.TestCase):
    def users(self, needle):
        return {p.relative_to(REPO).as_posix() for p in (REPO / "src").rglob("*.py")
                if needle in p.read_text(encoding="utf-8")}

    def test_04_is_not_activated_in_the_worker_scheduler_agent_or_runtime(self):
        # Extended for the inactive Stage 3A modules (documented in the Stage 3A record): they build on the 0.4 path
        # and are themselves used by tests only.
        profile, adapters = "src/cloud_autopsy/app/", "src/cloud_autopsy/worker/adapters/aws_adapter/"
        # Stage 3B-1 GO: the inactive 0.5 module reuses the 0.4 edge rules (see test_protocol_v5.ActivationTests).
        self.assertEqual(self.users("protocol_v4"), {profile + "aws_profile_v4.py", profile + "aws_profile_stage3a.py",
                                                     "src/cloud_autopsy/core/protocol_v5.py"})
        self.assertEqual(self.users("aws_profile_v4"), {profile + "aws_profile_stage3a.py"})
        self.assertEqual(self.users("adapter_v4"), {adapters + "adapter_stage3a.py"})
        self.assertEqual(self.users("relationships_v4"), {profile + "aws_profile_v4.py", adapters + "adapter_v4.py",
                                                          adapters + "relationships_stage3a.py"})
        for unused in ("aws_profile_stage3a", "adapter_stage3a"):
            self.assertEqual(self.users(unused), set())
        self.assertEqual(self.users("import car"), {"src/cloud_autopsy/worker/adapters/aws_adapter/relationships_v4.py"})
        self.assertEqual(self.users(P4.PROTOCOL_VERSION),
                         {"src/cloud_autopsy/core/protocol_v4.py",
                          "src/cloud_autopsy/worker/adapters/aws_adapter/adapter_v4.py"})


if __name__ == "__main__":
    unittest.main()
