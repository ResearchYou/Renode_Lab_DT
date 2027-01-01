# Journal of Ioana Popescu

## Block 1 (~min 22)
Doing: read problem.md top to bottom, then the given C file and header. I recognised structs, pointers and memcpy from PCLP, but the CRC and SipHash code is a lot. I only had to edit the TODOs. For TODO 3 I copied the header lines that were already there and added the EID/MAC using the exact byte order from "Fixed 28-byte packet" and the domain byte 0x45 from the crypto contract (source: problem.md "Cryptographic contract"). For TODO 4 I checked the header bytes one by one, rejected flags other than 0 or 1 and epoch over 1000000, rebuilt the expected packet, and XORed bytes 12..27 into one diff so there is no early exit (source: problem.md "How your file is built" / constant-time definition).
Expect: the wire contract vector should match; verify should make the payload checks pass.
Result: ran `check` twice. First time the 28-byte packet passed but "valid v3 payload is accepted" failed. After adding verify, the first area is 70/70. Journal areas still fail because ghost_state_boot is still a stub returning -1.
Feeling: confidence 3/5, frustration 2/5. I was surprised the packet matched on the first try, but the journal pseudocode with "uncertain slots" is confusing and I will need to read it again next block.
Next: implement ghost_state_boot and the lease reservation, carefully check where the next record goes after torn slots.

## Block 2 (~min 62)
Doing: reread the journal pseudocode and the flash words table. I wrote the page scan with a 40-byte buffer, keeping the valid record with the highest generation, stopping at the first erased slot on each page. I added the "uncertain" check after the newest record (and slot 0 of the other page when the newest is in slot 101), and when uncertain I ratchet 32 epochs (2 x 16) and set recovered=true (source: problem.md "Lease rules as a table"). I also stored the next free offset in state.journal_next.
Expect: the corrupted-record checkpoints should get further, but without reserve_lease the later checks will still fail.
Result: checkpoint 1, 2, 3 now partially pass (4/11); SipHash/wire still 70/70. Failures say no record was written to flash and next_payload still returns -1, as expected.
Feeling: confidence 3/5, frustration 2/5. The uncertainty run took me a while to edit and I went over the 20-minute block; I still need the actual write and the ratchet advance in next_payload.
Next: add reserve_lease and ghost_state_next_payload.

## Block 3 (~min 100)
Doing: added reserve_lease: ratchet a temporary key 16 steps to next_epoch = epoch + 16, fill the 40-byte record with generation+1, resume epoch and erase_count, encode CRC with the given encode_record, write bytes 0..35 then the commit word in a separate 4-byte write, update generation and lease_end, and set journal_next or the full-page sentinel. If the page is full I erase the other page first and increment erase_count (source: problem.md "Persistent journal contract" and lease table). Then in boot I return reserve_lease(state), and next_payload reserves when epoch == lease_end, emits with the current key, then epoch++ and ratchet_step once (source: pseudocode in problem.md). I kept epoch_key unchanged during reserve so epoch E gets the old key.
Expect: all sample suite areas should pass, including 2000 epochs with one erase.
Result: check passed 100%, failures=0, all areas green (SipHash 70/70, journal 11/11, recovery 8/8, torn body 5/5, corrupted 5/5, rollover 6/6, endurance 4/4). Object inspection also accepted.
Feeling: confidence 5/5, relief. I want to run the actual twin now to see the tags and gateways, but the block is used up.
Next: run-twin and look at output/report.html and the tag log.

## Block 4 (~min 125)
Doing: ran the full twin (`run-twin`) without changing code, since check was green.
Expect: maybe something in the real Zephyr/Renode simulation would still differ from the host tests.
Result: the run completed all 8 virtual seconds. All 11 checks passed, including the power-cut recovery (boot 1 epoch 1680, boot 2 epoch 1728 with two-lease skip), clone and replay rejection, and energy 75/80. Report says 11 of 11 points, GHOST_VALIDATION passed=1, and ">>> GHOSTTAG FLEET SURVIVED THE APOCALYPSE <<<".
Feeling: confidence 5/5, very relieved and a bit proud. The journal/uncertain-slot part was the hardest to read, but the worked examples in problem.md helped.
Next: write feedback.json and finish.
BLOCK DONE

