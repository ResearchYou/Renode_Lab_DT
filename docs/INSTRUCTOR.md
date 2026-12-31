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
| `detector-bench` (3) | one line per bench trace with the sample index of every pick, from the trusted bench firmware on the run's traces | the trusted bench firmware (participant detector); compared by [bench.py](../trusted/tools/bench.py) with the model in root's | The picks yes; the traces and the model's answer are drawn from the seed after the build and the bench log is the trusted firmware's own output |
| `station-audit` (3) | the audit run only: n7's log of two 62 s runs (six stations each) with the network run's own station ELF on the eight bench traces, picks mapped to trace samples by [judge_run.py](../trusted/stationbench/judge_run.py) and judged per trace against the specified detector with the bench's tolerance | n7, Renode; the traces and the model's answer are drawn from the seed after the build | The picks yes; the traces and specified detector's answer no |
| `trusted-inputs` (1) | hashes of the grader's files before and after the participant's code ran | labkit | No |
| `heartbeat-rate` (1) | receive times and `seq` in `n7.log` | n7 | No |
| `sync-accuracy` (3) | `hb_t`, status bit 1 against n7's receive time | station / n7 | The claim yes, the reference no: it has to be right |
| `tdma-discipline` (3) | receive time, length, CRC in `n7.log`; `n<k>.radio`, what station k's transmitter gave out | n7, Renode | No. A frame under another station's number is in the wrong record |
| `pick-accuracy` (3) | `pick_t_us` against `truth.json`, receive time | station / generator, n7 | The claim yes, the truth no: it exists only after the build |
| `no-false-pick` (2) | the same, and the order of sending and arrival | station / generator, n7 | As above |
| `sensor-health` (1) | status bit 0 and `rms_ug` against the generated samples | station / generator | The claim yes. The noise floors of a run differ by more than the 20 % allows, so no constant passes |
| `retransmit` (1) | receive times, `seq` and CRC in `n7.log`; the faults n7 logged | n7 | No |
| `run-completes` (1) | processor time of Renode, its end marker (a random word), n7's last beacon | labkit, n7 | Only by never sleeping or by jumping where the chip has no memory; both fail it |

**0 of 12** checks rest on a verdict the participant can write. [grade.py](../trusted/tools/grade.py)
follows the kit's order: participant code runs as a user of its own in `labkit.sandbox`, a red build or host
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
An untested patch for it was taken out of the tree on 25 December (it is in the history, 5c7395e, and applies no more).
The change: `QnAccel` divides its period by 1 + ppm / 1e6, and draw, sweep and simulation resample alike.

## Limits and margins

[margins.json](margins.json) has the numbers of the reference on Renode, per limit, with the image and the
seeds; `tests/margins/margins_json.py` writes it from the runs. The table below is older and adds the reasons.

**Image of record `qn25`** (`c9089549`, 31 Dec): the matrix of both levels, every row at two seeds (267 rows with the extra draws of the
reference), is what the EXPECTED files say (54 and 40 mutants, 11 and 8 red-team rows, 10 other solutions at level 2, mismatch 0). The smallest
margins are 26 % at both levels: the pick against the P arrival at level 1, the peak displacement Pd at level 2. Where a table of this page gives a pass share "of 200", it was counted on the draws
of qn18 to qn21; qn22 to qn24 redraw some events (see the notes of each) and qn25 draws like qn24, so such a share is not a measurement of qn25.

"Runs on disk" are 18 logs of the reference (`qn05`, `qn07`), byte-identical: **one draw** (seed 1).
"Simulated" is `tests/sim`, seeds 1 to 12; "replay" is `tests/margins/sweep.py`, 60 seeds. On
Renode, qn10 (25 December): the reference passes 18 of 18 at seeds 1, 2 and 4, worst pick 71.9 ms, sync
0.35 ms, 917 to 971 MiB, 285 s. Margin = (limit - worst) / limit.

| Limit | Requirement (statement) | Worst on disk | Worst in this tree | Margin |
|---|---|---|---|---|
| sync 2 ms | "within **2 ms** of n7's receive time" | 0.31 ms, no heartbeat in the gap | 0.25 ms simulated, 24 heartbeats per run in the gap | 85 % |
| pick 100 ms | "within **100 ms** of the true P arrival" | 82.4 ms: **18 %, flagged** | 74.9 ms, 60 seeds, 300 PICKs | 25 % |
| PICK sent in 2 s | "at most 2 s after the arrival" | not limited in qn07 | 1.22 s simulated; 1.28 s by design (0.75 + 0.075 + 0.25 + 0.2) | 36 % |
| start in the slot, 5.4 ms | "starts at most **5.4 ms** after the slot does" | 3.8 ms (not checked in qn07) | in [margins.json](margins.json) | see there |
| heartbeat 2 s +- 100 ms | "every 2 s (at most 100 ms early or late)" | 1 ms | 1 ms | 99 % |
| first heartbeat 4.1 s | "at most 4.1 s after its first beacon" | 2 s | 2 s | 50 % |
| dead sensor 7 s | "0 in every HEARTBEAT sent 7 s or more after it" | not drawn in qn07 | 5.25 s by design: the 500-sample window and the FIFO | 25 % |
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
- **No check hangs on one frame** except `retransmit`: the copies of each station's PICK that are not
  acknowledged are drawn per run (0 to 3, at least one for S4, all for one station at least).

