# Journal of Andrei Ionescu

## Block 1, before first run (~min 8)
Read the starter code first, then skimmed problem.md. The frame codec looks fine, only the two L2 stubs were missing (tk_next_address skips self, tk_slot_us is 500ms + 10ms/addr). For the rest I rewrote turnkeeper.c in one go: worker thread for slow point reads with a message queue, Reply Postponed for slow requests, deferred replies sent with the token, token retry/search state machine with 27ms timeouts, new-master poll every 50 tokens, and a 1ms blocking receive loop so the CPU sleeps. No HAL here, just Zephyr threads/msgqs.
Expect: host tests pass, maybe the twin complains about some timing edge.
Result: check 24 of 24 passed; compiler stayed quiet.
Feeling: confidence 4/5, frustration 1/5.
Next: run-twin to see the level 2 checks.

## Block 1, after run 1 (~min 24)
Result: 18/22 checks, 44/55. All the level 2 features I wrote passed (retry, search, new-master, lost-token, postponed, deferred, sole, idle 2%). Four failed: poll-rate, ignores, turn, frame-gap.
Looked at bus.log: the embedded 300-byte noise frame from station 5 (our successor) made my receiver drop the frame and then my 27ms retry fired in the middle of that long frame, so I sent a token at 740988 while the bus was still transmitting. That also kicked me into search, so I polled twice with 0 tokens between, and I ended up finding station 8 and changing successor instead of letting station 5 continue.
Fix: treat any bus byte as activity (refresh last_act), do not run timeout sends while rx.skip is active (long frame being counted through), and if the long frame header came from my successor treat it as successor started (ST_IDLE), same as a valid frame. Partial/cut frames (only 3 bytes, no full header) still time out and retry after 27ms, which the cut test needs.
Expect: no spurious token during the long noise frame, poll-rate and ignores/turn pass, maybe frame-gap too.
Feeling: confidence 3/5, frustration 2/5. The emulator timing is a pain to trace in bus.log.

## Block 1, after run 2 (~min 38)
Result: 20/22, 49/55. poll-rate and frame-gap fixed. ignores/turn still fail: at 1641494 I sent a retry token to 4 right after a badhdr frame from 4 ended at 1620651. The successor did start (it transmitted 8 header bytes), just with a bad header CRC, so my code did not see a valid frame and thought it was silent for 27ms. I need to count the header bytes: any 8 bytes on the bus after my token means the successor started. A cut frame of only 3 bytes still times out and retries, which is what retry wants.
Fix: keep rx_count reset when giving/retrying a token, and go ST_IDLE once 8 bytes have arrived.
Expect: no bogus retry after badhdr; 22/22 if nothing else broke.
Result: run 3 passed 22/22, 55/55 points, verdict pass. All level 2 checks green.
Done. Zephyr msgqs and threads work fine once you figure out the blocking receive loop; Renode bus.log is usable but you really have to trace timestamps by hand.
Feeling: confidence 5/5, frustration 1/5.
BLOCK DONE

