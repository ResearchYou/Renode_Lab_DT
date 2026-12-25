# Renode monitor commands (IronPython) that count the CPU's writes to tag 1's journal.
#
#   include @/workspace/scripts/journal_writes.py
#   journal_watch "tag-1"       watch 0x000FD000 to 0x000FEFFF of this machine
#   journal_note "CUT"          append "CUT writes=<n> bytes=<n>" to the output file
#
# Only for COUNT_JOURNAL_WRITES=1 (generate_swarm_resc.py). NOT YET RUN in Renode: the proof
# rows are in docs/INSTRUCTOR.md. A watchpoint is for one address and one access width, so
# every byte, halfword and word of the range gets one; all call the same function.
import os

from Antmicro.Renode.Core import EmulationManager
from Antmicro.Renode.Peripherals.Bus import Access, BusHookDelegate, SysbusAccessWidth

JOURNAL = 0x000FD000
JOURNAL_END = 0x000FF000
journal_totals = {"writes": 0, "bytes": 0}


def journal_written(cpu, address, width, value):
    journal_totals["writes"] += 1
    journal_totals["bytes"] += int(width)


def mc_journal_watch(name):
    bus = EmulationManager.Instance.CurrentEmulation[str(name)].SystemBus
    hook = BusHookDelegate(journal_written)
    for width in (SysbusAccessWidth.Byte, SysbusAccessWidth.Word, SysbusAccessWidth.DoubleWord):
        for address in range(JOURNAL, JOURNAL_END, int(width)):
            bus.AddWatchpointHook(address, width, Access.Write, hook)


def mc_journal_note(name):
    path = os.path.join(os.environ.get("OUTPUT_DIR", "/workspace/output"), "journal-writes.txt")
    with open(path, "a") as out:
        out.write("%s writes=%d bytes=%d\n" % (name, journal_totals["writes"], journal_totals["bytes"]))
