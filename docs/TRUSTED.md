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
| PWM duty: TIM4 CH1, CCR1 / (ARR + 1) in thousandths, clamped to 0..950 | PD12 |
| enable, high = on | PE0 (overlay `enable-gpios = <&gpioe 0 GPIO_ACTIVE_HIGH>`), `gpioPortE@0 -> plant@0` |
| status word (not judged) | 0x50000000 offset 0x00; any other register write is BADWRITE and ignored |
| console | UART4 PC10/PC11 |

The three ADC values are quantised and fed when the firmware writes CR2 SWSTART (bit 30),
not from a per-channel FIFO that lags. Duty and enable changes are taken in the hook; the
change holds from the next 20 us step on. A write to a register the firmware must not write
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
   sets duty and enable to 0, and leaves the plant's state untouched.

## Log and script

`solar.log`: `MODEL <level> <panel>`, `EV <ms> <name> <0|1>`, `OUT <us> <en> <dz>`,
`BIN <ms> <e_panel> <e_mpp> <vb> <soft> <hard>` (3000 lines), `STAMP <ms>` (300), `END 30000`.
A run without `MODEL` or `END` is void (Renode exits 0 after a C# compile error).

[`gen_resc.py`](../trusted/tools/gen_resc.py): `adc1` added at 0x40012000; `fsmcBank1`,
`rom1`, `rom2` unregistered after the platform; `macro reset "sysbus.cpu VectorTableOffset
0x08000000; sysbus.nvic Frequency 168000000"` right after `LoadELF`; quantum 100 us, serial
execution, advance immediately; one `emulation RunFor "00:00:30.100000"` (whole 100 us
quanta, 30 s and 100 ms for the model to close its log).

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
wake-ups, 2 the same with two ADC reads).

## D7 rows of build step 1

Policy: level 1 `reference`, `slowest_speed`, `silent`, `fixed_duty`, `no_charge_limit`,
`off_at_limit_for_good`; level 2 `reference`, `sweep_when_steady`, `silent`,
`sweep_upper_half`, `no_battery_protection`, `duty_zero_enable_left`, `restart_at_once`.
The smoke `silent` row is `designs.c` with `track = T_SILENT`; the starter stubs under
`firmware/src/` build and do nothing.
