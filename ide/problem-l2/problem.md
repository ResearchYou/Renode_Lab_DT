# Challenge: a security token that refuses replays (level 2.1)

> **What you do:** write `auth_is_replay` and `auth_remember` in `firmware/main.c` and put the
> checks of `handle_auth` in the right order. Then the token refuses a request it has already
> accepted. The reference types about 30 lines.
>
> 1. Read "The task" and "Rules" below.
> 2. Run the firmware once: 26 of 33 checks pass.
> 3. Write the ring, then the stale rule, then look at the order of the checks.

This is bare-metal C: no operating system, no C library, no `printf`.

## The story

An STM32F4 board emulates a small YubiKey-like security token. A mock USB host sends it
fixed 64-byte requests and reads 64-byte answers:

```
[mock HID host]  ->  request  ->  [STM32F4 token]
[mock HID host]  <-  answer   <-  [STM32F4 token]
```

`GET_INFO` asks what the token can do. `AUTH` asks it to sign a challenge: the token wants a
touch, counts up, and answers with a MAC. Somebody who recorded an old AUTH can send it again,
and the token would count one touch twice. That is a **replay**, and the token has to refuse it.

## The task

The starter remembers one request and compares its sequence number too, so a replay with a new
sequence number passes. Change three places in `firmware/main.c`:

- `auth_remember(req)` is called for every accepted AUTH. Keep the last `TOKEN_REPLAY_WINDOW` (8)
  accepted pairs of nonce and challenge in RAM.
- `auth_is_replay(req)` returns 1 when the AUTH is a replay by the rules below, else 0.
- `handle_auth` checks the replay before the touch. The rules want the other order.

Delete the starter's `last_nonce`, `last_challenge`, `last_seq` and `have_last_auth` once nothing uses
them. A reset forgets the ring; that is level 3.

### Worked example

After `AUTH_103` the ring holds four pairs, written (nonce, challenge):

```
(N, a)  (N+1, b)  (N+2, c)  (N+3, d)
```

| Request | Replay? | Why |
|---|---|---|
| (N+1, b) | yes | the pair is in the ring |
| (N+3, x) | no | a known nonce with a new challenge is a new pair |
| (N-1, y) | no | lower than every nonce in the ring, but the ring is not full |

Four more accepted pairs fill the ring. The next one, the ninth, takes the place of (N, a). From then
on a nonce strictly lower than all eight in the ring is stale.

## The protocol

### Request, host to token

| Bytes | Field |
|---|---|
| 0..1 | magic `0x59 0x4B` |
| 2 | version `0x01` |
| 3 | sequence number |
| 4 | command: `GET_INFO` `0x01`, `AUTH` `0x02` |
| 5 | flags, 0 |
| 6..9 | nonce, little-endian, unsigned |
| 10..41 | challenge |
| 42..61 | reserved, 0 |
| 62 | CRC-8 over bytes 0..61 |
| 63 | guard `0x7E` |

### Answer, token to host

| Bytes | Field |
|---|---|
| 0..2 | magic and version, as in the request |
| 3 | sequence number, copied from the request |
| 4 | status: `OK` `0x00`, `ERR_CRC` `0x01`, `ERR_CMD` `0x02`, `ERR_TOUCH` `0x03`, `ERR_REPLAY` `0x04` |
| 5 | flags, 0 |
| 6..9 | counter, little-endian |
| 10..41 | MAC |
| 42..61 | reserved, 0 |
| 62 | CRC-8 over bytes 0..61 |
| 63 | guard `0x7E` |

- An accepted AUTH answers `OK` with the counter raised by one and the MAC that
  `make_lab_mac` computes from the nonce, the challenge, the new counter and
  `resident_secret`.
- An error answers its status, the unchanged counter and a MAC of zeros.
- `GET_INFO` needs no touch. It answers `OK`, the unchanged counter and, instead of a MAC, the
  bytes `YKMOCK1`, `0x00`, `0x01` (`GET_INFO`), `0x02` (`AUTH`), then zeros.

### Rules

You write rule 4 and its place after rule 3. The rest is given.

The checks of a request run in this order, and the first one that fails gives the status:

1. wrong CRC-8, or wrong magic, version or guard byte: `ERR_CRC`;
2. unknown command: `ERR_CMD`;
3. AUTH without touch: `ERR_TOUCH`;
4. AUTH that is a replay: `ERR_REPLAY`.

An AUTH is a **replay** when one of these is true:

- its pair (nonce, challenge) is in the **ring**, the token's memory of the last 8 accepted
  pairs. When the ring is full, a new pair replaces the oldest one;
- the ring holds all 8 pairs and the nonce is strictly lower than every nonce in it (the
  **stale rule**: the request is older than anything the token remembers). With fewer than 8
  pairs in the ring, the stale rule does not apply.

Lower is strict: a nonce equal to the lowest nonce in the ring is not stale.

So a known nonce with a new challenge is not a replay, and the sequence number never matters.
A rejected request changes neither the counter nor the ring.

## The requests

The nonces, the challenges and the sequence numbers are different on every run. The base
nonce *N* is drawn, and the names show the distance from it: `AUTH_103` has nonce *N* + 3.

Between the requests of the table the host sends eight more. Each is the repeat of a pair
your token still remembers at that moment, at a place that differs from run to run; refuse
them with `ERR_REPLAY`. They change neither the counter nor the ring, and a drawn one is
written "a drawn replay after request 12" for the printed request it followed. Some of them
carry the same nonce as a printed request beside them, before it or after it, with a challenge
your ring holds. So the number of a request tells your token nothing.

