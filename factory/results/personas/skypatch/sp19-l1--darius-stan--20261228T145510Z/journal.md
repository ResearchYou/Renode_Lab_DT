# Journal of Darius Stan

## Block 1 (~min 5)
Skimmed problem, saw the checks table and the 4 TODOs. Did the first run on the starter: only build/sim/no-silence pass, score 4/22. So basically need to implement the whole agent.
Read the headers and given main/health. Not really used to C pointers, but the structure is kind of clear: g_boot_state is the saved state, app_state_record writes it, app_flash_erase_slot/write_slot do flash.
Helped myself with hint 1 (via the hints file / TA): refuse code 3 then 2, erase, record progress 0 with existing fields, fill sess, send first GET.
Typed handle_offer this block (~35 lines). Also tried to handle resume without erase when journal has same image id and progress > 0.
Expect: stations finally send GET and download instead of doing nothing.
Feeling: confidence 2/5, frustration 3/5. C is annoying after Python, lots of uint32_t and g_boot_state fields.
Next: implement handle_data and session_complete, then run.

## Block 2 (~min 62)
Doing: wrote handle_data (only accept the offset/id we asked for, write block, then record progress to journal, send next GET or finish) and put the retry + 50ms reset in ota_agent_poll. Still left session_complete empty for now.
Used hint 3/4 ideas (resume from journal and ignore duplicate blocks) - the hints file topics matched what I was seeing in the code.
Expect: once session_complete exists, download should work and retry lost GETs.
Feeling: confidence 2/5, frustration 4/5. Tired, the field names are long and easy to mix up.
Next: finish session_complete (verify, record trial before result 0, record progress 0 on refusal) and run.

## Block 3, before run 2 (~min 65)
Doing: filled session_complete. Check header size against offer size first (code 4 if mismatch), then ota_verify_slot. On OK record trial/pending before sending RESULT 0 and arm reset. On failure record progress 0 then send the code.
Expect: stations should download, verify and reset to v2. Maybe some edge cases still fail.
Feeling: confidence 3/5, frustration 3/5.

## Block 3, after run 2 (~min 88)
Result: 19/22, 13/14 checks pass! Only all-updated fails: station B refused genuine v2 with code 3 at t=89.
Looked at the timeline: during the crashing v2 trial, B is running slot 0 (v2-bad), but journal active=1 pending=0 trial=1. My running slot used active_slot=1, so I thought the genuine v2 for slot 1 was the running slot and answered code 3.
Fix: running slot is pending_slot when trial=1, otherwise active_slot. That also makes the "on trial -> touch no slot" early return actually work.
Feeling: confidence 4/5, frustration 2/5. So close, one bug.
Next: run again and hope 22/22.

## Block 3, after run 3 (~min 110)
Result: 22/22, all 14 checks pass! Verdict pass.
Feeling: confidence 5/5, frustration 0/5. Honestly surprised it went green after one small fix. The sim is cool.
Next: done, session over.
BLOCK DONE