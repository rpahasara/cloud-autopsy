"""Authenticated custody (findings F6, F7): SSH signatures over the trust root, signer registry, appointments,
declarations and custodian anchors.

SYNTHETIC TEST MATERIAL ONLY. Every key here is generated per test class in a temporary directory, every principal
starts with ``synthetic-test-``, every record is marked ``test_only``, and none of it is an appointment or an
independence declaration of any real person. The kit accepts such material only through the Python API with
``allow_test=True`` (never from the command line), and a gate passed on it never authorizes an evaluation.
"""

import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pk_fixtures import KIT, ExampleSession, K, KitError, L, S, tmpdir

import pk_sign as G
from pk_common import PROTOCOL, digest, sha256

RESTRICTIONS = json.loads((KIT / "author-restrictions.json").read_text(encoding="utf-8"))
CANDIDATE = json.loads((KIT / "candidate-7796c08.json").read_text(encoding="utf-8"))["candidate_commit"]
TOOLKIT_SHA = "5" * 64          # synthetic toolkit manifest digest
T0 = "2026-12-01T00:00:00Z"
T1 = "2026-12-02T00:00:00Z"
T2 = "2026-12-03T00:00:00Z"
FAR = "2099-01-01T00:00:00Z"
PEOPLE = {role: f"synthetic-test-{role.replace('_', '-')}" for role in S.ROLES}


class Keys:
    """Throwaway ed25519 keys made with ssh-keygen, used to sign synthetic fixtures (test only)."""

    def __init__(self, root):
        self.root = root
        self.exe = G.ssh_keygen()

    def make(self, name):
        path = self.root / name
        if not path.exists():
            subprocess.run([self.exe, "-q", "-t", "ed25519", "-N", "", "-C", "synthetic-test-key", "-f", str(path)],
                           check=True, capture_output=True)
        return " ".join((self.root / f"{name}.pub").read_text(encoding="ascii").split()[:2])

    def sign(self, path, name, namespace):
        sig = Path(str(path) + ".sig")
        if sig.exists():
            sig.unlink()
        subprocess.run([self.exe, "-q", "-Y", "sign", "-f", str(self.root / name), "-n", namespace, str(path)],
                       check=True, capture_output=True)
        return sig


def write(path, doc):
    path.write_bytes((json.dumps(doc, indent=1, sort_keys=True) + "\n").encode("utf-8"))
    return path


