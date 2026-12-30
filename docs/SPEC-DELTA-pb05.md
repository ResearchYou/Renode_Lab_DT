# pb05: what the references and their flights say about the spec

Runs: `pb05-first` (references and starters, seed 1), `pb05-seeds` (both references, seeds 1..40),
`pb05-grade` (four graded runs).

## 1. Typed lines (section 1)

| | `ps_pure.c` | `supervisor.c` | sum |
|---|---:|---:|---:|
| level 1: estimate, counted | 40, 50 | 118, 89 | 158, 139 |
| level 2: estimate, counted | 23, 15 | 60, 33 | 83, 48 |

The count is MedPanel's (comment lines included). Level 1 is under 250, so no helper moves to the
starter. Without comments: level 1 41 and 77, level 2 13 and 29.

## 2. Margins (section "Margins"): flown, 80 runs

Microseconds; distance in percent of the limit. Model: `parti.fly` of the reference, same plans.

| quantity | limit | flown least | flown most | distance | model least..most |
|---|---|---:|---:|---|---|
| heartbeat gap | most 15000 | 10207 | 10207 | 32.0 % | 10000..10000 |
| honest start after offer | most 25000 | 67 | 82 | 99.7 % | 250..250 |
| answer after the plugin's own time | most 25000 | 36 | 529 | 97.9 % | 370..370 |
| fault report after the fault | most 25000 | 43 | 59 | 99.8 % | 100..100 |
| valve after the answer | most 15000 | 98 | 9962 | 33.6 % | 380..9480 |
| restart after a fault | most 105000 | 10502 | 10531 | 90.0 % | 10750..10750 |
| back-off after a fault | 38000..205000 | 80326 | 80552 | 111.4 %, 60.7 % | 80750..81030 |
| deadline after the start | 48000..105000 | 70020 | 70449 | 45.9 %, 32.9 % | 70870..70870 |

Every row is at least 25 % from its limit. The margins are no longer provisional for the reference;
the rows at the ends of the promised ranges were not flown.

## 3. Warnings with `-Wextra` (section 8 of the brief's "clean")

The graded build (Zephyr's own flags) has 0 warnings for all four trees. With `-Wall -Wextra`
added, every build has 190 warnings from Zephyr's and the harness's files (unused parameters,
printk casts); the references and the level 2 starter have none in the participant's two files.
The level 1 stubs have 12 unused-parameter warnings there, which comments cannot remove.

## 4. The level 1 reference judges no result

Level 1 has no range rule (R11 is level 2) and no plan of level 1 returns a bad value, so its
reference hands the control loop whatever the plugin signalled. The statement of level 1 must not
promise a range check.

## 5. The host suite ends a starter's graded run

Both starters stop at `host-tests` in `grade.py`: the run checks are "not run", not failed. The
level 2 starter's `ps_pure.c` is level 1's, which cannot quarantine, so a level 2 participant sees
no flight until `ps_after_fault` and `ps_release` are written.
