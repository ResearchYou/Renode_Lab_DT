# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md, meterlink.h, ml_frame.c, meterlink.c, the host tests, ml_io.c, renode/README.md.
First impressions: this is a data-link protocol with modulo-8 sequence numbers and a CRC check. The level 1 code already passes framing, connect, sequence. I have to add window, retransmission, not-ready, repeated request and idle timeout.

Terms I had to check in the statement:
- FCS = "frame check sequence (FCS): the 16-bit CRC after the information" (defined).
- CRC-16/X-25: statement gives polynomial 0x1021 reflected 0x8408, start 0xFFFF, final XOR 0xFFFF and the code is already written and the test vector 123456789 -> 906E checks it. I do not know what "X-25" means (not defined), but the code + example are enough.
- HDLC: only named in the introduction, never defined. Not needed for the equations I think.
- RR / RNR: defined in the Terms table as ready / not ready.
- N(S), N(R): send number, receive number, defined.
- "validator": used in the rules ("Limit: exact. Check ... validator") but never defined in the statement. I assume it is the invisible grader that reads reader.log.
- "TA": not in problem.md at all; the brief mentions "TA's hint ladder". Probably teaching assistant.
- "burst": defined in Terms; "foreign frame", "cut frame", "noise" defined.

Math written before coding:
- Send numbers 0..7 modulo 8. Unacknowledged frames are va, va+1, ..., vs-1 (mod 8), so
  outstanding = (vs - va) mod 8 = (vs - va) & 7.
  ml_may_send: true iff outstanding < window.
  Check test: vs=1,va=6 -> (1-6)&7 = 3 < 4 -> true. vs=2,va=6 -> 4 < 4 -> false. Good.
- Receive number nr acknowledges up to nr-1. Distance from va to nr is n = (nr - va) & 7.
  If n <= outstanding then n frames are newly acknowledged, else nr was never sent -> 0.
  Tests: (7,6,2): out=4, n=1 -> 1. (2,6,2): out=4, n=4 -> 4. (3,6,2): out=4, n=5 -> 0. Good.
- Window announced by connect: info bytes window (01..04) and max info field.
- Long answer: total message length 5 + value_len (<=905). Offset must be uint16_t or size_t, not 8-bit. Chunk size up to announced max, at least 16.

Doing: implement ml_may_send and ml_acked in ml_frame.c.
Expect: host suite LEVEL=2 goes green, starter then fails only the listed model checks.
Result: check says 5 cases: 5 passed, 0 failed, including ml_may_send_examples and ml_acked_examples. 8 typed lines, block still 20 min.
Feeling: confidence 3/5, frustration 1/5. The pure maths is clear; the state machine for ml_run is the hard part.
Notes for next block (plan, not code yet):
- State I need: window (1..4), max field (>=16 up to 64?), vs, va (oldest unacked), vr, connected, not_ready flag.
- Keep sent frames' offsets/control to retransmit. Since answers are at most 905 bytes and max field up to 64, at most ~57 frames, but window max 4, so I could keep a ring of outstanding frames or just store the current answer message and offsets list. The statement says "keep the frames sent, their offsets, and the retransmission timer."
- Timer: 200 ms (I may choose 170..300). Restart on sending any information frame and when an acknowledgement moves forward; stop while not ready. When it expires resend all outstanding from va, in order, within 25 ms of each other.
- On ack nr: if ml_acked(nr, va, vs) > 0, va = nr, advance window, if more answer to send send at once.
- On RR after RNR: resend everything from its R at once.
- Repeated request: if ns == (vr-1)&7 and same request? R14 says a request frame received again is not answered again; send ready for it. Need to distinguish old repeated frame vs out-of-order. I will think about this carefully next block.
- Idle: good frame for me resets 2 s deadline; after 2 s connected=false, refuse until new connect. Survive 1.0-1.4 s silence.

BLOCK DONE

## Block 2, start (~min 20)
Re-read rules R8-R15 carefully before touching ml_run.
Definitions I still find vague (not defined in the statement): "validator", "HDLC", "CRC-16/X-25" (only name), "TA" (not in problem). "R" and "S" in control table are defined in Terms.
State needed (equations):
- outstanding count: out = (vs - va) mod 8.
- window announced w in 1..4; max field m in 16..64 (clamp to ML_INFO_MAX=64 for my 64-byte arrays).
- Send new information frame only if connected, !not_ready, msg_off < msg_len, and out < w (ml_may_send).
- Frame info chunk = min(m, msg_len - msg_off). Store copy in sent[vs] for retransmission (S number is its index, so retransmit from va in order uses ctrl_i(s, vr) with current vr to satisfy R6, same S).
- Retransmission timer: dead = now + 200 ms on every information frame send, and on any ack that moves va forward (if frames remain); stopped while not_ready and when va == vs. On expiry resend all out frames from va in order, then restart timer by resending.
- On RR after RNR: clear not_ready, process N(R), resend all from its R immediately (my va after ack), then pump new chunks.
- On RNR: process N(R) ack, set not_ready, stop retx timer.
- Repeated request frame ns == (vr-1)&7: send RR only, no append, no reg read.
- New in-order frame ns == vr: vr = (vr+1)&7; append; if incomplete send RR else answer; answer frame's R carries the ack.
- Idle: reset 2 s deadline on any good frame with my address; on expiry connected=false and clear all pending state; refuse until connect. Foreign frame ignored before arm_idle.

