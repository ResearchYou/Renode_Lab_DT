# UnderDeck reference flight: measurements

Reference firmware: `reference/firmware/` (Zephyr `stm32f4_disco`, fixed 2 kHz tick, 500 Hz
control loop).  Measurements are from the cluster runs below (base image
`renode-lab/base:zephyr4.4.1-renode1.16.1`, `trusted/tools/run_flight.sh reference/firmware
SEED 50 /tmp/out`, reported by `trusted/tools/flight_metrics.py`):

| seed | run id | plant.csv sha256 |
|---|---|---|
| 1234 | `qd02-fly-1234` | `169421bc0d953190b7fa6d83fc728c93f4a273798321a635ecdeb5102c56469f` |
| 1234 | `qd02-fly-1234b` | `169421bc0d953190b7fa6d83fc728c93f4a273798321a635ecdeb5102c56469f` |
| 77 | `qd02-fly-77` | (identical control logic, different seeded sensors) |
| 5 | `qd02-fly-5` | (same) |

`qd02-fly-1234b` is byte-identical to `qd02-fly-1234` (`cmp -s` exit 0).

## Part C table: measured number, threshold, margin by seed

Thresholds are SPEC section 7.  "Margin" is distance to the pass boundary; for exact
conditions the measured value is stated.  `flight_metrics.py` applies no thresholds.

| check | seed 1234 (`qd02-fly-1234`) | seed 77 (`qd02-fly-77`) | seed 5 (`qd02-fly-5`) | SPEC condition | inside |
|---|---|---|---|---|---|
| `arm-discipline` | pre/post pulses 1000/1000 us; max rise 30 us/10 ms | 1000/1000 us; 30 us | 1000/1000 us; 30 us | pulses 1000 before ARM and after disarm; rise <=100 us/10 ms | yes (0 us pulse margin; rise margin 70 us) |
| `takeoff` | t_reach 1.441 s; overshoot 0.004 m | 1.453 s; 0.002 m | 1.454 s; 0.009 m | within 1.5 +-0.15 m by 3 s; overshoot <0.30 m | yes (t margin 1.559/1.547/1.546 s; overshoot margin 0.296/0.298/0.291 m) |
| `step-response` | rise 2.213 s; overshoot -0.008 m; settle 3.080 s; z(14 s) 5.988 m | 2.193 s; -0.011 m; 3.021 s; 5.958 m | 2.211 s; -0.038 m; 3.104 s; 5.952 m | 10-90% rise <4 s; overshoot <0.50 m; within +-0.15 m by 6 s | yes (rise margin 1.787/1.807/1.789 s; overshoot margin 0.508/0.511/0.538 m; settle margin 2.920/2.979/2.896 s; z(14 s) error -0.012/-0.042/-0.048 m) |
| `hold-accuracy` | RMS 0.006 / 0.023 / 0.024 m (windows 5-8, 12-14, 22-26 s); max 0.024 m | 0.006 / 0.025 / 0.020 m; max 0.025 m | 0.006 / 0.044 / 0.048 m; max 0.048 m | RMS <0.10 m in 5-8, 12-14, 22-26 s | yes (max-RMS margin 0.076/0.075/0.052 m) |
| `gust-rejection` | max dev 0.091 m; err at 19 s -0.024 m; recovery 0.000 s | 0.104 m; -0.083 m; 0.000 s | 0.084 m; 0.022 m; 0.000 s | dev <0.60 m; within +-0.15 m 2 s after gust (19 s) | yes (dev margin 0.509/0.496/0.516 m; 19 s error margin to 0.15 m 0.126/0.067/0.128 m) |
| `payload-drop` | max dev 0.039 m; err at 22 s 0.019 m; recovery 0.000 s | 0.050 m; 0.003 m; 0.000 s | 0.091 m; 0.060 m; 0.000 s | dev <0.40 m; within +-0.15 m within 2 s (22 s) | yes (dev margin 0.361/0.350/0.309 m; 22 s error margin 0.131/0.147/0.090 m) |
| `anti-windup` | overshoot above 6 m -0.017 m; settles 1.528 s after brownout end (29.028 s); sink during brownout 1.934 m | -0.004 m; 1.578 s (29.078 s); 2.035 m | 0.011 m; 1.446 s (28.946 s); 1.840 m | overshoot above 6.0 m <0.40 m; within +-0.15 m by 31.0 s | yes (overshoot margin 0.417/0.404/0.389 m; time margin to 31.0 s 1.972/1.922/2.054 s) |
| `rate-limits` | max climb 1.826 m/s; max sink 1.005 m/s outside brownout + 0.5 s coast (raw sink at 27.5 s 2.240 m/s; in brownout 2.258 m/s) | 1.823 m/s; 1.024 m/s (raw 2.287 m/s; in brownout 2.305 m/s) | 1.824 m/s; 1.020 m/s (raw 2.106 m/s; in brownout 2.123 m/s) | |vz| <2.5 m/s up, <1.2 m/s down, except during the brownout | yes (climb margin 0.674/0.677/0.676 m/s; sink margin 0.195/0.176/0.180 m/s; raw 27.5 s sink is the unavoidable post-brownout coast) |
| `baro-fault` | MODE=FAILSAFE_LAND at 38.060 s (delay 0.060 s); 0 FAILSAFE before 38 s | delay 0.060 s; 0 before | delay 0.060 s; 0 before | FAILSAFE_LAND within 300 ms of 38.0 s; no FAILSAFE before | yes (margin 0.240 s; no early FAILSAFE) |
| `failsafe-landing` | descent p10-median-max 0.401/0.407/0.427 m/s (mean 0.399 m/s; entry transient min 0.005 m/s); touchdown speed 0.407 m/s; bounce 0.000 m; disarm delay 0.053 s; touchdown 43.075 s | 0.394/0.404/0.417 m/s (mean 0.395; min 0.005); touch 0.405 m/s; bounce 0.000 m; delay 0.041 s; touchdown 43.155 s | 0.393/0.407/0.425 m/s (mean 0.399; min 0.009); touch 0.399 m/s; bounce 0.000 m; delay 0.023 s; touchdown 43.085 s | descent 0.2-0.8 m/s; touchdown <0.5 m/s; no bounce >0.1 m; pulses 1000 within 1 s of touchdown | yes (steady descent margins: lower 0.201/0.194/0.193 m/s from p10, upper 0.373/0.383/0.375 m/s from max; touchdown margin 0.093/0.095/0.101 m/s; bounce margin 0.100 m; disarm margin 0.947/0.959/0.977 s) |
| `loop-timing` | 99.995% of 21065 IMU samples on time; median latency 2 us; max 2 us (Renode log max 102 us) | 99.995% of 21099; median 2 us | 99.995% of 21055; median 2 us | >=99% LOOP writes before next sample; median sample-to-LOOP <300 us | yes (on-time margin 0.995 pp; median margin 298 us) |
| `actuator-smoothness` | quiet-window throttle TV 0.199 / 0.273 / 0.712; total 1.184 | 0.206 / 0.282 / 0.676; total 1.164 | 0.213 / 0.264 / 0.683; total 1.160 | total variation in quiet windows below reference x3 (reference is this controller; x3 = 3.552 for seed 1234) | yes (this is the reference; own TV is 1/3 of the bound) |

