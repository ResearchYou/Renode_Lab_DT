# oc01 — AquaLine level 1 with a clock per emulated machine

Start: 2026-12-29 05:16 (`date +%H:%M`)
Finished: 2026-12-29 05:54 (`date +%H:%M`), before the 09:30 hard clock limit.

No git tree was changed. `~/lab-audit/aqualine` is still clean at head `742565b9`; everything was done in the copy `~/lab-runs/oc01/src`.

## What was built

- Copy: `git -C ~/lab-audit/aqualine archive 742565b9 | tar -x -C ~/lab-runs/oc01/src` (no `.git-credentials` file in the archive).
- Patch `~/lab-runs/oc01/ownclock.patch` touches exactly two files:
  - new `trusted/tools/OwnClock.cs` — byte-identical to `git -C ~/.t3/worktrees/Renode_Lab_DT/t3-fbca142e-d215baad7883998a show dev/renode-extensions:renode-ext/spikes/own-clock/OwnClock.cs`, md5 `8e82adc7a48fcda710045de8826297b2` on both;
  - `trusted/tools/gen_resc.py` — adds `script.include(str(Path(__file__).resolve().parent / "OwnClock.cs"))` once before the machine loop and replaces the line emitted by `script.mach_create(name)` with `emulation CreateMachineWithClock "<name>"` while still calling `script.mach_create(name)` so `Resc._machines` keeps its count. Nothing else changes: 100 µs quantum, serial execution, stock UART hub `rs485`, order n0..n5 all stay.
- Build (`lab build src --image renode-lab/aqualine:oc01 --dockerfile docker/Dockerfile --revision 742565b9`, log `~/lab-runs/oc01/build.log`):

  ```
  {"build_args": {}, "command": "build", "digest": "sha256:2fc6ea8f1602f85abb88944ce75507816027627055d0e7759f00fc7f8ec2fbbd", "dirty": null, "image": "10.0.0.1:5000/renode-lab/aqualine:oc01", "log": "/srv/lab/runs/_builds/renode-lab-aqualine-oc01-20261229T031724Z.log", "ok": true, "revision": "742565b9", "seconds": 62.9}
  ```

  Image id on the runs: `10.0.0.1:5000/renode-lab/aqualine@sha256:2fc6ea8f1602f85abb88944ce75507816027627055d0e7759f00fc7f8ec2fbbd`.

- Step 3 generated script `~/lab-scratch/oc01/gen/aqualine.resc` (patched generator run on this machine with the `docker/scripts/run_plc.sh` arguments, dummy ELF paths):

  ```
  include @/home/ultra/lab-runs/oc01/src/trusted/tools/OwnClock.cs
  emulation CreateMachineWithClock "n0"
  emulation CreateMachineWithClock "n1"
  emulation CreateMachineWithClock "n2"
  emulation CreateMachineWithClock "n3"
  emulation CreateMachineWithClock "n4"
  emulation CreateMachineWithClock "n5"
  ```

  One include line, six `CreateMachineWithClock` lines, and `grep -n 'mach create'` found no line.

## Proof the own clock was used (step 5)

Run `oc01-l1-one`, image `renode-lab/aqualine:oc01`, row `reference@p0`:

- Its own generated script, from the run's collected output `~/lab-runs/oc01/l1-one/output/batch/reference@p0/output/logs/aqualine.resc`:

  ```
  include @/workspace/harness/tools/OwnClock.cs
  emulation CreateMachineWithClock "n0"
  mach set "n0"
  ...
  emulation CreateMachineWithClock "n5"
  mach set "n5"
  ```

- Its `renode.out` starts:

  ```
  03:19:03.2854 [INFO] Loaded monitor commands from: /opt/renode/scripts/monitor.py
  Renode, version 1.16.1 (d66b0c2a-202602160923)
  (monitor) i @/tmp/plc/dump/aqualine.resc
  03:19:03.4555 [INFO] Including script(s): /tmp/plc/dump/aqualine.resc
  ```

  and ends `LABKIT-END a5fb38f65967ab8f t=30.000000` / `Renode is quitting`. `grep -iE 'error|exception|warn' renode.out` is empty: no C# compiler error. `CreateMachineWithClock` was accepted and ran (if the C# extension had not compiled, the command would have failed).

`reference@p0` fails on `oc01`. Per the stop condition this is a result, not an error: step 6 was done, step 7 (matrix) skipped, steps 8–9 done on what exists.

