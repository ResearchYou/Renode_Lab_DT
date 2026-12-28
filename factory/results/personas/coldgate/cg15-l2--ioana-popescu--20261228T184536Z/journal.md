# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md top to bottom. Level 1 works, I need TODO 12-16 in gateway.c. I read gateway.c and mbap/rtu headers. The starter serves requests directly in serve(), one whole request at a time, and loops over both clients until none is whole. I have not used a poll loop like this with raw sockets before, but it looks like the level 1 code already keeps a separate buffer per client. TODO 12 wants a queue per client (size 4 or 16), 0x06 when full, and round robin. TODO 13-16 are stalls/reconnect, broadcast unit 0, reserved 248-255 -> 0x0A, bad proto/length.

Feeling: confidence 3/5, a bit anxious about the queue and round robin. I understand structs and arrays from PCLP, but this is a lot of new rules. I will run the untouched starter first to see what the report says, like the lab says it passes 15/18.

## Block 1, run 1 (~min 12)
Doing: ran untouched starter.
Result: 15/18 pass as problem.md said. Fails: queue (2 REQ lines of pipeline before other client), broadcast (client got a response), bad-requests (reserved got 830b instead of 830a).
Feeling: confidence 2/5, frustration 2/5. The report is clear at least, but the queue looks like the hardest part. I am glad the starter already passes stalled-client and reconnect, probably because it keeps a buffer per client.
Next: handle reserved units and wrong protocol id first (small change in serve()), then run.

## Block 1, run 1 follow-up (~min 18)
Doing: changed serve(): if proto != 0 skip the ADU unanswered; if unit >= 248 build exception 0x0A at once without transact. Left TODO 12/13/14 for later.
Typing this block about 15 lines. I did not run again because the queue and broadcast still fail anyway; I will run next block after the queue.
Feeling: confidence 3/5. Reserved was easy once I saw the if (h.proto == 0) in the starter.
Next: per-client queue (struct req, q_push, q_next), 0x06 when full, round robin.
BLOCK DONE

## Block 2, start (~min 20)
Doing: added struct req and a queue q[4] with qhead/qcount per client. drop() clears the queue. parse() walks all whole ADUs in the buffer, skips proto != 0, answers 0x0A for 248..255, pushes to the queue or answers 0x06 if full. serve_one() pops by q_next round robin. I had to squeeze lines because my block went to 50 typed lines.
Feeling: confidence 2/5, frustration 3/5. The line counter surprised me; I rewrote nearly all of serve() and hit the 50-line allowance, so this block costs 40 minutes. Also I realize the main loop still does `while (serve_one()) { }` so it drains all queued requests before polling the other client again. That will probably still fail pipe_other. And I did not change poll timeout, so if a request is queued after serve_one returns... actually the while drains all, so it won't block, but it may starve the other client.
Next: run to check it compiles and see the queue report; then fix the main loop to serve one request per poll and handle broadcast.
BLOCK DONE

## Block 2 run 2 (~min 60, after block)
Result: bad-requests now passes (16/18). queue still fails with pipe_other 3 REQ lines of the pipeline before the other client, as I predicted because of the while loop. broadcast still fails "client got a response". Build and host tests still green, and reserved/proto still pass.

## Block 3, start (~min 60)
Doing: in serve_one(), if unit == 0 build the RTU frame, wait SILENCE_US, flush, send, sleep 105 ms, pop the request and return without sending anything to the client. In the main loop, poll timeout is 0 when either client has queued requests and -1 otherwise; changed poll return check to `< 0`, and replaced the while loop with a single serve_one() so the loop polls again between transactions (so the other client can be served after at most one of the pipeline's requests).
Typing this block only 9 lines. Expect: pipe_other now sees at most 1 pipeline request ahead, broadcast gets no response and bus rests 100 ms.
Feeling: confidence 3/5. Sleeping 105 ms in the loop blocks polling, but bcast_follow is supposed to wait at least 100 ms anyway. I hope the 0x06 timing still holds.
Next: run-twin.

## Block 3, run 3 (~min 65)
Doing: ran after the broadcast + single-serve poll change.
Result: ALL 18 checks PASS, 40/40 points, task 3/3! queue and broadcast both fixed, nothing broken. The gateway passes.
Feeling: confidence 5/5, very relieved. I was worried the 105 ms sleep would break something, but all level 1 checks still pass. Honestly the report was helpful and the starter had a good structure; I just had to keep each client's queue and not drain it in one go. The 50-line allowance in block 2 surprised me because I rewrote a whole function, but the typing-left command warned me before running.
Next: session passed, write feedback.
BLOCK DONE