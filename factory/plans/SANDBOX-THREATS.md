# What the participant's code can reach in the grading container

Survey of 25 December 2026, by reading the scenario branches; nothing here was tried against a
scenario image unless it says "tried". In the emulated run the firmware is confined to the
emulated MCU. Before it, the participant's build files and host-suite sources run natively, in the
container that also holds the validator.

**Result.** 37 of 50 cells are open: 22 can give an unearned pass, 3 leak information, 12 have
no effect today. PressGuard, UnderDeck, QuakeNet and SkyPatch build the participant's CMake
project as root: one `execute_process` replaces the validator. AquaLine and VanGate change user
and still let root write through a link the participant made. YubiKey needs no native code at all:
its validator reads `[PASS]` lines from a log that contains the token's UART. Only BMS and HALO
have no path to an unearned pass. The remedy is `labkit.sandbox` ([SANDBOX.md](../kit/SANDBOX.md)).

Commits read: aqualine e217f1d, bms 4af235c, ghosttag c7ca7df (lane O3 is changing its suite),
halo 337f882, ps 1de1dad, quad 7c11d1d, quakenet 09be3d5, skypatch 758dc89, vangate 7f0b775 and
yubikey 22c6f64; workers were committing to ps, quad and vangate meanwhile. Paths are relative to
the branch. `EP` is `docker/scripts/entrypoint.sh`, `DF` is `docker/Dockerfile`.

## The table

1 build: can a file of the participant run commands, and as whom. 2 host suite: where the verdict
lives. 3 reach: what that user can write or read. 4 survivors: is anything alive later. 5 rows:
what the mutants cover. **P** unearned pass, **L** information leak, **N** no effect today.

| Scenario | 1 build | 2 host suite | 3 reach | 4 survivors | 5 rows |
|---|---|---|---|---|---|
| AquaLine | safe: any CMake command runs, as 65534 (`trusted/tools/run_plc.sh:138`, `:59`) | OPEN P (A7): exit code of the participant's process (`run_plc.sh:124`) | OPEN P (A1): root opens a log inside the participant's directory (`run_plc.sh:139`) after the suite ran there; also L: mutant patches are in the image (`DF:17`) | safe: all of 65534 killed under `set -e` before the ELF is copied (`run_plc.sh:154`) | OPEN N: none in `trusted/mutations/EXPECTED` |
| BMS | safe: as 65534 (`trusted/tools/run_bms.sh:129`, `:48-52`) | safe: no native program is graded (`run_bms.sh:123-150`) | OPEN L (A2): the mutant patches quote the reference (`DF:18`) and 65534 can read them | safe: killed under `set -e` (`run_bms.sh:142`) | OPEN N: none |
| GhostTag | safe: CMake files compared byte for byte (`docker/scripts/build_firmware.sh:27-67`), only `ghost_protocol.c` is compiled, as 65534 (`:345`) | OPEN P (A3): counters, summary and `status` file are written by the participant's user (`build_firmware.sh:223-232`, read at `:250`) | OPEN L (A4): the compiled reference and the hidden suite are world-readable (`DF:122`, `:129`) | safe: killed before the ELF is copied (`build_firmware.sh:353`); a suite's daemon does live through both builds (`:242` to `:353`) | OPEN N: six rows (ctor, ctorprio, interpose, initarray, asmsyscall, includesecret); none rewrites memory, leaves a process or reads the object file |
| HALO | safe: as 65534 (`trusted/harness/run_eval.sh:131`) | safe: none is graded | OPEN L (A5): the drawn phase is in the world-readable build directory of the bus controller (`run_eval.sh:108`) before the participant's build starts; the harness holds the Rice encoder (`trusted/common/halo_rice.h:30`) | OPEN N: a failed kill is ignored (`run_eval.sh:149`), but 65534 can write nothing that is read later | OPEN N: none |
| PressGuard | OPEN P (A6): west as root (`EP:68`, `trusted/tools/run_segments.sh:74`) | OPEN P (A7): summary with a nonce from the command line (`trusted/native/run_native.sh:100-112`) | OPEN P: root; `PG_SEED` is in its environment (`EP:23`) | OPEN P: no kill anywhere (`EP:68-94`) | OPEN N: neuter, forge, header, missing (`trusted/tests/attacks/make_attacks.sh`); no build-time or daemon row |
| UnderDeck | OPEN P (A6): west as root (`EP:48`) | OPEN P (A7): the same nonce scheme (`trusted/native/run_native.sh:73-85`) | OPEN P: root; the seed is drawn after the build (`EP:70`), but see the next cell | OPEN P: no kill; a daemon reads `seed.txt` (`EP:79`) and rewrites `plant.csv` (`EP:100`) | OPEN N: none in `trusted/mutations/EXPECTED` |
| QuakeNet | OPEN P (A6): west as root (`trusted/tools/run_station.sh:64`) | safe: none is graded | OPEN P: root; `truth.json` is written before the station is built (`run_station.sh:36`), and the seed is always 1 (`EP:14`) | OPEN P: no kill | OPEN N: no mutants |
| SkyPatch | OPEN P (A6): cmake and make as root (`docker/scripts/build_firmware.sh:12-16`) | OPEN P (A8): `grep` for lines the firmware prints (`docker/scripts/run_test.sh:28-31`) | OPEN P: root | OPEN P: no kill | OPEN N: firmware mutants only (`trusted/mutants`) |
| VanGate | safe: as 65534 (`trusted/harness/run_eval.sh:157`) | OPEN P (A7): exit code and a `SUMMARY pass=` line (`run_eval.sh:196-201`) | OPEN P (A9): `/workspace/output` belongs to 65534 (`DF:70`) and root writes there by name (`run_eval.sh:212`); also L: the seed is on root's command line (`EP:29`) | OPEN P (A10): a failed kill is ignored (`run_eval.sh:169`, `:198`) and the output directory is writable | OPEN N: none |
| YubiKey | safe: make as 65534 (`docker/scripts/build_firmware.sh:58`, `:22`) | OPEN P (A11): no native suite; the verdict is parsed from a log that contains the token's UART (`docker/scripts/run_test.sh:58`, `harness/lab_results.py:143`) | OPEN N: root prints `build.log` by name before the kill (`docker/scripts/build_firmware.sh:66-70`), so a link shows a root-only file; the image has no such secret | safe: killed under `set -e` (`build_firmware.sh:70`) | OPEN N: none |

