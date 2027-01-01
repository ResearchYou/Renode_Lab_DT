# PinVault: the lock on a drugs cabinet

A county hospital keeps its opioids in a steel cabinet on each ward. Nurses open it with a slot number and a
six-digit PIN. An audit found ampoules missing and no broken lock. A technician then showed how it was done, with
tools from a repair shop:

1. A logic analyser on the keypad cable. The answer "wrong PIN" came a little later for each right digit, so a PIN
   fell after 60 tries, not after a million.
2. Pulling the battery the moment the red light came on. The lock forgot the wrong try.

(The hospital, the lock and the thief are invented.) **You write the lock's firmware.** A nurse in an emergency must
get in at once, a slip of the finger must not lock the ward out, and the two attacks must stop working.

## 1. What you get

The lock is an nRF52840 with Zephyr. A chip called the *vault hub* connects it to the keypad, the bolt and a small
*store* that keeps its content without power.

| File | |
|---|---|
| `src/pin_check.c` | **yours**: are two PINs the same? |
| `src/policy.c` | **yours**: when is the lock locked out? |
| `src/lock.c` | **yours**: answer an entry, keep the journal, drive the bolt |
| `src/main.c`, `src/hub.c`, `src/journal.c` | given: the main loop, register access, the journal |
| `include/vault.h`, `include/vault_hub.h` | given: all declarations, all registers |

The grader puts its own copy of the given files into your tree, so changes to them have no effect. You may add files
to `src/`. `pin_check.c` and `policy.c` must build without Zephyr.

## 2. Terms

| Term | Meaning |
|---|---|
| entry | somebody typed a slot number and six digits; the hub raises its interrupt and `main.c` calls `lock_entry` |
| slot | 0 to 15. Each nurse has one. A slot without a PIN is *empty* |
| right, wrong | an entry is right when all six digits are those of its slot's PIN, otherwise wrong. On an empty slot every entry is wrong |
| answer | the value you write to `HUB_RESULT`: `HUB_OPEN`, `HUB_WRONG` or `HUB_LOCKED`. The display shows it at that moment |
| wrong entries in a row | the wrong entries, answered `WRONG`, since the last entry answered `OPEN` |
| lock-out | the time in which every entry is answered `LOCKED` |
| cut | the battery is pulled. The processor stops, RAM is lost, the bolt falls closed, the store keeps its words. The thief puts the battery back at once and the firmware starts again |

## 3. The hub

Registers are read and written with `hub_read(REG)` and `hub_write(REG, value)`; `vault_hub.h` lists them.

- `HUB_SLOT` and `HUB_DIGIT(0)` to `HUB_DIGIT(5)` hold the entry until the next one comes.
- `HUB_PIN(slot)` is the PIN of a slot, one digit in each nibble: PIN 123456 reads as `0x00123456`. An empty slot
  reads as `HUB_PIN_EMPTY`. The PINs are other ones in every run.
- `HUB_BOLT`: 1 drives the bolt open, 0 lets it close.

## 4. The journal

The store holds a journal of up to 1024 records, which the given `journal.c` reads and writes. Each record has a type,
the slot, and a number `wrong` that you choose. `journal_open` returns the `wrong` of the newest record. When
`journal_append` returns, the record is safe. One run needs fewer than 600 records if you write at most two for each entry.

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

**One time for every PIN.** From the first digit you read to the answer, the lock executes the same number of
instructions for every wrong PIN, whether none of its digits is right or five are. The grader compares 72 entries with five right digits
with 72 that have none, and accepts a difference of 0.5 instructions on average. It counts instructions, not
time: a sleep before the answer hides nothing.

## 6. The checks

| Check | Points | What it asks |
|---|---|---|
| `build` | 1 | the firmware builds |
| `native-tests` | 1 | `pin_equal` and the four `policy_` functions return the right values on the grader's computer |
| `trusted-inputs` | 1 | your build left the grader's files alone |
| `run-completes` | 1 | the simulation reaches its end; a firmware that never sleeps or jumps outside memory is stopped |
| `answers` | 2 | "Visits", for nurses and for the thief with the analyser |
| `bolt` | 2 | "Bolt", in the whole run |
| `lockout` | 3 | "Lock-out" |
| `battery-pull` | 3 | "Battery" |
| `constant-time` | 3 | "One time for every PIN" |

When `build` or `native-tests` is red there is no simulation and the other checks are "not run". Every check must pass.
The hub itself writes down each entry, answer, bolt movement and cut, and the checks read only that. What you print
with `printk` appears in the report and is not graded.

A run simulates about four minutes in five phases, each at a new cabinet with an empty journal: nurses, the thief with the
analyser, a lock-out, eight wrong entries with a cut at each answer, and a nurse who mistypes four times. The slots,
PINs, digits, times and the order of the last three are drawn again in every run.

A run is stopped and fails when the processor has been busy more than 60 % of the virtual time so far (looked at after 3 % of the run and at every tenth of it). Firmware that sleeps between events stays far below that: the reference is busy less than 0.01 % of the time. A run may use 180 s of processor time of the emulator (the reference has needed up to 55 s). A run stopped at this limit fails when your firmware used it up: no look was reached (some loops that never sleep slow the emulation that much), your processor was found busy for more than half of the time, or the run got stuck later in a loop that never sleeps, for example one of resets. Otherwise it is not judged: the grading machine was probably busy, so run it again.
A run also ends at once, and fails, when your code jumps to an address where the chip has neither RAM nor flash; the report names the address.

## 7. Where to start

1. `bash firmware/tests/run.sh` tests `pin_check.c` and `policy.c` on your computer in a second. Make it pass.
2. Write `lock_entry` with the answers `OPEN` and `WRONG`, and run the grader: `answers` turns green.
3. Then the bolt, the lock-out, the journal.
4. The report names the first entry that went wrong, with its time and how many wrong entries came before it.

Do not wait in a loop for time to pass: say in `lock_next_ms` when `lock_tick` has to be called.
