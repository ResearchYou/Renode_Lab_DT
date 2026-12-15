# SkyPatch spike findings (ota-sp2c, continued by ota-sp2d / ota-sp2d2)

Branch `dev/spike-skypatch`, everything under `factory/spikes/skypatch/`. Base image
`renode-lab/base:zephyr4.4.1-renode1.16.1`, every build, run and test through `./.lab`.
Numbers come from run logs only; each question names its run id. This file has one current
section per question; the ota-sp2c first version is kept as written under `## History`.

## Q1 Flash

`not measured` (erases and writes: `rc=0` and `dur_us` lines are still open) in ota-sp2d2.
The offset fix from ota-sp2d is in place (`foff(addr) = addr - 0x08000000` in
`app/src/main.c`, `probe()` converts its CPU address, `devoff(0u)` for the base-0 call,
`SECTOR_11_ADDR` is 0x080E0000) and the images build (ota-sp2d-flash-8: all four images,
the plain image, `objcopy`, the link checks pass).

- ota-sp2d-flash-8 (6 Gi): OOM (exit 137) at 518 s wall right after `== flash1`, no app
  line, 17 log lines (the build only).
- ota-sp2d-step2-5: `crypto` in the same job: the app prints its three Zephyr boot lines,
  then the CPU aborts at the ota-sp2c address `0x0303EA4C` (`Trying to execute code outside
  RAM or ROM`), in under 3 s of run; the Renode process keeps growing until killed.
- ota-sp2d-boot-17: OOM at 232 s wall right after the build, the `== flash1` banner in the
  log.
- ota-sp2d-probe-renode12: the base app, started from the ELF's own entry with `LoadELF`
  and no script reset, reaches `APP slot=? t_us=1836 exp=0`, `unknown_exp 0` (the role
  word was not written by that probe) and hangs at the Renode timeout; the finish line is
  that the app's first line is reached when the vector table is used instead of `cpu PC`.

Virtual/wall cost per erase and write next to the review facts (13 us per 4 bytes, 9 us per
128 KB sector): `not measured`.

## Q2 Power cut

`not measured`. Every earlier `cut` run (ota-sp2d-step2-1 .. -5) died in the generator's
selector erase (`WriteBytes` argument order and quotes, then the role word packing: the
app's `run_cut` holds its first chunk counter at address 0 and its end at `FLASH_END << 8`
while the role word carries a 32-bit base ORed with the experiment). Not measured end to
end.

## Q3 Boot chain

`APP slot=A`/`APP slot=B` with `TICK` lines: `not measured`. The generator bugs fixed in
ota-sp2d2 are below; the last run (ota-sp2d-boot-44) OOM'd before its log was copied.

What ota-sp2d2 found and fixed in `gen_resc.py` / `run_spike.sh`:

