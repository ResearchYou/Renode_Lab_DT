"""The real MockUSBHIDHost.cs and PowerCutBench.cs, compiled against stubs of Renode's types.

Needs a C# compiler and the .NET runtime: CSC_DLL=<.../csc.dll> (NuGet package
Microsoft.Net.Compilers.Toolset, tasks/netcore/bincore). Skipped without them.
"""

from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
from pathlib import Path

import judge
import pytest
import token_script as ts
import token_script4 as ts4
import twin

ROOT = Path(__file__).resolve().parents[1]
CSC = os.environ.get("CSC_DLL")
pytestmark = pytest.mark.skipif(not CSC or not shutil.which("dotnet"),
                                reason="CSC_DLL or dotnet not available")


@pytest.fixture(scope="module")
def host_dll(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("csharp")
    runtimes = subprocess.run(["dotnet", "--list-runtimes"], capture_output=True, text=True,
                              check=True).stdout.splitlines()
    name, version, where = [r for r in runtimes if r.startswith("Microsoft.NETCore.App")][-1].split(" ", 2)
    refs = Path(where.strip("[]")) / version
    dll = out / "host.dll"
    done = subprocess.run(
        ["dotnet", CSC, "-nologo", "-langversion:7.3", "-warnaserror+", f"-out:{dll}",
         *(f"-r:{refs / n}" for n in ("System.Private.CoreLib.dll", "System.Runtime.dll",
                                      "System.Console.dll", "System.Collections.dll")),
         str(ROOT / "tests/csharp/Stubs.cs"), *(str(ROOT / "harness/renode/peripherals" / n) for n in ("MockUSBHIDHost.cs", "PowerCutBench.cs"))],
        capture_output=True, text=True)
    assert done.returncode == 0, done.stdout
    (out / "host.runtimeconfig.json").write_text(json.dumps(
        {"runtimeOptions": {"framework": {"name": name, "version": version}}}))
    return dll


class Host:
    def __init__(self, dll: Path, requests: list[ts.Request], tmp: Path):
        script = tmp / "script.txt"
        script.write_text(ts.script_text(requests))
        self.log = tmp / "renode.log"
        self.process = subprocess.Popen(["dotnet", str(dll), "host", str(script), str(self.log)],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def _do(self, line: str) -> int:
        self.process.stdin.write(line + "\n")
        self.process.stdin.flush()
        return int(self.process.stdout.readline())

    def status(self) -> int:
        return self._do("R 0")

    def request(self) -> bytes:
        return b"".join(struct.pack("<I", self._do(f"R {0x100 + 4 * i}")) for i in range(16))

    def answer(self, frame: bytes) -> None:
        self._do("W 4 1")
        for i, word in enumerate(struct.unpack("<16I", frame)):
            self._do(f"W {0x200 + 4 * i} {word}")
        self._do("W 4 2")

    def reset(self) -> None:
        self._do("X")

    def finish(self) -> None:
        self._do("F")

    def close(self) -> str:
        self.process.stdin.write("Q\n")
        self.process.stdin.close()
        self.process.wait(timeout=10)
        return self.log.read_text()


def right_answer(request: ts.Request, counter: int) -> bytes:
    mac = bytes(32)
    if request.expected == "OK":
        mac = ts.lab_mac(request.nonce, request.challenge, counter) if request.is_auth else ts.GET_INFO_MAC
    body = bytes((0x59, 0x4B, 1, request.seq, ts.STATUS[request.expected], 0))
    body += struct.pack("<I", counter) + mac + bytes(20)
    return body + bytes((ts.crc8(body), 0x7E))


def test_a_whole_session(host_dll, tmp_path):
    requests = ts.build(3)
    host = Host(host_dll, requests, tmp_path)
    counter = 0
    for request in requests:
        status = host.status()
        assert status & 1
        assert bool(status & 4) == request.touch
        assert host.request() == request.frame()
        counter += request.is_auth and request.expected == "OK"
        host.answer(right_answer(request, counter))
        if request.cut_after:
            # The next request must stay unreadable, and an answer to it must not count.
            assert host.status() == 0
            assert host.request() == bytes(64)
            host.answer(bytes(64))
            host.reset()
    assert host.status() == 8
    host.finish()
    log = host.close()
    # Without a clock the stub logs time 0; the rest of the line is what lab_results waits for.
    assert log.splitlines()[-1] + "\n" == twin.end_line(3, 0)
    assert log.count("UNASKED") == 2
    found = judge.answers(judge.host_events(log), requests)
    assert all(v.passed for v in judge.request_verdicts(requests, found, None))


def test_a_token_that_is_too_slow_is_not_asked_again(host_dll, tmp_path):
    requests = ts.build(3)
    host = Host(host_dll, requests, tmp_path)
    host.answer(right_answer(requests[0], 0))
    host.reset()
    assert host.status() == 0
    host.reset()
    events = judge.host_events(host.close())
    assert [f["row"] for e, f in events if e == "LATE"] == ["2"]


def test_a_reset_before_the_token_did_anything_starts_over(host_dll, tmp_path):
    host = Host(host_dll, ts.build(3), tmp_path)
    host.reset()
    assert host.status() & 1
    assert "LATE" not in host.close()


@pytest.mark.parametrize("tree, seed", [("reference/firmware-l4", 5), ("firmware-l4", 6)])
def test_the_twin_of_level_4_and_the_bench_write_the_same_log(host_dll, tmp_path, tree, seed):
    """Every register write and flash store of a twin session, replayed on the C# classes."""
    rows = ts4.build(seed)
    exe = twin.build(ROOT / tree, tmp_path / "build", arm=True, host="twin_nor.c")
    log = twin.session4(exe, rows, tmp_path / "out", trace=True)
    trace = (tmp_path / "out/trace.txt").read_text()
    subprocess.run(["dotnet", str(host_dll), "bench", str(tmp_path / "out/script.txt"),
                    str(tmp_path / "bench.log")], input=trace + "F\nQ\n", text=True, check=True)
    assert log.count("CUT tag=") >= 13 and trace.count("X\n") == log.count("POWER_ON")
    assert (tmp_path / "bench.log").read_text() == log + twin.end_line(4, 0)
