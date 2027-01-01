import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools" / "study"), str(ROOT / "trusted" / "tools"), str(ROOT / "trusted" / "native")]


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

        def fly(seed, directory, jump=False):
            env = dict(os.environ)
            if jump:
                env["QUAD_BARO_JUMP"] = "1"
            else:
                env.pop("QUAD_BARO_JUMP", None)
            subprocess.run([str(built[key]), str(seed), str(directory)], check=True, timeout=120, env=env)
            (Path(directory) / "seed.txt").write_text(f"{seed}\n")
            return Path(directory)

        return fly

    return build


@pytest.fixture(scope="session")
def host_suite(tmp_path_factory):
    """host_suite(tree, seed, *cflags) -> rows of suite.measure, without the sandbox."""
    import mutants

    work = {}

    def run(tree, seed=1, *cflags, level=None):
        key = (str(tree), cflags, level)
        if key not in work:
            work[key] = tmp_path_factory.mktemp("suite")
        return mutants.host_suite(Path(tree), work[key], seed, cflags, level=level)

    return run


@pytest.fixture(scope="session")
def mutant(tmp_path_factory):
    """mutant(name) -> firmware tree with that patch applied."""
    import mutants

    def make(name):
        return mutants.make(name, tmp_path_factory.mktemp("mutants") / name)

    return make
