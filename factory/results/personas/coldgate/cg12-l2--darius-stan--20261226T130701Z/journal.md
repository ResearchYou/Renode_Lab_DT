# Journal of Darius Stan

## Block 1, start (~min 0)
Read problem.md quickly, mostly the tables and the examples (source: problem.md). This is C firmware, first time for me. The starter already works for level 1, I need the 5 TODO parts: queue, stalls/closes, broadcast, reserved units, bad headers. I know Python queues, so I'll start with the queue array per client. The bytes/structs stuff is scary but the code is already there to copy patterns from.
Expect: no run yet, just add queue fields and helpers.
Feeling: confidence 2/5, frustration 2/5, tired already.
Next: add queue, then wire it in the loop.
Update: added QSIZE=4, struct req and queue fields in client, drop clears queue, added q_push and q_next round robin. Changed timeout to 300. Typed 40 lines so this block cost 40 min, ouch, need to type less next block. Didn't run the twin yet, no visible change.
Feeling: confidence 1/5, frustration 3/5. The C pointers are confusing but q_push looks like Python list with modulo.
## Block 2 (~min 40)
Did: added send_exc, parse_client (proto skip, reserved 0x0A, queue push and 0x06 when full), q_next now gives owner, added serve_queued using transact and 0x0B.
Result: not compiled yet, main loop still calls old serve() so it will fail compile next time. Typed 40 again, block cost 40 min. Need to be careful, typing more than pace is expensive.
Feeling: confidence 1/5, frustration 3/5. C is a lot of lines for simple Python ideas.
Next: fix the poll loop to call parse_client and serve_queued, then run-twin.
## Block 3 (~min 80)
Did: fixed the poll loop to call parse_client right after recv, accept before serve, poll with timeout 0 when queues not empty, removed old serve(). Added broadcast branch in serve_queued: rtu_build unit 0, sleep 2.5 ms, flush, send, sleep 100 ms, no reply. Typed 18 lines so block cost 20 min this time.
Expect: compiles, maybe queue/broadcast/bad-requests green.
Result: ran run-twin. Everything green! 18/18 checks, 40/40 points, task 3/3. I didn't expect to pass on the first actual run. Nice.
Feeling: confidence 5/5, frustration 1/5. The submission-verdict workflow worked out.
Next: done, maybe write feedback.
BLOCK DONE

