"""Synthetic incident workload, catalog entry ``checkout-api-incident/0.2`` (CA-P2-007c R2, decisions D8 and D13).
Test-only; runs in the disposable kind cluster. The 0.1 workload (``incident_workload.py``) is unchanged.

It simulates a checkout service with a database pool whose size is read from the **mounted projection
ConfigMap** ``checkout-api-limits`` (file ``CONFIG_FILE``, default ``/etc/ca-limits/pool.maxConnections``), never
from the environment. The value must be a canonical non-negative integer of at most six digits.

**Consumption (log template catalog 0.2).** At start it logs
``CONFIG_LOADED config_key=pool.maxConnections value=<v> value_sha256=<sha256 of v>`` for the value it applies.
Every ``CONFIG_POLL_S`` it re-reads the file; when the file holds a different valid value it applies it and logs
``CONFIG_RELOADED`` with the same three fields, for exactly the value now in force. An unreadable or invalid file
changes nothing and logs nothing (the previous value stays in force): no reload is ever claimed that did not
happen, and no copy of the value exists outside the mounted file.

**Symptom reporting (an alerting policy, PR #53 live review).** The pool is checked every ``INTERVAL_S``. It is
*saturated* while demand exceeds the pool size in force. ``POOL_EXHAUSTED`` is reported only once saturation has
lasted ``SATURATION_S`` seconds under the value in force (a reload starts a new measurement), and at most
``SYMPTOM_REPORTS`` times per saturation episode, ``REPORT_EVERY_S`` apart; a later episode reports again. Between
reports the workload keeps logging ``HEARTBEAT`` / ``REQUEST_OK``, so its log stays live to the end of collection.
The report is therefore written, genuinely, at least ``SATURATION_S`` after the reload; nothing about the timing is
claimed in the line itself. Every line it writes
to stdout carries the sequence envelope (plan section 4.2)::

  CA1 boot=<8 hex> seq=<n> [synced=<n-1> lag_ms=<n>] <TEMPLATE> [key=value ...]

**Write-after-append handshake (plan section 4.9).** After writing line ``i``, the workload waits until
line ``i`` appears in its own node log file (read through a read-only ``hostPath`` of
``/var/log/pods/<namespace>_<pod>_<uid>/<container>/``) before it writes line ``i+1``, which then carries
``synced=i``. If line ``i`` does not appear within ``HANDSHAKE_TIMEOUT_S``, the next line carries no
``synced`` (the product then has no handshake bound from that point; it never assumes one).

Demand: ``DEMAND`` is ``steady:<n>`` or ``ramp:<base>:<peak>:<after_s>[:<until_s>]`` (``peak`` from ``after_s``
until ``until_s`` seconds after start, otherwise ``base``). While demand exceeds the pool, the workload logs ``POOL_EXHAUSTED``.
``PLANTED=1`` adds enveloped lines with planted sensitive text under a template the catalog does not know:
they count for continuity but must never be stored.

Standard library only. Values are synthetic.
"""

import glob
import hashlib
import os
import re
import secrets
import signal
import sys
import time

POD_UID, POD_NAME, NAMESPACE = os.environ["POD_UID"], os.environ["POD_NAME"], os.environ["POD_NAMESPACE"]
CONTAINER = os.environ.get("CONTAINER_NAME", "checkout-api")
CONFIG_FILE = os.environ.get("CONFIG_FILE", "/etc/ca-limits/pool.maxConnections")
CONFIG_KEY = "pool.maxConnections"
CONFIG_POLL_S = float(os.environ.get("CONFIG_POLL_S", "1"))
DEMAND = os.environ.get("DEMAND", "steady:2")
INTERVAL_S = float(os.environ.get("INTERVAL_S", "1"))
PLANTED = os.environ.get("PLANTED") == "1"
HANDSHAKE_TIMEOUT_S = float(os.environ.get("HANDSHAKE_TIMEOUT_S", "5"))
SATURATION_S = float(os.environ.get("SATURATION_S", "15"))
SYMPTOM_REPORTS = int(os.environ.get("SYMPTOM_REPORTS", "3"))
REPORT_EVERY_S = float(os.environ.get("REPORT_EVERY_S", "5"))
LOG_DIR = f"/var/log/pods/{NAMESPACE}_{POD_NAME}_{POD_UID}/{CONTAINER}"
PLANTED_TEXT = ("password=PLANTED-LOG-PASSWORD-1d2", "authorization=Bearer_PLANTED-LOG-TOKEN-8e1",
                "user=PLANTED-LOG-EMAIL@example.com", "jwt=eyJhbGciOiJIUzI1NiJ9.PLANTED-LOG-JWT.sig")

