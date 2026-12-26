"""The given files: the headers compile alone against the shim, and hold the interface of SPEC section 7."""
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SHIM = ROOT / "trusted" / "twin" / "shim" / "include"


@pytest.mark.parametrize("header", ["gw_bus.h", "mbap.h", "rtu.h", "gateway.h"])
def test_header_compiles_alone(header, tmp_path):
    (tmp_path / "rtu_rx.h").write_text("#pragma once\nstruct rtu_rx { int n; };\n")
    (tmp_path / "t.c").write_text(f'#include "{header}"\n')
    subprocess.run(["gcc", "-std=gnu11", "-Wall", "-Werror", "-fsyntax-only", f"-I{SHIM}",
                    f"-I{ROOT / 'given' / 'include'}", f"-I{tmp_path}", str(tmp_path / "t.c")], check=True)


def test_prj_conf_has_the_limits():
    text = (ROOT / "given" / "prj.conf").read_text()
    for line in ("CONFIG_NET_MAX_CONTEXTS=8", "CONFIG_NET_MAX_CONN=8", "CONFIG_ZVFS_POLL_MAX=5"):
        assert line in text.splitlines()


def test_the_cluster_script_copies_the_given_files_over_a_participants_tree():
    script = ROOT / "trusted" / "tools" / "run_cluster.sh"
    subprocess.run(["bash", "-n", str(script)], check=True)
    text = script.read_text()
    assert text.index('"$GW_SRC/." "$BUILD/app_tree/"') < text.index('"$ROOT/given/." "$BUILD/app_tree/"')
    # "$BUILD/gw" must not be a prefix of the source directory (cg02-accepted-a: BUILD_FAIL gw)
    assert not any(f"GW_SRC=$BUILD/{name}" in text for name in ("client", "device", "gw"))
