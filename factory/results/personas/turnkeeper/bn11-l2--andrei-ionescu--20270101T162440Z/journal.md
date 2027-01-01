# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter first: turnkeeper.c is a clean level-1 state machine (poll reply, request reply, postponed slow reads, one queued frame per token). tk_frame.c has two stubs for level 2. Skimmed problem.md after; the new rules are R10-R13/R16/R17. This is basically BACnet MS/TP token recovery, I know the idea from CANoe logs.

Plan: fill in tk_next_address and tk_slot_us, then add a state machine in turnkeeper.c (ring, poll wait, retry, search, sole) driven by a 1 ms timed receive loop instead of K_FOREVER. Wrote the whole chunk before running (about 115 typed lines, over my 70-line pace so ~33 min this block, but I want it compiling on the first try).

## Block 1, check (host)
`check`: 24 of 24 passed, tk_next_address and tk_slot_us correct.

## Block 1, run 1 (~min 33)
Doing: first run of the full state machine.
Expect: most checks pass; maybe timing details on retry/search/sole need tuning.
Result: build failed: `next_poll` function collides with my `next_poll` timestamp variable. Annoying, host `check` does not compile turnkeeper.c (it only compiles tk_frame.c), so this slipped through. Renamed the function to pick_poll. The twin queue was busy for 10 minutes, not my time.

## Block 1, run 2 (~min 34)
Doing: rerun after renaming pick_poll; no behavior change.
Expect: now it actually runs.
Result: 19 of 22 checks pass (46/55 points): retry, search, new-master, lost-token, sole, poll-rate, idle all green. Three reds:
- ignores/turn: I sent a retry token to 4 at 687003, right after a badhdr frame from 4 ended at 666286; check says the badhdr asks nothing of me so I owe no frame. My retry timer was fixed 25 ms from my own token at 660504, so the retry landed only 20.7 ms after the bad frame. I should restart my successor-wait deadline on any received byte, so the retry comes 25-30 ms after the bad frame ends.
- frame-gap: request from 11 at 1153805 never answered. Looking at bus.log, station 11's frame is paused 6 ms after 6 bytes, and a token 4->7 is transmitted inside the gap. My single-buffer parser mixes the token bytes into station 11's header, fails the header CRC and loses the request. I need the receiver to suspend an unfinished frame when a nested 55 FF frame starts, parse/skip the nested frame, then resume the outer frame.
Feeling: confidence 4/5, frustration 3/5. Host `check` didn't catch the turnkeeper.c name clash, that cost a twin run; the nested-frame thing is weird for a UART but I see it in the log.
Next: block 2, fix the retry deadline reset on RX bytes and add nested-frame handling in tk_rx_byte.

BLOCK DONE

## Block 2, start (~min 33)
Doing: rewrote tk_rx_byte with a small saved-frame stack: a nested 55 FF suspends the outer partial frame, a valid nested frame is returned and the outer resumes, a failed nested frame is replayed into the outer frame. Also restart the RETRY/RETRY2 deadline on every received byte (28 ms), so a badhdr frame in the gap pushes the retry out to ~28 ms after it ends instead of 20 ms.
Expect: ignores, turn and frame-gap go green; retry/search still within 18-42 ms windows.
Running `check` first (waiting in the queue).
Check: 24/24 host cases still pass; frame-gap now passes in the twin.

## Block 2, run 3 (~min 54)
Result: 20 of 22 checks pass (49/55), frame-gap fixed. Still ignores/turn: at 1140998 I sent a retry token to 5, 28.4 ms after a badpoll frame from 5 ended at 1112596. The poll was corrupted so I ignored it, but station 5 itself timed out its poll reply and sent its token to 7 only 33.3 ms after the badpoll end. My retry at 28.4 ms beat it and got logged as a reply to the badpoll.
Next: extend the retry deadline to 35 ms after a received byte, so station 5's own token arrives first and cancels my retry.

## Block 2, run 4 (~min 56)
Result: 19 of 22 (46/55). 35.7 ms gap after baddata still flagged on ignores/turn; so any byte from the successor while I wait for it means the successor did start, and I should not retry (go back to RING on the first received byte instead of waiting for a valid frame). Also poll-answer broke: no reply to a valid poll from station 4 that was interleaved byte-for-byte with its token; my nested parser lost the poll when the next byte after a nested 55 wasn't FF. Fixing both: cancel RETRY on any received byte, and replay a failed nested 55 candidate into its parent.

## Block 2, run 5 (~min 57)
Result: 21 of 22 checks pass (52/55); ignores and poll-answer green. Only `turn` left: at 11081073 I sent a token to 6 with the bus busy. After station 13 died, my slot timeout made the token at 11075899 (R10 allowed). When station 6's first byte arrived I set state back to RING, but `last_frame` still pointed at the dead frame 530 ms earlier, so the RING no-token timer fired again immediately and I sent token on every received byte. Fix: update `last_frame` on every received byte, not only on a complete valid frame.

## Block 2, run 6 (~min 59)
Result: 55 of 55 points, 22/22 checks pass, verdict pass. Seed 1764203362. idle 2%, all token recovery, search, poll rate, sole, frame gap and reply checks green.
Feeling: confidence 5/5, satisfaction 4/5. The protocol state machine was straightforward for an STM32/CAN person, but the frame parser needing to survive interleaved frames and the twin's quirk of a bad CRC frame cancelling my retry were not obvious from the statement; I burned several twin runs on those. Host `check` not compiling turnkeeper.c was also a trap.

BLOCK DONE