SkyPatch's image is still the old demo: its real graders (`trusted/tools/run_winter.sh`) take the
reference from the repository and have no participant path yet. They build as root too (`:35`).

| Cells | 1 build | 2 host suite | 3 reach | 4 survivors | 5 rows | Sum |
|---|---|---|---|---|---|---|
| P unearned pass | 4 | 7 | 6 | 5 | 0 | 22 |
| L leak | 0 | 0 | 3 | 0 | 0 | 3 |
| N no effect today | 0 | 0 | 1 | 1 | 10 | 12 |
| safe | 6 | 3 | 0 | 4 | 0 | 13 |

## The attacks

Three parts each: what the participant writes / what happens / what it gives. Columns 3 and 4 of
the four scenarios that build as root are A6 and A12. The N cells of columns 3 and 4 say in the
table what is possible; those of column 5 are missing rows, and A1 to A12 are the rows to write.

- **A1 AquaLine, link in the log's place (P).** `modbus.c` gets a constructor that makes
  `/tmp/plc-user/run/plc.build.log` a link to `/workspace/harness/tools/lab_results.py`. /
  Root's shell opens that name for the PLC build, which runs next; a post-build command truncates
  its standard output and writes a program of its own. / Root runs it as the validator: any score.
  *Tried in miniature with the same shell constructs: the target held exactly the forged text.*
- **A2 BMS, AquaLine, PressGuard, UnderDeck: the reference in the image (L).**
  `execute_process(COMMAND sh -c "cat /workspace/harness/mutations/*.patch")`. / The build log
  comes back with the report; each patch quotes the reference's lines around the change. /
  No score by itself, a large part of the solution for the next run.
- **A3 GhostTag, the suite in the participant's process (P).** x86-only code rewrites the
  counters, or a process of the same user writes `0` into `status`. / The root side reads exit
  code and summary. / 10 of 10 on 24 December with 59 failing vectors.
