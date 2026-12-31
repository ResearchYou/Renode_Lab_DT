# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed problem.md. It's a CRC/framing + protocol state-machine task. Wrote ml_frame.c: CRC-16/X-25, build with 7E/7D stuffing, rx state machine, plus the two window helpers (source: problem.md "The frame" and "The control byte"). Expect host tests green.
Result: check passed all 3 host cases (ml_fcs, ml_build, ml_rx_byte). Beat! 66 typed lines this block, it says costs 26.4 min. I'm out of block time before I could even start meterlink.c. Next block: write ml_run (connect/disconnect, read request reassembly, FCS/ignores, repeats, idle timer).
Feeling: confidence 4/5, frustration 1/5 (typing budget eats the block).

## Block 2, before run 1 (~min 63)
Wrote ml_run: connect/disconnect accepted, refused when not connected, RR/RNR acks, request reassembly, info frame sequence numbers, answer via ml_reg_read, repeat gets RR only, 2 s idle timeout with 20 ms byte_get poll. (source: problem.md rules R1-R15).
Expect: framing/connect/reads maybe green, maybe one off-by-one in R/S.
Result: run-01 passed 27/27, all 12 checks green first try.
Feeling: confidence 5/5, frustration 1/5. The typing budget penalty is the annoying part: 93 lines ate 37.2 minutes in one block for what felt like 15 minutes of coding.
BLOCK DONE