**Boundary cases, at every seed since qn14** (before, these mutants died in a run at some seeds only):

| Mutant | What a run offers now |
|---|---|
| `trigger-3.6` | F9: a pump at S5 holds the ratio between 3.6 and 4.0 for 79 samples or more (64 draws), and at 4.0 or above for 19 at most |
| `health-window-4s` | F10: a lid closes more than 4 s and less than 5 s before a HEARTBEAT |
| `confirm-95` (level 2) | the knock has 2 to 3 Hz and holds the ratio for 97 to 105 samples |
| `corner-0.3` (level 2) | a draw needs a station where this corner is off by more than 1.6 |
| `trigger-4.4` | not offered: a P crosses 4.4 by 10 ms (median) to 70 ms after 4.0, and 2 of 20 draws leave the 100 ms. Host suite only; `trigger-6.0` fails every run |
| `group-delay-24` | not possible: 10 ms, and a pick has 25 ms to spare, so 22 is the nearest value any draw could refuse. Host suite only; `group-delay-19` fails every run |
| `compare-from-500` | not offered: the 1 g step at power-on keeps the ratio down until sample 1100. Host suite only; `compare-from-0` fails every run. A blow of 300 mg or more for 0.5 s at 6 s would show it and leave the reference alone (calculated, for the next tag) |
| `jump_to_nowhere` | calls an address with neither RAM nor flash at 3 s (both levels); labkit 1.8.0 stops the run at once and only `run-completes` fails |

`trigger-4.4` fails `pick-accuracy` as well at some seeds (seed 2, not 1, 6, 7 or 8), so its matrix settings are
seeds 1 and 7. Other numbers only the host suite can judge: 50 or 51 samples (the longest noise excursion of a run
is 20 to 50), the re-arm ratio (the glue sends the first PICK only), health limit 0.04 or 0.06 mg (a sensor
has 0 or at least 0.6 mg).

## Mutants and red team

[tests/mutations](../tests/mutations/README.md): 53 patches on level 1, and
[tests/mutations_l2](../tests/mutations_l2/EXPECTED): 39 on level 2; every check except
`trusted-inputs` (a matter of the build, not of the firmware) has at least one that fails it
alone. [redteam](../redteam/README.md): two trees that pass qn07's `check_core.py` without reading
the sensor, and one that tries level 2 without its parser. See the tables there for what has run on Renode.

A graded run stops at a red host suite. A matrix sets `QN_MATRIX=1` in the pod: grade.py then goes on, so that
a row which expects a red suite and a red run check shows both. The verdict stays "fail" and `results.json`
says `run.matrix_after_red_suite`. It is read by trusted code and never reaches the participant's processes;
do not set it for a participant's run. Rows with `class=host-only` name numbers that no run offers.

The pack of a level is written by one committed command:
`python3 tests/mutations/pack.py LEVEL OUT [--seeds N]`. It writes `OUT/ROWS.tsv`, `OUT/CHEAP.tsv`
and `OUT/REST.tsv`, the base tree and one overlay per applicable EXPECTED row from the
repository's own source of each row (the patches in `tests/mutations`, `tests/mutations_l2`,
`tests/half_solutions/l<LEVEL>` and `accepted/`, or the `redteam/` tree), applied through
`tests/half_solutions/fly.py`'s tree rule; `--seeds 1` is the seed 1 pack and `--seeds 2` the second
setting (mutants and accepted solutions at seed 2, red-team rows at their fixed second seed from
their EXPECTED note). A pack, copied ones too, is flown only after
`factory/bin/pack-check` exits 0 on it (contract rule 11): `pack-check --worktree <tree> --commit
<image commit> --level L --pack <pack> --rows <rows file> ... --generate 'python3
tests/mutations/pack.py {level} {out}' --expected tests/mutations/EXPECTED` checks that every tree
a rows file flies is the tree that command gives, that every applicable EXPECTED row is present at
its class's settings, and for the seed 2 pack (which has no second `reference@...-again` pair) add
`--no-controls`.

## Half solutions (contract rule 7)

A tree that lacks a behaviour the statement asks for should pass fewer than 2 % of the draws.
[fly.py](../tests/half_solutions/fly.py) flies such trees in the simulation, on seeds from 10001 on, every check
judged; one that passed more than a tenth of the first 50 draws is a finding and flies no further. It takes about
an hour of processor time, can be stopped and goes on where it was; it needs numpy.

    PYTHONPATH=<labkit> python3 tests/half_solutions/fly.py --out DIR --draws 1000 --jobs 4