BOOT = secrets.token_hex(4)
START = time.monotonic()
state = {"seq": 0, "synced": False, "lag_ms": 0, "file": None, "offset": 0, "stop": False, "pool": None,
         "saturated_since": None, "reports": 0, "last_report": None}
VALUE = re.compile(r"(0|[1-9][0-9]{0,5})", re.ASCII)


def read_limit():
    """The canonical value in the mounted projection file, or None (missing, unreadable or invalid)."""
    try:
        with open(CONFIG_FILE, "rb") as f:
            text = f.read(64).decode("ascii")
    except (OSError, UnicodeDecodeError):
        return None
    return text if VALUE.fullmatch(text) else None


def config_line(template, value):
    digest = hashlib.sha256(value.encode("ascii")).hexdigest()
    return f"{template} config_key={CONFIG_KEY} value={value} value_sha256={digest}"


def _current_log_file():
    files = sorted(glob.glob(f"{LOG_DIR}/*.log"), key=lambda p: int(os.path.basename(p).split(".")[0]))
    return files[-1] if files else None


def _appended(needle, deadline):
    """True once ``needle`` appears in a complete line of the node log file. Reads forward only."""
    while time.monotonic() < deadline:
        path = _current_log_file()
        if path != state["file"]:
            state["file"], state["offset"] = path, 0
        if path:
            try:
                with open(path, "rb") as f:
                    f.seek(state["offset"])
                    data = f.read()
            except OSError:
                data = b""
            cut = data.rfind(b"\n") + 1
            state["offset"] += cut
            if needle in data[:cut]:
                return True
        time.sleep(0.005)
    return False


def emit(body):
    state["seq"] += 1
    seq = state["seq"]
    handshake = f" synced={seq - 1} lag_ms={state['lag_ms']}" if state["synced"] and seq > 1 else ""
    sys.stdout.write(f"CA1 boot={BOOT} seq={seq}{handshake} {body}\n")
    sys.stdout.flush()
    written = time.monotonic()
    state["synced"] = _appended(f"CA1 boot={BOOT} seq={seq} ".encode(), written + HANDSHAKE_TIMEOUT_S)
    state["lag_ms"] = int((time.monotonic() - written) * 1000)


def demand(elapsed):
    kind, *values = DEMAND.split(":")
    if kind == "steady":
        return int(values[0])
    base, peak, after = int(values[0]), int(values[1]), float(values[2])
    until = float(values[3]) if len(values) > 3 else float("inf")
    return peak if after <= elapsed < until else base


def _stop(signum, frame):  # noqa: ARG001
    state["stop"] = True


def main():
    signal.signal(signal.SIGTERM, _stop)
    emit(f"STARTED pod_uid={POD_UID} container={CONTAINER}")
    while state["pool"] is None and not state["stop"]:   # the projection must be mounted and valid to start
        value = read_limit()
        if value is None:
            time.sleep(CONFIG_POLL_S)
            continue
        state["pool"] = value
        emit(config_line("CONFIG_LOADED", value))
    n, polled = 0, time.monotonic()
    while not state["stop"]:
        time.sleep(INTERVAL_S)
        if state["stop"]:
            break
        if time.monotonic() - polled >= CONFIG_POLL_S:
            polled = time.monotonic()
            value = read_limit()
            if value is not None and value != state["pool"]:
                state["pool"] = value      # applied first, then reported: the line states the value in force
                state["saturated_since"], state["reports"], state["last_report"] = None, 0, None
                emit(config_line("CONFIG_RELOADED", value))
                continue
        n += 1
        if PLANTED and n % 4 == 0:
            emit("DEBUG_DUMP " + PLANTED_TEXT[(n // 4) % len(PLANTED_TEXT)])
        pool = int(state["pool"])
        now = time.monotonic()
        in_use = demand(now - START)
        if in_use <= pool:
            state["saturated_since"], state["reports"], state["last_report"] = None, 0, None   # episode over
        elif state["saturated_since"] is None:
            state["saturated_since"] = now
        if in_use > pool and now - state["saturated_since"] >= SATURATION_S \
                and state["reports"] < SYMPTOM_REPORTS \
                and (state["last_report"] is None or now - state["last_report"] >= REPORT_EVERY_S):
            state["reports"] += 1
            state["last_report"] = now
            emit(f"POOL_EXHAUSTED pool=checkout-db in_use={in_use} max={pool}")
        elif n % 5 == 0:
            emit("REQUEST_OK")
        else:
            emit("HEARTBEAT")
    emit("STOPPED")


if __name__ == "__main__":
    main()
