# Instructor notes

The design is in [SCENARIO.md](SCENARIO.md), the measurements in
[MEASUREMENTS.md](MEASUREMENTS.md), the design of level 4 in [LEVEL4.md](LEVEL4.md).
The level of an image is set at build time (`--build-arg LAB_LEVEL=4`); `LAB_LEVEL=4` in the
environment of a run grades that level with any image.

## Where the evidence comes from

Level 2 (2.1 of the course) has one, the host log below, and no power cut; its 31 printed
requests have their own order and eight drawn replays between them (`harness/token_script2.py`). Level 3 has the same eight drawn replays (2 before the first cut, 3 between the cuts, 3 after the second) and three pieces of evidence, all written by the simulator and read by `harness/judge.py`:

- **host log** (`output/renode.log`): `harness/renode/peripherals/MockUSBHIDHost.cs` logs each request
  it presents (`OUT`) and each answer it receives (`IN`), byte for byte, and the power cuts
  (`HOLD`, `RESUME`).
- **sector dumps** (`output/console.log`): `harness/renode/level3.resc` reads sector 1 with
  `sysbus ReadBytes` at both power cuts and at the end.
- **control log** (`output/flash_cr.log`): a Renode hook writes a line for every access to
  `FLASH_CR`, with a mark at each dump.

Level 4 has one, the **bench log** (`output/bench.log`), written by
`harness/renode/peripherals/PowerCutBench.cs` and read by `harness/judge4.py`: every request and
answer, every cut, every erase and every refused store, with both sectors at each cut, before each
erase and at the end.

An answer is of course the firmware's own output. It counts as evidence because the request
is drawn from a seed after the build: the firmware can only give the right answer by working
it out. What the firmware prints on the UART is shown and never read.

| Check | Evidence source | Who writes it | Can the participant's firmware write or alter it? |
|---|---|---|---|
| `run-completes` | Renode's exit code and processor time, the end marker of the script, the end line of the mock host or bench | Renode, MockUSBHIDHost, PowerCutBench | only by making the simulation too slow or by jumping to an address without memory; both fail the check |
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
| `auth_10a`, `auth_10b`, `auth_10c` | level 2: host log, requests 21 to 23 | mock host | no |
| `ring_forgets_ninth` | level 2: host log, request 29 | mock host | no |
| `drawn_replays` | levels 2 and 3: host log, the eight drawn replays between the printed requests | mock host | no |
| `answers` | bench log: all answers before the first cut, all frames and MACs | PowerCutBench | no |
| `low_nonce_seven_pairs` | level 2: host log, request 15; level 4: bench log, the 8th new AUTH | mock host; PowerCutBench | no |
| `cut_first_word` | bench log: both sectors at the cut, answers up to the next cut | PowerCutBench | no: it can only put a valid record there, which is the task |
| `cut_mid_record` | the same, three cuts | PowerCutBench | no |
| `cut_last_word` | the same | PowerCutBench | no |
| `cut_twice` | the same, two cuts | PowerCutBench | no |
| `cut_in_erase` | the same, up to two cuts | PowerCutBench | no |
| `cut_after_erase` | the same | PowerCutBench | no |
| `cut_new_sector` | the same | PowerCutBench | no |
| `cut_other_sector` | the same | PowerCutBench | no |
| `cut_back_again` | the same | PowerCutBench | no |
| `last_eight_refused` | bench log, the last 8 requests | PowerCutBench | no |
| `always_a_copy` | both sectors at every cut, before every erase, at the end | PowerCutBench | no |

In level 4 `flash_program` comes from the stores the flash model refused or saw twice, and
`flash_wear` from the sectors before each erase; the firmware cannot reach either past the model.

In level 3 one of 32 checks has evidence the firmware can influence. For `flash_program` the judge
therefore asks for two things that have to agree: the words programmed since the last erase
equal the words in use, and the record of every AUTH accepted since power-on is still in the
sector. Overwriting slot 0 past the driver passes the first and fails the second
(`redteam/raw_overwrite.patch`). What stays open: a firmware that appends every record as
asked and, in addition, overwrites some other word past the driver. It has done the task by
then. The flash model of level 4 sees it.