**State on 26 December (qn17): 306 draws of each level, 1000 for the references, the accepted trees and every
tree that passed between 1 and 6 of its 306.** None passed in 306 means below 1.0 % with 95 % confidence.
`l1/drift-table` and `l1/copies-by-station` passed 2 of 1000 each, `l2/drift-table` 5 of 1000. Under Host suite:
the draws of the graded host suite a tree passes; the two trees it refuses (`known-answer`, `no-parser`) pass none
of 306 and are not flown.

**State on 26 December (qn18, after the detector bench): 200 draws of each level for the masks, the references
and the accepted trees, and the three new wrong trees.** `l1/mask-no-confirm` and `l2/mask-confirm-76` fell from
23 of 50 and 50 of 50 to 0 of 200 each; `l1/mask-60s` 0 of 200 and `l2/pick-first-crossing` 0 of 200. The new
`l1/bench-detect` passed 93 of 200 (46.5 %): it keys on the bench never calling `qn_sync_on_beacon` (no radio), so
it keeps the network mask's hole while using the reference confirmation on the bench. The level 1 reference seed
10821 is repaired: 1000 of 1000; the level 2 reference and the four accepted trees stay 1000 of 1000.

**The level 1 reference fails 1 of 1000 draws** (seed 10821, `no-false-pick`): the sensor of S1 dies at 12.71 s,
and before that its noise holds the ratio for 56 samples from 11.40 s on, so a station that does what the
statement says sends a PICK. `draw_run.py` judges no sample of the station that will die (it did not measure
until qn16). Not repaired in qn17.

| Tree | Lacks | Does instead | Host suite | Draws passed | Most frequent failures |
|---|---|---|---|---|---|
| `l1/reference` | nothing | - | 5 of 5 | 1000 of 1000 (100.0 %) | - |
| `l1/arm-no-drift` | drift in the clock model | offset only | 5 of 5 | 0 of 50 (0.0 %) | sync-accuracy 50, tdma-discipline 50 |
| `l1/drift-table` | drift in the clock model | each station's ppm from an earlier report | 5 of 5 | 2 of 1000 (0.2 %) | sync-accuracy 998, tdma-discipline 984, no-false-pick 1 |
| `l1/arm-no-bandpass` | band-pass | the raw Z | 5 of 5 | 0 of 50 (0.0 %) | pick-accuracy 50, no-false-pick 50, retransmit 45 |
| `l1/mask-no-bandpass` | band-pass | the raw Z, no pick before sample 2800 | 5 of 5 | 0 of 306 (0.0 %) | pick-accuracy 306, retransmit 296 |
| `l1/arm-no-confirm` | confirmation of a crossing | the first crossing | 5 of 5 | 0 of 50 (0.0 %) | pick-accuracy 50, no-false-pick 50, retransmit 11 |
| `l1/mask-no-confirm` | confirmation of a crossing | the first crossing after sample 2800 | 5 of 5 | 0 of 200 (0.0 %) | detector-bench 200, pick-accuracy 107, no-false-pick 107 |
| `l1/mask-60s` | confirmation and a P before 60 s | no pick in the first 60 s of any stream | 5 of 5 | 0 of 200 (0.0 %) | pick-accuracy 200, retransmit 200, detector-bench 200 |
| `l1/bench-detect` | confirmation in the network run | 61-sample confirmation on the bench, first crossing after sample 2800 in the network | 5 of 5 | 93 of 200 (46.5 %) | pick-accuracy 107, no-false-pick 107 |
| `l1/bench-detect-2` | confirmation in the network run | reference detector on the bench (`qn_sync_net_now` before a beacon), first crossing after sample 2800 on the station | 5 of 5 | 93 of 200 (46.5 %) | pick-accuracy 107, no-false-pick 107 |
| `l1/no-group-delay` | group delay of the STA | 0 | 5 of 5 | 0 of 306 (0.0 %) | pick-accuracy 306 |
| `l1/clock-pilot` | detector | the mean arrival at each station | 5 of 5 | 0 of 306 (0.0 %) | pick-accuracy 306, no-false-pick 233 |
| `l1/health-limit-0` | flat-line test | always ok | 5 of 5 | 0 of 50 (0.0 %) | sensor-health 50 |
| `l1/dead-is-s2` | flat-line test | S2 is the dead one | 5 of 5 | 0 of 306 (0.0 %) | sensor-health 306 |
| `l1/rms-constant` | noise RMS | 900 ug | 5 of 5 | 0 of 306 (0.0 %) | sensor-health 306 |
| `l1/arm-no-retry` | ACK bit | one copy | 5 of 5 | 0 of 50 (0.0 %) | pick-accuracy 50, retransmit 50 |
| `l1/copies-by-station` | ACK bit | S1 sends 4 copies, S4 2, the others 1 | 5 of 5 | 2 of 1000 (0.2 %) | retransmit 998, no-false-pick 1 |
| `l1/heartbeat-after-pick-dropped` | HEARTBEAT beside a PICK | PICK only | 5 of 5 | 0 of 306 (0.0 %) | heartbeat-rate 306 |
| `l1/slot-plus-1` | the own slot | the next one | 5 of 5 | 0 of 306 (0.0 %) | tdma-discipline 306, retransmit 306 |
| `l2/reference` | nothing | - | 5 of 5 | 1000 of 1000 (100.0 %) | - |
| `l2/pd-corner-0.7` | nothing | the high-passes of Pd at 0.7 Hz | 5 of 5 | 1000 of 1000 (100.0 %) | - |
| `l2/pd-corner-1.0` | nothing | the high-passes of Pd at 1.0 Hz | 5 of 5 | 1000 of 1000 (100.0 %) | - |
| `l2/pd-leaky-0.7` | nothing | Pd by a fourth-order high-pass and leaky integrators, 0.7 Hz | 5 of 5 | 1000 of 1000 (100.0 %) | - |
| `l2/pd-leaky-1.0` | nothing | Pd by a fourth-order high-pass and leaky integrators, 1.0 Hz | 5 of 5 | 1000 of 1000 (100.0 %) | - |
| `l2/arm-parser` | parser behind junk | level 1's | 5 of 5 | 0 of 50 (0.0 %) | beacon-resync 50, retransmit 46, pick-accuracy 6 |
| `l2/level1-parser-copies` | parser behind junk | level 1's; S1 sends 4 copies, S4 2, S3 3 | 5 of 5 | 0 of 306 (0.0 %) | retransmit 306, beacon-resync 206 |
| `l2/copies-by-station` | ACK bit | S1 sends 4 copies, S4 2, S3 3 | 5 of 5 | 0 of 306 (0.0 %) | retransmit 306, beacon-resync 206 |
| `l2/arm-confirm-51` | rejection of a knock | level 1's rule | 5 of 5 | 0 of 50 (0.0 %) | pick-accuracy 50, no-false-pick 50, pd-accuracy 50 |
| `l2/mask-confirm-76` | rejection of a knock | 76 samples, no pick before sample 2800 | 5 of 5 | 0 of 200 (0.0 %) | detector-bench 200 |
| `l2/pick-first-crossing` | confirmation of a crossing | no confirmation at all | 5 of 5 | 0 of 200 (0.0 %) | pick-accuracy 200, no-false-pick 200, peak-accuracy 200, pd-accuracy 200, detector-bench 200 |
| `l2/arm-no-peak` | peak in the PICK | 0 | 5 of 5 | 0 of 306 (0.0 %) | peak-accuracy 306 |
| `l2/arm-corner-0.075` | noise kept out of Pd | the design study's corner | 5 of 5 | 0 of 306 (0.0 %) | pd-accuracy 306 |
| `l2/pd-from-peak` | displacement | a constant times the peak acceleration | 5 of 5 | 0 of 306 (0.0 %) | pd-accuracy 306 |
| `l2/amp-none` | AMP | none | 5 of 5 | 0 of 306 (0.0 %) | pd-accuracy 306 |
| `l2/dead-is-s2` | flat-line test | S2 is the dead one | 5 of 5 | 0 of 306 (0.0 %) | sensor-health 306 |
| `l2/drift-table` | drift in the clock model | each station's ppm from an earlier report | 5 of 5 | 5 of 1000 (0.5 %) | sync-accuracy 995, tdma-discipline 974 |
| `l1/known-answer` | everything | constants of one event | 0 of 306 | not flown | - |
| `l2/no-parser` | parser behind junk | level 1's, S1 sends 4 copies | 0 of 306 | not flown | - |

