"""Command-line wrapper for the dashboard data preflight check."""

from __future__ import annotations

import sys

from .repository import _main

if __name__ == "__main__":
    sys.exit(_main())
