# Journal of Ana Georgescu

## Block 1 (~min 32)
Read problem.md completely once, renode/README.md, and the starter. The wiring/API layout is clear: only `transact.c` and `sched.c` are stubs; `actions.c` already retries through `mb_transact` and the control functions depend on fresh readings and correct online flags.

Implemented `mb_transact` (source: problem.md "The transaction"):
- 100 ms reply wait, up to 3 requests per transaction, retries 140 ms apart (accounting for time already spent since the last send).
- Bad CRC/invalid response -> retry; 3 failures -> `sched_offline` and the last failure code.
- Exception -> online; `0x06` busy with `busy=true` -> repeat 55 ms after the busy answer without using one of the three tries.
- Good answer calls `sched_online_again`; `broken` frames rejected.

Implemented `sched.c` (source: problem.md "The schedule"):
- Fixed-phase poll grid: 200/200/500/1000/1000 ms for tank/analyzer/VFD/dose/HMI; late slots skip forward by whole periods so missed polls don't burst.
- Offline units probed every 0.9 s from the last request; first good answer resumes the normal grid.
- `sched_offline`/`sched_online_again` update `online`, clear analyzer valid on both transitions, and refresh alarm bits.
- `sched_alarm_changed()` flags an immediate extra HMI write (within 200 ms) using the existing periodic grid, before any periodic HMI slot.

Ran `check`: `test_modbus` and `test_control` pass; `test_master` now passes all 7 tests (`test_answer` through `test_outage`). First check had a declaration-order error for `analyzer_valid`, fixed.

Feeling: confidence 4/5, frustration 1/5. The API is well documented. One realism note for later: `bus_read_frame` returning a frame with `broken=true` after a gap over T1.5 is reasonable for a UART; real RS-485 transceivers would also flag framing/overrun errors at the peripheral, so the twin is a bit cleaner than my nRF52/STM32 UART experience.

Next: run the twin and inspect any failing check details/timeline.

## Block 2, run 1 (~min 52)
Doing: first twin run of the firmware from block 1 (seed 31718578, phase 94 ms, level 1467 mm, storm 17.94 s).
Expect: most if not all checks pass; watch retry spacing, offline/probe timing, mirror freshness and busy retry.
Result: 47/47 pass, exit 0. Key numbers: 536 requests, 0 bad CRC, 0 SPLIT, bus 18.3%; poll-period p95 219 ms; F2 retries at 141 ms, bit 0 set at 480 ms, cleared 670 ms after recovery; probes max 902 ms; F1 re-poll 128 ms; F3 busy retried 55 ms, applied 89 ms after last busy; F5 next request 115 ms; scada-mirror 28/28; failsafe first dose after F2 192 mL/h, after F10 174 then 160 mL/h matching F16 within 1 mL/h; interlock reopen 2.04 s after first answer.
Feeling: confidence 5/5, frustration 1/5. Nothing surprising.
Next: session passed; write feedback for the lab designers.

### Mentor notes (realism / what students will struggle with)
- The lab is coherent and the specification is precise enough to implement without hints. Both stubs can be done in one sitting by an experienced firmware engineer; the host `check` loop gives good, fast feedback.
- Main student traps: (1) retry spacing is measured request-to-request, not sleep-after-timeout; (2) choosing a reply timeout so three tries still declare an offline unit within 1 s; (3) 0x06 busy must not consume the three tries and must not clear offline state; (4) offline probes must be scheduled from the last request, not from completion of the failed transaction, or probes drift past 1.2 s / recovery past 1.5 s; (5) analyzer `STATUS` must be treated as unknown on both offline and online transitions; (6) keeping the mirror fresh when HMI and 200 ms polls collide, and making the alarm-triggered HMI write pre-empt the 1 s grid; (7) fixed-phase rescheduling so late actions don't push the grid and missed polls don't burst.
- Realism: Modbus RTU framing, T3.5, CRC, exception 0x06 and the 5-20 ms device reply latency all match what I see on real RS-485 gear. The emulated UART is more forgiving than a real peripheral (no overrun/framing-error flags, FIFO does not lose bytes under normal load). Scripted faults F1/F2/F3/F5 are fair; the 0.25 s plant clock skew is clearly stated. The 50 beats in 30 s on the HMI are explained by alarm-change extra writes; students may worry about hmi-heartbeat because the spec says "once per second", but the check only bounds mean/max gap.
- Minor starter nit: `actions.c` has an oddly indented extra brace at lines 109/137; harmless but looks like remnants of removed code.