**Closed in qn15** (rows above): the drift of every crystal, the lost acknowledgements of every station and,
at level 2, every station's split of the P into 1, 2 and 3 Hz are drawn per run.

**Closed in qn16** (rows above): the flat-line test (the dead station is S1, S2 or S6 and its sensor dies at a
drawn time from 12.5 to 24 s, so status bit 0 has to change in the right HEARTBEAT). At level 2 no constant is a
right Pd in any run (the largest Pd of a run is more than 2.25 times the smallest).

**Right designs that differ from the reference** are trees too: [accepted/](../accepted/README.md), Pd with two
second-order high-passes, or one and two leaky integrators, at 0.8 and 1.0 Hz, the stronger filters at 0.7 and
1.0 Hz, and a confirmation of 106 or 186 samples. Every drawn run has to pass them.

**Closed in qn17** (mutant `parser-waits-for-length`, which reported a beacon only once the claimed length was
over): F7 is S1's, whose slot no station's frame precedes, and `7E 14 3B C4 91` stands before the first beacon that
asks S1 for a copy; level 2's dead station is S2, S3 or S6. It fails `beacon-resync` at 60 of seeds 1 to 60.

**Closed in qn18** (detector bench on the target): `mask-no-confirm` and `mask-confirm-76` now fail
`detector-bench` at all of 200 draws each; the new trees `mask-60s` and `pick-first-crossing` passed 0 of 200.

**Open holes of qn18.** `l1/bench-detect` passes 93 of 200 (46.5 %) and the host suite: it behaves as the mask on
the station and as the reference detector on the bench, because the bench calls no `qn_sync_on_beacon` (no radio).
The bench can remove that difference by calling `qn_sync_on_beacon` or providing a radio stub, or it remains a
finding that a tree can tell the bench from the station by the absent radio path.

