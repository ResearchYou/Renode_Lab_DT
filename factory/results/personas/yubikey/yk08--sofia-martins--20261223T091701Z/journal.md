# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading problem.md carefully. The lab is about a mock HID security token with a replay ring of 8 pairs and, in level 3, keeping the counter and ring in flash across a reset.

Notes on wording:
- "YubiKey" is not explained, but from context it is a USB security token. "HMAC-SHA1" is just mentioned as what a real token would use; not needed.
- "RM0090" is not defined, but the text says I do not need it because the flash driver is given.
- "slot", "magic", "sector", "CRC" are explained in the glossary or starter comments. "STAMP"/abbreviations are not used.
- Level 2.1 replay rules are already in `auth_is_replay` and `auth_remember`. My task is only the two TODO functions `persist_state` and `restore_state`.

What the comments say to do:
- `persist_state`: `record_from_state(&rec)`, find first blank slot with `record_is_blank`, write with `record_write`; if no blank slot, `flash_erase_sector1(NULL)` and write to slot 0; print a message if a write fails.
- `restore_state`: find valid record with highest counter, `record_to_state`, then erase sector 1 and write it back to slot 0; if none valid, erase sector 1. Never erase before loading. Print restored counter with `uart_uint`.

I will write only `persist_state` first and run once, as the problem suggests, then `restore_state` in the next block.

## Block 1, run 1 (~min 12)
Doing: implemented `persist_state` following the TODO comment: `record_from_state`, scan slots with `record_is_blank`, `record_write` to the first blank; if none blank, `flash_erase_sector1(NULL)` then `record_write(0, &rec)`; print an error with `uart_puts` on failure, and a "persisted counter=" line on success.
Expect: build has only unused-function warnings for the restore helpers; UART shows "persisted counter=N" after each accepted AUTH; the 3 power-cut checks still fail because `restore_state` is empty.
Result: as expected. 25/28. Three failures: LOW_NONCE_NOT_FULL (got counter 1), REPLAY_DISTANCE_2 and REPLAY_SAME_SEQ (accepted after reset). The "persisted counter=" lines appear after every accepted AUTH (counter 1,2,3,4 before the reset). There are many "flash_controller: Unhandled write" warnings about PSIZE/PG; the problem notes say they are harmless.
Feeling: confidence 3/5, frustration 2/5. Relieved that the flash helpers work; the three failures are exactly the ones the statement predicted for a missing `restore_state`.
Next: implement `restore_state`: scan slots, keep the valid one with highest counter without erasing yet, load via `record_to_state`, then erase sector 1 and write that record to slot 0 (or just erase if none valid), and print the restored counter.

BLOCK DONE

## Block 2, start (~min 20)
Reading the `restore_state` TODO comment again. Order matters: find the newest valid record by highest `counter` (not by slot number, because after a wrap slot 0 could be old), call `record_to_state` on it before erasing anything, then erase sector 1 and write the same record back to slot 0. If no valid slot, just erase sector 1. Print the restored counter.

I will read each valid slot into a local `struct token_record` with `record_read` and keep a copy of the best one, so the data is in RAM before erase.

## Block 2, run 1 (~min 26)
Doing: implemented `restore_state` as above, with error prints on erase/write failure.
Expect: boot line shows "restored counter=4" after the reset, LOW_NONCE_NOT_FULL is accepted with counter 5, and the two replays of pre-reset pairs are rejected; all 28 checks pass.
Result of try 1: `run-twin` printed "The twin did not start ... platform problem, not your code. This run was not counted." No code error shown. Trying once more as the instructions say.
Result of try 2: same message, "the lab command ended with code 1 without a result", run not counted. This is a platform issue, not my code. I will try one more time later; my `restore_state` code is saved.
Result of try 3: same platform error again. Three tries, none counted, no compiler or twin output at all. The only thing I can do is keep my saved code and try again in the next block.

## Block 3, run 1 (~min 45)
The platform was working again. I did not change any code; just pressed Run.
Result: ALL 28 checks PASS. The boot log showed "restored counter=4" after the reset, LOW_NONCE_NOT_FULL was accepted as counter 5, REPLAY_DISTANCE_2 and REPLAY_SAME_SEQ were ERR_REPLAY with the counter unchanged. The restored counter of 4 matches the four accepted AUTHs before the reset.
Feeling: confidence 5/5, frustration 2/5 only because of the three stalled tries that were not my fault. The math and the TODO comments were clear; the only real difficulty was the platform outage.
Done. 28/28.

BLOCK DONE