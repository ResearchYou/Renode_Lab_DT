# Journal of Sofia Martins

## Block 1 start (~min 0)
Read problem.md, renode/README.md and the given firmware files. I am writing down the frame layout before touching code, because the indices matter for the checks.

Frame bytes (from problem.md "A frame"):
0: 0x55, 1: 0xFF, 2: type, 3: dest, 4: source, 5: len_hi, 6: len_lo, 7: header check.
If len > 0: 8..8+len-1: data, 8+len: data check low, 9+len: data check high.

CRC equations (reflected, from problem.md "Terms"):
- Header: crc = 0xFF; for b in type..len_lo: crc ^= b; 8x { crc = (crc&1) ? ((crc>>1)^0x81) : (crc>>1) }; bus byte = crc ^ 0xFF.
- Data: crc = 0xFFFF; poly 0x8408; same bit loop per data byte; bus = (crc ^ 0xFFFF), low byte then high byte.
Check: problem example 00 05 03 00 00 shows fa on the bus; tests want tk_header_crc = 0x05 = ~0xfa. So my functions return the value BEFORE inversion, as the header comment says.

Abbreviations: MS/TP and BACnet and CRC are defined in problem.md. "usage delay" is only named, not explained, but the limit 15 ms is explicit. I am not sure yet what "R8" inside the application means beyond the requirement table row R8. Also "two requests at the same instant from one station" means two frames arriving back to back, I think.

Values I must remember: slow point 0x80..0xFF, tk_point_read sleeps ~300.5 ms; reply due 250 ms; token first byte 15 ms; poll answer 15 ms; frame gap between 20 and 90 ms (reference 60 ms); at most 16 data bytes in a frame for me, longer ones are counted through and ignored.

Plan for this block: write src/tk_frame.c carefully (CRC, build, receive state machine) and test it with the host suite. The node will be the next block.

Feeling: confidence 3/5 on the CRC loop (the pseudocode is explicit), 2/5 on the C bit masks and the receive state machine at the edges.

## Block 1 end (~min 20)
Doing: I wrote tk_header_crc and tk_data_crc from the reflected loop in problem.md, then tk_frame_build. I first wrote everything including tk_rx_byte in one go, but I had way too many typed lines for one block, so I reverted the receive state machine to the stub and will write it next block. That felt a bit silly, but it keeps me within the block.
Expect: header CRC over 00 05 03 00 00 should return 05 (bus fa), and build should give the three example frames.
Result: not run yet; I decided to stop at the block boundary before running check, because tk_rx_byte is still a stub.
Feeling: confidence 3/5. The bit shifts and the ~ inversion are easy to mix up; I checked the example fa vs 05 twice. Frustration 2/5 with the typing limit.
Next: write tk_rx_byte (55 ff sync, 60 ms gap reset, header check, long-frame skip, data check) and run the host tests.

BLOCK DONE

## Block 2 (~min 21-57)
Doing: wrote tk_rx_byte: wait for 55 then FF (a second 55 kept as a new start), header bytes at indices 2..6, check byte at index 7 compared with ~tk_header_crc(buf+2,5), length above 16 counted through with skip=len+2, otherwise collect 10+len bytes and compare received low/high check with ~tk_data_crc(data,len). Gap reset when t_us - last_us > 60000 us (60 ms, inside the requested 20..90 ms). I had to compact the code because I was 4 typed lines over the hard 60-line allowance.
Expect: all 18 host cases PASS.
Result: check passed 18 of 18, no compiler warnings that I saw. The CRC values matched all three examples in the statement.
Feeling: confidence 4/5 on the codec now. Still a bit uneasy about t_us wrapping, but the run is 8 s so subtraction should be fine. Frustration 2/5 that my formatting cost extra minutes against the session clock.
Next: write src/turnkeeper.c — main loop with blocking wait (1 ms), answer polls, fast requests with type 6, slow requests with type 7 and a separate reader thread for tk_point_read, send at most one queued frame with the token then pass it to tk_successor().

BLOCK DONE

## Block 3, run 1 (~min 57)
Doing: wrote src/turnkeeper.c. Main loop waits in tk_bus_get with K_MSEC(1), then drains queued bytes with K_NO_WAIT. A token for me sends one ready slow answer or one queued report (not both), then the token to tk_successor(). Poll -> reply to poll. Fast request -> tk_point_read and type 6 reply with 81 point tag val_hi val_lo. Slow request -> type 7 Reply Postponed immediately, and a worker thread (K_PRIO_PREEMPT(6)) does tk_point_read so the main loop can keep answering tokens/polls; result goes through resq and is sent on a later token.
Expect: build and host tests pass; the run should show no turn/reply/idle errors. I am most worried about whether the 1 ms wait is idle enough and whether slow results sit waiting for a token (I prefer sending them over reports).
Result: run-twin passed everything on the first try: 18/18 host cases, simulation reached 8 s, busy 2% (limit 50%), all 16 checks green, score 38/38, verdict pass. My compacting to exactly 60 typed lines was just inside the hard limit.
Feeling: relieved, confidence 5/5. I was sure the slow-read thread or the report priority would break something, but the 1 ms wait and one-frame-per-token rule came out right. Slight frustration 2/5 that so much of my time went into counting typed lines rather than thinking about the protocol.
Next: the task is passed; I would only clean up the odd compact formatting if I had more time.

BLOCK DONE

