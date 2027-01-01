# AquaLine measurements

Runs of the images up to `aql14`, with 22 to 27 checks. Nothing here was measured with the grader of this
tree; its predictions are in [INSTRUCTOR.md](INSTRUCTOR.md).

Image: `renode-lab/aqualine:aql10`, digest
`sha256:1695203e4dcff5b7617b6e1ea591ef694a877dd27f93c1a82307845446e151c1`
(build log `renode-lab-aqualine-aql10-20261223T095328Z`).

Definitions used below:

- Build time is `lab build`'s build record (`seconds` in the JSON record, and the wall time of
  the `lab build` command).
- Run wall time is `cmd_seconds` from `metrics.json` (the entrypoint command wall time).
  `wall_seconds` from `metrics.json` is also given; it includes pod scheduling/queue time
  (for `aql10-ref-full` the pod spent 182.69 s queued for quota, `aql10-ref-full`).
- Virtual time is the 30 s Renode run (`RUN_SECONDS=30` in `docker/scripts/entrypoint.sh`);
  each row cites its run id.
- Renode real-time factor = the `Elapsed (wall clock) time` line in the run's `log.txt`
  divided by 30 virtual seconds.
- Peak memory is `memory_peak_bytes` in `metrics.json`; Renode max RSS is the `Maximum
  resident set size (kbytes)` line in the run's `log.txt`.
- Every number is followed by the run id (or build log id) it comes from.

## Build and image

- Build time: 11.3 s server build time (build log `renode-lab-aqualine-aql10-20261223T095328Z`),
  12 s `lab build` command wall time (build log `renode-lab-aqualine-aql10-20261223T095328Z`).
- Image size: 2.71 GiB = 2,912,808,268 bytes (manifest layer sizes plus config); 16 layers
  (registry manifest for `renode-lab/aqualine:aql10`, build log
  `renode-lab-aqualine-aql10-20261223T095328Z`).

## Reference and starter runs

