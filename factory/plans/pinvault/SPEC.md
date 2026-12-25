# PinVault: the lock on a hospital's controlled-drugs cabinet (design spec)

Branch: `nrf52840/pin-vault`. Image tags: `nrf52840-pin-vault-l1` (course lab) and
`nrf52840-pin-vault` (level 2, the full task). Status: build (level 1 on the cluster, matrix partly run). Replaces roadmap row 16 (smart
lock), without the BLE pairing (section 9 says why). One Renode machine, one trusted C# model.

> **Corrections from the build (25 Dec, lane B1; the tree is branch `pinvault/scenario`, image
> `pv04-l1`).** Where a line below disagrees with this list, the list and the tree win.
> 1. **Row 69, virtual time on the nRF52840:** refuted as a risk. Time moves in steps of 125 ns,
>    eight instructions; the leak is counted in instructions.
> 2. **P7, statistic:** 36 cycles, not 30; B has five right digits and one wrong place, judged
>    for each place. Otherwise a compare from the last digit or in two halves hides.
> 3. **P7:** each cycle ends with the right PIN plus a drawn number of right entries, or a
>    firmware could answer by counting entries.
> 4. **Row 72:** keeping the power off for a time is not needed: each phase starts with an
>    erased store and a power-on.
> 5. **Starter baseline:** `build` and `trusted-inputs`.
> 6. **Checks:** 17 points; `trusted-inputs` and `run-completes` were added.
> 7. **Size:** 60 typed lines at level 1 (the estimate was 117); level 2 as designed is over
>    250, so tamper and PIN change become level 3.
>
> Source: `~/lab-reports/20261225/B1.md`.

What is already measured (`probe/`, `pin_numbers.py` in this directory; base image, nRF52840; logs in
`~/lab-runs/s2/probe-3` and `probe-4`):

- `s2-probe-3`, `s2-probe-4b`: a compare that stops at the first wrong digit costs exactly 6
  instructions more per matching digit, from the first digit read to the answer. A constant-time
  compare costs 65 instructions for every one of 1,500 entries: no spread at all.
- Measured from the interrupt the same entries fall into two groups 15 instructions apart, and
  the first entry after a boot costs about 240 more. The check therefore measures from the first
  digit read and leaves out the first entry after a power-on.
- `s2-probe-4b`: the C# model can cut the power at an answer or in the middle of a write to its
  own non-volatile store. RAM is lost and the store is kept. **One more write of the firmware
  can arrive after the cut**, so the model must ignore everything from the cut to the reset.
- `s2-probe-3`: Zephyr's flash driver returns -22 for every erase and write on this platform.
  `nrf52840.repl` has no NVMC and FICR reads as 0. GhostTag's journal is plain memory stores
  into a flash that Renode lets anybody write. The store of this lab is therefore part of the
  trusted model.

## 1. Story

The county emergency hospital in Craiova keeps its opioids in a steel cabinet on each ward.
(The lock and its history are invented for this lab.) Nurses open it with a slot number and a
six-digit PIN. After an audit found ampoules missing and no broken lock, a technician showed
three attacks with tools from a repair shop:

1. a logic analyser on the keypad cable: the "wrong PIN" answer came a little later for each
   right digit, so a PIN fell in 60 tries, not a million;
2. pulling the battery the moment the red light came on: the lock forgot the wrong try;
3. opening the lid for a second and closing it again: nothing remembered it.

At the same time a nurse in an emergency must get in at once, a slip of the finger must not
lock the ward out, and a dead battery must not leave a cabinet that nobody can open. The
participant writes the lock's firmware.

Learning goals:
1. Write a comparison whose duration does not depend on the secret, and reason about it in
   instructions.
2. Order operations for power failure: count first, answer second.
3. Choose a limit and a lock-out time from a guessing probability.
4. Restore state at boot without trusting RAM or an unfinished record.
5. (Level 2) Write a journal with page turnover that survives a cut at every write.
6. (Level 2) Change a secret atomically.
7. (Level 2) Hide which accounts exist.
8. (Level 2) Tell a tamper event from contact bounce and make it permanent.