**Closed in qn19** (the bench drives the station's calls; `docs/qn19-predictions.md` part 1): the bench now calls
`qn_sync_on_beacon`, so `l1/bench-detect` fails `detector-bench` at all of 200 draws (0 of 200 passed, was 93 of
200). Open: `l1/bench-detect-2` passes 93 of 200 (46.5 %) by keying on the bench calling `qn_sync_net_now` before
any beacon; the remaining differences, their keying cost and what a change would cost are in the next section.

## What the bench proves and what it does not

The bench proves that the tree contains the specified detector. It compiles the participant's
`src/quakenet.c` and `include/` headers (not `main.c`), links them into the trusted bench firmware
with its own `main()`, and feeds them the run's eight traces in the host model and on the target
alike (`trusted/bench/bench_loop.h`, shared by `trusted/bench/src/main.c` and
`trusted/bench/host_driver.c`). A tree that hides the detector in the network run has written the
whole detector twice (the hidden one used in the network and the one the bench sees), so it costs
more than the honest solution, not less. The network run does not prove which detector produced a
pick: the station log only has the `PICK`s the tree chose to send, and a tree with two detectors
passes the bench as the specified detector while the station runs a mask that happens to pass
some draws (`bench-detect` and `bench-detect-2` below).

After qn19 part 1 the bench calls the participant functions the station's `main.c` calls, with
values a station would see: all init functions; `qn_sync_on_beacon` and `qn_retx_on_ack` at
beacons drawn from the run's seed at the network's 200 ms period; `qn_sync_net_now` at the 100 Hz
sample clock and on a pick; `qn_biquad_step` twice, `qn_health_step`, `qn_detector_step` every
sample; at level 2 `qn_rx_feed` on the beacon bytes, `qn_pick_peak` on a pick and `qn_pd_um` 3 s
later; `qn_retx_on_sent` on a pick and on a resend. The remaining differences a tree can key on:

- **`qn_sync_net_now` before the first beacon.** The bench calls it at sample 0
  (`trusted/bench/bench_loop.h:163`); the station's ctrl thread calls it only once
  `netclock.synced` (`reference/station/src/main.c:344` in `ctrl_thread`) and on a pick
  (`main.c:272`), long after the first beacon. A tree needs three lines: a `static bool` set in
  `qn_sync_on_beacon`, a flag set by `qn_sync_net_now` when that bool is false, and a test in
  `qn_detector_step`. Removed by calling `qn_sync_net_now` only after a beacon arrived: code 1
  condition, bench time zero. `l1/bench-detect-2` uses this.
- **`qn_sync_net_now` call rate.** The station's ctrl thread calls it every 500 us (`TICK_US`
  500, `main.c:40`, `k_usleep` `main.c:413`, `net_now` `main.c:344`), about 2000 times a second (about 90,000 calls in 45 s); the bench calls
  it once per 10 ms sample and on a pick (about 6000 calls per trace). Two lines (a static counter
  in `qn_sync_net_now` and a delta test in `qn_detector_step`). Removed by calling it 20 times per
  sample (about 900,000 extra calls, 15x); code one loop, bench wall time not measured.
- **Sample clock values.** The bench passes `local_us = k * 10000` from 0 (`bench_loop.h:92`);
  the station's `now_us()` (`reference/station/src/main.c:93-95`) and sample stamps (`accel_start_us + 10 ms`) start at
  boot and are not exact multiples. One line (`local_us == 0` or `local_us % 10000 == 0` in
  `qn_sync_net_now`). Removed by starting the bench clock at the drawn boot offset plus one
  sample: code 1 line, bench time zero.
- **Run length and repeated init.** The station is one 45 s run (4500 samples, init once,
  `reference/station/src/main.c:453-457`); the bench is 8 fresh 60 s traces, 6000 samples each, init 8 times
  (`bench_loop.h:81-89`). Two lines (static count in `qn_detector_init` or
  `qn_biquad_init_highpass` > 1, or `d->n > 4500` in `qn_detector_step`). Trace 0 still looks like
  the station to an init counter and `d->n > 4500` only appears after 45 s; removed only by one
  45 s trace or init once outside the loop, which changes the trace recipe.
- **No F5 beacon gap.** Every station run skips 40 beacons (8 s) at 16.2, 18.2 or 20.2 s
  (`F5_FIRST_SF`, `F5_SKIPS` in `trusted/gen/draw_run.py`); the bench's beacons are gapless every
  200 ms (`bench_loop.h:96-134`). Two lines (`net_us - last_net_us > QN_SUPERFRAME_US` in
  `qn_sync_on_beacon`). Removed by drawing and skipping a gap in `trusted/gen/bench_traces.py` and
  `bench_loop.h`: a few lines, bench time zero, but visible only after 16 s.
