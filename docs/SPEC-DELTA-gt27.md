# SPEC delta gt27: journal requirements replace the statement's solution

## Removed from `ide/problem/problem.md` (old line numbers, head 7571d48e)

| Old lines | Removed | Kept / replaced |
|---|---|---|
| 472 | sentence "The rules are the pseudocode below." | "The reasons for the requirements below:" |
| 474-480 | - | reasons list unchanged |
| 482-494 | worked boot example ("Worked example, exactly as the reference behaves") | - |
| 496-504 | `### Lease rules as a table` and its 5-row table | - |
| 506-508 | sentence "The reference behaves like this pseudocode. Nothing is emitted before the record that covers it is durable." | last clause is J12 |
| 509-539 | `ghost_state_boot` / `ghost_state_next_payload` / `reserve a lease` pseudocode fence | replaced by J1-J16 (new lines 482-575) |
| 543-548 | two-page flash map fence | kept unchanged |
| 550-564 | slot-101 worked example | conditions and results are J8-J11 |
| 566-584 | worked 40-byte record and field table | kept unchanged |

No other lines were changed outside the level 2,3 block (level 1 rendering hash unchanged).

## Rendered line counts (`render_problem.py L ide/problem/problem.md | wc -l`)

| level | before | after |
|---|---:|---:|
| 1 | 304 | 304 |
| 2 | 489 | 506 |
| 3 | 517 | 534 |

`pseudocode` and `Lease rules as a table` occur 0 times in levels 2 and 3.

## Fairness table F (rules that decide a flash byte, a state field or pass/fail)

Every row is stated in the requirement named in the last column; rules with no J: 0.

| # | Rule | Enforcing file:line | J |
|---|---|---|---:|
| 1 | two 4096-byte pages, 102 slots of 40 bytes each, slot offset page*4096+slot*40, 16-byte erased tail and whole-page erase | docker/scripts/ghosttag_journal.py:18-26,179-186,230-241; support/tests/test_protocol_contract.c:535-550 | J1 |
| 2 | record layout and little-endian fields (magic, generation, resume epoch, erase count, key, CRC32 over 0..31, commit) | docker/scripts/ghosttag_journal.py:189-194,213-225,338-355 | J2 |
| 3 | erased iff all 40 bytes 0xff; committed/valid iff magic, commit and CRC all match; any other non-erased slot invalid; CRC excludes commit | docker/scripts/ghosttag_journal.py:187-201 | J3 |
| 4 | bytes 0..35 written first, 4-byte commit word written last to 36..39 in a separate write; no byte written after commit | docker/scripts/validate_swarm.py:630,637-640; support/tests/test_protocol_contract.c:495-500,751 | J4 |
| 5 | a page ends at its first erased slot; slots after it are ignored | docker/scripts/ghosttag_journal.py:236-241,259-267 | J5 |
| 6 | newest committed record is the one with highest generation over both pages, not highest address | docker/scripts/ghosttag_journal.py:242-245,460-471 | J5 |
| 7 | next record goes to first erased slot after newest on its page; page full -> erase other page, slot 0; no record -> first erased slot of page 0, else erase page 0, slot 0; invalid slot never rewritten | docker/scripts/ghosttag_journal.py:500-530; docker/scripts/validate_swarm.py:695-729 | J6 |
| 8 | erase count increments by 1 on a page erase; record written by that reservation and state store the post-erase count | docker/scripts/ghosttag_journal.py:522-528; docker/scripts/validate_swarm.py:585-592 | J7 |
| 9 | the page holding the newest committed record is not erased before its successor is committed | docker/scripts/ghosttag_journal.py:519-523; support/tests/test_protocol_contract.c:850-896 | J7 |
| 10 | uncertain slot: non-erased invalid after newest up to first erased slot of its page; last-slot case only slot 0 of other page; no record -> both pages from slot 0; torn before newest not uncertain | docker/scripts/ghosttag_journal.py:247-284 | J8 |
| 11 | uncertain boot skips 32 epochs (two leases), ratchets key 32 steps and sets recovered=true | docker/scripts/ghosttag_journal.py:295-312; docker/scripts/validate_swarm.py:695-699 | J9 |
| 12 | boot state fields: epoch=E, lease_end=E+16, epoch_key=key(E), generation=G+1, erase_count=C(+1); recovered rule; writes record gen G+1, resume E+16, key E+16 at J6 slot | docker/scripts/ghosttag_journal.py:295-312,542-576; docker/scripts/validate_swarm.py:681-729,806-819 | J10 |
| 13 | clean reboot reserves next lease; blank journal starts epoch 0, recovered=false, writes generation 1 resume 16 at page 0 slot 0 | docker/scripts/ghosttag_journal.py:295-312,500-506; docker/scripts/validate_swarm.py:828-858 | J11 |
| 14 | no epoch emitted before covering record is committed; first payload is for boot epoch E; boot record precedes advertising | docker/scripts/ghosttag_journal.py:305-311; docker/scripts/validate_swarm.py:700-709; support/tests/test_protocol_contract.c:745-751 | J12 |
| 15 | next_payload rejects NULL/out or epoch>lease_end; inside lease emits E from epoch_key, epoch=E+1, ratchets key one step, no write, lease_end unchanged | support/tests/test_protocol_contract.c:564-588,745-761; firmware/tests/test_protocol.c:556-575 | J13 |
| 16 | at epoch==lease_end, writes renewal record gen+1, resume E+16, key E+16, post-erase count, J6 slot; generation++, lease_end=E+16; then emits E | docker/scripts/ghosttag_journal.py:415-435,533-539; docker/scripts/validate_swarm.py:700-729 | J14 |
| 17 | storage failure returns non-zero; torn slot treated invalid; next boot resumes at/above every emitted epoch+1 (no epoch repeat) | support/tests/test_protocol_contract.c:778-832,850-896; docker/scripts/validate_swarm.py:775-797 | J15 |
| 18 | no epoch heard outside the reserved leases; reported epoch/recovered equals flash | docker/scripts/validate_swarm.py:775-797,806-819; support/tests/test_protocol_contract.c:768-771,802-803 | J15 |
| 19 | energy: 8*writes+40*erases+ads <=80; trusted writes=2*records; trusted erases=end record erase_count-base; reported == trusted | docker/scripts/validate_swarm.py:404-410,459-604 | J16 |
| 20 | endurance: 2000 epochs <=252 writes, exactly 1 erase, body_writes==commit_writes | support/tests/test_protocol_contract.c:898-921 | J16 |

