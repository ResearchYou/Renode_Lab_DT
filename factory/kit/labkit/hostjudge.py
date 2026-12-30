"""Judge a host suite from outside the process that holds the participant's code.

The participant's functions are linked into a producer (``native/labkit_producer.h``), which runs
in a ``Sandbox`` and only returns raw values. The cases, the expected values and the count stay
here. A producer that prints a summary, leaves early, rewrites its memory or answers before it
was asked gains nothing: every case needs the right value, and a case without one failed.

    cases = [Case("crc of 123456789", "crc16", (b"123456789",), 0x4B37), ...]
    built = build_producer(box, driver="harness/native/driver.c", sources=["app/src/crc.c"],
                           include=["app/include"])
    verdict = judge(box, cases) if built.ok else not_built(cases, built)
    verdict.check(results, "host-suite", "Host suite")

What it cannot see: code that is right here and wrong on the target (``#if defined(__arm__)``).
Every area the host suite covers needs a check of the emulated run as well.
"""

from __future__ import annotations

import os
import re
import selectors
import subprocess
import time
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

from .sandbox import Limits, Outcome, Sandbox

Value = int | bytes
Expected = Value | tuple[Value, ...] | Callable[[tuple[Value, ...]], bool]

PRODUCER_LIMITS = Limits(wall_s=120.0, cpu_s=60, memory=1 << 30, file_size=1 << 20, processes=256, output=1 << 18)
MAX_REPLY = 1 << 19
SHOWN, WORDS = 5, 6  # wrong cases and groups of cases that a failed suite names
_WORD_RE = re.compile(r"[^A-Za-z0-9_]")
_VALUE_RE = re.compile(rb"-?[0-9]{1,20}|x(?:[0-9a-f]{2})*")
_NAME_RE = re.compile(r"[A-Za-z0-9_]{1,63}")


@dataclass(frozen=True)
class Case:
    """One call. ``expect`` is the value, a tuple of values, or a function of the tuple returned.

    Cases of one ``group`` share a process, in order, so a call may depend on the state the
    earlier ones left. A new group starts a new process. ``show`` is what a failure may say about
    the expected value; the default is the call and its result, without the expected value.
    """

    id: str
    call: str
    args: tuple[Value, ...]
    expect: Expected
    group: str = ""
    timeout_s: float = 5.0
    show: str = ""


@dataclass(frozen=True)
class CaseResult:
    id: str
    ok: bool
    detail: str
    values: tuple[Value, ...] | None = None


@dataclass(frozen=True)
class Verdict:
    results: list[CaseResult]
    log: bytes = b""  # what the participant's code printed: show it, never read a verdict from it

    @property
    def ok(self) -> bool:
        return bool(self.results) and all(r.ok for r in self.results)

    @property
    def failed(self) -> list[CaseResult]:
        return [r for r in self.results if not r.ok]

    def by_word(self) -> str:
        """Failed cases counted by the first word of their id: "tc 25 of 25, modes 17 of 17"."""
        total = Counter(_WORD_RE.split(r.id, maxsplit=1)[0] for r in self.results)
        wrong = Counter(_WORD_RE.split(r.id, maxsplit=1)[0] for r in self.failed)
        words = [f"{word} {count} of {total[word]}" for word, count in wrong.most_common()]
        return ", ".join(words[:WORDS]) + (f" and {len(words) - WORDS} other groups" if len(words) > WORDS else "")

    def check(self, results: Any, id: str, title: str, **kwargs: Any) -> bool:
        total, failed = len(self.results), self.failed
        detail = f"{total - len(failed)} of {total} cases right"
        if failed:
            detail += "; " + "; ".join(f"{r.id}: {r.detail}" for r in failed[:SHOWN])
        if len(failed) > SHOWN:
            detail += f"; and {len(failed) - SHOWN} more, in all: {self.by_word()}"
        return results.check(id, title, self.ok, group=kwargs.pop("group", "build"), detail=detail,
                             evidence=[f"{r.id}: {r.detail}" for r in failed], **kwargs)


def build_producer(box: Sandbox, driver: str | Path, sources: Iterable[str], *,
                   include: Iterable[str] = (), given: Iterable[str | Path] = (),
                   cflags: Sequence[str] = ("-std=gnu11", "-O2", "-Wall", "-Wextra"),
                   libs: Sequence[str] = ()) -> Outcome:
    """Compile ``driver`` (trusted) with ``sources`` (paths in the scratch directory) as ``./producer``.

    ``given`` are trusted headers. They come first on the include path; the participant's own
    copy of one still wins where a source includes it with quotes from its own directory, so
    replace those copies before ``box.put``. The compiler runs as the participant user: what
    their source includes is read with their rights.
    """
    suite = box.given / "suite"
    suite.mkdir(mode=0o755)
    for path in (Path(__file__).with_name("native") / "labkit_producer.h", Path(driver), *map(Path, given)):
        box.give(path, path.name).rename(suite / path.name)
    return box.run(["gcc", *cflags, f"-I{suite}", *(f"-I{path}" for path in include), "-o", "producer",
                    str(suite / Path(driver).name), *sources, *libs])


def not_built(cases: Sequence[Case], outcome: Outcome) -> Verdict:
    first = next((line for line in outcome.text.splitlines() if re.search(r"error:|undefined reference", line)),
                 outcome.why())
    return Verdict([CaseResult(c.id, False, f"the suite did not build: {first}") for c in cases], outcome.output)


