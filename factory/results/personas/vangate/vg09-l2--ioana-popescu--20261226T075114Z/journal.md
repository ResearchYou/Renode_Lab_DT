# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the problem statement once from top to bottom. It is a CAN gateway in Zephyr, level 2. I opened the source files and saw that the level 1 functions (e2e, cluster, doors, main routing) already look filled in; the remaining TODOs are the multi-frame ISO-TP sending in gw_isotp.c, the VIN and drop-counter reads in gw_uds.c, and the flow control loop in diag_thread in main.c.
Feeling: nervous 3/5, it is a lot of protocol stuff I only heard about in lecture. But the TODOs are commented, so maybe manageable.
Next: run the twin to see the baseline.

## Block 1, after baseline (~min 20, charged 40 for typing)
Run 1: build passed, host tests 166/230. All level 1 tests pass; the failures are exactly the level 2 TODOs: VIN (22 F1 90), drop counters (22 D0 01), ISO-TP first/consecutive frames, flow control, STmin.
Did: implemented the ISO-TP sender in gw_isotp.c. For a payload > 7 bytes, the first frame has 1L LL and 6 bytes then waits for FC; consecutive frames have 2N, 7 bytes, zero padding, and stop after block_size frames if block_size > 0. tx_fc handles S=0 (store BS/ST, continue), S=1 (wait, return 0) and S=2 (end transfer). STmin: 0x00..0x7F ms, 0xF1..0xF9 in 100 us steps, else 1 ms.
Expect: the isotp-* and stmin-* host cases should go green; uds-11/12 still red until I fill gw_uds.c.
Feeling: confident 3/5 about the framing, frustrated 2/5 that I typed so much in one block (50 lines, the whole allowance). I should be more careful next block.
Next: implement VIN and drop counters in gw_uds.c, then the flow-control loop in diag_thread, then run the twin.
## Block 2, before run 2 (~min 40)
Doing: filled VIN (62 F1 90 + 17 bytes) and drop counters (62 D0 01 + 12 big-endian uint32) in gw_uds.c. In diag_thread in main.c I added the loop: while the tx is not done, if it waits for flow control take a frame from diag_fc_q and feed it to vg_isotp_tx_fc, otherwise sleep STmin before the next consecutive frame and send it.
Expect: all host tests should pass, then the shift checks will run for the first time. Fingers crossed for uds-timing and signal checks.
Feeling: anxious 3/5, I typed 35 lines again, a bit over pace. Need to see the report.

## Block 2, after run 2 (~min 55)
Result: 230/230 host cases right, and all 12 task checks passed on the shift! Cluster timing, signal packing, doors, E2E drops, timeout, firewall, no-flood, UDS session/reads, P2 timing all green. 23/23 points.
Feeling: relieved and quite proud 5/5. The multi-frame part was actually not as scary as I thought; the host tests gave immediate feedback on my first try. I'm glad I stopped to read the framing rules carefully instead of guessing.
Next: session done, write feedback.
BLOCK DONE

