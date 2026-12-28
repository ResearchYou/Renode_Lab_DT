# Journal of Sofia Martins

## Block 1 (~min 0-20)
Reading: problem.md, all headers, given/main.c and given/health.c. Notas: "OTA" (in the file name ota_agent.c) e "CCM" (in "64 KB of CCM") não estão definidos no enunciado; assumo OTA = over-the-air update and CCM = Core Coupled Memory. SHA-256, CRC, RESULT codes are in tables. The rule I must respect: only take offers for slot != running slot; counter lower -> code 2; equal allowed; while trial (trial=1 and pending_slot is running) do not touch a slot; erase slot before new image; write block then journal progress; verify, journal trial, then RESULT 0, then reset 50 ms after last_sent.

Doing: implemented handle_offer + running_slot helper in ota_agent.c. Running slot = trial ? pending_slot : active_slot. Check reset_pending, wrong slot code 3, downgrade code 2, trial do nothing, ignore repeated same offer. Resume from journal if ota_image_id matches and ota_progress > 0; otherwise erase slot, record progress 0 with current journal fields, start GET at 0. If progress already at size, call session_complete.
Expect: handle_offer logic compiles once session_complete is implemented; no run yet.
Feeling: confidence 4/5 (math/logic clear), frustration 2/5 (many abbreviations and C pointer/struct details).
Next block: implement handle_data, session_complete and ota_agent_poll.
BLOCK DONE

## Block 2 (~min 35-55)
Doing: implemented session_complete. First call ota_verify_slot(slot, g_boot_state.security_counter), then read the 1 KiB header and check sp_header_parse: if payload_size + SP_HEADER_SIZE != sess.size (the offer size includes the header, per "size (header included)"), override result to code 4. If OK, record active as before, pending = new slot, trial = 1, attempts = 0, counter unchanged, progress = size, then send RESULT 0 and set reset_pending/result_queued_at. If refusal, record progress 0 (no trial/pending) then send code. Wrote size comparison as 64-bit to avoid overflow.
Expect: compiles; handle_data and poll still TODO.
Feeling: confidence 3/5. The wording "size in the signed header and the size in the offer must agree" is not explicit that header's payload_size must be compared with offer size minus 1024; I assumed that because the offer size says "header included".
Next: implement handle_data and ota_agent_poll, then run-twin.
BLOCK DONE

## Block 3 (~min 55, run 1)
Doing: implemented handle_data (accept only matching image id and next offset; write slot, then record progress; next GET or session_complete) and ota_agent_poll (retry GET after RETRY_US, stop after MAX_SILENT_REPEATS; reset 50 ms after RESULT 0 has left with no TX pending). Typing-left says 49 lines, 32.7 min block cost, under 60 allowance.
Expect: build succeeds, no silence fails; maybe all-updated or some edge case fails.
Feeling: confidence 3/5, some doubt about trial handling and truncated check timing.
Result: run 1 PASS, 22/22 points, 14/14 checks. All checks green: all-updated, resume-after-cut, commit-cut, trial-cut, rollback, forged-rejected, downgrade-rejected, truncated-rejected, erase-discipline, airtime, no-silence.
Feeling after: confidence 5/5, relieved. The first complete build passed; the truncated size check was right.
Next: session finished; write feedback.
BLOCK DONE