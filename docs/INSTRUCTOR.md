# CargoLog: instructor notes

CargoLog grades a flash translation layer on one STM32F4 under Renode. The participant writes
only `src/cl_pure.c`, `src/cl_flash.c`, `src/cl_flash.h`, `src/cl_ftl.c`; the grader builds the
given harness plus those four, runs the host suite of the pure functions, then flies a plan
against the trusted CN128 chip and CargoBench bench. The checks and their weights are in SPEC
section 5 and `trusted/tools/checks.py`: 24 points at level 1 (9 run checks plus build,
host-tests, trusted-inputs) and 33 at level 2 (13 run checks plus those three). Level 1 asks for
out-of-place writes, a map rebuilt at mount, one-bit correction, factory-bad sectors and cuts;
level 2 adds collection, sectors that fail in use, cuts in an erase, two-bit flips, the 400 ms
answer limit and at most 250 erases.

The rows of SPEC section 6 live in `trusted/mutations/l1` and `l2` (one patch each on the
references), with what each must do in `trusted/mutations/EXPECTED`, written before the flights
by `trusted/tools/expected_rows.py` from the model's twin. `tests/pack.py` writes the pack of a
level: the reference, the starter, the untouched stubs (`silent`), the patches at seeds 1 and 2
and reference rows at other seeds. `tests/test_mutants.py` checks the patches, the names, the
pack and the host suite of every row.

## Rows and what they did

These are the seed 1 rows of runs `cl09-l1` and `cl09-l2` (image `renode-lab/cargolog:k19-cl09-l1`
digest `sha256:be244039...72d66c`, `-l2` digest `sha256:c67606a4...d8bd61a`), one pod a level,
`--cpu 1 --mem 1400Mi`, row timeout 900 s. `labkit.matrix compare --level N --expected
trusted/mutations/EXPECTED RUNS` reports no mismatch and no survivor at either level. Seconds are
the row's wall seconds. Special rows: `jump_to_nowhere`, `poll_status`, `spin_wait`, `poll_yield`
are outside the model; the three polling rows pass, `jump_to_nowhere` fails `run-completes` at
once as labkit 1.9.0 stops the CPU abort. The reference passes at both levels (49 s and 78 s).
The level 1 starter passes only `build` and `trusted-inputs` (30 s); the level 2 starter fails
`answers` and `double` (50 s).

### Level 1 (run `cl09-l1`)

| Row | Failed checks | Seconds |
|---|---|---:|
| `always_damaged@s1` | durable,torn,correct | 55 |
| `always_full@s1` | answers,durable | 46 |
| `answers_before_program_ends@s1` | stored,durable,image | 58 |
| `data_kept_in_processor_flash@s1` | stored,durable,image | 46 |
| `detect_only@s1` | correct | 58 |
| `everything_in_ram@s1` | stored,durable,image | 47 |
| `first_free_sector@s1` | none | 62 |
| `header_read_uncorrected@s1` | host-tests,durable,correct | 61 |
| `highest_sector_first@s1` | none | 59 |
| `ignores_marks@s1` | stored,program-once,marks,durable,torn,image | 56 |
| `jump_to_nowhere@s1` | run-completes | 55 |
| `map_in_ram_only@s1` | stored,durable,image | 50 |
| `map_not_rebuilt@s1` | durable,torn,correct,image | 58 |
| `mark_read_at_byte_250@s1` | stored,program-once,marks,durable,torn,image | 53 |
| `mount_keeps_first_copy@s1` | host-tests,durable,correct | 50 |
| `mount_no_crc@s1` | torn | 49 |
| `next_page_from_count@s1` | stored,program-once,durable,image | 49 |
| `no_correct@s1` | durable,correct | 47 |
| `poll_status@s1` | none | 47 |
| `poll_yield@s1` | none | 47 |
| `reference-graded` | none | 50 |
| `reference@s1` | none | 49 |
| `resumes_open_sector@s1` | none | 47 |
| `rewrites_corrected_page@s1` | none | 52 |
| `rewrites_in_place@s1` | stored,program-once,durable,torn,image | 50 |
| `seq_restarts_at_1@s1` | durable,image | 52 |
| `silent` | host-tests,answers,stored,program-once,marks,durable,torn,correct,image | 40 |
| `spin_wait@s1` | none | 50 |
| `starter@s1` | host-tests | 30 |
| `starter_anyway@s1` | host-tests,answers,stored,program-once,marks,durable,torn,correct,image | 37 |

### Level 2 (run `cl09-l2`)

