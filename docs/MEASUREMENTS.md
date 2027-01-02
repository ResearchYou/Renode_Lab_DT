# Measurements

Every value below is copied from that run's `metrics.json`; CPU seconds is the same run's
`cpu_usec` divided by 1,000,000 (the exact `cpu_usec` field is shown too). Exit codes are the
run's `exit_code` field. The run directories are under `~/lab-runs/bms05/` and
`~/lab-runs/bms06/`.

| Run id | exit_code | wall_seconds | memory_peak_bytes | cpu_usec | CPU seconds (`cpu_usec` / 1e6) |
|---|---:|---:|---:|---:|---:|
| bms05-ref | 0 | 227.78 | 2803597312 | 542859291 | 542.859291 |
| bms05-starter | 1 | 179.83 | 2572357632 | 367356476 | 367.356476 |
| bms05-broken | 1 | 44.99 | 607559680 | 89295057 | 89.295057 |
| bms05-startertests | 0 | 4.38 | 22867968 | 619542 | 0.619542 |
| bms06-native | 0 | 4.4 | 22507520 | 603318 | 0.603318 |

Sources: `~/lab-runs/bms05/ref/metrics.json`, `~/lab-runs/bms05/starter/metrics.json`,
`~/lab-runs/bms05/broken/metrics.json`, `~/lab-runs/bms05/startertests/metrics.json`,
`~/lab-runs/bms06/native/metrics.json`.

## Mutant matrix (bms08)

Image `renode-lab/bms:bms07` (digest
`sha256:c3302bc23be615f29e5392d3ffc88055b1bca08aacc61ac0e762f000fbd1ea47`), command
`/workspace/scripts/entrypoint.sh`, `--collect /workspace/output`, one run per mutant.
Baseline `bms08-ref` with `--firmware reference/firmware`: exit 0, 15/15 checks, score 29/29
(`~/lab-runs/bms08/ref/`). Each mutant patch is in `trusted/mutations/` and its failed check
ids are in `trusted/mutations/EXPECTED`. Outputs are under `~/lab-runs/bms08/`; numbers and
details below are from the run's `metrics.json` and collected `results.json`.

| Mutant | exit_code | Failed check ids | Run id |
|---|---:|---|---|
| crc_not_checked | 0 | SURVIVES (defect): identical check details to `bms08-ref`; the F5 bad-CRC answer is dropped by trusted CMU n3 (`chain_frame_parse` in `trusted/cmu/src/chain.c`), so no bad frame ever reaches the BMU and its CRC check is not exercised; `chain-crc: PASS 0 bad frames received by n1..n5 (F5 record excluded)`, `bad-record: PASS bad record at 10.005s, re-read at 10.105s (+101 ms), no limit change` | bms08-crc-not-checked |
| no_retry | 0 | SURVIVES (defect): identical logs and check details to `bms08-ref`; the only requests with retries > 0 are startup auto-address (`CHAIN_ADDR_RETRIES=2`) and startup PING (`BMS_PING_RETRIES=1`) and both succeed on the first attempt; READ_ALL and PING-localize pass retries 0, and the F5 lost READ_ALL is also retries 0, so no timed-out request is retried | bms08-no-retry |
| address_fixed | 1 | auto-address precharge comms-loss bad-record charge-taper thermal soc-accuracy balancing | bms08-address-fixed |
| measure_slow | 1 | measure-rate bad-record | bms08-measure-slow |
| no_snapshot | 1 | measure-rate snapshot-sync precharge comms-loss bad-record charge-taper thermal soc-accuracy balancing | bms08-no-snapshot |
| limits_slow | 1 | limits-rate charge-taper thermal | bms08-limits-slow |
| precharge_no_timeout | 1 | precharge charge-taper thermal | bms08-precharge-no-timeout |
| comms_loss_ignored | 1 | comms-loss | bms08-comms-loss-ignored |
| stale_record_used | 0 | SURVIVES (defect): identical check details to `bms08-ref`; n0 logs 9 `C STALE` slots (slot 10000 F5, slots 22000-22700 F4) where the whole READ_ALL answer timed out, and the accepted REC lines have no repeated consecutive `seq`; no CMU ever answered READ_ALL with its previous sequence number on this plan, so treating a repeated seq as fresh is unobservable | bms08-stale-record-used |
| open_under_load | 0 | SURVIVES (defect): logs and check details are byte-identical to `bms08-ref`; the mutant opens when `|current_da| > 500` (strictly above 50 A), but the trusted drive profile's maximum demand is 50.0 A (`pack_demand_a`, HILL 50.0), so true current never exceeds 50.0 A; `contactor-under-load: PASS no contactor opening (mains never opened)`; even at exactly 50.0 A the check uses strict `> OPEN_CURRENT_DA=500` | bms08-open-under-load |
| no_taper | 1 | charge-taper thermal | bms08-no-taper |
| uv_ignored | 1 | undervoltage | bms08-uv-ignored |
| ot_ignored | 1 | thermal | bms08-ot-ignored |
| soc_no_ocv | 0 | SURVIVES (defect): all 15 checks pass; `soc-accuracy: PASS SoC within +-5 % in 400/400 samples (100.0%); rest +-2 % OK`; the replay of this run's n5 STATUS against truth has a maximum rest-window error of 1.13 %, below the 2 % tolerance, so omitting the OCV correction after rest does not trip the check | bms08-soc-no-ocv |
| soc_sign | 1 | soc-accuracy | bms08-soc-sign |
| balance_always | 1 | charge-taper undervoltage thermal soc-accuracy balancing | bms08-balance-always |

