# SPEC-DELTA hc04: where the twin differs from the host model

Old sentences are from `SPEC.md` (the hub's, sections 2, 3 and 8). New sentences are what
build step 1 in `trusted/renode/SolarPlant.cs` does. Log lines are from the flown runs
named beside them. Which side is wrong against SPEC sections 2 and 3 is said for each.

## 1. The 1 ms callback (section 2 table, section 8 first risk)

- Old (SPEC section 2, plant step): "plant step | 20 us inside a 1 ms callback"; section 8:
  "the plant in a 1 ms callback".
- New: the plant keeps the same 20 us grid and catches up at an ADC conversion start, at a
  duty or enable change, and on one timer every 100 ms; there is no 1 ms callback (D2).
- Log lines: the host model's rows are `BIN` every 10 ms in the same fields; a twin run has
  the same 3000 `BIN`, 300 `STAMP`, `MODEL`, `EV`, `END` and the same harvest in every
  judged window (p3/p4: reference twin 0.996404 vs host 0.996407 in 3.000..5.051 s,
  worst difference 0.000003; lean twin 0.995163 vs host 0.995654, difference 0.000491).
- Side wrong: neither against sections 2 and 3. Section 2's "20 us inside a 1 ms callback"
  is the host bench's implementation, not a requirement on the twin; section 3's windows
  and limits hold on the twin (the same failed checks on every row flown).

## 2. The first millisecond (section 2 board start, section 3 R2/R6)

- Old (SPEC section 2): the firmware's board is called at t = 0 with the run's first
  millisecond; there is no boot time in the host model.
- New: Zephyr boots to `main` at 130 us and the first duty/enable write is at 130..513 us;
  the host model writes duty 500 and enable 1 at t = 0.
- Log lines: p4 `refA-s1` `OUT 130 0 1`, `OUT 513 1 0`, `BIN 0 0.352311194 0.524611235 ...`
  against the host `0.370563 J` (`BIN 0` 4.93 % lower); p3/p4 `leanA` `BIN 0 0.365622193`
  (1.33 % lower); `silentA` `BIN 0 4.08045198E-09` against host silent also 0 (same).
  From 3 s (level 1) every window harvest is within 0.05 % of the host model; battery
  voltage in `BIN 0` differs by 0.185 % (policy) and the largest battery voltage difference
  over the run is 0.848 % (lean) and 0.935 % (lean run B).
- Side wrong: the host model's tick 0 assumes a firmware that writes at t = 0; a real
  board (and the twin) boots first. Neither violates R2 (windows open 3 s or 2 s after a
  change) or R6 (faults start at 6 s or later, 200 ms limit).

## 3. Sensing time and noise (section 2 "ADC: value fed at conversion start", R1/R2)

- Old (SPEC section 2): the host `Board` is read once a millisecond with noise drawn once a
  millisecond.
- New: the three values are quantised and fed at the CR2 SWSTART write; the same noise
  generator is consumed at each conversion (one sequence a millisecond for policy, two back
  to back every 10 ms for lean).
- Log lines: p4 `refA-s1` and `leanA` have no `BIN` where energy differs by >1 % after
  `BIN 0` except the boot bin; maximum power differs nowhere (0.000 %), battery voltage by
  0.185 % (policy) and 0.848 % (lean) at most. `OUT` lines carry microseconds where the
  host tuples carry milliseconds: p4 `OUT 130 0 1` = 0 ms.
- Side wrong: the twin is right against section 2 ("value fed at conversion start"); the
  host model is the idealisation.

## 4. A sweep of 7 ms points (section 8 first risk; section 2 ADC at conversion start)

- Old (SPEC section 8): "a sweep point is 7 ms and one plant tick of delay is a seventh of
  it"; the host model's `designs.c` reads the board once a millisecond and changes duty at
  a tick boundary.
- New: the twin's policy sweep runs the same 48 points; the point boundary is at the same
  1 ms ticks (first point 40 ms, then 7 ms), the ADC sequence is sampled at 5 and 6 ms
  into each point, and the duty write lands about 0.3 ms after the boundary (the ADC
  sequence time). Trace `p7 traceS-s1` (`console.log`): `SWSWITCH k=40 ... idx=1 duty=20`,
  `k=47`, `k=54` ... `k=362 duty=940`, `k=369`; samples at `k=38,39` and then `k=45,46`
  (5 and 6 ms after the boundary). The mean power read at each of the 48 points against
  the host model's same draw and same sweep (instrumented copy of `designs.c` in scratch,
  not changed in trusted/model): largest difference 14 mW at duty 460 (13466 vs 13452,
  0.10 %), every point within 1 %; the reference harvest in judged windows is within
  0.0005 of the host on draws 1..3 (level 2: twin 0.989298/0.991891/0.992265 against host
  0.989308/0.991900/0.992292), and `lean` with its 7 ms sweep passes all three draws.
- Side wrong: neither against sections 2 and 3; section 8's worry that a 7 ms point
  could lose more than 1 % is answered no (the largest window loss is 0.0014 points,
  and the 0.3 ms shift of the duty write is inside the 5 ms settle).

## 5. Reset (section 2 one machine; section 3 R9)

- Old: the host model has no reset of the processor.
- New (D8): a reset keeps the plant's state and sets duty and enable to 0 with the pins;
  one `emulation RunFor` in whole 100 us quanta.
- Log lines: no flown reset row in step 1; the script and model tests hold this
  (`tests/test_gen_resc.py`).
- Side wrong: neither; SPEC section 2 says nothing about reset, section 3's R9 is the
  30 s end (`END 30000` in every flown log).
