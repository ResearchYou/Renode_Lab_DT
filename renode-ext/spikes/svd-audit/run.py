#!/usr/bin/env python3
"""Hold a platform against the vendor's SVD file.  usage: run.py OUT"""
import collections, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]).resolve(); OUT.mkdir(parents=True, exist_ok=True)
SVD = {
    "nrf52840": ("@platforms/cpus/nrf52840.repl", ["/opt/zephyrproject/modules/hal/nordic/nrfx/bsp/stable/mdk/nrf52840.svd"]),
    "stm32f407": ("@platforms/cpus/stm32f4.repl", sorted(map(str, Path("/opt/renode").rglob("STM32F40*svd*")))),
}
CORE = {"NVIC", "SCB", "STK", "SCB_ACTRL", "NVIC_STIR", "FPU", "FPU_CPACR", "MPU", "DBG"}

for chip, (repl, svds) in SVD.items():
    if not svds:
        print(chip, "no SVD file"); continue
    lst = subprocess.run([sys.executable, str(HERE / "svdlist.py"), svds[0]], capture_output=True, text=True)
    if lst.returncode:
        print(chip, lst.stderr[-800:]); continue
    (OUT / f"{chip}.list").write_text(lst.stdout)
    regs = [l.split() for l in lst.stdout.splitlines()]
    (OUT / f"{chip}.resc").write_text(f"""include @{HERE}/SvdAudit.cs
mach create "dut"
machine LoadPlatformDescription {repl}
emulation AuditRegisters "dut" @{OUT}/{chip}.list @{OUT}/{chip}.audit
quit
""")
    hold = subprocess.Popen(["sleep", "300"], stdout=subprocess.PIPE)
    with open(OUT / f"{chip}.renode.log", "wb") as f:
        rc = subprocess.run(["timeout", "240", "renode", "--disable-xwt", "--plain", "--console", "-e", f"include @{OUT}/{chip}.resc"],
                            stdin=hold.stdout, stdout=f, stderr=subprocess.STDOUT).returncode
    hold.kill()
    log = (OUT / f"{chip}.renode.log").read_text(errors="replace")
    unhandled, cur = collections.defaultdict(str), None
    for l in log.splitlines():
        m = re.search(r"AUDIT (\w+) (\d+)", l)
        if m:
            cur = (m[1], int(m[2]))
        elif cur and re.search(r"[Uu]nhandled|unimplemented|non existing", l):
            unhandled[cur] += re.sub(r'^.*?\] ', '', l)[:200] + "|"
    aud = {}
    for l in (OUT / f"{chip}.audit").read_text().splitlines():
        f = l.split()
        aud[(f[1], int(f[0]))] = f[2:]
    per = collections.OrderedDict()
    detail = open(OUT / f"{chip}.findings.tsv", "w")
    for i, r in enumerate(regs):
        name, reg, acc = r[0], r[1], r[4]
        reset, mask, rw = int(r[5], 16), int(r[6], 16), int(r[7], 16)
        p = per.setdefault(name, collections.Counter()); p["regs"] += 1
        a = aud.get(("R", i), ["-", "-", "skip"])
        if a[0] == "-":
            p["absent"] += 1; continue
        p["model:" + a[0]] += 1
        full = (1 << int(r[3])) - 1
        verdict = []
        un = [k for k in "RW" if unhandled[(k, i)] and "nhandled bits" not in unhandled[(k, i)]]
        tag = [k for k in "RW" if "nhandled bits" in unhandled[(k, i)]]
        if un:
            p["undefined"] += 1; verdict.append("undefined")
        else:
            if a[2] not in ("skip",) and not a[2].startswith("exc") and (int(a[2], 16) ^ reset) & mask & full:
                p["reset"] += 1; verdict.append(f"reset {a[2]} want {reset:X}")
            if tag:
                p["tagged"] += 1; verdict.append("bits not modelled: " + "; ".join(sorted(set(re.findall(r"Unhandled bits: (\S+)", "".join(unhandled[(k, i)] for k in tag))))))
            w = aud.get(("W", i))
            if w and not tag and not w[2].startswith("exc"):
                stuck = rw & ~(int(w[2], 16) & ~int(w[3], 16)) & full
                if stuck:
                    p["stuck"] += 1; verdict.append(f"silent bits {stuck:X}")
            if any(x[2].startswith("exc") for x in (a, w or ["", "", ""])):
                p["exception"] += 1; verdict.append("exception")
            if not verdict:
                p["clean"] += 1
        if verdict:
            detail.write("\t".join([name, reg, r[2], a[0], "; ".join(verdict)]) + "\n")
    tot = collections.Counter()
    print(f"\n== {chip}: {Path(svds[0]).name} rc={rc}\n{'peripheral':16s} regs absent undefined tagged silent reset exc clean  model")
    for n, c in per.items():
        if n in CORE: continue
        tot.update({k: v for k, v in c.items() if not k.startswith("model")})
        tot["periph"] += 1; tot["periph_absent"] += c["absent"] == c["regs"]
        print(f"{n:16s} {c['regs']:4d} {c['absent']:6d} {c['undefined']:9d} {c['tagged']:6d} {c['stuck']:6d} {c['reset']:5d} {c['exception']:3d} {c['clean']:5d}  "
              + ",".join(k[6:] for k in c if k.startswith("model:")))
    print("TOTAL", dict(tot))
