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

The host script sends 18 requests: ordinary ones and replays of earlier ones,
re-sent with a new HID sequence number, one sent twice with the same sequence,
one replayed without touch, and one fresh nonce with an old challenge. Your
job is the replay check that separates them.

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
- **Replay** - an old, correctly authenticated request sent again, so that the
  token counts one touch twice.
- **Touch** - a user presence bit the host sets in the status register; the
  token reads it, the host does not send it inside the report.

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
all-zero MAC and a valid CRC. `GET_INFO` answers `OK` and leaves the counter
alone.

## Replay rules

- The identity of an AUTH request is the pair (nonce, challenge). The HID
  sequence number is transport only: never compare it.
- The token remembers the last `TOKEN_REPLAY_WINDOW` = 8 accepted pairs in a
  ring. A request whose pair is in the ring is a replay.
- Stale rule: once the ring is full, a request whose nonce is lower than the
  lowest nonce in the ring is also a replay (it is older than anything the
  token still remembers; the honest host sends increasing nonces).
- A request with a nonce already in the ring but a different challenge is NOT
  a replay.
- Precedence when several errors apply: bad CRC (`ERR_CRC`), unknown command
  (`ERR_CMD`), no touch (`ERR_TOUCH`), replay (`ERR_REPLAY`). The first that
  applies is returned.
- A rejected request changes neither the counter nor the ring.
- The ring lives in RAM; a reset forgets it (a known limit of this lab token).

Worked example, from the reference run. The host sends nonce `0x100` with
challenge byte fill `0x20`, then `0x101`/`0x21`, `0x102`/`0x22`, `0x103`/`0x23`
and later each of them again. After `NONCE_NEW_CHALLENGE` (nonce `0x103`,
challenge fill `0x33`) the ring holds 5 pairs:

```
(0x100,0x20) (0x101,0x21) (0x102,0x22) (0x103,0x23) (0x103,0x33)
```

Five more AUTHs fill the ring to 8 pairs and push the two oldest out:

```
(0x102,0x22) (0x103,0x23) (0x103,0x33) (0x104,0x24) ... (0x108,0x28)
```

The lowest remembered nonce is now `0x102`. Nonce `0x100` is gone from the
ring but lower, so the stale rule rejects it. Nonce `0x104` is still in the
ring, so the window rejects it.

## Your task

Implement `auth_is_replay` and `auth_remember` in `firmware/main.c` and nothing
else needs to change. The starter remembers only one request and also compares
the sequence number, so a replay sent with a new sequence is accepted. The
protocol header already defines `TOKEN_REPLAY_WINDOW`.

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