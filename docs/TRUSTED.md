# TideMark trusted side, build step 1

The trusted chip is [`trusted/renode/TM24.cs`](../trusted/renode/TM24.cs), the TM24 of
`factory/plans/tidemark/DATASHEET.md` on the STM32F4 Discovery's `spi1`, chip select on PA4
(`gpioPortA: { 4 -> tm24@0 }`), level interrupt `IRQ -> nvic@62`, quantum 100 us, serial
execution, one machine. The bench script is [`trusted/tools/gen_resc.py`](../trusted/tools/gen_resc.py);
the smoke firmware is [`trusted/smoke/fw`](../trusted/smoke/fw) (not a solution, no
compensated value). There is no reference driver, validator or statement yet.

## Log line formats (`tm24.log`)

Every line is `<t_us> <EVENT> ...`, with virtual time in whole microseconds since machine
start, in the order the events happened. The model writes the file; the firmware has no path
to it. `uart.log` is Renode's USART2 file backend (`CreateFileBackend`) and is not written by
the model.

| Line | Meaning |
|---|---|
| `CS_EDGE 0 frame=N` | CS fell (active low): frame N starts |
| `FRAME_START n=N` | the frame's first byte will come |
| `IGNORED_FRAME n=N reason=reset\|boot_ff remaining_us=U` | frame in the soft-reset quiet time or the boot 0xFF window; all its bytes answer 0xFF and writes do nothing |
| `BYTE frame=N n=K tx=0xXX rx=0xYY` | byte K of frame N in both directions |
| `FRAME_OVER n=N bytes=B max=97` | frame longer than 97 bytes (logged at CS rise, when B is known) |
| `FRAME_END n=N bytes=B dur_us=0` | CS rise; Renode's `ISPIPeripheral` has no bus clock, so all bytes of a frame are at the CS fall microsecond |
| `CS_EDGE 1 frame=N` | CS rose high (frame end) |
| `WRITE addr=0xXX value=0xXX` | every write data byte (before its side effects) |
| `RESERVED_WRITE addr=0xXX value=0xXX` | write to a reserved address or to raw registers; ignored |
| `SOFT_RESET` | write 0x5A to RESET performed |
| `STATUS value=0xXX` | STATUS read (all bits at that time) |
| `STATUS_CLEAR overrun=1` / `STATUS_CLEAR por=1` | write 1 to clear bit 3 / bit 4 |
| `BUSY_START conv_us=U` | single shot started with conversion time U (600..8200 us) |
| `BUSY_DONE sample=S p_raw=P t_raw=T` | single conversion completed; S is the sample number, raw pair signed decimal |
| `CONT_START conv_us=U period_us=10000` | continuous mode started; first push at U, then every 10000 us |
| `BUSY_READ addr=0xXX old=1` | raw register read while BUSY; old output (and pair latch) returned |
| `LATCH frame=N sample=S p_raw=P t_raw=T` | first raw data byte of frame N latched sample S |
| `FIFO_READ_FRAME frame=N` | FIFO_DATA read frame starts |
| `FIFO_PUSH sample=S level=L p_raw=P t_raw=T` | sample appended to the FIFO (after any drop) |
| `FIFO_OVERRUN dropped=S level=L` | FIFO held 16; oldest sample S dropped |
| `FIFO_POP sample=S p_raw=P t_raw=T t_us=U level=L` | sixth byte of sample S read; U is its push time |
| `IRQ 1` / `IRQ 0` | INT line rose / fell |
| `BROWNOUT por=1 fifo_lost=N` | brown-out reset (deferred to CS rise if a frame is active) |

`tm24.py` additionally logs `UART ...` from its reference driver; in Renode the UART goes to
`uart.log`, so the oracle replay never expects those lines. Since tm03 `tm24.py` has
`BYTE_US = 0` by default (the twin has no bus clock: every byte is at the CS fall microsecond,
`dur_us=0`; the C# model sees the CS rise a few CPU microseconds later, 0..13 us at level 1
and 0..73 us at level 2 in `tm02-main-6`). The oracle drives the same Python `Chip` with each
logged byte time and logged CS rise (`BYTE_US = 0` for the `FRAME_END` term) and compares
every MISO byte and every event line and time.

## Plan file (`plan.txt`)

