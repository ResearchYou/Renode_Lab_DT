# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter code first (main.c, tk_io.c, header, test_frame.c), then skimmed problem.md.
It is a token-passing RS-485 thing like MS/TP with a weird header CRC-8 poly 0x81 and CRC-16 poly 0x8408.
Wrote src/tk_frame.c: CRC helpers, frame builder, and a byte-at-a-time receiver with 60 ms timeout,
plus the two level-2 helpers. Expect sample host tests to pass on the first try.
Result: check passed 18/18 on the first try. CRC polys and the 60 ms gap were right.
Feeling: confidence 5/5, typing 136 lines cost me nearly 39 minutes though.
Next: write turnkeeper.c node logic: token, poll reply, requests, postponed slow reads on worker threads, outbox.

## Block 2, before run 1 (~min 45)
Wrote turnkeeper.c: blocking 1 ms bus poll, reply to poll, read requests answered with 81.., slow
points get type 7 and a worker thread (4 static slots), token sends one oldest report/ready slow answer
then token to successor; outbox drained locally with sequence numbers.
Expect: builds; token/poll/reply/postponed checks should go green, maybe outbox/timing details off.

## Block 2, after run 1 (~min 76)
Result: run 1 passed everything, 16/16 checks, 38/38 points, seed 1947715822. Busy 2%.
Feeling: confidence 5/5. Annoyed that "bash tests/run.sh" is not what my tools accept and that Zephyr has no HAL, but once I read tk_io.c it was straightforward. Typing 128 lines cost 36.6 minutes, over the pace again.
Next: session is basically done; keep the code as is.
BLOCK DONE