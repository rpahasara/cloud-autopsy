"""CA-MS-06 Stage 3B-1: ``ca-adapter-protocol/0.5`` and ``ca-resource-registry/0.3`` (provider-neutral).

Synthetic only: two invented providers, no process, network, account, SDK or credential. Every expected outcome comes
from the approved design (``docs/architecture/protocol-0.3/aws-stage3b-s3-design.md``, sections 5, 6 and 13) and from
``ca-invocation-0.5.json``, whose values were computed without the product code. None is taken from its output.
The invocation ledger has its own module, ``test_invocation_v5``.
"""

import ast
import copy
import dataclasses
import inspect
import itertools
import json
import threading
import unittest
from unittest import mock

import protocol_v5_fixtures as X
from cloud_autopsy.core import errors as E
from cloud_autopsy.core import identity as I
from cloud_autopsy.core import invocation_v5 as L
from cloud_autopsy.core import protocol as P1
from cloud_autopsy.core import protocol_v2 as P2
from cloud_autopsy.core import protocol_v3 as P3
from cloud_autopsy.core import protocol_v4 as P4
from cloud_autopsy.core import protocol_v5 as P5
from cloud_autopsy.core import registry as R
from cloud_autopsy.core import registry_v3 as R3

V, REPO, refusal = X.VECTORS, X.REPO, X.refusal
REG, MAN, BIND = X.REGISTRIES["alpha"], X.MANIFESTS["alpha"], X.BINDINGS["alpha"]
OLDER = (P1, P2, P3, P4)
OLDER_READS = ("registry_id", "digest", "types", "entry", "extract", "normalize", "sanitize", "capability_status")
CORE = REPO / "src" / "cloud_autopsy" / "core"
MODULES = {"protocol_v5": P5, "registry_v3": R3, "invocation_v5": L}


def patched(document, changes):
    """A copy of ``document`` with each ``[path, value]`` applied; ``{"$delete": true}`` removes the member."""
    out = copy.deepcopy(document)
    for path, value in changes:
        target = out
        for part in path[:-1]:
            target = target[part]
        if value == {"$delete": True}:
            del target[path[-1]]
        else:
            target[path[-1]] = copy.deepcopy(value)
    return out


def old_registry(name="alpha"):
    """The same types as an older host would know them: a 0.2 registry with a path as the generation."""
    doc = copy.deepcopy(X.REGISTRY_DOCS[name])
    doc["contract_version"] = R.REGISTRY_VERSION_V2
    for item in doc["types"]:
        if item["identity"].pop("scope") == "owner":
            item["identity"]["generation"] = item["identity"]["native_id"]
    return R.from_document(doc)


def older_manifest(module, registry, name="alpha", digest=None):
    """The 0.5 manifest of a provider, restated for an older version and registry."""
    doc = copy.deepcopy(X.MANIFEST_DOCS[name])
    doc["contract_version"] = module.PROTOCOL_VERSION
    doc["registry"]["registry_digest"] = digest or registry.digest
    if module in (P1, P2):
        for field in ("evidence_sources", "capabilities"):
            del doc[field]
    if module is P1:
        for field in ("acquisition_scopes", "operation_permissions"):
            del doc[field]
    return doc


def older_job(module, manifest, registry, types=(X.BUCKET,)):
    b, ops = BIND, sorted(X.LIST[t] for t in types)
    if module is P1:
        return P1.authorize_job(manifest, registry, b, X.JOB_ID, list(types), ops)
    if module is P2:
        return P2.authorize_job(manifest, registry, b, X.JOB_ID, list(types), ops, (), acquisition_scope="cluster",
                                grant=X.grant(b))
    return module.authorize_job(manifest, registry, b, X.JOB_ID, list(types), ops,
                                [{"type": t, "capability": "inventory"} for t in types], (), None,
                                acquisition_scope="cluster", grant=X.grant(b))


class OldProfile(P4.ProviderProfileV4):
    """An older trusted profile that would admit everything, for the isolation tests."""
    provider, protocols = "alpha", (P2.PROTOCOL_VERSION, P3.PROTOCOL_VERSION, P4.PROTOCOL_VERSION)

    def __init__(self, configuration=None):
        self.configuration = configuration

    def conforms(self, type_key, native):
        return True

    def derive(self, objects):
        return []

    def admits_resource(self, type_key, operation, native):
        return True

    def bound_scope(self):
        return BIND.scope

    def bound_partition(self):
        return BIND.partition

    def trusted_configuration(self):
        return self.configuration


# --------------------------------------------------------------------------------------------- registry 0.3

class RegistryTests(unittest.TestCase):
    def test_the_vector_registries_and_their_digests(self):
        for name, registry in X.REGISTRIES.items():
            with self.subTest(name):
                self.assertEqual(registry.document_digest, V["registry_digests"][name])
                self.assertEqual(registry.identifier, X.REGISTRY_DOCS[name]["registry_id"])
                self.assertEqual({t for t in registry.type_keys if registry.owner_scoped(t)}, {X.OWNED[name]})
                raw = (X.VECTOR_DIR / V["registries"][name]).read_bytes()
                self.assertTrue(raw.isascii() and b"\r" not in raw)
                self.assertEqual(R3.load(raw).document_digest, registry.document_digest)

    def test_every_refused_registry(self):
        self.assertGreaterEqual(len(V["registry_refused"]), 28)
        for case in V["registry_refused"]:
            with self.subTest(case["id"]):
                doc = patched(X.REGISTRY_DOCS[case["base"]], case["set"])
                exc = refusal(R3.from_document, doc)
                self.assertIsInstance(exc, E.RegistryError)
                self.assertEqual(exc.code, case["code"])

    def test_malformed_input_is_a_refusal_and_never_an_exception(self):
        base = X.REGISTRY_DOCS["alpha"]
        values = (None, True, 0, 1.5, "", "\n", [], {}, [None], {"a": []}, [[]], [{}])
        paths = [[k] for k in base] + [["types", 0, k] for k in base["types"][0]] + \
                [["types", 0, "identity", k] for k in base["types"][0]["identity"]] + \
                [["types", 1, "relationships", 0, k] for k in ("name", "target", "cardinality")]
        for path, value in itertools.product(paths, values):
            with self.subTest(path=path, value=value):
                doc = patched(base, [[path, value]])
                allowed = (path[-1] in ("sensitive_fields", "normalized_attributes", "relationships") and value == [])
                if doc != base and not allowed:
                    self.assertIsInstance(refusal(R3.from_document, doc), E.RegistryError)
        for doc in values + (b"{", b"\xff", "{}"):
            self.assertIsInstance(refusal(R3.from_document, doc), E.RegistryError)
            if isinstance(doc, (bytes, str)):
                self.assertIsInstance(refusal(R3.load, doc), E.RegistryError)

    def test_binding_scoped_rules_are_the_0_2_rules(self):
        new = X.REGISTRIES["alpha"]
        doc = copy.deepcopy(X.REGISTRY_DOCS["alpha"])
        doc["contract_version"] = R.REGISTRY_VERSION_V2
        doc["types"] = [t for t in doc["types"] if t["identity"].pop("scope") == "binding"]
        old = R.from_document(doc)
        with new._view() as view:
            for key in old.types:
                self.assertEqual(view.entry(key), old.entry(key))
            for native, key in (({"NodeId": "node-1", "NetworkId": "n"}, X.NODE),
                                ({"Name": "g", "CreatedAt": "t1"}, X.GROUP)):
                self.assertEqual(view.extract(BIND, key, native), old.extract(BIND, key, native))
                self.assertEqual(view.normalize(key, native), old.normalize(key, native))
                self.assertEqual(view.sanitize(key, native), old.sanitize(key, native))
                self.assertEqual(view.capability_status(key, "inventory"), old.capability_status(key, "inventory"))

    def test_the_registry_is_immutable_and_unknown_types_are_refused(self):
        for name in ("_owner", "_entries", "other"):
            with self.assertRaises(AttributeError):
                setattr(REG, name, None)
        with self.assertRaises(AttributeError):
            del REG._owner
        for key in ("alpha.store.other", None, [], {}, 1):
            self.assertEqual(refusal(REG.owner_scoped, key).code, E.RESOURCE_TYPE_UNKNOWN)

    def test_identity_vectors(self):
        for case in V["identity"]:
            name = case["binding"]
            rules = {k: (n, "a1.host") for k, (n, _r) in V["host_identity_rules"][name].items()}
            with self.subTest(case["type"]), X.REGISTRIES[name]._view(rules) as view:
                ident = view.extract(X.BINDINGS[name], case["type"], case["native"])
                self.assertEqual(ident.car, case["car"])
                self.assertEqual(ident.generation, "a1.host" if case["generation"] == "host" else case["generation"])


