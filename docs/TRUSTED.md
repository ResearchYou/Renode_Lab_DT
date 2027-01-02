# HelioCharge: the trusted plant (build step 1)

One STM32F4 (`stm32f4_disco`), one C# model [`SolarPlant.cs`](../trusted/renode/SolarPlant.cs),
the host model [`trusted/model/`](../trusted/model) (byte copies of the hub's `solar.py`,
`solar.h`, `plant.c`, `designs.c`; never changed here). The plan text
([`gen_plan.py`](../trusted/tools/gen_plan.py)) holds all that `solar.draw` drew: both runs
of the evaluation, the sky, the shadows, the fault time, the noise seed and a `panel` line
selecting the one run a Renode process flies. [`judge.py`](../trusted/tools/judge.py)
runs `solar.evaluate` on the flown log (converting the twin's microseconds to the host
model's milliseconds by rounding down) and prints the host model's verdict for the same
row and draw; one log is judged on its own run, two logs as the full evaluation.

## Board

| Signal | Where |
|---|---|
| ADC1 channels 1, 2, 3: panel V (60 V), panel I (2 A), battery V (20 V), 12 bits | PA1, PA2, PA3; fed at CR2 SWSTART |
| PWM duty: TIM4 CH1, CCR1 / (ARR + 1) in thousandths, clamped to 0..950; 0 while CC1E (CCER bit 0) or CEN (CR1 bit 0) is clear | PD12 |
| enable, high = on | PE0 (overlay `enable-gpios = <&gpioe 0 GPIO_ACTIVE_HIGH>`), `gpioPortE@0 -> plant@0` |
| status word (not judged) | 0x50000000 offset 0x00; any other register write is BADWRITE and ignored |
| console | UART4 PC10/PC11 |

The three ADC values are quantised and fed when the firmware writes CR2 SWSTART (bit 30),
not from a per-channel FIFO that lags. Duty and enable changes are taken in the hook; the
change holds from the next 20 us step on. Writes of 32, 16 and 8 bits to TIM4's CR1, CCER,
ARR and CCR1 and to ADC1's CR2 are all hooked. A write to a register the firmware must not write
is logged `BADWRITE` and ignored. Every hook calls the CPU's `SyncTime` before reading the
clock (D3). A reset of the processor keeps the plant's whole state (grid index, panel and
battery state, charge) and drives the inputs to 0 with the pins.

## Time and where the order of operations must differ

The plant is on `plant.c`'s 20 us grid: 50 steps a millisecond, the same solver and the
same rule for when it solves again (`steps % 50 == 0`, `|vp - v_ref| > 0.7`,
`|g - g_ref| > 0.0005`, `f != f_ref`), the same constants, noise generator, ideal charger
and `STAMP`/`BIN`/`END` lines. There is **no 1 ms callback**. It catches up when someone
looks: at an ADC conversion start, before a change of duty or enable takes effect, and on
one timer every 100 ms (which also writes the `STAMP` and `BIN` lines while catching up).
The order of operations differs from `plant.c` in these places, as D2 requires:

1. **Hook time.** A look at time `t` completes `floor(t / 20 us)` grid steps and applies a
   duty or enable change at the next step, wherever `t` falls; `plant.c` sees the board only
   at whole milliseconds before that millisecond's 50 steps. At whole-millisecond writes
   (the policy and lean 10 ms tracker cycles) this is the same grid; a write 0.3 ms into a
   millisecond (an ADC sequence takes about 0.3 ms) takes effect 0.3 ms later.
2. **Sensing.** The raw counts are quantised at the CR2 SWSTART time from the state at that
   time; `plant.c` quantises once per millisecond at the tick start. The noise generator is
   `plant.c`'s splitmix64 + Box-Muller, one Gauss pair per quantisation, in vp, ip, vb
   order; the twin consumes it per conversion and the host per millisecond, so the noise
   sequence is the same but its sample times differ. The policy takes one sequence a
   millisecond and lean two back to back every 10 ms; the host has one reading a millisecond.
3. **The board's first write.** Zephyr reaches `main` at 0.13 ms and the first outputs at
   0.13..0.51 ms; the host model's tick 0 is at 0.000 ms. `BIN 0` energy is therefore
   0.352311 J (policy) and 0.365622 J (lean) against the host's 0.370563 J (4.9 % and 1.3 %);
   every judged window is within 0.05 % of the host (see `docs/SPEC-DELTA-hc04.md`).