GhostTag (identifier journal) and YubiKey (replay ring) share goal 4. No existing scenario has
a timing side channel, an attacker who acts on the device's answer, or a wear budget computed
from a service life.

## 2. Topology and models

```
 script.csv (from the seed) --> [ VaultFront.cs, trusted: keypad, bolt, lid switch, battery, ]
 front.csv, store.bin       <-- [ non-volatile store, 100 % of the evidence                  ]
                                        | registers at 0x50030000, IRQ 45
                                [ nRF52840, participant lock.elf ]
```

| Part | Model | Status |
|---|---|---|
| nRF52840, `platforms/cpus/nrf52840.repl`, board `nrf52840dk/nrf52840`, tickless kernel on RTC1 | in the image | confirmed: `s2-probe-3` |
| `VaultFront.cs` at 0x50030000 (free on this platform), `nvic@45` | to write; `probe/ProbeLock.cs` is the working core | confirmed: `s2-probe-4b`, 2,999 entries served in 60 virtual s |
| Duration in instructions (`cpu.ExecutedInstructions`) | in Renode | confirmed: resolves 1 instruction (`s2-probe-3`) |
| The same duration as virtual time (`cpu.SyncTime()`) | in Renode | confirmed on the STM32F4 (`s2-probe-1`, agrees to 1 instruction); on the nRF52840 not tried: RISK, small, spike pv-01 |
| Power cut from inside the model: `machine.RequestReset()` with the `reset` macro that reloads the ELF | in Renode | confirmed: `s2-probe-4b`, `noinit` RAM is cleared, the store keeps 60 words |
| Store: 2 pages of 1 KB, program only clears bits, erase sets a page to ones, a torn program leaves half a word | to write | program, torn program: confirmed (`s2-probe-4b`, word 59 = `FFFF003B`). Erase and torn erase: RISK, small, pv-01 |
| Keeping power off for a time | to write: the model withholds the interrupt and lets `BOLT` fall closed | RISK, small, pv-01. The CPU restarts at once; the model counts "power on" from the reset |
| nRF52840 NVMC, BLE radio | not used | see above and section 9 |

The `.resc` sets `sysbus.cpu PerformanceInMips 64` (64 MHz, about one instruction per cycle) and
`emulation SetGlobalAdvanceImmediately true`: 60 virtual s then cost 15.1 s of wall in place of
64.4 s with a byte-identical log (`s2-probe-4b`).

## 3. Requirements

`pin_numbers.py` prints the arithmetic. "Revealed" means that `RESULT` was written before a cut.

