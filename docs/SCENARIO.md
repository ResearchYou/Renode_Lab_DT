# Scenario: a security token that survives a power cut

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
 +---------v----------+  monitor: ReadBytes at each cut --> renode-console.txt
 | flash sector 1     |  hook on FLASH_CR --------------> flash_cr.log
 +--------------------+
                 all three --> harness/judge.py --> labkit: results.json, report.html
```

- **Token** (participant): protocol, replay rules, flash driver and record helpers are given;
  `persist_state` and `restore_state` are the task.
- **Host** (trusted): presents 28 requests one at a time and logs. It judges nothing.
- **Judge** (trusted): compares the logs with the rules, outside the simulator.

The protocol, the replay rules and the 28 requests are in
[problem.md](../ide/problem/problem.md); they are not repeated here.

## Time line of a run

| Power-up | Requests | What it starts with | Ends |
|---|---|---|---|
| 1 | 1 to 6 | sector 1 reads `0x00000000`, RAM 0xA5 | after 1 s: dump 1, power cut |
| 2 | 7 to 20 | 4 pairs in the ring | after 1 s: dump 2, power cut |
| 3 | 21 to 28 | a full ring whose oldest pair is not in place 0 | after 1 s: dump 3 |

- **The seed is drawn after the build** and decides base nonce, challenges and sequence
  numbers. The order of the requests and the places of the cuts are fixed, so one bug always
  fails the same checks.
- **A power cut** is `machine Reset` with a macro that loads the ELF again and fills both RAMs
  with 0xA5. Without the fill Renode keeps the RAM (seen in a SkyPatch run on 1.16.1;
  `redteam/noinit_ram` on image yk12 will show it for 1.15.3).
- **The host is quiet by the time of a cut:** it hides the next request until the reset. The
  cut therefore never depends on how fast the firmware is, unless it needs more than 1 s.

## Checks

| Checks | Threshold | Why |
|---|---|---|
| 28 requests, one check each | status, counter, MAC, sequence number, magic, version, guard and CRC-8 all exact | each row probes one rule of the protocol or one part of the saved state |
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
| 2 surface | `renode/` holds the trusted host and run script (`MockUSBHIDHost.cs`, `run_test.resc`), readable by the participant. A participant's copy is never used, and nothing secret is in them; the contract wants them under the harness. No README in `renode/` |
| 3 harness | the idle firmware polls the host register, so 1 s of simulated time costs many seconds of wall time (the 2 s hold of yk12 took about 30 s). The run stays under 5 minutes |
| 4 image | not built `FROM` the shared base: Ubuntu 24.04 with Renode 1.15.3, labkit copied from the base image. A move to 1.16.1 needs every recorded run again |
| 5 evidence | the tests run on a host with the native twin, not as a pytest matrix in the image; no determinism run (three times the reference) with the new script; `scenario.yaml` `baseline` comes from the twin; no `docs/margins.json`, because it has to come from reference runs |
| 6 people | no persona round on this version |

The contract's own line "A power cut is `machine Reset` ...: flash is kept, RAM is lost" is
wrong at least on Renode 1.16.1: RAM is kept unless something overwrites it.
