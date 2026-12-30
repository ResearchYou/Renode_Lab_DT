# What build step 2's grader measured against the SPEC

No sentence of the SPEC, `link.py` or `judge.py` was changed and no limit was tuned. Runs are
under `~/lab-runs/lk05/`; the report is `~/lab-reports/20261226/lk05.md`.

## Check table and trusted-inputs

`trusted/tools/checks.py` has the 17 checks of SPEC section 5 (9 at level 1, 8 more at level 2),
with their groups, weights and titles; `table(1)` sums to 21 points and `table(2)` to 43. The
`trusted-inputs` check of SANDBOX.md is recorded separately by `Manifest.check` (weight 1,
group security), so level 1's score is 22/22 with it and level 2's 44/44.

## evidence_files

The brief for this step asked `results.json` to hold `evidence_files: ["reader.log"]`. That was the
brief's mistake: the contract puts the key in `scenario.yaml` (`SCENARIO_CONTRACT.md`, line 21), which
step 4 writes. The worker's `Results` subclass that added it to `results.json` was removed in review;
`grade.py` writes labkit's document unchanged. The pods below flew with the subclass; nothing else differs.

## Result table

P1 (smoke, L1, seed 1) and P2 (smoke, L2, seed 1) pass every judged check and their `reader.log`
and `plan.txt` are byte-equal to lk02's `l1s1-plain`/`l2s1-plain`. P3 (stubs) fails only
`host-tests`, P4 (smoke with `WRONG_ACK_NO_MOD`) fails only `host-tests` and with
`ML_RUN_ANYWAY=1` flies and passes every simulation check, P5 (`stop_and_wait`, L2) fails only
`window-used` (`t=623989 1 of 2 frames in flight`), and P6 (wall limit 3 s) is void with no
failed check. Runs `lk05-podA`/`lk05-podB` failed before the build because the uploaded
`/work/p/trusted` was readable by uid 61234; the pod scripts now chmod it `go-rwx`, and
`lk05-podC`/`lk05-podD` ran every predicted row.