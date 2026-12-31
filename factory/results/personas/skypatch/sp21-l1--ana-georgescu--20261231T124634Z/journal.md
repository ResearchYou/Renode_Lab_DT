# Journal of Ana Georgescu

## Block 1, run 1 (~min 0-18)
Read problem.md once, then headers and given main/health/radio. Notes for mentors:
- Task is clear and well-specified; the four TODOs map 1:1 to rules 1-8.
- `health_request_reset` uses sys_reboot, journal CRC commit discipline looks sound.
- In given/health.c `flash_ops_program` doesn't reject writes to non-erased flash; the "blank before written" check must be in the grader, so erase discipline is on us.
Implemented: offer checks (wrong slot -> 3, lower counter -> 2, ignore while trial/reset/busy), resume from journal progress by image id, erase+journal reset for new image, DATA write -> journal progress -> next GET, header/offer size check -> 4, verify then durable trial record before RESULT 0, delayed reset 50 ms after RESULT actually leaves, GET retry at 300 ms (duplicate DATA ignored).
Expect: build OK; most checks green; maybe airtime or some timing edge case.
Feeling: confidence 3/5, frustration 1/5 (the spec has a lot of subtle ordering, need to see the winter run).
Result: build FAILED. reject_with called send_result before its definition. Annoying own-goal compile error; moved reject_with below send_get. Typing hit 160/160 this block so I stop here rather than make it worse.
Next: run-twin again in block 2.
BLOCK DONE

## Block 2, run 2 (~min 40)
Fixed declaration order (moved reject_with below send_get/send_result).
Expect: build succeeds and winter runs; watching resume-after-cut, commit-cut, rollback, airtime.
Result: PASS 22/22, 14/14 checks, winter 94.97 s. Station A resumed at 14848/14848; journal 0 bytes behind; at most 0 journal erases; airtime ~0.68-0.66 of image bytes (well under 1.75); longest silence 5.2 s.
Feeling: confidence 5/5, frustration 1/5. Clean result; the remaining frustration is my own compile slip costing a whole block due to the 160-line cap.

Mentor notes on realism and teaching:
- The lab is realistic in its core: trial/confirm/rollback, journal commit before RESULT 0, and resume from journal are exactly the MCUboot/SMP patterns students must learn.
- Renode radio driver (polled UART TX at 100 us/byte, listen-before-talk slots, 4 s open offer) is plausible enough; nobody would notice it is emulated.
- API/behaviour that a real Zephyr engineer would question: health.c `flash_write` is called without checking erased state (fine, but the grader enforces blank-before-write so the agent must own that); `health_confirm` keeps old ota_image_id/progress; given `health_poll` uses `uptime_ms` (ms) for a 20 s timeout while logs use us; `radio_wait` returns on any byte not a full frame, so main loop wakes often during traffic but that is realistic IRQ-driven wakeup.
- Biggest student traps: (1) writing the trial journal record after/with RESULT 0 instead of before; (2) erasing the slot on every repeated OFFER and losing resume progress; (3) forgetting the size check against the signed header; (4) retrying GET too aggressively and blowing the 1.75x airtime budget; (5) resetting the anti-rollback counter to the new image before confirmation instead of keeping it unchanged until confirm; (6) ignoring the duplicate DATA block and rolling progress backwards.
- Hints 2-4 and 7-9 are well aimed at those traps. The typing budget is real: my first block hit 160 lines and the run was blocked until I trimmed two lines; a slower student will spend a whole block on compile errors alone.
BLOCK DONE

