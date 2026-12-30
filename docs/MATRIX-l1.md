# MeterLink level 1 mutant matrix: what flew

Image: `renode-lab/meterlink:lk08-l1`
(`10.0.0.1:5000/renode-lab/meterlink@sha256:50e4687e8e0b796f8a13d8d62f70508505e758443fdf466e86caa57a799c3777`).
Pods and outputs: `~/lab-runs/lk10/` (`build`, `cal`, `matrix`, `repair`).

## Build pod `lk10-build` (one pod, builds only)

All 19 patched trees (15 mutants, 4 alternatives) compiled with `west build -p always -b
stm32f4_disco` with 0 warnings and rc 0. The repaired `cached_value` patch built with 0 warnings in
`lk10-repair` (results build warnings 0). `lk10-build` wall 298.71 s, peak 589 MiB.

## Host suite on the patched codec (relay, `bash firmware/tests/run.sh PATCHED.c`)

Failed (rc 1): `crc_init_zero` (0/3), `fcs_high_first` (1/3), `no_unstuff` (2/3),
`no_stuff` (2/3), `fcs_unchecked` (2/3), `flag_not_reused` (2/3). All other 13 patches passed
(3/3, rc 0). The graded suite agreed: `host-tests` failed on exactly these six in every row.

## Calibration pod `lk10-cal` (three rows, wall 71.51 s)

| Row | Exit | Verdict | Points | Failed |
|---|---:|---|---:|---|
| `reference@s1` | 0 | pass | 22/22 | - |
| `starter` | 1 | fail | 2/22 | host-tests (7 run checks not run) |
| `ns_zero@s1` (`ML_RUN_ANYWAY=1`) | 1 | fail | 10/22 | reads, split, sequence, ignores |

`ns_zero@s1` differed from the model's `sequence` only; cause in `docs/SPEC-DELTA-lk10.md`.

## Matrix `lk10-matrix` (42 rows) and `lk10-repair` (2 rows)

`lk10-matrix` flew 42 rows (15 mutants x 2 seeds, 4 alternatives x 2 seeds, reference@s1,
reference@s2, reference@s1-again, graded starter), wall 1004.41 s, peak 942 MiB. Every row had
verdict pass or fail (exit 0 from `lab batch`); every row took 24 s except starter 18 s.
`lk10-repair` flew the repaired `cached_value` at seeds 1 and 2, wall 51.95 s.

| Row | s1 failed | s2 failed |
|---|---|---|
| reference, reference-again | pass | pass |
| starter (graded) | host-tests | - |
| address_ignored | ignores, reads, sequence, split | ignores, reads, sequence, split |
| cached_value (repaired) | ignores, reads, split | ignores, reads, split |
| crc_init_zero | connect, framing, host-tests, ignores, reads, sequence, split | same |
| disc_ignored | connect, sequence | connect, sequence |
| fcs_high_first | connect, framing, host-tests, ignores, reads, sequence, split | same |
| fcs_unchecked | host-tests, ignores, reads, sequence | host-tests, ignores, reads, sequence, split |
| flag_not_reused | host-tests, ignores, reads, sequence, split | same |
| no_partial_rr | split | split |
| no_reassembly | reads, split | reads, split |
| no_refuse | connect, sequence | connect, sequence |
| no_stuff | framing, host-tests, ignores, reads, sequence, split | same |
| no_unstuff | host-tests, ignores, reads, sequence, split | same |
| nr_stuck | ignores, reads, sequence, split | same |
| ns_zero | ignores, reads, sequence, split | same |
| seq_not_reset | reads, sequence, split | same |
| extra_flags, poll_10ms, rr_always, slow_15ms | pass | pass |

`python3 -B -m labkit.matrix compare --level 1 --expected trusted/mutations/EXPECTED
~/lab-runs/lk10/matrix ~/lab-runs/lk10/repair` exited 0:
`superseded: 2 rows (cached_value@s1 at lk10-matrix, cached_value@s2 at lk10-matrix)` and
`MATRIX mutants=15 killed-by-run-check=15 host-suite-only=0 survives=0 equivalent=0 not-required=0 not-applicable=0 host-only=0 red-team=1 solution=5 harness=0 mismatch=0 OK`.

Every named check of `link.MUTANTS1[name]` failed at both seeds on the twin (no D5 finding).

## Differences from the first EXPECTED (`docs/lk10-EXPECTED-first.txt`)

| Row | First EXPECTED | Twin | Outcome |
|---|---|---|---|
| `cached_value@s2` | ignores, reads, split (and s1 same) | old patch s2 only reads | D4 (1): patch cache bound bug; repaired, flown as `lk10-repair` (`cached_value@s1/@s2`), old rows in `SUPERSEDED`; repaired fails ignores, reads, split both seeds |
| `ns_zero@s1/@s2` | always=sequence | ignores, reads, sequence, split both | D4 (2): model t1 resend at level 1 (SPEC-DELTA) |
| `address_ignored@s1/@s2` | ignores, reads, sequence | plus split both | D4 (2): model t1 resend advances reader V(R) (SPEC-DELTA) |
| `no_stuff@s1/@s2` | framing, reads, sequence, split (+host-tests) | plus ignores both | D4 (2): model t1 resend sends current message as valid frames (SPEC-DELTA) |
| `fcs_unchecked@s1` | sometimes=sequence | sequence also fails s1 | D4 (2): model logs TX bytes before they are sent; reader log answers cut fragment before the next request closes (SPEC-DELTA) |
| `fcs_unchecked@s2` | no split | plus split | D4 (2): model t1 resend advances reader V(R) (SPEC-DELTA) |

All other rows matched the first EXPECTED. The pair check `cmp` of `reference@s1` and
`reference@s1-again` `reader.log` exited 0 (sha256 `982269ef6101f320d171c414cd703f3751674b9472c7306db38d3012c11a73f0`).