class ManifestAndJobTests(unittest.TestCase):
    def test_the_vector_manifests_and_their_digests(self):
        for name, manifest in X.MANIFESTS.items():
            self.assertEqual(manifest.digest, V["manifest_digests"][name])
            self.assertEqual(manifest.to_document(), X.MANIFEST_DOCS[name])
            declared = manifest.to_document()["capabilities"][X.OWNED[name]]
            self.assertEqual((declared["changes"], declared["relationships"]), ([], []))  # empty stays allowed

    def test_operations_for_changes_or_relationships_of_an_owner_scoped_type_are_refused(self):
        self.assertEqual(len(V["manifest_refused"]), 2)
        for case in V["manifest_refused"]:
            with self.subTest(case["id"]):
                exc = refusal(P5.decode_manifest, patched(X.MANIFEST_DOCS[case["base"]], case["set"]),
                              X.REGISTRIES[case["base"]])
                self.assertEqual((exc.code, exc.reason), (case["code"], case["reason"]))

    def test_the_manifest_rule_is_its_own_rule(self):
        """Also refused when the registry lists the operation for the type, so that no older rule refuses it."""
        for capability, operation in (("changes", X.AUDIT), ("relationships", X.LIST[X.BUCKET])):
            registry = patched(X.REGISTRY_DOCS["alpha"], [[["types", 0, "acquisition"], [X.AUDIT, X.LIST[X.BUCKET]]]])
            loaded = R3.from_document(registry)
            manifest = patched(X.MANIFEST_DOCS["alpha"], [[["registry", "registry_digest"], loaded.document_digest]])
            self.assertIsNotNone(P5.decode_manifest(manifest, loaded))
            manifest["capabilities"][X.BUCKET][capability] = [operation]
            exc = refusal(P5.decode_manifest, manifest, loaded)
            self.assertEqual((exc.code, exc.reason), (E.MANIFEST_INVALID, "capability_invalid"))
            self.assertIn("owner-scoped", exc.detail)

    def test_a_job_that_names_an_owner_scoped_type_cannot_request_changes_for_any_type(self):
        self.assertIsNotNone(X.job((X.NODE,), ("changes", "inventory"), mode="watch"))
        both = dict(types=(X.NODE, X.BUCKET), caps=("changes", "inventory"), mode="watch")
        self.assertEqual(refusal(X.job, **both).code, E.JOB_NOT_AUTHORIZED)
        self.assertEqual(refusal(X.job, **both).reason, "capability_invalid")
        document = X.job((X.NODE, X.BUCKET)).to_document()
        document.update(mode="watch", watch_window_ms=1000, time_window=X.WINDOW,
                        operations=sorted(document["operations"] + [X.AUDIT]))
        document["requested_capabilities"] = [{"type": X.NODE, "capability": "changes"}] + \
            document["requested_capabilities"]
        document["requested_capabilities"].sort(key=lambda c: (c["type"], c["capability"]))
        exc = refusal(P5.decode_job, document, MAN, REG, BIND, X.grant(BIND))
        self.assertEqual((exc.code, getattr(exc, "reason", None)), (E.JOB_NOT_AUTHORIZED, "capability_invalid"))

    def test_changes_of_the_owner_scoped_type_itself_are_refused(self):
        document = X.job((X.BUCKET,)).to_document()
        document["requested_capabilities"].insert(0, {"type": X.BUCKET, "capability": "changes"})
        self.assertIsNotNone(refusal(P5.decode_job, document, MAN, REG, BIND, X.grant(BIND)))

    def test_documents_are_copies_and_later_changes_have_no_effect(self):
        job, doc = X.job(), copy.deepcopy(X.MANIFEST_DOCS["alpha"])
        manifest = P5.decode_manifest(doc, REG)
        before = (job.encoded, manifest.encoded)
        doc["limits"]["max_resources"] = 1
        job.to_document()["limits"]["max_resources"] = 1
        manifest.to_document()["capabilities"].clear()
        self.assertEqual((job.encoded, manifest.encoded), before)
        self.assertEqual(job.to_document()["limits"]["max_resources"], 100)
        for value in (job, manifest):
            with self.assertRaises(dataclasses.FrozenInstanceError):
                value.digest = "x"

    def test_the_job_digest_covers_every_field_of_the_document(self):
        job = X.job()
        for field, value in job.to_document().items():
            with self.subTest(field):
                changed = value + 1 if isinstance(value, int) else [value, "other"]
                other = dict(job.to_document(), **{field: changed})
                self.assertNotEqual(P5.canonical.digest(other), job.digest)
        self.assertEqual(P5.canonical.digest(job.to_document()), job.digest)

    def test_untrusted_documents_are_refused_and_never_raise_anything_else(self):
        for value in (None, 1, "x", [], {}, {"contract_version": P5.PROTOCOL_VERSION}, {"a": float("nan")},
                      {1: 2}, {"a": {1, 2}}, {"a": object()}):
            with self.subTest(repr(value)[:20]):
                self.assertIsInstance(refusal(P5.decode_manifest, value, REG), E.PlatformError)
                self.assertIsInstance(refusal(P5.decode_job, value, MAN, REG, BIND, X.grant(BIND)), E.PlatformError)
        for field in X.job().to_document():
            for value in (None, [], {}, 1, "x", [{}]):
                document = dict(X.job().to_document(), **{field: value})
                if document != X.job().to_document():
                    with self.subTest(field=field, value=value):
                        self.assertIsInstance(refusal(P5.decode_job, document, MAN, REG, BIND, X.grant(BIND)),
                                              E.PlatformError)