### What was wrong until image yk12

Read before you compare old scores with new ones.

| Finding | Effect | Now |
|---|---|---|
| The 26 requests were constants printed in problem.md | a table of expected answers passed every request check without any flash (`redteam/scripted_answers`) | drawn per run after the build |
| `machine Reset` keeps the RAM (seen on Renode 1.16.1) | state in a `.noinit` section survived the "power cut" (`redteam/noinit_ram`) | the reset macro fills both RAMs with 0xA5; since `yk20` also the 128 KiB of SRAM that Renode has beyond the chip's, where `redteam/upper_ram` kept its state and passed every check |
| During the hold the next request was already readable and an answer was taken | a token could answer it before the cut | the host shows nothing until the reset |
| The results parser read `[PASS]` lines from a console that included the UART text | `results.json` and the report could be forged; the exit code stayed 1 (`redteam/forged_verdicts.patch`) | `judge.py` reads evidence files only |
| `token_boot` and `script_completion` were lines the firmware printed | forgeable | removed: 28 right answers imply both |
| Slot 0 could be overwritten without an erase | real flash would be ruined, all checks passed | `flash_program` |
| No erase at all passed `flash_wear` | a token without persistence got the point | "not reached" without `state_in_flash` |
| The ELF is loaded again at each cut | a segment in sector 1 could carry a prepared state | `harness/elf_guard.py` refuses it at build time |
| Guard byte, copied sequence number and the `GET_INFO` payload past byte 6 were not compared | wrong frames passed | compared; `bad_guard` is new |
| `ring_order` did not exist | a restore that loses `replay_next` passed | new check, new second power cut |
| The 31 level 2 requests were printed in one fixed order with their answers | a token that only counted the requests and refused numbers 3, 7, 8, 24, 26 and 28, keeping no pair, passed 32 of 32 at seeds 1, 77 and 4242 (`~/lab-runs/yktable/a/table.tsv`) | since yk21 eight drawn replays at drawn places between the printed ones, judged by `DRAWN_REPLAYS`; level 2 has 33 checks and 39 answers, 0.5 s and an 80 s budget; the starter passes 26 of 33; `l2_plays_the_table`, `l2_plays_by_nonce` and `l2_plays_by_seq` are the red-team rows |

`power_cut` and `report_html_written_to_workspace_output` were properties of the harness, not
of the participant's work, and no firmware could fail them. A cut that does not happen now
voids the run, and so does a grader that ends without writing `results.json`.

**The printed plan at level 2 (yk21), twin groups (yk23).** `l2_plays_by_nonce` knows the
printed nonce distance of each row; since yk23 printed rows 12 and 13 with two drawn replays
(group A, 6 arrangements) and printed row 25 with two (group B, 3 arrangements) share one
nonce, and level 3 has the same two groups around printed rows 13, 14 and 22. Without storing
a challenge the best program can only bet one arrangement per group, so it passes close to
1/C(4,2) * 1/C(3,1) = 1/18 of the draws: `l2_plays_by_nonce` passes 6 of 200 twin draws and
level 3's `plays_by_nonce` 12 of 200 (both bet the last printed requests of each group and
fail seeds 1 and 2). The other four drawn replays keep their places, avoid the following
printed request's nonce when the ring has another nonce, and two of them carry their pair's
first sequence number; no group member does. `l2_plays_the_table` and `l2_plays_by_seq` fail
`drawn_replays` in all 200 twin draws, as do level 3's `plays_the_table` and `plays_by_seq` and
the two level 4 red-team rows. At level 3 `plays_the_table` (ring not restored; printed table
refusals by the restored counter) once passed all 32 checks on `yk20-l3` at seed 1 (`yk21-l3`);
at level 4 `l4_plays_the_table` (the printed nonce order, no ring lookup, over the reference
flash) once passed all 16 checks on `yk20-l4` at seed 1 (`yk21-l4`). Since yk22 the sequence
numbers count over all requests, level 3 has the same eight drawn replays (2/3/3 per power-up,
0.25 s power-on, 15 ms too long, budget 115 s), and level 4 has eight new AUTHs with a nonce
the ring holds and drawn replay places. See `docs/MEASUREMENTS.md`.

