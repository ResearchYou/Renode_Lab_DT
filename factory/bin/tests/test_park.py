"""A parked flight goes on with the rows it had left, in a directory of its own, and is compared as a whole."""
import json
import os
import subprocess
import sys
from pathlib import Path

BIN = Path(__file__).resolve().parents[1]
REPO = BIN.parents[1]


def test_unpark_flies_what_is_left_and_compares_every_directory(tmp_path):
    home, flight, pack = tmp_path / "home", tmp_path / "flight", tmp_path / "pack"
    home.mkdir()
    (home / "Renode_Lab_DT-factory").symlink_to(REPO)
    fake = tmp_path / "bin"
    fake.mkdir()
    # a stand-in for `lab batch`: tables only, so the comparison has rows and no results to judge
    (fake / "lab").write_text(
        "#!/bin/bash\nwhile [ $# -gt 0 ]; do case $1 in --rows) rows=$2;; --out) out=$2;; esac; shift; done\n"
        'mkdir -p "$out"; cp "$rows" "$out/ROWS.tsv"\n'
        '{ printf "label\\texit\\tverdict\\tfailed\\tseconds\\tpeak_mib\\n"\n'
        '  cut -f1 "$rows" | while read -r l; do case $l in reference*) printf "%s\\t0\\tpass\\t-\\t1\\t1\\n" "$l";;'
        ' *) printf "%s\\t1\\tfail\\theld\\t1\\t1\\n" "$l";; esac; done; } > "$out/table.tsv"\n'
    )
    (fake / "lab").chmod(0o755)
    head = "label\texit\tverdict\tfailed\tseconds\tpeak_mib\n"
    first = flight / "l1-first"
    first.mkdir(parents=True)
    (first / "table.tsv").write_text(head + "reference@s1\t0\tpass\t-\t1\t1\n")
    parked = flight / "l1-rest"
    parked.mkdir()
    (parked / "table.tsv").write_text(head + "one@s1\t1\tfail\theld\t1\t1\ntwo@s1\t-\tnot-run\t-\t0\t0\n")
    (flight / "left-l1.tsv").write_text("two@s1\ttwo\tSEED=1\n")
    (flight / "left-l2.tsv").write_text("")
    (flight / "src").mkdir()
    (flight / "src" / "EXPECTED").write_text("one: always=held sometimes=-\ntwo: always=held sometimes=-\n")
    env = dict(os.environ, HOME=str(home), LAB_BIN=str(fake))
    done = subprocess.run(
        ["bash", str(BIN / "unpark-flight"), str(flight), "x", "x01", "1 2", str(pack), "EXPECTED", "1Gi", "1", "60"],
        env=env, capture_output=True, text=True, timeout=60,
    )
    assert done.returncode == 0, done.stderr
    assert (flight / "l1-rest2" / "ROWS.tsv").read_text() == "two@s1\ttwo\tSEED=1\n"
    assert not list(flight.glob("l2-rest*"))
    log = (flight / "orch.log").read_text()
    assert "start l1-rest2 1 rows, 1 pods" in log and log.rstrip().endswith("done")
    assert "MATRIX mutants=2" in (flight / "compare-l1.txt").read_text()


def test_both_scripts_parse():
    for name in ("park-flight", "unpark-flight"):
        subprocess.run(["bash", "-n", str(BIN / name)], check=True)


def test_a_parked_pod_leaves_a_record_with_its_digest():
    pod = {
        "metadata": {"creationTimestamp": "2026-12-31T01:32:00Z"},
        "spec": {"nodeName": "w1", "containers": [{"name": "run", "image": "h:5000/renode-lab/x:x01-l1", "command": ["/bin/bash", "/lab/shim.sh"]}]},
        "status": {"containerStatuses": [{"name": "run", "imageID": "h:5000/renode-lab/x@sha256:" + "a" * 64}]},
    }

    def record(doc):
        return subprocess.run([sys.executable, str(BIN / "parked-record.py"), "x01-l1-rest-p1"], input=json.dumps(doc), capture_output=True, text=True)

    doc = json.loads(record(pod).stdout)
    assert (doc["status"], doc["image"], doc["run_id"]) == ("parked", "h:5000/renode-lab/x:x01-l1", "x01-l1-rest-p1")
    assert doc["image_id"].endswith("a" * 64) and ".lab-batch/" in doc["cmd"] and doc["job_created"] == 1798680720.0
    pod["status"]["containerStatuses"][0]["imageID"] = ""  # still pulling: no record rather than one without a digest
    assert record(pod).returncode != 0 and not record(pod).stdout
