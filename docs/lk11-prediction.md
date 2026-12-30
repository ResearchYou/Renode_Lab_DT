# lk11 prediction (MeterLink level 2 matrix), written before the first pod

Written at 10:42 local on 30 Dec, after the 19 mutant patches and 9 alternative patches were
written and apply with `patch -p1` from `reference/firmware-l2`, before any pod of this task.
Not edited afterwards. The model is `trusted/model/link.py`; the C lines are in
`reference/firmware-l2/src/meterlink.c` and `ml_frame.c`.

## Host model at seeds 1 and 2

Local `link.evaluate(link.fly(link.draw(2, seed), name), plan)` agrees with the orchestrator's
table in the brief for all 28 names and the reference:

| Name | Model s1 | Model s2 | always | sometimes |
|---|---|---|---|---|
| `stop_and_wait` | window-used | window-used | window-used | - |
| `window_4` | window-limit | window-limit | window-limit | - |
| `maxi_ignored` | frame-size | frame-size | frame-size | - |
| `rnr_as_rr` | not-ready | not-ready | not-ready | - |
| `no_resume` | idle-end,ignores,long,not-ready,once,reads,split,window-used | same plus retransmit | idle-end,ignores,long,not-ready,once,reads,split,window-used | retransmit |
| `no_retransmit` | idle-end,ignores,long,once,reads,retransmit,split,window-used | same | same | - |
| `t1_50ms` | retransmit | retransmit | retransmit | - |
| `t1_600ms` | retransmit | retransmit | retransmit | - |
| `t1_not_restarted` | retransmit | retransmit | retransmit | - |
| `ack_one` | ignores,retransmit,sequence,window-used | same | same | - |
| `resend_newest` | ignores,long,once,reads,retransmit,sequence,split | same | same | - |
| `resend_oldest` | retransmit | retransmit | retransmit | - |
| `resend_wrong_data` | long | long | long | - |
| `no_modulo` | window-used | window-used | window-used (+host-tests) | - |
| `dup_accepted` | once,sequence | once,sequence | once,sequence | - |
| `no_idle` | idle-end,sequence | idle-end,sequence | idle-end,sequence | - |
| `idle_500ms` | idle-end,ignores,long,not-ready,once,reads,split,window-used | same plus retransmit | idle-end,ignores,long,not-ready,once,reads,split,window-used | retransmit |
| `idle_from_connect` | idle-end,ignores,long,once,reads,split,window-used | same | same | - |
| `idle_keeps_sending` | idle-end,sequence | idle-end,sequence | idle-end,sequence | - |
| the 9 alternatives, `reference` | pass | pass | - | - |

Differences from the orchestrator's table: none.

## D2 lines: model lines and C lines changed, one line per name

Reference line numbers in `trusted/model/link.py` (class `Node` and its helpers); C line numbers
in `reference/firmware-l2/src/meterlink.c` unless `ml_frame.c` is named.

