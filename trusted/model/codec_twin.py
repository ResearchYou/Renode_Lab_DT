"""GaraCodec.cs in Python, burst for burst: the same recording and the same firmware give the same
dac.s16, and the same events.log apart from the microseconds of a DONE.

The firmware is an object with `run(until_us)`; it reads and writes rx and tx through `memory`. Used by the
host twin (tests/host_twin); a graded run does not need it.
"""

from __future__ import annotations

from array import array
from typing import Callable, Protocol

BURST, HALF, BUFFER = 16, 128, 256
MS = 1000.0


class Memory(Protocol):
    def read(self, buffer: int, first: int, count: int) -> array: ...
    def write(self, buffer: int, first: int, samples: array) -> None: ...


class Codec:
    def __init__(self, capture: array, memory: Memory, line: Callable[[bool], None],
                 gains: list[tuple[int, int]] = (), losses: list[tuple[int, int, int]] = ()) -> None:
        self.capture, self.memory, self.line = capture, memory, line
        self.bursts = len(capture) // BURST
        self.rx = self.tx = 0
        self.dac = array("h", bytes(2 * BURST))
        self.events = [f"BOOT bursts={self.bursts}"]
        self.tick = self.position = self.pending = 0
        self.running = False
        self.gains, self.gain = gains, 4096
        self.losses, self.standing = list(losses), 0
        self.final: list[array | None] = [None, None]

    def _event(self, line: str) -> None:
        if self.events[-1] != f"END {self.bursts}":     # END is the last line, also when the firmware goes on
            self.events.append(line)

    # --- the registers -------------------------------------------------------------------------

    def buffers(self, rx: int, tx: int) -> None:
        """0 stands for an address the C# side refuses: not in SRAM or not 4-byte aligned."""
        self.rx, self.tx = rx, tx

    def run(self) -> None:
        if not self.running:
            if not (self.rx and self.tx):
                self._event("REFUSED run without buffers")
                return
            self.running = True
            self._event(f"RUN {self.tick}")

    def status(self) -> int:
        flags, self.pending = self.pending, 0
        self.line(False)
        return flags

    @property
    def lost(self) -> bool:
        return self.standing > 0

    def done(self, half: int, now_us: float) -> None:
        if half > 1 or not self.running:
            self._event(f"REFUSED done {half}")
            return
        self._event(f"DONE {half} {self.tick} {now_us - self.tick * MS:.3f}")
        if not self.lost:
            self.final[half] = self.memory.read(self.tx, half * HALF, HALF)

    # --- the clock -----------------------------------------------------------------------------

    def burst(self) -> None:
        self.dac.extend(self._transfer() if self.running and not self._stands() else array("h", bytes(2 * BURST)))
        self.tick += 1
        if self.tick == self.bursts:
            self._event(f"END {self.tick}")

    def _stands(self) -> bool:
        """The clock losses: at the first burst at the drawn position from the drawn time on."""
        if self.standing:
            self.standing -= 1
            if not self.standing:
                self._event(f"BACK {self.tick}")
        elif self.losses and self.tick >= self.losses[0][0] and self.position == self.losses[0][1]:
            self.standing = self.losses.pop(0)[2]
            self._event(f"LOST {self.tick}")
            self.position = 0
            self.final = [None, None]
            self.pending = 4
            self.line(True)
        return self.standing > 0

    def _transfer(self) -> array:
        self.memory.write(self.rx, self.position * BURST, self.capture[self.tick * BURST:(self.tick + 1) * BURST])
        self.position = (self.position + 1) % 16
        played = self.memory.read(self.tx, self.position * BURST, BURST)
        half, part = divmod(self.position, 8)
        final = self.final[half]
        if final is not None and played != final[part * BURST:(part + 1) * BURST]:
            self._event(f"CHANGED {half} {self.tick}")
        if part == 7:
            self.final[half] = None
        if part == 0:
            self.pending |= 1 << (1 - half)
            self._event(f"FILL {1 - half} {self.tick}")
            self.gain = ([self.gain] + [g for first, g in self.gains if first <= self.tick])[-1]
            self.line(True)
        return played
