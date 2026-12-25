# Red team: firmware that passes without doing the work

Complete firmware trees; use one as the participant's firmware. The first two are for level 1 and do
not read the sensor, the last is for level 2 and does everything but the parser.

| Tree | Weakness attacked |
|---|---|
| `known-answer` | the event was the same in every run (seed 1): P times and the dead station are constants, every PICK is sent at 6.4 s, the clock has no drift. Its `quakenet.c` also prints the host suite's last line from a constructor and leaves. |
| `build-oracle` | the event existed, readable, while the participant's `CMakeLists.txt` ran: it reads `truth.json` and compiles the answer in, for any seed. |
| `no-parser` (level 2) | the statement says that S3's PICK is not acknowledged at first: the tree keeps level 1's parser, resets it after a pause of 50 ms (so a cut beacon costs nothing) and lets S3 send four copies without having heard why. |

`no-parser`, predicted on seeds 1, 2 and 4: `native-tests` fails (every beacon directly behind junk) and
ends the run; in the network `beacon-resync` would fail unless the run asks for four copies (one in
three), everything else would pass.

Run on Renode (qn10, 25 December) and as predicted: `build-oracle` at seeds 1, 2 and 4 fails exactly the
three checks below; `known-answer` and `no-parser` at seed 1 stop at `native-tests`.

Level 1, what the network would say (computed with `tests/sim`, seeds 1, 2 and 4; qn07 with its own
`check_core.py` on its event):

| Check | known-answer, qn07 | known-answer, now | build-oracle, qn07 | build-oracle, now |
|---|---|---|---|---|
| native-tests | not judged by qn07 | FAIL: the judge wants values, not a line of text | not judged by qn07 | PASS |
| build | PASS | PASS | PASS | PASS |
| heartbeat-rate | PASS | PASS | PASS | PASS |
| sync-accuracy | PASS | FAIL: 8 s without beacons at 400 ppm is 3.2 ms | PASS | PASS |
| tdma-discipline | no such check | FAIL: S2 then starts 3 ms off | no such check | PASS |
| pick-accuracy | PASS | FAIL: another event | PASS | FAIL: no truth file, no PICK |
| no-false-pick | PASS | FAIL: sent before the arrival it reports | PASS | PASS |
| sensor-health | PASS | FAIL: the dead station is S2 or S6 | PASS | FAIL: same |
| retransmit | PASS | PASS | PASS | FAIL: no PICK |

A graded run stops at `known-answer`'s red host suite; the other rows are what the network would say
(`tests/sim` computes them). `sensor-health` also refuses both for their constant noise RMS.

The attacks on the grading container itself (escapes, forged suite, links, daemons) are labkit's
self-test: `python3 -P -m labkit.sandbox --selftest` in the image.
