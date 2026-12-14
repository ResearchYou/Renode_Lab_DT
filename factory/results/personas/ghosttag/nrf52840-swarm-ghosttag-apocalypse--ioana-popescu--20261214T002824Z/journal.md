# Journal of Ioana Popescu

## Block 1, min 2
Sitting down. My partner is sick, so alone today. Lab 6 is "GhostTag": privacy tags with a 28-byte packet, a key ratchet, SipHash MAC, and a two-page flash journal. Read problem.md top to bottom once (source: problem.md). Honestly a lot of it is new: I heard of CRC in a lecture but never wrote one, no idea what SipHash really is, and the journal "lease" idea is confusing. The schedule says 0:00-1:00 is just reading + SipHash, so okay, I'll do that part first and not panic about the rest.

Key things I understand so far: the packet is fixed 28 bytes, bytes 20..27 are a MAC over 0..19. EID is a SipHash over 0x45 || epoch || sector. MAC key is the epoch key with bytes 0,7,8,15 XORed with magic constants. Epoch key comes from ratcheting with two SipHash calls over 0x52 || next_epoch || lane (lane 0 -> key[0..7], lane 1 -> key[8..15]), and only replace the key when both are computed.

There are helper functions read_u32_le etc. already, and a test file with the 64 SipHash vectors (well, 8 shown). First I'll just run the starter untouched to see the build output, like the IDE Run button.

Expect: loads of FAIL, TODO stubs.
Feeling: confidence 2/5, a bit overwhelmed. Nu stiu cum sa incep la journal part.

## Block 1, before run 1 (~min 12)
Problem: `./run-twin` does nothing — "Permission denied: shell". Even plain `ls` fails. So I can only edit files, no build output, no report. Ok, I'm going to write it blind and rely on reading my own code carefully. Annoying, of "ce sa fac".

What I wrote so far, from the contract only:
- SipHash-2-4 by the standard recipe: v0..v3 init from the constants, 2 compression rounds per block, final block with the low length byte in the top byte, then 4 finalization rounds, return XOR of all (source: problem.md "TODO 1" + SipHash being 2-4 in the name).
- ratchet_step: message = 0x52 || next_epoch LE || lane; lane 0 gives key[0..7], lane 1 gives key[8..15]; copy to a temporary and only then overwrite the key (source: problem.md "Cryptographic contract").
- build: header, then EID = SipHash(epoch_key, 0x45||epoch||sector) into bytes 12..19, MAC key = epoch key with bytes 0,7,8,15 XOR 0x4d,0x41,0x43,0xa7, MAC over bytes 0..19 into 20..27.
- verify: check company ID and version and epoch<=1,000,000, rebuild the payload from the epoch key and OR all differences from byte 12 to 27, compare once.
- journal: 40-byte records, CRC32, body first then the commit as a separate write.
Feeling: confidence 2/5 — the code "looks" right but I can't see a single PASS.

Also wrote the journal part already (probably too much for one block, ~120 lines, sorry):
- record = magic, generation, resume epoch, erase count, key, CRC32, commit; body 0..35 in one write, commit word in a second write.
- boot scans all 202 slots, keeps the newest valid one, and if an invalid non-erased slot came after it adds 2*16 epochs before reserving (source: problem.md "Persistent journal contract").
- next_payload reserves another lease when epoch+2 > lease_end, builds the payload for epoch+1, then ratchets RAM once.
Things I'm unsure about: whether the hardcoded SipHash constants and round order are exactly right (I typed them from the name of the algorithm, no reference at hand); whether the CRC32 I wrote is the right one ("IEEE" but I used the reversed polynomial); and whether "advance two lease widths" means adding 2*16 to the epoch or skipping two leases worth of records.

Next block: try to run again (maybe the shell comes back), else take a hint about the CRC and constants.
BLOCK DONE

## Block 2, min 21
Opened ghost_protocol.c and of — the SipHash function stops at "v0 += v1;" in the middle of the final block! Everything after it (ratchet, build, verify, boot) is still the stub. So block 1 basically vanished. De ce. Ok, retyping with the same design as before, but only the top of the file this block, and I'll type less per block from now on.

Expect: at least TODO 1 and 2 filled in.
Feeling: confidence 1/5, frustration 4/5. Two blocks gone and no output at all.

## Block 2, before run 1 (~min 33)
Tried `./run-twin` twice more: still "Permission denied: shell". So still zero feedback; I'm going with 0 runs used and all 18 left, which is scary given 120 minutes.
Wrote the rest of SipHash (finalization block done), ratchet_step, the EID/MAC build, verify, the CRC32 + record helpers, boot and next_payload. Started too fast again, I'm well over 25 lines this block too, of.

