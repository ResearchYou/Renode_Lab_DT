#!/usr/bin/env python3
"""The `lab batch` pack of the first rows of one TideMark level.

    python3 trusted/tools/pack.py LEVEL OUT
    lab batch --image renode-lab/tidemark:<tag>-l<LEVEL> --rows OUT/ROWS.tsv --pack OUT --out RUNS ...

reference at seeds 1, 2, 3, 977, 4242 and seed 1 again (the pair); the level's starter at
seeds 1, 2, 3, graded as a participant is, and at seeds 1 and 2 with TM_RUN_ANYWAY=1 (the
EXPECTED row starter_l<LEVEL>); a silent driver (the level 1 starter, whose tm24_run only
sleeps) at seed 1; a polling driver (the reference, every wait a loop on tm24_uptime_ms) at
seeds 1 and 2, which the processor budgets of grade.py are set from.  The silent driver and
starter_l<LEVEL> have TM_RUN_ANYWAY=1, so a red host suite still reaches the run checks.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STARTER = {1: ROOT / "firmware", 2: ROOT / "levels/2/firmware"}
SILENT = ROOT / "firmware"
SPIN = """
/* The polling driver of the budget rows: it never sleeps. */
static void spin_us(uint32_t us)
{
	int64_t end_ms = tm24_uptime_ms() + (us + 999) / 1000 + 1;

	while (tm24_uptime_ms() < end_ms) {
	}
}

static void spin_until_ms(int64_t abs_ms)
{
	while (tm24_uptime_ms() < abs_ms) {
	}
}
"""
REFERENCE_SEEDS = (1, 2, 3, 977, 4242)


def rows(level: int) -> list[tuple[str, str, str]]:
    out = [(f"reference@s{s}", "reference", f"TM_SEED={s}") for s in REFERENCE_SEEDS]
    out.append(("reference@s1-again", "reference", "TM_SEED=1"))
    out += [(f"starter@s{s}", "starter", f"TM_SEED={s}") for s in (1, 2, 3)]
    out.append(("silent@s1", "silent", "TM_SEED=1 TM_RUN_ANYWAY=1"))
    out += [(f"polling@s{s}", "polling", f"TM_SEED={s}") for s in (1, 2)]
    out += [(f"starter_l{level}@s{s}", "starter", f"TM_SEED={s} TM_RUN_ANYWAY=1") for s in (1, 2)]
    return out


def poll(source: str) -> str:
    """The reference's src/tm24.c with every sleep replaced by a loop on the uptime."""
    include = '#include "tm24_regs.h"\n'
    assert source.count(include) == 1
    head, body = source.split(include)
    body = body.replace("tm24_sleep_us(", "spin_us(").replace("tm24_sleep_until_ms(", "spin_until_ms(")
    # After a bad PROM the reference returns and the board idles; a driver that never sleeps
    # stays in a loop, which is what run B's processor budget has to hold.
    park = 'tm24_print("FAULT PROM\\n");\n\t\treturn;'
    assert body.count(park) == 1
    body = body.replace(park, 'tm24_print("FAULT PROM\\n");\n\t\tfor (;;) {\n\t\t\tspin_us(1000);\n\t\t}')
    return head + include + SPIN + body


def write_pack(level: int, out: Path) -> int:
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty")
    out.mkdir(parents=True, exist_ok=True)
    reference = ROOT / "reference" / f"firmware-l{level}"
    shutil.copytree(reference, out / "reference")
    shutil.copytree(STARTER[level], out / "starter")
    shutil.copytree(SILENT, out / "silent")
    shutil.copytree(reference, out / "polling")
    driver = out / "polling" / "src" / "tm24.c"
    driver.write_text(poll(driver.read_text(encoding="utf-8")), encoding="utf-8")
    table = rows(level)
    lines = ["# label\ttree\tenvironment", *("\t".join(row) for row in table)]
    (out / "ROWS.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(table)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("level", type=int, choices=(1, 2))
    parser.add_argument("out", type=Path)
    args = parser.parse_args(argv)
    print(f"{write_pack(args.level, args.out)} rows in {args.out / 'ROWS.tsv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
