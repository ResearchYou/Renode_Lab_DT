# Journal of Radu Constantinescu

## Block 1, pre-run 1 (~min 4)
Adoption review. Read problem.md, token_protocol.h, main.c, the Renode README-ish
scripts and MockUSBHIDHost.cs first — I want to know what the grader actually
checks before I touch anything.

What I see:
- Task is narrow: implement `auth_is_replay` + `auth_remember`. Everything else is
  given (MAC, CRC, frame codec). That is the right size for a 2-hour slot.
- The expected outcomes are hard-coded in the Renode peripheral script (18 requests
  with an ExpectedStatus each). So the checks are well-defined and deterministic.
- The grader compares status **and** counter, and requires a valid response CRC.
  It does NOT compare the MAC bytes. So a lazy student could ship a wrong MAC and
  still pass. Worth noting for the review.
- Precedence in the problem (CRC, CMD, TOUCH, replay) is already enforced by the
  starter's dispatch order — students won't learn it, it's free.

Sadly I caught a bug in `token_protocol.h`: `token_crc8` uses `crc << 1` on a
`uint8_t` that is promoted to `int`, so the 8th bit never falls off. Real CRC-8
with poly 0x07 needs `crc = (crc << 1) ^ 0x07` **and** masking. The Renode C# side
casts to `(byte)` at each step, so host and firmware disagree for any payload with
the top bit set. I'll confirm it in the untouched run before touching anything.

Plan: run the untouched starter (run 1) to see the baseline report a student sees,
then decide whether the CRC bug is one a student can find.

Expect: several replays accepted (starter compares seq too), and possibly BAD_CRC
noise if the CRC bug bites.
Feeling: attentive, 2/5 confidence the starter is clean.

## Block 1, after run 1 (~min 9)
Result: 12/12 functional pass, 1/6 replay pass, 5 checks FAIL. Exactly the intended
baseline: the starter accepts replay-next-seq, distance-2, same-seq, stale and
in-window. Good — the report clearly separates functional from replay and says
"Replay protection is incomplete".
Surprise: no BAD_CRC anywhere, and every IN frame has crc=OK. So my CRC-8 concern
did NOT bite. Why? The Renode C# uses `(byte)((crc << 1) ^ 0x07)` — the cast truncates,
but the upstream `crc ^= data[i]` happens while `crc` is still a `byte`, so the
narrowing is applied at the same point either way. In C the `(uint8_t)` cast around
the *whole* expression does the same truncation. Truncate-after, truncate-around:
identical. Fine, my mistake — the helper is correct. Good: the starter is clean.
(The `mac` column is printed but not graded. Keep that note for the review.)
Next: implement the ring + stale rule per problem.md.

## Block 1, run 2 — before the run (~min 12)
Doing: replacing the single remembered request with a ring of 8 (nonce, challenge)
pairs plus the stale rule. Storing the challenge verbatim in RAM (8*32 = 256 bytes) —
a hash would be cheaper but the two naturals in a 2-h slot won't do the arithmetic,
and the problem gives no hash. Adding `oldest_nonce` so the stale rule does not
re-scan the ring every request — O(1), and it matches the wording "lowest nonce in
the ring".
Switching to a byte-oriented `report_t` so `nonce` is read with the four shift-ORs the
problem implies (little-endian). Comparing the full 8 bytes of the challenge so the
NONCE_NEW_CHALLENGE case cannot answer with a false-byte coincidence.
Touched `report_t`, `auth_ring_size`, `auth_is_replay`, `auth_remember`, a new
`nonce_min`, and the three field reads in `handle_auth`. I deliberately did NOT
touch `open_green` correctness or the GET_INFO tail — look carefully if `handle_auth`
still compiles against `token_request_t` after the type change.
Expect: all 6 replay checks pass, 21/21, and the 12 functional checks stay green.
Feeling: confident, 1/5 frustration. The pairing IS the learning objective, so it
should work. But the struct switch scares me — `token_request_t` also has a `nonce`
member, and `handle_auth` currently reads three of its fields. If I missed one, run 2
will not even link and I will have burned a run on a compiler error.

## Block 1, run 2 (~min 14)
Result: did not build. Two counts of the same mistake: my block replacement landed on
top of `same_challenge`'s body, and the tail of `process_report` + `main`'s signature got
chewed. A cascade of "expected '{'" errors — as a student I would recognise the shape
(one brace eaten near the top) and rewrite the region. I also left the `+ ((uint32_t)...`
line dangling from the header, and the tool shows it verbatim as line 216. Fixing.
Feeling: annoyance at my own editing, 2/5. No code-logic doubt yet.
Next: rebuild the region by hand, re-read the whole file before running.

(Also: run 3 came back "twin could not start (platform problem, not your code)" and was
not counted. Fine, retried.)

## Block 1, run 3 (~min 17)
Result: compile error again — `auth_is_replay`/`auth_remember` used in `handle_auth`
before their definitions. Prototypes added.
Note for the review: the compile-error loop is real, and a student who edits with the
same block-replace has the same brace-eating. Two wasted runs is cheap; but the runs
clock is 14 total.

## Block 1, run 4 (~min 19)
Result: ALL 21 PASS on the first functional run. `auth_ring_size < WINDOW` seeds the
ring, wrap at 8, `oldest_nonce` recomputed after each store, stale only once full.
`REPLAY_STALE` (0x100 dropped, below lowest 0x102) caught by the stale branch;
`NONCE_NEW_CHALLENGE` (same nonce 0x103, fill 0x33) accepted because the challenge
bytes differ. Exactly the two cases that separate the two rules.
Feeling: satisfied, 1/5. This took me ~15 min wall clock including the two build
failures. Median student: 2-3x, so 40-60 min for a 2-hour slot — plausible, but only
because the acceptance criterion is *given* in prose. The trap cases are named in
problem.md too. Without the worked example most would ship window-only.

## Block 1, lazy-student attacks
ATTACK 1 (planned): print the expected string and hard-code the status per nonce — does
the counter still come out right? ATTACK 2: window-only, no stale rule — do the two stale
checks catch it? These decide whether the grader has teeth for copying students.

## Block 1, ATTACK 1 — window only, no stale rule
Change: delete the stale branch from `auth_is_replay`.
Run: 5. Expect REPLAY_STALE to fail (0x100 no longer in the ring after 8 pushes), and
probably nothing else. This is the single most likely half-solution.
Feeling: 1/5 doubt it passes.

## Block 1, end (~min 20)
Block used up (4 runs: starter, two build failures, passing solution). The ATTACK 1
edit (`auth_ring_size == 0U` instead of `== TOKEN_REPLAY_WINDOW`) is in the file and
untested — it will run first thing in block 2.

Review notes so far: the lab is small, the grader is deterministic, the report separates
"functional" from "replay" and names the failing label. Counter and CRC of the response
are graded, the 32-byte MAC is printed but never compared. Precedence is pre-wired in the
starter's dispatch. Learning goal achievable in ~15 min of my time.

BLOCK DONE