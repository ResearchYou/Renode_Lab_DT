# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md and DATASHEET.md once, plus tm24.h/tm24_regs.h and the starter. The spec is clear and the datasheet is self-consistent, but two things stand out as realism concerns: a soft reset needs 2.8 ms of total bus silence (real chips usually need a reset *pulse* or a status-ready poll, and 200 ms PROM-load startup before reads return 0x24 is unusually long), and the OS8 conversion time is stated as 4.1 ms while the tick is 0.5 ms, so sleeping 5 ms is the sane approach.

Plan:
- CRC-16/CCITT-FALSE over 22 bytes, init 0xFFFF, poly 0x1021, no reflect/xor.
- Compensation with int64_t intermediates, arithmetic right shifts.
- Driver: soft reset, wait 3 ms, poll CHIP_ID (up to ~300 ms) because of the power-on loading window; issue a second reset once the chip answers so an accepted soft reset is guaranteed; then read ID, read 24-byte PROM in one 25-byte frame, check CRC, decode C1..C10. Bad CRC -> `FAULT PROM`, no config writes.
- Sampling: absolute 100 ms schedule (no drift), write CONTROL = MODE_SINGLE | OS_8<<2 = 0x0D, sleep 5 ms (>4.1 ms), read 6 raw bytes from 0x10 in one 7-byte frame, stamp uptime after the read, compensate, print `T=%d P=%d C=%d`.
- Reserved-register and command bit 6 hygiene: all addresses masked/valid, read cmds OR 0x80 only.

No hints needed unless the twin disagrees with the datasheet.

## Block 1, run 1 (~min 3)
Did: wrote the full level-1 driver; host `check` passed all vectors, then ran the twin.
Result: PASS, 18/18 points, all 12 checks green. Reset frame 1, ID frame 2 at 3.5 ms, PROM frame 5 at 7.0 ms (25 bytes), 99 lines, P/C exact, worst T error 502 us, no BUSY_READ, no protocol violations, run B printed one `FAULT PROM` at 7004 us with no T= line and no writes after PROM.
Feeling: confidence 5/5, satisfaction 4/5. The task is clean and well specified.
Mentor notes / realism issues:
- The spec says "up to 200 ms" power-on loading, but in this seed the chip answered 0x24 at 3.5 ms, so a student who polls ID immediately sees no problem. The second soft reset was defensive and accepted. If a slower power-on were drawn, a naive driver that checks ID once and prints FAULT ID would fail intermittently — worth warning students.
- `tm24_sleep_us` rounds up to the 0.5 ms tick; my 5 ms wait gave a worst trigger->raw wait of 5.5 ms vs the 4.1 ms conversion. A student using `sleep_us(4100)` would land at 4.5 ms and still pass here, but it's a thin margin to teach.
- The first sample is at ~105 ms, so a 10 s run yields 99 lines; the check threshold is >=75, which is forgiving. Good.
- The 100 ms schedule with `tm24_sleep_until_ms` shows 37 us period deviation in the log; absolute scheduling is the thing students most often miss (using `sleep_us(100000)` drifts). Good teaching point.
- Datasheet formatting is clear; worked example for compensation was very useful. The C shifts of negative values are implementation-defined in standard C but arithmetic on GCC/arm-none-eabi; worth a footnote for portability purists.
- I took 0 hints and 1 run; total session time charged so far ~31 min (typing pace overshoot cost extra). Character solved it.

