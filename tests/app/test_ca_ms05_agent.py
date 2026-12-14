"""CA-MS-05 P6 (ING-006): the outbound-only agent foundation, against loopback mocks only.

The mock platform and the mock Kubernetes API are test servers on 127.0.0.1 with ephemeral test
certificates generated per run by the runner's ``openssl`` (skipped, never passed, when it is absent).
The agent itself opens no listener: socket ``bind``/``listen`` are made to fail while it runs.
Credentials are synthetic: a canary bearer token that must never appear in any output, log or repr.
"""

import http.server
import json
import os
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import ca_ms05_support as T
from cloud_autopsy.app import k8s_agent as AG
from cloud_autopsy.collector import client as CC

F, C = T.F, T.C
TOKEN_CANARY = "ca-ms05-synthetic-token-CANARY-7f3a"
AGENT_CN = "ca-ms05-agent-1"
OTHER_CN = "ca-ms05-agent-2"


def config_doc(platform_url="https://127.0.0.1:1", server="https://127.0.0.1:2", mode="loopback", d=None):
    d = d or Path(".")
    return {"config_version": AG.CONFIG_VERSION, "agent_id": "agent-1", "mode": mode,
            "binding": {"tenant_id": T.TENANT, "binding_id": T.BINDING_ID},
            "platform": {"url": platform_url, "ca_file": str(d / "ca1.pem"), "client_cert_file": str(d / "agent.pem"),
                         "client_key_file": str(d / "agent.key")},
            "cluster": {"server": server, "ca_file": str(d / "ca1.pem"), "token_file": str(d / "token")},
            "limits": {"max_backoff_s": 2, "max_consecutive_failures": 3, "request_timeout_s": 5}}


class ConfigTests(unittest.TestCase):
    def test_loopback_mode_only(self):
        cfg = AG.load_config(config_doc())
        self.assertEqual(cfg.mode, "loopback")
        cases = {"mode_not_authorized": config_doc(mode="in_cluster"),
                 "platform_not_loopback": config_doc(platform_url="https://platform.example.invalid"),
                 "cluster_not_loopback": config_doc(server="https://10.0.0.1:6443"),
                 "config_invalid": dict(config_doc(), extra=1)}
        for expected, doc in cases.items():
            with self.subTest(expected=expected):
                with self.assertRaises(AG.AgentError) as cm:
                    AG.load_config(doc)
                self.assertEqual(cm.exception.code, expected)
        for bad in (config_doc(platform_url="http://127.0.0.1:1"), config_doc(mode="cloud")):
            with self.assertRaises(AG.AgentError):
                AG.load_config(bad)
        doc = config_doc()
        doc["limits"]["max_backoff_s"] = 0
        with self.assertRaises(AG.AgentError):
            AG.load_config(doc)
        for binding in ({"tenant_id": T.TENANT}, {"tenant_id": T.TENANT, "binding_id": "not-a-uuid"},
                        {"tenant_id": T.TENANT, "binding_id": T.BINDING_ID, "extra": T.JOB_ID}):
            with self.assertRaises(AG.AgentError):
                AG.load_config(dict(config_doc(), binding=binding))

    def test_collector_loopback_boundary_unchanged(self):
        for server in ("https://10.1.2.3", "https://kubernetes.default.svc", "https://[2001:db8::1]:6443"):
            with self.assertRaises(CC.CollectorError):
                CC.check_server(server)

    def test_no_listener_in_agent_source(self):
        src = (T.REPO / "src" / "cloud_autopsy" / "app" / "k8s_agent.py").read_text(encoding="utf-8")
        for needle in (".listen(", ".bind(", "HTTPServer", "socketserver", "serve_forever", "accept("):
            self.assertNotIn(needle, src)


class FakePlatform:
    def __init__(self, jobs=(), fail_claims=0, fail_submits=0):
        self.jobs, self.fail_claims, self.fail_submits = list(jobs), fail_claims, fail_submits
        self.submitted = []

    def claim(self):
        if self.fail_claims:
            self.fail_claims -= 1
            raise AG.AgentError("platform_unavailable")
        return self.jobs.pop(0) if self.jobs else None

    def submit(self, data):
        if self.fail_submits:
            self.fail_submits -= 1
            raise AG.AgentError(self.submit_error)
        self.submitted.append(data)
        return 202

    submit_error = "platform_unavailable"


