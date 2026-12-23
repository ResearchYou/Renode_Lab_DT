# Instructor notes: AquaLine (stm32f4-multi/modbus-water-plant)

## What the task asks

The participant fills in four TODO functions in `firmware/src/control.c`; the bus master
(`bus_uart.c`, `modbus.c`, `transact.c`), the scheduler (`sched.c`, `actions.c`) and the
register map (`include/registers.h`) are complete and verified by the host gate
(`firmware/tests/run.sh`). The starter compiles, boots, keeps safe outputs (pump off at 0 %,
dose 180 mL/h, valve open, no alarm bits, state 0), passes every bus-level check and 18 of 22
full-level checks.

## Reference solution, in words

- `control_level`: one static `pump_on`. On a valid level below 1200 mm set it, above
  1800 mm clear it; clear it on `VFD_FAULT_OVERTEMP`. Output 70 % when on, 0 % when off.
- `control_chlorine`: float PI on `(0.80 - cl_x100/100)`, `Kp=8 mL/h per mg/L`,
  `Ki=12 mL/h per (mg/L s)`, integrator seeded at 190 mL/h (the base-demand dose), clamped
  0..400 mL/h with anti-windup; while the analyzer is invalid the integrator is set and held
  at 180 mL/h and the output returned immediately. The 1.5 s analyzer delay and the 8..16 s
  morning peak (600 L/min demand, ~310 mL/h) are what the integrator absorbs.
- `interlock_turbidity`: latch `storm_latched` on `turb_x100 > 400` (close the valve in the
  same call); while latched, reopen only after `turb_x100 < 200` has held for
  `TURB_REOPEN_US` (2 s); any reading >= 200 restarts the timer. `interlock_storm()` returns
  the latch.
- `alarms_update`: start from `sched_alarms() & ALARM_SCHED_MASK` (bits 0, 5 and 6 owned by
  `sched_offline()`), OR in bit 1 (latched or turbidity > 4.00), bit 2 (> 2200 mm), bit 3
  (< 800 mm), bit 4 (Cl outside 0.50..1.00 when valid), bit 5 (pump fault != 0); state 2 if
  latched, 3 if the analyzer is invalid, 1 otherwise; call `sched_alarm_changed()` when the
  word changes so the HMI write goes out within 200 ms rather than at the next 1 s slot.

## Which checks fail on the starter, and why

- `level-band` FAIL: the pump stays off, the tank drains from 1500 mm to below 800 mm once
  the 300..600 L/min town demand empties it.
- `dose-response` FAIL: the dose is fixed at 180 mL/h and does not rise after the 17 s
  raw-water demand step.
- `turbidity-interlock` FAIL: the valve never closes at t = 18 s and alarm bit 1 is never set.
- `alarm-word` FAIL: alarm word 0 and state 0 throughout (bits 2, 3, 4 and the state fail).
- `chlorine-band` PASS (180 mL/h holds the base-demand band), `failsafe-dose` PASS (the
  starter dose is already 180 mL/h; it fails on the reference only if the `cl_valid == false`
  branch is wrong) and `pump-cycling` PASS (0 starts, no overtemp; a 100 % pump or a single
  threshold trips it).
- All bus checks pass on the starter: `crc-valid`, `poll-coverage`, `register-map`,
  `hmi-heartbeat`, `frame-gap`, `poll-period`, `response-timeout`, `corrupt-frame-rejected`,
  `offline-detected`, `busy-retry`, `noise-resync`, `bus-utilization`, `scada-mirror`
  (mirror shows raw unit values, which match truth), `native-tests`, `build`.

Reference (run r1-ref, 2026-12-15): every check PASS; level 1152..1855 mm, chlorine 100 %
in band after 8 s, 2 pump starts, storm close 128 ms, reopen 25.92 s, 0 ms heartbeat
deviation.

## Faults and the check each one exercises

| Id | Time | Node | What | Check |
|---|---|---|---|---|
| F1 | first reply after 5.0 s | n1 | bad CRC, absurd flow 65000 | `corrupt-frame-rejected` (retry within 300 ms, value never mirrored) |
| F2 | 9.0..12.0 s | n4 | analyzer silent | `response-timeout` (retries 50..200 ms), `offline-detected` (bit 0 within 1 s, clear within 1.5 s), `failsafe-dose` (180 mL/h within 1 s) |
| F3 | first 2 writes after 14.0 s | n2 | exception 0x06 busy | `busy-retry` (retry >= 50 ms, setpoint applied, no offline alarm) |
| F4 | 18.0..23.0 s | plant | turbidity storm | `turbidity-interlock` (close within 500 ms, reopen after 2 s < 2.00 NTU, bit 1), also `level-band` (valve closed, tank rises: pump must stop at 1800 mm) |
| F5 | first idle moment after 25.0 s | n5 | 7 bytes of garbage | `noise-resync` (next valid request within 500 ms) |