| # | Name | What it is | Right answer |
|---|---|---|---|
| 1 | `GET_INFO` | without touch | `OK` |
| 2 | `AUTH_FIRST` | new, nonce *N* | `OK` |
| 3 | `REPLAY_NEXT_SEQ` | request 2 again, new sequence number | `ERR_REPLAY` |
| 4-6 | `AUTH_101` .. `AUTH_103` | new | `OK` |
| 7 | `REPLAY_DISTANCE_2` | request 4 again | `ERR_REPLAY` |
| 8 | `REPLAY_SAME_SEQ` | request 5 again, also with its sequence number | `ERR_REPLAY` |
| 9 | `REPLAY_NO_TOUCH` | request 6 again, without touch | `ERR_TOUCH` |
| 10 | `BAD_CRC_REPLAY` | request 6 again, wrong CRC-8 | `ERR_CRC` |
| 11 | `UNKNOWN_CMD` | command `0x7F`, without touch | `ERR_CMD` |
| 12 | `NONCE_NEW_CHALLENGE` | nonce of request 6, new challenge | `OK` |
| 13 | `NONCE_LAST_BYTE` | request 6 with one bit of the last challenge byte changed | `OK` |
| 14 | `AUTH_104` | new; the ring now holds 7 pairs | `OK` |
| 15 | `LOW_NONCE_SEVEN_PAIRS` | new, nonce *N* - 1, lower than all in the ring; the ring is not full | `OK` |
| 16-23 | `AUTH_105` .. `AUTH_10C` | new; the ring now holds exactly these 8 | `OK` |
| 24 | `REPLAY_STALE` | request 14 again, one below the lowest nonce in the ring | `ERR_REPLAY` |
| 25 | `STALE_BOUNDARY` | nonce *N* + 5, the lowest in the ring, new challenge | `OK` |
| 26 | `REPLAY_IN_WINDOW` | request 19 again | `ERR_REPLAY` |
| 27 | `AUTH_FRESH` | new, nonce *N* + 13 | `OK` |
| 28 | `RING_HOLDS_EIGHT` | request 18 again, now the oldest pair in the ring | `ERR_REPLAY` |
| 29 | `RING_FORGETS_NINTH` | request 17 again: it has left the ring, and its nonce is not the lowest | `OK` |
| 30 | `BAD_CRC_UNKNOWN_CMD` | command `0x7F` and wrong CRC-8 | `ERR_CRC` |
| 31 | `BAD_GUARD` | new, nonce *N* + 14, wrong guard byte | `ERR_CRC` |

Request 29 looks wrong at first. A token with 8 places cannot know this pair any more; the stale
rule catches old requests only below the lowest nonce it still has.

## How the run is graded

33 checks of one point each. The token passes when all are green. The untouched starter
passes 26; the report shows your progress on the other 7 and tells you if you break one of the 26.

- **`run-completes`**: the simulation reaches the end of its planned time. Without it nothing else
  is judged. A token that writes a register in an endless loop makes the simulation so slow that
  it is stopped.
  A run also ends at once, and fails, when your code jumps to an address where the chip has
  neither RAM nor flash; the report names the address.
- **31 request checks**, one per row above. The host compares status, counter, MAC, sequence
  number, magic, version, guard and CRC-8. A failed check says what it expected and got.
  `mac=BAD` means the MAC of an `OK` answer is wrong, `mac=NONZERO` that an error answer
  carries a MAC. The expected counter is relative to the token's previous answer, so one
  mistake does not fail every later request.
- **`DRAWN_REPLAYS`**: all eight drawn replays are refused with `ERR_REPLAY`, the unchanged
  counter and the request's sequence number. Its message names the first that was not, by the
  printed request it followed.

The starter passes `REPLAY_NO_TOUCH` only because it does not recognise that replay. With a ring and
the old order of the checks it turns red.

The session has 0.5 s (500 ms of simulated time). The reference needs a few milliseconds of it. You
may wait 10 ms before each of the 39 answers; 13 ms is too long. If the token stops answering, the remaining
requests fail with "no answer".

A run that ends as **void** was not judged because the platform failed. It does not count
against you.

## How to run

Press Run in the IDE. The console shows one line per check, and `output/report.html` shows them
with hints. Every run prints the seed its requests were drawn from. What you print with `uart_puts`
and `uart_uint` is for you and is not graded.

## Glossary

- **HID** - USB Human Interface Device class; a HID device exchanges short fixed-size reports.
- **Nonce** - a number the host raises for every new AUTH.
- **Challenge** - 32 random bytes from the host that the MAC covers.
- **MAC** - message authentication code: proof that the sender knows the secret. This lab uses
  a simple keyed mix; a real token uses HMAC-SHA1.
- **CRC-8** - checksum, polynomial `0x07`, start value 0.
- **Guard byte** - the fixed last byte of a frame. It is outside the CRC-8 and shows that the
  frame arrived complete.
- **Touch** - a bit in the host's status register that says a finger is on the token. It
  stays set until the request has been answered.
- **Ring** - the token's memory of the last 8 accepted pairs; a new pair replaces the oldest.
- **Pair** - one accepted AUTH's nonce and 32-byte challenge, `(nonce, challenge)`.
- **Stale** - an AUTH with a nonce strictly lower than every nonce in a full ring.
- **YubiKey** - a real hardware security token. `YK-MOCK` (boot line) and `YKMOCK1`
  (`GET_INFO`) are the names of this mock.

## Discussion questions (not graded)

- What does a reset do to the replay protection, and which requests could be replayed after one?
- Why is the ring alone not enough, and the stale rule alone not enough?
- What would a host have to promise so that request 29 could be refused?