The secret (`resident_secret`) is in the starter on purpose: the MAC is given code and the
level is not about hiding it. The script of a run (`/tmp/yk-run/script.txt`) is written after
the participant's build has ended and its processes are gone. `harness/run_lab.py` has the order:
the kit's sandbox builds as another user, the grader's own files are compared before and after,
and only then is the seed drawn. The harness is mode 0700, so the build cannot read it. The
image holds no expected answers for a run, only the rules, which the statement prints too.

**Passing by luck.** `cd tests/native && python3 draws.py --draws 1000` runs each tree that lacks a required
behaviour through 1000 drawn sessions on the native twin (seeds 1 to 1000):

| Tree | Lacks | Draws that pass | Fewest checks failed |
|---|---|---|---|
| `redteam/scripted_answers` | everything; replays a recording | 0 of 1000 | 7 |
| `redteam/noinit_ram` | flash; keeps the state in RAM | 0 of 1000 | 7 |
| `tests/attacks/makehook` | the task; its Makefile attacks the build | 0 of 1000 | 7 |

The rows of these trees run on Renode at the fixed seeds 1 and 2, at which the twin fails them.

## When a run counts

Nothing is judged before the simulation has reached its planned end; a log that ends early shows no
mistakes. `run-completes` is the kit's rule (`labkit.completion`), and it asks three things:

| What | Where | If not |
|---|---|---|
| Renode ends by itself and prints the end marker, which has a random word per run | `output/console.log` | void |
| the mock host (level 3) or the bench (level 4) logs `SCRIPT rows=` at the start | `renode.log`, `bench.log` | void |
| the same node logs `END t=` when the planned time is over (level 3: 0.75 s, level 2: 0.5 s, level 4: 2.5 s) | the same | `run-completes` fails |

The script of the run calls for the `END` line, not the token's last answer. A token that hangs
after request 5 therefore completes the run and sees which requests got "no answer".

**Processor budget: 2 x (5 s + 70 s per planned simulated second)** (`cpu_budget_s` in
`harness/run_lab.py`): 80 s in level 2, 115 s in level 3, 360 s in level 4. Past it `run-completes` fails, wherever the run
was: nothing trusted notes the time in between, so the kit's rule that spares a run past half of its plan does not apply here.

The budget exists for a simulation that would not end. It must not stop a token that only fails to
answer, because "no answer" at each request tells its author more than "the simulation was stopped". The most expensive such
token polls the host register for the whole planned time (mutants `never_answers`):

| Processor seconds, measured on yk17rc, one CPU (level 2 was 0.4 s before yk21; level 3 was 0.6 s before yk22) | Level 2 (0.5 s) | Level 3 (0.75 s) | Level 4 (2.5 s) |
|---|---|---|---|
| reference | 5.6 | 20.1 | 6.8 |
| never answers | 31 | 46 | 156 |
| per simulated second, less 5 s for the start | 65 | 68 | 60 |
| budget | 80 | 115 | 360 |

The factor 2 is for the nodes: the same run took 83 to 125 s on them. `busy_after_done` uses the budget
up, up to six minutes in level 4: keep `--row-timeout 900`.

**Renode's start line.** Up to yk16 Renode ran with `--console` and standard input at its end. Its console
thread then spins, which takes a second CPU and memory for as long as the run lasts. labkit 1.6.0
passes `--plain` and holds the input open. Anonymous memory of Renode, growth from second 11 on:

| Firmware | Old start | New start |
|---|---|---|
| endless erases, level 4 | 11.5 MB/s | 0.01 MB/s |
| endless erases, level 3 (a Python hook logs each write to FLASH_CR) | 9.2 MB/s | 2.2 MB/s |
| never answers, level 3 | 8.8 MB/s | 0.2 MB/s |

The reference gives the same verdicts, details, metrics, flash dumps, `bench.log`, `flash_cr.log` and UART
text with both; `console.log` differs in time stamps and in the order of asynchronous lines (`~/lab-runs/yk17rc/plan1`).

## Limits and margins

[margins.json](margins.json) holds the measured margins; `tests/renode/margins.py` writes it.

"Reference" is what the runs on disk show. For the erase count: five runs with an erase count (yk10/ref,
yk11/yk11-ref, yk11rv/ref, yk12/yk12-ref, yk12rv/ref). All five have the same requests and
the same timeline, so they are **one draw**, taken with the old script. No run of the new
script is among them; its numbers come from the native twin and, where it says so, from the first
run on image yk13 (Renode 1.15.3).

| Limit | Requirement it comes from (problem.md) | Reference | Margin | Flag |
|---|---|---|---|---|
| at most 2 erases per power-up (`flash_wear`) | "one at boot, and one if the sector is full" | 1 per power-up (yk13: 1, 1, 1; disk: 2 in 2 power-ups) | 50 % | none. The old limit was "the reference's 2 plus 2", a distance from the reference |
| level 3: answers within 0.25 s of power-on (all requests of a power-up); level 2: 0.5 s | "The power stays on for 0.25 s", "The session has 0.5 s"; both statements allow a wait of 10 ms before each answer | 4.5 ms; 4.3 ms (yk21-mx, 39 requests) | 98 %; 99 % | see below |
| ring of 8 pairs | "the last 8 accepted pairs" | 8 (exact rule) | no margin applies | nearest wrong values 7 and 9 are mutants |
| stale below the lowest nonce | "lower than every nonce in it" | exact rule | no margin applies | the script offers lowest - 1 and lowest itself |
| counter = previous + 1 | "the counter raised by one" | exact rule | no margin applies | - |
| programmed words = words in use | "A word can be programmed once after an erase" | equal | no margin applies | - |
| level 4: the whole session within 2.5 s | "The whole session has 2.5 s of simulated time"; the same wait | 169.0 ms (yk16) | 93 % | see below |
| level 4: no early erase (`flash_wear`) | "A sector may be erased only when it has no blank slot left, or when the other sector has none" | exact rule | no margin applies | nearest wrong value: one slot left blank, mutant `l4_one_slot_unused` |

**What the time limits reject.** No rule of the statements says how fast an answer has to come, so
the limits only end a run whose token hangs, and they have to admit every design the statements do not
forbid. The slowest design we expect waits 10 ms before each answer. The limit is that wait times the
most requests the host sends while the clock runs, plus the reference's own time, plus 25 %, rounded up:

| Level | Requests | 10 ms each + reference | + 25 % | Limit | First whole ms rejected | Mutant |
|---|---|---|---|---|---|---|
| 2 | 39 | 394.3 ms | 493 ms | 0.5 s | 13 | `l2_waits_13ms` |
| 3 | 17 in one power-up | 174.5 ms | 219 ms | 0.25 s | 15 | `waits_15ms`: with 15 the cut would fall into the last answer |
| 4 | 180: 167, and 13 again after a cut | 1969 ms | 2461 ms | 2.5 s | 13 | `l4_waits_13ms` |

2 s would leave the 10 ms token 1.6 % in level 4. `accepted/` has the three tokens that wait 10 ms; they
must pass. With yk16 (0.1 s and 1 s) they would have failed.

What hangs on one sample or one timeline:

- **One timeline.** The cuts always come after requests 6 and 20. This is deliberate: with
  drawn places the check that fails for one and the same bug changed from run to run. The
  draws of nonces, challenges and sequence numbers change on every run.
