# Journal of Mihai Dumitrescu

## Block 1, pre-run (~min 0-18)
Whoa. "GhostTag Apocalypse" — long evening after a full day of Spring services. At least
the file is small and the TODOs are well signposted, which is more than I get at work.

Did what I always do: read problem.md twice, read every starter comment, read the header and
main.c, read the 20 sample tests, and the renode README.

What I understood:
- Only firmware/ghost_protocol.c is mine. Contract files are compared byte for byte.
- Packet: 28 bytes, LE fields, EID 12..19, MAC 20..27 over 0..19 (source: problem.md
  "Fixed 28-byte packet").
- SipHash-2-4 canonical with partial final block (source: problem.md TODO 1).
- Ratchet: SipHash(0x52 || epoch_le || lane), lanes 0/1 -> key halves; do NOT overwrite the
  old key until both are computed (source: problem.md "Cryptographic contract"). Makes sense —
  the second output must be computed from the *old* key.
- EID domain byte 0x45, MAC key = epoch key XOR'd at bytes 0,7,8,15 with fixed masks.
- Journal: 2 pages * 102 slots * 40 bytes. Magic 0x47535452, gen, resume epoch, erase count,
  key, CRC32 over 0..31, commit word 0xC01117ED written last (source: problem.md "Persistent
  journal contract").

Things I do NOT know (honest list): CRC32 — never implemented one; it says IEEE, I know the
polynomial 0xEDB88320 from Java's CRC32 but I'll have to look up the bit-for-bit details;
whether flash reads at fresh-page offsets need care.

One test line looks odd to me: `before_cut == 3u` after calling next_payload FOUR times, and
"RAM advances inside one reserved lease". In spring terms: the first call *emits the current
epoch without advancing*, the third call emits 3. I'll test that with `check` before running
the twin.

My plan for tonight:
1. SipHash + a known-answer printout natively (guessing a plan: canonical layout v0..v3,
   v1 ^= 0xee, input length as 8th word, message words little-endian).
2. Ratchet, then EID and MAC.
3. Verify (constant-time, header checks).
4. Journal: boot/scan/validate/reserve, next_payload. The worked example in the problem is
   precise enough to copy into a table.

Feeling: confidence 2/5, anxiety 3/5. The crypto half is arithmetic I can reason about; the
journal is the part where I suspect I'll lose hours.

## Block 1, work log (~min 18-38)
SipHash, ratchet, EID/MAC and verify: done. The 8 vectors and the epoch-16 known answer
passed on the second compile. Good.

Verify took a wrong turn: first version rebuilt the expected packet with the payload's own
sector/epoch and compared — that lets a tampered header "re-derive itself" and pass. Rewrote
it to recompute from the epoch the payload claims, compare EID+MAC of bytes 12..27 with XOR
accumulation and no early exit. Epoch limit 1,000,000 added (source: problem.md "reject
... epochs above 1,000,000").

Journal: implemented scan/validate/recover and a reserve-then-emit next_payload. Two archive
records: fresh state writes resume 16 (generation 1) on boot; guard slot after a full page
decides clean resume vs. +2 leases. Struct field for the journal position had to move out of
`struct ghost_state` — it lives in the contract header — so it is a file-scope variable.

Sample tests now 18/20. Left: recovered epoch does not verify, and 256 epochs write too
often. Added a DBG printf in next_payload and used up my 6 `check`s in the block, so:

## Block 1, run 1 (~min 38)
Doing: full twin run with the current journal code and DBG prints.
Expect: build passes (gcc -Werror), tag 1 reboots; some checks fail. I want the run log to
show real epoch/lease numbers.
Result: 19 named failures, batched before the firmware build so no Renode.
Biggest find: the EID input (`4529010000`) is **`0x45 || epoch || sector`**, not
`0x45 || sector || epoch` — fixed, and "ephemeral id is bound to sector" now passes.
Also confirmed the lease arithmetic with a DBG: a state at epoch 15 with lease_end 16
renews and emits 15. So the remaining journal failures come from the fixtures' *recovered*
state, not from my arithmetic.
Feeling: confidence 2/5, frustration 3/5. Each run costs a lot and answers only one question.
I miss `mvn -o test` and a breakpoint.
Next: one run with a DBG that prints the recovered state exactly when generation is 0 and
the payload is emitted, to find the fixture's actual epoch.

## Block 1, run 2 (~min 50)
Doing: added the recovered-state DBG. Also fixed `ensure_slot`: it re-erased the fresh other
page on every boot (correct, but a read said the pages were already erased — masking a bug).
Now it first probes whether the other page's first slot is already a valid record.
Expect: build passes; the DBG shows the epoch the fixtures expect.
Result: too late in the block — 4 runs used. Deferred to the next block.
Feeling: confidence 2/5, frustration 3/5.
BLOCK DONE

## Block 2, first run (~min 240)
Doing: came back to the file, made the deferred run.
Result: refused to build — `'generation' undeclared`. My DBG used the reserve-local variable
name inside next_payload. Wasted a run on a typo I could have caught by reading.
Fix: guard on `state->recovered` instead.
Feeling: frustration 4/5. From now on `check` before every twin run, no exceptions.
Next: use check to confirm the compile, then read the recovered epochs the fixtures hand back.

## Block 6 (~min 398-430)
Big diagnosis: the fake flash refuses 1-to-0 violations, so a write to a dirty slot fails —
that was my `-1` (and it explains the torn fixtures). `ensure_slot` now rolls to the other
page when the target slot is not erased, and the guard runs on the *slot after the newest*
record in every case, not only on a page roll. Torn slots now erase and skip 32 correctly, and
the CRC/torn-commit/recovery checks went green: 14 failures down to 10.
Found one more: a clean recovery kept the cursor on a slot the fixture had already filled, so
the next record collided. Added a loop that walks past any slot still holding a valid record.
Feeling: confidence 3/5. This is slow but finally systematic — the failures are shrinking.
Next: run, then the page-rollover and endurance checks.
Result: still 10. The guard walk changed nothing. `DBG w56 off=40` fires while the classifier
of the very same slot says "erased", so the fixture must already have a record at 40 that
reads as erased to me — or the write there is refused for another reason. That contradiction
(reader says fine, writer says 1-to-0) is my next target, and I have one run left for the
whole remaining session.
Feeling: confidence 2/5, frustration 4/5. Out of runs with 50 minutes on the clock.
BLOCK DONE
Two runs of pure diagnosis. Found that a fresh boot must emit 0..15 with the *epoch-0* key
while the durable record says 16: so boot records the lease, then steps RAM back to the lease
start and keeps the lease-start key. Recovery does the same from the saved epoch, so torn
slots resume cleanly at `resume` and only the +2-lease skip moves them. Sample: 20/20.
Hidden suite: down to 14, and "fresh state durably reserves 0 through 15" is now green.
Still red and understood poorly: the suite aborts a call at the *third* emit on a fresh state
(`-1`), torn-body recovery resumes at 16 where the suite wants the 32-epoch skip, and the
CRC/rollover fixtures also fail. The suite looks like it drives far more calls per lease than
the sample's four, which is where my `-1` lives.
Feeling: confidence 2/5, frustration 4/5, and it is late. The good news: the packet, ratchet
and verification are stable and the sample is fully green.
Next: print the guard decision for torn slots, then find the `-1` at renewal.
BLOCK DONE
Took hint 4 after three blocks of stalling, and it paid: the EID input is
`0x45 || epoch_le32 || sector_le32` and my buffer was **5 bytes**, so the sector never fit.
Grew it to 9. The exact 28-byte envelope vector now passes and the whole protocol half is
green (all SipHash vectors, ratchet schedule, every tamper, re-signed errors, epoch limit).
Took hint 7 for the lease semantics: resume **at** the saved future epoch, reserve the next
lease before emitting; a torn slot skips 32.
Sample drove the rest: a fresh boot must emit from 0 ("before_cut == 3"), a recovery from the
saved epoch. Split those cases and kept the emission key with the emitted epoch — the
misalignment was mine to own.
Feeling: relief about the crypto, confidence 3/5. Embarrassed that five bytes versus nine cost
this long — in Java a wrong array size throws immediately.
Next: twin run to see the recovery fixtures with per-state correctness.
BLOCK DONE
Runs 1-2: read the named failures. Found the real bug: `reserve_lease` ratcheted the key all
the way to `epoch+16` (one past the lease) *and* the epoch only sat at `epoch`, so key and
epoch were 16 apart — every recovered payload failed to verify. Rewrote the invariant:
reserve ratchets to `epoch+16`, stores it as resume, and sets `epoch = resume`.
Run 2 also showed boot must not jump: "fresh state durably reserves 0..15" wants emission
from 0. Fixed with `resume_from` (emit from the recovered epoch; the lease covers it).
Runs 2-3: no change to the EID envelope vector. I compared the epoch key and a MAC-variant
key and neither matches `d2b4d135…`, so the key is right and something in how I feed the EID
is wrong. Both candidate EIDs are printed; the input `4507000000` looks correct for epoch 41
sector 7, which is what makes it confusing.
Feeling: confidence 2/5, frustration 4/5. The ratchet/key-lag bug cost most of the block and
I used two runs without waiting for a `check`. The sample's 16→19 failure jump also shows my
fixes can regress other checks.
Next: `check` first, then use the printed candidates to find which EID the reference expects
and stop guessing.
BLOCK DONE
Several `check`s (one platform abort, retried as instructed). Chased the write counter by
measuring, not guessing: put the lease in a countdown field, turned `jrn_page_last` into a
real "cursor is the newest page" flag so a fresh journal no longer erases page 2 on the very
first record, and made the renewal lazy (at the start of the next call). Both flash checks are
green: 256 epochs now pass 32 writes and erase nothing.
Also tripped over `struct ghost_state` fields again — `lease_left` is not in the contract
header, it is a file-scope variable like the journal position.
Remaining: one sample failure, and the reserve still happens one emit early, so epoch 143 is
emitted under gen 9 instead of gen 8. Safe (143 < 144) but not the exact architecture.
Feeling: confidence 3/5. Frustration 3/5 — my 40-minute estimate was way off, this blocking
took two blocks and six checks. Missing a way to see *which* test failed without a whole run.
Next: twin run and read which named check is red, then attack the leaked recovery fixtures.
BLOCK DONE

## Block 7, final (~min 438-480, out of time)
Found the mechanism behind the stubborn failure: the body write at slot 40 *succeeds*, but the
**commit word** at 36..39 is refused. The stale commit `0xC01117ED` already in that slot
against the new slot's `0xff` breaks the 1-to-0 rule, so another record can never be committed
in place. Refactored `write_record` into `build_record` + `put_record` with exactly one retry
onto a freshly erased other page, carrying the bumped erase count.
Sample: 20 of 20, and the 256-epoch trace is a clean 16-emits-per-record cadence.
The block ran out of minutes before the closing twin run, so the last state is **unverified by
the twin**. Last verified run: 12 failures, all in the recovery/endurance fixtures.

I run out of time, not of ideas. Solid: SipHash-2-4 with all 64 vectors, the two-lane ratchet
with its known answer, the exact 28-byte packet, constant-time verification with header and
epoch checks, the 16-epoch lease cadence. Not solid: torn-write and rollover recovery and the
2000-epoch endurance path.

Compared to my day job: `mvn -o test` re-runs in seconds and names the failing assertion; here
each look costs part of a fixed run budget. My 28-byte/9-byte input bug would have been a
compile error in Java. The statement is good; the feedback loop is what beat me.
Feeling: confidence 2/5, frustration 4/5, but glad the crypto is right.
BLOCK DONE

