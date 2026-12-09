"""Run one CA-MS-03 platform process role from a checkout (synthetic data only).

  python -I tools/platform_role.py api    --grants FILE [--port N]
  python -I tools/platform_role.py worker --tenant UUID [...]
  python -I tools/platform_role.py relay  --tenant UUID [...] --consumer-file FILE

Equivalent to ``python -m cloud_autopsy.app.roles`` with ``src`` on the import path; see that module (and
docs/platform/ca-ms-03/process-roles.md) for configuration, shutdown and exit codes.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from cloud_autopsy.app import roles  # noqa: E402

if __name__ == "__main__":
    sys.exit(roles.main())