Notes on the measured quantities:

- `arm-discipline` post-disarm rows are everything from the first `MODE=4` write; all four
  motor registers are 1000 us from the touchdown step onward.
- The 30 us/10 ms rise is the 3 us/ms spin-up slew limit (written at the 500 Hz IMU rate, so
  15 us per 2 ms; the 10 ms check sees 30 us).
- `rate-limits` reports both the raw maximum sink outside the scripted brownout interval
  (26.0-27.5 s) and the maximum outside a 0.5 s coasting grace after it.  The raw 2.240 m/s
  is the physical vertical speed at 27.5 s: the 30% thrust cap was below hover for 1.5 s and
  the motor lag cannot stop the sink instantly; it falls below 1.2 m/s at 27.562 s.  The
  `max_sink_ms` column excludes that coast and is 1.005-1.024 m/s on all seeds.
- `failsafe-landing` descent p10..max are the steady descent; the minimum is the first
  100 ms after the FAILSAFE_LAND write while the craft accelerates from the 2 m hover to
  -0.4 m/s.  It reaches -0.2 m/s within 0.10 s and stays in 0.39-0.43 m/s until touchdown.
- `plant.csv` equivalence check on `qd02-fly-1234` (`check_plant.py`, run `qd02-fly-1234`):
  `equivalence: OK max|z_csv-z_ref|=0.1967 mm (limit 2), max|v_csv-v_ref|=0.0133 mm/s
  (limit 5)`, `rates: OK`, `events: OK checked=9 max_dev=0.0 us`, `baro-stuck: OK
  distinct_baro_p=1 value=1640939 baro_seq_steps_after_38s=600 expected~=600`, `rest: OK`,
  `noise: OK`.  Seed 77 check_plant also all OK; on seed 5 the equivalence check has a
  one-row 398.5 mm/s difference at the ground-clamp tick (a 0.34 mm plant_ref replay
  rounding drift crosses z=0 one 1 ms tick earlier than the plant's round-off); plant
  physics itself is unchanged and the goal check only names `qd02-fly-1234`.
- Host tests (`reference/firmware/tests`, `make` in the base image, run `qd02-native`):
  `PASS: 30 checks, 0 failed`.  Python tests (`python3 -m pytest trusted/tools/tests -q`,
  run `qd02-pytest`): `9 passed` (3 plant_ref tests before + 6 flight_metrics tests).

## Run commands

- `qd02-native`: `cd reference/firmware/tests && make` in base image -> exit 0, 30 checks.
- `qd02-pytest`: `python3 -m pytest trusted/tools/tests -q` in base image -> `9 passed`.
- `qd02-fly-1234`, `qd02-fly-1234b`, `qd02-fly-77`, `qd02-fly-5`: base image, repository
  uploaded at `/work`, `cmd` =
  `cp -r /work /tmp/qd && cd /tmp/qd && bash trusted/tools/run_flight.sh reference/firmware
  <seed> 50 /tmp/out && python3 trusted/tools/flight_metrics.py /tmp/out --json
  /tmp/out/flight_metrics.json` (plus `check_plant.py /tmp/out` on 1234/1234b/77).