| Run id | Image | Firmware / level | Exit | Run wall (`cmd_seconds`) | Job wall (`wall_seconds`) | Renode elapsed | Virtual time | Real-time factor | Peak memory (pod) | Renode max RSS | CPU seconds |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `aql10-ref-full` | aql10 | reference / full | 0 (`aql10-ref-full`) | 138.587 s (`aql10-ref-full`) | 327.11 s (`aql10-ref-full`) | 109.64 s (`aql10-ref-full`) | 30 s (`aql10-ref-full`) | 3.65x (`aql10-ref-full`) | 2.125 GiB (`aql10-ref-full`) | 1.972 GiB (`aql10-ref-full`) | 298.729 s (`aql10-ref-full`) |
| `aql10-ref-core` | aql10 | reference / core | 0 (`aql10-ref-core`) | 141.345 s (`aql10-ref-core`) | 146.37 s (`aql10-ref-core`) | 116.00 s (`aql10-ref-core`) | 30 s (`aql10-ref-core`) | 3.87x (`aql10-ref-core`) | 2.126 GiB (`aql10-ref-core`) | 1.981 GiB (`aql10-ref-core`) | 296.090 s (`aql10-ref-core`) |
| `aql10-starter-full` | aql10 | starter / full | 1 (`aql10-starter-full`) | 156.582 s (`aql10-starter-full`) | 161.98 s (`aql10-starter-full`) | 106.38 s (`aql10-starter-full`) | 30 s (`aql10-starter-full`) | 3.55x (`aql10-starter-full`) | 2.079 GiB (`aql10-starter-full`) | 1.956 GiB (`aql10-starter-full`) | 367.984 s (`aql10-starter-full`) |
| `aql10-starter-core` | aql10 | starter / core | 1 (`aql10-starter-core`) | 142.751 s (`aql10-starter-core`) | 147.38 s (`aql10-starter-core`) | 113.16 s (`aql10-starter-core`) | 30 s (`aql10-starter-core`) | 3.77x (`aql10-starter-core`) | 2.134 GiB (`aql10-starter-core`) | 1.983 GiB (`aql10-starter-core`) | 307.465 s (`aql10-starter-core`) |
| `as-aql-image-reference` | aql09b | reference / full | 0 (`as-aql-image-reference`) | 158.34 s (`as-aql-image-reference`) | 163.94 s (`as-aql-image-reference`) | 122.70 s (`as-aql-image-reference`) | 30 s (`as-aql-image-reference`) | 4.09x (`as-aql-image-reference`) | 2.096 GiB (`as-aql-image-reference`) | 1.985 GiB (`as-aql-image-reference`) | 344.454 s (`as-aql-image-reference`) |
| `as-aql-image-reference-run3` | aql09b | reference / full | 0 (`as-aql-image-reference-run3`) | 146.071 s (`as-aql-image-reference-run3`) | 150.53 s (`as-aql-image-reference-run3`) | 113.49 s (`as-aql-image-reference-run3`) | 30 s (`as-aql-image-reference-run3`) | 3.78x (`as-aql-image-reference-run3`) | 2.103 GiB (`as-aql-image-reference-run3`) | 1.954 GiB (`as-aql-image-reference-run3`) | 315.146 s (`as-aql-image-reference-run3`) |
| `as-aql-image-reference-platform` | aql09b | reference / full (platform start) | 0 (`as-aql-image-reference-platform`) | 138.175 s (`as-aql-image-reference-platform`) | 143.29 s (`as-aql-image-reference-platform`) | 114.04 s (`as-aql-image-reference-platform`) | 30 s (`as-aql-image-reference-platform`) | 3.80x (`as-aql-image-reference-platform`) | 2.165 GiB (`as-aql-image-reference-platform`) | 2.016 GiB (`as-aql-image-reference-platform`) | 289.214 s (`as-aql-image-reference-platform`) |
| `as-aql-image-reference-core` | aql09b | reference / core | 1 (`as-aql-image-reference-core`) | 139.349 s (`as-aql-image-reference-core`) | 145.38 s (`as-aql-image-reference-core`) | 105.24 s (`as-aql-image-reference-core`) | 30 s (`as-aql-image-reference-core`) | 3.51x (`as-aql-image-reference-core`) | 2.081 GiB (`as-aql-image-reference-core`) | 1.930 GiB (`as-aql-image-reference-core`) | 305.999 s (`as-aql-image-reference-core`) |
| `as-aql-image-starter` | aql09b | starter / full | 1 (`as-aql-image-starter`) | 140.011 s (`as-aql-image-starter`) | 144.50 s (`as-aql-image-starter`) | 112.36 s (`as-aql-image-starter`) | 30 s (`as-aql-image-starter`) | 3.75x (`as-aql-image-starter`) | 2.043 GiB (`as-aql-image-starter`) | 1.960 GiB (`as-aql-image-starter`) | 298.500 s (`as-aql-image-starter`) |

`as-aql-image-reference-core` exited 1 on the old image because the validator demanded F1, F3
and F5 evidence that the core fault mask does not inject; `aql10-ref-core` exits 0 with the
19 core-level checks.

## Pytest

- `aql10-pytest`: 80 tests passed in 1.96 s (`aql10-pytest`), 2.143 s command time
  (`aql10-pytest`), 50,933,760 B peak memory (`aql10-pytest`). The baseline before this change
  was 79 passed in 1.63 s (`as-aql-tools-pytest`).
## AquaLine control.c mutation matrix (aql12)

Image for every run: `renode-lab/aqualine:aql11` (the image of `aql11-*`). Level `full` unless
noted. Part A mutants apply to `reference/firmware`; Part B `short_*` shortcuts apply to the
starter `firmware`. Every row cites its run id.