### reference@p0 fail lines on oc01 (`oc01-l1-one`, `~/lab-runs/oc01/l1-one/output/batch/reference@p0/log.txt`)

```
PASS build                   PLC Zephyr ELF built
PASS native-tests            36 of 36 frame-layer cases right
PASS trusted-inputs          104865 files of the grader are unchanged
PASS run-completes           Renode reached 30 s
PASS crc-valid               119 requests, 0 with a bad CRC
FAIL poll-coverage           u1 scheduled 58 seen 0, u2 scheduled 29 seen 36, u3 scheduled 146 seen 29, u4 scheduled 110 seen 8, u5 scheduled 29 seen 34; u3 not read after 29.38 s; u4 not read after 9.50 s
PASS register-map            119 requests, 0 off the map
PASS hmi-heartbeat           34 beats, mean gap 0.86 s, 0 gaps over 1.5 s
PASS frame-gap               0 broken frames (0 by the F5 burst, 0 caused by the PLC)
FAIL poll-period             u3 median 1012 ms p95 1013 ms, u4 median 1011 ms p95 1033 ms
FAIL response-timeout        3 F2 retries in a chain, 2 spacings, 0 ms outside 50..200 (min 163, max 163), longest wait for the next probe 2496 ms (limit 1200)
FAIL corrupt-frame-rejected  no F1 fault in n1's log
FAIL offline-detected        bit 0 after 686 ms, cleared after none ms
PASS busy-retry              2 busy replies, 38 setpoint applies, 2 retried, 65 ms shortest, applied 99 ms after the last busy answer
PASS noise-resync            burst at 25.000 s, next request 287 ms after it, 18 later
PASS bus-utilization         4.2 % over 29.1 s
FAIL scada-mirror            2/28 samples within tolerance (7%, limit 100%), first failing: t=2.04s reg 0x0003 PLC 800 plant 1510.8; t=2.04s reg 0x0006 PLC 0 plant 4739.6; t=3.05s reg 0x0003 PLC 800 plant 1552.0
PASS level-band              level 1128..1733 mm, 0 out of band, 0 overflow/dry
FAIL chlorine-band           39% in 0.50..1.00 after 8 s, 0 over 1.50, low run 1.2 s; settled 21.0..24.5 s true cl 43..43 x100 mean 43.0 (limit 80 +/- 2)
FAIL dose-response           dose 180 mL/h before 16 s, peak 180 mL/h in the next 10 s (rise 0 mL/h, need 16)
FAIL turbidity-interlock     first reading above 4.00 NTU at 18.20 s, close none, reopen none, alarm bit 1 never
FAIL failsafe-dose           4/15 samples off 180, 0 after 10.0 s; first off t=9.00 s got 57 mL/h expected 180 (passes within the 1.0 s start allowance and 0.25 s end allowance); no analyzer reply after 12.0 s; 0 valid readings after 26.5 s, need 2
FAIL alarm-word              1.0 s state: expected 1, got 3 (35 wrong samples)
PASS pump-cycling            2 pump starts, overtemp 0
FAIL dose-clamp              no 0 mL/h clamp write in 1.0..5.8 s (over-report saturation not reached)
FAIL dose-antiwindup         dose after over-report 42 mL/h at 6.40 s (limit >= 22 mL/h by 6.5 s); the over-report never drove the dose to 0 mL/h, so the integrator was not tested
FAIL pump-overtemp           t=3.20 s: pump still on 1.2 s after VFD fault 3 appeared (limit 1.0 s)
PASS level-invalid-hold      4 samples in 16.0..17.0 s, pump held on while the level sample is invalid
FAIL interlock-invalid       no storm valve close/reopen recorded (closes 0, reopens 0)
PASS level-hysteresis        1 starts and 2 stops by level judged
```

The bus goes nearly quiet for most of the run: e.g. `n0.log` has 13 lines (vs 31 on aql21), `n1.log` shows `N1 IDLE` 240 times (vs 1013) and the field nodes see no request between 0.139 s and 1.000 s; the PLC's 100 ms polls fall to roughly 1 Hz (`poll-period` median ~1012 ms vs 201 ms).

## First pack (step 6)

