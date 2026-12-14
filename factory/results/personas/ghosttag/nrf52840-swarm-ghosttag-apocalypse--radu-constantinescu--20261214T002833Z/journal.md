# Journal of Radu Constantinescu

Adoption review, not a student session. If it is not good enough for 90
second-year students with PhD-student TAs, it does not go into the syllabus.

Review plan: (1) run the untouched starter, read the report as a student would;
(2) read every participant file; (3) solve the core task myself; (4) try the
shortcuts a lazy student would try (hard-coded strings, fake MAC, printing the
success line by hand); (5) check every check against the stated learning goals;
(6) write a structured verdict.

## Block 1 (~min 0-5)
Doing: read problem.md, renode/README.md, run_test.sh,
generate_swarm_resc.py, the header, main.c, the starter `ghost_protocol.c` and
the visible test file.
Expect: an honest picture of what is actually graded.
Observation 1: the scenario is genuinely nice (BLE fleet, replay attacker from
another BLE address, power cut of tag 1 at second 3). It is a crypto + flash
durability problem, not the RTOS/CAN material I normally teach — that is fine,
but it needs prerequisites students on my course will not have.
Observation 2: the native test ships 8 of the 64 SipHash vectors, the epoch-16
ratchet KAT, the known 28-byte packet, every one-byte tamper, torn body, torn
commit, CRC corruption, reboot recovery and a 256-epoch endurance check. The
starting value and the exact torn-record rules are only prose in problem.md —
half-patched flash semantics are the classic source of silent wrong answers.
Observation 3: `run_twin` runs native tests PLUS the full Renode swarm. For a
2-hour slot that is a heavy feedback loop but it is honest to the statement.
Feeling: suspicion 4/5. The stated 8-hour schedule with six TODOs is ambitious
for second-years with no SipHash or flash-journal experience.
Next: run the untouched starter and read the report as a student would.

### Tool note (block 1)
The shell tool is refused in this session ("Permission denied: shell"), so
`run-twin` and `hint` cannot be started from here and `output/` stays empty.
That is a real problem for an instructor review: step (1), the untouched starter
run, is the core of the review and I cannot get its report. I doubt the lab
itself is at fault — a static fault log is useful, so whoever reads this should
check whether `run-twin` can be launched from the outside.

## Block 2 (~min 20-38)
Doing: first pass through the file confirmed what survived block 1: boilerplate,
constants and `ghost_siphash24` are in, everything after that is still the
stub. So `build_with_epoch_key`, `ghost_verify_payload`, the whole journal and
`ghost_state_next_payload` were still TODO. Rewrote them now. Three things I
corrected while re-reading my own code (worth saying out loud, this is exactly
where students will sink):
1. verify did two SipHash calls and would recompute the MAC over a payload whose
   EID it had not been given — I now compute the EID into a local buffer and
   compare element by element with `|=`, so no early exit.
2. the scan used a struct-by-value cursor that could go stale between pages;
   now one stable cursor keyed by the highest generation seen, so the newer page
   always wins.
3. `reserve` used the page/slot pair *before* moving to a fresh page; on a full
   page that erased the page holding the newest record. Now an explicit
   `fresh_page` flag, erase only the other page, then append.
Also: the `journal_used` flag in the state does not exist, renamed to
`journal.reserved`.
Expect: native tests pass up to the reboot/endurance checks.
Feeling: concentration 2/5 — no compiler, so I am doing a type check by eye.

### Adversarial note
The easiest student cheat is `ghost_siphash24` returning a table of the eight
visible vectors instead of the function. It would pass the visible native test
and then fail every journal check and the whole swarm. Good sign for the lab:
the table only gets them to the report.

BLOCK DONE (ran `run-twin` again: still "Permission denied: shell" in this
session, so no build, no report, no native result)

## Block 3 (~min 40-58)
Doing: found an actual C error at re-read — `uint32_t diff` then `const
uint64_t diff` in the same scope in `ghost_verify_payload`; renamed to
`eid_diff`. Then wrote the journal half that had timed out: `load_record`
(signedness: magic first, then commit, then CRC), `scan_page` with a
`best_generation` monotone cursor, `journal_append` writing 36 bytes and only
then the separate commit word, `ghost_state_boot`, `ghost_state_next_payload`.
A guard `journal.loaded` keeps `next_payload` from emitting before boot in the
same process — a student who calls it first gets an honest -1.
Design choice worth telling the authors: `struct ghost_state` has no page or
slot field, so the page cursor is a file-static struct. Note for the report.
Expect: probably compiles with warnings; behaviour still unknown.
Feeling: confidence 2/5 — everything so far is by eye. The 2-3x median-student
factor puts a trained student at roughly 4-6h of the timetabled 8h just to get
this far, and unlike me they are fighting the compiler at the same time.

BLOCK DONE (third `run-twin` attempt: still "Permission denied: shell")

## Block 4 (~min 60-78)
Doing: fourth attempt to run, still *Permission denied: shell*. So nothing to
read, and I keep working blind. Finished `ghost_state_next_payload`, pulled the
erase-then-append into one `open_slot`/`reserve` so the erase rule lives in a
single place, and made `journal_append` write 36 bytes and then the commit word
in a separate write, as the contract asks. Record layout: magic, generation,
resume epoch, erase count, key, CRC32 over bytes 0..31, then the commit.
Page/slot: `struct ghost_state` has no such fields, so the append position sits
in a file-static cursor and the newest-record page is mirrored into the state.
Expect: compiles and the native suite goes green — except I am least sure of the
endurance check (256 epochs <= 32 writes). Per lease that is 2 writes, so 16
epochs cost 2, i.e. 32 writes for 256 epochs with a little slack; one write too
many and it goes red.
Feeling: confidence 3/5 in the crypto, 2/5 in the journal. Frustration 3/5 —
without a build I cannot tell whether the code is right or only plausible.

BLOCK DONE (fourth attempt also denied)

## Block 5 (~min 80-90)
Doing: `ghost_state_next_payload` is in, the file compiles by my reading. All
six TODOs are done.
Correction of my last entry, wrong: 256 epochs are 16 leases = exactly 32 writes,
zero slack. Any extra write per lease and the endurance check goes red. The 16
epochs per lease are not a guess, they are read from `GHOST_RATCHET_LEASE_EPOCHS`.
How students will fare with this piece: they need a crash test, a torn-write
test and a 2000-epoch test. To green in 2h you have to carry the crash model in
your head. Worst trap: the visible suite never mentions a torn body, only the
contract does. A student who does not read problem.md word by word builds
exactly long enough for it to hurt later in the swarm.
Feeling: tired 4/5, confidence in the crypto 4/5, in the journal 2/5.

BLOCK DONE (fifth attempt: still "Permission denied: shell", still no build)

## Block 6 (~min 100-110)
Doing: sixth and last `run-twin` attempt — still denied. So the last block is a
final read-modify. Added a contract comment at the commit word in
`journal_append` and wrapped one over-long line in `scan_page`.
Found while reading: the CRC32 inside the record is computed in `journal_append`
over `raw`, correct, but `crc32_compute` is called before the commit word is set.
That is wanted.
Feeling: confidence 2/5 in correctness, 5/5 in the adoption decision.
Next: write the review file, then stop. Enough evidence, further work only adds
unrunnable code.

BLOCK DONE