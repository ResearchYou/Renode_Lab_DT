# Scenario contract: what "done" means for a lab scenario

A scenario is a git branch named `<hardware>/<scenario>` (see `BRANCHES.md`). Its image
tag is the branch name with `/` replaced by `-`. A scenario is done only when every item
below holds and the evidence is in the branch.

## 1. Story and learning goals

- `scenario.yaml` at the branch root:
  ```yaml
  id: stm32-modbus-water-plant          # = image tag
  title: Water treatment plant on Modbus RTU
  hardware: [5x STM32F4 (Cortex-M4F), RS-485 multi-drop bus]
  toolchain: zephyr-4.4.1               # or bare-metal-arm-none-eabi
  difficulty: 3                         # 1 intro .. 5 expert
  estimated_minutes: {novice: 150, intermediate: 90, expert: 45}
  learning_goals: [...]                  # 4-8 concrete skills
  prerequisites: [...]
  checks: [...]                          # ids, same as the validator emits
  baseline: [...]                        # ids the untouched starter passes (measured)
  evidence_files: [gateway-*.log]        # what a repeated run must leave byte for byte, below output/
                                         # or per level, when levels write different logs: {1: [...], 2: [...]}
  ```
  `baseline` is measured by the goal check that runs the starter, never written by hand,
  and the validator passes it to `labkit` (`results.baseline(ids)`), so the report shows the
  participant's progress beyond the starter next to the raw score.
- `docs/SCENARIO.md`: the design (story, topology diagram, roles, protocol or register
  maps, physics, fault schedule, every check with its threshold and why).

## 2. Participant surface (what a student sees in the IDE)

- `firmware/`: the starter. It builds without errors, boots, prints something useful,
  and fails the checks with readable reasons. TODOs name the concept, the file and the
  function. No answers in comments.
- `ide/problem/problem.md`: the task statement. Story, what to build, the exact
  interface (pins, registers, message formats, timing), how checks are scored, how to
  run, and a "where to start" section. Readable by a second-year student.
- `renode/`: only what helps the student understand or debug the emulated hardware
  (platform files, a README). Never trusted by the harness.
- `docs/hints.md`: an ordered hint ladder (at least 6 hints) from gentle to specific.
- What the statement or the host suite calls **not judged** must not decide a run check either. For every input a run can
  produce (a torn page, a repeated frame, equal numbers), either the statement gives the rule and the host suite asks it, or
  every answer passes the run. Play two or three designs written from the statement alone against the model before the
  first image. (CargoLog: all five page checks written that way differed from the depot on pages cut behind their CRC,
  passed the suite, and would have lost `image` in some seeds only.)
- No two cases of a host suite may ever get the same id: labkit refuses the suite and the participant's run is void. A case
  named after a drawn value next to fixed ones needs an index in its id, a range without the fixed values, or
  `dict.fromkeys(values)`. Check with `factory/bin/host_case_survey.py TREE`. (GaraVoce: 1 run in 9,400, seen in 1 row of 256.)

## 3. Harness (trusted, outside participant paths)

- Lives in `/workspace/harness` inside the image, not under `/workspace/renode`,
  `/workspace/firmware` or the seeds. Participants can edit everything they can see.
- Builds the participant firmware from `/workspace/firmware`, runs Renode
  deterministically, validates with `labkit`, writes `/workspace/output/results.json`
  and `/workspace/output/report.html`, and exits with the run's verdict: **0 pass, 1 fail,
  3 void**.
- A build failure still produces a report that shows the compiler errors.
- A check that cannot be judged because the validator's own instrument failed is recorded
  as not judged and the run is void; a validator never turns its own failure into a pass or
  into a fail. A void run has `void: true`, `verdict: "void"`, `passed: false` and
  `infrastructure_error: {text, t, events}` in `results.json`; its report and summary say
  the platform could not judge the run, that it does not count, and what to send the
  instructor (the text and the run id).