# ------------------------------------------------------------------------------- versions and older hosts

class CompatibilityTests(unittest.TestCase):
    def test_exact_dispatch(self):
        self.assertIs(P5.select_protocol({"contract_version": "ca-adapter-protocol/0.5"}), P5)
        for module in OLDER:
            self.assertIs(P5.select_protocol({"contract_version": module.PROTOCOL_VERSION}), module)
        for version in ("ca-adapter-protocol/0.5.0", "ca-adapter-protocol/0.6", "ca-adapter-protocol/0.50",
                        " ca-adapter-protocol/0.5", "CA-ADAPTER-PROTOCOL/0.5", "", None, 5, [], {}):
            with self.subTest(version):
                self.assertIsInstance(refusal(P5.select_protocol, {"contract_version": version}), E.ProtocolError)
        self.assertIsInstance(refusal(P4.select_protocol, {"contract_version": P5.PROTOCOL_VERSION}), E.ProtocolError)
        self.assertIsInstance(refusal(P3.select_protocol, {"contract_version": P5.PROTOCOL_VERSION}), E.ProtocolError)

    def test_documents_of_another_version_are_refused_in_both_directions(self):
        old = old_registry()
        manifest5, job5 = X.MANIFEST_DOCS["alpha"], X.job()
        for module in OLDER:
            with self.subTest(module.PROTOCOL_VERSION):
                manifest = module.decode_manifest(older_manifest(module, old), old)
                job = older_job(module, manifest, old)
                extra = () if module is P1 else (X.grant(BIND),)
                # older documents at 0.5
                restated = dict(manifest.document, registry=manifest5["registry"])
                self.assertEqual(refusal(P5.decode_manifest, restated, REG).code, E.PROTOCOL_VERSION_MISMATCH)
                self.assertEqual(refusal(P5.decode_job, job.document, MAN, REG, BIND, X.grant(BIND)).code,
                                 E.PROTOCOL_VERSION_MISMATCH)
                self.assertIsNotNone(refusal(P5.decode_job, job5.to_document(), manifest, REG, BIND, X.grant(BIND)))
                # 0.5 documents at the older version
                self.assertEqual(refusal(module.decode_manifest, manifest5, old).code, E.PROTOCOL_VERSION_MISMATCH)
                self.assertEqual(refusal(module.decode_job, job5.to_document(), manifest, old, BIND, *extra).code,
                                 E.PROTOCOL_VERSION_MISMATCH)
                for call in validators(module, X.result(job5.to_document(), [X.bucket()]), job, manifest, old):
                    self.assertIsInstance(refusal(call), E.PlatformError)

    def test_an_older_registry_is_refused_by_0_5(self):
        old = old_registry()
        doc = copy.deepcopy(X.MANIFEST_DOCS["alpha"])
        doc["registry"]["registry_digest"] = old.digest
        for bad in (old, None, X.REGISTRY_DOCS["alpha"], object()):
            self.assertEqual(refusal(P5.decode_manifest, doc, bad).code, E.REGISTRY_BINDING_MISMATCH)
            self.assertEqual(refusal(X.job, registry=bad or object()).code, E.REGISTRY_BINDING_MISMATCH)
        with REG._view() as view:
            self.assertEqual(refusal(P5.decode_manifest, X.MANIFEST_DOCS["alpha"], view).code,
                             E.REGISTRY_BINDING_MISMATCH)

    def test_the_older_loader_refuses_a_0_3_registry(self):
        for doc in X.REGISTRY_DOCS.values():
            self.assertEqual(refusal(R.from_document, doc).code, E.REGISTRY_VERSION_UNSUPPORTED)

    def test_a_profile_of_another_version_is_refused(self):
        job = X.job()
        profile = X.Profile("alpha").for_binding(BIND)
        self.assertIsNone(refusal(P5.trusted_boundary, job, MAN, REG, BIND, profile))
        for protocols in ((P4.PROTOCOL_VERSION,), (P4.PROTOCOL_VERSION, P5.PROTOCOL_VERSION), ()):
            other = X.Profile("alpha").for_binding(BIND)
            other.protocols = protocols
            self.assertEqual(refusal(P5.trusted_boundary, job, MAN, REG, BIND, other).reason, "binding_inconsistent")
        old = OldProfile((MAN.adapter_id, MAN.adapter_version, MAN.digest, REG.document_digest))
        self.assertEqual(refusal(P5.trusted_boundary, job, MAN, REG, BIND, old).reason, "binding_inconsistent")

    def test_the_0_5_profile_is_refused_by_0_3_and_0_4(self):
        old = old_registry()
        for module in (P3, P4):
            manifest = module.decode_manifest(older_manifest(module, old), old)
            job = older_job(module, manifest, old)
            profile = X.Profile("alpha").for_binding(BIND)
            profile.configuration = (manifest.adapter_id, manifest.adapter_version, manifest.digest, old.digest)
            doc = dict(X.result(job.document, [X.bucket()]), contract_version=module.PROTOCOL_VERSION)
            self.assertIsInstance(refusal(module.validate_result, doc, job, manifest, old, BIND, profile),
                                  E.PlatformError)
            # the same call with an older profile is valid: the refusal above is about the profile
            ok = OldProfile(profile.configuration)
            ok.protocols = (module.PROTOCOL_VERSION,)
            self.assertEqual(module.validate_result(doc, job, manifest, old, BIND, ok).status, "complete")


class OldProfileV2(P2.ProviderProfile):
    provider = "alpha"

    def conforms(self, type_key, native):
        return True

    def derive(self, objects):
        return []


def older_result(module, document, **more):
    """A complete result for an older job document, in the shape of that version."""
    full = dict(document, requested_capabilities=[{"type": X.BUCKET, "capability": "inventory"}])
    doc = dict(X.result(full, [X.bucket()]), contract_version=module.PROTOCOL_VERSION)
    if module in (P1, P2):
        doc["coverage"] = [{"type": X.BUCKET, "sub_scope": None, "basis": "full_scan"}]
        for field in ("events", "principals", "refusals") + (
                ("changes", "relationships", "diagnostics") if module is P1 else ()):
            del doc[field]
    return dict(doc, **more)


def validators(module, doc, job, manifest, registry, profile=None):
    """Every public result function of an older module as calls with the given parts."""
    document = job.to_document() if isinstance(job, P5.Job) else job.document
    profile = profile or (OldProfileV2() if module is P2 else OldProfile(
        (manifest.adapter_id, manifest.adapter_version, manifest.digest, document["registry_digest"])))
    raw = X.encode(doc)
    tail = {P1: (registry, BIND), P2: (registry, BIND, profile)}.get(module, (manifest, registry, BIND, profile))
    return [lambda: module.validate_result(doc, job, *tail), lambda: module.decode_result(raw, job, *tail)]


