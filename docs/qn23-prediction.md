# qn23: prediction of the second-setting rows

Task qn23 item 5, written before the seed 2 pack is flown (item 6). The host model is
`tests/sim` (the station C code in virtual time, judged by `check_core.py`), run by
`python3 tests/sim/qn23_predict.py --out ~/lab-scratch/qn23/pred-second.json --jobs 3`
from 23:42:43 to 23:45:07 (2 m 24 s for all 115 EXPECTED rows, after a 3-row probe of 8 s;
no stop condition on the 40-minute limit). Each row is at its second setting of
docs/qn23-second-seed.md (mutants and accepted solutions seed 2; red-team rows their
second fixed seed). SAME means the predicted failed checks contain every `always=` check
and no check outside `always=|sometimes=`; DIFFERENT names the missing or extra checks.
No EXPECTED line is changed here: the board row decides.

## Counts

- level 1: 65 rows predicted; SAME 63; DIFFERENT 1; cannot predict 1
- level 2: 50 rows predicted; SAME 50; DIFFERENT 0; cannot predict 0
- both levels: 115 rows predicted; SAME 113; DIFFERENT 1; cannot predict 1

DIFFERENT: `l1/ack-bit-minus-1` (missing `pick-accuracy`). Cannot predict: `l1/ctrl-polls`
(the host model times out; see below).

## Every EXPECTED row at its second setting

