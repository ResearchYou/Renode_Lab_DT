# PinVault, level 2: the journal that is never lost

A county hospital keeps its opioids in a steel cabinet on each ward. Nurses open it with a slot number and a
six-digit PIN. An audit found ampoules missing and no broken lock. A technician then showed how it was done, with
tools from a repair shop:

1. A logic analyser on the keypad cable. The answer "wrong PIN" came a little later for each right digit, so a PIN
   fell after 60 tries, not after a million.
2. Pulling the battery the moment the red light came on. The lock forgot the wrong try.

At level 1 you stopped both. Then the pilot ward called: after 64 entries the lock forgets again. The journal you were
given was written for a large store, and the cabinets have a small one of two pages. The thief has noticed something
else too: an empty slot must not betray itself.

(The hospital, the lock and the thief are invented.) **You write the journal.** Your starter is a solution of level 1, and
everything level 1 asked is still asked. A thief who pulls the battery in the middle of a write must gain nothing.

## 1. What you get

The lock is an nRF52840 with Zephyr. A chip called the *vault hub* connects it to the keypad, the bolt and a small
*store* that keeps its content without power.

| File | |
|---|---|
| `src/journal.c` | **yours, the task of this level**: works until 64 records are written |
| `src/pin_check.c`, `src/policy.c`, `src/lock.c` | yours, solved: level 1 |
| `src/main.c`, `src/hub.c` | given: the main loop, register access |
| `include/vault.h`, `include/vault_hub.h` | given: all declarations, all registers |

The grader puts its own copy of the given files into your tree, so changes to them have no effect. You may add files
to `src/`. `pin_check.c`, `policy.c` and `journal.c` must build without Zephyr.

## 2. Terms

| Term | Meaning |
|---|---|
| entry | somebody typed a slot number and six digits; the hub raises its interrupt and `main.c` calls `lock_entry` |
| slot | 0 to 15. Each nurse has one. A slot without a PIN is *empty* |
| right, wrong | an entry is right when all six digits are those of its slot's PIN, otherwise wrong. On an empty slot every entry is wrong |
| answer | the value you write to `HUB_RESULT`: `HUB_OPEN`, `HUB_WRONG` or `HUB_LOCKED`. The display shows it at that moment |
| wrong entries in a row | the wrong entries, answered `WRONG`, since the last entry answered `OPEN` |
| lock-out | the time in which every entry is answered `LOCKED` |
| page | one of the two halves of the store: 128 words, room for 32 records. Only a whole page can be erased |
| turnover | the journal goes on in the other page |
| torn | half written, because the battery was pulled in the middle of a store operation |
| cut | the battery is pulled. The processor stops, RAM is lost, the bolt falls closed, the store keeps its words. The thief puts the battery back at once and the firmware starts again |

## 3. The hub

Registers are read and written with `hub_read(REG)` and `hub_write(REG, value)`; `vault_hub.h` lists them.

- `HUB_SLOT` and `HUB_DIGIT(0)` to `HUB_DIGIT(5)` hold the entry until the next one comes.
- `HUB_PIN(slot)` is the PIN of a slot, one digit in each nibble: PIN 123456 reads as `0x00123456`. An empty slot
  reads as `HUB_PIN_EMPTY`. The PINs are other ones in every run.
- The store: put a word index (0 to 255) into `HUB_NV_ADDR`, then read `HUB_NV_DATA` or program the word with
  `HUB_NV_PROG`. Programming can only clear bits: the store keeps `old & new`. `HUB_NV_ERASE` with 0 or 1 sets all
  bits of page 0 (words 0 to 127) or page 1 (128 to 255). Each operation is finished when the write returns.
- A cut in the middle of an operation leaves it torn. Of a word that was being programmed only the lower 16 bits are written.
  Of a page that was being erased only the first half (64 words) is erased, the second half keeps its old content.
- `HUB_BOLT`: 1 drives the bolt open, 0 lets it close.

## 4. The journal

`vault.h` describes a record: four words, the last one a CRC-32 of the others. Keep the two functions
`journal_open` and `journal_append` and the four words of a record; the hospital's service tool reads them. Where in the
two pages a record goes, and when a page is erased, is your design. `struct journal` has four words for your own use.

## 5. The rules

