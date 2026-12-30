# MedPanel step 1 measurements (mp04)

All numbers are from `mp04-*` pods, base image `renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.7.0`,
2 CPU / 3 GiB, plans from `gen_plan.py`/`gen_probe.py`. `measure.py` prints every number from the
flown `panel.log`/`console.log` (and `time.txt` for cost). Run directories are under
`~/lab-runs/mp04/<pod>/output/output/<label>`.

| Run id | Flies | Wall s |
|---|---|---:|
| `mp04-parta1` | plain L2 s1 + part A first five switches, seeds 1..5 (26 rows) | 321.5 |
| `mp04-parta2` | part A other five switches, seeds 1..5 (25 rows) | 301.9 |
| `mp04-m5` | M5 four sleep variants | 90.2 |
| `mp04-probes1` | M1 (irq, poll), M2, M3 calls, M3 read10/read1 (2 kHz sleep), M4 | 160.4 |
| `mp04-cost1` | M6 plain smoke L1/L2 seeds 1..10 + never-sleeping probe | 410.4 |
| `mp04-m1m7a` | M1 rerun (first edge was a no-op) + M7 pod A | 98.4 |
| `mp04-m7b` | M7 pod B | 57.1 |
| `mp04-m3abs` | M3 true 10 ms vs true 1 ms read grids | 59.1 |

## Part A: the other ten switches (level 2, seeds 1..5)

Every row was judged by `judge.py --variant NAME` beside `panel.fly(plan, NAME)`. All 50 twin
rows failed exactly the model's failed-check set; every row failed its named check
(`panel.MUTANTS2[NAME]`) on both sides on every seed; no twin failed a check the model did not
fail; no unlisted check appeared.

| Switch | Failed checks (twin = model, s1..s5 all equal) |
|---|---|
| `decode_reversed` | `encoder` |
| `decode_half` | `encoder` |
| `poll_120ms` | `encoder` |
| `threshold_at_clear` | `hysteresis spike` |
| `no_min_duration` | `hysteresis spike` |
| `no_latch` | `latch` |
| `ack_ignored` | `onset priority hysteresis latch ack silence buzzer` |
| `silence_ignored` | `silence` |
| `buzzer_steady` | `buzzer` |
| `priority_lowest` | `onset priority hysteresis ack buzzer` |

Verdict: **part A serves** (50/50 rows, named check on both sides, no twin-only failure). Twin
vs model differences: all rows part first at the mp03 loop-phase difference (twin 10.5 ms wake
grid vs model 10 ms); e.g. `decode_reversed` s1 line 73 twin `1350000 S 104 402 256 13 7` vs
model `1330300 D 0 0 24 RATE= 40 FLOW=104 S=10`, `no_min_duration` s1 line 47 twin
`902300 IN 4 1` vs model `900300 BZ 1`. Neither side is wrong in the phase difference; the
mutant behaviour itself matches the model's on all rows.

## M1: input edges (`mp04-m1m7a`, `m1irq`/`m1poll`)

One burst of 200 toggles on PC0, 20 ms apart (`probe_m1.txt`). Callback latency (handler
`mp_now_us()` minus driven `IN` stamp): least -95, median -75, most -55 us (handler time is
55..95 us *before* the driven stamp; magnitude within the 100 us quantum). Poll on the 10 ms
sleep loop (wakes every 10.5 ms): least 505, median 5505, most 10505 us (loop phase).
`M1I 0 499905 1` vs panel `500000 IN 0 1`; `M1P 0 504005 1` vs panel `500000 IN 0 1`;
last callback `M1I 199 4479945 0` vs panel `4480000 IN 0 0`.

## M2: display writes (`mp04-probes1`, `m2`)

Full redraw of two rows + 50 back-to-back writes: all 52 `D` lines present, in order, with the
expected text (first two `102 D 0 0 24 0123456789abcdefghijklmn`, `143 D 1 0 24
ABCDEFGHIJKLMNOPQRSTUVWX`, then 50 two-column writes `182 D 0 2 2 C2` ...; firmware times
`M2W 0 102 141`, `M2W 51 769 780`). One write's `mp_now_us()` duration: least 10, median 11,
most 39 us (not 0). `D` stamp minus before-time: least -1, median 0, most +7 us; minus
after-time: least -39, median -11, most -4 us; 51/52 stamps lie in `[before, after]`.

## M3: `mp_pump_read` (`mp04-probes1` `m3calls`; `mp04-m3abs`)

