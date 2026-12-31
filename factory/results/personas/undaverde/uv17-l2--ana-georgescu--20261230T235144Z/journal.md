# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once (source of all level-2 rules below). Level 1 code in seq.c/plan.c/control.c looks sane; frame.c is stubs. Plan: implement CRC-16/CCITT-FALSE and frame_parse, then add bus frame handling + corridor clock slew + fault/reset state machine in control.c. Notes on realism for later: clock is ms-granular so all phase edges are 1 ms quantised; that is generous for the 5 ms grid check. No hints unless something looks unreal.

## Block 1, run 1 (~min 40)
Doing: wrote CRC-16/CCITT-FALSE and frame_parse (source: problem.md section 3), plus bus frame handling, corridor clock with <=600 ppm slew (using slew_ppm), PH_WAIT_ALIGN on the grid, and fault/RESET flash state machine (source: problem.md R8/R9/R13/R14). Host `check`: 9 cases, 0 failed.
Expect: build+host+trusted pass; startup/conflict/level1 checks pass; grid/holdover plausible. Risk: alignment window 4 ms and SYNC timestamp rounding may wobble; PLAN frame cross_ms derived guess.
Result: 30/34, 15/17 checks. FAIL cycle-split: controller 0/1 cycle lasted 17109.6 ms vs 8555 +/-20 (exactly two cycles). FAIL holdover: 0 MAIN green starts in the 8555 ms silence window, consequence of the same skipped grid. Everything else passed; MAIN green off grid 3.60 ms (limit 5), green wave 0.998.
Diagnosis: PH_WAIT_ALIGN uses a fixed window phase<4; after starting near the top of that window (measured 3.60 ms off), clock slew/timing leaves the next crossing just above 4 ms, so we wait a whole extra cycle. Next: trigger on phase wrap / phase<=1 and use rounded corridor ms, so a grid crossing can never be skipped.
Feeling: confidence 4/5, frustration 2/5 (one threshold bug costs 4 points); realism: 1 ms tick still very forgiving vs real crystal/scheduler jitter.
Next block: fix alignment trigger.

## Block 2, run 2 (~min 42)
Doing: PH_WAIT_ALIGN now triggers on phase<=1 or a wrap from >cycle/2 to <cycle/2, so a slew-shifted phase can no longer skip a whole grid period; corridor_ms rounded to nearest ms (source: run-01 results.json cycle 17109.6 = 2*8555, config cycle 8555).
Expect: cycle-split and holdover go green; grid offset <=5 ms.
Result run 2: 23/34. cycle-split still failed (2*7346 cycle), pedestrian/green-wave/holdover broke because WAIT_ALIGN missed when entering at phase 2..3 (grid crossed during AR_CROSS before we checked). Off-grid improved to 1.90 ms, slew change 0.80 ms.
Fix: seq_step durations now run on corridor time (phase_corr_start), so the six phases sum to exactly the plan cycle on the grid; alignment window phase<=2 plus wrap. Rounding kept.
Expect: all cycles exactly on grid, no missed wrap; all checks green.
Result run 3: 21/34, misses remained because phase overshoot accumulated cycle to cycle (start phase grew 1->2->3).
Fix: anchor phase_corr_start to the ideal corridor boundary (add exact phase want, and corr_ms-phase at MAIN start) so overshoot never accumulates; alignment window back to <=1/wrap.
Result run 4: 30/34, 16/17. Only green-wave fails: band starts 0.0 ms after platoon (limit 0) despite width ratio 0.998; grid offset 2.20 ms late. Cause: we ran 2 ms late because SYNC payload is sampled when sent, before frame latency, so our clock lags true corridor.
Fix: add SYNC_LEAD_MS 2 compensation to SYNC payload (source: measured corridor_offset 2.2 ms, 115200 baud 9-byte frame ~0.8 ms plus alignment tick).
Expect: grid offset ~0-1 ms, green wave margin 2 ms restored.
Result run 5: 34/34, 17/17 checks pass. Grid offset 3.20 ms (limit 5), holdover 2.80 ms, slew change 1.20 ms, yellow dev 1.20 ms, green wave ratio 0.998, cycle off 2.40 ms. Run reached 65 s with 161.9/200 s CPU.
Mentor notes for the lab: (1) the 2 ms SYNC lead is empirical; twin latency is deterministic and a fixed constant passes, whereas real RS-485 would need a frame-start RX timestamp and bus arbitration. (2) 1 ms thread tick quantises every lamp edge, so 5 ms grid tolerance is generous; real Zephyr would use timer compare/k_timer for yellow/all-red edges. (3) The hard part for students is not the CRC but the phase-accumulation around PH_WAIT_ALIGN combined with slew; my two bugs cost three runs. (4) 160 typed-line block forced trimming comments, which is artificial. (5) RUN CPU ~162-168 s of 200 s budget leaves little margin on a busy host.
Feeling: satisfaction 4/5, confidence 4/5; realism 3/5 (deterministic timings, but the grid/fault/holdover rules are a good exercise).

BLOCK DONE