class IsolationTests(unittest.TestCase):
    """No older host function may accept a 0.3 registry, its view, or a 0.5 manifest or job."""

    def closed_views(self):
        """The view after success, after a refusal inside the block and after another exception."""
        with REG._view() as after_success:
            pass
        views = {"success": after_success}
        for name, error in (("refusal", E.RegistryError(E.NATIVE_OBJECT_INVALID)), ("exception", RuntimeError()),
                            ("interruption", KeyboardInterrupt())):
            try:
                with REG._view() as view:
                    raise error
            except (E.RegistryError, RuntimeError, KeyboardInterrupt):
                views[name] = view
        return views

    def test_every_member_an_older_host_reads_refuses(self):
        objects = dict(self.closed_views(), registry=REG)
        for name, value in objects.items():
            for member in OLDER_READS:
                with self.subTest(object=name, member=member):
                    def read():
                        found = getattr(value, member)
                        return found(BIND, X.NODE, {"NodeId": "n"}) if member == "extract" else \
                            found(X.NODE) if member == "entry" else found(X.NODE, {"NodeId": "n"})
                    self.assertEqual(refusal(read).code, E.REGISTRY_VERSION_UNSUPPORTED)

    def test_the_view_names_every_member_of_the_older_class(self):
        older = {n for n in dir(R.Registry) if not n.startswith("_")} | {
            n for n in vars(old_registry()) if not n.startswith("_")}
        self.assertEqual(older, set(OLDER_READS))
        self.assertEqual({n for n in dir(R3._CompatibilityView) if not n.startswith("_")}, older)

    def test_every_older_function_refuses_the_registry_and_a_closed_view(self):
        old = old_registry()
        for (name, bad), module in itertools.product(dict(self.closed_views(), registry=REG).items(), OLDER):
            manifest = module.decode_manifest(older_manifest(module, old), old)
            job = older_job(module, manifest, old)
            calls = {"manifest": lambda: module.decode_manifest(older_manifest(module, old), bad),
                     "manifest-0.3-digest": lambda: module.decode_manifest(
                         older_manifest(module, old, digest=REG.document_digest), bad),
                     "authorize": lambda: older_job(module, manifest, bad),
                     "job": lambda: module.decode_job(job.document, manifest, bad, BIND,
                                                      *(() if module is P1 else (X.grant(BIND),)))}
            gap = {"type": None, "sub_scope": None, "reason": "timeout"}
            if module in (P3, P4):
                gap["capability"] = None
            documents = {"complete": older_result(module, job.document),
                         "empty": older_result(module, job.document, resources=[]),
                         "failed": older_result(module, job.document, status="failed", resources=[], coverage=[],
                                                gaps=[gap]),
                         "partial": older_result(module, job.document, status="partial", gaps=[gap], coverage=[
                             {"type": X.BUCKET, "sub_scope": None, "capability": "inventory", "outcome": "partial",
                              "basis": "full_scan"}] if module in (P3, P4) else [])}
            for kind, doc in documents.items():  # each of them is valid with the older registry
                for call in validators(module, doc, job, manifest, old):
                    self.assertEqual(call().status, "complete" if kind == "empty" else kind)
            for kind, doc in documents.items():
                for n, call in enumerate(validators(module, doc, job, manifest, bad)):
                    calls[f"{kind}-{n}"] = call
            for what, call in calls.items():
                with self.subTest(object=name, module=module.PROTOCOL_VERSION, call=what):
                    self.assertIsInstance(refusal(call), E.PlatformError)
        target = dict(car="car:alpha:synthetic:owner-0001:alpha.store.bucket:b", type_key=X.BUCKET)
        for bad in (REG, *self.closed_views().values()):
            self.assertIsInstance(refusal(P4.resolve_car_target, target["car"], target["type_key"], bad, BIND, (),
                                          None, lambda *_a: True), E.PlatformError)

    def test_every_public_older_function_with_a_registry_is_covered(self):
        known = {"decode_manifest", "authorize_job", "decode_job", "validate_result", "decode_result",
                 "resolve_car_target"}
        for module in OLDER:
            takes = {n for n, f in vars(module).items() if inspect.isfunction(f) and not n.startswith("_")
                     and f.__module__ == module.__name__ and "registry" in inspect.signature(f).parameters}
            self.assertEqual(takes - known, set(), module.__name__)

    def test_older_functions_refuse_the_0_5_manifest_and_job(self):
        old, job5 = old_registry(), X.job()
        for module in OLDER:
            manifest = module.decode_manifest(older_manifest(module, old), old)
            job = older_job(module, manifest, old)
            extra = () if module is P1 else (X.grant(BIND),)
            calls = [lambda: older_job(module, MAN, old), lambda: older_job(module, MAN, REG),
                     lambda: module.decode_job(job.document, MAN, old, BIND, *extra),
                     lambda: module.failed_result(job5, "timeout")]
            for doc in (older_result(module, job.document), X.result(job5.to_document(), [X.bucket()])):
                calls += validators(module, doc, job5, manifest, old) + validators(module, doc, job5, MAN, REG)
                if module in (P3, P4):
                    calls += validators(module, doc, job, MAN, old)
            for n, call in enumerate(calls):
                with self.subTest(module=module.PROTOCOL_VERSION, call=n):
                    self.assertIsInstance(refusal(call), E.PlatformError)

    def test_a_0_5_object_has_no_older_shaped_part(self):
        for value in (MAN, X.job()):
            self.assertNotIsInstance(REG, R.Registry)
            self.assertNotIsInstance(value, (P1.Manifest, P1.Job, P2.Manifest, P2.Job, P3.Manifest, P3.Job))
            for name in ("base", "capabilities", "limits", "resource_types", "requested_capabilities", "operations",
                         "document", "sub_scopes", "event_sources", "time_window"):
                self.assertEqual(refusal(getattr, value, name).code, E.PROTOCOL_VERSION_MISMATCH)
            for name in [f.name for f in dataclasses.fields(value)]:
                self.assertIsInstance(getattr(value, name), (str, bytes))

    def test_a_live_view_would_be_accepted_by_an_older_host_so_it_never_leaves_its_call(self):
        """The reason for the rule, and the rule: nobody outside the core modules ever holds a usable view."""
        doc = older_manifest(P4, old_registry(), digest=REG.document_digest)
        with REG._view() as live:
            self.assertIsNotNone(P4.decode_manifest(doc, live))
        self.assertIsNotNone(refusal(P4.decode_manifest, doc, live))

        opened, seen = [], []
        original = R3.RegistryV3._view

        def spy(self, *args):
            context = original(self, *args)

            class Spy:
                def __enter__(_s):
                    opened.append(context.__enter__())
                    return opened[-1]

                def __exit__(_s, *exc):
                    return context.__exit__(*exc)
            return Spy()

        class Watching(X.Profile):
            def __getattribute__(self, name):
                found = object.__getattribute__(self, name)
                if callable(found) and not name.startswith("_"):
                    def wrapped(*args, **kw):
                        seen.extend(args)
                        return found(*args, **kw)
                    return wrapped
                return found

        with mock.patch.object(R3.RegistryV3, "_view", spy):
            world = X.World(profiles={"alpha": Watching("alpha")})
            value = world.accepted()
            bad = world.attempt(adapter=b"{}")
            self.assertIsNotNone(refusal(world.ledger.accept, *bad))
            self.assertIsNotNone(refusal(P5.decode_manifest, {}, REG))
        self.assertGreater(len(opened), 5)
        for view in opened:
            self.assertEqual(refusal(lambda: view.types).code, E.REGISTRY_VERSION_UNSUPPORTED)
        self.assertTrue(seen)
        forbidden = (R3._CompatibilityView, R3.RegistryV3, R.Registry, P3.Manifest, P3.Job, P2.Manifest, P2.Job)
        self.assertFalse([a for a in seen if isinstance(a, forbidden)])
        for part in reachable(value) + reachable(world.ledger.receipt(value.receipt.acquisition_id)):
            self.assertNotIsInstance(part, forbidden)

    def test_a_view_belongs_to_the_thread_that_opened_it(self):
        found = []
        with REG._view() as view:
            thread = threading.Thread(target=lambda: found.append(refusal(lambda: view.types)))
            thread.start()
            thread.join()
            self.assertEqual(view.types, REG.type_keys)
        self.assertEqual(found[0].code, E.REGISTRY_VERSION_UNSUPPORTED)

    def test_the_existing_runtime_refuses_a_0_5_job_before_any_process_starts(self):
        from cloud_autopsy.worker import runtime as W
        runtime = W.AdapterRuntime(allow_unsupported_platform=True)
        entry = next(iter(runtime._entries))
        with mock.patch.object(W, "run_process", side_effect=AssertionError("started")) as started:
            for job in (X.job(), dataclasses.replace(X.job())):
                with self.assertRaises((W.RuntimeConfigError, E.PlatformError)):
                    runtime.run(entry, job, REG, BIND)
            # the same when an entry point would name the 0.5 adapter
            renamed = dataclasses.replace(runtime._entries[entry], adapter_id="synthetic-alpha")
            with mock.patch.dict(runtime._entries, {entry: renamed}):
                with self.assertRaises((W.RuntimeConfigError, E.PlatformError)):
                    runtime.run(entry, X.job(), REG, BIND, X.Profile("alpha").for_binding(BIND))
        started.assert_not_called()


