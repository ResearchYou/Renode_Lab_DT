#!/usr/bin/env python3
"""Compare the one constants table in README.md with plant.c and part_b/MpptPlant.cs."""
import os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
NAMES = ["NSTR", "NCELL", "VT_CELL", "IPH_SUN", "V_OC_SUN", "V_BYPASS", "C_IN",
         "L_BUCK", "R_L", "R_BAT", "V_LIMIT", "I_LIMIT", "SLOW_RISE", "DT"]

def from_c(path):
    s = open(path).read()
    out = {}
    for name in NAMES:
        m = re.search(r"#define\s+" + name + r"\s+([^\n/]+)", s)
        if m:
            out[name] = m.group(1).strip()
            continue
        m = re.search(r"\b" + name + r"\s*=\s*([-0-9.eE+* ]+?)[,;]", s)
        if not m:
            raise SystemExit(f"{name} not found in {path}")
        out[name] = m.group(1).strip()
    return out

def from_cs(path):
    s = open(path).read()
    # names in C# are NSTR, NCELL, VT_CELL, IPH_SUN, V_OC_SUN, V_BYPASS, C_IN...
    out = {}
    for name in NAMES:
        m = re.search(r"\b" + name + r"\s*=\s*([^,;]+)", s)
        if not m:
            raise SystemExit(f"{name} not found in {path}")
        out[name] = m.group(1).strip()
    return out

def from_readme(path):
    s = open(path).read()
    out = {}
    in_tab = False
    for line in s.splitlines():
        if line.strip().startswith("| name |"):
            in_tab = True; continue
        if in_tab:
            if not line.strip().startswith("|"):
                break
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) >= 2 and cells[0] in NAMES:
                out[cells[0]] = cells[1]
    return out

def norm(expr):
    e = expr.replace(" ", "")
    e = e.replace("e-6", "*1e-6").replace("e-3", "*1e-3")
    # expand products of numeric literals only
    try:
        return float(eval(e, {"__builtins__": {}}))
    except Exception:
        return e

c = from_c(os.path.join(HERE, "plant.c"))
cs = from_cs(os.path.join(HERE, "part_b", "MpptPlant.cs"))
rd = from_readme(os.path.join(HERE, "README.md"))
ok = True
for name in NAMES:
    vals = [norm(c[name]), norm(cs[name]), norm(rd.get(name, "MISSING"))]
    same = all(isinstance(v, float) for v in vals) and abs(vals[0] - vals[1]) < 1e-12 and abs(vals[0] - vals[2]) < 1e-12
    if not same:
        ok = False
        print("MISMATCH", name, vals)
print("constants:", "OK" if ok else "FAIL", len(NAMES), "values")
sys.exit(0 if ok else 1)
