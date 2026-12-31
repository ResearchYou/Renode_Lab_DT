# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading: problem.md, firmware/src/*.c, include/corridor.h, tests/test_pure.c, renode/README.md.
I am taking the level 3 lab. The level 2 files work; only plan_decode in frame.c is empty.

Abbreviations/terms in problem.md that are not defined here (I note them):
- CRC / CRC-16/CCITT-FALSE: never explained. frame.c already implements crc16_ccitt_false and the worked frames have a 2-byte field at the end; I will trust the given code and check the worked example.
- R1..R10, R13, R14: the statement says "All rules of levels 1 and 2 still hold" and gives only a one-sentence summary, not the numbered text. I have to work from the summary and from the level 2 code.
- SYNC/PLAN/PREEMPT/RELEASE/RESET are in the table; "u32", "u16", "u8" are C integer widths; "payload" is the bytes after the len byte.
- "MAIN" and "CROSS" are the two conflicting directions (not spelled out, but clear from lamps LAMP_MAIN_* / LAMP_CROSS_*).
- "preemption" is explained in the intro as giving one direction green for an emergency vehicle.
- "bench milliseconds" and "ten times faster than the street" are clear.
- Board/emulator: Renode is only mentioned; the README says nothing about its scripts.

### Maths for section 3 (plan_decode)
Payload is 12 bytes, big-endian:
  bytes 0..1: cycle_ms   = (b0<<8)|b1
  bytes 2..3: main_ms    = (b2<<8)|b3
  bytes 4..11: offsets 0..3, each two bytes big-endian.
The other side green is what remains after one MAIN green, two yellows of 300 ms and
two all-red of 100 ms:
  cross_ms = cycle_ms - main_ms - 2*300 - 2*100 = cycle_ms - main_ms - 800.
Error conditions per statement: type != PLAN, len != 12, or main_ms >= cycle_ms -> return < 0.
Check with the worked example (cycle 8000, MAIN 3000): cross = 8000 - 3000 - 800 = 4200,
which matches test_pure.c (cross 4200). Offsets 0, 1850, 3700, 5550 match bytes 07 3a,
0e 74, 15 ae.
Also the worked frame in problem.md for offsets 0, 1798, 3598, 5398: hex 07 06 = 1798,
0e 0e = 3598, 15 16 = 5398. Good.

Plan for this block: write plan_decode, then run `check` to see the host tests.
After that, start on R11 (PLAN) and R12 (PREEMPT) in control.c.

## Block 1, after check (~min 15)
Doing: wrote plan_decode in frame.c: reject type != PLAN or len != 12 or main >= cycle,
read cycle/main/offsets big-endian, cross = cycle - main - 800.
Expect: the one failing host test (plan_decode example) goes green.
Result: `check` says "tests: 10 cases, 0 failed". Good.
Feeling: confidence 4/5 on plan_decode, frustration 2/5. The arithmetic is clear, the C
plumbing is small. I am less sure about the control loop for R11/R12.
Next block: handle PLAN, PREEMPT, RELEASE frames in control.c and the state machine.
Open wording questions I will have to decide:
- "within two new cycles of the PLAN frame": the text says "Two cycles is one to reach the
  boundary and one to get on the grid", so I will wait for the next cycle boundary
  (after AR_CROSS) and then align to the new grid.
- Should RESET restore the boot plan and cancel a preemption? I think yes, it is a reset.
- How long must the preempted green last before RELEASE -> yellow? It is a vehicle green,
  so at least 1000 ms (I will use CUT_GREEN_MS = 1300 like the rest of the code).
- seq_aspects has no explicit PH_AR_MAIN case; it falls to default all-red + PED_R, fine.
BLOCK DONE

## Block 2, before run 1 (~min 33)
Doing: added PLAN/PREEMPT/RELEASE handling and a preemption/plan-change state machine to
control.c. PLAN is stored and applied only after AR_CROSS (cycle boundary), then WAIT_ALIGN
waits for the new plan's next_grid. PREEMPT lets a running pedestrian phase and min green
(1300 ms) finish, then yellow/all-red, then PH_PREEMPT_G with preempt_group; RELEASE waits
for min green then yellow/all-red then WAIT_ALIGN to get back on the grid. RESET restores
the boot plan and clears preemption. I also guard ped starting while preempt is pending and
pass preempt_group to seq_aspects. I had to shorten two lines to fit the 60-line block
allowance (57 typed).
Expect: build ok; preemption and plan-change checks start passing; maybe some timing detail
is wrong on the first try.
Feeling: confidence 3/5, frustration 2/5 (the 60-line typing limit pushed me to compress code).
Next: read the report in priority order (build, host-tests, run-completes, conflicts, ...).

## Block 2, after run 1 (~min 38 into block; session ~min 58)
Doing: ran `run-twin` on the new control.c.
Expect: build ok, maybe one of plan-change/preemption fails on timing.
Result: PASS, 39 of 39 points, 19/19 checks, 17/17 task checks. Host pure tests 85/85.
Preemption green after 944 ms (limit 2500), back after 0.516 cycles; new plan after 0.475
of two cycles; all level 1/2 checks still pass. Simulation reached 90 s of 90 s.
Feeling: confidence 5/5, relief 5/5. I expected at least one timing bug.
Next: session passed, write feedback.json and stop.