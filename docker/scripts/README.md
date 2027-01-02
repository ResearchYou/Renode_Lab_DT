# GhostTag validator scripts: gt-14 local check notes

`inspect_object.sh` holds the participant object inspection (`inspect_participant_object`,
`protocol_refuse`, the allowed symbol/section lists). `participant_steps.sh` sources it for the
graded build (`participant_build.py` writes the reason to `output/protocol-refused.txt`).

`check.sh` is the participant's local `check`: it copies the firmware dir to a temp dir,
compiles `ghost_protocol.c` alone with the graded flags, runs the same inspection (same
`[ERROR] protocol suite refused: <reason>` text), then builds and runs the sample
`tests/test_protocol.c`. Exit 0 only when both accept. Installed as `/usr/local/bin/check` in
the IDE image (`Dockerfile.ide`) and kept at `/workspace/scripts/check.sh` in the lab image
(`Dockerfile` also copies the sample to `/workspace/support/check/test_protocol.c`).

## Runs on `renode-lab/ghosttag:gt14` (2026-12-16)

| Run id | Firmware | CPU/mem | Command | Exit | Result |
|---|---|---|---|---|---|
| `gt14-check-ref` | `reference/firmware` | 1 / 1Gi | `/workspace/scripts/check.sh` | 0 | inspection accepted; sample `PROTOCOL_TESTS failures=0` (68/68, 8/8, 4/4, 5/5, 6/6) |
| `gt14-check-starter` | `firmware` | 1 / 1Gi | `/workspace/scripts/check.sh` | 1 | inspection accepted; sample `PROTOCOL_TESTS failures=90`, first `[FAIL] SipHash-2-4 vector length=0` |
| `gt14-check-ctor` | `tests/attacks/ctor` | 1 / 1Gi | `/workspace/scripts/check.sh` | 1 | `[ERROR] protocol suite refused: participant object has section .init_array: code runs there without being called` |
| `gt14-check-asmsyscall` | `tests/attacks/asmsyscall` | 1 / 1Gi | `/workspace/scripts/check.sh` | 1 | `[ERROR] protocol suite refused: ghost_protocol.c uses inline assembly, which is not allowed: the protocol is portable C` |
| `gt14-ref` | `reference/firmware` | 4 / 4Gi | entrypoint (`--collect /workspace/output`) | 0 | `GHOST_VALIDATION passed=1 sector=0 tags=6/6 rotated=6/6 valid=530 rogues=56 replays=29 recovered=1 energy=35/80` |

The pytest suite passes both in a full checkout (`gt14-py20`: 62 passed) and in a stage with
only `docker/ tests/ reference/ firmware/` (`gt14-py19`: 60 passed, 2 skipped), including the
`check.sh` refusal tests for all five attack trees (`ctor`, `ctorprio`, `interpose`,
`initarray`, `asmsyscall`) that compare each reason with `build_firmware.sh`'s
`protocol-refused.txt`. To keep the stripped stage green, `tests/test_protocol_contract.py`
falls back to a small synthetic contract test when `support/tests/test_protocol_contract.c`
is absent, the `problem.md` tests skip when `ide/` is absent, and `validate_swarm.py` falls
back to the fixed graded suite totals when the contract source file is not on disk (the
participant image still ships the real file).

## Check command for the next persona round

```text
/workspace/scripts/check.sh
```
## Build trust (gt-15)

Since kit 1.4.0 (25 Dec 2026) `build_firmware.sh` does the contract gate and the trusted
builds, then `participant_build.py` everything that touches the participant's file:

| Phase | Built by | Runs as |
|---|---|---|
| Suite judge, observer gateway (`/workspace/support`) | `build_firmware.sh` | root |
| Host compile, inspection, `suite_child` | `participant_steps.sh host` in a `labkit.sandbox` scratch directory | the participant's |
| Tag firmware and its inspection | `west build` + `ninja`, `participant_steps.sh inspect-tag`, in a new scratch directory | the participant's |
| ELF copy-out, Renode, `validate_swarm.py`, reports | `participant_build.py`, `run_test.sh`, `validate_swarm.py`, `generate_report.py` | root |

Every process of that uid is killed, and checked dead, after each step. Only a regular file
with ELF magic is taken out. `support/`, `scripts/`, `harness/` and the build directory
are root's with mode 0700.

The observer gateway of the usual run (6 tags, sector 0) is built once, by the Dockerfile, into
`support/gateway-prebuilt/` and `build_firmware.sh` copies it. Its source compiles in the tag
count, the first identity and the sector, so any other run builds it as before.

`run_test.sh` writes the validator's and reports' lines to `result.log` first and prints: one line
naming the failed checks, those lines, the gateways' lines under `Gateway evidence`, the verdict.

`tests/attacks/includesecret/` is the starter plus
`#include "/etc/shadow"`: the host compile stops with `Permission denied`.
`tests/attacks/forgedlines/` is the reference plus forged `GHOST_STATE_READY` and
`GHOST_ENERGY` lines printed from `ghost_state_boot`.

`validate_swarm.py` accepts one `GHOST_STATE_READY` per boot and one `GHOST_ENERGY` per
epoch; a duplicate is `evidence line <kind> printed twice in boot <n>`, fails the
`one evidence line of each kind per boot` check and is never merged (max/union removed).

Runs on the goal image `renode-lab/ghosttag:gt15-goal` (2026-12-16, review rerun in
`workhorse/runs/renode/goal1925/`; the worker's own runs used the ids below):

| Run id | Firmware | Exit | Result |
|---|---|---|---|
| `gt15-ref` | `reference/firmware` | 0 | `GHOST_VALIDATION passed=1 ... energy=35/80` |
| `gt15-starter` | `firmware` | 1 | fails, as before |
| `gt15-includesecret` | `tests/attacks/includesecret` | 1 | `fatal error: ...: Permission denied` in the host step; firmware build and Renode skipped |
| `gt15-forged` | `tests/attacks/forgedlines` | 1 | `[FAIL] one evidence line of each kind per boot: evidence line GHOST_ENERGY printed twice in boot 1; ... GHOST_STATE_READY printed twice in boot 1` |
| `check` (sample suite) | reference / starter | - | `corrupted record 5/5` / `0/5` |

Residual risks:

- The tag firmware runs in Renode as root, as before; the ELF is only a regular file with
  ELF magic, not a signed image.
- The validator still trusts the tag console lines it accepts; a participant that prints
  a line matching main.c's format from a rotation path now fails instead of being merged.
- `check.sh` and the IDE image still compile as the caller's user; they do not grade.
