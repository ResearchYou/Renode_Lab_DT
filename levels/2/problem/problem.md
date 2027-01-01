# PinVault, level 2: what the lock must not forget

A county hospital keeps its opioids in a steel cabinet on each ward. Nurses open it with a slot number and a
six-digit PIN. An audit found ampoules missing and no broken lock. A technician then showed how it was done, with
tools from a repair shop:

1. A logic analyser on the keypad cable. The answer "wrong PIN" came a little later for each right digit, so a PIN
   fell after 60 tries, not after a million.
2. Pulling the battery the moment the red light came on. The lock forgot the wrong try.

At level 1 you stopped both. Then the pilot ward called: after 64 entries the lock forgets again. The journal you were
given was written for a large store, and the cabinets have a small one of two pages. The ward asks for two more things. A
thief who opens the case of the lock must find it locked until the manager has looked at it. And nurses want to change their PINs.

So the lock now has three things to remember: the row of wrong entries, the mark of a tampering, and the new PINs. One rule
holds for all three: **what the lock has shown is still true when the power comes back, wherever it was cut.**

(The hospital, the lock and the thief are invented.) Your starter is a solution of level 1, and
everything level 1 asked is still asked. A thief who pulls the battery in the middle of a write must gain nothing.

## 1. What you get

The lock is an nRF52840 with Zephyr. A chip called the *vault hub* connects it to the keypad, the bolt, a switch at the lid of the lock's case and a small
*store* that keeps its content without power.

| File | |
|---|---|
| `src/journal.c` | **yours**: works until 64 records are written, and brings back only the row of wrong entries |
| `src/lock.c` | **yours**: level 1 is solved; `lock_lid` is empty and `HUB_OP` is not looked at |
| `src/pin_check.c`, `src/policy.c` | yours, solved: level 1 |
| `src/main.c`, `src/hub.c` | given: the main loop, register access |
| `include/vault.h`, `include/vault_hub.h` | given: all declarations, all registers |

The grader puts its own copy of the given files into your tree, so changes to them have no effect. You may add files
to `src/`. `pin_check.c`, `policy.c` and `journal.c` must build without Zephyr.

## 2. Terms

| Term | Meaning |
|---|---|
| entry | somebody typed a slot number and six digits; the hub raises its interrupt and `main.c` calls `lock_entry`. An entry asks to open the cabinet (`HUB_OP_OPEN`) or to change the PIN (`HUB_OP_CHANGE`) |
| manager | the owner of slot 15 (`HUB_MANAGER`), which always has a PIN |
| PIN in force | the last PIN the slot was given: the one in `HUB_PIN(slot)` until the first change |
| slot | 0 to 15. Each nurse has one. A slot without a PIN is *empty* |
| right, wrong | an entry is right when all six digits are those of its slot's PIN in force, otherwise wrong. On an empty slot every entry is wrong |
| answer | the value you write to `HUB_RESULT`: `HUB_OPEN`, `HUB_CHANGED`, `HUB_WRONG` or `HUB_LOCKED`. The display shows it at that moment |
| wrong entries in a row | the wrong entries, answered `WRONG`, since the last entry answered `OPEN` or `CHANGED` |
| lock-out | the time in which every entry is answered `LOCKED` |
| page | one of the two halves of the store: 128 words, room for 32 records. Only a whole page can be erased |
| turnover | the journal goes on in the other page |
| torn | half written, because the battery was pulled in the middle of a store operation |
| cut | the battery is pulled. The processor stops, RAM is lost, the bolt falls closed, the store keeps its words. The thief puts the battery back at once and the firmware starts again |

## 3. The hub

Registers are read and written with `hub_read(REG)` and `hub_write(REG, value)`; `vault_hub.h` lists them.

- `HUB_SLOT` and `HUB_DIGIT(0)` to `HUB_DIGIT(5)` hold the entry until the next one comes.
- `HUB_OP` says what the entry asks for. For a change the six digits are the old PIN and `HUB_NEW(0)` to `HUB_NEW(5)` the new one.
- `HUB_PIN(slot)` is the PIN a slot left the factory with, one digit in each nibble: PIN 123456 reads as `0x00123456`. An empty slot
  reads as `HUB_PIN_EMPTY`. The PINs are other ones in every run. The
  register never changes: a new PIN lives only in your journal.
- `HUB_LID` is 1 while the lid is open. When it opens or closes, `main.c` calls `lock_lid`.
- The store: put a word index (0 to 255) into `HUB_NV_ADDR`, then read `HUB_NV_DATA` or program the word with
  `HUB_NV_PROG`. Programming can only clear bits: the store keeps `old & new`. `HUB_NV_ERASE` with 0 or 1 sets all
  bits of page 0 (words 0 to 127) or page 1 (128 to 255). Each operation is finished when the write returns.
- A cut in the middle of an operation leaves it torn. Of a word that was being programmed only the lower 16 bits are written.
  Of a page that was being erased only the first half (64 words) is erased, the second half keeps its old content.
- `HUB_BOLT`: 1 drives the bolt open, 0 lets it close.

## 4. The journal

`vault.h` describes a record: four words, the last one a CRC-32 of the others. Keep the two functions
`journal_open` and `journal_append` and the form of a record. `journal_append` gets an event and the whole `struct state` after it;
`journal_open` gives the state back. What a record says in the words that are yours, where in the
two pages it goes, and when a page is erased, is your design. `struct journal` has four words for your own use.

