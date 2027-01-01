# Journal of Sofia Martins

## Block 1, sitting down (~min 0)
Reading problem.md first. The task says only `transact.c` and `sched.c` need changes.
Terms I checked in the glossary: VFD, HMI, PLC, RS-485, coil, holding register, clearwell, RTU, PDU, NTU, EMI, SCADA, FC, T3.5, SPLIT, scripted, reading vs plant truth, `_x100`, hysteresis, latch, interlock, integrator/anti-windup, fail-safe, mirror, heartbeat, probe, retry chain, 8E1, p95. Most are explained. Words I did not find defined: "echo" (actions.c says "normal echo" for a write reply), "0-based" is explained enough, "PDU" address base is clear. "FC" defined in glossary line 39. I still find "p95" unusual wording but the line 55 definition is clear ("95 % of the values are at or below it").

Plan for the transaction, from rules 1-5 (source: problem.md "Your task: the transaction"):
- Attempt = send once, wait for frame. At most 3 attempts per transaction.
- Good = parse OK and valid(resp, len, ctx) true (if valid not NULL). Good -> sched_online_again(unit), return TX_OK, store resp_len, exception=0.
- Failures that count toward the 3: timeout (got=0), bad CRC (TX_CRC), parse error / valid false (TX_BAD_FRAME).
- Gap between requests must be 50..200 ms. With reply wait 100 ms, a timeout attempt already takes ~100 ms, so a 50 ms sleep gives ~150 ms; a bad-CRC reply takes ~15 ms+50 ms sleep gives ~65 ms. Both inside 50..200 ms.
- Exception frame = the unit is online. sched_online_again(unit), exception code stored. If code == 0x06 (BUSY) and busy==true: sleep >= 50 ms and resend, not counted in the 3 attempts. Other exceptions -> TX_EXCEPTION.
- After the third failed attempt: sched_offline(unit), return last failure kind.
- One worry: if a unit stays busy forever this loop never ends; problem says busy is not one of the three requests. I will not add a cap for now.

Writing mb_transact now. I expect test_master test_answer, test_silence, test_bad_frames, test_busy to pass; poll_table/alarm_write/outage still fail until sched.c is written.

## Block 1, check 1 (~min 25)
Ran the host sample tests with `check` (the terminal refuses `firmware/tests/run.sh`, it says Permission denied: shell; `check` is the listed way to run the same tests).
Changed: implemented mb_transact in transact.c (three-attempt loop, 50 ms sleep between attempts, busy exception retried separately after 50 ms, sched_online_again / sched_offline calls).
Result: test_modbus, test_control, test_answer, test_bad_frames and test_busy PASS. test_silence fails only on the sched_offline/online assertions (stub sched.c does nothing), and poll_table/alarm_write/outage fail as expected because sched.c is still the stub.
Feeling: confidence 3/5. The transaction logic looks right and the retry timing checks passed, but I spent a lot of my typing allowance in one go (38 typed lines, block now worth 25.3 min). I will write sched.c at the start of the next block, planning the equations on paper first.
Next: design the schedule in sched.c. I wrote my notes here: each item needs a next due time (absolute, not now+period, so lateness does not push everything back); when an action is late, advance due by whole periods until it is in the future (no burst catch-up). Offline units are only probed, with due set to now+1s after each transaction attempt, and first good reply restores the normal period. sched_alarm_changed must set the HMI due to now (but not earlier than now) so it is written within 200 ms. sched_offline / sched_online_again update online and call sched_alarm_bits; when analyzer changes state call sched_analyzer_valid_set(false).
BLOCK DONE

## Block 2, writing sched.c (~min 61)
Changed sched.c (source: problem.md "Your task: the schedule"):
- sched_init sets every item's due_us to the current time.
- sched_alarm_changed pulls the HMI item's due_us back to now (never pushes it later), so the next sleep returns immediately and the HMI write happens well inside 200 ms.
- sched_offline sets item->online=false, clears analyzer_valid for the analyzer, calls sched_alarm_bits. sched_online_again flips online back only on transition, clears analyzer_valid on reconnection, calls sched_alarm_bits.
- sched_due returns the minimum absolute due_us.
- sched_run finds the earliest due item, returns false if its due is after the requested time, runs it, and then: offline -> next due = now + 700 ms (probe; gives roughly 800 ms between requests including the 100 ms timeout, under the 1.2 s limit); online -> due += period, and if still in the past add whole periods until future (average period holds, no burst).
Ran `check`: all tests pass (test_master: all pass, exit 0).
Feeling: confidence 4/5. The host tests all green on the first try for sched.c. But typing 54 lines in this block makes it count as 36 minutes, so I am over my 20-minute block pace again; total session time is about 61 min used of 150. Next block I will run the twin and read the report carefully before changing anything.
BLOCK DONE

## Block 3, twin run 1 (~min 61)
Running the twin for the first time with transact.c and sched.c implemented (host tests already all pass). Expect: poll-coverage, poll-period, offline-detected, response-timeout, busy-retry, scada-mirror and alarm-word should mostly pass; I am less sure about `poll-period` p95 and `scada-mirror` age during the analyzer outage, and about `failsafe-dose` / F16 wording ("the first new dose is 190 + 8 * error") because that depends on the given control.c, not my files.
Result of twin run 1: 47 of 47 points, all checks PASS, exit 0. Draw: seed 1369490940, phase 216 ms, level0 1454 mm, storm at 17.587 s. Raw request count 536, bus utilization 18.2 %, PLC busy 1.1 %.
Notable numbers: poll-period u3 median/p95 200/200 ms, u4 200/219 ms; F2 retries spaced 152 ms, longest probe wait 821 ms; offline bit set after 502 ms, cleared after 489 ms; F1 corrupted replies rejected and re-polled in 53 ms; busy retries 50 ms; noise resync 53 ms; SCADA mirror 28/28; dose anti-windup 34 mL/h; interlock reopened 2.04 s after first answer; failsafe/F16 within limits.
Feeling: confidence 5/5 and relieved. No code change was needed after the twin. I did not need any hint. Total session time about 81 minutes of 150 (typing over pace in blocks 1-2 made them count 25.3 and 36 min respectively; this block 20 min).
Next: session passed; waiting for the feedback step.
BLOCK DONE

