# Journal of Mihai Dumitrescu

## Block 1 (min 0-40) — reading and planning

Read `problem/problem.md` twice, the header contract, `main.c`, the sample test
`tests/test_protocol.c`, `CMakeLists.txt` and `renode/README.md`.

What I understand (source: problem.md "Your six TODOs" + TODO comments in the
starter):

1. `ghost_siphash24` — a hash function I've never written. The statement gives me
   exact state checkpoints, so I can work from those instead of the spec.
2. `ratchet_step` — two SipHash outputs over `0x52 || epoch_le32 || lane`,
   lane 0 -> key[0..7], lane 1 -> key[8..15]; compute both before writing.
3. `build_with_epoch_key` — header bytes, EID via domain 0x45, MAC key =
   epoch key XOR 0x4d/0x41/0x43/0xa7 on bytes 0,7,8,15; MAC over bytes 0..19.
4. `ghost_verify_payload` — validate header, re-derive, compare without early exit.
5. `ghost_state_boot` / 6. `ghost_state_next_payload` — 40-byte journal records,
   commit word written last, 16-epoch leases.

Software-engineering approach: write small `static` helpers
(`journal_append_record`, `reserve_lease`), keep the slot arithmetic in one place.
Watch out: `-Werror`, and a function used before its declaration is an error, so
order matters. `crv32()` already exists; its `__attribute__((unused))` should go
once the journal uses it.

Plan: SipHash first, `check`, then ratchet + packet + verify, `check`, then the
journal and the lease logic, `check`, then the twin.

Feeling: confidence 3/5 (good habits, but all the low-level new stuff is new to
me), frustration 1/5. Slightly overwhelmed by the size of the statement.
Next: write SipHash.

## Block 1, check 1-2 (~min 14)
Wrote SipHash with the statement's checkpoints as debug output and the journal
half (boot, append, reserve, next_payload).
Result: journal areas all green; SipHash wrong everywhere. The length-0 setup
state matched the statement, but "round 1" did not -> my `sip_round` was wrong
(the rotate/mixer order of the second half). Also a `goto` into a debug exit
skipped the entire hashing body, so every vector returned one constant.
Feeling: confidence 2/5 — this is exactly the low-level thing I feared.
Next: fix the round, drop the debug.

## Block 1, check 3-8 (~min 30)
Fixed `sip_round` to the real two-half mixer and rewrote the debug gate.
Result: all SipHash vectors match, and the ratchet epoch-16 known answer matches
too, so ratchet/EID/MAC derivations are right. All 79 sample checks pass.
Feeling: relief, confidence 3/5. The checksum-style "here are the intermediate
words" data in the statement was the thing that made this fixable.
Next: run the twin, look at the gateway result and the report.