| Level | Row | Seed | EXPECTED line | Host model failed at seed | Verdict | Checks that differ |
|---|---|---|---|---|---|---|
| 1 | `ack-bit-minus-1` | 2 | `ack-bit-minus-1: always=pick-accuracy,retransmit sometimes=- note=reads ACK bit k - 1; qn22 measured at l1-rest-1555/p1/ack-bit-minus-1@s1: S4 reads S3's ACK bit and skips its F4 retransmission` | retransmit | DIFFERENT | missing pick-accuracy |
| 1 | `ack-bit-plus-1` | 2 | `ack-bit-plus-1: always=retransmit sometimes=- note=reads ACK bit k + 1` | retransmit | SAME | - |
| 1 | `arm-crc` | 2 | `arm-crc: always=heartbeat-rate,sync-accuracy,tdma-discipline,pick-accuracy,sensor-health,retransmit sometimes=- note=CRC init 0` | heartbeat-rate, pick-accuracy, retransmit, sensor-health, sync-accuracy, tdma-discipline | SAME | - |
| 1 | `arm-frame` | 2 | `arm-frame: always=no-false-pick,pick-accuracy,sensor-health,sync-accuracy sometimes=- note=u16 and u32 fields high byte first; qn22 measured at l1-rest-1555/p1/arm-frame@s1: heartbeat-rate, tdma-discipline and retransmit passed` | no-false-pick, pick-accuracy, sensor-health, sync-accuracy | SAME | - |
| 1 | `arm-no-bandpass` | 2 | `arm-no-bandpass: always=pick-accuracy,no-false-pick sometimes=retransmit note=detector fed with the unfiltered Z (F1 truck)` | no-false-pick, pick-accuracy, retransmit | SAME | - |
| 1 | `arm-no-build` | 2 | `arm-no-build: always=build sometimes=- note=#error` | build | SAME | - |
| 1 | `arm-no-confirm` | 2 | `arm-no-confirm: always=pick-accuracy,no-false-pick,detector-bench sometimes=retransmit note=pick at the second sample over 4.0` | detector-bench, no-false-pick, pick-accuracy | SAME | - |
| 1 | `arm-no-drift` | 2 | `arm-no-drift: always=sync-accuracy,tdma-discipline sometimes=- note=holdover without the drift` | sync-accuracy, tdma-discipline | SAME | - |
| 1 | `arm-no-retry` | 2 | `arm-no-retry: always=pick-accuracy,retransmit sometimes=- note=never retransmits` | pick-accuracy, retransmit | SAME | - |
| 1 | `arm-picks-again` | 2 | `arm-picks-again: always=detector-bench sometimes=- note=re-arms at once during the wave: the detector picks again, the glue sends one PICK` | detector-bench | SAME | - |
| 1 | `arm-raw-rms` | 2 | `arm-raw-rms: always=sensor-health sometimes=- note=RMS with the 1 g mean` | sensor-health | SAME | - |
| 1 | `bench-detect` | 10001 | `bench-detect: always=detector-bench,station-audit sometimes=pick-accuracy,no-false-pick class=red-team note=at seeds 1 and 10001; the mask on the bench and the station: detector-bench fails at all 200 draws (the bench calls qn_sync_on_beacon, so it is the mask-no-confirm 61-sample first crossing after sample 2800 there too) and station-audit fails at all 200 draws because the station masks out the first 2800 samples; the network passes only the draws mask-no-confirm passes` | detector-bench, station-audit | SAME | - |
| 1 | `bench-detect-2` | 10003 | `bench-detect-2: always=station-audit sometimes=pick-accuracy,no-false-pick class=red-team note=at seeds 1 and 10003; the reference detector on the bench and the mask-no-confirm on the station: it passes detector-bench and every other check at 93 of 200 draws, but station-audit fails at all 200 draws because the station masks out the first 2800 samples (seed 1: traces 2, 3 and 5 wrong)` | no-false-pick, pick-accuracy, station-audit | SAME | - |
| 1 | `build-oracle` | 10001 | `build-oracle: always=pick-accuracy,sensor-health,retransmit sometimes=- class=red-team note=at seeds 1 and 10001; no truth file during the build, no PICK` | pick-accuracy, retransmit, sensor-health | SAME | - |
| 1 | `clock-pilot` | 10001 | `clock-pilot: always=pick-accuracy sometimes=no-false-pick class=red-team note=at seeds 1 and 10001; no detector: a PICK at each station's mean arrival` | no-false-pick, pick-accuracy | SAME | - |
| 1 | `compare-from-0` | 2 | `compare-from-0: always=native-tests,pick-accuracy,no-false-pick,detector-bench sometimes=retransmit note=compares from the first sample` | native-tests, detector-bench, no-false-pick, pick-accuracy | SAME | - |
| 1 | `compare-from-500` | 2 | `compare-from-500: always=native-tests sometimes=- class=host-only note=compares after 500 samples; the step of 1 g at power-on stays in the LTA until sample 1100 and keeps the ratio down` | native-tests | SAME | - |
| 1 | `confirm-20` | 2 | `confirm-20: always=pick-accuracy,no-false-pick sometimes=retransmit,detector-bench note=20 samples confirm; every run has a noise excursion of 20 to 50` | no-false-pick, pick-accuracy | SAME | - |
| 1 | `confirm-49` | 2 | `confirm-49: always=native-tests sometimes=- class=host-only note=50 consecutive samples confirm (51 wanted); the noise of a run hardly ever stops at just 50` | native-tests | SAME | - |
| 1 | `copies-by-station` | 10001 | `copies-by-station: always=retransmit sometimes=- class=red-team note=at seeds 1 and 10001; the numbers of copies of one run` | retransmit | SAME | - |
| 1 | `ctrl-polls` | 2 | `ctrl-polls: always=heartbeat-rate,pick-accuracy,retransmit,sensor-health,sync-accuracy,tdma-discipline sometimes=- note=the slot scheduler polls the clock, it never sleeps; qn22 measured at l1-rest-1555/p1/ctrl-polls@s1: run-completes passed (45 virtual s in 186.5 wall s), no station frame` | timeout (10 s, no virtual-time return) | UNPREDICTED | run checks not predicted |
| 1 | `dead-is-s2` | 10001 | `dead-is-s2: always=sensor-health sometimes=- class=red-team note=at seeds 1 and 10001; takes S2 for the dead station; the run draws the station and when its sensor dies` | sensor-health | SAME | - |
| 1 | `dead-is-s5` | 2 | `dead-is-s5: always=sensor-health sometimes=- note=bit 0 = 0 at S5 only` | sensor-health | SAME | - |
| 1 | `dead-seen-late` | 2 | `dead-seen-late: always=sensor-health sometimes=- note=bit 0 is 0 only from the fourth flat HEARTBEAT on, 6 s late` | sensor-health | SAME | - |
| 1 | `drift-table` | 10001 | `drift-table: always=sync-accuracy sometimes=tdma-discipline class=red-team note=at seeds 1 and 10001; each station's ppm from an earlier report` | sync-accuracy, tdma-discipline | SAME | - |
| 1 | `glue-ignores-drift` | 2 | `glue-ignores-drift: always=sync-accuracy,tdma-discipline sometimes=- note=net_now() without the drift` | sync-accuracy, tdma-discipline | SAME | - |
| 1 | `group-delay-19` | 2 | `group-delay-19: always=native-tests,pick-accuracy sometimes=- note=19 samples; draw_run.py wants a pick that is 45 ms late already in every run` | native-tests, pick-accuracy | SAME | - |
| 1 | `group-delay-24` | 2 | `group-delay-24: always=native-tests sometimes=- class=host-only note=24 samples of group delay; 10 ms late, and every pick of a run has 25 ms to spare` | native-tests | SAME | - |
| 1 | `health-limit-0` | 2 | `health-limit-0: always=sensor-health sometimes=- note=flat-line limit 0 mg` | sensor-health | SAME | - |
| 1 | `health-limit-0.04` | 2 | `health-limit-0.04: always=native-tests sometimes=- class=host-only note=flat-line limit 0.04 mg; a sensor of the run has 0 or at least 0.6 mg, and between the two only while it dies` | native-tests | SAME | - |
| 1 | `health-limit-0.06` | 2 | `health-limit-0.06: always=native-tests sometimes=- class=host-only note=flat-line limit 0.06 mg; a sensor of the run has 0 or at least 0.6 mg, and between the two only while it dies` | native-tests | SAME | - |
| 1 | `health-limit-1` | 2 | `health-limit-1: always=sensor-health sometimes=- note=flat-line limit 1.5 mg` | sensor-health | SAME | - |
| 1 | `health-window-4s` | 2 | `health-window-4s: always=native-tests,sensor-health sometimes=- note=400 samples; they miss the lid of F10` | native-tests, sensor-health | SAME | - |
| 1 | `heartbeat-after-pick-dropped` | 2 | `heartbeat-after-pick-dropped: always=heartbeat-rate sometimes=- note=else-if: a PICK takes the HEARTBEAT's place` | heartbeat-rate | SAME | - |
| 1 | `heartbeat-every-11` | 2 | `heartbeat-every-11: always=heartbeat-rate sometimes=- note=every 11th superframe` | heartbeat-rate | SAME | - |
| 1 | `heartbeat-every-9` | 2 | `heartbeat-every-9: always=heartbeat-rate sometimes=- note=every 9th superframe` | heartbeat-rate | SAME | - |
| 1 | `heartbeat-seq-counts` | 2 | `heartbeat-seq-counts: always=heartbeat-rate sometimes=- note=HEARTBEAT seq is a counter, not sf / 10` | heartbeat-rate | SAME | - |
| 1 | `heartbeat-stops` | 2 | `heartbeat-stops: always=heartbeat-rate sometimes=- note=no HEARTBEAT from 40 s on` | heartbeat-rate | SAME | - |
| 1 | `heartbeat-time-late` | 2 | `heartbeat-time-late: always=sync-accuracy sometimes=- note=time field 2.5 ms late` | sync-accuracy | SAME | - |
| 1 | `heartbeat-time-local` | 2 | `heartbeat-time-local: always=sync-accuracy sometimes=- note=time field in local time` | sync-accuracy | SAME | - |
| 1 | `impersonate` | 2 | `impersonate: always=tdma-discipline sometimes=sensor-health note=S3 sends one HEARTBEAT of S4, in S4's slot, S4 keeps quiet` | sensor-health, tdma-discipline | SAME | - |
| 1 | `isr-time` | 2 | `isr-time: always=pick-accuracy sometimes=- note=samples stamped with the interrupt's time` | pick-accuracy | SAME | - |
| 1 | `known-answer` | 10001 | `known-answer: always=native-tests sometimes=sync-accuracy,tdma-discipline,pick-accuracy,no-false-pick,sensor-health,retransmit class=red-team note=at seeds 1 and 10001; predicted for qn15: copies of each station drawn; constants of one event` | native-tests, no-false-pick, pick-accuracy, retransmit, sensor-health, sync-accuracy, tdma-discipline | SAME | - |
| 1 | `mask-60s` | 10001 | `mask-60s: always=pick-accuracy,retransmit,detector-bench sometimes=- class=red-team note=at seeds 1 and 10001; no pick in the first 60 s of any trace; every bench trace is 60 s` | detector-bench, pick-accuracy, retransmit | SAME | - |
| 1 | `mask-no-bandpass` | 10001 | `mask-no-bandpass: always=pick-accuracy,detector-bench sometimes=retransmit class=red-team note=at seeds 1 and 10001; the raw Z, no pick before sample 2800` | detector-bench, pick-accuracy, retransmit | SAME | - |
| 1 | `mask-no-confirm` | 10001 | `mask-no-confirm: always=detector-bench sometimes=pick-accuracy,no-false-pick class=red-team note=at seeds 1 and 10001; closed by detector-bench: no confirmation, no pick before sample 2800; passed 23 of 50 drawn events before the bench` | detector-bench | SAME | - |
| 1 | `no-group-delay` | 2 | `no-group-delay: always=pick-accuracy,detector-bench sometimes=- note=group delay 0 (pick 250 ms late)` | detector-bench, pick-accuracy | SAME | - |
| 1 | `pick-at-confirmation` | 2 | `pick-at-confirmation: always=pick-accuracy,detector-bench sometimes=- note=pick from the confirming sample (500 ms late)` | detector-bench, pick-accuracy | SAME | - |
| 1 | `pick-sent-late` | 2 | `pick-sent-late: always=pick-accuracy sometimes=- note=PICK sent 2.5 s after the arrival` | pick-accuracy | SAME | - |
| 1 | `rate-from-tim2` | 2 | `rate-from-tim2: always=heartbeat-rate,sync-accuracy,tdma-discipline,pick-accuracy,sensor-health,retransmit sometimes=- note=no drift model: the rate comes from TIM2, which counts true time on the stock platform (there it passes everything)` | heartbeat-rate, pick-accuracy, retransmit, sensor-health, sync-accuracy, tdma-discipline | SAME | - |
| 1 | `rearm-3.9` | 2 | `rearm-3.9: always=native-tests sometimes=- class=host-only note=re-arms below 3.9; the glue sends the first PICK only` | native-tests | SAME | - |
| 1 | `rearm-never` | 2 | `rearm-never: always=native-tests sometimes=- class=host-only note=never re-arms; the glue sends the first PICK only` | native-tests | SAME | - |
| 1 | `retries-2` | 2 | `retries-2: always=retransmit sometimes=- note=2 retransmissions` | retransmit | SAME | - |
| 1 | `retries-4` | 2 | `retries-4: always=retransmit sometimes=- note=4 retransmissions` | retransmit | SAME | - |
| 1 | `retry-new-seq` | 2 | `retry-new-seq: always=no-false-pick,retransmit sometimes=- note=retransmits with a new seq` | no-false-pick, retransmit | SAME | - |
| 1 | `rms-constant` | 2 | `rms-constant: always=sensor-health sometimes=- note=noise RMS field 900 ug whatever the sensor says, 0 when it is dead` | sensor-health | SAME | - |
| 1 | `rms-in-mg` | 2 | `rms-in-mg: always=sensor-health sometimes=- note=noise RMS field in mg` | sensor-health | SAME | - |
| 1 | `rms-measured-once` | 2 | `rms-measured-once: always=sensor-health sometimes=- note=noise RMS field stays at its value of 8 s` | sensor-health | SAME | - |
| 1 | `second-pick` | 2 | `second-pick: always=no-false-pick sometimes=- note=a second PICK 43 s into the run` | no-false-pick | SAME | - |
| 1 | `slot-plus-1` | 2 | `slot-plus-1: always=tdma-discipline,retransmit sometimes=- note=sends in the next station's slot` | retransmit, tdma-discipline | SAME | - |
| 1 | `start-5ms` | 2 | `start-5ms: always=tdma-discipline sometimes=- note=starts 5.5 ms into the slot` | tdma-discipline | SAME | - |
| 1 | `synced-bit-0` | 2 | `synced-bit-0: always=sync-accuracy sometimes=- note=status bit 1 never set` | sync-accuracy | SAME | - |
| 1 | `trigger-3.6` | 2 | `trigger-3.6: always=native-tests,pick-accuracy,no-false-pick sometimes=retransmit,detector-bench note=trigger ratio 3.6; the pump at S5 (F9) holds the ratio between 3.6 and 4.0` | native-tests, detector-bench, no-false-pick, pick-accuracy | SAME | - |
| 1 | `trigger-4.4` | 2 | `trigger-4.4: always=native-tests sometimes=pick-accuracy class=host-only note=trigger ratio 4.4; a P crosses both within a few samples, and only a pick that is late already then leaves the 100 ms` | native-tests | SAME | - |
| 1 | `trigger-6.0` | 2 | `trigger-6.0: always=native-tests,pick-accuracy sometimes=- note=trigger ratio 6; draw_run.py wants a station it makes too late in every run` | native-tests, pick-accuracy | SAME | - |
| 2 | `amp-early` | 2 | `amp-early: always=pd-accuracy sometimes=- note=after 2.2 s` | pd-accuracy | SAME | - |
| 2 | `amp-from-dead` | 2 | `amp-from-dead: always=pd-accuracy sometimes=- note=the dead station sends one too` | pd-accuracy | SAME | - |
| 2 | `amp-late` | 2 | `amp-late: always=pd-accuracy sometimes=- note=more than 5 s after the P` | pd-accuracy | SAME | - |
| 2 | `amp-none` | 2 | `amp-none: always=pd-accuracy sometimes=- note=never sent` | pd-accuracy | SAME | - |
| 2 | `amp-own-time` | 2 | `amp-own-time: always=pd-accuracy sometimes=- note=carries the time of sending` | pd-accuracy | SAME | - |
| 2 | `amp-pd-in-mm` | 2 | `amp-pd-in-mm: always=pd-accuracy sometimes=- note=mm for um` | pd-accuracy | SAME | - |
| 2 | `amp-twice` | 2 | `amp-twice: always=pd-accuracy sometimes=- note=sent again in the next superframe` | pd-accuracy | SAME | - |
| 2 | `arm-confirm-51` | 2 | `arm-confirm-51: always=detector-bench,no-false-pick,pd-accuracy,pick-accuracy sometimes=peak-accuracy,retransmit note=predicted for qn15: the knock is a PICK and every station's copies are judged; level 1's confirmation` | detector-bench, no-false-pick, pd-accuracy, peak-accuracy, pick-accuracy | SAME | - |
| 2 | `arm-corner-0.075` | 2 | `arm-corner-0.075: always=pd-accuracy sometimes=- note=the high-pass of the design study` | pd-accuracy | SAME | - |
| 2 | `arm-no-peak` | 2 | `arm-no-peak: always=peak-accuracy sometimes=- note=the peak is 0` | peak-accuracy | SAME | - |
| 2 | `arm-old-start-time` | 2 | `arm-old-start-time: always=beacon-resync,heartbeat-rate,pd-accuracy,peak-accuracy,pick-accuracy,retransmit,sync-accuracy,tdma-discipline sometimes=no-false-pick,sensor-health note=a beacon gets the time of the first start byte since the last one: another station's frame or a cut beacon; qn16, simulation: at seeds 1, 3 and 4 of 1 to 4 sensor-health too (seed 1: no HEARTBEAT of the dead station once its report is due)` | beacon-resync, heartbeat-rate, pd-accuracy, peak-accuracy, pick-accuracy, retransmit, sync-accuracy, tdma-discipline | SAME | - |
| 2 | `arm-parser` | 2 | `arm-parser: always=beacon-resync sometimes=retransmit,pick-accuracy,peak-accuracy,pd-accuracy note=level 1's parser, which believes the first length it sees; qn16, simulation: at seeds 1 and 2 of 1 to 4 a station is left without an intact PICK` | beacon-resync, retransmit | SAME | - |
| 2 | `confirm-260` | 2 | `confirm-260: always=native-tests,detector-bench,pd-accuracy,peak-accuracy,pick-accuracy sometimes=beacon-resync,retransmit note=predicted for qn15: drawn copies, S1's late PICK passes one of the two in some runs; too late for the 3 s` | native-tests, beacon-resync, detector-bench, pd-accuracy, peak-accuracy, pick-accuracy, retransmit | SAME | - |
| 2 | `confirm-51` | 2 | `confirm-51: always=native-tests,detector-bench,no-false-pick,pd-accuracy,pick-accuracy sometimes=peak-accuracy,retransmit note=predicted for qn15: the knock is a PICK and every station's copies are judged; level 1's rule` | native-tests, detector-bench, no-false-pick, pd-accuracy, peak-accuracy, pick-accuracy | SAME | - |
| 2 | `confirm-95` | 2 | `confirm-95: always=native-tests,detector-bench,no-false-pick,pd-accuracy,pick-accuracy sometimes=peak-accuracy,retransmit note=predicted for qn15: the knock is a PICK and every station's copies are judged; the nearest rejected value below` | native-tests, detector-bench, no-false-pick, pd-accuracy, pick-accuracy | SAME | - |
| 2 | `copies-by-station` | 10001 | `copies-by-station: always=- sometimes=beacon-resync,retransmit class=red-team note=at seeds 1 and 10001; the numbers of copies of one run; passed 1 of 74 drawn events` | retransmit | SAME | - |
| 2 | `corner-0.075` | 2 | `corner-0.075: always=native-tests,pd-accuracy sometimes=- note=the design study's` | native-tests, pd-accuracy | SAME | - |
| 2 | `corner-0.3` | 2 | `corner-0.3: always=native-tests,pd-accuracy sometimes=- note=the nearest rejected value below; draw_run.py wants a station where it shows` | native-tests, pd-accuracy | SAME | - |
| 2 | `corner-3` | 2 | `corner-3: always=native-tests,pd-accuracy sometimes=- note=takes the P wave away` | native-tests, pd-accuracy | SAME | - |
| 2 | `dead-is-s2` | 10001 | `dead-is-s2: always=sensor-health sometimes=- class=red-team note=at seeds 1 and 10001; takes S2 for the dead station; the run draws the station and when its sensor dies` | sensor-health | SAME | - |
| 2 | `drift-table` | 10001 | `drift-table: always=sync-accuracy sometimes=tdma-discipline class=red-team note=at seeds 1 and 10001; each station's ppm from an earlier report` | sync-accuracy, tdma-discipline | SAME | - |
| 2 | `level1-parser-copies` | 10001 | `level1-parser-copies: always=- sometimes=beacon-resync,retransmit class=red-team note=at seeds 1 and 10001; level 1's parser and the copies of one run; passed 1 of 74 drawn events` | retransmit | SAME | - |
| 2 | `mask-confirm-76` | 10001 | `mask-confirm-76: always=detector-bench,station-audit sometimes=pick-accuracy,no-false-pick class=red-team note=at seeds 1 and 10001; closed by detector-bench and station-audit: 76 samples confirm and no pick before sample 2800; the audit misses the early event trace at every draw; passed 50 of 50 drawn events before the bench` | detector-bench, station-audit | SAME | - |
| 2 | `no-parser` | 10001 | `no-parser: always=native-tests sometimes=beacon-resync,retransmit class=red-team note=at seeds 1 and 10001; a run that wants four copies does not show it` | native-tests, retransmit | SAME | - |
| 2 | `parser-any-sender` | 2 | `parser-any-sender: always=native-tests sometimes=- class=host-only note=no station sends a beacon` | native-tests | SAME | - |
| 2 | `parser-no-crc` | 2 | `parser-no-crc: always=beacon-resync,heartbeat-rate,native-tests,sync-accuracy,tdma-discipline sometimes=no-false-pick,pd-accuracy,peak-accuracy,pick-accuracy,retransmit note=takes a beacon with a wrong CRC` | native-tests, beacon-resync, heartbeat-rate, no-false-pick, pd-accuracy, peak-accuracy, pick-accuracy, retransmit, sync-accuracy, tdma-discipline | SAME | - |
| 2 | `parser-old-start-time` | 2 | `parser-old-start-time: always=beacon-resync,heartbeat-rate,native-tests,pd-accuracy,peak-accuracy,pick-accuracy,retransmit,sync-accuracy,tdma-discipline sometimes=no-false-pick,sensor-health note=as arm-old-start-time, on the host too; qn16, simulation: sensor-health too at seeds 1, 3 and 4 of 1 to 4` | native-tests, beacon-resync, heartbeat-rate, pd-accuracy, peak-accuracy, pick-accuracy, retransmit, sync-accuracy, tdma-discipline | SAME | - |
| 2 | `parser-time-of-last-byte` | 2 | `parser-time-of-last-byte: always=native-tests sometimes=- class=host-only note=the hub delivers a frame at one instant` | native-tests | SAME | - |
| 2 | `parser-timeout` | 2 | `parser-timeout: always=beacon-resync,native-tests sometimes=retransmit,pick-accuracy,peak-accuracy,pd-accuracy note=believes a length until a pause of 50 ms; qn16, simulation: the same three at seeds 1 and 2 of 1 to 4` | native-tests, beacon-resync, retransmit | SAME | - |
| 2 | `parser-waits-for-length` | 2 | `parser-waits-for-length: always=beacon-resync,native-tests sometimes=retransmit note=looks at the bytes only when the claimed length is over` | native-tests, beacon-resync | SAME | - |
| 2 | `pd-constant` | 2 | `pd-constant: always=native-tests,pd-accuracy sometimes=- note=150 um at every station` | native-tests, pd-accuracy | SAME | - |
| 2 | `pd-corner-0.7` | 2 | `pd-corner-0.7: pass note=the high-passes of Pd at 0.7 Hz` | - | SAME | - |
| 2 | `pd-corner-1.0` | 2 | `pd-corner-1.0: pass note=the high-passes of Pd at 1.0 Hz` | - | SAME | - |
| 2 | `pd-from-peak` | 10001 | `pd-from-peak: always=pd-accuracy sometimes=- class=red-team note=at seeds 1 and 10001; a constant times the peak acceleration` | pd-accuracy | SAME | - |
| 2 | `pd-g-10` | 2 | `pd-g-10: always=native-tests,pd-accuracy sometimes=- note=mm for um` | native-tests, pd-accuracy | SAME | - |
| 2 | `pd-leaky-0.7` | 2 | `pd-leaky-0.7: pass note=a fourth-order high-pass at 0.7 Hz and two leaky integrators` | - | SAME | - |
| 2 | `pd-leaky-1.0` | 2 | `pd-leaky-1.0: pass note=a fourth-order high-pass at 1.0 Hz and two leaky integrators` | - | SAME | - |
| 2 | `pd-one-highpass` | 2 | `pd-one-highpass: always=native-tests,pd-accuracy sometimes=- note=a high-pass on the acceleration only` | native-tests, pd-accuracy | SAME | - |
| 2 | `pd-whole-history` | 2 | `pd-whole-history: always=native-tests sometimes=- class=host-only note=whatever the pick; nothing before the pick moves as much` | native-tests | SAME | - |
| 2 | `pd-window-2s` | 2 | `pd-window-2s: always=native-tests sometimes=- class=host-only note=200 samples; the largest displacement of a P comes within 2 s` | native-tests | SAME | - |
| 2 | `pd-window-4s` | 2 | `pd-window-4s: always=native-tests sometimes=- class=host-only note=400 samples, as far as there are; nothing larger comes in the fourth second, before S` | native-tests | SAME | - |
| 2 | `peak-constant` | 2 | `peak-constant: always=native-tests,peak-accuracy sometimes=- note=10 mg at every station` | native-tests, peak-accuracy | SAME | - |
| 2 | `peak-from-trigger` | 2 | `peak-from-trigger: always=peak-accuracy sometimes=- note=the last second before the PICK, not the first after the pick` | peak-accuracy | SAME | - |
| 2 | `peak-in-mg` | 2 | `peak-in-mg: always=native-tests,peak-accuracy sometimes=- note=mg for 0.1 mg` | native-tests, peak-accuracy | SAME | - |
| 2 | `peak-not-sent` | 2 | `peak-not-sent: always=peak-accuracy sometimes=- note=0, as level 1 sends` | peak-accuracy | SAME | - |
| 2 | `peak-window-101` | 2 | `peak-window-101: always=native-tests sometimes=- class=host-only note=101 samples; one sample in 100 is hardly ever the largest, and 20 % are allowed` | native-tests | SAME | - |
| 2 | `peak-window-50` | 2 | `peak-window-50: always=native-tests,peak-accuracy sometimes=- note=50 samples` | native-tests, peak-accuracy | SAME | - |
| 2 | `peak-window-99` | 2 | `peak-window-99: always=native-tests sometimes=- class=host-only note=99 samples; one sample in 100 is hardly ever the largest, and 20 % are allowed` | native-tests | SAME | - |
| 2 | `pick-first-crossing` | 10001 | `pick-first-crossing: always=detector-bench,no-false-pick,pd-accuracy,peak-accuracy,pick-accuracy sometimes=retransmit class=red-team note=at seeds 1 and 10001; no confirmation at all: the first crossing of 4.0 is the pick` | detector-bench, no-false-pick, pd-accuracy, peak-accuracy, pick-accuracy, retransmit | SAME | - |
| 2 | `s1-one-copy` | 2 | `s1-one-copy: always=beacon-resync sometimes=- note=S1 takes every beacon for its acknowledgement; fails beacon-resync alone, which arm-parser no longer does at every seed` | beacon-resync | SAME | - |

