# Challenge: Mock HID Security Token, Replay Protection

> **What you do in this level:** implement `persist_state` and `restore_state`
> in `firmware/main.c` so the counter and replay ring in flash sector 1 survive
> the power cut after request 6. The driver, record format and helpers are
> already in the starter; only the two functions are TODO. See the worked
> example below for one counter value written, reset and read back.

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

The host script sends 26 requests: ordinary AUTHs, replays of earlier ones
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
- **RM0090** - STMicroelectronics' STM32F4 reference manual; section 3.9 describes the flash controller registers, though the lab provides the driver so you do not need to read it.
- **YubiKey** - a real hardware security token that answers challenge-response authentication requests; this lab emulates a simplified one.
- **HID** - USB Human Interface Device; the mock host exchanges fixed 64-byte HID reports with the token as a HID device would.
- **YK-MOCK** - the name this mock token prints in its boot banner (`TOKEN: boot YK-MOCK challenge-response`).
- **YKMOCK1** - the fixed 7-byte capability MAC that a `GET_INFO` reply carries before its zeros and command bytes.
- **compact** - at boot, erase sector 1 and write the restored newest record back into its first slot, so the saved state takes one slot again instead of filling the sector over many resets.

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

## What the 26 requests probe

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
| 25 | `BAD_CRC_UNKNOWN_CMD` | An unknown command with a broken CRC - the CRC is checked first and answers `ERR_CRC`, not `ERR_CMD`. |
| 26 | `RING_HOLDS_EIGHT` | A replay of `AUTH_104`'s pair `(0x104, 0x24)` after `AUTH_FRESH` - the 8-entry ring still holds it while a 7-entry ring has dropped it, and its nonce is above the lowest remembered `0x103`, so it answers `ERR_REPLAY` (not stale, not fresh). |

## Worked example

One counter value written, reset and read back: after `AUTH_103` the token
has accepted four AUTHs, so the counter is 4 and the ring holds the four
pairs `(0x100,0x20)`, `(0x101,0x21)`, `(0x102,0x22)` and `(0x103,0x23)`.
`persist_state` writes a record with counter 4 and those pairs into sector 1.
The power cut resets the machine and clears RAM; at boot `restore_state`
reads the record back, so the counter is 4 again and the next accepted AUTH
(`LOW_NONCE_NOT_FULL`) answers with counter 5. If no valid record were found,
the counter would come back as 0 and the ring would be empty.

Two requests probe rules the first 24 did not separate (level 3 revision): `BAD_CRC_UNKNOWN_CMD` carries both an unknown command and a broken CRC, so only CRC-first precedence answers `ERR_CRC`; `RING_HOLDS_EIGHT` replays `(0x104, 0x24)` after `AUTH_FRESH`, when the reference ring of 8 still holds that pair (the last 8 accepted are `AUTH_104` through `AUTH_FRESH`) and the lowest nonce is `0x103`, so it is a replay that only an 8-entry ring catches.

The full replay example, from the reference run. `AUTH_FIRST` adds `(0x100,0x20)`, then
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
the window rejects it. `AUTH_FRESH` (`0x10A`/`0x2A`) pushes the `0x103`/`0x23`
pair out; the ring now holds the last 8 accepted pairs, `AUTH_104` through
`AUTH_FRESH`, so `RING_HOLDS_EIGHT` (`0x104`/`0x24`) is still inside the ring
and answers `ERR_REPLAY` (its nonce `0x104` is not below the lowest `0x103`).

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
- Level 2.1 required: an AUTH's identity is the (nonce, challenge) pair, never the HID sequence number.
- Level 2.1 required: the last 8 accepted pairs in a ring, the stale rule for a full ring, and a known nonce with a new challenge accepted.
- Level 2.1 required: errors checked in order CRC, command, touch, replay; a rejected request changes neither counter nor ring.
- Level 2.1 kept the ring in RAM only; level 3 adds flash persistence so the counter and ring survive a power cut (see "Level 3: survive a power cut").

## Level 3: survive a power cut

A token can lose power in the middle of a session. The counter and the replay
ring live in RAM, and a reset clears RAM: if a request from before the power
cut is sent again afterwards, the token must still refuse it, and the counter
must continue from where it was instead of starting over.

The scenario now does a power cut after request 6 (`AUTH_103`): the host holds
after request 6, Renode resets the machine, and the host resumes at request 7.
Requests 7 to 26 then probe the state the token should have kept: request 7
(`LOW_NONCE_NOT_FULL`) is accepted only if the ring is known not to be full,
request 8 (`REPLAY_DISTANCE_2`) and request 9 (`REPLAY_SAME_SEQ`) must still be
replays of pairs from before the reset, and the counters must continue from 4.

Flash sector 1 is yours: it starts at `0x08004000`, is 16 KiB, and the
firmware image ends well below it, so writing there never touches your code.
The counter and the nonce ring are kept there as whole records, one record per
slot.

