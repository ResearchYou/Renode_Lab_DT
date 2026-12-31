"""What the run saw, written down by the simulator itself (IronPython 2.7, inside Renode).

The stations run the participant's code, so nothing a station prints is evidence. This module reads
the flash of the stations and watches two things no firmware can hide: the processor arriving at the
reset handler of a slot's application, and the erase commands written to the flash controller. It also
cuts the power, on lines of the gateway's log, and ends the winter 0.3 s after the last evidence.

The run is ten slices of `emulation RunFor` (gen_resc.py) and never stops the clock for an event: every RunFor
that ends can shift one machine by a part of the quantum, and the thousand steps this module used to take made
every other run of a seed another run. What has to happen at a moment is given to the time source (`at`).

driver.log, one line per event, t in virtual microseconds:
  DRV t= CUT st= reason=download|commit|trial
  DRV t= BOOT st= slot= image= active= pending= trial= attempts= counter= id= progress=
  DRV t= ERASE st= sector=
  DRV t= VERIFY st= slot=                     the given ota_verify_mem was entered for this slot
  DRV t= SESSION st= id= slot= blank=         first GET of offset 0 of a transfer
  DRV t= GET st= id= off= jid= jprogress=     what the journal said when a GET arrived
  DRV t= JOURNAL st= at=RESULT|CONFIRMED id= code= active= ...
  DRV t= END reason=evidence|time
`image` is the name of the image file whose bytes are in the slot, found by SHA-256, or "unknown".
"""
import System
from System.IO import StreamWriter
from System.Security.Cryptography import SHA256
import Antmicro.Renode.Peripherals.Bus as Bus
from Antmicro.Renode.Core import EmulationManager
from Antmicro.Renode.Time import TimeInterval, TimeStamp

import sp_cfg as C

MON = None
DRV = None
MACHINES = {}  # the stations by id
EVERYONE = []
FLASH = None
SLOTS = {0: 0x08020000, 1: 0x08040000}
FLASH_CR = 0x40023C10
STRT, SER, MER = 0x10000, 0x2, 0x4
JOURNAL, PAGE, RECORD = 0x08004000, 0x4000, 32
state = {"cut_a": False, "cut_b": False, "cut_c": False, "bad_boot": False, "back": False, "minus": set(), "erasing": {}, "last_get": {},
         "build": {}, "complete": False, "ended": False}
sha = SHA256.Create()


def digest(data):
    return System.BitConverter.ToString(sha.ComputeHash(data)).replace("-", "").lower()


def now_us(machine):
    return int(machine.ElapsedVirtualTime.TimeElapsed.TotalSeconds * 1e6 + 0.5)


def write(t, text):
    DRV.WriteLine("DRV t=%d %s" % (t, text))


def u32(data, at):
    return data[at] | data[at + 1] << 8 | data[at + 2] << 16 | data[at + 3] << 24


def crc32(data, start, length):
    crc = 0xFFFFFFFF
    for i in range(start, start + length):
        crc ^= data[i]
        for _ in range(8):
            crc = (crc >> 1) ^ 0xEDB88320 if crc & 1 else crc >> 1
    return crc ^ 0xFFFFFFFF


# Another machine's memory is read word by word, never with ReadBytes: ReadBytes pauses the machine it reads,
# and these calls come from the gateway's thread while the emulation runs.
def journal(st):
    """The newest valid record of the station's two pages, as text."""
    bus = MACHINES[st]["sysbus"]
    found = [(bus.ReadDoubleWord(JOURNAL + at + 4), at) for at in range(0, 2 * PAGE, RECORD)
             if bus.ReadDoubleWord(JOURNAL + at) == 0x53504A31]
    for _, at in sorted(found, reverse=True):
        data = []
        for off in range(0, RECORD, 4):
            word = bus.ReadDoubleWord(JOURNAL + at + off)
            data += [word >> shift & 0xFF for shift in (0, 8, 16, 24)]
        if crc32(data, 0, 24) == u32(data, 24):
            return ("active=%d pending=%d trial=%d attempts=%d counter=%d jid=%d jprogress=%d" % (
                data[8], data[9], data[10], data[11], u32(data, 12), data[16], u32(data, 20)))
    return "active=0 pending=255 trial=0 attempts=0 counter=1 jid=0 jprogress=0"


def blank(st, slot):
    bus = MACHINES[st]["sysbus"]
    return all(bus.ReadDoubleWord(SLOTS[slot] + off) == 0xFFFFFFFF for off in range(0, 0x20000, 4))


def image_in(st, slot):
    bus = MACHINES[st]["sysbus"]
    size = 1024 + bus.ReadDoubleWord(SLOTS[slot] + 0x14)
    if size > 0x20000:
        return "unknown"
    return C.IMAGES.get(digest(bus.ReadBytes(SLOTS[slot], int(size))), "unknown")


def on_boot(st, slot):
    def hook(cpu, address):
        machine = MACHINES[st]
        if (machine["sysbus"].ReadDoubleWord(SLOTS[slot] + 0x404) & 0xFFFFFFFE) != address:
            return  # the same address inside another image of this slot
        image = image_in(st, slot)
        state["build"][st] = "bad" if image == "v2-bad" else "ab"[slot]
        write(now_us(machine), "BOOT st=%d slot=%d image=%s %s" % (st, slot, image, journal(st)))
    return hook


