#!/usr/bin/env python3
"""Compare collected GridSync spike run output with replay and print the table."""
import argparse
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import plan as P
import replay


def load_truth(path):
    rows = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rows.append(tuple(int(x) for x in line.split(",")))
    return rows


def find_files(root, name):
    # collected output may keep the /workspace/output subtree or flatten it
    hits = glob.glob(os.path.join(root, "**", name), recursive=True)
    return sorted(hits)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", action="append", required=True)
    ap.add_argument("--no-replay", action="store_true")
    a = ap.parse_args()
    cols = ["t_ns", "true_ns", "err_ns", "rate_uppb", "osc_uppb", "adj_ppb", "steps"]
    print("seed node worst_locked_ns worst_hold_ns replay_max_diff_ns wall_s memory_bytes")
    for root in a.root:
        # seed from directory name s<seed>
        seed = None
        for part in root.replace("\\", "/").split("/"):
            if part.startswith("s") and part[1:].isdigit():
                seed = int(part[1:])
        if seed is None:
            m = glob.glob(os.path.join(root, "**", "msg-0.log"), recursive=True)
            if m:
                head = open(m[0]).readline()
                for tok in head.split():
                    if tok.startswith("seed="):
                        seed = int(tok.split("=")[1])
        wall_path = find_files(root, "wall_seconds.txt")
        wall = open(wall_path[0]).read().strip() if wall_path else "?"
        mem = "?"
        for jp in find_files(root, "metrics.json") + [os.path.join(root, "metrics.json")]:
            if os.path.exists(jp):
                mem = json.load(open(jp)).get("memory_peak_bytes", "?")
                break
        for node in range(3):
            tf = find_files(root, "truth-%d.csv" % node)
            if not tf:
                print(f"{seed} {node} MISSING")
                continue
            tf = tf[0]
            rows = load_truth(tf)
            p = P.Plan(seed, node)
            locked = max((abs(r[2]) for r in rows if 15_000_000_000 <= r[0] < p.lost_ns), default=-1)
            hold = max((abs(r[2]) for r in rows if p.lost_ns <= r[0] < p.back_ns), default=-1)
            if a.no_replay:
                diff = "skipped"
            else:
                m = replay.Model(seed, node)
                m.run()
                rr = [tuple(int(x) for x in l.split(",")) for l in m.truth_lines]
                maxd = 0
                first = None
                for i in range(min(len(rows), len(rr))):
                    d = abs(rows[i][2] - rr[i][2])
                    if d > maxd:
                        maxd = d
                    if first is None and any(rows[i][j] != rr[i][j] for j in range(len(cols))):
                        first = (i, rows[i], rr[i])
                if len(rows) != len(rr):
                    first = ("len", len(rows), len(rr))
                diff = maxd
                if first is not None:
                    print("# first differing sample seed=%d node=%d idx=%s csharp=%s replay=%s" % (
                        seed, node, first[0], first[1], first[2]))
            print(f"{seed} {node} {locked} {hold} {diff} {wall} {mem}")


if __name__ == "__main__":
    main()