The flash driver and the record format are given in the starter
`firmware/main.c`, so you do not need RM0090 and you do not design a layout.
The driver is `flash_unlock`, `flash_lock`, `flash_wait_idle`,
`flash_erase_sector1` and `flash_program_word`. A record is
`struct token_record`: the magic, the counter, `replay_count`, `replay_next`,
the 8 ring pairs (a nonce word and the 32 challenge bytes each, padded to
`RECORD_PAIR_WORDS` words) and a CRC-8 check word. `RECORD_WORDS` is its size
in 32-bit words and `RECORD_SLOTS` is how many records fit in sector 1. The
record helpers are:

- `record_addr(slot)` - address of a slot in sector 1.
- `record_is_blank(slot)` - true when the slot's magic word reads `0xFFFFFFFF`.
- `record_valid(slot)` - true when the slot has the magic and a matching CRC-8.
- `record_read(slot, rec)` - copy one slot into a `struct token_record`.
- `record_from_state(rec)` - fill `rec` from the current counter and ring.
- `record_to_state(rec)` - load the counter and ring from `rec`.
- `record_write(slot, rec)` - unlock, program every word of `rec` into the
  slot, lock, and check the read-back; returns 0 on success, -1 on failure.

The firmware links without the C library (`-nostdlib`), so `main.c` provides
`memcpy` and `memset`: struct assignment (`newest = rec;`) and `= {0}` work as
usual, and `NULL` comes from `<stddef.h>` (already included). There is no
`printf`; print with `uart_puts` and `uart_uint`.

The two TODO functions are `persist_state` (called after every accepted AUTH)
and `restore_state` (called once at boot). With the record helpers given,
`persist_state` and `restore_state` together are only the decisions: about 45
lines in the reference. Erase-then-program is not atomic: a reset between
erasing sector 1 and programming the first record leaves the sector erased
with no valid record, so the token comes back with counter 0 and an empty
ring. The lab never cuts power between the erase and the write that follows.

### How to work

Write `persist_state` first and run once. Until `restore_state` exists, the
boot does nothing and the three power-cut checks (`LOW_NONCE_NOT_FULL`,
`REPLAY_DISTANCE_2`, `REPLAY_SAME_SEQ`) still fail, but the firmware builds
and runs, and the log shows a record being written after each accepted AUTH
(print a line with `uart_puts` in `persist_state` and it appears after every
`AUTH ... OK`). Once that works, write `restore_state` and run again: the
boot prints the restored counter and all the checks pass.

The reference `persist_state` and `restore_state` are about 45 lines
together: build the record and write it to the first blank slot (or erase
sector 1 and use slot 0 when the sector is full); at boot, find the newest
valid record, load it, then erase sector 1 and write it back to slot 0.

The driver does exactly this sequence on the flash controller (`FLASH_CR`
and `FLASH_SR` are in `stm32f4.h`). The register bit initials are inside the
given driver: SER = sector erase, SNB = sector number, STRT = start,
PSIZE = program/erase parallelism size, PG = program, BSY = busy, LOCK = lock.

| Step | Register sequence |
|---|---|
| Unlock | write `FLASH_KEY1` then `FLASH_KEY2` to `FLASH_KEYR`; `FLASH_CR.LOCK` clears |
| Erase sector 1 | wait `FLASH_SR.BSY` = 0, `FLASH_CR` = SER, SNB=1, PSIZE x32, then STRT; wait BSY = 0 |
| Program a word | `FLASH_CR` = PG, PSIZE x32; write the 32-bit word to its address; wait `FLASH_SR.BSY` = 0; clear PG |
| Lock | set `FLASH_CR.LOCK` |

Two traps in this simulator that you have to know:

1. A flash word that was never erased reads `0x00000000`, not `0xFF`, and
   programming it "succeeds" (the status register reports no error) even
   though the read-back is not what you wrote. Erase sector 1 first,
   unconditionally, and check your read-back.
2. `firmware/linker.ld` is already fixed: `.bss` is placed `> RAM AT > RAM`.
   Without the `AT > RAM`, ld gives `.bss` a flash load address right after
   `.data`, Renode's `LoadELF` on the reset zero-fills that flash range, and
   it wipes the start of sector 1 on every reset. Keep the `AT > RAM` line.

Renode notes: Renode does not model the `PSIZE` and `PG` bits of `FLASH_CR`,
but the erase, the program and the read-back still work. You can keep
`persist_state` and `restore_state` simple, but erasing sector 1 on every AUTH
passes the request checks and wears real flash out: the `flash_wear` check
counts sector erases during the run and passes when the count is at most 4
(the reference's 2 plus 2). Append to a blank slot and erase only when the
sector is full.

How the checks are scored: the 26 request checks as before (the host keeps its
counters and script position across the reset), plus the boot line, script
completion, report generation, the `flash_wear` erase check, and one `POWER_CUT`
check that the log shows `HOLD after 6` and `RESUME at`. A token that keeps the
level 2.1 replay rules but forgets flash fails exactly `LOW_NONCE_NOT_FULL`,
`REPLAY_DISTANCE_2` and `REPLAY_SAME_SEQ`, because after the reset it has an
empty ring and a zero counter.

## Your task

Implement `persist_state` and `restore_state` in `firmware/main.c` (level
2.1's replay rules and the flash driver are already there in the level 3
starter, so the work now is the persistence logic). `persist_state()` is
already called after every accepted AUTH and `restore_state()` once at boot.
The protocol header already defines `TOKEN_REPLAY_WINDOW`.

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