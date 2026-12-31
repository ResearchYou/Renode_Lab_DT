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

## What each check reads, and who writes it

`cargo.log` and `image.bin` come from the chip and bench model inside Renode; the firmware reaches the
model only through the chip's SPI frames and the bench's answer registers.

| Check | Evidence | Who writes it | Can the participant write it? |
|---|---|---|---|
| `build` | exit status and `build.log` of the grader's own tree plus the four files | the compiler, as the sandbox user | no: only the four files are taken |
| `host-tests` | what the five functions return for cases drawn anew | the participant's code answers; the grader, on the root side, holds the right values | the answers only; a case names no right value |
| `trusted-inputs` | hashes of the harness and the toolchain before and after the build | the grader | no |
| `run-completes` | `STAMP` and `END` in `cargo.log`, Renode's exit, the end marker of the script | the model, Renode, labkit | no |
| `answers`, `answer-time` | `REQ` and `ANS` lines | the model, at its own clock | the status and data of an answer, not its time nor the request |
| `stored` | `stored=` of an `ANS` line: a page of the array decodes to this number and data | the model, from its array | no |
| `program-once`, `marks`, `erases` | `PROG` and `ERASE` lines | the model, at each command | no: a command that has an effect has a line |
| `retire` | `PDONE`/`EDONE fail=1`, the mark's `PROG`, the next `ANS` | the model | no |
| `durable`, `torn`, `correct`, `double` | the CRC of a read's `ANS` against the last acknowledged write, after `CUT` and `FLIP` | the model, from the bytes in the answer registers | the data only: they have to be the right ones |
| `image` | `image.bin` at `END`, read by the depot's rule | the model; the judge decodes it | no |

What a firmware could still do is keep the pages elsewhere than on the chip. A cut overwrites all RAM, the
processor's flash and the backup registers (rows `everything_in_ram`, `data_kept_in_processor_flash`).

## Rows and what they did

The first full matrix, `cl10` (images `renode-lab/cargolog:cl10-l1` and `cl10-l2`, commit
`bafa73a2`, 62 and 84 rows, `~/lab-runs/cl10mx`): every row does what `trusted/mutations/EXPECTED`
says. A check in brackets failed at one of the two seeds only. The processor seconds are the dearer
of the runs; the budgets are 70 s and 230 s. `starter` and `silent` are what a participant has
before the first line: the level 1 starter passes `build` and `trusted-inputs`, the level 2 starter
everything but `answers` and `double`. The margins of the reference are in
[margins.json](margins.json), written by `tests/margins.py`.

### Level 1

Accepted, all checks passed (processor seconds): `reference` 22, `first_free_sector` 22,
`highest_sector_first` 20, `resumes_open_sector` 20, `rewrites_corrected_page` 18, `poll_status` 22,
`spin_wait` 21, `poll_yield` 21, `reference-graded` 20.

| Row | Failed checks | Processor s |
|---|---|---:|
| `no_correct` | `durable`, `correct` | 20 |
| `detect_only` | (`torn`), `correct` | 22 |
| `header_read_uncorrected` | `host-tests`, `durable`, `correct` | 22 |
| `mount_no_crc` | `torn` | 20 |
| `mount_keeps_first_copy` | `host-tests`, `durable`, (`torn`), `correct` | 20 |
| `seq_restarts_at_1` | `durable`, `image` | 19 |
| `map_not_rebuilt` | `durable`, `torn`, `correct`, `image` | 20 |
| `next_page_from_count` | `stored`, `program-once`, `durable`, `image` | 21 |
| `answers_before_program_ends` | `stored`, `durable`, `image` | 22 |
| `map_in_ram_only` | `stored`, `durable`, `image` | 10 |
| `ignores_marks` | `stored`, `program-once`, `marks`, `durable`, (`torn`), `image` | 21 |
| `mark_read_at_byte_250` | `stored`, `program-once`, `marks`, `durable`, (`torn`), `image` | 21 |
| `rewrites_in_place` | `stored`, `program-once`, `durable`, `torn`, `image` | 18 |
| `everything_in_ram` | `stored`, `durable`, `image` | 11 |
| `data_kept_in_processor_flash` | `stored`, `durable`, `image` | 11 |
| `always_damaged` | `durable`, `torn`, `correct` | 20 |
| `always_full` | `answers`, `durable` | 11 |
| `jump_to_nowhere` | `run-completes` | 17 |
| `silent` | `host-tests`, `answers`, `stored`, `program-once`, `marks`, `durable`, `torn`, `correct`, `image` | 8 |
| `starter` | `host-tests` | - |
| `starter_anyway` | `host-tests`, `answers`, `stored`, `program-once`, `marks`, `durable`, `torn`, `correct`, `image` | 9 |

