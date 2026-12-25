# Renode monitor commands (IronPython) that watch the CPU's writes to tag 1's journal.
#
#   include @/workspace/scripts/journal_writes.py
#   journal_watch "tag-1"       watch 0x000FD000 to 0x000FEFFF of this machine; again after
#                               `machine Reset`, which drops the watchpoints (gt22, reference@count)
#   journal_note "CUT"          append "CUT bytes=<n> disorder=<n>" to journal-writes.txt
#
# bytes: all bytes written.  disorder: bytes of a record's body (0..35) written after its
# commit word (36..39).  A watchpoint is for one address and one access width, so every byte,
# halfword and word of the range gets one; all call the same function.
import os

from Antmicro.Renode.Core import EmulationManager
from Antmicro.Renode.Peripherals.Bus import Access, BusHookDelegate, SysbusAccessWidth

JOURNAL = 0x000FD000
JOURNAL_END = 0x000FF000
PAGE = 4096
RECORD = 40
BODY = 36
journal_state = {"bytes": 0, "disorder": 0, "watch": 0}
journal_committed = {}


def journal_byte(offset, value):
    page, rest = divmod(offset, PAGE)
    slot = (page, rest // RECORD)
    if value == 0xFF:  # an erase, or a byte that changes nothing
        if rest % RECORD >= BODY:
            journal_committed.pop(slot, None)
    elif rest % RECORD >= BODY:
        journal_committed[slot] = True
    elif slot in journal_committed:
        journal_state["disorder"] += 1


def mc_journal_watch(name):
    bus = EmulationManager.Instance.CurrentEmulation[str(name)].SystemBus
    journal_state["watch"] += 1
    mine = journal_state["watch"]
    journal_committed.clear()

    def written(cpu, address, width, value):
        if mine != journal_state["watch"]:  # an older watchpoint that did survive a reset
            return
        for index in range(int(width)):
            journal_state["bytes"] += 1
            journal_byte(int(address) - JOURNAL + index, (int(value) >> (8 * index)) & 0xFF)

    hook = BusHookDelegate(written)
    for width in (SysbusAccessWidth.Byte, SysbusAccessWidth.Word, SysbusAccessWidth.DoubleWord):
        for address in range(JOURNAL, JOURNAL_END, int(width)):
            bus.AddWatchpointHook(address, width, Access.Write, hook)


def mc_journal_note(name):
    path = os.path.join(os.environ.get("OUTPUT_DIR", "/workspace/output"), "journal-writes.txt")
    with open(path, "a") as out:
        out.write("%s bytes=%d disorder=%d\n" % (name, journal_state["bytes"], journal_state["disorder"]))
