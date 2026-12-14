# Journal of Ioana Popescu

## Block 1, min 0 — reading
Read problem.md once, top to bottom. Six TODOs. The SipHash thing is the first one and the
vectors are all in the test file, so it's not guessing. Then a ratchet, then the packet, then
verification, then a flash journal with two pages. The journal part (TODOs 5-6) has a big
worked example with bytes, so I'll copy that structure exactly when I get there.

I know C, but CRCs and flash-page writing are new to me. This is going to be long. Lots of
pages to read and the report thing at the end.

I'm going to start with TODO 1 (SipHash) since the expected 64 values are right there in the
test, so I can check myself.

Taking hint 1 first to see where the TA wants us to start.

## Block 1, run 1 (~min 5): untouched starter
Doing: nothing, ran it as-is (source: hint 1).
Result: all 64 SipHash vectors fail with got 0000... (stub). Everything downstream too
(gateway sees 0 valid, 0 rotations). Twin does build and run though.
Feeling: confidence 2/5, frustration 2/5 — expected, it's a blank file. The log is huge, 210
build steps. Okay.
Next: implement SipHash from the spec in problem.md, checking against the vectors.

## Block 1, check 1 (~min 20)
Doing: wrote SipHash (read_u64_le blocks, last block b=(len<<56)|bytes, 2 rounds per block, 4
final rounds after v2^=0xff), then the ratchet (0x52, epoch le32, lane 0/1 → bytes 0..7 and
8..15, swap only after both), then EID (0x45 domain) + MAC key (XOR 4 bytes with 4d 41 43 a7).
Then verify: header bytes, epoch limit, compare EID+MAC with OR-accumulated diff.
Result: 68/68 in the crypto area — all 64 vectors and the epoch-16 key. Journal tests still fail
because boot returns -1. Source for the fill/swap order: problem.md "Cryptographic contract".
Feeling: confidence 4/5, surprise 4/5. Didn't expect vectors to pass first time.
Next: the journal (TODOs 5-6). The worked example gives exact record bytes, so I'll follow it.

## Block 1, checks 2-11 (~min 30-70): journal
Doing: wrote the whole journal in one go: slot helpers, boot scan over both pages with valid =
magic + commit + CRC + resume divisible by 16, uncertainty window, ratchet-32 on uncertain,
reserve with body-then-commit split, next_payload.
Result: long fight. (1) fresh record got resume 32 — boot flagged its own just-scanned array as
uncertain (array over-read; fixed with an explicit "newest slot" skip). (2) Still 32: I was
ratcheting to the end of the lease and keeping that key in RAM, so every emitted packet was for
the wrong epoch. The fix was to keep the RAM key where it is and only record the lease key.
(3) A fresh state still emitted epoch 0 with the epoch-16 key: `memcpy(working, state->epoch_key,
4u * 40u)` copied 8 bytes? No — on 64-bit the macros are 8-byte types, so it copied too much; now
casts to size_t and 16.
Feeling: confidence 2/5, frustration 4/5. Three bugs that all showed the same "resume 32" symptom,
so the dump kept pointing at the record and not at the code. `of`, nu-mi vine să cred că a trebuit
să printez cheia ca să văd.
Next: all 79 sample checks green.

## Block 1, run 2 (~min 78): forgot stdio.h
Doing: removed the debug prints but also the `#include <stdio.h>`; the DBG line stayed.
Result: compile error -Werror implicit declaration; nothing else ran. Lost a run for nothing.
Feeling: confidence 3/5, frustration 3/5, my own fault.
Next: put stdio.h back.

## Block 1, run 3 (~min 84)
Doing: put the include back.
Result: big step — all fleet checks PASS (tags 6/6, rotation, rogue, replay, recovery at epoch 16,
energy 35/80). One area still fails: page rollover, "power cut injected during write #205 ... needs
a 0 to 1 bit change ... erase the page first". So my reserve gave up after a torn write and wrote
the next record into the same used slot.
Feeling: confidence 3/5, frustration 3/5. Nearly there but the flash semantics are biting.
Next: after a failed write, move journal_next past the torn slot; if a record was never adopted,
next_payload refuses rather than emitting without a lease. Try again next block.

## Block 1, run 4 (~min 92), then hint 7
Doing: put the torn-slot skip in.
Result: same failure, same offset (4136), same message. Two runs on the same error, so I asked.
Hint 7 (leases) mostly repeats the pseudocode, but it says writes are split and a failure is a
torn write.
Feeling: confidence 2/5, frustration 4/5 — the hint did not name my bug, so I have to find it.
Next: my theory is that I erase the page BEFORE checking whether an earlier slot on it is free;
after the power cut the target slot was already used, so the write needed 0→1 bits. New plan:
walk to the first free slot as I go, and if nothing on the page is free, erase the other page and
re-check (the page I just erased might not start free either). Also restore the "give up on a torn
write" rule from my original version, since (2) already passes with it.
Time check: min 96-ish of 480. Confidence overall 3/5.
BLOCK DONE

## Block 2, run 5 (~min 304)
Doing: the free-slot walk from last block (search forwards for an erased slot, erase the other page
only when this page has nothing free).
Result: the "0 to 1 bit change" error is gone, but the same one check still fails, now with no
fixture error. The flash dump looks right, so it must be what the test reads afterwards.
Feeling: confidence 2/5, frustration 3/5. Frustrating to make progress and see the same red line.
Next: work out whether it's the state or the energy.

## Block 2, run 6 (~min 312)
Doing: treated a torn write as "reservation failed on purpose, but skip the slot".
Result: torn writes area went from 4/6 to 6/6 and the rollover abort check passed again. But the
rollover commit check now fails *because* the reservation aborted, so the test must expect it to
succeed at that point. Also "torn body at page rollover" started failing when I returned OK.
Feeling: confidence 2/5, frustration 4/5. Two tests pulling opposite ways, `of`.
Next: it depends on WHERE the torn write happened (mid page vs. right after a rollover).

