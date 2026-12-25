#!/usr/bin/env python3
"""Generate the per-run plan.h headers, the Renode script and the power-cut hook of CarpatSat.

    gen_resc.py --seed 1 --level 1 --out OUT --headers-only
    gen_resc.py --seed 1 --level 1 --out OUT --obc-elf OBC.elf [--bus-elf B.elf] [--radio-elf R.elf]

The plan.h headers (bus, radio and smoke OBC) are compiled into each Zephyr application; the seed
is never read by a node at run time.  The full form writes OUT/run.resc with three STM32F4 kit
machines on one LabSTMCAN hub (the reset macro and hook of the cs01 spike), the MRAM configuration
page (key, last counter, last sequence count) on the obc machine before its first boot, the two
power cuts on level 2 anchored to the radio's ANS/REL lines, and OUT/cs_hook.py.  Logs land in
OUT/bus.log, OUT/radio.log, OUT/obc.log and OUT/driver.log.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MODEL_DIR = ROOT / "trusted" / "model"
if str(MODEL_DIR) not in sys.path:
    sys.path.insert(0, str(MODEL_DIR))

try:
    from labkit.resc import Resc, ram_fill
except ImportError:  # local host run of the generator without the hub on PYTHONPATH
    for _p in ("/opt/labkit", str(Path.home() / "Renode_Lab_DT-factory/factory/kit")):
        if _p not in sys.path:
            sys.path.append(_p)
    from labkit.resc import Resc, ram_fill

from cs_plan import MRAM, MRAM_CFG_MAGIC, Plan, draw  # noqa: E402

QUANTUM_S = 0.0001
SYSTICK_HZ = 168_000_000
CAN1_MCR = 0x40006400
EXTRA_S = 0.3
TRIGGER_NAMES = {
    "": "CS_TRIG_TIME",
    "soc_545": "CS_TRIG_SOC545",
    "soc_550": "CS_TRIG_SOC550",
    "after_refuse": "CS_TRIG_AFTER_REFUSE",
    "cut1_replay": "CS_TRIG_CUT1_REPLAY",
    "cut1_next": "CS_TRIG_CUT1_NEXT",
    "cut2_replay": "CS_TRIG_CUT2_REPLAY",
    "cut2_next": "CS_TRIG_CUT2_NEXT",
}


def _event_time(plan: Plan, name: str) -> int:
    for e in plan.events:
        if e.name == name:
            return e.t_ms
    raise KeyError(f"event {name!r} missing from plan")


def write_headers(plan: Plan, out_dir: Path) -> None:
    """Write plan.h for bus, radio and the smoke OBC under out_dir/plan/<node>/plan.h."""
    pdir = out_dir / "plan"

    # --- bus ------------------------------------------------------------------------------
    decay_num = int(round((2.0 ** (-0.1 / plan.half_life)) * 1_000_000_000))
    bias_mp = int(round(plan.bias * 1000))
    bus = f"""#ifndef CS_PLAN_BUS_H
#define CS_PLAN_BUS_H
#include <stdint.h>
#define CS_SEED {plan.seed}u
#define CS_LEVEL {plan.level}u
#define CS_END_MS {plan.end_ms}u
#define CS_P_SUN_UW {int(round(plan.p_sun * 1_000_000))}u
#define CS_CAP_MWH {int(round(plan.cap * 1000))}u
#define CS_LOAD_1E4 {int(round(plan.load * 10000))}u
#define CS_BIAS_MP ({bias_mp})
#define CS_SOC0_MP {int(round(plan.soc0 * 1000))}
#define CS_T0_MS {plan.t0_ms}u
#define CS_RATE0_X100 {int(round(plan.rate0 * 100))}u
#define CS_DECAY_NUM {decay_num}ULL
#define CS_DECAY_DEN 1000000000ULL
#define CS_PHASE_EPS_MS {plan.phases['eps_ms']}u
#define CS_PHASE_ORBIT_MS {plan.phases['orbit_ms']}u
#define CS_PHASE_ADCS_MS {plan.phases['adcs_ms']}u
#define CS_RATE2_MS {_event_time(plan, 'rate_script_2')}u
#define CS_ADCS_GAP_MS {_event_time(plan, 'adcs_gap')}u
#endif
"""
    # --- radio ----------------------------------------------------------------------------
    cmds = []
    for c in plan.commands:
        data = ", ".join(f"0x{int(c.data[i:i + 2], 16):02x}" for i in range(0, len(c.data), 2))
        trig = TRIGGER_NAMES[c.trigger]
        cmds.append(
            f"  {{{trig}, {c.time_ms}u, {c.expect}u, {c.cut}u, {c.counter}u, {c.opcode}u, "
            f"{c.arg}u, {{{data}}}}}")
    radio = f"""#ifndef CS_PLAN_RADIO_H
