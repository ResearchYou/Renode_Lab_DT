# QuakeNet instructor notes

One graded run: the participant's code is built as an unprivileged user, then an event is drawn
([draw_run.py](../trusted/gen/draw_run.py)), eight machines run 45 virtual seconds, and
[check_core.py](../trusted/tools/check_core.py) judges the log of the trusted node n7. `QN_SEED=<n>`
replays the run whose report names seed n. Exit status 0 pass, 1 fail, 3 void.

## Evidence: who writes what each check reads

| Check (weight) | Evidence | Written by | Can the participant's firmware write or alter it? |
|---|---|---|---|
| `build` (1) | `zephyr.elf` exists and is an ELF file | the participant's build | It is the thing judged; a false ELF only fails the run |
| `native-tests` (1) | the values the functions return, case by case | the participant's process; judged by [hostsuite.py](../trusted/tools/hostsuite.py) in root's | The values yes, and they have to be right: expected values and count are not in that process |
| `trusted-inputs` (1) | hashes of the grader's files before and after the participant's code ran | labkit | No |
| `heartbeat-rate` (1) | receive times and `seq` in `n7.log` | n7 | No |
| `sync-accuracy` (3) | `hb_t`, status bit 1 against n7's receive time | station / n7 | The claim yes, the reference no: it has to be right |
| `tdma-discipline` (3) | receive time, length, CRC in `n7.log`; `n<k>.radio`, what station k's transmitter gave out | n7, Renode | No. A frame under another station's number is in the wrong record |
| `pick-accuracy` (3) | `pick_t_us` against `truth.json`, receive time | station / generator, n7 | The claim yes, the truth no: it exists only after the build |
| `no-false-pick` (2) | the same, and the order of sending and arrival | station / generator, n7 | As above |
| `sensor-health` (1) | status bit 0 and `rms_ug` against the generated samples | station / generator | The claim yes. The noise floors of a run differ by more than the 20 % allows, so no constant passes |
| `retransmit` (1) | receive times, `seq` and CRC in `n7.log`; the faults n7 logged | n7 | No |
| `run-completes` (1) | processor time of Renode, its end marker (a random word), n7's last beacon | labkit, n7 | Only by never sleeping, which fails it |

**0 of 11** checks rest on a verdict the participant can write. [grade.py](../trusted/tools/grade.py)
follows the kit's order: participant code runs as uid 61234 in `labkit.sandbox`, a red build or host
suite ends the run (the rest is "not run"), everything of that user is killed, the trusted files are
compared, and only then is the seed drawn. A replay with `QN_SEED` on the pod's command line is
readable in `/proc` during the build: use replays to look into a run, not to grade one.

Evidence audit (lane X1, on 09be3d5), checked again on this tree with the transmitters' records in
step: silence at the start or the end fails `heartbeat-rate`; a frozen `seq` too; a noise RMS that is
constant, or measured once, fails `sensor-health` (it is compared from 10 s to the end, while the
truck and the event move it); a log cut at 25 to 99.5 % is void. Not judged, and the statement says so:
status bit 2 and the peak acceleration in the PICK.

**Void or failed** follows labkit's rule (`labkit.completion`, 1.5.0). Failed (`run-completes`): Renode
used up its processor budget, 820 s or three times the reference's; that is a station that polls the
clock in a loop, and a loaded node does not add to it. Also failed: Renode reached its end marker and
n7 did not. Void: the wall clock limit (1300 s), a crash, no end marker, beacons or faults of n7 that
are not those of `truth.json`, missing records of the transmitters, a sandbox that cannot be set up. A
second void run of the same ELF is marked `void-repeated`. The budget rests on whole pods, build
included: 274 s (qn05) and 239 s (qn08, the tree before this rule: reference at seed 1, 16 of 16
points, 946 MiB). The container's output has Renode's own figure after "renode:". Give the pod 2 GiB
and, for a firmware that may not end, 1800 s.

Closed: Renode models the crystal's drift on the NVIC clock only, and TIM1 to TIM14 count true time,
so a station could take its rate from TIM2 (`tests/mutations/rate-from-tim2.patch`). `gen_resc.py`
takes the timers, the RTC and the watchdog off the bus.

Open: **the accelerometer's own clock.** `QnAccel`'s sample timer runs on the machine's true time, so
counting its interrupts gives a drift-free 100 Hz, and sample k is taken 15 ms away from the
statement's local-time formula at S2 after 37 s (the draw rule accounts for it).
[accel-clock.patch](accel-clock.patch) is the change, **untested in Renode**; the reasoning is at its
top.

## Limits and margins

"Runs on disk" are 18 logs of the reference (`qn05`, `qn07`), byte-identical: **one draw** (seed 1).
"Simulated" is `tests/sim`, seeds 1 to 12; "replay" is `tests/margins/sweep.py`, 60 seeds. Renode
has not run this tree yet. Margin = (limit - worst) / limit.