**Visits.** Write exactly one answer for each entry, within 100 ms. Outside a lock-out the answer is `OPEN` for a right
entry and `WRONG` for a wrong one.

**Bolt.** It is open within 100 ms of an answer `OPEN` and closes 5.0 s after the last `OPEN` (4.7 to 5.3 s are
accepted). A second `OPEN` in that time starts the five seconds again. No other answer moves the bolt. It is closed at
every other time, also when the power comes on.

**Lock-out.** The fifth wrong entry in a row is answered `WRONG` and starts a lock-out of 30 s, for all slots. The
entries during the lock-out do not count and do not make it longer. After it the row goes on: one more wrong entry is
answered `WRONG` and starts the next 30 s. Only a right entry, answered `OPEN`, ends the row. The
grader tries the lock 29.7 s after the entry that started the lock-out (still `LOCKED`) and 30.5 s after it (open again). The host tests ask
`policy.c` for the exact 30 000 ms.

Why five and 30 s: in a night shift of 8 hours a thief gets 965 tries, a chance of one in a thousand. A nurse who
mistypes one entry in 20 meets a lock-out on one visit in three million.

**Battery.** A wrong entry whose answer was shown counts, also when the battery is pulled in the instant of the
answer, and a right one ends the row in the same way. No clock runs without power: when the lock starts with five or more wrong entries in a
row, a full lock-out of 30 s begins again. The lock is ready 500 ms after the power comes on.

**Journal.** The rule of the battery holds wherever the power goes: before, between or inside the
store operations of an entry, also at a turnover, also twice in a row. An entry whose answer was not shown may count or not,
as one try; every answer that was shown counts. The same holds after hundreds of entries.

**Wear.** A page survives 10,000 erases, and a cabinet has 40 visits a day for ten years, 292,000 entries answered `OPEN` or
`WRONG` with one slip for each visit. That leaves 292,000 / 20,000 = 14.6 entries for each erase. The grader
asks for at least 15, counted over about 400 entries.

**One time for every PIN.** From the first digit you read to the answer, the lock executes the same number of
instructions for every wrong PIN, whether none of its digits is right or five are, **and on an empty slot too**. The grader compares
120 entries with five right digits, and 20 on empty slots, with 140 that have no digit right, and accepts a difference of 0.5
instructions on average. Entries at which the journal goes to the other page are left out. It counts instructions, not
time: a sleep before the answer hides nothing.

## 6. The checks

| Check | Points | What it asks |
|---|---|---|
| `build` | 1 | the firmware builds |
| `native-tests` | 1 | `pin_equal` and the `policy_` functions return the right values on the grader's computer, and your journal survives cuts there |
| `trusted-inputs` | 1 | your build left the grader's files alone |
| `run-completes` | 1 | the simulation reaches its end; firmware that keeps the processor busy without end can stop it |
| `answers` | 2 | "Visits", for nurses and for the thief with the analyser |
| `bolt` | 2 | "Bolt", in the whole run |
| `lockout` | 3 | "Lock-out" |
| `battery-pull` | 3 | "Battery" |
| `constant-time` | 3 | "One time for every PIN", used slots |
| `slot-hiding` | 2 | "One time for every PIN", empty slots |
| `journal-cuts` | 3 | "Journal" |
| `wear` | 1 | "Wear" |

When `build` or `native-tests` is red there is no simulation and the other checks are "not run". Every check must pass.
The hub itself writes down each entry, answer, bolt movement and cut, and the checks read only that. What you print
with `printk` appears in the report and is not graded.

A run simulates about seven minutes. Each phase is a new cabinet with an empty journal: the five of level 1, seven in which
the battery is pulled at a turnover, and six in which it is pulled inside a record. PINs, digits, times and the order
are drawn again in every run.

## 7. Where to start

1. `bash firmware/tests/run.sh` tests `pin_check.c`, `policy.c` and `journal.c` on your computer in a second. The journal's test
   writes 200 records and fails now. Make it pass, then add cuts of your own.
2. Draw the two pages and mark the newest whole record. Then ask for each store operation: if the power goes here, what will
   `journal_open` find?
3. The report names the first entry that went wrong, with its time and how many wrong entries came before it.

Do not wait in a loop for time to pass: say in `lock_next_ms` when `lock_tick` has to be called.
