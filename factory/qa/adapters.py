"""How to run each scenario's validator, on this machine, over the logs of a finished run.

A validator is a Python program over text logs, so a stored run can be judged again without
Renode. One `Adapter` says which files are evidence, how to call the validator from an exported
scenario tree, and how to name the kind of event a log line records.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

KIT = Path(__file__).resolve().parents[1] / "kit"
PASS, FAIL, UNJUDGED = "PASS", "FAIL", "NOT JUDGED"
CRASH = "validator-crash"

_ID_FIRST = re.compile(r"^([a-z0-9][a-z0-9_-]*): (PASS|FAIL|NOT JUDGED)\b ?(.*)$")
_VERDICT_FIRST = re.compile(r"^(PASS|FAIL) +([a-z0-9][a-z0-9_-]*)(?: +(.*))?$")
_TIME = re.compile(r"\bt(?:_us)?=(\d+)")
_KV = re.compile(r"\b([A-Za-z_]\w*)=(\S+)")
_NUMBER = re.compile(r"^-?(0x[0-9a-fA-F]+|\d+(\.\d+)?)$")
_LITERAL = re.compile(r"\b(0x[0-9a-fA-F]+|(?=[0-9a-fA-F]*\d)[0-9a-fA-F]{2,}|\d+)\b")


@dataclass(frozen=True)
class Adapter:
    """`command` is an argument list; {tree}, {logs} and {out} are filled in per run."""

    name: str
    command: tuple[str, ...]
    files: tuple[str, ...]
    #: files the validator needs besides the evidence; a run that did not keep them is skipped
    needs: tuple[str, ...] = ()
    #: files the participant's own firmware writes (console); evidence must not come from them
    participant_files: tuple[str, ...] = ()
    #: (pattern, label) tried in order; the label is a `re.Match.expand` template. The same
    #: label in several files is one physical event (a bus frame every node heard).
    kinds: tuple[tuple[str, str], ...] = ()
    #: pattern over kind labels: events the participant's firmware causes
    caused: str = r"(?!)"
    #: run directory -> directory that holds `files`
    log_dirs: tuple[str, ...] = ("output/output/logs", "output/output", "output/run", "output/out")
    #: checks that need more than the logs (host suite result, a constant drawn at image build)
    not_replayable: tuple[str, ...] = ()
    options: dict[str, str] = field(default_factory=dict)


ADAPTERS: dict[str, Adapter] = {
    "aqualine": Adapter(
        "aqualine",
        ("{tree}/trusted/tools/plc_report.py", "{logs}"),
        tuple(f"n{i}.log" for i in range(6)),
        participant_files=("n0.log",),
        kinds=(
            # writes: unit, function, register; the master's request and the slave's echo
            (r"SENT .*hex=(\w\w)(06|10)(\w{4})", r"reply write u\1 r\3"),
            (r"(?:IDLE|FRAME) .*hex=(\w\w)(06|10)(\w{4})", r"bus write u\1 r\3"),
            (r"(?:IDLE|FRAME) .*hex=(\w\w)(0[34])(\w{4})\w{4}\w{4}$", r"bus read u\1 r\3"),
            (r"(?:IDLE|FRAME) .*hex=(\w\w)(0[34])", r"bus read-reply u\1"),
            (r"^N\d STATE", "STATE"),
        ),
        caused=r"^(bus read u|bus write|APPLY|HMI)",
    ),
    "voltchain": Adapter(
        "voltchain",
        ("{tree}/trusted/tools/check_bms.py", "{logs}"),
        tuple(f"n{i}.log" for i in range(6)),
        participant_files=("n0.log",),
        kinds=(
            (r"^(RX|TX) (UP|DOWN|PHY) .*\ba5\w\w([0-7]\w)", r"chain request cmd=\3"),
            (r"^(RX|TX) (UP|DOWN|PHY) .*\ba5\w\w([89a-f]\w)", r"chain reply cmd=\3"),
            (r"^RX t_us=.*\ba5\w\w(\w\w)", r"pdu link from BMU cmd=\1"),
            (r"^TX t_us=.*\ba5\w\w(\w\w)", r"pdu link to BMU cmd=\1"),
        ),
        caused=r"^(chain request|pdu link from|LIMITS|STATUS|CONT|BALANCE)",
    ),
    "halo": Adapter(
        "halo",
        ("{tree}/trusted/tools/halo_check.py", "{logs}/bc_evidence.log", "--level", "{level}"),
        ("bc_evidence.log",),
        kinds=((r"^HALO_EV t=\d+ ([\w-]+)", r"\1"),),
        caused=r"^(hk|ack|sci-out|log|trace|nak|safe)",
        options={"level": "2"},
    ),
    "vangate": Adapter(
        "vangate",
        ("{tree}/trusted/harness/lab_results.py", "--out-dir", "{out}", "--logs", "{logs}",
         "--level", "{level}", "--seed", "1", "--phase-us", "0", "--seed-line", "replayed",
         "--host-tests-ok", "yes"),
        tuple(f"n{i}.log" for i in range(5)),
        participant_files=("n2.log",),
        kinds=((r"^N\d (?:RX|TX) .*id=(0x\w+)", r"can \1"),),
        caused=r"^can 0x(210|300|7e8)",
        not_replayable=("uds-security", "native-tests", "build"),
        options={"level": "2"},
    ),
    "quakenet": Adapter(
        "quakenet",
        ("{tree}/trusted/tools/check_core.py", "{logs}/n7.log", "{logs}/truth.json"),
        ("n7.log",),
        needs=("truth.json",),
        kinds=((r"^N7 t=\d+ (tx|rx) type=(\w+) src=(\d+)", r"\1 \2 S\3"),),
        caused=r"^rx",
    ),
    "skypatch": Adapter(
        "skypatch",
        ("{tree}/trusted/tools/check_skypatch.py", "--gateway", "{logs}/n3.log",
         "--driver", "{logs}/driver.log", "--flash-dir", "{logs}/flash.txt",
         "--station", "{logs}/n0.log", "--station", "{logs}/n1.log", "--station", "{logs}/n2.log",
         "--raider", "{logs}/n4.log", "--virt-s", "{virt_s}", "--output", "{out}"),
        ("n0.log", "n1.log", "n2.log", "n3.log", "n4.log", "driver.log", "flash.txt"),
        participant_files=("n0.log", "n1.log", "n2.log"),
        kinds=((r"^GW t=\d+ (tx|rx) (\w+)(?: st=(\d))?", r"gw \1 \2 st\3"),
               (r"^FLASH ", "FLASH"),),
        caused=r"^gw rx",
        options={"virt_s": "102"},
    ),
}


def kind_of(adapter: Adapter, line: str) -> str:
    """The kind of event a line records: the adapter's label, else the line without values."""
    for pattern, label in adapter.kinds:
        match = re.search(pattern, line)
        if match:
            return match.expand(label)
    words = _KV.sub(lambda m: m.group(1) + "=", line)
    words = _LITERAL.sub("#", re.sub(r"^N\d ", "", words))
    return " ".join(words.split())[:80]


