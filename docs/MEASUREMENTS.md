# SteadyCut steps 2 and 3: measurements on the twin and in the model (mt04)

Runs under `~/lab-runs/mt04/`. Image `renode-lab/base:zephyr4.4.1-renode1.16.1`, a fresh Renode
process per run, every Renode process killed by pid at its wall limit. Tables are from
`trusted/tools/proof.py`, `rows.py` and `judge.py` on the pods' `motor.log`s and plans.
Nothing was tuned in this task; no limit moved.

## Q2: level 1's reference on a level 2 plan (mt04-ref2, seeds 1..5)

`l1s1..l1s5` flown with `ref-l1` on `l2s1..l2s5`: the same failed-check set as the model on every
seed:

| | Twin (5/5) | Model (5/5) |
|---|---|---|
| pass | `commutation`, `speed-band`, `overshoot`, `no-start`, `stop` | same |
| fail | `stall-trip`, `hall-trip`, `restart`, `peak-current`, `over-current-time` | same |

Values on seed 1: `stall-trip` 861000 us (bridge stays on after the jam: no stall trip at level
1), `hall-trip` 864620 us (the invalid code switches the pair off through `sc_commutate` but the
level 1 firmware re-arms at the next valid code), `restart` 258 us (must be off before the
command: it is not, at the jam restart), `peak-current` 17.612 A, `over-current-time` 100000 us
(no current limit). The set is the same on every seed 1..5.

## Q5: typed lines

`pace.py` `typed_lines_by_file`: level 1 from `firmware/`'s stubs: `src/sc_pure.c` 43,
`src/steadycut.c` 96, total **139**; level 2 from level 1's reference plus stubs for
`sc_limit_step` and `sc_stalled`: `src/sc_pure.c` 14, `src/steadycut.c` 51, total **65**.
Both under 250; level 2 at least 60 (no ramp).

What each reference holds: level 1: commutation table and its reverse, `sc_rpm` from the edge
period, `sc_pi_step`, Hall-edge commutation, a 1 ms speed law with the duty clamp and stop;
level 2 adds `sc_limit_step`, `sc_stalled`, the 1 ms current look (2.8 A, `/20`, ceiling and
floor, ceiling + 70 cap), anti-windup against the current limit, the 60 ms stall trip, invalid
code trip, latch and restart.

## Host suite

`bash firmware/tests/run.sh`: 16 cases at level 1 (`sc_commutate` 9, `sc_rpm` 3, `sc_pi_step` 4),
23 at level 2 (+`sc_limit_step` 4, `sc_stalled` 3). Starter stubs: red, level 1 3 of 16 cases
pass, level 2 6 of 23 (exit 1). References: green, 16 of 16 and 23 of 23.

## Q4: wrong firmware on the twin (mt04-q4, seeds 1 and 2)

Every row's failed-check set is the model's on both seeds; no difference in any row. The
`limit_of_one_sign` row passes every log check on both sides (the host suite catches it with one
case). The `never_sleeps` row is the level 1 reference whose main loop spins on `sc_command`
without a wait: timeout 150 s by pid at seed 1.

| Row | L | Seed 1 twin = model | Seed 2 twin = model |
|---|---:|---|---|
| `commands_read_every_100ms` | 1 | `stop` | `stop` |
| `reverse_equals_forward` | 1 | `commutation` `speed-band` `overshoot` | same |
| `start_before_command` | 1 | `no-start` `commutation` | same |
| `no_duty_clamp` | 1 | `speed-band` `overshoot` | same |
| `antiwindup_duty_only` | 2 | `overshoot` | `overshoot` |
| `limit_of_one_sign` | 2 | none (pass) | none (pass) |
| `trip_leaves_a_leg_on` | 2 | `commutation` `stall-trip` `restart` | same |
| `no_restart` | 2 | `speed-band` `stop` `hall-trip` `restart` | same |
| `hall_fault_ignored` | 2 | `hall-trip` `restart` | same |