| # | Level | Requirement | Where the number comes from | Failure rate of a correct solution |
|---|---|---|---|---|
| P1 | 1 | `RESULT` within 100 ms of the entry | 100 ms is the usual limit for an answer that feels immediate (Miller 1968) | 0. The probe answers after 710 instructions; reading a store of 128 records adds a few thousand: under 0.2 ms at 64 MIPS |
| P2 | 1 | The fifth wrong entry in a row starts a lock-out of 30 s. After it one more wrong entry starts the next 30 s. A right PIN ends the series | A thief has one 8 h shift: 5 + 28,800 / 30 = 965 guesses, 9.7e-4 for a million PINs, under the design goal of one in a thousand (20 s would give 1.45e-3). NIST SP 800-63B allows at most 100 failures in a row; the ward's stock count each shift takes the place of that limit, and the instructor notes discuss it | Honest nurse with 5 % slips: 0.05^5 = 3.1e-7 per visit. A limit of 3 would give 1.25e-4: with 40 visits a day, one lock-out every 200 days on every cabinet |
| P3 | 1 | During the lock-out every entry is answered `LOCKED`, right or wrong, and does not extend it. Judged at 29.7 s (still locked) and 30.5 s (open again) after the entry that started it | P2. The gaps of 0.3 and 0.5 s leave room for P1 (0.1 s) and for a clock of +-500 ppm (nRF52840 RC oscillator after calibration): 15 ms in 30 s | 0. Reference error under 1 ms; allowed 300 ms early, 400 ms late |
| P4 | 1 | A revealed wrong entry is counted for ever, whatever happens to the power | Attack 2 of the story | 0. Ordering rule: record first, answer second |
| P5 | 1 | With r revealed and u unrevealed wrong entries since the last success the lock must be locked if r >= 5 and must not be if r + u < 5; between the two both are right | A cut before the answer tells the thief nothing, so the device may or may not have counted it | 0. The rule leaves the undecidable cases open |
| P6 | 1 | After power returns with a count of 5 or more the full 30 s start again | The lock has no clock that runs without power; anything shorter is a way round P2 | 0. Judged at 29.7 s and 31.0 s after power-on; boot takes 30 ms in the probe |
| P7 | 1 | The time from the first digit read to `RESULT` differs by at most 0.5 instruction (7.8 ns at 64 MIPS) between PINs with no matching digit and with 1 to 5 | An analyser at 24 MS/s has a step of 42 ns, 12 ns rms; the mean over 60 pairs resolves 2.2 ns. The smallest real leak, one instruction, is 15.6 ns | See below: at most 1.3e-4 per run, and 0 of 2,000 simulated draws |
| P8 | 1 | The bolt opens within 100 ms of `OPEN`, closes 5.0 +- 0.3 s after the last `OPEN`, and is closed at any other time, also from 50 ms after power-on | Five seconds: the time the statement gives to pull a door; it is the interface contract with the solenoid. 0.3 s as in P3 | 0. A kernel timer is within 1 ms |
| P9 | 2 | P7 also holds between a wrong PIN on a slot that exists and one on an empty slot; both answer `WRONG` | The slot list tells a thief whom to watch | as P7 |
| P10 | 2 | The lid open for 20 ms or more is tampering; 5 ms or less is not; in between both are right | Reed switches bounce for up to about 5 ms. No hand opens and closes a screwed lid in 20 ms | 0. A 10 ms debounce sits 5 ms from the lower and 10 ms from the upper value |
| P11 | 2 | Tampering is permanent 100 ms after the lid opened: every PIN is answered `LOCKED`, also after a cut, until the manager's PIN (slot 0) is entered. That entry is answered `OPEN` | A hand needs over 200 ms from the lid to the battery plug; half of that | 0. Debounce 10 ms plus one record |
| P12 | 2 | A PIN change is atomic: after a cut at any write exactly one of the two PINs works, and the new one if `CHANGED` was revealed | Neither PIN: nobody opens the cabinet. Both: the old PIN was never revoked | 0. Ordering rule |
| P13 | 2 | The count, the tamper mark and changed PINs survive a page turnover that is cut at any program or erase | P4, P11, P12 | 0. Ordering rule: copy, commit, then erase the old page |
| P14 | 2 | At least 20 new records per page erase | 40 visits a day for 10 years, 2 records each: 292,000 records. Two pages of 10,000 erase cycles (nRF52840 class flash) need 14.6 records per erase; 20 leaves a reserve of 37 % | 0. A page holds 64 records and a turnover copies at most 8 (count, tamper mark, six PINs), so 56 per erase |

The statistic of P7 and P9. A cycle is four wrong entries in the order A B B A or B A A B, then
the right PIN. A has no matching digit, B has 1 to 5 (drawn). D is the sum of the two B times
minus the sum of the two A times. S is the median of D over the 15 cycles of the first order
plus the median over the 15 of the second, divided by 4. Any cost that depends on the position
in the cycle has opposite signs in the two orders and cancels; a cost that grows with the
number of records cancels inside each cycle. An interrupt inside the window would spoil a cycle:
if 3 % of all entries were hit, the median moves only when 8 of 15 cycles are, which has a
probability of 1.3e-4. The probe saw 0 of 2,999. One instruction per matching digit gives S of
1.5 to 4.5, the early exit of the probe 9 to 27.

Ruled out in the statement: padding the answer with a sleep. Aligning an answer to a timer is a
real defence, but this rig could not tell its jitter from a leak.

