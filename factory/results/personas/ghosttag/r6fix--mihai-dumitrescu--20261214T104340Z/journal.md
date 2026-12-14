# Journal of Mihai Dumitrescu

## Block 1, start (~min 2)
Doing: sat down after work, read problem.md end to end twice (source: whole file),
skimmed the header, the starter and the sample test, and the renode README.
Plan for tonight: SipHash first (TODO 1), then ratchet, packet, verify, then the
journal, then recovery, then energy. Same order as the suggested schedule but
shorter because I only have this evening.

What I know: Java backends, Arduino/ESP32 with the framework, C on a good day.
What I do not know: SipHash, CRC (given to me, fine), flash wear, ISRs, Zephyr.
That makes this the hardest thing so far. The problem statement is unusually
detailed: exact state after every SipRound, a worked 40-byte record, a lease
table. Good, I will lean on it.

Two things that already annoy me: no `ls`/`cat` in the terminal, so everything is
in the file tools, and the sample test only has 80 of the 139 graded checks
(torn-write/page-rollover are hidden). I will write the journal code very
carefully from the pseudocode.

Feeling: confidence 1/5, tiredness 3/5 but motivated.
Next: SipHash, byte-exact from the checkpoint table.

## Block 1, check 1 (~min 12)
Doing: wrote SIPROUND from the checkpoint table (v3^=m, 2 rounds, v0^=m;
v2^=0xff, 4 final rounds; last block = bytes | len<<56, i.e. (len<<56)|bytes),
the 0x52 ratchet step (both halves into a temp before copying back), the
0x45 EID, the MAC key with the four xors and the constant-time-ish compare.
Expected: the 64 vectors and the epoch-16 vector pass, header checks pass.
Result: 66/68. SipHash and the ratchet vector green on the first try. The
header checks failed because TODO 3 was still a stub; compile was clean.
Feeling: confidence 3/5, the bytes-vs-word-in-high-byte detail actually clicked.
Next: fill TODO 3.

## Block 1, check 2-3 (~min 22)
Doing: filled TODO 3 and TODO 4, added MAX_EPOCH (worked: bytes 0..1 compared,
version 3, epoch <= 1_000_000, EID/MAC diff OR-ed so no early exit).
Result: first a compile error, RATCHET_DOMAIN undeclared, because I pasted my
new #defines *inside* the SIPROUND macro body; nothing else. Moved them above
the macro. Then: SipHash and wire contract 68/68.
Feeling: confidence 4/5 for this part, a bit annoyed at myself for the paste
error; the compiler line number pointed straight at it.
Next: the journal is the big one: boot scan (both pages, stop at first erased
slot per page, highest generation), uncertain detection, lease table, append,
page rollover, energy budget.

## Block 2, checks 4-10 (~min 95-130)
Doing: record classifier (erased / valid / invalid, commit and CRC checked
before anything is trusted), planner for the next slot, append = key for
resume epoch, body in one 36-byte write, commit word in its own 4-byte write,
rollover = erase the other page then slot 0. Boot: zero the state, scan both
pages to the first erased slot, remember the highest generation, read it back,
mark `uncertain` for any non-erased slot after the newest record, +32 steps if
so, then reserve. TODO 6 reserves when epoch == lease_end, then emits once.

Where I went wrong, in order:
1. Two compile errors from unused things (state, invalid_before_newest). Easy.
2. The worked-example check failed with erases=1 and commit=0. Root cause: on
   a blank journal I still erased page 0 (erase count 1), and worse, the
   function kept using the old offset after correcting to slot 0. Fixed by
   planning the pointer before anything else.
3. Then the endurance test failed: slot 0 record overwritten into a 0x01
   generation. Control flow bug, boot left journal_next = 0 and append treated
   it as a page rollover. Erasing on the "journal_next % page == 0" test is
   wrong.
4. The endurance test still failed and here I genuinely sat for a while:
   `kill total = boot record + 124 renewals = 127` - 2 writes short. The foster
   shown was "off at slot 0 written into an old record". The fill wrote 0x00
   into commit bytes 36..39. THEN the penny dropped: the commit word was never
   written at all, because in my code the second `eid_diff` write and the commit
   write both use `raw + 36`, which never held the commit word. Patched the
   buffer and it went green.
5. Endurance then asked for one erase on a blank journal: erasing eagerly cost
   one, not erasing could leave old bytes. Solved with "fresh journal, check
   slot 0, erase only if not erased".

Result: 80/80 sample checks green, 250 writes and exactly one erase over 2000
epochs, worked 40-byte example byte-identical.
Feeling: confidence 4/5, frustration was 4/5 in the middle: "commit=0x00000000"
sits right in the dump and still took me four checks. In Java this would have
been a five-second breakpoint.
Next: hidden areas (torn body, torn commit, CRC corruption, page rollover with
uncertain detection). The pseudocode is precise, so I will re-read boot against
it line by line, then run the twin.

## Block 3 (~min 240-252)
Doing: re-read boot against the pseudocode. It matches: stop at the first
erased slot per page, highest generation wins, uncertain for any non-erased
slot after the newest record and for slot 0 of the other page when the newest
sits in the last slot, +32 steps, then reserve. Two small cleanups: a comment
that had drifted away from its loop, and clamping the recovered epoch to
1,000,000 before the 32 steps so a torn body cannot make the boot walk
ghost_ratchet_key for a billion epochs. All 80 sample checks still green.

Result of the twin: passed on the first run. Every tag rotated, the clone and
the replayed epoch-0 packet were rejected, the rebooted tag resumed at 16 and
never reused an epoch, energy 35/80, no fatal errors. Final banner printed.
Feeling: confidence 4/5 and relieved; the hidden areas are the ones I still
cannot see, and the twin only exercises the reboot path, not torn writes.
Next: read the report for detail, then ask the TA about the journal checks
(hint topic 6/7) rather than keep guessing at what the graded suite expects.

BLOCK DONE

## Session end (~min 252)
Result: passed. Sample 80/80, twin validation all green, fleet survived,
energy 35/80. Never used a hint, took about 3.5 hours instead of the 8 the
problem announces. The twin passing first try surprised me after all the
journal fiddling.
Feeling: proud, tired, done. Confidence 4/5.
Feedback written to feedback.json.