- A run is judged only when it came to its end: Renode ended by itself with exit code 0, the script
  reached its end marker, and every trusted node logged its own last event. The scenario names those
  lines. `labkit.completion` decides and the check `run-completes` records it. Not complete is
  **void** when the platform ended it (time limit, crash, a node that never booted or that the
  firmware cannot reach) and **failed** when the firmware did (output limit, or a node it can reach
  stopped). A run stopped at its processor budget **fails** when it had come less than half of its
  planned virtual time, or when no trusted log says how far it had come, and is **void** otherwise:
  processor seconds grow with the host's load (the same tree and seed used 69.6 and 127.2 s in two
  pods, `factory/results/BUDGET-AUDIT.md`). A scenario built or rebuilt after 27 Dec names a trusted
  log that stamps virtual time by its own clock, sets the budget to at least three times the
  most the reference or an accepted alternative used on its image (where one evaluation's wall limit does not allow that, the
  instructor's notes say so and give the ratio), and flies never-sleeping rows: the reference with its wait
  removed, one that polls the clock and one that polls an input. Each either spends the budget before half of the plan,
  or, being correct, passes with at least half as much room again (MedPanel: 48.7 s needed, budget 80 s). A budget that
  stops one of them in the second half is wrong: its runs are void every time, for no fault the statement names.
  With labkit 1.9.0 an image built anew also sets a busy limit (0.6, or at least ten times the reference's highest share) and
  cuts the run into about ten slices; then the budget blames nobody once a mark has shown the shares. Fly one more
  never-sleeping row there: a loop around `k_yield()`. It is emulated so slowly that it reaches no mark (UndaVerde: 1.1 virtual
  seconds after 230 s), so a budget stop with no mark and less than half of the plan stays a failure. `completion.judge` does this;
  a grader with its own rule has to. Where polling is a correct design under the statement, set no busy limit (CargoLog).
  Without a limit the shares still tell who used the budget: a firmware that was awake for more than half of the time has failed
  wherever the budget stops it, because the budget is three times the dearest accepted design and a loaded node costs a factor of
  two at most (TideMark: `uart_flood` came to 6 of 10 s in 4 of 4 runs of `tm14` and was told "run it again" each time).
  labkit 1.10.0 does this from the shares at the pace marks, also under a limit; on an older base, or in a script without marks,
  the grader has to. 1.10.0 also blames a firmware that loops late: an unfinished slice that cost more than five times the
  dearest finished one and half of the budget (PinVault: 151 s after slices of 14 s at most).
  A firmware can also sleep and be dear: GridSync's `loop_counter` polls a register for 30 ms at a time, is busy 11 % and stood at 8 of
  40 s when the budget was gone (void at both seeds of `gs09`). labkit 1.13.0 blames the firmware for a run that came less than a
  quarter of its way, whatever the shares say. Every image built anew takes it, and its statement says: "A run stopped at this limit
  fails when your firmware used it up: less than a quarter of the run was reached (a loop that reads a register or the clock again and
  again slows the emulation that much, also when it is short), your processor was found busy for more than half of the time, or the run
  got stuck later in a loop that never sleeps, for example one of resets. Otherwise it is not judged: the grading machine was probably
  busy, so run it again."
  Where the script ends with the work and not at a fixed time (SlideStage), labkit 1.14.0 also blames the firmware for a run that
  stood at more than 1.5 times its planned time; the statement then adds "or the run went on long after a right firmware would
  have been done".
  Nor where a level's central fault is a busy processor that a named check explains better (TimeCage level 3: a stuck job that
  is never cut): fly the untouched starter with the limit before keeping it, and compare which checks tell the student what is wrong.
  The untouched starter passes `run-completes`. A second void run of the
  same binary is a finding in `results.json` and stays void.
- A switch that makes a run go on after a red host suite is for mutant packs only. The harness then records
  `results.run_info(matrix_only="GS_RUN_ANYWAY=1: a red host suite does not end this run")`, in a graded run
  `matrix_only=""`, whatever the switch is called; without a switch it always writes `""`. A seed or a phase is no
  such switch. Item (f) leaves these runs out: GridSync's starter seemed to pass `run-completes` through one.
- Runs offline, within 4 CPU / 4 GiB, in under 5 minutes wall time on a worker.
- Works the way the platform starts it: `bash -lc "exec /workspace/scripts/entrypoint.sh"`,
  no extra environment, `/workspace/firmware` and `/workspace/renode` read-only (build in
  `/tmp`), only `/workspace/output` writable. Variants (course lab vs hackathon) are image
  tags set by a build arg, never a participant-editable file.
- Deterministic: the same firmware gives the same check results on every run.
- Trusted firmware never spins: no `k_busy_wait` loops and no polling loops on the clock.
  Renode serves every SysTick read as a separate MMIO access, so a spinning STM32F4 costs
  about 25 wall seconds per virtual second (AquaLine, aql-memprobe4); a sleeping one idles in
  WFI and Renode skips ahead (6 machines, 6 virtual s: 28 s wall, aql-memprobe5). The starter
  should not spin either, and problem.md says why.
- Trusted multi-machine firmware uses a fixed tick: `CONFIG_TICKLESS_KERNEL=n` and
  `CONFIG_SYS_CLOCK_TICKS_PER_SEC=2000`, unless a scenario measures something better. With
  Zephyr's default tickless kernel, firmware clocks of different machines drift apart in
  Renode (a busy AquaLine node lost 1.14 ms per virtual second) and the run was 2.3 times
  slower; at 2 kHz no node drifted (LEDGER, "Firmware clocks across machines"). Sleeps then
  round up to 500 us. Any check that compares timestamps of two machines must say which
  clocks it trusts.
- `emulation RunFor` takes `hh:mm:ss.ffffff`; a bare number is seconds (cz-chain-runfor1).
- `machine Reset` keeps flash **and RAM**; a power cut must destroy the RAM itself, with
  `Resc.power_cut` or a RAM fill in the reset macro. Shown on Renode 1.16.1, STM32F4: with
  `macro reset "sysbus LoadELF @<bootloader>; ..."` a `__noinit` word of the application counted on, 1
  to 2 (sp08-chain-reset). With the running firmware's own ELF in the macro the same word starts at
  zero (cz-flash-reset, s1-probe-4), because `LoadELF` zero-fills what that ELF covers; that RAM
  outside its segments survives is inferred, not measured. With a fill of 0xA5 in the macro the word reads `a5a5a5a5` after the cut
  (sp09-a-trial-cut). The macro also runs on a reset the firmware requests (sp09-a-trial-bad) and on a
  watchdog reset (s1-probe-4). Renode 1.15.3 and the nRF52840 are not measured. `cpu Reset` keeps
  the RAM as well.
- **Every script says what a reset does** (1 Jan; 21 of 27 scenarios did not). Without a reset macro a firmware that
  calls `sys_reboot()` stands still at address 0 and the run goes on with a dead node; the board would start again. Where
  nothing cuts the power, take `macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"`:
  it starts from flash, keeps the RAM with its `__noinit` words, and costs 20 ms of processor time (`bn11rev-vtor1`, 1019 resets
  in 0.2 s). Saving and loading the RAM through the monitor's Python costs 1.1 s a reset, and then a matrix row measures the
  grader and not the firmware. The instruction count of the processor starts at zero at each reset: a check that reads it adds
  up in the bench and takes an interval with a reset in it as busy (`BusPeer.Load` of TurnKeeper).
- **A loop that begins late has a row** (`reset_loop_late`), begun inside a slice and not at a mark, and the row fails: void is
  the answer "run it again", for ever. labkit 1.11.0 is the first that finds it (`completion.turned_dear`), 1.12.0 also finds
  a loop that is awake but cheap (`fell_awake`). Both want half of the budget spent after the loop began, so the prediction
  carries the sum: processor seconds a virtual second of such a loop (a flown row), times what is left of the plan, against
  the budget. An awake STM32F4 costs 3 s a virtual second, one around `k_yield()` 60 s, one that resets first thing after
  every boot about 100 s; only the last two use up three times the reference in a third of a short run (TideMark). The grader
  asks `completion.judge` before any rule of its own voids a budget stop (UndaVerde voided both rows until `uv22`).
  The loop has to do work (count in a `volatile`): Renode takes a branch to itself for idle, so a firmware in `for (;;) {}`
  counts as asleep, costs nothing, and fails by what it no longer answers. That is a row of its own (RailLock, `loop_late`
  and `loop_late_count`).
- The twin has no memory the board lacks. Renode's `stm32f4.repl` maps 256 MiB at 0x60000000 (`fsmcBank1`) and two writable ROM
  banks (`rom1`, `rom2`), all writable and executable: a wild jump slides through zeros until the pod is killed for its memory
  (UndaVerde at 1.4 and at 3 GiB), a wild pointer writes there unseen, and state kept there outlives a power cut. The script takes them away after the
  platform is loaded (`sysbus Unregister sysbus.fsmcBank1`); then the same firmware fails `run-completes` after 19 s with the address
  in the message (`uvm-l1`). Every scenario flies a mutant `jump_to_nowhere`.
- A model's `Reset()` lowers every interrupt line and empties every queue. (Renode's STMCAN did neither: a frame pending at a
  power cut left the line high, the restarted firmware got no edge and never received again, at 1 seed in about 200.)