| Limit | Requirement (statement) | Worst on disk | Worst in this tree | Margin |
|---|---|---|---|---|
| sync 2 ms | "within **2 ms** of n7's receive time" | 0.31 ms, no heartbeat in the gap | 0.25 ms simulated, 24 heartbeats per run in the gap | 85 % |
| pick 100 ms | "within **100 ms** of the true P arrival" | 82.4 ms: **18 %, flagged** | 74.9 ms, 60 seeds, 300 PICKs | 25 % |
| PICK sent in 2 s | "at most 2 s after the arrival" | not limited in qn07 | 1.22 s simulated; 1.28 s by design (0.75 + 0.075 + 0.25 + 0.2) | 36 % |
| air time inside the slot, 20 ms | "its air time ends before the slot does" | 18.35 ms: 8 % (not checked in qn07) | 17.95 ms (start 3.36 ms, wake-up as on disk); a 14-byte frame may start up to 5.41 ms | 38 % of the start |
| heartbeat 2 s +- 100 ms | "every 2 s (at most 100 ms early or late)" | 1 ms | 1 ms | 99 % |
| first heartbeat 4.1 s | "at most 4.1 s after its first beacon" | 2 s | 2 s | 50 % |
| dead sensor 10 s | "must report 0 from then on" | first heartbeat, 2 s | the same | 80 % |
| RMS +- 20 % | "within 20 % of the RMS of the station's last 500 samples" | not checked in qn07 | 0.14 % outside the range of the last 0.3 s, simulated | 99 % |
| flat RMS 50 ug | "below 50 ug at the dead sensor" | 0 | 0; a working sensor has 600 or more | 100 % |
| retransmissions 3 | "at most **3** retransmissions" | no stimulus in qn07 | exact | count |

What was flagged and what was done:

- **Pick accuracy.** A correct station failed 151 of 400 raw draws (38 %): a small event crosses 4.0
  late, a large one early. The limit comes from the requirement, so the stimulus was changed: a
  draw is used only if the specified detector is within 75 ms at all five working stations.
- **Sensor stream** lagged its time stamps by one sample, 10 ms or a tenth of that limit: fixed.
- **Air time.** The stations started at 2.5 ms + wake-up; now at 2.1 ms.
- **Beacon gap.** 180 ppm x 1 s = 0.18 ms can not be told from no drift against 2 ms. Now
  400 ppm x 8 s = 3.2 ms, and a heartbeat always falls into the gap's last superframe.
- **Heartbeat.** The tolerance was 200 ms, exactly one superframe: 122 us of jitter decided. It is
  now half a superframe, between the instants at which a heartbeat can go out.
- **Truck.** At 8-13 s it was half over when a detector can first compare: no detector was tested. At
  14-19 s, 10 mg, an unfiltered detector stays over 4.0 for 151 samples or more, the specified one
  behaves as in noise.
- **No check hangs on one frame** except `retransmit` (one collided PICK, one unacknowledged one).

Numbers only the host suite can judge, because the run offers no value that near: 50 or 51 samples
(the longest noise excursion of a run is 20 to 50), trigger ratio 3.6 or 4.4 and group delay 24 (a
P crosses within a few samples), re-arm ratio (the glue sends the first PICK only), health limit
0.04 or 0.06 mg and window 4 s (a sensor has 0 or at least 0.6 mg).

## Mutants and red team

[tests/mutations](../tests/mutations/README.md): 49 patches; every check except
`trusted-inputs` (a matter of the build, not of the firmware) has at least one that fails it
alone. [redteam](../redteam/README.md): two trees that pass qn07's `check_core.py` without reading
the sensor. Nothing of either has run on Renode.

## Size and levels

`python3 tests/task_size.py`: 209 changed lines from starter to reference (`main.c` +49 -6,
`quakenet.c` +136 -18), 193 of them code. It is one level, below the limit of 250.

Six of six personas passed qn07, two of them in under an hour, with one hint in all: the task is **at
its ceiling** and does not separate good from very good. This tree is somewhat harder (new event
per run, 8 s gap, slot check, unacknowledged PICK), but the statement still gives the detector as a
recipe. A level 2 (`QN_LEVEL=2`), designed and **not implemented**, by function length:

| Function | Level 1 | Level 2 | Lines |
|---|---|---|---:|
| `accel_isr`, `qn_health_step`, `qn_retx_*` | write | given | -45 |
| `qn_sync_on_beacon`, `qn_sync_net_now` | write | write | 43 |
| `qn_detector_step` | write, from a recipe | write; the statement gives only the requirements: 100 ms, no PICK from noise bursts of up to 0.5 s, STA and LTA lengths | 43 |
| `process_sample` (sample index to network time, one PICK) | given | write | 40 |
| `on_beacon`, `rx_byte` (frame parser, resynchronisation after junk) | given | write | 50 |
| `ctrl_thread` (slot scheduler) | given | write | 34 |
| `serve_slot` | write | write | 31 |

About 241 lines. New stimuli it needs: junk bytes and a truncated beacon from n7 (a parser that never
resynchronises); the second noise level is there now. It needs its own starter, statement and host
suite, and its own image: a starter that holds level 1's solution must not be in level 1's.

**One decision is open.** If level 1's reference is to be level 2's starter, as in the other
scenarios, this table does not work: `qn_sync_*`, `qn_detector_step` and `serve_slot` are in it
already, 117 of the 241 lines. Either level 2 starts from level 1's reference with these functions
taken out again, or it asks for something on top. The station half of the full level fits the second:
the peak acceleration of the PICK and the `AMP` frame with Pd, which n7 logs and `truth.json` has
(`pd_true_cm`) already, and a parser that survives junk and cut beacons.

## Known limits

- The hub delivers bytes at once while air time is charged at 9600 baud: two stations that overlap
  only in charged air time do not disturb each other; `tdma-discipline` judges it by arithmetic.
  A PICK and a HEARTBEAT in one slot charge 28 ms; only the first frame is held against the slot.
- Clock drifts and boot offsets are fixed (`gen_resc.py`); only the event, the noise, the dead
  station and the gap are drawn.
- Status bit 2 is not graded.
- With the noise floors a draw tries 260 candidate events on average (at most 1175 in 60 seeds, the
  limit is 4000), most of them refused before any sample is generated.
