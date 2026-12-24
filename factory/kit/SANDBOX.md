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
9. Emulated run, validator, `results.json`.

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
- Best: build and host suite in an init container of their own, uid 61234, whose only shared
  volume is the ELF's; the root side starts later, so nothing can survive into it and the harness
  is not in its image at all. `labkit.sandbox` then guards the second line.
- Base image: rebuild for labkit 1.4.0; add `gcc` and util-linux to the images that do not start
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