- `sysbus LoadELF @<elf>` is the only `LoadELF` form that works in Renode 1.16.1 with the
  `stm32f4_discovery-kit.repl` platform: the signature is
  `Void LoadELF (ReadFilePath fileName, Boolean useVirtualAddress = False, IPeripheral cpu = null)`.
  `sysbus.cpu LoadELF ...` ("`sysbus.cpu` does not provide a field, method or property
  `LoadELF`"), `false true`, `true`, `@<path> true`, `false null`, `false 0xcpu`, `false
  sysbus.cpu` and `@`-quoted paths all fail with "Parameters did not match the signature"
  (ota-sp2d-probe-renode1 .. -17). The plain `sysbus LoadELF @<elf>` on a real ELF loads
  its blocks (probe-renode17).
- The debug `boot`/`bootB` runs in `run_spike.sh` passed `--boot-elf "$elf_base_plain"` (the
  Zephyr app) instead of `$boot_elf`; fixed to `$boot_elf`.
- `gen_resc.py` no longer sets `sysbus.cpu PC 0x08000000` (the vector table's first word is
  SP, the reset vector is word 1). It sets `sysbus.cpu VectorTableOffset 0x08000000` and
  lets the machine start (or `cpu Reset`) take SP and PC from the table. A `cpu Reset`
  executed before the machine is started leaves PC 0 and logs
  `Guessing VectorTableOffset value to be 0x8040100` (probe-renode29/30/43/44).
- `cpu Trace` is not a command (`cpu Trace` gives "*Could not find emulation element or
  backend named*"); the trace lines are removed from the boot script.
- `emulation RunFor`, `start`, `pause` and `echo` live under the `(monitor)` prefix; lines
  after them must not be glued on the same line (`pause emulation`, `pause S1` were wrong
  in the probes).
- `logLevel -1 sysbus` floods the log with `[NOISY]` dictionary lines (thousands of lines
  per run); the boot script no longer sets it.

Run results from ota-sp2d2:

- ota-sp2d-boot-37/38/39/40/41: all three ELFs load (`LOADED`), `RUN_BEGIN boot`,
  `CPU_RESET_AT`, `PC_AFTER_RESET` / `0x00000000` (macros/handles still wrong), n0.log 0
  lines.
- ota-sp2d-boot-42: `sysbus.cpu VectorTableOffset 0x08000000; sysbus.cpu Reset` before
  start: PC 0, the app never runs.
- ota-sp2d-boot-43 (2 Gi) and ota-sp2d-boot-44 (4 Gi): OOMKilled at 186 s and 325 s wall,
  right after the start: the chain now runs and the app or bootloader loops (the same
  runaway memory as Q1), and the run logs were not copied back, so nothing is measured.
- ota-sp2d-probe-renode12: the base app started with plain `sysbus LoadELF` and no reset
  line prints `APP slot=? t_us=1836 exp=0` and runs; that is the only app line seen so far.

Open: the boot chain needs the app in the slot to stop the memory growth (Q1's abort is the
same picture), and the `machine Reset` after 2 s with the reset macro has not reached a
marker yet.

## Q4 Evidence dump

`not measured`: no `evidence`/`evidence5` run was reached in ota-sp2d or ota-sp2d2. Open:
the exact `.resc` lines (`sysbus ReadBytes` blocks and the slot 512-byte blocks), the
output format, wall seconds and peak memory for 1 and 5 machines.

## Q5 Crypto

`not measured`. ota-sp2d-step2-5 hit the same abort as Q1 (`vector digest=0 sig=0 pub=0`,
then `CPU abort [PC=0x303EA4C]`), so the SHA-256/ECDSA/RSA cycle counts have no run yet.
The earlier probe number (7.41 M cycles / 44 ms virtual for SHA-256 over 60 KB) still
stands.

## What the results contradict in SPEC.md (dev/scenario-factory)

1. **§3, "STM32F4 rules ... erase of a 128 KB sector takes 1-2 s on real silicon (spike)"** —
   in Renode the flash is instant when it works at all (review: 9 us per sector). A participant
   cannot learn timing or wear from the emulator; the spec must say the 1-2 s is datasheet
   knowledge only.
2. **§3/§8, program-only-1-to-0** — Renode does not enforce it. The spec's "the driver compares
   the journal sectors before and after each cut" must become the *only* detector of the rule.
3. **§2 and §6, "flash and RAM contents across `machine Reset`"** — the reset macro must reload
   every image, otherwise `machine Reset` halts. The driver script in §6 has to carry the macro.
4. **Torn writes (§6, "power cut ... in the middle of writing")** — a cut never tears a word.
   The spec must schedule cuts between writes and must not claim a torn sector.
5. **§5/§8, secure boot "the bootloader verifies the image"** — only affordable if Q5's cost is
   small; the boot budget and the 40-60 KB image size in §9 need the Q5 number first.
6. New from ota-sp2d: **the flash API offset fault is worth a spec note.** A firmware that passes
   CPU addresses gets `-EINVAL` on every call and a hang, not an error page; the problem
   statement should say the API counts from the flash start.

## History

### ota-sp2c first version (kept as written; facts below the line still hold)

#### Facts carried in from review (not re-measured)

**Q1 flash (cz-flash-reset1..3).** Program 4 bytes: 13 us virtual, no flash timing; erase
128 KB sector: 9 us virtual. Erase fills 0xFF. Flash outside the ELF starts as 0x00.
Program-only-1-to-0 is **not** enforced: writing 0xFFFFFFFF over a programmed word reads back
0xFFFFFFFF, return code 0.

**Q2 resets (cz-flash-reset1..3).** `cpu Reset` reboots and keeps flash and RAM (warm reset).
`machine Reset` with the timing macro (`sysbus LoadELF @<elf>; sysbus.nvic Frequency
168000000`) reboots, keeps flash and clears RAM (power cut). `machine Reset` without the macro
halts the CPU at PC 0; `sysbus Reset` does not reboot. A cut never tears a word.
Renode reads a bare `RunFor` number as seconds: always `hh:mm:ss.ffffff`.

Build facts (ota-build13, ota-sp2c-q13, ota-sp2c-flash8): all four images build, one app source
at three base addresses (`base` 0x08000000 = 50156 text, `slotA` 0x08020100 and `slotB`
0x08040100 = 50412 text each, ends 0x0802C684 inside sector 5, bootloader 116 bytes), and
`tools/make_sig.py` writes its vector. `flash_dev.c` is deleted: Zephyr's stock driver is the
only flash device after run ota-q33.

#### Q1 Flash — the offset fix is in place, the experiment still stops on the cluster

`not measured` (erases and writes) in ota-sp2d2. Fixed after the goal check: later runs touched
the shared worktree, so an app line can look up to date while the binary is stale (ota-sp2d-tests-3,
Q4). Imports also use the shared `__pycache__/`: `analyze.py` still ran the previous `_marker_words`
(ota-sp2d-tests-9 .. -11, the 10-test suite went red there), so the generator changes of later logs
came from stale bytes. Read `debug` as "from this run", binaries built < START + 120. The `foff()` fix from ota-sp2d is in place and
builds (ota-sp2d-flash-8: all four images, the plain image, `objcopy`, the link checks pass), but
no run reached the app's first log line. `probe(0, ...)` now goes through a `devoff(0u)` because
offset 0 is address 0x08000000, before that it wrapped to -0x08000000.

- ota-sp2d-flash-4 (6 Gi): the base-plain rebuild failed (`-p` onto the same build dir is not a
  programs-only relink, 299 steps), fixed with a separate `base-plain` build dir.
- ota-sp2d-flash-5/-6/-7: `objcopy --update-section .text` (the boot.ld output section) and the
  rebuild's `BOARD` were the wrong pieces; the plain `base-plain` build goes through now.
- ota-sp2d-flash-8 (6 Gi), the first run with everything green: OOM (exit 137) at 518 s wall
  right after `== flash1`, no app line, 17 log lines, only the build.
- ota-sp2d-step2-5: `crypto` in the same job, same picture: the app prints its three Zephyr
  boot lines, then the CPU aborts at the ota-sp2c address `0x0303EA4C` (`Trying to execute code
  outside RAM or ROM`), in under 3 s of run.

So the flash still does not finish: the Zephyr path aborts as in ota-sp2c even with offsets, and
the Renode process grows until the kernel kills it. Erase and write `dur_us` lines next to the
review facts (13 us per 4 bytes, 9 us per sector) are still open.

#### Q2 Power cut

`not measured`: every `cut` run (ota-sp2d-step2-1 .. -5) dies in the generator's selector erase:
`WriteBytes` was given `0x08004000` first instead of the bytes (correct order now:
`WriteBytes "<hex pairs>" 0x<address>`), then the quotes; and the app in `run_cut` holds its
first chunk counter at address 0 and its end at `FLASH_END << 8` while the role word carries a
32-bit base ORed with the experiment. Not measured end to end.

Run `ota-sp2c-q13`, experiment `flash` against the base image. First in the app after boot:

```
t_us=1860 erase sector=1 len=16384 rc=-22 dur_us=3 cycles=472
t_us=1937 erase sector=5 len=131072 rc=-22 dur_us=2 cycles=472
t_us=2094 write chunk=0 rc=-22 dur_us=83 cycles=13865
APP slot=? t_us=1836 exp=1
```

`rc=-22` is `-EINVAL`: the stock `flash_stm32` erase/program path rejects both sectors, every
erase and every write fails, and after 512 failing writes the CPU aborts at `0x0303EA4C`
(`Trying to execute code outside RAM or ROM`), so the run never prints `flash_end` and hits the
200 s Renode timeout 3 s of virtual time in (243 log lines).

Open: which `flash_stm32` path returns `-EINVAL` (candidate: `flash_stm32_erase` rejects a
size the devicetree page table has no sector for, or `CONFIG_FLASH_PAGE_LAYOUT` leaves the
HSI clock unset). Virtual and wall cost per erase/write: `not measured (driver rc=-22)`.

#### Q2 Power cut (before the offset fix, ota-sp2c)

`not measured (time)`.

#### Q3 Boot chain — the entry point, not the chain

`not measured (time)` beyond: `cpu PC` after the three loads printed `0x0`; Renode starts a loaded
Cortex-M image by reading the ELF *entry* as a Thumb address and patching it, so a PC set right
after the loads can be overwritten by a later `LoadELF`.

#### Q4 Evidence dump

`not measured (time)`. Wall and memory per machine: `not measured (time)`.

#### Q5 Crypto

`not measured (time)`. The probe app measured 7.41 M cycles / 44 ms virtual for SHA-256 over
60 KB before ota-sp2c.

### What the results contradict in SPEC.md (dev/scenario-factory)

1. **§3, "STM32F4 rules ... erase of a 128 KB sector takes 1-2 s on real silicon (spike)"** —
   in Renode the flash is instant when it works at all (review: 9 us per sector). A participant
   cannot learn timing or wear from the emulator; the spec must say the 1-2 s is datasheet
   knowledge only.
2. **§3/§8, program-only-1-to-0** — Renode does not enforce it. The spec's "the driver compares
   the journal sectors before and after each cut" must become the *only* detector of the rule.
3. **§2 and §6, "flash and RAM contents across `machine Reset`"** — the reset macro must reload
   every image, otherwise `machine Reset` halts. The driver script in §6 has to carry the macro.
4. **Torn writes (§6, "power cut ... in the middle of writing")** — a cut never tears a word.
   The spec must schedule cuts between writes and must not claim a torn sector.
5. **§5/§8, secure boot "the bootloader verifies the image"** — only affordable if Q5's cost is
   small; the boot budget and the 40-60 KB image size in §9 need the Q5 number first.
6. New from ota-sp2d: **the flash API offset fault is worth a spec note.** A firmware that passes
   CPU addresses gets `-EINVAL` on every call and a hang, not an error page; the problem
   statement should say the API counts from the flash start.