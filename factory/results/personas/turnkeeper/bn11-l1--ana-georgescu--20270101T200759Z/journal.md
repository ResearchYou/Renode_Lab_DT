# Journal of Ana Georgescu

## Block 1 (min 0-31)
Read problem.md once, then firmware/include/turnkeeper.h, tk_io.c, test_frame.c.

Wrote src/tk_frame.c: reflected CRC-8 (0x81, init 0xFF) and CRC-16 (0x8408, init 0xFFFF), builder, and a byte receiver that syncs on 55 FF, counts through frames longer than 16 bytes without inspecting them, resets on a 60 ms gap, refills on 55 55 FF, and checks both CRCs.

Expect: all host examples pass.
Result: first check failed to compile — header declares `tk_slot_us(uint8_t self)` but test_frame.c calls it with the address and expects 500000 + 10000*a. Fixed the signature to one argument; that is a header/test mismatch worth flagging (level 2 only, does not affect level 1). Second check: 18 of 18 passed.

Feeling: confidence 4/5, frustration 1/5. The codec is straightforward. The header's parameter name for tk_slot_us is misleading.

Realism note for mentors: the twin's UART TX takes ~5 us for a whole frame, so students never see turnaround/byte timing; code that blasts a data frame and immediately the token would collide on real RS-485 if DE is not handled. Fine for level 1 but say so. Also the interface calls the outbox getter "takes" — I intend to call it only when I will actually transmit in that token, to avoid pulling a report out early.

Next: write turnkeeper.c: blocking receive thread plus two (four) slow-read worker threads; immediate replies to poll/request; postpone slow points; on token send at most one queued report or ready deferred answer, then token to successor.

BLOCK DONE

## Block 2, run 1 (~min 61)
Wrote src/turnkeeper.c: blocking tk_bus_get loop at priority 5; four slow-read worker threads (priority 6; tk_point_read sleeps so one worker per concurrent slow request); immediate poll reply (type 2) and fast request reply (type 6); slow request gets immediate type 7 and a worker read; on token send at most one data frame (oldest held report or a ready deferred answer, alternating when both are pending), then token to tk_successor(). Native check: 18/18 pass.

Expect: build/host-tests/idle/frame-check/ignores/turn/token/poll-answer/reply/postponed/deferred/outbox/one-frame/frame-gap all green. Worry: whether tiny writes on twin make the token path race-free and whether 4 workers x 1 KB stack is fine.

Result: PASS, 38/38, 16/16 checks, seed 945117753. Busy 2% (12.7M of 790M instructions), simulation 8.01 s. First try.

Feeling: confidence 5/5, satisfaction high. Clean, small solution; no hints needed.

Mentor notes / realism issues to explain:
- The twin's TX is instantaneous (~5 us per frame), so the RS-485 DE turnaround and inter-frame spacing on real hardware are invisible; on a real bus you need a small turnaround/gap and token hold time. Students could pass while writing code that collides on real RS-485.
- Header declares tk_slot_us(uint8_t self) but test_frame.c passes the address and expects 500000 + 10000*a (level 2 only). Confusing parameter name.
- Slow point reads block for 300.5 ms, so students who call tk_point_read in the bus loop will miss token/poll deadlines; the statement hints "any thread" but does not say "use a worker thread". That is the main architectural hurdle.
- tk_outbox_get is named "takes"; calling it just to peek removes the report, so you must either hold it locally or call only when sending. Worth a sentence in the statement.
- "Two requests for slow points can be waiting at once" means one worker thread is not enough if both must be sampled promptly; two workers are needed (I used four slots).
- Level 1 has no key/idle diagnostic in the report beyond pass/fail, and the seed is random; my first run passed cleanly. Good calibration lab, realistic protocol rules, though the instant UART hides the timing that makes MS/TP interesting on real wire.

BLOCK DONE