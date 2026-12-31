#!/usr/bin/env python3
"""kubectl get pod -o json | parked-record.py RUN_ID: the metrics.json of a pod that park-flight ends.

`lab batch` writes this record when a batch completes; a parked pod never gets there, and without the
image's digest the registry cannot count the rows it had finished."""
import json
import sys
from datetime import datetime

pod = json.load(sys.stdin)
main = next(c for c in pod["spec"]["containers"] if c["name"] == "run")
status = next(c for c in pod["status"]["containerStatuses"] if c["name"] == "run")
if "sha256:" not in status["imageID"]:
    sys.exit("parked-record: the pod names no digest")
created = datetime.fromisoformat(pod["metadata"]["creationTimestamp"].replace("Z", "+00:00")).timestamp()
json.dump({"command": "run", "status": "parked", "image": main["image"], "image_id": status["imageID"],
           "cmd": "python3 /lab-pack/.lab-batch/runner.py --pack /lab-pack",  # the pod names only its shim
           "job_created": created, "run_id": sys.argv[1], "node": pod["spec"].get("nodeName"),
           "written_by": "park-flight"}, sys.stdout, indent=1)
print()