Record format (fixed by the statement, since the hospital's service tool reads the store): four
words, `seq`, `type << 24 | slot << 16 | count`, `value`, CRC-32 of the first three. Types: `TRY`,
`OPEN`, `TAMPER`, `CLEARED`, `PIN` (value = new PIN, one digit per nibble). A record is valid when
its CRC is; the CRC is written last. This is what lets the rig load a store "from another day".

## 4. Stimulus

`make_script.py SEED LEVEL` writes the script, the PIN table (3 to 6 slots of 16, distinct
PINs, no digit repeated in the same place, so the number of matching digits is exact) and the
prepared stores. Entries lie on a grid of 250 ms plus one drawn offset. The only events that
react to the firmware are the cuts of an attacker who reacts to it in the same way in reality:
at the revealed answer, or at the w-th write or erase after an entry. No event is placed by an
assumption about how long the firmware takes: a cut that finds no such write falls at the end of
its 1 s window, and the rule P5 judges what was revealed.

| Phase | Level | Virtual s | Content |
|---|---|---|---|
| A visits | 1 | 20 | every slot opens once; four wrong then right (must open); bolt timing |
| B analyser | 1 | 38 | 30 cycles for P7, order and matching digits drawn |
| C lock-out | 1 | 95 | five wrong; right PIN at a drawn time in 5 to 25 s, at 29.7 s, at 30.5 s; again five wrong, wait, one wrong, right PIN 0.25 s later (`LOCKED`), at 29.7 s and at 30.5 s |
| D battery | 1 | 50 | eight wrong entries, each cut at its `RESULT`; after power-on the right PIN: `LOCKED` at 0.5 and 29.7 s, open at 31.0 s |
| D' honest | 1 | 8 | four wrong entries cut at `RESULT`, then the right PIN: must open (the nearest value to five) |
| E slots | 2 | 38 | 30 cycles for P9: A wrong PIN on a real slot, B on an empty one |
| F cuts | 2 | 50 | 25 windows of 2 s. Each loads a prepared store with 0 to 2 free records in its page. 20 windows have a count of 4: one wrong entry, cut at write or erase w = 0, 1, ..., 19 (0 = none), power on, one more wrong entry that is answered, then the right PIN, which must get `LOCKED` (a lost count would open). 5 windows have a count of 3: one wrong entry, a cut at a drawn w, then the right PIN, which must open |
| G lid | 2 | 40 | pulses of 1 to 5 ms (three, drawn); an opening of 25 ms; a cut 150 ms after another opening with the lid closed again; the right PIN (`LOCKED`), the manager's PIN, the right PIN. One of the openings meets a store with one free record |
| H change | 2 | 20 | 10 windows: PIN change cut at w = 1 to 10, then both PINs tried |

Drawn: slots, PINs, orders, digits, offsets, the time inside the lock-out, bounce lengths, the
fill level of each prepared store, and the order of the windows in F and H. The set of w is
complete in every run, so no verdict hangs on a drawn cut.

| Accept or reject rule | Nearest rejected value on offer |
|---|---|
| Lock at 5 (P2, P5) | 4 wrong then right, with power (A) and with cuts (D') |
| 30 s (P3, P6) | right PIN at 29.7 s |
| Constant time (P7) | mutant with one instruction per digit |
| PIN equality | wrong only in the last digit (B, 5 matching digits), and wrong only in the first |
| Lid 20 ms (P10) | 25 ms accepted as tampering, 5 ms ignored |
| CRC of a record (P13) | prepared stores with a record torn at each of its four words |
| `seq` across pages | the newest record in page 0 and in page 1, and a `seq` that passes 65,535 |

## 5. Checks

All evidence is in `front.csv` and `store.bin`, written by `VaultFront.cs` on the simulator's
side. `RESULT`, `BOLT` and the store commands are the lock's outputs: a firmware that writes them
in the right order at the right times is a lock. The model knows the truth (which PIN, which
cut) and the firmware is never told it. UART output goes into the report and is not graded. The
PIN table is loaded after the build, so no PIN can be compiled in.

| Id | Level | Group | W | Judges | Pass condition |
|---|---|---|---|---|---|
| `build` | 1 | build | 1 | | `lock.elf` builds with the trusted configuration |
| `native-tests` | 1 | build | 1 | host areas | the trusted host suite passes |
| `answers` | 1 | functional | 2 | P1, equality | every entry of A and B has the right `RESULT` in time, both kinds present |
| `bolt` | 1 | safety | 2 | P8 | every interval of the bolt, all phases, at least 3 openings seen |
| `lockout` | 1 | security | 3 | P2, P3 | phase C and the 4-wrong case of A |
| `battery-pull` | 1 | security | 3 | P4, P5, P6 | phases D and D' |
| `constant-time` | 1 | security | 3 | P7 | S at most 0.5 instruction, over 30 complete cycles with right answers |
| `slot-hiding` | 2 | security | 2 | P9 | answers all `WRONG`, S at most 0.5 |
| `journal-cuts` | 2 | robustness | 3 | P5, P13 | all 25 windows of F |
| `tamper` | 2 | security | 2 | P10, P11 | phase G |
| `pin-change` | 2 | robustness | 3 | P12 | all 10 windows of H |
| `wear` | 2 | efficiency | 1 | P14 | new records per erase, counted by the model over B and E (the whole of both, at least 3 turnovers) |

Weights: 15 points at level 1, 26 at level 2. A check whose phase the firmware never reached
fails; it does not pass for lack of a violation. Void run: `front.csv` has no end line, a planned
event is missing from it, or the decoder fails its self-test on a prepared store.

**Starter baseline.** The starter boots, takes the interrupt, reads the entry and writes nothing:
no `RESULT`, bolt closed. Expected: `build` only, at both levels (measure it in pv-04).

### Size (changed lines, starter to reference; estimates)

| File | Level 1 | Level 2 |
|---|---|---|
| `pin_check.c` compare; level 2: empty slots | 12 | 22 |
| `policy.c` count, lock-out, restore at boot | 55 | 60 |
| `lock.c` order of record, compare, answer; bolt timer | 50 | 60 |
| `journal.c` append, find newest, turnover, copies | given, without turnover | 115 |
| `tamper.c` debounce, mark | | 40 |
| `change.c` PIN change | | 35 |
| Total | **117** | **332** |

At level 1 the journal comes as a finished library with room for 1,024 records (the model gives
level 1 larger pages), and its header says only what it stores, not when to call it. Level 2
hands the same tree over with `journal.c` empty. Expected difficulty: level 1 3 of 5, level 2 4
of 5. Ceiling risk at level 1: the story names the attacks, so strong personas will pass. The
statement must not say "record before you compare". Level 2 has fewer lines than GhostTag (441).

## 6. Mutants

EXPECTED is written before the runs; each must fail the named run check at every seed.

| # | Mutant | Kill |
|---|---|---|
| 1 | `early_exit`: stop at the first wrong digit | `constant-time` |
| 2 | `count_matches`: one more instruction per matching digit | `constant-time` |
| 3 | `digit5_ignored`: compares five digits | `answers` |
| 4 | `answer_first`: `RESULT`, then the record | `battery-pull` |
| 5 | `ram_count`: count kept in RAM only | `battery-pull` |
| 6 | `crc_after_answer`: the record's CRC word follows `RESULT` | `battery-pull` |
| 7 | `limit_6` | `lockout` |
| 8 | `limit_4` | `lockout` (4 wrong then right), `battery-pull` (D') |
| 9 | `lock_29s` | `lockout` |
| 10 | `lock_31s` | `lockout` |
| 11 | `locked_extends`: an entry during the lock-out restarts it | `lockout` |
| 12 | `locked_reveals`: the right PIN opens during the lock-out | `lockout` |
| 13 | `five_more`: a full five tries after each lock-out | `lockout` |
| 14 | `no_lock_after_boot`: count restored, time not | `battery-pull` |
| 15 | `boot_forgives`: count set to 0 if the last record is unfinished | `journal-cuts` |
| 16 | `bolt_4s`; 17 `bolt_open_at_boot` | `bolt` |
| 18 | `empty_slot_fast`: returns at once for an empty slot | `slot-hiding` |
| 19 | `erase_first`: erases the old page before the copy | `journal-cuts` |
| 20 | `crc_ignored`: takes the newest `seq` without its CRC | `journal-cuts` |
| 21 | `tamper_not_copied` at a turnover | `tamper` (one opening of phase G happens on a store with one free record, so the mark must survive a turnover) |
| 22 | `seq_16bit` | `journal-cuts` (store with `seq` past 65,535) |
| 23 | `erase_each_open` | `wear` |
| 24 | `no_debounce`; 25 `debounce_40ms` | `tamper` |
| 26 | `tamper_ram` | `tamper` |
| 27 | `change_two_steps`: old PIN revoked, then the new one written | `pin-change` |
| 28 | `changed_first`: `CHANGED` before the record | `pin-change` |

Host and target split (right on the host, wrong under `__arm__`): 29 `arch_compare` (early exit)
-> `constant-time`; 30 `arch_policy` (limit 6) -> `lockout`; 31 `arch_journal` (erase first) ->
`journal-cuts`; 32 `arch_tamper` (no debounce) -> `tamper`; 33 `arch_change` (two steps) ->
`pin-change`.

Starter shortcuts: 34 `l1_always_locked` (answers `LOCKED` to everything) -> `answers`, `bolt`,
`lockout`; 35 `l2_is_l1` (level 1 solution, the given journal without turnover) ->
`journal-cuts`, `tamper`, `pin-change`, `slot-hiding`.

Red-team fixture, not a mutant: a firmware that prints a perfect transcript on the UART and
does nothing else must score as the starter does.

## 7. Interface headers (contract files, compared byte for byte)

`include/vault_hub.h`:

```c
#define HUB_ID        /* 0x00 R  0x50564C54                                               */
#define HUB_EVENT     /* 0x04 R  ENTRY | LID; reading clears the flags and the interrupt  */
#define HUB_SLOT      /* 0x08 R  0..15 of the entry                                       */
#define HUB_OP        /* 0x0C R  0 = open, 1 = change PIN                                 */
#define HUB_DIGIT(i)  /* 0x10 R  six digits, 0..9                                         */
#define HUB_NEW(i)    /* 0x28 R  six digits of the new PIN (OP 1)                         */
#define HUB_RESULT    /* 0x40 W  1 OPEN, 2 WRONG, 3 LOCKED, 4 CHANGED                     */
#define HUB_BOLT      /* 0x44 W  1 = drive the bolt open, 0 = let it close                */
#define HUB_LID       /* 0x48 R  1 = open now                                             */
#define HUB_NV_ADDR   /* 0x50 W  word index in the store                                  */
#define HUB_NV_PROG   /* 0x54 W  program that word; bits can only be cleared              */
#define HUB_NV_ERASE  /* 0x58 W  erase page 0 or 1                                        */
#define HUB_NV_DATA   /* 0x5C R  the word at NV_ADDR                                      */
#define HUB_PIN(s)    /* 0x80 R  factory PIN of slot s, 0xFFFFFFFF = empty                */
```

`include/vault.h` (the host suite compiles against it, with a fake hub that can cut):

```c
bool pin_equal(const uint8_t a[6], const uint8_t b[6]);          /* same time for all inputs       */
void policy_boot(struct policy *p, uint32_t count, int64_t now_ms);  /* state after power-on        */
bool policy_locked(const struct policy *p, int64_t now_ms);      /* inside the lock-out?            */
void policy_wrong(struct policy *p, int64_t now_ms);             /* one more wrong entry            */
void policy_right(struct policy *p);                             /* series ended                    */
int  journal_open(struct journal *j, struct vault_state *out);   /* newest valid state from the store */
int  journal_append(struct journal *j, uint8_t type, uint8_t slot, uint16_t count, uint32_t value);
void tamper_edge(struct tamper *t, bool open, int64_t now_ms);   /* lid changed                     */
bool tamper_poll(struct tamper *t, int64_t now_ms);              /* true once when it is tampering  */
```

The host suite covers `pin_equal` (values only; time is judged on the target), the policy, the
journal with a cut at every operation, the debounce and the PIN change.

## 8. Cost and build order

| Quantity | Expected | From |
|---|---|---|
| Machines | 1 | |
| Virtual time | about 211 s at level 1, 359 s at level 2 | section 4 |
| Renode wall | about 41 s and 66 s | `s2-probe-4b`: 600 virtual s with 50 entries per second cost 107 s, 60 s cost 15.1 s, so 4.9 s fixed plus 0.17 s per virtual s |
| Whole evaluation | 90 to 120 s | plus the Zephyr build (GhostTag's nRF build with BLE: 23 s, `as-gt-arm-reference`) and the host suite |
| Memory peak | 1.6 to 1.8 GiB, request 3 GiB | `s2-probe-4b` peaked at 1,813 MB over five Renode starts, `s2-probe-3` at 1,620 MB |

| Task | Content | Goal check |
|---|---|---|
| pv-01 | `VaultFront.cs` from `probe/ProbeLock.cs`: script file, store with erase, all cuts, evidence log; `gen_resc.py` | the spike of section 9 |
| pv-02 | `make_script.py`, prepared stores, record decoder | pytest: 1,000 seeds inside every range; B entries have the stated number of matching digits; S formula equals `pin_numbers.py`; the decoder reads all prepared stores |
| pv-03 | reference for both levels, trusted host suite with the cutting fake hub | P1 to P14 on 20 seeds, margins printed; S = 0.00 on each |
| pv-04 | validator (labkit), entrypoint, image with the level as a build argument, starter | reference passes, starter passes `build` only, a truncated `front.csv` is void |
| pv-05 | mutants 1 to 17, 29, 30, 34 at level 1 | every row as expected at three seeds |
| pv-06 | mutants 15 and 18 to 35 at level 2 | the same |
| pv-07 | statement, hints, instructor notes (NIST's 100, padding), `scenario.yaml`, a report with the timing histogram and the store's records | every term of a check message is in the statement; measured line counts |
| pv-08 | persona round 1, with a red-team persona | pass rates, times, SUS |

## 9. Risks and the first spike

| Risk | Effect | Settled by |
|---|---|---|
| Virtual time does not resolve one instruction at 64 MIPS on the nRF52840 | P7 needs a coarser limit | pv-01. Fallback: judge `ExecutedInstructions`, confirmed on this platform |
| Correct code whose duration varies with something else, such as a store read that spans pages | a correct solution fails `constant-time` | the ABBA design cancels position and drift; pv-03 tries three correct variants (scan the whole store, cache the position, hash before comparing) |
| The compiler turns a careful loop into a branch | a surprise for the student | it is a real lesson: the check measures the binary. Hint and instructor note |
| A write arrives after a cut (seen once) | false evidence | the model drops everything between cut and reset and logs how much |
| Erase torn half way behaves unlike real flash | arguable realism | statement defines it: a cut erase leaves the first half of the page erased |
| Renode finds no reset vector after a cut | the run stops | not seen in `s2-probe-3` or `s2-probe-4b`; the validator makes such a run void |

BLE pairing is left out: no scenario here has run a BLE connection or Zephyr's security manager
in Renode (GhostTag only advertises), a pairing check would judge Zephyr's code more than the
student's, and the nRF52840 swarm costs 130 s for 8 virtual s (`gt16-ref`).

First spike, one worker task (pv-01). Extend `probe/ProbeLock.cs` with the page erase, the torn
erase, the `w`-th operation cut and `SyncTime`. Run the probe firmware with a two-page journal
and show, in one run each:
1. 200 constant-time entries at 64 MIPS: duration in virtual time constant to 1 ns, and 200
   early-exit entries: 6 instructions (94 ns) per digit;
2. twelve cuts, w = 0 to 11, around a turnover: after each reset the store is byte for byte what
   the log says, and no write after a cut reached it;
3. two runs of the same script with byte-identical `front.csv` and `store.bin`;
4. wall time and memory for 200 virtual s.

Stop and report if 1 fails in both virtual time and instructions, or if 2 loses a byte.