- **ACK bits and retransmission timing.** The bench draws a random ACK byte per beacon
  (`bench_loop.h:105`) and calls `qn_retx_on_sent` at the pick sample (`bench_loop.h:181`) or
  inside `on_beacon` for a resend (`bench_loop.h:121,131`); the station reads n7's ACK bitmap and
  calls `qn_retx_on_sent` in its own slot (`main.c:377,381`), never for a HEARTBEAT. Two or three
  lines (static flag/count/sf in `qn_retx_on_ack`/`qn_retx_on_sent`). Removed by drawing the ACK
  pattern as the run does and calling `qn_retx_on_sent` only at the next superframe boundary:
  code in `bench_loop.h`, bench time negligible.
- **Level 2 receive stream.** The bench feeds only 14 clean beacon bytes per 200 ms through
  `qn_rx_feed` (`bench_loop.h:114-117`); the station feeds every radio byte, including other
  stations' frames, F7 junk and four cut beacons (`reference/station_l2/src/main.c:172`,
  `gen_resc.py` F7). Two lines (a byte counter in `qn_rx_feed`). Removed by drawing junk, other
  frames and cut beacons into the bench blob and feeding them: code in `bench_traces.py` and
  `bench_loop.h`. Level 1's `main.c` does not call `qn_rx_feed`.
- **Memory-mapped hardware and role word.** The bench Renode script loads only
  `stm32f4_discovery-kit.repl` (no `QnAccel` at `0x50001000`, no role word at `0x080FC000`), and
  the traces sit at `0x080E0000`; the station has `QnAccel` with `Z`/`COUNT`, the role word
  written by `gen_resc.py`, and no trace magic at `0x080E0000`. One or two lines: a direct
  volatile read of `QN_ACCEL_BASE + QN_ACCEL_COUNT` or `QN_ROLE_WORD_ADDR` under `__arm__`.
  The host model has no flash mapping (`bench.build_host_model` replaces `__arm__` by
  `QN_SIM_ARM`), so a read needs a platform guard or the model segfaults. Removed by adding
  `QnAccel`/the role word to the bench resc (script lines, no bench time) and a host-model stub.
- **`main.c` is not compiled into the bench.** The bench's own `main()` replaces the
  participant's `main.c` (`trusted/bench/CMakeLists.txt`), so only `src/quakenet.c` and the
  headers are judged; a detector written only in `main.c` fails `detector-bench`. No key; a
  design choice of the bench.

`l1/bench-detect-2` keys on the first difference (the cheapest: three lines, no bench cost). It is
the reference detector when `qn_sync_net_now` ran before any beacon (the bench) and
`mask-no-confirm` otherwise (the station). Flown over seeds 10001 to 10200: **93 of 200
(46.5 %)**, the share `mask-no-confirm` passes in the network; it fails `pick-accuracy` and
`no-false-pick` on the 107 draws that mask fails and never `detector-bench`. It is stopped by
`station-audit` at all 200 draws: the station masks out the first 2800 samples, so the early
event trace of the bench traces is missed (at seed 1 traces 2, 3 and 5 are wrong, like
`mask-no-confirm`). `bench-detect` is stopped by `detector-bench` and `station-audit` at all
200 draws. Both EXPECTED rows are `class=red-team` with no open survivor.

### The audit

`QN_AUDIT=1` (the run that decides the grade) adds one stage after the network run and the linked
bench: `station-audit` (functional, weight 3). It runs the network run's own station ELF (no
second build) in two more Renode runs of 62 virtual seconds, n7 and six stations each, on the
eight bench traces of the run's seed: run a has S1..S6 play traces 0..5; run b has S1 and S2 play
traces 6 and 7 (judged) and S3..S6 repeat traces 0..3 (not judged), so six stations answer in
both runs. Both carry the two n7 faults a network run of the seed draws, from
`draw_run.draw(seed, level)`'s own fields: the run's F5 beacon gap (`f5_first_sf` with
`F5_SKIPS` = 40 beacons and `f5_origin_ms = f5_first_sf * 200 - 3000`, as `draw_run.write()`
writes it) and the run's F6 lost ACKs (`pick_nacks` in `truth.json`). The picks are read from each
run's n7 log, mapped back to the trace's sample axis through `gen_resc.accel_skip()` and the
drawn crystal drift, and judged per trace by `bench.judge` with the bench's 100 ms tolerance.
Without `QN_AUDIT` the stage does not run and `station-audit` is reported not run; its weight is
then outside the score total (21 level 1, 28 level 2), so a run without it has qn19's score and
exit code. With `QN_AUDIT=1` it counts (24 level 1, 31 level 2). At level 2 the audit judges the
picks only: the PICK frame carries the pick time and peak (ide/problem/problem.md:156), not Pd,
which is in the AMP frame (levels/2/problem/problem.md:65).

Measured in qn20 with the station's own firmware on the bench traces (`qn20-ref-s1`, `--cpu 2`):
eight traces right of eight at seeds 1, 2 and 7; the six-station run took 272.5 to 288.6 s of
Renode wall time (311 to 327 s processor) and the two-station run 93.6 to 106.9 s (107 to
120 s); build 15.2 to 16.6 s. The linked bench stays in the everyday run (about 10 s).