def reachable(value, depth=6):
    """Every object reachable through fields and containers of a returned value."""
    out = [value]
    if depth:
        parts = [getattr(value, f.name) for f in dataclasses.fields(value)] if dataclasses.is_dataclass(value) else \
            list(value.values()) if isinstance(value, dict) else list(value) if isinstance(value, (list, tuple)) else []
        for part in parts:
            out += reachable(part, depth - 1)
    return out


# ------------------------------------------------------------------------------------- no claim over time

class NoClaimOverTimeTests(unittest.TestCase):
    """With a profile that allows everything: what remains is refused by the protocol itself."""

    def refused(self, j, adapter):
        world = X.World(allow=True)
        acquisition, data = world.attempt(j, adapter)
        return refusal(world.ledger.accept, acquisition, data)

    def test_a_change_that_names_an_owner_scoped_type(self):
        native = {"Name": "ca-synthetic-a", "Zone": "zone-a"}
        for types, item in ((((X.BUCKET,)), X.change(X.BUCKET, native)),
                            ((X.BUCKET, X.NODE), X.change(X.BUCKET, native)),
                            ((X.BUCKET,), X.change(X.BUCKET, native, X.LIST[X.BUCKET], None, "observed_state"))):
            with self.subTest(types=types, effect=item["effect"]):
                exc = self.refused(X.job(types), lambda d: X.result(d, [X.bucket()], changes=[item]))
                self.assertEqual((exc.code, exc.reason), (E.CHANGE_REJECTED, "capability_invalid"))
        # a job for other types, with changes and events of its own, accepts none for the owner-scoped type either
        watch = X.job((X.NODE,), ("changes", "inventory"), mode="watch")
        node = X.change(X.NODE, {"NodeId": "node-1", "NetworkId": "net-1"})

        def adapter(*changes):
            def run(d):
                coverage = [dict(c, sub_scope=None, outcome="complete", basis="full_scan") if
                            c["capability"] == "inventory" else
                            dict(c, sub_scope=None, outcome="partial", basis="query_window")
                            for c in d["requested_capabilities"]]
                return X.result(d, [X.node()], "partial", coverage=coverage, events=[X.event()],
                                changes=list(changes), gaps=[{"type": X.NODE, "sub_scope": None,
                                                              "capability": "changes", "reason": "timeout"}])
            return run
        self.assertEqual(len(X.World(allow=True).accepted(watch, adapter(node)).result.changes), 1)
        exc = self.refused(watch, adapter(node, X.change(X.BUCKET, native)))
        self.assertEqual((exc.code, exc.reason), (E.CHANGE_REJECTED, "capability_invalid"))

    def test_any_event_in_a_job_that_names_an_owner_scoped_type(self):
        for types in ((X.BUCKET,), (X.BUCKET, X.NODE)):
            exc = self.refused(X.job(types), lambda d: X.result(d, [X.bucket()], events=[X.event()]))
            self.assertEqual(exc.code, E.RESULT_OUT_OF_SCOPE)
        # also when the event operation is in the job: a scan job cannot name it, a watch job can
        ops = sorted([X.AUDIT, X.LIST[X.BUCKET], X.LIST[X.NODE]])
        self.assertEqual(refusal(X.job, (X.BUCKET, X.NODE), ops=ops).code, E.JOB_NOT_AUTHORIZED)
        watch = X.job((X.BUCKET, X.NODE), ops=ops, mode="watch")
        for event in (X.event(), dict(X.event(), native={"Name": "ca-synthetic-a"})):
            exc = self.refused(watch, lambda d: X.result(d, [X.bucket()], events=[event]))
            self.assertEqual(exc.code, E.RESULT_OUT_OF_SCOPE)
        self.assertIsNotNone(X.World(allow=True).accepted(watch, lambda d: X.result(d, [X.bucket()])))

    def test_an_edge_that_names_an_owner_scoped_type_in_either_form_and_direction(self):
        car = "car:alpha:synthetic:owner-0001:alpha.store.bucket:ca-synthetic-a"
        edges = {
            "legacy target": X.edge(X.NODE, "node-1", "in_network", X.BUCKET, uid="ca-synthetic-a"),
            "canonical target": X.edge(X.NODE, "node-1", "in_network", X.BUCKET, car=car),
            "canonical target in the binding scope": X.edge(X.NODE, "node-1", "in_network", X.BUCKET, car=car.replace(
                "owner-0001:", "owner-0001/zone-a:")),
            "legacy source": X.edge(X.BUCKET, "ca-synthetic-a", "in_network", X.NETWORK, uid="net-1"),
            "canonical source": X.edge(X.BUCKET, "ca-synthetic-a", "in_network", X.NETWORK,
                                       car="car:alpha:synthetic:owner-0001/zone-a:alpha.net.network:net-1")}
        for (name, item), types in itertools.product(edges.items(), ((X.NODE,), (X.NODE, X.BUCKET))):
            with self.subTest(name, types=types):
                world = X.World(allow=True)
                world.profiles["alpha"].edges = [item]
                j = X.job(types, ("inventory", "relationships"))
                resources = [X.node()] + ([X.bucket()] if X.BUCKET in types else [])
                acquisition, data = world.attempt(j, lambda d: X.result(d, resources, relationships=[item]))
                exc = refusal(world.ledger.accept, acquisition, data)
                self.assertEqual((exc.code, exc.reason), (E.RELATIONSHIP_REJECTED, "capability_invalid"))

    def test_another_target_type_with_the_identifier_of_an_owner_scoped_type(self):
        item = X.edge(X.NODE, "node-1", "in_network", X.NETWORK,
                      car="car:alpha:synthetic:owner-0001:alpha.store.bucket:ca-synthetic-a")
        world = X.World(allow=True)
        world.profiles["alpha"].edges = [item]
        acquisition, data = world.attempt(X.job((X.NODE,), ("inventory", "relationships")),
                                          lambda d: X.result(d, [X.node()], relationships=[item]))
        self.assertEqual(refusal(world.ledger.accept, acquisition, data).code, E.RELATIONSHIP_REJECTED)

    def test_contradicting_resources_refuse_complete_relationships_as_at_0_4(self):
        item = X.edge(X.NODE, "node-1", "in_network", X.NETWORK, uid="net-1")
        for consistent in (True, False):
            world = X.World()
            acquisition, data = world.attempt(X.job((X.NODE,), ("inventory", "relationships")),
                                              lambda d: X.result(d, [X.node()], relationships=[item]))
            with mock.patch.object(X.Profile, "relationships_consistent", return_value=consistent):
                exc = refusal(world.ledger.accept, acquisition, data)
            self.assertEqual(getattr(exc, "reason", None), None if consistent else "coverage_outcome_invalid")

    def test_edges_between_other_types_still_work(self):
        for target in ({"uid": "net-1"}, {"car": "car:alpha:synthetic:owner-0001/zone-a:alpha.net.network:net-1"}):
            item = X.edge(X.NODE, "node-1", "in_network", X.NETWORK, **target)
            world = X.World(allow=True)
            world.profiles["alpha"].edges = [item]
            value = world.accepted(X.job((X.NODE,), ("inventory", "relationships")),
                                   lambda d: X.result(d, [X.node()], relationships=[item]))
            self.assertEqual(len(value.result.relationships), 1)

    def test_malformed_changes_and_edges_are_refusals(self):
        for name, value in itertools.product(("changes", "relationships", "events"),
                                             (None, 1, "x", {}, [None], [[]], [{}], [{"type": []}],
                                              [{"source": [], "target": {"type": {}}}])):
            with self.subTest(name=name, value=value):
                exc = self.refused(X.job(), lambda d: X.result(d, [X.bucket()], **{name: value}))
                self.assertIsInstance(exc, E.PlatformError)

    def test_unsupported_is_how_the_missing_capabilities_are_reported(self):
        document = X.job().to_document()
        document["requested_capabilities"].append({"type": X.BUCKET, "capability": "relationships"})
        world = X.World()
        acquisition = world.ledger.open_invocation(document, BIND, X.grant(BIND))

        def adapter(d, outcome=("unsupported", "none")):
            coverage = [{"type": X.BUCKET, "sub_scope": None, "capability": "inventory", "outcome": "complete",
                         "basis": "full_scan"},
                        {"type": X.BUCKET, "sub_scope": None, "capability": "relationships", "outcome": outcome[0],
                         "basis": outcome[1]}]
            return X.result(d, [X.bucket()], "partial", coverage=coverage, gaps=[
                {"type": X.BUCKET, "sub_scope": None, "capability": "relationships",
                 "reason": "resource_type_unsupported"}])
        world.executor.adapter = adapter
        value = world.ledger.accept(acquisition, world.ledger.run(acquisition).output)
        self.assertIn((X.BUCKET, None, "relationships", "unsupported", "none"), value.result.coverage)
        for claim in (("complete", "full_scan"), ("partial", "full_scan")):
            acquisition = world.ledger.open_invocation(document, BIND, X.grant(BIND))
            world.executor.adapter = lambda d: adapter(d, claim)
            data = world.ledger.run(acquisition).output
            self.assertIsNotNone(refusal(world.ledger.accept, acquisition, data))


