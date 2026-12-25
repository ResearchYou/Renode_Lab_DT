"""A stand-in for the Renode monitor, as far as trusted/tools/cs_hook.py uses it: the computer's
memory (a dict of words), its CPU, and `machine Reset`."""
from __future__ import annotations


class _Cpu:
    IsHalted = False


class _Bus:
    def __init__(self, monitor):
        self.monitor = monitor

    def ReadDoubleWord(self, addr: int) -> int:
        return self.monitor.read(addr)


class FakeMonitor:
    """`read(addr)`, `write(addr, value)` and `reset()` are the computer behind the monitor. A command
    listed in `ignored` prints an error in Renode and does nothing."""

    def __init__(self, read, write, reset, ignored: tuple[str, ...] = ()):
        self.read, self.write, self.reset, self.ignored = read, write, reset, ignored
        self.cpu = _Cpu()
        self.commands: list[str] = []
        self.Machine = {"sysbus": _Bus(self), "sysbus.cpu": self.cpu}

    def Parse(self, command: str) -> None:
        self.commands.append(command)
        if command.startswith(self.ignored or ("\0",)):
            return
        if command == 'mach set "obc"':
            return
        if command.startswith("cpu IsHalted "):
            self.cpu.IsHalted = command.endswith("true")
        elif command == "machine Reset":
            self.reset()
        elif command.startswith("sysbus WriteDoubleWord "):
            addr, value = command.split()[2:]
            self.write(int(addr, 0), int(value, 0))
        else:
            raise ValueError(f"the stand-in does not know {command!r}")