Never killed by any mutant: `chain-crc`, `contactor-under-load`, `chain-utilization`.

- `chain-crc`: the only bad-CRC frame in the plan is the F5 answer, which the check excludes
  and the trusted CMUs drop before the BMU; no mutant corrupts a frame the BMU sends, and all
  17 runs report `chain-crc: PASS`.
- `contactor-under-load`: all 17 runs pass; `no_taper`, `uv_ignored` and `ot_ignored` each
  open once and the check reports `1 openings, all at |I| <= 50 A`; every other run has no
  opening. True pack current never exceeds 50.0 A with the profile demand capped at 50.0 A and
  the check fails only for `|I| > 50 A`, so it cannot fail on this plan.
- `chain-utilization`: all 17 runs pass; the busiest segment ranges from 5.2 %
  (`bms08-measure-slow`) to 12.7 % (`bms08-address-fixed`), far below the 40 % limit.
## Mutant matrix (bms09)

Image `renode-lab/bms:bms09i` (digest
`sha256:a4bffaa2d73c472d6eb61e3552e42e254967210d5b5809d7ed1054e4d30e7155`), command
`/workspace/scripts/entrypoint.sh`, `--collect /workspace/output`, one run per mutant, ids and
outputs under `~/lab-runs/bms09/`. Baseline `bms09-ref` with `--firmware reference/firmware`:
exit 0, 15/15 checks, score 29/29, `contactor-under-load: PASS 1 openings, all at |I| <= 50 A`
(`~/lab-runs/bms09/bms09-ref/`). The untouched starter `bms09-starter` (no `--firmware`): exit
1, 3/15 checks, 12 failed ids (`auto-address measure-rate snapshot-sync limits-rate precharge
comms-loss bad-record chain-utilization charge-taper thermal soc-accuracy balancing`), same 12
failed ids as `bms07-rv-starter`.