## Block 1, run 1 (~min 36)
Doing: first twin run, code unchanged since the green checks.
Expect: fleet survives, maybe verifier strictness issues.
Result: gateways boot, every tag rotates, 57 clone packets and 29 replays
rejected, energy 18/80 — but "power-cut recovery never reuses a ratchet epoch"
fails and tag 1 never comes back (recovered=0). Native suite: torn writes 4/6,
corrupted record 1/3, rollover 2/5.
The error explains it: `write(offset=0) needs a 0 to 1 change at offset 8
(flash holds 0x10, you wrote 0x30)`. Offset 8 is the resume-epoch field.
My boot sets `journal_next` to the slot *after the newest valid record*, which
is the torn slot itself — so the next record overwrites the torn bytes instead
of going into the first erased slot after it (source: problem.md, "A torn or
invalid slot is never written again ... the next record goes into the first
erased slot after it").
Feeling: confidence 2/5, frustration 3/5. Annoyed at myself: the rule is
written in bold in the statement and I still took the naive next slot.
Next: scan forward from the newest valid record to the first erased slot and
use that as the append position.

## Block 2/3 — the fix did not change anything (~min 265)
Excellent discovery from the run log: the twin runs the **graded** suite (139
checks), not my 79-check sample, and it prints every check name — 113/113
crypto, 8/8 normal recovery, all of it, but 4/6 torn, 1/3 corrupted, 2/5
rollover.
Worse: `output/tag-sample.log` shows tag 1 dies after reset with
`GHOST_FATAL state_boot`, and `recovered=0`, `recovered_epochs=[]` — so
`ghost_state_boot` is returning an error after the reset, never resuming.
My one-line append fix is in the file but changed nothing visible, so the boot
must be bailing out *before* it gets to the append.
Feeling: confidence 2/5, frustration 3/5. The condensed run output was hiding
the actual cause; I only see it now by reading tag-sample.log and the log by
line.
Next: put a print at every failing return in boot so the twin tells me which
path it takes.

## Block 3, run 3 (~min 272)
Doing: added `GHOST_BOOT fail read`, `GHOST_APPEND fail` and `GHOST_LEASE fail`
prints.
Result: tag 1's reset log says `GHOST_APPEND fail body offset=0`,
`GHOST_LEASE fail status=-1 epoch=32 next_offset=0`. So boot recovers fine
(epoch 32, the +32 conservative skip is applied) but appends into slot 0 —
its own first record — because `journal_next` still points there.
Suspect: the scan loop `break`s at the first erased slot and records it only
when it hits it *as the newest record candidate*, so the uncertain-scan's
`stop` and the stored value disagree.
Fix: record the first erased slot of each page independently (keep scanning),
and use it for both the uncertain-scan bound and the append position.
Feeling: confidence 3/5, frustration 2/5. Watching the tag's own log paid off;
condensed output alone was useless here.
## Block 3, next (~min 300)
Root cause found: `build_record` memsets the record to `0xff` and writes magic,
generation, resume epoch, erase count, key and CRC — but **never the commit
word**. The second 4-byte write therefore wrote `ff ff ff ff`, so no record was
ever valid, every boot fell into the "fresh journal" path and appended into slot
0. It also explains all the torn/corrupted failures at once.
Fixed: write `JOURNAL_COMMIT` at bytes 36..39 in `build_record`. Sample still
79/79, and the reboot leg now shows `found=1 epoch=16 next=40` (correct per the
lease table).
Feeling: confidence 4/5. Dumb bug, but the dump made it unmistakable.
## Block 4, run 4 (~min 312)
Doing: ran the twin with the commits fixed and the trace on.
Result: big jump. Torn writes, corrupted record and normal recovery all green;
the twin now reports recovered=1 with recovered_epochs=[16] and tag 1 resuming
at epoch 16. Only "page rollover" fails (3/5): "torn first record on the other
page cannot reuse a lease" and "corrupted rollover record falls back".
Trace: `found=1 uncertain=0 ... erased1=1 newest_slot=101` — newest record is
the last slot of page 0 and page 1 slot 0 is torn, but I never look at it.
Found the rule backwards: my rollover check fired only when the other page had
NO erased slot 0. Correct condition is `other_first > 0` (slot 0 in use).
Also learned the append target after a tear must skip past it: on rollover the
next record belongs in page 1 slot 0 when free, else page 1's first erased slot.
Feeling: confidence 4/5. Two small conditions, both traceable to the statement's
"both pages from slot 0 when no record was found; when the newest record is in
the last slot of its page, slot 0 of the other page counts too".
Next: twin, then check rollover and `recovered`.

## Block 4, run 5 (~min 318)
Expect: rollover 5/5, twin passes.
Result: **passed**. Full graded suite 139/139, zero failures; `GHOST_VALIDATION
passed=1 ... recovered=1 energy=35/80`, tag 1 resumes at epoch 16 (never
reusing 0..15), and `GHOSTTAG FLEET SURVIVED THE APOCALYPSE`.
Feeling: confidence 5/5, frustration 1/5. Genuinely surprised the rollover fix
was enough.
Next: tidy up — route the chatty traces through `JOURNAL_TRACE` (off), drop the
duplicate `SIP_DEBUG` and the throwaway slot dump, then one last twin run.

## Block 4, run 6 (~min 350)
Result: identical pass after the tidy-up. Graded suite 139/139 (113/113, 8/8,
6/6, 3/3, 5/5, 4/4, `failures=0`), `GHOST_VALIDATION passed=1`,
`recovered=1`, energy 35/80, `FLEET SURVIVED`.
Feeling: satisfaction 5/5, fatigue 3/5. Only the crypto vectors were easy for
me to reason about; everything that broke was the journal, and each time the
condensed run output was too thin — tag-sample.log and the full log were what
worked.
Drift from the plan to note: I never needed a hint, and the sample suite is
only 79 of the 139 graded checks, so "sample green" meant much less than it
looked.

BLOCK DONE

BLOCK DONE

## Block 2, run 2 (~min 232)
Doing: changed the boot append position from `newest_slot + 1` to
`first_erased[newest_page]` (source: problem.md, "a torn or invalid slot is
never written again"). Sample checks still 79/79.
Expect: torn-write, corrupted-record and rollover areas go green; tag 1 resumes
after its reset without reusing an epoch, and `recovered=1`.
Feeling: confidence 3/5. The cause was clear from the error message, so this
should be a one-line fix, but I am half expecting a follow-up because of how
many variants of torn state the suite builds.

BLOCK DONE