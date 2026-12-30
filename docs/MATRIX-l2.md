# MeterLink level 2 mutant matrix: what flew

Image: `renode-lab/meterlink:lk08-l2`
(`10.0.0.1:5000/renode-lab/meterlink@sha256:57ba8f3e231af4ae2c29040b0dbf372690cfdc766cf8cce1cb195216dc60e8f3`).
Pods and outputs: `~/lab-runs/lk11/` (`build`, `build2`, `cal`, `matrix1`, `matrix2`).

## Build pods `lk11-build` and `lk11-build2`

`lk11-build` (one pod, builds only, wall 452.77 s, peak 592.65 MB) built all 28 patched trees
(`west build -p always -b stm32f4_disco`, `bash /work/build_all.sh`). 26 trees had rc 0 with
0 warnings. Two had 1 warning each: `dup_accepted` (`unused variable 'ns'`) and `rnr_as_rr`
(`unused variable 'kind'`). Both patches were repaired (the unused declaration removed; still at
most 20 changed lines) before any matrix row flew; `lk11-build2` (wall 38.39 s, peak 577.94 MB)
rebuilt those two trees with rc 0 and 0 warnings.

## Host suite on the patched codec (relay, `LEVEL=2 bash firmware/tests/run.sh PATCHED.c`)

Only `no_modulo` changes `src/ml_frame.c`. Its patched codec fails (rc 1, `5 cases: 4 passed,
1 failed`; `FAIL ml_may_send_examples (ml_may_send_1_6_4): expected true, got false`). The
reference level 2 codec passes (rc 0, `5 cases: 5 passed, 0 failed`). The other 27 patches leave
`src/ml_frame.c` as the reference, so the host suite accepts them and the graded suite agreed:
`host-tests` failed only on `no_modulo` in its rows.

## Calibration pod `lk11-cal` (three rows, wall 91.14 s)

| Row | Exit | Verdict | Points | Failed |
|---|---:|---|---:|---|
| `reference@s1` | 0 | pass | 44/44 | - |
| `starter` | 1 | fail | 2/44 | host-tests |
| `window_4@s1` (`ML_RUN_ANYWAY=1`) | 1 | fail | 41/44 | window-limit |

The three calibration results matched the brief (the model predicted `window-limit` only for
`window_4@s1`).

## Matrix `lk11-matrix1` (30 rows) and `lk11-matrix2` (30 rows)

Both packs flew at the same time: `lk11-matrix1` wall 953.47 s, peak 1059.83 MB; `lk11-matrix2`
wall 1010.34 s, peak 946.70 MB. All 60 rows had verdict pass or fail (exit 0 from `lab batch`);
every row took 20-35 s. The documented two-pack compare exited 0:

```
python3 -B -m labkit.matrix compare --level 2 --expected trusted/mutations/EXPECTED \
    ~/lab-runs/lk11/matrix1 ~/lab-runs/lk11/matrix2
```

`MATRIX mutants=19 killed-by-run-check=19 host-suite-only=0 survives=0 equivalent=0
not-required=0 not-applicable=0 host-only=0 red-team=1 solution=10 harness=0 mismatch=0 OK`

| Row | s1 failed | s2 failed |
|---|---|---|
| reference, reference-again | pass | pass |
| starter (graded) | host-tests | - |
| ack_one | ignores, retransmit, sequence, window-used | same |
| dup_accepted | once, sequence | same |
| idle_500ms | idle-end, ignores, long, not-ready, once, reads, split, window-used | same plus retransmit |
| idle_from_connect | idle-end, ignores, long, once, reads, split, window-used | same |
| idle_keeps_sending | idle-end, sequence | same |
| maxi_ignored | frame-size | same |
| no_idle | idle-end, sequence | same |
| no_modulo | host-tests, window-used | same |
| no_resume | idle-end, ignores, long, not-ready, once, reads, split, window-used | same plus retransmit |
| no_retransmit | idle-end, ignores, long, once, reads, retransmit, split, window-used | same |
| resend_newest | ignores, long, once, reads, retransmit, sequence, split | same |
| resend_oldest | retransmit | same |
| resend_wrong_data | long | same |
| rnr_as_rr | not-ready | same |
| stop_and_wait | window-used | same |
| t1_50ms | retransmit | same |
| t1_600ms | retransmit | same |
| t1_not_restarted | retransmit | same |
| window_4 | window-limit | same |
| extra_flags, half_frames, idle_poll_100ms, paced_5ms, poll_10ms, relative_waits, rr_always, slow_15ms, t1_250ms | pass | pass |

Every named check of `link.MUTANTS2[name]` failed at both seeds on the twin; every accepted
alternative passed every check at both seeds (no D6 finding). No row differed from the first
EXPECTED (`docs/lk11-EXPECTED-first.txt`), so there is no D5 correction and no `SUPERSEDED` entry
for level 2.

## Reference repeat check

`cmp` of `reference@s1` and `reference@s1-again` `reader.log` exited 0 (sha256
`196b36415f8f8097a9822a46ee56ddc31845754ce026ae839f3b772ff127aded`); their `plan.txt` also
matches (sha256 `ba66b6a08a9917219c8ef135dd5fc8d5a75bd7497550275ae945b7a8afc13d7f`).