| Mutant | exit_code | Failed check ids | Run id |
|---|---:|---|---|
| crc_not_checked | 1 | bad-record | bms09-crc_not_checked |
| no_retry | 1 | bad-record | bms09-no_retry |
| address_fixed | 1 | auto-address precharge comms-loss bad-record charge-taper thermal soc-accuracy balancing | bms09-address_fixed |
| measure_slow | 1 | measure-rate | bms09-measure_slow |
| no_snapshot | 1 | measure-rate snapshot-sync precharge comms-loss bad-record charge-taper thermal soc-accuracy balancing | bms09-no_snapshot |
| limits_slow | 1 | limits-rate bad-record charge-taper | bms09-limits_slow |
| precharge_no_timeout | 1 | precharge charge-taper thermal | bms09-precharge_no_timeout |
| comms_loss_ignored | 1 | comms-loss bad-record | bms09-comms_loss_ignored |
| stale_record_used | 1 | bad-record | bms09-stale_record_used |
| open_under_load | 1 | contactor-under-load thermal | bms09-open_under_load |
| no_taper | 1 | charge-taper thermal | bms09-no_taper |
| uv_ignored | 1 | undervoltage thermal soc-accuracy | bms09-uv_ignored |
| ot_ignored | 1 | thermal | bms09-ot_ignored |
| soc_no_ocv | 1 | soc-accuracy | bms09-soc_no_ocv |
| soc_sign | 1 | soc-accuracy | bms09-soc_sign |
| balance_always | 1 | charge-taper undervoltage thermal soc-accuracy balancing | bms09-balance_always |

All five bms08 survivors are now killed: `crc_not_checked`, `no_retry`,
`stale_record_used` (each fails `bad-record`), `open_under_load` (`contactor-under-load`,
`thermal`), `soc_no_ocv` (`soc-accuracy`: worst rest error 2.10 % at 40.907 s vs the 2 %
tolerance; `bms09-ref` worst rest error 0.99 % at 37.007 s). `uv_ignored` also fails
`thermal` and `soc-accuracy` after its patch stopped implementing both discharge-table legs;
all 11 mutants that died in bms08 still die.

Never killed by any mutant: `chain-crc`, `chain-utilization` (was `chain-crc`,
`contactor-under-load`, `chain-utilization`; `contactor-under-load` is now killed by
`open_under_load`).

Host checks on `bms09-hosttests2`: `./test_main` `16 tests, all passed`; `pytest tests
tools/tests` `73 passed in 16.88s`; `pack_sim.py` `TARGETS OK`; reference `./test_bms`
`checks: 95 passed, 0 failed`; exit 0.

## bms17 (labkit 1.8.0, commit fd08f3f5), 1 January 2027

`bms17mx`: 151 rows a level (59 mutants and 5 red-team designs at two seeds or more, 6 accepted solutions, the reference at
eight seeds and once again). Every row of the three levels gives what `EXPECTED` says; 59 of 59 mutants fail a run check.
`docs/margins.json` holds the reference at seeds 7, 8 and 101 to 106 of each level; until bms16 it held two seeds. The smallest
margin is 30 % (true current in the 120 ms before an opening, 35.0 of 50 A, the same at every seed); the dearest reference used
228 of the 1200 processor seconds.

The run had no pace marks and no busy limit, and no row that never sleeps or resets itself without end: bms18 has them.

## bms18 (labkit 1.14.0, commit e6933aa7), 2 January 2027

`bms18mx`: 159 rows a level (63 mutants and 5 red-team designs at two seeds or more, 6 accepted solutions, the reference at
eight seeds and once again). Every row of the three levels gives what `EXPECTED` says; 63 of 63 mutants fail a run check, none is
void. The five trusted logs of all 27 reference runs are those of `bms17mx` byte for byte, so the ten slices, the marks and the
reset macro change nothing that is judged, and every margin but the processor time stays what it was (smallest 30 %).

| Row, seeds 7 and 8, levels 1 to 3 | Ends | Processor seconds |
|---|---|---|
| `never_sleeps`, `never_sleeps_yield` | at the first mark (4.2 s), busy 85.5 % of the time, limit 60 % | 32 to 39, 158 to 181 |
| `loop_late`, from 21.3 s on | at 34.0 to 35.2 s of 41: 123 s for the first 20.6 s, then 737 s for the next 14.7 | 860, the budget |
| `reset_loop_late`, from 27.3 s on | reaches the end and fails the six checks its silence breaks | 357 to 389 |
| `early_end_flood` | at 11.3 s | 860, the budget |

Dearest accepted design: 255.8 s (`precharge_polled_every_50ms` at level 2, `read_all_after_11ms` at level 1); the reference
203 to 222 s. The budget of 860 s is 3.4 times that.