#define CS_PLAN_RADIO_H
#include <stdint.h>
#define CS_SEED {plan.seed}u
#define CS_LEVEL {plan.level}u
#define CS_END_MS {plan.end_ms}u
#define CS_TRIG_TIME 0u
#define CS_TRIG_SOC545 1u
#define CS_TRIG_SOC550 2u
#define CS_TRIG_AFTER_REFUSE 3u
#define CS_TRIG_CUT1_REPLAY 4u
#define CS_TRIG_CUT1_NEXT 5u
#define CS_TRIG_CUT2_REPLAY 6u
#define CS_TRIG_CUT2_NEXT 7u
#define CS_CMD_COUNT {len(plan.commands)}u
struct cs_plan_cmd {{
\tuint8_t trigger;
\tuint32_t time_ms;
\tuint8_t expect;
\tuint8_t cut;
\tuint32_t counter;
\tuint8_t opcode;
\tuint8_t arg;
\tuint8_t data[20];
}};
static const struct cs_plan_cmd cs_cmds[CS_CMD_COUNT] = {{
{",".join(chr(10) + c for c in cmds).lstrip()}
}};
#endif
"""
    # --- smoke OBC ------------------------------------------------------------------------
    frames = []
    for f in plan.smoke_frames:
        frames.append(f"  {{{f['t_ms']}u, {f['bits']}u}}")
    smoke = f"""#ifndef CS_PLAN_OBC_H