Written by [`trusted/tools/plan.py`](../trusted/tools/plan.py), which imports the verbatim copy
of the hub's `tm24.py` in `trusted/tools/` (the image has no factory hub; a test compares the
copy with the hub file byte for byte). One evaluation has two plans: run A from
`tm24.draw(seed)` (good PROM; level 1 `FF_MS 0`, `BROWNOUT_US -1`; level 2 the drawn
20..200 ms 0xFF window and 8..22 s brown-out; 10 s at level 1, 30 s at level 2) and run B from
`tm24.draw_b(seed)` (same calibration words and profile, one drawn PROM CRC bit flipped,
`PROM_BAD 1`, `FF_MS 0`, `BROWNOUT_US -1`, 2 s at both levels). `plan.draw_evaluation(seed,
level)` returns `(run A, run B)`; `gen_resc.write_pair` writes them into `OUT/a` and `OUT/b`.
Forced faults (`--force-prom-bad`, `--force-ff-ms N`, `--brownout-us U`) override them only
for legacy single-run smoke runs.

```
TM24PLAN 1
SEED 1
LEVEL 2
CAL c1 c2 c3 c4 c5 c6 c7 c8 c9 c10
P_MEAN ... TIDE_AMP ... TIDE_PERIOD ... TIDE_PHASE ...
W1_AMP ... W1_PERIOD ... W1_PHASE ... W2_AMP ... W2_PERIOD ... W2_PHASE ...
T0 ... T_DRIFT ... PROM_BAD 0|1 PROM_BIT -1..15 FF_MS N BROWNOUT_US -1|us
```

One key per line in the real file, doubles written with Python's shortest round-trip `repr`.
The calibration words, profile and fault times are the seed draw; true pressure and
temperature at time `t_us` follow the section 4 profile, and raw values are produced by
inverting the section 9 formula in signed 64-bit integers, as `tm24.raw_from_true` does.

## Run one seed

Inside the base image with the tree at `/work/p` and output at `/workspace/output`:

```bash
west build -p always -b stm32f4_disco -d /tmp/b /work/p/trusted/smoke/fw -- \
  -DTM_LEVEL=1 -DEXTRA_DTC_OVERLAY_FILE=/work/p/trusted/smoke/fw/tm24.overlay
python3 /work/p/trusted/tools/gen_resc.py --seed 1 --level 1 \
  --elf /tmp/b/zephyr/zephyr.elf --out /workspace/output/l1-s1 --run pair
for run in a b; do
  timeout 300 renode --disable-xwt --console \
    -e "include @/workspace/output/l1-s1/$run/run.resc"
  python3 /work/p/trusted/tools/oracle.py \
    --log /workspace/output/l1-s1/$run/tm24.log \
    --plan /workspace/output/l1-s1/$run/plan.txt
done
```

`bash trusted/tools/run_cluster.sh main` does the builds and runs both A and B of every seed
in `OUT/l*-sN/a` and `OUT/l*-sN/b` in one pod; the smoke firmware's run through both is the
next task's measurement.
Host tests: `PYTHONPATH=<hub>/factory/kit python -m pytest -q tests`.

## Where the datasheet was silent or contradicted itself — decided in tm03

Each of the fourteen places below was decided in tm03; the edits are in
`factory/plans/tidemark/DATASHEET.md` on `dev/tidemark-spec` (the reading taken is the one of
`tm24.py` `Chip` and the matching `TM24.cs`; no chip behaviour changed).

1. **`DATASHEET.md:47-54` (frame diagrams, contradicts `:25`).** CS was drawn high during a
   frame although it is active low. Corrected: both diagrams now hold CS low for the frame and
   show the rising/falling edges around it.
2. **`DATASHEET.md:87` (STATUSB / reset value of STATUS, contradicts `:254-256`).**
   `STATUSB` is `STATUS`; `0x10` is the power-on value with a good CRC. Soft reset keeps bits
   4 and 5, so STATUS reads `0x10`/`0x30`/`0x00`/`0x20` according to POR_SEEN and
   PROM_CRC_ERR. Corrected in the section-4 prose and the STATUS reset column.
