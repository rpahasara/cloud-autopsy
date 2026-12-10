"""CA-MS-04 advisory evidence job (owner GO of 2026-12-11, section B): deterministic synthetic fixtures only.

NO SCANNER RUNS HERE AND NO NETWORK IS USED. This checks that ``evidence.py advisory`` classifies every kind of
advisory evidence correctly, in particular that missing, unreadable, failed, unavailable, stale and
mismatched evidence is never reported as a successful scan. Its success means "the classifier behaves as
specified", never "no vulnerabilities". The fixtures are built in memory, relative to the current time and
the current inventory digest, so the result does not depend on the date.
"""

import datetime as dt
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import evidence as EV  # noqa: E402

ROOT = HERE.parents[1]


def fixtures(now, inventory):
    def doc(**overrides):
        base = {"schema": EV.ADVISORY_SCHEMA, "tool": "synthetic-fixture", "tool_version": "0",
                "scan_state": "completed", "scanned_at": (now - dt.timedelta(hours=1)).isoformat(),
                "inventory_digest": inventory, "findings": []}
        base.update(overrides)
        return base
    return [
        ("missing evidence", None, "no_evidence"),
        ("unknown schema", {"schema": "something-else"}, "unreadable"),
        ("scanner could not reach its advisory source", doc(scan_state="unavailable"), "scan_unavailable"),
        ("scanner failed", doc(scan_state="failed"), "scan_failed"),
        ("scan state absent", doc(scan_state=None), "scan_failed"),
        ("scan older than seven days", doc(scanned_at=(now - dt.timedelta(days=8)).isoformat()), "stale"),
        ("scan time in the future", doc(scanned_at=(now + dt.timedelta(days=1)).isoformat()), "stale"),
        ("naive scan time", doc(scanned_at=now.replace(tzinfo=None).isoformat()), "unreadable"),
        ("scan of another inventory", doc(inventory_digest="sha256:" + "0" * 64), "inventory_mismatch"),
        ("findings malformed", doc(findings="none"), "unreadable"),
        ("known-vulnerable synthetic fixture", doc(findings=[{"id": "SYNTHETIC-0001", "package": "example"}]),
         "findings"),
        ("clean synthetic fixture", doc(), EV.PASS_STATUS),
    ]


def main():
    now = dt.datetime.now(dt.timezone.utc)
    inventory = EV.inventory_digest(ROOT)
    print("SYNTHETIC ADVISORY FIXTURES ONLY: no scanner ran, no network was used; this is not a security scan.")
    wrong = 0
    for name, document, expected in fixtures(now, inventory):
        result = EV.advisory_status(document, inventory, now)
        ok = result["status"] == expected
        wrong += not ok
        print(json.dumps({"fixture": name, "expected": expected, "classified": result["status"],
                          "as_expected": ok}, sort_keys=True))
    passes = sum(1 for _, d, e in fixtures(now, inventory) if e == EV.PASS_STATUS)
    print(f"classifier checks: {12 - wrong} of 12 as expected; fixtures classified "
          f"{EV.PASS_STATUS}: {passes} (the clean synthetic fixture only; no real scan was evaluated)")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
