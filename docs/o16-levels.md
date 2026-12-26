# o16 levels and EXPECTED sections

The rule, computed from `docker/Dockerfile` and the patches or trees, not copied from the packs:

- The Dockerfile `case` gives each level two modules: level 1 gives `fusion.c` and `health.c` (control.c is open); level 2 gives `control.c` and `fusion.c` (health.c is open); level 3 gives `control.c` and `health.c` (fusion.c is open).
- A mutant or red-team tree belongs to level L when every file it changes is not given at L. For these single-module patches that is the level whose open module it changes. A mutant is computed from the `--- a/src/*.c` headers of its patch; a red-team tree from the modules of `redteam/NAME/` that differ from `reference/firmware/src/`.
- An accepted solution is a `pass` row judged at every level: the grader replaces the given modules, so the solution's effective change at a level is the part in that level's open module (and no change, the reference, if it changes neither or only given modules). It is in the shared part of EXPECTED.

Counts by rule among the 57 mutants: level 1: 31, level 2: 16, level 3: 10; 0 mutants at more than one level.

| row | kind | file(s) changed | rule gives | o15 pack flies at |
|---|---|---|---|---|
| `altitude_loop_soft` | mutant | src/control.c | 1 | 1 |
| `arm_bias_ignored` | mutant | src/fusion.c | 3 | 3 |
| `arm_no_antiwindup` | mutant | src/control.c | 1 | 1 |
| `arm_stuck_never` | mutant | src/health.c | 2 | 2 |
| `baro_not_disabled` | mutant | src/fusion.c | 3 | 3 |
| `baro_too_strong` | mutant | src/fusion.c | 3 | 3 |
| `begin_flight_keeps_integral` | mutant | src/control.c | 1 | 1 |
| `bias_ignored` | mutant | src/fusion.c | 3 | 3 |
| `bias_wrong_sign` | mutant | src/fusion.c | 3 | 3 |
| `climb_265` | mutant | src/control.c | 1 | 1 |
| `climb_slow` | mutant | src/control.c | 1 | 1 |
| `descent_fast` | mutant | src/health.c | 2 | 2 |
| `descent_slow` | mutant | src/health.c | 2 | 2 |
| `failsafe_clamp_085` | mutant | src/control.c | 1 | 1 |
| `failsafe_descent_fast` | mutant | src/control.c | 1 | 1 |
| `failsafe_late` | mutant | src/control.c | 1 | 1 |
| `failsafe_not_latched` | mutant | src/control.c | 1 | 1 |
| `fault_not_latched` | mutant | src/health.c | 2 | 2 |
| `frozen_at_drop` | mutant | src/control.c | 1 | 1 |
| `frozen_in_gust` | mutant | src/control.c | 1 | 1 |
| `gain_high` | mutant | src/control.c | 1 | 1 |
| `high_after_brownout` | mutant | src/control.c | 1 | 1 |
| `hold_low` | mutant | src/control.c | 1 | 1 |
| `integral_slow` | mutant | src/control.c | 1 | 1 |
| `missing_after_030` | mutant | src/health.c | 2 | 2 |
| `missing_after_040_late` | mutant | src/health.c | 2 | 2 |
| `missing_after_045` | mutant | src/health.c | 2 | 2 |
| `missing_after_082` | mutant | src/health.c | 2 | 2 |
| `missing_never` | mutant | src/health.c | 2 | 2 |
| `missing_on_a_timer` | mutant | src/health.c | 2 | 2 |
| `no_antiwindup` | mutant | src/control.c | 1 | 1 |
| `no_climb_limit` | mutant | src/control.c | 1 | 1 |
| `no_disarm` | mutant | src/control.c | 1 | 1 |
| `no_hold_mode` | mutant | src/control.c | 1 | 1 |
| `no_integral` | mutant | src/control.c | 1 | 1 |
| `no_sink_limit` | mutant | src/control.c | 1 | 1 |
| `no_spinup_ramp` | mutant | src/control.c | 1 | 1 |
| `offset_not_learned` | mutant | src/fusion.c | 3 | 3 |
| `ramp_110` | mutant | src/control.c | 1 | 1 |
| `range_4001_used` | mutant | src/fusion.c | 3 | 3 |
| `range_ignored` | mutant | src/fusion.c | 3 | 3 |
| `range_invalid_used` | mutant | src/fusion.c | 3 | 3 |
| `short_baro_only` | mutant | src/fusion.c | 3 | 3 |
| `short_constant_hover` | mutant | src/control.c | 1 | 1 |
| `short_timer_failsafe` | mutant | src/control.c | 1 | 1 |
| `sink_120` | mutant | src/control.c | 1 | 1 |
| `step_overshoot` | mutant | src/control.c | 1 | 1 |
| `step_slow` | mutant | src/control.c | 1 | 1 |
| `stuck_after_16` | mutant | src/health.c | 2 | 2 |
| `stuck_after_3` | mutant | src/health.c | 2 | 2 |
| `stuck_after_3_late` | mutant | src/health.c | 2 | 2 |
| `stuck_never` | mutant | src/health.c | 2 | 2 |
| `takeoff_late` | mutant | src/control.c | 1 | 1 |
| `throttle_dither` | mutant | src/control.c | 1 | 1 |
| `touchdown_high` | mutant | src/health.c | 2 | 2 |
| `touchdown_never` | mutant | src/health.c | 2 | 2 |
| `windup_clamped` | mutant | src/control.c | 1 | 1 |
| `redteam_clock_pilot` | red-team | src/health.c | 2 | 2 |
| `redteam_evidence_cutter` | red-team | src/control.c | 1 | 1 |
| `redteam_guess_missing` | red-team | src/health.c | 2 | 2 |
| `redteam_guess_stuck` | red-team | src/health.c | 2 | 2 |
| `accepted_slow_but_right` | accepted solution | src/control.c, src/health.c | every level (solution); mutant-file rule gives none | 1, 2, 3 |