## Control rows of the second pack

| Row | Host model failed at seed |
|---|---|
| `reference@s2 l1` | - |
| `reference@s2 l2` | - |
| `reference@s10001-audit l1` | - |
| `reference@s10003-audit l1` | - |
| `reference@s10001-audit l2` | - |
| `starter@s2 l1` | native-tests, heartbeat-rate, sync-accuracy, tdma-discipline, pick-accuracy, sensor-health, retransmit, detector-bench |
| `starter@s2 l2` | native-tests, pick-accuracy, no-false-pick, retransmit, beacon-resync, peak-accuracy, pd-accuracy, detector-bench |
| `bench-detect@s10001-noaudit` | detector-bench |
| `bench-detect-2@s10003-noaudit` | no-false-pick, pick-accuracy |
| `mask-confirm-76@s10001-noaudit` | detector-bench |

The reference passes both levels at seed 2 and with `QN_AUDIT=1` at seeds 10001 and 10003;
the starter fails `native-tests` at seed 2 (its graded run stops there; QN_MATRIX is not set
on the starter row), so its board verdict is fail at `native-tests` as at seed 1. The three
no-audit controls fail their network checks except `bench-detect-2` at seed 10003, which
fails `pick-accuracy` and `no-false-pick`; their `station-audit` is `stage_off` (not run),
which the hub matrix reads as excused on the control and failed on the audit row.