#define CS_PLAN_OBC_H
#include <stdint.h>
#define CS_SEED {plan.seed}u
#define CS_LEVEL {plan.level}u
#define CS_END_MS {plan.end_ms}u
#define CS_SMOKE_COUNT {len(plan.smoke_frames)}u
struct cs_smoke_frame {{
\tuint32_t t_ms;
\tuint8_t bits;
}};
static const struct cs_smoke_frame cs_smoke[CS_SMOKE_COUNT] = {{
{",".join(chr(10) + c for c in frames).lstrip()}
}};
#endif
"""
    for node, text in (("bus", bus), ("radio", radio), ("obc", smoke)):
        d = pdir / node
        d.mkdir(parents=True, exist_ok=True)
        (d / "plan.h").write_text(text, encoding="utf-8")


def config_word_lines(plan: Plan) -> list[str]:
    """The MRAM configuration page at 0x60000000: magic, key[16], last_counter, last_seq."""
    key = plan.key
    values = [
        MRAM_CFG_MAGIC,
        int.from_bytes(key[0:4], "little"),
        int.from_bytes(key[4:8], "little"),
        int.from_bytes(key[8:12], "little"),
        int.from_bytes(key[12:16], "little"),
        plan.last_counter & 0xFFFFFFFF,
        (plan.last_seq & 0xFFFF),
        0,
    ]
    base = MRAM["cfg"]
    return [f"sysbus WriteDoubleWord 0x{base + 4 * i:08X} 0x{v:08X}" for i, v in enumerate(values)]


def write_meta(plan: Plan, out_dir: Path) -> None:
    (out_dir / "meta.json").write_text(json.dumps({
        "seed": plan.seed, "level": plan.level, "end_ms": plan.end_ms, "t0_ms": plan.t0_ms,
        "phases": plan.phases, "flips": plan.flips,
    }, indent=2) + "\n", encoding="utf-8")
    (out_dir / "plan.json").write_text(json.dumps(plan.to_dict(), indent=2) + "\n",
                                       encoding="utf-8")


def prepare_platform(out_dir: Path, model_src: Path) -> tuple[Path, Path]:
    """Copy and rename the board/platform files so CAN.LabSTMCAN replaces CAN.STMCAN."""
    lab_dir = out_dir / "lab"
    lab_dir.mkdir(parents=True, exist_ok=True)
    renode_dir = Path(shutil.which("renode") or "/opt/renode").resolve().parent
    cpus = renode_dir / "platforms/cpus"
    boards = renode_dir / "platforms/boards"
    stm32f4 = (cpus / "stm32f4.repl").read_text()
    stm32f4_lab = lab_dir / "stm32f4-lab.repl"
    stm32f4_lab.write_text(stm32f4.replace("CAN.STMCAN", "CAN.LabSTMCAN"))
    for board in boards.glob("stm32f4_discovery*.repl"):
        text = board.read_text()
        text = text.replace('"platforms/cpus/stm32f4.repl"', f'"{stm32f4_lab}"')
        (lab_dir / board.name).write_text(text)
    kit = lab_dir / "stm32f4_discovery-kit.repl"
    if not kit.is_file():
        raise SystemExit(f"stm32f4 discovery kit board not found under {boards}")
    shutil.copyfile(kit, lab_dir / "board.repl")
    model = lab_dir / "LabSTMCAN.cs"
    shutil.copyfile(model_src, model)
    return lab_dir / "board.repl", model


def hook_source(out_dir: Path, plan: Plan) -> str:
    log = str((out_dir / "driver.log").resolve())
    flips = {f["cut"]: (f["addr"], f["bit"]) for f in plan.flips}
    return f'''# Generated by gen_resc.py: CarpatSat power-cut line hook (hook-only, one RunFor).
# Radio firmware prints "ANS n=<cut> t=<ms>" when the ACK (code 0) of the cut command arrived,
# or after its timeout for the smoke OBC; "REL n=<cut> t=<ms>" follows 300 ms later.  On ANS the
# hook resets the OBC (the reset macro fills its RAM), halts its CPU, flips one bit of the counter
# field of the drawn record copy, and releases the CPU on REL.
CUT_ANSWERS = ({plan.flips[0]["cut"]}, {plan.flips[1]["cut"]})
HOLD_MS = 300
FLIPS = {flips!r}
LOG_PATH = {log!r}
MON = None
CUT_IDX = 0
CUT_RADIO_T = 0
HELD = False
CUTS_DONE = []

def _log(text):
    f = open(LOG_PATH, "a")
    try:
        f.write(text + "\\n")
    finally:
        f.close()

def _out(text):
    _log(text)
    try:
        print(text)
    except Exception:
        pass

def _fields(line):
    out = {{}}
    for tok in line.replace("\\r", " ").replace("\\n", " ").split():
        if "=" in tok:
            k, v = tok.split("=", 1)
            out[k] = v
    return out

def start(monitor):
    global MON
    MON = monitor
    _out("DRV hook-only start cuts=%s hold_ms=%d" % (repr(CUT_ANSWERS), HOLD_MS))

def finish():
    _out("DRV done cuts=%d" % len(CUTS_DONE))

def hook_line(line):
    global CUT_IDX, CUT_RADIO_T, HELD
    if MON is None:
        return
    toks = line.replace("\\r", " ").replace("\\n", " ").split()
    if not toks:
        return
    kind = toks[0]
    fields = _fields(line)
    try:
        radio_t = int(fields.get("t", "-1"))
    except ValueError:
        radio_t = -1
    if kind == "ANS":
        if "n" not in fields:
            return
        try:
            n = int(fields["n"])
        except ValueError:
            return
        if n not in CUT_ANSWERS or n in CUTS_DONE:
            return
        idx = CUT_ANSWERS.index(n) + 1
        CUT_IDX = idx
        CUT_RADIO_T = radio_t
        _out("CUT idx=%d ans=%d t_ms=%d radio_t=%d raw=%s" % (
            idx, n, radio_t, radio_t, line.strip()))
        try:
            MON.Parse('mach set "obc"')
            MON.Parse('cpu IsHalted true')
            MON.Parse('machine Reset')
            MON.Parse('cpu IsHalted true')
            MON.Parse('mach set "obc"')
            bus = MON.Machine["sysbus"]
            addr, bit = FLIPS[idx]
            old = int(bus.ReadDoubleWord(addr)) & 0xFFFFFFFF
            new = old ^ (1 << bit)
            MON.Parse('sysbus WriteDoubleWord 0x%08X %d' % (addr, new))
            _out("HOLD idx=%d t_ms=%d release_ms=%d bitflip_addr=0x%08X bitflip_bit=%d "
                 "old=0x%08X new=0x%08X held=1" % (
                     idx, radio_t, radio_t + HOLD_MS, addr, bit, old, new))
            HELD = True
            CUTS_DONE.append(n)
        except Exception as exc:
            _out("ERROR idx=%d exc=%s" % (idx, str(exc)))
    elif kind == "REL":
        if not HELD:
            return
        try:
            MON.Parse('mach set "obc"')
            MON.Parse('cpu IsHalted false')
            _out("RELEASE t_ms=%d hold_ms=%d radio_t=%d idx=%d" % (
                radio_t, radio_t - CUT_RADIO_T, radio_t, CUT_IDX))
            HELD = False
        except Exception as exc:
            _out("ERROR release exc=%s" % str(exc))
    elif kind == "CMD":
        pass
'''


def build_script(plan: Plan, bus_elf: Path, radio_elf: Path, obc_elf: Path, out_dir: Path,
                 board: Path, model: Path) -> str:
    script = Resc()
    script.comment(f"CarpatSat seed {plan.seed} level {plan.level}, {plan.end_ms / 1000.0:g} virtual s")
    script.include(str(model))
    fill = ram_fill(out_dir)
    for name, elf in (("bus", bus_elf), ("radio", radio_elf), ("obc", obc_elf)):
        script.mach_create(name).mach_set(name).platform(str(board))
        after = [f"sysbus.nvic Frequency {SYSTICK_HZ}",
                 f"sysbus WriteDoubleWord 0x{CAN1_MCR:08X} 0x10000", *fill]
        script.reset_macro(str(elf), *after)
        if name == "obc":
            for line in config_word_lines(plan):
                script.raw(line)
        script.uart_file("usart2", str(out_dir / f"{name}.log"))
    script.serial_execution()
    script.can_hub("hub", [("bus", "can1"), ("radio", "can1"), ("obc", "can1")])
    script.raw("logLevel 3")
    script.quantum(QUANTUM_S)
    script.lift_realtime_hold()
    script.raw(f'python "import sys; sys.path.insert(0, {str(out_dir.resolve())!r})"')
    script.raw('python "import cs_hook"')
    script.mach_set("radio")
    script.raw('python "cs_hook.start(monitor)"')
    for name in ("1", "2"):
        script.raw(f'sysbus.usart2 AddLineHook "ANS n={name} " '
                   f'"import cs_hook; cs_hook.hook_line(line)"')
        script.raw(f'sysbus.usart2 AddLineHook "REL n={name} " '
                   f'"import cs_hook; cs_hook.hook_line(line)"')
    script.run_for(plan.end_ms / 1000.0 + EXTRA_S)
    script.raw('python "cs_hook.finish()"')
    script.finish()
    return script.text()


def generate(seed: int, level: int, out_dir: Path, obc_elf: Path, bus_elf: Path,
             radio_elf: Path) -> Path:
    plan = draw(seed, level)
    out_dir.mkdir(parents=True, exist_ok=True)
    write_headers(plan, out_dir)
    write_meta(plan, out_dir)
    for elf, name in ((bus_elf, "bus"), (radio_elf, "radio"), (obc_elf, "obc")):
        if not elf.is_file():
            raise SystemExit(f"no {name} ELF at {elf}")
    model_src = ROOT / "trusted" / "renode" / "LabSTMCAN.cs"
    board, model = prepare_platform(out_dir, model_src)
    resc = out_dir / "run.resc"
    resc.write_text(build_script(plan, bus_elf.resolve(), radio_elf.resolve(), obc_elf.resolve(),
                                 out_dir.resolve(), board, model), encoding="utf-8")
    (out_dir / "cs_hook.py").write_text(hook_source(out_dir, plan), encoding="utf-8")
    (out_dir / "driver.log").write_text("", encoding="utf-8")
    return resc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="CarpatSat scenario generator (plan.h headers and .resc).")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--level", type=int, choices=(1, 2), default=1)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--obc-elf", type=Path)
    ap.add_argument("--bus-elf", type=Path)
    ap.add_argument("--radio-elf", type=Path)
    ap.add_argument("--headers-only", action="store_true",
                    help="only write plan.h headers, plan.json and meta.json (no ELFs needed)")
    args = ap.parse_args(argv)
    out = args.out.resolve()
    if args.headers_only:
        plan = draw(args.seed, args.level)
        out.mkdir(parents=True, exist_ok=True)
        write_headers(plan, out)
        write_meta(plan, out)
        print(out)
        return 0
    if args.obc_elf is None:
        ap.error("--obc-elf is required unless --headers-only")
    bus_elf = args.bus_elf or (out / "bus.elf")
    radio_elf = args.radio_elf or (out / "radio.elf")
    resc = generate(args.seed, args.level, out, args.obc_elf, bus_elf, radio_elf)
    print(resc)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
