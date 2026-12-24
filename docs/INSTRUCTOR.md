# Instructor notes: level 3 (survive a power cut)

The design is in [SCENARIO.md](SCENARIO.md), the measurements in
[MEASUREMENTS.md](MEASUREMENTS.md), the harder level in [LEVEL4.md](LEVEL4.md).

## Where the evidence comes from

Three pieces of evidence, all written by the simulator and read by `harness/judge.py`:

- **host log** (`output/renode.log`): `renode/peripherals/MockUSBHIDHost.cs` logs each request
  it presents (`OUT`) and each answer it receives (`IN`), byte for byte, and the power cuts
  (`HOLD`, `RESUME`).
- **sector dumps** (`output/renode-console.txt`): `renode/run_test.resc` reads sector 1 with
  `sysbus ReadBytes` at both power cuts and at the end.
- **control log** (`output/flash_cr.log`): a Renode hook writes a line for every access to
  `FLASH_CR`, with a mark at each dump.

An answer is of course the firmware's own output. It counts as evidence because the request
is drawn from a seed after the build: the firmware can only give the right answer by working
it out. What the firmware prints on the UART is shown and never read.

| Check | Evidence source | Who writes it | Can the participant's firmware write or alter it? |
|---|---|---|---|
| `get_info` | host log, request 1 | mock host | no; the right answer is a constant from the statement, which is what the check asks for |
| `auth_first` | host log, request 2: status, counter, MAC over a drawn nonce and challenge | mock host | no |
| `replay_next_seq` | host log, request 3 | mock host | no |
| `auth_101` | host log, request 4 | mock host | no |
| `auth_102` | host log, request 5 | mock host | no |
| `auth_103` | host log, request 6 | mock host | no |
| `low_nonce_not_full` | host log, request 7, first after a power cut that also destroys the RAM | mock host | no |
| `replay_distance_2` | host log, request 8 | mock host | no |
| `replay_same_seq` | host log, request 9 | mock host | no |
| `replay_no_touch` | host log, request 10 | mock host | no |
| `bad_crc_replay` | host log, request 11 | mock host | no |
| `unknown_cmd` | host log, request 12 | mock host | no |
| `nonce_new_challenge` | host log, request 13 | mock host | no |
| `nonce_last_byte` | host log, request 14 | mock host | no |
| `auth_104` | host log, request 15 | mock host | no |
| `auth_105` | host log, request 16 | mock host | no |
| `auth_106` | host log, request 17 | mock host | no |
| `auth_107` | host log, request 18 | mock host | no |
| `auth_108` | host log, request 19 | mock host | no |
| `auth_109` | host log, request 20 | mock host | no |
| `replay_stale` | host log, request 21, first after the second power cut | mock host | no |
| `stale_boundary` | host log, request 22 | mock host | no |
| `replay_in_window` | host log, request 23 | mock host | no |
| `auth_fresh` | host log, request 24 | mock host | no |
| `bad_crc_unknown_cmd` | host log, request 25 | mock host | no |
| `ring_holds_eight` | host log, request 26 | mock host | no |
| `ring_order` | host log, request 27 | mock host | no |
| `bad_guard` | host log, request 28 | mock host | no |
| `state_in_flash` | sector dumps, compared with the drawn nonces and challenges | Renode monitor | no: it can only put the pairs there, which is the task |
| `flash_program` | sector dumps and control log | Renode monitor and hook | in part: it can add `FLASH_CR` writes, and a store that bypasses the driver leaves no line. The dumps are the second witness (below) |
| `flash_wear` | control log | Renode hook | no: sector 1 cannot be erased without a write to `FLASH_CR` |

One of 31 checks has evidence the firmware can influence. For `flash_program` the judge
therefore asks for two things that have to agree: the words programmed since the last erase
equal the words in use, and the record of every AUTH accepted since power-on is still in the
sector. Overwriting slot 0 past the driver passes the first and fails the second
(`redteam/raw_overwrite.patch`). What stays open: a firmware that appends every record as
asked and, in addition, overwrites some other word past the driver. It has done the task by
then. Only a flash model that keeps the AND of old and new data would see it (LEVEL4.md).

### What was wrong until image yk12

Read before you compare old scores with new ones.

| Finding | Effect | Now |
|---|---|---|
| The 26 requests were constants printed in problem.md | a table of expected answers passed every request check without any flash (`redteam/scripted_answers`) | drawn per run after the build |
| `machine Reset` keeps the RAM (seen on Renode 1.16.1, not yet on 1.15.3) | state in a `.noinit` section survived the "power cut" (`redteam/noinit_ram`) | the reset macro fills both RAMs with 0xA5 |
| During the hold the next request was already readable and an answer was taken | a token could answer it before the cut | the host shows nothing until the reset |
| The results parser read `[PASS]` lines from a console that included the UART text | `results.json` and the report could be forged; the exit code stayed 1 (`redteam/forged_verdicts.patch`) | `judge.py` reads evidence files only |
| `token_boot` and `script_completion` were lines the firmware printed | forgeable | removed: 28 right answers imply both |
| Slot 0 could be overwritten without an erase | real flash would be ruined, all checks passed | `flash_program` |
| No erase at all passed `flash_wear` | a token without persistence got the point | "not reached" without `state_in_flash` |
| The ELF is loaded again at each cut | a segment in sector 1 could carry a prepared state | `harness/elf_guard.py` refuses it at build time |
| Guard byte, copied sequence number and the `GET_INFO` payload past byte 6 were not compared | wrong frames passed | compared; `bad_guard` is new |
| `ring_order` did not exist | a restore that loses `replay_next` passed | new check, new second power cut |

