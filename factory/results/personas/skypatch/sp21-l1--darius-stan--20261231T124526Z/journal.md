# Journal of Darius Stan

## Block 1 (~min 0-20)
Read problem.md fast, mostly the frames/checks tables. Looked at ota_agent.c and health.h/sp_frame.h.
Doing: wrote handle_offer (TODO 1): refuse wrong slot with code 3, refuse lower counter with code 2, ignore duplicate offers, resume from journal progress, else erase slot and save progress 0. Wrote about 37 lines.
Expect: compiles once other TODOs are filled, but nothing will happen on run yet.
Feeling: confidence 2/5, frustration 2/5. C is weird (why `->` everywhere) but logic looks like Python ifs.
Next: write handle_data (TODO 2) and session_complete (TODO 4), then run-twin.
## Block 2 (~min 36-56)
Doing: wrote session_complete (TODO 4): call ota_verify_slot with journal counter, check header size matches offer size (code 4 if not), and if ok write journal pending=new slot, trial=1, attempts=0, counter unchanged, then send RESULT 0 and set reset_pending. Else clear trial/progress and send the verify code.
Expect: still won't run until handle_data and poll are done. Header parsing may be wrong but compiler will tell.
Feeling: confidence 2/5, frustration 3/5. The "counter unchanged" in rule 7 is confusing but I copied it literally.
Next: handle_data (TODO 2) and ota_agent_poll (TODO 3), then first run.
## Block 3 (~min 64-84)
Doing: wrote handle_data (TODO 2): unpack image_id/offset/data, ignore if not active or wrong image/offset, write to slot, journal new progress, then send GET for next offset or call session_complete.
Expect: next block finish poll retry/reset; then compile errors maybe.
Feeling: confidence 2/5, frustration 3/5. Typing C takes me forever, 30 lines in 20 min is slow.
Next: ota_agent_poll (TODO 3), then run-twin.
## Block 4 (~min 93-113)
Doing: wrote ota_agent_poll (TODO 3): reset 50ms after RESULT 0 left, else resend GET when timer RETRY_US expires and no TX pending. All 4 TODOs now filled.
Expect: it builds; maybe some checks green like downgrade/wrong slot, transfer maybe works.
Feeling: confidence 3/5, frustration 2/5. Let's submit and see verdict like Codeforces.
Next: run-twin.
Result: 13/14 checks pass, only all-updated fails: station B refuses genuine v2 with code 3 during crashing-v2 trial. I used active_slot as running slot, but during a trial the running slot is pending_slot. Fixed running slot to pending when trial is on.
Expect: all green now.
Feeling: confidence 4/5, frustration 1/5. Cool sim, almost all green first submit.
Next: run-twin again.
Result: all 14 checks pass, 22/22 points, verdict pass.
Feeling: confidence 5/5, frustration 0/5. Two submits and done, like Codeforces. C was less scary than expected.
Next: done.
BLOCK DONE