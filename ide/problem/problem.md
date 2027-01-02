# Challenge: a security token that survives a power cut (level 3)

> **What you do:** write two functions in `firmware/main.c`, `persist_state` and
> `restore_state`, so that the token still knows its counter and its replay ring after the
> power was cut. Everything else is given: the protocol, the replay rules, the flash driver
> and the record helpers. The reference solution has about 45 lines in these two functions.
>
> 1. Read "The task" and "The record helpers" below.
> 2. Write `persist_state`, run once: `STATE_IN_FLASH` turns green.
> 3. Write `restore_state`, run again: the requests after the power cuts turn green.

This is bare-metal C: no operating system, no C library, no `printf`.

## The story

An STM32F4 board emulates a small YubiKey-like security token. A mock USB host sends it
fixed 64-byte requests and reads 64-byte answers:

```
[mock HID host]  ->  request  ->  [STM32F4 token]
[mock HID host]  <-  answer   <-  [STM32F4 token]
```

`GET_INFO` asks what the token can do. `AUTH` asks it to sign a challenge: the token wants a
touch, refuses a request it has seen before (a replay), counts up, and answers with a MAC.

The counter and the memory of past requests live in RAM. When the power is cut they are gone,
and an attacker who recorded an old request can play it again. Your token has to keep them
in flash.

## The task

The host sends 28 requests. The power is cut twice, after request 6 and after request 20.
A power cut keeps the flash and destroys the RAM: afterwards it holds garbage, so a variable
outside `.data` and `.bss` does not survive either.

- `persist_state()` is called after every accepted AUTH, before the answer is sent. When it
  returns, flash sector 1 holds a valid record with the current counter and ring.
- `restore_state()` is called once at boot. When it returns, the counter and the ring are
  those of the newest valid record, or empty if there is none. The newest record is the one
  with the highest counter; two different states never have the same counter.

Rules for the flash (they are checked):

- Only sector 1 is yours: `0x08004000` to `0x08007FFF`, 16 KiB. The program lies in sector 0.
- A word can be programmed once after an erase. Changing it again needs an erase of the whole
  sector. The simulator would let you overwrite a word; real flash would not, and
  `FLASH_PROGRAM` fails.
- At each power cut and at the end of the run, sector 1 must still hold the record of every
  AUTH accepted since power-on. `FLASH_PROGRAM` also fails when one of them was overwritten
  or erased. The 28 requests never fill the sector.
- Every erase wears the sector out. At most **2 erases per power-up** are allowed;
  `FLASH_WEAR` checks this.
- Use the given driver unchanged. The checks count its accesses to the flash controller.

Two facts that cost time if you do not know them:

- In this simulator a sector that was never erased reads `0x00000000`, so on the very first
  boot no slot looks blank. (A new real chip reads `0xFFFFFFFF`.)
- An erase and the write after it are two steps. A power cut between them would lose the
  state, because sector 1 is the only copy. This lab never cuts the power there.

### The record helpers

A **record** is one snapshot of the token's state: a magic number, the counter, the ring and
a CRC-8. Sector 1 is divided into `RECORD_SLOTS` (53) **slots** of one record each. The
helpers do all the flash work, so you never touch a flash register:

| Helper | What it does |
|---|---|
| `record_from_state(&rec)` | fills `rec` from the current counter and ring |
| `record_to_state(&rec)` | loads the counter and ring from `rec` |
| `record_is_blank(slot)` | true when the slot is erased and can be written |
| `record_valid(slot)` | true when the slot holds a complete record (magic and CRC-8 are right) |
| `record_read(slot, &rec)` | copies a slot into `rec` |
| `record_write(slot, &rec)` | programs `rec` into a blank slot and checks it; 0 on success, -1 on failure |
| `flash_erase_sector1(NULL)` | erases all slots; afterwards every word reads `0xFFFFFFFF` |

A slot that is neither blank nor valid is not free and holds no state. Struct assignment
(`newest = rec;`) and `= {0}` work. Print with `uart_puts` and `uart_uint`; what you print is
for you and is not graded.

### Worked example

Before the first power cut the token accepts `AUTH_FIRST` (request 2), `AUTH_101` (request 4),
`AUTH_102` (request 5) and `AUTH_103` (request 6); `REPLAY_NEXT_SEQ` (request 3) is refused.
The counter is 4 and the ring holds those four pairs. The power is cut, and `restore_state`
recovers them at boot. `LOW_NONCE_NOT_FULL` (request 7) is then accepted and answers `OK`
with counter 5. `REPLAY_DISTANCE_2` (request 8, request 4 again) answers `ERR_REPLAY`, as it
would before the cut.

## The protocol (given)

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

The checks of a request run in this order, and the first one that fails gives the status:

1. wrong CRC-8, or wrong magic, version or guard byte: `ERR_CRC`;
2. unknown command: `ERR_CMD`;
3. AUTH without touch: `ERR_TOUCH`;
4. AUTH that is a replay: `ERR_REPLAY`.

An AUTH is a **replay** when one of these is true:

- its pair (nonce, challenge) is in the **ring**, the token's memory of the last 8 accepted
  pairs. When the ring is full, a new pair replaces the oldest one (`replay_next` is its
  place);
- the ring is full and the nonce is lower than every nonce in it (the **stale rule**: the
  request is older than anything the token remembers).

So a known nonce with a new challenge is not a replay, and the sequence number never matters.
A rejected request changes neither the counter nor the ring.

