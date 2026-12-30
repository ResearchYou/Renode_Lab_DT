# MeterLink lk10: twin findings against the host model

No sentence of the SPEC, `trusted/model/link.py`, `trusted/tools/checks.py`, `trusted/tools/judge.py`
or `trusted/renode/ReaderPeer.cs` was changed, and no limit was touched. Runs: `lk10-matrix`
(42 rows: 15 mutants, 4 alternatives, reference@s1, reference@s2, reference@s1-again, starter),
`lk10-repair` (repaired `cached_value` at seeds 1 and 2), `lk10-cal` (calibration), `lk10-build`
(build of 19 trees). Results are in `~/lab-runs/lk10/`.

## The host model's level 1 Node keeps the level 2 t1 resend (4 rows)

`link.Node` is shared by both levels: after sending an information frame it starts `t1` (200 ms)
and, if the frame is unacknowledged, `send_again()` re-sends every unacknowledged number `k` with
`ctrl_i(k, self.vr)` and the *current* `self.msg` bytes. The level 1 C reference (`reference/firmware-l1/src/meterlink.c`)
has no timer or resend at all: retransmission is requirement R13 of level 2 (SPEC section 3), and
the level 1 failure table expects the twins to fail only what the checks of level 1 can see.
On the twin the extra failures are therefore wider than the model's:

| Row | Model (seeds 1, 2) | Twin `lk10-matrix` (s1, s2) | Why on the twin |
|---|---|---|---|
| `ns_zero` | sequence | reads, split, sequence, ignores | `lk10-cal` `ns_zero@s1` and `lk10-matrix` `ns_zero@s1/@s2`: the answer with `N(S)=0` is sent, the reader keeps `V(R)=1` (detail `reads t=730485 register 23c5: 0 bytes, short`), and the next request gets no usable answer. In the model log the t1 resend at 932878 carries `0x42` (`N(S)=1`) and repairs the read, leaving sequence only. |
| `address_ignored` | ignores, reads, sequence | ignores, reads, sequence, split | `lk10-matrix` `address_ignored@s1`: the answer to the foreign noise frame (2162788, `0x2c 0xa8`) is followed at 2362378 by the model's t1 resend, which advances the reader's `V(R)` to 5 before the split step at 2731678; the twin's `V(R)` stays 4, and the split step's answer `0x2c 0xea` is rejected. Detail `split t=2917788 split request not answered with its value`; s2 same at `t=3108963`. |
| `no_stuff` | framing, reads, sequence, split | framing, ignores, reads, sequence, split | `lk10-matrix` `no_stuff@s1`: the first answer has an unescaped `7E` in the register low byte and splits at 550479; the model's t1 resend at 750378/1277378 re-sends the current message at both `N(S)=0` and `N(S)=1` and the reader accepts both, while the twin sends once and loses the read after the noise (`ignores t=1991195`); s2 same at `t=1901095`. |
| `fcs_unchecked` | ignores, reads; seed 2 also sequence | host-tests, ignores, reads, sequence; seed 2 also split | `lk10-matrix` `fcs_unchecked@s2`: the model's second t1 resend at 2369788 (after the bad-checksum noise frame at 1969836) is accepted by the reader during step 8, moving `V(R)` to 5; the twin keeps `V(R)=4` and rejects the split answer (`split t=2758668`). |

`EXPECTED` now carries these twin failures with a `note=` naming the reason; `tests/test_mutations.py`
flies the model with the resend out of reach and compares EXPECTED with that.

## The model logs a frame's TX bytes before they are sent (1 row, 1 seed)

In `link.Sim.send` all TX lines of a frame are appended at once with future timestamps, while
`ReaderPeer` logs each byte at its own virtual time. For `fcs_unchecked@s1` the cut noise frame is
closed by the opening flag of the next request; the meter answers it before the real request's
closing flag on the twin. `reader.log` order is TX cut fragment (1302364), RX RR (`0x2c 0x61`,
1302375), TX request closing flag (1304704), so the validator has not counted the real request yet
and reports `sequence t=1302375 N(R) 3, expected 2`. In the model log the whole request TX is
listed before the RR, so seed 1 has no sequence failure there. `EXPECTED` moves `sequence` to
`always=` for `fcs_unchecked` with a note.

## `cached_value` patch repaired (not a SPEC delta)

The first `cached_value` patch used `cache_n` both as an insertion index and as the search bound,
wrapping it to 0 when the fourth distinct register was stored. Seed 2 reads four distinct
registers, so the cache was searched not at all from step 8; `lk10-matrix` `cached_value@s2` failed
only `reads` (`reads t=3328171 register 6e91: 10 bytes, wrong`, with `READ 29a6 5 5` at 2355973
still in `reader.log`) instead of `ignores, reads, split`. The repaired patch searches all four
entries while the ring stores by `cache_n` (15 changed lines, 0 build warnings in `lk10-repair`).
Its two old rows were in `trusted/mutations/SUPERSEDED` until the matrix on `lk12-l1` replaced them; `lk10-repair` fails `ignores, reads, split`
at both seeds as the model does. Seed 1's old and new rows have the same three failed checks.

## Calibration note

`lk10-cal` `ns_zero@s1` failed `reads, split, sequence, ignores`, not `sequence` alone as the
brief's calibration line expected; the cause is the first table row above. `reference@s1` passed
22/22 and the graded starter failed `host-tests` with 2/22 as expected, so the matrix proceeded
after the cause was found.

## Checked at the review: the model without the resend predicts the twin

With `link.T1` set out of reach (no resend at level 1) the model's failed checks equal the twin's in
37 of the 38 mutant and alternative rows; the one left is `fcs_unchecked@s1`, the log-order case
above. As it is, the model differs in 8 rows. `tests/test_mutations.py` now derives EXPECTED this
way instead of from a hand-written list of exceptions. `trusted/model/link.py` itself is unchanged:
the grader uses only its `draw` and `evaluate`, never its `Node`, and the file is part of the images.
Whoever flies a level 1 variant in the model sets `link.T1` out of reach first.
