#!/usr/bin/env python3
"""P3: judge the flown logs with motor.evaluate: p3judge.py DIR... (OUT/<tag>-s<seed>.log, .plan)."""
import glob
import hashlib
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../plans/steadycut"))
import motor  # noqa: E402


def main():
    rows = {}
    for d in sys.argv[1:]:
        for path in glob.glob(os.path.join(d, "*.log")):
            name = os.path.basename(path)[:-4]
            if path.endswith(".renode.log") or name.startswith("build_"):
                continue
            tag, seed = name.rsplit("-s", 1)
            res = motor.evaluate(open(path).read().splitlines(),
                                 open(path[:-4] + ".plan").read().splitlines(), 2)
            rows.setdefault(tag, []).append((int(seed), res, hashlib.md5(open(path, "rb").read()).hexdigest()[:12]))
    for tag, got in sorted(rows.items()):
        got.sort()
        good = sum(all(v[0] for v in r.values()) for _, r, _ in got)
        print(f"{tag}: {good}/{len(got)} pass, seeds {got[0][0]}..{got[-1][0]}")
        for check in got[0][1]:
            vals = [r[check][1] for _, r, _ in got]
            limit = got[0][1][check][2]
            bad = [s for s, r, _ in got if not r[check][0]]
            worst = max(vals)
            margin = f" margin {100 * (limit - worst) / limit:.0f} %" if limit else ""
            print(f"   {check:18s} worst={worst} limit={limit}{margin}" + (f" FAILS seeds {bad}" if bad else ""))
    if "ref" in rows and "refb" in rows:
        a = [m for s, _, m in rows["ref"] if s == 11]
        print("pair seed 11:", a[0], rows["refb"][0][2])


if __name__ == "__main__":
    main()
