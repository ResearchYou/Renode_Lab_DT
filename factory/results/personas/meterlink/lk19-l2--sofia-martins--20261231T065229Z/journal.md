# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading the problem carefully. This is "the window", level 2, built on a level 1 starter.
Terms I had to look up because they are not defined here or I did not know them:
- HDLC: given as "High-Level Data Link Control", fine.
- CRC-16/X-25: the parameters are given (poly 0x1021 reflected 0x8408, start 0xFFFF, final XOR
  0xFFFF), so I can implement it; the "reflected in and out" wording is a bit unclear but the
  starter code already has ml_fcs and the worked example 123456789 -> 906E, so I trust it.
- FCS = frame check sequence, stated.
- modulo 8 and N(S)/N(R) are explained in the table; I know modulo arithmetic.
- "ready" and "not ready" are given as control bits 0001 / 0101.
- "cut frame", "foreign frame", "noise", "void", "burst" are defined in the Terms table.
Things that confuse me:
- R12 says "send again at once everything from its R" and example E7 says "sends again from
  S=6: 6c is the old S=6 with the current R=3". Why does the control byte 0xc1/0xc5 have R=6
  in bits 7..5? 0xc5 = 1100 0101 -> R = 110 = 6, kind 0101 = RNR. OK, that matches.
- The statement's "The starter ... fails on exactly these checks" list is useful for me to know
  what still needs work after host tests.

Doing: first the two pure functions TODO(level 2).
Math before coding:
- Let d = (vs - va) mod 8 = number of unacknowledged frames (va oldest unacknowledged,
  vs next send).
  ml_may_send: true iff d < window.
  Check MAY cases: (vs=1, va=6, w=4): d = (1-6) mod 8 = 3 < 4 -> true.
                   (vs=2, va=6, w=4): d = (2-6) mod 8 = 4 < 4 -> false. Matches.
- ml_acked: number of frames newly acknowledged = (nr - va) mod 8, but only if this is
  <= d = (vs - va) mod 8 (nr lies in the sent window, including nr == vs meaning all acked).
  If nr == va -> 0. If (nr-va) mod 8 > d -> nr was never sent -> 0.
  Check ACK cases: (nr=7, va=6, vs=2): d=4, (7-6)=1 <=4 -> 1. Matches.
                   (nr=2, va=6, vs=2): d=4, (2-6) mod 8=4 <=4 -> 4. Matches.
                   (nr=3, va=6, vs=2): (3-6) mod 8=5 >4 -> 0. Matches.
In C, modulo-8 difference is (uint8_t)((vs - va) & 7).

Expect: LEVEL=2 host suite goes all green (5 cases groups).
Result: `check` shows 5 cases: 5 passed, 0 failed. Both ml_may_send and ml_acked pass.
Feeling: confidence 3/5 (the pure functions are easy maths), frustration 1/5. The C plumbing
and timing rules are what worry me; the statement is long.
Next: I started changing the state in meterlink.c to keep va, window, max_field, the eight
sent-frame copies and the retransmission timer state. I planned the whole window algorithm in
my head before typing. Next block I write the sending / retransmission helpers.

## Block 1, end (~min 20)
Typed 21 new lines this block, within the 30-line pace. BLOCK DONE

## Block 2, start (~min 20)
Doing: wrote the sending helpers in meterlink.c: send_slot, send_new (fills the window while
ml_may_send is true, splitting the answer at max_field), resend_all (repeats va..vs-1 in order
with the current R = vr), take_ack (uses ml_acked, moves va, restarts or stops the timer),
arm_retx (200 ms).
Math check for window: after ack, va = (va + acked) mod 8; timer restarts only if frames remain
unacknowledged (va != vs), else stopped. This matches R13 "timer restarted on a send or when an
acknowledgement moves forward".
Not yet wired into handle_frame/ml_run, so the build may warn about unused static functions.
Expect: next block wires the rules and the main loop; then first twin run.
Feeling: confidence 3/5, frustration 2/5 — the rules are dense and I keep re-reading R10-R15.
BLOCK DONE

## Block 3, start (~min 53)
Doing: wired everything into handle_frame and ml_run:
- connect resets vs=vr=va=0, stores window=f->info[0], max_field=f->info[1] (clamped to 64),
  clears msg/req/busy/retx; disconnect clears and accepts.
- RR/RNR: take_ack from N(R); RNR sets peer_busy and stops the timer; RR clears peer_busy,
  resends all outstanding at once, then fills the window (send_new).
- I frame: take_ack, if N(S) != vr send RR(vr) only (this is the repeated-request rule R14, no
  new ml_reg_read), else vr=(vr+1) mod 8, append, ready if incomplete, else read register,
  build answer, msg_off=0, send_new.
- ml_run: idle timeout clears the association (2 s); retransmission timeout calls resend_all;
  wait is min(100 ms, idle remaining, retx remaining).
Expect: firmware should build and most checks except possibly timing edge cases should pass.
Feeling: nervous about the first twin run; 50 typed lines this block so 33 minutes.
Next: run-twin.

## Block 3, run 1 (~min 86)
Result: ALL PASS, 44 of 44 points, 18/18 checks, verdict pass. Even long reads, window,
not-ready, retransmit, repeated request and idle-end are green on the first try.
Feeling: confidence 5/5, relief 5/5. I am honestly surprised; I spent most of the time on the
modulo-8 arithmetic and re-reading the rules before typing.
BLOCK DONE