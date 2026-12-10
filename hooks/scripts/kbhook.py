#!/usr/bin/env python3
"""Hook entrypoint: kbhook.py <event>. Logic lives in kbtool.hooks."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from kbtool.hooks import HANDLERS, run_cli  # noqa: E402

if len(sys.argv) != 2 or sys.argv[1] not in HANDLERS:
    sys.stderr.write("usage: kbhook.py <" + "|".join(HANDLERS) + ">\n")
    sys.exit(0)
sys.exit(run_cli(sys.argv[1]))
