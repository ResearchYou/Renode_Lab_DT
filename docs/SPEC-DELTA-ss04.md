# ss04: grader and stage (SPEC-DELTA)

| # | Decision | Choice | Why / evidence |
|---|---|---|---|
| S1 | Participant files, given tree | `SUBMITTED` is exactly `src/ss_pure.c`, `src/ss_pure.h`, `src/slidestage.c`; `stage.sh` stages `trusted/given` as `firmware/` without those three and `tests/`. | Brief G1. |
| S2 | Host suite build | `build_producer(... cflags=("-std=gnu11", "-O1", "-Wall"), libs=("-lm",))`, `given=[GIVEN/include/ss.h]`. | The participant's `ss_pure.h` is submitted; `-lm` matches `tests/test_host_designs.py` and the firmware link. This is the one argument beyond CargoLog's call. |
| S3 | Zephyr build | `west build -p always -b stm32f4_disco -d build app`, no `-D` argument at all. | Brief G2 ("no `-D` at all"); the level is a smoke `#define`, not a build symbol. |
| S4 | Planned end fallback | `NORMAL_S = {1: 2.4, 2: 8.8}` from `ss02y` seed-1 reference rows `l1s1_ref`/`l1s1_ref_b` (2400000 us) and `l2s1_ref`/`l2s1_ref_b` (8800000 us). | Brief G3; END's own time wins when present. |
| S5 | End marker and plant path | `grade.py` replaces gen_resc's first `include @` line with `HARNESS/renode/StagePlant.cs` and inserts `labkit.resc.end_marker(NORMAL_S[level])` before `quit`; `gen_resc.script()` itself is byte-for-byte unchanged. `gen_resc` resolves `StagePlant.cs` under `trusted/renode` or, in an image, `harness/renode`. | Brief G2; test `test_gen_resc.py::test_the_staged_script_is_unchanged...`. |
| S6 | Trusted logs for completion | `stage.log`: boot `^0 MODEL slidestage 1 `, stamp `^(\d+) STAMP$` within 0.2 s, end `^\d+ END$`; `renode.log`: `.*STAGE_PLANT_END`; `STAGE PLANT ERROR` in `renode.log` voids first. | Brief G3; follows CargoLog's three `TrustedLog`s of the same shape. |
| S7 | CPU abort | No scenario-specific code: `labkit.completion.judge` blames the firmware and names `0x...` in `run-completes`; tested with a synthetic `cpu_abort`. | Brief G3, labkit 1.8.0. |
| S8 | Output files | `EVIDENCE` lists `stage.log`, `plan.txt`, `run.resc`, `console.log`, `renode.log`, `build.log`, `host_tests.log`; `results.json` `evidence_files` is `["stage.log"]`. | Brief G5. |
| S9 | Seed/limits environment | `SS_FIRMWARE`, `SS_OUT`, `SS_WORK` (default `/tmp/ssgrade`), `SS_LEVEL`, `SS_SEED`, `SS_RUN_ANYWAY`, `SS_WALL_LIMIT_S`, `SS_CPU_BUDGET_S`; wall 900 s both levels, no processor budget unless set. | Brief G4; step 4 measures both. |
| S10 | Build cache | `box.run(["mkdir", "-p", <work>/home/zcache])`, then `XDG_CACHE_HOME=<it>` for `west build`. CargoLog passes `-DUSER_CACHE_DIR`; G2 forbids `-D`. | `ss04-a`, `ss04-b`: without it cmake took `$ZEPHYR_BASE/.cache` and every build failed. |
