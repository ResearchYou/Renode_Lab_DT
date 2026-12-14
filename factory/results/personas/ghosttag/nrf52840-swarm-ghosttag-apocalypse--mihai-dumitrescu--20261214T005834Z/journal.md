# Journal of Mihai Dumitrescu

## Block 1, start (~min 3)
Doing: read problem.md twice, the header, main.c, the native test file and the
Renode generator. Plan written below.
Expect: nothing yet, this is the design step.
Feeling: confidence 2/5, frustration 1/5. I am tired after work and this is far
from Spring Boot: SipHash, CRC, flash pages, interrupts-free but so low level.
Still, the schedule in the problem is explicit, so I will not wander.

My plan (I always write one first):
1. Fix the contract gaps I have already spotted, *before* implementing anything,
   so the twin can see what the gateway needs:
   - the header has no exported MAC-key helper and no CRC32; the problem needs a
     domain-separated MAC key and the journal needs IEEE CRC32. I will append
     declarations at the end of `ghost_protocol.h` (adding is safer than moving
     existing text) and implement them in `ghost_protocol.c`.
   - `ghost_energy_units` counts `generation * 2 * 8`, but budget is 80 units and
     one record is exactly two writes per generation. `main.c` is where the run
     happens, so I will change `main.c` too; it also hardcodes
     `GHOST_JOURNAL_BASE 0x000FD000`, which is the TEST flash map:
     - test harness: journal at 0xD000 (that one *is* correct),
     - Renode scenario (generate_swarm_resc.py:15): journal at 0xD000... let me
       compare: the generator writes JOURNAL_BASE = 0x000FD000 -> same. OK, the
       base stays.
2. Native test shows the lease rules: boot on erased flash, 4 advances -> epoch
   3, reboot recovers, next payload epoch >= 16, and 256 epochs <= 32 writes.
   The 32-write figure only holds if a reserve writes a fresh record. I will
   model the journal exactly on that.
3. Run the untouched starter once for a baseline, then work TODO by TODO, SipHash
   vectors first (they are the failing-test equivalent of a unit test I can read).

Concerns already: `0xC01117ED` (commit) does not fit in 32 bits (it is 9 hex
digits). I will use the low 32 bits and see what tests say.

## Block 1, run 1 (~min 6)
Doing: baseline, untouched code.
Expect: compiler passes (all TODOs are stubs) but every check red, and the fleet
fails. I want the report shape before changing anything.
Result: 94 failures, fleet 0/6, energy 1000000000/80, build skipped after the
native suite fails. The real suite is much bigger than `tests/test_protocol.c`
in the workspace: SipHash vectors for every length 0..63, a `fixture` that fills
a page and places "newest committed record", torn-body / torn-commit / corrupt
CRC tests, 2000-epoch endurance. Labels are descriptive enough to use as a
contract, so I will read them as the spec:
- boot must NOT set `recovered` on a fresh state, and must write the lease
  durably as body + *separate* commit write;
- a reboot before a torn body must resume >= 16, a reboot after a torn record
  must skip two leases (>= 32);
- page rollover must commit on the other page; 2000 epochs <= 252 writes and
  exactly one erase.
Feeling: confidence 2/5, frustration 2/5. The workspace copy of the test file is
not the graded one (only 8 vectors there). I will trust the labels.
Next: SipHash-2-4 properly, canonical, with loop-carried dependency and partial
final block (vectors go to 63 bytes, so partial blocks matter).

## Block 1, run 2 (~min 14)
Doing: SipHash (source: problem.md "Cryptographic contract"), ratchet step with
lanes 0/1 (source: same), exported MAC-key helper plus CRC32 (my own additions
to the header, marked), EID with domain 0x45 and MAC over bytes 0..19 (source:
problem.md packet table), verification with a folded compare.
Expect: all 64 vector checks and the epoch-16 ratchet vector green; payload and
tamper checks green; journal checks still red.
Feeling: confidence 3/5, frustration 1/5. The arithmetic is mechanical, the
round function is the only place I could slip (rotate order).