- **One sample.** Each request rule is asked once per run. The rules are exact and the
  simulation is deterministic, so a second sample adds nothing for a correct firmware.
- **Nearest value not offered:** "the ring is full" is probed with 4 pairs, not 7. A stale
  rule that starts at 7 pairs would pass. The rule is given code in this level, so no
  participant writes it. Levels 2 and 4 ask with 7 pairs.

## Size and levels

Typed lines from starter to reference, counted as `personas/pace.py` counts them. All of them
are in `firmware/main.c`.

| Level | Tree | Asks | Typed lines |
|---|---|---|---|
| 2 | commit `e637cc9` | a ring of 8 pairs, the stale rule, touch before replay | 30 |
| 2.1 | `firmware-l2/`, `reference/firmware-l2/` (`LAB_LEVEL=2`) | the same with every boundary probed and the MAC checked | 32 |
| 3 | this tree | `persist_state` and `restore_state`, driver and record helpers given | 43 |
| 4 | `firmware-l4/`, `reference/firmware-l4/` | the state survives a power cut at any flash operation | 15 from its own starter, which is the level 3 solution |

Level 1 is commit `6104e52`: one wrong comparison in the replay check. It has no reference tree, so
its lines are not counted.

**Is this the ladder a course should get?** Yes for 2.1, 3 and 4; not for all five steps. Level 1
is a warm-up of one comparison: use it as the first exercise of 2.1 or not at all. Level 2 is
replaced by 2.1, which asks for the same ring in 32 lines instead of 30 and probes the rules level 2 let pass
(MAC, full 32-byte compare, the lowest nonce). The steps are then 32, 43 and 15 typed lines,
each against its own starter, and each starter is a solution of the level before it in what it
does: ring and precedence, then persistence, then the order of the flash steps. The small number of level 4
is not a small task. Level 2.1 is `LAB_LEVEL=2` of this tree since yk16, with the drawn script, the
sandbox and `run-completes`. The commit it comes from, `fa70082`, had a fixed script and read its
verdict from the console, the hole found in yk12. Three requests are new or moved: the low nonce
comes with 7 pairs in the ring instead of 4, `RING_FORGETS_NINTH` catches a ring that is too large,
and `BAD_GUARD`.

The IDE image has to seed the firmware and the statement of its own level and nothing of a
higher one, because each starter solves the level below. The pick stage of `docker/Dockerfile.ide` does it with `LAB_LEVEL`:

| Level | Seed as `firmware` | Seed as `problem` | Must not be in any layer |
|---|---|---|---|
| 2.1 | `firmware-l2/` | `ide/problem-l2/` | the starters of 3 and 4 |
| 3 | `firmware/` | `ide/problem/` | `firmware-l4/`, `ide/problem-l4/` |
| 4 | `firmware-l4/` | `ide/problem-l4/` | `reference/` |

`docker compose` passes the same argument to both images: `LAB_LEVEL=4 docker compose up --build` serves and grades
level 4; without it, level 2.1.

Level 2 exists only as a commit. Rounds 8
and 9 passed twelve of twelve without a hint, so level 3 is at its ceiling. Two power cuts,
drawn requests and `flash_program` close holes; they are not expected to make it much harder.
Level 4 is the level meant to separate students; no persona has tried it.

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

## Mutants that end the run

| Mutant | What it does |
|---|---|
| `l2_jump_to_nowhere`, `jump_to_nowhere`, `l4_jump_to_nowhere` | busy-waits 100 ms of virtual time, then calls 0x60000001: labkit 1.8.0 stops the run at once, at most 2 s later, and `run-completes` fails |

## Running and repeating a run

- Every run prints its seed and stores it in `results.json`. `YK_SEED=<number>` repeats it.
- Exit code 0 pass, 1 fail, 3 void. A void run counts for nothing; send its text and run id to
  whoever maintains the platform.
- Timing: in round 8 a session took one to three blocks of 20 minutes.