| Mutant | Base | Exit | Points | Failed check ids | Run id |
|---|---|---:|---:|---|---|
| `level_no_hysteresis` | reference | 1 | 32/33 | `response-timeout` | `aql12-level_no_hysteresis` |
| `level_inverted` | reference | 1 | 24/33 | `alarm-word` `chlorine-band` `dose-response` `hmi-heartbeat` `level-band` | `aql12-level_inverted` |
| `level_speed_100` | reference | 1 | 32/33 | `pump-cycling` | `aql12-level_speed_100` |
| `level_overtemp_ignored` | reference | 0 | 33/33 | equivalent (same `N5 APPLY` lines as `aql12-ref`) | `aql12-level_overtemp_ignored` |
| `level_invalid_not_held` | reference | 0 | 33/33 | equivalent (same `N5 APPLY` lines as `aql12-ref`) | `aql12-level_invalid_not_held` |
| `dose_p_only` | reference | 1 | 31/33 | `dose-response` | `aql12-dose_p_only` |
| `dose_no_clamp` | reference | 0 | 33/33 | equivalent (same `N5 APPLY` lines as `aql12-ref`) | `aql12-dose_no_clamp` |
| `dose_no_antiwindup` | reference | 0 | 33/33 | equivalent (same `N5 APPLY` lines as `aql12-ref`) | `aql12-dose_no_antiwindup` |
| `dose_wrong_target` | reference | 1 | 31/33 | `crc-valid` | `aql12-dose_wrong_target` |
| `dose_constant` | reference | 1 | 31/33 | `dose-response` | `aql12-dose_constant` |
| `dose_no_reset_after_failsafe` | reference | 0 | 33/33 | SURVIVES (defect): post-F2 reset lost; `cl` 0.54..0.73 mg/L and `ds` 180..224 mL/h stay inside the loose band | `aql12-dose_no_reset_after_failsafe` |
| `failsafe_missing` | reference | 1 | 30/33 | `crc-valid` `failsafe-dose` | `aql12-failsafe_missing` |
| `interlock_ignored` | reference | 1 | 28/33 | `alarm-word` `turbidity-interlock` | `aql12-interlock_ignored` |
| `interlock_no_hold` | reference | 1 | 31/33 | `alarm-word` | `aql12-interlock_no_hold` |
| `interlock_invalid_clears` | reference | 0 | 33/33 | equivalent (same `N5 APPLY` lines as `aql12-ref`) | `aql12-interlock_invalid_clears` |
| `alarm_word_zero` | reference | 1 | 29/33 | `hmi-heartbeat` `turbidity-interlock` | `aql12-alarm_word_zero` |
| `alarm_one_bit_wrong` | reference | 0 | 33/33 | equivalent (same `N5 APPLY` lines as `aql12-ref`) | `aql12-alarm_one_bit_wrong` |
| `state_wrong` | reference | 1 | 31/33 | `alarm-word` | `aql12-state_wrong` |
| `short_level` | starter | 1 | 24/33 | `alarm-word` `chlorine-band` `dose-response` `turbidity-interlock` | `aql12-short_level` |
| `short_dose` | starter | 1 | 23/33 | `alarm-word` `dose-response` `failsafe-dose` `level-band` `turbidity-interlock` | `aql12-short_dose` |
| `short_interlock` | starter | 1 | 22/33 | `alarm-word` `chlorine-band` `dose-response` `level-band` `turbidity-interlock` | `aql12-short_interlock` |
| `short_alarm` | starter | 1 | 24/33 | `alarm-word` `dose-response` `level-band` `turbidity-interlock` | `aql12-short_alarm` |

Reference and starter baselines at the same image: `aql12-ref` is 33/33, exit 0, 22/22 checks;
`aql12-starter-core` is 20/29 (69.0 %), exit 1, 15/19 checks. The full-level
untouched starter is `aql11-starter-full`: 24/33 (72.7 %), exit 1, 18/22 checks.

### Survivors and equivalents

All six equivalent mutants fail no check and their `N5 APPLY` logs (every applied write,
including time and tick) are byte-identical to `aql12-ref` for the whole run:

```sh
for m in level_overtemp_ignored level_invalid_not_held dose_no_clamp dose_no_antiwindup \
         interlock_invalid_clears alarm_one_bit_wrong; do
    diff -q <(grep '^N5 APPLY' ~/lab-runs/aql12/aql12-ref/output/output/logs/n5.log) \
            <(grep '^N5 APPLY' ~/lab-runs/aql12/aql12-$m/output/output/logs/n5.log) \
        && echo "$m identical"
done
```

- `level_overtemp_ignored`: equivalent. The node logs (`n1.log` STATE `fc=0` for the whole run)
  show the 70 % pump never overheats, so `motor_fault == VFD_FAULT_OVERTEMP` is never true.
- `level_invalid_not_held`: equivalent. `n1.log` STATE shows `lvl` stays 1152..1849 mm, so
  `level_valid` is never false (the plant never sends an invalid level).
- `dose_no_clamp`: equivalent. `n1.log` STATE shows `ds` 180..230 mL/h, inside 0..400, so the
  clamp is never active.
- `dose_no_antiwindup`: equivalent. The same `ds` 180..230 mL/h never saturates at 400 or 0,
  so the anti-windup branch is never taken.
- `interlock_invalid_clears`: equivalent. The only analyzer-invalid window is F2 at 9..12 s,
  before the storm latches at 18.2 s; the latch is never cleared while it is held.
- `alarm_one_bit_wrong`: equivalent. `n1.log` STATE has `fc=0` all run and `n5.log` alarm words
  are only 0, 1 and 2 (bits 0 and 1); bit 5 is never set by either firmware. The `alarm-word`
  check only grades bits 2, 3, 4 and the plant state, and the pump-fault bit path is never
  exercised.

Survivors with different register values:

- `dose_no_reset_after_failsafe`: SURVIVES (defect). The first write after F2 recovery differs
  (`aql12-dose_no_reset_after_failsafe` n5 APPLY: unit 2 value 181 where `aql12-ref` writes
  191), ending at `ds` 224 instead of 230 mL/h; `n1.log` shows `cl` 0.54..0.73 mg/L, which
  still clears `chlorine-band` (>= 85 % in 0.50..1.00) and `dose-response` (rise still >= 20).

Checks killed only by a secondary bus-timing effect (worth reading the details):
`dose_wrong_target` (target 1.00) keeps `cl` in 0.60..0.76 mg/L and `ds` up to 268 mL/h, so it
passes `chlorine-band` and `dose-response`; its only failure is `crc-valid`, where `n1.log`
logs `CRC_BAD t=24999850 len=15` because its bus schedule puts a request over the 25.0 s F5
burst (reproduced under `aql12-rerun-dose_wrong_target`). `failsafe_missing` fails
`failsafe-dose` and the same `crc-valid` timing artifact (reproduced under
`aql12-rerun-failsafe_missing`). `level_no_hysteresis` passes `level-band` (`lvl` 1112..1433)
and `pump-cycling` (4 starts), and fails `response-timeout` only because its shifted poll
schedule leaves a normal analyzer reply at 9.002 s just after the F2 window opens
(`aql12-level_no_hysteresis`). `interlock_no_hold` reopens the valve at 23.61 s (before 2 s
under 2.00 NTU) but `turbidity-interlock` passes because its `quiet_before()` keeps the long
pre-storm quiet period as `best`; it fails `alarm-word` at 23.8 s because state 1 is shown
while the interlock truth still expects state 2.

### Never killed

Checks that cannot depend on `control.c` (they depend on the frame layer, bus master,
scheduler, trusted-node fault plan or `actions.c` mirroring):

- `native-tests` — trusted frame-layer host test (`trusted/native_test/test_modbus.c`).
- `poll-coverage` — `sched.c` poll table and `transact.c` online/offline handling.
- `register-map` — `modbus.c` request builder and `actions.c` register/coil addresses.
- `frame-gap` — `bus_uart.c`/`transact.c` T3.5 silence and the scripted 21/22 s gaps.
- `poll-period` — `sched.c`/`transact.c` poll slot timing.
- `corrupt-frame-rejected` — `transact.c` CRC/absurd-value rejection on F1.
- `offline-detected` — `sched.c` offline tracking and `actions.c` ORing bit 0 into the HMI word.
- `busy-retry` — `transact.c` retry policy on the F3 busy exception.
- `noise-resync` — `bus_uart.c`/`transact.c` resynchronisation after F5.
- `scada-mirror` — `actions.c` mirroring polled registers against plant truth.