3. **`DATASHEET.md:128-130` (raw latch differs from `tm24.py:585,457-478`).** Now says a pair
   is latched only when the first data byte is at `0x10` or `0x13`; a frame whose first byte is
   at `0x11`, `0x12`, `0x14` or `0x15` returns 0 unless a pair was latched earlier in the same
   frame; later bytes after `0x10`/`0x13` use the latch. Corrected.
4. **`DATASHEET.md:120-122` (INT_ENABLE unimplemented bits differ from `tm24.py:513-514`).**
   Corrected to: bits 7:2 are stored and read back as written and have no function (only bits
   0 and 1 act).
5. **`DATASHEET.md:116-118` (reserved MODE 3 / OSR 7 write).** Silent, nothing depends on it:
   no requirement R1-R13 or mutant row writes MODE 3 or OSR 7; `tm24.py:483-486` logs WRITE
   and ignores the whole write. Left silent.
6. **`DATASHEET.md:28-33` (command bit 6 set).** Silent on what the chip does. One sentence
   added because R7 (`protocol`, no `BAD_CMD`) depends on it: a command byte with bit 6 set is
   still decoded and answered normally.
7. **`DATASHEET.md:184-190` (BUSY in continuous mode).** Silent, nothing depends on it: R1-R13
   and the mutant rows never read a raw register in continuous mode; `tm24.py:502-512` keeps
   BUSY 1 and updates the output pair on every completed conversion. Left silent.
8. **`DATASHEET.md:204-207` (watermark/INT fall differs from `tm24.py:451-454`).** Corrected:
   the watermark bit and INT fall as soon as a FIFO read lowers FIFO_LEVEL below 4, at the
   sixth byte of a popped sample, so within a multi-sample frame INT falls before CS rises.
9. **`DATASHEET.md:249-252` (0xFF window "up to 200 ms" vs drawn 20..200 ms).** Corrected to
   "answers 0xFF on reads for 20 to 200 ms" (R13 depends on it); level 1 has no window.
10. **`DATASHEET.md:258-261` (brown-out during a frame, DATA_READY/INT).** Silent; R11 depends
    on the brown-out clearing sampling and the interrupt. One sentence added: a brown-out
    during a frame takes effect at the frame's CS rising edge, and a brown-out clears
    DATA_READY and drives INT low (config/FIFO/overrun/BUSY/output/POR already stated; PROM
    kept).
11. **`DATASHEET.md:254-256` (soft reset omits DATA_READY/INT).** R1-R3 depend on reset
    leaving a clean interface. Added DATA_READY to the soft-reset clear list and that soft
    reset drives INT low.
12. **`DATASHEET.md:209-212` (sample-time rule only for n = 4).** Corrected to: a drain from a
    watermark interrupt at `t_wm` finding the four samples that raised it has times
    `t_wm-30, t_wm-20, t_wm-10, t_wm`; if another conversion completes before the read a fifth
    newer sample is present, and in general samples are 10 ms apart ending at the newest
    completed before the read (R10 depends on it). The worked example `t_wm=1234, n=4` is
    unchanged.
13. **`DATASHEET.md:86-98` (read-only/reserved writes and model log events).** Device behaviour
    already matches "writes ignored"; only the model logs `RESERVED_WRITE` for reserved-map and
    raw writes and `WRITE` for the others. Added one sentence because R7 (`protocol`) depends
    on it: writes to any read-only register, including the raw registers and the PROM, are
    ignored.
14. **`DATASHEET.md:28,64` (1 MHz / 8 us per byte, `tm24.py` and `TM24.cs` have no bus time).**
    Left as written: a real part does take 8 us per byte at 1 MHz. The twin cannot observe it
    (Renode's `ISPIPeripheral` gives no bus clock; all bytes arrive at the CS fall microsecond,
    `dur_us=0`). OPEN: model should change only if the platform gains a bus clock; recorded
    under "What the twin cannot observe" in SPEC section 9 (`tm03`).

## Measured (step 1; runs `tm02-main-6` and `tm02-l2one-1`)

The smoke firmware is not a solution; all numbers below are how the board and the two models
behave, not driver margins.