- `stop_and_wait`: model link.py:592-599 (`pump` window 1); C meterlink.c:124 (`ml_may_send(vs, va, 1)`).
- `window_4`: model link.py:592-599 (`pump` window 4); C meterlink.c:124 (`ml_may_send(vs, va, 4)`).
- `maxi_ignored`: model link.py:588-590 (`size` 64); C meterlink.c:129-131 (`chunk` capped at `ML_INFO_MAX`).
- `rnr_as_rr`: model link.py:525-531 (`kind == RNR` guard); C meterlink.c:69-72 (`stop_t1` removed), 171-177 (RNR branch removed so RNR takes the RR path).
- `no_resume`: model link.py:532-539 (`busy` cleared, `start_t1`, return before `pump`); C meterlink.c:177-184 (`start_t1()` and `return` instead of `send_again()`/`pump()`).
- `no_retransmit`: model link.py:583-586 (`start_t1` arms no timer); C meterlink.c:65 (`t1_active = false` in `start_t1`).
- `t1_50ms`: model link.py:425 (`self.t1` 50 000); C meterlink.c:14 (`T1_US 50000u`).
- `t1_600ms`: model link.py:425 (`self.t1` 600 000); C meterlink.c:14 (`T1_US 600000u`).
- `t1_not_restarted`: model link.py:570-581 (`acknowledge` leaves t1 and does not restart it), 603-606 (`start_t1` only when `t1_on` false); C meterlink.c:115-118 (`acknowledge` no longer clears or starts t1), 137 (`if (!t1_active) start_t1()` in `pump`).
- `ack_one`: model link.py:570-576 (`n = min(n, 1)`); C meterlink.c:111-113 (`if (n > 1) n = 1`).
- `resend_newest`: model link.py:617-628 (`first = vs - 1`); C meterlink.c:90-95 (`send_again` sends only `vs - 1`).
- `resend_oldest`: model link.py:617-628 (`last = va + 1`); C meterlink.c:90-95 (`send_again` sends only `va`).
- `resend_wrong_data`: model link.py:623-627 (`off = min(self.off, len(msg) - n)`); C meterlink.c:92-95 (same offset choice from `off`, `msg_len`, `sent_len`).
- `no_modulo`: model link.py:595-597 (`vs % 8` against `va % 8`: no send if difference >= window or negative); C ml_frame.c:101-104 (`ml_may_send` returns `s >= a && s - a < window`).
- `dup_accepted`: model link.py:542-548 (`ns != vr` guard skipped); C meterlink.c:185-191 (duplicate guard and unused `ns` removed).
- `no_idle`: model link.py:480-487 (`arm_idle` returns); C meterlink.c:84-88 (`arm_idle` only sets `idle_active = false`).
- `idle_500ms`: model link.py:426 (`self.idle` 500 000); C meterlink.c:15 (`T_IDLE_US 500000u`).
- `idle_from_connect`: model link.py:480-487 (`arm_idle` returns unless connecting); C meterlink.c:169 (`arm_idle()` call outside connect removed).
- `idle_keeps_sending`: model link.py:495-498 (`idle_out` skips `reset`); C meterlink.c:234-238 (`reset_state()` removed from the idle expiry).
- `poll_10ms`: model link.py:467-468 (`delay = 10 000 - now % 10 000`); C meterlink.c:240 (receive wait capped at `10000u`).
- `slow_15ms`: model link.py:469-470 (`delay = 15 000`); C meterlink.c:266-267 (`k_usleep(15000)` before `handle_frame`).
- `rr_always`: model link.py:564-565 (`out` RR before the answer); C meterlink.c:207-210 (`out(ctrl_s(ML_RR, vr), NULL, 0)` after the register read, before the message).
- `extra_flags`: model link.py:473-477 (two `FLAG` bytes before the frame); C meterlink.c:57-60 (two `ML_FLAG` bytes sent before the built frame).
- `t1_250ms`: model link.py:425 (`self.t1` 250 000); C meterlink.c:14 (`T1_US 250000u`).
- `relative_waits`: model link.py:448-454 (`timer` adds `TICK`); C meterlink.c:63-70 (`late_tick` rounds both deadlines up to the 500 us tick), 87 (`arm_idle`).
- `idle_poll_100ms`: model link.py:483-493 (`arm_idle`/`idle_poll` every 100 ms against `heard`); C meterlink.c:31 (`heard`), 84-89 (`arm_idle`), 234-242 (100 ms poll, ends only after `T_IDLE_US`).
- `half_frames`: model link.py:588-590 (`maxi // 2`); C meterlink.c:129-131 (`chunk` capped at `maxi / 2`).
- `paced_5ms`: model link.py:607-609 (one frame then 5 ms pace timer); C meterlink.c:137-138 (`k_msleep(5)` after `start_t1` in `pump`).

## Rows I expect to differ on the twin, and why

At level 2 the reference has the timer, so the level 1 `spec-delta` cause (the model's t1 resend
with no C timer) is gone. Two differences remain possible:

- The reader logs a byte at its own time, the model logs a frame's bytes at once. In `link.Sim.send`
  every TX line of a frame is appended at the call with future timestamps, and a burst sent in one
  model tick gives all its frames timestamps from the same start. `ReaderPeer` logs each byte as it
  goes, so the order of a burst's bytes, a reply, and a reader ACK or noise frame differs from the
  model log around their overlap. Checks that count reader TX lines before a reply (`sequence`,
  `once`, `retransmit` anchor, `window-used`) are the ones that can move, as `fcs_unchecked@s1`
  did at level 1. I expect this only on rows that send a burst or a retransmission while the reader
  is also transmitting or has just sent a frame/noise: `dup_accepted`, `ack_one`, `resend_newest`,
  `resend_oldest`, `resend_wrong_data`, `rnr_as_rr`, `no_resume`, `idle_500ms`,
  `idle_from_connect`, `idle_keeps_sending`, `no_retransmit`, and perhaps `t1_50ms`/`t1_600ms`.
- Timing margins rounded to the 500 us tick: `paced_5ms` fills a four-frame window at about 15 ms
  against the 25 ms limit (about 20 ms when each sleep rounds up a tick); `poll_10ms` and
  `slow_15ms` add up to 10/15 ms against the 100 ms answer, resume and first-part limits;
  `relative_waits` is late by up to 500 us. I expect all nine alternatives to pass, with
  `paced_5ms` the nearest to the burst limit.

## Host suite on the patched codecs

Only `no_modulo` changes `src/ml_frame.c` among the 28 level 2 patches. `LEVEL=2 bash
firmware/tests/run.sh PATCHED.c` fails it (5 cases: 4 passed, 1 failed; `ml_may_send_examples`,
because `(1, 6, 4)` has `vs % 8 - va % 8` negative and the model sends nothing). The other 27
patches leave `ml_frame.c` as the reference, which passes the LEVEL=2 suite (5 cases: fcs, build,
rx, may_send, acked). So `host-tests` goes in `always=` only for `no_modulo`.

## Calibration

`reference@s1` passes all checks; the graded starter fails `host-tests` only; `window_4@s1` with
`ML_RUN_ANYWAY=1` fails `window-limit` and nothing else.