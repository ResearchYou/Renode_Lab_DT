# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read the whole problem and the level-1 sources once. Level 1 loop is clean: 1 ms tick on uptime, pure functions in seq/plan. Level 2 needs: CRC/parser in frame.c, bus filtering in control.c, disciplined corridor clock for R9/R10/R13, and fault latch + RESET restart for R14.

Design notes:
- Keep one timebase for the traffic plan: a virtual corridor clock `vc_ms` advanced every tick at +ppm rate. Phase starts are then just corridor_phase == 0, no all-red trimming needed.
- Estimate the crystal error from SYNC samples with a least-squares slope over all valid SYNCs, clamp correction to +/-600 ppm, and snap vc to the received corridor time (elapsed to processing tick) on each SYNC. Holdover then free-runs at the learned ppm, which should stay well inside 5 ms.
- Frame RX: bytes are framed by header length + CRC, with a receive-gap flush for corrupted length bytes.
- R14: latch on fault level 1, 50 ms yellow flash, ignore fault clearing, only valid RESET addressed to node or broadcast clears and restarts startup flash.
- Realism note for mentors: the twin's SYNC timestamps appear integer-ms and frames "arrive together"; crystal is 150-300 ppm. A 200 ppm/ms proportional `slew_ppm` alone would leave 1.5 ms steady phase error and noisy rate; regression is straightforward in real firmware too.

Plan: write frame.c, then control.c, host `check`, then one twin run.

## Block 1, check (~min 18)
Doing: wrote frame.c (CCITT-FALSE CRC + frame_parse length/CRC checks) and plan_decode in plan.c.
I first replaced control.c with a full level-2 loop too, but the harness counted 254 typed lines for this block (above the 160-line allowance), so I reverted control.c to the starter and will retype a compact version next block.
Result: `check` -> tests: 9 cases, 0 failed. Host suite green, CRC 0x29B1 confirmed.
Feeling: confidence 4/5. Annoyed at myself for typing the whole control file in one block; the harness message was clear about the allowance. Tooling note for the lab: typing-left was useful, I should check it before writing a big file.
Next: compact level-2 control.c under the block allowance, then run-twin once and read the failures carefully.

BLOCK DONE

## Block 2, before run 1 (~min 60)
Doing: retyped level-2 control.c compactly (159 typed lines, right at the allowance; the block will cost ~40 min of session time). Structure: vc_ms clock advanced each ms at learned ppm; SYNC bytes assembled by length with gap flush, valid frame CRC and address checked, SYNC updates least-squares slope and snaps vc; RESET clears fault and restarts startup; fault line level 1 latches 50 ms yellow flash; plan phase derived from corridor_phase; pedestrian logic kept from level 1.
Expect: build and host tests pass; likely issues to look for in report: first-run phase error/latency, bus frame timing/gap, fault/reset timing, pedestrian timing.
Feeling: confidence 3/5, slightly rushed because the big file ate the block budget.
Next: run-twin once, read results.json / report.

## Block 2, after run 1 (~min 60)
Doing: ran the twin with the compact level-2 control loop (first run, seed 1647644684).
Result: 34/34 points, all 17 checks pass. Notable numbers: MAIN green off grid by 0.84 ms (limit 5), cycle-length change 1.60 ms (limit 6), green-wave band 0.999 of MAIN green, silence error 0.80 ms, fail-safe flash 0.7 ms after fault, 80/80 host tests, 0 build warnings. Startup all-red is 2580 ms because the first MAIN green waits for the corridor grid, which the level-2 rule allows.
Feeling: confidence 5/5. The regression slope on SYNC samples plus re-anchoring on every SYNC did exactly what I wanted: no integral wind-up, clean holdover, tiny phase error.
Mentor notes / realism:
- The starter makes the twin's clock jitter and SYNC latency very tame (integer-ms timestamps, frames arrive as a burst with no UART byte-time spread). Real RS-485 would have byte arrival spread, propagation delay and occasional frame collisions; my gap-based frame flush (5 ms) would need tuning against real timing.
- A 200 ppm/ms proportional `slew_ppm` alone leaves ~1.5 ms steady error at 300 ppm and jitters the cycle; students who only use it with a 1 s SYNC will likely still pass the 5 ms limit but see larger slew-limit numbers. Worth explaining why estimating crystal rate is cleaner for R13 holdover.
- Biggest student traps: framing a burst with corrupted length byte (gap flush), latching the fault against the line clearing, and RESET filtering (CRC + address). Also all-red may need to wait for the grid at startup; the starter's 500 ms all-red makes that easy to miss.
- Good scenario: checks gave clear limits, one run was enough after a careful read. No hints taken.
Next: session solved; write feedback.

BLOCK DONE