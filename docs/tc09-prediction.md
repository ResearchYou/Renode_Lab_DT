# tc09: prediction, written before the first image build (17:10 of 27 Dec)

Rows: the checks that FAIL (every other check of the level passes; "not run" is said). Run-check sets from
`cage.simulate` + `cage.evaluate` on seeds 1 and 2, host-suite results from `suite.py` on the patched trees.
Both seeds are predicted alike unless said. `anyway` = `TC_RUN_ANYWAY=1`; "graded" = two drawn seeds.
Abbreviations: A analysis, RO release-once, RL release-latency, D deadline, P priority, CD critical-deadline,
BC budget-cut, OR overrun-report, MC mode-change, MR mode-return, MI miss-report, SC stuck-cut,
RC run-completes, H host-tests. No check is predicted void in any row.

| L | firmware | anyway, seed 1 | anyway, seed 2 | graded |
|---|---|---|---|---|
| 1 | reference | pass | pass | pass |
| 1 | untouched starter | H A RO RL D P | same | H; every run check and RC not run |
| 1 | never_yields_l1 | RO RL D P RC | same | fail; RC |
| 1 | priority_by_period | D P | same | D P |
| 1 | relative_sleep | RO RL D P | same | the same |
| 1 | rta_floor | H A | same | H; run checks not run |
| 2 | reference | pass | pass | pass |
| 2 | untouched starter | H D CD BC OR MC MI | same | H; run checks and RC not run |
| 2 | never_yields_l2 | RO RL D P CD BC OR MC MR MI RC | same | RC |
| 2 | no_budget | D CD BC OR MC MI | D CD BC OR MI | the union of its two drawn seeds |
| 2 | no_miss | MI | MI | MI |
| 2 | never_trip | MC | MC | MC |
| 3 | reference | pass | pass | pass |
| 3 | untouched starter | RO RL D P CD BC OR MC MR MI SC | same | the same (its host suite is green); RC passes |
| 3 | never_yields_l3 | RO RL D P CD BC OR MC MR MI SC RC | same | RC |
| 3 | two_ticks_early | RO RL D P CD BC OR MC MR MI SC | same | the same |
| 3 | handler | RO RL D P CD BC OR MC MR MI SC, console line quoted | same | the same |
| 3 | created_late | RO RL D P OR MC MR MI SC | same | the same |
| 3 | alternatives b0, c1, c2 | pass | pass | - |

Declared baseline (decision D5: build, run-completes, trusted-inputs). I predict it is NOT what a graded starter
passes: at levels 1 and 2 the red host suite ends the run, so `run-completes` is not run (it passes build and
trusted-inputs only); at level 3 the starter's host suite is green and it also passes host-tests, analysis and
run-completes.

Processor budgets (1.3 x the reference's worst, rounded up to 10 s): **L1 20, L2 20, L3 40 s**. To be measured
with `labkit.resc.run_renode` before the build (tc08's `time.txt` counts Renode's console spinning on
`/dev/null` as a second processor: 21 / 21 / 44 s for 11.5 / 11.5 / 23 s wall).

Never-yielding firmware, graded: L1 and L2 reach the processor budget (`run-completes` fails, the second seed is
not flown), L3 too or it floods; evaluation wall 45 / 45 / 75 s. Reference, graded, evaluation wall:
L1 50, L2 50, L3 75 s.

Typed lines from each level's starter to its reference (`pace.py`), limit 250: L1 sched.c 36 + sched_pure.c 26
= 62; L2 64 + 16 = 80; L3 73 + 0 = 73. Alternatives from level 3's starter: b0 74, c1 112, c2 93. (These are
already counted, not predicted.)

Image sizes (`du`): 9200 MiB each, +- 250.
