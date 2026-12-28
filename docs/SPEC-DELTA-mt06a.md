# SteadyCut build step 4b, first half: what changed and what the reviewer should change in SPEC.md (mt06a)

One file for the reviewer: D1 to D5 of the task brief as built and measured in mt06a, the
measurements that differ from SPEC section 6, the images of the half, and what is left for
mt06b. Nothing in the hub, the SPEC, a limit's number, a weight, the motor's constants,
`MotorPlant.cs`, `evaluate`, a reference's solution or `.git-credentials` was changed. No
statement and no hints were written.

## Done in this half

- **D1.** The ten wrong patches of mt05 moved with `git mv` from `trusted/smoke/wrong/l<N>/` to
  `trusted/mutations/l<N>/` in one commit (`c6a8379a`), with `trusted/tools/stage.sh` and
  `docs/TRUSTED.md` corrected for the new path; `trusted/smoke/wrong/` is gone.
- **D2.** All remaining `motor.WRONG` rows and `motor.NOTHING.never_sleeps` exist as patches on
  the level's reference in `trusted/mutations/l<N>/`: 14 patches at level 1 (13 wrong +
  never_sleeps), 26 at level 2 (25 wrong + never_sleeps). `trusted/mutations/README.md` has one
  line per row: the model option, the C change and whether the host suite sees it (61 lines).
  Every row of `motor.WRONG` has a C form; none was left without a patch. The missing
  host-model alternatives were added as `reference/alternatives-l<N>/<name>`:
  `bang_bang_law` at both levels (on a limit, no EXPECTED row) and the accepted
  `limit_off_until_look` and `limit_every_200us` at level 2.
- **D3.** `docs/mt06-model-rows.tsv` holds the host model's verdict for every wrong row and
  never_sleeps at both levels, seeds 1 and 2, tick phases 0, 200, 400, 600 and 800 us (400
  runs); `docs/mt06-host-rows.tsv` holds the graded host suite on every patched tree, every
  alternative and the references (53 rows). `trusted/mutations/EXPECTED` is written from those
  two files and committed in `331e4c22` (2026-12-28 17:50:53 +0200), before any row flew on an
  image. Rows of `motor.ON_A_LIMIT` (`limit_every_10ms_same_step`, `bang_bang_law`,
  `limit_on_the_line`) get no row, said in the header; `limit_on_the_line` stays as the tree
  under `trusted/smoke/on-a-limit/l2/limit_on_the_line/`.
