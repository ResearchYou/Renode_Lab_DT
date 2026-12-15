# SkyPatch spike findings (ota-sp2c, continued by ota-sp2d / ota-sp2d2)

Branch `dev/spike-skypatch`, everything under `factory/spikes/skypatch/`. Base image
`renode-lab/base:zephyr4.4.1-renode1.16.1`, every build, run and test through `./.lab`.
Numbers come from run logs only; each question names its run id. ota-sp2c had 80 minutes and
wrote the partial first version below the line marked "ota-sp2c"; ota-sp2d and its continuation
ota-sp2d2 worked on the flash offsets and the boot chain.

## The flash offset fix (ota-sp2d, step 1)

`app/src/main.c` passed CPU addresses where the Zephyr flash API wants offsets from the start of
the flash device. All calls now go through `foff(addr) = addr - 0x08000000`; the probe helper
takes a CPU address and is the only place that converts; memory-mapped reads (`SELECTOR_ADDR`,
`MARKER_ADDR`, `CANARY_ADDR`) keep the CPU address. `flash_end` is kept as a CPU address again,
because `probe(flash_end, ...)` converts it. `SECTOR_11_ADDR` is really 0x080E0000 (beyond the
1 MiB flash), so its probe writes at offset 0xE0000.

Answers: the offset fix is in place and every one of the 24 `flash_read`/`flash_write`/
`flash_erase`/`probe` calls is wrapped (`probe()` itself wraps, the other three at the call;
memory-mapped reads keep the CPU address), `flash_end` is a CPU address again because
`probe(flash_end, ...)` converts it, and the sector-11 address is corrected to 0x080E0000.
**The flash experiment still does not finish on the cluster**, so Q1's numbers are
`not measured (time)`. The runs after the fix die OOM: Renode is killed by the kernel before
the first log line is collected.

- ota-sp2d-flash-1, `--mem 2Gi`: OOM at 203 s wall, before the build ends.
- ota-sp2d-flash-3, `--mem 4Gi`: OOM at 367 s wall. Its log is the only evidence that the build
  went through: `== flash1` is printed after the link checks, then nothing.
- 12 Gi was refused, the per-container cap is 8 Gi (quota `FailedCreate`).
- ota-sp2d-boot-6, `--mem 6Gi`: OOM at 432 s wall after 40 s in the namespace quota.
- ota-sp2d-boot-8, `--mem 4Gi`: OOM at 360 s wall.

Six runs took about a minute of cluster queue each on top, which is where the clock went.

The growth is about 0.7-1 GB per run second from the first second on (not one aborted
instruction), and the app's first lines are not reached. `STEPS` (the run budget of the script)
is 20 and is not used by the experiment.

To keep a run short the app got `TEST_STEP` (a `#define`, not a build flag): step 1 erases only,
step 2 ends after the erases, step 3/4 write, step 5 does the byte/word/off-partition/buffer/
sector-11 probes and the readback, step 6 is spare. `probe/steps.sh` builds a copy of the app per
step; it built clean once (ota-sp2d-boot-4) and no step run finished.

## Q3 Boot chain — the table entry is started, both slots are picked, then it steps through 0

`APP slot=A`/`B` with `TICK` lines: `not measured`. The chain starts from the vector table, but
the app is not reached. Runs ota-sp2d-boot-9 .. -15, ota-sp2d-step2-1 .. -5.