Doing: replace state variables with level 2 state, add arm_retx and take_ack helpers.
Expect: build still fine; no behaviour change until handle_frame is wired.
Result: edited meterlink.c state (window, max_info, va, not_ready, tx_timer, msg_off, sent[8]) and added arm_retx/take_ack. typing-left says 23 typed lines, block still 20 min.
Feeling: confidence 3/5, frustration 2/5. I keep worrying whether retransmitted frames must use the current R; R6 says R on every frame sent is checked, so I will rebuild the control byte with current vr when resending. Still unsure about "a good frame for you... of any kind" and whether disconnect should cancel the idle timer; I assume harmless.
Next block: add retransmit_all and pump, wire connect/disconnect/window parsing.

BLOCK DONE

## Block 3, start (~min 40)
Doing: add retransmit_all (resend all outstanding from va with stored info and current vr, restart timer) and pump (send chunks min(max_info, rest) while connected, not not_ready, ml_may_send).
Expect: still compiles; wiring comes next.
Result: both helpers added, typing-left says 27 typed lines this block, still 20 min.
Feeling: confidence 3/5, frustration 2/5. It is slow but I do not want to exceed the typing pace and lose the block.
Next block: wire handle_frame (connect parsing window/max_info, RNR/RR acks, repeated request, split request, long answer via pump) and timer in ml_run.

BLOCK DONE

## Block 4, start (~min 60)
Doing: wire connect (parse window=f->info[0], max_info clamped to ML_INFO_MAX, reset va/vs/vr/pending/not_ready/timer), disconnect (clear pending and timer, accepted), and RR/RNR handling (RNR: take its ack then not_ready=true and timer off; RR: clear not_ready, take ack, if it was RNR retransmit all from va, then pump).
Expect: build ok; window info stored; next block handles info frames and pump on answer.
Result: edited connect, disconnect and is_s branch. 26 typed lines this block, 20 min.
Feeling: confidence 3/5, frustration 2/5. Noticed that R2 says a connect is accepted even when a connection is still open, so resetting va=0 and vs=0 on every connect is right.
Next: information frames (N(R) ack, repeated request, split request) and answer split/pump.

BLOCK DONE

## Block 5, start (~min 80)
Doing: in handle_frame for information frames: take N(R) ack from ctrl via take_ack; if ns == (vr-1)&7 treat as repeated request (RR only, no append, no reg read) and pump; if ns != vr send RR with R=vr and pump; if in order advance vr (mod 8), append, if incomplete RR+pump; when complete read register, build msg, set msg_len=5+n, msg_off=0, pump().
Expect: long answers now split in max_info chunks and fill window; split requests acknowledged; repeated requests no new READ line.
Feeling: confidence 2/5, frustration 3/5. This is the delicate part; I am afraid of forgetting one branch.
Result: wired information frames, repeated-request check, long-answer pump, and retransmission timer expiry + wait cap in ml_run. 29 typed lines this block, 20 min. Did not run twin yet because I wanted the whole state machine in first (statement says starter fails host-tests until ml_may_send/ml_acked, which already passed).
Next block: run-twin once to see build + which checks pass, then fix from report.

BLOCK DONE

## Block 6, run 1 (~min 100)
Doing: first twin run after completing the level 2 state machine.
Expect: build and host-tests green; window/split/long/not-ready/retransmit/once/idle-end mostly green, maybe some timing or repeated-frame bug.
Feeling: confidence 2/5, frustration 2/5, a bit nervous because I cannot compile meterlink.c natively with check.
Result: run-twin passed everything: 44 of 44 points, 18/18 checks, verdict pass, 35.7 s simulated. Build, host 1171/1171, framing, connect, reads, split, sequence, ignores, long, frame-size, window-limit, window-used, not-ready, retransmit, once, idle-end all green. I did not need a hint or a second run.
Feeling after: confidence 5/5, frustration 1/5. Relieved; the equations for the window and the cumulative acknowledgement were the key.
Note for the feedback: the statement uses several undefined words (HDLC, X-25, validator, TA) and the timing rules R10/R12/R13 are dense, but the worked examples and starter comments were enough.
Next: write feedback.json if the harness asks.

BLOCK DONE