- **D4.** Commit `4b54e85f` changes level 2's `CPU_BUDGET_S` from 70.0 to 140.0 s in
  `trusted/tools/grade.py` (level 1's 95 s unchanged); the pytest line is 91 passed.
- **Images.** `renode-lab/steadycut:mt06-l1` `sha256:9dbbe5cceb8cb1a921c91ac020bd0a50e6f8c04387b0e8d6e7046e6eea5e4e47`
  (20.9 s) and `mt06-l2` `sha256:7dd3c29876f7b04a0e373438dffde233419653210c4b52015a7ed41ff4def50f`
  (116.1 s), both from commit `6d57c3d862141b9005cc77bb70c992bce4d456d2` with a clean tree.
- **D5.** `tests/pack_rows.py` builds a pack through `python -m labkit.matrix prepare`
  (`PYTHONPATH=trusted/labkit`): patches are staged with `src/` in their headers, the
  reference is a whole firmware tree carrying the reference's two student files, accepted
  alternatives are `--tree` full trees, settings are `s1:SC_SEED=1 SC_RUN_ANYWAY=1` and
  `s2:SC_SEED=2 SC_RUN_ANYWAY=1`; never_sleeps rows are relabelled `never_sleeps@a/@b`
  without a seed (drawn, as a participant is), and `--part b2` builds item 5's four level 2
  rows. Flights and the compare are under `~/lab-runs/mt06/` and are quoted in
  `~/lab-reports/20261226/mt06a.md`.

## What the reviewer should change in SPEC.md

1. **Paths.** Section 4/8 and the build steps: wrong patches live in `trusted/mutations/l<N>/`,
   not `trusted/smoke/wrong/`; EXPECTED is `trusted/mutations/EXPECTED`; on-a-limit designs are
   not rows of EXPECTED (section 6 says they get no row; make that the same sentence as
   `motor.ON_A_LIMIT`). `limit_on_the_line` is `trusted/smoke/on-a-limit/l2/limit_on_the_line/`.
2. **The "Host cases failed" column of section 6** was computed from `PURE_WRONG` and
   `motor.HOST_CASES[level]`, where level 2 has only the 7 limiter/stall cases; the graded host
   suite at level 2 runs all 23 cases (`trusted/native/suite.py`, L1's 16 plus 7). The measured
   verdict on the C patches (`docs/mt06-host-rows.tsv`) differs: level 1
   `reverse_equals_forward` 16/16 and `no_duty_clamp` 16/16 (table said 1 and 2), because the
   reference patch is in `steadycut.c`; level 2 `table_one_wrong` 21/23,
   `invalid_codes_driven` 21/23, `unit_wrong_by_pole_pairs` 20/23 and `integrator_not_held`
   22/23 (table said 0). `host-tests` therefore joins `always` at level 2 for those four rows
   too. Regenerate the column from `trusted/native/suite.py` rather than `PURE_WRONG`.
3. **Rows no run or host case sees.** `speed_law_in_handler` is `class=not-required`
   (`always=- sometimes=-`); the host-only rows are `invalid_codes_driven` (L1),
   `integrator_not_held` (L1), `stall_underflow` (L2) and `limit_of_one_sign` (L2), with the
   reasons in their `note=`. `antiwindup_duty_only` is written `sometimes=overshoot` per
   decision 22; at seeds 1 and 2 with the five phases the model fails overshoot in all ten
   runs (`docs/mt06-model-rows.tsv`), so its measured `always` would be `overshoot`; the
   `sometimes` line is kept as decided.
4. **`never_sleeps`.** EXPECTED has `always=idle,run-completes class=red-team` at both levels,
   flown as `never_sleeps@a/@b`; section 6's "the idle row, and `run-completes` fails" matches.
   It is a FAIL, not a VOID run.
5. **Budget (section 8 and decision 21).** Level 2's budget is 140 s (`4b54e85f`). On
   `mt06-l2`, `mt06-b2` (wall 387.69 s, `cpu_throttled_usec` 239829176): `never_sleeps@a`
   stopped at 4.2 s of 11.173 s (37.6 %, 140.102 processor s), `never_sleeps@b` at 4.2 s of
   10.975 s (38.3 %, 140.106 s), both FAIL not VOID (`run-completes`, `idle`); both are under
   half of the plan, so the 140 s budget stands. `reference@1/@2` passed 30/30 in 20.13 and
   22.098 processor s (37.0 and 39.9 s wall). SPEC's sentence "three times or more the
   reference's most on the image" should name 95 s (L1) and 140 s (L2) and the decision 21
   condition measured.
6. **Alternatives.** Level 2 now has eight C alternatives beside `limit_on_the_line`'s tree:
   six accepted (the four of section 6 minus `bang_bang_law` and `limit_on_the_line`, plus
   `limit_off_until_look` and `limit_every_200us`) and `bang_bang_law`; level 1 has the three
   accepted plus `bang_bang_law`. Section 6's alternative tables should name which are accepted
   rows of EXPECTED (pass) and which are on a limit (no row).

## Left for the second half (mt06b)

- Level 2's matrix on `renode-lab/steadycut:mt06-l2` and `labkit.matrix compare` of it.
- Any line of EXPECTED corrected after a flight, each only with
  `note=corrected after the flight: <the measured reason>` (none yet in this half unless the
  level 1 compare names one; see the report).
- The compare of both levels and the gate's reading of them; the statement and the hints are
  still for mt07.
## Flights in this half (`~/lab-runs/mt06/`)

- **`mt06-m1`** (level 1 matrix on `renode-lab/steadycut:mt06-l1`, commit `6d57c3d8`,
  container started 2026-12-28 17:52:31, wall 1405.89 s, `cpu_throttled_usec` 880790041,
  node k8s-worker2): **36 of 36 planned rows flown**. `labkit.matrix compare --expected
  trusted/mutations/EXPECTED --level 1 ~/lab-runs/mt06/m1` last line:
  `MATRIX mutants=13 killed-by-run-check=9 host-suite-only=0 survives=0 equivalent=0 not-required=1 not-applicable=0 host-only=2 red-team=1 solution=4 harness=0 mismatch=1 NOT OK`
  The one mismatch (a finding, not edited in this half): `commutation_polled_1ms` failed
  `commutation` and `speed-band` at s1 (speed-band 12.49 %) and only `commutation` at s2 on
  the twin, while the model fails `commutation` and `speed-band` in all ten runs (seeds 1, 2,
  five phases, `docs/mt06-model-rows.tsv`); EXPECTED had `always=commutation,speed-band`
  (`speed-band` passed at s2). The candidate for mt06b is
  `commutation_polled_1ms: always=commutation sometimes=speed-band note=corrected after the
  flight: on the twin seed 2 speed-band passed (12.49 % seed 1, both checks in the model)`.
- **`mt06-b2`** (item 5, level 2 on `mt06-l2`, container 17:55:07, wall 387.69 s,
  `cpu_throttled_usec` 239829176, node k8s-worker1): `reference@1` pass 30/30 (seed 1, 20.13
  processor s, 37.0 s wall, peak 778 MiB), `reference@2` pass 30/30 (seed 2, 22.098 s, 39.9 s
  wall), `never_sleeps@a` FAIL (seed 1396913084, stopped 4.2 s of 11.173 s = 37.6 %, 140.102
  processor s, 152.0 s wall, peak 814 MiB, failed `run-completes,idle`), `never_sleeps@b`
  FAIL (seed 9165572, stopped 4.2 s of 10.975 s = 38.3 %, 140.106 processor s, 152.9 s wall,
  peak 821 MiB). Both never-sleeping rows are under half of the plan and are FAIL, not VOID.
- The level 2 matrix was not flown in this half (left for mt06b).
