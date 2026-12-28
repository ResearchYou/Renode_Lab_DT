# SteadyCut step 1: what the twin showed against SPEC.md (mt03, 28 Dec)

Nothing in the hub, SPEC, `motor.py` or a limit was changed. Every measurement below has its
run id under `~/lab-runs/mt03/`.

## 1. Reset to the firmware's first wait: 64 us, not 200 us (mt03-q3, boot)

Old (SPEC section 9, assumed): reset to the firmware's first wait 200 us.
Measured: `SC_MARK boot_wait_us 64 first_wake_us 1008` (console of `mt03-q3/boot`). The first
1 ms timer wake is at 1008 us; the model starts its first tick at BOOT_US + TICK_US = 1200 us.
New sentence: reset to the firmware's first wait is 64 us, first wake 1008 us (the model's tick
phase differs by 136 to 192 us, and the real Zephyr tick period is about 1000.12 us, drifting
phase across a run).
Margin touched: R1 (commutation). The reference's worst commutation lag is a Hall edge, 5 us
(margin 97.5 %), unchanged by boot. For a bridge that stays on while the direction changes, the
1 ms command loop answers in 0..1 ms; with the model's fixed phase the answer is exactly 200 us
(passes `lag <= 200` by 0 us), on the twin a tick at 6925933 answers a command at 6925000
(933 us, fails R1 by 733 us: margin 1 - 933/200 = -366 % for that wrong row). R4 (no-start):
measured first bridge on after the first command is 133 us (`294000 C cmd`, `294133 B`), limit
50 000 us, margin 1 - 133/50000 = 99.7 % (model's assumed phase would give 200 us, 99.6 %).

## 2. Over-current line to the handler: median 1 us (most 7 us), not 5 us (mt03-q3, oc)

Old: `LAT_OC_US = 5`. Measured over 100 rises (192 logged): least 1, median 1, most 3 us for
the first 100 (most 7 us for all 192); `1660 O 1`, `1661 B 0 9000 0 0`. Median is 80 % below
the model's 5 us (more than a quarter); the most is 40 % above it.
Margin touched: R2 for the over-current-line limiter `limit_on_the_line` (host worst 7.64 % of
a 10 % band, margin 23.6 %) and R6/R7 for a line limiter (host peak 4.05 A, margin 55 %).
Recomputed: a 4 us earlier cut on a 1 ms step moves one sample of a 100 ms window by at most
4/1000 of that step; even if the step changed the 10 ms mean by 100 % of the 1 ms sample's
share, 0.4 % of 1 ms / 10 ms = 0.04 points, so the R2 margin is at least 23.56 % (bound);
for R6 the handler is 4 us faster, so the peak margin can only rise from 55 %.

## 3. Writes of 8 and 16 bits to TIM1 and GPIOD are NOT seen by the model (mt03-q3, raw)

Old (SPEC section 9): "writes to TIM1 and GPIOD of 8 and 16 bits (only participant code
outside the layer could make them): not possible through the layer; decide: forbid in the
statement, or hook them."
Measured: at 100109 `sc_bridge(0, 1, 400)` wrote through the layer and logged
`100170 B 0 4000 0 0`, `100170 B 3 4000 0 0`. Then:
- `sc_bridge(2, 1, -1)` at 200207, `1001` at 300307, `5000` at 400407: no `B` line (refused,
  as the model assumes; the bridge stayed at `B 3 4000 0 0`);
- 16-bit TIM1 CCR1 = 4200 at 500507, 8-bit CCR1 = 42 at 600607, 16-bit GPIOD ODR = 1/3 at
  700707/800807, 8-bit ODR = 1/3 at 900907/1001007: the log has only the two `B` lines above
  and no other `B` line. The hooks (`SetHookBeforePeripheralWrite<uint>`) see only 32-bit
  writes; a 16/8-bit write leaves the model's bridge state unchanged.
New sentence for section 2/9: only 32-bit writes to TIM1 and GPIOD are seen; the statement
forbids participant code writing TIM1/GPIOD directly (8 or 16 bits would be invisible), or step
2 hooks them. Recommendation: forbid in the statement (the harness owns the layer).
No limit margin is touched; the model's assumption "not possible through the layer" holds.

## 4. Commutation at a direction change while the bridge is on (mt03-bridgefix, mt03-q3)

The model's tick is fixed at 200 us after an integer-ms command; the twin's 1 ms tick drifts
(above). A firmware that keeps the bridge on after stop and polls commands once a ms can be
wrong for up to 1 ms when the direction changes: `6925000 C cmd 3400 0`, `6925933 B 3 0 0 0`
(old smoke variant, commutation lag 933 us, R1 200 us fails). The smoke's
`bridge_on_after_stop` switch now zeroes the duty at stop (bridge mask stays on, stop still
fails: lag of the old high-phase duty was the cause), and with that twin and model fail `stop`
only on seeds 1..5. No MotorPlant.cs repair was needed for this; the 200 us R1 limit is not
changed. Note for step 3/5: a reference that keeps a nonzero duty while stopped would show an
extra commutation failure on the twin.

## 5. The first risk (Q1): twin inside both limits, margins wider than the host's worst

Host reference worst base 1 / 50001: peak 6.24 / 6.112 A (margin 30.7 / 32.1 %), time above
9.825 / 8.620 ms (margin 50.9 / 56.9 %). Twin over the same 40 seeds (mt03-q1):
peak least 5.241 / 5.116, median 5.620 / 5.494, most 5.932 / 5.900 A (least margin 34.1 % at
seed 1); worst 100 ms window least 4.720 / 4.460, median 5.230 / 5.160, most 7.880 / 9.340 ms
(least margin 53.3 % at seed 50019). For the worst seeds the host run gives peak 5.856 A
(seed 1), 5.473 A (seed 50004), 5.391 A (seed 15), time above 5000 / 4650 / 4750 / 6115 us
(seed 1 / 50004 / 15 / 50019). Both limits keep at least 34 % on every seed on the twin.

## 6. Load and cost (mt03-plain-q2, mt03-q5cost, mt03-mem)

Load (instructions / (virtual seconds x PerformanceInMips=100)): plain 0.0197..0.0202; a
firmware that reads the currents every 200 us 0.0827..0.0831; never sleeping on `sc_command`
1.0000. The planned `idle` limit 0.50 holds for the reference and the 200 us look (margin at
least 83 % on the look, 96 % on plain) and fails the never-sleeping row.

Memory grows on the host while the CPU never sleeps: 320 to 346 MB a virtual second for the
never-sleeping loop over 5 virtual s (`spin5` 678 -> 2401 MB at vt 0.2 -> 5.0; `spin5_nos`
678 -> 2425 MB), about 12 MB a wall second (6.5 MB a processor second). With the model's S
lines off it is unchanged; with the loop reading `sc_time_us` the growth per wall second is
the same (12.9 MB/s) but virtual time runs 1.6x faster, so the slope per virtual second is
234 MB (2GiB fits about 5.8 virtual s instead of 4.0 s). The plain firmware grows 22.5 MB a
virtual second (681 -> 832 MB from 0.8 to 7.5 virtual s), so 2 GiB fits over 60 virtual s.
Likely cause: Renode's host bookkeeping for an executing CPU per time slice, not the model's
log lines or the register read. A 6 GiB pod held 5 virtual s of the spin at 2.4 GB RSS
(pod peak 2.7 GB).
