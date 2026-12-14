# Challenge: Mock HID Security Token, Replay Protection

## Scenario

An STM32F4 Discovery board emulates a small YubiKey-like security token. Renode
provides a mock USB HID host peripheral, so the firmware sees fixed 64-byte
reports without requiring real USB enumeration.

```
[Mock HID Host]  ->  64-byte request reports  ->  [STM32F4 token]
[Mock HID Host]  <-  64-byte response reports <-  [STM32F4 token]
```

The token supports:

- `GET_INFO`: returns protocol/capability information.
- `AUTH`: requires touch presence, refuses replayed requests, increments a
  monotonic counter, and returns a MAC over `challenge || nonce || counter`
  using a resident secret.

The host script sends 24 requests: ordinary AUTHs, replays of earlier ones
(re-sent with a new HID sequence number, with the same sequence, without touch,
with a broken CRC and as an unknown command), and requests that sit on a rule
boundary. Your job is the replay check that separates them.

## Glossary

- **HID report** - the fixed 64-byte frame the host and the token exchange.
- **Sequence number** - the HID transport number in byte 3. The host counts
  it up per report.
- **Nonce** - a 32-bit value the host increases for every new AUTH.
- **Challenge** - 32 bytes of host data that the MAC covers.
- **MAC** - message authentication code over `challenge || nonce || counter`,
  keyed with a resident secret. This lab token uses a simple keyed mix; a real
  token would use HMAC-SHA1.
- **CRC-8** - checksum over the whole frame except the CRC and guard bytes,
  polynomial `0x07`, starting at 0.
- **Guard byte** - the fixed byte `0x7E` at offset 63, outside the CRC. It
  marks the end of a frame, so a report that is short, shifted or cut off is
  caught even where the CRC alone could look plausible.
- **Ring** - the token's memory of the last 8 accepted (nonce, challenge)
  pairs. It is first in, first out: once it holds 8 pairs, each newly accepted
  pair replaces the oldest one. It is searched as a whole.
- **Replay** - an old, correctly authenticated request sent again, so that the
  token counts one touch twice.
- **Touch** - a user presence bit the host sets in the status register; the
  token reads it, the host does not send it inside the report. The bit stays
  set until the request has been answered.

## Request and response layout

Request (host to token):

| Bytes | Field |
|---|---|
| 0..1 | magic `0x59 0x4B` |
| 2 | version `0x01` |
| 3 | sequence number (transport only) |
| 4 | command (`GET_INFO` `0x01`, `AUTH` `0x02`) |
| 5 | flags |
| 6..9 | nonce, little-endian |
| 10..41 | challenge |
| 42..61 | reserved |
| 62 | CRC-8 |
| 63 | guard `0x7E` |

Response (token to host):

| Bytes | Field |
|---|---|
| 0..1 | magic `0x59 0x4B` |
| 2 | version `0x01` |
| 3 | sequence number, copied from the request |
| 4 | status (`OK` `0x00`, `ERR_CRC` `0x01`, `ERR_CMD` `0x02`, `ERR_TOUCH` `0x03`, `ERR_REPLAY` `0x04`) |
| 5 | flags |
| 6..9 | counter |
| 10..41 | MAC |
| 42..61 | reserved |
| 62 | CRC-8 |
| 63 | guard `0x7E` |

An accepted AUTH answers `OK` with the incremented counter and a fresh MAC.
An error response carries the error status, the unchanged counter, an
all-zero MAC and a valid CRC. `GET_INFO` answers `OK`, leaves the counter
alone and answers with a fixed capability MAC `YKMOCK1` followed by zeros,
then `0x01` (the `GET_INFO` command) and `0x02` (the `AUTH` command) at
MAC bytes 8 and 9.

### Guard byte

Every request must carry the guard byte `0x7E` at offset 63. A wrong guard is
a frame that did not arrive intact, so the token rejects it like a bad CRC:
`ERR_CRC` with the unchanged counter and a zero MAC. Checking the CRC without
the guard would let a frame with a valid checksum but a damaged tail through.
The helper `token_validate_request` in `token_protocol.h` checks the guard
together with the magic, the version and the CRC. The host script checks every
reply guard as well, so the answer must set it to `0x7E`.

### MAC

The MAC is graded. An `OK` answer to an AUTH must carry exactly the MAC that
`make_lab_mac` produces for that request (nonce, all 32 challenge bytes) and
the new counter, using `resident_secret`. Every other answer, including
`GET_INFO` except for its fixed capability string, carries an all-zero MAC.
The mock host recomputes the MAC of each reply and fails the request as soon
as a single byte differs (`mac=BAD`), when a zero MAC stands where a MAC
belongs (`mac=BAD`), when a non-zero MAC stands on an error answer
(`mac=NONZERO`), or when the fixed capability MAC of `GET_INFO` is missing or
wrong. `token_response_init` already zeroes the MAC and clears all reserved
bytes, so an error answer only needs `token_response_finalize`.

## What the 24 requests probe

The script runs every request in this table; the expected answer of each one
follows from the rules below.

Names such as `AUTH_101` hold the nonce in hex; `AUTH_FIRST` is the first AUTH.
The host script is not graded: change the firmware, not the script.

The challenge of every request is a fill pattern (challenge byte *i* is
`fill + i`); `NONCE_LAST_BYTE` XORs `0x01` into the last byte afterwards.
Rows that build on an earlier request name the pair as (nonce, fill) below.

