# MeterLink: what is trusted (build step 1, first half)

The grader judges with `link.evaluate` from `reader.log` and the plan. The console is not graded.
This is the world the smoke firmware was flown against in `lk02-*`; the other section 9
measurements and the reference are later tasks.

## What the grader trusts

| Trusted | Why the participant cannot shape it |
|---|---|
| the workflow's harness files `src/main.c`, `src/ml_io.c`, `include/meterlink.h`, `prj.conf`, the overlay, `CMakeLists.txt` | harness-owned, replaced before the build (SPEC section 7) |
| `reader.log` | written by `ReaderPeer.cs` from its own side; the firmware has no way to write it |
| the plan and the register table | drawn and written before the pod, read only by `ReaderPeer.cs` |
| the model finish line | `ML_PEER_FINISHED` in `renode.log`; Renode exits 0 after a C# compile error, so a run without it or without the first log line (`100000 STAMP`) did not happen |

The participant writes `src/ml_frame.c` and `src/meterlink.c` (stubs in `firmware/src/` build and
sleep). Never shipped to a student: `trusted/` (reader, plan/judge/stage/run tools, smoke
firmware) and `tests/`. `link.py` is the hub's `factory/plans/meterlink/link.py` at
`~/Renode_Lab_DT-factory`; it is never modified here (SPEC deltas go to `SPEC-DELTA-lk02.md`).

## `ReaderPeer.cs`

`ReaderPeer` is `link.py`'s `Sim`: the handheld reader of SPEC section 2. It plays the plan
drawn by `link.draw(level, seed)` (`trusted/tools/gen_plan.py`): steps (`connect`, `read`,
`noise`, `dup`, `disconnect`, `probe`) start their drawn `gap` after the step before is done
(accepted connect/disconnect, refused probe, read whole and acknowledged, or the step's
limit), never later than the plan's fixed end. It injects the planned faults (`lose_i = k`,
`lose_ack = n`, `rnr = n` with its 0.5..0.9 s ready, `mute` at the first acknowledgement), holds
its acknowledgement 40..60 ms after the first information frame not yet acknowledged and
acknowledges in order only, sends the second part of a split request 30 ms after the meter's
acknowledgement (or 200 ms without), repeats its last request byte for byte for `dup`, and
sends the three noise frames. It never sees the firmware's timing decisions.

The **register table** is a function of `(seed, register, serial, length)` where serial and
length come from the reader's latest request for that register in the plan (`serial 0`, length
4 before any request). `gen_plan.py` writes those bytes (from `link.value`) into the plan's
`value` lines; `ReaderPeer.cs` answers only from that table, so values are bit-identical to the
model's and are different on a second read and on a repeated request. The firmware cannot see
the seed, the plan or the future, and cannot write the log.

### Registers (`0x50000000`, byte offsets; also in `include/meterlink.h`'s harness)

The firmware shares the address space, so it can touch these without `ml_io.c`. None is an
answer.

| Offset | Access | Gives or does | Why it is not an answer |
|---|---|---|---|
| `0x000` | read | the meter's own address | told by `ml_address`; the reader's plan address |
| `0x004` | write | ask for a register: the model logs `READ <reg:04x> <serial> <len>` and latches the value of the reader's latest request for that register (default `0, 4`) | asking is what a correct meter does when the request is whole; `READ` is logged only by this access |
| `0x008` | read | bit 31 ready, bits 15..0 length of the value just asked for | length of the latch, not of the plan |
| `0x100 + 4*i` | read | bytes `4*i .. 4*i+3` of the latched value, little end first; 225 word reads for 900 bytes | the bytes are already in `link.value`'s table; reading them is what `ml_reg_read` does |

