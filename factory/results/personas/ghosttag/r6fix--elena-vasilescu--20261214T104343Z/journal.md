# Journal of Elena Vasilescu

## Block 1, before run 1 (~min 4)
Read the problem twice, skipping the crypto prose; took the wire table first, like a
datasheet header.

Packet layout, 28 bytes, LE (source: problem.md "Fixed 28-byte packet"):
```
 b0 b1 | b2 | b3  | b4..b7  | b8..b11 | b12..b19 | b20..b27
 F00D  | 03 | flg | epoch   | sector  | EID      | MAC(0..19)
```
Journal slot 40 B: magic, gen, resume-epoch, erase cnt, key, CRC(0..31), commit word
last. Reads like a two-word CMOS config record with a commit word as the "valid" flag —
that part is familiar hardware thinking (like writing checksum+tag after the payload).

What I still do not know: the SipHash round dance (20+ years since wrote C like this),
and the SipHash step is not a register poke with a mask, it is arithmetic. Let me write a
brutally explicit version first: it is arithmetic on 4 words held in locals, so no
structs and no function pointers — good. Rotation goes in a helper (already given,
rotate_left).

Confidence 3/5, frustration 2/5. Next: write SipHash against the checkpoints in the
problem.

## Block 1, check 1 (~min 10)
Wrote SipHash (explicit 4-word state, two rounds per block, length in the top byte of the
last word), the ratchet, the packet builder and a verify that rebuilds the packet and
ORs all 28 differences (no early exit).
Result: all 64 SipHash vectors green. Ratchet red: expected 2f2d… got 33f7…, AND the
two halves are identical — the giveaway. Lane for bytes 0..7 must start as 0, my input
buffer then stayed at 1 for the first call. Fixed.
Feeling: confidence 2/5 on the ratchet, it is still red. Note to self: the got value
must equal the documented epoch-16 key `2f2d3762…`; anything else is my bug.
Next: after the lane fix, write the journal layer.

## Block 1, check 2 (~min 24)
Lane fix did NOT change the answer. Looked at the 40-byte record table: key at bytes
16..31 is 16 bytes. That table is also the fastest oracle — if the boot writes exactly
those bytes, the ratchet is right. Wrote slot helpers (offset, read, append body+commit,
validity), the page scan, has_uncertain_after, reserve_lease, boot and next_payload.
Two self-corrections before compiling: `memcpy(record+16, key, 8)` (key is 16), and a
double-written `ghost_build_payload` header from a bad edit.
Feeling: key layout and the LE numbering of the lane byte both still open.
Next: check and read the exact expected/got on the fresh-record test.

## Block 1, checks 3-7 (~min 40)
Check 3 was a pure build break: redefined `ghost_build_payload` (my earlier edit lost a
brace) and a dropped argument. The two long gcc notes scrolled past each other; the second
line ("makes pointer from integer") was the useful one.
Then one logic bug per check, each visible in the dump:
- check 4: payload 1 rejected because I left the RAM epoch one ahead of the key after each
  emit. Rules now: key matches `epoch` at all times, emit, then one ratchet step.
- check 5: only one record landed in page 0 while appending; I only probed `journal_next`
  and never looked for the first *erased* slot after it. Wrote a two-step seek instead.
- check 6: the seek test `slot % 102 == 0` is also true for slot 0, so a fresh journal
  "rolled" into page 1 with an erase (record 1 at page 1, erase count 1). Added `slot != 0`.
