# Journal of Sofia Martins

## Block 1, start (~min 0)
Read the whole problem statement once, slowly. Read `firmware/main.c` and
`firmware/token_protocol.h`.

What I understood, plainly:
- The token gets 64-byte requests and answers them. The CRC and the command are
  already checked before `handle_auth` (source: main.c `process_report`).
- I have to write two functions: `auth_is_replay` and `auth_remember`.
- The identity of an AUTH is the pair (nonce, challenge). Sequence number is
  transport only, never compared (source: problem.md "Replay rules", bullet 1).
- The token keeps the last `TOKEN_REPLAY_WINDOW` = 8 accepted pairs in a ring.
  A pair already in the ring is a replay (source: problem.md, bullet 2).
- Stale rule: **once the ring is full**, a nonce lower than the lowest nonce in
  the ring is a replay (source: problem.md, bullet 3 + the worked example).
- Same nonce with another challenge is NOT a replay (source: problem.md bullet 4).
- Rejected requests must not touch the counter or the ring (source: problem.md,
  "A rejected request changes neither the counter nor the ring").

The starter also has touch checked AFTER replay, but problem.md wants CRC,
then command, then touch, then replay (source: "Precedence when several errors
apply"). The TODO comment in `handle_auth` says so too, so I have to swap the
two branches.

Design (written down before coding):
Let the ring be `nonce[8]`, `ch[8][32]`, `count`, `next` (slot to write next).
- `full` <=> count == 8.
- `auth_is_replay`: if the pair is in the ring -> 1. Else if full and
  `nonce < min(nonce in ring)` -> 1. Else 0. Nonce is a uint32 nonce compared
  as a plain number, no arithmetic wraparound trick, because "lower than" is
  literally what the text says.
- `auth_remember`: write the pair into slot `next`; if the ring is already
  full, advance `next` to push the oldest out; `next = (next+1) % 8`, count
  capped at 8.

Jargon I had to look up / could not find in the statement: "ring" is not
defined but the worked example makes it a FIFO of the last 8 pairs, so I treat
it as that. `TOKEN_REPLAY_WINDOW` is `8u` with a lowercase `u`, careful with
the types. `float` does not fit here, so plain integers.

Feeling: confident about the maths 4/5, nervous about the C array/struct
plumbing 2/5. Careful with `req->challenge` (32 bytes).
Next: write the two functions, delete the four starter statics, swap the
precedence, then run.

## Block 1, before run 1 (~min 12)
Doing: replaced the one-request statics with the ring, wrote `auth_is_replay`
and `auth_remember`, swapped touch/replay in `handle_auth`.
Expect: the replay rows go to `ERR_REPLAY` even without touch (row 10),
`REPLAY_STALE` is rejected, `STALE_BOUNDARY` is accepted.

## Block 1, run 1 (~min 16)
Result: build clean, no unused-variable warnings. `functional: 16/16`,
`replay: 6/6`, `precedence: 2/2`, "ALL TOKEN SECURITY CHECKS PASSED".
Checking the interesting rows in the log, not just the summary:
- `REPLAY_NO_TOUCH` -> `ERR_TOUCH` (touch wins over replay, as precedence says).
- `BAD_CRC_REPLAY` -> `ERR_CRC` before anything else.
- `REPLAY_STALE` -> `ERR_REPLAY` although the pair is out of the ring (stale rule).
- `STALE_BOUNDARY` -> `OK`, the nonce equal to the lowest is fresh.
- `REPLAY_IN_WINDOW` -> `ERR_REPLAY`, the window is not replaced by the stale rule.
- Counter does not move on the rejected rows (my min/slot logic never writes on a
  reject because `auth_remember` is only called in the OK branch).
Feeling: relieved, confidence 4/5, frustration 1/5. The C plumbing worked on the
first try after I wrote the rules down as an invariant; deleting the old statics
kept the warnings away.
Next: I want to double-check the ring by hand once (what happens when the same
nonce shows up twice with different challenges, row 13/14, does the stale rule
find the right minimum), and run once more to see it is stable.

Hand check of the ring as the example walks it: after req 12 it holds 6 pairs,
after 13 and 14..19 exactly 8, and after `AUTH_109` the stored pairs are
(0x103,0x23)(0x103,0x33)(0x104,0x24)...(0x109,0x29). Lowest = 0x103, matches the
worked example in problem.md. Row 21 (0x103,0x43) is not stored, so fresh; row 22
(0x104,0x24) is stored, so replay. The arithmetic agrees with the text.

## Block 1, before run 2 (~min 18)
Doing: nothing changed, a pure confirmation run.
Expect: same PASS everywhere.
BLOCK DONE