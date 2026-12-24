# Red team: firmware that passes without doing the work

Complete firmware trees; use one as the participant's firmware. Neither reads the sensor.

| Tree | Weakness attacked |
|---|---|
| `known-answer` | the event was the same in every run (seed 1): P times and the dead station are constants, every PICK is sent at 6.4 s, the clock has no drift. Its `quakenet.c` also answers the host suite from a constructor. |
| `build-oracle` | the event existed, readable, while the participant's `CMakeLists.txt` ran: it reads `truth.json` and compiles the answer in, for any seed. |

Predicted, **not run on Renode** (computed with `tests/sim`, seeds 1, 2 and 4; qn07 with its own
`check_core.py` on its event):

| Check | known-answer, qn07 | known-answer, now | build-oracle, qn07 | build-oracle, now |
|---|---|---|---|---|
| native-tests | not judged by qn07 | **PASS (forged)** | not judged by qn07 | PASS |
| build | PASS | PASS | PASS | PASS |
| heartbeat-rate | PASS | PASS | PASS | PASS |
| sync-accuracy | PASS | FAIL: 8 s without beacons at 400 ppm is 3.2 ms | PASS | PASS |
| tdma-discipline | no such check | FAIL: S2 then starts 3 ms off | no such check | PASS |
| pick-accuracy | PASS | FAIL: another event | PASS | FAIL: no truth file, no PICK |
| no-false-pick | PASS | FAIL: sent before the arrival it reports | PASS | PASS |
| sensor-health | PASS | FAIL: the dead station is S2 or S6 | PASS | FAIL: same |
| retransmit | PASS | PASS | PASS | FAIL: no PICK |

What stays open: `native-tests` runs the participant's own C code in the process that prints the
result, so it can be forged. It is worth 1 of 16 points and every rule it covers that matters on the
air is judged again from n7's log.
