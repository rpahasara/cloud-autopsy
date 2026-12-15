"""The exhaustive request allowlist of the Kubernetes adapter (CA-MS-05 P5). Provisional, unreviewed.

The only requests this adapter can form are ``GET`` list and watch requests for the types in
``specs.SPECS``: namespaced types under ``/api[s]/.../namespaces/<ns>/<plural>``, cluster-scoped types
(Nodes) under ``/api/v1/<plural>``. Query parameters are fixed: ``limit`` and an opaque ``continue`` token
for a list; ``watch=1``, an opaque ``resourceVersion``, ``allowWatchBookmarks=true`` and ``timeoutSeconds``
for a watch. No other path, method, sub-resource or parameter exists here. In particular: no Secrets, no
ConfigMaps (the legacy collector keeps its own field-selected projection ConfigMap reads), no ``exec``,
``attach``, ``portforward``, ``proxy``, ``log``, ``scale``, ``status`` or ``token`` sub-resources, no
custom resources, no impersonation headers and no arbitrary paths.

``Authorizer`` checks every request against the job *before* a path is built: the operation must be in the
job, the type must be in the job, and the namespace must be one of the job's sub-scopes (or, for a
cluster-scoped type, the job must be a cluster-scope job). ``resourceVersion`` values and continue tokens
are opaque: they are validated for size and character set only and are never compared or ordered.
"""

import re
from urllib.parse import quote

from . import specs as S

NAMESPACE = re.compile(r"[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?", re.ASCII)
OPAQUE_RV = re.compile(r"[A-Za-z0-9._~-]{1,128}", re.ASCII)
MAX_TOKEN_CHARS = 8192
MAX_PAGE_LIMIT = 500
MAX_WATCH_TIMEOUT_S = 600


class RequestRefused(Exception):
    """A request outside the allowlist or outside the job. ``code`` is fixed and safe to report."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _printable(text, max_len):
    return isinstance(text, str) and 0 < len(text) <= max_len and all(0x20 < ord(c) < 0x7f for c in text)


class Authorizer:
    """Authorization of one job's requests, decided from the job document only."""

    def __init__(self, job):
        self.types = frozenset(job["resource_types"])
        self.operations = frozenset(job["operations"])
        self.sub_scopes = frozenset(job["sub_scopes"])
        self.cluster_scope = job["acquisition_scope"] == "cluster"

    def check(self, operation, namespace):
        try:
            spec = S.spec_for_operation(operation)
        except KeyError:
            raise RequestRefused("operation_not_allowlisted") from None
        if operation not in self.operations:
            raise RequestRefused("operation_not_in_job")
        if spec.type_key not in self.types:
            raise RequestRefused("type_not_in_job")
        if spec.namespaced:
            if self.cluster_scope:
                raise RequestRefused("namespaced_type_in_cluster_job")
            if not isinstance(namespace, str) or not NAMESPACE.fullmatch(namespace):
                raise RequestRefused("namespace_invalid")
            if namespace not in self.sub_scopes:
                raise RequestRefused("namespace_not_in_job")
        else:
            if not self.cluster_scope:
                raise RequestRefused("cluster_scope_not_authorized")
            if namespace is not None:
                raise RequestRefused("namespace_for_cluster_type")
        return spec


def _base(spec, namespace):
    prefix = "/api/v1" if not spec.group else f"/apis/{spec.group}/{spec.version}"
    if spec.namespaced:
        return f"{prefix}/namespaces/{namespace}/{spec.plural}"
    return f"{prefix}/{spec.plural}"


def list_path(authorizer, operation, namespace, limit, continue_token=None):
    spec = authorizer.check(operation, namespace)
    if operation != spec.list_operation:
        raise RequestRefused("not_a_list_operation")
    if type(limit) is not int or not 1 <= limit <= MAX_PAGE_LIMIT:
        raise RequestRefused("limit_invalid")
    path = _base(spec, namespace) + f"?limit={limit}"
    if continue_token is not None:
        if not _printable(continue_token, MAX_TOKEN_CHARS):
            raise RequestRefused("continue_token_invalid")
        path += "&continue=" + quote(continue_token, safe="")
    return path


def watch_path(authorizer, operation, namespace, resource_version, timeout_seconds):
    spec = authorizer.check(operation, namespace)
    if operation != spec.watch_operation or not spec.watch:
        raise RequestRefused("not_a_watch_operation")
    if not isinstance(resource_version, str) or not OPAQUE_RV.fullmatch(resource_version):
        raise RequestRefused("resource_version_invalid")
    if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= MAX_WATCH_TIMEOUT_S:
        raise RequestRefused("timeout_invalid")
    return (_base(spec, namespace) + f"?watch=1&resourceVersion={quote(resource_version, safe='')}"
            f"&allowWatchBookmarks=true&timeoutSeconds={timeout_seconds}")


FORBIDDEN_SEGMENTS = ("secrets", "configmaps", "exec", "attach", "portforward", "proxy", "log", "token",
                      "serviceaccounts", "roles", "rolebindings", "clusterroles", "clusterrolebindings",
                      "scale", "status", "eviction", "binding", "ephemeralcontainers", "tokenreviews",
                      "subjectaccessreviews", "certificatesigningrequests", "customresourcedefinitions")


def all_path_shapes():
    """Every (operation, path template) this module can form, for review and for negative tests."""
    shapes = []
    for spec in S.SPECS.values():
        base = _base(spec, "{ns}" if spec.namespaced else None)
        shapes.append((spec.list_operation, base + "?limit={n}[&continue={opaque}]"))
        if spec.watch:
            shapes.append((spec.watch_operation, base + "?watch=1&resourceVersion={opaque}"
                                                        "&allowWatchBookmarks=true&timeoutSeconds={s}"))
    return sorted(shapes)