- **Host tests**: 78 passed in build step 1: `tests/test_plan.py` (11 functions, 69 cases),
  `tests/test_gen_resc.py` (2), `tests/test_logparse.py` (2), `tests/test_oracle.py` (5).
  In tm03 the suite is 77 passed, 1 failed: `test_tm24_copy_is_the_hub_file_byte_for_byte` is
  red only because the hub `factory/plans/tidemark/tm24.py` still holds the pre-tm03 file until
  the `dev/tidemark-spec` branch is merged; `trusted/tools/tm24.py` equals the tm03 file
  (`cmp` clean).
- **Level 1, seeds 1, 2, 3 (10 virtual s each, `tm02-main-6` l1-s1/s2/s3)**: 201 frames per
  seed: reset 1 (2 bytes), identity 1 (2), PROM 1 (25), control write 99 (2), raw read 99 (7),
  920 bytes from the model. Every Zephyr `spi_transceive` was one CS-low period; frame lengths
  were exactly the expected one per call, no split or repeated bytes, no `FRAME_OVER`,
  `BAD_CMD` or `RESERVED_WRITE`; bytes 0..11 us after CS fall, CS fall-to-rise 0..13 us. Reset
  CS rise to next frame: 4391 us (all seeds). Single-shot trigger to raw read: 5994 to 6000 us
  (median 6000); `BUSY_START` to `BUSY_DONE` exactly 4100 us, `BUSY_DONE` to raw read 1894 to
  1900 us.