def time_of(line: str) -> int | None:
    match = _TIME.search(line)
    return int(match.group(1)) if match else None


def numeric_fields(line: str) -> dict[str, str]:
    return {k: v for k, v in _KV.findall(line) if _NUMBER.match(v)}


def parse_verdicts(text: str) -> dict[str, tuple[str, str]]:
    out: dict[str, tuple[str, str]] = {}
    for line in text.splitlines():
        match = _ID_FIRST.match(line)
        if match:
            out.setdefault(match.group(1), (match.group(2), match.group(3)))
            continue
        match = _VERDICT_FIRST.match(line)
        if match:
            out.setdefault(match.group(2), (match.group(1), match.group(3) or ""))
    return out


def judge(adapter: Adapter, tree: Path, logs: Path, options: dict[str, str] | None = None,
          timeout: float = 120.0) -> dict[str, tuple[str, str]]:
    """Verdicts of the tree's validator over `logs`: {check: (PASS|FAIL|NOT JUDGED, detail)}.

    A validator that dies or prints no verdict gives {CRASH: (FAIL, last error line)}."""
    env = dict(os.environ, PYTHONPATH=str(KIT), PYTHONDONTWRITEBYTECODE="1")
    with tempfile.TemporaryDirectory(prefix="qa-judge-") as out:
        values = {**adapter.options, **(options or {}), "tree": str(tree), "logs": str(logs), "out": out}
        command = [sys.executable, "-B"] + [part.format(**values) for part in adapter.command]
        try:
            done = subprocess.run(command, env=env, capture_output=True, text=True,
                                  errors="replace", timeout=timeout, cwd=out, check=False)
        except subprocess.TimeoutExpired:
            return {CRASH: (FAIL, f"no verdict within {timeout:.0f} s")}
        # some validators print nothing when the logs are empty and only write results.json
        written = stored_verdicts(Path(out))
    verdicts = parse_verdicts(done.stdout) or {c: (v, "") for c, v in written.items()}
    for check in adapter.not_replayable:
        verdicts.pop(check, None)
    if verdicts:
        return verdicts
    last = (done.stderr.strip().splitlines() or ["no output"])[-1]
    return {CRASH: (FAIL, last[:300])}


def find_logs(adapter: Adapter, run_dir: Path) -> Path | None:
    """The directory of a stored run that holds every file the validator needs, or None."""
    for sub in (*adapter.log_dirs, "."):
        path = run_dir / sub
        if all((path / name).is_file() for name in (*adapter.files, *adapter.needs)):
            return path
    return None


def stored_verdicts(run_dir: Path) -> dict[str, str]:
    """{check: PASS|FAIL|NOT JUDGED} as the run's own results.json recorded them."""
    for name in ("output/output/results.json", "output/out/results.json", "results.json"):
        path = run_dir / name
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            return {c["id"]: UNJUDGED if c.get("passed") is None else PASS if c["passed"] else FAIL
                    for c in data.get("checks", [])}
    return {}
