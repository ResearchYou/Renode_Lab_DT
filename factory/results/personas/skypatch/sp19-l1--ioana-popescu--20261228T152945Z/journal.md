# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md top to bottom and looked through ota_agent.c, health.h, sp_frame.h, boot_state.h.
Doing: filling TODO 1 in handle_offer. I check reset/trial, slot, counter, same image already in progress, then either resume from journal progress or erase slot + record progress 0, then send first GET.
Expect: build passes and maybe a GET appears, but DATA handling is still empty so transfer will stall.
Feeling: confidence 2/5, nervous about the many rules.
Result: run-twin reported the cluster timed out and could not start the twin; not counted.
Feeling: confidence 2/5, frustration 2/5. Okay, I will try once more.
Result: second try also failed with "cluster reported timeout", again not counted. I cannot see whether my code even builds.
Feeling: confidence 2/5, frustration 4/5. Two platform failures in a row, of.
Next: Start TODO 2 (handle_data) next block; try the twin again after that.
BLOCK DONE

## Block 2, start (~min 35)
Doing: filling TODO 2 in handle_data. Only accept DATA if image id and offset match what sess is waiting for; write to slot, then record journal progress, then ask for next block. If full size, call session_complete.
Expect: blocks come in and are written, but after the last block nothing useful happens because session_complete is still empty.
Feeling: confidence 2/5, still worried the twin won't start.
Result: run-twin again says the cluster reported timeout; not counted. Still cannot see build or logs.
Feeling: confidence 2/5, frustration 4/5. I am implementing blind, nu-mi place.
Next: If it still fails next block, keep writing TODO 3 and TODO 4 and take a hint if needed.
BLOCK DONE

## Block 3, start (~min 64)
Doing: filling TODO 3 (retry GET after RETRY_US, reset 50 ms after RESULT code 0 left) and TODO 4 (check header size against offer size, call ota_verify_slot, record journal first then send RESULT, reset via poll).
Expect: transfers should work end to end; maybe small mistakes in edge cases.
Feeling: confidence 3/5. At least the code structure looks complete now.
Result: 13 of 14 checks pass! Only all-updated fails: station B refused the genuine v2 with code 3. I think my "running slot" is wrong: I used g_boot_state.active_slot, but while an image is on trial the journal keeps the old active slot and pending_slot is the running slot.
Feeling: confidence 4/5, excited it mostly works, but annoyed at the one failure.
Next: next block use APP_SLOT_ID as the running slot in handle_offer.
BLOCK DONE

## Block 4, start (~min 101)
Doing: use APP_SLOT_ID as the running slot (same macro pattern as given/main.c), compute other slot from it, and check trial against pending_slot == running.
Expect: B no longer refuses the genuine v2 with code 3; all-updated should pass.
Feeling: confidence 4/5.
Result: 22/22 points, all 14 checks PASS! all-updated now passes and everything else stayed green.
Feeling: confidence 5/5, very relieved. The only tricky part was the trial/running slot semantics.
Next: session passed, wait for feedback form.
BLOCK DONE

