# qt02: predictions, written before any pod of this task

**Q1** (share of samples at which the CPU is read as waiting for an interrupt; hoped: Renode's
Cortex-M object has a sleeping or halted property that is set in WFI).
- smoke firmware asleep: 99 to 100 % of 300
- `k_yield` spinner before its cut (3 virtual s with the halt off): 0 %
- `main` in `for(;;);`, work from interrupts and the work queue: 0 to 1 %

**Q2** The given `meter_start()` sleeps to a tick edge: edge to `START` write 1 to 10 us (ticking and
tickless). The level 2 log holds every line kind of the spec except `CUT` and `OVF`; `evaluate`
voids nothing.

**Reference, worst value over seeds 1..20 and 50001..50020**

| Quantity | L1 | L2 |
|---|---:|---:|
| answer latency, us | 35 | 45 |
| read after its grid instant, us | 20 | 90 |
| read before its grid instant, us | 295 | 0 |
| idle, instr/s | 308 000 | 4 500 |
| busiest 100 ms, instr | 48 000 | 19 000 |
| instructions a pulse in a burst | | 350 |

**Typed lines** (`pace.py`): level 1 from stubs 115, level 2 from level 1 15.

**Runs:** 80 of 80 reference runs pass every check at the first flight.

**Wrong firmwares:** sleeps-forever starter fails every check but `run-completes`; `relative_sleep`
fails `temp-grid` only; `tickless_not_enabled` (level 2) fails `idle-cost` only.

**Costs:** a real answer 4 500 instructions beside the smoke's 2 666 to 2 915 (less 7 bytes); the
second, empty pulse read of a deferred design 8 us after the first.