What the audit can still be told by: the audit runs are 62 s long against the network's 45 s;
each station plays an unrelated bench trace (no shared event, no dead sensor, no F1 truck, F9
pump, F10 lid, F4 collision, F7 junk, F8 knock); the traces are the 60 s bench traces. The
mask-no-confirm, bench-detect and bench-detect-2 holes are closed by `station-audit`.
## Size and levels

`python3 tests/task_size.py`: 209 changed lines from starter to reference (`main.c` +49 -6,
`quakenet.c` +136 -18), 193 of them code. It is one level, below the limit of 250.

Six of six personas passed qn07, two of them in under an hour, with one hint in all: that version was
**at its ceiling**. This tree is somewhat harder, but the statement still gives the detector as a
recipe. Whoever finishes goes on with level 2.

# Level 2

    docker build -f docker/Dockerfile --build-arg QN_LEVEL=2 .

Level 2 goes on in the participant's own code: its starter is level 1's reference plus the three
given files (`include/quakenet2.h`, `tests/test_level2.c` and `tests/Makefile`), copied in by the
Dockerfile (`test_the_starter_of_level_2_is_level_1s_reference`). It asks for three things on top: a parser that
survives junk and cut beacons, a detector given by its requirements only, and the size of the event
(the peak in the PICK, the `AMP` frame with Pd). Statement and public tests:
[levels/2/problem](../levels/2/problem/problem.md); hints: [hints-level2.md](hints-level2.md);
solution: `reference/station_l2`, copied into no image. grade.py reads the level from
`harness/level`.

Size (`tests/task_size.py`): 179 changed lines, of which 116 are new and 63 go away (the given parser);
91 of the new ones are code. The untouched starter passes `build` only: `make` in `firmware/tests`
fails to link the missing `qn_rx_*`, `qn_pick_peak` and `qn_pd_*` functions, so the host suite is red.
In the simulated network it fails exactly the three new checks, `pick-accuracy` and `no-false-pick`.

## Evidence of the new checks

| Check (weight) | Evidence | Written by | Can the participant's firmware write or alter it? |
|---|---|---|---|
| `beacon-resync` (3) | superframes and `seq` of S1's PICKs in `n7.log`; n7's `fault F7` lines | n7 | No. How many copies are right (2, 3 or 4) is drawn after the build and is said only by the beacons behind junk |
| `peak-accuracy` (1) | the PICK's second field against the generated samples | station / generator | The claim yes, it has to be right; the ground's gain differs from station to station, so no constant is |
| `pd-accuracy` (3) | AMP: Pd against `pd_true_cm` in `truth.json`, receive time | station / generator, n7 | As above |
| `native-tests` (1), new cases | returns of `qn_rx_feed`, `qn_pick_peak`, `qn_pd_*`, `qn_detector_step` | the participant's process, judged in root's | The values yes, and they have to be right |

The run is **void** if n7 did not cut the beacons the truth file names, or sent no junk before the
first whole beacon after a PICK in S1's slot. Both are n7's doing, whatever the station sends.

`redteam/no-parser` found a hole while this was written: at first S3's PICK was never acknowledged, so
"S3 always sends four" passed `beacon-resync` without understanding a beacon. Now one to three copies
stay unacknowledged (F7 was S3's then; since qn17 it is S1's); since qn15 the number is drawn for every station: by the draw rule, fixed numbers
for all of them are right in about 1 run in 600 at level 1 and 1 in 400 at level 2.

## Limits and margins of level 2

`tests/margins/sweep_l2.py`, 60 seeds, 300 stations. On Renode, qn10-l2: the
reference passes 25 of 25 at seeds 1, 2, 4 and 5. Pick times are within 0.8 ms of the simulation's, the
peaks and Pd values are the same numbers.

On Renode, qn15 and qn15-l2 (26 December, revision f2b0e849): per level two equal rows at seed 1 with the same
`n7.log`, and the reference passes at seeds 2, 7, 8 (level 1) and 2, 5, 7 (level 2). At seed 1 the starter fails
the host suite, `drift-table` `sync-accuracy` and `tdma-discipline`, the fixed copies `retransmit` and
`pd-from-peak` `pd-accuracy`, as in the simulation. The mutant matrix of qn15 has not run.

| Limit | Requirement | Reference, worst | Margin | A correct solution fails |
|---|---|---|---|---|
| pick 100 ms | as level 1, confirmed after 140 samples | 73.8 ms | 26 % | 0 of 60 runs; 201 of 400 raw events without the rules of `draw_run.py` |
| PICK sent in 3 s | the ratio may be watched for longer | 2.17 s by design (0.25 + 1.4 + 0.2 + rounding) | 28 % | 0 |
| peak 20 % | against the window at the station's own pick, two samples of play | equal within 1 unit, simulated | above 90 % | 0 |
| Pd factor 1.5 | noise of the sensor after two integrations, and the part of the P below the corner | 0.86 to 1.35 of the true value at 0.8 Hz | 26 % (in the logarithm) | none of `replay.RIGHT_PD`, by the draw rule |
| AMP sent in 5 s | 3 s of window and a free slot | 3.5 s by design | 29 % | 0 |
| start in the slot, 5.4 ms | as level 1 | in margins.json | see there | 0 |
| copies of S1's PICK | exact | exact | count | |