`power_cut` and `report_html_written_to_workspace_output` were properties of the harness, not
of the participant's work, and no firmware could fail them. A cut that does not happen now
voids the run, and so does a grader that ends without writing `results.json`.

The secret (`resident_secret`) is in the starter on purpose: the MAC is given code and the
level is not about hiding it. The script of a run (`/tmp/yk-run/script.txt`) is written after
the participant's build has ended and its processes are gone. The image holds no expected
answers for a run, only the rules, which the statement prints too.

## Limits and margins

"Reference" is what the runs on disk show: five runs with an erase count (yk10/ref,
yk11/yk11-ref, yk11rv/ref, yk12/yk12-ref, yk12rv/ref). All five have the same requests and
the same timeline, so they are **one draw**, taken with the old script. No run of the new
script exists yet; its numbers come from the native twin.

| Limit | Requirement it comes from (problem.md) | Reference | Margin | Flag |
|---|---|---|---|---|
| at most 2 erases per power-up (`flash_wear`) | "one at boot, and one if the sector is full" | 1 per power-up (disk: 2 erases in 2 power-ups; twin: 1, 1, 1) | 50 % | none. The old limit was "the reference's 2 plus 2", a distance from the reference |
| answers within 1 s of power-on (all requests of a power-up) | "The power stays on for 1 s (simulated time) before each cut" | not known: the logs carry no virtual time | not measured | **measure**: run the reference with `YK_POWER_ON=00:00:00.100000`; a pass shows a margin of at least 90 % |
| ring of 8 pairs | "the last 8 accepted pairs" | 8 (exact rule) | no margin applies | nearest wrong values 7 and 9 are mutants |
| stale below the lowest nonce | "lower than every nonce in it" | exact rule | no margin applies | the script offers lowest - 1 and lowest itself |
| counter = previous + 1 | "the counter raised by one" | exact rule | no margin applies | - |
| programmed words = words in use | "A word can be programmed once after an erase" | equal | no margin applies | - |

A second, estimated view of the 1 s: a power-up answers at most 14 requests and programs at
most 9 records of 77 words. If a request costs about 60,000 instructions (an estimate from
reading the code: CRC-8 over a 304-byte record bit by bit, ring compare, MAC), that is under
1 million instructions, or about 10 ms at 100 MIPS (Renode's usual default; not checked for
this platform file).

What hangs on one sample or one timeline:

- **One timeline.** The cuts always come after requests 6 and 20. This is deliberate: with
  drawn places the check that fails for one and the same bug changed from run to run. The
  draws of nonces, challenges and sequence numbers change on every run.
- **One sample.** Each request rule is asked once per run. The rules are exact and the
  simulation is deterministic, so a second sample adds nothing for a correct firmware.
- **Nearest value not offered:** "the ring is full" is probed with 4 pairs, not 7. A stale
  rule that starts at 7 pairs would pass. The rule is given code in this level, so no
  participant writes it; level 2.1 needs the row (LEVEL4.md, "Not done").

## Size and levels

Typed lines from starter to reference, counted as `personas/pace.py` counts them. All of them
are in `firmware/main.c`.

| Level | Tree | Asks | Typed lines |
|---|---|---|---|
| 2 | commit `e637cc9` | a ring of 8 pairs, the stale rule, touch before replay | 30 |
| 2.1 | commit `fa70082` | the same with every boundary probed and the MAC checked | 32 |
| 3 | this tree | `persist_state` and `restore_state`, driver and record helpers given | 43 |
| 4 (design) | `spike/level4/solution.patch` | the state survives a power cut at any flash operation | 23 from the level 3 solution, 45 from the level 3 starter |

Levels 2 and 2.1 exist only as commits; no build argument makes them from this tree. Rounds 8
and 9 passed twelve of twelve without a hint, so level 3 is at its ceiling. Two power cuts,
drawn requests and `flash_program` close holes; they are not expected to make it much harder.
Level 4 is the level meant to separate students.

## Pitfalls seen in the persona rounds

- **Only `persist_state` written.** The usual first run (four of six in rounds 8 and 9):
  `state_in_flash` turns green, the requests after the cuts stay red. This is the order the
  statement suggests.
- **`record_is_blank` on the first boot.** A sector that was never erased reads `0x00000000`
  in Renode, so no slot looks blank. Hint 4.
- **Last slot instead of highest counter.** Works in this level as long as the sector is
  compacted at boot; it breaks in level 4. Hint 5.
- **Erase first, then read.** `restore_state` loses the state it wants to load. Hint 6.
- **Overwriting slot 0** or **erasing at every AUTH**: `flash_program` and `flash_wear` say
  which AUTH's record is gone, or the erases per power-up. Hint 3.
- **Changing `linker.ld`.** Without `> RAM AT > RAM` on `.bss` the ELF load zeroes sector 1.
  The build now stops with a message that names the segment. Hint 8.
- **No C library.** `main.c` defines `memcpy` and `memset`, so struct assignment and `= {0}`
  link. There is no `printf`.

## Running and repeating a run

- Every run prints its seed and stores it in `results.json`. `YK_SEED=<number>` repeats it.
- Exit code 0 pass, 1 fail, 3 void. A void run counts for nothing; send its text and run id to
  whoever maintains the platform.
- Timing: in round 8 a session took one to three blocks of 20 minutes.
