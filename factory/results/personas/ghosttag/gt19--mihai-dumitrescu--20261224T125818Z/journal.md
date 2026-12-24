# Journal of Mihai Dumitrescu

## Block 1, start (~min 0)
Read the problem statement twice and all the starter comments (source: problem/problem.md, firmware/ghost_protocol.c). Plan:
1. SipHash-2-4 first (TODO 1) — canonical 2 compression rounds / 4 finalization rounds, little-endian words, last block has length in the top byte. There are checkpoints in problem.md if vectors fail.
2. Ratchet (TODO 2): SipHash over 52 || epoch_le || lane, lanes 0/1, replace key after both.
3. Packet (TODO 3) / verify (TODO 4) after that.
Trying check to see the baseline first.

## Block 1, check 1 (~min 3)
Result: baseline failures=108, mostly all SipHash vectors got 0, as expected from the stubs.
Feeling: confidence 3/5, frustration 1/5. Clear contract, but 108 failures looks scary at first.

## Block 1, check 2 (~min 12)
Did: implemented SipHash-2-4 (two SipRounds per message block, b = (len << 56) | tail bytes, v2 ^= 0xff then four final rounds) and ratchet_step with 0x52 || next_epoch_le || lane, computing both lanes into next_key before memcpy (source: problem.md "Cryptographic contract"). Ran check.
Expect: all 64 SipHash vectors and the epoch-16 ratchet vector go green.
Result: both passed on the first try. failures=43.
Feeling: confidence 4/5, frustration 1/5. Nice, the checkpoints weren't needed.

## Block 1, check 3 (~min 24)
Did: implemented build_with_epoch_key (v3 header, EID domain 0x45 over epoch||sector, MAC key XOR 0x4d/0x41/0x43/0xa7 at bytes 0,7,8,15, MAC over bytes 0..19) and ghost_verify_payload (16-bit company ID check byte-by-byte, version 3, epoch <= 1,000,000, constant-time compare bytes 12..27 with bitwise OR) (source: problem.md "Fixed 28-byte packet" and "Cryptographic contract"). Ran check.
Expect: wire contract area 70/70.
Result: 70/70 green, including the exact 28-byte packet. failures=39, all journal.
Feeling: confidence 4/5, frustration 1/5. Crypto was the part I was most worried about as a C beginner.
Next block: read the journal contract again carefully, especially uncertainty scanning and the last-slot worked example, then implement ghost_state_boot, lease reservation and ghost_state_next_payload.

BLOCK DONE

## Block 2, implementation (~min 80)
Did: re-read the journal contract and the pseudocode (source: problem.md "Persistent journal contract" and the lease rules table). Implemented slot_used/slot_valid/read_slot, append_lease (ratchet 16 steps, erase other page only on rollover using a rollover flag in journal_next, build 40-byte slot, write 36-byte body then 4-byte commit separately, bump generation/erase_count/lease_end/journal_next only after both writes succeed), ghost_state_boot (scan each page until first all-0xff slot keeping highest generation valid record, uncertainty check after newest record plus other page slot 0 when newest is slot 101, advance 32 epochs when uncertain, then reserve a lease), and ghost_state_next_payload (reserve when epoch == lease_end, build payload from current key, advance epoch and ratchet once).
First check attempt: lab command exited 255 without a result, said platform problem, not counted. Tried again and it worked.

## Block 2, check 5 (~min 100)
Result: PROTOCOL_TESTS failures=0 — all 7 areas green (SipHash 70/70, journal checkpoints 11/11, recovery 8/8, torn body 5/5, corrupted record 5/5, rollover 6/6, endurance 4/4), object inspection accepted.
Feeling: confidence 4/5, frustration 1/5. Surprised it all passed first time; the last-slot worked example really helped me get the uncertainty rule right. Still slightly unsure the hidden suite's last-slot rollover fixture and odd corruptions match my reading.
Next: run the full twin simulation (first run) to see the 6 tags, gateways, clone, replay attacker and reboot recovery.

## Block 2, run 1 (~min 108)
Expect: host suite 139 checks pass, tag 1 recovers from its journal and resumes at epoch 16, clone and replay rejected, energy <=80.
Result: PROTOCOL_CONTRACT_TESTS failures=0 (113/113 wire, 8/8 recovery, 6/6 torn writes, 3/3 corrupt, 5/5 rollover, 4/4 endurance). Twin validation: 10/10 checks, GHOST_VALIDATION passed=1 ... recovered=1 energy=35/80, "GHOSTTAG FLEET SURVIVED THE APOCALYPSE". Tag 1's recovered epoch was 16, matching the reference worked example; flash writes=2, erases=0 at first boot.
Feeling: confidence 5/5, frustration 0/5. Genuinely relieved — all 139 hidden checks and the Renode swarm passed on the first twin run. The worked examples in the statement were the key.

BLOCK DONE

