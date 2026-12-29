#!/usr/bin/env python3
"""Build Zephyr's own driver test suites and run them, unmodified, on Renode.

usage: run_oracle.py TESTS.tsv OUT [--jobs N] [--prelude FILE] [--repl-map BOARD=REPL ...]
One line per suite in OUT/oracle.tsv, the UART and Renode logs beside it.
"""
import argparse, concurrent.futures as cf, os, re, subprocess, time
from pathlib import Path

Z = "/opt/zephyrproject/zephyr"
BOARD = {  # platform, console UART, lines run after LoadELF
    "stm32f4_disco": ("@platforms/boards/stm32f4_discovery-kit.repl", "usart2",
                      ["sysbus.nvic Frequency 168000000"]),
    "nrf52840dk/nrf52840": ("@platforms/cpus/nrf52840.repl", "uart0", []),
}
CASE = re.compile(r"^\s*(PASS|FAIL|SKIP) - (\S+) in ", re.M)

def one(board, test, out, args):
    key = f"{board.split('/')[0]}-{test.replace('/', '-')}"
    row = {"board": board.split("/")[0], "test": test, "result": "", "pass": 0, "fail": 0, "skip": 0,
           "failed": "", "unhandled": 0, "wall": 0.0}
    t0 = time.time()
    b = subprocess.run(["west", "build", "-p", "always", "-b", board, "-d", f"/tmp/b/{key}",
                        f"{Z}/tests/drivers/{test}"] , cwd=Z, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    (out / f"{key}.build.log").write_bytes(b.stdout[-20000:])
    if b.returncode:
        row["result"] = "no-build"
        return row
    repl, uart, extra = BOARD[board]
    repl = args.repls.get(board, repl)
    ulog, rlog = out / f"{key}.uart.log", out / f"{key}.renode.log"
    resc = Path(f"/tmp/b/{key}.resc")
    resc.write_text("\n".join(
        (Path(args.prelude).read_text().splitlines() if args.prelude else []) +
        ['mach create "dut"', f"machine LoadPlatformDescription {repl}",
         f"sysbus LoadELF @/tmp/b/{key}/zephyr/zephyr.elf", *extra, *args.post,
         f"sysbus.{uart} CreateFileBackend @{ulog} true",
         "emulation SetGlobalSerialExecution true", "emulation SetGlobalAdvanceImmediately true"] +
        [f'emulation RunFor "{args.virtual}"', "quit", ""]))
    hold = subprocess.Popen(["sleep", "900"], stdout=subprocess.PIPE)
    with open(rlog, "wb") as f:
        p = subprocess.Popen(["renode", "--disable-xwt", "--plain", "--console", "-e", f"include @{resc}"],
                             stdin=hold.stdout, stdout=f, stderr=subprocess.STDOUT)
        end, why = time.time() + args.timeout, "hang"
        while time.time() < end:
            if p.poll() is not None:
                why = "virtual-time-over" if p.returncode == 0 else f"renode-crash({p.returncode})"
                break
            if ulog.exists() and b"PROJECT EXECUTION" in ulog.read_bytes():
                time.sleep(0.5); why = "done"; break
            if rlog.stat().st_size > 32 << 20:
                why = "log-flood"; break
            time.sleep(0.5)
        if p.poll() is None:
            p.kill()
    hold.kill()
    u = ulog.read_text(errors="replace") if ulog.exists() else ""
    r = rlog.read_text(errors="replace")
    cases = {}
    for verdict, name in CASE.findall(u):
        cases[name] = verdict
    for v in cases.values():
        row[v.lower()] += 1
    row["failed"] = ",".join(n for n, v in cases.items() if v == "FAIL")
    ok = "PROJECT EXECUTION SUCCESSFUL" in u
    row["result"] = "pass" if ok and why == "done" else ("fail" if why == "done" else why)
    row["unhandled"] = len(set(re.findall(r"(\w+): (?:Unhandled|\[cpu.*?\] ?Unhandled).*?offset (0x[0-9A-F]+)", r)))
    row["wall"] = round(time.time() - t0, 1)
    if rlog.stat().st_size > 1 << 20:
        rlog.write_text(r[:400000] + "\n...cut...\n" + r[-400000:])
    return row

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tests"); ap.add_argument("out")
    ap.add_argument("--jobs", type=int, default=2); ap.add_argument("--prelude")
    ap.add_argument("--repl", action="append", default=[]); ap.add_argument("--post", action="append", default=[])
    ap.add_argument("--virtual", default="60"); ap.add_argument("--timeout", type=float, default=150)
    a = ap.parse_args()
    a.repls = dict(x.split("=", 1) for x in a.repl)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    todo = [l.split("\t") for l in Path(a.tests).read_text().splitlines() if l.strip() and l[0] != "#"]
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        rows = list(ex.map(lambda t: one(t[0], t[1], out, a), todo))
    cols = ["board", "test", "result", "pass", "fail", "skip", "unhandled", "wall", "failed"]
    txt = "\n".join(["\t".join(cols)] + ["\t".join(str(r[c]) for c in cols) for r in rows]) + "\n"
    (out / "oracle.tsv").write_text(txt); print(txt)

main()
