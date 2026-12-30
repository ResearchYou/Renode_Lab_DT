# Participant code in the grading container

Building the participant's files and running their host suite executes their code natively, next
to the validator. Repairs to single forgeries left the class open
([survey](../plans/SANDBOX-THREATS.md)). `labkit.sandbox` and `labkit.hostjudge` (1.4.0) close
it with four rules: another user, no verdict from that user, nothing alive afterwards, trusted
files compared.

## The order of an entrypoint

1. **Hide.** In the Dockerfile: `chmod -R go-rwx /workspace/harness` (validator, host-suite cases,
   stimulus) and no `mutations/` in the image. The output and work directories belong to root.
2. **Record** the trusted files: `Manifest.take([...], quick=[SDK, Renode])`.
3. **Trusted builds**, if any are not prebuilt.
4. **Build as the participant user**, through a `Sandbox`. Red: `stop_after("build", CHECKS, out)`.
5. **Host suite**: build the producer, `judge(box, cases)`. Red: `stop_after("host suite", ...)`.
   Steps 4 and 5 stop the run: the emulation does not start, the other checks are written as "not
   run because the build failed" (not failed, not passed, points stay in the total), exit code 1.
6. **Fetch** the ELF, close the sandbox: everything of that user is killed and checked dead.
7. **Compare** the trusted files. A difference is the failed check `trusted-inputs`, not a void
   run; stop here as well, for the validator may be one of them.
8. **Draw** seed, phase and fault plan now. What does not exist yet cannot leak. Pass secrets in
   root's environment or in a 0600 file, never on a command line: `/proc` shows it to every user.
9. **Emulated run** with `run_renode`, a processor budget and the end marker of `Resc.finish`.
10. **Did it end?** `labkit.completion.judge(run, trusted_logs).stop(results, CHECKS, OUT)`: void,
    failed `run-completes`, or go on.
11. Validator, `results.json`.

```python
from labkit import Results
from labkit.hostjudge import build_producer, judge, not_built
from labkit.sandbox import FetchError, Manifest, Sandbox

results = Results(SCENARIO, TITLE)
trusted = Manifest.take(["/workspace/harness", "/workspace/scripts", "/opt/labkit"],
                        quick=["/opt/renode", "/opt/zephyrproject", "/opt/zephyr-sdk"])
with Sandbox(hide=["/workspace/harness"], protect=["/workspace/scripts", "/workspace/output"]) as box:
    box.put("/workspace/firmware", "app")          # replace the trusted headers in a copy first
    build = box.run(["west", "build", "-b", BOARD, "-d", "build", "app", "--",
                     f"-DUSER_CACHE_DIR={box.work}/home/zcache"])
    (OUT / "build.log").write_bytes(build.output)
    results.build(build.ok, seconds=build.seconds, log_path=OUT / "build.log")
    if not build.ok:
        return results.stop_after("build", CHECKS, OUT)
    made = build_producer(box, HARNESS / "native/driver.c", ["app/src/twohand.c"], given=HEADERS)
    suite = judge(box, CASES) if made.ok else not_built(CASES, made)
    if not suite.check(results, "host-suite", "Host suite"):
        return results.stop_after("host suite", CHECKS, OUT)
    try:
        box.fetch("build/zephyr/zephyr.elf", WORK / "fw.elf", magic=b"\x7fELF")
    except FetchError as err:
        results.check("build", "The build leaves an ELF", False, group="build", detail=str(err))
        return results.stop_after("build", CHECKS, OUT)
if not trusted.check(results):
    return results.stop_after("comparison of the trusted files", CHECKS, OUT)
```

A `SandboxError` is the platform's failure: void run, exit code 3. Start Python with `-P` and
from `/`, so that no module is imported from a participant's directory. An entrypoint in bash
has `python3 -P -m labkit.sandbox snapshot | verify | build` (exit codes 0, 1 participant, 3
void). `--selftest` tries 13 escapes where it runs; put it in the image's own tests.

## A host suite that returns values

