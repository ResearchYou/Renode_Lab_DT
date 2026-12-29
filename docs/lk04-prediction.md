# lk04 prediction (MeterLink build step 2, without grade.py), written before any pod

Written 30 Dec 2026 01:46 local, before the first lk04 pod.

## D3 host suite: five named cases (one per pure function), predicted verdicts

The suite has five named cases: `ml_fcs_examples`, `ml_build_examples`,
`ml_rx_byte_examples`, `ml_may_send_examples`, `ml_acked_examples`, covering the worked
examples of SPEC section 7 (FCS 2 vectors; build 6 frames; rx 4 examples; may_send 2 tuples;
acked 3 tuples).

| Case | stubs | -DWRONG_FCS_INIT | -DWRONG_NO_STUFF | -DWRONG_ACK_NO_MOD |
|---|---|---|---|---|
| `ml_fcs_examples` | FAIL | FAIL (0x0000 start gives other checks) | pass | pass |
| `ml_build_examples` | FAIL | FAIL (wrong check bytes) | FAIL (info 0x7E is not escaped) | pass |
| `ml_rx_byte_examples` | FAIL | FAIL (ml_fcs rejects the good frames) | pass | pass |
| `ml_may_send_examples` | FAIL | pass | pass | pass |
| `ml_acked_examples` | FAIL | pass | pass | FAIL ((2,6,2) expected 4, got 252) |

Predictions of the count lines: stubs `5 cases: 0 passed, 5 failed`; smoke
`5 cases: 5 passed, 0 failed`; `WRONG_FCS_INIT` `5 cases: 2 passed, 3 failed`;
`WRONG_NO_STUFF` `5 cases: 4 passed, 1 failed`; `WRONG_ACK_NO_MOD` `5 cases: 4 passed, 1
failed`. The five suite runs are predicted to exit nonzero only for the 0/5 and 4/1
lines; the smoke run exits 0.

## D2: fields predicted nearest their range's end over the 4000 plans

- Level 1: `end` is expected in 7.4..8.1 s with draws at or near 8.1 s; `gap` up to 199900
  (bound 200000); `ack` up to 59900 (bound 60000); `maxi` up to 64; `n` 8 (short bound);
  `limit` down to 200000 and up to 400000; `window` 1..4; `cut` 2..6; `addr`/`other`
  0x10..0x6F; `serial` 1..8; `split` 0..3.
- Level 2: `end` up to 37.1 s while the SPEC table says 31..37 s: the 3-stamp margin of
  `link.draw` (link.py:255) after the sum of gaps and limits (expected <= 37.0 s) can put
  `end` at 37.1 s (predict 1 seed in 50001..51000). `maxi` up to 48; `n` up to 900;
  `rnr_us` up to 899953 (bound 900000) and down to 500081 (bound 500000); `ack` up to 59900;
  `gap` up to 1399939 (short-silence bound 1400000); the long-silence step limit is
  3.1..3.5 s; `window` 1..4; `cut` 2..6; `addr`/`other` 0x10..0x6F; `serial` 1..13;
  `split` 0..3; `reg` 16 bit (below 0xFFFF). No field other than the `end` margin is
  predicted out of range.