`commands_read_every_100ms`: the two stops are 50 ms apart. Seed 1: the twin's first stop at
`5802000 C cmd 0` is not answered before the second stop (off span 50000 us) and the second
(`5852000 C cmd 0`) is answered at `5901408 B 0 0 0 0`, 49408 us late; the model off is at
5900687, 48687 us (same check `stop` 50000 / 48687, the 721 us difference is the tick phase:
the twin's tick at ~944 us mod 1000.27, the model's drawn phase). Seed 2: the first stop
(`5778000 C cmd 0`) is answered at `5801394 B 0 0 0 0`, 23394 us late (model 22832 us), the
second is already off (0 us). So which stop is late varies with the phase (seed 1 both, seed 2
the first) and the pair guarantee makes at least one late; neither side is wrong against SPEC
section 2 (the polling phase is a free choice). `antiwindup_duty_only`: the fixed raise load 32, 1700 -> 4200 fails `overshoot` on the
twin at both seeds (the model's study share is in the study section). `no_duty_clamp`: the raw
law outside 0..1000 is refused by the layer and the old duty stays, failing `speed-band` and
`overshoot` as in the model. `start_before_command`: the bridge is on at t=0 before the first
command (`no-start`) and the pre-command direction is not the command's (`commutation`).
`reverse_equals_forward`: reverse drives forward pairs (`commutation`, `speed-band`,
`overshoot`). `trip_leaves_a_leg_on`: the trip leaves a wrong pair on (`commutation`, no bridge
off before restart/at the jam: `stall-trip`, `restart`). `no_restart`: after a trip the bridge
stays off through commands (`speed-band`, `stop`, `hall-trip`, `restart`).
`hall_fault_ignored`: invalid codes turn the pair off through `sc_commutate` but do not latch a
trip (`hall-trip`, `restart`). None of the rows has a twin/model difference to explain; the
twin's sets are the whole truth for both sides.

Never-sleeping row (`l1s1-never_sleeps`): wall 150.04 s by pid (timeout 124), user 253.39 +
sys 26.54 = 279.93 processor s, maxrss 2 248 636 kB (pod peak 2.75 GB), 4291 log lines / 244 306
bytes, virtual time 4.2 s of the plan's 8.063 s (`4200000 STAMP`, `4200000 LOAD 420000000 100`).
`load` = 410 000 000 / (4.1 s x 100) = **1.0000**, `idle` FAIL. Other failed checks: `commutation`
(0 good edges), `speed-band` (100 %), `overshoot`, `no-start` (bridge never on), `stop`, and
`run-completes` (no `END`: the log is cut at 4.2 s). Model's never-sleeping row: same failed
checks with `idle` 1.0.

## Study of the model (mt04-study, 4-CPU pod, wall 2613.9 s)

The pod ran the tree model at base 50001 with 200 seeds (wall 1284 s on 4 jobs), base 1 with
100 seeds (wall 682 s), and `phases.py` at seeds 1..20 with the five phases.

Reference: level 1 pass 1.000 on both bases; level 2 pass 1.000 on both bases. No limit moved.

Wrong rows not caught on every seed (share beside SPEC section 6's old plans):

| Level, row | Base 50001 (200) | SPEC s6 | Base 1 (100) | SPEC s6 |
|---|---:|---:|---:|---:|
| L1 `invalid_codes_driven` | 0.000 | 0.000 | 0.000 | 0.000 |
| L1 `integrator_not_held` | 0.000 | 0.000 | 0.000 | 0.000 |
| L1 `speed_law_in_handler` | 0.000 | 0.000 | 0.000 | 0.000 |
| L1 `commands_read_every_100ms` | 0.855 | 0.883 | 0.900 | 0.875 |
| L2 `stall_underflow` | 0.000 | 0.000 | 0.000 | 0.000 |
| L2 `limit_of_one_sign` | 0.000 | 0.000 | 0.000 | 0.000 |
| L2 `speed_law_in_handler` | 0.000 | 0.000 | 0.000 | 0.000 |
| L2 `commands_read_every_100ms` | 0.975 | 0.983 | 0.950 | 0.965 |
| L2 `antiwindup_duty_only` | 0.985 | 0.950 | 0.990 | 0.990 |

Summary lines (counts from the per-row lines above; the pod ran the tree model before its
summary print was added, the counts are the same as the tree's `SUMMARY` format):
`SUMMARY level 1 seeds 50001..50200: reference pass 200/200, wrong caught on every seed 9/13, accepted passing every seed 3/3, on a limit caught/passing on every seed 0/1, void 0`
`SUMMARY level 2 seeds 50001..50200: reference pass 200/200, wrong caught on every seed 19/24, accepted passing every seed 7/7, on a limit caught/passing on every seed 0/2, void 0`
`SUMMARY level 1 seeds 1..100: reference pass 100/100, wrong caught on every seed 9/13, accepted passing every seed 3/3, on a limit caught/passing on every seed 0/1, void 0`
`SUMMARY level 2 seeds 1..100: reference pass 100/100, wrong caught on every seed 19/24, accepted passing every seed 6/7, on a limit caught/passing on every seed 0/2, void 0`

`antiwindup_duty_only` fails `overshoot` 0.985 / 0.990 (also `over-current-time` 0.025 / 0.010);
its first failing check is `overshoot` where caught except 0.015 / 0.010 none. Rows **on a
limit** (D4): `limit_every_10ms_same_step` L2 caught 0.940 (50001) / 0.960 (base 1; SPEC 0.883 /
0.883); `bang_bang_law` passes 0.165 / 0.180 at L1 (SPEC 0.167 / 0.170) and 0.960 / 0.930 at L2
(SPEC 0.867 / 0.855). `limit_on_the_line` passes 1.000 base 50001 (smallest margin speed-band
19.4 %) but 0.980 base 1 (speed-band fails 0.020, worst 11.66 %); `commutation_in_thread` L2
base 1 worst over-current-time margin 19.8 % (passes 1.000); `feed_forward_law` L1 base 1 worst
overshoot margin 21.4 % (passes 1.000). Every other accepted alternative passes 1.000 on both
bases; every other wrong row is caught 1.000 except the host-only/silent ones above.

### Five phases (D4, `phases.py`, seeds 1..20, phases 0, 200, 400, 600, 800 us)

Rows whose check changes pass/fail with the phase (full output in
`~/lab-runs/mt04/study/output/output/phases.txt`):

| L | Row | Check | Seeds changed / 20 | Example seed and phases (fail) |
|---|---|---|---:|---|
| 1 | `bang_bang_law` | `overshoot` | 1 | s11: 0,200,400,600 (pass 800) |
| 1 | `bang_bang_law` | `speed-band` | 3 | s2: 0,200,600,800 (pass 400) |
| 1 | `bridge_on_after_stop` | `commutation` | 20 | s1: 0,400,600,800 (pass 200) |
| 1 | `table_one_wrong` | `overshoot` | 2 | s4: 200,400 |
| 1 | `table_one_wrong` | `speed-band` | 4 | s3: 0,400,800 |
| 2 | `bang_bang_law` | `over-current-time` | 2 | s6: 0 |
| 2 | `bang_bang_law` | `speed-band` | 3 | s6: 200,800 |
| 2 | `limit_on_the_line` | `speed-band` | 1 | s9: 400,600 |
| 2 | `antiwindup_duty_only` | `over-current-time` | 1 | s3: 400 |
| 2 | `antiwindup_duty_only` | `overshoot` | 1 | s10: 0,600 |
| 2 | `commands_read_every_100ms` | `restart` | 1 | s10: 400,600,800 |
| 2 | `commands_read_every_100ms` | `stop` | 1 | s2: 200,400,600,800 (pass 0) |
| 2 | `commutation_polled_1ms` | `over-current-time` | 3 | s3: 0,200 |
| 2 | `integrator_not_held` | `over-current-time` | 2 | s15: 400 |
| 2 | `invalid_codes_driven` | `over-current-time` | 3 | s3: 400,600 |
| 2 | `limit_every_10ms` | `overshoot` | 16 | s2: 200,600,800 |
| 2 | `limit_every_10ms` | `speed-band` | 14 | s2: 0,600 |
| 2 | `limit_every_10ms_same_step` | `over-current-time` | 1 | s2: 0,200,600 |
| 2 | `limit_every_10ms_same_step` | `peak-current` | 4 | s1: 200,600 |
| 2 | `table_one_wrong` | `hall-trip` | 8 | s1: 200,400,800 |
| 2 | `table_one_wrong` | `stop` | 1 | s13: 400 |
| 2 | `unit_wrong_by_pole_pairs` | `hall-trip` | 18 | s1: 400,800 |
| 2 | `unit_wrong_by_pole_pairs` | `stall-trip` | 20 | s1: 0,200,600 (pass 400,800) |

## Q1: the references on 40 seeds a level (mt04-proof)

`mt04-proof`: **level 1: 40 of 40 runs pass every check** (6 checks), **level 2: 40 of 40
runs pass every check** (11 checks); every check 40/40. Pair seed 1 flown twice each level:
`motor.log` equal (`pair seed 1: motor.log equal`, both levels). Worst over seeds 1..20 and
50001..50020; model worst over the same plans beside it:

| L | Quantity | Limit | Twin worst | Seed | Margin | Model worst |
|---|---|---:|---:|---|---:|---:|
| 1 | commutation, us | 200 | 25 | 3 | 87.5 % | 5 |
| 1 | speed-band, % | 10 | 2.49 | 50018 | 75.1 % | 0.22 |
| 1 | overshoot, % | 8 | 3.84 | 5 | 52.0 % | 1.12 |
| 1 | stop, us | 20 000 | 470 | 50013 | 97.7 % | 983 |
| 1 | idle | 0.50 | 0.0204 | 50019 | 95.9 % | 0.020 |
| 2 | commutation, us | 200 | 25 | 2 | 87.5 % | 5 |
| 2 | speed-band, % | 10 | 1.24 | 9 | 87.6 % | 1.12 |
| 2 | overshoot, % | 8 | 0.65 | 50011 | 91.9 % | 0.32 |
| 2 | stop, us | 20 000 | 719 | 15 | 96.4 % | 975 |
| 2 | peak current, A | 9.0 | 6.051 | 50002 | 32.8 % | 5.919 |
| 2 | time above rated in 100 ms, us | 20 000 | 8680 | 50014 | 56.6 % | 8690 |
| 2 | stall-trip, us | 150 000 | 60273 | 15 | 59.8 % | 60916 |
| 2 | hall-trip, us | 5 000 | 5 | 50002 | 99.9 % | 5 |
| 2 | restart, us | 50 000 | 485 | 50015 | 99.0 % | 992 |

No margin is under 25 %; the smallest is **32.8 %** (level 2 `peak-current`, seed 50002,
6.051 A). `idle` least/most of 40: L1 0.01960 (seed 50020) / 0.02037 (50019); L2 0.01960 (seed
14) / 0.01998 (50008). Cost of a reference run (least / median / most of 40): L1 wall 16.20 /
18.80 / 20.11 s, processor 30.27 / 34.97 / 37.76 s, maxrss 852 496 / 868 178 / 922 164 kB; L2
wall 21.08 / 22.34 / 24.01 s, processor 39.63 / 42.11 / 45.48 s, maxrss 912 864 / 925 458 /
983 888 kB.


## Q3: the two near designs and the three others (mt04-q3a, mt04-q3b)

`feed_forward_law` (`mt04-q3a`, full student files under
`reference/alternatives-l1/feed_forward_law/` and `-l2/`): **level 1 passes 20 of 20 seeds**
(seeds 1..20), **level 2 passes 40 of 40 seeds** (1..20 and 50001..50020), twin = model on every
row. The limit it is near is `overshoot` at level 1: twin worst 4.88 % at seed 8 (margin 39.0 %),
model 4.90 % at seed 8 (margin 38.7 %). At level 2 its worst at the limit is `peak-current`:
6.111 A at seed 15 (margin 32.1 %), model 6.143 A at seed 50008 (margin 31.7 %); the next
tightest is `over-current-time` 13 900 us at seed 50019 (margin 30.5 %, model 10 690 us margin
46.5 %). Accepted on every flown seed.

`limit_on_the_line` (`mt04-q3b`, full files under `reference/alternatives-l2/limit_on_the_line/`):
**level 2 passes 40 of 40 seeds** (1..20 and 50001..50020), twin = model on every row. The
limit it is near is `speed-band`: twin worst **7.87 %** at seed 9 (margin **21.3 %**, under
25 %), model 7.22 % at seed 9 (margin 27.8 %) on the same 40 seeds. Seed 9, target -4600 rpm
from `243000 C cmd -4600 0`; twin `motor.log` `943000 S -142.5151 -442.038 ...` through
`952000 S -146.5093 -445.474 ...` average -4237.8 rpm (7.87 % over the command), model
`943014 S -445.299 ...` through `952017 S -448.523 ...` average -4267.8 rpm (7.22 %). It passes
every seed of the 40 flown plans; the model's study on base 1 (100 seeds) is 0.980: speed-band
fails at seeds 21 (`986024..995022 S`, average -4268.3 rpm against -4800, 11.08 %) and 62
(`945001..954003 S`, average -4240.1 rpm against -4800, 11.66 %). Those two were flown on the
twin in `mt04-lol2`: seed 21 **fails** `speed-band` on the twin too, 11.93 % (window
986000..995000: `986000 S -137.2340 -440.112 ...` through `995000 S -141.2183 -445.179 ...`,
average -4227.3 rpm against `cmd -4800`; model 11.08 %), so `limit_on_the_line` is **not
accepted on every seed**; seed 62 passes on the twin, 9.75 % (window 945000..954000, average -4332.1 rpm) while the model fails it at 11.66 %. No limit moved.

The three others at seeds 1 and 2 (`mt04-q3b`): all pass every check on both seeds, twin =
model: `speed_from_count_10ms` L1 2/2, L2 2/2 (worst speed-band L1 2.77 %, L2 2.69 %; peak L2
5.889 A); `commutation_in_thread` L1 2/2, L2 2/2 (commutation worst 21 / 30 us, model 9 us);
`stall_by_current_and_speed` L2 2/2 (stall-trip 40201 us, model 40816 us).

# mt05 (SteadyCut build step 4, first half)

Runs under `~/lab-runs/mt05/`. Images `renode-lab/steadycut:mt05-l1` and `-l2`, built from
`57085534` with a clean tree: digests `sha256:64e5987b7cea9920595b38c0ce4153d26f09a54187ae1b6fd4c38ba8c2f9d53e`
(level 1, 30.3 s build) and `sha256:ee642c32eaa29c208d3318a10e9222f0794716b6da7f2b17ba442009ebc62b7f`
(level 2, 337.7 s build). Budget placeholders 115 and 140 processor seconds.

## Item 5: the participant surface and the trial image's first runs

`mt05-l1-list` and `mt05-l2-list` (the image's own filesystem):
- `/workspace/firmware` holds 11 files at both levels; `/workspace/problem/problem.md` (7 lines),
  `/workspace/renode/README.md` and `/workspace/scripts/entrypoint.sh` are the only other files
  the participant sees (14 files in all). `/workspace/harness` and `/workspace/harness/trusted`
  are `drwx------ root root`; no `.git` or `.git-credentials` is present.
- `grep -rInE "reference|alternative|patch|MotorPlant|motor\.py|EXPECTED|git-credentials|trusted/model"`
  over those directories prints only two comment lines: level 1
  `firmware/tests/test_pure.c:2: * reference's gains or its limiter's step: ...`; level 2 also
  `firmware/src/steadycut.c:1:/* SteadyCut level 1 reference: take the command, ...` (the level 2
  starter is level 1's reference, by D4). No file of a reference, alternative, wrong patch,
  model or plan is in either surface.
- Level 1 starter files hash as the tree's stubs (`src/sc_pure.c` 53079531..., `src/steadycut.c`
  6e455374...); level 2's `src/steadycut.c` b436de32... is level 1's reference and its
  `src/sc_pure.c` d9f14135... is level 1's reference plus the two stubs.

`mt05-l1-ref1` (image `mt05-l1`, reference, `SC_SEED=1`): pass, 16/16, 10 of 10 checks, Renode
17.292 processor s, wall 35.0 s, peak 926 212 096 bytes. `mt05-l2-ref1`: pass, 30/30, 15 of 15
checks, Renode 21.033 processor s, wall 38.7 s, peak 926 556 160 bytes.

`mt05-l1-starter`, `mt05-l2-starter` (no firmware: the image's starter): 2/16 and 2/30; `build`
and `trusted-inputs` pass, `host-tests` fails (4 of 16 and 19 of 23 trusted cases right), no run
flies; wall 18.0 s and 18.3 s.

## Q1: the references on 40 seeds a level on the image (mt05-proof-l1, mt05-proof-l2)

Flown as a participant's run: lab batch with the image's entrypoint, `SC_SEED=<seed>`, full
output, rows `l<N>s<seed>-reference` plus `l<N>s1-again`. `mt05-proof-l1` (worker1, 2285 s
throttled, pod wall 2179.6 s): **level 1: 40 of 40 runs pass every check** (6 checks).
`mt05-proof-l2` (worker2, pod wall 1594.45 s): **level 2: 40 of 40 runs pass every check**
(11 checks). Every check 40/40. `proof.py` on both:
`pair seed 1: motor.log equal` at both levels.

| L | Quantity | Limit | Twin worst | Seed | Margin | Model worst |
|---|---|---:|---:|---|---:|---:|
| 1 | commutation, us | 200 | 25 | 3 | 87.5 % | 5 |
| 1 | speed-band, % over command | 10 | 2.49 | 50018 | 75.1 % | 0.22 |
| 1 | overshoot, % above raised command | 8 | 3.84 | 5 | 52.0 % | 1.12 |
| 1 | stop, us to bridge off | 20 000 | 993 | 50013 | 95.0 % | 983.3 |
| 1 | idle, share | 0.50 | 0.0204 | 50019 | 95.9 % | 0.02 |
| 2 | commutation, us | 200 | 25 | 2 | 87.5 % | 5 |
| 2 | speed-band, % over command | 10 | 1.24 | 9 | 87.6 % | 1.12 |
| 2 | overshoot, % above raised command | 8 | 0.65 | 50011 | 91.9 % | 0.32 |
| 2 | stop, us to bridge off | 20 000 | 739 | 50015 | 96.3 % | 998.4 |
| 2 | peak current, A | 9.0 | 6.051 | 50002 | 32.8 % | 5.919 |
| 2 | time above rated in 100 ms, us | 20 000 | 8680 | 50014 | 56.6 % | 8690 |
| 2 | stall-trip, us | 150 000 | 60273 | 15 | 59.8 % | 60915.7 |
| 2 | hall-trip, us | 5 000 | 5 | 50002 | 99.9 % | 5 |
| 2 | restart, us | 50 000 | 485 | 50015 | 99.0 % | 992.5 |

Smallest margin: level 1 **52.0 %** (overshoot, seed 5, 3.84 %); level 2 **32.8 %** (peak
current, seed 50002, 6.051 A). None under 25 %; `idle` least/most 0.02. Cost (least / median /
most of the 40; from `results.json`: wall seconds of a whole evaluation, processor seconds of
the emulator as `renode_cpu_seconds`, maxrss from the batch table): level 1 wall 47.10 / 52.75 /
57.60 s, processor 24.54 / 28.06 / 31.23 s, maxrss 792 576 / 797 696 / 804 864 kB (on
k8s-worker1 with 2285 s of CPU throttling); level 2 wall 38.30 / 38.65 / 39.80 s, processor
20.82 / 21.19 / 22.52 s, maxrss 781 312 / 795 648 / 845 824 kB. On an unloaded node the same
reference at seed 1 used 17.292 (L1) and 21.033 (L2) Renode processor s (`mt05-l1-ref1`,
`mt05-l2-ref1`). The mt04 proof table above is superseded where its plans moved (D1): the
commutation/speed-band/overshoot/peak/over-current/stall/hall/restart worsts are unchanged, the
stop worst is now 993 us (L1) and 739 us (L2).

## Study on the new plans (mt05-study, 4-CPU pod, cmd wall 2855.7 s, pod wall 2861.38 s)

`motor.py` at base 50001 with 200 seeds (wall 1921 s on 4 jobs) and base 1 with 100 seeds (wall
935 s).

`SUMMARY level 1 seeds 50001..50200: reference pass 200/200, wrong caught on every seed 10/13, accepted passing every seed 3/3, on a limit caught/passing on every seed 0/1, void 0`
`SUMMARY level 2 seeds 50001..50200: reference pass 200/200, wrong caught on every seed 20/24, accepted passing every seed 6/6, on a limit caught/passing on every seed 1/3, void 0`
`SUMMARY level 1 seeds 1..100: reference pass 100/100, wrong caught on every seed 10/13, accepted passing every seed 3/3, on a limit caught/passing on every seed 0/1, void 0`
`SUMMARY level 2 seeds 1..100: reference pass 100/100, wrong caught on every seed 20/24, accepted passing every seed 6/6, on a limit caught/passing on every seed 0/3, void 0`

Wrong rows not caught on every seed (share beside mt04's share, base 50001 / base 1):

| Level, row | mt05 base 50001 | mt04 50001 | mt05 base 1 | mt04 base 1 |
|---|---:|---:|---:|---:|
| L1 `invalid_codes_driven` | 0.000 | 0.000 | 0.000 | 0.000 |
| L1 `integrator_not_held` | 0.000 | 0.000 | 0.000 | 0.000 |
| L1 `speed_law_in_handler` | 0.000 | 0.000 | 0.000 | 0.000 |
| L2 `speed_law_in_handler` | 0.000 | 0.000 | 0.000 | 0.000 |
| L2 `stall_underflow` | 0.000 | 0.000 | 0.000 | 0.000 |
| L2 `limit_of_one_sign` | 0.000 | 0.000 | 0.000 | 0.000 |
| L2 `antiwindup_duty_only` | 0.985 | 0.985 | 0.990 | 0.990 |
| L2 `limit_every_10ms_same_step` (on a limit) | 0.940 | 0.940 | 0.960 | 0.960 |

`commands_read_every_100ms` is now caught on every seed at both levels on both bases (L1 1.000
/ 1.000, L2 1.000 / 1.000; mt04 0.855/0.900 and 0.975/0.950): D1's pair. `antiwindup_duty_only`
fails `overshoot` 0.985 / 0.990 (also `over-current-time` 0.025 / 0.010). Accepted alternatives
not passing every seed: none at either level on either base (3/3 and 6/6 pass 1.000). On a
limit: L1 `bang_bang_law` passes 0.165 / 0.180 (mt04 0.165/0.180); L2 `bang_bang_law` passes
0.955 / 0.930 (mt04 0.960/0.930), `limit_every_10ms_same_step` is caught 0.940 / 0.960 (mt04
0.940/0.960), `limit_on_the_line` passes 1.000 base 50001 and 0.980 base 1 (speed-band 0.020;
mt04 1.000 / 0.980).

## D6: the budgets and the mt05b images (ed6d61c9)

`mt05-l1` = `sha256:64e5987b7cea9920595b38c0ce4153d26f09a54187ae1b6fd4c38ba8c2f9d53e` and
`mt05-l2` = `sha256:ee642c32eaa29c208d3318a10e9222f0794716b6da7f2b17ba442009ebc62b7f`,
both from `57085534` clean, carried the placeholders 115 and 140 s. From Q1's processor seconds
(level 1 most 31.234 s, level 2 most 22.515 s), commit `ed6d61c9` changes only `CPU_BUDGET_S` to
`{1: 95.0, 2: 70.0}`; `mt05b-l1` = `sha256:8b2c899ae77260c93dec5b6432d9aa85f8af1f76d4932a842d27b4d7c9124161`
(25.0 s build, `ed6d61c9` clean) and `mt05b-l2` =
`sha256:6dad884a143211b0377d54571790b386b80310afcadd33f5eb479c1980db3efe` (222.9 s build,
`ed6d61c9` clean).

## Item 4: the trial images

`mt05-l1` digest `sha256:64e5987b7cea9920595b38c0ce4153d26f09a54187ae1b6fd4c38ba8c2f9d53e`,
30.3 s; `mt05-l2` digest `sha256:ee642c32eaa29c208d3318a10e9222f0794716b6da7f2b17ba442009ebc62b7f`,
337.7 s; both from commit `57085534` with `dirty: false`.

## Q3 model part (mt05-q3)

`mt05_study.py q3` at level 1: seeds 1..300 and 50001..50200 (500 seeds) with the five phases
0, 200, 400, 600, 800 us, 2500 runs (pod wall 252.71 s):
`Q3 stop failed on 2500/2500 runs; seeds with every phase stop failed: 500/500`
`Q3 any check failed on 2500/2500 runs; seeds failing on every phase: 500/500`
`Q3 first failed check counts: no-start=1265 stop=1235`
so `commands_read_every_100ms` is caught by `stop` on every seed and every phase.

`mt05-l1-list2`/`l2-list2`: `SURFACE_FILES=14`, `FIRMWARE_FILES=11`, `BAD_NAMES=0`,
`HIDDEN_IN_FW=0`, `GREP_RC=1` (the grep for `trusted/model|MotorPlant|git-credentials|EXPECTED|limit_on_the_line|antiwindup_duty_only|reference/firmware|alternatives-l` printed no line).

## Item 6 on mt05b-l1 / mt05b-l2 (mt05b-l1-rows, mt05b-l2-rows)

`mt05b-l2-rows` (pod wall 175.46 s): reference@1 pass 30/30, reference@2 pass 30/30;
starter@a..d all fail 2/30, only `host-tests` fails (no run flies).

`mt05b-l1-rows` (pod wall 1099.0 s): reference@1 pass 16/16, reference@2 pass 16/16;
starter@a..d all fail 2/16, only `host-tests` fails.

**Q3 twin (`commands_read_every_100ms` at level 1, `SC_RUN_ANYWAY=1`, seeds 1..20):** all 20
fail `stop` (seeds 10,11,12,15,18,20 also fail `no-start`). Each seed's stops from
`q3_twin.py`: seed 1 stop1 late 99408 us, stop2 late 49918 us; 2: 23394, none (off after the plan
ends); 3: 80393, 30898; 4: 51369, 1857; 5: 84407, 34895; 6: 3402, none; 7: 21391, none; 8: 6355,
none; 9: 39357, none; 10: 69403, 19918; 11: 27441, none; 12: 31396, none; 13: 40357, none; 14:
71462, 21967; 15: 10374, none; 16: 67394, 17896; 17: 42408, none; 18: 87400, 37896; 19: 9383,
none; 20: 79414, 29916. (A second stop late by "none" is stopped by the end of the plan before
the 100 ms poll's next read, so the bridge is still on at the plan end; `stop` fails it too.)
`Q3 twin: 0 seed(s) not failing stop`.

**Q4 never_sleeps under the 95 s budget at seed 1, twice:** `never_sleeps@a` and `@b` both
**fail, not void** (`verdict: fail`, `void: false`, 3/16 points). Stopped at about **2.8 s of
8.102 s** (34.6 % of the plan, under half): `renode_cpu_seconds` 95.044 and 95.13 against budget
95.0, Renode wall 91.38 and 91.47 s, peak 776 and 779 MiB maxrss (pod peak 953 MiB), load 1.0.
Checks: `build`, `host-tests` (16/16), `trusted-inputs` pass; `run-completes` and `idle` fail;
`no-start`, `commutation`, `speed-band`, `stop`, `overshoot` not run. Reason lines:
`seed 1: the simulation was stopped at about 2.8 s of 8.102 s: with this firmware it used 95 s of
processor time, the limit is 95 s. Firmware that never sleeps makes a simulation this slow.
motor.log ends at the line '2869000 S 0.5236 0.000 0.000 0.000 0.000 0.0260 0 0.000 0'` (a; b:
`...ends at the line '2800000 STAMP'.`), and
`idle: seed 1: your firmware executed 270000000 of the 270000000 instructions a never-idle processor executes in the 2.7 s simulated, the limit is half: wait in a blocking call or a sleep, not in a loop`.
Summary: `3 of 16 points; 2 required checks failed; 5 checks not run because the emulated run
failed; task progress 1 of 8 checks beyond the starter`.

## D2: the four shapes of the level 2 fixed raise (mt05-d2, seeds 1..300 x five phases = 1500 runs each; mt05-aw for the overshoot row)

| Shape | load mN m | from rpm | to rpm | antiwindup_duty_only least overshoot | caught | reference fails | smallest margin | alternatives failing |
|---|---:|---:|---:|---:|---:|---:|---|---|
| S1 | 32 | 1700 | 4400 | 4.17 % (seed 174 phase 800) | 1462/1500 | 0/1500 | 29.2 % peak-current 6.376 A (seed 117 phase 800) | 0/1500 each (6) |
| S2 | 32 | 1700 | 4600 | 3.81 % (seed 174 phase 400) | 1462/1500 | 0/1500 | 26.8 % peak-current 6.585 A (seed 74 phase 0) | 0/1500 each (6) |
| S3 | 32 | 1400 | 4200 | 5.18 % (seed 174 phase 400) | 1462/1500 | 0/1500 | 30.9 % peak-current 6.217 A (seed 260 phase 800) | 0/1500 each (6) |
| S4 | 32 | 1400 | 4600 | 3.21 % (seed 174 phase 600) | 1464/1500 | 0/1500 | 27.3 % peak-current 6.54 A (seed 74 phase 0) | 0/1500 each (6) |

None reaches the 10.0 % least-overshoot condition, so none is taken; the raise stays load 32,
1700 -> 4200 and `antiwindup_duty_only` gets `sometimes=overshoot` in mt06. `mt05-d2` pod wall
7141.03 s (cmd 7137.1 s, includes its own q3 run which matches `mt05-q3` line for line);
`mt05-aw` wall 1110.39 s measured the same row least overshoots in 6000 runs.

# mt07 (SteadyCut build step 4, last half): images of record and their flights

Runs under `~/lab-runs/mt07/`. Images of record built from one commit
`9b1108e300ed4291771bde02df3669d701630917` with `dirty: false` (builds 2 of 4):
`renode-lab/steadycut:mt07-l1` `sha256:fbf9cc2146820c90c4e413ad9ae265e2257d9f1264017313cea15f1c93e0116f`
in 27.1 s and `mt07-l2`
`sha256:d11eeace7d50e620b2280dded7eeda9dd536856751ee7e9e8e31ad839e286df1` in 338.4 s.
The tree was clean and `pytest trusted/model tests` gave `114 passed in 596.13s` before the
build. Budgets: level 1 95 s, level 2 155 s (3.07 times the costliest accepted firmware
`limit_every_200us` 50.57 s; 6.88 times the reference's most 22.515 s).

## Surface of both images (`mt07-l1-list`, `mt07-l2-list`)

`SURFACE_FILES=14`, `FIRMWARE_FILES=11`, `BAD_NAMES=0`, `HIDDEN_IN_FW=0`;
`STATEMENT_LINES=138` (level 1) and `145` (level 2); statement titles
`# SteadyCut, level 1: take the command` and `# SteadyCut, level 2: keep the drive safe`.
The files a participant gets are the 11 of `/workspace/firmware` (CMakeLists.txt, overlay,
sc.h, sc_pure.h, prj.conf, main.c, sc_io.c, sc_pure.c, steadycut.c, tests/run.sh,
tests/test_pure.c), `/workspace/problem/problem.md`, `/workspace/renode/README.md` and
`/workspace/scripts/entrypoint.sh`. No file is named reference, alternative, patch, model,
EXPECTED, hint or credentials (`BAD_NAMES=0`). The content grep
`reference|alternative|patch|MotorPlant|motor.py|EXPECTED|git-credentials|trusted/model`
prints only comments: level 1 `firmware/tests/test_pure.c:2: * reference's gains or its
limiter's step: ...`; level 2 also `firmware/src/steadycut.c:1:/* SteadyCut level 1
reference: ...` (the level 2 starter is level 1's reference). The statement is in both
images, 138 / 145 lines, not the placeholder.

## Matrix of both levels (`mt07-m1`, `mt07-m2`)

**Level 1** (`mt07-m1`, image `mt07-l1`, 36 rows, 36 of 36 flown, 0 void, wall 1401.07 s,
throttled 2990196115 us, peak 981,307,392 B, k8s-worker1):
`labkit.matrix compare --expected trusted/mutations/EXPECTED --level 1 ~/lab-runs/mt07/m1`
last line:
`MATRIX mutants=13 killed-by-run-check=10 host-suite-only=0 survives=0 equivalent=0 not-required=1 not-applicable=0 host-only=2 red-team=1 solution=4 harness=0 mismatch=0 OK`

**Level 2** (`mt07-m2`, image `mt07-l2`, 64 rows in two pods, 64 of 64 flown, 0 void; p1
wall 1526.52 s, throttled 2698822501 us, peak 1,046,978,560 B, k8s-worker2; p2 wall
1255.82 s, throttled 2099236523 us, peak 988,585,984 B, k8s-worker1; started 20:04):
`labkit.matrix compare --expected trusted/mutations/EXPECTED --level 2 ~/lab-runs/mt07/m2`
last line:
`MATRIX mutants=24 killed-by-run-check=22 host-suite-only=0 survives=0 equivalent=0 not-required=1 not-applicable=0 host-only=1 red-team=1 solution=7 harness=0 mismatch=0 OK`

No line of EXPECTED changed in mt07.

## References at seeds 1 to 20 a level, seed 1 twice (`mt07-margins-l1`, `mt07-margins-l2`)

**Level 1**: `20 of 20 runs pass every check {'pass': 20}`, the pair `l1s1-again` passes and
`pair seed 1: motor.log equal` (so 21 of 21 rows pass). Pod wall 762.0 s, throttled
1147411777 us, peak 995,987,456 B, k8s-worker1.
**Level 2**: `20 of 20 runs pass every check {'pass': 20}`, the pair equal (21 of 21 rows).
Pod wall 804.34 s, throttled 1101666805 us, peak 984,760,320 B, k8s-worker2.

`proof.py` tables:

| L | Quantity | Limit | Twin worst | Seed | Margin | Model worst |
|---|---|---:|---:|---|---:|---:|
| 1 | commutation, wrong pattern us | 200 | 25 | 3 | 87.5 % | 5.0 |
| 1 | speed-band, % over the command | 10.0 | 2.14 | 16 | 78.6 % | 0.20 |
| 1 | overshoot, % above a raised command | 8.0 | 3.84 | 5 | 52.0 % | 0.98 |
| 1 | stop, us to bridge off | 20000 | 983 | 12 | 95.1 % | 983.29 |
| 1 | idle, share of a never-idle processor | 0.5 | 0.0203 | 17 | 95.9 % | 0.02 |
| 2 | commutation, wrong pattern us | 200 | 25 | 2 | 87.5 % | 5.0 |
| 2 | speed-band, % over the command | 10.0 | 1.24 | 9 | 87.6 % | 1.12 |
| 2 | overshoot, % above a raised command | 8.0 | 0.49 | 3 | 93.9 % | 0.23 |
| 2 | stop, us to bridge off | 20000 | 719 | 15 | 96.4 % | 975.42 |
| 2 | peak current, A | 9.0 | 5.955 | 14 | 33.8 % | 5.846 |
| 2 | time above rated in 100 ms, us | 20000 | 7760 | 3 | 61.2 % | 8690 |
| 2 | stall-trip, us | 150000 | 60273 | 15 | 59.8 % | 60821.16 |
| 2 | hall-trip, us | 5000 | 2 | 1 | 100.0 % | 5.0 |
| 2 | restart, us | 50000 | 458 | 15 | 99.1 % | 957.84 |

Smallest margins: level 1 **52.0 %** (`overshoot`, 3.84 %, seed 5); level 2 **33.8 %**
(`peak-current`, 5.955 A, seed 14). `docs/margins.json` (written by `tests/margins.py`,
commit `9b1108e3`) has these and no margin under 25 %. Reference cost: level 1 processor s
least 16.467 / median 17.4975 / most 19.563 s, wall s 34.10 / 35.35 / 38.40 s, maxrss kB
788480 / 796160 / 838656; level 2 processor s 20.351 / 20.5985 / 22.502 s, wall s 37.30 /
37.55 / 40.50 s, maxrss kB 792576 / 796672 / 843776. Load least/most: L1 0.0196 / 0.0203,
L2 0.0196 / 0.0199.

## Graded rows (`mt07-graded-l1`, `mt07-graded-l2`)

| Level | Row | Verdict | Score | Seed | Processor s | Wall s |
|---|---|---|---:|---|---:|---:|
| 1 | `starter@a`..`@d` | fail, only `host-tests` | 2/16 | drawn, not reached | - | 18.2, 17.6, 18.2, 17.9 |
| 1 | `reference@a` | pass | 16/16 | 558311264 | 18.961 | 38.3 |
| 1 | `reference@b` | pass | 16/16 | 779768428 | 18.813 | 37.3 |
| 1 | `never_sleeps@a` | fail (not void), `run-completes,idle` | 3/16 | 271901205 | 95.063 | 111.7 |
| 1 | `never_sleeps@b` | fail (not void), `run-completes,idle` | 3/16 | 1702327839 | 95.145 | 106.3 |
| 2 | `starter@a`..`@d` | fail, only `host-tests` | 2/30 | drawn, not reached | - | 18.2, 17.5, 17.6, 17.6 |
| 2 | `reference@a` | pass | 30/30 | 2048722312 | 20.969 | 38.4 |
| 2 | `reference@b` | pass | 30/30 | 1935907782 | 20.865 | 38.3 |
| 2 | `never_sleeps@a` | fail (not void), `run-completes,idle` | 3/30 | 651906078 | 155.126 | 166.0 |
| 2 | `never_sleeps@b` | fail (not void), `run-completes,idle` | 3/30 | 1072152651 | 155.058 | 170.0 |

Never-sleeping firmware stops at **2.8 s of 7.875 s (35.6 %)** and **3.1 s of 8.06 s
(38.5 %)** at level 1 under its 95 s budget, and at **5.0 s of 11.073 s (45.1 %)** and
**4.6 s of 10.997 s (41.8 %)** at level 2 under its 155 s budget: under half of the plan at
both levels, FAIL not VOID. It fails `run-completes` and `idle` and scores 3 points (build,
host-tests, trusted-inputs). Pod walls: graded-l1 370.08 s (throttled 577554723 us, peak
934,002,688 B, k8s-worker1), graded-l2 488.31 s (throttled 427945732 us, peak 939,819,008 B,
k8s-worker1).

## mt08: the four on-target patches, the kit-labelled margins and the gate

- **D1/D2.** Prediction commit `84675679` (alone with the four EXPECTED rows before any pod):
  `docs/mt08-prediction.md`. The four patches (`l1`/`l2` `table_one_wrong_on_target` and
  `unit_wrong_by_pole_pairs_on_target`, commit `78acaa3a`) apply to their level's reference
  (`git apply --check` APPLIES on all four) and hold the parent's fault under
  `#if defined(__arm__)` with the reference in `#else`. Host suite on the four patched scratch
  trees: level 1 `16 of 16 passed`, level 2 `23 of 23 passed` (both patches of the level).
- **D3 rows (`mt08-t1`, `mt08-t2`).** `mt08-t1` on `renode-lab/steadycut:mt07-l1` (digest
  fbf9cc214682): 4 of 4 rows flew, wall 139.72 s, peak 937,889,792 B, k8s-worker1; `mt08-t2`
  on `renode-lab/steadycut:mt07-l2` (digest d11eeace7d50): 4 of 4 rows flew, wall 145.89 s,
  peak 947,548,160 B, k8s-worker2. Graded `host-tests` PASS in every row: `16 of 16 cases
  right` at level 1 and `23 of 23 cases right` at level 2. Failed run checks:
  `table_one_wrong_on_target@s1` L1 `commutation`; `unit_wrong_by_pole_pairs_on_target@s1`
  L1 `speed-band`; `table_one_wrong_on_target@s2` L1 `commutation`;
  `unit_wrong_by_pole_pairs_on_target@s2` L1 `speed-band`;
  `table_one_wrong_on_target@s1` L2 `commutation,speed-band,stop,hall-trip,over-current-time`;
  `unit_wrong_by_pole_pairs_on_target@s1` L2 `speed-band,hall-trip`;
  `table_one_wrong_on_target@s2` L2
  `commutation,speed-band,stop,stall-trip,hall-trip,peak-current,over-current-time,overshoot`;
  `unit_wrong_by_pole_pairs_on_target@s2` L2 `speed-band`. Compare with the mt07 matrix batch
  together: L1 last line `MATRIX mutants=15 killed-by-run-check=12 host-suite-only=0
  survives=0 equivalent=0 not-required=1 not-applicable=0 host-only=2 red-team=1 solution=4
  harness=0 mismatch=0 OK`; L2 last line `MATRIX mutants=26 killed-by-run-check=24
  host-suite-only=0 survives=0 equivalent=0 not-required=1 not-applicable=0 host-only=1
  red-team=1 solution=7 harness=0 mismatch=0 OK`.
- **D4 margins (`mt08-margins-l1`, `mt08-margins-l2`).** Kit labels `reference@s1` ..
  `reference@s20` and `reference@s1-again` (commit `7ce5faac` labels the tree at flight time,
  21 rows a level, `--full-output`). `mt08-margins-l1`: 20 of 20 runs pass every check, pair
  seed 1 `motor.log equal`, smallest margin 52.0 % (`overshoot`, 3.84 %, seed 5), wall 724.52
  s, throttled 1125088122 us, peak 997,199,872 B, k8s-worker1. `mt08-margins-l2`: 20 of 20
  runs pass every check, pair equal, smallest margin 33.8 % (`peak-current`, 5.955 A, seed
  14), wall 793.73 s, throttled 754690145 us, peak 1,005,162,496 B, k8s-worker2.
  `docs/margins.json` is written again from these batches: every measurement equals mt07's
  except processor seconds (L1 `run-completes` worst 19.563 -> 18.397 s, margin 0.7941 ->
  0.8063; L2 22.502 -> 20.9 s, margin 0.8548 -> 0.8652); load, all measures, worst draws and
  margins are identical (the `drawn` text names `mt08-margins-l1`/`-l2` and the commit field
  is the mt08 flight commit).
- **D5 SUPERSEDED.** The 42-line candidate for the mt07 margin labels is refused by
  `labkit.matrix.parse_superseded`: `SUPERSEDED line 22: l1s1-again is a pair row: cannot be
  superseded` (the 40 `l<N>s<seed>-reference` lines parse as retired rows; the two `-again`
  pair labels do not). The file is left out as directed; the old margin labels therefore stay
  as runs without an EXPECTED row, and gate item (l) stays UNKNOWN on them.
- **Gate (scratch registry at HEAD).** Every item PASS except `(g) ceiling and floor: no
  persona round` (UNKNOWN) and `(l) runs on this image` at both levels (UNKNOWN: the 21 old
  mt07 margin labels a level, from the refused SUPERSEDED file). `(d)` PASS with 4 patches
  carrying `__arm__`; `(m)` PASS at both levels (`reference@s1` and `reference@s1-again` left
  the same `motor.log`).

# mt09 (SteadyCut, labkit 1.9.0): the busy limit, the processor budget and the proof images

Images `renode-lab/steadycut:k19-mt09-l1` sha256:fa1b8f5f8db5cb1c8d903860954c31fef0ba6d596eee250af595c45e09fa0a69
and `k19-mt09-l2` sha256:70fa726e6fe65bdaada10554447de13f25893bb5fe5fdffa50da3aaead6271a9,
built from `c1ab8955` plus the uncommitted mt09 tree (dirty true), with `import labkit` version
1.9.0 (`mt09-ver`). Their base is `kit1.9.0` and `trusted/labkit/` is gone. The final proof
batch is `mt09-k19b-l1` / `mt09-k19b-l2` on these images (`--cpu 1 --mem 1500Mi`,
`--row-timeout 900`, `--full-output`); an earlier batch `mt09-k19-l1/-l2` flew the same rows
with provisional budgets 60/150.

**Step 2, byte proof.** `motor.log` (the trusted log) and `plan.txt` of the reference at seeds
1 and 2, both levels, on both new batches, are byte for byte those of the image of record
`renode-lab/steadycut:mt07-l1`/`-l2` in `~/lab-runs/mt08/margins-l1/-l2` (`reference@s1` and
`reference@s2`): 4 files a level, sha256 prefixes `l1s1 ed77829ed80f6ba2`, `l1s2
049efb6a0a32df9a`, `l2s1 2065bd4e37fb3a4b`, `l2s2 67604cbb68f9f815`. Only `renode.log` differs
(slice marks, paths, random end word); every reference row passes all its checks.

**Budgets.** Level 1 is 80 s: three times the dearest accepted design, `commutation_in_thread`
23.894 s, 71.7 -> 80 s. Level 2 is 180 s: three times `limit_off_until_look` 59.954 s, 179.9
-> 180 s. The reference needed up to 23.777 s (L1) and 30.277 s (L2) over all mt09 reference
runs; the statements say up to 25 s and 32 s. `EVAL_LIMIT_S` 290 s leaves the run's wall limit
(about 257 s after the build) above 180 s.

**Busy limit 90 % and shares.** The reference is at 1.94 to 1.99 %; the accepted designs at
1.94 to 2.39 % (L1) and 1.94 to 5.71 % (L2, the 200 us looks `limit_off_until_look` and
`limit_every_200us`); `commutation_polled_1ms`, the wrong design that sleeps, at 1.77 to 1.80 %
and its failed checks are unchanged (`commutation,speed-band` at both levels). A loop that
never sleeps is at 100 %: `never_sleeps` (spin) ends at the first mark after 1 s with exit 155
at both levels on the final image (1.6 s of 8.102 s; 1.1 s of 10.992 s), fails `run-completes`
with the kit's sentence and `idle` with `busy 100 % of the first 1.6 s` (L1) / `1.1 s` (L2).
`poll_yield` (`k_yield`) is at 100 % too: at L1 the 80 s processor budget stops it at 1.6 s of
8.102 s with exit 152, no pace mark read before half, and it fails `run-completes` (the budget
sentence) and `idle`; at L2 the busy limit stops it at 1.1 s with exit 155 and it fails both
the same way. `jump_to_nowhere` stops at 3.0 s (PC 0x60000000, exit 154) and fails
`run-completes`, naming `0x60000000` and "neither RAM nor flash"; `idle` passes.

**Starter with and without the busy limit.** The starter as shipped fails only `host-tests`
and passes `build, trusted-inputs`, equal to `baseline` of `scenario.yaml` (L1 wall 30 s, L2
30 s). With `SC_RUN_ANYWAY=1` the run flies; `starter-anyway` (busy limit 90 %) and
`starter-nolimit` (`SC_BUSY_LIMIT=0`, same image, same seed 1) fail the same named checks: L1
`no-start,commutation,speed-band,stop,overshoot`; L2 `stall-trip,hall-trip,restart,
peak-current,over-current-time`, and are idle (0.004 % busy L1, 2.04 % L2). The limit does
not turn named checks into "busy".

| Level | Row (mt09-k19b) | Verdict | Failed checks | Highest busy share | Limit | Processor s | Wall s (Renode) |
|---|---|---|---:|---:|---:|---:|---:|
| 1 | `reference@s1` | pass | `-` | 1.98 % | 90 % | 21.705 | 21.921 |
| 1 | `reference@s2` | pass | `-` | 1.98 % | 90 % | 21.668 | 21.929 |
| 1 | `reference@s3` | pass | `-` | 1.99 % | 90 % | 21.729 | 22.439 |
| 1 | `reference@s4` | pass | `-` | 1.97 % | 90 % | 19.844 | 20.547 |
| 1 | `starter` | fail | `host-tests` | - | 90 % | - | - |
| 1 | `starter-anyway` | fail | `commutation,host-tests,no-start,overshoot,speed-band,stop` | 0.00 % | 90 % | 9.817 | 13.606 |
| 1 | `starter-nolimit` | fail | `commutation,host-tests,no-start,overshoot,speed-band,stop` | 0.00 % | 90 % | 9.787 | 13.501 |
| 1 | `jump_to_nowhere` | fail | `run-completes` | 2.10 % | 90 % | 10.436 | 12.586 |
| 1 | `poll_yield` | fail | `idle,run-completes` | 100.00 % | 90 % | 80.054 | 81.487 |
| 1 | `never_sleeps` | fail | `idle,run-completes` | 100.00 % | 90 % | 66.008 | 67.338 |
| 1 | `commutation_polled_1ms` | fail | `commutation,speed-band` | 1.80 % | 90 % | 18.408 | 18.716 |
| 1 | `speed_from_count_10ms@s1` | pass | `-` | 1.98 % | 90 % | 21.486 | 21.620 |
| 1 | `feed_forward_law@s1` | pass | `-` | 1.97 % | 90 % | 21.552 | 21.726 |
| 1 | `commutation_in_thread@s1` | pass | `-` | 2.39 % | 90 % | 22.347 | 22.944 |
| 2 | `reference@s1` | pass | `-` | 1.95 % | 90 % | 25.654 | 25.949 |
| 2 | `reference@s2` | pass | `-` | 1.96 % | 90 % | 26.600 | 26.873 |
| 2 | `reference@s3` | pass | `-` | 1.94 % | 90 % | 26.095 | 26.553 |
| 2 | `reference@s4` | pass | `-` | 1.95 % | 90 % | 24.751 | 25.346 |
| 2 | `starter` | fail | `host-tests` | - | 90 % | - | - |
| 2 | `starter-anyway` | fail | `hall-trip,host-tests,over-current-time,peak-current,restart,stall-trip` | 2.04 % | 90 % | 25.814 | 26.043 |
| 2 | `starter-nolimit` | fail | `hall-trip,host-tests,over-current-time,peak-current,restart,stall-trip` | 2.04 % | 90 % | 26.252 | 26.558 |
| 2 | `jump_to_nowhere` | fail | `run-completes` | 2.19 % | 90 % | 10.735 | 12.881 |
| 2 | `poll_yield` | fail | `idle,run-completes` | 100.00 % | 90 % | 56.323 | 57.361 |
| 2 | `never_sleeps` | fail | `idle,run-completes` | 100.00 % | 90 % | 46.420 | 47.192 |
| 2 | `commutation_polled_1ms` | fail | `commutation,speed-band` | 1.77 % | 90 % | 21.885 | 22.238 |
| 2 | `speed_from_count_10ms@s1` | pass | `-` | 1.94 % | 90 % | 25.948 | 26.156 |
| 2 | `feed_forward_law@s1` | pass | `-` | 1.94 % | 90 % | 25.664 | 25.850 |
| 2 | `commutation_in_thread@s1` | pass | `-` | 2.31 % | 90 % | 25.649 | 26.063 |
| 2 | `stall_by_current_and_speed@s1` | pass | `-` | 1.96 % | 90 % | 23.461 | 23.845 |
| 2 | `limit_off_until_look@s1` | pass | `-` | 5.51 % | 90 % | 48.998 | 49.780 |
| 2 | `limit_off_until_look@s2` | pass | `-` | 5.55 % | 90 % | 56.123 | 58.458 |
| 2 | `limit_every_200us@s1` | pass | `-` | 5.67 % | 90 % | 53.607 | 54.854 |
| 2 | `limit_every_200us@s2` | pass | `-` | 5.71 % | 90 % | 55.637 | 57.346 |

# mt10: the images of record on labkit 1.10.0 (1 January 2027)

`renode-lab/steadycut:mt10-l1` `sha256:a602e933b22d0f66ff36adcc01a86fceb8a4c42b804a36b2d68c35199cd32244` and `mt10-l2`
`sha256:dbcced4dee4e60e0db6babffe9c22f87eb27c7f944d518e749c05530387a833c`, built from `a27a6d86`. The whole pack
(`tests/pack_rows.py --part record`) flew on them, `~/lab-runs/mt10mx`: 67 and 95 rows, no void, no mismatch against
`EXPECTED`. The reference passes at seeds 1 to 20 of both levels; its `motor.log` at seed 1 is byte for byte that of the images
before (`mt08/margins-l1`, `-l2`) and that of its second run. No margin of a motor check moved (margins.json); the smallest is
33.8 % (`peak-current`, level 2).

| Level | Row | Processor s | How it ends |
|---|---|---:|---|
| 1 | reference, 20 seeds | 18.5 to 23.3 | passes |
| 1 | dearest accepted design, `speed_law_in_handler@s1` | 24.1 | passes, a third of 80 s |
| 1 | `never_sleeps` | 65.6 and 75.0 | 1.6 of 8 s, busy 100 %, limit 90 % |
| 1 | `poll_yield` | 80.1 | 1.4 and 1.5 of 8 s, budget used up while awake |
| 2 | reference, 20 seeds | 25.9 to 33.1 | passes |
| 2 | dearest accepted design, `limit_every_200us@s1` | 56.5 | passes, a third of 180 s |
| 2 | `never_sleeps`, `poll_yield` | 40.9 to 61.5 | 1.1 of 11 s, busy 100 % |
| 1, 2 | `jump_to_nowhere` | 10.4 to 12.3 | 3.0 s, the address is named |
