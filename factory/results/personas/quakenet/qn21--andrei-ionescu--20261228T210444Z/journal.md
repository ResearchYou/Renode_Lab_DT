# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter first (main.c, quakenet.c, quakenet.h) then skimmed problem.md. Typical STM32-style polling/ISR code, but Zephyr and Renode are new to me. The stub structs already tell me most of the contract: sync regression over 8 beacons, STA/LTA with 51-sample confirmation, windowed deviation RMS, ACK uses previous superframe. I'll write the whole quakenet.c logic plus the sensor ISR in one pass, then run the host `check`.

Doing: implementing qn_detector_step, qn_sync_on_beacon/net_now, qn_health_step, qn_retx_on_ack/on_sent, accel_isr.
Expect: native tests pass (except maybe sign convention in sync); compile clean with -Werror.
Feeling: confidence 3/5, frustration 1/5.
Next: serve_slot and first run-twin.

## Block 1, check 1 (~min 38)
Result: host `check` compiled clean with -Werror and printed 43 checks, 0 failed, ALL PASS. The sign convention for drift_ppm_x1000 worked: I stored the slope of (net - local) over the 8 beacons, offset anchored at the latest local receive time. Detector uses the exact 51-sample confirmation rule. Health uses variance about the window mean.
Feeling: confidence 4/5, frustration 1/5. Nice not to fight the toolchain for once, though the Renode build is still untested.
Next: write serve_slot (PICK/retransmit first, HEARTBEAT on sf % 10) and run the twin.
BLOCK DONE

## Block 2, before run 1 (~min 40)
Doing: implemented serve_slot: sleeps to slot_start+2.1 ms in network time, bails if past slot tail, sends new PICK else pending retransmission (same payload/seq via retx.seq), then HEARTBEAT on sf % 10 with net_now() timestamp, status bits (ok/synced/triggered) and rms_mg*1000.
Expect: build passes, native-tests pass; network run maybe has timing/pick issues on first try, but heartbeats should mostly show up.
Feeling: confidence 3/5, frustration 1/5. I want to see how Renode reports failures more than I expect a clean pass.
Next: run-twin, read report.

## Block 2, after run 1 (~min 42)
Result: build passed, host suite 117/117, detector bench 8 traces / 6 picks passed, all network checks passed: heartbeat 22 per station, sync max 361 us in the gap, first byte 2320..3340 us into slot, all working stations' picks within 100 ms, S4 retransmitted once, S3 and S5 sent 4 times (3 retx), dead sensor S1 reported unhealthy correctly. Verdict pass, 21/21. Station audit is audit-only.
Feeling: confidence 5/5, frustration 1/5. Honestly surprised it went green first try; the reference timing check says first byte 2320..3340 us, which is within the 5.4 ms budget though tighter than my 2.1 ms target because of the 500 us tick. Zephyr was not as alien as I expected once I treated the structs like a datasheet.
Next: session done; write feedback.json.
BLOCK DONE

