# CargoLog: the trusted side (build step 1: both levels)

One STM32F4 (`stm32f4_disco`). Model [`CargoBench.cs`](../trusted/renode/CargoBench.cs): class
`CargoBench` (array, plan, log, request loop, data) at `sysbus 0x50000000`, interrupt NVIC line 62,
and class `CN128`, its SPI front end on `spi1`, chip select PA4. Script:
[`gen_resc.py`](../trusted/tools/gen_resc.py). Plan: [`gen_plan.py`](../trusted/tools/gen_plan.py)
writes `cargo.draw`'s plan; the model draws only flipped bit positions and junk (a factory-bad or
failing page, a cut erase), from its own generator (seed). Judge:
[`judge.py`](../trusted/tools/judge.py) runs `cargo.evaluate` and compares with `cargo.fly`, flown
with the bench's data. [`trusted/model/cargo.py`](../trusted/model/cargo.py) is a byte-equal copy of
the hub's; it is never edited.

| File | What it is |
|---|---|
| [CargoBench.cs](../trusted/renode/CargoBench.cs) | chip CN128 and bench: registers, plan, log, cuts, flips, image dump |
| [cl_bench.c](../firmware/src/cl_bench.c), [main.c](../firmware/src/main.c) | harness registers, interrupt and request loop |
| [cl.h](../firmware/include/cl.h), [cl_pure.h](../firmware/include/cl_pure.h) | given interfaces; the student's four files are `src/cl_pure.c`, `src/cl_flash.c`, `src/cl_flash.h`, `src/cl_ftl.c` |
| [gen_plan.py](../trusted/tools/gen_plan.py), [gen_resc.py](../trusted/tools/gen_resc.py), [judge.py](../trusted/tools/judge.py) | plan, Renode script (and `write_fills`), verdict |
| [cargo.py](../trusted/model/cargo.py) | byte copy of the hub's model, taken by the tools before the hub's |
| [checks.py](../trusted/tools/checks.py) | check table of both levels; rows from `judge.judge_run` |
| [driver.c](../trusted/native/driver.c), [suite.py](../trusted/native/suite.py) | the grader's host suite of `cl_pure.c`, for `labkit.hostjudge` |
| [grade.py](../trusted/tools/grade.py) | one graded run: build and host suite, plan, Renode, completion, verdict, `results.json` |
| [Dockerfile](../docker/Dockerfile), [entrypoint.sh](../docker/scripts/entrypoint.sh), [scenario.yaml](../scenario.yaml) | one image per level (`ARG LEVEL`), the manifest; [renode/README.md](../renode/README.md) is the participant's guide to the report and `cargo.log` |
| [stage.sh](../trusted/tools/stage.sh), [run_cluster.sh](../trusted/tools/run_cluster.sh) | what a pod gets (with `trusted/given`, the harness's part of the graded tree) and the cluster flights; `run_cluster.sh` has the variants `ref1`, `ref2`, `start1`, `start2` |
| [reference/firmware-l1/src](../reference/firmware-l1/src), [reference/firmware-l2/src](../reference/firmware-l2/src) | the two C references of build step 3 |
| [levels/1/LEVEL](../levels/1/LEVEL), [levels/2/LEVEL](../levels/2/LEVEL), [levels/2/firmware/src](../levels/2/firmware/src) | the level numbers and the level 2 starter; `firmware/src` is the level 1 starter |
| [typed_lines.py](../trusted/tools/typed_lines.py), [flown_margins.py](../trusted/tools/flown_margins.py) | typed-line counts of a reference against a starter; margins of flown runs (answer time, erases, pages, free sectors, mount) |
| [tests/test_reference.py](../tests/test_reference.py) | the clean references, the level 2 starter, the 250-line cap and the host suites of both reference pure files |
| [tests/data/pure](../tests/data/pure) | accepted and wrong pure-function designs |

Instructor notes and the flown rows of the matrix are in [INSTRUCTOR.md](INSTRUCTOR.md);
the pack of a level is written by [`tests/pack.py`](../tests/pack.py), the rows and what each
must do are in [`trusted/mutations/EXPECTED`](../trusted/mutations/EXPECTED) (computed from the
model at seeds 1 and 2 by [`expected_rows.py`](../trusted/tools/expected_rows.py)).

## Chip (datasheet: SPEC section 2); choices where it is silent

- A frame is CS low to CS high; a command takes effect at CS high. A frame of no bytes is nothing.
- Busy: program 400 us, erase 5 ms, machine clock. Status bit 1 (write enabled) stays set until
  the operation ends. While busy only `05` is served; any other command, a read included, is
  ignored for the whole frame and returns FF, with a line in `chip.log`.
- Ignored, one `chip.log` line each: `02` not exactly 260 bytes or not page aligned; `02`/`20`
  without `06`; `06` longer than one byte; `20` not exactly 4 bytes; an unknown command.
- `03` reads on across pages and wraps at 64 KiB; `20` takes any address inside its sector.
- The array changes at the end of the busy time (not at CS high): an answer given early finds
  `stored=0`.
- A program into a factory-bad sector (the mark excepted) leaves junk, `fail=0`, as in `Chip`.
  An erase of such a sector works and loses the mark.
- Level 2 follows `cargo.Chip`: the order of the tests in a program and an erase; the spacing (40
  programs since the last cut or failure; none while a page with two flips waits for its next
  completed write); a failed program leaves junk in the page the first time and nothing later; the
  mark may be programmed on a failed sector; status bit 2 shows the fail from the end of the
  operation until the next one starts.
- A cut in an erase: 2.5 ms into the 5 ms, junk in bytes 0..249 of all sixteen pages, FF behind,
  byte 255 of page 0 as it was. `chip.log` gets an `ERASE_CUT` line that counts the pages.

## Bench registers (32-bit; glue [`cl_bench.c`](../firmware/src/cl_bench.c))

`0x04` W ready; `0x08` open request's number (0 none); `0x0C` op (1 write, 2 read); `0x10` page;
`0x14` W interrupt acknowledge; `0x20` W status (`cl_status`); `0x24` W commit (the number);
`0x100..0x1BF` request data; `0x200..0x2BF` W answer data. The glue takes the **interrupt** (it
works after the cold restart: every run has six of them and goes on).

The next request is offered 1 ms after READY or an answer. READY missing 1 s after boot: requests
are offered anyway. A request unanswered for 500 ms (level 2: 2 s, so that a firmware that sleeps
400 ms per erase is measured, not dropped) is dropped; three in a row, in a sweep too, write
`GIVEUP` and end the run; so does a run that reaches 20 s of virtual time (level 2: 60 s). The
script's `RunFor` is that limit and 1 s. An answer to a request that is not open is written and
changes nothing. `stored=1`
on a write means some page of the array decodes to that page number and data.

## A cut, and a reset the firmware asks for

In a program: the first n bytes are taken and `CUT during=prog` is written 200 us into the busy
time. In an erase: above. Between requests: right at the commit, after a pending program has ended.
From that moment chip and bench ignore everything (status reads "busy") until the machine reset
that the model requests. `BOOT` is written at the reset. A cut in a mount leaves the loop as it
was. The array, plan, log and loop live in the model. As in `cargo.fly` there is no `BOOT` line for
the first power-on.

A cut is complete: before it reloads the program, the reset macro fills `sram` (256 KiB; the F407
has 128) and the CCM with 0xA5 and `flash` (2 MiB) with FF, and sets the RTC's backup registers and
`FLASH_OPTCR` back to their first values; `fsmcBank1`, `rom1` and `rom2` are
unregistered at the start ([`gen_resc.py`](../trusted/tools/gen_resc.py)).

A reset the firmware asks for writes `SELFRESET`. The chip has its own supply: a program or erase
in progress ends at its time. The open request counts as unanswered (an answer to it changes
nothing) and is dropped when its time is up; the 1 s wait for READY is not started again.

## End and files

After the last sweep (or a `GIVEUP`), at the next `STAMP`, the model writes `END`, then
`image.bin`, prints `CARGO_BENCH_END` to Renode's output and halts the processor; the script's
`RunFor` then ends. A run without the marker is void (Renode exits 0 after a C# compile error). Every Renode
process has a wall limit by pid ([`run_cluster.sh`](../trusted/tools/run_cluster.sh)).

| File | Content |
|---|---|
| `cargo.log` | the evidence, lines of SPEC section 2; only the model writes it |
| `image.bin` | the 65,536 bytes at `END` |
| `chip.log` | ignored commands, `ERASE_CUT` |
| `trace.log` | timing, not evidence, not repeatable: virtual time, host and processor ms at BOOT, READY, REQ, ANS, read frames, first not-busy status read |

The firmware has no way to write the log's text, to read the plan ahead or to name a page's content
to the bench: a write's data are the model's (splitmix64 of seed and request number), `stored=` and
the image come from the array.

## Host suite and check table

[`driver.c`](../trusted/native/driver.c) calls the five functions of `cl_pure.c` and returns raw values;
[`suite.py`](../trusted/native/suite.py) draws its cases with `random.SystemRandom` at every run and takes the expected
values from `cargo.py`; `labkit.hostjudge` compares them on the root side. It asks what SPEC section 7, "The corners of
the pure functions", lists and nothing else: 235 cases, the same at both levels. A failed case names the flipped bit, the
cut or the numbers it used, never the value it wanted. The designs in `tests/data/pure/right_*.c` take different ways
where the spec leaves one open ([SPEC-DELTA-cl04.md](SPEC-DELTA-cl04.md)) and pass every draw; each `wrong_*.c` has one change and fails only in the
functions it reaches. [`firmware/tests/`](../firmware/tests/run.sh) is the participant's own sample: known answers.

[`checks.py`](../trusted/tools/checks.py) holds the checks' order, weights and titles (24 points at level 1, 33 at
level 2) and turns `judge.judge_run`'s result into rows; it judges nothing itself.

## Smoke firmware

[`trusted/smoke/smoke/`](../trusted/smoke/smoke/) follows `cargo.Policy()` at level 1 and, built with
`CL_LEVEL=2`, `cargo.Fw` at level 2. Switches: both levels `CL_RESUMES_OPEN_SECTOR`; level 1
`CL_NO_CORRECT`, `CL_ANSWERS_EARLY`, `CL_MAP_NOT_REBUILT`, `CL_IGNORES_MARKS`, `CL_ALL_IN_RAM`,
`CL_COPY_IN_PROCESSOR_FLASH`, `CL_COPY_IN_UPPER_RAM`, `CL_HANGS_AFTER_A_CUT`,
`CL_RESETS_IN_A_WRITE`; level 2 `CL_IGNORES_FAIL_BIT`, `CL_RETIRED_IN_RAM_ONLY`,
`CL_NO_COLLECTION`, `CL_ERASES_VICTIM_BEFORE_COPYING`, `CL_JUNK_SECTOR_TAKEN_AS_ERASED`,
`CL_DAMAGED_RETURNS_DATA`, `CL_WAITS_THE_DATASHEET_MAXIMUM`. Also `CL_BITWISE` (code bit by bit),
`CL_MEASURE` (level 1: decode and read times, one erase) and `CL_PROBE` (what memories hold after a
restart). The row `silent` is the untouched stubs: `cl_start` never returns. The driver's five
functions are declared in `src/cl_flash.h`, the participant's (four files); `include/cl.h` has the
harness's part only.

## Grader

`grade.py` builds `given/` plus exactly four files of the participant, `src/cl_pure.c`, `src/cl_flash.c`, `src/cl_flash.h` and `src/cl_ftl.c`; other added or changed files are only named in `build`'s detail (it compares them with `given/`, `tests/`, `build/` and `.git/` left out). Build and host suite run as another user in a Sandbox; the seed is drawn after it is gone. It flies `gen_resc.script` with labkit's end marker added, and `labkit.completion` decides before `checks.record`: a bench error is void, a processor budget used up before half of the normal run fails `run-completes`, the wall limit is void; `planned_s` is END's own time when the log has an END, else the normal length of the level (1.8 s or 6.0 s). In a pod, after `chmod -R go-rwx /work/trusted`: `CL_FIRMWARE=DIR CL_OUT=OUT CL_LEVEL=1 python3 -P /work/trusted/tools/grade.py` (exit 0 pass, 1 fail, 3 void; the other variables are in the file's head). Processor budget and wall limit are 70 and 210 s at level 1, 230 and 690 s at level 2 ([MEASUREMENTS.md](MEASUREMENTS.md)). In an image the harness is `/workspace/harness`, root's alone, and `docker/scripts/entrypoint.sh` starts `grade.py`.

## Run

```sh
trusted/tools/stage.sh DIR      # firmware, tools, model, smoke, references, levels, plans
                                # of both levels, seeds 1..5
trusted/tools/stage.sh DIR --level 2 --seeds 21-40   # or only those plans (repeatable)
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.7.1 --firmware DIR --firmware-path /work \
  --id ID --collect /workspace/output \
  --cmd 'bash /work/trusted/tools/run_cluster.sh plain-s1:1:600:smoke: plain2-s1:1:900:smoke:CL_LEVEL=2 ref1-s1:1:300:ref1: ref2-s1:1:300:ref2:'
python -B trusted/tools/judge.py OUT/plain-s1 --row reference
python -B trusted/tools/typed_lines.py firmware reference/firmware-l1
python -B trusted/tools/flown_margins.py OUT...   # DIR may hold runs at any depth
```