The trusted driver ([example](tests/hostsuite/driver.c)) maps a call name to one participant
function and returns what it returned. Cases and expected values are Python on the root side
([example](tests/hostsuite/suite.py)); compute them from a model, include the nearest accepted
and the nearest rejected value, and give calls that share state one `group`. The report shows the
returned value, not the expected one, unless the case has `show`. One result per case, always: a
crash, a hang, silence or an answer before the question is a failed case.

*Fallback.* A suite that cannot be turned around today still runs through `box.run`, as another
user and killed afterwards. Its verdict stays forgeable (attack A7), so it must not be a required
check of its own: show it, and grade its area in the emulated run.

## What stays possible

- Code that is right on the host and wrong on the target. Each area needs a run check too.
- Recognising the suite's fixed inputs and answering from a table. The answers must come from
  somewhere: draw some inputs per run, so that a table from an earlier report is worth nothing.
- Spoiling one's own run: filling the disk or the pod's memory. That costs a pass, it gives none.
- A kernel fault, or one in Renode, which parses the participant's ELF as root. Same user or
  namespace separation cannot help; the pod changes below reduce it.
- Reading everything that is not hidden: SDK, Renode, labkit, the starter.

## Changes to the pod and the base image (described, not made)

- `securityContext` of the run container: `allowPrivilegeEscalation: false`, `seccompProfile:
  RuntimeDefault`, `capabilities: {drop: [ALL], add: [CHOWN, DAC_OVERRIDE, FOWNER, KILL, SETGID,
  SETUID]}`, and the container SELinux type instead of `spc_t`. The seccomp profile also stops
  user namespaces, and with them the empty network of the sandbox: add a NetworkPolicy without
  egress for `app=lab-run`.
- Best: build and host suite in an init container of their own, a user of its own, whose only shared
  volume is the ELF's; the root side starts later, so nothing can survive into it and the harness
  is not in its image at all. `labkit.sandbox` then guards the second line.
- Base image: rebuild for labkit 1.5.0; add `gcc` and util-linux to the images that do not start
  from it (YubiKey and SkyPatch have both).

## Migration, by scenario

| Scenario | Lines to change |
|---|---|
| PressGuard | `docker/scripts/entrypoint.sh:23` draw after the build; `:68` and `trusted/tools/run_segments.sh:64-75` through the sandbox; `:91-98` and `trusted/native/run_native.sh:83-120` become driver and cases; `docker/Dockerfile:26` without `tests/`, `:71` with `go-rwx` |
| UnderDeck | `entrypoint.sh:43` and `trusted/native/run_native.sh:59-93` driver and cases; `:48` sandbox; `Dockerfile:21` without `mutations/`, `:53` `go-rwx` on `trusted` |
| QuakeNet | `trusted/tools/run_station.sh:64-72` sandbox (copy the cache in with `put`); `:36` after it; `entrypoint.sh:14` draw the seed; `Dockerfile:40` |
| SkyPatch | the new image starts with this order; `docker/scripts/run_test.sh:28-31` goes away |
| VanGate | `trusted/harness/run_eval.sh:141-198` sandbox, driver and cases; `:212` gone; seed and phase drawn after it, so the phase can no longer be a build argument (`:159`); `Dockerfile:70` output to root |
| AquaLine | `trusted/tools/run_plc.sh:112-160` sandbox, driver and cases for `test_modbus.c`; `Dockerfile:17` without `mutations/`, `:32` `go-rwx` |
| GhostTag | after lane O3: `docker/scripts/build_firmware.sh:143-265` driver and cases, `:301-369` sandbox; `Dockerfile:129` keep `support/` and the gateway object from others |
| YubiKey | first `docker/scripts/run_test.sh:58` and `harness/lab_results.py:143`: checks from the host's log only; then `build_firmware.sh:50-92` sandbox |
| HALO | `trusted/harness/run_eval.sh:117-163` sandbox; the bus controller's build directory (`:108`) mode 0700, or the phase written into flash after the build |
| BMS | `trusted/tools/run_bms.sh:124-150` sandbox; `Dockerfile:18` without `mutations/`, `:28` `go-rwx` |

