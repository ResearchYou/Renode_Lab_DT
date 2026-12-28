#!/usr/bin/env python3
"""The SteadyCut host model stays in the hub for now; import it from there."""
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True

HUB = Path(os.environ.get("SC_HUB",
                          str(Path.home() / "Renode_Lab_DT-factory/factory/plans/steadycut")))
if str(HUB) not in sys.path:
    sys.path.insert(0, str(HUB))
import motor  # noqa: E402,F401