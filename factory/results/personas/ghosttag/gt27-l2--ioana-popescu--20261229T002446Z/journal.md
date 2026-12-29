# Journal of Ioana Popescu

## Block 1 (~min 0)
Read the problem statement top to bottom. Level 2 means my TODOs are only 5 and 6: ghost_state_boot and ghost_state_next_payload. The journal format is in bytes 0..39: magic, generation, resume epoch, erase count, key, CRC32, and commit word written last. I opened ghost_protocol.c and saw crc32, encode_record, decode_record and all_erased are already given. The packet code works already.
Doing: added a static helper write_committed_record() that writes bytes 0..35 then the 4-byte commit in a separate storage.write. Also started ghost_state_boot with the scan over both pages, stopping at the first erased slot, keeping the valid record with highest generation (source: problem.md J3, J4, J5).
Typed too much this block (hit the 50-line allowance); deleting some half-written uncertain-slot code to stay legal.
Result: not tested yet, boot still returns -1.
Feeling: confidence 2/5, a bit nervous about rollover and the uncertain-slot rule J8. Next block: add uncertain-slot detection and finish the lease reservation.
BLOCK DONE

## Block 2 (~min 40)
Doing: finished uncertain-slot detection (J8) and computed starting epoch E (resume + 32 if uncertain) and keys at E and E+16 from the newest record's key (source: problem.md J8, J9, J10). Still returns -1 before touching flash.
Result: not compiled yet, next block adds next-slot choice, erase count and the bootstrap record write.
Feeling: confidence 2/5; I keep re-reading J6/J7 to see when an erase happens.
BLOCK DONE

## Block 3 (~min 66)
Doing: added next-slot selection (first erased slot after newest, or rollover erasing the other page), erase count, state fields and write_committed_record at the end of ghost_state_boot (source: problem.md J6, J7, J10). Then ran check.
Result: boot passes all journal checkpoints, the worked record, torn-body recovery, corrupted records and rollover fixture setup. Remaining failures all say ghost_state_next_payload returned -1, because TODO 6 is still a stub. Good sign!
Feeling: confidence 3/5, relieved the journal scan works. Next block: implement next_payload.
BLOCK DONE

## Block 4 (~min 106)
Doing: implemented ghost_state_next_payload: renews lease when epoch==lease_end (erase other page if journal_next is past slot 101, write new record, update generation/lease_end), otherwise just emits payload with build_with_epoch_key, advances epoch and ratchets key once (source: problem.md J13, J14).
Result: ran check. All sample areas pass: journal checkpoints 11/11, torn body 5/5, corrupted record 5/5, page rollover 6/6, endurance 4/4. PROTOCOL_TESTS failures=0.
Feeling: confidence 4/5, very happy but still need the full twin because the graded suite has more corruption fixtures. Next block: run twin.
BLOCK DONE

## Block 5 (~min 130)
Doing: ran run-twin on the full swarm.
Result: 11/11 checks passed! Native graded suite 113/113 SipHash, torn writes 6/6, corrupted record 3/3, page rollover 5/5, endurance 4/4. Power-cut recovery: boot 1 epoch 1680, boot 2 epoch 1728; energy=75/80; GHOST_VALIDATION passed=1; GHOSTTAG FLEET SURVIVED THE APOCALYPSE.
Feeling: confidence 5/5, huge relief that it passed on the first twin run. Done!
BLOCK DONE