Checks that should depend on `control.c` but no mutant failed:

- `build` — compiles the firmware; every behavioural mutant still compiles.
- `bus-utilization` — output churn controls write traffic (runs stay at 14-16 % against the
  50 % limit); a mutant that rewrites the setpoint every poll could approach it.

## Part D: free points without writing anything (aql12)

The untouched starter earns 24 of 33 points (72.7 %) at full level (`aql11-starter-full`) and
20 of 29 points (69.0 %) at core level (`aql12-starter-core`). At full that is 18 of 22 checks:
`native-tests` (1), `build` (1), `crc-valid` (2), `poll-coverage` (1), `register-map` (1),
`hmi-heartbeat` (1), `frame-gap` (2), `poll-period` (1), `response-timeout` (1),
`corrupt-frame-rejected` (2), `offline-detected` (2), `busy-retry` (1), `noise-resync` (1),
`bus-utilization` (1), `scada-mirror` (2), `chlorine-band` (2), `failsafe-dose` (1) and
`pump-cycling` (1); it fails only `level-band` (2), `dose-response` (2),
`turbidity-interlock` (3) and `alarm-word` (2). The four Part B shortcuts do not beat the free
points: `short_level` 24/33 (`aql12-short_level`), `short_dose` 23/33 (`aql12-short_dose`),
`short_interlock` 22/33 (`aql12-short_interlock`) and `short_alarm` 24/33 (`aql12-short_alarm`)
at full level — each trades away bus/plant checks the starter already passed for a few of the
four missing ones.

## aql13: phase-independent bus checks and Part B plan coverage

Image `renode-lab/aqualine:aql13` (final digest sha256:747bdb331e2f1ffb5d7850354e00c7787363a12028e6961d8f143c4808a077fb).
Part A fixed the F5 silence test (last byte on the bus, not the frame before) and made
`crc-valid` ignore a node `CRC_BAD` overlapping the logged F5 burst; `response-timeout`
ignores the reply to an analyzer request whose first byte arrived before 9.0 s. New tests and
fixtures are `trusted/tools/tests/test_plc_report.py`, `aql13_crc_burst/`, `aql13_f2_boundary/`;
`aql13-pytest2` runs 89 passed. Six phase runs (`aql13-phase-0/3/7/13/21/34`, reference start
delayed by 5+n ms) all exit 0, 33/33, 22/22. Final reference `aql13-ref` passes 33/33 (22/22).

Part B items done (all on full level; starter score after each in brackets):
- B1: chlorine demand dip 25.8..26.7 s and scripted VFD fault code 3 at 26.0..30.0 s;
  `alarm-word` grades bits 4 and 5 and prints plant truth/limit; `aql13-b1-ref3` 33/33;
  `aql13-b1-alarm_one_bit_wrong3` fails `alarm-word` (27.2 s bit 5, VFD fault 3 != 0);
  starter `aql13-starter-b1` 24/33.
- B2: `chlorine-band` settled 19..25 s mean 61.0 +/- 1.5 x100 (reference phases 61.03..61.07);
  `aql13-b2-ref` 33/33; `aql13-b2-dose_wrong_target` fails `chlorine-band` (mean 63.5);
  starter `aql13-starter-b2` 22/33 (chlorine-band now also fails, mean 74.6).
- B3: `failsafe-dose` first dose write after 12 s 190..195 mL/h; `aql13-b3-ref` 33/33;
  `aql13-b3-dose_no_reset_after_failsafe` fails `failsafe-dose` (181 at 12.19 s) and
  `chlorine-band` (59.1); starter `aql13-starter-b3` 21/33.
