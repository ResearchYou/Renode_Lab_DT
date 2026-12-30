# Journal of Ana Georgescu

## Block 1, start (~min 5)
Read problem.md completely once and the three stub modules plus main.c/obc_modules.h.
Notes for mentors: the starter's level 1 modules are clean; the bench gives `eclipse_entry_ds`
in 0.1 s and power in 0.1 W, and the planner is asked to compute an energy balance on a
compressed orbit. No hints needed; the contract is spelled out.

Plan: implement all three level 2 modules in one pass.
- planner: predict charge at eclipse entry with payload off, reserve 20 pts, 2-pt hysteresis.
  Gain per (0.1 W * 0.1 s) = 0.01*0.1*110/3600/8*100 = 0.0038194 points.
- record: write both copies with max valid generation + 1, crc over the 12 preceding bytes,
  load higher valid generation (A on tie).
- fault: 3 consecutive eps_new > 40 -> payload_off 2000 ms; rate silence >=500 ms while ADCS
  on -> adcs_off 1000 ms with fresh grace on release.

Expect: host suite passes; bench energy/latch-up/adcs checks are the real question.

## Block 1, run 1 (~min 16)
Doing: wrote planner.c, record.c, fault.c.
Expect: build + native-tests green, most bench checks green; possible tuning of reserve or
ADCS timing if the bench disagrees.

## Block 1, run 1 result (~min 22)
Result: all 16 checks pass, 34/34 points, first try. R11 worst 58.5 % (limit 44),
R12 yield 65.9 % of best (limit 30), latch-up response 36 ms, ADCS recovery 537 ms,
R13 survival 1020 ms. Host suite 104/104. Seed 12284586.
Feeling: confidence 5/5, satisfaction high; no hints used.

Mentor notes / realism issues:
- The scenario is well specified and the margins are generous with the reference reserve
  (20 points, predicted-with-payload-off planner). Students will mostly lose time on:
  the compressed-orbit unit conversions (0.1 W * 0.1 s and 110 Ws per bench second),
  the two-copies-before-packet rule (they will write A then B and hit the cut bug), and
  forgetting that the record must hold the *next* sequence count before the packet leaves.
- Hardware realism: a real OBC would not usually save a 16-byte record to MRAM before every
  1 Hz HK packet (wear/endurance, ~10^6 cycles is okay for a bench but not a year in orbit);
  a real latch-up protector would be a hardware current limiter/fuse, not firmware polling
  at 100 ms; and the +-1 % gauge bias plus 0.5 % report step is realistic, but the 46 % floor
  with a 4-6 % load tolerance makes the 20-point reserve necessary, which the statement
  explains honestly.
- The ADCS silence rule (switch off after 500 ms, hold 1 s) is a plausible watchdog, but
  on real hardware the board would report its own health; here firmware infers silence from
  the CAN rate stream, which is a bit artificial.
- Renode compresses time 110x, so CPU soft-float planner math at 20 Hz is fine; on a real
  nRF52 I would still use integer/fixed point to avoid FPU wakeups.

Done. All checks green; no further changes needed.