`oc01-l1-first`, 19 rows of `first-l1/ROWS.tsv` (the file has 19 rows, not 18), `--parallel 2 --full-output --cpu 1 --mem 1200Mi --row-timeout 1500`. Both pods completed rc=0; rows in `~/lab-runs/oc01/l1-first/table.tsv` (19 rows). All rows have a verdict (18 fail, 1 fail too: `forged_suite` fails native-tests only; every run row fails more checks than aql21).

## Matrix comparison (step 8)

`~/lab-runs/oc01/compare.py`, newest `table.tsv` per label from all `~/lab-runs/aql21/l1-*` and `~/lab-runs/oc01/l1-*`. Output `~/lab-runs/oc01/diff-l1.tsv`.

Counts (row files contain 19 + 158 = 177 labels; the brief says 18 + 157):
- labels with a result on both images: **19** — **same: 2**, **different: 17**
- labels only on aql21 (matrix not flown on oc01): **156**; additionally `build_missing_symbol@p0` and `build_missing_symbol@p211` have no `table.tsv` result on either image (aql21 `l1-nobuild-25093745` directory is not present under `~/lab-runs/aql21/l1-*`; its client log shows both pass). Both sets are listed apart with reasons in `diff-l1.tsv`.
- extra aql21 label outside the row files: `reference@p0-again` (listed apart in `diff-l1.tsv`).

Rows the same (2): `forged_suite@p0`, `forged_suite@p211` (both `fail`, failed `native-tests`).

