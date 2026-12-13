"""Verified PostgreSQL TLS (CA-MS-04 P2, TLS-01, AT-08, AT-08b). Synthetic, disposable databases only.

Secure mode connects only over TLS that is verified on every connection:

* ``verified_context(ca_file)`` trusts exactly the given certificate authority (no system store), requires
  a certificate chain to it (``CERT_REQUIRED``), checks the server name against the certificate
  (``check_hostname``; the connection's host, loopback included, must appear as a DNS name or IP address in
  the certificate's subject alternative names) and sets an explicit protocol minimum (TLS 1.3 by default);
* the context is passed to the driver (pg8000's supported ``ssl_context``), which sends ``SSLRequest`` first
  and fails if the server declines: there is **no plaintext fallback**;
* ``session_tls(db)`` reads the connection's own row of ``pg_stat_ssl`` (the server's view), and
  ``require_tls(db)`` refuses the connection unless the server reports TLS at or above the minimum.

Development mode (the historical behaviour) passes no context; the server then decides, and the disposable
test server runs with ``ssl=off``, so development connections are plaintext on loopback (observed, AT-08b).
The two modes are separate: nothing downgrades a secure connection to development mode. Certificates and
keys are test material generated per run in a private temporary directory; none is committed or logged.
"""

import ssl

PROTOCOLS = {"TLSv1.2": ssl.TLSVersion.TLSv1_2, "TLSv1.3": ssl.TLSVersion.TLSv1_3}
DEFAULT_MINIMUM = "TLSv1.3"
_RANK = {"TLSv1": 0, "TLSv1.1": 1, "TLSv1.2": 2, "TLSv1.3": 3}


class TlsConfigError(ValueError):
    """The TLS configuration is incomplete or not allowed."""


class TlsVerificationError(RuntimeError):
    """The server does not report a TLS session meeting the configured minimum for this connection."""


def verified_context(ca_file, minimum=DEFAULT_MINIMUM):
    if minimum not in PROTOCOLS:
        raise TlsConfigError(f"minimum TLS protocol must be one of {sorted(PROTOCOLS)}")
    if not ca_file:
        raise TlsConfigError("a trusted CA certificate file is required")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)  # CERT_REQUIRED and check_hostname by default
    context.verify_mode = ssl.CERT_REQUIRED
    context.check_hostname = True
    context.minimum_version = PROTOCOLS[minimum]
    try:
        context.load_verify_locations(cafile=str(ca_file))
    except (OSError, ssl.SSLError):
        raise TlsConfigError("the trusted CA certificate file cannot be loaded") from None
    return context


def session_tls(db):
    """(ssl, version, cipher) of this connection, as the server reports it in ``pg_stat_ssl``."""
    row = db.one("SELECT ssl, version, cipher FROM pg_stat_ssl WHERE pid = pg_backend_pid()")
    if row is None:
        return (False, None, None)
    return (bool(row[0]), row[1], row[2])


def require_tls(db, minimum=DEFAULT_MINIMUM):
    on, version, _ = session_tls(db)
    if not on:
        raise TlsVerificationError("the server reports this connection is not using TLS")
    if _RANK.get(version, -1) < _RANK[minimum]:
        raise TlsVerificationError(f"the server reports {version}, below the minimum {minimum}")
    return version
