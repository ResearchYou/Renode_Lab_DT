# Journal of Sofia Martins

## Block 1, start (~min 0)
Notes from reading problem.md:
- Conditions are high/low with two thresholds: trip and clear. The 100 ms rule means: raw condition must hold at trip (or clear) for 100 ms continuously. In the band between thresholds, keep the previous state (hysteresis). This is like a Schmitt trigger with a delay timer.
- active(c) changes only 100 ms after raw(c) changes. latch(c) is SET at active onset (0->1), all latches CLEARED together on ack press. annunciated(c) = active(c) || latch(c). Row 1, lamp and buzzer depend on annunciated, not just active.
- silence mutes buzzer for 2.0 s only if something is annunciated; ack during silence does not end silence.
- buzzer toggles every half-period of shown priority: H 100 ms, M 250 ms, L 500 ms. Lamp on whenever annunciated.
- Terms table defines hysteresis, latch, annunciated, etc. Units uL/mmHg not defined but understood as units.
Plan: first write the condition state machine (timers + active + latch) and ack/silence keys in medpanel.c, then the buzzer/lamp outputs. Keep mp_pure.c unchanged since host tests already pass.

## Block 1, before run 1 (~min 10)
Doing: added per-condition raw/active state and 100 ms timer with clear thresholds (IS_HIGH, CLEAR). In band keep rawq unchanged. Row 1 now uses qualified active[] via mp_priority.
Expect: build ok, host-tests ok, spike and hysteresis green; onset/latch/etc still red because no latch/buzzer/lamp/silence yet.
Note: my inner ternary for v is ugly; but it should compile.
Result: 19/36. build, host-tests, run-completes, encoder, step, status, priority, hysteresis, spike all green. Onset fails: "buzzer not on within 400000 us of OCCL crossing" (display was ready but no buzzer yet, as expected). Latch/ack/silence/resound/buzzer/lamp red.
Feeling: confidence 3/5, frustration 1/5. The qualification logic seems right because hysteresis and spike passed; 100 ms delay is inside the 400 ms onset limit.
Next (block 2): latch set at active onset, ack clears latches, annunciated=active||latch drives display; then buzzer pattern + lamp, then silence.
BLOCK DONE

## Block 2, before run 2 (~min 20)
Doing: added latch[4] set at active onset, ack (key 1) clears all latches, annunciated[c]=active[c]||latch[c] feeds mp_priority. Silence key (key 0) sets sil_end=now+2.0s only if any annunciated, turns buzzer off. Buzzer toggles every half-period of shown priority (H 100ms, M 250ms, L 500ms), starts ON at annunciation onset, off when none/silenced; lamp follows idx>=0.
Expect: onset, latch, ack, silence, resound, buzzer, lamp green; all 17 checks.
Note: silence press computes `any` on every key press but only acts for key 0; harmless. Buzzer restarts ON if priority changes while off (allowed free choice).
Result: 36/36, all 17 checks passed! First block's run 1 had 19/36; this run fixed onset, latch, ack, silence, resound, buzzer, lamp. The buzzer half-periods and silence 2.0 s worked as calculated; ack during silence kept the silence; lamp followed annunciated.
Feeling: confidence 4/5, relief 4/5. The terms table was clear once I read it carefully; I only had to be careful that latch sets at active onset and ack clears all latches at once, while active conditions remain annunciated.
Next: session passed, write feedback.
BLOCK DONE

