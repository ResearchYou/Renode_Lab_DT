import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="session")
def hostfly(tmp_path_factory):
    """hostfly(tree, *cflags) -> fly(seed, directory): build a firmware tree natively, fly it."""
    built = {}

    def build(tree, *cflags):
        key = (str(tree), cflags)
        if key not in built:
            out = tmp_path_factory.mktemp("hostfly") / "fly"
            subprocess.run(["bash", str(ROOT / "trusted/hostfly/build.sh"), str(tree), str(out), *cflags], check=True)
            built[key] = out

        def fly(seed, directory):
            subprocess.run([str(built[key]), str(seed), str(directory)], check=True, timeout=120)
            (Path(directory) / "seed.txt").write_text(f"{seed}\n")
            return Path(directory)

        return fly

    return build