# --------------------------------------------------------------------------- agreement, generation, neutrality

class AgreementTests(unittest.TestCase):
    MALFORMED = ([1, X.RULE], (1,), (1, X.RULE, 0), (True, X.RULE), (False, X.RULE), (0, X.RULE), (2, X.RULE),
                 (3, X.RULE), (-1, X.RULE), (1.0, X.RULE), ("1", X.RULE), (None, X.RULE), (1, None), (1, ""),
                 (1, "acquisition-scoped/0.2"), (1, [X.RULE]), "x", 1, {}, (), True)

    def test_registry_and_profile_must_agree_before_anything_is_requested(self):
        class Pair(tuple):
            pass

        class Text(str):
            pass

        class Number(int):
            pass
        bad = self.MALFORMED + (None, Pair((1, X.RULE)), (1, Text(X.RULE)), (Number(1), X.RULE))
        for rule in bad:
            with self.subTest(rule=repr(rule), kind=type(rule).__name__):
                world = X.World()
                world.profiles["alpha"].rules = {X.BUCKET: rule}
                exc = refusal(world.open)
                self.assertEqual(exc.reason, "binding_inconsistent")
                self.assertEqual((world.issuer.requests, world.executor.requests), ([], []))
        world = X.World()
        world.profiles["alpha"].rules = {X.BUCKET: (1, X.RULE)}
        self.assertEqual(world.accepted().result.status, "complete")

    def test_a_profile_rule_the_registry_does_not_declare(self):
        for rule in ((1, X.RULE),) + tuple(r for r in self.MALFORMED if r is not None):
            world = X.World()
            world.profiles["alpha"].rules = {X.BUCKET: (1, X.RULE), X.NODE: rule}
            self.assertEqual(refusal(world.open, X.job((X.NODE,))).reason, "binding_inconsistent")
            self.assertIsNone(refusal(world.open, X.job()))  # only the types of the job are compared

    def test_the_defaults_refuse(self):
        profile = P5.ProviderProfileV5()
        self.assertIsNone(profile.host_identity(X.BUCKET))
        self.assertIs(profile.admits_session(BIND, {"owner": "owner-0001"}), False)
        self.assertEqual(profile.protocols, ("ca-adapter-protocol/0.5",))
        with self.assertRaises(ValueError):
            profile.for_binding(BIND)

    def test_exact_configuration(self):
        profile = X.Profile("alpha").for_binding(BIND)
        good = profile.configuration

        class Four(tuple):
            pass

        class Text(str):
            pass
        bad = [None, (), list(good), good[:3], good + ("x",), Four(good), "x", (Text(good[0]),) + good[1:]] + \
            [good[:n] + (value,) + good[n + 1:] for n in range(4) for value in ("other", "*", None, good[n] + " ")]
        for value in bad:
            with self.subTest(value=repr(value)[:60]):
                profile.configuration = value
                self.assertEqual(refusal(P5.trusted_boundary, X.job(), MAN, REG, BIND, profile).reason,
                                 "binding_inconsistent")
        profile.configuration = good
        # what the job states and what is in use are compared separately
        for other in (dataclasses.replace(MAN, digest="other"), dataclasses.replace(MAN, adapter_version="0.1.1"),
                      dataclasses.replace(MAN, adapter_id="other")):
            self.assertEqual(refusal(P5.trusted_boundary, X.job(), other, REG, BIND, profile).reason,
                             "binding_inconsistent")
        for field in ("adapter_id", "adapter_version", "manifest_digest", "registry_digest"):
            stated = dict(X.job().to_document(), **{field: "other"})
            job = dataclasses.replace(X.job(), encoded=P5.canonical.canonical_bytes(stated))
            self.assertEqual(refusal(P5.trusted_boundary, job, MAN, REG, BIND, profile).reason,
                             "binding_inconsistent")
        self.assertIsNone(refusal(P5.trusted_boundary, X.job(), MAN, REG, BIND, profile))

    def test_another_binding_scope_partition_or_provider(self):
        job, profile = X.job(), X.Profile("alpha")
        for change in ({"tenant_id": X.OTHER_TENANT}, {"binding_id": X.OTHER_JOB}, {"partition": "other"},
                       {"scope": ("owner-0002", "zone-a")}, {"scope": ("owner-0001", "zone-b")},
                       {"provider": "beta"}):
            other = dataclasses.replace(BIND, **change)
            for bound in (BIND, other):
                trusted = copy.copy(profile)
                trusted.binding = bound
                with self.subTest(change=change, bound=bound is BIND):
                    self.assertEqual(refusal(P5.trusted_boundary, job, MAN, REG, other, trusted).reason,
                                     "binding_inconsistent")
        for part in ("scope", "partition"):
            trusted = profile.for_binding(BIND)
            trusted.binding = dataclasses.replace(BIND, **{part: ("x", "y") if part == "scope" else "x"})
            self.assertEqual(refusal(P5.trusted_boundary, job, MAN, REG, BIND, trusted).reason,
                             "binding_inconsistent")
        self.assertEqual(refusal(P5.trusted_boundary, job, MAN, REG, BIND, profile).reason, "binding_inconsistent")