1000 calls in a row: 161 us total, **0.161 us per call** (5 word reads each).
True 10 ms grid (absolute next-time loop, 2000 reads) vs true 1 ms grid (20000 reads) over
20 s: processor seconds **15.18** vs **22.56** (wall 8.58 vs 12.29 s, maxrss 737932 vs 789244
kB). `M3READ read10abs n=2000 ...`; `wall=8.58 user=13.12 sys=2.06` vs `wall=12.29 user=19.86
sys=2.70`. (Requested `mp_sleep_us(1000)` wakes at 1.5 ms: 13334 reads, proc 19.47 s,
`mp04-probes1` `m3read1`; `mp_sleep_us(10000)` wakes at 10.5 ms: 1905 reads, proc 15.17 s.)

## M4: buzzer and lamp (`mp04-probes1`, `m4`)

50 toggles 100 ms apart (both `mp_buzzer` and `mp_lamp`): 50 `BZ` and 50 `LAMP` lines, values
alternate 1/0. `BZ` stamp minus firmware before-time: least -49, median -24.5, most 0 us;
minus after-time: -51/-26.5/-1 us. `LAMP` minus before: -50/-24.5/0 us; minus after:
-51/-25.5/-2 us. E.g. `102 BZ 1` vs `M4T 0 102 103 104 106`, `100504 BZ 0` vs
`M4T 1 100505 100507 100508 100509`. All within one 100 us quantum; the stamp never lags
the firmware time by more than 51 us.

## M5: sleep (`mp04-m5`, `probe_m5`)

`mp_now_us()` after each of 200 sleeps (all `t0=102`); period least/median/most, drift over
2 s (`last - t0 - 2 000 000`):

| Variant | Period us (least/median/most) | Drift us | Notes |
|---|---|---:|---|
| `mp_sleep_us(10000)` | 10498 / 10500 / 10502 | +99903 | 21 ticks; does not keep 10 ms |
| `mp_sleep_us(9500)` | 9996 / 10000 / 10004 | -93 | 20 ticks (rounds 9500 up to 10 ms) |
| `mp_sleep_us(9999)` | 10498 / 10500 / 10502 | +99903 | 21 ticks; does not keep 10 ms |
| absolute `next += 10000` | 9998 / 10000 / 10500 | +903 | keeps the 10 ms grid (196/199 periods = 10000) |

Quoted: `M5 variant=REL10000 t0=102 n=200`, `M5T 0 10505`, `M5T 199 2100005`; ABS:
`M5T 0 10505`, `M5T 199 2001005`. **The absolute-next loop keeps a 10 ms grid** (drift
+0.9 ms over 2 s); `9500` also lands on a nominal 10 ms period only because of the tick
rounding (drift -0.09 ms). Step 3 should use the absolute next-time loop.

## M6: cost of a run (`mp04-cost1`)

Plain smoke, seeds 1..10 each level (`time.txt` of each Renode process, least/median/most):
- L1: wall 8.50 / 8.84 / 9.96 s; processor 15.08 / 15.66 / 17.38 s; maxrss 737160 / 740602 /
  746784 kB.
- L2: wall 8.46 / 8.83 / 9.34 s; processor 14.99 / 15.69 / 16.52 s; maxrss 734656 / 738344 /
  787684 kB.
Never-sleeping probe (polls `mp_input_read` in a loop, L2 s1, 300 s wall limit): finished the
whole virtual run in **177.12 s wall** (rc=0, `20700000 END`), processor **332.27 s**
(user 298.21 + sys 34.06), maxrss **2909376 kB**; pod peak 3.145 GB. Quote:
`wall=177.12 user=298.21 sys=34.06 maxrss_kb=2909376`; `20700000 STAMP` / `20700000 END`.
It is under the 300 s limit and inside 3 GiB, with little memory margin.

## M7: repeat across pods (`mp04-m1m7a` and `mp04-m7b`, same `stageC`)

Plain smoke L1 s1 and L2 s1 in two different pods: `cmp` equal:
- L1 s1 md5 `b64a57033665dfad3a8b2c5c906137b1` in both pods and equal to mp03
  `review-new/output/output/l1s1-plain`; first/last `0 S 112 452 191 4 92` / `20700000 END`.
- L2 s1 md5 `6b409831a2b027de766a0a31808ce230` in both pods and equal to mp03 `l2s1-plain`;
  first/last `0 S 94 402 256 13 94` / `20700000 END`.
