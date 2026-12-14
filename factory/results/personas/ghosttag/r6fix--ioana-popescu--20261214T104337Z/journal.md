# Journal of Ioana Popescu

## Block 1, start (min 0)
Read problem.md top to bottom like always. It is long and full of words I do not
know (ratchet, lease, SipHash). Ok, so it is a Crypto/IEEE thing: SipHash,
CRC32 record, journal on fake flash. I am not going to lie, "RATCHET" scares me.
My plan: the six TODOs in order, like the problem says. 68 checks in the first
area are SipHash, so if that is green at least the crypto core is right.
Source: problem.md "Cryptographic contract" for the formula.

## Block 1, check 1 (~min 6)
Doing: wrote ghost_siphash24 (MACRO rounds copied from the description), and the
ratchet with domain 0x52 + lane 0/1. Also a SIP_TRACE macro to print state words
if it is wrong.
Result: check-01 -> all 64 SipHash vectors PASS and the epoch-16 ratchet known
answer PASS. My SIP_TRACE was not even needed, of. The wire contract checks
still fail because TODO 3/4 are stubs.
Feeling: confidence 3/5, relief 4/5. When the first 0000-test passed I almost
laughed.

## Block 1, check 2 (~min 14)
Doing: TODO 3 EID (domain 0x45 + epoch + sector) and MAC (key xor 0x4d/0x41/0x43/
0xa7), TODO 4 verify (company 2 bytes, version, epoch <= 1000000, then one
memcmp over EID+MAC so no early exit).
Result: whole wire contract area 68/68 PASS.
Feeling: confidence 3/5.

## Block 1, check 3-4 (~min 22)
Doing: journal. Wrote slot helpers, reserve_lease (body 36 bytes written at the
slot base, then separate 4-byte commit write), scan+recover boot, and
next_payload. I copied the decay table/pseudocode literally.
Result: compile errors first (undefined macros JOURNAL_CRC_OFFSET /
JOURNAL_CRC_LENGTH, one typo JOURNAL_JOURNAL_PAGE_COUNT). Fixed.
Then: fresh lease PASS, boot/reboot PASS, but "fresh record matches the worked
40-byte example" FAIL: my record has ffffffff where the commit word belongs.
So the commit is never written to the right place! Also the endurance test
erases twice instead of once.
Feeling: frustration 4/5, nu inteleg why the commit does not land. It says the
write succeeded, the bytes just are not there.

## Block 1, check 5-8 (~min 32)
Suspect the "unused marker" temporary. Removed __attribute__((unused)) from
crc32. Now the fake flash screams the actual thing: "storage.write(offset=0,
length=4) needs a 0 to 1 bit change at offset 0; flash holds 0x52, you wrote
0xff" -> the second write was still aimed at the record BASE, so its 4 commit
bytes came from record[0..3] (52 54 53 47), not record[36..39].
Fixed to base + JOURNAL_COMMIT_OFFSET. Also went back to writing the 36-byte
body at the slot base.

## Block 1, check 9-10 (~min 40)
Result: check-09/10 still show "commit=missing" and the FS error gone. So the
commit write still does not land at 36..39. I am now printing the base offset in
reserve_lease (printf works in both builds, problem.md says so) to see where it
thinks it is writing. My guess: journal_next is not what I think after the body
write.
Also added: on a failed commit write, re-read the 4 commit bytes and only step
past the slot if the whole word really landed (else a torn commit could be used
again).
Feeling: frustration 4/5, but at least the flash error told me something real.
Next: read the DBG reserve lines in the check log.
NOTE for myself: with debug prints on, check takes longer than 2 min, so keep
the terminal call with a big timeout or just wait.

## Block 1, check 11-13 (~min 60)
The DBG line was gold, but slow: 13 M lines with SIP traces on. Turned the SIP
trace off and printed found / used / next in boot instead. That showed the real
thing: "DBG boot found=0 used0=1": on the reboot the scan SEES slot 0 as used
but rejects it as invalid.
Why? Because the commit word was literally never written: I did memset(record,
0xff) and never did write_u32_le(record+36, JOURNAL_COMMIT), so the second write
wrote ff ff ff ff over ff ff ff ff. Added that one line.
The dump "commit=missing" was misleading me: dump_journal runs after the test and
the counted write refreshed nothing. My bad for trusting it.
After that: worked example PASS, reboot recovers (found=1, next=40). Only the
erase count is left: after slot 101/page 0 the next record goes to page 1 slot 0
but then straight back to page 0 slot 0 and erases AGAIN. Slot was computed from
the global offset (4136/40 = 103 -> looks full) instead of the offset inside the
page. Fixed slot to (next % PAGE) / 40.
Feeling: confidence 4/5. Two real bugs found, both mine, both small in the end.

## Block 1, check 14-15 (~min 72)
Result: check-15 -> failures=0. SipHash 68/68, recovery 8/8, endurance 4/4.
The page rollover now goes 4040 -> 4096 -> 4136 ... one erase overall.
Feeling: great relief, confidence 4/5, a bit shaky. Now the twin: real board,
clone + replay attacker, reset of tag 1 at t=3s.
Next: first run-twin, check the energy line and the validator output.

## Block 1, run 1 (~min 84)
Doing: run-twin. Expected: all native checks green (as in check-15), then the
fleet: rotation, clone and replay rejected, tag 1 recovering at a higher epoch,
units under 80.
Result: EVERYTHING passes. The run log even has the GRADED suite inside:
113/113, torn writes 6/6, corrupted record 3/3, page rollover 5/5, endurance 4/4,
and all nine validator checks PASS, energy 35/80, recovered_epochs=[16].
So the graded torn-write and corruption recovery work too — my own re-read of
the commit word and the conservative +32 were doing the right thing.
Feeling: confidence 5/5, honestly a bit shaky-happy. It runs, 35 units of 80.
Next: tidy away the debug prints (they are useful but noisy in the tag log) and
run the twin once more on the clean file to be sure.

## Block 1, run 2 (~min 96)
Doing: removed the two DBG printfs (and printf include). Left the SIP_TRACE hook
as a #define with GHOST_SIP_DEBUG 0. check-16 -> 80/80 failures=0, then run-twin.
Expect: same as run 1, still all green.
Result: run-02 all nine checks PASS again, energy=35/80, recovered_epochs=[16].
Nothing depended on the debug output.
Feeling: confidence 5/5, calm. The task is done and I could answer exam questions
about the lease, the commit word and why the epoch advances by 32.
Done for good, no hints used yet.