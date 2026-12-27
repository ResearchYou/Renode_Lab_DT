import glob, re, sys
from pathlib import Path
base = "/opt/zephyrproject/zephyr/dts/bindings"
hits = []
for p in glob.glob(base + "/**/*.yaml", recursive=True):
    try:
        t = open(p).read()
    except Exception:
        continue
    if "ethernet-phy-fixed-link" in t or "ethernet_phy_fixed_link" in t:
        hits.append((p, t))
for p, t in hits:
    print("=== BINDING", p)
    print(t)
props = []
if hits:
    t = hits[0][1]
    # crude yaml property block parser
    lines = t.splitlines()
    inprops = False
    cur = None
    for i, line in enumerate(lines):
        if re.match(r"^properties:\s*$", line):
            inprops = True
            continue
        if inprops:
            m = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
            if m:
                cur = {"name": m.group(1), "vals": [], "type": None, "default": None}
                props.append(cur)
                continue
            if cur is not None:
                m = re.match(r"^\s+type:\s*(\S+)", line)
                if m:
                    cur["type"] = m.group(1)
                m = re.match(r"^\s+default:\s*(.+)$", line)
                if m:
                    cur["default"] = m.group(1).strip()
                m = re.match(r"^\s+-\s*(.+)$", line)
                if m:
                    cur["vals"].append(m.group(1).strip())
# choose a speed and duplex value
def pick(keys, prefer):
    for pr in props:
        if any(k in pr["name"].lower() for k in keys):
            vals = [v.strip('"\'') for v in pr["vals"]]
            if not vals and pr["default"]:
                vals = [pr["default"].strip('"\'')]
            for v in vals:
                if prefer in v.lower():
                    return pr["name"], v, (pr["type"] or "")
            if vals:
                return pr["name"], vals[0], (pr["type"] or "")
    return None
sel = []
for keys, pref, dflt in ((["speed"], "100", "100Mbps"), (["duplex"], "full", "full")):
    r = pick(keys, pref)
    if r:
        sel.append(r)
    else:
        # try likely generic property
        sel.append((keys[0] + "-link-speed" if keys[0]=="speed" else "duplex", dflt, "string"))
print("FIXED_SEL", sel)
macs = {"server": "02 00 00 00 00 02", "client": "02 00 00 00 00 01", "noise": "02 00 00 00 00 03"}
out = Path("/workspace/ovl"); out.mkdir(parents=True, exist_ok=True)
for role, mac in macs.items():
    text = f'''&mac {{
    local-mac-address = [ {mac} ];
}};
&eth_phy {{
    compatible = "ethernet-phy-fixed-link";
'''
    for name, val, typ in sel:
        if typ == "int" or re.match(r"^-?[0-9]+$", val):
            text += f"    {name} = <{val}>;\n"
        else:
            text += f'    {name} = "{val}";\n'
    text += "};\n"
    (out / f"role-{role}.overlay").write_text(text)
    print("--- overlay", role)
    print(text)