Check 7: 80/80 green, record 1 byte-identical to the worked example (`52545347 01 000000
10 000000 …`), 125 records / 1 erase across 2000 epochs.
Feeling: confidence 4/5, frustration 2/5. Every failure was address arithmetic, none was
convertibility. The dump showing one slot per record with gen and resume rising by 16 reads
exactly like a flash dev screenshot.
## Block 1, after run 1 (~min 50)
Run 1: native graded-style suite 170/173. The fleet itself is fine: 6/6 tags rotating,
clone rejected 56 times, replay rejected 30, tag 1 resumed at epoch 16, energy 35/80.
Only "page rollover" fails, 3 of 5:
- "torn first record on the other page cannot reuse a lease": after the cut the flip-flop
  still held my incremented erase count, so the retry wrote erase count 1 into a page whose
  only record says 0 — bit 0 off-to-on, and `storage.write` refused it ("flash only clears
  bits"). RAM must go back with the flash: after a failed record in a page I erased, drop
  the erase count again and point back at that slot 0.
- "page rollover commits first record on the other page": newest record in page 0 slot 101,
  other page has free slots → my boot seek sets the successor to the start of page 1, and
  the seek loop then rolls and erases page 0 before the successor exists. Rule needed: a
  roll only happens when the newest record lives on a page that is itself full.
- the generation then also needs a floor: the other page's lowest generation minus its
  slot index (a full page under the newest record means its successor already erased that
  page; if that record is missing, new records must not go below what it wiped).
Feeling: confidence 3/5, frustration 3/5. These are address/generation bookkeeping, not
the protocol; the last one only showed up because the check phrases it as "epoch reuse".
## Block 1, before run 2 (~min 56)
Expect: rollover area green (torn first record retried with erase count 0, page 1 first
record written, generation floor holds), fleet still passing.

## Block 1, before run 1 (~min 44)
Expect: the native suite green in the run log, the gateway rejecting the clone and the
replay, tag 1 resuming above its old epoch, energy under 80.

## Block 1, after run 2 (~min 62)
Byte-for-byte the same failure lines as run 1 — suspicious, my rollover changes reached
nothing. Read `fake_write` in the sample: it zero-fills a write that hits a 0→1 bit and
keeps going, it does not refuse. So page 1 slot 0 already holds the half of the cut record
at that address (36 B cut to 18: magic, gen, resume 32, erase count byte 0, 7 key bytes).
The retry writes the full body with erase count 1 → byte 19 wants 0x01, flash holds
partial key 0x00 → 0→1. Two consequences I had wrong:
- the retry cannot be a plain rewrite, the runtime budget would also pay a third write;
- the commit word can be repaired in place, since the CRC does not cover it.
So append must read the slot back first and only write what the flash does not already
hold, body (if any bits differ) then commit. Flash is the book of record.
Feeling: confidence 2/5 — this is subtle for a 1 h sprint, and I am at 6 of 15 runs.

## Block 1, before run 3 (~min 66)
Expect: retry after the cut costs one write (commit only), rollover green, fleet unchanged.
If the retry still rewrites the body, the text will show the same offset with the new
value being my byte and the flash value being a leftover key byte — that means slot 0 is
still seen as erased and the lookahead in boot is missing.

## Block 1, after run 3 + check 9/10 (~min 85)
Run 3 collapsed the journal: 0 writes on a fresh journal, every record in an erased slot
simply vanished. Root cause my own: `slot_seen() == 0` means *all 0xff*; a half-written cut
record has a non-0xff magic and is therefore "not erased" to my seek, so `journal_next`
ran off the page at once.
Fix, and it is the same hardware distinction everywhere: a slot is *blank* only while its
whole 36-byte body is 0xff. Append a body only into a blank slot; if the body is already
there (torn retry) keep it and just complete the commit; a boot with no record at all
jumps over blank-less slots so a cut first record is never rewritten. A cut boot where the
very first write of the journal did not land (the erase count would then claim an erase that
never happened) is covered by an erase count of UINT32_MAX.
Check 9: bodies right, but all commits "missing" — I compared the commit against the slot
snapshot taken before the body write. Cleared the snapshot after the body write; check 10 is
80/80 again, commitments distinct from bodies.
Feeling: confidence 3/5, frustration 3/5 (10 of 15 runs gone, this one area cost four).

## Block 1, before run 4 (~min 88)
Expect: torn first record retries as commit-only at page 1 slot 0, tighten pass 1 erase,
generation floor holds, fleet as in run 1.

## Block 1, end (~min 90)
`run-twin` refused: "typing the 509 lines you changed this block has taken about 509
minutes, which uses up the 480 minutes left". So my pacing was wildly off — I wrote the
whole journal layer plus a repair pass in one block. Lesson for the next blocks: I cannot
"catch up" with more code, every further line costs a line of session time. State at the
block end: sample 80/80 (check 10), the four rollover fixes from run 3 untested on the twin.
Priorities next block, no new code if I can help it: find where the graded "tighten" lives
and make pass 1 behave like second 3 (erase is a power cut only if flash writes happen
after it), and the second rollover pass.
Feeling: confidence 3/5, frustration 4/5 — mostly at myself, the protocol half was quick.

BLOCK DONE