class GenerationTests(unittest.TestCase):
    def test_exact_vectors(self):
        self.assertEqual(len({c["generation"] for c in V["generation"]}), len(V["generation"]))
        for case in V["generation"]:
            with self.subTest(case["id"]):
                value = P5.acquisition_generation(case["tenant_id"], case["binding_id"], case["job_id"],
                                                  case["acquisition_id"], case["type"])
                self.assertEqual(value, case["generation"])
                self.assertEqual(len(value), 55)
                self.assertIsNotNone(I.GENERATION.fullmatch(value))

    def test_an_accepted_identity_uses_the_invocations_own_generation(self):
        for name, resource in (("alpha", X.bucket()), ("beta", X.archive())):
            world, binding = X.World(), X.BINDINGS[name]
            value = world.accepted(X.job((X.OWNED[name],)), lambda d: X.result(d, [resource]))
            ident = value.result.resources[0].identity
            expected = P5.acquisition_generation(binding.tenant_id, binding.binding_id, X.JOB_ID,
                                                 value.receipt.acquisition_id, X.OWNED[name])
            self.assertEqual(ident.generation, expected)
            self.assertEqual(ident.car, next(c["car"] for c in V["identity"] if c["type"] == X.OWNED[name]))

    def test_a_case_insensitive_owner_scoped_type(self):
        doc = patched(X.REGISTRY_DOCS["alpha"], [[["types", 0, "identity", "case"], "insensitive"]])
        for registry, expected in ((R3.from_document(doc), "name"), (REG, "NaMe")):
            with registry._view({X.BUCKET: (1, "a1.x")}) as view:
                ident = view.extract(BIND, X.BUCKET, {"Name": "NaMe"})
            self.assertEqual(ident.car, f"car:alpha:synthetic:owner-0001:alpha.store.bucket:{expected}")

    def test_order_of_resources_changes_nothing(self):
        world = X.World()
        names = ["b-1", "b-2", "b-3"]
        found = set()
        for order in itertools.permutations(names):
            value = world.accepted(X.job(), lambda d: X.result(d, [X.bucket(n) for n in order]))
            generation = {r.identity.generation for r in value.result.resources}
            self.assertEqual(len(generation), 1)
            found.add(tuple(sorted(r.identity.car for r in value.result.resources)))
        self.assertEqual(len(found), 1)

    def test_a_generation_or_another_field_from_the_adapter_is_refused(self):
        for extra in ({"generation": "a1.x"}, {"Generation": "a1.x"}, {"CreatedAt": "2026-01-01"}, {"Owner": "x"}):
            world = X.World()
            item = X.bucket()
            item["native"].update(extra)
            acquisition, data = world.attempt(adapter=lambda d: X.result(d, [item]))
            self.assertEqual(refusal(world.ledger.accept, acquisition, data).code, E.RESULT_FIELD_NOT_ALLOWED)
        for extra in ({"generation": "a1.x"}, {"acquisition_id": X.JOB_ID}):
            world = X.World()
            acquisition, data = world.attempt(adapter=lambda d: X.result(d, [dict(X.bucket(), **extra)]))
            self.assertIsNotNone(refusal(world.ledger.accept, acquisition, data))
            acquisition, data = world.attempt(adapter=lambda d: dict(X.result(d, [X.bucket()]), **extra))
            self.assertIsNotNone(refusal(world.ledger.accept, acquisition, data))

    def test_without_a_host_rule_no_owner_scoped_identity_can_be_formed(self):
        with REG._view() as view:
            self.assertEqual(refusal(view.extract, BIND, X.BUCKET, {"Name": "b"}).code, E.IDENTITY_GENERATION_INVALID)
        with REG._view({X.BUCKET: (1, "a1.x")}) as view:
            for native in (None, [], "x", {}, {"Name": None}, {"Name": ""}, {"Name": True}, {"Name": ["b"]}):
                self.assertIsInstance(refusal(view.extract, BIND, X.BUCKET, native), E.PlatformError)

    def test_a_zone_never_enters_an_owner_scoped_identity(self):
        other = dataclasses.replace(BIND, binding_id=X.OTHER_JOB, scope=("owner-0001", "zone-z"))
        cars, generations = set(), set()
        for binding in (BIND, other):
            world = X.World()
            world.issuer.session = X.sessions(binding)
            value = world.accepted(X.job(binding=binding), lambda d: X.result(d, [X.bucket()]), binding)
            cars.add(value.result.resources[0].identity.car)
            generations.add(value.result.resources[0].identity.generation)
        self.assertEqual((len(cars), len(generations)), (1, 2))


