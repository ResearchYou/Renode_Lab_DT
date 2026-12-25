#!/bin/bash
# Diagnostics for a trusted frame-capture mechanism; output in /workspace/output/capture-probe.txt
set -u
out=/workspace/output/capture-probe.txt
mkdir -p /workspace/output
{
echo "== renode files"
find /opt/renode -maxdepth 3 -type f | sort | head -100
echo "== strings search"
if command -v strings >/dev/null 2>&1; then
  find /opt/renode -type f \( -name "*.dll" -o -name "*.exe" \) | while read -r f; do
    hits=$(strings "$f" 2>/dev/null | grep -i -E "pcap|packetlogger|EnablePcap|PacketLog|SwitchPort|OnFrame|FrameSent|FrameReceived" | sort -u | head -12)
    if [ -n "$hits" ]; then echo "-- $f"; echo "$hits"; fi
  done
else
  echo "strings not installed"
  grep -rila "pcap\|PacketLogger" /opt/renode 2>/dev/null | head -20
fi
echo "== python monitor probe"
cat > /workspace/output/pyprobe.py <<'PYEOF'
def desc(label, obj):
    print("PYPROBE", label, "type", type(obj))
    try:
        print("PYPROBE", label, "dir", [x for x in dir(obj) if not x.startswith('_')][:120])
    except Exception as e:
        print("PYPROBE", label, "dir_err", repr(e))
    try:
        t = obj.GetType()
        print("PYPROBE", label, "fulltype", t.FullName)
        print("PYPROBE", label, "methods", sorted(set(m.Name for m in t.GetMethods()))[:120])
        print("PYPROBE", label, "props", sorted(set(p.Name for p in t.GetProperties()))[:120])
    except Exception as e:
        print("PYPROBE", label, "reflect_err", repr(e))

desc("monitor", monitor)
for name in ("Machine", "Emulation", "Emulator", "Monitor", "Connector"):
    try:
        desc("monitor." + name, getattr(monitor, name))
    except Exception as e:
        print("PYPROBE monitor." + name, "err", repr(e))
print("PYPROBE globals", sorted(k for k in globals().keys() if not k.startswith('__')))
try:
    monitor.Parse('mach create "x"')
    monitor.Parse('machine LoadPlatformDescription @/opt/renode/platforms/boards/stm32f7_discovery-bb.repl')
    m = monitor.Machine
    desc("machine", m)
    eth = None
    for label, fn in (
        ("index", lambda: m["ethernet"]),
        ("peripherals_index", lambda: m.Peripherals["ethernet"]),
        ("get_by_name", lambda: m.GetPeripheralByName("ethernet")),
        ("peripherals", lambda: m.Peripherals),
    ):
        try:
            v = fn()
            desc("machine." + label, v)
            if label in ("index", "peripherals_index", "get_by_name"):
                eth = v
        except Exception as e:
            print("PYPROBE", label, "err", repr(e))
    if eth is not None:
        desc("ethernet", eth)
    try:
        monitor.Parse('emulation CreateSwitch "sw"')
        print("PYPROBE switchcreated")
    except Exception as e:
        print("PYPROBE switch err", repr(e))
except Exception as e:
    print("PYPROBE machine err", repr(e))
try:
    monitor.Parse('quit')
except Exception:
    pass
PYEOF
cat > /workspace/output/pyprobe.resc <<'RESC'
python "import sys; sys.path.insert(0, '/workspace/output'); import pyprobe"
RESC
timeout 40 renode --disable-xwt --console --plain -e "include @/workspace/output/pyprobe.resc" > /workspace/output/pyprobe.log 2>&1
cat /workspace/output/pyprobe.log
} | tee "$out"
