# CargoLog: the trusted side (build step 1, first half: level 1)

One STM32F4 (`stm32f4_disco`). Model [`CargoBench.cs`](../trusted/renode/CargoBench.cs): class
`CargoBench` (array, plan, log, request loop, data) at `sysbus 0x50000000`, interrupt NVIC line 62,
and class `CN128`, its SPI front end on `spi1`, chip select PA4. Script:
[`gen_resc.py`](../trusted/tools/gen_resc.py). Plan: [`gen_plan.py`](../trusted/tools/gen_plan.py)
writes `cargo.draw`'s plan; the model draws only flipped bit positions and a factory-bad page's
junk, from its own generator (seed). Judge: [`judge.py`](../trusted/tools/judge.py) runs
`cargo.evaluate` and compares with `cargo.fly`.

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
- Not yet there: fail bit, sectors gone bad, cuts in an erase, two flips. A plan with such a line
  ends Renode.

## Bench registers (32-bit; glue [`cl_bench.c`](../firmware/src/cl_bench.c))

`0x04` W ready; `0x08` open request's number (0 none); `0x0C` op (1 write, 2 read); `0x10` page;
`0x14` W interrupt acknowledge; `0x20` W status (`cl_status`); `0x24` W commit (the number);
`0x100..0x1BF` request data; `0x200..0x2BF` W answer data. The glue takes the **interrupt** (it
works after the cold restart: every run has six of them and goes on).

The next request is offered 1 ms after READY or an answer. READY missing 1 s after boot: requests
are offered anyway. A request unanswered for 500 ms is dropped; three in a row write `GIVEUP` and
end the run. An answer to a request that is not open is written and changes nothing. `stored=1`
on a write means some page of the array decodes to that page number and data.

## A cut

In a program: the first n bytes are taken and `CUT during=prog` is written 200 us into the busy
time. Between requests: right at the commit, after a pending program has ended. From that moment
chip and bench ignore everything (status reads "busy") until the machine reset that the model
requests. The reset macro reloads the program and fills SRAM (128 KiB) and CCM (64 KiB) with 0xA5;
`BOOT` is written at the reset. The array, plan, log and loop live in the model. As in `cargo.fly`
there is no `BOOT` line for the first power-on. A reset the firmware asks for writes `SELFRESET`.

## End and files

After the last sweep, at the next `STAMP`, the model writes `END`, then `image.bin`, prints
`CARGO_BENCH_END` to Renode's output and halts the processor; the script's `RunFor` (20 s) then
ends. A run without the marker is void (Renode exits 0 after a C# compile error). Every Renode
process has a wall limit by pid ([`run_cluster.sh`](../trusted/tools/run_cluster.sh)).

| File | Content |
|---|---|
| `cargo.log` | the evidence, lines of SPEC section 2; only the model writes it |
| `image.bin` | the 65,536 bytes at `END` |
| `chip.log` | ignored commands |
| `trace.log` | timing, not evidence, not repeatable: virtual time, host and processor ms at BOOT, READY, REQ, ANS, read frames, first not-busy status read |

The firmware has no way to write the log's text, to read the plan ahead or to name a page's content
to the bench: a write's data are the model's (splitmix64 of seed and request number), `stored=` and
the image come from the array.

## Smoke firmware

[`trusted/smoke/smoke/`](../trusted/smoke/smoke/) follows `cargo.Policy()` at level 1. Switches:
`CL_RESUME`, `CL_NO_CORRECT`, `CL_ANSWERS_EARLY`, `CL_MAP_NOT_REBUILT`, `CL_IGNORES_MARKS`,
`CL_ALL_IN_RAM`; `CL_BITWISE` (code bit by bit) and `CL_MEASURE` (decode and read times, one erase
of a blank sector). The row `silent` is the untouched stubs: `cl_start` never returns.

## Run

```sh
trusted/tools/stage.sh DIR      # firmware, tools, smoke, plans of seeds 1..5
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.7.1 --firmware DIR --firmware-path /work \
  --id ID --collect /workspace/output \
  --cmd 'bash /work/trusted/tools/run_cluster.sh plain-s1:1:300:smoke:'
python -B trusted/tools/judge.py OUT/plain-s1 --row reference
```
