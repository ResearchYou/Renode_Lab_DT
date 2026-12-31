# VanGate mutants

A mutant is a patch in `trusted/mutations/`, applied to the reference of a level. `trusted/mutations/EXPECTED` says for
every level which checks it fails: `always` at every shift, `sometimes` at some. A mutant counts as killed when a check of
the **run** fails; `native-tests` alone does not count. `redteam/` holds three firmwares that attack the grader (redteam/README.md).

## Counts (from EXPECTED; predictions, not run results)

| Level | Mutants | Not applicable | Host suite is red | Host suite is green, only the run shows it | Predicted survivors | Red team |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 55 | 27 | 30 | 25 | 0 | 2 |
| 2 | 65 | 17 | 36 | 29 | 0 | 2 |
| 3 | 81 | 0 | 51 | 30 | 0 | 3 |

"Not applicable": the code that the patch changes belongs to a later level, or the level has nothing that depends on it.

- **Modules** (`gw_*.c`): predicted by the host twin (`trusted/twin`), which runs the real `shift.c` against the tree and judges
  its logs with the real `check_gw.py`, at eight shifts. `tests/test_mutants.py` repeats that at two other shifts.
- **`main.c`**: predicted by reading. The twin has its own main loop and cannot run these. Only Renode decides.
- **`split_*`**: right on the host, wrong behind `__arm__`; the host suite stays green.

## Nearest wrong value of every rule with a number

| Rule | Mutants | Stimulus |
|---|---|---|
| `0x101` older than 30 ms | `timeout_25ms`, `timeout_35ms`, `timeout_50ms` | F10: gaps of 37 ms, and `0x300` at a drawn phase |
| two good frames bring SpeedValid back | `recover_after_one`, `recover_after_three` | F1, F2, F10 |
| counter step 1 or 2 | `step1_only`, `jump3`, `repeat_ok` | F2, F11a, F11b, F13 |
| rounding | `speed_truncated_div`, `soc_truncated`, `power_truncated`, `power_half_up` | halves in every shift |
| values beyond the field | `speed_not_clipped`, `soc_not_clipped`, `power_not_clipped` | F14, 600 ms |
| number after 15 is 0 | `isotp_number_15_to_1` | `D002`, 16 consecutive frames |
| flow status WAIT, OVERFLOW | `isotp_wait_goes_on`, `isotp_overflow_goes_on` | one of each |
| STmin `F1` to `F9` | `isotp_stmin_us_ignored` | `F7` to `F9` before 16 frames |
| charge under 10 % | `battlow_at_10_percent`, `battlow_on_rounded` | 10.0 % and 9.5 % |
| door change in 20 ms | `doors_22ms_late`, `doors_30ms_late` | about 8 changes |
| gap of `0x210` at most 150 ms | `doors_160ms` | the whole shift |
| `0x300` every 45 to 55 ms | `period_56ms`, `period_60ms` | the whole shift |
| S3 after 5 s | `s3_4800ms`, `s3_5200ms` | silences of 4.9 and 5.1 s |
| lockout of 2 s after three wrong keys | `lockout_1700ms`, `lockout_2300ms`, `attempts_four` | seeds asked for at 1.8 and 2.15 s |
| run ends at an address with neither RAM nor flash | `jump_to_nowhere` | the gateway calls `0x60000001` after 5 s; labkit 1.8.0 stops the run 2 s later |

## What the shift does not show

- Defects of `0x110` at level 1: nothing in `0x300` depends on it, and level 1 does not read the drop counters.
- STmin `0xF1` to `0xF6` and `0x80` to `0xF0`: the host suite alone; the shift draws `0xF7` to `0xF9` and 8 to 15 ms.
- A full mailbox (`can_send` returns an error): the simulated controller never fills up.
- Bus-off and error frames: the CAN model has none.

## Runs

**`vg12-l1`, `vg12-l2`, `vg12-l3`** (31 December, commit `cb817b8c`, labkit 1.8.0, `0x300` counted from 46 ms on, budget 240 s), every row
at seeds 101 and 202, 441 runs in `~/lab-runs/vg12mx`: no mismatch at any level. A check of the run kills 56, 66 and 82 mutants, none
survives; the red team's 2, 2 and 3 firmwares fail; the 2, 3 and 3 accepted designs pass; no row was void.

**`vg11-l1`, `vg11-l2`, `vg11-l3`** (30 and 31 December, commit `8147c3e8`, labkit 1.7.1, the sixth repair of the CAN model), every row at
seeds 101 and 202, 430 runs in `~/lab-runs/vg11mx`: `labkit.matrix compare` finds no mismatch at any level. A check of the run kills
55, 65 and 81 mutants, none survives; the red team's 2, 2 and 3 firmwares fail; the accepted designs pass. One row was void:
`never_sleeps@s202` at level 1, stopped at exactly half of its plan; flown again (`l1-refly`) it failed as EXPECTED says.

What follows is `vg08`, the last tag before F14, `D002` and OVERFLOW.

On the images `vg08-l1`, `vg08-l2`, `vg08-l3` (25 December), seeds 101 and 202. Every row that ran does what EXPECTED says, after one correction:
`never_sleeps` fails `run-completes` and not the checks predicted by reading, because it uses up the processor budget.

| | Level 1 | Level 2 | Level 3 |
|---|---:|---:|---:|
| Rows run, of the full pack | 46 of 108 | 7 of 120 | 66 of 154 |
| Mutants killed at both seeds | 20 of 51 | 3 of 57 | 29 of 73 |

- Reference: passes at both seeds at levels 1 and 3, and at a drawn seed at every level. As graded, every starter gives its baseline only.
- Red team: `plausibility` fails at both seeds at levels 1 and 3, `key_by_number` at level 3.
- Level 3: every `main.c` and `split_*` mutant has run. The rest are module mutants, predicted by the host twin.
- Level 1: the same except `split_isotp_reassembly`, `split_packing`, `split_timeout_rule` and `split_uds_state`, which have not run.
- Level 2: `isotp_ignores_stmin`, `never_sleeps`, `no_dlc_crc_130_1a0` and at one seed `period_56ms` only.

## Run it again

```bash
export PYTHONPATH=<hub>/factory/kit
python3 trusted/twin/host_matrix.py 3 --seeds 101,202                  # minutes, no Renode
python3 trusted/twin/pack.py 3 PACK                                    # every row at two shifts
lab batch --image renode-lab/vangate:<tag>-l3 --rows PACK/ROWS.tsv --pack PACK --id ID --out RUNS --cpu 1 --mem 1250Mi --row-timeout 900
python3 -m labkit.matrix compare --expected trusted/mutations/EXPECTED --level 3 RUNS
```
