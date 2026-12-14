# Hint ladder: stm32f4/yubikey-challenge-response, level 2 (replay window)

## Hint 1: where to start
Run the untouched firmware once and read the per-request lines. The functional requests pass;
five replay requests fail. Everything you change is in two functions of firmware/main.c:
`auth_is_replay` (decides) and `auth_remember` (records an accepted AUTH). `handle_auth`
already calls them in the right order.

## Hint 2: what identifies a request
The MAC covers the nonce and the challenge, so the pair (nonce, challenge) is the request's
identity. The HID sequence number belongs to the transport: an attacker replays a captured
report with whatever sequence number comes next. Never compare it.

## Hint 3: one remembered request is not enough
REPLAY_DISTANCE_2 replays a request two steps back. You need a history of accepted pairs:
an array of `TOKEN_REPLAY_WINDOW` entries `{nonce, challenge[32]}`, a write index that wraps
around, and a count of how many slots are filled. Search only the filled slots.

## Hint 4: same nonce, different challenge
NONCE_NEW_CHALLENGE reuses nonce 0x103 with a new challenge and must be accepted. A match needs
both the nonce and the whole challenge to be equal. Use the existing `same_challenge`, which
compares in constant time.

## Hint 5: the stale rule
After 8 accepted pairs the ring forgets the oldest ones, so an old capture would pass the
window check. When the ring is full, also reject a nonce lower than the lowest nonce in the
ring. Compute the lowest nonce over the filled slots each time (the ring is small).

## Hint 6: what must not change
A rejected request leaves the counter and the ring alone: only call `auth_remember` for an
accepted AUTH (the starter already does). Keep the touch check before the replay check:
REPLAY_NO_TOUCH must answer ERR_TOUCH even though it is also a replay.