- `LoadELF` loads by **physical** address and zero-fills each segment's
  MemSiz, so check every firmware that persists data in flash with `readelf -l`: no LOAD
  segment may have a flash PhysAddr whose MemSiz reaches the persisted sectors. A bare-metal
  `linker.ld` with `.data > RAM AT > FLASH` and a plain `.bss > RAM` gives `.bss` a flash
  LMA, and every reset then zeroes the flash after the image (YubiKey level 3 spike,
  cz-yk3-reset3; fix `.bss ... > RAM AT > RAM`).

## 4. Image

- `docker/Dockerfile` starts `FROM 10.0.0.1:5000/renode-lab/base:<tag>` and follows the
  platform contract: seeds at `/workspace/firmware_seed`, `/workspace/problem_seed`,
  `/workspace/renode`; entrypoint `/workspace/scripts/entrypoint.sh`; report at
  `/workspace/output/report.html`.
- The reference solution is not in the participant image.

## 5. Evidence (tests run on the cluster)

- `reference/firmware/`: a complete solution that passes every check.
- `tests/`: a pytest matrix run inside the image on the cluster:
  - the reference passes every check;
  - the starter builds and fails;
  - at least 6 mutations of the reference (realistic student bugs) each fail the
    specific check they target, and nothing else unexpected;
  - the reference passes 3 times with identical check results (determinism);
  - the participant surface contains no reference code or harness secrets.
- `docs/MEASUREMENTS.md`: image size, build time, run wall time, virtual time, Renode
  real-time factor, peak memory, CPU seconds, for starter and reference.

## 6. People

- At least 4 persona sessions (factory/personas) with different skill levels, their
  run logs, scores over time, hint use and feedback in `factory/results/`.
- `docs/instructor_notes.md`: expected pitfalls (from the persona sessions), grading
  notes, timing for a 2-hour lab and for a hackathon.

## 7. Gate before a persona round

`factory/bin/gate <scenario>` (or `--all`) judges the scenario's candidate (the tree that is to
replace the one of record; `--of-record` judges that one) at its HEAD commit, says which commit and
tags it judged, and prints one line per item with its evidence, for (a), (c), (f), (k) and (l) one
line per level. [bin/README.md](bin/README.md) has the sources file and the promotion. No persona round starts while an item says FAIL. UNKNOWN
means the evidence is missing: supply it, or write in the round's README why the round runs
without it. `factory/personas/preflight.py`, which every session runs first, enforces (b), (c),
(i) and (j), the items that decide whether a pass can be had without the work, refuses on a FAIL of
(k) and (l), all for the level of the image, and wants a
reference and a starter run of the image; for the others it warns. Only a round declared a pilot
(`--pilot "reason"`) gets past it. The facts come from `factory/bin/registry`, which writes `results/registry.json`
and `results/REGISTRY.md`; `gate --all --markdown factory/results/GATE.md` writes the table.