- **Level 2, seeds 1, 2, 3 (30 virtual s each, `tm02-main-6` l2-s1/s2/s3)**: 746, 746 and 749
  `IRQ 1` rises and the same number of FIFO drains of one 25-byte `FIFO_DATA` frame each;
  samples per drain histogram `{4: 746}`, `{4: 746}`, `{4: 749}`; 0 overruns. IRQ rise to the
  work item's first `CS_EDGE 0` (FIFO_LEVEL): min 3, median 3, max 9 us; IRQ rise to the
  FIFO_DATA drain CS fall: min 3, median 3, max 23 us. The plain system workqueue item runs
  at once (Zephyr priority -1 preempts the main thread; the 3 us is ISR entry plus work
  scheduling, the 9/23 us cases are the main loop's 10 ms STATUS poll holding the SPI mutex);
  the host model's 2.6 to 3.2 ms delay and 5.0 ms deadline are not what the board does.
  `k_uptime_get()` in the ISR minus the model's IRQ rise: -900 to +100 us (seed 1), -900 to
  +300 us (seeds 2, 3) at the fixed 2 kHz tick (500 us; floor of the millisecond, error within
  one tick).
- **Oracle** on all six (and the fault and pair runs): 0 differences, bytes compared
  920 per L1 seed and 26249 / 26239 / 26282 at L2 seeds 1, 2, 3 (fault runs 888, 885,
  10516; 191/178/1831 frames).
- **Determinism and cost (`tm02-main-6`, `tm02-l2one-1`)**: two level 2 seed 1 runs in one pod
  and a third in another pod are byte-identical (`tm24.log` sha256 `a282c166...27a9`,
  `uart.log` `346dbcdd...6c3b`). Level 2 run alone (`tm02-l2one-1`): Renode wall 26.30 s,
  22.64 s user + 3.65 s system, max RSS 828984 kB (0.79 GiB); the pod with the level 2 build
  peaks at 973725696 bytes (0.907 GiB) against the spec's 39 s and 1.0 GiB. In `tm02-main-6`
  (two builds and ten runs) the pod peak was 992657408 bytes (0.925 GiB); L2 seed 1 runs took
  23.63 s and 23.75 s wall, 20.22+3.40 s and 20.20+3.53 s CPU.
- **Faults forced at level 2 (`tm02-main-6` fault-brownout / fault-ff / fault-prom, seed 2)**:
  brown-out at 10000123 us logs `10000123 BROWNOUT por=1 fifo_lost=2`, the smoke prints
  `SMOKE POR status=10 at=10002` and `SMOKE RECONFIG at=10002`, then `STATUS_CLEAR por=1`
  and a new `CONT_START conv_us=5800 period_us=10000` at 10001903 us; the 0xFF window forced
  to 150 ms logs 60 `IGNORED_FRAME ... reason=boot_ff` (last remaining_us=498), the smoke
  prints 60 `SMOKE ID ... rx=ff` then `rx=24 at=152`, and the first accepted ID frame at
  152002 us returns `rx=0x24`; the forced bad PROM logs `STATUS value=0x23` (bit 5 set, vs
  `0x03` on the good seed 2) and the smoke prints `SMOKE PROM crc=d9fb stored=d8fb ok=0` with
  raw ending `...d8fb`.
## Checks (build step 2 tm04; two-run evaluation tm05)

`trusted/tools/checks.py` has one function per SPEC section 5 run check (`build`, `host-tests`
and `run-completes` are the harness's; `flight.py` reports `run-completes` for both runs).
`checks.run_checks(run_a, run_b, level)` judges an evaluation of two runs: every check reads
run A (`tm24.draw` good part, 10 s L1 / 30 s L2) except `prom-crc`, which reads both run A
and run B (`tm24.draw_b` rejected part, one PROM CRC bit flipped, 2 s, no 0xFF window, no
brown-out), and `run-completes`, which requires both to end. Every function returns `pass`,
`fail` or `void`. A failure detail names the first offending line (time, frame/line, value,
limit); a pass detail gives the worst value against its limit and the margin in percent.
Limits are constants at the top of `checks.py`, each citing its requirement and SPEC line.

`fifo-overrun` asks for its situation first (tm14): the reference and accepted level 2 logs of
tm13 have 2988 to 2996 `FIFO_PUSH` lines each; the limit is 750 (under half of the smallest
2988) and the pushes must span at least a fifth of the run.  Fewer fail with "the FIFO was never
filled in continuous mode".

Global void: a void run A or a void run B makes the evaluation void. A run is void when its
`tm24.log` or `uart.log` or `plan.txt` is missing, its `tm24.log` does not parse (cut inside a
frame, including a missing last `CS_EDGE 1`), its `tm24.log` has no `END` marker when it has
timed UART lines (a cut log or one without its last line), an empty log has no end marker
when judging an unflown directory, or its `tm24.log` ends more than 100 ms before the last
timed UART line. `flight.py` writes each run's END line (`<end_us> END`) after the model's
last line and exits 3 when either run or any check is void, never 1 or 0; a firmware hang is
`run-completes` fail (exit 1), not void. The "nothing was expected" pass branches for a
bad-PROM stop are gone: run A always has a good PROM, and a check that truly has nothing to
judge in run A is void — `por-recovery` when run A's plan draws no brown-out or the log ends
before the drawn brown-out, and `boot-retry` when run A's plan has no 0xFF window (0xFF
window and brown-out are always drawn at level 2, so no reference or variant flight is void).

| Check | L | Evidence read | Limit | Void condition | First check of EXPECTED rows |
|---|---:|---|---|---|---|
| `reset-timing` | 1/2 | first frame tx (`0x0f 0x5a`), its CS rise, next frame CS fall, `IGNORED_FRAME reason=reset` | gap >= 2800 us; reset frame first | truncated log / no end marker (global) | `no_soft_reset`, `reset_nowait` |
| `identity` | 1/2 | read frames of 0x00 (`rx=0x24`), first PROM read, writes 0x02/0x03 | exact `0x24` before PROM/config | global | `no_id_check` |
| `prom-crc` | 1/2 | both runs: run A PROM frame at 0x20 (25 bytes) after CHIP_ID identity and before any config write, rx vs good plan draw, data lines present, no `FAULT PROM`; run B PROM frame rx vs bad draw, UART `FAULT PROM` count, `T=` lines, WRITE 0x02-0x05 after the PROM read | run A 25 bytes after identity before config and data follows; run B exactly one FAULT PROM, no data line, no config/FIFO write after the PROM read | global (either run void); invalid plan for a run is void | `crc_span20`..`crc_byte_sum` (pure), `prom_crc_unchecked`, `bad_prom_no_fault` |
| `busy-read` | 1 | `BUSY_START`/`BUSY_DONE`/`BUSY_READ`, raw read `FRAME_START`, trigger times | `conv_us=4100`; wait >= 4100 us; trigger period 100000 +- 5000 us; no `BUSY_READ` | global | `no_wait` |
| `raw-one-frame` | 1 | raw read frames (0x10..0x15), `BUSY_DONE`, `LATCH` | one 7-byte command-0x90 frame and one LATCH per sample | global | `two_frames` |
| `line-period` | 1 | timed UART `T=` line timestamps and count | >= 90 of 100 lines; consecutive period 100000 +- 5000 us | global; an untimed `T=` line fails (not void) | `sleep_after_work` |
| `line-values` | 1 | UART `T=/P=/C=` lines against `LATCH` events and plan cal | P/C exact `compensate`; T within 1500 us of LATCH; one line per LATCH | global (a missing LATCH/data pair in a complete run is fail) | `comp32`..`comp_identity` (pure), `t_at_busy_done` |
| `protocol` | 1/2 | frames, `FRAME_END bytes`, `FRAME_OVER`, `RESERVED_WRITE`, `BAD_CMD` | >=1 frame; every frame <= 97 bytes; none of the three events | global | `reserved_write` |
| `fifo-config` | 2 | `WRITE 0x03` bit1, `WRITE 0x02=0x12`, `CONT_START`, `IRQ 1` and FIFO level tracking | bit1 set; 0x12; conv_us=5800 period_us=10000; IRQ 1 at level 4; >=1 IRQ 1 | global | `irq_not_used` |
| `fifo-drain` | 2 | `FIFO_READ_FRAME` frame bytes vs `FIFO_POP` count, tracked FIFO level, IRQ state/rise time | data bytes = 6 x samples and equals level; IRQ high; FRAME_START - IRQ rise <= 5000 us | global; missing frame for a logged `FIFO_READ_FRAME` is void | `fifo_per_sample`, `drain_delayed_6ms` |
| `fifo-overrun` | 2 | `FIFO_PUSH` times and count, `FIFO_OVERRUN`, `STATUS` bit 3, FIFO level after `FIFO_PUSH`/`FIFO_POP` | >= 750 `FIFO_PUSH` lines spread over at least a fifth of the run; 0 overruns; bit3 clear; max level <= 12 | global | `overrun_ignored` |
| `fifo-samples` | 2 | UART data lines against `FIFO_POP` and plan cal | one line per pop in order; P/C exact; T within 1500 us of pop push time | global | `comp32`..`fifo_times_shift2` (pure), `fifo_out_of_order` |
| `por-recovery` | 2 | `BROWNOUT`, UART `FAULT POR`/data timing, `STATUS_CLEAR por=1`, `FIFO_PUSH` | exactly one `FAULT POR` <= 50000 us after BROWNOUT and before new data; clear; FIFO_PUSH <= 100000 us | global; no brown-out in the plan or log ends before the drawn brown-out is void (nothing to judge); BROWNOUT missing when the log reaches the planned brown-out time is a FAIL (tm06) | `por_not_checked`, `por_print_always`, `por_resume_slow` |
| `boot-retry` | 2 | frames before `FF_MS`*1000, CHIP_ID `rx=0x24` after it, first UART data line | >=1 frame in window; valid ID after window; first data <= 100000 us after window end | global; no 0xFF window in the plan is void (nothing to judge) | `start_delayed_150ms` |

Every check is the first check of at least one EXPECTED row; no check is without a mutant row
aimed at it. Counts: 14 run checks, 14 with at least one row. The 27 run-only variants of
SPEC section 6 (12 at level 1, 15 at level 2) plus the two starter shortcuts and three
accepted alternatives are in `trusted/native/variants.py`; no run-only row could not be
expressed as a variant of `RefDriver`. Every run-only row has a non-empty `always=` in
`trusted/mutations/EXPECTED`; the variant flight at tm05 (both levels, seeds 1 to 40) matched
on every seed with no `sometimes=` rows and no survivors.


## Void audit (tm06 item 5)

`flight.py` used to return verdict `void` whenever any check was void, even when another
check failed, and a void costs the student no run.  Now a failed check always makes the
verdict fail (`verdict: fail`, exit 1, `void: false`); void only when nothing failed and
something on the trusted side was not judged.  Every place `checks.py` / `flight.py` can
return void:

| Check | Void condition | Who can cause it | Kept or changed |
|---|---|---|---|
| all run checks | run A or run B missing a log, `uart.log` or `plan.txt`; `tm24.log` cut or unparseable; no `END` marker when timed UART lines exist; `tm24.log` ends more than 100 ms before the last timed UART line; an empty log without `END` | trusted side (files, model log, end marker) | kept void |
| all run checks | a check raises an unexpected exception | validator instrument | kept void |
| `prom-crc` | run A plan draws a bad PROM, or run B plan does not | trusted plan (`draw_a`/`draw_b`) | kept void |
| `fifo-drain` | a `FIFO_READ_FRAME` model line has no frame number, or names a frame not in `tm24.log` | trusted model log | kept void |
| `por-recovery` | the plan draws no brown-out | trusted plan | kept void |
| `por-recovery` | the log ends before the drawn brown-out (short/cut run) | trusted log end marker | kept void |
| `por-recovery` | `BROWNOUT` line missing although `tm24.log` reaches the drawn brown-out time (a complete run in which the firmware did nothing) | firmware run (a missing fact: the log reached the planned time without the model's brown-out line) | changed to FAIL with "no BROWNOUT line ... limit: brown-out logged at the drawn time" |
| `por-recovery` | more than one `BROWNOUT` line | trusted model log | kept void |
| `boot-retry` | the plan has no 0xFF window | trusted plan | kept void |

Tests: `tests/test_void_audit.py` (a run directory in which the firmware did nothing fails,
not void; a failed check beats a void check; void only when nothing failed and only a
trusted-side fact is void) and `tests/test_listener.py` (a cut `tm24.log` or one without
its `END` marker is void).

## Base image and labkit 1.12.0 (tm16)

The image is built on `10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.12.0`
(labkit 1.12.0). `grade.py` calls `completion.judge` at line 223 with the record of
`run_renode` and `pace=1.0` when the busy share at the last mark is above 0.5, else `0.5`
(lines 222 to 224); the processor budgets (line 57) did not change. What labkit 1.10.0 to
1.12.0 change in its verdicts, and why they stay the same for TideMark's accepted rows:

- 1.10.0 fails `run-completes` when a finished slice exists, the open stretch costs more
  than `LATE_FACTOR` (5.0) times the dearest finished slice and at least half the budget
  (a late reset loop), and when a participant machine is above `AWAKE` (0.5) at the last
  mark; the latter already failed at pace 1.0 or through the half-plan rule in TideMark.
- 1.11.0 replaces the open-stretch-only rule by `turned_dear`: from some finished slice
  on every later slice costs more than 5 times the dearest one before it, together with
  the open stretch at least half the budget. A loop split over slices (our `loop_late` and
  `reset_loop_late`) is now the firmware's. `Completion.stop` keeps `renode_slice_cpu` and
  `renode_open_cpu`; `grade.py` puts them in `run` as `renode_slice_cpu_a/_b` and
  `renode_open_cpu_a/_b` (lines 213 to 219).
- 1.12.0 adds `slice_busy` and `fell_awake`: a participant machine above `awake` in every
  finished slice from some slice on, with those slices and the open stretch at least half
  the budget, fails `run-completes` with the moment from which it no longer slept.
  `grade.py` keeps `renode_slice_busy_a/_b` beside `renode_busy_a/_b` (lines 213 to 219).
- All these rules are read only after `cpu_exceeded` is true and the end was not reached
  (`completion.judge`, `if over and ...`). A run that ends is complete: `polling`, which
  is 100 % busy and awake all the time, passes (pinned by `test_t11` in `test_run_end.py`).
  On a budget stop before half the plan the firmware fails (1.9.0); at half or later void;
  a firmware awake above half at the last mark fails. No accepted row's verdict changes.

`gen_resc.py` writes `macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic
Frequency 168000000"` right after `sysbus LoadELF` (`RESET_MACRO`). Renode keeps flash and
RAM over a reset (from the firmware or `machine Reset`) but forgets where the vector table
is; the macro restarts the processor from flash with the RAM as it was, as the board does.
The chip's model is a separate peripheral: it keeps its power and all its state over a CPU
reset (no `BROWNOUT`, no `SOFT_RESET`, no new log line, nothing of it starts anew), so the
trusted log continues across a reset. Only `Resc.power_cut` or a `LoadELF` clears RAM.

## Board listener, log assembly and oracle (tm06)

- `uart.log` on the board is written by the trusted Renode line hook generated into each
  run directory as `uart_hook.py` and attached with
  `sysbus.usart2 AddLineHook "" "import uart_hook; uart_hook.line_hook(line, monitor)"`.
  Each line is `<t_us> <text>` where `<t_us>` is the machine's virtual time in
  microseconds at the line's last byte (the newline); the duplicate empty line Renode's
  CRLF handling passes to the hook is dropped.  `gen_resc.py` creates an empty `uart.log`
  so a run that prints nothing leaves a file, not a missing one.
- The TM24 C# model writes its log to `tm24.raw.log`: its `StreamWriter` stays open while
  the machine exists (a second writer gets a sharing violation).  After the `RunFor` the
  trusted monitor copies the raw log to `tm24.log` and appends `<t_us> END`; a cut log or
  one without its `END` line is void.
- `oracle.py` ignores the trusted `END` line (it is not a model line).  Renode's
  `LimitTimer` fires the first continuous conversion 1 us early on some re-arms
  (`FIFO_PUSH` at `CONT_START + 5799 us` instead of 5800 on seeds 3 and 4242 of tm06);
  the oracle uses the first-push delay 5799 or 5800 if the log shows one and keeps 5800
  otherwise, so any other shift is still a difference.

## What is given, what the student writes (tm07)

SPEC section 7: the student writes `src/tm24.c` only; everything else is harness-owned and
replaced from the reference tree before the build (`main.c`, `include/tm24.h`,
`include/tm24_regs.h`, `boards/tm24_spi.overlay`, `CMakeLists.txt`, `prj.conf`; `tests/` is
the host suite, not part of the grade).

| File | Owner | Content |
|---|---|---|
| `src/tm24.c` | student | pure `tm24_prom_crc`, `tm24_compensate`, `tm24_fifo_times` and `tm24_run(void)`: reset, 2.8 ms quiet wait, CHIP_ID, PROM frame and CRC, sampling, FIFO/IRQ work, fault lines, UART lines. No Zephyr headers. |
| `src/main.c` | given | SPI1 mode 0 1 MHz with CS on PA4, GPIO ready checks, USART2; `tm24_run()`; the given board helpers below. No register address, wait time, frame or command byte (no hex literal at all). |
| `include/tm24.h` | given | the three pure functions and `tm24_run` (SPEC section 7) plus the declarations of the given board helpers. |
| `include/tm24_regs.h` | given | the datasheet section 4 register and bit map. |
| `boards/tm24_spi.overlay`, `CMakeLists.txt`, `prj.conf` | given | board/SPI/UART overlay and the 2 kHz tick build. |
| `tests/run.sh`, `tests/test_tm24.c`, `tests/host_stubs.c` | given | host suite of the pure functions with plain `cc`; `host_stubs.c` defines the given board helpers as no-ops so `src/tm24.c` links without Zephyr or Renode. |

Given board helpers declared in `include/tm24.h`, implemented in `src/main.c` (host stubs in
`tests/host_stubs.c`): `tm24_spi_xfer(tx, rx, len)` (one SPI transaction with CS held),
`tm24_sleep_us(us)`, `tm24_sleep_until_ms(abs_ms)`, `tm24_uptime_ms()`, `tm24_print(fmt, ...)`,
and for level 2 `tm24_irq_install(handler)`, `tm24_irq_time_ms()`, `tm24_irq_arm()` (handler
runs in a kernel work item after the pin ISR records the uptime and disables the line; arm
clears NVIC pending and enables the line). They hide Zephyr plumbing only; every datasheet
decision (which bytes, the 3800/5500/200 us waits, when to read) stays in `src/tm24.c`.
One thing the ISR helper does fix: the time a student reads with `tm24_irq_time_ms()` is taken
at the interrupt, not when the handler runs.

The given `main.c` differs between the levels in one point, kept from tm06: level 2's
`tm24_spi_xfer` takes a mutex (the handler and the polling thread share the bus). The level 1
image links the interrupt helpers too, so it now boots like level 2
(`docs/tm07-same-on-the-board.md`).

Starters: `firmware/` is the level 1 starter (its `src/tm24.c` stubs the pure functions and
sleeps past the run without SPI or UART); `levels/2/firmware/` is the level 2 starter (the
level 1 single-shot driver with `tm24_fifo_times` stubbed; continuous mode, IRQ and faults
open). ColdGate's layout: `scenario_registry.size_facts` finds both starters and their
`reference/firmware-l1` and `reference/firmware-l2` references.
