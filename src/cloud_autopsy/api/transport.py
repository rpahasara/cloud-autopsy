"""Loopback-only HTTP transport for ``ApiService`` (standard library ``http.server``).

The bind address is fixed to 127.0.0.1; any other host is refused. Every response closes the
connection, sockets time out, and the server banner carries no version.

Access log (PR #24 review): one line per request with a method from a fixed list, a fixed
route template (for example ``/v1/runs/{run_id}/result``) or ``<rejected>``, and the status.
Nothing user-supplied is ever written: no raw path, query string, run or evidence ID, header
(so no token), request line or error detail. An unexpected exception while handling a request
is answered with a bare ``500 {"error": "internal_error"}`` and logged by exception class only;
it is not hidden.

Instrumentation (CA-MS-03, FND-011): when the server is given an ``observer``, every answered request is also
reported to ``observer.api_request`` with the same fixed method and route template, the status, the latency,
an error category from the fixed ``ERROR_CODES`` set (anything else is ``other``) and a per-request ID used
only as the log correlation ID. The request ID is not sent to the client and is never a metric label. The
observer cannot change, delay beyond its own call, or fail a response.
"""

import http.server
import json
import secrets
import sys
import time

from .service import SECURITY_HEADERS, Response, canonical

LOOPBACK = "127.0.0.1"
REQUEST_TIMEOUT_SECONDS = 10
_INTERNAL_ERROR = Response(500, canonical.canonical_bytes({"error": "internal_error"}), SECURITY_HEADERS)
# Every error code the service and this transport answer with (a test keeps this in step with service.py).
ERROR_CODES = frozenset({
    "database_unavailable", "evidence_not_found", "headers_too_large", "internal_error", "invalid_evidence_id",
    "invalid_page", "invalid_path", "invalid_run_id", "invalid_token", "method_not_allowed", "not_ready",
    "overloaded", "page_not_found", "path_too_long", "request_body_not_allowed", "response_too_large",
    "result_unverifiable", "route_not_found", "run_not_authorized", "run_not_found", "status_not_available"})


def _error_category(status, body):
    if status < 400:
        return None
    try:
        code = json.loads(body.decode("utf-8")).get("error")
    except (ValueError, AttributeError, UnicodeDecodeError):
        return "other"
    return code if code in ERROR_CODES or (isinstance(code, str) and code.startswith("http_")
                                           and code[5:].isdigit() and len(code) == 8) else "other"


class _Handler(http.server.BaseHTTPRequestHandler):
    server_version = "ca-api"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = REQUEST_TIMEOUT_SECONDS

    def version_string(self):
        return "ca-api"

    def handle_one_request(self):
        self._started = time.monotonic()
        self._request_id = secrets.token_hex(8)
        self._error_category = None
        super().handle_one_request()

    def _dispatch(self):
        service = self.server.service
        self._logged_route = service.route_template(self.command, self.path)
        header_bytes = sum(len(k) + len(v) + 4 for k, v in self.headers.items())
        self._discard_small_body()
        try:
            response = service.handle(self.command, self.path, self.headers, header_bytes)
        except Exception as exc:  # noqa: BLE001 -- answered and logged, never silently swallowed
            self.server.log_line(f"api internal_error {type(exc).__name__}")
            response = _INTERNAL_ERROR
        self._error_category = _error_category(response.status, response.body)
        self.send_response(response.status)
        for name, value in response.headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(response.body)))
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(response.body)
        self.close_connection = True

    def _discard_small_body(self):
        """Every body is refused, but reading a small declared one first lets the refusal reach
        the client instead of a connection reset. Bounded: at most 64 KiB, under the socket timeout."""
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return
        if 0 < length <= 65_536:
            try:
                self.rfile.read(length)
            except OSError:
                pass

    do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = do_TRACE = _dispatch

    def send_error(self, code, message=None, explain=None):
        """Errors raised by the standard library's request parsing (malformed request line, an
        over-long line, too many headers, an unsupported method): a JSON code, never the
        default HTML page that echoes the request line back."""
        self._logged_route = ("-", "<rejected>")
        self.request_version = "HTTP/1.1"  # always answer with a status line and headers
        body = canonical.canonical_bytes({"error": f"http_{int(code)}"})
        self._error_category = _error_category(int(code), body)
        self.close_connection = True
        self.send_response(code)
        for name, value in SECURITY_HEADERS:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        if getattr(self, "command", None) != "HEAD":
            self.wfile.write(body)

    def log_request(self, code="-", size="-"):
        method, route = getattr(self, "_logged_route", ("-", "<rejected>"))
        status = int(code) if isinstance(code, int) else "-"
        self.server.log_line(f"api {method} {route} {status}")
        observer = self.server.observer
        if observer is not None and isinstance(status, int):
            started = getattr(self, "_started", None)
            elapsed = int((time.monotonic() - started) * 1000) if started is not None else 0
            observer.api_request(method, route, status, elapsed, getattr(self, "_error_category", None),
                                 getattr(self, "_request_id", None))

    def log_error(self, format, *args):  # noqa: A002 -- would echo the raw request line; status is logged instead
        pass

    def log_message(self, format, *args):  # noqa: A002
        pass


class LoopbackServer(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, service, port=0, host=LOOPBACK, quiet=False, log=None, observer=None):
        if host != LOOPBACK:
            raise ValueError("the local API binds to 127.0.0.1 only")
        self.service, self.quiet, self.log, self.observer = service, quiet, log, observer
        if getattr(service, "log", False) is None:
            service.log = self.log_line  # the service's safe per-item diagnostics share this log
        super().__init__((LOOPBACK, int(port)), _Handler)

    def log_line(self, line):
        if not self.quiet:
            (self.log or sys.stderr).write(line + "\n")

    def handle_error(self, request, client_address):
        # socketserver would print a traceback with exception details; record the class only.
        self.log_line(f"api connection_error {type(sys.exc_info()[1]).__name__}")

    @property
    def port(self):
        return self.server_address[1]
