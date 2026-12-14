# Audit: rp2040-dual/i2c-humidity-lorawan

Worktree branch `audit/lorawan` (from `origin/rp2040-dual/i2c-humidity-lorawan`), commit
`7a2cba1` on top. All numbers below come from the recorded runs in a previous session; the
copies hold each run's `log.txt` and `metrics.json`.

## Image

| | |
|---|---|
| tag | `renode-lab/lorawan:a1` |
| image id | `sha256:b7981d27c5d3ea247a8c2715eecd05533b2d13f34d054f3a70f75cc29bd0f61d` |
| build time | not recorded (only the wall time of individual runs is in the metrics) |
| base | Renode 1.15.3 portable (`Renode, version 1.15.3.18516`, `a1-lorawan-starter8` line 248), Pico SDK 1.5.1, the community RP2040 plugin |
| contents | SVDs downloaded into `/opt/renode/svd` at build time, `firmware_seed/` and `problem_seed/` copies, `ENTRYPOINT ["/bin/bash"]` |

Build time is missing because the previous session did not keep the `./.lab build` output.
No run id can stand in for it.

## Runs

| run id | firmware | exit | `cmd_seconds` | `memory_peak_bytes` | completed |
|---|---|---|---|---|---|
| `a1-lorawan-starter` | starter | 137 (killed) | – | – | no |
| `a1-lorawan-starter8` | starter, `--mem 8Gi` | 0 | 252.998 | 4830994432 | yes |
| `a1-lorawan-solved9` | solution | 0 | 251.233 | 4892553216 | yes |
| `a1-lorawan-wrong1` | wrong 1 | 0 | 249.927 | 4931543040 | yes |
| `a1-lorawan-wrong2` | wrong 2 | 0 | 249.400 | 4892037120 | yes |

Failed attempts, for completeness: `a1-lorawan-solved`–`-solved3` and `-solved6`/`-solved7` end in
the compiler (exit 2, about 2 s) because the solution included `hardware/structs/gpio.h` or
`hardware/structs/io_bank0.h`, which Pico SDK 1.5.1 does not have
(`hardware/structs/gpio.h: No such file or directory`, `a1-lorawan-solved` line 84).
`a1-lorawan-solved4` has no metrics. `a1-lorawan-solved5` and `-solved8` pass.

**Memory.** Every completed run peaks at 4.7–4.9 GiB. The 2 GiB default used to kill the RP2040
hello-world image (`a1-lorawan-starter`, exit 137), and the task's own `--mem 4Gi` is too small:
4.8–4.9 GiB exceeds a 4 GiB limit. Only `--mem 8Gi` (`a1-lorawan-starter8`) gets through. The
persona harness must be sized at 8 GiB for this lab.

**CPU.** `cmd_seconds` is 250–253 s in every completed run; 250 of those are spent before the
scenario does anything. `a1-lorawan-starter8` lines 264–278 show five
`Failed to download …/svd/RP2040.svd.gz, reason: server name resolution error (attempt n/5)`,
20 s apart, then `Download failed 5 times, aborting.` The SVD fetch in the Dockerfile covers
`/opt/renode` and `/opt/renode-rp2040`, but the platform in use pulls RP2040.svd.gz through a
URL that the grep and rewrite do not reach: the log still downloads it in every run, solved and
wrong ones included (`a1-lorawan-wrong1` line 264). About 200 s (2×100 s for two machines) of
every run is pure retry.

## Starter

`[PASS] Node boot`, `[PASS] Node sensor read`, `[PASS] Node LoRa TX`, `[PASS] Master boot`,
`[PASS] Master poll`, `[PASS] Master humidity`, then `>>> ALL CHECKS PASSED <<<`,
exit 0 (`a1-lorawan-starter8`).

The "starter" is the RP2040 hello-world, not a stripped-down version of this lab: it prints
`BOOT: RP2040 Digital Twin POC`, `UART initialized successfully`, `[n] LED ON - cycle 0`,
`[n] TEST COMPLETE` and nothing else. The shared `run_test.sh` only greps those strings, so it
passes. The lab's own problem statement calls the firmware "complete and runnable" and asks for
extensions, but nothing in the pass condition tests an extension.

## The solution (prose)

The rules below were set by the previous session, not by problem.md; the validator does not care
about any of them. The fourth run of this ladder passed (`a1-lorawan-solved9`).

- Node firmware: sample the HDC1080 every 1000 ms instead of the starter rate, exactly five
  times. Put a one-byte packet counter into the LoRa frame so every frame can be told apart from
  a lost or reordered one. After the fifth frame, leave the sampling loop but keep answering the
  master through the I2C1 slave instead of parking the CPU. Route the SPI pins with their FUNCSEL
  field after `gpio_set_function`, because the SDK call alone does not produce
  `function: SPI0_*` lines in the Renode log.
- Master firmware: poll every 3000 ms for a fixed five polls, keep the previous reading, print
  the per-poll slope and then a `TREND: rising|falling|flat` verdict plus a summary count.

## Wrong solutions

Both plausible, both exit 0.

- `a1-lorawan-wrong1` (node every 500 ms and forever; master every 1000 ms and forever, no
  counter, no trend): all six checks `[PASS]`, exit 0.
- `a1-lorawan-wrong2` (node as in wrong 1, every 500 ms; master interval 2000 ms): all six
  checks `[PASS]`, exit 0.

## What a participant could submit and still pass

The validator (`docker/scripts/run_test.sh` on this branch) runs six `grep -q` calls on the two
UART files, one substring each:

| check | matched substring |
|---|---|
| Node boot | `[NODE] Boot:` |
| Node sensor read | `[NODE] HDC1080:` |
| Node LoRa TX | `[NODE] LoRa TX:` |
| Master boot | `[MASTER] Boot:` |
| Master poll | `[MASTER] Poll #` |
| Master humidity | `humidity=` |

Nothing else is read: not the Renode log, not the number of polls, not the payload, not the
trend line. Consequently:

- **The node firmware can be deleted entirely.** Only the master UART has three checks against
  it, and the master is fed by `NodeI2CBridge` on the master's own I2C0 bus
  (`renode/run_scenario.resc` line 89), not by the node's I2C1 slave. The node UART could carry
  `[NODE] Boot: [NODE] HDC1080: [NODE] LoRa TX:` from three `puts` and the checks below are
  satisfied without a single sensor read. "True inter-machine I2C wiring is not modelled" is
  written in problem.md, but not that the node firmware has no influence on the master's output.
**One-shot and frozen masters pass.** One poll is enough (`wrong1` needs only
  `[MASTER] Poll #1`), any interval is fine (1 s and 2 s both pass), and a frozen reading passes:
  `wrong1` receives 61.69 % for every poll.
- **No LoRa frame is ever checked.** The SX1276 model logs `[SX1276] LoRa TX: n byte payload = …`
  in `SX1276Device.cs`, but only the node's own `printf` reaches the validator, so the frame
  format, length and content are unverified. A frame-order finding follows from that
  (see the platform notes below).
- **The trend feature does not exist in the validator.** `a1-lorawan-solved9` prints
  `[MASTER] Report:` and `[MASTER] TREND: rising`; neither string is grepped, so a solution
  without a summary and without a trend is indistinguishable from one with them.

## Platform notes found while auditing

- `renode/peripherals/SX1276Device.cs` is registered in `run_scenario.resc` line 58 and contains
  the logging of LoRa TX events, but it never logs: its `Transmit()` writes `// Log removed —
  Renode's this.Log() unavailable` (line 61). The `.txt`/`.py` twins (`sx1276.py`) do log. Both
  the `.resc` header and problem.md say the peripheral "logs LoRa TX events to the Renode log",
  so the statement is wrong for the peripheral actually loaded.
- `[NODE] SX1276 version: 0x00 (unexpected)` in every run: the model holds `0x12` in `RegVersion`
  (`SX1276Device.cs` constructor), so the node's first SPI register read comes back 0.
  A participant debugging the radio starts from this warning with no hint in problem.md.
- RP2040.svd.gz is still downloaded at run time (see CPU above); each of the two machines waits
  its own 100 s.
- A machine with a 4.8 GiB peak next to a 4 GiB default limit.

## problem.md

Read line by line as a participant:

1. "Both firmwares are complete and runnable. Extend or modify them" — no goal is defined. There
   is no specification of the frame format, the sample count, the poll count or a trend report,
   so two participants produce two different "solutions" and both pass. A participant cannot
   tell whether they are done.
2. "Pass condition: both UARTs show boot messages, node logs sensor reads and LoRa TX events,
   master logs humidity poll results." This is accurate about the validator but says nothing
   about quality; it is compatible with a single poll.
3. "`sx1276.py` — SPI peripheral that logs LoRa TX events to the Renode log when TX mode is
   triggered." The scenario loads `SX1276Device.cs`, not the `.py` file, and the `.cs` version
   does not log (above). The same file pair exists for `hdc1080` and `node_i2c_bridge`, and all
   six files are listed or carried while only three `.cs` files run.
4. "`docker compose up digital-twin`" — `docker-compose.yml` in this branch defines its services
   under `services:`, so the call works in the scenario root, but the service name
   `digital-twin` has to be read from `docker-compose.yml`; it is not in problem.md's file list.
5. "I2C1 slave — responds to master" in the block diagram, while the master talks to the bridge
   on its own bus and "True inter-machine I2C wiring is not modelled". The node's I2C1 slave
   code is dead in the simulation.
6. "add temperature to the payload" (Node). The sensor's temperature channel exists in the model
   (`HDC1080Device.cs` line 55, register 0x00), but no register of the I2C1 slave exposes it and the
   master has no read path for it, so "request temperature as well" and "add temperature to the
   payload" cannot be connected without inventing both sides. Nothing says so.
7. The pin table names `Node slave | I2C1 GP2/GP3`. On the real RP2040, only certain pins can be
   I2C; GP2/GP3 are I2C1 SDA/SCL, which is correct, but they are also the pins a beginner would
   connect to GP4/GP5 from the table's first two rows, which are the HDC1080 bus. Which bus the
   pins of each machine are on is only implicit.

## Verdict

**ready after fixes**

Required before a persona round:

1. Give the task a definition of done and put it into the validator: frame counter in the LoRa
   payload (check the `[SX1276] LoRa TX: … payload` log line once it exists), a fixed poll count,
   a trend line the validator greps. Otherwise the starter and both wrong solutions pass.
2. Fix `SX1276Device.cs` so it logs again, or switch the scenario to `sx1276.py`, and correct
   point 3 of problem.md.
3. Make the SVD fetch cover the URL the platform really uses, so the retries go away.
4. Run at 8 GiB or fix the memory peak; 4 GiB fails.
5. Rewrite points 1, 5 and 6; drop the dead `.py` files or the dead reference to them.

The hint ladder for this lab is in `hints/rp2040-dual-i2c-humidity-lorawan.md`.