class _Producer:
    """One participant process and the two pipes to it."""

    def __init__(self, box: Sandbox, argv: Sequence[str], limits: Limits, log: bytearray) -> None:
        reader, writer = os.pipe()
        try:
            self.proc = box.spawn(argv, limits=limits, pass_fds=[writer], env={"LABKIT_REPLY_FD": str(writer)},
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        except BaseException:
            os.close(reader)
            raise
        finally:
            os.close(writer)
        self.box, self.reader, self.log, self.room = box, reader, log, limits.output
        self.pending = bytearray()
        self.selector = selectors.DefaultSelector()
        for fd in (reader, self.proc.stdout.fileno()):
            os.set_blocking(fd, False)
            self.selector.register(fd, selectors.EVENT_READ)
        os.set_blocking(self.proc.stdin.fileno(), False)

    def _read(self, timeout: float) -> bool:
        """Take what has arrived; False when the reply pipe is closed."""
        is_open = True
        for key, _ in self.selector.select(timeout):
            try:
                chunk = os.read(key.fd, 1 << 16)
            except BlockingIOError:
                continue
            if key.fd == self.reader:
                self.pending += chunk
                is_open = is_open and bool(chunk)
            else:
                self.log += chunk[:max(self.room - len(self.log), 0)]
            if not chunk:
                self.selector.unregister(key.fd)
        return is_open

    def ask(self, seq: int, case: Case, deadline: float) -> tuple[tuple[Value, ...] | None, str]:
        """The values the call returned, or None and what went wrong."""
        self._read(0)
        if self.pending:
            return None, "the suite's process answered before it was asked"
        request = f"CALL {seq} {case.call}{''.join(' ' + _encode(a) for a in case.args)}\n".encode()
        while request:
            if time.monotonic() > deadline:
                return None, "no answer in time"
            try:
                request = request[os.write(self.proc.stdin.fileno(), request):]
            except BlockingIOError:
                self._read(0.01)
            except BrokenPipeError:
                return None, self._ended()
        while b"\n" not in self.pending:
            left = deadline - time.monotonic()
            if left <= 0:
                return None, "no answer in time"
            if len(self.pending) > MAX_REPLY:
                return None, "the answer is too long"
            if not self._read(left):
                return None, self._ended()
        line, _, rest = bytes(self.pending).partition(b"\n")
        self.pending = bytearray(rest)
        head, *words = line.split(b" ")
        if head != b"RET" or not words or words[0] != str(seq).encode() \
                or not all(_VALUE_RE.fullmatch(w) for w in words[1:]):
            return None, "the suite's process sent something that is not an answer to this call"
        return tuple(_decode(w) for w in words[1:]), ""

    def _ended(self) -> str:
        try:
            code = self.proc.wait(timeout=1)
        except subprocess.TimeoutExpired:
            return "the process closed the connection"
        return f"the process was killed by signal {-code}" if code < 0 else f"the process left with exit code {code}"

    def close(self) -> None:
        self.box.kill()
        self.proc.wait()
        self._read(0)
        self.selector.close()
        os.close(self.reader)
        self.proc.stdout.close()
        try:
            self.proc.stdin.close()
        except BrokenPipeError:
            pass


def _encode(value: Value) -> str:
    return "x" + value.hex() if isinstance(value, (bytes, bytearray)) else str(int(value))


def _decode(word: bytes) -> Value:
    return bytes.fromhex(word[1:].decode()) if word[:1] == b"x" else int(word)


def _short(values: tuple[Value, ...]) -> str:
    text = ", ".join(v.hex() if isinstance(v, bytes) else str(v) for v in values) or "nothing"
    return text if len(text) <= 120 else text[:119] + "\u2026"


def _judge_values(case: Case, values: tuple[Value, ...]) -> CaseResult:
    if callable(case.expect):
        good = bool(case.expect(values))
    else:
        good = values == (case.expect if isinstance(case.expect, tuple) else (case.expect,))
    detail = "" if good else f"{case.call} returned {_short(values)}" + (f", {case.show}" if case.show else "")
    return CaseResult(case.id, good, detail, values)


def judge(box: Sandbox, cases: Sequence[Case], argv: Sequence[str] = ("./producer",), *,
          limits: Limits = PRODUCER_LIMITS) -> Verdict:
    """Ask the producer every case and compare here. One result per case, in order, always.

    A case whose call crashes or hangs failed; the next group, or the next case of a group that
    keeps no state (``group=""``), gets a new process. ``limits.wall_s`` bounds the whole suite.
    """
    if not cases:
        raise ValueError("a suite without cases judges nothing")
    if len({c.id for c in cases}) != len(cases):
        raise ValueError("two cases have the same id")
    for case in cases:
        if not _NAME_RE.fullmatch(case.call):
            raise ValueError(f"bad call name {case.call!r}")
    end = time.monotonic() + limits.wall_s
    log, out = bytearray(), []
    producer: _Producer | None = None
    group, lost = None, ""
    try:
        for seq, case in enumerate(cases, 1):
            if case.group != group:
                if producer is not None:
                    producer.close()
                producer, group, lost = None, case.group, ""
            if lost and group:
                out.append(CaseResult(case.id, False, f"not reached: {lost}"))
                continue
            now = time.monotonic()
            if now > end:
                out.append(CaseResult(case.id, False, f"not reached: the suite ran longer than {limits.wall_s:g} s"))
                continue
            if producer is None:
                producer = _Producer(box, argv, replace(limits, wall_s=end - now), log)
            values, problem = producer.ask(seq, case, min(now + case.timeout_s, end))
            if values is None:
                out.append(CaseResult(case.id, False, problem))
                lost = f"the process failed in case {case.id}"
                producer.close()
                producer = None
            else:
                out.append(_judge_values(case, values))
    finally:
        if producer is not None:
            producer.close()
        box.kill()
    return Verdict(out, bytes(log))
