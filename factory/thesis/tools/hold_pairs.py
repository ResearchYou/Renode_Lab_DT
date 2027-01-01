#!/usr/bin/env python3
"""Does lifting the emulator's hold to real time change what a run says? (claim 25 of the notes)

    python -B factory/thesis/tools/hold_pairs.py pack ~/lab-runs/hold      # ROWS per image of record, cmd.sh
    bash ~/lab-runs/hold/go.sh                                             # three images at a time
    python -B factory/thesis/tools/hold_pairs.py report ~/lab-runs/hold

Every scenario lets virtual time run ahead of the host's clock. Each image of record flies its reference twice in one
pod at one seed: as it is, and with `renode` replaced by a wrapper that turns the lift off in every script it is given.
The evidence files (as repeat_survey.py defines them), the verdict and the failed checks have to be the same.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bin"))
from repeat_survey import evidence  # noqa: E402

CMD = r"""R=/opt/renode/renode
[ -e $R.real ] || { mv $R $R.real || exit 97; }
if [ "${LAB_HOLD:-}" = 1 ]; then
cat > $R <<'W'
#!/bin/bash
for a in "$@"; do for f in $(grep -oE '[^ @"]+\.resc' <<< "$a"); do
  [ -f "$f" ] || continue
  n=$(grep -ci 'SetGlobalAdvanceImmediately true' "$f")
  sed -i 's/SetGlobalAdvanceImmediately true/SetGlobalAdvanceImmediately false/I' "$f"
  echo "$n" >> /tmp/held
done; done
exec /opt/renode/renode.real "$@"
W
else printf '#!/bin/bash\nexec /opt/renode/renode.real "$@"\n' > $R; fi
chmod 755 $R; rm -f /tmp/held
/workspace/scripts/entrypoint.sh; rc=$?
echo "HELD $(cat /tmp/held 2>/dev/null | tr '\n' ' ')"
exit $rc
"""
GO = """#!/bin/bash
# {count} images of record, the reference with and without the hold to real time (factory/thesis/tools/hold_pairs.py). PAR images at a time.
export PATH=$HOME/lab-sessions/venv/bin:$HOME/Renode_Lab_DT-factory/factory/bin:$PATH
export H={out}
echo "$(date '+%Y-%m-%d %H:%M') start l2-rest {count} images" >> "$H/orch.log"
one() {{
  IFS='|' read -r name image pack <<< "$1"
  [ -e "$H/$name/runs/table.tsv" ] && return 0
  lab batch --image "$image" --rows "$H/$name/ROWS.tsv" --pack "$pack" --id "hold-$name" --out "$H/$name/runs" --cpu 1 --mem "${{MEM:-2200Mi}}" \\
    --row-timeout 1500 --timeout 7200 --full-output --cmd "$(cat "$H/cmd.sh")" > "$H/$name/client.log" 2>&1 </dev/null
  echo "$(date '+%Y-%m-%d %H:%M') image $name rc=$?" >> "$H/orch.log"
}}
export -f one
xargs -d '\\n' -P "${{PAR:-3}}" -I ROW bash -c 'one "$1"' _ ROW < "$H/LIST"
echo "$(date '+%Y-%m-%d %H:%M') end l2-rest rc=0" >> "$H/orch.log"
echo "$(date '+%Y-%m-%d %H:%M') done" >> "$H/orch.log"
"""


def pair(lines: list[str]) -> list[str]:
    """The first row of the reference that names its draw, and the same row held to real time."""
    rows = [line.rstrip("\n").split("\t") for line in lines if line.startswith("reference")]
    label, tree, *rest = next((row for row in rows if re.search(r"SEED|PHASE", "".join(row[2:]))), rows[0])
    env, draw = rest[0] if rest else "", label.partition("@")[2] or "1"
    return [f"lifted@{draw}\t{tree}\t{env}".rstrip(), f"held@{draw}\t{tree}\t{env} LAB_HOLD=1".replace("\t ", "\t")]


def pack(out: Path, source: Path) -> int:
    import yaml
    listed = []
    for scenario in yaml.safe_load(source.read_text())["scenarios"].values():
        for level in scenario["levels"].values():
            folder = Path(str(level["pack"])).expanduser()
            lines = [line for rows in level.get("rows", ["ROWS.tsv"])
                     for path in [Path(rows).expanduser()] for line in (folder / path).read_text().splitlines()]
            name = level["image"].rpartition("/")[2].replace(":", "-")
            (out / name).mkdir(parents=True, exist_ok=True)
            (out / name / "ROWS.tsv").write_text("\n".join(pair(lines)) + "\n")
            listed.append(f"{name}|{level['image']}|{folder}")
    (out / "LIST").write_text("\n".join(listed) + "\n")
    (out / "cmd.sh").write_text(CMD)
    (out / "go.sh").write_text(GO.format(count=len(listed), out=out))
    print(f"{len(listed)} images")
    return 0


def read(row: Path) -> dict:
    results = json.loads((row / "results.json").read_text())
    held = re.findall(r"^HELD (.*)$", (row / "log.txt").read_text(errors="replace"), re.M)
    return {"verdict": results.get("verdict"), "checks": {c["id"]: c.get("passed", c.get("status")) for c in results.get("checks", [])},
            "wall": (results.get("run") or {}).get("renode_wall_seconds") if isinstance(results.get("run"), dict) else None,
            "lifts": sum(int(n) for n in held[-1].split()) if held else 0, "files": evidence(row)}


def compare(folder: Path) -> dict:
    rows = {path.name.split("@")[0]: path for path in (folder / "runs/output/batch").iterdir()}
    lifted, held = read(rows["lifted"]), read(rows["held"])
    common = lifted["files"].keys() & held["files"].keys()
    return {"lifts": held["lifts"], "files": len(common), "one-sided": sorted(lifted["files"].keys() ^ held["files"].keys()),
            "differ": sorted(name for name in common if lifted["files"][name] != held["files"][name]),
            "same_verdict": (lifted["verdict"], lifted["checks"]) == (held["verdict"], held["checks"]),
            "verdicts": (lifted["verdict"], held["verdict"]), "wall": (lifted["wall"], held["wall"])}


def report(out: Path) -> int:
    print("| Image | Lifts undone | Files compared | Files that differ | Verdict | Wall, lifted and held |\n|---|---:|---:|---|---|---|")
    for line in (out / "LIST").read_text().splitlines():
        name = line.split("|")[0]
        try:
            found = compare(out / name)
        except (OSError, KeyError, ValueError) as error:
            print(f"| {name} | not flown ({type(error).__name__}) | | | | |")
            continue
        walls = " / ".join("?" if w is None else f"{w:.0f} s" for w in found["wall"])
        print(f"| {name} | {found['lifts'] or 'NONE, no pair'} | {found['files']} | {', '.join(found['differ'] + found['one-sided'])} | "
              f"{'same' if found['same_verdict'] else 'DIFFERS'}: {found['verdicts'][1]} | {walls} |")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("what", choices=("pack", "report"))
    parser.add_argument("out", type=Path)
    parser.add_argument("--file", type=Path, default=ROOT / "results/pack-commands.yaml")
    args = parser.parse_args(argv)
    return pack(args.out, args.file) if args.what == "pack" else report(args.out)


if __name__ == "__main__":
    raise SystemExit(main())
