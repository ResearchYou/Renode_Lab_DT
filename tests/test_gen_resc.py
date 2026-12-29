"""gen_resc.py writes what it says."""
from pathlib import Path

import pytest

import gen_resc
import plan_page


@pytest.fixture
def script(tmp_path):
    elfs = []
    for name in ("gw", "client", "device"):
        elfs.append(tmp_path / f"{name}.elf")
        elfs[-1].write_bytes(b"x")
    resc = gen_resc.generate(4, 2, tmp_path / "out", *elfs, renode_dir=Path("/opt/renode"))
    return tmp_path / "out", resc.read_text().splitlines()


def test_the_script_has_five_machines_one_switch_one_hub(script):
    _, lines = script
    assert [x.split('"')[1] for x in lines if x.startswith("mach create")] == ["gw", "scada", "panel", "fridge", "rack"]
    assert sum(x.startswith("emulation CreateSwitch") for x in lines) == 1
    assert sum(x.startswith("emulation CreateUARTHub") for x in lines) == 1
    assert 'emulation SetGlobalQuantum "00:00:00.000100"' in lines
    assert "emulation SetGlobalSerialExecution true" in lines
    assert sum(x.startswith("emulation RunFor ") for x in lines) == 10 and lines[-1] == "quit" and "LABKIT-END" in lines[-2]


def test_every_trusted_node_gets_its_page_before_the_run(script):
    out, lines = script
    pages = [x for x in lines if x.startswith("sysbus LoadBinary")]
    assert len(pages) == 4 and all(x.endswith(f"0x{plan_page.ADDRESS:08X}") for x in pages)
    for node in ("scada", "panel", "fridge", "rack"):
        assert plan_page.parse((out / "pages" / f"{node}.bin").read_bytes())["seed"] == 4
    assert max(map(lines.index, pages)) < next(i for i, x in enumerate(lines) if x.startswith("emulation RunFor"))
