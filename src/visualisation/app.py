"""Compatibility entrypoint for the SCTP Streamlit dashboard.

The modular implementation lives in ``src/visualisation/dashboard.py`` with
reusable components under ``src/visualisation/components/`` and read-only data
access / transforms / source traceability under ``src/visualisation/data/``.
This file forwards execution so older commands targeting ``app.py`` keep working.
"""

from __future__ import annotations

import runpy
from pathlib import Path

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).with_name("dashboard.py")), run_name="__main__")
else:
    # Streamlit executes scripts with ``__name__ == "__main__"``; direct import
    # (for example in tests) still executes the dashboard entrypoint.
    runpy.run_path(str(Path(__file__).with_name("dashboard.py")), run_name="__main__")