class Custody:
    """A complete, consistent set of signed synthetic custody material, rebuilt per test so tests can damage it."""

    def __init__(self, test, keys):
        self.test, self.keys = test, keys
        self.dir = tmpdir(test)
        self.owner = keys.make("owner")
        self.pub = {role: keys.make(role) for role in S.ROLES}
        self.root = {"record_version": G.TRUST_ROOT_VERSION, "owner_principal": "synthetic-test-owner",
                     "public_key": self.owner, "key_fingerprint": G.fingerprint(self.owner),
                     "established_utc": T0, "channel": "synthetic test fixture (no real channel)", "test_only": True}
        self.root_path = write(self.dir / "trust-root.json", self.root)
        self.registry = {"record_version": G.REGISTRY_VERSION, "registry_id": "synthetic-test-registry", "serial": 1,
                         "supersedes_sha256": None, "issued_utc": T0, "owner_fingerprint": self.root["key_fingerprint"],
                         "test_only": True, "revoked": [],
                         "signers": [{"principal": PEOPLE[r], "person_ref": f"synthetic-person-{r}", "roles": [r],
                                      "public_key": self.pub[r], "key_fingerprint": G.fingerprint(self.pub[r])}
                                     for r in S.ROLES]}
        self.registries = [self.sign_doc("registry-1.json", self.registry, "owner", "registry")]
        self.declarations = {r: self.declaration(r) for r in S.ROLES}
        self.appointments = {
            "record_version": S.APPOINTMENTS_VERSION, "appointment_id": "synthetic-test-appointments-1",
            "appointed_by": "product_owner", "owner_fingerprint": self.root["key_fingerprint"],
            "registry_id": "synthetic-test-registry", "registry_sha256": sha256(self.registries[0].read_bytes()),
            "protocol": PROTOCOL, "candidate_commit": CANDIDATE, "toolkit_manifest_sha256": TOOLKIT_SHA,
            "recorded_utc": T2, "expires_utc": FAR, "test_only": True,
            "roles": {r: {"person_ref": f"synthetic-person-{r}", "principal": PEOPLE[r],
                          "key_fingerprint": G.fingerprint(self.pub[r]), "appointed_utc": T1,
                          "declaration_sha256": sha256(self.declarations[r].read_bytes())} for r in S.ROLES}}
        self.appointments_path = self.sign_doc("appointments.json", self.appointments, "owner", "appointments")

    def sign_doc(self, name, doc, key, kind):
        path = write(self.dir / name, doc)
        self.keys.sign(path, key, G.NAMESPACES[kind])
        return path

    def declaration(self, role, signer=None, **over):
        doc = {"record_version": S.DECLARATION_VERSION, "declaration_id": f"synthetic-test-decl-{role}",
               "person_ref": f"synthetic-person-{role}", "principal": PEOPLE[role],
               "key_fingerprint": G.fingerprint(self.pub[role]), "role": role, "protocol": PROTOCOL,
               "candidate_commit": CANDIDATE, "test_only": True, "declared_utc": T1, "engine_developer": False,
               "tuned_engine": False, "exposure": {"product_code": False, "tools_eval": False,
                                                   "ca_p2_007_material": False, "phase2_records": False},
               "author_restrictions_sha256": digest(RESTRICTIONS), "conflicts": "",
               "attestation": "SYNTHETIC TEST FIXTURE — not a declaration by any person"}
        doc.update(over)
        return self.sign_doc(f"decl-{role}.json", doc, signer or role, "declaration")

    def resign_appointments(self, key="owner", kind="appointments"):
        self.appointments_path = self.sign_doc("appointments.json", self.appointments, key, kind)

    def ctx(self, allow_test=True, fingerprint=None, registries=None, candidate=CANDIDATE, toolkit=TOOLKIT_SHA):
        return G.custody(self.root_path, fingerprint or self.root["key_fingerprint"],
                         self.registries if registries is None else registries, candidate, toolkit, allow_test)

    def gate(self, **kw):
        return K.independence_gate(self.appointments_path, dict(self.declarations), RESTRICTIONS, self.ctx(**kw))

    def next_registry(self, **change):
        prev = json.loads(self.registries[-1].read_text(encoding="utf-8"))
        doc = dict(prev, serial=prev["serial"] + 1, supersedes_sha256=sha256(self.registries[-1].read_bytes()),
                   issued_utc=T2)
        doc.update(change)
        self.registries.append(self.sign_doc(f"registry-{doc['serial']}.json", doc, "owner", "registry"))
        return doc


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.keydir = Path(tempfile.mkdtemp(prefix="ca-pk-keys-"))
        cls.keys = Keys(cls.keydir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.keydir, True)

    def setUp(self):
        self.c = Custody(self, self.keys)

    def refused(self, pattern, fn, *a, **kw):
        with self.assertRaisesRegex(KitError, pattern):
            fn(*a, **kw)


