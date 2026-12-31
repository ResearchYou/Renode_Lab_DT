# Journal of Ioana Popescu

## Block 1, start (~min 2)
Read the problem once top to bottom. It is a lot of text, especially all the HDLC abbreviations. I understand level 1 starter already works; I need to fill in `ml_may_send` and `ml_acked` first (source: problem.md "How to run" / "Where to start"). I used modular distance `(vs - va) & 7` for outstanding frames, and for `ml_acked` I count frames from va to nr if nr is among sent frames, otherwise 0. Expect: host suite green with LEVEL=2. Feeling: confidence 3/5, anxiety 3/5 because I am not sure about all the level 2 rules yet.
Result: `check` says all 5 host cases pass. Good start.
Next: read the level 2 TODOs in meterlink.c and plan the window/frames.

## Block 2, ~min 35
Doing: started level 2 in `meterlink.c`. Added state for window, max field, `va`, paused, 16-bit answer offset, per-send-number frame offsets/lengths, and a 200 ms retransmission timer. Added helpers `arm_tx`, `stop_tx`, `send_info`, `send_more` (cuts answer at `max_info`, sends while `ml_may_send`). I tried to add retransmit/ack helpers too but `typing-left` said 64 lines over the 50 allowance, so I removed them for the next block (source: typing-left output).
Expect: not running yet; next block wires connect/disconnect/ack/retransmit and request handling.
Feeling: confidence 3/5, anxiety 4/5. The window numbers modulo 8 are tricky for me; I keep re-reading R6/R9/R13 to be sure `vs` vs `va` direction is right.

## Block 3, ~min 85
Doing: added `retransmit` (resend from `va` to `vs`, old `S`, current `vr`) and `take_ack` using `ml_acked`. Wired connect to save window/max, reset `va`/`vs`/`vr`, paused and timer. Wired RNR to pause/stop timer, RR from paused to clear pause and retransmit plus `send_more`. Wired I-frame acknowledgement via `take_ack`.
Expect: compiles; long answers still only send one frame because I have not replaced the level 1 send at the bottom yet, and main loop does not check timeout yet.
Feeling: confidence 2/5, frustration 3/5. There are many `TODO`s and I am jumping between R9/R12/R13; I hope I do not mix up "ready" control bit with "ready" RNR pause.

## Block 4, ~min 105
Doing: replaced the old one-frame answer send with `msg_off = 0; send_more();` so long answers are split by `max_info` and limited by window. Arm idle on any addressed good frame. On idle timeout stop timer/pause. In main loop, retransmit when 200 ms timer expires and include `tx_deadline` in the `ml_byte_get` wait.
Expect: long reads and split frames should now work; window/retransmit maybe. Running the twin to see the report.
Result: 24/44, framing/connect/sequence/not-ready/retransmit/frame-size/window-limit pass. Long read fails: `N(S) 5, the next one due, was never sent`; R10 says 0 of 4 frames in flight. I see the bug: on a normal RR acknowledgement I take the ack but never call `send_more()`, only when paused. I fixed the RR branch to always call `send_more()` after optional retransmit.
Expect: window opens after RR and remaining frames go out; short/split/repeated should follow.
Second run: 41/44! Only `long` fails: register 22d7, 892 bytes, wrong. I see `frame_off` is `uint8_t`, so offsets over 255 get truncated and retransmitted frames point to wrong data. Changed `frame_off` to `uint16_t` (source: problem.md TODO "an answer can be longer than 255 bytes; keep offsets wider than 8 bits").
Expect: long read whole and 44/44.
Result: 44/44, all 18 checks pass! Long read is whole now.
Feeling: confidence 5/5, huge relief. The modulo arithmetic and the timer were the hardest part; I re-read R13 many times.

BLOCK DONE

