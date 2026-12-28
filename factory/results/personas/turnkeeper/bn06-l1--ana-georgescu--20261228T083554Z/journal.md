# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read the statement, header and test suite. This is MS/TP-style token passing with a lab-specific frame format. The codec is straightforward: reflected CRC-8/0x81 seed 0xFF and reflected CRC-16/0x8408 seed 0xFFFF, both returned pre-inversion. Receive parser must count through >16-byte data for other stations without emitting them (test expects the 300-byte frame ignored, not delivered truncated). Silence timeout 60 ms, checked against byte timestamps; 12 ms kept, 130 ms dropped.
Plan: implement tk_frame.c first and run the host check, then turnkeeper.c in the next block. I expect no surprises in the codec.

## Block 1, check (~min 29)
Did: wrote the whole codec (tk_header_crc, tk_data_crc, tk_frame_build, tk_rx_byte, plus the two L2 helpers). The rx parser drops frames with len > TK_MAX_DATA after counting through data+CRC, per the 300-byte test expectation.
Result: 18/18 host tests pass on the first try. The typed-line cost came out at 115 lines, so I am ending the block here rather than crowding turnkeeper.c into the same allowance.
Feeling: confidence 4/5, frustration 1/5. Codec is clean; next is the node logic and its timing rules.
Next: implement tk_run (token handling, poll reply, request reply, one queued report per token, blocking 1 ms wait for idle), then run the twin.

BLOCK DONE

## Block 2, start (~min 29)
Doing: wrote tk_run. Blocking tk_bus_get(K_MSEC(1)) for idle; on token send at most one queued report then pass token to successor; on poll reply type 2; on type-5 request read the point (after receipt) and answer type 6 with 81 point tag value_hi value_lo; ignore frames not addressed to self and unsolicited types. First bytes go out immediately on the token/poll since tk_bus_send is non-blocking here.
Expect: host tests still pass, idle and timing checks green; possible issue if any cut frame leaves a partial parser state, but the 60 ms gap resets on the next 0x55.
Next: run-twin.

## Block 2, run 1 (~min 49)
Result: run-01 passed everything, 32/32, 14/14 checks, idle 2% of never-idle. Done in one twin run, no hints.
Mentor notes / realism:
- Twin's own UART bytes take about 5 us each (observation: 8 RX bytes logged at 114955-114956), so collisions, byte times and turnaround are not exercised; documented in the statement, but a student can pass with code that would collide on real RS-485. Real board needs driver-enable timing and byte spacing.
- Framing/CRC rules are clear and worked examples match. Hidden expectation that >16-byte frames are counted and not delivered is only implied by the rx test; worth stating in the frame section.
- Broadcast address is not named (0..15 addresses vs a broadcast request in the plan); ignoring anything not addressed to self happens to work.
- Slow point read is 300.5 ms while R6 reply limit is 250 ms; in level 1 all requested points in this seed were < 128 so it works, but students taking slow points in L2 will hit a contradiction unless the rule is relaxed/stated.
- Idle metric is fair and easy with blocking tk_bus_get; 1 ms polling cost only 2%.
What students will struggle with: reflected CRC bit order and pre/post inversion, low-byte-first CRC-16, resetting a partial rx after >60 ms while keeping 2-12 ms gaps, sending exactly one report per token and still draining before 6 tokens, replying from a freshly read value (not a cached one), and tolerating a token frame embedded in a 300-byte frame body.

BLOCK DONE