class Positive(Base):
    def test_gate_passes_on_signed_synthetic_material_but_never_authorizes(self):
        gate = self.c.gate()
        self.assertTrue(gate["test_only"])
        self.assertEqual(gate["label"], G.TEST_LABEL)
        self.assertEqual(len(gate["signatures"]), 1 + len(S.ROLES))
        self.assertEqual({s["namespace"] for s in gate["signatures"]}, {"ca-pk-appointments", "ca-pk-declaration"})
        self.assertEqual(gate["custody"]["custodian"]["principal"], PEOPLE["truth_custodian"])
        self.refused("synthetic test material", K.require_mode, "independent", gate)

    def test_each_namespace_verifies(self):
        out = G.verify_signature(self.c.registries[0].read_bytes(), Path(str(self.c.registries[0]) + ".sig")
                                 .read_bytes(), "synthetic-test-owner", "ca-pk-signers", self.c.owner)
        self.assertEqual(out["key_fingerprint"], self.c.root["key_fingerprint"])

    def test_rotation_keeps_bound_material_valid(self):
        new = self.keys.make("scorer_1-rotated")
        signers = copy.deepcopy(self.c.registry["signers"])
        for s in signers:
            if s["principal"] == PEOPLE["scorer_1"]:
                s.update(public_key=new, key_fingerprint=G.fingerprint(new))
        self.c.next_registry(signers=signers)
        gate = self.c.gate()
        self.assertEqual(gate["custody"]["registry_current_serial"], 2)

    def test_signed_anchors_release_truth(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        s.execute()
        s.freeze_and_anchor()
        seal = dict(s.seal, mode="independent", appointments_sha256=sha256(self.c.appointments_path.read_bytes()))
        gate = self.c.gate()
        items = []
        for i, a in enumerate(s.anchors):
            body = G.make_signed_anchor_body(dict(a, custodian_ref=PEOPLE["truth_custodian"]), seal)
            p = write(self.c.dir / f"anchor-{i}.json", body)
            self.keys.sign(p, "truth_custodian", "ca-pk-anchor")
            items.append(G.read_signed(p, "anchor"))
        docs, auth = G.verify_anchors(gate["custody"], seal, items)
        # The independent-mode lock (D12) refuses release while D9 and S2 are unresolved, even when authenticated.
        self.refused("independent mode is locked", K.release_truth, seal, s.outputs, s.freeze, docs,
                     K.DirectoryTruthStore(s.store), auth)
        # The checks behind the lock, exercised in-process only by lifting the lock for this test.
        with mock.patch.object(K, "UNRESOLVED_INDEPENDENT_PREREQUISITES", ()):
            truths, _, report = K.release_truth(seal, s.outputs, s.freeze, docs, K.DirectoryTruthStore(s.store),
                                                auth)
        self.assertIn("EX-R1a", truths)
        self.refused("not authenticated", K.release_truth, seal, s.outputs, s.freeze, docs,
                     K.DirectoryTruthStore(s.store), None)
        self.refused("not authenticated", K.release_truth, seal, s.outputs, s.freeze, docs[:1],
                     K.DirectoryTruthStore(s.store), auth)


class TrustRoot(Base):
    def test_fingerprint_must_come_from_outside(self):
        self.refused("out of band", G.custody, self.c.root_path, "", self.c.registries, CANDIDATE, TOOLKIT_SHA,
                     True)
        other = G.fingerprint(self.keys.make("scorer_2"))
        self.refused("independently obtained owner fingerprint", self.c.ctx, fingerprint=other)

    def test_test_material_refused_outside_test_mode(self):
        self.refused("synthetic test material", self.c.ctx, allow_test=False)

    def test_real_material_refused_in_test_mode(self):
        doc = dict(self.c.root, test_only=False, owner_principal="owner")
        write(self.c.root_path, doc)
        self.refused("test mode accepts only", self.c.ctx)

    def test_substituted_trust_root_key(self):
        doc = dict(self.c.root, public_key=self.c.pub["executor"])
        write(self.c.root_path, doc)
        self.refused("does not match public_key", self.c.ctx)

    def test_missing_ssh_keygen_fails_closed(self):
        with mock.patch.object(G.shutil, "which", return_value=None):
            self.refused("ssh-keygen .* not found", self.c.ctx)


class Registry(Base):
    def test_registry_signed_by_someone_else(self):
        self.c.keys.sign(self.c.registries[0], "executor", "ca-pk-signers")
        self.refused("signature by synthetic-test-owner refused", self.c.ctx)

    def test_registry_altered_after_signing(self):
        p = self.c.registries[0]
        p.write_bytes(p.read_bytes().replace(b'"serial": 1', b'"serial": 1 '))
        self.refused("refused", self.c.ctx)

    def test_namespace_separation(self):
        self.c.keys.sign(self.c.registries[0], "owner", "ca-pk-appointments")
        self.refused("refused", self.c.ctx)

    def test_shared_keys_refused(self):
        signers = copy.deepcopy(self.c.registry["signers"])
        signers[1].update(public_key=signers[0]["public_key"], key_fingerprint=signers[0]["key_fingerprint"])
        self.c.registries = [self.c.sign_doc("r.json", dict(self.c.registry, signers=signers), "owner", "registry")]
        self.refused("never shared", self.c.ctx)
        signers = copy.deepcopy(self.c.registry["signers"])
        signers[0].update(public_key=self.c.owner, key_fingerprint=self.c.root["key_fingerprint"])
        self.c.registries = [self.c.sign_doc("r.json", dict(self.c.registry, signers=signers), "owner", "registry")]
        self.refused("never shared", self.c.ctx)

    def test_wildcard_or_spaced_principal_refused(self):
        for bad in ("*", "synthetic-test-a b", 'synthetic-test-"x"', "synthetic-test-a,b"):
            signers = copy.deepcopy(self.c.registry["signers"])
            signers[0]["principal"] = bad
            self.refused("does not match|test principals", G.validate_registry, dict(self.c.registry, signers=signers))

    def test_one_person_one_principal(self):
        signers = copy.deepcopy(self.c.registry["signers"])
        signers[1]["person_ref"] = signers[0]["person_ref"]
        self.refused("exactly one principal", G.validate_registry, dict(self.c.registry, signers=signers))

    def test_rollback_gap_and_fork_refused(self):
        self.c.next_registry()
        self.c.next_registry()
        r1, r2, r3 = self.c.registries
        self.refused("chain broken", self.c.ctx, registries=[r1, r3])            # gap
        self.refused("chain broken", self.c.ctx, registries=[r2, r1])            # rollback
        fork = json.loads(r3.read_text(encoding="utf-8"))
        fork["supersedes_sha256"] = "0" * 64
        f = self.c.sign_doc("fork.json", fork, "owner", "registry")
        self.refused("chain broken", self.c.ctx, registries=[r1, r2, f])        # fork

    def test_unregistered_role_refused(self):
        signers = copy.deepcopy(self.c.registry["signers"])
        signers[1]["roles"] = ["scorer_1"]           # truth_custodian's principal loses its role
        self.c.registries = [self.c.sign_doc("registry-1.json", dict(self.c.registry, signers=signers), "owner",
                                             "registry")]
        self.c.appointments["registry_sha256"] = sha256(self.c.registries[0].read_bytes())
        self.c.resign_appointments()
        self.refused("not registered for truth_custodian", self.c.gate)


class Revocation(Base):
    def revoke(self, role):
        signers = [s for s in self.c.registry["signers"] if s["principal"] != PEOPLE[role]]
        self.c.next_registry(signers=signers, revoked=[{"public_key": self.c.pub[role],
                                                        "key_fingerprint": G.fingerprint(self.c.pub[role]),
                                                        "revoked_utc": T2, "reason": "synthetic test revocation"}])

    def test_revoked_appointee_refused(self):
        self.revoke("scorer_2")
        self.refused("scorer_2.*revoked", self.c.gate)

    def test_revoked_custodian_refused(self):
        self.revoke("truth_custodian")
        self.refused("truth_custodian.*revoked", self.c.gate)

    def test_ssh_revocation_list_enforced(self):
        decl = self.c.declarations["scorer_1"]
        with self.assertRaisesRegex(KitError, "revoked"):
            G.verify_signature(decl.read_bytes(), Path(str(decl) + ".sig").read_bytes(), PEOPLE["scorer_1"],
                               "ca-pk-declaration", self.c.pub["scorer_1"], [self.c.pub["scorer_1"]])

    def test_revocation_cannot_be_withdrawn(self):
        self.revoke("scorer_2")
        self.c.next_registry(revoked=[])
        self.refused("withdraws a revocation", self.c.ctx)

    def test_revoked_key_cannot_stay_a_signer(self):
        reg = dict(self.c.registry, revoked=[{"public_key": self.c.pub["executor"],
                                              "key_fingerprint": G.fingerprint(self.c.pub["executor"]),
                                              "revoked_utc": T2, "reason": "x"}])
        self.refused("still listed as a signer", G.validate_registry, reg)


class Appointments(Base):
    def test_signed_by_an_appointee_not_the_owner(self):
        self.c.resign_appointments(key="executor")
        self.refused("signature by synthetic-test-owner refused", self.c.gate)

    def test_wrong_namespace(self):
        self.c.resign_appointments(kind="declaration")
        self.refused("refused", self.c.gate)

    def test_altered_after_signing(self):
        p = self.c.appointments_path
        p.write_bytes(p.read_bytes().replace(b"synthetic-test-appointments-1", b"synthetic-test-appointments-2"))
        self.refused("refused", self.c.gate)

    def test_bindings(self):
        self.refused("different candidate_commit", self.c.gate, candidate="0" * 40)
        self.refused("different toolkit_manifest_sha256", self.c.gate, toolkit="6" * 64)
        self.c.appointments["protocol"] = "docs/other.md"
        self.c.resign_appointments()
        self.refused("different protocol", self.c.gate)

    def test_registry_binding_and_replay_under_newer_registry(self):
        self.c.next_registry()
        self.refused("different registry_sha256", self.c.gate, registries=self.c.registries[1:])

    def test_expired(self):
        self.c.appointments.update(recorded_utc="2026-01-01T00:00:00Z", expires_utc="2026-01-02T00:00:00Z")
        for r in S.ROLES:
            self.c.appointments["roles"][r]["appointed_utc"] = "2025-12-31T00:00:00Z"
        self.c.resign_appointments()
        self.refused("expired", self.c.gate)

    def test_unsigned_appointments(self):
        Path(str(self.c.appointments_path) + ".sig").unlink()
        self.refused("signature .* is missing", self.c.gate)

    def test_old_unsigned_version_refused(self):
        self.c.appointments["record_version"] = "ca-pk-appointments/0.1"
        self.c.resign_appointments()
        self.refused("record_version", self.c.gate)

    def test_key_binding_must_match_registry(self):
        self.c.appointments["roles"]["scorer_1"]["key_fingerprint"] = G.fingerprint(self.c.pub["scorer_2"])
        self.c.resign_appointments()
        self.refused("differ from the signer registry", self.c.gate)

    def test_separation_of_duties_still_enforced(self):
        signers = [s for s in copy.deepcopy(self.c.registry["signers"]) if s["principal"] != PEOPLE["truth_custodian"]]
        for s in signers:
            if s["principal"] == PEOPLE["executor"]:
                s["roles"] = ["executor", "truth_custodian"]
        self.c.registries = [self.c.sign_doc("registry-1.json", dict(self.c.registry, signers=signers), "owner",
                                             "registry")]
        a = self.c.appointments
        a["registry_sha256"] = sha256(self.c.registries[0].read_bytes())
        a["roles"]["truth_custodian"] = dict(a["roles"]["executor"])
        self.c.declarations["truth_custodian"] = self.c.declaration("truth_custodian", signer="executor",
                                                                    principal=PEOPLE["executor"],
                                                                    person_ref="synthetic-person-executor",
                                                                    key_fingerprint=G.fingerprint(self.c.pub["executor"]))
        a["roles"]["truth_custodian"]["declaration_sha256"] = sha256(
            self.c.declarations["truth_custodian"].read_bytes())
        self.c.resign_appointments()
        self.refused("executor and truth_custodian must be different people", self.c.gate)


class Declarations(Base):
    def test_missing(self):
        with self.assertRaisesRegex(KitError, "no independence declaration supplied"):
            K.independence_gate(self.c.appointments_path, {}, RESTRICTIONS, self.c.ctx())

    def test_signed_by_another_appointee(self):
        # Same bytes, so the appointments still name it; only the signature is another appointee's.
        self.c.declarations["scorer_1"] = self.c.declaration("scorer_1", signer="scorer_2")
        self.refused("scorer_1: .*signature by synthetic-test-scorer-1 refused", self.c.gate)

    def test_altered_after_signing(self):
        p = self.c.declarations["adjudicator"]
        p.write_bytes(p.read_bytes().replace(b'"conflicts": ""', b'"conflicts": "x"'))
        self.refused("does not match the appointments record", self.c.gate)

    def test_bound_to_another_candidate(self):
        self.c.declarations["executor"] = self.c.declaration("executor", candidate_commit="1" * 40)
        self.c.appointments["roles"]["executor"]["declaration_sha256"] = sha256(
            self.c.declarations["executor"].read_bytes())
        self.c.resign_appointments()
        self.refused("different candidate_commit", self.c.gate)

    def test_engine_developer_cannot_score(self):
        self.c.declarations["scorer_2"] = self.c.declaration("scorer_2", engine_developer=True)
        self.c.appointments["roles"]["scorer_2"]["declaration_sha256"] = sha256(
            self.c.declarations["scorer_2"].read_bytes())
        self.c.resign_appointments()
        self.refused("built or tuned the engine", self.c.gate)

    def test_not_an_ssh_signature(self):
        Path(str(self.c.declarations["executor"]) + ".sig").write_bytes(b"not a signature")
        self.refused("not an armored SSH signature", self.c.gate)


class Anchors(Base):
    def setUp(self):
        super().setUp()
        self.gate = self.c.gate()
        self.seal = {"seal_sha256": "a" * 64, "candidate_commit": CANDIDATE, "toolkit_manifest_sha256": TOOLKIT_SHA,
                     "appointments_sha256": sha256(self.c.appointments_path.read_bytes())}
        self.base = {"anchor_version": S.ANCHOR_VERSION, "session_id": "synthetic-session", "seq": 1,
                     "entry_sha256": "b" * 64, "anchored_utc": T2, "custodian_ref": PEOPLE["truth_custodian"],
                     "outputs_aggregate_sha256": None}

    def anchor(self, name="a.json", key="truth_custodian", seal=None, **over):
        body = G.make_signed_anchor_body(dict(self.base, **over), seal or self.seal)
        p = write(self.c.dir / name, body)
        self.keys.sign(p, key, "ca-pk-anchor")
        return G.read_signed(p, "anchor")

    def test_good(self):
        docs, auth = G.verify_anchors(self.gate["custody"], self.seal, [self.anchor()])
        self.assertTrue(auth["anchors_authenticated"])

    def test_signed_by_the_executor(self):
        self.refused("refused", G.verify_anchors, self.gate["custody"], self.seal, [self.anchor(key="executor")])

    def test_replayed_from_another_seal(self):
        other = dict(self.seal, seal_sha256="c" * 64)
        self.refused("different seal_sha256", G.verify_anchors, self.gate["custody"], self.seal,
                     [self.anchor(seal=other)])

    def test_unsigned_internal_anchor_refused(self):
        p = write(self.c.dir / "u.json", self.base)
        self.keys.sign(p, "truth_custodian", "ca-pk-anchor")
        self.refused("ca-pk-anchor/0.2", G.verify_anchors, self.gate["custody"], self.seal,
                     [G.read_signed(p, "anchor")])

    def test_duplicate(self):
        a = self.anchor()
        self.refused("duplicate", G.verify_anchors, self.gate["custody"], self.seal, [a, a])

    def test_wrong_namespace(self):
        p = write(self.c.dir / "n.json", G.make_signed_anchor_body(self.base, self.seal))
        self.keys.sign(p, "truth_custodian", "ca-pk-declaration")
        self.refused("refused", G.verify_anchors, self.gate["custody"], self.seal, [G.read_signed(p, "anchor")])


class CommandLine(Base):
    def kit(self, *args):
        done = subprocess.run([sys.executable, "-I", str(KIT / "kit.py"), *map(str, args)], capture_output=True)
        return done.returncode, done.stderr.decode("utf-8", "replace")

    def test_cli_refuses_test_material(self):
        rc, err = self.kit("verify-signature", "--kind", "registry", "--file", self.c.registries[0],
                           "--trust-root", self.c.root_path, "--owner-fingerprint", self.c.root["key_fingerprint"])
        self.assertEqual(rc, 1)
        self.assertIn("synthetic test material", err)

    def test_cli_gate_needs_the_trust_root(self):
        rc, err = self.kit("independence-gate", "--appointments", self.c.appointments_path)
        self.assertEqual(rc, 1)
        self.assertIn("KIT ERROR", err)


if __name__ == "__main__":
    unittest.main()
