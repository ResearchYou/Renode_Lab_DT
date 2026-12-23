#!/usr/bin/env python3
"""Bisect Renode's memory growth on the gateway run (sp-04a4).

Runs on the cluster only (needs west, renode and the labkit module). Builds the gateway and the
test station once, then for each variant and each virtual-second point writes a .resc through
gen_resc_gw.build_script and runs Renode under /usr/bin/time -v, printing the variant, the
seconds, wall_ms and peak_kib:

    python3 tools/tests/bisect_lab.py --variants base,q001 --seconds 20,40 --work /tmp/bis

Variants: base (gateway + one station, as now), gw_only (gateway alone, no hub), ts_only (one
station alone, no hub), q001 (quantum 0.001), noserial (no serial execution), nolog (no usart2
file backends), noplan (no plan entries, so no OFFER), three (gateway + three stations).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent
TRUSTED = TOOLS.parent
for _p in ("/opt/labkit", str(TRUSTED.parent / "labkit")):
    sys.path.insert(0, _p)
sys.path.insert(0, str(TOOLS))

import gen_resc_gw as GEN  # noqa: E402
from labkit.resc import Resc, format_duration  # noqa: E402

VARIANTS = ("base", "gw_only", "ts_only", "q001", "noserial", "nolog", "noplan", "three")


def build(work: Path) -> tuple[Path, Path, Path]:
    apps = work / "apps"
    apps.mkdir(parents=True, exist_ok=True)
    for name in ("common", "gateway", "teststation"):
        dst = apps / name
        subprocess.run(["rm", "-rf", str(dst)], check=True)
        subprocess.run(["cp", "-r", str(TRUSTED / name), str(dst)], check=True)
    for app in ("gateway", "teststation"):
        subprocess.run(
            ["west", "build", "-p", "always", "-b", "stm32f4_disco", "-d",
             str(apps / app / "build"), str(apps / app)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    images = work / "images"
    subprocess.run(["bash", str(TOOLS / "make_images.sh"), str(images)], check=True,
                   stdout=subprocess.DEVNULL)
    return (apps / "gateway/build/zephyr/zephyr.elf", apps / "teststation/build/zephyr/zephyr.elf",
            images)


def variant_script(variant: str, gateway: Path, station: Path, images: Path, out: Path,
                   seconds: float) -> Resc:
    if variant == "base":
        return GEN.build_script(gateway, station, images, 1, out, seconds)
    if variant == "three":
        return GEN.build_script(gateway, station, images, 3, out, seconds)
    if variant == "q001":
        return GEN.build_script(gateway, station, images, 1, out, seconds, quantum=0.001)
    if variant == "noserial":
        return GEN.build_script(gateway, station, images, 1, out, seconds, serial_execution=False)
    if variant == "nolog":
        return GEN.build_script(gateway, station, images, 1, out, seconds, file_logs=False)
    if variant == "noplan":
        return GEN.build_script(gateway, station, images, 1, out, seconds, plan=False)
    if variant == "gw_only":
        script = Resc()
        renode_dir = Path(GEN.shutil.which("renode") or "renode").resolve().parent
        script.path_add(str(renode_dir))
        script.path_add(str(renode_dir / "platforms/boards"))
        script.mach_create("n3")
        script.mach_set("n3")
        script.platform(GEN.PLATFORM)
        script.raw(f"sysbus.nvic Frequency {GEN.SYSTICK_HZ}")
        script.load_elf(str(gateway))
        for line in GEN.load_image_lines(images):
            script.raw(line)
        for line in GEN.plan_lines(1):
            script.raw(line)
        script.uart_file("usart2", str(out / "n3.log"))
        script.raw("logLevel 3")
        script.quantum(GEN.QUANTUM_S)
        script.serial_execution()
        script.run_for(seconds)
        script.quit()
        return script
    if variant == "ts_only":
        script = Resc()
        renode_dir = Path(GEN.shutil.which("renode") or "renode").resolve().parent
        script.path_add(str(renode_dir))
        script.path_add(str(renode_dir / "platforms/boards"))
        script.mach_create("n0")
        script.mach_set("n0")
        script.platform(GEN.PLATFORM)
        script.raw(f"sysbus.nvic Frequency {GEN.SYSTICK_HZ}")
        script.load_elf(str(station))
        script.raw(f"sysbus WriteDoubleWord 0x{GEN.ROLE_ADDR:08X} 1")
        script.uart_file("usart2", str(out / "n0.log"))
        script.raw("logLevel 3")
        script.quantum(GEN.QUANTUM_S)
        script.serial_execution()
        script.run_for(seconds)
        script.quit()
        return script
    raise SystemExit(f"unknown variant {variant}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", default=",".join(VARIANTS))
    ap.add_argument("--seconds", default="20,40")
    ap.add_argument("--work", type=Path, default=Path("/tmp/sp-bis"))
    ap.add_argument("--no-build", action="store_true")
    args = ap.parse_args()
    if args.no_build and (args.work / "images" / "v1-a.bin").exists():
        gw = args.work / "apps/gateway/build/zephyr/zephyr.elf"
        ts = args.work / "apps/teststation/build/zephyr/zephyr.elf"
        images = args.work / "images"
    else:
        gw, ts, images = build(args.work)
    out = args.work / "run"
    out.mkdir(exist_ok=True)
    for variant in args.variants.split(","):
        for sec in [float(x) for x in args.seconds.split(",")]:
            script = variant_script(variant, gw, ts, images, out, sec)
            resc = out / f"{variant}-{sec:g}.resc"
            script.write(resc)
            tlog = out / f"{variant}-{sec:g}.time"
            rlog = out / f"{variant}-{sec:g}.out"
            t0 = time.monotonic()
            with rlog.open("w") as fh:
                subprocess.run(["/usr/bin/time", "-v", "-o", str(tlog), "renode", "--disable-xwt",
                                "--console", "--plain", str(resc)], stdout=fh,
                               stderr=subprocess.STDOUT, timeout=550)
            wall_ms = int((time.monotonic() - t0) * 1000)
            mem = 0
            for line in tlog.read_text().splitlines():
                if "Maximum resident set size" in line:
                    mem = int(line.split(":")[1])
            print(f"RESULT variant={variant} seconds={sec:g} wall_ms={wall_ms} peak_kib={mem}",
                  flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())