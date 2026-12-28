# Journal of Ioana Popescu

## Block 1, run 1 (~min 20)
Doing: read problem.md from top to bottom, then section by section. Level 1 is already given, so I looked at the TODO(level 2) marks. Implemented the VIN answer (62 F1 90 + WGATEVAN000000001) and the drop-counter answer (62 D0 01 + 12 big-endian uint32) in gw_uds.c (source: problem.md "Level 2: answers of several frames").
Expect: those two UDS reads pass; the host tests will still fail on the ISO-TP sending functions because they are still TODO.
Result: 168/230 host cases right. Failures shown are isotp-8-02, isotp-8-03, isotp-8-04, isotp-13-02, isotp-13-03: tx_next/tx_fc return 0 or -2. Build and trusted-inputs pass, simulation not run yet.
Feeling: confidence 2/5, frustration 2/5. Of, ISO-TP is the big part and I still have to understand the flow-control timing.
Next: read host_tests.log around the isotp cases, then implement vg_isotp_tx_next / vg_isotp_tx_fc / stmin_us.
BLOCK DONE

## Block 2, run 2 (~min 58)
Doing: implemented the three TODO(level 2) functions in gw_isotp.c: first frame and consecutive frames in tx_next, flow control status/BS/STmin in tx_fc, and STmin conversion (0..0x7F ms, 0xF1..0xF9 100 us steps, else 1 ms) (source: problem.md "Level 2: answers of several frames" and vg_isotp.h comments). Had to compact lines because I wrote 53 lines and the block allowance is 50.
Expect: the isotp host cases pass now; diag_thread still only sends the first frame, so the simulation will still fail the long-answer checks if the host suite lets it run.
Result: native-tests 230/230 PASS! Simulation ran; 13/14 checks pass. Only "0x22 reads" fails: request 22f190 got response null (only the first frame was sent; the tester waits for the consecutive frames that diag_thread never sends).
Feeling: confidence 4/5, frustration 2/5. Almost everything works; nu inteleg de ce am crezut ca e gata, the TODO in main.c is still there.
Next: write the long-answer path in diag_thread: after the first frame, wait for flow control in diag_fc_q, release the handshake, keep the tester's BS and STmin, and send consecutive frames after the STmin delay.
BLOCK DONE

## Block 3, run 3 (~min 78)
Doing: replaced the TODO(level 2) in diag_thread (main.c): after the first frame, loop while the transfer is not done. If waiting for flow control, take a frame from diag_fc_q and pass it to vg_isotp_tx_fc; if it says continue, wait until last_tx + vg_isotp_stmin_us(tx.stmin), then ask tx_next for the next frame and send it (source: problem.md "Level 2: answers of several frames" and vg_isotp.h). On S=2 (fr < 0) I break so no consecutive frame follows.
Expect: the 22 F1 90 answer now goes out as FF + CF1 + CF2, and the tester accepts it; the drop-counter and D0 02 answers with their BS/STmin and WAIT flow control should also work. Maybe everything passes now.
Result: PASS! 230/230 host cases, 14/14 checks, 23/23 points. The 22f190 answer and all the other reads (22d001, 22d002, 22f195, unknown DID) are accepted, P2 latency 340 us, and only the expected frame ids were sent.
Feeling: confidence 5/5, relief 5/5. All hints still unused (6 left), and I finished well before the two hours.
Next: done; I understood the ISO-TP framing, flow control BS/STmin and why the consecutive frames need the STmin wait before each one.
BLOCK DONE

