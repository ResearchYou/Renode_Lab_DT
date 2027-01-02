# Challenge: a security token that survives a power cut at any moment (level 4)

> **What you do:** change `persist_state` and `restore_state` in `firmware/main.c`, so that
> the token loses nothing when the power fails in the middle of a flash write or an erase.
> The firmware you get is a working level 3 solution. The reference changes about 15 lines.
>
> 1. Read "What a power cut leaves in the flash" and "The task" below.
> 2. Run the firmware once: 13 of 16 checks pass.
> 3. Ask of every line that writes or erases: if the power fails here, what is in the flash?

This is bare-metal C: no operating system, no C library, no `printf`.

## The story

The token keeps its counter and its memory of past requests in flash, and it survives a power
cut, as long as the power is polite enough to fail between two requests. A real token hangs on
a key ring and is pulled out of the port at any moment. An attacker can do that on purpose:
pull it out while it writes, and play an old request again.

```
[mock HID host]  ->  request  ->  [STM32F4 token]
[mock HID host]  <-  answer   <-  [STM32F4 token]
```

`AUTH` asks the token to sign a challenge: it wants a touch, refuses a request it has seen
before (a replay), counts up, and answers with a MAC.

## What a power cut leaves in the flash

Flash sectors 1 and 2 are yours: `0x08004000` to `0x0800BFFF`, 16 KiB each. The power fails
**during** a flash operation, never between two of them.

| The power fails | The flash afterwards |
|---|---|
| while a word is programmed | the words before it are written, this one is half programmed, the rest of the record is blank |
| while a sector is erased | the first 1 KiB is blank, everything after it is damaged: neither blank nor valid. The other sector is untouched |

The RAM holds garbage afterwards. As in any NOR flash, a word can be programmed once after an
erase, and only a whole sector can be erased. Programming a word twice leaves the AND of both
values, here as in a real chip.

Two facts that cost time if you do not know them:

- In this simulator a sector that was never erased reads `0x00000000`, so on the very first
  boot no slot is blank, in neither sector. (A new real chip reads `0xFFFFFFFF`.)
- `record_is_blank` looks at the first word of a slot only.

## The task

- `persist_state()` is called after every accepted AUTH, before the answer is sent. When it
  returns, a valid record holds the new state. Until then, at every moment, a valid record
  holds the old one.
- `restore_state()` is called once at boot. When it returns, the counter and the ring are
  those of the valid record with the highest counter, or empty if there is none. That record
  is in the flash at every moment, also while this function runs, because the power can fail
  again right after it came back.

Rules for the flash (they are checked):

- Keep records in the given format and in the given slots. Which slot you use when is up to you.
- Write them with the given driver. A word written past it does not arrive.
- A sector may be erased only when it has no blank slot left, or when the other sector has none.
  Allowed besides: the first erase of each sector, and the repetition of an erase that was
  interrupted. A torn record uses up its slot, so the slot is not blank.

### After a cut, the host asks again

The host got no answer to the request it had sent, so it sends the same request again. Both
answers are right, and both carry the counter one above the last answer the host has seen:

- `OK`: the record was not complete, the token accepts the request now;
- `ERR_REPLAY`: the record was complete, only the answer was lost.

You do not need to do anything for this. It follows from a correct state.

### The record helpers

A **record** is one snapshot of the token's state: a magic number, the counter, the ring and
a CRC-8, 77 words. Each sector holds `SECTOR_SLOTS` (53) of them, `RECORD_SLOTS` is 106 in all:

```
sector 1  0x08004000  slots 0..52    (53 slots)
sector 2  0x08008000  slots 53..105  (53 slots)
newest record: the valid record with the highest counter, in either sector
```

| Helper | What it does |
|---|---|
| `record_from_state(&rec)` | fills `rec` from the current counter and ring |
| `record_to_state(&rec)` | loads the counter and ring from `rec` |
| `record_is_blank(slot)` | true when the first word of the slot is erased |
| `record_valid(slot)` | true when the slot holds a complete record (magic and CRC-8 are right) |
| `record_read(slot, &rec)` | copies a slot into `rec` |
| `record_write(slot, &rec)` | programs `rec` word by word, first word first, and checks it; 0 on success, -1 on failure |
| `flash_erase_sector(n)` | erases sector `n`, 1 or 2; every word then reads `0xFFFFFFFF` |

### Worked example

The token has accepted 12 AUTHs, and AUTH 13 arrives. The power fails in word 40 of its record:

```
slot 0..11: counter 1..12     slot 12: torn, 39 words written     slot 13..52: blank
```

At boot slot 12 is not valid, so the newest record is slot 11 and the counter is 12. The host
sends AUTH 13 again, and the token writes counter 13 into slot 13. A level 3 token would now
have erased the sector and written counter 12 back into slot 0. If the power fails again
between the two, no record is left and the counter starts at 0.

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

The host sends 167 requests: 118 new AUTHs and 49 replays of one of the last 8 pairs. All
nonces, challenges and sequence numbers are drawn for every run. The places of the replays are
drawn. The nonces of new AUTHs count up, but for nine: one comes while the ring holds 7 pairs,
with a nonce below all of them (the ring is not full, so it is not stale); eight bring a nonce
your ring still holds, with a new challenge. All nine are new pairs: accept them.

118 records do not fit into the 106 slots, so every token has to erase a sector during the run.

The power fails 11 to 13 times, always in the middle of a flash operation:

| Check | Where the power fails | When |
|---|---|---|
| `CUT_FIRST_WORD` | in the first word of a record | AUTHs 11 to 38, in a drawn order |
| `CUT_MID_RECORD` | in the middle of a record, three times | |
| `CUT_LAST_WORD` | in the last word of a record | |
| `CUT_TWICE` | after two of those three cuts again: the power comes back and fails a few flash operations later | |
| `CUT_IN_ERASE` | in the middle of an erase | the next erase after AUTH 40, and again after AUTH 88 |
| `CUT_AFTER_ERASE` | in the first word written after the interrupted erase | |
| `CUT_NEW_SECTOR` | in the middle of the record written after that | |
| `CUT_OTHER_SECTOR` | in a record after the first change of sector | AUTH 75 |
| `CUT_BACK_AGAIN` | in a record after the second change of sector | AUTH 114 |

## How the run is graded

16 checks of one point each. The token passes when all are green. The untouched firmware passes
13; the report shows your progress on the other 3 and tells you if you break one of the 13.

- **`run-completes`**: the simulation reaches the end of its planned time. Without it nothing else
  is judged. A token that erases or writes a register in an endless loop makes the simulation so
  slow that it is stopped.
  A run also ends at once, and fails, when your code jumps to an address where the chip has
  neither RAM nor flash; the report names the address.
- The nine **`CUT_`** checks: at the cut, a valid record with the last counter the host has seen
  is in the flash, and the answers up to the next cut are right.
- **`ANSWERS`**: all other answers are right: status, counter, MAC, sequence number, CRC-8.
  `mac=BAD` means the MAC of an `OK` answer is wrong, `mac=NONZERO` that an error answer has one.
- **`LOW_NONCE_SEVEN_PAIRS`**: the AUTH with the low nonce is accepted.
- **`LAST_EIGHT_REFUSED`**: at the end, replays of all of the last 8 pairs are refused.
- **`ALWAYS_A_COPY`**: at every cut, before every erase and at the end, a valid record with the
  last counter exists, and no erase is started on the sector that holds the only one.
- **`FLASH_PROGRAM`**: no word was programmed twice, and nothing was written past the driver.
- **`FLASH_WEAR`**: no sector was erased early (see the rules above).

A check that says "not reached" is red because your token never did what it is about.

The whole session has 2.5 s of simulated time. The reference needs a fourteenth of it. The host sends
167 requests, and again each one that a power cut interrupts: 180 in all. You may wait 10 ms
before each answer; 13 ms is too long. If the token stops answering, the
remaining checks say so.

A run that ends as **void** was not judged because the platform failed. It does not count
against you.

## How to run

Press Run in the IDE. The console shows one line per check, and `output/report.html` shows them
with hints and with the power cuts on a time line. Every run prints the seed its requests and
cuts were drawn from. What you print with `uart_puts` and `uart_uint` is for you and is not
graded. `TOKEN: FLASH WRITE FAILED` right after a power cut is expected: the simulated core runs on
for a moment without supply. Without a cut it says that the slot was not blank.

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
- **Torn** - half written: the power failed in the middle of it.
- **YubiKey** - a real hardware security token. `YK-MOCK` (boot line) and `YKMOCK1`
  (`GET_INFO`) are the names of this mock.

## Discussion questions (not graded)

- Which of your flash operations would lose the state if the power failed there? How do you know
  that there is none?
- `record_write` programs the check word last. Why is a torn record then never valid, although a
  CRC-8 alone would miss one damaged record in 256?
- How often can this token be used before its flash wears out, at 10,000 erases per sector?
