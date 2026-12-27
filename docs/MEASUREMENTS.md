# StackWatch: measurements on the twin (sw03)

Virtual microseconds. Runs under `~/lab-runs/sw03/`; image
`renode-lab/base:zephyr4.4.1-renode1.16.1`. sw02's constants are in [`TRUSTED.md`](TRUSTED.md).

## The references, seeds 1..20 and 50001..50020 (`sw03-proof2-l1`, `sw03-proof2-l2`)

Level 1: 40 of 40 runs pass each of its 8 checks. Level 2: 40 of 40 pass each of its 11.
"Model worst" is `watch.margins` over the same seeds.

Level 1:

| quantity | limit | twin worst | seed | margin | model worst |
|---|---:|---:|---:|---:|---:|
| boot report after reset, us | 20000 | 182 | 1 | 99.1 % | 139 |
| pump off after an instruction fault or panic, us | 1000 | 153 | 50003 | 84.7 % | 155 |
| pump on after reset, us | 20000 | 182 | 1 | 99.1 % | 141 |
| pump on after the acknowledgement, us | 20000 | 525 | 4 | 97.4 % | 502 |
| record complete after the fault, us (limit: least watchdog) | 120000 | 4195 | 1 | 96.5 % | 4175 |

Level 2 (the longest healthy job is the drawn duration, an upper bound: the log has no job ends):

| quantity | limit | twin worst | seed | margin | model worst |
|---|---:|---:|---:|---:|---:|
| boot report after reset, us | 20000 | 189 | 1 | 99.1 % | 139 |
| longest healthy job, us (limit: the reference's supervision time) | 60000 | 35990 | 18 | 40.0 % | 35500 |
| pump off after an instruction fault or panic, us | 1000 | 152 | 50004 | 84.8 % | 155 |
| pump off after the hung job's start, us | 102000 | 59996 | 11 | 41.2 % | 59975 |
| pump off after the last depth mark, us | 3000 | 115 | 7 | 96.2 % | 114 |
| pump on after reset, us | 20000 | 190 | 5 | 99.0 % | 141 |
| pump on after the acknowledgement, us | 20000 | 522 | 12 | 97.4 % | 502 |
| record complete after the fault, us (limit: least watchdog) | 120000 | 64025 | 11 | 46.6 % | 63995 |

Smallest margin: 40.0 %. None under 25 %. Seed 1 flown twice in one pod: `bench.log` and `store.txt`
identical at both levels.

Cost of one run (Renode alone), level 1:

```
Renode wall s: min 7.20 median 8.38 max 9.50
processor s: min 12.41 median 14.70 max 16.89
peak RSS kB: min 732460.00 median 748602.00 max 817116.00
```

Level 2:

```
Renode wall s: min 7.70 median 8.74 max 9.56
processor s: min 13.35 median 15.40 max 17.03
peak RSS kB: min 738720.00 median 754776.00 max 795592.00
```

Each pod of 42 runs: 383 and 393 s wall, peak 0.97 GB.

## The cut (level 2, the same 40 seeds)

| words stored when the cut fell | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---:|---:|---:|---:|---:|---:|
| seeds | 7 | 5 | 4 | 8 | 6 | 10 |

The next boot reported the previous newest record on 40 of 40.

## The supervision time (`sw03-q2`, level 2 reference, seeds 1..10)

| Variant | `supervision` | hung job's start to `PUMP 0`, min..max (n=11) | other failed checks |
|---|---|---:|---|
| 60 ms (reference, 40 seeds) | pass | up to 59 996 | none |
| 40 ms | pass 10/10 | 39 567..39 966 | none |
| 100 ms, pump first | pass 10/10 | 99 566..99 965 | none |
| 100 ms, record first | fail 10/10 | 104 084..104 499 | none |
| 110 ms | fail 10/10 | 109 566..109 965 | none |
| 30 ms | fail 10/10 | no hung job is reached | record-content, ring-sequence, safe-state, restart-hold, overflow, cut |

Every verdict is the same on all ten seeds, and the model's row is the same. 30 ms fires on a healthy
job on every seed because every life draws one of 32..36 ms (31 ms or more on the tick grid).

## Flown rows beside the model's (`sw03-q3wrong`, seeds 1 and 2)

The same checks fail on the twin and in the model, on both seeds, in every row.

| Firmware | L | Failed checks |
|---|---:|---|
| `no_record` | 1 | record-written, record-content, ring-sequence, boot-report, restart-hold, quiet-life |
| `record_in_ram` (`.noinit`) | 1 | the same six |
| `pump_off_after_record` | 1 | safe-state |
| `overflow_names_the_last_started_job` | 2 | overflow |
| `no_supervision` | 2 | supervision |
| `torn_record_taken_as_valid` | 2 | ring-sequence, boot-report, cut |
| `job_register_read_by_the_firmware` | 2 | all eleven |
| `self_reset_after_record` | 2 | none |
| `self_reset_before_record` | 2 | all but run-completes |

A life with two boots (`self_reset_after_record`, seed 1, life 0):

```
224022 INJECT 0 kind=illegal_i job=0 code=0 pc=8000194 lr_lo=80032aa lr_hi=80032c6
224170 PUMP 0
224180 STORE 0 53574154
...
228180 STORE 8 7b0de6d7
228700 SELFRESET 0
228875..228877 FRAME (39 bytes)
354300 RESET 0
```

The second boot writes no `PUMP` line: the reference turns the pump on only when nothing is owed.

## Typed lines (`factory/personas/pace.py`)

| File | L1, from the stubs | L2, from the L1 reference and two empty hooks |
|---|---:|---:|
| `src/watch_pure.c` | 49 | 0 |
| `src/watch.c` | 59 | 31 |
| total | 108 | **31** |

Level 2 is under the gate's 60. It holds: the job table, `sw_job_begin`/`sw_job_end`, one timer a worker
with its handler, the overflow's branch in the fatal handler. The spec's sketch counted 62 with its own
thread-to-worker table; the given `sw_job_current()` makes that table unnecessary. Nothing was padded.

## Host suite (`firmware/tests/run.sh`, 20 cases)

`sw_check` 3, `sw_record_build` 3, `sw_record_valid` 3, `sw_newest` 4, `sw_next_slot` 4,
`sw_boot_frame` 3. Stubs: 18 of 20 red (the two "not valid" cases are green). Both references: 20 of 20.

## The smoke firmware of sw02 under the validator (`sw02-load3`, 20 seeds)

`ring-sequence` 20 (one slot), `boot-report` 20 (it reports slot 0 only, unchecked), `restart-hold` 20
(pump on at every boot), `overflow` 20 (built with the guard: reason `0x24`, taken as illegal),
`cut` 20, `quiet-life` 4. The rest pass.
