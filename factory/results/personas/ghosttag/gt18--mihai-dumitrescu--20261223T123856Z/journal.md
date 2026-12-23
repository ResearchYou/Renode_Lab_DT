# Journal of Mihai Dumitrescu

## Block 1, start (~min 0)
Read problem.md twice, header and starter carefully. Plan:
1. SipHash-2-4 first (TODO 1), verify against the 64 vectors with `check`.
2. Then ratchet/packet/verify (TODOs 2-4).
3. Journal boot/next_payload (TODOs 5-6) last, reading the pseudocode and lease table closely.
No CMake experience here, so I will use the `check` command the problem mentions.
Pace: I'll do SipHash in this block, not more, because the C shifting and endianness details are new to me.
Note to self: `rotate_left` exists in the starter; partial final block needs the length in the top byte.

## Block 1, pre-check (~min 15)
Doing: implemented `sip_round` and `ghost_siphash24` from the SipHash checkpoints in problem.md (2 compression rounds, 4 final rounds, little-endian words, b = length<<56 | tail) (source: problem.md "SipHash checkpoints").
Expect: all 64 SipHash vectors pass; ratchet and payload checks still fail because of TODO stubs.
Feeling: confidence 3/5, slight worry about `length % 8` and the shift by 8*index on the last partial word.

## Block 1, post-check (~min 30)
Result: `[PASS] SipHash-2-4 all 64 vectors match` on the first try. Good. The rest of the suite fails as expected: ratchet returns the seed key unchanged, verify always false (the "tampered flags rejected" pass is a false positive for now, since verify returns false for everything), boot returns -1.
Also read the check output's object inspection: it compiled cleanly with -Wall -Wextra -Werror.
Feeling: confidence 4/5, motivated. The 64-vector pass on first try relieved my endianness worry.
Next block: TODO 2 ratchet_step, then TODO 3 packet and TODO 4 verify, then re-run `check`. I want to check the EID/MAC domain bytes carefully against problem.md before typing.
BLOCK DONE

## Block 2, start (~min 40)
Read problem.md sections "Cryptographic contract" and "Fixed 28-byte packet" again.
Plan: TODO 2 ratchet_step (two SipHash lanes, 6-byte input 0x52||epoch_le||lane, compute both into temp before replacing), then TODO 3 build_with_epoch_key (0x45||epoch||sector EID, MAC key XORs on bytes 0,7,8,15), then TODO 4 verify (reject company/version/epoch>1000000, accumulate XOR difference over bytes 12..27, no early exit).
Aware of the note in the starter: company ID is 16 bits, compare 2 bytes not read_u32_le.

## Block 2, pre-check (~min 62)
Doing: implemented ratchet_step, build_with_epoch_key, ghost_verify_payload (source: problem.md "Cryptographic contract").
Expect: ratchet vector matches; valid payload accepted; eid changes; tampered flags rejected; journal tests still fail because boot is a stub.
Feeling: confidence 3/5. The constant-time loop over bytes 12..27 covers both EID and MAC in one XOR accumulator; the MAC is computed from the header bytes we wrote into expected, so a tampered flags byte should change the MAC too.

## Block 2, post-check (~min 70)
Result: all 68/68 "SipHash and wire contract" checks pass, including the epoch-16 ratchet known answer and the tampered-flags reject. Crypto part is done.
The rest is all blocked on ghost_state_boot returning -1. I've used up my typing pace for this block anyway (~75 lines), so I'll stop and plan the journal carefully on paper before next block.
Feeling: confidence 4/5, satisfied. The journal contract is the part with the subtle rules (uncertain slots, two-lease skip, torn slots never reused); I want to re-read the pseudocode and the worked example line by line before writing it.
Next: TODO 5 boot (scan both pages, pick highest generation valid record, detect uncertain slots, reserve lease) and TODO 6 next_payload (reserve at lease_end, emit, advance).
BLOCK DONE

## Block 3, start (~min 80)
Spent a while annotating the journal contract and lease table before typing. Key points I'm implementing:
- scan each page slot 0..101, stop at first all-0xff slot; valid = magic + CRC32(0..31) + commit word 0xC01117ED; keep highest generation.
- uncertain = non-erased invalid slot between newest valid record and first erased slot of its page; when newest is in slot 101 also check slot 0 of the other page; if no record found, check both pages up to their first erased slot. Uncertain bumps epoch by 32 ratchet steps.
- reserve_lease computes key at epoch+16, writes bytes 0..35 then commit word at 36..39 in a separate 4-byte write. Target: first erased slot after newest on its page, else erase the other page (+1 erase_count) and slot 0. I store newest record offset in state->journal_next (UINT32_MAX for blank).
- next_payload reserves when epoch == lease_end, builds, advances epoch and ratchets once.

## Block 3, pre-check (~min 150)
Doing: implemented slot helpers, reserve_lease, ghost_state_boot, ghost_state_next_payload. That was about 170 lines, more than my usual block pace, so I expect this block to cost more time.
Expect: boot writes the worked 40-byte record; page rollover, torn body and corrupted record tests should pass.
Feeling: confidence 2/5. I am least sure about the uncertainty rule when no record is found and about which slot the next write goes to after a torn slot; the tests will tell me.

## Block 3, post-check (~min 160)
Result: PROTOCOL_TESTS failures=0, all areas green including worked record bytes, torn body, corrupted record and page rollover. Very relieved. I also removed the `__attribute__((unused))` on crc32 now that it is called for real.
Next: the problem says passing the native sample is necessary but not sufficient; time to run the full twin once and read the report/tag log.
Feeling: confidence 4/5, curious whether the Renode swarm behaves.

## Block 3, pre-twin (~min 162)
Doing: running `run-twin` on the complete implementation to check the 6-tag swarm, clone/replay rejection, tag 1 reboot recovery and the 80-unit energy budget.
Expect: GHOST_VALIDATION passed=1 and fleet survived; maybe some surprise in the Zephyr build.
Feeling: confidence 3/5, 1/5 nervous about the Renode part since I have never used it.

## Block 3, post-twin (~min 166)
Result: `GHOST_VALIDATION passed=1 ... recovered=1 energy=35/80` and `>>> GHOSTTAG FLEET SURVIVED THE APOCALYPSE <<<`. 10/10 checks pass. Tag 1 recovered at epoch 16 after the reset, no epoch reuse; clone and replay rejected; 35/80 energy units with 2 writes and 0 erases.
Feeling: confidence 5/5, very happy. The native check gave fast feedback and caught the SipHash/crypto parts cheaply; the only scary moment was trusting the journal edge cases before seeing them pass.
Next: nothing left to implement unless feedback is requested.
BLOCK DONE

