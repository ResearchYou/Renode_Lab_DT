# TurnKeeper: what is trusted

Build steps 1 to 5. The grader ([`trusted/tools/grade.py`](../trusted/tools/grade.py)) judges with
`bus.evaluate` from `bus.log`, the plan and the stations' finishing line in `renode.log`. The console
is not graded.

## What the grader trusts

| Trusted | Why the participant cannot shape it |
|---|---|
| the harness tree `/workspace/harness` (grader, table, judge, plan writer, `bus.py`, host suite, `BusPeer.cs`, the level's given files) | readable by root only; compared before and after the build (`trusted-inputs`, with `/opt/labkit` and the toolchains) |
| `bus.log` | written by the stations from their own side; the firmware has no way to write it |
| the plan | drawn after every participant process is dead |
| `labkit` | the base image's, version 1.11.0; compared before and after the build like the harness |
| Renode's exit, the script's end marker, processor seconds | `labkit.resc` and `labkit.completion` |

The participant gives two files (`src/tk_frame.c`, `src/turnkeeper.c`), regular files of at most
1 MiB, links refused. They are built and the codec is run as the sandbox user; the firmware then
runs inside the emulator. Voids (exit 3): a build stopped at 150 s; less wall time left of 290 s
than the level's budget; a wall limit or crash of the emulator; no finishing line of the stations;
a trusted line of the plan missing from `bus.log`; no `LOAD` lines after a complete run; a run stopped
at its budget that labkit 1.11.0 does not count against the firmware (it counts it when no pace mark
was read before half of the plan, when a busy share was above half at a mark, or when from some slice
on every slice cost more than five times the dearest before it, together at least half the budget),
unless the load is over the limit of `idle`, which then fails.

## `idle`: the processor's load

`BusPeer.cs` writes `<t> LOAD <n> <mips>` after every `STAMP`: the processor model's
`ExecutedInstructions` and its `PerformanceInMips` (100 on this platform), both read from the model.
A sleeping processor executes nothing while virtual time passes. The grader's load is the
instructions between the first and the last `LOAD` over `mips` x the virtual time between them
([`judge.load`](../trusted/tools/judge.py)), judged when that time is at least 0.5 s, limit 0.50. It
does not depend on the host: the same firmware and seed gave the same counts in two pods (`bn06-probe-a`,
`-b`, `-c`). The host model has no load: `idle` is a check of the twin, as `run-completes` is. The
firmware cannot write the count. A reset of the processor sets `ExecutedInstructions` to zero, so the
bench adds up the steps itself and takes a 100 ms step with a reset in it as busy from end to end: a
loop cannot be hidden behind a reset. The kit reads the processor's own counter at its nine pace marks
(and adds up over a fall) and stops a run that has been busy more than 90 % of the time; then `idle`
fails with that share.

A reset the firmware asks for restarts it from flash and keeps the RAM, as on the board
(`RESET_MACRO` in [`gen_resc.py`](../trusted/tools/gen_resc.py)); the bus and its clock go on.

## The pieces and the harness

| Trusted | What it is |
|---|---|
| [`trusted/renode/BusPeer.cs`](../trusted/renode/BusPeer.cs) | every other station, the requester, the registers; writes `bus.log` |
| [`trusted/model/bus.py`](../trusted/model/bus.py) | THE model: the draw, every other station, a firmware policy with the rows, the validator, the study (`python -B bus.py --runs 300 --jobs 2`) |
| [`trusted/tools/gen_plan.py`](../trusted/tools/gen_plan.py) | the plan of a seed, from `bus.draw` |
| [`trusted/tools/judge.py`](../trusted/tools/judge.py) | `bus.evaluate` on a log; void without a by-the-clock event or the finishing line; the model's flight beside it |
| [`trusted/tools/proof.py`](../trusted/tools/proof.py), [`rows.py`](../trusted/tools/rows.py) | a level's seeds (passes, worst values, cost, repeated pair); a variant's flown rows beside the model's |
| `firmware/src/main.c`, `src/tk_io.c`, `include/turnkeeper.h`, `prj.conf`, the overlay, `CMakeLists.txt` | the harness, replaced before a build |

The student writes `firmware/src/tk_frame.c` and `src/turnkeeper.c` (stubs that build and do
nothing); [`firmware/tests/`](../firmware/tests/run.sh) is the host suite of the frame codec
(`bash firmware/tests/run.sh`, `TK_LEVEL=1` for level 1's cases). Never shipped to a student:
`reference/` (each level's two files, and accepted rows as patches), `trusted/mutations/` (the wrong,
tolerated and red-team rows and EXPECTED) and `trusted/smoke/` (step 1's firmware).

## Registers (`0x50000000`)

The firmware shares the address space, so it can touch these without the harness. None is an answer.

| Offset | Access | Gives or does | Why it is not an answer |
|---|---|---|---|
| `0x000` | read | own address | told by `tk_address` |
| `0x004` | read | successor **at the start** | told by `tk_successor`; does not follow the ring |
| `0x008` | read | the next report **whose time has come** (valid, length, destination) and drops it from the queue | a report taken and not sent fails `outbox`; later reports cannot be seen |
| `0x00C`, `0x010` | read | the data of the report just taken | as above |
| `0x014` | write | `MARK` line, **only in a plan with `measure 1`**; else nothing | a graded plan never has it |
| `0x400 + 4*point` | write | starts a read; the model keeps its time (slow points `0x80..`: 300 ms). Every write is one read to fetch, so two threads may read the same point at once | |
| `0x400 + 4*point` | read | not ready: 0; ready: the value, and the model writes `READ` | the value exists only from this moment; asking is what a correct node does |

Nothing gives the seed, the plan or a future event.

## The log

The firmware has no way to write `bus.log`. What it causes there: its own bytes (`RX`), `READ`
lines by asking for a point, and (measurement plans only) `MARK`. Every line starts with the
virtual time in us; the model synchronises the CPU's time before it stamps.

| Line | When | Example |
|---|---|---|
| `TX` | a model byte, at the end of its 260 us | `100260 TX 6 55` |
| `RX` | a firmware byte; `busy` if inside a model frame | `115057 RX 55` |
| `EV` | a planned event or a model master's recovery | `781444 EV noise badpoll` |
| `READ` | the firmware fetched a point's value | `928205 READ 31 ...` |
| `STAMP` | every 100 ms by the model's clock | `100000 STAMP` |
| `LOAD` | with each `STAMP` | `100000 LOAD 42380 100` |
| `END` | at the plan's end; the model does nothing after it | `8000000 END` |
| `MARK` | measurement plans only | `101000 MARK 0 instr=...` |

`bus.parse` reads all of them unchanged. A run without `BUS_PEER_FINISHED` in `renode.log` or
without `END` in `bus.log` did not happen (Renode exits 0 after a C# compile error).

## The model's simplifications (SPEC section 2, as `bus.py`'s `Sim`)

A model master passes to the next station of the ring above it, never polls for new masters, waits
for a reply only for the request it sent, passes over a successor that stayed silent after one retry,
and makes a lost token in its own slot by a poll. A station that joins makes no token before it
was given one. Planned events happen when a model master next holds the token, except death of the
whole ring and joins.

## Measured against assumed

| What | Assumed | Measured | Run |
|---|---|---|---|
| model byte | 260 us | 260 us | `bn03-q2` |
| reaction, blocking `tk_bus_get` | 16 us | 14 us median, 17 most | `bn03-q2` |
| slow point | 300.0 ms | 300.497 ms | `bn03-q2` |
| successor wait, absolute sleep / relative | W-0.5..W / W..W+0.5 ms | W-0.45..W / W+0.1..W+0.5 ms, W = 20, 25, 30, 38 | `bn03-q4` |
| lost-token slot, absolute / relative | early / late by up to 0.5 ms | -459..0 us / +20..+494 us | `bn03-q4` |
| processor seconds, plain smoke, L1 / L2 | 60 / 135 budget | 16.5 / 35.8 most | `bn03-q5` |

The rest, and what it means for the SPEC: [SPEC-DELTA-bn03.md](SPEC-DELTA-bn03.md).
Not measured: collisions, byte times of the firmware's bytes, turnaround (not observable here).

## Running it

```bash
bash trusted/tools/stage.sh STAGE          # firmware, model, tools, plans, src/<reference or row>
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware STAGE --firmware-path /work/p \
  --collect /workspace/output --id ID --out OUT \
  --cmd 'cd /work/p && bash trusted/tools/run_cluster.sh l1s1-reference:l1s1:120:ref-l1:'
python -B trusted/tools/proof.py OUT         # rows labelled l<L>s<seed>-reference (-again: the pair)
python -B trusted/tools/rows.py OUT --why    # rows labelled l<L>s<seed>-<row of bus.py>
python -B -m pytest -q trusted/model tests   # tests/test_header.py reads the hub's SPEC.md
```
