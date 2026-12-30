#!/usr/bin/env python3
"""quota-room.py NEED_MIB NEED_CPU [WORKER_PREFIX ...]: exit 0 when the lab-factory namespace has room for a batch of the
orchestrator and still for two pods (2 CPU, 3 GiB) of every worker named, counting what the worker already holds."""
import json, subprocess, sys
need_m, need_c, workers = int(sys.argv[1]), float(sys.argv[2]), sys.argv[3:]
def mib(t): return int(t[:-2]) * (1024 if t.endswith("Gi") else 1) if t[-2:] in ("Gi", "Mi") else int(t) / 2**20
def cpu(t): return float(t[:-1]) / 1000 if t.endswith("m") else float(t)
out = subprocess.run(["ssh", "-o", "ConnectTimeout=15", "cloud_s1", "kubectl -n lab-factory get pods,resourcequota -o json"],
                     capture_output=True, text=True, timeout=60)
if out.returncode: sys.exit(2)
items = json.loads(out.stdout)["items"]
quota = next(i for i in items if i["kind"] == "ResourceQuota")["status"]
free_m = mib(quota["hard"]["requests.memory"]) - mib(quota["used"]["requests.memory"])
free_c = cpu(quota["hard"]["requests.cpu"]) - cpu(quota["used"]["requests.cpu"])
for w in workers:
    held_m = held_c = 0
    for pod in items:
        if pod["kind"] == "Pod" and pod["metadata"]["name"].startswith("lab-run-" + w) and pod["status"]["phase"] in ("Pending", "Running"):
            r = pod["spec"]["containers"][0]["resources"]["requests"]; held_m += mib(r["memory"]); held_c += cpu(r["cpu"])
    free_m -= max(0, 6144 - held_m); free_c -= max(0, 4 - held_c)
sys.exit(0 if free_m >= need_m and free_c >= need_c else 1)
