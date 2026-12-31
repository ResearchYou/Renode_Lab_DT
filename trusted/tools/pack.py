#!/usr/bin/env python3
"""The `lab batch` pack of the whole mutant matrix of one TideMark level.

    python3 trusted/tools/pack.py LEVEL OUT
    lab batch --image renode-lab/tidemark:<tag>-l<LEVEL> --rows OUT/ROWS.tsv --pack OUT --out RUNS ...

The rows: the reference at seeds 1, 2 and seed 1 again (the pair); the level's starter at
seeds 1 and 2, graded as a participant is (label starter, and EXPECTED's starter_l<LEVEL>),
and with TM_RUN_ANYWAY=1 (starter_l<LEVEL>_anyway); a silent driver (the level 1 starter,
whose tm24_run only sleeps) and a polling driver (the reference, every wait a loop on
tm24_uptime_ms) at seeds 1 and 2; the accepted alternatives at seeds 1 and 2; every mutant at
seeds 1 and 2 with TM_RUN_ANYWAY=1, so that a red host suite still reaches the run checks.  A
mutant's or alternative's tree is the level's starter tree with the src/tm24.c that
trusted/mutations/l<LEVEL>/<name>.patch makes of the reference's.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import apply_patch  # noqa: E402

PATCHES = ROOT / "trusted" / "mutations"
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
SEEDS = (1, 2)
MARGIN_SEEDS = (3, 977, 4242)  # the reference alone, for docs/margins.json
ANYWAY = " TM_RUN_ANYWAY=1"


def rows(level: int) -> list[tuple[str, str, str]]:
    starter = f"starter_l{level}"
    out = [(f"reference@s{s}", "reference", f"TM_SEED={s}") for s in SEEDS]
    out.append(("reference@s1-again", "reference", "TM_SEED=1"))
    out += [(f"starter@s{s}", "starter", f"TM_SEED={s}") for s in SEEDS]
    out += [(f"silent@s{s}", "silent", f"TM_SEED={s}" + ANYWAY) for s in SEEDS]
    out += [(f"polling@s{s}", "polling", f"TM_SEED={s}") for s in SEEDS]
    out += [(f"{starter}@s{s}", starter, f"TM_SEED={s}") for s in SEEDS]
    out += [(f"{starter}_anyway@s{s}", starter, f"TM_SEED={s}" + ANYWAY) for s in SEEDS]
    for name in patched(level):
        switch = "" if name.startswith("accepted_") else ANYWAY
        out += [(f"{name}@s{s}", name, f"TM_SEED={s}{switch}") for s in SEEDS]
    return out + [(f"reference@s{s}", "reference", f"TM_SEED={s}") for s in MARGIN_SEEDS]


def patched(level: int) -> list[str]:
    """The mutants and accepted alternatives of a level: its patches but the starter's."""
    return sorted(p.stem for p in (PATCHES / f"l{level}").glob("*.patch")
                  if p.stem != f"starter_l{level}")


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
    for name in [f"starter_l{level}", *patched(level)]:
        build = out / "build"
        shutil.copytree(reference, build)
        patch = PATCHES / f"l{level}" / f"{name}.patch"
        with contextlib.redirect_stdout(io.StringIO()):
            apply_patch.apply(patch.read_text(encoding="utf-8"), build)
        shutil.copytree(STARTER[level], out / name)
        shutil.copyfile(build / "src" / "tm24.c", out / name / "src" / "tm24.c")
        shutil.rmtree(build)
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
