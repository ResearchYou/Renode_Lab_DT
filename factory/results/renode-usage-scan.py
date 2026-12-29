#!/usr/bin/env python3
"""Scan every registered scenario tree at HEAD for how it uses Renode. Reads tracked files only."""
import json, os, re, subprocess, sys, collections, yaml
HUB = os.path.expanduser("~/Renode_Lab_DT-factory")
src = yaml.safe_load(open(f"{HUB}/factory/results/registry-sources.yaml"))
scn = src.get("scenarios", src)
def git(wt, *a):
    return subprocess.run(["git", "-C", wt, *a], capture_output=True, text=True, errors="replace").stdout
def tree(rec):
    w = rec["worktree"]
    for p in (os.path.expanduser(w), os.path.expanduser(f"~/lab-wt/{w}"), os.path.expanduser(f"~/lab-audit/{w}")):
        if os.path.isdir(os.path.join(p, ".git")) or os.path.isfile(os.path.join(p, ".git")):
            return p
SKIP = ("report-app/", "ide/panel/", "node_modules/", "docs/", ".github/")
out = {}
for name, e in scn.items():
    rec = e.get("record") or e.get("candidate")
    wt = tree(rec)
    if not wt:
        out[name] = {"error": "no tree"}; continue
    files = [f for f in git(wt, "ls-files").splitlines() if not f.startswith(SKIP)]
    d = {"title": e.get("title", name), "tree": wt, "head": git(wt, "rev-parse", "--short", "HEAD").strip(),
         "branch": git(wt, "branch", "--show-current").strip(), "levels": sorted(rec.get("images", {})),
         "resc": [f for f in files if f.endswith(".resc")], "repl": [f for f in files if f.endswith(".repl")],
         "cs": [f for f in files if f.endswith(".cs")], "robot": [f for f in files if f.endswith(".robot")]}
    text = {}
    for f in files:
        if f.endswith((".resc", ".repl", ".cs", ".py", ".sh", ".robot", ".yaml", ".yml", ".conf", ".overlay", ".txt", ".cmake", "Dockerfile", ".dts", ".dtsi", ".c", ".h")):
            try:
                text[f] = open(os.path.join(wt, f), errors="replace").read()
            except OSError:
                pass
    cfg = "\n".join(t for f, t in text.items() if f.endswith((".resc", ".repl", ".py", ".sh", ".robot")))
    d["platforms"] = sorted(set(re.findall(r"@?platforms/(?:cpus|boards)/[\w./+-]+\.repl", cfg)))
    d["emulation_create"] = collections.Counter(re.findall(r"emulation\s+Create(\w+)", cfg))
    d["repl_types"] = collections.Counter(re.findall(r"^\s*[\w.]+\s*:\s*([A-Z]\w*(?:\.[A-Z]\w*)+)\s*(?:@|$)", cfg, flags=re.M))
    cmds = ["mach create", "LoadPlatformDescriptionFromString", "LoadPlatformDescription", "LoadELF", "LoadBinary", "showAnalyzer",
            "CreateFileBackend", "AddHook", "AddWatchpointHook", "SetHookAtBlockBegin", "PerformanceInMips", "SetGlobalQuantum", "SetQuantum",
            "SetAdvanceImmediately", "SetGlobalAdvanceImmediately", "SetGlobalSerialExecution", "RunFor", "StartGdbServer", "logFile",
            "logLevel", "LogPeripheralAccess", "LogFunctionNames", "ExecutedInstructions", "connector Connect", "SetRange", "SetPacketHookFromScript",
            "python ", "include @", "i @", "macro ", "runMacro", "WriteDoubleWord", "ReadDoubleWord", "WriteByte", "Tag ", "SilenceRange",
            "EnableProfiler", "CreateExecutionTracer", "pause", "Save ", "Load ", "watch ", "OnGPIO", "Press", "Release", "Toggle",
            "WriteChar", "WriteLine", "FeedSample", "Temperature", "PC ", "IsHalted", "Reset", "DisconnectAll", "SetPosition", "SetLossRange"]
    d["commands"] = {c: len(re.findall(re.escape(c), cfg)) for c in cmds if re.search(re.escape(c), cfg)}
    cs = {}
    for f in d["cs"]:
        t = text.get(f, "")
        ifaces = sorted(set(re.findall(r"\b(I[A-Z]\w+)\b", " ".join(re.findall(r"class\s+\w+\s*:\s*([^{]+)\{", t)))))
        cs[f] = {"lines": t.count("\n"), "classes": re.findall(r"class\s+(\w+)", t), "interfaces": ifaces,
                 "namespace": (re.findall(r"namespace\s+([\w.]+)", t) or [""])[0]}
    d["cs_detail"] = cs
    d["python_peripheral"] = bool(re.search(r"Python\.PythonPeripheral|PythonPeripheral", cfg))
    allc = "\n".join(text.values())
    d["boards"] = collections.Counter(re.findall(r"(?:-b|--board|BOARD[= ]+)\s*([a-z0-9_]+(?:/[a-z0-9_]+)*)", allc))
    d["zephyr_versions"] = sorted(set(re.findall(r"[Zz]ephyr[ -]v?(\d+\.\d+\.\d+)", allc)))
    d["renode_versions"] = sorted(set(re.findall(r"[Rr]enode[ _-]v?(\d+\.\d+\.\d+)", allc)))
    d["machines_hint"] = sorted(set(re.findall(r"mach create\s+\"?([\w$-{}]+)", cfg)))[:40]
    d["dts_compat"] = collections.Counter(re.findall(r'compatible\s*=\s*"([^"]+)"', "\n".join(t for f, t in text.items() if f.endswith((".overlay", ".dts", ".dtsi")))))
    d["kconfig"] = sorted(set(re.findall(r"^(CONFIG_(?:SERIAL|UART\w*|SPI|I2C|GPIO|ADC|PWM|CAN|BT\w{0,12}|FLASH|NVS|WATCHDOG|COUNTER|RTC|IEEE802154|NET\w{0,10}|USB\w{0,12}|ENTROPY\w*|PM\w{0,8}|USERSPACE|MPU\w*|THREAD_\w+|TIMESLIC\w+|DAC|SENSOR|I2S|MODBUS\w*|LORA\w*|CRYPTO\w*|MBEDTLS))=y", "\n".join(t for f, t in text.items() if f.endswith(".conf")), flags=re.M)))
    d["file_counts"] = {k: len(d[k]) for k in ("resc", "repl", "cs", "robot")}
    out[name] = d
json.dump(out, open(os.path.expanduser("~/lab-scratch/orch/renode-metrics/scan.json"), "w"), indent=1, default=dict)
for n, d in out.items():
    if "error" in d: print(n, d); continue
    print(f"{n:11s} {d['head']} L{d['levels']} resc {len(d['resc'])} repl {len(d['repl'])} cs {len(d['cs'])} ({sum(c['lines'] for c in d['cs_detail'].values())} lines) robot {len(d['robot'])} platforms {[p.split('/')[-1] for p in d['platforms']]} emu {dict(d['emulation_create'])} py-periph {d['python_peripheral']}")