class NeutralityTests(unittest.TestCase):
    NAMES = ("aws", "amazon", "azure", "microsoft", "gcp", "google", "oci", "oracle", "kubernetes", "k8s", "s3",
             "ec2", "bucket", "account", "region", "subscription", "arn", "namespace", "cloudtrail")

    def test_the_new_modules_name_no_provider(self):
        import re
        for name in MODULES:
            text = (CORE / f"{name}.py").read_text(encoding="ascii").lower()
            words = set(re.findall(r"[a-z0-9]+", text))
            self.assertEqual(words & set(self.NAMES), set(), name)

    def test_two_providers_with_scopes_of_different_length(self):
        for name in X.MANIFESTS:
            world, types = X.World(), (X.OWNED[name],) + ((X.TASK,) if name == "beta" else (X.NODE,))
            value = world.accepted(X.job(types))
            self.assertEqual(value.result.status, "complete")
            self.assertIs(value.result.coverage_verified, False)
            self.assertEqual(value.receipt.acquisition_authenticity, "unverified")
        self.assertNotEqual(len(X.BINDINGS["alpha"].scope), len(X.BINDINGS["beta"].scope))


# ------------------------------------------------------------------------------------ surface and activation

class SurfaceTests(unittest.TestCase):
    def public(self, module):
        return {n for n, v in vars(module).items() if not n.startswith("_") and
                getattr(v, "__module__", None) == module.__name__}

    def test_the_exact_public_functions_and_classes(self):
        self.assertEqual(self.public(P5), {
            "Manifest", "Job", "ProviderProfileV5", "decode_manifest", "authorize_job", "decode_job",
            "acquisition_generation", "identity_rules", "trusted_boundary", "select_protocol"})
        self.assertEqual(self.public(R3), {"RegistryV3", "from_document", "load"})
        self.assertEqual(self.public(L), {
            "IssueRequest", "IssuedCredentials", "ReleaseRecord", "ExecutionRequest", "Execution", "CredentialIssuer",
            "Executor", "AdapterConfiguration", "Receipt", "AcceptedAcquisition", "PlatformFailure", "RunOutcome",
            "InvocationLedger"})
        methods = {n: tuple(inspect.signature(f).parameters)[1:] for n, f in vars(L.InvocationLedger).items()
                   if inspect.isfunction(f) and not n.startswith("_")}
        self.assertEqual(methods, {"open_invocation": ("job_document", "binding", "grant"), "run": ("acquisition_id",),
                                   "accept": ("acquisition_id", "data"), "failure": ("acquisition_id",),
                                   "receipt": ("acquisition_id",), "remove": ("acquisition_id",),
                                   "abandon": ("acquisition_id",), "unfinished": (), "unaccounted": ()})

    def test_there_is_no_other_way_to_accept_a_result(self):
        for name in ("validate_result", "decode_result", "failed_result"):
            self.assertFalse(hasattr(P5, name) or hasattr(L, name))
        together = {"data", "doc", "result", "output", "raw"}
        parts = {"job", "receipt", "record", "reference", "executor", "issuer"}
        for module in MODULES.values():
            functions = [f for n, f in vars(module).items() if inspect.isfunction(f) and not n.startswith("_")]
            functions += [f for c in vars(module).values() if inspect.isclass(c) and c.__module__ == module.__name__
                          and not dataclasses.is_dataclass(c) for n, f in vars(c).items()
                          if inspect.isfunction(f) and not n.startswith("_")]
            for function in functions:
                names = set(inspect.signature(function).parameters)
                self.assertFalse(names & together and names & parts, function)


class ActivationTests(unittest.TestCase):
    def users(self, needle):
        return {p.relative_to(REPO / "src/cloud_autopsy").as_posix() for p in (REPO / "src").rglob("*.py")
                if needle in p.read_text(encoding="utf-8")}

    def test_0_5_is_used_by_its_own_modules_and_by_nothing_else(self):
        own = {"core/protocol_v5.py", "core/registry_v3.py", "core/invocation_v5.py"}
        self.assertEqual(self.users("invocation_v5"), {"core/protocol_v5.py"})  # its documentation only
        # Stage 3B-2 GO: the inactive S3 profile and adapter are the first users; still exact sets.
        s3_profile, s3_adapter = "app/aws_profile_s3.py", "worker/adapters/aws_adapter/adapter_s3.py"
        self.assertEqual(self.users("protocol_v5"), {"core/invocation_v5.py", s3_profile})
        self.assertEqual(self.users("registry_v3"), {"core/protocol_v5.py", s3_profile})
        self.assertEqual(self.users("ca-adapter-protocol/0.5"), own | {s3_adapter})
        self.assertEqual(self.users("ca-resource-registry/0.3"), {"core/protocol_v5.py", "core/registry_v3.py"})
        imports = {(p.name, n) for p in (REPO / "src").rglob("*.py") for node in ast.walk(ast.parse(p.read_bytes()))
                   if isinstance(node, (ast.Import, ast.ImportFrom)) for a in node.names
                   for n in MODULES if n in (a.name.rsplit(".", 1)[-1], (getattr(node, "module", None) or "")
                                             .rsplit(".", 1)[-1])}
        self.assertEqual(imports, {("protocol_v5.py", "registry_v3"), ("invocation_v5.py", "protocol_v5"),
                                   ("aws_profile_s3.py", "registry_v3"), ("aws_profile_s3.py", "protocol_v5")})

    def test_the_new_modules_import_only_the_core_and_pure_standard_modules(self):
        allowed = {"protocol_v5": {"base64", "collections.abc", "dataclasses", "re", "sys", "types"},
                   "registry_v3": {"dataclasses", "threading", "contextlib"},
                   "invocation_v5": {"hashlib", "itertools", "re", "threading", "uuid", "dataclasses", "types",
                                     "typing"}}
        for name, names in allowed.items():
            found = set()
            for node in ast.walk(ast.parse((CORE / f"{name}.py").read_bytes())):
                if isinstance(node, ast.Import):
                    found.update(a.name for a in node.names)
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    found.add(node.module)
            self.assertEqual(found, names)


if __name__ == "__main__":
    unittest.main()
