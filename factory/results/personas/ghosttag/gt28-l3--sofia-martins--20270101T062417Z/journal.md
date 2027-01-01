# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and the starter. The vocabulary table defines BLE, EID, MAC, CRC,
SipHash, ratchet, epoch, lease, power cut, torn slot, uncertain slot, etc.
Words I had to look up in the table: EID, MAC, ratchet, lease, generation,
erase count, commit word, torn/uncertain slot, domain-separated, constant-time
comparison. "torn" and "uncertain" were the most confusing: a torn slot is any
non-erased invalid slot, and an uncertain slot is one where the newest record
could have been (after the newest valid one up to the first erased slot).

Math written down before coding:
- EID = SipHash(epoch_key, 0x45 || epoch_le32 || sector_le32), 8 bytes LE at 12..19.
- MAC key = epoch_key with bytes 0,7,8,15 XOR 0x4d,0x41,0x43,0xa7.
- MAC = SipHash(mac_key, packet bytes 0..19), 8 bytes LE at 20..27.
- Verify: check header (company 0d f0, version 3, flags 0 or 1), epoch <= 1e6,
  then accumulate XOR over all 16 bytes of EID+MAC (no early return).
- Journal record: magic 0x47535452, gen, resume_epoch, erase_count, key16,
  CRC32(bytes 0..31), commit 0xC01117ED. 102 slots per page of 4096.
- Lease: reserve writes record for epoch+16 before emitting epoch.

Block 1 plan: do TODO 3 (payload key/EID/MAC) and TODO 4 (verify), then run
`check` to see the first failure (should be the packet vector green, journal
red because TODO 5/6 not done).

## Block 1, edit + check (~min 10)
Doing: implemented build_with_epoch_key (EID domain 0x45, mac_key, MAC over 20
bytes) and ghost_verify_payload (header/flags/epoch checks, constant-time XOR
over bytes 12..27).
Expect: SipHash, ratchet and the 28-byte packet vector pass; journal checkpoint
will fail since boot/next_payload still return -1.
Result: SipHash and wire contract 70/70 pass, including the exact 28-byte packet
and tampered flags rejection. Journal areas fail because ghost_state_boot still
returns -1; checkpoint 1 shows page 0 slot 0 with magic=ok, resume=16, crc=bad,
commit=ok, and checkpoint 3 dumps three corrupt slots.
Feeling: confidence 3/5 (crypto part went smoothly, the journal wording about
"uncertain" slot and where the next record goes is dense), frustration 2/5.
Next block: implement ghost_state_boot (TODO 5) and next_payload (TODO 6):
scan pages, stop at first erased slot, pick highest generation, mark uncertain,
skip 32 epochs if uncertain, reserve lease by writing body then commit.

## Block 2, edit + check (~min 21 to ~min 54)
Doing: wrote `reserve_lease` (computes key at epoch+16, fills record, writes
36-byte body then 4-byte commit, rolls over by erasing the other page when the
current page's 102 slots are full) and `ghost_state_next_payload` (reject null
or epoch > lease_end, reserve when epoch == lease_end, emit, then epoch += 1
and one ratchet step).
I first wrote the whole boot scan too, but the terminal said 119 typed lines
against the 60-line block allowance and refused to start. That was annoying:
I reverted the boot scan back to the stub to carry it to the next block, and
kept reserve + next_payload (49 lines, cost 32.7 min).
Expect: wire contract still passes, journal still fails until boot is written.
Result: same as expected; wire contract 70/70, journal areas all fail with
boot returned -1.
Feeling: confidence 3/5, frustration 3/5 (the 60-line block limit forced a
split rewrite; nothing wrong with the code as far as the compiler says).
Next block: implement ghost_state_boot compactly (scan both pages, track
newest valid + invalid slots after it, uncertain -> skip 32 epochs, then
reserve).

## Block 3, edit + checks (~min 54 to ~min 83)
Doing: implemented ghost_state_boot compactly: scan both pages slot by slot
stopping at first erased slot, decode valid records keeping highest generation,
remember last invalid slot after the newest on its page (plus slot 0 of the
other page when newest is in slot 101), uncertain -> skip 32 ratchet epochs,
then reserve_lease.
First check: all journal checkpoints and most tests green, but every new record
had commit=missing (dump showed bytes 36..39 stayed ff ff ff ff). Cause: I
wrote `raw + JOURNAL_COMMIT_OFFSET` but encode_record only fills bytes 0..35
and leaves 36..39 as 0xff. Fix: one line `write_u32_le(raw + 36,
JOURNAL_COMMIT)` before the separate 4-byte commit write.
Second check: all sample areas pass, failures=0, object inspection accepted.
Feeling: confidence 4/5, relief; the "commit=missing" dump made the bug obvious.
Next: run the full twin simulation (`run-twin`) and inspect output/report.html
and output/tag-sample.log for energy and recovery checks.

## Block 4, before run (~min 83)
Doing: running the full twin (`run-twin`) now that the sample suite is green.
Expect: maybe some swarm check fails (power cut timing, energy on tag 1, or
gateway verification); the report should tell which.
Result: full pass on the first twin run! 11/11 points, task progress 9/9.
GHOST_VALIDATION passed=1 sector=0 tags=6/6 rotated=6/6 valid=527 rogues=56
replays=28 recovered=1 energy=75/80 void=0. The power-cut line shows boot 1 at
epoch 1680, boot 2 at 1728, newest record page 0 slot 101 gen 98 resume 1696,
invalid slot page 1 slot 0 (commit ffffffff), two-lease skip, end record page 1
slot 0 gen 99 resume 1744 erase_count 1. Energy exactly the reference 75/80.
Feeling: confidence 5/5, very satisfied. The commit-word dump from `check` was
the only real bug; the contract was long but mostly unambiguous once I used the
vocabulary table. Language note for feedback: words like "uncertain slot",
"torn body", "lease" and "reserved" take several re-reads, and the worked
examples in the table were what made them click.

BLOCK DONE

