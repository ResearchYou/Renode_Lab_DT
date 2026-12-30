# lk13 prediction (MeterLink level 1 gets R14 and R15)

Written at 13:10 local on 30 Dec from the changed `trusted/model/link.py` and
`trusted/tools/checks.py`, before any firmware or image build of this task. Model rows below are
`link.evaluate(link.fly(link.draw(1, seed), name), plan)` with the model's default
`T1 = 200000`; the C-shaped model with `link.T1 = 10**9` (the level 1 C reference has no timer)
keeps the same named check per row and is the one tested against `EXPECTED`.

## Host model at seeds 1 and 2, every level 1 mutant (whole failed-check row)

| Mutant | Seed 1 | Seed 2 |
|---|---|---|
| `crc_init_zero` | connect,framing,idle-end,ignores,once,reads,sequence,split | same |
| `fcs_high_first` | connect,framing,idle-end,ignores,once,reads,sequence,split | same |
| `no_unstuff` | ignores,once,reads,sequence,split | same |
| `no_stuff` | framing,idle-end,once,reads,sequence,split | framing,once,reads,sequence,split |
| `fcs_unchecked` | ignores,reads | ignores,reads,sequence |
| `address_ignored` | ignores,reads,sequence | same |
| `nr_stuck` | ignores,once,reads,sequence,split | same |
| `ns_zero` | sequence | sequence |
| `seq_not_reset` | idle-end,reads,sequence,split | same |
| `no_reassembly` | reads,split | same |
| `no_partial_rr` | split | split |
| `cached_value` | idle-end,ignores,reads,split | same |
| `no_refuse` | connect,idle-end,sequence | same |
| `disc_ignored` | connect,sequence | same |
| `flag_not_reused` | ignores,reads,sequence,split | same |
| `arm_no_unstuff` | ignores,once,reads,sequence,split | same |
| `arm_fcs_unchecked` | ignores,reads | ignores,reads,sequence |
| `dup_accepted` | once,reads,sequence,split | same |
| `no_idle` | idle-end,sequence | same |
| `idle_500ms` | idle-end,ignores,reads,split | same |
| `idle_from_connect` | idle-end,ignores,reads,split | same |
| `idle_keeps_numbers` | idle-end,reads,sequence | same |
| `dup_advances` | ignores,reads,sequence,split | same |

`reference` and all six alternatives (`poll_10ms`, `slow_15ms`, `rr_always`, `extra_flags`,
`idle_poll_100ms`, `other_codec`) pass every check at both seeds. With `link.T1 = 10**9` the
rows keep the same named check; `dup_accepted` loses split, `no_stuff` loses its seed-1
`idle-end`, `idle_500ms`/`idle_from_connect` keep `idle-end,ignores,reads,split`,
`no_idle` keeps `idle-end,sequence`, `idle_keeps_numbers` keeps `idle-end,reads,sequence`,
`dup_advances` keeps `ignores,reads,sequence,split`.

## Old EXPECTED rows that move because the plan is longer

Against `trusted/mutations/EXPECTED` (old plan, old level 1 checks), nine old rows gain a check:
`crc_init_zero`, `fcs_high_first` (+idle-end,once); `no_unstuff`, `nr_stuck`, `arm_no_unstuff`
(+once); `no_stuff` (+once, sometimes idle-end); `seq_not_reset` (+idle-end); `cached_value`
(+idle-end); `no_refuse` (+idle-end). `fcs_unchecked`/`arm_fcs_unchecked` keep their row with
the lk10 `TWIN_ONLY` sequence seed-1 correction; `ns_zero`, `address_ignored`,
`no_reassembly`, `no_partial_rr`, `disc_ignored` and `flag_not_reused` keep their old row.
Six new rows are needed (`dup_accepted`, `no_idle`, `idle_500ms`, `idle_from_connect`,
`idle_keeps_numbers`, `dup_advances`) and `idle_poll_100ms` is a new accepted alternative;
`EXPECTED` itself is the build step.

## Order of (b) and (c), and what each hides

Chosen: (b) the short-quiet read is **after the new connect**, and (c) the long-quiet read,
probe and connect sit between the second connection's two reads and the final disconnect.
The older steps are unchanged in order; `dup` is directly after the first one-frame read.
Putting (b) before (c) would exercise the short silence only in the old association and hide a
firmware that gives up once and never arms its idle timer on the new connect. Putting (b) after
the new connect hides, in that check alone, a timer started only at connect and never restarted
by frames (the short-quiet read is within 2 s of the connect); the later reads and the long
quiet still catch `idle_from_connect` at every seed. It catches `idle_keeps_numbers` through
the unserved short-quiet read (`idle-end`) and `sequence`.

## Guarantees over seeds 1..1000 and 50001..51000

| Item | Least..most in a plan (both bases) |
|---|---|
| `dup` | 1..1 |
| short quiet read | 1..1 |
| long quiet read | 1..1 |
| `probe` after the long quiet | 1..1 |
| `connect` after it | 1..1 |
| plan length, virtual seconds | seeds 1..1000: 13.5..14.6, median 14.0; 50001..51000: 13.4..14.7, median 14.1 |

Study SUMMARY: seeds 1..1000 and 50001..51000 both `reference pass 1000/1000, mutants caught
on every seed 23/23, alternatives passing every seed 6/6`; every one of the 23 mutants has share
1.000 on its named check on both bases (the `mutant` line named check columns are 1.000). The
level 1 `silent` row: framing, connect, reads, split, sequence, ignores, once and idle-end FAIL,
`run-completes` pass. Level 2 200 seeds: `reference pass 200/200, mutants caught on every seed
22/22, alternatives passing every seed 11/11`.

## once and idle-end: what could hide the wrong behaviour

- `once`: if the dup followed half of a two-frame request it would yield nothing anyway. The
  dup follows a one-frame read, so a firmware that answers again sends an information frame and
  a second `READ` (both fail `once`); one that only counts the repeated frame in `R` fails
  `sequence` (`dup_advances`). A run with no answered read fails `once` even if the dup is quiet.
- `idle-end`: a connect right after the silence would repair everything, so a `probe` before
  the connect must be refused (owned by `idle-end`; the probe after a disconnect stays with
  `connect`). A timeout too short (0.5 s), started at connect only, or left unarmed after the
  reconnect fails the short silence before or after the long one; a firmware that never gives
  the connection up answers the probe or sends after 2.8 s; one that keeps old S and R fails the
  short-quiet read after the new connect. The silence is measured from the reader's last frame
  while muted (`EV mute`), by `2.8 s`.

## Level 2 starter after R15 moves into level 1's reference

The level 2 starter becomes the new level 1 reference (R15 present) plus its `TODO(level 2)`
lines. With the host suite green, its run-anyway red list changes from
`sequence, long, frame-size, window-used, not-ready, retransmit, idle-end` to
`reads, split, ignores, long, frame-size, window-limit, window-used, not-ready, retransmit,
once, idle-end`: `sequence` turns green because the long-quiet probe is refused, but the idle
timer now expires during incomplete long answers (no retransmission), dropping the association
before the next connect and making the later reads, split, ignores, window-limit and once fail
too (20 seeds checked with a level 1 reference node in the model). The graded baseline stays
`[build, trusted-inputs]` (2/44) because the host suite is still red. The level 2 statement's
old sentence about `sequence` being red until R15 exists is removed and its red list updated;
all level 2 rows are on a new image (statement, starter, shared model/checks), so reference,
mutants, alternatives and both starter rows fly again, though their level 2 verdicts should
not change.