- ota-sp2d-boot-13: `CPU_RESET_AT` / `PC_AFTER_RESET` / `0x8000000` ("Patching PC 0x8000000 for
  Thumb mode") — the first PC after the reset is the bootloader's reset handler, 0x08000000.
- The app never prints: THUMB code at 0x08000000 waits at a null address (dump below). The
  call is `main` (a Thumb address `0x0800xxxx` from the table) executed from an ARM state
  `cpu Reset` leaves: the bits are read as the modes they are not, so the table's Thumb vector
  does not start the bootloader the way a Cortex-M reset does.
- ota-sp2d-step2-2: markers after the reset are 0x00000000, while the selector written by the
  monitor is 1 in `bootB` at 1 s. `machine Reset` (the macro, the same two `cpu` lines, power
  cut) printed `PC_AFTER_RESET 0x00000000` in every run — the chain does not boot again.
- Monitor readouts behind an `echo` are dropped (a `logLevel -1` line only applies from the next
  line, and as `logLevel -1 <args>` it names an element), so the reset markers are read as
  commands into the log (`--marker-log`); `cpu Trace` is not a cmdlet (`sysbus.cpu Trace` is).

Dump from ota-sp2d-boot-16 (an app appending to it can triple the boot), ota-sp2d-step2-5:

```
23:24:22.4971 [WARNING] sysbus: [cpu: 0x8000180] WriteDoubleWord to non existing peripheral at 0xFFFFFFEC, value 0x0.
23:24:22.4983 [WARNING] sysbus: [cpu: 0x0] ReadByte from non existing peripheral at 0x0.
23:24:22.4984 [ERROR] cpu: CPU abort [PC=0x0]: Trying to execute code outside RAM or ROM at 0x00000000.
```

The generator now starts the bootloader from the table instead of racing `cpu PC 0x08000000`
against the last `LoadELF`:

```
sysbus.cpu VectorTableOffset 0x08000000
sysbus.cpu Reset
sysbus.cpu PC 0x08000000
echo "PC_AFTER_RESET"
cpu PC
```

`machine Reset` then reloads every ELF through `macro reset` and the PC is taken from the table
again.

What the runs showed about Renode 1.16.1 (ota-sp2d-boot-4 .. -6b):

- `sysbus.cpu ResetHandler` does not exist (`sysbus.cpu does not provide a field, method or
  property ResetHandler`), also not as `cpu ResetHandler`.
- All three ELFs load, but `sysbus.cpu VectorTableOffset 0x08000000` is ignored and after
  `cpu Reset` the PC is still `0x0` (`PC_AFTER_RESET` / `0x0`, run ota-sp2d-boot-6b), with
  `cpu: Guessing VectorTableOffset value to be 0x8040100` and
  `PC does not lay in memory or PC and SP are equal to zero. CPU was halted`.
- `machine Reset` (with the macro) loads the same blocks and **also** leaves the PC `0x0`.
- `cpu PC 0x08000000` after the reset does set the PC (it is what started the bootloader in
  ota-sp2c-q13, `Patching PC 0x8000000 for Thumb mode`), so the pair is reset + `PC`. Q3 is
  generated that way now (ota-sp2d-boot-8), but that run OOM'd before the first
  `PC_AFTER_RESET` marker.
- The app's `n0.log` stayed empty in every run: Renode resolves a relative UART file against
  its own cwd (`(monitor)`), not the resc directory. `run()` now `cd`s into the run directory.

`APP slot=A`, TICK spacing, `APP slot=B` with the selector at 1 and the reboot after
`machine Reset`: `not measured (time)`.

## Q4 Evidence dump

`not measured`: no `evidence`/`evidence5` run was reached in ota-sp2d or ota-sp2d2. Open: the
exact `.resc` lines, the output format, wall seconds and peak memory for 1 and 5 machines.

## Q5 Crypto

`not measured` in ota-sp2d2. ota-sp2d-step2-5 hit the same abort as Q1 (`vector digest=0 sig=0
pub=0`, then `CPU abort [PC=0x303EA4C]`), so the SHA-256/ECDSA/RSA cycle counts have no run yet.
The earlier probe number (7.41 M cycles / 44 ms virtual for SHA-256 over 60 KB) still stands.

---

# ota-sp2c first version (kept as written, facts below the line still hold)

## Facts carried in from review (not re-measured)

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

## Q1 Flash — the offset fix is in place, the experiment still stops on the cluster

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

## Q2 Power cut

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

## Q2 Power cut (before the offset fix, ota-sp2c)

`not measured (time)`.

## Q3 Boot chain — the entry point, not the chain

`not measured (time)` beyond: `cpu PC` after the three loads printed `0x0`; Renode starts a loaded
Cortex-M image by reading the ELF *entry* as a Thumb address and patching it, so a PC set right
after the loads can be overwritten by a later `LoadELF`.

## Q4 Evidence dump

`not measured (time)`. Wall and memory per machine: `not measured (time)`.

## Q5 Crypto

`not measured (time)`. The probe app measured 7.41 M cycles / 44 ms virtual for SHA-256 over
60 KB before ota-sp2c.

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