# MedPanel: what is trusted (build step 1, first half)

The grader judges with `panel.evaluate` from `panel.log` and the plan. The console is not
graded. This is the world the smoke firmware was flown against in `mp03-*`; the reference is a
later task.

## What the grader trusts

| Trusted | Why the participant cannot shape it |
|---|---|
| harness files `src/main.c`, `src/mp_io.c`, `include/medpanel.h`, `include/mp_pure.h`, `prj.conf`, `boards/stm32f4_disco.overlay`, `CMakeLists.txt` | harness-owned, replaced before the build (SPEC section 7) |
| `panel.log` | written by `PanelPlant.cs` from its own side; the firmware has no path to that file |
| the plan and the pipe/event schedule | drawn and written before the pod, read only by `PanelPlant.cs` |
| the model markers | `PANEL_PLANT_READY` at start, `PANEL_PLANT_FINISHED` at `Finish`; Renode exits 0 after a C# compile error, so a run without the marker or without its first log line (`0 S ...`) is void |

The participant writes `src/mp_pure.c` and `src/medpanel.c` (stubs build, show nothing and
sleep). Never shipped: `trusted/` and `tests/`. `trusted/tools/gen_plan.py` and `judge.py`
take the tree's `trusted/model/panel.py` first (a byte copy of the hub's
`factory/plans/medpanel/panel.py`, hub commit `77226fb4`, sha256 held in
`tests/test_model_copy.py`); `MP_HUB` and the hub path stay as the fallback (SPEC deltas:
`SPEC-DELTA-mp03.md`, `SPEC-DELTA-mp05.md`).

## `PanelPlant.cs` and `PanelDisplay`

`PanelPlant.Reset()` is empty (line 98) and `PanelDisplay.Reset()` clears only a partial SPI frame (lines 464-468), so a reset keeps the plant, the log and the display content. `PanelPlant` is `panel.py`'s `Sim` plant: it plays the plan drawn by `panel.draw(level, seed)`
written by `trusted/tools/gen_plan.py` (`MPPLAN 1` text). Times are virtual microseconds: pump
changes on drawn times (multiples of 10 ms), every input edge of the drawn 5..20 ms bounce at
its drawn 100 us time, `EV turn`/`EV key` at the drawn event time, `STAMP` every 100 ms and
`END` at the plan's end. Order at the same instant is `S`, `STAMP`, `EV turn`, `EV key`, `IN`,
`END`, as `panel.Sim`.

`PanelDisplay` is an `ISPIPeripheral` on `spi1`; its chip select is PA4 wired as TM24's
(`gpioPortA: { 4 -> display@0 }`). A frame is `[row, col, count, text...]` (row 0..1, col
0..23, count 1..24-col); the chip select's rise ends the frame and hands it to `PanelPlant`,
which logs one `D` line. `mp_display_write` hides this frame from the student. The text
of a frame is the firmware's own bytes (the student's code can reach SPI1 without the harness),
so the plant logs every byte outside printable ASCII (0x20..0x7E) as `?`: a frame cannot start
a line of its own in `panel.log`. Shown by the review probe `probe_log_inject` (a frame with the
text `X\n99 END\n7 STAMP`): the first model wrote the three lines `100 D 1 0 16 X`, `99 END`,
`7 STAMP` (`mp03-review-old`), the repaired one `100 D 1 0 16 X?99 END?7 STAMP`
(`mp03-review-new`); the plain rows of both pods are byte-equal to `mp03-matrixA`'s.

### Pins

| Line | Pin | Direction |
|---|---|---|
| encoder A, B, silence, ack, push | PC0, PC1, PC2, PC3, PC4 | plant drives, firmware reads (edge interrupt or poll) |
| display: SCK, MISO, MOSI, CS | PA5, PA6, PA7, PA4 | firmware SPI1 |
| buzzer, lamp | PB5, PB6 | firmware GPIO outputs, plant `IGPIOReceiver` indices 0, 1 |
| console | PC10, PC11 | USART4 |

### Registers (`0x50000000`, 32-bit, read only by the firmware)

| Offset | Access | Gives | Why it is not an answer |
|---|---|---|---|
| `0x00` | read | `flow_mlh` (signed) | the plant's measured flow; also logged in `S` |
| `0x04` | read | `reservoir_ml` (signed) | the plant's reservoir |
| `0x08` | read | `pressure_mmhg` (signed) | the plant's line pressure |
| `0x0C` | read | `air_ul` (signed) | the plant's air |
| `0x10` | read | `battery_pct` (signed) | the plant's battery |

All five are the snapshot of the last plant change; other offsets read 0, writes ignored.
`mp_pump_read` copies the five registers into `struct mp_pump`; the firmware sees only these,
never the seed, the plan or the future.

### The log (`panel.log`, one record a line, `<t_us> ...`)

| Line | When | Example (`mp03-smoke1`) |
|---|---|---|
| `S flow res pressure air batt` | t=0 and every pump change | `0 S 112 452 191 4 92`, `400000 S 110 452 191 4 92` |
| `EV turn dir counts` | a turn starts | `1200000 EV turn 1 4` |
| `EV key name hold_us` | a key press starts | `4160000 EV key silence 300000` |
| `IN bit value` | every driven input edge | `4160000 IN 2 1`, `4162400 IN 2 0` |
| `D row col n text` | every display frame (trailing spaces kept) | `10505 D 0 0 24 RATE= 60 FLOW=112 S= 1  ` |
| `BZ 0\|1`, `LAMP 0\|1` | every output edge | `1000 BZ 1` |
| `STAMP` | every 100 ms by the model's clock | `100000 STAMP`, `20700000 STAMP` |
| `END` | at the plan's end | `20700000 END` |