## Migration: how each run ends

"Own line" is a line the node logs by its own clock whatever the firmware does: only such a line
may be a `stamp`. The patterns marked *tried* were run over the stored runs of the scenario (up to
60, with mutants, and the starters): every whole log is complete, every log cut at 90 % is not. The script's end
marker (`Resc.finish`, or its `echo` line in a generated script) is missing in all ten.

- **AquaLine.** n1 to n5 log `N<k> STATE t=<us>` every 0.2 s, their own line: stamp, within 0.5 s of
  30 s (*tried*). `run_plc.sh:168-178` reports every Renode failure as a failed build: change it. To
  add: only the script marker.
- **VoltChain.** n1 to n4 log `TRUTH tick=`, n5 `PHYS tick=`, in units of 10 ms: stamp, within 0.5 s of
  41 s (*tried*). `run_bms.sh:156-169` writes `renode.exit` and nobody acts on it. To add: only the
  script marker.
- **HALO.** The bus controller logs `HALO_EV t=<us> sync frame=` every 10 ms: stamp, within 0.1 s of
  10.05 s (*tried*). Its line `HALO_EV drops` is **not** an ending: it comes when the answer to frame
  990 arrives (`trusted/bc/src/main.c:436`), so silent firmware would fail it. The real end line
  (`end frames=`, `:414`) is in none of the 53 stored logs looked at, for the run stops before it. To
  add: let that line come before 10.05 s, or a longer run. `run_eval.sh:170-186`.
- **VanGate.** n0, n1 and n3 send by a timer and log `N<k> TX t=`: stamp, within 0.5 s of 30 s
  (*tried*). The tester n4 logs nothing of its own after its last `UDS_STEP`, near 23.5 s. To add: an
  end line in n4 after its script. `run_eval.sh:221-245`.
- **QuakeNet.** n7 logs a `BEACON` every 0.2 s: stamp `N7 t=<us> tx type=BEACON`, within 0.5 s of 45 s
  (*tried*, on 6 runs). `run_station.sh:140` lets 124 pass: remove. To add: only the script marker.
- **UnderDeck.** The plant prints `PLANT: end tick=` into the Renode log when its own clock reaches the
  end (`QuadPlant.cs:179, 302`): end, pattern `.*PLANT: end tick=` on that log. One `judge` per flight.
  `entrypoint.sh:95-97` writes `renode.rc` and `validate.py:801` only displays it. To add: only the
  script marker.
- **PressGuard.** One `judge` per segment. n2 logs `PLANT <us>` every 10 ms: stamp, within 0.1 s
  (*tried*, segments P, N, E). n4 logs only what the channels report (the starter's log has no such
  line), n3 a count without a time (`trusted/net/src/main.c:368`). To add: an own line with a time in
  both. `entrypoint.sh` goes on with "whatever logs it left": remove.
- **GhostTag.** Each gateway prints `GHOST_SUMMARY` every 2 s, its own line, but without a time
  (`support/gateway/main.c:175`). The script prints `GT20-JOURNAL-END-END` last, which stands in for
  the marker only as long as nobody else can print it. `run_test.sh:20` has no time limit. To add: the
  script marker, and `t=<us>` in `GHOST_SUMMARY`, then a stamp within 2.5 s.
- **SkyPatch.** The driver prints `WINTER-DRV emulation done now_us=` and may end the run early once the
  evidence is in, so take `planned_s` from the driver, not from the script. The gateway and the
  raider log only what they send and receive; their last lines come seconds before the end. To add:
  the script marker, and an own periodic line in n3 and n4.
- **YubiKey.** The script echoes `Scenario complete`, and on `audit/yubikey` the third flash dump and
  `mark 3` follow the last run. The host peripheral writes no end. `run_test.sh` ignores Renode's exit
  code (`|| true`). To add: the script marker, and an end line of `MockUSBHIDHost` when its script is
  through.