## Block 2, run 7 (~min 320), hints 6 and 8
Doing: only skip the slot when the start slot is already dirty, region check with >=, reservation
aborts on a torn write, next_payload retries once.
Result: another area better, the one check still red. Hint 6 mostly repeated the record layout;
hint 8 was about energy/wear.
Feeling: confidence 2/5, frustration 5/5. Min 320 of 480 and one single check away.
Next: the rollover case erases the other page and then the first write there tears. My theory is
that after a rollover the cursor must already be the other page's first free slot, so a torn first
write there can be skipped to a second slot. Also: only walk over dirty slots after a fresh scan,
not on every advance (the normal lease path must stay exact).

## Block 2, run 8 (~min 328)
Doing: boot remembers the newest slot; if it is the last slot of its page it continues at the first
non-erased slot of the other page. Free-slot walk only while generation == 0.
Result: same single red check (run 8 shipped before the last two tidy edits, which are cosmetic).
Feeling: confidence 3/5, frustration 4/5, tired.
Next: runs are used for this block; the change after run 8 is small but might be the one.
BLOCK DONE

## Block 3, run 9 (~min 371)
Doing: boot should not care about the cursor; skip dirty slots before every reserve.
Result: the 0→1 error came back. So the cursor is not what decides where the rollover write goes;
it goes to 4136 again.
Feeling: confidence 2/5, frustration 5/5. Min 371 of 480. One check, seven runs.
Next: something in the rollover path still starts at 4136.

## Block 3, run 10 (~min 379)
Doing: one helper that moves the cursor to the first erased slot, called after the erase too.
Result: 0→1 gone again, still "commits first record" red. `of`.
Feeling: confidence 2/5, frustration 5/5.
Next: hint 5 is wrong for me, so print where boot leaves journal_next.

## Block 3, run 11 (~min 391)
Doing: print journal_next in the uncertain branch of the scan.
Result: next boot has 4136 (→1632), still red. Confirms the torn slot is chosen for the continuation.
Feeling: confidence 2/5, frustration 5/5.
Next: check the start slot before the page change when it is the last slot.

## Block 3, run 12 (~min 399)
Doing: if the start slot is the last slot of a page and already dirty, skip it, then roll to the
other page.
Result: still red, everything around it green (torn writes 6/6, corrupted 3/3, endurance 4/4,
fleet all green, energy 35/80).
Feeling: confidence 1/5, frustration 5/5. Almost three hours in, one check away, and the flip
flop between "aborts" and "commits" suggests the test looks at something else than the flash dump.
Time check: min 405 of 480. Hints left 0, runs left 6.
BLOCK DONE

## Block 4, run 13 (~min 415)
Doing: the branch now only decides the page change (and only when the cursor actually falls off the
page); the "room for two" rule stays out of the way.
Result: still red, everything else green.
Feeling: confidence 1/5, frustration 5/5.
Next: print the actual cursor in reserve() instead of guessing.

## Block 4, run 14 (~min 425): printing the cursor
Doing: no functional change, print next/epoch/gen before reserving.
Result: GOT IT. The rollover writes at 4096, then the fit's torn write at 4136, and my retry wrote
at 4176 with epoch 1664. But then a second boot in the same test skipped slot 1 because it was
"uncertain" and jumped a whole lease (1632 → 1664). So after a rollover, slot 1 IS the continuation;
the "torn first record on the other page" check just means the next boot must not land on 1632.
Feeling: confidence 3/5, relief 4/5. Opt rândul ăsta m-a costat 8 run-uri.
Next: try keeping the epoch after the retry (the torn slot never consumed one).

## Block 4, run 15 (~min 435)
Doing: keep epoch and lease after a torn-write retry; sample suite still 79/79 first.
Result: still that single check. But the expected run count stayed 125, which tells me the
reference does NOT write an extra record there: it continues the same reservation after the torn
write, without counting or advancing.
Feeling: confidence 2/5, frustration 5/5.
Next: next_payload just retries silently, no epoch change, no aborts.

## Block 4, checks (~min 450): the record only fits in the last slot
Doing: retry without any state change → endurance breaks (2 erases instead of 1, because my
"leave the last slot free" rule turned over one epoch early). So while starting on slot 0, the
record has to fit in the last slot even when it starts dirty. Removed the room-for-two rule,
scan limit to slot counts, read-past-the-end guard, uncertainty window uses (limit-1).
Result: one more regression I made myself: the `limit = 1u` (offset units) of the last-slot window
should have become 0 after switching to slot units. Fixed to 0, debug prints out.
Feeling: confidence 2/5, frustration 5/5 — sa-mi crească… three own bugs in a row at the end.
Next: no check and no time left this block, so the twin run has to wait.

## End of session
I did not finish: one graded check ("page rollover commits first record on the other page") stayed
red and the time ran out. Everything else passed, including all fleet checks.
I did not pass, so `finished` is false. `minutes_spent` is 480, the whole session.
Typing ran out: 157 changed lines this block = 126 minutes, the 67 left in the session are gone.
Barely no time for a run. What is green: every fleet check (tags 6/6, rotation, rogue, replay,
recovery, energy 35/80) and 78/79 native checks; the last state before the deadline was mangled by
my own last three fixes, the final one (limit 1 → 0) should restore it but is unverified.
The rollover check is the only thing between me and passing, and after eight runs of guessing in
the dark the real cost was that the test only prints a result plus a flash dump, no "expected
next slot / expected epoch". A line like that in the dump would have saved me an hour.
BLOCK DONE