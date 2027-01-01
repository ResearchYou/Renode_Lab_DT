# Journal of Ana Georgescu

## Block 1, start (min 0)
Read the statement and starter. The pure functions look right already (conflict by owned bits, points need from T1/T2 membership and route parity, admits checks owned bits, aspect checks admits + needed detection). The starter is level 1: whole-route release on raw `free`, no cancel, no 1 s free rule, no already-set / point-driven refusal.

Design (all in raillock.c, keep harness files untouched):
- Per-section `free_since` timestamp, reset on any occupied reading; a circuit is "settled free" only after 1 s unbroken. Boot-free starts at 0 so it settles at 1 s.
- Acceptance uses settled mask (and still raw for aspect/drive/approach, per R6 note).
- Cancel: always answer accepted. If route IDLE/PASSED/CANCELLED, nothing. If approach reads occupied, enter CANCELLED with cancel_at; signal red because state != PROVED; lock held 8.25 s; if train enters first section -> PASSED and release behind it under R6; if not, give back at lock end. No train in approach -> give back at once.
- Release in PASSED: near section when seen + settled free + far section occupied; far section when seen + settled free; clear when held==0.
- Refusals: route not IDLE, point drive currently on, not settled-free, or held by another route.

Typing well under my pace. `check`: 24 passed, 0 failed. Next: run the twin.

## Block 1, run 1 (~min 21)
Doing: first twin run of the full level 2 changes (settled-free timer, section release, cancel lock, refusal guards).
Expect: build/host-tests/trusted-inputs green, and hopefully answers, points, aspect, lock, release, grant, safety, debounce, cancel all green. Not sure about every timing edge (cancel 8.25 s window, release 1.0-1.5 s).
Result: 30/30, all 13 checks green on the first run. Seed 2146880986. CPU 33.2 s of 150 s budget, virtual 122 s, wall 33.5 s. Timing margins I used: 10 ms look, 6.05 s failed, 8.25 s cancel lock, 1.0 s settled-free (release lands ~1.01-1.25 s after the real edge).
Feeling: confidence 5/5, frustration 1/5. Clean lab, no surprises in the starter; the spec is long but self-consistent.

Mentor notes (realism / what students will struggle with):
- The 10 ms polling loop with k_msleep is fine in the twin but on a real nRF91/nRF52 I'd use k_timer/k_work or GPIO interrupts for the desk and track circuits; 100 Hz polling is wasteful, and the busy limit is generous (0.3 %).
- R6's split between raw circuit (aspect, drive, approach) and 1 s settled circuit (accept, release) is the main trap. Also the "next section occupied" condition on the near section; without it an early long flicker could release T1.
- Cancel is conditional on the approach reading at the cancel instant only: train past braking point runs past red and then releases under R6 without waiting 8 s; train stopped waits out the 8 s lock and the route is given back at lock end. Easy to get wrong by always holding 8 s.
- Twin abstraction gaps: point travel is one clean 1.5-3 s move with detection 0,0 then 1; no relay timing, contact bounce, machine current or broken-wire distinction. Direction is applied by rl_drive before drive in the harness, which is correct for real hardware but hides a real safety detail students should learn.
- Pure functions were already correct in the starter; no work needed there.

Session passed 30/30 in one run.
BLOCK DONE