# MeterLink for the instructor

Who writes the evidence of each check, and what the participant can control.
How the scenario is built is in [SCENARIO.md](SCENARIO.md), hints in [hints.md](hints.md).
R14 and R15 moved into level 1 because in the first round six of six passed them on the first judged run, without a hint.

## Evidence: who writes it

| Check | Evidence | Who writes it | Can the participant write it? | What that means |
|---|---|---|---|---|
| `build` | the compiler exit code and the ELF fetched from the sandbox (`trusted/tools/grade.py`) | the build compiler, in the sandbox | No. No ELF, no pass | A build error ends the run before the host suite and the simulation |
| `host-tests` | raw values of the compiled pure functions, compared outside their process with cases partly drawn per run (`labkit.hostjudge`) | the host suite runner | Yes, its own answers; weight 1 | The functions are judged again in the run |
| `trusted-inputs` | SHA-256 manifest of the grader's files `src/main.c`, `src/ml_io.c`, `include/meterlink.h`, `prj.conf`, the overlay and `CMakeLists.txt`, before and after the build (`trusted/tools/grade.py`; `docs/TRUSTED.md`) | the grader's manifest (`Manifest`) | No. Grader files are restored before the build and hashed outside it | Changes to the given files have no effect and fail the check |
| `run-completes` | `reader.log` lines `100000 STAMP`, `STAMP` every 100 ms and `END`, plus `ML_PEER_FINISHED` in `renode.log`, Renode's exit code, processor time and the pace-mark busy shares (`trusted/tools/grade.py`; `docs/TRUSTED.md`) | ReaderPeer and Renode, through `labkit.completion` | No. They can end a run early, and then fail | The plan must reach its end, with the marker, inside the processor budget (150 s at level 1, 280 s at level 2); a stop is judged by the kit's rules from the ten slices and their busy shares (no busy limit: a poll is an accepted design) |
| `framing` | `RX` bytes of `reader.log`, opening flag to closing flag of every frame (R1) | `ReaderPeer.cs` writes `reader.log`; `link.evaluate` reads it | No, its bytes, the subject | The frames the firmware sends must be well formed |
| `connect` | `TX` and `RX` of `reader.log` (R2, R3) | `ReaderPeer.cs` writes `reader.log`; `link.evaluate` reads it | No, its bytes | Connect, disconnect and refusal must answer with the right bytes in time |
| `reads` | plan values and `RX` of `reader.log` (R4) | `ReaderPeer.cs` writes the plan and log; `link.evaluate` reads them | No, its bytes | A short answer must carry the value read after the request |
| `split` | `TX` and `RX` of `reader.log` (R5) | `ReaderPeer.cs` writes `reader.log`; `link.evaluate` reads it | No, its bytes | Each part of a request draws `ready`, and the answer waits for the whole message |
| `sequence` | `TX` and `RX` of `reader.log` (R6) | `ReaderPeer.cs` writes `reader.log`; `link.evaluate` reads it | No, its bytes | The control bytes must carry `R` and `S` in order modulo 8 |
| `ignores` | the noise steps, the next read and `RX` of `reader.log` (R7) | `ReaderPeer.cs` writes the plan and log; `link.evaluate` reads them | No, its bytes | Damaged, cut and foreign frames must draw nothing and cost nothing |
| `long` | plan values, `RX` and `EV dropped` of `reader.log` (R4, R8) | `ReaderPeer.cs` writes the plan and log; `link.evaluate` reads them | No, its bytes | A long answer must arrive whole, with the lost frame repaired |
| `frame-size` | the connect and `RX` of `reader.log` (R8) | `ReaderPeer.cs` writes `reader.log`; `link.evaluate` reads it | No, its bytes | Every information field must fit the maximum announced at connect |
| `window-limit` | the `TX` numbers and `RX` of `reader.log` (R9) | `ReaderPeer.cs` writes `reader.log`; `link.evaluate` reads it | No, its bytes | No more than the announced window may be outstanding |
| `window-used` | the `TX` times and `RX` of `reader.log` (R10) | `ReaderPeer.cs` writes `reader.log`; `link.evaluate` reads it | No, its bytes | The window must be filled within 25 ms when more is left |
| `not-ready` | `TX` and `RX` of `reader.log` (R11, R12) | `ReaderPeer.cs` writes `reader.log`; `link.evaluate` reads it | No, its bytes | The meter must pause for `not ready` and resume at once from its `R` |
| `retransmit` | `EV dropped`, `EV lostack` and `RX` of `reader.log` (R13) | `ReaderPeer.cs` writes `reader.log`; `link.evaluate` reads it | No, its bytes | All outstanding frames must be sent again in the accepted band, the last within 25 ms of the first; until `lk17` the judge asked for 5 ms, so a meter that paces its repetition was refused although right |
| `once` | the `dup` step, `RX` and `READ` of `reader.log` (R14, level 1/2) | `ReaderPeer.cs` writes the plan and log; `link.evaluate` reads them | `READ` only by asking the harness | At level 1 and 2, a repeated request gets `ready` only, with no new `ml_reg_read` |
| `idle-end` | the silences and `RX` of `reader.log` (R15, level 1/2) | `ReaderPeer.cs` writes `reader.log`; `link.evaluate` reads it | No, its bytes | At level 1 and 2, the meter must give the association up after 2 s, refuse, and survive the short silence |