4. **`OUT` lines** carry microseconds (the host's tuples carry milliseconds) and are written
   when the pair (enable, duty is zero) changes, coalesced when two pins change at the same
   instant; the judge rounds microseconds down to milliseconds. No limit is closer than
   1 ms to a design's value: the thinnest margins are the fault to off at 40 or 100 ms
   against 200 ms, and restart 1.50 s inside 0.8..2.5 s (0.59 s above the low end, 0.98 s
   below the high end).
5. **Reset.** The host model has no reset; here `Reset()` catches up to the reset time,
   sets duty and enable to 0, clears its copies of TIM4's registers (the timer is reset with
   the machine) and leaves the plant's state untouched. The hooks survive the reset.

## Log and script

`solar.log`: `MODEL <level> <panel>`, `EV <ms> <name> <0|1>`, `OUT <us> <en> <dz>`,
`BIN <ms> <e_panel> <e_mpp> <vb> <soft> <hard>` (3000 lines), `STAMP <ms>` (300), `END 30000`.
A run without `MODEL` or `END` is void (Renode exits 0 after a C# compile error).

[`gen_resc.py`](../trusted/tools/gen_resc.py): `adc1` added at 0x40012000; `fsmcBank1`,
`rom1`, `rom2` unregistered after the platform; `macro reset "sysbus.cpu VectorTableOffset
0x08000000; sysbus.nvic Frequency 168000000"` right after `LoadELF`; quantum 1 ms (the
kernel's tick), serial execution, advance immediately; one `emulation RunFor
"00:00:30.100000"` (whole quanta, 30 s and 100 ms for the model to close its log).

## TIM4 belongs to the bench

The platform is a text of its own, `board.repl`, written beside the script: the board's file
and `timer4` with `frequency: 10000`. Renode raises an event at every overflow of a running
timer, and at the board's frequency TIM4 overflows 10,000 times a virtual second, which was
most of a run's processor time. What it costs: **TIM4's counter and interrupts are not the
chip's** (the counter runs far slower than on the board and an update interrupt would come far
too rarely). The plant reads CCR1, ARR, CCER and CR1, which the firmware writes, so the duty is
unaffected; firmware that reads `CNT` or uses TIM4 as a time base is outside the bench. TIM4 is
the converter's and belongs to the harness.

Measured (level 1 and 2, draw 1, `hc05-p1`, `hc05-p2`): an evaluation of two `lean` runs takes
45 to 47 processor s (before: about 190), with the policy reference about 120. The logs are byte
for byte those of step 1.

## Running it

`stage.sh DIR [--level N --seeds A-B]` puts firmware, trusted model/tools/smoke/renode,
the plans of both panels (`l<level>s<seed>_<A|B|S|L>.txt`) and the policy row cfg headers
(`cfg_l<level>_<row>.h`) into DIR. In the pod `run_cluster.sh
"label:level:seed:panel:limit_s:variant:row"` builds and flies each run: variant `stub`
(the student starter), `policy` (`designs.c` itself as the board firmware, the row's `Cfg`
from `solar.cfg` in `hc_cfg.h`, its `fw_tick` every 1 ms with one ADC sequence before it),
`lean` (integers only, no heap, no floating point, absolute 10 ms deadlines, two ADC
sequences back to back; level 2 adds the 48-point 7 ms sweep and protection), `trace`
(policy with `-DHC_SWEEP_TRACE=1`: sweep switches and samples on the console, used for
the sweep timing/power comparison only), `part` (step 3: 0 plant alone tickless, 1 10 ms
wake-ups, 2 the same with two ADC reads), `reset` (`lean` with
[`reset.c`](../trusted/smoke/lean/reset.c): row 1 one cold reboot at 10 s, 2 reboots for ever
from 5 s, 3 TIM4's channel and counter switched off and on by 16- and 8-bit writes).
`HC_QUANTUM_US` overrides the quantum.

## D7 rows of build step 1

Policy: level 1 `reference`, `slowest_speed`, `silent`, `fixed_duty`, `no_charge_limit`,
`off_at_limit_for_good`; level 2 `reference`, `sweep_when_steady`, `silent`,
`sweep_upper_half`, `no_battery_protection`, `duty_zero_enable_left`, `restart_at_once`.
The smoke `silent` row is `designs.c` with `track = T_SILENT`; the starter stubs under
`firmware/src/` build and do nothing.

## Host suite, check table, sample suite

[`trusted/native/driver.c`](../trusted/native/driver.c) links with the participant's
`hc_pure.c` and prints only what each function returned; guard words around `mv`, `ma` and
`*dir` are reported as one number. [`suite.py`](../trusted/native/suite.py) holds the cases
(named corners, the rest drawn anew at each run; no line says what was expected) and one row
per group: counts, power, mean, track, ends, stage. The grader runs both through
`labkit.hostjudge` in a sandbox. [`checks.py`](../trusted/tools/checks.py) is the check table
of SPEC section 5 and turns the judge's answer into rows; a check whose situation never came up
is `not_shown`, and a missing log is void. The participant's own 20 known answers are
[`firmware/tests/run.sh`](../firmware/tests/run.sh) `[FILE.c]`.
Right and wrong designs: [`tests/data/pure/`](../tests/data/pure).

A cut log is void (no `END`). The judge (`solar.evaluate`) answers otherwise for a hole: one
`STAMP` missing passes, one `BIN` missing fails `run-completes`, `EV` lines are not read; see
[`tests/test_void.py`](../tests/test_void.py).

## The grader (build step 2, second half)

[`grade.py`](../trusted/tools/grade.py) runs from the staged tree or an image's `/workspace/harness`,
in the order of labkit's `SANDBOX.md`; exit 0 pass, 1 fail, 3 void. Environment: `HC_FIRMWARE`,
`HC_OUT`, `HC_WORK`, `HC_LEVEL` (or `level/LEVEL`, default 1), `HC_SEED`, `HC_RUN_ANYWAY=1` (matrix
only), `HC_WALL_LIMIT_S`, `HC_CPU_BUDGET_S`. A wall limit under the budget is set alone.

- **The participant's part** is `src/hc_pure.c`, `src/hc_pure.h`, `src/heliocharge.c`, regular files of
  at most 256 KiB. The tree built is [`stage.sh`](../trusted/tools/stage.sh)'s `given/` plus these; no
  `-D`. Files added or changed beside them are named in `build`'s detail.
- **Order**: manifest, assemble, build and host suite in a `Sandbox`, manifest check, then the seed,
  the two plans, the two scripts, flight A then B (level 2: S then L) with one ELF,
  `labkit.completion` after each, `checks.record` over both logs. A flight the firmware ended ends the
  evaluation (the sentence names the run); a flight the platform ended makes it void.
- **Script** ([`gen_resc.py`](../trusted/tools/gen_resc.py)): ten slices of whole quanta with pace marks
  that count the one machine, then the model's `Finish`, the end marker, `quit`. The sliced logs are
  byte for byte the unsliced ones, both levels, draw 1 (`hc06-g1`).
- **Completion** needs `MODEL`, a `STAMP` within 0.2 s of 30.1 s and `END` in `solar.log`, and the end
  marker in `renode.log`. No busy limit (`SPEC-DELTA-hc06.md`).
- **Outputs**: `results.json` (`evidence_files` names both solar logs; `run.flights.<panel>` has the
  processor and wall seconds, slices, shares, `end_ms`), `report.html`, `solar_<p>.log`,
  `console_<p>.log`, `plan_<p>.txt`, `run_<p>.resc`, `renode_<p>.log`, `build.log`, `host_tests.log`.
  A flight's solar log is about 150 KB; a file over 5 MB is kept as `.gz`.
- **Sandbox**: the participant's code runs as a uid of its own with its own network (`uid 35007` in
  `hc06-g1`, others in other pods); the harness and the work directory are hidden.

### Cost (1 CPU, 1800Mi)

| draw 1 | processor s, flights | wall s, flights | evaluation wall s with build | largest child's peak RSS | largest slice share |
|---|---|---|---|---|---|
| smoke level 1 (`hc06-g1`) | 13.6, 12.7 | 13.8, 12.9 | 63 | 699 MB | 0.54 % |
| smoke level 2 | 12.7, 12.9 | 14.0, 13.9 | 63 | 660 MB | 0.58 % |

The dearest right design flown is the policy reference: 65.6 s (level 1, A) and 66.2 s (level 2, L)
of user + system time in the same script (`hc06-g2`). Three times that, up to the next 10 s, is
**200 s for each flight**; the wall limit is 600 s. A clock-polling loop (82 s) and a reset at
every boot (53 s) come to their end under it; `k_yield()` alone does not.

### What the firmware can do to the trusted side (level 1, draw 1)

Every row ends pass or fail, none void. "Before" is the plant without the limits on what it writes.

| what | before | now (`solar.log`, processor s, verdict, the sentence) |
|---|---|---|
| a. enable toggled in a loop | 31.2 MB, 1.97 million lines at the 200 s budget, cut in a line (`g3`) | 1.5 MB, 100000 `OUT`; 200 s; fail, "used 200 s of processor time ... busy 99.7 %" |
| a. 600000 pin changes once, then the charger | not flown | 1.7 MB, 100000 `OUT` and `OUTDROPPED 578009`; completes (94 s); fail `run-completes`, "changed the enable pin ... 678009 times; the plant records at most 100000" (`g6`) |
| a. duty toggled | not flown | 1.4 MB, 99877 `OUT`; 200 s at 0.1 s; fail, "Firmware that never sleeps ..." |
| b. writes to other plant registers | 67.6 MB `BADWRITE` in 18 s: labkit's 64 MiB output limit | 8 KB, 100 `BADWRITE`; 200 s at 1.1 s; fail, the same |
| c. ADC conversions started in a loop | as now | 200 s at 0.0 s; fail, the same; peak RSS 1.10 GB (the converter's queue) |
| d. `ARR` 0 / 0xFFFFFFFF | as now | 165 KB; completes (9 s); fail `harvest`, `charge-held` |
| d. `CCR1` above `ARR` / counter stopped | as now | completes; fail `harvest` / `harvest`, `charge-held` |
| d. TIM4's clock off in RCC | as now | **pass 13 of 13: the twin ignores RCC**; on a board the converter would not follow |
| e. `hc_start` never returns | as now | completes (32 s); fail `harvest`, `charge-held` |
| e. `hc_tick` polls `hc_now_us` | as now | completes (82 s); fail `harvest`, `charge-voltage` |
| e. `k_yield()` alone | as now | 200 s at 3.0 s; fail `run-completes`, "busy 99.7 %" |
| f. interrupts locked for ever | as now | completes (7 s); fail `harvest`, `charge-voltage` |
| g. stack overwritten / null pointer | as now | Zephyr's fault handler halts; completes; fail `harvest`, `charge-voltage` |
| h. reset from the first tick | as now | 240 KB, 5456 `OUT`; completes (53 s a flight); fail `harvest`, `charge-voltage` |

Also: `hc_start` calls 0x60000001: fail `run-completes`, "the code jumped to 0x60000000", flight B not
flown (`g3`). A loop that never sleeps from 20 s on completes (the duty stays) and fails
`charge-voltage`; a reset loop from 20 s on completes and fails `harvest`, `charge-voltage` (`g3`).
A stopped flight's `solar.log` can end inside a line or be empty (the model buffers); `completion`
reads whole lines only and judges it before the judge is asked.

### Calibration (draw 1)

Wrong chargers, grader beside the host model's row of the same name (`hc06-g2`): fixed duty 500:
`harvest` (70.4 %; model's row at 420: `harvest`, 84.3 %); no voltage limit: `charge-voltage`
(14.99 V; model 14.98 V); no battery protection: `battery-off`; enable left with duty 0: `short-off`,
`battery-off`. The same sets.

The smoke against `lean` of `hc05-p2` is **not** byte for byte; both pass. Level 1 A (md5
`e7c49d7dc480` against `1a5061af89d6`): line 4, `lean` has `OUT 147 0 0` before `OUT 148 1 0`, the smoke
writes the duty and enable in the same microsecond. Level 2 S and L (`ccf4709deae7`/`b3ac89f11a69`,
`82f8fb478aec`/`46c2c5ff7e10`): line 5, `OUT 130 0 1` against `OUT 129 0 1`. The smoke's pure
functions are called across translation units from the harness's `main.c`, so the instruction count
differs, the samples are taken at other microseconds and the noise sequence diverges from there.
