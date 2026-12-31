# Journal of Ioana Popescu

## Block 1 (~min 0-40, start)
Read problem.md once top to bottom, then headers. This is a lot of new stuff (CRC, slots, journal), but I recognize structs and arrays from PCLP. The task is in ota_agent.c, four TODOs. I checked sp_frame.h for OFFER/DATA/GET/RESULT layouts and boot_state.h for journal fields. I wrote handle_offer: wrong slot -> code 3, lower counter -> code 2, wait if trial/reset/transfer, erase + record progress 0 for a new image, or resume from journal if same image id, then send GET. (source: problem.md "Rules" 1-3 and hints.md). I haven't implemented data/retry/verify yet.
Feeling: confidence 2/5, anxiety 3/5.
Run: started run-twin for the handle_offer change; still waiting for the report at block end.
BLOCK DONE

## Block 2 (~min 31)
The twin did not start: cluster reported timeout, run not counted. Not my code, the message says platform problem. Try again later.
Did: wrote handle_data (source: problem.md "Rules" 2, 3, 4 and hints 4). Check image id and offset equal what we expect, drop duplicates, write flash first then record progress, then either GET next offset or call session_complete.
Feeling: confidence 2/5, frustration 3/5 because the twin timed out (nu inteleg cluster).
Next: session_complete (verify, size check, record trial, RESULT 0, reset) and retry in poll.
BLOCK DONE

## Block 2 restart (~min 40)
My whole last block was rejected for 69 typed lines (over 50), so firmware went back to the empty TODOs. I need to be careful with the line count and write smaller pieces. Redid handle_offer, same logic (wrong slot code 3, lower counter code 2, ignore on trial/reset/active, erase and record 0 for new image, resume from journal for same image id, send GET). (source: problem.md Rules 1-3, hints 1, 3, 7, 9).
Feeling: frustrated 3/5, "of" I lost the data handler too. Confidence still 2/5.
BLOCK DONE

## Block 3 (~min 80)
Redid handle_data: accept only expected image id and offset, drop duplicates, write flash, then record progress (source: problem.md Rules 2-4, hints 3-4). Kept it under the line limit this time.
Feeling: careful 3/5, still waiting to see a run work.
BLOCK DONE

## Block 4 (~min 99)
Wrote session_complete and ota_agent_poll. On finish: verify slot, check header payload_size + 1024 against offer size -> code 4 (hint 8), refusal records no trial and progress 0 (hint 5), success records pending slot/trial=1/attempts=0/counter unchanged BEFORE RESULT 0 (rule 7, hint 6), then reset 50 ms after the RESULT was actually transmitted. Poll retries GET after RETRY_US, gives up after MAX_SILENT_REPEATS. (source: problem.md Rules 5-8, hints 2, 5, 6, 8). Now I want to run the twin.
Feeling: hopeful but anxious 3/5.
Run: 18/22, 12/14 checks. Two fails, both station B: (1) it wrote a new image over an unerased slot because forged and genuine v2 share image id 217 and after the refusal progress was 0; (2) it refused the genuine v2 with code 3 while the crashing v2 was on trial — I used active_slot as the running slot, but during trial the running slot is pending_slot. Fixed: resume only if progress > 0 (else erase), and compute running slot from pending_slot when trial is set. (source: report evidence, driver.log, problem.md rule 1.)
Feeling: really happy almost everything passed, confidence 4/5.
Run: started run-twin to check the two station B fixes.
Result: PASS 22/22, all 14 checks green. all-updated and erase-discipline both fixed. I'm relieved — the lab was hard at first (especially CRC/slots/journal, all new to me), but the hints and the report explained what to check. Now I understand why you write data before progress and record the trial before RESULT 0.
Feeling: confidence 4/5, satisfaction 5/5. Session finished before the two hours.
BLOCK DONE
BLOCK DONE