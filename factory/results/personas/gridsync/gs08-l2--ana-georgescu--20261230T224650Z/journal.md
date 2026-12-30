# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once, renode/README.md, then the firmware: pmu.c, exchange.c, ptp_msg.c, and the five level-2 stubs. This is a PTP servo with late-message filtering, BMCA, holdover and HOLDOVER quality.

Plan:
- BMCA ordered compare + master table with a 1.5 s timeout (tolerates one lost Announce = 1.0 s gap, reports loss well before 2.5 s).
- Filter: separate 5-sample median on `ms` and on `sm`. Waiting only inflates one direction; at most 2 of any 8 per direction wait, so a 5-window median always has 3 clean samples. Window 5 adds 2 samples of lag, so I will lower the PI gains from the level-1 2.8/s to avoid the swing the brief warns about. `offset = (ms - sm)/2 - asymmetry` per the glossary and the sample test.
- Holdover: hold the learned integral (crystal error), not the noisy last proportional rate.
- Quality: HOLDOVER only if it had been LOCKED, else UNSYNC; on master return re-qualify (UNSYNC until 8 good offsets again, honest flag).

Realism note: the given pmu.c only calls servo_hold/quality_lost on the transition wake, not every 0.1 s while lost as the brief says; their return values are latched into the hardware so it should still work.
Next: write state.h and the four source files, then run `check`.

## Block 1, check 1 (~min 10)
Changed: implemented BMCA/table (1.5 s timeout), per-direction 5-sample median filter with minus asymmetry, holdover = integral, HOLDOVER quality only after LOCKED, lowered Kp to 1.4/s. Native sample tests pass 0 failed.
Expect: full twin run builds; uncertain about the reduced gain's settle time and whether 1.5 s master timeout is accepted by the grader.
Next: run-twin.

## Block 1, run 1 (~min 29)
Result: all 31 checks passed, 115/115 host cases. Quiet 0.052 us, thermal 0.203 us, congestion 0.203 us, holdover worst 0.985 us, LOCKED 100%. Only tight margin: recovery slowest 4.10 s of 5 s on pmu2.
Feeling: confidence 4/5. First try passes, but I do not like a 0.9 s margin on recovery.
Analysis: Kp=1.4/s with Ki=2/s^2 and the median's 2-sample lag puts the discrete slow pole around 0.97, hence ~4 s settling after holdover. Kp=2.0/s gives better phase margin (delay 0.25 s, PM ~34 deg) and a faster dominant pole; max rate correction on a 1 us return is only ~2 ppm, far under 50 ppm.
Change: KP_X10 14 -> 20. Expect recovery ~2-3 s, no new ringing.
Next: run-twin.

## Block 1, run 2 (~min 33)
Result: 31/31 checks pass again, new seed. Recovery improved 4.10 -> 2.36 s, acquire 10.44 -> 6.90 s, holdover worst 465 ns, quiet 50 ns, thermal 185 ns, congestion 144 ns, no-step max rate error 1.09 ppm. Host 115/115.
Mentor notes for the lab:
- The brief says servo_hold/quality_lost are called ~10x/s while lost, but given pmu.c only calls them on the transition wake; works because the hardware latches quality/rate, but students reading pmu.c will be confused.
- Median lag is the main servo trap; a 5-sample per-direction median with Kp=2.0/s, Ki=2/s^2 is stable, while Kp=1.4/s is sluggish and level-1 Kp=2.8/s is noisy near the delay limit.
- Separate medians of ms and sm are stronger than a median of the raw offset when both directions can independently be late; students may not see this and may still pass with a combined median.
- Renode reports 1.585 s for HOLDOVER start, consistent with the 1.5 s table timeout; comfortable margin under 2.5 s.
Feeling: confidence 5/5, satisfied, realistic enough; the emulated clock behaves plausibly.
Session solved; no hints used. BLOCK DONE