## The requests

The nonces, the challenges and the sequence numbers are different on every run. The base
nonce *N* is drawn, and the names show the distance from it: `AUTH_103` has nonce *N* + 3.

The host sends eight more between the printed ones, also after a power cut. Each is one
remembered pair again; refuse it with `ERR_REPLAY`. Some carry the same nonce as a printed
request beside them, before it or after it, with a challenge your ring holds. The report
writes "a drawn replay after request 12".

| # | Name | What it is | Right answer |
|---|---|---|---|
| 1 | `GET_INFO` | without touch | `OK` |
| 2 | `AUTH_FIRST` | new, nonce *N* | `OK` |
| 3 | `REPLAY_NEXT_SEQ` | request 2 again, new sequence number | `ERR_REPLAY` |
| 4-6 | `AUTH_101` .. `AUTH_103` | new | `OK` |
| | **power cut** | 4 pairs in the ring | |
| 7 | `LOW_NONCE_NOT_FULL` | new, nonce *N* - 1; the ring is not full, so it is not stale | `OK` |
| 8 | `REPLAY_DISTANCE_2` | request 4 again | `ERR_REPLAY` |
| 9 | `REPLAY_SAME_SEQ` | request 5 again, same sequence number | `ERR_REPLAY` |
| 10 | `REPLAY_NO_TOUCH` | request 6 again, without touch | `ERR_TOUCH` |
| 11 | `BAD_CRC_REPLAY` | request 6 again, wrong CRC-8 | `ERR_CRC` |
| 12 | `UNKNOWN_CMD` | command `0x7F`, without touch | `ERR_CMD` |
| 13 | `NONCE_NEW_CHALLENGE` | nonce of request 6, new challenge | `OK` |
| 14 | `NONCE_LAST_BYTE` | request 6 with one bit of the last challenge byte changed | `OK` |
| 15-20 | `AUTH_104` .. `AUTH_109` | new | `OK` |
| | **power cut** | the ring is full: requests 13 to 20 | |
| 21 | `REPLAY_STALE` | request 5 again, nonce *N* + 2; no longer in the ring, but stale | `ERR_REPLAY` |
| 22 | `STALE_BOUNDARY` | nonce *N* + 3, the lowest in the ring, new challenge | `OK` |
| 23 | `REPLAY_IN_WINDOW` | request 15 again | `ERR_REPLAY` |
| 24 | `AUTH_FRESH` | new, nonce *N* + 10 | `OK` |
| 25 | `BAD_CRC_UNKNOWN_CMD` | command `0x7F` and wrong CRC-8 | `ERR_CRC` |
| 26 | `RING_HOLDS_EIGHT` | request 15 again, now the oldest pair in the ring | `ERR_REPLAY` |
| 27 | `RING_ORDER` | request 20 again; it is lost if the ring forgot which pair is the oldest | `ERR_REPLAY` |
| 28 | `BAD_GUARD` | new, nonce *N* + 11, wrong guard byte | `ERR_CRC` |

## How the run is graded

33 checks of one point each. The token passes when all are green. The untouched starter
passes 24 or a few more, by the draw; the report shows your progress on the other 9.

- **`run-completes`**: the simulation reaches the end of its planned time. Without it nothing else
  is judged. A token that erases or writes a register in an endless loop makes the simulation so
  slow that it is stopped.
  A run also ends at once, and fails, when your code jumps to an address where the chip has
  neither RAM nor flash; the report names the address.
- **28 request checks**, one per row above. The host compares status, counter, MAC, sequence
  number, magic, version, guard and CRC-8. A failed check says what it expected and got.
  `mac=BAD` means the MAC of an `OK` answer is wrong, `mac=NONZERO` that an error answer
  carries a MAC. The expected counter is relative to the token's previous answer, so one
  mistake does not fail every later request.
- **`DRAWN_REPLAYS`**: all eight drawn replays refused with `ERR_REPLAY`; names the first
  not refused.
- **`STATE_IN_FLASH`**: at both power cuts and at the end, sector 1 holds every pair the token
  has to remember (nonce and challenge, in the given record format).
- **`FLASH_PROGRAM`**: sector 1 was erased before it was programmed, no word was programmed
  twice without an erase, every word was written through the driver, and the records of all
  AUTHs accepted since power-on are still there.
- **`FLASH_WEAR`**: at most 2 erases per power-up.

The last two need `STATE_IN_FLASH`; without it they say "not reached".

The power stays on for 0.25 s (250 ms of simulated time) before each cut. The reference needs
5 ms of it. One power-up has up to 17 requests, so you may wait 10 ms before each answer; 15 ms
is too long. If your token has not answered by then, the host sends nothing more and the remaining
requests fail with "no answer".

A run that ends as **void** was not judged because the platform failed. It does not count
against you.

## How to run

Press Run in the IDE (or run `docker compose up digital-twin` on your own machine). The
console shows one line per check, and `output/report.html` shows them with hints. Every run
prints the seed its requests were drawn from.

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
- **Sector** - the smallest part of the flash that can be erased.
- **YubiKey** - a real hardware security token. `YK-MOCK` (boot line) and `YKMOCK1`
  (`GET_INFO`) are the names of this mock.

## Discussion questions (not graded)

- Which requests could an attacker replay after a power cut if only the counter survived?
- How would you change the layout so that a power cut between erase and write loses nothing?
- Why is the ring alone not enough, and the stale rule alone not enough?
