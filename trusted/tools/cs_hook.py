# Power-cut line hook of CarpatSat (hook-only, one RunFor).
#
# The radio node prints "ANS n=<cut> t=<ms>" when the ACK (code 0) of the cut command has arrived
# (or after its timeout), and "REL n=<cut> t=<ms>" 300 ms later. On ANS the hook resets the
# computer (the reset macro fills its RAM), halts its CPU and flips one bit of the counter word of
# one record copy in the MRAM; on REL it releases the CPU. Monitor.Parse may print an error and go
# on, so the hook reads back what it did; a cut that did not happen gives ERROR lines and held=0.
#
# This file runs inside Renode (IronPython 2) and, with a stand-in monitor, on the host (tests and
# trusted/native/flight.py): no f-strings and no annotations.

HOLD_MS = 300
COUNTER_AT = 4        # struct obc_record: generation, counter, seq, mode, reserved, crc
RAM_WORD = 0x2001FFF0   # read back after the cut: the RAM fill of the reset macro must be there
RAM_WORD2 = 0x2003FFF0  # the upper half of Renode's 256 KiB SRAM, must be filled too
RAM_FILL = 0xA5A5A5A5
MARK = 0x5A5A5A5A       # written there before the reset, so that a reset that did not happen shows
MON = None
FLIPS = {}            # cut number -> (which, bit), which: "newer" or "older"
COPIES = {}           # "A"/"B" -> address of the copy
LOG_PATH = None
CUT_IDX = 0
CUT_RADIO_T = 0
HELD = False
CUTS_DONE = []


def choose_copy(gen_a, gen_b, which):
    """The copy to damage, "A" or "B". The newer copy is the one with the higher generation word;
    with equal words (also: both never written) it is A."""
    newer = "B" if gen_b > gen_a else "A"
    if which == "newer":
        return newer
    if which == "older":
        return "A" if newer == "B" else "B"
    raise ValueError("which must be newer or older: %r" % (which,))


def _log(text):
    f = open(LOG_PATH, "a")
    try:
        f.write(text + "\n")
    finally:
        f.close()


def _out(text):
    _log(text)
    try:
        print(text)
    except Exception:
        pass


def _fields(line):
    out = {}
    for tok in line.split():
        if "=" in tok:
            k, v = tok.split("=", 1)
            out[k] = v
    return out


def start(monitor, flips, copies, log_path):
    global MON, FLIPS, COPIES, LOG_PATH, CUT_IDX, CUT_RADIO_T, HELD, CUTS_DONE
    MON, FLIPS, COPIES, LOG_PATH = monitor, dict(flips), dict(copies), log_path
    CUT_IDX, CUT_RADIO_T, HELD, CUTS_DONE = 0, 0, False, []
    _out("DRV hook-only start cuts=%s hold_ms=%d" % (repr(sorted(FLIPS)), HOLD_MS))


def finish():
    _out("DRV done cuts=%d" % len(CUTS_DONE))


def _word(bus, addr):
    return int(bus.ReadDoubleWord(addr)) & 0xFFFFFFFF


def _cut(n, radio_t):
    global HELD
    MON.Parse('mach set "obc"')
    MON.Parse('cpu IsHalted true')
    wrong = []
    for word_addr in (RAM_WORD, RAM_WORD2):
        MON.Parse('sysbus WriteDoubleWord 0x%08X %d' % (word_addr, MARK))
        if _word(MON.Machine["sysbus"], word_addr) != MARK:
            wrong.append("the mark at 0x%08X was not written" % word_addr)
    MON.Parse('machine Reset')
    MON.Parse('cpu IsHalted true')
    MON.Parse('mach set "obc"')
    bus = MON.Machine["sysbus"]
    which, bit = FLIPS[n]
    gen_a, gen_b = _word(bus, COPIES["A"]), _word(bus, COPIES["B"])
    copy = choose_copy(gen_a, gen_b, which)
    addr = COPIES[copy] + COUNTER_AT
    old = _word(bus, addr)
    new = old ^ (1 << bit)
    MON.Parse('sysbus WriteDoubleWord 0x%08X %d' % (addr, new))
    if not MON.Machine["sysbus.cpu"].IsHalted:
        wrong.append("the CPU is not halted")
    for word_addr in (RAM_WORD, RAM_WORD2):
        ram = _word(bus, word_addr)
        if ram != RAM_FILL:
            wrong.append("RAM word 0x%08X is 0x%08X, not 0x%08X" % (word_addr, ram, RAM_FILL))
    if _word(bus, addr) != new:
        wrong.append("word 0x%08X is 0x%08X, not 0x%08X" % (addr, _word(bus, addr), new))
    for text in wrong:
        _out("ERROR idx=%d %s" % (n, text))
    _out("HOLD idx=%d t_ms=%d release_ms=%d which=%s copy=%s generation=%d generations=%d,%d "
         "bitflip_addr=0x%08X bitflip_bit=%d old=0x%08X new=0x%08X held=%d" % (
             n, radio_t, radio_t + HOLD_MS, which, copy, gen_a if copy == "A" else gen_b,
             gen_a, gen_b, addr, bit, old, new, not wrong))
    HELD = True
    CUTS_DONE.append(n)


def hook_line(line):
    global CUT_IDX, CUT_RADIO_T, HELD
    if MON is None:
        return
    toks = line.split()
    if not toks:
        return
    kind = toks[0]
    fields = _fields(line)
    try:
        radio_t = int(fields.get("t", "-1"))
    except ValueError:
        radio_t = -1
    if kind == "ANS":
        try:
            n = int(fields["n"])
        except (KeyError, ValueError):
            return
        if n not in FLIPS or n in CUTS_DONE:
            return
        CUT_IDX, CUT_RADIO_T = n, radio_t
        _out("CUT idx=%d ans=%d t_ms=%d radio_t=%d raw=%s" % (n, n, radio_t, radio_t, line.strip()))
        try:
            _cut(n, radio_t)
        except Exception as exc:
            _out("ERROR idx=%d exc=%s" % (n, str(exc)))
    elif kind == "REL":
        if not HELD:
            return
        try:
            MON.Parse('mach set "obc"')
            MON.Parse('cpu IsHalted false')
            _out("RELEASE t_ms=%d hold_ms=%d radio_t=%d idx=%d" % (
                radio_t, radio_t - CUT_RADIO_T, radio_t, CUT_IDX))
            HELD = False
        except Exception as exc:
            _out("ERROR release exc=%s" % str(exc))
