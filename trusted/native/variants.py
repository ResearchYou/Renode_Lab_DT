"""Driver variants of the reference for the run-only mutant rows of SPEC section 6.

Each variant is the smallest change to tm24.RefDriver that is its row's bug; the row number
and text are in its docstring.  The host model is never edited: a variant subclasses
RefDriver (or wraps its scheduling).  The starter shortcuts of section 6 and the accepted
alternatives are here too.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import tm24  # noqa: E402


class VariantBase(tm24.RefDriver):
    """RefDriver with a hang flag the flight can read."""

    def __init__(self, chip, level, end_us):
        super().__init__(chip, level, end_us)
        self.hung = False

    def run(self):
        self.chip.on_irq = self._on_irq
        self.schedule(tm24.BOOT_US, "boot")
        while True:
            if self.hung:
                return self.uart
            nt = self.chip._next_timer()
            na = self.actions[0][0] if self.actions else None
            if na is None and nt is None:
                break
            if na is not None and (nt is None or na <= nt):
                t = na
                if t > self.end_us:
                    break
                self.chip.advance_to(t)
                _, _, kind, payload = __import__("heapq").heappop(self.actions)
                getattr(self, "_act_" + kind)(payload)
            else:
                if nt > self.end_us:
                    break
                self.chip.advance_to(nt)
        if self.hung:
            return self.uart
        self.chip.advance_to(self.end_us)
        return self.uart


# ---------------------------------------------------------------- level 1 run-only rows
class NoSoftReset(VariantBase):
    """L1 row 15 no_soft_reset: skip the reset frame (R1)."""
    def _do_reset_then_id(self):
        self._read_id_or_retry()


class ResetNoWait(VariantBase):
    """L1 row 16 reset_nowait: next frame 2.0 ms after reset CS rise (R1)."""
    def _do_reset_then_id(self):
        self.chip.frame(self.chip.now, bytes([tm24.REG_RESET, tm24.RESET_MAGIC]))
        self.schedule(self.chip.now + 2000, "id_after_reset")


class NoIdCheck(VariantBase):
    """L1 row 17 no_id_check: no CHIP_ID read before PROM (R2)."""
    def _act_id_after_reset(self, _):
        self._init_after_id()


class NoWait(VariantBase):
    """L1 row 18 no_wait: raw read at 0.2 ms while BUSY (R4, R5)."""
    def _act_l1_trigger(self, payload):
        k, next_ms = payload
        self.chip.frame(self.chip.now, bytes([tm24.REG_CONTROL,
                                              (tm24.OS_CODE_L1 << 2) | tm24.MODE_SINGLE]))
        t_trig = self.chip.now
        self.schedule(t_trig + 200, "l1_read", t_trig)
        next_ms += tm24.L1_PERIOD_US // 1000
        t_next = tm24.tick_abs_ms(next_ms)
        if t_next <= self.end_us - 20000:
            self.schedule(t_next, "l1_trigger", (k + 1, next_ms))


class TAtBusyDone(VariantBase):
    """L1 row 19 t_at_busy_done: T reported from conversion end, not latch time (R6 T)."""
    def _act_l1_read(self, t_trig):
        rx = self.chip.frame(self.chip.now, bytes([tm24.REG_RAW_P | 0x80]) + bytes(6))
        p_raw, t_raw = tm24.decode_fifo(rx[1:7], 1)[0]
        p, c = tm24.compensate(p_raw, t_raw, self.chip.cal)
        t_ms = tm24.uptime_ms(t_trig + tm24.L1_CONV_US)
        self.emit(f"T={t_ms} P={p} C={c}")


class SleepAfterWork(VariantBase):
    """L1 row 20 sleep_after_work: sleep 100 ms after the work (R6 period)."""
    def _act_l1_trigger(self, payload):
        k, _next_ms = payload
        self.chip.frame(self.chip.now, bytes([tm24.REG_CONTROL,
                                              (tm24.OS_CODE_L1 << 2) | tm24.MODE_SINGLE]))
        t_trig = self.chip.now
        self.schedule(tm24.tick_sleep(t_trig, tm24.REF_L1_READ_WAIT_US), "l1_read", (t_trig, k))

    def _act_l1_read(self, payload):
        t_trig, k = payload
        rx = self.chip.frame(self.chip.now, bytes([tm24.REG_RAW_P | 0x80]) + bytes(6))
        p_raw, t_raw = tm24.decode_fifo(rx[1:7], 1)[0]
        p, c = tm24.compensate(p_raw, t_raw, self.chip.cal)
        t_ms = tm24.uptime_ms(self.chip.now)
        self.emit(f"T={t_ms} P={p} C={c}")
        t_next = tm24.tick_sleep(self.chip.now, tm24.L1_PERIOD_US)
        if t_next <= self.end_us - 20000:
            self.schedule(t_next, "l1_trigger", (k + 1, 0))


class TwoFrames(VariantBase):
    """L1 row 21 two_frames: P and T in two frames (R5)."""
    def _act_l1_read(self, t_trig):
        rx_p = self.chip.frame(self.chip.now, bytes([tm24.REG_RAW_P | 0x80]) + bytes(3))
        p_raw = tm24.decode_fifo(rx_p[1:4] + bytes(3), 1)[0][0]
        rx_t = self.chip.frame(self.chip.now, bytes([tm24.REG_RAW_T | 0x80]) + bytes(3))
        t_raw = tm24.decode_fifo(bytes(3) + rx_t[1:4], 1)[0][1]
        # decode_fifo expects 6 bytes: decode each 3-byte signed value directly
        p_raw = tm24._s24(int.from_bytes(rx_p[1:4], "big"))
        t_raw = tm24._s24(int.from_bytes(rx_t[1:4], "big"))
        p, c = tm24.compensate(p_raw, t_raw, self.chip.cal)
        t_ms = tm24.uptime_ms(self.chip.now)
        self.emit(f"T={t_ms} P={p} C={c}")


class HardcodedCal(VariantBase):
    """L1 row 22 hardcoded_cal: the datasheet example calibration instead of PROM (R3/R6)."""
    def _act_l1_read(self, t_trig):
        rx = self.chip.frame(self.chip.now, bytes([tm24.REG_RAW_P | 0x80]) + bytes(6))
        p_raw, t_raw = tm24.decode_fifo(rx[1:7], 1)[0]
        p, c = tm24.compensate(p_raw, t_raw, tm24.WORKED_CAL)
        t_ms = tm24.uptime_ms(self.chip.now)
        self.emit(f"T={t_ms} P={p} C={c}")


class PromCrcUncheckedL1(VariantBase):
    """L1 row 23 prom_crc_unchecked: no CRC check, data printed on bad PROM (R3/R12)."""
    def _init_after_id(self):
        rx = self.chip.frame(self.chip.now, bytes([tm24.REG_PROM | 0x80]) + bytes(24))
        # accept the PROM whatever its stored CRC says
        self._l1_start()


class ReservedWrite(VariantBase):
    """L1 row 24 reserved_write: writes reserved address 0x0E (R7)."""
    def _init_after_id(self):
        self.chip.frame(self.chip.now, bytes([0x0E, 0x00]))
        super()._init_after_id()


class FrameOversize(VariantBase):
    """L1 row 25 frame_oversize: a 120-byte read frame (R7, FRAME_OVER)."""
    def _init_after_id(self):
        self.chip.frame(self.chip.now, bytes([0x86]) + bytes(119))
        super()._init_after_id()


class WrongPeriod110(VariantBase):
    """L1 row 26 wrong_period_110ms: schedule period 110 ms (R6 period)."""
    def _act_l1_trigger(self, payload):
        k, next_ms = payload
        self.chip.frame(self.chip.now, bytes([tm24.REG_CONTROL,
                                              (tm24.OS_CODE_L1 << 2) | tm24.MODE_SINGLE]))
        t_trig = self.chip.now
        self.schedule(tm24.tick_sleep(t_trig, tm24.REF_L1_READ_WAIT_US), "l1_read", t_trig)
        next_ms += 110
        t_next = tm24.tick_abs_ms(next_ms)
        if t_next <= self.end_us - 20000:
            self.schedule(t_next, "l1_trigger", (k + 1, next_ms))


# ---------------------------------------------------------------- level 2 run-only rows
class FifoPerSample(VariantBase):
    """L2 row 19 fifo_per_sample: drains 1 sample per frame, 4 frames (R9 one frame)."""
    def _act_l2_drain(self, t_irq):
        lvl = self.chip.frame(self.chip.now, bytes([tm24.REG_FIFO_LEVEL | 0x80, 0x00]))
        n = lvl[1]
        if n == 0:
            return
        t_irq_ms = tm24.uptime_ms(t_irq)
        times = tm24.fifo_times(t_irq_ms, n)
        for k in range(n):
            t_drain = self.chip.now
            rx = self.chip.frame(t_drain, bytes([tm24.REG_FIFO_DATA | 0x80]) + bytes(6))
            p_raw, t_raw = tm24.decode_fifo(rx[1:7], 1)[0]
            p, c = tm24.compensate(p_raw, t_raw, self.chip.cal)
            self.irq_batches.append((t_irq, t_drain, len(rx) - 1))
            self.emit(f"T={times[k]} P={p} C={c}")


class OverrunIgnored(VariantBase):
    """L2 row 20 overrun_ignored: 200 ms poll, overrun flag ignored (R8 no overrun)."""
    def _on_irq(self, v, t_irq):
        return  # INT not serviced; FIFO polled every 200 ms

    def _l2_start(self):
        self.chip.frame(self.chip.now, bytes([tm24.REG_INT_ENABLE, 0x02]))
        self.schedule(self.chip.now + 200, "l2_control", None)

    def _act_l2_control(self, _):
        self.chip.frame(self.chip.now, bytes([tm24.REG_CONTROL,
                                              (tm24.OS_CODE_L2 << 2) | tm24.MODE_CONTINUOUS]))
        first_ms = tm24.uptime_ms(self.chip.now) + tm24.REF_STATUS_POLL_US // 1000
        self.schedule(tm24.tick_abs_ms(first_ms), "l2_poll", first_ms)
        self.schedule(tm24.tick_sleep(self.chip.now, 200000), "l2_bigpoll", 0)

    def _act_l2_bigpoll(self, _):
        lvl = self.chip.frame(self.chip.now, bytes([tm24.REG_FIFO_LEVEL | 0x80, 0x00]))
        n = lvl[1]
        if n:
            t_drain = self.chip.now
            rx = self.chip.frame(t_drain, bytes([tm24.REG_FIFO_DATA | 0x80]) + bytes(6 * n))
            t_ms = tm24.uptime_ms(t_drain)
            times = tm24.fifo_times(t_ms, n)
            samples = tm24.decode_fifo(rx[1:], n)
            for t_s, (p_raw, t_raw) in zip(times, samples):
                p, c = tm24.compensate(p_raw, t_raw, self.chip.cal)
                self.emit(f"T={t_s} P={p} C={c}")
        self.schedule(tm24.tick_sleep(self.chip.now, 200000), "l2_bigpoll", 0)


class DrainDelayed6ms(VariantBase):
    """L2 row 21 drain_delayed_6ms: work sleeps 6 ms, T taken at drain (R9, R10 T)."""
    def _on_irq(self, v, t_irq):
        if self.level != 2 or not v or not self.chip.continuous:
            return
        self.schedule(tm24.tick_sleep(t_irq, 6000), "l2_drain", t_irq)

    def _act_l2_drain(self, t_irq):
        lvl = self.chip.frame(self.chip.now, bytes([tm24.REG_FIFO_LEVEL | 0x80, 0x00]))
        n = lvl[1]
        if n == 0:
            return
        t_drain = self.chip.now
        rx = self.chip.frame(t_drain, bytes([tm24.REG_FIFO_DATA | 0x80]) + bytes(6 * n))
        self.irq_batches.append((t_irq, t_drain, len(rx) - 1))
        t_ms = tm24.uptime_ms(self.chip.now)      # T taken at the delayed drain
        times = tm24.fifo_times(t_ms, n)
        samples = tm24.decode_fifo(rx[1:], n)
        for t_s, (p_raw, t_raw) in zip(times, samples):
            p, c = tm24.compensate(p_raw, t_raw, self.chip.cal)
            self.emit(f"T={t_s} P={p} C={c}")


class FifoOutOfOrder(VariantBase):
    """L2 row 22 fifo_out_of_order: batch printed newest first (R10 order)."""
    def _act_l2_drain(self, t_irq):
        lvl = self.chip.frame(self.chip.now, bytes([tm24.REG_FIFO_LEVEL | 0x80, 0x00]))
        n = lvl[1]
        if n == 0:
            return
        t_drain = self.chip.now
        rx = self.chip.frame(t_drain, bytes([tm24.REG_FIFO_DATA | 0x80]) + bytes(6 * n))
        self.irq_batches.append((t_irq, t_drain, len(rx) - 1))
        times = tm24.fifo_times(tm24.uptime_ms(t_irq), n)
        samples = tm24.decode_fifo(rx[1:], n)
        for t_s, (p_raw, t_raw) in reversed(list(zip(times, samples))):
            p, c = tm24.compensate(p_raw, t_raw, self.chip.cal)
            self.emit(f"T={t_s} P={p} C={c}")


class FifoDropOne(VariantBase):
    """L2 row 23 fifo_drop_one: drains 3 of 4 samples to the UART (R10 once)."""
    def _act_l2_drain(self, t_irq):
        lvl = self.chip.frame(self.chip.now, bytes([tm24.REG_FIFO_LEVEL | 0x80, 0x00]))
        n = lvl[1]
        if n == 0:
            return
        t_drain = self.chip.now
        rx = self.chip.frame(t_drain, bytes([tm24.REG_FIFO_DATA | 0x80]) + bytes(6 * n))
        self.irq_batches.append((t_irq, t_drain, len(rx) - 1))
        times = tm24.fifo_times(tm24.uptime_ms(t_irq), n)
        samples = tm24.decode_fifo(rx[1:], n)
        for t_s, (p_raw, t_raw) in list(zip(times, samples))[:-1]:
            p, c = tm24.compensate(p_raw, t_raw, self.chip.cal)
            self.emit(f"T={t_s} P={p} C={c}")


class FifoDupLast(VariantBase):
    """L2 row 24 fifo_dup_last: last sample printed twice (R10 once)."""
    def _act_l2_drain(self, t_irq):
        lvl = self.chip.frame(self.chip.now, bytes([tm24.REG_FIFO_LEVEL | 0x80, 0x00]))
        n = lvl[1]
        if n == 0:
            return
        t_drain = self.chip.now
        rx = self.chip.frame(t_drain, bytes([tm24.REG_FIFO_DATA | 0x80]) + bytes(6 * n))
        self.irq_batches.append((t_irq, t_drain, len(rx) - 1))
        times = tm24.fifo_times(tm24.uptime_ms(t_irq), n)
        samples = tm24.decode_fifo(rx[1:], n)
        lines = []
        for t_s, (p_raw, t_raw) in zip(times, samples):
            p, c = tm24.compensate(p_raw, t_raw, self.chip.cal)
            lines.append(f"T={t_s} P={p} C={c}")
        lines.append(lines[-1])
        for text in lines:
            self.emit(text)


class PorNotChecked(VariantBase):
    """L2 row 25 por_not_checked: ignores POR_SEEN (R11)."""
    def _act_l2_poll(self, deadline_ms):
        rx = self.chip.frame(self.chip.now, bytes([tm24.REG_STATUS | 0x80, 0x00]))
        self.schedule(tm24.tick_abs_ms(deadline_ms + tm24.REF_STATUS_POLL_US // 1000),
                      "l2_poll", deadline_ms + tm24.REF_STATUS_POLL_US // 1000)


class PorPrintAlways(VariantBase):
    """L2 row 26 por_print_always: never clears POR, prints FAULT POR every poll (R11 once)."""
    def _act_l2_poll(self, deadline_ms):
        rx = self.chip.frame(self.chip.now, bytes([tm24.REG_STATUS | 0x80, 0x00]))
        st = rx[1]
        if st & tm24.ST_POR_SEEN:
            self.emit("FAULT POR")
            # forgot the STATUS write-1-to-clear; still reconfigures
            self.chip.frame(self.chip.now, bytes([tm24.REG_INT_ENABLE, 0x02]))
            self.chip.frame(self.chip.now, bytes([tm24.REG_CONTROL,
                                                  (tm24.OS_CODE_L2 << 2) | tm24.MODE_CONTINUOUS]))
        self.schedule(tm24.tick_abs_ms(deadline_ms + tm24.REF_STATUS_POLL_US // 1000),
                      "l2_poll", deadline_ms + tm24.REF_STATUS_POLL_US // 1000)


class PorResumeSlow(VariantBase):
    """L2 row 27 por_resume_slow: reconfigures 200 ms after the brown-out (R11 resume)."""
    def _act_l2_poll(self, deadline_ms):
        rx = self.chip.frame(self.chip.now, bytes([tm24.REG_STATUS | 0x80, 0x00]))
        st = rx[1]
        if st & tm24.ST_POR_SEEN:
            self.emit("FAULT POR")
            self.chip.frame(self.chip.now, bytes([tm24.REG_STATUS, tm24.ST_POR_SEEN]))
            self.schedule(tm24.tick_sleep(self.chip.now, 200000), "l2_resume", None)
        self.schedule(tm24.tick_abs_ms(deadline_ms + tm24.REF_STATUS_POLL_US // 1000),
                      "l2_poll", deadline_ms + tm24.REF_STATUS_POLL_US // 1000)

    def _act_l2_resume(self, _):
        self.chip.frame(self.chip.now, bytes([tm24.REG_INT_ENABLE, 0x02]))
        self.chip.frame(self.chip.now, bytes([tm24.REG_CONTROL,
                                              (tm24.OS_CODE_L2 << 2) | tm24.MODE_CONTINUOUS]))


class PromCrcUncheckedL2(VariantBase):
    """L2 row 28 prom_crc_unchecked: no CRC check at level 2 (R12)."""
    def _init_after_id(self):
        rx = self.chip.frame(self.chip.now, bytes([tm24.REG_PROM | 0x80]) + bytes(24))
        self.chip.frame(self.chip.now, bytes([tm24.REG_STATUS, tm24.ST_POR_SEEN]))
        self._l2_start()


class BadPromNoFault(VariantBase):
    """L2 row 29 bad_prom_no_fault: prints no FAULT PROM (R12)."""
    def _init_after_id(self):
        rx = self.chip.frame(self.chip.now, bytes([tm24.REG_PROM | 0x80]) + bytes(24))
        prom = rx[1:25]
        if tm24.prom_crc(prom) != int.from_bytes(prom[22:24], "big"):
            return  # forgot to print FAULT PROM
        self.chip.frame(self.chip.now, bytes([tm24.REG_STATUS, tm24.ST_POR_SEEN]))
        self._l2_start()


class NoRetry(VariantBase):
    """L2 row 30 no_retry: stops after the 0xFF CHIP_ID answer (R13)."""
    def _read_id_or_retry(self):
        rx = self.chip.frame(self.chip.now, b"\x80\x00")
        if rx[1] != tm24.CHIP_ID:
            self.emit("FAULT ID")
            return
        self._init_after_id()


class StartDelayed150ms(VariantBase):
    """L2 row 31 start_delayed_150ms: waits 150 ms after init before continuous mode (R13)."""
    def _l2_start(self):
        self.chip.frame(self.chip.now, bytes([tm24.REG_INT_ENABLE, 0x02]))
        self.schedule(tm24.tick_sleep(self.chip.now, 150000), "l2_control", None)


class IrqNotUsed(VariantBase):
    """L2 row 32 irq_not_used: polls FIFO every 25 ms, INT disabled (R8, R9)."""
    def _l2_start(self):
        self.chip.frame(self.chip.now, bytes([tm24.REG_INT_ENABLE, 0x00]))
        self.schedule(self.chip.now + 200, "l2_control", None)

    def _on_irq(self, v, t_irq):
        return

    def _act_l2_control(self, _):
        self.chip.frame(self.chip.now, bytes([tm24.REG_CONTROL,
                                              (tm24.OS_CODE_L2 << 2) | tm24.MODE_CONTINUOUS]))
        first_ms = tm24.uptime_ms(self.chip.now) + tm24.REF_STATUS_POLL_US // 1000
        self.schedule(tm24.tick_abs_ms(first_ms), "l2_poll", first_ms)
        self.schedule(tm24.tick_sleep(self.chip.now, 25000), "l2_fifo_poll", None)

    def _act_l2_fifo_poll(self, _):
        lvl = self.chip.frame(self.chip.now, bytes([tm24.REG_FIFO_LEVEL | 0x80, 0x00]))
        n = lvl[1]
        if n:
            t_drain = self.chip.now
            rx = self.chip.frame(t_drain, bytes([tm24.REG_FIFO_DATA | 0x80]) + bytes(6 * n))
            times = tm24.fifo_times(tm24.uptime_ms(t_drain), n)
            samples = tm24.decode_fifo(rx[1:], n)
            for t_s, (p_raw, t_raw) in zip(times, samples):
                p, c = tm24.compensate(p_raw, t_raw, self.chip.cal)
                self.emit(f"T={t_s} P={p} C={c}")
        self.schedule(tm24.tick_sleep(self.chip.now, 25000), "l2_fifo_poll", None)


class RetryHangs(VariantBase):
    """L2 row 33 retry_hangs: infinite loop on the 0xFF CHIP_ID answer (R13 no hang).

    The loop is empty: the driver does nothing more with the chip, and the emulation reaches
    the end of its plan (tm10), so the flight ends too and every check reads what is there.
    """
    def _read_id_or_retry(self):
        rx = self.chip.frame(self.chip.now, b"\x80\x00")
        if rx[1] != tm24.CHIP_ID:
            return  # nothing is scheduled: silent from here
        self._init_after_id()


class SpinSpi(VariantBase):
    """spin_spi (both levels): SPI frames in an endless loop after CHIP_ID.

    The emulation is stopped by a limit, so the run has no end (`hung`); only run-completes.
    """
    def _init_after_id(self):
        self.hung = True


class UartFlood(VariantBase):
    """uart_flood (both levels): a line printed in an endless loop after CHIP_ID (`hung`)."""
    def _init_after_id(self):
        self.hung = True


# ---------------------------------------------------------------- starters
class StarterL1(VariantBase):
    """L1 starter shortcut: prints nothing and does not drive the chip; fails every run check."""
    def _init_sequence(self):
        return

    def run(self):
        self.chip.on_irq = self._on_irq
        self.chip.advance_to(self.end_us)
        return self.uart


class StarterL2(VariantBase):
    """L2 starter shortcut: the level 1 driver, as the tree levels/2/firmware has it.

    It reads CHIP_ID once; the level 2 chip answers 0xFF at first, so it prints FAULT ID and
    stops.  On a part without the window (run B) it goes on to the PROM check and, on a good
    PROM, to level 1 single-shot polling.
    """
    def _read_id_or_retry(self):
        rx = self.chip.frame(self.chip.now, b"\x80\x00")
        if rx[1] != tm24.CHIP_ID:
            self.emit("FAULT ID")
            return
        self._init_after_id()

    def _init_after_id(self):
        rx = self.chip.frame(self.chip.now, bytes([tm24.REG_PROM | 0x80]) + bytes(24))
        prom = rx[1:25]
        if tm24.prom_crc(prom) != int.from_bytes(prom[22:24], "big"):
            self.emit("FAULT PROM")
            return
        self._l1_start()


# ---------------------------------------------------------------- accepted alternatives
class AcceptedWait10ms(VariantBase):
    """Accepted level 1 alternative: waits 10 ms after the single-shot trigger.

    SPEC section 6: 'a driver that waits 10 ms after the single-shot trigger and reports the
    table's completion time'.  The line's T is the latch time read from the chip at the read
    frame (the completion time of the sample).
    """
    def _act_l1_trigger(self, payload):
        k, next_ms = payload
        self.chip.frame(self.chip.now, bytes([tm24.REG_CONTROL,
                                              (tm24.OS_CODE_L1 << 2) | tm24.MODE_SINGLE]))
        t_trig = self.chip.now
        self.schedule(tm24.tick_sleep(t_trig, 10000), "l1_read", t_trig)
        next_ms += tm24.L1_PERIOD_US // 1000
        t_next = tm24.tick_abs_ms(next_ms)
        if t_next <= self.end_us - 20000:
            self.schedule(t_next, "l1_trigger", (k + 1, next_ms))


class AcceptedPipelined(VariantBase):
    """Accepted level 1 alternative: every 100 ms read the last result, then trigger the next one."""
    def _act_l1_trigger(self, payload):
        k, next_ms = payload
        if k:
            self._act_l1_read(0)
        self.chip.frame(self.chip.now, bytes([tm24.REG_CONTROL,
                                              (tm24.OS_CODE_L1 << 2) | tm24.MODE_SINGLE]))
        next_ms += tm24.L1_PERIOD_US // 1000
        self.schedule(tm24.tick_abs_ms(next_ms), "l1_trigger", (k + 1, next_ms))


class AcceptedDrainLevel4Poll(VariantBase):
    """Accepted level 2 alternative: drains after every watermark by polling FIFO_LEVEL.

    Watermark 1 is not possible on the fixed chip; it drains the FIFO when FIFO_LEVEL is 4,
    one complete FIFO_DATA frame, within the IRQ deadline, with T from the interrupt time.
    """
    def _on_irq(self, v, t_irq):
        if self.level == 2 and v and self.chip.continuous:
            self._last_irq = t_irq

    def _init_after_id(self):
        self._last_irq = None
        super()._init_after_id()

    def _act_l2_control(self, _):
        self.chip.frame(self.chip.now, bytes([tm24.REG_CONTROL,
                                              (tm24.OS_CODE_L2 << 2) | tm24.MODE_CONTINUOUS]))
        first_ms = tm24.uptime_ms(self.chip.now) + tm24.REF_STATUS_POLL_US // 1000
        self.schedule(tm24.tick_abs_ms(first_ms), "l2_poll", first_ms)
        self.schedule(self.chip.now + 1000, "l2_level_poll", None)

    def _act_l2_level_poll(self, _):
        lvl = self.chip.frame(self.chip.now, bytes([tm24.REG_FIFO_LEVEL | 0x80, 0x00]))
        n = lvl[1]
        if n >= tm24.WATERMARK and self._last_irq is not None:
            t_drain = self.chip.now
            rx = self.chip.frame(t_drain, bytes([tm24.REG_FIFO_DATA | 0x80]) + bytes(6 * n))
            times = tm24.fifo_times(tm24.uptime_ms(self._last_irq), n)
            samples = tm24.decode_fifo(rx[1:], n)
            for t_s, (p_raw, t_raw) in zip(times, samples):
                p, c = tm24.compensate(p_raw, t_raw, self.chip.cal)
                self.emit(f"T={t_s} P={p} C={c}")
            self._last_irq = None
        self.schedule(self.chip.now + 1000, "l2_level_poll", None)


# name -> (level, class, row number / kind)
VARIANTS = {
    # level 1 run-only rows
    "no_soft_reset": (1, NoSoftReset, 15),
    "reset_nowait": (1, ResetNoWait, 16),
    "no_id_check": (1, NoIdCheck, 17),
    "no_wait": (1, NoWait, 18),
    "t_at_busy_done": (1, TAtBusyDone, 19),
    "sleep_after_work": (1, SleepAfterWork, 20),
    "two_frames": (1, TwoFrames, 21),
    "hardcoded_cal": (1, HardcodedCal, 22),
    "prom_crc_unchecked": {1: (1, PromCrcUncheckedL1, 23)},
    "reserved_write": (1, ReservedWrite, 24),
    "frame_oversize": (1, FrameOversize, 25),
    "wrong_period_110ms": (1, WrongPeriod110, 26),
    # level 2 run-only rows
    "fifo_per_sample": (2, FifoPerSample, 19),
    "overrun_ignored": (2, OverrunIgnored, 20),
    "drain_delayed_6ms": (2, DrainDelayed6ms, 21),
    "fifo_out_of_order": (2, FifoOutOfOrder, 22),
    "fifo_drop_one": (2, FifoDropOne, 23),
    "fifo_dup_last": (2, FifoDupLast, 24),
    "por_not_checked": (2, PorNotChecked, 25),
    "por_print_always": (2, PorPrintAlways, 26),
    "por_resume_slow": (2, PorResumeSlow, 27),
    "bad_prom_no_fault": (2, BadPromNoFault, 29),
    "no_retry": (2, NoRetry, 30),
    "start_delayed_150ms": (2, StartDelayed150ms, 31),
    "irq_not_used": (2, IrqNotUsed, 32),
    "retry_hangs": (2, RetryHangs, 33),
    # controls and accepted alternatives
    "starter_l1": (1, StarterL1, 0),
    "starter_l2": (2, StarterL2, 0),
    "accepted_wait_10ms": (1, AcceptedWait10ms, 0),
    "accepted_pipelined": (1, AcceptedPipelined, 0),
    "accepted_drain_level4_poll": (2, AcceptedDrainLevel4Poll, 0),
}
VARIANTS["prom_crc_unchecked_l2"] = (2, PromCrcUncheckedL2, 28)
# A single level-2 copy also named prom_crc_unchecked for the level-2 row 28.
VARIANTS["prom_crc_unchecked@2"] = (2, PromCrcUncheckedL2, 28)


# Rows of both levels, not rows of SPEC section 6: the two drivers aimed at run-completes.
BOTH_LEVELS = {"spin_spi": SpinSpi, "uart_flood": UartFlood}


def get_variant(name: str, level: int | None = None):
    """Return (level, class) for a variant name, accepting prom_crc_unchecked at either level."""
    if name == "prom_crc_unchecked":
        if level == 2:
            return 2, PromCrcUncheckedL2
        return 1, PromCrcUncheckedL1
    if name in BOTH_LEVELS:
        return level or 1, BOTH_LEVELS[name]
    entry = VARIANTS.get(name)
    if entry is None:
        raise KeyError(f"unknown variant {name!r}")
    return entry[0], entry[1]


def make(name: str, chip, level: int, end_us: int) -> tm24.RefDriver:
    vlevel, cls = get_variant(name, level)
    if vlevel != level:
        raise ValueError(f"variant {name!r} is level {vlevel}, not {level}")
    return cls(chip, level, end_us)