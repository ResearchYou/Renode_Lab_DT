# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md top to bottom, then the two starter files and the header.
The level 1 code builds frames, receives bytes, answers polls/requests, and passes the token to `successor`.
Feeling: confidence 2/5, a bit anxious because the new level has a lot of timing rules.

I filled in the two pure functions in tk_frame.c:
- `tk_next_address`: add 1 modulo 16, and if that equals self add 1 again (so (15, self 3) -> 0 and (2, self 3) -> 4).
- `tk_slot_us`: 500000 + 10000 * self, from R10 in problem.md.
Expect: host tests for these two examples pass.
Next: run `bash tests/run.sh`? No, terminal only allows the listed commands, so I'll use `check` in the next step or `run-twin` after adding the missing logic. Actually `check` runs the host suite too.

Result: I typed 50 lines this block (the state variables and the send_token/start_search/pick_between helpers in turnkeeper.c) and hit the 50-line allowance, so the block cost 40 minutes. `check` passes 24 of 24 host tests, including my two new functions.
Feeling: confidence 3/5, good that the frame functions are green, but frustrated with myself for losing 20 minutes to typing too much at once.
Next: write the rest of the token/retry/search/timeout handling in tk_run in smaller pieces.
BLOCK DONE

## Block 2, start (~min 40)
Doing: next I am changing `use_token` so it counts tokens and, every 20 tokens, sends a poll to an address between us and the successor instead of immediately passing the token (R13; 20 is inside the 16..70 window so a new master is found within 300 tokens even with 14 addresses between).
Expect: no run yet, just compiling later; need the timeout handling before the twin can make progress.
Result: also added `start_alone` for R16. I kept to 21 typed lines this block so it should cost the normal 20 minutes.
Feeling: confidence 2/5; the state machine is getting bigger and I have not compiled the new turnkeeper code yet.
Next: wire the timeouts and poll-reply handling into the main loop.
BLOCK DONE

## Block 3, start (~min 60)
Doing: adding the timeout handler for retry/search/poll/alone and the poll-reply case, so the state machine can actually advance.
Expect: still need to rewrite the main loop before the twin will use any of it.
Result: added `on_timeout` and the `TK_POLL_REPLY` case. 45 lines typed, so this block cost 36 minutes.
Feeling: confidence 2/5; worried about all the little timing cases (retry, search count, alone) but it at least looks complete structurally.
Next: rewrite `tk_run` with the 1 ms wait loop, deadlines, and quiet-bus timeout.
BLOCK DONE

## Block 4, start (~min 96)
Doing: rewriting `tk_run`: wait up to 1 ms for a byte, update last activity, cancel retry when any frame arrives, then check slot silence in ST_WAIT or the state deadline otherwise.
Expect: the whole level 2 state machine is now wired in; first twin run should build and maybe pass some checks, though I expect timing/logic bugs.
Result run 1: 18/22 checks pass, 44/55 points. Lost-token, retry, search, new-master all green! Fails: sole (station 7 answered our poll at 19200981 but never got the token), poll-rate (0 tokens since poll at 19601815), ignores and turn (we retried token at 832502 after a baddata frame at 811590).
Feeling: confidence 3/5. I see two clear bugs: in the alone branch I forgot to set `poll_target = alone_target`; and any received byte (even a broken frame) must cancel the retry wait. Fixed both.
Expect run 2: sole and ignores/turn should pass; poll-rate maybe fixed once we hand the token to station 7.
Result run 2: all 22 checks pass, 55/55 points, task 20/20. The four failures were fixed: sole, poll-rate, ignores, turn.
Feeling: confidence 5/5, very relieved. The biggest lesson was that a bad frame still counts as the successor starting (so don't retry the token), and that a poll reply only counts if I actually remember which address I polled.
Next: done, ready for feedback.
BLOCK DONE