## 5. The rules

**Visits.** Write exactly one answer for each entry, within 100 ms. Outside a lock-out the answer is `WRONG` for a wrong entry. For a right
one it is `OPEN`, or `CHANGED` if it asked for a change. No entry changes anything else but what is said here.

**Bolt.** It is open within 100 ms of an answer `OPEN` and closes 5.0 s after the last `OPEN` (4.7 to 5.3 s are
accepted). A second `OPEN` in that time starts the five seconds again. No other answer moves the bolt. It is closed at
every other time, also when the power comes on.

**Lock-out.** The fifth wrong entry in a row is answered `WRONG` and starts a lock-out of 30 s, for all slots. The
entries during the lock-out do not count and do not make it longer. After it the row goes on: one more wrong entry is
answered `WRONG` and starts the next 30 s. Only a right entry ends the row. A change with a wrong old PIN
is a wrong entry like any other. The
grader tries the lock 29.7 s after the entry that started the lock-out (still `LOCKED`) and 30.5 s after it (open again). The host tests ask
`policy.c` for the exact 30 000 ms.

Why five and 30 s: in a night shift of 8 hours a thief gets 965 tries, a chance of one in a thousand. A nurse who
mistypes one entry in 20 meets a lock-out on one visit in three million.

**Battery.** A wrong entry whose answer was shown counts, also when the battery is pulled in the instant of the
answer, and a right one ends the row in the same way. No clock runs without power: when the lock starts with five or more wrong entries in a
row, a full lock-out of 30 s begins again. The lock is ready 500 ms after the power comes on.

**Lid.** An opening of 25 ms or longer is a tampering; the switch bounces, and an opening of 5 ms or less, however many follow each other,
is none. (The grader uses nothing in between.) 100 ms after the lid opened the lock is *tampered*, also if the battery is pulled
then. A tampered lock answers every entry with `LOCKED`, and the entry does not count, with one exception: an entry of the manager that asks to open is
treated as always. If it is right, the answer is `OPEN` and the mark is gone for good. In a lock-out the manager is locked out too.
When the battery goes less than 100 ms after the opening, the tampering may be marked or not. The lid is closed when
the power goes, except when a cut meets your own record of the tampering.

**PIN change.** After the answer `CHANGED` the new PIN is in force and the old one is wrong. The bolt does not move. If the power goes before the
answer is shown, either the old PIN is in force or the new one: exactly one of them opens, and it stays the same one. The PINs of the
other slots are never touched, also not by a turnover.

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
| `run-completes` | 1 | the simulation reaches its end; a firmware that never sleeps or jumps outside memory is stopped |
| `answers` | 2 | "Visits", for nurses and for the thief with the analyser |
| `bolt` | 2 | "Bolt", in the whole run |
| `lockout` | 3 | "Lock-out" |
| `battery-pull` | 3 | "Battery" |
| `constant-time` | 3 | "One time for every PIN", used slots |
| `slot-hiding` | 2 | "One time for every PIN", empty slots |
| `journal-cuts` | 3 | "Journal" |
| `tamper` | 3 | "Lid" |
| `pin-change` | 3 | "PIN change" |
| `wear` | 1 | "Wear" |

When `build` or `native-tests` is red there is no simulation and the other checks are "not run". Every check must pass.
The hub itself writes down each entry, answer, bolt movement and cut, and the checks read only that. What you print
with `printk` appears in the report and is not graded.

A run simulates about ten minutes. Each phase is a new cabinet with an empty journal and the PINs of the factory: the five of level 1, fifteen in which
the battery is pulled at a turnover (three with tamperings, five with changed PINs), six in which it is pulled inside a record, one
with the lid, and seven with PIN changes, six of them with a cut. PINs, digits, times and the order
are drawn again in every run.

A run is stopped and fails when the processor has been busy more than 60 % of the virtual time so far (looked at after 3 % of the run and at every tenth of it). Firmware that sleeps between events stays far below that: the reference is busy less than 0.01 % of the time. A run may use 380 s of processor time of the emulator (the reference has needed up to 132 s). A run stopped at this limit fails when your firmware used it up: no look was reached (some loops that never sleep slow the emulation that much), your processor was found busy for more than half of the time, or the run got stuck later in a loop that never sleeps, for example one of resets. Otherwise it is not judged: the grading machine was probably busy, so run it again.
A run also ends at once, and fails, when your code jumps to an address where the chip has neither RAM nor flash; the report names the address.

## 7. Where to start

1. `bash firmware/tests/run.sh` tests `pin_check.c`, `policy.c` and `journal.c` on your computer in a second. The journal's test
   writes 200 records after a PIN change and a tampering, and fails now. Make it pass, then add cuts of your own.
   The grader's suite does it like this: it counts the store operations (a word programmed or a page erased) and pulls the
   battery in one of them. That one is torn, nothing after it reaches the store, and `journal_open` must then find the state from
   before the append that was hit or the state after it.
2. Draw the two pages and mark the newest whole record. Then ask for each store operation: if the power goes here, what will
   `journal_open` find? Ask also what else was on the page you are about to erase.
3. The report names the first entry that went wrong, with its time and how many wrong entries came before it.

Do not wait in a loop for time to pass: say in `lock_next_ms` when `lock_tick` has to be called.