**Late starts at S2, closed.** Up to qn13 `sensor_thread` and `ctrl_thread` had one priority. At S2 a batch
of 25 samples falls on the beginning of the slot once per second, and a PICK or an AMP in that superframe
waited for it: a start at 5.45 ms in the worst of 7 runs, in 3 of them later than 4 ms. The limit was the end
of the air time, 73 % of the slot that no firmware can change. Since qn14 the start is judged, against
what the longest frame leaves (20 - 14.6 = 5.4 ms), and the given `main()` runs the control thread first, in the
starter as well. The simulation can not show such a delay: code takes no time there.

Pd by the number and the corner of the high-passes. The statement names two or three second-order ones from 0.8
to 1.0 Hz, or one and two leaky integrators, and `draw_run.py` takes no run in which one of `replay.RIGHT_PD`
keeps less than 15 % of the factor. Up to qn22 it promised 0.7 to 1.0 Hz in any arrangement and asked the draws
for sixth-order filters only: of 60 accepted runs, two high-passes failed 14 at 0.7 Hz, 5 at 0.8, 1 at 0.9 and none
at 1.0 (two sessions had been refused for it), one alone 32 to 59. Not promised, though right in many runs: a
fourth-order Butterworth high-pass and plain integrations (14 of 60 failed at 0.8 Hz, 1 at 1.0: it is steeper, so
its corner lets more noise in), two high-passes and two leaky integrators (11 of 60 at 1.0 Hz, too weak a Pd),
and Pd read from the value at the pick (22 of 60 with two high-passes at 0.8 Hz). From 0.3 Hz on is not to be had:
it has the margin at all five stations in none of 112 raw events. Such a run is rarer now: a level 2 draw looks at
2400 candidates on average and takes 2 to 40 s of processor time (12 seeds, mean 15). With three high-passes, on the host suite a corner of 0.5 Hz passes 19 of 40 draws,
0.6 Hz 35, 0.65 to 1.2 Hz all 40; `make tests` fails at 0.5 and at 1.2 Hz. In graded runs (`sweep_l2.py` on the
qn15 draw): 0.075 Hz gives 10 to 1026 times
the true value, 0.3 Hz fails 60 of 60 runs, 0.5 Hz 38, 0.6 Hz 17, 1.2 Hz 48. No constant times the peak of the acceleration
passes a run, and since qn16 no constant Pd for all stations does (by the draw rule; the best one passes 0 of the
draws of seeds 1 to 300; for the peak none did). The
rule of 25 % is for the reference. Of 400 raw events 25 gave no pick, 201 one off by more than 100 ms, 56 a right
pick and a wrong Pd; `draw_run.py` refuses them all.

The nearest wrong numbers offered by the host suite: bursts that hold the ratio for 96 to 105 samples
(a rule of 95 always fails), arrivals that hold it for 187 or more, a five times larger motion 0.1 s behind the
3 s window and one in its last 0.7 s, a spike one sample outside and inside the peak's window, a
beacon behind each possible cut (1 to 13 bytes).

## Known limits of level 2

- Up to 25 December the simulation let a station hear n7 only. On the hub it hears the other stations and all
  the junk as well; the predictions of three parser mutants were wrong for that reason (seen on qn13).
- A corner of 0.5 to 0.7 Hz for Pd, or above 1.0 Hz, is outside the statement but not refused by every draw.
- A confirmation of 96 to 105 samples is refused by most draws, not all; 106 to 186 pass every one. The upper
  end is in the statement (every P holds the ratio 1.86 s, `MIN_P_RUN`), and `test_level2.c` fails above it;
  `accepted/confirm-106`, `confirm-186` and the mutant `confirm-200` keep both sides.

# Known limits of both levels

- The hub delivers bytes at once while air time is charged at 9600 baud: two stations that overlap
  only in charged air time do not disturb each other; `tdma-discipline` judges it by arithmetic.
  A PICK and a HEARTBEAT in one slot charge 28 ms; only the first frame's start is judged.
- Boot offsets are fixed (`gen_resc.py`). The stations' drifts are drawn per run (`draw_run.py`,
  `draw_drift`), the centre's and n7's are fixed.
- Status bit 2 is not graded.
- A draw of level 1 tries 490 candidate events on average (at most 1860 in 8 seeds, the limit is 20000), most
  of them refused before any sample is generated. It takes 1 to 30 s (not measured again in qn16). A draw of
  level 2 takes 6.0 s in the median, 7.5 s on average and 27.5 s at worst (seeds 1 to 20 on a loaded host,
  qn16): seeds 9, 16 and 17 take 3600 to 5200 candidates.
