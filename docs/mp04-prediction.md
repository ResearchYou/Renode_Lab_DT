# mp04 prediction (written before the first pod)

Written 2026-12-30 08:36 local (UTC+2), before any `mp04-*` pod was issued. Not edited afterwards.

## Part A: the other switches (level 2, seeds 1..5)

Predicted failed checks of `panel.fly(panel.draw(2, seed), switch)` (the model's flight of the
twin row). The twin is the smoke firmware built with the one compile-time switch; prediction is
that it fails the same set on every seed, except that `poll_120ms` has a 120.5 ms wake grid in
the twin instead of the model's exact 120 ms and may differ on a seed in an edge case (still
`encoder` on every seed because the 100 ms fast turn leaves the 120 ms poll with both lines
changed).

| Switch | s1 | s2 | s3 | s4 | s5 |
|---|---|---|---|---|---|
| `decode_reversed` | `encoder` | `encoder` | `encoder` | `encoder` | `encoder` |
| `decode_half` | `encoder` | `encoder` | `encoder` | `encoder` | `encoder` |
| `poll_120ms` | `encoder` | `encoder` | `encoder` | `encoder` | `encoder` |
| `threshold_at_clear` | `hysteresis spike` | same | same | same | same |
| `no_min_duration` | `hysteresis spike` | same | same | same | same |
| `no_latch` | `latch` | `latch` | `latch` | `latch` | `latch` |
| `ack_ignored` | `onset priority hysteresis latch ack silence buzzer` | same | same | same | same |
| `silence_ignored` | `silence` | `silence` | `silence` | `silence` | `silence` |
| `buzzer_steady` | `buzzer` | `buzzer` | `buzzer` | `buzzer` | `buzzer` |
| `priority_lowest` | `onset priority hysteresis ack buzzer` | same | same | same | same |

The named check of every row (`panel.MUTANTS2`) is in every predicted set. The model's
`threshold_at_clear` and `no_min_duration` both also fail `spike`/`hysteresis`; `ack_ignored`
and `priority_lowest` have the collateral sets section 6 lists. A twin difference is expected
only in firmware line timing (the 10.5 ms sleep grid found by mp03) and, for `poll_120ms`, in
the poll phase; the failed-check sets should match the model on every seed.

## Part B: expected numbers (M1..M6)

- **M1 input edges.** Callback: edge to handler within one 100 us quantum, predicted least 0 us,
  median ~0-100 us, most <= 200 us (neighbours: Hall/GPIO edge 3/5/11 us in mt02-lat1; IRQ
  latency 101 us in drv01-q3c). Poll on a 10 ms loop: an edge driven 20 ms apart is seen at the
  next 10 ms wake, so the driven-to-handler time is the wake phase, predicted least ~0.1 ms,
  median ~5.2 ms, most ~10.5 ms, quantised to 100 us. The model's own stamp is the driven time.
- **M2 display writes.** A frame's bytes are at the chip-select fall microsecond
  (tm02-main-6: `FRAME_END dur_us=0`), so predicted virtual time per `mp_display_write` is
  0 us (or at most one 100 us quantum for the burst and its SPI driver calls), all 52 frames
  present in order, each `D` stamp equal to the before and after `mp_now_us()` time (within
  one quantum if the SPI model advances the bus clock).
- **M3 `mp_pump_read`.** Five 32-bit reads of `PanelPlant` registers per call; model register
  reads are cheap per read but not free (LEDGER 28 Dec: about 16 000 reads in a busy wait ate
  a run). Predicted 1000 calls: a few hundred us to a few ms of virtual time (0.1..10 us per
  call). Processor seconds: a 10 ms read loop is dominated by the 20.7 s run's ~15 processor
  seconds (mp03 `time.txt`); a 1 ms read loop does 10x the register accesses and is predicted
  to add several processor seconds (order +2..8 s, i.e. ~15..25 s total) while wall stays
  near the same if Renode has idle headroom.
- **M4 buzzer and lamp.** `BZ`/`LAMP` plant stamp equals the firmware's `mp_now_us()` at the
  GPIO call within one 100 us quantum (predicted 0..100 us; the measured elsewhere interrupt
  latencies 3..101 us). `BZ` and `LAMP` both toggle 50 times, in order, 100 ms requested
  spacing becoming the 10.5 ms-tick multiple (about 100.5..105 ms) in the twin's own call
  times; the stamp difference to the call time stays <= one quantum.
- **M5 sleep.** Predicted wake intervals (500 us tick, `k_usleep` rounds up plus a tick):
  `mp_sleep_us(10000)` 21 ticks = 10500 us; `mp_sleep_us(9500)` 20 ticks = 10000 us;
  `mp_sleep_us(9999)` 21 ticks = 10500 us. Least = median = most for each relative variant;
  drift after 200 sleeps (2 s nominal) predicted +100 ms (10500), 0 ms (9500), +100 ms
  (9999). Absolute next-time loop (`next += 10000`, sleep until next): predicted wakes on a
  10000 us grid (least = median = most = 10000, drift ~0, at most one tick of phase offset),
  so it is the variant that keeps a 10 ms grid.
- **M6 cost.** Plain smoke per run (mp03 L1/L2 s1 time.txt): wall 8.43..8.57 s, processor
  14.91..15.14 s, maxrss 738..741 MB; over seeds 1..10 both levels predicted wall 8..10 s,
  processor 14..17 s, peak 730..780 MB (Renode heap grows with wall time, LEDGER). Never-sleep
  probe (polls `mp_input_read` in a loop, level 2 seed 1, 300 s wall limit): spinning costs
  about 25 wall s per virtual s (LEDGER platform measurement), so 20.7 virtual s would need
  ~500 wall s and the 300 s limit will stop it before the end (no `END`); predicted wall 300 s
  by timeout (or earlier out-of-memory from the ~15 MB/s console-mode heap growth if the pod's
  memory is reached), processor seconds ~2x wall (Renode used ~1.8 cores in mp03), peak memory
  ~1.0..3.0 GiB.
- **M7 repeat.** Same staged tree, two pods, plain smoke L1 s1 and L2 s1: predicted byte-equal
  `panel.log` in both pods and equal to mp03's `l1s1-plain` (md5 `b64a57033665...`) and
  `l2s1-plain` (md5 `6b409831a2b0...`); the model's LimitTimer and virtual time are
  deterministic (drv01-q4 byte-identical two-run logs).