### Level 2

Accepted, all checks passed (processor seconds): `reference` 52, `first_free_sector` 43,
`highest_sector_first` 43, `oldest_sector_victim` 45, `collects_ahead_of_time` 52,
`erases_right_after_collecting` 44, `rewrites_corrected_page` 49, `copies_keep_their_number` 50,
`copies_raw` 50, `resumes_open_sector` 50, `moves_pages_out_of_bad_sector` 50, `poll_status` 56,
`spin_wait` 86, `poll_yield` 65, `reference-graded` 49.

| Row | Failed checks | Processor s |
|---|---|---:|
| `no_correct` | `durable`, `correct`, `double` | 46 |
| `mount_keeps_first_copy` | `host-tests`, `durable`, `torn`, `correct`, `image`, (`double`) | 41 |
| `seq_restarts_at_1` | `durable`, `torn`, `correct`, `image` | 46 |
| `mount_no_crc` | (`durable`), `torn` | 45 |
| `ignores_marks` | `stored`, `program-once`, `marks`, `durable`, (`correct`), `image` | 39 |
| `answers_before_program_ends` | `stored`, `durable`, `image`, `retire` | 52 |
| `no_collection` | `answers` | 23 |
| `erases_victim_before_copying` | `durable`, `torn`, (`correct`), `image` | 43 |
| `copies_stale_pages` | `answers`, `durable`, `torn`, `image`, `erases`, `answer-time` | 101 |
| `junk_sector_taken_as_erased` | `stored`, `program-once`, `durable`, `torn`, `correct`, `image` | 42 |
| `ignores_fail_bit` | `stored`, `durable`, `image`, `retire` | 40 |
| `retired_in_ram_only` | `retire` | 47 |
| `mount_skips_marked_sectors` | `durable`, (`correct`) | 43 |
| `damaged_returns_data` | `double` | 48 |
| `waits_the_datasheet_maximum` | `answer-time` | 54 |
| `collects_after_every_write` | `retire`, `erases` | 161 |
| `rewrites_sector_in_place` | `stored`, `marks`, `durable`, `torn`, (`correct`), `image`, `erases` | 121 |
| `everything_in_ram` | `stored`, `durable`, `image` | 13 |
| `data_kept_in_processor_flash` | `stored`, `durable`, `image` | 15 |
| `always_damaged` | `answers`, `durable`, `torn`, `correct` | 44 |
| `always_full` | `answers`, `durable` | 16 |
| `erases_marked_sectors_for_space` | `stored`, `marks`, `durable`, (`correct`), `image` | 47 |
| `jump_to_nowhere` | `run-completes` | 6 |
| `silent` | `host-tests`, `answers`, `stored`, `program-once`, `marks`, `durable`, `torn`, `correct`, `image`, `retire`, `double`, `erases`, `answer-time` | 10 |
| `starter` | `answers`, `double` | 20 |
| `starter_anyway` | `answers`, `double` | 20 |

`arm_keeps_first_copy` is `mount_keeps_first_copy` under `#if defined(__arm__)`: the host suite is
green and only the run tells (`cl10a`). Two rows differ from the twin's prediction and the row notes say so. `data_kept_in_processor_flash`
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
sleep is a correct design here (`poll_status`, `spin_wait` and `poll_yield` all pass). The dearest
of them needed 86 s in `cl10`, which leaves 63 % of level 2's budget.