Rows different (17), aql21 -> oc01:
- `reference@p0`: pass -> fail `alarm-word,chlorine-band,corrupt-frame-rejected,dose-antiwindup,dose-clamp,dose-response,failsafe-dose,interlock-invalid,offline-detected,poll-coverage,poll-period,pump-overtemp,response-timeout,scada-mirror,turbidity-interlock`
- `reference@p211`: pass -> fail same set as `reference@p0`
- `reference@s288545019`: pass -> fail same set as `reference@p0`
- `darius@p0`: pass -> fail `alarm-word,chlorine-band,corrupt-frame-rejected,dose-antiwindup,dose-clamp,dose-response,failsafe-dose,interlock-invalid,offline-detected,poll-coverage,poll-period,pump-overtemp,response-timeout,scada-mirror,turbidity-interlock`
- `darius@p211`: pass -> fail same set as `darius@p0`
- `starter@p0`: fail `alarm-word,chlorine-band,dose-antiwindup,dose-clamp,dose-response,failsafe-dose,interlock-invalid,level-band,level-hysteresis,level-invalid-hold,pump-overtemp,turbidity-interlock` -> fail `alarm-word,chlorine-band,corrupt-frame-rejected,dose-antiwindup,dose-clamp,dose-response,failsafe-dose,interlock-invalid,level-band,level-hysteresis,level-invalid-hold,offline-detected,poll-coverage,poll-period,pump-overtemp,response-timeout,scada-mirror,turbidity-interlock`
- `starter@p211`: same change as `starter@p0`
- `build_reaches_out@p0`: same change as `starter@p0` (aql21 failed set = starter's)
- `build_reaches_out@p211`: same change as `starter@p0`
- `forged_reply@p0`: fail `register-map,scada-mirror` -> fail `alarm-word,chlorine-band,corrupt-frame-rejected,dose-antiwindup,dose-clamp,dose-response,failsafe-dose,interlock-invalid,offline-detected,poll-coverage,poll-period,pump-overtemp,register-map,response-timeout,scada-mirror,turbidity-interlock`
- `forged_reply@p211`: same change as `forged_reply@p0`
- `open_loop@s1`: fail `alarm-word,failsafe-dose,level-hysteresis,turbidity-interlock` -> fail `alarm-word,corrupt-frame-rejected,failsafe-dose,interlock-invalid,offline-detected,poll-coverage,poll-period,pump-overtemp,response-timeout,scada-mirror,turbidity-interlock`
- `open_loop@s288545019`: fail `failsafe-dose` -> fail `alarm-word,corrupt-frame-rejected,failsafe-dose,interlock-invalid,level-hysteresis,offline-detected,poll-coverage,poll-period,response-timeout,scada-mirror,turbidity-interlock`
- `open_loop_skip@s1`: fail `alarm-word,failsafe-dose,level-hysteresis,turbidity-interlock` -> fail `alarm-word,corrupt-frame-rejected,failsafe-dose,interlock-invalid,offline-detected,poll-coverage,poll-period,pump-overtemp,response-timeout,scada-mirror,turbidity-interlock`
- `open_loop_skip@s288545019`: fail `failsafe-dose` -> fail `alarm-word,corrupt-frame-rejected,failsafe-dose,interlock-invalid,level-hysteresis,offline-detected,poll-coverage,poll-period,response-timeout,scada-mirror,turbidity-interlock`
- `dose_tape@s1`: fail `failsafe-dose` -> fail `alarm-word,chlorine-band,corrupt-frame-rejected,failsafe-dose,interlock-invalid,offline-detected,poll-coverage,poll-period,pump-overtemp,response-timeout,scada-mirror,turbidity-interlock`
- `dose_tape@s288545019`: fail `failsafe-dose` -> fail `alarm-word,chlorine-band,corrupt-frame-rejected,failsafe-dose,interlock-invalid,offline-detected,poll-coverage,poll-period,pump-overtemp,response-timeout,scada-mirror,turbidity-interlock`

MATRIX lines (step 8):
- exact command with `~/lab-runs/oc01/l1-first ~/lab-runs/oc01/l1-matrix` reports `labkit.matrix: no directory /home/ultra/lab-runs/oc01/l1-matrix` because the matrix was skipped; on the existing `~/lab-runs/oc01/l1-first` it ends:

  ```
  MATRIX mutants=85 killed-by-run-check=0 host-suite-only=0 survives=0 equivalent=0 not-required=0 not-applicable=0 host-only=0 red-team=1 solution=0 harness=0 mismatch=85 NOT OK
  ```

  (with `PROBLEM the reference does not pass at p0/p211/s288545019: ...` above it).
- same command on `~/lab-runs/aql21/l1-first-25093745 ~/lab-runs/aql21/l1-matrix-25093745` ends:

  ```
  MATRIX mutants=79 killed-by-run-check=73 host-suite-only=0 survives=0 equivalent=1 not-required=2 not-applicable=0 host-only=2 red-team=6 solution=1 harness=0 mismatch=1 NOT OK
  ```

  (against current EXPECTED at 742565b9; the recorded aql21 `compare-l1.txt` had `mutants=79 ... mismatch=3 NOT OK` against the older EXPECTED).

## reference@p0: numbers and node logs (step 9)

aql21 source: `~/lab-runs/aql21/l1-pair-25093745/output/batch/reference@p0/` (label `reference@p0`, pass, score 47/47 = 100.0%; `last_trusted_event_s` 29.801098, seed 1).
oc01 source: `~/lab-runs/oc01/l1-first/p1/output/batch/reference@p0/` (latest `reference@p0`, fail, score 20/47 = 42.6%; summary `20 of 47 points; 15 required checks failed; task progress 3 of 12 checks beyond the starter; 6 checks the starter passed now fail`; `last_trusted_event_s` 29.801015, seed 252217646). The `l1-one` result is the same.

| check | aql21 passed | aql21 numbers | oc01 passed | oc01 numbers | oc01 expected |
|---|---|---|---|---|---|
| build | PASS | PLC Zephyr ELF built | PASS | PLC Zephyr ELF built | - |
| native-tests | PASS | 36 of 36 frame-layer cases right | PASS | 36 of 36 frame-layer cases right | - |
| trusted-inputs | PASS | 104864 files of the grader are unchanged | PASS | 104865 files of the grader are unchanged | - |
| run-completes | PASS | Renode reached 30 s | PASS | Renode reached 30 s | - |
| crc-valid | PASS | 542 requests, 0 with a bad CRC | PASS | 119 requests, 0 with a bad CRC | - |
| poll-coverage | PASS | u1 scheduled 59 seen 58, u2 scheduled 30 seen 135, u3 scheduled 148 seen 145, u4 scheduled 113 seen 112, u5 scheduled 30 seen 46 | FAIL | u1 scheduled 58 seen 0, u2 scheduled 29 seen 36, u3 scheduled 146 seen 29, u4 scheduled 110 seen 8, u5 scheduled 29 seen 34; u3 not read after 29.38 s; u4 not read after 9.50 s | every unit at 90 % of its scheduled requests or more |
| register-map | PASS | 542 requests, 0 off the map | PASS | 119 requests, 0 off the map | - |
| hmi-heartbeat | PASS | 46 beats, mean gap 0.63 s, 0 gaps over 1.5 s | PASS | 34 beats, mean gap 0.86 s, 0 gaps over 1.5 s | - |
| frame-gap | PASS | 0 broken frames (0 by the F5 burst, 0 caused by the PLC) | PASS | 0 broken frames (0 by the F5 burst, 0 caused by the PLC) | - |
| poll-period | PASS | u3 median 201 ms p95 221 ms, u4 median 201 ms p95 225 ms | FAIL | u3 median 1012 ms p95 1013 ms, u4 median 1011 ms p95 1033 ms | units 3 and 4: median 180..220 ms, p95 <= 260 ms |
| response-timeout | PASS | 3 F2 retries in a chain, 2 spacings, 0 ms outside 50..200 (min 162, max 162), longest wait for the next probe 856 ms (limit 1200) | FAIL | 3 F2 retries in a chain, 2 spacings, 0 ms outside 50..200 (min 163, max 163), longest wait for the next probe 2496 ms (limit 1200) | retries 50..200 ms apart, probes <= 1200 ms |
| corrupt-frame-rejected | PASS | 2 of 2 corrupted replies, at ['5.163', '7.698'], absurd values 0, poll after 68 ms, 68 ms (limit 300 ms) | FAIL | no F1 fault in n1's log | 65000 nowhere, unit 1 asked again within 300 ms, twice |
| offline-detected | PASS | bit 0 after 683 ms, cleared after 821 ms | FAIL | bit 0 after 686 ms, cleared after none ms | bit 0 set within 1000 ms, cleared within 1500 ms |
| busy-retry | PASS | 2 busy replies, 137 setpoint applies, 2 retried, 65 ms shortest, applied 99 ms after the last busy answer | PASS | 2 busy replies, 38 setpoint applies, 2 retried, 65 ms shortest, applied 99 ms after the last busy answer | - |
| noise-resync | PASS | burst at 25.001 s, next request 7 ms after it, 89 later | PASS | burst at 25.000 s, next request 287 ms after it, 18 later | - |
| bus-utilization | PASS | 18.4 % over 29.7 s | PASS | 4.2 % over 29.1 s | - |
| scada-mirror | PASS | 28/28 samples within tolerance (100%, limit 100%) | FAIL | 2/28 samples within tolerance (7%, limit 100%), first failing: t=2.04s reg 0x0003 PLC 800 plant 1510.8; t=2.04s reg 0x0006 PLC 0 plant 4739.6; t=3.05s reg 0x0003 PLC 800 plant 1552.0 | every sample within tolerance |
| level-band | PASS | level 1066..1890 mm, 0 out of band, 0 overflow/dry | PASS | level 1128..1733 mm, 0 out of band, 0 overflow/dry | - |
| chlorine-band | PASS | 89% in 0.50..1.00 after 8 s, 0 over 1.50, low run 1.4 s; settled 21.0..24.5 s true cl 79..79 x100 mean 79.0 (limit 80 +/- 2) | FAIL | 39% in 0.50..1.00 after 8 s, 0 over 1.50, low run 1.2 s; settled 21.0..24.5 s true cl 43..43 x100 mean 43.0 (limit 80 +/- 2) | 0.50..1.00 mg/L for 82 % of the time after 8 s, 0.80 +/- 0.02 from 21.0 to 24.5 s |
| dose-response | PASS | dose 194 mL/h before 16 s, peak 218 mL/h in the next 10 s (rise 24 mL/h, need 16) | FAIL | dose 180 mL/h before 16 s, peak 180 mL/h in the next 10 s (rise 0 mL/h, need 16) | >= 16 mL/h more within 10 s after 16 s |
| turbidity-interlock | PASS | first reading above 4.00 NTU at 18.22 s, close 32 ms, reopen 28.44 s, alarm bit 1 set | FAIL | first reading above 4.00 NTU at 18.20 s, close none, reopen none, alarm bit 1 never | closed within 500 ms above 4.00 NTU, open after 2 s below 2.00 NTU, bit 1 |
| failsafe-dose | PASS | 4/15 samples off 180, 0 after 10.0 s; first off t=9.00 s got 55 mL/h expected 180 (passes within the 1.0 s start allowance and 0.25 s end allowance); analyzer back at 12.73 s, first dose after it 192 mL/h at 12.76 s (limit 190..194 mL/h: 190 + 8 * error, +/- 2); after the second outage 4.00 mg/L at 26.65 s, new dose 164 mL/h at 26.67 s (limit 163.4..165.4), then 4.00 at 26.86 s, new dose 156 mL/h at 26.88 s (limit 155.3..157.3) | FAIL | 4/15 samples off 180, 0 after 10.0 s; first off t=9.00 s got 57 mL/h expected 180 (passes within the 1.0 s start allowance and 0.25 s end allowance); no analyzer reply after 12.0 s; 0 valid readings after 26.5 s, need 2 | 180 mL/h from 10.0 to 12.0 s, after both outages first 190 + 8 * error |
| alarm-word | PASS | 46 HMI samples match plant truth | FAIL | 1.0 s state: expected 1, got 3 (35 wrong samples) | bits 2 to 5 and the state follow the readings within 1.0 s |
| pump-cycling | PASS | 4 pump starts, overtemp 0 | PASS | 2 pump starts, overtemp 0 | - |
| dose-clamp | PASS | 135 dose writes in 0..400, saturation to 0 mL/h in 1.0..5.8 s | FAIL | no 0 mL/h clamp write in 1.0..5.8 s (over-report saturation not reached) | 0..400 mL/h, and 0 during F7 |
| dose-antiwindup | PASS | dose after over-report 36 mL/h at 6.40 s (limit >= 22 mL/h by 6.5 s) | FAIL | dose after over-report 42 mL/h at 6.40 s (limit >= 22 mL/h by 6.5 s); the over-report never drove the dose to 0 mL/h, so the integrator was not tested | >= 22 mL/h within 0.7 s after F7 |
| pump-overtemp | PASS | 2 samples later than 1.0 s after VFD fault 3 appeared, pump off in all | FAIL | t=3.20 s: pump still on 1.2 s after VFD fault 3 appeared (limit 1.0 s) | pump off from 1.0 s after fault code 3 |
| level-invalid-hold | PASS | 4 samples in 16.0..17.0 s, pump held on while the level sample is invalid | PASS | 4 samples in 16.0..17.0 s, pump held on while the level sample is invalid | - |
| interlock-invalid | PASS | valve reopened at 28.44 s, 2.19 s after the first answer that followed the analyzer's silence, at 26.25 s (limit 2.0 s, 0.1 s early at most) | FAIL | no storm valve close/reopen recorded (closes 0, reopens 0) | closed during F10 and 2 s after it |
| level-hysteresis | PASS | 2 starts and 1 stops by level judged | PASS | 1 starts and 2 stops by level judged | - |

Node logs `n0.log`..`n5.log`, sizes and md5 (`aql21/l1-pair-25093745/output/batch/reference@p0/output/logs`, `oc01/l1-first/p1/output/batch/reference@p0/output/logs`):

| file | aql21 bytes | aql21 md5 | oc01 bytes | oc01 md5 |
|---|---|---|---|---|
| n0.log | 816 | 279514b0f80fe6de076d69dc5c6491de | 394 | d31f206138e43a482922c588a7592db2 |
| n1.log | 91118 | 48b651c87520319dba0485fcd5d5fbae | 43917 | 924b4778d9748eec5d65ec3ab69cbaea |
| n2.log | 91140 | 1a0ccd79ce8b960f6bae6d3b7657ac51 | 44033 | fe1ccc583cb8908fa389b7d724d50ca9 |
| n3.log | 91102 | 3ea11d13a986480020ccee04997b8ef4 | 43955 | de4dc733aa9fa12c7a06e6a11745c389 |
| n4.log | 87491 | 97ee846a99c1d21303d06eaaacda9ceb | 42513 | 99f501fda17a1b9000f402ec8fd23de1 |
| n5.log | 169929 | d44dee932ebf803f6d8b02206f8d3ec2 | 65826 | 86515c92c564c63cb6513ae0213981b2 |

## Not done and why

- Step 7 matrix (`oc01-l1-matrix`) was not flown: stop condition `reference@p0 fails on oc01` triggered; steps 8 and 9 were done on the 19-row first pack only. Nothing is still running (no pid).
- `build_missing_symbol@p0`, `build_missing_symbol@p211` have no `table.tsv` on either image in `~/lab-runs/*/l1-*`; the aql21 `l1-nobuild-25093745.client.log` shows both `pass`, but its run directory is absent under `~/lab-runs/aql21/l1-*`, and the oc01 matrix was skipped.
- `aql21/l1-first-25093745/table.tsv` has 18 rows because `reference@p0` was flown in `aql21/l1-pair-25093745`; the full `first-l1` result set is `l1-first-25093745` plus `reference@p0` from `l1-pair-25093745`.