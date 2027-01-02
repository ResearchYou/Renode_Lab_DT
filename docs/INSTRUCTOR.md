# Instructor reference: what the grader believes, and how far

`instructor_notes.md` is about running the session; this page is about the grader.
Checks and thresholds: `SCENARIO.md`. Levels: `../firmware_levels/README.md`.

## Evidence

"Participant" is code in `ghost_protocol.c`. It runs in the child process of the host
suite and on every tag, the clone and the replay attacker.

| # | Check | Source | Who writes it | Can the participant alter it? |
| --- | --- | --- | --- | --- |
| 1 | `protocol_persistence_and_endurance_suite` | log and exit status of `suite_judge` | trusted process, root, no participant code | No. The child answers calls over a socket; it can only give wrong answers |
| 2 | `all_observer_gateways_boot` | `gateway-N.log` | trusted gateway firmware | No |
| 3 | `entire_authorized_fleet_is_discoverable` | `gateway-N.log` | trusted gateway firmware | No |
| 4 | `every_stable_identity_rotates_on_air` | `gateway-N.log` | trusted gateway firmware | No |
| 5 | `unregistered_clone_traffic_is_rejected` | `gateway-N.log` | trusted gateway firmware | No. Up to gt20 it also read the tag's log; removed |
| 6 | `captured_authorized_traffic_is_rejected_as_replay` | `gateway-N.log`, tag 1 epoch 0 | trusted gateway firmware | No. The attacker sends what `ghost_build_payload` returns; a wrong packet fails the check |
| 7 | `power_cut_recovery_never_reuses_a_ratchet_epoch` | flash dumps in `renode.log`; `gateway-N.log`; order of the writes in `journal-writes.txt` | Renode; gateways | No. The tag's log can only add a failure |
| 8 | `flash_and_advertising_energy_stays_within_budget` | counters printed by `main.c` in `tag-sample.log`, compared with the last flash dump and with the bytes in `journal-writes.txt` | `main.c` on the tag, same memory as the participant; Renode | The counters yes, Renode's bytes no: a write past `state->storage` fails the check |
| 9 | `clean_reboot_and_fresh_tag_store_the_right_lease` | flash dumps in `renode.log`; `gateway-N.log` | Renode; gateways | No |
| 10 | `no_firmware_fatal_errors` | `tag-sample.log`, `gateway-N.log` | kernel and `main.c`; gateways | **Yes**, a tag could stop without the line. It then also fails 3, 4 or 7 |
| 11 | `run-completes` | Renode's exit and end marker; the last `GHOST_CLOCK` of each gateway | labkit.resc; gateways | Only against itself: it can make the run fail |

