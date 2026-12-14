# Audit: stm32-dual/spi-protocol-v1

Worktree branch `audit/spi` (from `origin/stm32-dual/spi-protocol-v1`), commits `b99814e` and
`082cd25` on top. Runs `a1b-*` were made on image `renode-lab/spi:a1b`
`sha256:fe06394e284b723601c447dd940bd35718ee955d714a5d9104a06044eaf064e6`.

## Image

| | |
|---|---|
| tag | `renode-lab/spi:a1b` |
| image id | `sha256:fe06394e284b723601c447dd940bd35718ee955d714a5d9104a06044eaf064e6` |
| build time | about 6 s (two builds, see below) |
| base | `antmicro/renode:latest` = Renode 1.16.1 (`Renode, version 1.16.1`, `a1b-spi-starter` line 22) |
| contents | arm-none-eabi, make, Python, SVD cache, `firmware_seed/`, `problem_seed/`, own `entrypoint.sh` |

Build timeline from the previous session onward:

- `a1-spi-starter` on `renode-lab/spi:a1` (same `Dockerfile.spi`, entrypoint from that commit)
  exits 1 after 0.3 s: the entrypoint is `/bin/bash build_spi_firmware.sh`, so a shell replaces
  itself with `make` and no test ever runs.
- The uncommitted v1.15.3-style Dockerfile appended a `0` start address to `sysbus LoadELF`.
  Probe `a1b-spi-probe` on it shows why that is wrong: `There was an error executing command
  'sysbus LoadELF @/workspace/build/spi_test.elf 0' / Parameters did not match the signature`,
  followed by all 24 checks `[FAIL]`.
- Commit `082cd25` turns the entrypoint into `build; exec run_spi_test.sh` and flips the sed to
  drop the `0` again. Probe `a1b-spi-probe-ep` against the shipped image shows
  `entrypoint.sh` = `#!/bin/bash`, `set -e`, the build and the exec, `grep LoadELF` = the bare
  form on both lines, `problem_seed/problem.md` and the seven `firmware_seed` files present, and
  `/opt/renode/svd/STM32F7x6.svd.gz` cached.

**Renode 1.16 start address:** the base image needs no address. `sysbus LoadELF <file>` loads
at the ELF addresses, and `0` is taken as the `cpu` argument. Renode 1.16.1 is the base image,
so the old form really fails there and the reversed sed stays.

## Runs

| run id | firmware | exit | `cmd_seconds` | `memory_peak_bytes` |
|---|---|---|---|---|
| `a1b-spi-probe` | starter, appending `0` | 1 | 4.340 | 592773120 |
| `a1b-spi-probe-ep` | shipped image, `--cmd` inspection | 0 | 0.005 | 5652480 |
| `a1-spi-starter` | starter, image `a1` | 1 | 0.331 | 63602688 |
| `a1b-spi-starter` | untouched starter | 0 | 79.930 | 1767833600 |
| `a1b-spi-starter2` | untouched starter, repeat | 0 | 93.635 | 1933336576 |
| `a1b-spi-solved` | solution, first try | 1 | 85.454 | 1883832320 |
| `a1b-spi-solved2` | solution, second try | 1 | 67.617 | 1675370496 |
| `a1b-spi-solved3` | solution, third try | 0 | 91.157 | 1887956992 |
| `a1b-spi-wrong1` | wrong 1 (big-endian payload) | 1 | 77.527 | 1858379776 |
| `a1b-spi-wrong2` | wrong 2 (STAT counts off by one) | 1 | 68.179 | 1682112512 |

Peak memory about 1.8–1.9 GiB. The scenario runs three virtual seconds; the 68–93 s wall time is
the Renode start, double SVD load and emulation speed.

## Starter

`[PASS] Master boot`, `[PASS] Slave boot`, `[PASS] Master all tests passed`, `[PASS] Slave all
done`, all ten master `[n] … OK` and all ten slave `[n] …` lines, `[PASS] No master failures`,
`[PASS] No slave failures`, `[PASS] MOSI/MISO [n] … frame` for six request and six response
frames, `[PASS] SPI TX packets = 10`, `RX transfers = 10`, `MOSI frames = 10`, `MISO frames = 10`,
`Checks: 10/10 passed`, `>>> ALL STMP v1 PROTOCOL CHECKS PASSED <<<`, exit 0 (`a1b-spi-starter`).

**The "starter" is the finished firmware.** `firmware/main.c` on this branch contains the full
slave ISR, every response builder, all ten master exchanges with payload validation, and the
`validate_request`/`validate_response` helpers the hints of the previous session describe as
missing. The `-Wimplicit-function-declaration` errors for them that motivated the older hints
do not occur; the build has no warning at all. Nothing is left to solve in the code. The only
change in `a1b-spi-solved*` is a refactoring of the finished code.

## The solution (prose)

Taken as the input for the hint ladder, not as work with a pass/fail meaning:

- Slave: validate the request with sequence in 1–255 and a known opcode before the CRC check,
  answer a bad one with `STAT_RSP`/`ERR_CRC`, and finalise every response at a single point
  after the `switch` instead of once per branch.
- Master: drive the ten exchanges from a table of `seq`, `cmd`, payload and expected value, and
  check each answer with payload comparison; count an exchange whose byte loop exhausts its
  retry counter as its own timeout instead of reading uninitialised MISO bytes.