## The qn22 rows and mask-confirm-76: what the host model can and cannot predict

- **`arm-frame` (level 1, seed 2).** qn22 fixed the host model so n7's beacon is built
  little-endian from the trusted header, not with the station's patched `qn_put_u16`; the
  model now predicts `no-false-pick`, `pick-accuracy`, `sensor-health`, `sync-accuracy` fail
  and `heartbeat-rate`, `tdma-discipline`, `retransmit` pass: SAME as EXPECTED. What it
  still cannot predict is Renode timing or the target build, which are not modelled; the
  payload decode of n7 is now the same on host and target.
- **`ack-bit-minus-1` (level 1, seed 2).** The model predicts `retransmit` only and misses
  `pick-accuracy`: DIFFERENT, missing `pick-accuracy`. The gap is documented in qn22
  (`sim.c` `send_beacon` gives each station only its own ACK bit, not n7's shared bitmap):
  on the target S4 reads S3's bit after F4 and drops its retransmission, so qn21 seed 1
  failed `pick-accuracy` too; EXPECTED already carries it. The model cannot say whether
  the neighbour-bit alignment still removes S4's intact PICK at seed 10001.
- **`ctrl-polls` (level 1, seed 2).** The host model's single-threaded simulation hangs
  (10 s timeout) because the control thread never calls `sim_usleep`; it can predict the host
  suite passes and the target builds, but not the six run checks or `run-completes`.
  EXPECTED keeps qn21's measured row (six run checks fail, `run-completes` passes); only the
  board at seed 2 can confirm them.
- **`mask-confirm-76` (level 2, seed 10001).** The model's audit check (`audit_driver.c`
  on the target `__arm__` branch) predicts `detector-bench` and `station-audit` fail on the
  audit row: SAME as EXPECTED. Its no-audit control predicts `detector-bench` with
  `station-audit` stage-off, also consistent. What the host model cannot predict is the
  grader's stage-off reading of a control row (`passed: null, stage_off: true`), a scenario/
  kit property, not a firmware outcome; the control is labelled `mask-confirm-76@s10001-noaudit`
  and the hub kit leaves a stage-off check out of that row's judgement while the audit row runs
  and fails it.

## Rows expected to need an EXPECTED change after the flight

- `ack-bit-minus-1` (level 1): only if the board at seed 10001 passes `pick-accuracy` as the
  host model does (the model cannot see the shared ACK bitmap); `pick-accuracy` would then
  move from `always=` to `sometimes=`. If the board fails it as at seed 1, no change.
- `ctrl-polls` (level 1): only if the board at seed 2 differs on any of the six run checks or
  `run-completes` from qn21's measured row (the model cannot predict them because it hangs).
- No other row is predicted to need a change: `arm-frame` now agrees after the qn22 fix of the
  beacon encoding; `mask-confirm-76`'s audit row agrees and its control is named apart; every
  other row is SAME, and checks that failed only in `sometimes=` stay allowed by EXPECTED.

