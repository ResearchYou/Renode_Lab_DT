# mt07 prediction (SteadyCut build step 4, last half), written before any change

Worktree `~/lab-wt/steadycut-scn`, branch `steadycut/scenario`, head `14a04d11` (= origin,
clean). Decisions D1 to D8 of the task brief are taken as decided. Every number below is a
prediction, not a measurement; nothing has been built, flown or edited yet.

## Where never-sleeping firmware stops under level 2's 155 s budget

On `renode-lab/steadycut:mt06-l2` (`mt06-b2`, 140 s budget) the two drawn never-sleeping rows
stopped at 4.2 virtual s of 11.173 s (37.6 %) and 4.2 s of 10.975 s (38.3 %), both at about
140.1 processor s (`docs/SPEC-DELTA-mt06a.md`, section 5). That is 0.0300 virtual s per
processor second. At a 155 s budget the same firmware is predicted to stop near **4.6 to 4.7
virtual s**, of a plan of about 11.0 to 11.2 s: **41 to 43 %** of the plan, under half. Both
rows are predicted **FAIL, not VOID**: `run-completes` and `idle` fail, the other run checks
are not run. Renode grows about 6.5 MB a processor second (SPEC section 9, decision 12), so
the peak is predicted near 1.0 GiB, well inside the 3 GiB pod. If the stop reaches half the
plan or more, the brief's stop condition applies and no limit is moved by hand.

## The compare lines on the images of record

The images of record `renode-lab/steadycut:mt07-l1` / `-l2` are predicted to build from one
clean commit after D1 to D6 and to fly the whole matrix of both levels without a mismatch,
because the four mismatches of `mt06-m2` and the one of `mt06-m1` were closed in `740a51cd`
and `14a04d11` (the reflight `mt06-c1` confirmed `limit_ignored` and `limit_off_until_look`).
Predicted last line of `labkit.matrix compare --expected trusted/mutations/EXPECTED --level 1`:

`MATRIX mutants=13 killed-by-run-check=10 host-suite-only=0 survives=0 equivalent=0 not-required=1 not-applicable=0 host-only=2 red-team=1 solution=4 harness=0 mismatch=0 OK`

Predicted last line for level 2:

`MATRIX mutants=25 killed-by-run-check=20 host-suite-only=0 survives=0 equivalent=0 not-required=1 not-applicable=0 host-only=1 red-team=1 solution=7 harness=0 mismatch=0 OK`

The riskiest row is `antiwindup_duty_only`: EXPECTED says `always=- sometimes=overshoot` and
the model fails `overshoot` at both seeds and all five phases, so the level 2 control would
be killed (and `mismatch=0` still holds); it only changes the split between
`killed-by-run-check=20` and `mismatch`: if the twin lets its overshoot inside 8 % at one
seed, the predicted line is right, otherwise that is a mismatch to explain from `motor.log`.

## The smallest margin of the references, per level

From the reference flights on the mt05b images (`docs/MEASUREMENTS.md`, Q1: 40 seeds a level;
the 20 seeds 1..20 of item 5 are inside that set) the reference worsts over 20 seeds a level
are predicted to be the same or nearly:

| Level | Smallest check | Limit | Predicted worst | Predicted margin |
|---|---|---:|---:|---:|
| 1 | `overshoot` | 8 % | about 3.8 % (mt05 seed 5) | about 52 % |
| 2 | `peak-current` | 9.0 A | about 6.05 A (mt05 seed 50002; 1..20 worst near 6.0 A) | about 33 % |

No margin is predicted under 25 %; `docs/margins.json` is expected to hold these and no row
under 25 %.

## Typed lines (D6)

`personas/pace.py` `typed_lines_by_file` (new or rewritten non-blank lines, moved code free;
`task_lines` leaves `tests/` out), measured in the tree at `14a04d11`:

- level 1 (`firmware/` to `reference/firmware-l1/`): `src/sc_pure.c` 43 + `src/steadycut.c` 98
  = **141** typed lines; limit 250.
- level 2 (`levels/2/firmware/` to `reference/firmware-l2/`): `src/sc_pure.c` 14 +
  `src/steadycut.c` 51 = **65** typed lines; limit 250.

The earlier mt04 count of 139 is superseded by the tree's count today.

## Statement lengths (D3)

The two statements are predicted to be inside the 90 to 160 line window: level 1 about 125 to
140 lines, level 2 about 140 to 160 lines (the level 2 statement repeats the level 1
interface and adds the Hall-code clock note of decision 31 and the level 2 requirements).