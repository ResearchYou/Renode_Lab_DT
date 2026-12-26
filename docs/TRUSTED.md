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
copy with the hub file byte for byte). `draw(seed, level)` is `tm24.draw(seed)` plus the level
rules of SPEC section 4: at level 1 `FF_MS 0` and `BROWNOUT_US -1`; at level 2 the drawn
20..200 ms 0xFF window and 8..22 s brown-out. Forced faults (`--force-prom-bad`,
`--force-ff-ms N`, `--brownout-us U`) override them for the fault runs.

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
  --elf /tmp/b/zephyr/zephyr.elf --out /workspace/output/l1-s1
timeout 300 renode --disable-xwt --console -e "include @/workspace/output/l1-s1/run.resc"
python3 /work/p/trusted/tools/oracle.py --log .../tm24.log --plan .../plan.txt
python3 /work/p/trusted/tools/measure.py /workspace/output/l1-s1
```

`bash trusted/tools/run_cluster.sh main` does the builds and all step-1 runs in one pod.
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