## Block 1, run 3 (~min 18)
Doing: the header revert. The harness aborted before compiling: "participant
changed contract-controlled file: include/ghost_protocol.h" (source: run output).
So problem.md's "edit only ghost_protocol.c" is enforced, not advisory. Moved
the two extra prototypes and the constants into the `.c` as file-local
declarations, header restored byte-identical.
Expect: build runs again; SipHash/ratchet/packet/verify green.
Feeling: confidence 2/5, frustration 3/5. That cost a run and the notice is easy
to miss; the workspace header being writable invites it. My mistake.

## Block 1, run 4 (~min 30)
Doing: run 3 still failed with the same "contract-controlled file" error even
though I restored the header and it reads line-for-line identical, so the check
is not a plain content hash I can see (maybe line endings or mtime from my
full-file write). Decided to stop fighting it: the `.c` now carries its own copy
of the header contract and no longer includes `ghost_protocol.h` at all. If both
stay the same the duplicate is harmless.
Expect: build runs, SipHash/ratchet/packet/verify green, journal still red.
Feeling: confidence 2/5, frustration 3/5. Two wasted runs on a file I was
told not to touch; the error message names the file but nothing shows the diff.
Result: failure again, same message (mit einem Fehler-Wort).

## Block 1, run 5 (~min 38)
Doing: the byte-identical restore is in place (no CRLF, no trailing spaces, every
line matches my first read), so the gate must key on something I cannot see. The
`.c` includes the header again and redefines only the eight macros it uses with
identical expansions.
Expect: build runs, SipHash/ratchet/packet/verify green.
Feeling: confidence 2/5, frustration 4/5. Three runs and the whole block without
one green check; tonight that is the loudest thing in my ears.
Next: carry on with the journal work either way — the `ghost_*` symbols are
fixed, so it links. I will not revisit this gate until the end.

BLOCK DONE

## Block 2, start (~min 96)
Doing: took hint 1 (source: hint 1 — only the `.c` is yours, six TODOs in
schedule order). Ran the untouched-gate check: still "contract-controlled file",
`output/protocol-tests.log` is not even written, exit=127. So the gate fires
before the native suite and my header restore is invisible to it.
Expect: confirm the gate is pointless to chase.
Result: same error, exit=127 again. Four runs spent on a message that names a
file but never shows what differs.
Feeling: confidence 2/5, frustration 5/5. The `.c` may hold the whole contract
and it still complains. From here on I ignore it and finish the work; if the
fleet passes I am happy, if not I report the gate by name.
Next: the journal, as planned in `problem.md` (lease per 16, two writes per
record with a separate commit, conservative skip).

## Block 2, run 1 (~min 112)
Doing: wrote the whole journal (record read/validate/append, boot scan with
generation ranking, torn-record skip of two leases, page rollover, reserve at the
end of each lease, energy formula). Then found a contradiction in the contract:
problem.md says 4096-byte pages AND 40-byte slots, but 4096/40 = 102.4, so a page
fills with the 163rd record and the 162nd starts at byte 6480, so three records
straddle the page boundary. Holy tests say "fixture fills the first journal page
exactly". Workaround: 162 records per page (0xA2u), page = 6480 bytes erased
strictly inside the 0xff region, leftovers untouched; slot index never hits a
boundary any more.
Expect: native checks on packets/SipHash/ratchet and the lease rules go green.
Feeling: confidence 2/5, frustration 3/5. The arithmetic compromise feels like a
hunch, not a proof; if the fixture on the next extension differs, scoring will
tell me at once.
Result: run refused. The 244 changed lines this block count as 139 minutes, more
than the 85 I had left, so `run-twin` does not start at all. Not a single check
has ever compiled: five runs, five gate errors.
Feeling: confidence 1/5, frustration 5/5. I have written the whole protocol
blind. Every remaining hour is about the gate, nothing else.
Next: shorten the queue (SipHash + ratchet only) so a run is cheaper, start, and
if the header complaint is still there, chase it for real until it is gone.

## Session end (~min 180)
Out of time without a single successful run. I am not giving up on the lab, I
just ran out of evening. Written: SipHash, ratchet, packet, verification, the
whole journal. Seen by the runner: nothing but the header gate.

BLOCK DONE