That refactor hits two validator checks: the first try printed `MASTER: [1] [1] PING OK`
(index twice), so the ten `MASTER: [n]` substring checks failed (`a1b-spi-solved`). The second
try still put the value into `REG_RD`'s payload, which changes the MOSI frame of exchange 4
(`… D3 55` became `… E5 55`) and fails the frame check (`a1b-spi-solved2`). The third try
passed everything (`a1b-spi-solved3`).

## Wrong solutions

- `a1b-spi-wrong1`: writes payload values big-endian (`CA FE BA BE` on the wire). The master
  still passes its own checks (its decoder is symmetric), the validator rejects it: `[FAIL]
  Master [4/6/9]`, `[FAIL] No master failures`, `[FAIL] MOSI [3]/[5] frame`, `[FAIL] MISO
  [4]/[6] frame`, exit 1.
- `a1b-spi-wrong2`: expects the STAT counters before the request itself (`rx=6 tx=5`,
  `rx=9 tx=8`). `[FAIL] Master [7]/[10]`, `[FAIL] No master failures`, exit 1. The frame checks
  pass because the slave side is unchanged.

Both rejected. Both are caught only by validator checks, not by the firmware: a participant
sees green UART output from the firmware's own loop and a red harness.

## Validator

`docker/scripts/run_spi_test.sh` runs 21 grep checks on the two UART files, checks that `FAIL`
and `ERR` are absent, greps twelve exact 21-byte frames from the Renode log and compares four
packet counts `= 10`. Per-exchange frames, payload byte order and the counter semantics are
really checked; this is the strongest validator of the three labs.

Weaknesses:

- `check_absent … "ERR"` matches any line containing `ERR`: `SLAVE: [1] ERR_CRC`, a word like
  `TERRA`, even a date with `ERR` inside. So a slave that additionally reports a CRC error
  (which problem.md wants) fails "No slave errors" in addition to its `[n]` check.
- `[PASS] No master failures` is satisfied by a silent failure: the check counts the absence of
  `FAIL` in a file it does not require to exist. `a1b-spi-probe` shows the pattern — every
  `[FAIL]` on the missing file, yet `[PASS] No master failures` and `[PASS] No slave errors`
  next to it, and only the exit code reports the failure.
- `grep -qF` for `MASTER: [3] REG_WR[0]=CAFEBABE OK` passes a firmware that prints the line
  without sending anything; the frame checks catch the missing send only if the client too
  refuses to run (they do here).
- One exact packet count each (`TX`, `RX`, `MOSI`, `MISO` all `= 10`), so a participant who
  adds an eleventh diagnostic exchange fails, although problem.md invites extensions.
- The report generator in the image is a second, independent pass/fail source (`Checks: 10/10 passed`; 
  `a1b-spi-solved2` prints `Checks: 8/10 passed` and `a1b-spi-probe` prints `Checks: 0/10 passed`,
  both lower than the shell's own count of the same conditions) and its
  `datetime.utcnow()` calls emit two `DeprecationWarning`s into every run log.

## problem.md

1. "Implement and iterate firmware in `firmware/main.c`" — nothing left to implement (see
   Starter). A participant who opens `main.c` looking for a TODO finds none.
2. "The results panel on the right updates when you refresh it after a test run." There is no
   refresh; the report is written to `output/report.html` during the run.
3. "Run tests: `docker-compose up spi-twin`" — `docker-compose.yml` of this branch defines no
   `spi-twin` service (`web`/`builder`-style services only), although the sibling labs do have
   their names in it. In the cluster it would not work; `run.sh up` is what lives next to it.
4. "Ensure all packets pass checksum and ordering checks." True, but no frame layout, no
   opcode table and no CRC name are in problem.md; they live in `firmware/protocol.h`, which
   is listed as a "helper" and not as readable specification.
5. "Harness output: `output/*.txt`" — the master and slave UART files are under `output/`, but
   `master_uart.txt`, `slave_uart.txt` and `renode.log` are named nowhere.
6. "Place a PDF statement in this folder (e.g. `problem.pdf`) and open it in a side tab."
   `ide/problem/` holds only `problem.md`; no PDF and no hint that one is optional for the run.
7. No canonical answer for the counter question of `protocol.h` ("rx=7 tx=6"): whether the
   STAT request itself is counted is in neither `problem.md` nor the header text — only the test
   sequence numbers imply it. `a1b-spi-wrong2` is exactly that mistake.

## Verdict

**not ready**

Reasons, in order of weight:

1. The shipped `main.c` is the solution. Unless the branch is meant to differ from
   `origin/stm32-dual/spi-protocol-v1`'s starting state, strip the ten `run_master` exchanges,
   the `handle_request` bodies and `validate_request`/`validate_response` back to TODOs. As it
   stands the lab measures copying, not solving.
2. Point 1–3, 4 and 7 of problem.md must be corrected: remove the "implement" framing or make
   it true, describe the panel, add the missing service name, move the frame layout and the CRC
   into problem.md, and state whether the STAT request counts itself.
3. Fix `check_absent` (word-boundary match) and drop `[PASS] No master failures` for an empty
   file; make the counts `analysable` (at least `>=`) if extensions are welcome.

The image is fine and the three entrypoint/LoadELF defects are fixed. The hint ladder is in
`hints/stm32-dual-spi-protocol-v1.md`.