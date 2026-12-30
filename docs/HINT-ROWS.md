# MeterLink hint rows

Every hint in [hints.md](hints.md), the mutant of `trusted/model/link.py` it is tied to, and
what that mutant does on seeds 1 to 10 and 50001 to 50010 of the hint's level. Level 1 is flown
with `link.T1 = 10**9` (the model's resend is out of reach, `docs/SPEC-DELTA-lk10.md`). "Failed
10/10" lists each check that fails on all ten seeds of both bases, as `check 10/10`; "Passed
10/10" lists each check that passes on all ten seeds of both bases. `tests/test_docs.py` flies
every row and asserts both columns.

| Level | Hint | Mutant | Failed 10/10 | Passed 10/10 | Symptom sentence |
|---:|---:|---|---|---|---|
| 1 | 1 | `silent` | `framing` 10/10, `connect` 10/10, `reads` 10/10, `split` 10/10, `sequence` 10/10, `ignores` 10/10, `once` 10/10, `idle-end` 10/10 | `run-completes` | The silent starter sends nothing: `framing`, `connect` and `reads` are red. |
| 1 | 2 | `no_refuse` | `connect` 10/10, `sequence` 10/10, `idle-end` 10/10 | `framing`, `reads`, `split`, `ignores`, `run-completes`, `once` | `connect` is red, with `sequence` and `idle-end` too: a request after a disconnect draws no `refused`. |
| 1 | 3 | `cached_value` | `reads` 10/10, `split` 10/10, `ignores` 10/10, `idle-end` 10/10 | `framing`, `connect`, `sequence`, `run-completes`, `once` | `reads` is red with wrong bytes when a register is read a second time, with `ignores` and `split` too. |
| 1 | 4 | `seq_not_reset` | `reads` 10/10, `split` 10/10, `sequence` 10/10, `idle-end` 10/10 | `framing`, `connect`, `ignores`, `run-completes`, `once` | `sequence` is red after the second connect, with `reads` and `split` too. |
| 1 | 5 | `no_stuff` | `framing` 10/10, `reads` 10/10, `split` 10/10, `sequence` 10/10, `ignores` 10/10, `once` 10/10 | `connect`, `run-completes` | `framing` is red on a frame carrying `7E` or `7D`, with `reads` and `ignores` too. |
| 1 | 6 | `address_ignored` | `reads` 10/10, `split` 10/10, `sequence` 10/10, `ignores` 10/10 | `framing`, `connect`, `run-completes`, `once`, `idle-end` | `ignores` is red (a frame after noise (foreign)), with `reads` and `sequence` too. |
| 1 | 7 | `dup_accepted` | `reads` 10/10, `split` 10/10, `sequence` 10/10, `ignores` 10/10, `once` 10/10 | `framing`, `connect`, `run-completes`, `idle-end` | `once` is red (the register was read again for a repeated request), with `sequence` and `reads` too. |
| 1 | 8 | `no_idle` | `sequence` 10/10, `idle-end` 10/10 | `framing`, `connect`, `reads`, `split`, `ignores`, `run-completes`, `once` | `idle-end` is red (the meter sends after the long silence), with `sequence` too. |
| 2 | 1 | `silent` | `framing` 10/10, `connect` 10/10, `reads` 10/10, `split` 10/10, `sequence` 10/10, `ignores` 10/10, `long` 10/10, `frame-size` 10/10, `window-limit` 10/10, `window-used` 10/10, `not-ready` 10/10, `retransmit` 10/10, `once` 10/10, `idle-end` 10/10 | `run-completes` | The silent firmware leaves every run check red, including `framing`, `reads` and `long`. |
| 2 | 2 | `no_modulo` | `window-used` 10/10 | `framing`, `connect`, `reads`, `split`, `sequence`, `ignores`, `run-completes`, `long`, `frame-size`, `window-limit`, `not-ready`, `retransmit`, `once`, `idle-end` | `window-used` is red at the wrap from 7 to 0. |
| 2 | 3 | `maxi_ignored` | `frame-size` 10/10 | `framing`, `connect`, `reads`, `split`, `sequence`, `ignores`, `run-completes`, `long`, `window-limit`, `window-used`, `not-ready`, `retransmit`, `once`, `idle-end` | `frame-size` is red with fields of 64 bytes when a smaller maximum was announced. |
| 2 | 4 | `stop_and_wait` | `window-used` 10/10 | `framing`, `connect`, `reads`, `split`, `sequence`, `ignores`, `run-completes`, `long`, `frame-size`, `window-limit`, `not-ready`, `retransmit`, `once`, `idle-end` | `window-used` is red with too few frames in flight after a request. |
| 2 | 5 | `rnr_as_rr` | `not-ready` 10/10 | `framing`, `connect`, `reads`, `split`, `sequence`, `ignores`, `run-completes`, `long`, `frame-size`, `window-limit`, `window-used`, `retransmit`, `once`, `idle-end` | `not-ready` is red with information while the reader is not ready. |
| 2 | 6 | `t1_not_restarted` | `retransmit` 10/10 | `framing`, `connect`, `reads`, `split`, `sequence`, `ignores`, `run-completes`, `long`, `frame-size`, `window-limit`, `window-used`, `not-ready`, `once`, `idle-end` | `retransmit` is red with frames sent again at the wrong gap: the timer is not restarted by a send or an acknowledgement. |
| 2 | 7 | `dup_accepted` | `sequence` 10/10, `once` 10/10 | `framing`, `reads`, `split`, `ignores`, `run-completes`, `long`, `frame-size`, `window-limit`, `window-used`, `not-ready`, `retransmit`, `idle-end` | `once` is red because the register was read again for a repeated request, with `sequence` too. |
| 2 | 8 | `no_idle` | `sequence` 10/10, `idle-end` 10/10 | `framing`, `reads`, `split`, `ignores`, `run-completes`, `long`, `frame-size`, `window-limit`, `window-used`, `not-ready`, `retransmit`, `once` | `idle-end` is red because the meter sends too long after the reader's last frame, with `sequence` too. |