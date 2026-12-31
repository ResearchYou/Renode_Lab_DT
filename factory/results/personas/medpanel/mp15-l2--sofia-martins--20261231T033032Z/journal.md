# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading: problem/problem.md all 284 lines, renode/README.md, and all firmware headers/sources (source: workspace files). I am taking the lab in English; I had to re-read several sentences.

What I understand (terms table, source: problem.md "Terms"):
- Four conditions: 0 occlusion (pressure high, trip 450, clear 400, H), 1 air (air high, trip 70, clear 40, H), 2 reservoir (reservoir low, trip 30, clear 45, M), 3 battery (battery low, trip 15, clear 25, L).
- Hysteresis: for a high condition, raw_high is true if v >= 450, false if v <= 400, and keeps the previous raw state in the band 400 < v < 450. For a low condition, raw_low is true if v <= 30, false if v >= 45, keeps previous state in 30 < v < 45. (I wrote this out as a piecewise function first.)
- Then a 100 ms qualification: active changes only after the hysteresis raw value has been constant for 100 ms; onset sets latch; acknowledge clears all latches; annunciated = active OR latch.

Ambiguities / things I noticed:
- mp_pure.h and medpanel.h mention "SPEC section 7", but there is no SPEC file in the workspace; I use problem.md as the statement.
- mp_io.c header comment says "buzzer/lamp outputs PB0/PB1", while renode/README.md and the board overlay say PB5/PB6. Since I call mp_buzzer/mp_lamp, I hope the overlay (PB5/PB6) is what the plant reads.
- "hover-off while off, hover-on after acknowledge" in the definition of hover is not obvious at first; I think hover-off means the value rises into the band while the condition is still off, and hover-on means it falls into the band while active and was acknowledged.
- "latch: ... acknowledged" wording: acknowledge clears every latch, even for conditions that are still active (active keeps it annunciated, latch clears).

Plan (in small steps because 30 lines per block):
1. Block 1: alarm state variables, clear thresholds helper, initialise state.
2. Block 2: key handling (ack/silence), 100 ms qualification and latch in loop.
3. Block 3: buzzer pattern, lamp, silence expiry. Then build/run.

## Block 1, end (~min 20)
Doing: added state arrays (cond_raw, cond_active, cond_latch, cond_since), silence deadline, annunciated flag, cond_hyst() with the clear thresholds, and state init in mp_app().
Expect: no behaviour change yet (loop still uses raw mp_alarm_true flags); should still compile.
Feeling: confidence 3/5 (maths clear), frustration 2/5 (wording around hover and SPEC reference).
Next: key handling and qualification loop.
BLOCK DONE

## Block 2, start (~min 20)
Doing: in on_key() I will handle acknowledge (key 1 press clears all cond_latch) and silence (key 0 press, only if annunciated_any, sets silence_until_us = now + 2000000). I will replace the raw flag table in mp_app() with the 100 ms qualification: raw hysteresis changes reset cond_since; after >= 100000 us active takes the raw value and onset sets latch; flags[c] = active OR latch; annunciated_any = (idx >= 0).
Expect: still no visible level-2 output (buzzer/lamp not driven yet), but row 1 should now show announced conditions with hysteresis and latch.
Feeling: confidence 3/5, a little worried about the order of process_inputs() vs annunciated_any (silence press uses the previous loop's annunciated flag, at most 10 ms old).
Next: buzzer pattern, lamp, silence expiry, then run-twin.

## Block 2, end (~min 40)
Doing: wrote the on_key changes and the qualification/latch loop as planned (23 typed lines this block).
Expect: row 1 now reflects annunciated = active or latch; no buzzer/lamp changes yet.
Feeling: confidence 3/5. I noticed one risk: cond_since is initialized at startup, and the 100 ms check uses unsigned subtraction; fine. Another: the clear threshold inside cond_hyst uses mp_alarm_true for the trip check, which is inclusive, matching the table.
Next: buzzer pattern (H 100 ms, M 250 ms, L 500 ms), lamp, silence muting/expiry, then run-twin.
BLOCK DONE

## Block 3, start (~min 40)
Doing: adding bz_out, bz_running, bz_last_us and lamp_on. In the loop, silenced = silence deadline still in the future. If nothing annunciated or silenced: stop pattern and turn buzzer off. At annunciated onset or after silence expiry (bz_running false): turn buzzer ON and set bz_last_us = now. Otherwise toggle at half-period of shown priority (H=100 ms for idx 0/1, M=250 ms for idx 2, L=500 ms for idx 3) and advance bz_last_us by half. Lamp tracks annunciated_any.
Expect: build green, host tests green, and likely most checks green (onset, hysteresis, spike, latch, ack, silence, resound, buzzer, lamp, priority). I am not sure about buzzer edge timing with the 10 ms poll loop: 10 ms quantization on a 100 ms half-period is 10 % within the 25 % limit.
Feeling: confidence 3/5, nervous before the first run.
Next: run-twin and read results.json/report.

## Block 3, run 1 (~min 47)
Result: run-twin passed everything: 36/36 points, 17/17 checks, verdict=pass. build, host-tests (231 of 231), trusted-inputs, run-completes, encoder, step, status, onset, priority, hysteresis, spike, latch, ack, silence, resound, buzzer, lamp all green.
Feeling: relieved, confidence 5/5. The 10 ms poll quantization was fine for the 100 ms buzzer half-period.
Note for the lab: the statement is long and dense; the terms table helped a lot, but I still had to reread "hover" and the latch/silence interaction several times. The "SPEC section 7" reference with no SPEC file and the PB0/PB1 vs PB5/PB6 comment mismatch were small distractions.
Next: session passed; ready to fill feedback.
BLOCK DONE