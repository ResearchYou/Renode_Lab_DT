#!/usr/bin/env python3
"""How much does each oracle see? One seeded fault at a time in TimedCAN.cs, two judges on each:
Zephyr's CAN suites (one machine) and the bus experiments of ../timed-can with their judge.
usage: mutants.py TIMED_CAN_DIR OUT PART PARTS"""
import re, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC, OUT, PART, PARTS = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), int(sys.argv[3]), int(sys.argv[4])
OUT.mkdir(parents=True, exist_ok=True)
M = [  # name, text that occurs once, replacement
    ("none", "", ""),
    ("txok-missing", "Complete(r, Txok);", "Complete(r, 0);"),
    ("extended-flag-lost", "frame.Id << 3 | 4 :", "frame.Id << 3 :"),
    ("remote-flag-lost", "(frame.RemoteFrame ? 2u : 0);", "0u;"),
    ("fifo-of-two", "if(f.Queue.Count == 3)", "if(f.Queue.Count == 2)"),
    ("mask-ignored", "((r1 ^ rir) & r2 & ~1u) == 0", "true"),
    ("one-shot-ignored", "OneShot => (mcr & 0x10) != 0;", "OneShot => false;"),
    ("abort-ignored", "(bits & 0x80) != 0 && active[m] != null", "(bits & 0x80) == 0x100 && active[m] != null"),
    ("bit-time-short", "var quanta = 3 +", "var quanta = 2 +"),
    ("no-auto-recovery", "if((mcr & 0x40) != 0)       // ABOM", "if((mcr & 0x40) == 0x100)"),
    ("tec-plus-1", "tec += 8", "tec += 1"),
    ("rec-frozen", "rec = Math.Min(rec + 1, 255)", "rec = Math.Min(rec, 255)"),
    ("no-status-interrupt", "(ier & 1 << 15) != 0 && erri", "(ier & 1 << 15) != 0 && erri && tec < 0"),
    ("high-word-lost", "(i < 4 ? tdl[m] : tdh[m])", "tdl[m]"),
    ("dlc-8-is-0", "Math.Min(tdt[m] & 0xF, 8)", "Math.Min(tdt[m] & 0x7, 8)"),
    ("arbitration-reversed", "var key = contenders.Min(", "var key = contenders.Max("),
    ("ack-not-needed", "if(!destroyed && !matching.Any(n => !n.Silent))", "if(!destroyed && matching.Count < 0)"),
    ("no-interframe-gap", "busFree = end + 3 * bit;", "busFree = end;"),
    ("no-suspend", "node.ErrorActive ? 0 : end + 11 * bit", "0"),
    ("no-ack-exception", "!(error == CANError.Ack && !p.Node.ErrorActive)", "true"),
    ("wrong-rate-unnoticed", "Math.Abs((double)a - b) > 0.02 * b", "Math.Abs((double)a - b) > 20.0 * b"),
]
src = (SRC / "TimedCAN.cs").read_text()
for name, old, new in M[1:]:
    assert src.count(old) == 1, (name, src.count(old))
if PARTS == 0:
    sys.exit("every mutation applies")
tsv = Path("/tmp/can.tsv"); tsv.write_text("stm32f4_disco\tcan/api\nstm32f4_disco\tcan/timing\n")
R = Path("/opt/renode/platforms")
Path("/tmp/m-cpu.repl").write_text((R / "cpus/stm32f4.repl").read_text().replace("CAN.STMCAN", "CAN.TimedSTMCAN"))
Path("/tmp/m.repl").write_text('using "/tmp/m-cpu.repl"\n')
print(f"{'mutant':24s} {'Zephyr suites':44s} bus experiments", flush=True)
for i, (name, old, new) in enumerate(M):
    if i % PARTS != PART and i:
        continue
    d = Path("/tmp/mut") / name
    shutil.copytree(SRC, d)
    (d / "TimedCAN.cs").write_text(src.replace(old, new) if old else src)
    (d / "pre").write_text(f"include @{d}/TimedCAN.cs\n")
    subprocess.run([sys.executable, HERE / "run_oracle.py", tsv, OUT / name / "suite", "--jobs", "2", "--prelude", d / "pre",
                    "--repl", "stm32f4_disco=@/tmp/m.repl"], capture_output=True)
    rows = [l.split("\t") for l in (OUT / name / "suite/oracle.tsv").read_text().splitlines()[1:]]
    failed = [t for r in rows for t in r[8].split(",") if t]
    suite = "pass" if all(r[2] == "pass" for r in rows) else "CAUGHT " + ",".join(r[2] for r in rows) + f" {len(failed)}: " + ",".join(failed)[:60]
    p = subprocess.run([sys.executable, d / "run.py", OUT / name / "bus", "arb", "set", "starve", "rate", "attack", "alone", "inject"],
                       env={**__import__("os").environ, "KINDS": "timed"}, capture_output=True, text=True)
    (OUT / name / "bus.txt").write_text(p.stdout + p.stderr)
    bad = re.findall(r"^FAIL (.*)", p.stdout, re.M)
    bus = "pass" if "judge: PASS" in p.stdout else f"CAUGHT {len(bad)}: {(bad or ['judge crashed: ' + p.stderr.strip()[-80:]])[0][:90]}"
    if any("error CS" in f.read_text(errors="replace") for f in (OUT / name).rglob("*renode.log")):
        suite = bus = "INVALID: does not compile"
    print(f"{name:24s} {suite:44s} {bus}", flush=True)