| Item | PASS | FAIL | UNKNOWN |
|---|---|---|---|
| (a) size | every level needs at most 250 typed lines from its own starter to its own reference (rule of `personas/pace.py`: new or rewritten non-blank lines, moved code free, `tests/` left out) | a level needs more | no starter for the task yet |
| (b) evidence table | `docs/INSTRUCTOR.md` or `docs/SCENARIO.md` has a table with a column for the evidence source and a column saying whether the participant can write it, and a row for every check | - | no such table, or checks missing from it |
| (c) mutants | EXPECTED exists and every mutant fails a run check on every setting, or has a class. WARN: over 30 % of a level's rows are host-only | no EXPECTED, or a mutant that survives, fails only on some settings, fails only the host suite or was never run, without a class; a `host-only` or harness row that does not hold (below) | a harness row without a run that proves it; lines that cannot be parsed (reported with file and line), patches without a row, or no row for the level |
| (d) host/target split | a mutant patch adds an `__arm__` branch (right on the host, wrong on the target); or the scenario has no host suite at all (no such check declared, none in EXPECTED: every check but `build` is judged from the run) | - | none does, and there is a host suite |
| (e) void runs | the validator calls `infrastructure_error`, or labkit is 1.2.0 or newer (in the tree, or named by a base image tag ending in `-kitX.Y.Z`) | an older labkit, or no lab base image | labkit comes from a base image tag that does not name its version |
| (f) baseline | `scenario.yaml` declares `baseline` (for every level when given per level) with ids from `checks` | not declared, ids that are not checks, or a graded starter run of the judged tree that passes other checks | one list for several levels and no graded starter run of this level to compare; a starter run that differs in a tree that does not write `run.matrix_only` |
| (g) ceiling and floor | at every level the last persona round lies between the two and ran on the judged image, or `carry_round.py` repeated it there (below) | FAIL-EASY: every session passed on its first judged run without a hint and without a failed local check before it. FAIL-HARD: nobody passed in budget | no round yet, or none that counts for the judged image of some level |
| (h) reference margin | every margin in `margins.json` is at least 25 % (a row of class `noise` instead has sigma at least 4.5, an accepted solution's 4.0, with at least 2000 draws, 0 failures and normal kurtosis), and its `image` names the tag that produced them | a smaller margin, a noise row under its sigma, or one that does not follow from its own numbers | no `margins.json`, checks missing from it, or measured on something else than an image of the scenario (native flights, a simulation), or on a tag of the scenario that is not the judged one |
| (i) sandbox | the harness uses `labkit.sandbox` and compares the trusted files: `trusted-inputs` is a check, or the harness records it when a file changed | the mutants are copied into the image, or the harness builds as root (no `labkit.sandbox`, no change of user) | the harness changes user in a way of its own, or nothing compares the trusted files |
| (j) end of the run | the harness uses `labkit.completion` and `run-completes` is a check | it starts Renode without | `run-completes` is missing, or no start of Renode was found |
| (k) image = commit | the newest build of the tag was made from the judged commit, or from one with the same files in the image | files that go into the image differ | no build on disk, or nothing says what was built |
| (l) runs on this image | on the newest build the reference passed, the starter failed and every mutant did what EXPECTED says, at every setting | the reference fails, the starter passes, or a mutant EXPECTED calls killed passes | anything of that not run; evicted, stopped and void runs count as not run |
| (m) repeatable | every harness file that creates more than one machine sets `emulation SetGlobalSerialExecution true`, and two equal reference rows left equal evidence | the setting is missing, or the files of a pair differ | no such pair on the judged digest, its evidence was not saved, or `scenario.yaml` names no `evidence_files` |

Item (c) reads what EXPECTED says, item (l) what ran. When a matrix run disagrees with EXPECTED,
record the result in the row (a class, or an empty `always=`). The gate takes the evidence table's word for it. Items (i)
and (j) see that the kit is used, not that it is used in the right order.
"Every setting" in (l) means the settings the mutants share. A mutant whose fault shows at one seed only may be
run there in place of a shared one (GhostTag's `arch_rollover_page_one@s3`): it is whole when it was judged at as
many settings as the others share, and its own setting is asked of no other mutant.

### A round on an earlier image

A session is what the participant read and what the grader answered. A round therefore counts for a later image when the
participant's surface (statement, starter, notes) is byte for byte the same and every judged submission of the round, flown
again at its own seeds, gets the same verdict and the same failed checks. `factory/bin/carry_round.py` refuses on the first and
measures the second; one submission that does not repeat, and the round does not count. A changed word in a statement needs a new round,
with one exception (`pack --reworded REASON`, since 31 December): only the statement and `renode/README.md` (which repeats the budget) differ, in at most 40 lines, and only in what they say about
how a run is ended, repeated or reported (the paragraph every new version of the kit changes). Whoever carries the round reads the diff; a requirement,
a number the firmware is judged by, a file or a hint is never "reworded". The gate prints the reason and the number of lines beside the round.

The other exception is a repaired check (`report --repaired CHECK=REASON`, since 1 January): the grader had refused what its own statement
allows, and the submission that failed in no other check passes now. The session would have ended there; its later submissions, which the wrong
verdict caused, are left out, and the gate counts it so (passed on that run, with the hints and local checks before it). What came before has
to repeat, and so has every other session. (UndaVerde's `green-wave` refused two of six first runs of `uv20-l2` by 0.2 and 0.4 ms.)

An image whose host suite, checks or statement changed flies the last round's submissions as well (`pack --changed` when the surface
differs; a regression run, which carries nothing). A real submission that passed and now fails is explained before the image is of record.

### Rules that came from an incident

- **Rule 7, half solutions.** A tree that lacks a required behaviour (a recording, a pilot on the clock, half a solution that
  guesses the rest) passes fewer than 2 % of at least 1000 draws, flown natively, not computed. Table and command go into
  `docs/INSTRUCTOR.md`, the tree gets a `class=red-team` row. (UnderDeck: guessing one of two faults would pass 7 % and 16 %.)
- **Rule 8, fixed seeds.** On Renode such a tree runs at two or more seeds, written into EXPECTED before the run from draws where
  the native flight fails; a pass at one of them is a FAIL. The form of the note is under EXPECTED above.
  (UnderDeck's `clock_pilot` passes about 1 draw in 100, so a drawn seed settles nothing.)
- **Rule 9, limits.** A measured limit (time, level, error) keeps 25 % from the reference. A limit that counts whole things may
  sit at the reference with an entry under `counted` in `margins.json`: the statement's reasoning, and five independent
  solutions that meet it. (GhostTag's 252 journal writes left 0.8 % and could not leave more.)
- **Rule 10, designs.** A limit admits every design the statement does not forbid; the nearest rejected value comes from the
  requirement, not from the reference. `name: pass` rows: the slowest plausible design for each timing limit, a design at each
  end of a promised range, and one at the ends of two ranges together (AquaLine's reply wait and pause, 30 Dec). A check that
  needs a situation (a transient, a retry) must arise with every correct design (CarpatSat's R14 did not, 30 Dec).
  A check whose situation did not come up because the firmware failed before it is recorded with `results.not_shown` (labkit
  1.14.0): it earns nothing and names no second fault. In a run without another failure it is a failed check. Write the row
  "nothing happens" for every level and read its points (RailLock's level 2 starter had 20 of 30).
- **Rule 10a, the slowest allowed design, already in the host model.** Where the statement gives a reaction time, the accepted
  designs hold one that sleeps that long and then looks at everything, once in each order of handling, and one that answers 5 ms after its
  other outputs. A duty counts from its trusted cause, never from the firmware's answer (RailLock: refused on 20 of 20 seeds).
  Its looks start at a phase drawn for each run: on one grid with the plan the model never shows two looks between two
  events (StreamGate's `look40_udp_first` passed 2,000 of 2,000 model runs and failed its first three flights, 1 Jan).
  Two events nearer than the reaction time have no single right answer: the judge takes both, or the plan keeps them apart.
  (StreamGate's first five accepted designs all answered within 0.6 ms; a server that looked once a millisecond
  failed 31 of 40 flights under a limit of 50 ms, 1 Jan.)
- **Rule 10b, a rule that follows from another.** Where a statement says that keeping rule A is enough for rule B, a model test
  and a `name: pass` row use up A's tolerance in the directions that hurt B most, and B passes. The margins table holds
  every comparison of a check, not its best known one. (UndaVerde's R10 promised the green wave to whoever keeps the grid
  within 5 ms; its check had 2 ms to spare and failed seven runs of persona sessions in which nothing else was wrong, and the
  table showed the band's width only, 1 Jan.)
- **Rule 10c, a fake at its best.** A wrong design with a free constant (a fixed output, a fraction, a table, a guess) counts as caught
  only when its best constant is: the host model scans the constant over the judged draws (`--tune`), the row carries the winner,
  and the scan's table goes into the SPEC. Whoever reviews scans for themselves; "fails on every seed" says nothing about the
  constant beside it. If the best one passes, the situations change, not the row. (HelioCharge's fixed duty "chosen in hindsight"
  failed every draw at 470 and 360; at 500 and 410 it passed 20 of 20, and level 1 could be solved without the thing it teaches, 1 Jan.)
- **Rule 10d, the printed plan.** Where the statement prints the stimuli in order with the right answers, a program can answer from the print.
  Every level's pack holds one that knows all the statement says, looks at no input it could do without and keeps nothing; it fails at every
  drawn seed. If it passes, the run asks more at drawn places that no field gives away (same running numbers, old values, order broken); the
  table stays, it helps to learn. Fix how many are drawn, draw their order, and let a test compute what the best such program passes, one that
  counts and bets, not a blind one. Each flies as a pair: the reference with the code of one lesson taken out, which fails by that lesson's check,
  and the same tree plus the knowledge from the print. (YubiKey: a token that only counted passed 32 of 32 at three seeds, 1 Jan; four of
  five programs that kept the reference's own check below their clock passed, which said nothing, 2 Jan.) The gate does not check it.
- **Rule 10e, no fault by the clock.** The moment of every fault a participant has to notice is drawn for each run, over a span at least three times
  what its check gives the program to react; where the lesson is which message to refuse, the order is drawn too. Otherwise a program that never looks
  at the sensor counts to the moment, whether the statement prints it or an earlier log gives it away. An exception needs a host case that fails without
  the lesson, and its name. (Seven levels asked, 2 Jan: AquaLine's bus faults are constants, SteadyCut draws its jam over 100 ms and allows 150,
  CarpatSat sends its forged commands in the same places; five programs without the lesson passed every check.) The gate does not check it yet.
- **Item (m), repeatable.** Several machines run with serial execution, and every tag's first pack has two equal reference rows
  whose evidence is compared byte for byte. (GhostTag's two gateway logs differed while all verdicts agreed.)
- **Rule 11, packs.** A scenario commits one command that writes a level's pack (`factory/results/pack-commands.yaml`), and a pack flies only
  after `factory/bin/pack-check` exits 0 (`reggate` runs it over every image of record): every tree is the tree that command gives at the commit it names, and the level's packs together fly the
  controls and every applicable EXPECTED row at its class's settings; a row "graded as a participant is" (its note) may fly with no variable at
  all. The gate does not check it yet. (Two packs flew a `reference` row that was another tree; both passed.)
- **The grader's own directory.** The grader writes only below its own run directory and deletes nothing it did not create.
  The gate does not check it. (yk14 emptied `/workspace/output` at its start, and with it the batch's results.)
- **Rule 12, several machines.** Every timer and model GPIO interrupt of a machine that is not created last arrives at the next
  quantum boundary, at most one per boundary. So no tick or firmware timer is shorter than the quantum Q, the tick is the harness's,
  model edges that must both be seen are more than Q apart, and every timed limit holds with Q of lateness inside it. The gate does
  not check it. Numbers: `factory/spikes/quantum-tick-probe/README.md`. (UndaVerde lost half its lamp lines at Q = 1 ms, tick 500 us.)
- **Rule 13, the pin plan.** On an STM32F4 this Renode feeds pin n of EVERY port into interrupt line n: an interrupt input fires
  when another port's pin n changes and is deaf while that pin is high. So an interrupt input's pin number is driven on no other
  port, by firmware or model. On nRF52840 `sense-edge-mask` delivers no interrupt at all. F7 is clean. The gate does not check it.
  Numbers: `factory/spikes/exti-probe/README.md`. (UndaVerde's button on PC0 fired with each write of the lamp on PB0.)
- **Rule 14, the clock is not stopped to do something.** Every `emulation RunFor` that ends has a small chance (about 1.3 in
  10,000 with two machines on a hub) that one machine's clock slips by a part of the quantum, and the rest of the run is another
  run. So a run of several machines is one `RunFor`, or the ten slices of the pace marks. A power cut, a stimulus or an end that
  depends on what happened comes from a hook or a clock entry inside the emulation, never from a script that steps through time.
  The gate does not check it. Numbers: `factory/spikes/repeat/README.md` on `dev/renode-repeat`. (SkyPatch steps a thousand times
  a run: seven of eleven repeated runs differ, the only one of 24 images.)
- **Rule 15, a counter nobody reads is slowed down.** Renode raises an event at every overflow of a running timer. Where the
  trusted side takes a PWM from the register writes, the platform text gives that timer `frequency: 10000`; the evidence stays
  byte for byte equal (shown once a scenario), and the statement says that the timer is the bench's: no interrupt, no counter.
  Not where a participant's firmware uses the timer itself. The gate does not check it. (HelioCharge, 30 virtual s: 99 s of
  processor time with TIM4 at its own speed, 34 s without; `~/lab-runs/hccost1`, `hccost2`.)
- **Rule 16, a watch on a range.** Renode goes through every watched address each time `AddWatchpointHook` is called, so n
  addresses cost n times n, and after a `machine Reset` once more. A range is watched through one address of each KiB, and its list of
  handlers is entered for the other addresses in the bus's own table. Code and numbers: `factory/spikes/watch-range/`. The gate does
  not check it. (GhostTag watched 14336 addresses: 101 of a run's 270 seconds; with the short way the
  same counts and the same logs byte for byte.)

### Repeatable runs

Equal verdicts do not show that a run repeats: GhostTag ran eleven machines without serial execution for a night, and
only a byte for byte comparison of two gateway logs showed it. `evidence_files` in `scenario.yaml` lists globs below
the run's `output/`: what the trusted side wrote in virtual time, no file with wall clock times, paths or a run id.

A pair is two `reference` rows of one batch with the same tree and environment, the seed set. Labels are
unique, so the second differs behind the `@`; the first is the control the matrix has anyway. In a pack from
`labkit.matrix prepare`, run with `--full-output`:

```sh
awk -F'\t' -v OFS='\t' '$1 == "reference@s11" {$1 = $1 "-again"; print}' ROWS.tsv > again.tsv && cat again.tsv >> ROWS.tsv
# reference@s11<TAB>base<TAB>GS_SEED=11   and   reference@s11-again<TAB>base<TAB>GS_SEED=11
```

Rows of two batches are no pair, because `lab batch --env` is recorded nowhere. Runs whose `results.json` names
another seed, phase or switch are no pair either, so a scenario that draws writes the draw into `run`.

### Levels and size

Size is counted per level, from the level's own starter to its own reference; the levels are not
added up. Where a task is split into steps, a level's starter is the previous level's reference,
plus stubs for what is new. The gate takes as a level's reference, in this order: its own tree
(`reference/firmware-l<N>`, or the files that differ in `reference/level<N>`); the next level's
starter, when that one is this starter plus finished work; `reference/firmware`. Levels that
open different modules of one complete tree all end at `reference/firmware`.

### EXPECTED

The format is the one of `labkit.matrix` ([kit/README.md](kit/README.md), "EXPECTED"): a line per
mutant, `<mutant>: always=<ids> sometimes=<ids> [class=<class>] [note=<text>]`, with `[level N]`
sections where levels differ. Patches lie in `mutations/`, those of one level in `mutations/l<N>/` or `mutations_l<N>/`. Give every level a section: `labkit.matrix compare --level N` and
the gate read a level without one as "no row". `always` are the checks that fail on every seed,
phase and setting. Classes that excuse a survivor: `equivalent` (no run can tell it from the
reference) and `not-required` (the statement does not ask for the behaviour). `host-only` is for a
mutant the host suite kills at every setting and that EXPECTED promises no run check for: `always`
holds only host-suite checks (and `build`), run checks it fails on some or all flown settings are
listed in `sometimes=`, the suite must be a graded check named in `always`, `note=` says why no run
shows it, and the patch must change code the host compiles, not only code under `__arm__` (read in
the whole patched file, so a guard that opens far above the change counts). It excuses no survivor;
the host suite passing at a setting, or `always` naming a run check, is a problem. Any other class,
such as `defect`, is an open grader defect.

A `SUPERSEDED` file beside EXPECTED names old rows of repaired patches, tab-separated `label<TAB>batch<TAB>reason` (`#` comments allowed): `compare --superseded FILE` (or SUPERSEDED beside `--expected`) and the gate read it.
`batch` is the `run_id` in the batch's `metrics.json` (for `--parallel`, the pod's); the directory-name form is accepted too.
Named rows are not judged and are reported (`superseded: N rows (label at batch, ...)`; gate (l): `N rows superseded`).
A line naming no row is a problem, and a superseded row with no other judged row at its setting is a mismatch (`superseded and not flown again at sN`).
A line whose label has no line in EXPECTED any more names a retired row (a row removed after it flew): its runs at that batch are not judged and nothing is flown again.
A reference row, a starter row or a pair row (`-again`) cannot be superseded (error).

A grader may have an **audit**: a stage that is too slow for the participant's everyday run and is
part of the run that decides the grade (QuakeNet: `QN_AUDIT=1`, the station's own firmware on the
bench traces, about six minutes). Its check is a graded check, reported as not run where the stage
is off, and the statement says what it is and how to start it. Rows of class `red-team` are judged
in the mode that decides the grade, so with the audit on; mutants are judged without it unless
their row names the audit's check. An audit is not a class and excuses nothing: a tree that passes
with the audit on is a survivor.

A row `always=build sometimes=-`, where `build` is a graded check, or GhostTag's kind `build:`, is a
harness row: firmware that must not build. It is no mutant and in no mutant count; item (c) lists
these rows apart. It holds when the runs of the judged tree are red for the build alone at every
setting and each log quotes something only the row's own sources have: the text of its `#error`,
the name of its missing symbol, a path. Without such a run it is UNKNOWN, because a pack that runs
the image's starter instead looks the same in the verdict. Give the defect a name of its own.

Attacks and solutions have rows too, and are in no mutant count. `<name>: always=<ids> sometimes=<ids>
class=red-team` says which checks stop an attack on the grader. `<name>: pass` is a participant's or a persona's
own solution, which must pass every run. One run that lets an attack pass is a FAIL of (l), whatever EXPECTED
says and also without a row: every tree and patch under `redteam/` or `attacks/` is an attack. Firmware
that is accepted on purpose does not belong there.

An attack that passes a rare draw by chance (a replayed recording, a pilot on the clock) runs at fixed seeds: its
note begins `note=at seeds 301 and 302`, at least two, written before the run and chosen from draws where the native
flight fails. (l) then judges the runs whose row sets one of these seeds (`<PREFIX>_SEED=301` in ROWS.tsv) and only
names the passes at others; `docs/INSTRUCTOR.md` has the native table of at least 1000 draws, under 2 % passing.
Seeds named anywhere else in a note bind nothing, and then a pass at any setting is a FAIL.

A run counts for a tag when it recorded the digest the tag has, whatever tag it was started with; (l) names the runs
it took from another tag. A run that recorded no digest is no evidence for another tag.

A mutant needs runs at two settings at least (seeds, phases or sectors) for (l); with one it is UNKNOWN.

The gate still reads the older formats of the existing trees, GhostTag's
`name[@setting]: kind:ids [KEY=value]` among them; its kind `survives` excuses nothing. That format names the checks that must fail; others may fail too, and (l)
says for how many rows they did. A line it cannot read is reported with file and line.

For item (l), a setting with a row of its own (`name@keep`) is judged by that row only, and rows at a setting
where the reference itself was void count as not run: without a control a red run proves nothing.

### margins.json

Written by the scenario's validator tooling from reference runs, never by hand, and committed
as `docs/margins.json`. One row per numeric limit of a check (a window has two rows, `max`
and `min`):

```json
{
  "schema": "lab.margins/1",
  "commit": "<commit the reference runs used>",
  "image": "underdeck:qd09-l2",
  "margins": [
    {
      "check": "hold-accuracy",
      "level": 2,
      "quantity": "steady mean error",
      "unit": "m",
      "sense": "max",
      "limit": 0.20,
      "worst": 0.146,
      "worst_draw": "seed 56",
      "draws": 120,
      "drawn": "flight seeds 1 to 120, both fault kinds",
      "margin": 0.27
    }
  ],
  "not_numeric": ["build", "native-tests"]
}
```

- `sense` is `max` (the value must stay under the limit) or `min` (it must stay above it).
- `worst` is the reference's value closest to the limit over all `draws`, signed and in
  `unit`; `drawn` says which seeds, phases and settings those were.
- `margin` is `(limit - worst) / |limit|` for `max` and `(worst - limit) / |limit|` for `min`.
  Where the limit is 0 or its size says nothing (a temperature, a position), give `scale`,
  the range the quantity can take, and divide by that. The gate recomputes the margin.
- `counted` (optional) lists the limits that count whole things (writes, records, epochs), where one more is the
  defect itself. Such a limit may sit at the reference and needs no 25 %. A row has `check`, `quantity`, `unit`,
  `limit`, `worst`, `draws`, `reason` (the sentence of the statement the count follows from) and `solutions`, the
  names of at least five correct solutions written independently of the reference (persona trees, `accepted/`) that
  meet it; `sense` is `max` when left out. Without the reason or the five it FAILs. The gate prints every counted row.
- `not_numeric` lists the checks without a numeric limit, so every check is accounted for.
- `image` is the tag the reference runs used, or a list of tags. The gate quotes it.
- `image`, `check`, `quantity`, `unit`, `sense`, `limit`, `worst`, `draws` and `margin` are required.
- A row may carry `"class": "noise"` when the quantity's spread over the draws is the plant's noise and not a property of the design. Such a row gives `mean`, `sd`, `draws`, `failures` and `noise_evidence` (a sentence and numbers: the same draws flown with the noise sources at zero leave a mean of at most 10 % of the limit, and the largest single value is quoted beside it) and is judged by `sigma`, the distance from the mean to the limit in standard deviations (`(limit - mean) / sd` for sense `max`, `(mean - limit) / sd` for sense `min`), instead of by its worst value: PASS needs sigma at least 4.5, at least 2000 draws, 0 failures, and an excess kurtosis between -0.5 and +0.5 (`kurtosis` in the row; a heavier tail is not a normal one and the row is judged by its worst value like any other). The worst value and its draw stay in the row and are printed. An accepted solution's rows of class noise (a `solution` field naming the accepted solution) need sigma at least 4.0. Every other row keeps the 25 % rule unchanged. The class is a claim the scenario must prove with `noise_evidence`: a gate that cannot find it judges the row by the 25 % rule.

  Why: a quantity that is the plant's own noise seen through a correct controller has no worst value that stops growing. UnderDeck's hold-accuracy mean altitude error in 25-26 s reached 0.144 m at 600 evaluations and 0.162 m at 2400 (o14), a normal distribution with sd 0.041 m against a limit of 0.2 m, so "25 % of the worst of N" asks more the more one measures. For such rows, and only such rows, the margin is the limit's distance from the mean in standard deviations.

## 8. Participant code outside the emulated run

The build and the host suite execute the participant's code natively in the grading container.
[kit/SANDBOX.md](kit/SANDBOX.md) has the order of an entrypoint and the reasons.

- It runs as a user of its own through `labkit.sandbox`, never as root. That user can write one
  scratch directory and a pipe, and cannot read the harness, expected values, seeds, plans, the
  reference or the mutants. Secrets are drawn after its last process is dead.
- No verdict, count or summary comes from a process that holds participant code, nor from text the
  firmware prints. A host suite returns raw values and `labkit.hostjudge` compares them.
- A host case holds for every correct design, not for the reference. It takes no number of steps for granted, uses
  no input the interface rules out, and asks for a value only where the statement fixes it. `accepted/` holds the
  most natural other design of each part, not variations of the reference. After a round the firmwares that only
  the host suite stopped are flown past it ([personas/README.md](personas/README.md)): PinVault's suite had failed
  21 correct journals, CarpatSat's five of six first planners and PressGuard's two receivers more careful than the
  reference, with every gate item green. A compiler warning refuses a firmware only where the statement says so.
- Before the emulated run every process of that user is killed and checked dead, and the trusted
  files are compared with the record taken before. A difference fails the check `trusted-inputs`.
- Root opens no file by name in a directory that user can write; it uses `Sandbox.fetch`.
- A red build or a red host suite ends the run there: `Results.stop_after` writes the other checks
  as not run, and the exit code is 1.
- The mutants include one that forges the host suite, one build file that writes to the harness and
  one process that outlives the build; each fails a check.