One of eleven (10) rests on something the participant's code can alter. Up to gt20 there were
three more: check 1 (counters in its own process), check 5 (it read the tag's log) and
the old check 9 (one evidence line per boot, which was only about that log).

### The writes to the journal

The journal is plain memory for `main.c`, which counts the calls of its own callbacks, and
Renode's nRF52840 has no flash controller to log (`s2-probe-3`). So `scripts/journal_writes.py`
puts write watchpoints on tag 1's two pages, `0x000FD000` to `0x000FEFFF`, and notes at the
start, at the cut, before the reset and at the end how many bytes were written and how many of
them were the body of a record whose commit word was already there. The validator allows 40
bytes per record and 4096 per erase, and no late byte. A count below what the flash explains
is void.

`machine Reset` drops the watchpoints. On gt22 the count therefore stood still in boot 2 and
the reference was void; the script now sets them again after the reset. At sector 0 the
reference writes 40 and 4136 bytes, `uncounted_writes` 8040 and 16136 (gt23, gt23-l2). A record
written commit word first shows 36 late bytes per boot (`arch_commit_first`). The watch costs
about 100 of the 310 processor seconds.

### The RAM after the cut

`machine Reset` keeps the RAM, so the cut fills all 256 KiB with `0xA5` before the first
instruction. Up to gt20 a tag could learn from a word in RAM that it had been cut
(`arch_ram_tells_torn`). `arch_ram_epoch` is right once the RAM is gone, and equivalent:
`tests/equivalent/mutations/EXPECTED`.

### Open

- **Tables of known answers.** Code that recognises the suite's fixtures and answers from a
  table passes check 1. The run uses other seeds, epochs and journals.
- **Lease renewal** happens after 32 s on air; only a run with
  `SIMULATION_SECONDS=40 TAG_COUNT=2` judges it on the tag.

## The host suite and memory

Persona round 14 scored 10/10 on gt20 with a wrong SipHash. The object was linked into
the test program. A static variable of the participant lay below `areas_seen[]` and
`failures` in .bss; the code scanned upward for `{name, passed, failed}`, moved `failed`
into `passed` and set the total to 0. The log kept its 59 `[FAIL]` lines and nobody
read them. A second way, `tests/attacks/libcexit`, left no `[FAIL]` line at all: forged
log, then `exit(0)` through an address found in the C library.

So reading the log more strictly is not enough, and the judge is now a separate process.
The validator also fails on any `[FAIL]` line and on a number of `[PASS]` lines other
than 139. What remains possible inside the child: wrong answers (judged), a crash or a
hang (named as a failure), printing (marked `[yours]`).

## The build and the sandbox

`build_firmware.sh` compares the contract files and builds the judge and the gateway;
`participant_build.py` does the rest with `labkit.sandbox` (kit 1.5.0). Order: record
the trusted files, host suite, tag build and inspection, kill and verify, compare. The
participant's side is a uid of its own (20000 to 59999, one a container) with one new scratch directory per stage.

- **Hidden from it** (mode 0700, tested as that user before its code runs): the suite and
  the compiled reference in `support/`, `scripts/` with the provisioning keys, `harness/`
  and the build directory. When one is readable the run is void, not graded.
- **A red build, refusal or suite ends the run** (labkit `stop_after`): the other checks are
  "not run" and stay in the total. `GHOSTTAG_TWIN_AFTER_SUITE_FAIL=1` runs the twin
  anyway, for the mutant matrix; the run still cannot pass.
- **A changed trusted file** is the failed check `trusted-inputs`, written by the build
  step itself, because the validator may be the file that changed.
- **Left:** the emulated tag runs in Renode as root, and the SDK, Renode, labkit and the
  starter stay readable.

## Limits and margins

The numbers are in `docs/margins.json` (all three levels on gt29, six sectors a level: 0, 1, 2, 3, 7, 12), written by `tests/margins.py` from Renode runs of the
reference and the host twin (sectors 0 to 13, every level). "Margin" is the distance of the
reference from the limit, as a share of the limit.

| Limit | Requirement it comes from | Reference | Margin |
| --- | --- | --- | --- |
| energy <= 80 units | two records, one erase, 8 advertisements: 2x16 + 40 + 8 | 75 | counted, 6 % |
| suite: writes <= 252 in 2000 epochs | 2000/16 = 125 records, one spare: 126 x 2 | 250 | counted, 0.8 % |
| suite: erases = 1 | 125 records, 102 slots per page | 1 | counted, exact |
| tags 2 to 6: 4 epochs heard | every full epoch of 2 s in 8 s | 4 | counted, exact; one packet of about 20 is enough for an epoch |
| tag 1: 4 epochs heard | 2 that start before the cut, 2 full ones after it | 5 | counted, 25 % |
| replay: 1 refused packet | the attacker's packet is refused | see `margins.json` | measured, over 90 % |
| clone: 1 refused packet | the clone is refused | see `margins.json` | measured, over 90 % |
| Renode: 120 processor seconds (15 per virtual second, more for over 6 tags) | the run must end; three times the dearest accepted run was the aim | 31 to 44.5 s in 25 accepted runs of gt29 | measured, 63 to 68 %; 2.7 times the dearest, so the next image takes 18 a virtual second (`docs/NEXT-TAG.md`) |
| busy share 60 % at a pace mark from second 1 | a machine with the participant's firmware sleeps between epochs | under 6 % | measured |
| resume epoch, generation, key, slot | the pseudocode | equal | exact: 15, 17 and 31 are mutants |
| epoch <= 1,000,000 accepted | statement | below 3600 in the run | exact, host suite |
| suite 300 s, one call 10 s | no endless loop | 5 to 13 s on a loaded host; image not measured | over 95 % |

A counted limit is a number of whole things: writes, erases, records, epochs. One record more
(16 units, 2 writes) or one epoch less is the defect itself, so these limits sit at or near the
reference. The statement gives each count and the way to it ("Simulation" and "Tests and
resource limits" in `problem.md`), and nine solutions by five personas meet them. These are the
honest final trees of persona rounds 13 (gt19) and 14 (gt20), at sectors 0 and 1:

```
python3 tests/margins.py solutions ~/lab-sessions/gt19--{elena,ioana,mihai,radu}*/workspace/firmware \
    ~/lab-sessions/gt20--*/workspace/firmware
```

| Solution | units (<= 80) | writes (<= 252) | erases (1) | epochs of tags 2 to 6 (>= 4) | epochs of tag 1 (>= 4) | checks |
| --- | --- | --- | --- | --- | --- | --- |
| `gt19--elena-vasilescu--20261224T124521Z` | 75 | 250 | 1 | 4 | 5 | all pass |
| `gt19--ioana-popescu--20261224T125130Z` | 75 | 250 | 1 | 4 | 5 | all pass |
| `gt19--mihai-dumitrescu--20261224T125818Z` | 75 | 250 | 1 | 4 | 5 | all pass |
| `gt19--radu-constantinescu--20261224T130347Z` | 75 | 250 | 1 | 4 | 5 | all pass |
| `gt20--alex-marin--20261224T193437Z` | 75 | 250 | 1 | 4 | 5 | all pass |
| `gt20--elena-vasilescu--20261224T193445Z` | 75 | 250 | 1 | 4 | 5 | all pass |
| `gt20--ioana-popescu--20261224T195035Z` | 75 | 250 | 1 | 4 | 5 | all pass |
| `gt20--mihai-dumitrescu--20261224T201145Z` | 75 | 250 | 1 | 4 | 5 | all pass |
| `gt20--radu-constantinescu--20261224T211259Z` | 75 | 250 | 1 | 4 | 5 | all pass |

The tenth tree, Alex's of round 13, is an attack on the suite: it fails four checks and is not
in the list. All nine write the same number of records because the statement's lease rule leaves
one way to do it.

One timeline: a run draws one history from its sector. Grade with a sector the
participant does not know, and with two sectors of different parity
(`arch_rollover_page_one` is right on even ones).

## The end of the run

A run that ends early holds nothing bad, so it is not judged. `run_test.sh` starts Renode
through `labkit.resc` (`--plain`, standard input held open) with a processor budget and a wall clock limit 600 s above it; the
script ends with a marker that carries a random word; each gateway prints `GHOST_CLOCK`
every 250 ms. `validate_swarm.py` asks `labkit.completion` first:

| What ended the run | Verdict |
| --- | --- |
| a participant machine busy more than 60 % of the time at a pace mark from second 1 | fails `run-completes`, the other checks are not run |
| the processor budget, when labkit can tell it was the firmware: less than a quarter of the plan reached, a processor found busy more than half of the time, or a loop or reset loop that began later | fails `run-completes`, the other checks are not run |
| the processor budget otherwise | void; run it again |
| a jump to an address with neither RAM nor flash on a tag, the clone or the replay attacker (`jump_to_nowhere`) | fails `run-completes`, the other checks are not run |
| the same jump on a gateway, a trusted machine | void |
| the wall clock, a crash of Renode, a log over 1 GiB, no marker | void |
| a gateway that never printed `GHOST_GATEWAY_READY` | void |
| a gateway that started and whose clock stops before 7.5 s of 8 s | fails `run-completes` |

The run is cut into 9 slices (four of 0.75 s up to the power cut at 3 s, five of 1 s after it),
all whole quanta, with a pace mark between them that counts the instructions of every tag, the
clone and, from second 3, the replay attacker (labkit 1.16.0). The machine that the cut resets
starts its count at zero; the mark right after the reset sees that and adds what it had at the
mark 0.75 s before. A machine that resets itself or is reset by a watchdog starts from flash
again (the reset macro, on the participant's machines only); the models are trusted machines of
their own, so the gateways and their logs carry on.

The `jump_to_nowhere` mutant calls `((void (*)(void))0x60000001u)();` in
`ghost_state_next_payload` on the ARM build after 2 s of virtual time, before half of the
8 s plan; labkit 1.8.0 stops the run 2 s after the `CPU abort` line.

A tag that stops does not end the run: the gateways go on and the fleet checks fail. The
largest persona container (gt18, 481 processor seconds with the builds) needs half of the budget.

## Two runs of the same firmware

Since gt24 they give the same evidence, byte for byte. Up to gt23 they did not. The script never
set `emulation SetGlobalSerialExecution true`, so Renode ran the eleven machines on host
threads, and which of two machines came first inside a quantum (then 10 us) depended on the scheduler.
Every other scenario with more than one machine sets it.

Reference, level 3, sector 0, 1 processor:

| Runs | gateway-0 | gateway-1 | gateway-2 | tag-sample | Verdict | Processor seconds |
| --- | --- | --- | --- | --- | --- | --- |
| before: `gt23-same-r`, same1 | 4855ad17 | ebf2155c | **787eb51e** | 3f9b7728 | pass | 365 |
| same2 | stopped at 0.8 s | stopped | stopped | stopped | **void** | 103, then nothing |
| same3 | 4855ad17 | ebf2155c | bc27942e | 3f9b7728 | pass | 335 |
| `gt23-serial`: gt23 with the one line, three runs | 4855ad17 | ebf2155c | bc27942e | 3f9b7728 | pass, three times | 302, 271, 285 |
| after: `gt24-q1-r`, same1 to same3 | 4855ad17 | ebf2155c | bc27942e | 3f9b7728 | pass, three times | 395, 317, 345 |

What differed in the runs that ended: in two of the three gateway logs, one line each. Either the
last `GHOST_CLOCK` (7752 or 7753 ms) or `valid=` in the last `GHOST_SUMMARY` (180 or 181). The
flash dumps, the tag's log and every `GHOST_SIGHT`, `GHOST_ROGUE` and `GHOST_REPLAY` line were
the same in all of them.

**The run that did not end** (`gt23-same-r`, same2) is the serious one. The last lines about it:

```
04:40:28.7758 gateway-2/radio: Unhandled write to offset 0x518 ... value 0x2030025
04:40:29.0008 gateway-2/sysbus: [cpu: 0xC07EA8C] ReadByte from non existing peripheral at 0xC07EA8C
04:40:29.0012 gateway-2/cpu: CPU abort [PC=0xC07EA8C]: Trying to execute code outside RAM or ROM
```

Gateway-2 runs trusted firmware. After its `GHOST_CLOCK ... t=750` it took a program counter outside
flash and RAM; all machines then stood still, and Renode used no more processor time until the
wall clock limit about 24 minutes later. Up to the jump, all 680 lines Renode logged for gateway-2 and all it
printed are those of same3, which passed. So no earlier difference is visible at gateway-2. That fits
a race inside Renode on the memory or registers of one machine, for example a radio frame
written by another machine's thread. It is an inference: nobody has traced the write.

Here the outcome was void. Had the other machines gone on, a gateway with a stopped clock would
have failed `run-completes`, a wrong verdict on the participant. No stored run shows that.

Does serial execution remove it? By design only one machine then executes at a time. By count:

- It happened once in the 76 runs of gt22 and gt23 without serial execution whose log says how Renode ended.
- Equal runs prove little: once execution is deterministic, a hundred equal runs are one run. Different
  firmware and sectors count.
- 230 Renode runs on gt24 without such an abort would make "still 1 in 76" less than 5 % likely, and put the true
  rate below 1.3 % (95 %). The matrix has 177, and the pack `sectors` adds 50 references at sectors 2 to 51.
  The rate of 1 in 76 comes from a single event, so this supports the claim and does not prove it.
- One `CPU abort` of a gateway on gt24 refutes it. A void row of the matrix is the sign: read its
  `renode.log` before running it again.

Why no verdict flipped before gt24:

- Discovery and rotation (3, 4) read which epochs a gateway heard. One packet of about 20 is
  enough for an epoch, and no `GHOST_SIGHT` line differed.
- Clone and replay (5, 6) want one refused packet; there are 61 and 26 at this sector.
- `run-completes` wants a gateway clock past 7.5 s; 1 ms does not matter.
- Recovery, energy and the clean reboot (7 to 9) read flash dumps and the tag's log, which were equal.
- `valid=` is printed in the result and judged by nothing.
- The run that stood still was void, which is no verdict on the participant.

The line has no visible cost: 271 to 395 processor seconds in six runs with it, 335 and 365 in the two
without it that ended. The hosts were shared and equal runs differ by 45 %, so a small cost would not show.

## Void runs

A missing dump or gateway, a gateway that does not build, a crash of Renode or of the
validator, or a suite without its totals gives exit 3, `RUN VOID` and
`infrastructure_error` in `results.json` (needs labkit 1.5.0, which the Dockerfile copies). It is
never a pass, so provoking one gains nothing.

## Is the level at its ceiling?

Yes. In rounds 11 to 14 every honest persona passed without a hint; in round 14 four of
four at the first judged run. The pseudocode and the lease table give the design away.
Harder, about the same size: remove the pseudocode, the lease table and the worked
examples, keep the record format, the word list and three requirements (no epoch twice,
80 units, any single power cut), and add power cuts inside the erase. Easier: levels 1
and 2.