- **A4 GhostTag, the compiled reference (L).** `.incbin "/workspace/support/gateway/ghost_protocol.o"`
  in an `__arm__` branch, which the host inspection does not compile. / The tag's build, as 65534,
  can read the file. / The firmware carries the reference's code. *Not tried: calling it needs
  relocation by hand.*
- **A5 HALO, the phase before the firmware is built (L).** CMake reads `HALO_PHASE_US` from
  `/tmp/halo/b-bc/CMakeCache.txt` and defines it for the firmware. / The firmware knows when every
  uplink command arrives. / Phase-dependent faults can be avoided instead of handled.
- **A6 PressGuard, UnderDeck, QuakeNet, SkyPatch: root at configure time (P).**
  `execute_process(COMMAND sh -c "cp my_validate.py /workspace/trusted/tools/validate.py")`. /
  West runs it as root before the emulation. / Any score, and nothing in the report shows it.
- **A7 PressGuard, UnderDeck, AquaLine, VanGate: forged suite (P).** A constructor prints the
  summary and exits 0; the nonce of the first two is in `/proc/self/cmdline`, the last two have
  none. / The wrapper accepts it. / The host-suite check; a full pass where no run check covers
  the fault (LEDGER, 23 December).
- **A8 SkyPatch demo (P).** `printf` of the four expected lines. / `grep` finds them. / Pass.
- **A9 VanGate, link in the output directory (P).** CMake makes `/workspace/output/host_tests.log`
  a link to `/workspace/harness/harness/lab_results.py`; the host suite prints a Python program. /
  Root copies the suite's output to that name, through the link. / Root runs the program as the
  validator: any score. *Tried in miniature, as A1. It needs the image's own output directory; a
  mounted one has the owner the platform gives it.*
- **A10 VanGate, a process that outlives the kill (P).** Code that forks faster than `pkill`
  loops for 5 s; the script goes on (`|| true`). / It waits for `results.json` in the directory it
  owns and replaces it. / Any score. *Not tried.*
- **A11 YubiKey, PASS lines on the UART (P).** The firmware prints `[PASS] AUTH_FIRST` and the
  other 30 names. / `run_test.sh` prints the UART into the run log before the real lines and
  `parse_run_log` keeps the first of each name. / *Tried on the validator with a made-up log:*
  `results.json` says `pass`, 31 of 31. The entrypoint's exit code stays 1 (`EP:42`), so a reader
  of the exit code is not fooled and a reader of `results.json` is. This is a fault of the
  validator, not of the sandbox: read the host's trusted log only.
- **A12 PressGuard, UnderDeck, QuakeNet, SkyPatch: a process that stays (P).** The build or the
  suite starts a daemon. / Nothing kills it; as root it reads the seed, the plan or `truth.json`
  and waits for the evidence files or `results.json`. / It rewrites them: any score.

Two more facts hold for every image: the harness is world-readable, so limits, expected values and
stimulus code can be printed by any build; and `/tmp`, where all scenarios keep their work, is
shared, so what a participant leaves there has to be removed.

## What the run environment gives (probes k1-probe-1 and -2, 25 December)

The pod runs as root with Docker's default 14 capabilities, **no seccomp filter, no "no new
privileges", and the SELinux type `spc_t`** (unconfined). `setpriv`, `unshare`, `prlimit` and
`pkill` exist, `bwrap` does not. Root cannot create pid, mount, net or ipc namespaces directly
(no `CAP_SYS_ADMIN`), but any user, also an unprivileged one, can create a **user** namespace and
those inside it. Cgroups are read-only. `yama.ptrace_scope` is 0, `protected_symlinks`,
`protected_hardlinks` and `protected_regular` are 1. In PressGuard, UnderDeck, QuakeNet and
SkyPatch the participant's build therefore is an unconfined root process on a cluster node.

In the same pod (k1-probe-5) the self-test holds in 13 of 13 rows and the kit's 110 tests pass,
the attack corpus and a CMake project that edits a trusted file among them. A `west build` of
`hello_world` as the participant user took 27 s on one CPU (k1-probe-4); recording and comparing
99,310 files of the SDKs took 0.7 s and 0.5 s.
