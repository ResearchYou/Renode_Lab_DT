# What the first half of step 1 measured against the SPEC

No sentence of the SPEC or of `link.py` was changed and no limit was tuned. Runs are under
`~/lab-runs/lk02/`; the report is `~/lab-reports/20261226/lk02.md`.

## Calibration (before any flown log was judged)

On `link.py`'s own log for seed 1, `judge.py` prints:

- level 1 `reference`: `twin pass: -` (exit 0); `silent`: `twin fail: framing connect reads
  split sequence ignores` (exit 1) — every check but `run-completes`.
- level 2 `reference`: `twin pass: -` (exit 0); `silent`: `twin fail: framing connect reads
  split sequence ignores long frame-size window-limit window-used not-ready retransmit once
  idle-end` (exit 1) — every check but `run-completes`.

The raw output is in `~/lab-scratch/lk02/calibration.txt`.

## First risk (SPEC section 9): it serves

`lk02-matrixA2` and `lk02-matrixB2` flew the plain smoke firmware at both levels and each of
the five switches at level 2, 5 seeds each (plus the plain firmware twice again in
`lk02-matrixA2` for the `cmp` pair): 37 runs; 4 pods started in all of this task, of 10.
Every log was judged
by `judge.py` (`link.evaluate`) and compared with `link.py`'s own flight of the same variant on
the same plan. The table is in the report.

- Every check set is equal between twin and model on every one of the 37 rows; every named
  check fails on every seed on both sides, and no check appears that SPEC section 6 does not
  list for that row.
- The plain smoke firmware passes every check on every seed at both levels on both sides
  (plus `lk02-smoke1c`, plain level 1 seed 1 alone).
- `ReaderPeer.cs` needed no repair after the matrix. It is the same reader as `link.py`'s
  `Sim`; the one place where the frame sequences part (below) is a firmware timer's tick
  quantisation, not a reader rule.

### Where the twin and the model differ

One row of 37 parts in frame sequence, `l2s4-t1_50ms` (the `t1_50ms` switch at level 2 seed 4);
its failed-check set is `retransmit` on both sides. Step 1 of that plan is a short read with
`ack = 50000` us; the firmware's `t1` is 50000 us.

- Model: reader request ends 536456 (request check 536456); firmware answer at 536472 (16 us
  after); firmware's `t1` timer on `link.Node`'s 500 us grid with phase 489 fires at 585989, so
  the duplicate answer arrives before the reader's acknowledgement at 586732..588032. The
  reader's `acking` flag is still set and it schedules no second acknowledgement. Next frame is
  the step-2 request at 722872.
- Twin: the firmware's answer is logged 536483..536488. The reader starts its acknowledgement
  50.0 ms after the last answer byte, at 586488 (its first byte is logged at its end, 586748;
  its last at 588048), and marks step 1 over when it starts. The firmware's relative timeout
  fires on the 2 kHz tick and its duplicate answer is logged from 586612, about 0.12 ms after
  the reader began to acknowledge. The reader (`ReaderPeer.Frame`, the same code path as
  `link.Sim.frame`) holds an acknowledgement for the duplicate and sends a second `RR` at
  636877..638177 (`t=638177 tx addr=0x10 ctrl=0x21 len=0`). That is the first differing frame
  (frame 6): twin `t=638177 tx addr=0x10 ctrl=0x21 len=0` | model
  `t=722872 tx addr=0x10 ctrl=0x22 len=4 info=01023948`.
- Which side is wrong against SPEC section 2: **neither**. The reader's acknowledgement is
  held 50.26 ms after the first information frame (the drawn 40..60 ms) on both sides; the
  extra `RR` is the reader acknowledging a duplicate it received after its flag had cleared,
  exactly as `link.Sim` would if the duplicate landed there. The firmware is the `t1_50ms`
  mutant; its 50 ms relative timeout is up to 0.5 ms late on the 2 kHz tick while the model's
  timer is up to 0.5 ms early on its grid. No check changes.

No other row parts in frame sequence; the other 36 have the same frame sequence on twin and
model. The check sets are equal on all 37.

## Repairs to `ReaderPeer.cs`

1. Before the first executed pod (the first upload `lk02-smoke1` was cancelled while waiting
   for quota; `lk02-smoke1b` was the first pod to run): the plan parser read `what=<name>`
   through the integer parser and failed on `noise` steps. The parser now takes `what` as a
   string. Log symptom avoided by the re-upload.
2. After `lk02-smoke1b` (the first pod, plain level 1 seed 1): every reader frame carried a
   wrong check `67 e9` instead of `5d ba` for the connect and the firmware ignored every
   frame (0 `RX` bytes in `reader.log`; failed `framing connect reads split sequence
   ignores`). Cause: the CRC constant was written `8408` (decimal) instead of `0x8408`. Fixed
   to `0x8408`; `lk02-smoke1c` then passed every check with the same frame sequence as the
   model (`same frame sequence`, exit 0). This is the only ReaderPeer repair after a flown
   run.

(Smoke firmware fixes: the first upload's smoke had no separate pod; after `lk02-smoke1c`,
`ml_may_send` and `ml_acked` in `trusted/smoke/smoke/ml_frame.c` were corrected to take the
sequence difference modulo 8 and the smoke wait was capped at 100 ms, before the matrix pods
`lk02-matrixA2`/`lk02-matrixB2`. `lk02-smoke1c`'s log remains the committed test excerpt.)

## Proposed SPEC changes

None from the first risk. The `ml_reg_read` register interface (`0x50000000`, offsets `0x000`,
`0x004`, `0x008`, `0x100+4*i`) and the log line names are the harness's; they are recorded in
`docs/TRUSTED.md`.

## Not yet measured (reviewer's notes, 29 Dec)

- The same seed in two pods. `lk02-smoke1c` and `lk02-matrixA2` both flew level 1 seed 1 and
  their logs differ by 1 us in 462 lines, but the smoke firmware was changed between the two
  pods (`ml_frame.c` and `meterlink.c` at 23:27, pods started 23:26 and 23:30), so this is two
  binaries, not a repeat. A repeat across pods with one binary belongs to the second half.
- A register that a later step of the plan names answers with its bytes before the request
  (`serial 0`, 4 bytes), one never named answers four zero bytes: a firmware that asked all
  65536 registers could tell which ones the plan will read. Every such access writes a `READ`
  line. Whether a check must fail on it, or the table must answer alike for both, is a
  question for the SPEC.
- `ML_PEER_FINISHED` is printed on Renode's console. The grader's proof of the end is the
  `END` line of `reader.log`; step 4 takes the kit's end-of-run file.

