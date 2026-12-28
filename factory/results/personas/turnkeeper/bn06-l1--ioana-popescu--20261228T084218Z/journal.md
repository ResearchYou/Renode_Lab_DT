# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md all the way through, then the starter files. The frame format is clear enough: 55 ff, type/dst/src/len, CRC-8 header, then data plus CRC-16 if length > 0. I know CRC only by name, so I used the reflected polynomial loops exactly as the statement gives them (source: problem.md "A frame"). Also wrote the gap reset as 60 ms (source: problem.md R9). I wrote tk_bytes_rx state machine to handle noise, wrong checks and long frames by counting them. I didn't touch turnkeeper.c yet.

## Block 1, check 1 (~min 40)
Did: implemented tk_header_crc, tk_data_crc, tk_frame_build, tk_rx_byte and the two level-2 helpers in tk_frame.c.
Expect: host examples pass.
Result: 18 of 18 passed on the first try. Good.
Feeling: confidence 4/5, frustration 1/5. I typed 50 lines so this block costs 40 minutes; I need to write the node next block.
Next: implement tk_run in turnkeeper.c (answer poll/request, token and one report per token).

## Block 2, before run 1 (~min 40)
Did: wrote tk_run. On a token addressed to me, take at most one queued report and send it, then send the token to my successor. On a poll, send type 2 back. On a request, read the point and reply type 6 with 81 point tag value hi/lo (source: problem.md "The application"). Frames for other stations ignored. Waiting uses blocking tk_bus_get so the processor sleeps.
Expect: build and run complete; maybe some check fails but hopefully frame/ignores/turn/token/poll/reply/outbox green.
Feeling: confidence 3/5, nervous about the outbox popping and whether poll reply needs any data.

## Block 2, after run 1 (~min 44)
Result: all 14 checks and 32/32 points passed on the first twin run. Idle 2%, frames, token, poll, reply, outbox, one-frame and frame-gap all green. I cannot believe it worked from the first try.
Feeling: confidence 5/5, relief 5/5, a bit proud that the CRC math from the statement just worked.
Next: done, write feedback.
BLOCK DONE