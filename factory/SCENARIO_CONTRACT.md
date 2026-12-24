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
- A power cut is `machine Reset` with `macro reset "sysbus LoadELF @<elf>; ..."`: flash is
  kept, RAM is lost. `LoadELF` loads by **physical** address and zero-fills each segment's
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
