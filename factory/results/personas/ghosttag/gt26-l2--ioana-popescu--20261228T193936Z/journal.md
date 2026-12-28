# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md top to bottom, then ghost_protocol.c and the header. It is level 2: TODOs 5 and 6, the journal boot recovery and next_payload. The SipHash, ratchet, packet and CRC/encode/decode helpers are already written, so I only need to use them.
The rules table for leases is the main thing I am keeping in front of me: fresh -> resume 16; clean reboot newest resume R -> write R+16 and RAM epoch R; uncertain slot -> skip 32 epochs; when epoch == lease_end write next lease E+16 before emitting.
Started writing small helpers ratchet_n (advance key several steps) and slot_kind (read one slot and tell erased / bad / valid record). Still need the scan in ghost_state_boot, reserve_lease, and ghost_state_next_payload.
Feeling: confidence 2/5, anxious about the uncertain-slot rule but I think the table is clear. Next: scan both pages and recover newest generation.

## Block 2, (~min 54)
Wrote reserve_lease: ratchets 16 steps for the new lease key, handles full page by erasing the other page and incrementing erase_count, encodes record, writes body 0..35 then commit word separately, updates generation/lease_end/next slot. The next-slot logic marks a full page with a sentinel offset >= GHOST_JOURNAL_SIZE so the next reserve knows to erase the other page first.
I had planned to also write next_payload, but it put me 6 lines over the 50-line block allowance, so I reverted it to the stub and will write it next block. Typing pace is tighter than I thought.
Feeling: confidence 2/5, a bit frustrated ("of, nu inteleg" why I typed so much), but reserve_lease looks structurally like the pseudocode.
Next: implement ghost_state_boot scan/uncertain/lease, then next_payload; then run check.

## Block 3, (~min 93)
Implemented ghost_state_boot: scan both pages stopping at first erased slot, keep highest generation, compute journal_next (first erased after newest, or sentinel meaning erase the other page if full), detect uncertain slots after newest / slot 0 of other page when newest at slot 101, skip 32 ratchet steps and set recovered, then reserve_lease. Also handled all-corrupt journals by marking uncertain and starting at 32.
First check failed to compile: misleading-indentation warnings from putting two ifs on one line, and maybe-uninitialized on best. Fixed with braces and initializing structs. Second check: checkpoints 1 and 3 pass, checkpoint 2 boot part passes, remaining failures are all because ghost_state_next_payload is still the stub.
Feeling: confidence 3/5, relieved the recovery scan passed all checkpoint boot cases; frustrated that the line allowance forced me to cram lines and hit -Werror.
Next: implement ghost_state_next_payload, then run check again.

## Block 4, (~min 114)
Implemented ghost_state_next_payload: reject null/out or epoch > lease_end, reserve_lease when epoch == lease_end, build the payload with the current epoch key, then epoch++ and ratchet_step to the next epoch.
check: all sample areas pass, 0 failures (including corrupted record, page rollover, endurance 2000 epochs 250 writes / 1 erase).
run-twin: GHOST_VALIDATION passed=1 tags=6/6 valid=527 rogues=56 replays=28 recovered=1 energy=75/80, 11/11 checks, GHOSTTAG FLEET SURVIVED THE APOCALYPSE.
Feeling: confidence 5/5, relieved and happy. The uncertain-slot table and doing the scan carefully paid off. The typing-line limit was the annoying part, but in the end the twin passed first try.
Next: done, write feedback.

BLOCK DONE