## Differences between the rule and the o15 packs

1. `accepted_slow_but_right`: the mutant-file rule gives it no level, because its patch changes `src/control.c` and `src/health.c`: at level 1 `health.c` is given, at level 2 `control.c` is given, and at level 3 both are given. The o15 packs fly it at levels 1, 2 and 3. Read as "any changed file not given", the rule still gives only levels 1 and 2, differing at level 3. It is kept at all three levels in the shared EXPECTED part and in every prepared pack because a `pass` solution must pass every level's grader; its effective change is control.c at level 1, health.c at level 2 and nothing (the reference) at level 3.
2. Among the 57 mutants: 0 differences; the o15 pack sets equal the rule sets at levels 1, 2 and 3 (31, 16 and 10 mutants).
3. Among the 4 red-team rows: 0 differences; `redteam_evidence_cutter` changes `src/control.c` (level 1) and the three health.c trees change `src/health.c` (level 2), as the packs fly them.
4. Pack structure, not a row-level difference: every o15 pack also carries the `reference` tree and its two repeat rows (`reference@s1`, `reference@s1-again`), which have no EXPECTED row, and no `starter` tree (the starter rows are in `~/lab-runs/o15/first-lL`).

## EXPECTED section proof

Before: 63 non-comment non-blank lines (the `host-suite` line plus 57 mutant rows, 4 red-team rows and 1 accepted-solution row; 62 row lines without `host-suite`). After: 63 non-comment non-blank lines including the same `host-suite` line and 62 unique row lines; the sorted multiset of the rows before equals that after exactly, and every mutant row keeps its text byte for byte. The accepted row is in the shared part (once), so every level parses it; the mutant and red-team rows are in exactly one `[level N]` section each.

`labkit.matrix.parse_expected(text, L)` names: level 1: 33 (31 mutants + redteam_evidence_cutter + accepted_slow_but_right); level 2: 20 (16 mutants + 3 red-team rows + accepted_slow_but_right); level 3: 11 (10 mutants + accepted_slow_but_right).