class LoopTests(unittest.TestCase):
    def agent(self, platform, fixture="core_inventory"):
        clock = F.FakeClock()
        return AG.Agent(AG.load_config(config_doc()), platform, F.FixtureTransport(F.load(fixture), clock), clock,
                        clock.sleep, seed=4)

    def test_claim_acquire_submit_and_idle(self):
        j = T.job([T.POD, T.SVC])
        p = FakePlatform([j.document])
        a = self.agent(p)
        self.assertEqual(a.step(), "done")
        self.assertEqual(a.step(), "idle")
        res = T.P2.decode_result(p.submitted[0], j, T.REGISTRY, T.binding(), T.PROFILE)
        self.assertEqual(res.status, "complete")

    def test_backoff_retry_and_failure_limit(self):
        p = FakePlatform(fail_claims=10)
        a = self.agent(p)
        self.assertEqual(a.run(max_steps=10), "failure_limit")
        self.assertEqual([e for e, _ in a.log].count("claim_failed"), 3)

    def test_submit_retried_then_dropped_at_deadline(self):
        j = T.job([T.POD])
        p = FakePlatform([j.document], fail_submits=2)
        a = self.agent(p)
        self.assertEqual(a.step(), "done")
        self.assertEqual(len(p.submitted), 1)
        p = FakePlatform([T.job([T.POD]).document], fail_submits=10_000)
        a = self.agent(p)
        self.assertEqual(a.step(), "error")
        self.assertIn(("result_dropped", "deadline"), a.log)

    def test_shutdown(self):
        a = self.agent(FakePlatform())
        a.stop()
        self.assertEqual(a.run(), "shutdown")

    def test_malformed_or_out_of_scope_assignments_are_refused_before_acquisition(self):
        # CA5-GPT-004. Reviewed head: a malformed assignment was acquired (as a failed result) and submitted,
        # and an assignment of another tenant or binding was acquired: the agent did not know its binding.
        good = T.job([T.POD]).document
        other_tenant = T.job([T.POD], b=T.binding(tenant=T.OTHER_TENANT)).document
        other_binding = T.job([T.POD], b=T.binding(binding_id="44444444-4444-4444-8444-444444444444")).document
        cases = {
            "assignment_invalid": [dict(good, acquisition_scope="unknown"), dict(good, mode="stream"),
                                   dict(good, job_id="JOB"), dict(good, resource_types=[]),
                                   dict(good, sub_scopes=["Team A"]), dict(good, limits={"max_runtime_ms": 1}),
                                   dict(good, limits=dict(good["limits"], max_output_bytes=10 ** 12)),
                                   dict(good, contract_version="ca-adapter-protocol/0.1"),
                                   {k: v for k, v in good.items() if k != "limits"}, ["not", "a", "job"]],
            "assignment_out_of_scope": [other_tenant, other_binding, dict(good, adapter_id="synthetic-k8s"),
                                        dict(good, resource_types=["k8s.core.secret"]),
                                        dict(good, resource_types=[T.NODE]),
                                        dict(good, acquisition_scope="cluster")],
        }
        for code, docs in cases.items():
            for doc in docs:
                with self.subTest(code=code, doc=str(doc)[:80]):
                    p = FakePlatform([doc])
                    a = self.agent(p)
                    self.assertEqual(a.step(), "refused")
                    self.assertEqual(p.submitted, [])
                    self.assertEqual(a.transport.requests, [])  # nothing acquired
                    self.assertIn(("assignment_refused", code), a.log)

    def test_refused_assignments_reach_the_failure_limit(self):
        p = FakePlatform([dict(T.job([T.POD]).document, mode="stream")] * 5)
        self.assertEqual(self.agent(p).run(max_steps=10), "failure_limit")

    def test_platform_refusals_are_final_and_never_counted_as_delivered(self):
        # Reviewed head: HTTP 409 was treated as a successful delivery, whatever the conflict.
        for code in ("result_conflict", "lease_expired", "result_too_large", "result_refused"):
            with self.subTest(code=code):
                p = FakePlatform([T.job([T.POD]).document], fail_submits=1)
                p.submit_error = code
                a = self.agent(p)
                self.assertEqual(a.step(), "error")
                self.assertIn(("result_rejected", code), a.log)
                self.assertNotIn("submitted", [e for e, _ in a.log])
                self.assertEqual(p.submitted, [])  # not retried

    def test_log_holds_codes_only(self):
        p = FakePlatform([T.job([T.POD]).document])
        a = self.agent(p)
        a.step()
        for event, value in a.log:
            self.assertRegex(event, r"^[a-z_]+$")
            self.assertRegex(value, r"^[a-z_]+$")


