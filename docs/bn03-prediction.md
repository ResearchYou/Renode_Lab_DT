# bn03 prediction (TurnKeeper build step 1), written before any pod

Written 28 Dec (commit time 03:44). Nothing of the scenario has flown.

## Q1: failed checks on the twin and in the model (5 seeds each, the same on every seed)

| Variant | Level | Twin | Model (`bus.py`) |
|---|---|---|---|
| plain | 1 | none | none |
| plain | 2 | none | none |
| `two_frames` | 1 | `one-frame` | `one-frame` |
| `slot_late` | 2 | `lost-token` | `lost-token` |
| `no_retry` | 2 | `retry` | `retry` |
| `successor_unwatched` | 2 | `retry`, `search` | `retry`, `search` |
| `search_skips` | 2 | `search` | `search` |

Expected differences: none in the check sets. The frame order of twin and model may part where a
planned instant falls within a fraction of a millisecond of a token, on some seeds.

## Q2

| Constant | Model | Predicted (least / median / most) |
|---|---|---|
| a model byte, us | 260 | 260 / 260 / 260 |
| model's last byte to the firmware's first, blocking `tk_bus_get`, us | 16 | 14 / 17 / 30 |
| the same through a 1 ms poll, us | 1016 | 20 / 750 / 1500 (`k_msleep(1)` is 2 or 3 ticks) |
| hand-over of a 21-byte frame, us | 20 | 0 / 5 / 25 |
| `tk_point_read`, slow point, ms | 300.0 | 300.0 / 300.3 / 300.6 |
| outbox read, instructions | 0 | empty under 150, with a report under 400 |
| 300-byte frame with a token inside | counted through | one long frame counted, nothing taken from inside, on every seed |

## Q3

- Tokens received a second, level 1: 40 to 48; level 2 (whole run, with the quiet parts): 25 to 40.
  Twin within 3 % of the model on the same plan.
- Tokens a report waited: most 2 (L1), 4 (L2), limit 6. Ready data: most 2, limit 4.
- Tokens between maintenance polls: 50 and 50, limits 16..70. Joiner: at most 200 tokens, limit 300.

## Q4 (successor wait, us after the firmware's frame; retry and search alike)

| Set | Absolute sleep | Relative timeout |
|---|---|---|
| 20 ms | 19500..20000 | 20000..20500 |
| 25 ms | 24500..25000 | 25000..25500 |
| 30 ms | 29500..30000 | 30000..30500 |
| 38 ms | 37500..38000 | 38000..38500 |

All eight inside [18000, 42000]. Lost-token slot: absolute -500..0 us, relative 0..+500 us.

## Q5

| | Level 1 | Level 2 |
|---|---|---|
| wall s | 8..15 | 18..35 |
| processor s (user + system) | 15..30 | 35..70 |
| Renode peak memory | 0.7..0.9 GB | 0.8..1.0 GB |
| `bus.log` lines / bytes | about 10 000 / 150 kB | about 25 000 / 400 kB |

The same seed twice in one batch: `cmp` equal. Never sleeping, processor seconds a virtual second:
a loop on the receive register 40, a `k_yield` loop on `tk_bus_get(K_NO_WAIT)` 90. In three times
the plain run's processor most they reach under 2 s and under 1 s of virtual time.
