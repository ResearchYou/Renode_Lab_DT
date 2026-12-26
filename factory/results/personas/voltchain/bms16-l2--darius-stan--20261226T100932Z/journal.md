# Journal of Darius Stan

## Block 1, run 1 (~min 4)
Doing: submitted the starter to the twin to see the verdict (source: starter run). It says 3/18 checks pass, everything else "not reached".
Result: 0 AUTO_ADDRESS frames, no SNAPSHOT on the bus. So the wire code is empty.
Feeling: confidence 2/5, frustration 3/5. The problem statement is a wall of text; I skimmed the protocol table and frame example.
Next: implement the CRC, frame build/parse and record decode in chain.c from the frame format. The worked example says `A5 02 02 00 C4 9E` for SNAPSHOT.
## Block 1, edit 1 (~min 15)
Doing: wrote crc16_ccitt and the frame/record helpers. Tried to copy the frame layout from the table.
Expect: host tests for CRC/frames maybe pass, but I haven't run a build yet.
Feeling: confidence 3/5, frustration 2/5. C braces still feel weird.
Next: the chain master functions (transact, auto-address) and the startup state machine.
## Block 2, run 2 (~min 32)
Doing: filled chain_transact (send, wait, retry) and chain_auto_address (send next address 1, expect 4), plus bms_startup calls auto-address and PING, and the precharge state machine with 400 ms timeout, 200 ms gap, one retry.
Expect: auto-address should go green now, precharge maybe, measurement should start since bms_slot was already provided.
Feeling: confidence 3/5, frustration 2/5. The state machine with six enum states was confusing but the comments in bms.h helped.
## Block 2, run 3 (~min 55)
Doing: run 2 said every frame had a bad CRC. Looked at frame_build and saw the CRC length was missing the payload byte (used n+2 instead of n+3). Fixed that one line.
Result: all 18 checks green, 34/34! First try after the CRC length fix.
Feeling: confidence 5/5, frustration 1/5. Cool sim, just way too much text in the statement.
BLOCK DONE