class FakeHttps:
    def __init__(self, get=None, stream=None, exc=None):
        self._get, self._stream, self._exc = get, stream, exc

    def get(self, path):
        if self._exc:
            raise self._exc
        return self._get

    def open_stream(self, path, idle):
        if self._exc:
            raise self._exc
        return self._stream


class FakeStream:
    def __init__(self, lines, exc=None):
        self.lines, self.exc, self.closed = list(lines), exc, False

    def readline(self, limit):
        if self.lines:
            return self.lines.pop(0)[:limit]
        if self.exc:
            raise self.exc
        return b""

    def close(self):
        self.closed = True


class CollectorTransportTests(unittest.TestCase):
    def test_mapping(self):
        t = AG.CollectorTransport(FakeHttps(get=(200, b"{}")))
        self.assertEqual(t.get("/api/v1/nodes?limit=1"), (200, {}, b"{}"))
        for code, kind in (("timeout", "timeout"), ("unavailable", "connection")):
            with self.assertRaises(C.TransportFailure) as cm:
                AG.CollectorTransport(FakeHttps(exc=CC.CollectorError(code))).get("/x")
            self.assertEqual(cm.exception.kind, kind)
        s = FakeStream([b'{"a":1}\n', b"x" * 50], exc=CC.CollectorError("timeout"))
        w = AG.CollectorTransport(FakeHttps(stream=(200, s))).watch("/w")
        self.assertEqual(w.next_line(1000), b'{"a":1}')
        with self.assertRaises(C.TransportFailure) as cm:
            w.next_line(10)
        self.assertEqual(cm.exception.kind, "too_long")
        with self.assertRaises(C.TransportFailure) as cm:
            w.next_line(10)
        self.assertEqual(cm.exception.kind, "idle")
        w.close()
        self.assertTrue(s.closed)
        self.assertIsNone(AG.CollectorTransport(FakeHttps(stream=(200, FakeStream([])))).watch("/w").next_line(5))
        self.assertEqual(AG.CollectorTransport(FakeHttps(stream=(403, None))).watch("/w").status, 403)


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.gw = AG.AgentGateway(T.REGISTRY, T.PROFILE, {AGENT_CN: T.binding(),
                                                          OTHER_CN: T.binding(binding_id="44444444-4444-4444-8444-444444444444")})

    def result_for(self, j):
        doc, _ = T.acquire(F.load("core_inventory"), j)
        return T.A.encode(doc)

    def test_agent_only_gets_its_own_bindings_jobs(self):
        j = T.job([T.POD])
        self.gw.offer(j)
        self.assertEqual(self.gw.claim("unknown")[0], 403)
        self.assertEqual(self.gw.claim(OTHER_CN), (204, None))
        status, doc = self.gw.claim(AGENT_CN)
        self.assertEqual((status, doc["job_id"]), (200, j.job_id))

    def test_results_are_validated_and_bound_to_the_assignee(self):
        j = T.job([T.POD])
        self.gw.offer(j)
        self.gw.claim(AGENT_CN)
        data = self.result_for(j)
        self.assertEqual(self.gw.submit(OTHER_CN, data), (403, "job_not_assigned"))
        forged = json.loads(data)
        forged["tenant_id"] = T.OTHER_TENANT
        self.assertEqual(self.gw.submit(AGENT_CN, json.dumps(forged).encode()), (422, "result_job_mismatch"))
        sneaky = json.loads(data)
        sneaky["resources"][0]["native"]["metadata"]["annotations"] = {"x": "y"}
        self.assertEqual(self.gw.submit(AGENT_CN, json.dumps(sneaky).encode()), (422, "result_field_not_allowed"))
        self.assertEqual(self.gw.submit(AGENT_CN, b"\xff"), (400, "result_invalid"))
        self.assertEqual(self.gw.submit(AGENT_CN, data), (202, "accepted"))
        self.assertEqual(self.gw.submit(AGENT_CN, data), (200, "duplicate"))


