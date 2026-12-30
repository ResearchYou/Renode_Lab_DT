# What step 1's second half measured against the SPEC (mp04)

No sentence of the SPEC or of `panel.py` was changed; no limit was tuned and `PanelPlant.cs`
was not changed. Runs are under `~/lab-runs/mp04/`; the report is
`~/lab-reports/20261226/mp04.md`; the numbers are `docs/MEASUREMENTS.md`.

## Part A: the other switches serve

Ten compile-time switches in `trusted/smoke/smoke/medpanel.c` and `mp_pure.c` (`decode_reversed`,
`decode_half`, `poll_120ms`, `threshold_at_clear`, `no_min_duration`, `no_latch`, `ack_ignored`,
`silence_ignored`, `buzzer_steady`, `priority_lowest`), at level 2 on seeds 1..5 in
`mp04-parta1` and `mp04-parta2` (51 rows including the plain L2 s1 calibration). Every row's
twin and model (`panel.fly(plan, NAME)`) fail the same named check set on every seed; no twin
fails a check the model does not fail and no check appears that section 6 does not list. With
no new switch defined the preprocessed smoke code is byte-identical to the previous tree
(`gcc -E -P` diff empty). The only twin-vs-model difference is the mp03 loop-phase difference
(10.5 ms twin wake grid vs 10 ms model loop); neither side is wrong against sections 2 and 3
(the limits are deadlines, all judgments equal on both sides).

## Measurements against section 9's assumptions

| Assumed | Measured | Verdict |
|---|---|---|
| input edges exact at driven time within 100 us quantum | callback stamp - driven `IN` stamp: -95/-75/-55 us (least/median/most), magnitude within the quantum; a 10 ms poll sees an edge 505..10505 us after it is driven (10.5 ms wake phase) | callback holds; poll latency is loop phase, not model delay |
| display write 0 us, all writes seen in order | all 52 frames present, in order, text exact; one write takes 10/11/39 us of virtual time; `D` stamp -1..+7 us from before-call time and -39..-4 us from after-call time | not exactly 0 us; still at most 39 us (one quantum is 100 us), order exact |
| `mp_pump_read` 0 us, number of register accesses a run | 1000 calls = 161 us (0.161 us/call, 5 register reads each); a true 1 ms read loop (20000 reads) costs 22.56 processor s vs 15.18 s at a true 10 ms loop (2000 reads), wall 12.29 vs 8.58 s | not exactly 0 us; per call is <1 us and does not move the 10 ms deadline; 10x accesses add ~7.4 processor s |
| buzzer/lamp GPIO edges 0 us within a quantum | `BZ` stamp 0..51 us before the firmware's call time; `LAMP` 0..51 us before; all 50 toggles each in order | within the 100 us quantum |
| wall/processor/memory of a run; never-sleep loop under the budget (step 4) | plain smoke wall 8.46..9.96 s, processor 14.99..17.38 s, maxrss 734656..787684 kB; never-sleeping probe 177.12 s wall, 332.27 s processor, 2909376 kB at L2 s1 with the 300 s limit | plain run fits the section 8 estimate; never-sleep finishes under 300 s and 3 GiB, memory margin small |
| two runs of one plan byte-equal | L1 s1 and L2 s1 `panel.log` equal across two pods and equal to mp03's logs (`b64a57033665` / `6b409831a2b0`) | holds |

## Sleep observation for step 3

On the 2 kHz tick `mp_sleep_us(10000)` and `mp_sleep_us(9999)` wake every 10500 us (drift
+99.9 ms over 2 s); `mp_sleep_us(9500)` wakes every 10000 us (drift -93 us, because the sleep
rounds up to 20 ticks); the absolute next-time loop (`next += 10000`) keeps a 10 ms grid
(199-period median 10000, 196 exactly 10000, drift +903 us over 2 s). Step 3's reference
should use the absolute next-time loop (or a tick-aligned equivalent), not `mp_sleep_us(10000)`.
