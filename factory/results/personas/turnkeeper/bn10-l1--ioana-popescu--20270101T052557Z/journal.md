# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the problem once top to bottom. It is a lot: token bus, frames with two CRCs, deferred slow reads, outbox. I know the C part but CRC and the timing stuff are new. I'll take it section by section, starting with the pure frame codec because I can test it with `check` without using a twin run. I copied the CRC shape from the statement (reflected poly, start values, invert on bus). Wrote tk_frame.c with the CRC functions, builder, receiver state machine with 60 ms gap, and the two level-2 helpers from the tests.
Expect: host tests pass, maybe a mistake in the receive state machine around noise/55 55.
Result: all 18 host checks passed on the first try! I was surprised the CRC and the 55 55 noise case worked. The check says I typed 40 lines, which already costs 32 minutes of session time, so I should stop here for this block instead of starting turnkeeper.c.
Feeling: confidence 4/5, frustration 1/5. The frame part makes sense now, the token/timing part still feels big.
Next: write turnkeeper.c in the next block, starting with the receive loop and poll/token answers.

BLOCK DONE

## Block 2, first run (~min 32)
Wrote turnkeeper.c: blocking byte loop, poll reply, token pass with at most one data frame (deferred slow answer first, otherwise outbox), fast request reads inline, slow request sends Reply Postponed and starts a worker thread to read the point. Used a small slot array and lock around it. I am not sure about K_THREAD_STACK_ARRAY_DEFINE or whether the first token reply timing is fine, let's see.
Expect: build and maybe most checks, probably issues on deferred/outbox ordering or idle.
Before run: this is my first twin run, curious what the report prints.
Result: everything passed! 38/38 points, 16/16 checks. The build was fine, host tests 18/18, idle 2%, and all bus checks green (token, poll, reply, postponed, deferred, outbox, one-frame, frame-gap). I did not expect it to work on the first run.
Feeling: confidence 5/5, relief. I still want to read the bus.log/checks a little for the exam (slow point value timing, six-token limit), but the lab is done.
Next: write feedback.json when the harness asks.

BLOCK DONE