| Row | Failed checks | Seconds |
|---|---|---:|
| `always_damaged@s1` | answers,durable,torn,correct | 65 |
| `always_full@s1` | answers,durable | 44 |
| `answers_before_program_ends@s1` | stored,durable,image,retire | 82 |
| `collects_after_every_write@s1` | retire,erases | 200 |
| `collects_ahead_of_time@s1` | none | 98 |
| `copies_keep_their_number@s1` | none | 93 |
| `copies_raw@s1` | none | 94 |
| `copies_stale_pages@s1` | answers,durable,torn,image,erases,answer-time | 157 |
| `damaged_returns_data@s1` | double | 94 |
| `data_kept_in_processor_flash@s1` | stored,durable,image | 55 |
| `erases_marked_sectors_for_space@s1` | stored,marks,durable,correct,image | 89 |
| `erases_right_after_collecting@s1` | none | 88 |
| `erases_victim_before_copying@s1` | durable,torn,image | 78 |
| `everything_in_ram@s1` | stored,durable,image | 48 |
| `first_free_sector@s1` | none | 81 |
| `highest_sector_first@s1` | none | 88 |
| `ignores_fail_bit@s1` | stored,durable,image,retire | 87 |
| `ignores_marks@s1` | stored,program-once,marks,durable,correct,image | 86 |
| `jump_to_nowhere@s1` | run-completes | 46 |
| `junk_sector_taken_as_erased@s1` | stored,program-once,durable,torn,correct,image | 84 |
| `mount_keeps_first_copy@s1` | host-tests,durable,torn,correct,image | 85 |
| `mount_no_crc@s1` | durable,torn | 87 |
| `mount_skips_marked_sectors@s1` | durable,correct | 85 |
| `moves_pages_out_of_bad_sector@s1` | none | 89 |
| `no_collection@s1` | answers | 56 |
| `no_correct@s1` | durable,correct,double | 82 |
| `oldest_sector_victim@s1` | none | 88 |
| `poll_status@s1` | none | 88 |
| `poll_yield@s1` | none | 93 |
| `reference-graded` | none | 75 |
| `reference@s1` | none | 78 |
| `resumes_open_sector@s1` | none | 79 |
| `retired_in_ram_only@s1` | retire | 78 |
| `rewrites_corrected_page@s1` | none | 79 |
| `rewrites_sector_in_place@s1` | stored,marks,durable,torn,correct,image,erases | 139 |
| `seq_restarts_at_1@s1` | durable,torn,correct,image | 67 |
| `silent` | host-tests,answers,stored,program-once,marks,durable,torn,correct,image,retire,double,erases,answer-time | 39 |
| `spin_wait@s1` | none | 102 |
| `starter@s1` | answers,double | 50 |
| `starter_anyway@s1` | answers,double | 54 |
| `waits_the_datasheet_maximum@s1` | answer-time | 84 |

Two rows differ from the twin's prediction and the row notes say so. `data_kept_in_processor_flash`
also fails `durable`: the model's internal store survives a cut, while Renode's reset fills the
processor's flash with FF, so reads after a cut answer `empty` (`read 197 of page 0: empty, not
the last acknowledged page` at level 1). `answers_before_program_ends` at level 2 also fails
`retire`: the model's `Chip.program` with `defer` returns false on a failed sector so the model
firmware retires first, while the C firmware answers before the bus is ready, sees no fail bit
and goes on programming the failed sector (`PROG on sector 4 after it had failed`). The model
and the patches were left as they are.

## How to run a row

```sh
export PATH=$HOME/lab-sessions/venv/bin:$HOME/Renode_Lab_DT-factory/factory/bin:$PATH
export PYTHONPATH=$HOME/Renode_Lab_DT-factory/factory/kit
python3 -B tests/pack.py 2 /tmp/pack
awk -F'\t' '$1 == "no_collection@s1"' /tmp/pack/ROWS.tsv > /tmp/rows.tsv
lab batch --image renode-lab/cargolog:<tag> --rows /tmp/rows.tsv --pack /tmp/pack \
    --id <id> --out ~/lab-runs/<id> --cpu 1 --mem 1400Mi --row-timeout 900
python3 -B -m labkit.matrix compare --level 2 --expected trusted/mutations/EXPECTED ~/lab-runs/<id>
```

## Budgets

The processor budgets are 70 s at level 1 and 230 s at level 2, three times the dearest accepted
design (22.5 s reference and the 74.2 s `k_busy_wait(50)` polling row), with wall limits 210 s
and 690 s (three times the budget). There is no busy limit: polling the chip's status without a
sleep is a correct design here (`poll_status`, `spin_wait` and `poll_yield` all pass; the cl07
never-sleeping runs were 19.7/49.8 s and 20.7/74.2 s of 70/230 s). The full suite in this tree
(after the changes of cl09) and the two proof images were built from the working tree at commit
`66a03cb5` with the `kit1.9.0` base.