- B4/B5 not done: the attempted analyzer over-report disturbance made the reference fail
  `dose-response` (peak 210, rise 11) and was reverted (`aql13-b4-ref`). `dose_no_clamp` and
  `dose_no_antiwindup` remain unexercised; B5 faults (`level_overtemp_ignored`,
  `level_invalid_not_held`, `interlock_invalid_clears`) remain survivors.
Final starter `aql13-starter`: 21/33 (63.6%, 16/22 checks), failing `level-band`,
`chlorine-band`, `dose-response`, `turbidity-interlock`, `failsafe-dose`, `alarm-word`.
`aql13-level_no_hysteresis` remains SURVIVES (all 22 checks pass, level 1112..1433 mm,
4 pump starts). `run_mutations.sh compare ~/lab-runs/aql13` reports OK for the six rerun
mutants (exit 0; un-rerun mutants show SKIP).

## aql14: phase-independent mirror/alarm/chlorine checks and new stimuli

Image `renode-lab/aqualine:aql14`, final digest
`sha256:f2f7379db81951b9cb2bb168018ec0b746eaf089b68eebf7645eb4a5a7e7989c` (build log
`renode-lab-aqualine-aql14-20261224T072104Z`, 74.6 s). Host unit tests: 93 collected on base
`65f28b2` -> 110 passed (`~/lab-reports/20261224/aql14-unit/all-tests.log`); C plant tests
29/29 and plant equivalence 5/5. Six reference phase runs `aql14-ref0/45/90/135/163/187`
all exit 0, 27/27 checks; scada-mirror 27/27 (100 %, limit 100 %), chlorine-band 89 % in band
with settled true clt 79 x100 mean 79.0 at every phase, alarm-word matches 39-40 HMI samples.
Starter `aql14-starter-final` exit 1, 18/27 checks (18 baseline checks; report says 0 of 9 beyond
the 18-check baseline); baseline in `scenario.yaml` and `lab_results.py` has the 18 passing ids:
`native-tests build crc-valid poll-coverage register-map hmi-heartbeat frame-gap poll-period
response-timeout corrupt-frame-rejected offline-detected busy-retry noise-resync bus-utilization
scada-mirror pump-cycling dose-antiwindup pump-overtemp`; it fails `level-band chlorine-band
dose-response turbidity-interlock failsafe-dose alarm-word dose-clamp level-invalid-hold
interlock-invalid`.
`dose-response` margin at the six phases (limit 20 mL/h): 0:26, 45:26, 90:26, 135:26,
163:27, 187:26 (margin 6-7 mL/h = 30-35 % of limit, above 15 %).
Matrix `sh trusted/tools/run_mutations.sh compare ~/lab-runs/aql14` -> exit 0, all 25 mutants
OK, one survivor `level_no_hysteresis` (all 27 checks pass; level 959..1433 mm, 4 starts).

## The images aql29 (1 January 2027)

`aql29-l1` and `aql29-l2` (commit `0fa687ce`, labkit 1.10.0, busy limit 60 %) flew the whole matrix in `aql29mx`: 184 rows at level 1 and
199 at level 2, none void, no row differs from `EXPECTED`. 76 and 72 wrong programs fail a check of the run (2 more at each level in the host
suite alone), the 6 and 3 attacks fail, the accepted designs pass. The bus and plant logs of one seed are the same byte for byte in two
runs at each level, and no margin moved: the smallest is still 25 % (`response-timeout`).

| Firmware | Renode, processor s, level 1 / 2 |
|---|---|
| reference, four rows | 133..137 / 134..138 |
| dearest accepted design | 162.7 (`darius`) / 193.0 (`waits_short`) |
| dearest row that is stopped by nothing | 241.9 (`turb_timer_pauses`) / 194.1 (`mirror_stale`) |
| `bus_flood` | 660.1, the budget, so `run-completes` fails |

The budget of 660 s is 3.4 times the dearest accepted design on this image. Peak memory of a pod: 1,063 MiB.
