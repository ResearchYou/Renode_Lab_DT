# Design: the host suite's cases on a board (not implemented)

**Problem.** The host suite sees code compiled for the build host, the segments see code compiled for
the Cortex-M4. A rule that no segment exercises can be wrong under `#if defined(__arm__)` and pass:
`redteam/arm_shortcuts.patch`, 15 of 15 checks of the press.

**Idea.** The participant's own answers on the host are the reference. The host suite already runs as a
judge that sends every call to the participant's modules as a telegram (`trusted/native/rpc.h`). Record
the calls and the answers of that run, replay the calls on one emulated board, and compare the answers.
If the host suite is green and every answer is the same on the board, the suite holds on the board.
Nothing on the board knows an expected value.

## Parts

1. **Recording.** The judge writes each request to `calls.bin` and a CRC-32 of each answer to
   `answers.txt` (`trusted/native/rpc_proxy.c.in`, one place each). The participant's process sees neither.
2. **Unit board.** A trusted Zephyr app: `rpc_server.c` with the pipe replaced by memory. Renode maps
   16 MiB at 0x90000000 (`Memory.MappedMemory`) and loads `calls.bin` there. The app runs the calls in order
   and prints `ANS <n> <crc>` on USART2, then `ANS-END`.
3. **Same objects.** Its modules are the `.o` files of the channel's build, not a second compilation, so no
   macro can tell the two apart. Their undefined symbols must be the other modules, `mem*` and compiler
   helpers (`nm -u`): a module cannot ask the kernel or `main.c` which board it is on. The role word says A.
4. **Time.** The judge adds an offset to every `now_ms` it sends (one line in `gen_rpc.py`) and the suite
   runs three times: offset 0, 26,000 and 35,000 ms. Code that waits for a time of the plan, as
   `redteam/timeline.patch` does, then answers differently on the board.
5. **Compare.** The first call whose CRC differs fails `native-suite` with the function's name and the text
   "on the board your code answers differently than on the host". No new check, so the starters' baselines
   stay. A board that stops early goes through `labkit.completion` like the segments.

## Details that would go wrong

- **Enums.** `struct pg_sup_result` is 8 bytes on the host and 4 on the board (`-fshort-enums`). All state
  structs have the same layout under both rules (compared with gcc, not with the Zephyr compiler). Build the
  host half with `-fshort-enums` and assert every size in both halves.
- **Padding.** Compilers may leave different bytes in padding. The CRC has to run over the fields, not over
  the struct, so `gen_rpc.py` needs a list of fields per struct. Without it honest code can fail.
- **Values never written.** No problem: a struct travels both ways, so an untouched field keeps the value
  that was sent, and output buffers start as zeros.

## Cost

Measured on the host: 984 calls and 0.07 MB at level 1; 33,385 calls, 7.4 MB of requests and 7.1 MB of
answers at levels 2 to 4. As CRCs the answers are 0.5 MB of text. Estimates, not measured: about 30 us of
board time per call, so 1 virtual second per pass and 3 for the three offsets; 10 s for Renode to start,
10 to 20 s to run, about 30 s for the second app. **Together about one minute per run, on top of 430 s.**

## Proof rows

| Tree | Expected |
|---|---|
| reference, levels 1 and 2, seeds 3 and 14 | passes |
| `redteam/arm_shortcuts` | `native-suite` fails |
| `redteam/timeline` | `native-suite` fails on every seed |
| all `arm_*` mutants of a module | `native-suite` fails, besides the check they fail today |
| `arm_never_sleeps` | `run-completes` fails; its fault is in `main.c` |
| new: reference with a struct assigned as a whole and one field by field | passes (padding) |
| new: a module that calls `k_uptime_get()` | fails with the name of the symbol |

## What stays open

- `main.c` is not covered: a wrong parser or slot there shows only in the segments.
- A module can still read a hardware register by its address and guess the board from it. That needs more
  knowledge than doing the task.
- The complement is a stimulus: an injector on the crosslink, as n3 is on the cell network, would show an
  ignored CRC or sequence number there in the run itself. It costs a sixth node in segment N.
