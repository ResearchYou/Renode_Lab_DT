"""The Renode script (D4) and what a reset of the processor does to the yard."""
import gzip
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
import gen_resc  # noqa: E402

DATA = ROOT / "tests" / "data"


def script():
    return gen_resc.script(elf="/e.elf", plan="/p.txt", out=Path("/o")).splitlines()


def test_absent_memories_are_unregistered_after_the_platform():
    lines = script()
    platform = lines.index("machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl")
    for bank in ("fsmcBank1", "rom1", "rom2"):
        assert lines.index(f"sysbus Unregister sysbus.{bank}") > platform


def test_the_reset_macro_follows_the_elf():
    lines = script()
    at = lines.index("sysbus LoadELF @/e.elf")
    assert lines[at + 1] == ('macro reset "sysbus.cpu VectorTableOffset 0x08000000; '
                             'sysbus.nvic Frequency 168000000"')


def test_a_flown_reset_keeps_the_yard_and_its_outputs_at_the_board():
    """Flown row reboot_s1: the firmware resets itself once at 5 s."""
    with gzip.open(DATA / "l1s1_reboot.log.gz", "rt", encoding="ascii") as f:
        log = f.read().splitlines()
    with gzip.open(DATA / "l1s1_reboot.console.gz", "rt", encoding="ascii") as f:
        console = f.read()
    assert sum(" MODEL " in x for x in log) == 1 and log[-1].endswith(" END")
    boots = re.findall(r"RL_BOOT in=([0-9a-f]{3})", console)
    assert len(boots) == 2
    at = int(re.search(r"RL_REBOOTING t=(\d+)", console).group(1))
    assert boots[1] == inputs_at(log, at)
    # the processor's pins fall with the reset (a green goes out); the model does not restart
    assert any(x.split()[1:] == ["SIG", "sig=L2", "val=0"] and int(x.split()[0]) >= at for x in log)
    assert not any(x.split()[1] in ("TC", "DET") and at <= int(x.split()[0]) <= at + 10_000 for x in log)


def inputs_at(log, t):
    """The ten inputs as the model last drove them before `t`, as the firmware prints them."""
    tc, det = {}, {}
    for line in log:
        w = line.split()
        if int(w[0]) > t or len(w) < 2:
            break
        f = dict(x.split("=", 1) for x in w[2:] if "=" in x)
        if w[1] == "TC":
            tc.update({f["sec"]: f["val"]} if "sec" in f else f)
        elif w[1] == "DET" and "p" in f:
            det[f["p"]] = (f["normal"], f["reverse"])
        elif w[1] == "DET":
            det = {p: (f[f"{p}_n"], f[f"{p}_r"]) for p in ("P1", "P2")}
    bits = [tc[s] for s in ("AW", "T1", "M", "L", "T2", "AE")] + [*det["P1"], *det["P2"]]
    return format(sum(int(v) << i for i, v in enumerate(bits)), "03x")
