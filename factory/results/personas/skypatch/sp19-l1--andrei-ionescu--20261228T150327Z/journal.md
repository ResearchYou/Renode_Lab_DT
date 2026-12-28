# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Skimmed the starter and the headers first (old habit), then the problem. Four TODOs in `ota_agent.c`, all the flash/journal helpers already exist (`app_flash_erase_slot`, `app_flash_write_slot`, `app_state_record`, `ota_verify_slot`). This is basically a state machine with persistent progress; nothing exotic, just a lot of edge cases (offer during trial, downgrade, truncation, commit ordering). I'll write the whole thing in one go and run. Feels like I know enough; Zephyr is mostly hidden behind the given wrappers.

## Block 1, before run 1 (~min 5)
Doing: implemented all four TODOs in `ota_agent.c`: offer checks (wrong slot -> 3, downgrade -> 2, trial/reset hands off, resume from journal ota_progress without erase), DATA write then journal progress then next GET, verification + size check vs offer, durable trial record before RESULT 0, reset 50 ms after RESULT left, GET retry. Expect: build passes, maybe some edge-case check fails on the first winter. Confidence 4/5, feeling optimistic; I like that the journal API hides all the Zephyr flash stuff.

## Block 1, after run 1 (~min 37)
Result: build passes, A resume passes, C commit-cut passes, forged rejected code 1 passes, airtime/erase/no-silence pass. But B never boots v2 as trial: report shows B got RESULT code 0 at t=60.227 s and its console stops right there, no `APP REBOOT_REQ reason=ota`. My reset deadline check needs `radio_last_sent_us >= result_queued_at`, and I set `result_queued_at = radio_now_us() + 1`, so if RESULT went out in the same millisecond tick its timestamp is 1 us before my mark and the reset never fires. That also explains why the rest cascaded (B never confirmed, so attacker never offered old releases/cut image).
Feeling: annoyed at myself for the +1, but diagnosis is clear from the console/report. Confidence 4/5, frustration 2/5.
Next: set `result_queued_at = radio_now_us()` right before queuing RESULT (no +1), run again.

BLOCK DONE

## Block 2, before run 2 (~min 38)
Doing: fixed the reset timestamp race: set `reset_pending` and `result_queued_at = radio_now_us()` before queueing RESULT code 0 (no +1). Expect: B now resets, trial-cut/rollback/old-release/cut-image checks run. Confidence 4/5, feeling good now that I found the real bug.

## Block 2, after run 2 (~min 58)
Result: 12/14 checks pass now, 18/22. Forged, trial-cut, commit-cut, truncated all good. Still failing rollback and downgrade on station B: B got RESULT code 0 for the crashing v2 id=67 but never rebooted, and then ignored the old v1 offer completely. Looking at the report, after RESULT 0 a HELLO can leave within the 50 ms window, which changes `radio_last_sent_type` to HELLO; my extra `radio_last_sent_type == SP_T_RESULT` check then never matches again, and `reset_pending` stays stuck forever (so offers are ignored too). Diagnosis: drop the type check, use only `radio_last_sent_us >= result_queued_at` like the starter skeleton intended.
Feeling: a bit stupid for adding the type check, but the evidence was right there in the report. Confidence 4/5, frustration 2/5.
Next: remove the type check in poll and deadline, rerun.

BLOCK DONE

## Block 3, run 3 (~min 57)
Doing: ran the twin with the type-check removed. Expect: rollback and downgrade now pass, everything green.
Result: 22/22, all 14 checks pass. Rollback: crashing v2 tried 3 times then back on confirmed v2. Downgrade: all stations answered v0/v1 with code 2. Down for the count in 3 runs and no hints — nice.
Feeling: satisfied. The persistent-journal state machine was straightforward; the only real debugging was the reset timestamp/type race I caused myself. Zephyr is mostly hidden behind the given wrappers, which is fine by me. Confidence 5/5, frustration 1/5.

BLOCK DONE