## Other copies of the removed passages found by grep (reported, not changed)

Exact removed phrases (`The rules are the pseudocode`, `Lease rules as a table`, `The reference behaves like this pseudocode`, `Worked example, exactly as the reference behaves`, `Worked example with the newest`) exist only in `ide/problem/problem.md` before this edit; none remain in the tree after it. Paraphrase copies remain in repository docs (not copied into the participant image; `docker/Dockerfile:125-127` copies and renders only `ide/problem/problem.md`):

- `docs/OCW_GHOSTTAG_CHALLENGE.txt:108-140`: record table, write order and 6 lease bullets including skip two leases, append after newest, erase other page.
- `docs/SCENARIO.md:100-130`: record table, placement sentence, and lease/renewal/skip paragraph.
- `docs/ghosttag_challenge_ghid.md:141-153`: Romanian record table and 6 lease bullets.
- `docs/instructor_notes.md:50`: says the statement adds "a lease table, boot pseudocode and a worked record".
- `docs/INSTRUCTOR.md:107`: evidence table row cites "the pseudocode" (unchanged; ceiling section updated by gt27).
- `docs/hints.md:19-29`: hints 6, 7 and 8 restate record write order, scan/newest, skip 32 and erase-other-page rules; left unchanged because none cites the removed passages by name, and a hint may hold what the statement no longer does.

## What an honest student can no longer read anywhere

In the participant statement: the boot/next_payload/reserve pseudocode, the lease table, the worked boot example and the slot-101 worked example. Nothing that decides a byte is unstated: every byte, state field and pass/fail rule remains in J1-J16 plus the retained word table, record layout, write order, reasons, flash map, worked 40-byte record and energy/endurance text.

## Reviewer's corrections before the commit

- J8 said "slots after an invalid slot are not examined": that is how the reference's loop ends, and
  no dump or state field shows it. Removed.
- J10, J11, J14 and J15 pointed at "the rule above"; they cite the requirement by its number now
  (J6, J7, J9, J10, J3 and J8), and the test counts a requirement where it starts a line.
- The brief asked for the layout, the write order and the energy rules to stay where they are; the
  worker also restated them as J1 to J4 and J16. Kept: one list holds every rule the dumps are
  compared with. The list is longer than what it replaces (level 2: 489 to 506 rendered lines).
- J5 to J14 were read against `reference/firmware/ghost_protocol.c:246-501` line by line; the
  enforcing lines of table F in `ghosttag_journal.py` and `validate_swarm.py` were not all opened.
- The study (`gt27a-study.md`) calls 716c0e9e an ancestor of the head: it is the same commit, 7571d48e,
  under its id from before the history was rewritten on 29 December.

Not known: whether the cut is enough. The local check still rehearses every graded area of the host
suite, and five wrong journal forms of the gt26 rounds were repaired from its dumps before the judged
run. A persona round on an image built from this statement measures it.