def on_verify(st):
    def hook(cpu, address):
        if C.VERIFY.get(state["build"].get(st, "a")) == address:  # else: other code of another build
            base = cpu.GetRegister(0).RawValue
            slot = [s for s in SLOTS if SLOTS[s] == base]
            write(now_us(MACHINES[st]), "VERIFY st=%d slot=%d" % (st, slot[0] if slot else 9))
    return hook


def on_flash_control(st):
    def hook(cpu, address, width, value):
        start = bool(value & STRT)
        if start and not state["erasing"].get(st):
            sector = 255 if value & MER else (value >> 3) & 0xF
            if value & (SER | MER):
                write(now_us(MACHINES[st]), "ERASE st=%d sector=%d" % (st, sector))
        state["erasing"][st] = start
    return hook


def at(us, action):
    """Do `action` between two quanta, when every machine has reached this virtual time: Renode's own list, no stop of the clock."""
    source = EmulationManager.Instance.CurrentEmulation.MasterTimeSource
    source.ExecuteInSyncedState(lambda _: action(), TimeStamp(TimeInterval.FromMicroseconds(System.UInt64(us)), source.Domain))


def cut(st, reason):
    if state["ended"]:
        return  # asked for before the last evidence came, due after the end
    write(now_us(MACHINES[st]), "CUT st=%d reason=%s" % (st, reason))
    MON.Parse('mach set "n%d"' % (st - 1))
    MON.Parse("machine Reset")  # the reset macro of the station fills every RAM


def gateway_line(line):
    parts = line.split()
    if len(parts) < 5 or parts[0] != "GW":
        return
    way, kind = parts[2], parts[3]
    f = dict((k, int(v)) for k, _, v in (p.partition("=") for p in parts[4:]) if v.isdigit())
    st = f.get("st")
    if way != "rx" or st not in MACHINES:
        return
    t = now_us(MACHINES[st])
    if kind == "GET":
        off, image = f["off"], f["id"]
        if off == 0 and state["last_get"].get(st) != (image, 0):
            slot = C.WIRE_SLOT.get(image)
            if slot is not None:
                write(t, "SESSION st=%d id=%d slot=%d blank=%d" % (st, image, slot, blank(st, slot)))
        state["last_get"][st] = (image, off)
        write(t, "GET st=%d id=%d off=%d %s" % (st, image, off, journal(st)))
        if st == C.A and image == C.V2 and not state["cut_a"] and off * 100 >= C.CUT_A_PCT * C.IMAGE_SIZE:
            state["cut_a"] = True
            cut(st, "download")
    elif kind in ("RESULT", "CONFIRMED"):
        write(t, "JOURNAL st=%d at=%s id=%d code=%d %s" % (st, kind, f["id"], f.get("code", 0), journal(st)))
        if kind == "RESULT" and st == C.C and f["code"] == 0 and not state["cut_c"]:
            state["cut_c"] = True
            at(t + C.CUT_C_US, lambda: cut(C.C, "commit"))
        if kind == "RESULT" and f["id"] == C.MINUS_ONE and f["code"] == 2:
            state["minus"].add(st)
        if kind == "RESULT":
            state["last_get"].pop(st, None)
    elif kind == "HELLO" and st == C.B and f["ver"] == 2:
        if f["slot"] == 1 and not state["cut_b"]:
            state["cut_b"] = True
            at(t + C.CUT_B_US, lambda: cut(C.B, "trial"))
        if f["slot"] == 0:
            state["bad_boot"] = True
        elif state["bad_boot"]:
            state["back"] = True
    if state["back"] and len(state["minus"]) == 3 and not state["complete"]:
        state["complete"] = True
        at(t + 300000, lambda: end(t + 300000, "evidence"))


def setup(monitor, path, flash):
    global MON, DRV, FLASH
    MON = monitor
    DRV = StreamWriter(path, False)
    DRV.AutoFlush = True
    FLASH = flash
    for other in ("n3", "n4"):
        MON.Parse('mach set "%s"' % other)
        EVERYONE.append(MON.Machine)
    for st in (1, 2, 3):
        MON.Parse('mach set "n%d"' % (st - 1))
        machine = MACHINES[st] = MON.Machine
        EVERYONE.append(machine)
        machine["sysbus"].AddWatchpointHook(FLASH_CR, Bus.SysbusAccessWidth.DoubleWord, Bus.Access.Write,
                                            on_flash_control(st))
        for slot, address in C.ENTRIES:
            machine["sysbus.cpu"].AddHook(address, on_boot(st, slot))
        for address in sorted(set(C.VERIFY.values())):
            machine["sysbus.cpu"].AddHook(address, on_verify(st))


def end(us, reason):
    """The winter is over: the last line, the flash as it is now, and no processor runs on until the last slice is through."""
    if state["ended"]:
        return
    state["ended"] = True
    write(us, "END reason=%s" % reason)
    dump(FLASH)
    for machine in EVERYONE:
        machine["sysbus.cpu"].IsHalted = True
    MON.Parse('emulation SetGlobalQuantum "0.1"')  # nothing runs any more: the rest of the plan costs no time


def finish():
    """After the last slice: a winter in which something is missing ends with its time."""
    end(C.TOTAL_US, "time")


def dump(path):
    out = StreamWriter(path, False)
    for st in (1, 2, 3):
        bus = MACHINES[st]["sysbus"]
        for address, size in ((JOURNAL, 2 * PAGE), (SLOTS[0], 512), (SLOTS[1], 512)):
            text = System.BitConverter.ToString(bus.ReadBytes(address, size)).replace("-", "")
            out.WriteLine("FLASH st=%d addr=0x%08X data=%s" % (st, address, text))
    out.Close()
    DRV.Close()