class GatewayAuthorizationTests(unittest.TestCase):
    """CA5-GPT-004 on the in-memory gateway model (not a durable, lease-backed production gateway)."""

    OTHER_BINDING = "44444444-4444-4444-8444-444444444444"

    def setUp(self):
        self.now = [0]
        self.gw = AG.AgentGateway(T.REGISTRY, T.PROFILE, {AGENT_CN: T.binding(),
                                                          OTHER_CN: T.binding(binding_id=self.OTHER_BINDING),
                                                          "agent-tenant-b": T.binding(tenant=T.OTHER_TENANT)},
                                  clock=lambda: self.now[0])

    def accepted(self):
        j = T.job([T.POD])
        self.gw.offer(j)
        self.assertEqual(self.gw.claim(AGENT_CN)[0], 200)
        doc, _ = T.acquire(F.load("core_inventory"), j)
        data = T.A.encode(doc)
        self.assertEqual(self.gw.submit(AGENT_CN, data), (202, "accepted"))
        return j, doc, data

    def test_identity_is_bound_to_tenant_and_binding(self):
        # same binding ID under another tenant is still another binding: not handed out
        j = T.job([T.POD])
        self.gw.offer(j)
        self.assertEqual(self.gw.claim("agent-tenant-b"), (204, None))
        self.assertEqual(self.gw.claim(OTHER_CN), (204, None))
        self.assertEqual(self.gw.claim("not-enrolled"), (403, None))
        self.assertEqual(self.gw.claim(AGENT_CN)[0], 200)

    def test_unrelated_agent_cannot_acknowledge_or_probe_another_agents_work(self):
        # Reviewed head: any enrolled agent got 409 "already_accepted" for another agent's job.
        j, _doc, data = self.accepted()
        self.assertEqual(self.gw.submit(OTHER_CN, data), (403, "job_not_assigned"))
        self.assertEqual(self.gw.submit("agent-tenant-b", data), (403, "job_not_assigned"))
        self.assertEqual(self.gw.submit("not-enrolled", data), (403, "agent_not_enrolled"))

    def test_conflicting_duplicate_is_rejected_identical_is_confirmed(self):
        # Reviewed head: a different second result was answered 409 and the agent counted it as delivered.
        j, doc, data = self.accepted()
        self.assertEqual(self.gw.submit(AGENT_CN, data), (200, "duplicate"))
        other = dict(doc, resources=doc["resources"][:1], status="complete")
        self.assertEqual(self.gw.submit(AGENT_CN, T.A.encode(other)), (409, "result_conflict"))
        self.assertEqual(self.gw.accepted[j.job_id].resources[0].identity, T.validate(doc, j).resources[0].identity)
        self.assertEqual(len(self.gw.accepted[j.job_id].resources), len(doc["resources"]))  # unchanged

    def test_malformed_and_oversized_documents_have_typed_failures(self):
        j = T.job([T.POD], limits=dict(T.MANIFEST.limits, max_output_bytes=2048))
        self.gw.offer(j)
        self.gw.claim(AGENT_CN)
        cases = [(b"[]", 400, "result_invalid"), (b'{"job_id": ["x"]}', 400, "result_invalid"),
                 (b'{"job_id": "JOB"}', 400, "result_invalid"), (b"\xff\xfe", 400, "result_invalid"),
                 ("text", 413, "result_too_large"),
                 (b'{"job_id": "x", "pad": "' + b"a" * AG.MAX_RESULT_BYTES + b'"}', 413, "result_too_large"),
                 (json.dumps({"job_id": j.job_id, "pad": "a" * 3000}).encode(), 413, "result_too_large"),
                 (json.dumps({"job_id": j.job_id}).encode(), 422, "result_invalid")]
        for data, status, code in cases:
            with self.subTest(code=code, data=str(data)[:40]):
                got = self.gw.submit(AGENT_CN, data)
                self.assertEqual(got[0], status)
                if status != 422:
                    self.assertEqual(got[1], code)

    def test_expired_lease_returns_the_job_and_refuses_the_late_result(self):
        j = T.job([T.POD])
        self.gw.offer(j)
        self.gw.claim(AGENT_CN)
        doc, _ = T.acquire(F.load("core_inventory"), j)
        self.now[0] += j.document["limits"]["max_runtime_ms"] + AG.LEASE_MARGIN_MS
        self.assertEqual(self.gw.submit(AGENT_CN, T.A.encode(doc)), (410, "lease_expired"))
        self.assertEqual(self.gw.claim(AGENT_CN)[0], 200)  # handed out again: at-least-once
        self.assertEqual(self.gw.submit(AGENT_CN, T.A.encode(doc)), (202, "accepted"))

    def test_pending_set_is_bounded(self):
        gw = AG.AgentGateway(T.REGISTRY, T.PROFILE, {}, max_pending=2)
        gw.offer(T.job([T.POD]))
        gw.offer(T.job([T.SVC]))
        with self.assertRaises(ValueError):
            gw.offer(T.job([T.DEP]))

    def test_platform_client_status_mapping(self):
        cfg = AG.load_config(config_doc())
        client = AG.PlatformClient.__new__(AG.PlatformClient)
        for status, expected in ((202, 202), (200, 200), (409, "result_conflict"), (410, "lease_expired"),
                                 (413, "result_too_large"), (400, "result_refused"), (500, "result_refused")):
            with self.subTest(status=status):
                with mock.patch.object(AG.PlatformClient, "_post", lambda self, *a, s=status: (s, b"")):
                    if isinstance(expected, int):
                        self.assertEqual(client.submit(b"{}"), expected)
                    else:
                        with self.assertRaises(AG.AgentError) as cm:
                            client.submit(b"{}")
                        self.assertEqual(cm.exception.code, expected)
        self.assertIsNotNone(cfg)


