# Scenario: a security token that survives a power cut

This page describes level 3. Level 4 has the same token, host registers and protocol, and cuts
the power in the middle of flash operations: [LEVEL4.md](LEVEL4.md).

## Story

A small security token answers challenges from a USB host. It refuses a request it has seen
before, because an attacker may have recorded it. Its memory of past requests and its counter
are in RAM, so a power cut makes every recorded request usable again. The participant keeps
the state in flash.

## Topology

```
 harness/token_script.py --seed--> /tmp/yk-run/script.txt
                                        |
 Renode, one STM32F4 (Cortex-M4F)       v
 +--------------------+   0x50000000  +------------------+
 | token firmware     |<------------->| MockUSBHIDHost   |--> renode.log
 | (participant)      |   registers   | sends and logs   |
 +---------+----------+               +------------------+
           | flash controller
 +---------v----------+  monitor: ReadBytes at each cut --> console.log
 | flash sector 1     |  hook on FLASH_CR --------------> flash_cr.log
 +--------------------+
                 all three --> harness/judge.py --> labkit: results.json, report.html
```

- **Token** (participant): protocol, replay rules, flash driver and record helpers are given;
  `persist_state` and `restore_state` are the task.
- **Host** (trusted): presents 28 printed requests and eight drawn replays among them, one at a time, and logs. It judges nothing.
- **Judge** (trusted): compares the logs with the rules, outside the simulator.

The protocol, the replay rules and the 28 requests are in
[problem.md](../ide/problem/problem.md); they are not repeated here.

## Time line of a run

| Power-up | Requests | What it starts with | Ends |
|---|---|---|---|
| 1 | 1 to 6 and 2 drawn | sector 1 reads `0x00000000`, RAM 0xA5 | after 0.25 s: dump 1, power cut |
| 2 | 7 to 20 and 3 drawn | 4 pairs in the ring | after 0.25 s: dump 2, power cut |
| 3 | 21 to 28 and 3 drawn | a full ring whose oldest pair is not in place 0 | after 0.25 s: dump 3 |

- **The seed is drawn after the build** and decides base nonce, challenges and sequence
  numbers. The order of the requests and the places of the cuts are fixed, so one bug always
  fails the same checks.
- **A power cut** is `machine Reset` with a macro that loads the ELF again and fills both RAMs
  with 0xA5. Without the fill the RAM keeps whatever the ELF does not write again (seen in a
  SkyPatch run on 1.16.1, where the macro loads only a bootloader). A `.noinit` section of the
  application itself may be cleared when its ELF is loaded; `redteam/noinit_ram` decides that.
- **The host is quiet by the time of a cut:** it hides the next request until the reset. The
  cut therefore never depends on how fast the firmware is, unless it needs more than 0.25 s.

## Checks

| Checks | Threshold | Why |
|---|---|---|
| `run-completes` | the simulation reached its planned end within its processor budget | a log that ends early shows no mistakes |
| 28 requests, one check each | status, counter, MAC, sequence number, magic, version, guard and CRC-8 all exact | each row probes one rule of the protocol or one part of the saved state |
| `drawn_replays` | all eight drawn replays refused with `ERR_REPLAY`, the unchanged counter and the sequence number | some drawn requests carry the same nonce as a printed request beside them, before it or after it, with a challenge the ring holds |
| `state_in_flash` | every remembered pair is in sector 1 at both cuts and at the end | the state has to be in flash and not somewhere the simulator happens to keep |
| `flash_program` | erased before use; programmed words = used words; every record since power-on still there | a flash word can be programmed once per erase. Renode does not enforce it, so the check does |
| `flash_wear` | at most 2 erases per power-up | one at boot and one for a full sector are all a log needs |

Which requests need which part of the saved state: 7 the counter and the number of pairs; 8
and 9 the first pairs; 21 the whole ring; 23 a pair in the middle; 27 the place of the oldest
pair. The mutants `counter_not_restored`, `ring_not_restored` and `next_not_restored` lose
one part each.

Where the evidence comes from and how large the margins are: [INSTRUCTOR.md](INSTRUCTOR.md).

## Against the scenario contract

Checked section by section against `factory/SCENARIO_CONTRACT.md` on 2026-12-25. Met items
are left out.

| Section | Lacking |
|---|---|
| 3 harness | the idle firmware polls the host register, so simulated time is expensive (a run took 71 s with 1 s per power-up, 20 s with 0.25 s). The run stays under 5 minutes |
| 4 image | on the shared base since 2026-12-25 (below); yk17 is the first on kit 1.6.0 |
| 5 evidence | the tests run on a host with the native twin, not as a pytest matrix in the image |
| 6 people | no persona round on this version |

