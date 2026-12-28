# mt03 prediction (written before any pod)

Made at 10:45 on 28 Dec, from SPEC.md and its host-model tables only. No pod has run.

## Q1 (the first risk)

Predicted from the host reference margins (SPEC "Margins"): worst peak 6.24 A base 1, 6.112 A
base 50001, so the twin's worst peak over 40 seeds: about 6.2 / 6.4 A (least/median/most,
margin 29 %..31 % under R6 9.0 A). Worst 100 ms window: about 9.8 / 12 / 15 ms (margin 25 %..51 %
under R7 20 ms). Prediction: every seed stays at least 25 % inside both limits; the smaller margin
is the peak, about 28..31 %; if an outlier falls short it is most likely a level 2 seed on the
heavy start or the raise under load (peak, base 50001). The host model aims at 2.8 A with
(target - mA)/20 each ms; predicted verdict: serves.

## Q2 (one wrong switch)

Plain smoke firmware: passes every check at both levels on both sides (twin and model), seeds 1..5.
Predicted failed checks (first in SPEC section 5 order first), same on twin and model:

| Variant | L | Failed checks (predicted) | Seeds that differ |
|---|---|---|---|
| `commutation_polled_1ms` | 1 | `commutation` (also `speed-band`) | none expected |
| `count_per_1ms_window` | 1 | `speed-band` (also `overshoot` on some) | overshoot may be seed-dependent |
| `bridge_on_after_stop` | 1 | `stop` | none |
| `limit_ignored` | 2 | `peak-current` (also `over-current-time`) | none |
| `stall_never_seen` | 2 | `stall-trip` (also `restart`) | none |
| `hall_fault_only_as_stall` | 2 | `hall-trip` (also `restart`) | none |
| `trip_not_latched` | 2 | `stall-trip` (also `hall-trip`, `restart`) | none |
| `antiwindup_duty_only` | 2 | `overshoot` on most seeds; pass on about 1 of 20 (so pass expected on at most one of seeds 1..5) | expected |

No check outside SPEC section 6 for the row predicted. Any difference between twin and model in the
first log line is expected to be timing jitter of a Hall edge or tick, not a side wrong against
section 2.

## Q3 (constants of section 9 "Assumed, step 1 measures")

| Constant | Model | Predicted measured (bound) |
|---|---|---|
| `O 1` to the handler's `B` | 5 us | 2..20 us, median about 5 us (EXTI on PB8, same path as a Hall edge: 3/5/11 us) |
| reset to firmware's first wait | 200 us | 50..2000 us (Zephyr boot to the first kernel wait) |
| duty outside 0..1000 via `sc_bridge` | refused | refused: no new `B` line, bridge unchanged (predicted all 3 cases: -1, 1001, 5000) |
| 8-bit write to TIM1 CCR | not through layer | seen: hook fires and the model updates the compare value / logs `B` |
| 16-bit write to TIM1 CCR | not through layer | seen, same as 8-bit (value zero-extended) |
| 8/16-bit write to GPIOD ODR | not through layer | seen on ODR offset as the written 16-bit value; 8-bit sets low bits and can enable EN0..2; logged `B` if the mask/duty changes |

## Q4 (load, instructions / (virtual s * PerformanceInMips), limit 0.50)

| Firmware | Load predicted |
|---|---|
| plain smoke, level 1 | 0.03..0.08 (about 0.05) |
| plain smoke, level 2 | 0.06..0.12 (about 0.09) |
| currents read every 200 us, level 2 | 0.10..0.20 (about 0.15) |
| main loop on `sc_command`, never sleeping | 1.00 (bounds 0.95..1.05) |

## Q5 (cost)

| Measure (n=10 a level, Renode only) | L1 predicted | L2 predicted |
|---|---|---|
| wall s | 10..13 | 18..22 |
| processor s (user+sys) | 20..26 | 35..42 |
| maxrss MB | 800..950 | 850..1000 |
| log lines | 7500..9000 | 12000..14000 |
| log bytes | 550..750 k | 900..1150 k |

Same seed twice in one batch: byte-equal `motor.log` at both levels.
Never-sleeping firmware: processor seconds a virtual second about 75..80 (same as mt02-spin2);
memory growth (Renode resident) about 400..600 MB a virtual second, so 2 GiB fits about 2..3.5
virtual seconds; plain firmware about 0..2 MB a virtual second. With `S` lines off or reading
`sc_time_us` instead of `sc_command` the growth is expected to persist (the cost is the CPU
running, not the log line or the register): 300..700 MB a virtual second.
In three times the plain run's most processor seconds (L1 about 78 s, L2 about 126 s), the
never-sleeping firmware reaches about 0.9 of 6.9 virtual s (L1) and 1.5 of 11 virtual s (L2),
well under half the plan.