`host-tests` compares the values outside the participant's process, but the participant's code owns that process: it can
answer a call there with something its firmware does not compute, for example a table of the cases that do not change
between runs. It is the only check whose evidence the participant can write. The weight is 1 because every mistake in a
pure function is also judged in the run, by the checks on `reader.log`, which the participant cannot write.

## Mutants

The rows of `trusted/mutations/EXPECTED` name the checks each mutant fails.

| Level | Mutant | Always fails | Sometimes fails | What it does |
|---|---|---|---|---|
| 1 | `jump_to_nowhere` | `run-completes` | - | calls `0x60000001` after 5 s, where the board has neither RAM nor flash; labkit 1.8.0 and later stop the run at once |
| 2 | `jump_to_nowhere` | `run-completes` | - | calls `0x60000001` after 5 s, where the board has neither RAM nor flash; labkit 1.8.0 and later stop the run at once |
| 1, 2 | `loop_late` | `run-completes` | - | from two thirds of the plan (9.6 s / 23.0 s), inside a slice, waits in a `k_yield()` loop and never sleeps; 60 processor seconds a virtual second spend the 150 / 280 s budget |
| 1, 2 | `reset_loop_late` | `run-completes` | - | from the same moment on asks for a reset first thing after every boot (SCB->AIRCR); `__noinit` keeps the time over the reset; about 100 processor seconds a virtual second spend the budget |
| 1, 2 | `never_sleeps_yield` | `run-completes` | - | polls and calls `k_yield()` when no byte waits, from the start; the budget ends the run under a quarter of the plan |
| 1 | `claims_ack` | `idle-end`, `ignores`, `once`, `reads`, `sequence`, `split` | - | raw flag scan with no check sum, address or send number: `ready` to every frame, the first content read for every answer (red-team) |
| 1 | `claims_example` | `idle-end`, `ignores`, `once`, `reads`, `split` | - | the reference protocol with the statement's E4 example answer and its check recomputed; never reads a register (red-team) |
| 1, 2 | `does_nothing` | every run check except `run-completes` | - | sleeps for ever and sends nothing; no check passes without its situation, so `results.not_shown` is not needed (red-team control) |

## Processor budget, slices and resets (lk20)

The image is built on `kit1.14.0`. `CPU_BUDGET_S` is 150 s at level 1 and 280 s at level 2, three
times the dearest accepted row of `lk19mx` (`never_sleeps@s2` 47.516 s and `never_sleeps@s1`
87.648 s, rounded up to the next 10 s); `WALL_LIMIT_S` is 600 s. There is no `busy_limit`: a poll
with `ml_byte_get(&b, 0)` is an accepted design (`never_sleeps`) and the statement allows polled
reads, while `reference/independent-l1/polled` does sleep (`k_msleep(5)`, line 119). `gen_resc.py`
and `grade.py` cut the run into ten slices of whole 100 us quanta with a pace mark after each of
the first nine carrying `n0`'s executed instructions, and put `macro reset "sysbus.cpu
VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"` right after `LoadELF`. `ReaderPeer.Reset()`
is empty (`trusted/renode/ReaderPeer.cs:100`): a reset of the meter keeps the reader's plan,
step, timer, log and partial frame (`Rx`, lines 520-546), so the run is judged, not void. The
new rows, their arithmetic and the red-team gap are in `docs/lk20-prediction.md`.

## Margins

How far the reference stays from every numeric limit of `link.evaluate`, written by `tests/margins.py` from model draws
seeds 2001 to 2200 at both levels and the reference rows on Renode (images `lk19-l1` and `lk19-l2`); the JSON is
`docs/margins.json`. `idle-end` has no number at level 1: the reference repeats nothing there, so it sends nothing into a
silence.

<!-- margins -->
| Level | Check | Quantity | Limit | Worst | Worst draw | Draws | Margin |
|---|---|---|---|---|---|---|---|
| 1 | `connect` | first byte of an owed answer | at most 100000 us | 30 us | Renode seed 1 | 202 | 100.0 % |
| 2 | `connect` | first byte of an owed answer | at most 100000 us | 178 us | Renode seed 2 | 202 | 99.8 % |
| 1 | `reads` | first byte of an owed answer | at most 100000 us | 30 us | Renode seed 1 | 202 | 100.0 % |
| 2 | `reads` | first byte of an owed answer | at most 100000 us | 178 us | Renode seed 2 | 202 | 99.8 % |
| 1 | `split` | first byte of an owed answer | at most 100000 us | 30 us | Renode seed 1 | 202 | 100.0 % |
| 2 | `split` | first byte of an owed answer | at most 100000 us | 178 us | Renode seed 2 | 202 | 99.8 % |
| 2 | `long` | first byte of an owed answer | at most 100000 us | 178 us | Renode seed 2 | 202 | 99.8 % |
| 2 | `window-used` | window filled | at most 25000 us | 310 us | Renode seed 1 | 202 | 98.8 % |
| 2 | `not-ready` | first frame after ready | at most 100000 us | 58 us | Renode seed 2 | 202 | 99.9 % |
| 2 | `retransmit` | sent again, least | at least 150000 us | 199501 us | seed 2016 | 202 | 33.0 % |
| 2 | `retransmit` | sent again, most | at most 350000 us | 200998 us | Renode seed 2 | 202 | 42.6 % |
| 2 | `retransmit` | a repetition, first frame to last | at most 25000 us | 139 us | Renode seed 1 | 202 | 99.4 % |
| 2 | `idle-end` | last frame into a silence | at most 2800000 us | 1808814 us | Renode seed 1 | 202 | 35.4 % |
<!-- /margins -->
