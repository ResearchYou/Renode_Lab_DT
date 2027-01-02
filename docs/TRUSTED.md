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
