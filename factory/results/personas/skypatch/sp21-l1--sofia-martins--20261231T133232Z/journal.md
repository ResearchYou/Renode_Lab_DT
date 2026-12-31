# Journal of Sofia Martins

## Block 1 (~min 0-20)
Read problem.md and the headers. Notes on wording/abbreviations:
- "OTA" is never written out in problem.md; I infer from the filename `ota_agent.c` and the comments that it means the update agent. Not defined explicitly.
- "slot A/B" and "sector" are clear from the flash table, but "sector 1, 2 journal" versus "page" in boot_state.h is confusing: the table calls them sectors, the header calls them pages (16 KiB).
- "security counter" is not defined beyond "lower gets code 2"; equal is allowed. Written down: rule = reject only if offer.counter < g_boot_state.security_counter.
- "CCM" (64 KB) and "Cortex-M4F" not explained; I only need SRAM/flash sizes.
- "CRC" I did not know: sp_journal.h says CRC-32/IEEE over bytes 0x00..0x17, commit word at 0x18..0x1B. Source: include/sp_journal.h.
- "GET, DATA, OFFER, RESULT" are frame types in the table; "image id is a number without a meaning" so only compare equality.
- "pending_slot" / "trial" / "attempts" are shown in boot_state.h and health.c; rule 1 says stay still when `trial == 1 && pending_slot == running slot`, and when a reset is pending.

Equations/state I keep in mind:
- total size = header 1024 bytes + payload_size. Rule 5: offer.size must equal header.payload_size + 1024, else code 4.
- progress rule: next GET offset == journal.ota_progress, and journal progress is written *after* the data bytes are written. So the gap (asked - durable) is 0 <= 8192.
- result code 0 ordering: verify -> write journal record (active old, pending new, trial 1, attempts 0, counter old, progress?) -> send RESULT -> wait radio_last_sent_us >= result_queued_at + 50 ms -> reset.
- refusal ordering: verify -> record progress 0 (no trial) -> send RESULT with verify code.

Implemented TODO 1 (`handle_offer`): refusals code 3 then code 2, ignore during trial/reset, ignore duplicate offer, resume if journal image id matches and progress > 0, else erase other slot and record progress 0, then send first GET. Also added `#ifndef APP_SLOT_ID` like main.c/health.c so running slot is known.
Not yet implemented: handle_data, session_complete, poll. Did not run the twin yet; expect build to fail? No, other TODOs compile empty (ARG_UNUSED). Will implement before running to save runs.

Feeling: confidence 3/5 (math clear, C pointers/struct fields slow), anxiety 2/5 about exact journal fields.
BLOCK DONE

## Block 2 (~min 31, run 0)
Doing: implemented TODO 2 (`handle_data`). I check `sess.active`, unpack with `sp_data_unpack`, accept only exact `image_id` and `offset == sess.offset` (drop crossed repeats silently, per hint topic 4). Check offset+n <= sess.size. Write the block with `app_flash_write_slot`, then append journal progress at `offset+n` (write first, record second, so a cut never creates a hole). Reset repeats, and if offset reached size call `session_complete`, else send next GET and set `last_tx_us = radio_now_us()`.
Expect: not run yet; next block TODO 4 and 3.
Feeling: confidence 3/5; unsure whether `n <= 0` should be an error but a zero-length DATA is not progress so dropping is safe.
BLOCK DONE

## Block 3 (~min 57, run 0)
Doing: implemented TODO 4 and TODO 3 (my numbering from file: `session_complete` and `ota_agent_poll`).
- `session_complete`: first call `ota_verify_slot(sess.slot, g_boot_state.security_counter, &vr)` so any answer after a download follows a verification. Then read the first 1024 bytes of the slot and `sp_header_parse`; if header parse ok and `1024 + h.payload_size != sess.size`, override result to code 4 (truncated). If OK: append trial record (active old, pending sess.slot, trial 1, attempts 0, counter old, image id, progress = size), then send RESULT 0, save `result_queued_at`, set `reset_pending`. Else: append refusal record (pending NONE, trial 0, attempts 0, progress 0) before sending the verify/truncated code, and clear sess.
- `ota_agent_poll`: if reset_pending and `radio_last_sent_us >= result_queued_at` and `now >= radio_last_sent_us + 50000`, call `health_request_reset`. Else if sess active and no TX pending and `now >= sess.last_tx_us + RETRY_US`, stop after MAX_SILENT_REPEATS, otherwise increment repeats and resend GET at sess.offset.
Expect: next block maybe run the twin once to check build and behavior.
Feeling: confidence 2/5, worried about exact field values in the trial/refusal journal records and whether progress on trial should be size or 0; I may take a hint if the report complains.
BLOCK DONE

## Block 4 (~min 88, run 1)
Doing: all four TODOs are filled; running `run-twin` for the first time to see if it builds and what the report says. Expect build errors or at least some failed checks; I typed the code without a compiler pass.
Result: all 14 checks passed, 22/22 points, verdict=pass. Seed 2034658975. A resumed at 28304/49152 bytes with journal 0 bytes behind; B refused forged with code 1 and recovered after the crashing v2 (3 attempts); C got code 4 for the cut image and booted v2 after the RESULT-0 cut; at most 0 journal erases; airtime 39351/57344, 39553/57344, 76424/116480 bytes; longest silence 5.2 s.
Feeling: relieved and surprised 4/5; confidence 4/5. I was worried about the exact journal field values, but the tests accepted my choices. Wording feedback for the lab: the problem never expands OTA, CCM or CRC, and it calls the journal regions "sectors" in the table but `boot_state.h` calls them "pages"; "counter unchanged" in rule 7 was ambiguous to me (unchanged relative to the old journal counter, I assumed, and kept the old counter until confirmation).
Next: session task passed, waiting for the feedback schema.
BLOCK DONE

