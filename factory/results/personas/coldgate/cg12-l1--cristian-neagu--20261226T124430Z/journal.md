# Journal of Cristian Neagu

## Block 1, start (~min 0)
Read the problem and the starter (didn't reread the whole thing later, just skimmed the TODOs). Wrote mbap.c, rtu.c and rtu_rx.h straight from the spec: CRC, frame build/check, MBAP parse/build, receiver with 1750 us silence. Typed too much for one block (78 lines) so the gateway is still the starter; I'll do gateway_run next block. Run the quick host check.

Expect: sample host tests PASS.
Result: all 11 sample checks PASS. Good. The gateway is still the starter, so no twin run yet.
Feeling: confidence 4/5, boredom 3/5 (typing cap is annoying, wanted to paste the whole gateway now).
Next: write gateway.c (transact + two-client poll loop) next block.
BLOCK DONE

## Block 2, run 1 (~min 31)
Doing: wrote gateway.c with two clients via zsock_poll, per-client buffers, single transact with 2.5 ms bus silence, 300 ms timeout, CRC check, 0x0B on failure, forwarding device exceptions. Kept answer_exception from starter.
Expect: build + host suite green, two-clients/mbap/rtu-request mostly green; maybe timing or reply issues on first try.
Feeling: confident, want green checks fast.
Result: 31/31 points, 12/12 checks PASS on the first full run. All 78 host cases right, sim passed. Done.
Feeling: great, 5/5 happy; leaderboard points secured in one real run. The typing/line budget per block was the most annoying part, plus having to break the work across blocks.
BLOCK DONE