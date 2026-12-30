# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md all the way once. Wrote ml_fcs, ml_build, ml_rx_byte in ml_frame.c trying to follow the frame section: CRC starts 0xFFFF, xor each byte, shift 8 times with 0x8408, final xor 0xFFFF (source: problem.md "The frame"). Byte stuffing for 7E/7D. Receive state machine with open/esc and flag resets on any flag.
Note: typed 50 lines in this block, already at the allowance, so the block costs 40 minutes. I need to be slower.
Expect: host tests go green for fcs, build and rx examples.
Result: check passed all 3 cases (fcs, build, rx). Good, the frame codec works.
Feeling: confidence 4/5, relief 4/5. Slight worry about typing too much and burning 40 minutes of my session.
Next: write ml_run in meterlink.c: connect/disconnect accepted, refused when not connected, request reassembly and answers.

BLOCK DONE

## Block 2, start (~min 40)
Wrote ml_run in meterlink.c: connect -> accepted with its two bytes and reset vr/vs; disconnect -> accepted; unconnected info/ready -> refused; connected info frame -> check S == vr, bump vr, append to request buffer, if incomplete send ready with R=vr, if complete read register and send one-frame answer with R and S, then vs++ mod 8. Foreign address ignored. Waiting 10ms in ml_byte_get so it sleeps.
Expect: framing, connect, reads, split, sequence, ignores mostly green. First time running the twin.
Feeling: confidence 3/5, nervous about sequence/ack details and whether out-of-order checks match the reader.
Result: run-twin passed every check, 22 of 22 points, first twin run. connect, reads, split, sequence and ignores all green.
Feeling: confidence 5/5, very relieved. The statement was long but the section order and worked examples E1-E5 made the codec clear. Bit math and the R/S extraction were the only things I had to think twice about. I did not need a hint.
Next: nothing left to code, session passed.

BLOCK DONE