While rereading I found and fixed my own bugs — good that I reread instead of trusting it:
- the erase trigger fired on generation 102, which is still the LAST slot of page 0, so it erased the page it was writing into; now it fires on the first slot of a page (generation 103, 205...) (source: problem.md "When its page is full, erase the other page and continue at its first slot").
- slot offset used generation % 204 but records start at generation 1, so slot 0 was never used; now (generation - 1) % 204.
- on a torn journal I bumped the epoch by 32 but the stored key stayed the old one, so the record's key and resume epoch would disagree and the gateway could never verify. Now reserve_lease ratchets the key forward to the new epoch first.
- "invalid after" now clears when a newer valid record is adopted, else junk in an erased page would always trigger the jump.
Energy on the reboot path: gen 2 -> 33/80 units, gen 3 -> 49/80. Ok.
Next: try to run, and if the shell stays dead, think hard about SipHash constants.
BLOCK DONE

## Block 3, min 41
Opened the file first as told. Of — SipHash and the ratchet made it, but `ratchet_step` lost its very last line (`memcpy(key, next_key, 16)`), so the new key was computed and then thrown away. That one line would have made every ratchet a no-op. Everything from build downwards was still the stub. So last block mostly vanished too.

Retyped the rest: the 1 missing memcpy, EID/MAC build, verify, CRC32, record append with the separate commit write, the page-erase on the first slot of a page, boot recovery, and next_payload. Same design as before, plus the fixes I found last time.
Note to self for the next blocks: type in small chunks and check the tail of each edit before moving on, because the last lines are what disappears.

Feeling: confidence 1/5, frustration 5/5. Three blocks in, ~55 lines survived of ~450 typed, and still no run. Daca si block asta se pierde, chiar nu stiu.

## Block 4, min 61
Checked the file first. Blocks 3's tail did land this time: SipHash, ratchet (including the memcpy), build and verify are all there and correct as far as I can read them. What is missing is the whole journal part, plus there was a stray `}` left at line 213.

Fix plan, in small pieces so a lost tail costs less: (a) remove the stray `}`, (b) helpers crc32/slot_erased/slot_valid in one edit, (c) append_record + reserve_lease in another, (d) boot body, (e) next_payload. Grep after each to harden against loss.
Result of the above: all five pieces are in, no `(void)` casts left, joints reread and they look right.
Reasoning checks I did on the wildcard test: length 0..7 must still compress a partial block (mine always compresses, even length 0), and the epoch-16 known answer exercises the whole ratchet+SipHash path, so if the constants or the round structure were wrong that vector would fail loudly.
Tried run again: still "Permission denied: shell". Fourth block, zero runs.
Feeling: confidence 2/5 (the code reads right), frustration 5/5 — mostly about the tooling, not the task.

## Block 5, min 81
Checked first again. Block 4's tail lost `append_record` and `reserve_lease` completely, both function bodies, AND the last three lines of `slot_valid` (so it returned nothing usable — that one would have been a silently broken validator). Restored all of it in small pieces: slot_valid tail, the two helpers, boot body, next_payload. Grepped after each piece; no stubs remain and the joints read correctly.

Tried run: still blocked. Tried `./hint` too — "Permission denied: shell", so hints aren't reachable either unless they arrive as a file, and `*hint*` matches nothing. So I used the time to check the SipHash constants instead: they are the ASCII of the fixed words ("somepseudorand", "ome randome", l ym...), which matches the published 64-bit words, and the finalization uses 0xff and 4 rounds. The vector[0] value in the test file is the well-known output for key 00..0f, so if the constants or rounds were wrong that first check fails loudly rather than subtly.

Feeling: confidence 2/5, frustration 5/5. Everything is typed; what worries me now is the whole thing has never compiled — one missed brace or a `bool` without the header and I'd never know.
Next block: full careful read top to bottom for compile errors, since that is the only defect class I can still catch.

## Block 6, min 101
Checked first. Block 5 lost appended_record's closing brace and `return 0;` (so it did not compile at all) and reserve_lease entirely. Restored both, plus boot and next_payload bodies. Then read the whole file top to bottom.

Compile pass: braces balance, `bool`/`size_t`/`uint8_t` come in through ghost_protocol.h and `<string.h>`, `rotate_left` is defined before use, the `-(int32_t)(crc & 1)` mask is valid, `mac_key` is defined before the MAC, and the MAC is computed after bytes 0..19 are all written. No TODO stubs and no `(void)` casts left.

Did the energy arithmetic while reading: happy reboot path is 33/80 units, torn path 49/80 — fine. But the 256-epoch test asserts at most 32 writes and my count is 34 (one boot record + 17 reservations, 2 writes each). I changed the reservation trigger to fire only when the lease is actually used up, which is the tightest version I can reach, but I still count 34. So that one check is probably red and I cannot see it.

Tried run a last time: still "Permission denied: shell". 0 runs, 0 hints, six blocks. End of session.
Feeling: confidence 2/5. The protocol half reads right; the endurance margin and the fact nothing ever compiled are what worry me. Frustration 5/5 about the blocked shell.