## Renode 1.15.3 and 1.16.1

Images up to yk13 have Renode 1.15.3; the shared base has 1.16.1. What this scenario uses that
may differ, and what would show it:

| Used | Where | If it differs |
|---|---|---|
| list format of `sysbus ReadBytes` in the console | level 3, sector dumps | void run: "flash dump N has X bytes" |
| `SetHookBeforePeripheralWrite` with `offset` and `value` in Python | level 3, erase counter | void run (unreadable line) or `flash_program` red on the reference |
| `python "..."` in a script, macros of several lines | both | Renode stops; void run |
| `STM32F4_FlashController`: ignores PG, no FLASH_SR errors | level 3 | the reference sees a flash error and stops saving |
| flash that was never erased reads `0x00000000` | both statements | level 4 has its own model; level 3 stays right, its first erase is then not needed |
| RAM kept over `machine Reset` | both | nothing: the RAMs are filled in either case |
| `IMachine.ElapsedVirtualTime`, `RequestReset()` in C# | host, power supply | the C# does not compile; void run. PinVault's probe used both on 1.16.1 |

The statements name one fact of the simulator, flash that reads 0 before its first erase; nothing
else in them depends on the version. The recorded yk12 runs
(`tests/native/RECORDED_yk12`) are from 1.15.3 and stay a record. `tests/renode/probe.sh` runs both
levels in the plain base image and answers the table; on 1.16.1 (yk14) nothing in it differed.

The contract's own line "A power cut is `machine Reset` ...: flash is kept, RAM is lost" is
wrong at least on Renode 1.16.1: RAM is kept unless something overwrites it.

## Level 2 and the printed plan (yk21)

Until yk21 level 2 sent the 31 printed requests in one fixed order and printed every right
answer in the statement. A token that only counted the requests (`request_number`), refused
numbers 3, 7, 8, 24, 26 and 28 and kept no pair passed 32 of 32 checks at seeds 1, 77 and 4242
(`~/lab-runs/yktable/a/table.tsv`); it was the hole of contract rule 10d.

Since yk21 the host sends eight drawn replays between the printed requests
(`harness/token_script2.py`). Each is an AUTH with touch, a right CRC-8 and guard, a fresh
sequence number, and the exact pair of one of the pairs in the ring at that moment; the right
answer is `ERR_REPLAY` with the unchanged counter. They change neither ring nor counter; their
places are drawn per run with at least one before request 7, two between requests 16 and 24,
one after request 28, and at most two at one place. They are judged by one check,
`DRAWN_REPLAYS`, which names the first drawn replay not refused after the printed request it
followed. Level 2 now has 33 checks; the starter passes 26, the reference 33.

The session is 0.5 s (39 answers; 10 ms each fit, 13 ms do not) and the processor budget is
80 s. Since yk22 the sequence numbers count over all requests; since yk23 two drawn replays
carry their pair's first number, and they are two of the four drawn replays outside the twin
groups. Each level has two twin groups: level 2 printed rows 12, 13 with two drawn replays (6
arrangements) and printed row 25 with two (3); level 3 printed rows 13, 14 with two (6) and
printed row 22 with two (3). Every drawn replay of a group repeats a pair with that nonce in
the ring when it is sent; the arrangement is drawn uniformly. The other four drawn replays keep
their places (level 2: one before request 7, two between 16 and 24, one after 28; level 3: two
before the first cut, one after the first cut before 7, one after the second cut before 21),
avoid the following printed request's nonce where the ring has another nonce, and none stands
in or next to a group. Counting cannot tell a group arrangement, so the best challenge-blind
program passes one draw in 18 at both levels (guard bound 5.0 % level 2 and 5.6 % level 3 of
1,000 seeds). In 200 twin draws `l2_plays_by_nonce` passes 6 and `plays_by_nonce` 12 (both bet
the last printed requests of each group and fail seeds 1 and 2), while `l2_plays_the_table`,
`l2_plays_by_seq`, `plays_the_table` and `plays_by_seq` pass 0. Level 3 has the same eight
drawn replays (2/3/3 per power-up; 0.25 s power-on, 17 requests, 15 ms too long, budget 115 s);
level 4 draws the places of its replays and has eight new AUTHs with an old nonce and a fresh
challenge (`l4_plays_the_table`, `l4_plays_by_place`, 0 of 200). See docs/MEASUREMENTS.md.
