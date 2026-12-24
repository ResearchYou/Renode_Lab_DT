"""Where the tests find labkit: /opt/labkit in the image, LABKIT_DIR or a hub checkout elsewhere."""

import os
import sys
from pathlib import Path

if "LABKIT_DIR" not in os.environ:
    for place in (Path("/opt/labkit"), Path.home() / "Renode_Lab_DT-factory/factory/kit"):
        if (place / "labkit/completion.py").is_file():
            os.environ["LABKIT_DIR"] = str(place)
            break
if "LABKIT_DIR" in os.environ:
    sys.path.insert(0, os.environ["LABKIT_DIR"])