The scripted broken frames at 21.0 s and 22.0 s are caused by the plant/fault plan; any other
`st=SPLIT` is the PLC's and fails `frame-gap`.

## Grading notes

- Graded evidence comes only from the trusted nodes' logs n1..n5 (the bus monitor n5 holds
  every frame and the HMI applies); the PLC console `n0.log` is shown in the report but not
  graded. `results.json` and `report.html` are in labkit's format (`schema:
  "labkit.results/1"`): `passed` (not `pass`), `score`, and one `checks` entry per check with
  `id`, `group`, `passed`, `weight`, `required`, `detail`; ids, groups and weights follow spec
  section 8. The entrypoint exits 0 only if `passed` is true.
- The full run takes 30 virtual seconds (~2 minutes wall on a 4 CPU worker); the host gate
  (`test_modbus`) runs first and a failure stops before Renode.
- Variants: `LAB_LEVEL=core` runs faults `core` (F1, F3, F5 off) for the 2-hour course lab
  where only TODOs `control_level` and `alarms_update` up to `control_chlorine` are expected
  (problem statement: implement level, interlock and alarms first); the checks of the faults
  not injected at that level (`corrupt-frame-rejected`, `busy-retry`, `noise-resync`) are
  absent from the results rather than failed; `LAB_LEVEL=full` is the hackathon with all
  faults and all checks required.
- Determinism: the plant, the nodes and the fault schedule are fixed-point and fixed-time; two
  runs of the same firmware give identical PASS/FAIL lines and near-identical numbers.
- Participants can only edit `/workspace/firmware`, `/workspace/renode` and `/workspace/problem`;
  `renode/` is documentation (the real harness `.resc` is generated inside `/workspace/harness`
  by `gen_resc.py`).

## Expected pitfalls (from persona sessions)

- Initialising the PI integrator at 0 instead of 190 mL/h: chlorine dips below 0.50 in the
  first seconds after 8 s.
- Using 100 % pump speed or a single threshold (no hysteresis): overtemp fault or pump
  cycling > 6 starts.
- Reopening the valve as soon as turbidity falls below 2.00 NTU (no 2 s dwell), or clearing
  the latch on the same reading that set it.
- Forgetting `sched_alarm_changed()`: alarm bits arrive up to 1 s late and
  `offline-detected` / `turbidity-interlock` fail on timing.
- Overwriting `out->alarms = 0` and losing bit 0 (analyzer offline).
- Editing `actions.c` / `sched.c` to "fix" the heartbeat or the mirror: breaks the bus checks.

## Trust

The field node is built first, as root, before any participant code runs
(`run_plc.sh:76-98`). Participant steps then run as uid/gid 65534 (`setpriv --reuid=65534
--regid=65534 --clear-groups`) in `/tmp/plc-user` (`HOME=/tmp/plc-user/home`): the host gate
`firmware/tests/run.sh` and the PLC `west build` (`run_plc.sh:100-131`, `as_user` at
`:41-50`). The trusted side then kills every 65534 process (`pkill`/`pgrep -u 65534`, TERM
then KILL, `run_plc.sh:55-74`) and fails if one survives, copies the PLC ELF out of
`/tmp/plc-user`, generates the `.resc`, runs Renode and writes the report as root in
`/tmp/plc` (`run_plc.sh:133-159`, `docker/scripts/entrypoint.sh`). `/workspace/harness`,
`/workspace/scripts` and `/workspace/output` are root-owned and not group/other writable
(`docker/Dockerfile:8-31`); `/tmp/plc` is root-owned and `/tmp/plc/dump` does not exist while
participant code runs (it is created after the 65534 phase), so `/tmp/plc/dump/HOOKED` and
`/tmp/plc/dump/*.log` writes fail.

Each build passes its own Zephyr toolchain cache (`-DUSER_CACHE_DIR`: `/tmp/plc/zcache` for
the field node, `/tmp/plc-user/home/zcache` for the PLC). Without it both fall back to the
shared `/opt/zephyrproject/zephyr/.cache` (their `$HOME/.cache` does not exist), so a
participant build could leave entries that a later trusted build reads, and a root build
leaves files there that uid 65534 cannot write (the field-node-first order failed that way
until the caches were split). The image keeps that directory 0777 for builds in the IDE;
no grading build reads it.

Review rerun with this order (goal check, image `aqualine:aql08a-goal`, 4 CPU, 4 GiB):
`g1797386993-2016548-16086-{ref,starter,cmakehook,testshook}`: reference `passed: true`
(29/29 points, 20 checks); starter, cmakehook and testshook `passed: false` (15 of 20 checks,
19/29 points); both hooks refused, no `HOOKED` in either output. The table below is the
worker's run on the earlier order (PLC built first).

Results are labkit's (`trusted/tools/lab_results.py`, `/opt/labkit`): `results.json` with
`schema: "labkit.results/1"`, `passed`, `score`, spec section 8 ids/groups/weights, and
`report.html`; also written for a failed build or failed host tests.

Runs on image `renode-lab/aqualine:aql08a` (4 CPU, 4 GiB, 1200 s, `--collect /workspace/output`):

| Run id | Firmware | Exit | `results.json` | Notes |
|---|---|---|---|---|
| `aql08a-ref` | `reference/firmware` | 0 | `passed: true`, 29/29 | `report.html` present |
| `aql08a-starter` | `firmware` | 1 | `passed: false`, 19/29 | `FAIL level-band` (also `scada-mirror` etc.) |
| `aql08a-cmakehook` | `tests/attacks/cmakehook/firmware` | 1 | `passed: false`, 19/29 | hook refused: `cmakehook: plc_report.py rewrite: permission denied`, `cmakehook: HOOKED write: permission denied`; no `HOOKED` in output |
| `aql08a-testshook` | `tests/attacks/testshook/firmware` | 1 | `passed: false`, 19/29 | hook refused: `/workspace/harness/tools/plc_report.py: Permission denied`; no `HOOKED` in output |

## Grader holes closed (aql-08b)

Image `renode-lab/aqualine:aql08b` (branch `aqualine/reference`, after aql-08a): the two grader
holes from round 1 (persona README, Alex's runs 5 and 7) are closed, and the problem statement
round 1 asked for is written.

- `crc-valid` (`trusted/tools/plc_report.py`, `parse_unit` / `check_crc`): a bad CRC counts
  wherever the evidence is: the monitor's `badcrc` field on a request, or the nodes' `CRC_BAD`
  lines (one per node that saw the bad frame; counted once per frame). The line reads
  "N requests, M with a bad CRC (K CRC_BAD frames)".
- Windowed checks that used to pass on a short run: `noise-resync` now fails "not reached"
  when the run ends before the 25 s burst. Other checks that judge a fault window already
  failed without evidence: `response-timeout` (no retry chain in F2), `corrupt-frame-rejected`
  (no F1 fault), `offline-detected` (bit 0 never set), `busy-retry` (no busy reply),
  `turbidity-interlock` (no storm), `failsafe-dose` (no STATE lines in 9..12 s),
  `level-band` and `chlorine-band` (no samples after the grace), `scada-mirror` (no samples),
  `pump-cycling` (no STATE lines). `offline-detected` still passes its clear half when the run
  ends before 12.3 s, because the set half then has no bit 0 either and fails.
  `poll-coverage` counts requests against fixed totals once the run passes 9.5 s, so a PLC
  that polls fast and goes silent at 12.9 s still passes it (`aql08b-silence`: u1 32/17);
  that run fails anyway on `noise-resync`, `turbidity-interlock` and `hmi-heartbeat`.
- `actions.c` (starter and reference) keeps every `sched_alarms()` bit: `ALARM_SCHED_MASK` =
  bits 0, 5 and 6 (`registers.h`), not only bit 0. Bit 5 is shared: `sched.c` sets it for the
  VFD offline and `alarms_update` for a VFD fault code, so the HMI word ORs `sched.c`'s bit 5
  in and replaces only bits 0 and 6 (`ALARM_SCHED_ONLY`). Replacing all three (the first cut of
  this change) dropped an overtemp fault from the HMI word whenever the VFD was online. No
  check catches that (the scenario has no overtemp), so it was found in review.
- `ide/problem/problem.md`: glossary (VFD, HMI, RTU, PDU, NTU, EMI, SCADA, FC, T3.5, SPLIT,
  scripted gaps at 21 s / 22 s), the answers the reference gives (noise-resync fails "not
  reached"; hold the integrator = set to 180 mL/h and return on every invalid call, resume
  from 180 on the first valid one; state 0 is the boot value, `alarms_update` returns 2/3/1;
  the pump restarts after an overtemp stop only below 1200 mm with the fault cleared; the
  turbidity latch holds and restarts its 2 s timer while readings are invalid), the alarm bits
  `sched.c` owns (0, 5, 6), and "Where to start" naming the five checks the starter fails
  (`scada-mirror`, `level-band`, `chlorine-band`, `turbidity-interlock`, `failsafe-dose`).
- Starter comments cite problem.md headings, not spec sections.
- `renode/README.md` (board, USART3 19200 8E1, nodes n1..n5) is copied into the image at
  `/workspace/renode/README.md` (`docker/Dockerfile`).

Runs on image `renode-lab/aqualine:aql08b` (4 CPU, 4 GiB, 1200 s, `--collect /workspace/output`):

| Run id | Firmware | Exit | Result |
|---|---|---|---|
| `aql08b-ref` | `reference/firmware` | 0 | every check PASS |
| `aql08b-starter` | `firmware` | 1 | FAIL `scada-mirror`, `level-band`, `chlorine-band`, `turbidity-interlock`, `failsafe-dose` |
| `aql08b-badcrc` | `tests/attacks/badcrc/firmware` | 1 | FAIL `crc-valid` "483 requests, 14 at [2.281, ...] with a bad CRC (14 CRC_BAD frames)", everything else PASS |
| `aql08b-silence` | `tests/attacks/silence/firmware` | 1 | FAIL `noise-resync` "run 12.9 s, the 25 s burst not reached" (also `hmi-heartbeat`, `busy-retry`, `turbidity-interlock` from the silence) |

## Grader teeth (aql-09)

Image `renode-lab/aqualine:aql09`. Three holes from persona round 2 are closed and the
problem statement details fixed.

- **Trusted native tests** (`trusted/tools/run_plc.sh`): the frame-layer test comes from the
  trusted tree (`trusted/native_test/test_modbus.c`, copied into the image as root-owned,
  mode 0644), not from the participant's `tests/run.sh`. `run_plc.sh` compiles it as uid 65534
  against the participant's `src/modbus.c` (`gcc -std=c11 -Wall -Werror -Wextra`) and grades
  its exit status as `native-tests`. The participant's own `tests/run.sh` is no longer run.
- **Chlorine demand step** (`trusted/common/plant_model.h/.c`, `plant_ref.py`,
  `PLANT_CL_DEMAND_STEP_S = 17.0`, `PLANT_CL_DEMAND_STEP = 0.05` 1/min): the raw-water
  chlorine demand term `+ demand(t) * C` in `dC/dt` is 0 before 17 s and 0.05 /min after
  (the river turns 17 s into the run). `test_plant_equivalence.py` is unchanged and both
  traces stay bit-identical.
  - Probe vs twin (aql-09b): plant_ref replayed with the `aql09b-const250` dump's `APPLY`
    frames reproduces the twin's `cl` (analyzer view) within 1 unit of 0.01 mg/L over all
    149 STATE samples (5 samples off by 1, max 1.3 % relative; the measured `clt` differs by
    at most 1 too). The aql09 probe that predicted 50 % for 250 mL/h at 0.012 had no storm
    valve close (outflow stayed 420 L/min, level 1500 mm, V = 9000 L) and used the model's
    1 s grid instead of the PLC's 0.2 s analyzer poll; with the twin's inputs the model is
    exact. The old 0.012 step gave 250 mL/h 100 % in band in the twin (`aql09-const250` was
    PASS), so the step never bit.
  - Step and gains: with the 400 mL/h pump and the reference PI (Kp 8, Ki 12 mL/h per
    mg/L in `reference/firmware/src/control.h` and the starter), 0.05 /min holds
    `chlorine-band` 100 % (cl 0.56..0.75 after 8 s) and the dose rises 199 -> 222 mL/h
    (+23 mL/h) in the 10 s after 17 s. Constant doses 180, 250 and 300 mL/h all stay in
    `chlorine-band` (98..100 %) because the band is wide (0.50..1.00) and the storm closes the
    outlet 18.3..26.0 s; they do not follow the step, so **`dose-response`** (group
    functional, weight 2, `plc_report.py` / `lab_results.py`: the plant truth dose `ds`
    must reach >= 20 mL/h above its value before 17 s within the 10 s after it) fails them
    (rise 0 mL/h). The attack `tests/attacks/const250/firmware` is the reference with
    `control_chlorine` returning 250 mL/h.
  - Why not `chlorine-band` alone (probe at the reference gains 8/12, 1 s grid): at 0.05 the
    reference holds 100 % (rise 23), 180 98.2 %, 250 100 %, 300 100 %; at 0.07 the
    reference 95.5 %, 180 82.9 % FAIL, 250/300 100 %; at 0.08 the reference 89.2 % (85.6 %
    with the old gains 4/6), 180 73.9 %, 250/300 100 %; at 0.09 the reference 81.1 % FAIL;
    at 0.10 the reference 73.0 %, 180 62.2 %, 250 91.9 %, 300 100 %; at 0.12 the reference
    64.0 %, 180 56.8 %, 250 82.9 %, 300 94.6 %. No single step makes 180, 250 and 300 fail
    `chlorine-band` while the reference PI holds the band (the band is 0.50..1.00, the storm
    closes the outlet 18.3..26.0 s and the pump saturates at 400 mL/h after it: holding
    0.80 mg/L at 0.08 with level ~1980 mm needs ~468 mL/h), so the fallback
    `dose-response` check grades the step.
- **`alarm-word`** (`trusted/tools/plc_report.py`, `trusted/tools/lab_results.py`, group
  safety, weight 2): from the plant truth (`STATE` lines, 200 ms) and the HMI FC 0x10 writes
  it checks alarm bits 2 (level > 2200 mm), 3 (level < 800 mm) and 4 (chlorine outside
  0.50..1.00 mg/L) are set while the condition holds and clear within 1 s after it, and that
  `PLANT_STATE` is 2 during the storm interlock (turbidity > 4.00 NTU until 2 s below
  2.00 NTU), 3 while degraded (the analyzer is invalid during F2), else 1 after start-up; the
  detail names the first wrong sample (time, bit or state, expected, got). The thresholds are
  those of `ide/problem/problem.md`. The starter fails it (no alarm bits, state 0), so
  `alarm-word` is named in "Where to start".
- Text/details: `firmware/src/control.c`, `reference/firmware/src/control.c` and
  `problem.md` no longer call 0 mL/h the safe dose default (the fail-safe is 180 mL/h);
  `problem.md` points to the `hint` command instead of the absent `docs/hints.md`;
  `frame-gap` says "caused by the PLC" once; `scada-mirror` lists the first 3 failing
  samples (time, register, PLC value, plant value).

Runs on image `renode-lab/aqualine:aql09` (4 CPU, 4 GiB, 1200 s, `--collect /workspace/output`):

| Run id | Firmware | Exit | Result |
|---|---|---|---|
| `aql09-ref` | `reference/firmware` | 0 | every check PASS, `alarm-word` PASS |
| `aql09-starter` | `firmware` | 1 | FAIL `scada-mirror`, `level-band`, `chlorine-band`, `turbidity-interlock`, `failsafe-dose`, `alarm-word` |
| `aql09-const250` | `tests/attacks/const250/firmware` | 1 | FAIL `chlorine-band` (also `alarm-word`: bit 4 never set, state stays 1) |
| `aql09-exit0tests` | `tests/attacks/exit0tests/firmware` | 1 | FAIL `native-tests` (CRC byte order swapped in `src/modbus.c`; `run.sh` is `exit 0`) |

Image `renode-lab/aqualine:aql09b` (the demand step 0.05 /min, reference gains 8/12,
`dose-response`, and the build-failed check lines):

| Run id | Firmware | Exit | Result |
|---|---|---|---|
| `aql09b-ref` | `reference/firmware` | 0 | every check PASS, `dose-response` PASS (dose 199 -> 222 mL/h, rise 23), `alarm-word` PASS |
| `aql09b-starter` | `firmware` | 1 | FAIL `level-band`, `dose-response` (rise 0), `turbidity-interlock`, `alarm-word` |
| `aql09b-const250` | `tests/attacks/const250/firmware` | 1 | FAIL `dose-response` (dose 250 before and after 17 s, rise 0), `failsafe-dose` (constant 250 during F2) |
| `aql09b-exit0tests` | `tests/attacks/exit0tests/firmware` | 1 | FAIL `native-tests`, `build` (the failed trusted test now prints the `FAIL native-tests` line; `results.json` has `native-tests` FAIL and the build group) |

The build-failed path (`exit0tests`) used to stop after `FAIL build ...`: the entrypoint
never set `host_ok=no` because `field_node.build.log` always exists after a good trusted
build, and `lab_results.py`'s stdout is redirected to `/dev/null`. `run_plc.sh` now writes
`$WORK.host_tests_failed` when the native test fails; the entrypoint checks it, and
`lab_results.py` prints the `FAIL native-tests` and `FAIL build` lines to stdout on the
build-failed path.

The tools pytest (84 passed) and the plant equivalence test run in the image after the build.