def _openssl():
    return shutil.which("openssl")


class Certs:
    """Ephemeral test PKI: one CA, a server certificate for 127.0.0.1, and two client certificates."""

    def __init__(self, d):
        self.d = Path(d)
        self.ossl("req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", "ca1.key",
                  "-out", "ca1.pem", "-days", "1", "-subj", "/CN=ca-ms05-test-ca", "-addext",
                  "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign,cRLSign")
        self.ossl("req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", "ca2.key",
                  "-out", "ca2.pem", "-days", "1", "-subj", "/CN=ca-ms05-untrusted-ca", "-addext",
                  "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign,cRLSign")
        self.leaf("server", "ca1", "subjectAltName=DNS:localhost,IP:127.0.0.1")
        self.leaf("rogue", "ca2", "subjectAltName=DNS:localhost,IP:127.0.0.1")
        self.leaf("agent", "ca1", "extendedKeyUsage=clientAuth", cn=AGENT_CN)
        self.leaf("intruder", "ca2", "extendedKeyUsage=clientAuth", cn=AGENT_CN)
        (self.d / "token").write_text(TOKEN_CANARY + "\n", encoding="ascii")

    def ossl(self, *args):
        subprocess.run(["openssl", *args], cwd=self.d, check=True, capture_output=True)

    def leaf(self, name, ca, ext, cn=None):
        self.ossl("req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout",
                  f"{name}.key", "-out", f"{name}.csr", "-subj", f"/CN={cn or 'ca-ms05-' + name}", "-addext", ext)
        self.ossl("x509", "-req", "-in", f"{name}.csr", "-CA", f"{ca}.pem", "-CAkey", f"{ca}.key", "-CAcreateserial",
                  "-days", "1", "-copy_extensions", "copyall", "-out", f"{name}.pem")


class _Server(http.server.ThreadingHTTPServer):
    daemon_threads = True


