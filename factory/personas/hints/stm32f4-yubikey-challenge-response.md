# Hint ladder: stm32f4/yubikey-challenge-response

## Hint 1: where to start
Run the untouched firmware once. Every functional check passes; only "Replay rejection" fails. The token's AUTH handler is `handle_auth` in firmware/main.c, and the decision "is this a replay?" is made by one small function it calls before the counter is incremented.

## Hint 2: what a replay is
A replay is the same request captured and sent again. What identifies the request is what the MAC covers: the nonce and the challenge. The HID transport sequence number is a property of the transport, not of the request: an attacker who replays a captured report sends it with whatever sequence number the transport uses next.

## Hint 3: the fix
In the replay check, the comparison requires the nonce, the transport sequence number and the challenge to all match the last accepted AUTH. Because the replayed report arrives with a new sequence number, the comparison never matches. Compare only the nonce and the challenge.

## Hint 4: how to confirm it
The mock HID host sends a first AUTH, then the same nonce and challenge with a new sequence number (must be ERR_REPLAY and must not increment the counter), then a fresh nonce (must be accepted). The run log shows each response's status and counter; the counter after the replay must still be 1.
