"""The host model lives in the factory hub until step 2 copies it: import it from there."""
import os
import sys
from pathlib import Path

HUB = Path(os.environ.get("TK_HUB", Path.home() / "Renode_Lab_DT-factory/factory/plans/turnkeeper"))
sys.path.append(str(HUB))
import bus  # noqa: E402

__all__ = ["bus"]
