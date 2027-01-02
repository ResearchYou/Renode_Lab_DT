# GhostTag mutant matrix

`EXPECTED` lists every row with the checks that must fail; its head explains the format
and what is known about image gt20. Each level has its section; `LEVEL=1` or `2` before the
commands below selects it (3 is the default). `../mutations_l1/` has the patches that differ
on `reference/level1`, `../equivalent/mutations/` the mutant that no graded run can tell from
the reference, with the argument. A row is a full tree in `tests/attacks/` or
`redteam/`, or a patch here on `reference/firmware/ghost_protocol.c`. `arch_*` patches
change only the ARM build (`#if defined(__arm__)`), so the host suite passes and a run
check has to find the defect.

```sh
sh tests/mutations/run_mutations.sh pack PACK      # base tree, overlays and ROWS.tsv
lab batch --image renode-lab/ghosttag:gt24 --rows PACK/ROWS.tsv --pack PACK \
    --id gt24-mx --out RUNS --cpu 1 --mem 1500Mi --row-timeout 1700 --parallel 3
sh tests/mutations/run_mutations.sh compare RUNS   # also reads single runs (`prepare`)
```

Every row runs at two sectors: `NAME` at the sector of EXPECTED (0 if it names none) and
`NAME@s1` (`@s3` for the row that needs an odd one). `refembed`, which must not build, runs once.

`compare` reads `results.json` and `log.txt` of each row. The build prints the SHA-256 of
the `ghost_protocol.c` it judged; a row whose log names another one, or says "using image
seed", is INVALID and makes `compare` fail. So does a missing or void run.

`tests/test_swarm_twin.py` computes the run rows without an image, in the host twin
(`tests/host_twin.py`). That is a prediction, not a run.

Rows that attack the grader (`tests/attacks`, `redteam/`) carry `class=red-team` in EXPECTED:
they must be stopped like the others, and `compare` counts them apart from the mutants (16 rows at
levels 2 and 3, none at level 1).

`loop_late` and `never_sleeps` never sleep again; `arch_polls_timer` polls from its second
payload. The processor budget (120 s) or the busy limit (60 %) ends each, as `run-completes`.
`reset_loop_late` resets for ever from about second 6: at level 1 it uses the budget up, at levels
2 and 3 the run reaches its end and the checks see the silent tags. A `never_sleeps_yield` row
cannot exist: the object inspection refuses `k_yield`. `does_nothing` is the control. Every row fits in `--mem 2Gi`.
