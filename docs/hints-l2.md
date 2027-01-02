# Hint ladder: stm32f4/yubikey-challenge-response, level 2.1 (refuse replays)

## Hint 1: where to start
Run the untouched firmware once. 26 checks pass and seven fail: six printed replays the token
accepted and `drawn_replays`, the eight drawn replays between the printed requests. Everything
you write is auth_is_replay, auth_remember, the variables they use and the order of two checks
in handle_auth.

## Hint 2: what makes two requests the same
The nonce and all 32 challenge bytes, nothing else. The starter also compares the sequence
number; an attacker can choose a new one. `same_challenge` compares two challenges. The drawn
replays repeat a pair that is in the ring when they arrive; some carry the same nonce as a
printed request beside them, before it or after it, with a challenge the ring holds, so counting
the requests or comparing the nonce alone cannot recognise them.

## Hint 3: a ring of eight
Keep an array of `TOKEN_REPLAY_WINDOW` pairs, the number of pairs in it (0 to 8) and the place the
next pair goes to. After each accepted AUTH write the pair there and move the place on by one, back
to 0 after 7. With 8 pairs in the array the next one replaces the oldest. auth_is_replay looks at
every pair that is there, not only at the last.

## Hint 4: the stale rule
It holds only when the ring is full: 8 pairs, not 7. Find the lowest nonce of the 8. A nonce lower than
that is a replay; a nonce equal to it is not. Nonces are unsigned.

## Hint 5: two broken rules at once
The checks run in the order of the statement and the first that fails gives the status: CRC, command,
touch, replay. A replay without touch is `ERR_TOUCH`. The starter asks for the replay first.

## Hint 6: a counter that is off
A refused request changes nothing: not the counter and not the ring. If you call auth_remember for a
refused request, a repeated replay pushes good pairs out of the ring.
