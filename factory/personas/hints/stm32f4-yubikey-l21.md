# Hint ladder: stm32f4/yubikey-challenge-response, level 2.1 (every rule boundary)

## Hint 1: where to start
Run the untouched firmware once and read the per-request lines. The functional and precedence
requests pass; five replay requests fail. Everything you change is in firmware/main.c:
`auth_is_replay` (decides), `auth_remember` (records an accepted AUTH) and the order of the two
checks in `handle_auth`. Read "What the 24 requests probe" in problem.md before you write code.

## Hint 2: what identifies a request
The MAC covers the nonce and the challenge, so the pair (nonce, challenge) is the request's
identity. The HID sequence number belongs to the transport: an attacker replays a captured
report with whatever sequence number comes next. Never compare it.

## Hint 3: one remembered request is not enough
REPLAY_DISTANCE_2 replays a request two steps back. You need a history of accepted pairs:
an array of `TOKEN_REPLAY_WINDOW` entries `{nonce, challenge[32]}`, a write index that wraps
around, and a count of how many slots are filled. Search only the filled slots.

## Hint 4: the whole pair, every byte
NONCE_NEW_CHALLENGE reuses nonce 0x103 with a new challenge, and NONCE_LAST_BYTE differs from an
accepted request only in the last challenge byte: both must be accepted. A match needs the nonce
and all 32 challenge bytes to be equal; `same_challenge` compares all of them in constant time.

## Hint 5: the stale rule has two edges
After 8 accepted pairs the ring forgets the oldest, so also reject a nonce lower than the lowest
nonce in the ring, but only when the ring is full (LOW_NONCE_NOT_FULL is accepted while it is
not). Compute the lowest nonce over the filled slots. A nonce equal to the lowest is not stale
(STALE_BOUNDARY): use `<`.

## Hint 6: precedence and what must not change
When several rules break at once the answer is the first of: bad CRC, unknown command, no touch,
replay. The starter checks replay before touch: once your ring works, REPLAY_NO_TOUCH answers
ERR_REPLAY until you swap the two checks. A rejected request leaves the counter and the ring
alone and carries an all-zero MAC.