def _serve(handler, certs, server_cert="server", client_ca=None):
    srv = _Server(("127.0.0.1", 0), handler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(str(certs.d / f"{server_cert}.pem"), str(certs.d / f"{server_cert}.key"))
    if client_ca:
        ctx.verify_mode = ssl.CERT_REQUIRED
        ctx.load_verify_locations(str(certs.d / f"{client_ca}.pem"))
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@unittest.skipUnless(_openssl(), "openssl is not available: mutual-TLS agent tests skipped (not passed)")
class MutualTlsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="ca-ms05-agent-")
        cls.certs = Certs(cls.tmp)
        cls.gateway = AG.AgentGateway(T.REGISTRY, T.PROFILE, {AGENT_CN: T.binding()})
        cls.k8s_requests, cls.auth_headers = [], []
        fixture = F.load("core_inventory")
        lock = threading.Lock()
        gw, reqs, auths = cls.gateway, cls.k8s_requests, cls.auth_headers

        class Platform(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                cn = dict(x[0] for x in self.connection.getpeercert()["subject"])["commonName"]
                body = self.rfile.read(min(int(self.headers.get("Content-Length", "0")), 2_000_000))
                if self.path == AG.CLAIM_PATH:
                    status, doc = gw.claim(cn)
                    payload = b"" if doc is None else json.dumps(doc).encode()
                elif self.path == AG.RESULT_PATH:
                    status, reason = gw.submit(cn, body)
                    payload = json.dumps({"status": reason}).encode()
                else:
                    status, payload = 404, b""
                self.send_response(status)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        class KubeApi(http.server.BaseHTTPRequestHandler):
            transport = F.FixtureTransport(fixture, F.FakeClock())

            def log_message(self, *a):
                pass

            def do_GET(self):
                with lock:
                    reqs.append(self.path)
                    auths.append(self.headers.get("Authorization"))
                    status, _h, body = KubeApi.transport.get(self.path)
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        cls.platform = _serve(Platform, cls.certs, client_ca="ca1")
        cls.kube = _serve(KubeApi, cls.certs)
        cls.rogue = _serve(Platform, cls.certs, server_cert="rogue", client_ca="ca1")

    @classmethod
    def tearDownClass(cls):
        for srv in (cls.platform, cls.kube, cls.rogue):
            srv.shutdown()
            srv.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def config(self, platform=None):
        port = (platform or self.platform).server_address[1]
        return AG.load_config(config_doc(f"https://127.0.0.1:{port}", f"https://127.0.0.1:{self.kube.server_address[1]}",
                                         d=self.certs.d))

    def agent(self, cfg):
        https = CC.HttpsTransport(cfg.cluster_server, cfg.cluster_ca_file, cfg.cluster_token_file)
        clock = lambda: time.monotonic_ns() // 1_000_000  # noqa: E731
        return AG.Agent(cfg, AG.PlatformClient(cfg), AG.CollectorTransport(https, 2.0), clock,
                        lambda ms: time.sleep(ms / 1000.0), seed=1)

    def test_end_to_end_outbound_only_with_mutual_tls(self):
        j = T.job([T.POD, T.SVC, T.DEP], subs=("team-a",))
        self.gateway.offer(j)
        cfg = self.config()
        a = self.agent(cfg)
        real_bind, real_listen = socket.socket.bind, socket.socket.listen
        calls = []

        def refuse(name):
            def f(*args, **kwargs):
                calls.append(name)
                raise AssertionError("the agent must not listen")
            return f
        with mock.patch.object(socket.socket, "bind", refuse("bind")), \
                mock.patch.object(socket.socket, "listen", refuse("listen")):
            outcome = a.step()
        self.assertEqual(calls, [])
        self.assertIs(socket.socket.bind, real_bind)
        self.assertIs(socket.socket.listen, real_listen)
        self.assertEqual(outcome, "done")
        result = self.gateway.accepted[j.job_id]
        self.assertEqual(result.status, "complete")
        self.assertEqual({r.type_key for r in result.resources}, {T.POD, T.SVC, T.DEP})
        self.assertTrue(all(h == f"Bearer {TOKEN_CANARY}" for h in self.auth_headers))
        self.assertTrue(all(p.startswith(("/api/v1/namespaces/team-a/", "/apis/apps/v1/namespaces/team-a/"))
                            for p in self.k8s_requests))
        # the synthetic credential never leaves the cluster channel
        for text in (repr(a.platform), repr(a.transport), repr(cfg), json.dumps(a.log),
                     repr(result), json.dumps(T.binding().to_record())):
            self.assertNotIn(TOKEN_CANARY, text)

    def test_untrusted_platform_certificate_is_refused(self):
        a = self.agent(self.config(self.rogue))
        self.assertEqual(a.step(), "error")
        self.assertIn(("claim_failed", "platform_unavailable"), a.log)

    def test_client_without_trusted_certificate_is_refused(self):
        cfg = self.config()
        intruder = AG.AgentConfig(**{**cfg.__dict__, "client_cert_file": str(self.certs.d / "intruder.pem"),
                                     "client_key_file": str(self.certs.d / "intruder.key")})
        with self.assertRaises(AG.AgentError):
            AG.PlatformClient(intruder).claim()

    def test_missing_credentials(self):
        cfg = self.config()
        broken = AG.AgentConfig(**{**cfg.__dict__, "client_key_file": str(self.certs.d / "absent.key")})
        with self.assertRaises(AG.AgentError) as cm:
            AG.PlatformClient(broken)
        self.assertEqual(cm.exception.code, "credentials_unreadable")


if __name__ == "__main__":
    unittest.main()