`ml_io.c`'s `ml_reg_read(reg, out, max)` does exactly: one write to `0x004`, one read of
`0x008`, then `ceil(min(len, max) / 4)` word reads of the window, and returns the copied
length. Other writes are ignored; reads outside the window return 0. A value for a register
never named in the plan is four zero bytes (not judged; the reference asks only for the
request's register).

### The log

One record a line, `<t_us> ...` in virtual time (the reader synchronises the CPU clock before
stamping; a model byte takes 260 us, at the end of which it is logged `TX` and handed to the
UART):

| Line | When | Example |
|---|---|---|
| `TX <hex>` | a reader byte | `384860 TX 7e` |
| `RX <hex>` | a firmware byte, when the UART hands it over | `386695 RX 7e` |
| `EV step <i> <kind>` | each step starts | `384600 EV step 0 connect` |
| `EV dropped` | after the lost information frame's bytes | `665732 EV dropped` |
| `EV lostack` / `EV busy` / `EV mute` | the acknowledgement faults | `5515346 EV lostack`, `1413033 EV busy`, `7360433 EV mute` |
| `READ <reg:04x> <serial> <len>` | the firmware asked a register | `550468 READ 127e 1 7` |
| `STAMP` | every 100 ms by the reader's own clock | `100000 STAMP` |
| `END` | at the plan's end, after other events at that instant | `7900000 END` |

The first examples are lines of `lk02-smoke1c` (`l1s1-plain`); the four fault lines are
`lk02-matrixA2` (`l2s1-plain`).

`link.parse` reads all of them. A run without `ML_PEER_FINISHED`, without the first `STAMP`
line, or without `END` is void, not a failure (a log cut before `END`, or with a half last
line, is void).

## The harness and the smoke firmware

`firmware/src/ml_io.c` owns USART2 with its receive interrupt (bytes only go to a 512-byte
message queue; `ml_byte_get(b, wait_us)` blocks up to `wait_us`, `0` is a poll), the 2 kHz fixed
tick (`CONFIG_TICKLESS_KERNEL=n`), the cycle clock, and the `0x50000000` registers.
`firmware/src/main.c` starts `ml_run()` in its own 8 KiB thread. `firmware/src/ml_frame.c` and
`src/meterlink.c` are the student's stubs.

`trusted/smoke/smoke/` is the step 1 smoke firmware: `ml_frame.c` (codec: CRC-16/X-25,
stuffing, receiver) and `meterlink.c` (the policy of `link.py`'s `Node`, both levels). Its five
compile-time switches are SPEC section 6's names: `stop_and_wait` (window 1), `rnr_as_rr`
(`not ready` taken as `ready`), `resend_oldest` (time-out sends only the oldest), `t1_50ms`
(time-out 50 ms), `idle_from_connect` (inactivity timer armed only at connect). With none of
them it follows R1..R15 and is predicted to pass every check at both levels. It is not the
reference.

## Measured in this task

| What | Value | Run |
|---|---|---|
| plain smoke, level 1 seed 1 | wall 6.50 s, processor 10.61 s (user 9.36 + sys 1.25), Renode maxrss 705136 kB | `lk02-matrixA2` `l1s1-plain` |
| plain smoke, level 2 seed 1 | wall 13.73 s, processor 25.13 s (user 21.47 + sys 3.66), Renode maxrss 834104 kB | `lk02-matrixA2` `l2s1-plain` |
| the first risk (SPEC section 9) | serves: 37 runs, every check set equal on twin and model; the table is in `~/lab-reports/20261226/lk02.md` | `lk02-matrixA2`, `lk02-matrixB2`, `lk02-smoke1c` |
| same seed twice in one pod | `cmp` equal for `reader.log` at both levels | `lk02-matrixA2` |
| a model byte's 260 us, reaction, `ml_reg_read` cost | not measured here (later step 1 half) | |

`ml_reg_read` of 900 bytes is 2 + 225 model register accesses (one write to `0x004`, one read
of `0x008`, 225 word reads of the window); each is a `ReadDoubleWord`/`WriteDoubleWord`
callback in `ReaderPeer.cs`.

## Running it

```bash
bash trusted/tools/stage.sh STAGE          # firmware, reader, tools, smoke, link.py, plans
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.7.0 --firmware STAGE \
  --firmware-path /work/p --collect /workspace/output --id lk02-NAME --out OUT --cpu 2 --mem 3Gi \
  --cmd 'cd /work/p && bash trusted/tools/run_cluster.sh l1s1-plain:l1s1:120:smoke:'
python -B trusted/tools/judge.py OUT/output/output/l1s1-plain/reader.log \
  --plan OUT/output/output/l1s1-plain/plan.json --variant reference --show
python -B -m pytest -q tests
```