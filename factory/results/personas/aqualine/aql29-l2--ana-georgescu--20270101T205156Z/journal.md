# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once fully, then the starter: transact.c and sched.c are the only stubs; actions.c calls mb_transact with all timing/fault rules. Zephyr-style code, familiar.
Plan: implement mb_transact first (retry 3x with 50 ms gap, 70 ms reply timeout; busy retry; offline/online on the analyzer clears valid), then the fixed-grid schedule with 1 s offline probes and alarm-triggered HMI write. Run host tests before touching the twin.
Realism note for later: Renode isn't something I use daily; the half-duplex T3.5 rules are standard Modbus RTU. The stub's "never offline" is obviously not production.

## Block 1, check 1 (~min 30)
Wrote transact.c (3 requests max, 70 ms reply timeout, 50 ms retry gap; busy loop separate and unit stays online; exception returns TX_EXCEPTION; analyzer online/offline clears STATUS valid) and sched.c (fixed grids, no catch-up burst, 1 s offline probes, HMI pulled due on alarm change).
Result: check passed all host tests (modbus, control, master), including poll_table, alarm_write, outage.
Feeling: confidence 5/5, frustration 1/5. Straightforward for Zephyr/Modbus experience; typing 119 lines over the 80-line pace cost 29.8 min, so stopping the block here.
Next: run the twin and read the report for the fault-specific checks (F1/F2/F3/F5, scada-mirror).
BLOCK DONE

## Block 2, run 1 (~min 33)
Ran the twin untouched from the host-passing code (seed AQL_SEED=1523711157, phase 213 ms, level 1542, storm 17.541 s).
Expect: all functional/timing/robustness checks green; possible edge on F5/SLIT or scada-mirror if retry gaps collide with HMI writes.
Result: 47/47 points, 30/30 checks pass on the first twin run. Notable numbers: crc 0 bad of 540 requests, poll-period u3 p95 201 ms / u4 200 ms, F2 retry gap 122 ms, offline bit 0 at 523 ms, cleared 176 ms after recovery, F1 re-poll 53 ms, F3 retry 50 ms, F5 next request 63 ms, mirror 28/28 within tolerance, interlock closed in 31 ms and reopened 2.04 s after first answer.
Feeling: confidence 5/5, satisfaction high; frustration 1/5. The fault table and checks match real Modbus RTU behaviour well.
Mentor notes / realism observations:
- The starter API and the 50..200 ms retry rules are realistic; the trap is the busy exception being an answer that keeps the unit online and is not one of the three tries.
- HMI heartbeat shows 40 beats with mean gap 0.73 s for a 30 s run: every alarm-bit change pulls the HMI write forward and re-bases its 1 s phase, so alarm-heavy runs get extra beats. Still passes the 1.15 s mean rule, but a real HMI annunciator would usually keep the 1 s phase and send an immediate duplicate only for the alarm change. Students may find the 40-vs-30 beat count surprising.
- Offline probe scheduling: re-arming from the old grid gives 757 ms worst gap between last retry and next probe, comfortably inside 1.2 s, but it is not obvious from the table that probes must be measured from the last request, not from the probe start.
- What students will struggle with: (1) valid() rejection is a retry, not a bad device; (2) clearing analyzer STATUS valid on both going offline and coming back, so the failsafe engages before the first good sample; (3) fixed-grid rescheduling without catch-up bursts; (4) alarm bits 0/6 are owned by sched.c while bit 5 is ORed with the control loop.
- Renode itself was invisible from the firmware side; no unrealistic hardware behaviour noticed in this draw.
No hints taken. Session solved in about 33 minutes of character time with one twin run and one check.
BLOCK DONE

