#!/usr/bin/env python3
"""Print the Q3/Q5 table from a bench log: python3 table.py <output>/bench_tables_a.log"""
import sys

rows = {}
for line in open(sys.argv[1]):
    if " CASE " in line:
        r = dict(kv.split("=") for kv in line.split()[2:])
        rows[int(r["id"])] = r


def cell(i):
    r = rows[100 + i]
    ok = (r["faulted"], r["reason"], r["named"]) == ("1", "13", "1") and r["mmfar"] == r["target"]
    ok = ok and r["done"] == "00000000"
    value = r["after"].replace("5a5a5a5a", "5A").replace("77777777", "77")
    return ("caught " if ok else "MISSED ") + value


print("| N | past end | 1, none | 1, thread | 1, ISR | 1000, none | 1000, thread | 1000, ISR |")
print("|---|---|---|---|---|---|---|---|")
for pi, n in enumerate((32, 256, 1024)):
    for di, d in enumerate((0, 32, 64, 256, 1024)):
        cells = [cell(pi * 30 + a * 15 + p * 5 + di) for a in (0, 1) for p in (0, 1, 2)]
        print(f"| {n} | {d} | " + " | ".join(cells) + " |")
