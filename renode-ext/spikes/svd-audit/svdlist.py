#!/usr/bin/env python3
"""Flatten an SVD file (plain or .gz) to lines: peripheral register address size access reset mask rwbits robits"""
import gzip, re, sys
import xml.etree.ElementTree as ET

def num(t, default=None):
    if t is None: return default
    t = t.strip().lower().replace("#", "0b")
    return int(t, 0) if not re.fullmatch(r"0\d+", t) else int(t)

def text(e, tag, default=None):
    x = e.find(tag)
    return x.text if x is not None else default

def dims(e):
    n = num(text(e, "dim"))
    name = text(e, "name")
    if n is None:
        return [(name, 0)]
    inc, idx = num(text(e, "dimIncrement")), text(e, "dimIndex")
    if idx and "," in idx: names = idx.split(",")
    elif idx and re.fullmatch(r"\d+-\d+", idx):
        a, b = map(int, idx.split("-")); names = [str(i) for i in range(a, b + 1)]
    else: names = [str(i) for i in range(n)]
    return [(name.replace("[%s]", names[i]).replace("%s", names[i]), i * inc) for i in range(n)]

def walk(node, base, prefix, inherit, out, per):
    for c in node:
        if c.tag == "cluster":
            inh = props(c, inherit)
            for name, off in dims(c):
                walk(c, base + num(text(c, "addressOffset")) + off, prefix + name + ".", inh, out, per)
        elif c.tag == "register":
            inh = props(c, inherit)
            src = c
            rw = ro = 0; fields = src.find("fields")
            for f in (fields if fields is not None else []):
                lsb, w = num(text(f, "bitOffset"), num(text(f, "lsb"))), num(text(f, "bitWidth"))
                if lsb is None:
                    m = re.match(r"\[(\d+):(\d+)\]", text(f, "bitRange")); lsb, w = int(m[2]), int(m[1]) - int(m[2]) + 1
                if w is None: w = num(text(f, "msb")) - lsb + 1
                mask = ((1 << w) - 1) << lsb
                acc = text(f, "access", inh["access"])
                if acc == "read-write": rw |= mask
                elif acc == "read-only": ro |= mask
            for name, off in dims(c):
                out.append((per, prefix + name, base + num(text(c, "addressOffset")) + off, inh["size"], inh["access"],
                            inh["reset"], inh["mask"], rw, ro))

def props(e, up):
    return {"size": num(text(e, "size"), up["size"]), "access": text(e, "access", up["access"]),
            "reset": num(text(e, "resetValue"), up["reset"]), "mask": num(text(e, "resetMask"), up["mask"])}

raw = open(sys.argv[1], "rb").read()
root = ET.fromstring(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
top = props(root, {"size": 32, "access": "read-write", "reset": 0, "mask": 0xFFFFFFFF})
pers = {text(p, "name"): p for p in root.find("peripherals")}
out = []
for name, p in pers.items():
    src = p
    while src.find("registers") is None and src.get("derivedFrom"):
        src = pers[src.get("derivedFrom")]
    regs = src.find("registers")
    if regs is not None:
        walk(regs, num(text(p, "baseAddress")), "", props(src, top), out, name)
for o in out:
    print(o[0], o[1], hex(o[2]), o[3], o[4], hex(o[5]), hex(o[6] & 0xFFFFFFFF), hex(o[7]), hex(o[8]))
