# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter code first, then the problem statement. This is MS/TP-like, I know the ideas from reading about Modbus/CAN but never Zephyr. The given codec and level 1 logic look fine. I wrote `tk_next_address` (increment mod 16, skip self) and `tk_slot_us` (500 ms + 10 ms * address), then rewrote the token logic in `turnkeeper.c` with a small state machine: wait for token start, retry once, poll for a successor, periodic poll between me and successor, silence timeout for a regenerated token, and sole-master keepalive. I did it all in one go, as usual. `check` host suite shows 24/24 PASS.

Expect: first twin run may still show failures in timing or the new-master/sole cases; let's see the report.
Feeling: confidence 3/5, frustration 1/5. Toolchain isn't Keil, but at least it compiles.

## Block 1, after run 1 (~min 40)
Result: 43/55, 4 checks red. Search starts at the silent station itself; the report says it must start at 7 (the one after silent 6). `ignores`/`turn` failed because I retried the token at 1738494 after a badpoll frame had already hit the bus: successor did start, I only cancelled my wait on a *valid* frame. And in sole mode my report at 16614347 was sent without holding the token because I kept polling/passing to the dead successor and never made a token for myself.
Feeling: confidence 3/5, frustration 2/5. Annoying, but the report pinpoints everything. At least idle, lost-token, retry, new-master and sole timing are green.
Next: start search after the silent station, cancel the wait on any received byte, and in sole mode send a token to myself each cycle so reports are legal.
BLOCK DONE

## Block 2, before run 2 (~min 45)
Doing: search now starts at `tk_next_address(successor, self)` (7 after silent 6). Any received byte cancels ST_WAIT/ST_RETRY, since the frame may be corrupt but the successor still started. When the search finds nobody, `sole_step()` sends a token to myself, then one queued report, then a poll, waiting 27 ms between cycles.
Expect: search order passes, ignores/turn no longer see the spurious retry token after badpoll, and the sole report is sent right after a token to myself.
Feeling: confidence 4/5, frustration 1/5. This matches the MS/TP sole-master idea I read about.

## Block 2, after run 2 (~min 65)
Result: 43/55 again. ignores fixed, but retry/search/turn broke at the sole transition. Reading bus.log: my search counted 14 addresses instead of 15 and skipped the last one (9), entering sole mode early; the token to myself then came mid-search and the checker rejected it. The outbox report after the token-to-self is still called "without the token".
Doing: fixed the off-by-one (`search_n < TK_MAX_MASTER`), so the search polls all 15 addresses before going sole. Re-running to see whether sole token-to-self is then accepted.
Feeling: confidence 3/5, frustration 3/5. This checker is picky about who "has the token", not just about the bus bytes.

## Block 2, after run 3 (~min 85)
Result: 46/55, outbox now green! But `retry` and `search` now treat my token-to-self in sole mode as if I had passed the token to station 3 (myself), and `turn` complains that I sent data 7 us after "giving station 3 the token". So the checker does not read token-to-self as keeping the token. Took hint 1 after wasting time: it says list the silent-bus deadlines including "its next turn when alone". Maybe after the search finds nobody the token is mine again and I should just keep it while polling/reporting, not send token-to-self.
Doing: removed the token-to-self from sole_step; sole mode now sends a report then a poll each 27 ms and keeps the token.
Feeling: confidence 2/5, frustration 4/5. Zephyr is fine, this token-ownership rule is what's eating the time.

## Block 2, after run 4 (~min 105)
Result: 55/55, all 22 checks green. Sole mode keeps the token after the search finds nobody: it sends one queued report and one poll every 27 ms, and when a new master answers, hands it the token. No token-to-self frame. Search now starts at the address after the silent successor and polls all 15 addresses before going sole.
Feeling: confidence 5/5, frustration 1/5. Done. The report is detailed and the bus log is excellent, but the token-ownership rules in the checker are not obvious from the statement and the penalty for a single extra token frame is harsh. In industry I would expect a protocol spec with timing diagrams, not hint 1 telling me to make a deadline list.
Next: write feedback.
BLOCK DONE