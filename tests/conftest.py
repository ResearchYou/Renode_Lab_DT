import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted/tools"))
sys.path.insert(0, str(ROOT / "trusted/model"))
sys.path.insert(0, str(ROOT / "trusted/native"))
sys.path.insert(0, str(ROOT / "trusted/labkit"))