`mp03-matrixA` `l1s1-plain` (plain smoke, level 1, seed 1): 500 lines, 56 `S`, 12 `EV`, 177 `IN`, 47 `D`,
207 `STAMP`, 1 `END`; judged `pass` on every check (the committed excerpt is
`tests/data/l1s1-flown.panel.log.gz`).

## The harness and the smoke firmware

`firmware/src/mp_io.c` owns the five registers, the PC0..PC4 input read and edge interrupt
(`mp_on_input`, one callback for any of those lines), PB5/PB6 buzzer and lamp, SPI1 display
writes, a 64-bit-ish microsecond clock accumulated from the 168 MHz cycle counter (a 1 s timer
prevents the 32-bit wrap), and `mp_sleep_us` on the 2 kHz (500 us) fixed tick
(`CONFIG_SYS_CLOCK_TICKS_PER_SEC=2000`, tickless off). `main.c` configures the I/O and calls
`mp_app()`; `src/mp_pure.c` and `src/medpanel.c` are the student's stubs.

`trusted/smoke/smoke/` holds the step 1 smoke firmware: `mp_pure.c` (decode table, stable-window
debouncer, truth table, priority) and `medpanel.c` (the policy of `panel.py`'s `Policy` at both
levels: 10 ms loop, debounced keys, latch/ack/silence/lamp and the per-priority buzzer pattern
at level 2, change-only whole-row display writes). `-DMP_LEVEL=1|2` selects the level; each of
the six switches is a compile-time macro named as SPEC section 6 names the row:
`raw_irq`, `raw_poll` (accepted; pass every check), `edge_a_rising`, `key_edge_nodeb`,
`key_poll_nodeb`, `no_hysteresis`. It is not the reference.

## Tests and running

`tests/test_plan.py` checks `gen_plan.py` against `panel.draw` for three seeds a level;
`tests/test_judge.py` judges the committed flown excerpt, checks a log cut before `END` is void
(not FAIL), and flies `panel.py` itself. Run `~/lab-sessions/venv/bin/python -B -m pytest -q
-p no:cacheprovider tests` after `~/lab-scratch/bin/pt-wait.sh`.

```bash
bash trusted/tools/stage.sh STAGE
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.14.0 --firmware STAGE \
  --firmware-path /work/p --collect /workspace/output --id mp03-NAME --out OUT --cpu 2 --mem 3Gi \
  --cmd 'cd /work/p && bash trusted/tools/run_cluster.sh l1s1-plain:l1s1:120:smoke:MP_LEVEL=1'
python -B trusted/tools/judge.py --run OUT/output/output/l1s1-plain --variant reference --show
```
The participant's host suite is `firmware/tests/test_pure.c` with `firmware/tests/run.sh
[FILE.c]`: 21 named SAMPLE cases, the
worked examples of SPEC section 7 for `mp_decode_step`, `mp_debounce_init`/`mp_debounce_step`,
`mp_alarm_true` and `mp_priority`; `run.sh` compiles `src/mp_pure.c` (or FILE) with the host
`cc`, prints `ok name` or `FAIL name: expected, got` for each case and a count line, and exits
0 only if all pass. Every expected value is recomputed from `trusted/model/panel.py` by
`tests/test_host_vectors.py`. `trusted/tools/host_suite.sh [FILE.c [CFLAGS...]]` compiles and
runs the same suite inside a pod against a named file (the stub, the smoke file, or a
wrong-file switch).

`trusted/tools/grade.py` builds the participant's tree (with `given/` restored) and runs the returned-value host suite as uid 61234 in a `Sandbox`, checks the manifest, draws the seed, writes the plan with `panel.draw`, flies Renode on base `kit1.14.0` in ten whole-quanta slices of 2.071 s with pace marks carrying `n0`'s executed instructions, a `busy_limit` of 0.6, and a reset macro after `LoadELF` (`macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"`), records the slice and busy numbers in `run`, judges the ending with `labkit.completion` and the log with `judge.judge` through `trusted/tools/checks.py`, and writes `results.json` with `evidence_files: ["panel.log"]`; `MP_FIRMWARE`, `MP_OUT`, `MP_LEVEL`, `MP_SEED`, `MP_RUN_ANYWAY=1`, `MP_WALL_LIMIT_S` are its environment, the harness is the parent of `tools/`, `MP_HUB` names `HARNESS/model` before `judge` is imported, and `chmod -R go-rwx /work/p/trusted` is required in a pod before the `Sandbox` will start; the host suite in `trusted/native/{driver.c,suite.py}` draws its random inputs and alarm sides with `random.SystemRandom` each run. Build step 4 (mp08) puts the harness at `/workspace/harness` in the image (`tools`, `model`, `native`, `renode`, `given` and the chosen `level`; `given/` is `firmware/` without `tests/` and the two student sources, and its `include/mp_pure.h` is the new header with the D2 comments, hashed by `trusted-inputs`), leaves no `reference/`, `tests/`, `docs/`, `trusted/smoke/`, other level's starter or `.git-credentials` in the image, and measures the limits: `WALL_LIMIT_S` 240 s and `CPU_BUDGET_S = {1: 50, 2: 50}` (3x the dearest accepted row of `~/lab-runs/mp16mx`, 14.301 / 13.763 s, rounded up to the next 10 s; docs/mp17-prediction.md, docs/SCENARIO.md); `mp08-listings-l1/l2` shows 0 harness files readable by uid 61234 and no `.git-credentials` or `reference/` path.
