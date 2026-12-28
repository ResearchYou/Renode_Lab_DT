# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md, renode/README.md and all the headers and given .c files (scan.c, stroke.c, inputs.c, supervision.c, pg_codec.c) plus tests/test_sample.c.
The task is level 1: write twohand.c, valvemon.c, crossmon.c.
Equations / conditions I wrote down before coding:
- Two-hand: a start requires both pressed together and (t_now - t_first_press) <= 500 ms (500 ms included, 501 not). After a start, held = both still pressed; releasing either ends the start and sets need_release; another start requires both buttons released first (anti-tie-down). If the window expires, no start and both must be released.
- Valve monitor: the spool switch CLOSED bit is "on = closed", the command bit VALVE_DOWN is "on = open". So they agree when valve_closed == !valve_cmd. Fault when disagree > 30 ms (30 ms tolerated, 31 ms faults). Clear only on reset falling edge if switch agrees with command.
- Cross-monitor: XSTATE built with this direction's conn id (A->B 0x51A000AB, B->A 0x51A000BA), seq +1 per frame. Accept partner frame only if length/CRC-32 with partner conn id hold and seq == expected. Conflicting VALVE_DOWN decision or silence > 20 ms (20 tolerated, 21 faults) latches fault until reset edge.

Things that are a bit ambiguous to me (writing them down):
- "switch agrees with the command": I assume `closed == !cmd` because the test calls update(true,true,...) and expects a fault (cmd on but switch still closed).
- `pg_crossmon_reset_edge` return value: the header only says "clears the latched faults", does not say what the bool means. I will return true if a latched fault was cleared, like inputs/supervision.
- `pg_crossmon_compare` return value: header says false when lost/conflict; I will return true while neither lost nor faulty.
- `pg_valvemon_update` return value: "True when the switch has disagreed ... more than 30 ms; the fault stays latched until a reset." I will return the latched fault state.

Step 1: run the sample suite on the untouched starter to see what fails.
Result (check-01): 12 pass, 12 fail; all 12 fails are in the three stub modules (twohand, valvemon, crossmon). I also wrote valvemon.c but when I ran `typing-left` it said 71 typed lines of the 60-line allowance, so I had to revert valvemon.c back to its stub to fit this block. I did not expect my code to count 71 lines; the brace/blank lines of the bodies must count too.
Result (check-02): after keeping only twohand.c, 18 pass / 6 fail. All three twohand sample checks pass, and the full normal press cycle, e-stop and the "stuck spool switch on channel B -> LOCKOUT" wait, that last one still fails because valvemon is still the stub — 4 fails are valvemon and 3 are crossmon (some overlap in the 6: valvemon ON, valvemon OFF, scan valve monitor, crossmon mismatch, crossmon silence, scan crossmon).
Feeling: confidence 3/5, frustration 3/5 with the typing budget; I lost time because I wrote two modules before checking `typing-left`. The two-hand logic worked on the first try.
Next: in block 2 write valvemon.c (remember the ON/OFF direction: agree when closed == !cmd, latch when disagreement > 30 ms, reset edge only when agreeing), then crossmon.c if the budget allows.

## Block 2, check-03 (~min 77)
Doing: wrote valvemon.c (agree when `valve_closed == !valve_cmd`, latch when the disagreement has lasted > 30 ms, clear on reset edge only if it agrees) and crossmon.c (build XSTATE with seq++, rx checks length/CRC with partner conn id and expects seq == expect; wrong seq clears sync so the next good frame resyncs; compare latches silence/conflict only after > 20 ms; reset edge clears both latches).
Note: I again went over the allowance by a few lines (62, 63) because of blank spacing; I combined a couple of statements onto single lines to get exactly 60. The blank lines and brace lines seem to count, that is not obvious from the brief.
Result: check-03 passes all 24 sample checks. Then I ran the twin (run-01): all 17 checks PASS, 100/100 points (seed 1011540779, 7 strokes in P, stop at O2 rest 7.670 s margin 36 ms, controller share 7.0 ms, V1 LOCKOUT at +32 ms, X1 A valve off at 25.1 ms, all XL faults ignored).
Feeling: confidence 5/5, very relieved; frustration 2/5 only about the typing line counting. The wording ambiguity I was unsure about ("switch agrees with the command", return value of pg_crossmon_reset_edge) did not matter for the checks — my interpretation matched the sample and hidden-ish native suite.
Next: session passed; write feedback.

BLOCK DONE