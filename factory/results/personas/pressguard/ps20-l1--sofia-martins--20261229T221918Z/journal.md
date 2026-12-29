# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading `problem/problem.md` and `LEVEL.md`. Level 1: implement `twohand.c`, `valvemon.c`, `crossmon.c`. All other modules given.

Equations I write down before coding:
- Two-hand window: if first button pressed at t0, second may be pressed at t1 with t1 - t0 <= PG_TWOHAND_MS (500 ms). Exactly 500 ms is allowed; 501 ms is not. So `(uint32_t)(now_ms - first_ms) <= 500u`.
- Disagreement / watchdog style limits all say "longer than X ms", so fault condition is elapsed > X (exactly X tolerated). For valve: `now_ms - since_ms > 30u`. For cross-monitor conflict/silence: `now_ms - since_ms > 20u`.
- Valve agreement: down command off (0) should have spool switch CLOSED on (1); down command on (1) should have switch CLOSED off (0). So agreement is `valve_closed != valve_cmd`.

Abbreviations I looked up in the glossary: OSSD, muting, NO/NC, 1oo2, black channel, PDU, CRC-16/CCITT-FALSE, CRC-32, passivation, reintegration, TDC/BDC, lockout, falling edge, role word. Still not defined anywhere I read: "Renode" (README only says scripts generate machines), "Zephyr", "IDE" (I know IDE from VS Code), "PDU" is defined. The statement is long (519 lines) but the timing table is clear. Some wording I must take literally: "exactly 30 ms is a timeout" for the watchdog, but "exactly 50 ms does not" for discrepancy; those are in given code, not mine.

First plan: run the sample suite on untouched starter (`check`) to see the baseline, as "Where to start" says.

## Block 1, check baseline (~min 5)
Doing: ran `check` on untouched starter.
Result: SUMMARY pass=12 fail=12. The failures are exactly the three TODO modules: twohand (3), stroke normal cycle and O8 depend on it (3), valvemon (2), scan valve monitor (1), crossmon (3).
Feeling: confidence 3/5, frustration 1/5. The failures match the "Where to start" list.

## Block 1, twohand (~min 10)
Doing: implemented `pg_twohand_update`, `held`, `stop`, `released` in `twohand.c`. Used window `(now - first_ms) <= 500`; after a release of either button during a start I set `need_release`, and only clear it when both buttons are released. Latches follow the struct comments.
Expect: all 3 twohand tests and the 2 stroke tests pass.
Result: `check` gives SUMMARY pass=18 fail=6. All twohand and stroke checks now PASS; remaining failures are valvemon (3) and crossmon (3).
Feeling: confidence 4/5, frustration 2/5. `typing-left` says 48 typed lines this block, costs 32 minutes, so I should have written less at once. The C type `bool` flags in the struct were straightforward once I wrote the state table.
Next: in block 2 write `valvemon.c` first, watch the typing allowance.

## Block 2, valvemon (~min 40)
Doing: wrote `pg_valvemon_update` and `pg_valvemon_reset_edge`. I treated agreement as `valve_closed != valve_cmd` (command off -> switch closed on; command on -> switch closed off). Disagreement timer starts on the first scan where the switch disagrees, so "exactly 30 ms tolerated, 31 faults" matches: fault when `(now - since_ms) > 30`. Reset edge clears only if the switch now agrees.
Result: `check` gives SUMMARY pass=21 fail=3. All valvemon and scan valve-monitor checks PASS. Remaining failures are the 3 crossmon checks.
Feeling: confidence 4/5, frustration 2/5. I used the `fault_ms` field to remember whether the previous scan disagreed before the fault latches (it took me a moment to see that starting the 30 ms timer from the last agreeing scan would fault one scan too early).
Next: `crossmon.c`. Note block cost is 21.3 minutes for 32 typed lines.

## Block 3, crossmon (~min 70)
Doing: wrote `pg_crossmon_build` with `pg_xstate_build` and sequence increment; `pg_crossmon_rx` checking CRC/length with `pg_xstate_check` and the next sequence (on a wrong seq I clear `synced`, so the next good-CRC telegram resynchronises, as the statement says for the crosslink); `pg_crossmon_compare` with two >20 ms timers (silence since `last_valid_ms`, conflict since the first mismatching scan); `fault`, `partner_lost`, `reset_edge` (clears both latches).
One thing I checked: at t=0 before the first partner XSTATE arrives, silence must not fault immediately, because `init` sets `last_valid_ms = now_ms`. So I test only `age > 20`.
Result: `check` gives SUMMARY pass=24 fail=0. All sample tests pass.
Feeling: confidence 4/5, frustration 1/5. The twenty-millisecond boundary in the sample loops (t=0..21 faults at 21, not 20) is clear. I worry about the hidden native suite and the full twin checks; need to run the twin next. Block cost 37.3 minutes, so session is around minute 90 now; I will continue because the lab allows up to 180.
Next: run-twin to see all 17 checks.

## Block 4, first full twin run (~min 93)
Doing: all three modules written and sample `check` 24/24. Running `run-twin` for the first time to see the 17 graded checks.
Expect: the three TODO modules are complete, so maybe most checks pass; I want to see if any timing/edge case fails.
Result: PASS, 17/17 checks, 100/100 points. Native suite 31 passed, 0 failed; all three segments completed. The seed was 1196211560. The reaction margins were comfortable (curtain share 7 ms of 20, O2 margin 36 ms, channel loss 28 ms of 45). The one close number was V1 LOCKOUT at +40.0 ms against the 54 ms bound.
Feeling: confidence 5/5, relief 5/5. I was surprised it passed on the first full run; I expected a timing mistake. The problem statement was long but the glossary and fixed headers helped a lot. Still, some words were never explained in the materials: Renode, Zephyr, IDE terminal; and the statement says "check (only if the brief lists it)" while the brief did list it.
Next: session ended on pass; write feedback.json.

BLOCK DONE