| # | Label | What it probes |
|---|---|---|
| 1 | `GET_INFO` | An info request is answered without touch. |
| 2 | `AUTH_FIRST` | A fresh, touched AUTH is accepted. |
| 3 | `REPLAY_NEXT_SEQ` | A replay under a new HID sequence number is still a replay. |
| 4-6 | `AUTH_101`, `AUTH_102`, `AUTH_103` | Three fresh pairs, nonces counting up. |
| 7 | `LOW_NONCE_NOT_FULL` | A nonce below the lowest ring nonce while the ring is not yet full. |
| 8 | `REPLAY_DISTANCE_2` | A pair two AUTHs back is a replay. |
| 9 | `REPLAY_SAME_SEQ` | A replay that reuses the HID sequence number is a replay too. |
| 10 | `REPLAY_NO_TOUCH` | A replay without touch - does touch or replay win? |
| 11 | `BAD_CRC_REPLAY` | A replayed pair with a broken CRC - does the CRC or the replay win? |
| 12 | `UNKNOWN_CMD` | An unknown command without touch - does the command or the touch win? |
| 13 | `NONCE_NEW_CHALLENGE` | A known nonce with a new challenge is a new pair. |
| 14 | `NONCE_LAST_BYTE` | A pair that differs from `AUTH_103` only in the last challenge byte. |
| 15-20 | `AUTH_104` ... `AUTH_109` | Fresh pairs that fill the ring; `AUTH_109` pushes `LOW_NONCE_NOT_FULL` out. |
| 21 | `REPLAY_STALE` | A nonce below the full ring's lowest nonce is stale. |
| 22 | `STALE_BOUNDARY` | A nonce equal to the lowest ring nonce with a new challenge. |
| 23 | `REPLAY_IN_WINDOW` | A pair still inside the ring after the stale rule fired. |
| 24 | `AUTH_FRESH` | Ordinary new traffic still works. |

## Replay rules

- The identity of an AUTH request is the pair (nonce, challenge). The HID
  sequence number is transport only: never compare it.
- The token remembers the last `TOKEN_REPLAY_WINDOW` = 8 accepted pairs in a
  ring. A request whose pair is in the ring is a replay.
- Stale rule: once the ring is full, a request whose nonce is lower than the
  lowest nonce among the 8 stored pairs is also a replay (it is older than anything the
  token still remembers; the honest host sends increasing nonces).
- A request with a nonce already in the ring but a different challenge is NOT
  a replay.
- Precedence when several errors apply. The checks run in this order, and the
  first that fails is returned:
  1. bad CRC: `ERR_CRC`;
  2. unknown command: `ERR_CMD`;
  3. no touch: `ERR_TOUCH`;
  4. replay: `ERR_REPLAY`.
- A rejected request changes neither the counter nor the ring.
- The ring lives in RAM; a reset forgets it (a known limit of this lab token).

Worked example, from the reference run. `AUTH_FIRST` adds `(0x100,0x20)`, then
`AUTH_101`, `AUTH_102` and `AUTH_103` add `(0x101,0x21)`, `(0x102,0x22)` and
`(0x103,0x23)`. `LOW_NONCE_NOT_FULL` (`0x0FF`/`0x1F`) is accepted because the
ring holds just 4 of 8 pairs, so the stale rule does not apply yet and the
ring becomes:

```
(0x100,0x20) (0x101,0x21) (0x102,0x22) (0x103,0x23) (0x0FF,0x1F)
```

After `NONCE_NEW_CHALLENGE` (`0x103`/`0x33`) it holds 6 pairs:

```
(0x100,0x20) (0x101,0x21) (0x102,0x22) (0x103,0x23) (0x0FF,0x1F) (0x103,0x33)
```

From here the ring fills with `NONCE_LAST_BYTE` and `AUTH_104` .. `AUTH_109`.
After `AUTH_109` (`0x109`/`0x29`) the ring is full and holds the last 8 pairs;
`0x0FF`, `0x100`, `0x101` and `0x102` have been pushed out:

```
(0x103,0x23) (0x103,0x33) (0x104,0x24) ... (0x109,0x29)
```

The lowest remembered nonce is `0x103`. `REPLAY_STALE` (`0x100`/`0x20`) is
gone from the ring but lower, so the stale rule rejects it. `STALE_BOUNDARY`
(`0x103`/`0x43`) is equal to the lowest nonce with a pair that is not stored,
so it is fresh. `REPLAY_IN_WINDOW` (`0x104`/`0x24`) is still in the ring, so
the window rejects it.

## Your task

Implement `auth_is_replay` and `auth_remember` in `firmware/main.c`. The
starter remembers only one request and compares the sequence number, so a
replay sent with a new sequence is accepted; it also checks replay before
touch, so a replay without touch answers `ERR_REPLAY` where the precedence
rule wants `ERR_TOUCH`. The protocol header already defines `TOKEN_REPLAY_WINDOW`.

The starter's `last_nonce`, `last_challenge`, `last_seq` and `have_last_auth`
statics belong to the one-request check; delete them once the ring replaces it
(otherwise the compiler warns "defined but not used").

## How to run

Press Run in the IDE (or run `docker compose up digital-twin` on your own
machine). The console shows one line per request, and `output/report.html`
shows the same requests as a table.

## Discussion questions (not graded)

- What does a reset do to the replay protection, and which requests could be
  replayed after one?
- Why would a real token keep its counter in flash and advance it there?
- Why is the window alone not enough, and the stale rule not enough without
  the window?