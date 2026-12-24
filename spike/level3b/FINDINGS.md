# yk-05b — level 3 spike (continued run)

Continuation of the cut-off run. START 17:34, run killed 19:24; the earlier run
used 47 of its 110 minutes. Everything below is from this or the earlier run and
quoted verbatim (indented lines are output); `lab-runs/` is deleted as asked, so the
run ids are the only pointer left to the full logs.

## How every run was made

```bash
./.lab run --image renode-lab/yubikey:l3spike --firmware spike/level3b --firmware-path /work/l3 \
  --cpu 1 --mem 2Gi --timeout 900 --id yk-05-<q>-<n> --cmd 'bash /work/l3/run.sh <q1|reset|ref21|watch>'
```

**`--mem` must be 2Gi, not the 1Gi in the task text.** Q2-15, Q2-16, Q2-17 and Q2-18
were all killed by the OOM killer (`the container went over --mem 2Gi`, exit 137);
the same command at 2Gi (Q2-19) peaked at 1 184 440 320 bytes and ran to the end. A
Renode start alone holds ~0.73 GiB, so 1Gi only fits when nothing else runs.

## Q1 — bare-metal flash: works, with two traps — `yk-05-q1-13`, `yk-05-q1-14`

ELF ends at 0x080016D8 (`arm-none-eabi-size`: text 0x15D8), so sector 1 (0x08004000)
is used, as the task allows. `run.sh` prints the size and the section headers.

```
FLASH PROBE: sector first word before erase=0x00000000
FLASH PROBE: program before unlock ok sr=0x00000000 read=0x11112222
FLASH PROBE: unlock=1 cr=0x00000000 sr=0x00000000
FLASH PROBE: erase1 cr=0x0000000A
FLASH PROBE: erase1 sr=0x00000000
FLASH PROBE: erased word0=0xFFFFFFFF
FLASH PROBE: program 32-bit words cr=0x8000000A sr=0x00000000
FLASH PROBE: readback 0x334B5955 0x00000004 0x00000005 ... // FLASH PROBE: readback MATCH
```

Trap 1: before the erase the word reads **0x00000000**, not 0xFF, and a program
into it "succeeds" (`sr=0x00000000`, read-back 0x11112222). A token that trusts
0xFF to find the first free word will write into 0x00 garbage. Only after a real
erase does the word read 0xFFFFFFFF; the same trap shows in q1-14 at
`FLASH PROBE: first word before erase=0x334B5955` / `erased word0=0xFFFFFFFF`
(after the boot's own compact). Erase has to come first, unconditionally.

Trap 2: sector 1 survives a `machine Reset`, but only where nothing else writes.
The token's own flash_probe erases sector 1 again on every boot, so Q2 needs the
probe called after the restore (it is; see Q2).

## Q2 — persistence across the reset: failed in the worker run (`yk-05-q2-20`), passes after review (`cz-yk3-final-reset`)

`run.sh reset` on `firmware/` (Q1 probe plus the yk-04 record format and every
write in `FLASH_SR`): `machine Reset` in the .resc after `HOLD after 6`:

```
16:13:06.4555 [INFO] mockUsb: MOCK_USB_HOST: HOLD after 6
16:14:14.8716 [INFO] mockUsb: MOCK_USB_HOST: RESUME at LOW_NONCE_NOT_FULL
TOKEN: boot YK-MOCK challenge-response      (twice)
TOKEN: restored pairs=0 nonces_seen=0 counter=0     (both boots)
checks OK=21
checks FAIL=3
```

**The 21/3 is not yet a pass.** The 3 failures are exactly Q3's, i.e. the post-reset
token behaves like a RAM-only one:

```
LOW_NONCE_NOT_FULL FAIL expected_status=OK status=OK expected_counter=5 counter=1
REPLAY_DISTANCE_2 FAIL expected_status=ERR_REPLAY status=OK expected_counter=1 counter=2 mac=NONZERO
REPLAY_SAME_SEQ  FAIL expected_status=ERR_REPLAY status=OK expected_counter=2 counter=3 mac=NONZERO
```

(Review: the worker read this as "the restore works, the writes do not". Its own log says
`restored pairs=0 ... counter=0` on both boots, so nothing was restored. The three causes
are in "Review" below; with them fixed the run passes 24/0.)

Q2-19 and Q2-20 are the same run, two epochs apart and with a `run.sh` change between
(only the `checks` lines were added to the `watch` branch). Q2-20 is quoted above.

The earlier run confirmed a variant with 6/0 (`yk-05-q3-1`, `yk-05-q3-2`, same
21/3 `yk-05-q3-3`).

## Q3 — the RAM-only reference must fail — `yk-05-q3-5`

`reference/firmware/` copied unchanged into `ref21/` and run with the same
`run_reset.resc`:

```
16:15:04.6719 [INFO] mockUsb: MOCK_USB_HOST: HOLD after 6
16:16:19.4432 [INFO] mockUsb: MOCK_USB_HOST: RESUME at LOW_NONCE_NOT_FULL
16:16:19.4619 [ERROR] CHECK LOW_NONCE_NOT_FULL FAIL expected_status=OK status=OK expected_counter=5 counter=1 mac=OK
16:16:19.4629 [ERROR] CHECK REPLAY_DISTANCE_2 FAIL expected_status=ERR_REPLAY status=OK expected_counter=1 counter=2 mac=NONZERO
16:16:19.4649 [ERROR] CHECK REPLAY_SAME_SEQ FAIL expected_status=ERR_REPLAY status=OK expected_counter=2 counter=3 mac=NONZERO
checks OK=21
checks FAIL=3
```

**Correction (2026-12-25): this run does not show that `machine Reset` clears the RAM.** The firmware's
own startup code zeroes `.bss`, so a RAM-only token fails either way. On Renode 1.16.1 a `.noinit`
variable survives the reset (SkyPatch chain-reset run); on 1.15.3 it is not measured yet.
`renode/run_test.resc` now fills the RAM. The design does discriminate: these
three, and only these three, fail for a RAM-only token. The level can work this way.
That the Q2 firmware fails the same three means it is not yet ahead of the reference.

## Q4 — write budget

Per accepted AUTH, from the Q2 `record_append`: 12 words of 32 bit (REC_WORDS, a
45-byte record padded), plus the boot record 12 words once per boot. The sector is
128 KiB = 32768 words. The script has 23 requests, 13 of them accepted AUTHs, plus the
one reset. With the format as built (one record per accepted AUTH) that is
13 x 12 = 156 words, plus a 12-word boot record per boot, two boots with the reset:
168 words, 672 bytes. One sector takes 32768 words, so 23 requests and one reset use
about 0.5 % of it and fit by a factor of 195 without an erase. If the ring is never
compacted the sector overflows only after 32768 / 12 = 2730 accepted AUTHs. (The
current boot path compacts, which erases, but that is the token's choice, not a need.)

## Q5 — watchpoint: registers, never fires — `yk-05-q5-55`, `yk-05-q5-57`

`sysbus AddWatchpointHook <addr> <size> Write "<snippet>"` exists on 1.15.3, but the
snippet is **a command list, not a `python` command**: `Print(...)`, `print('x')`,
`Log` and `SetVariable` all fail to tokenize. Passing a Python lambda with a dummy
parameter works. Proven working setup (RAM address, `log` via the sysbus):

```
sysbus AddWatchpointHook 0x20000000 4 Write "(lambda m: m.Log(0, 'HOOKDIRECT'))"
sysbus WriteDoubleWord 0x20000000 5
```

`HOOKDIRECT` is not in the console log of q5-55. Neither was it in q5-57, which puts
the same lambda on the three record words of a full, passing reset run (6 OK). So
registering succeeds and nothing fires or nothing is reported. Everything that was
tried and failed, so the next run need not repeat it:

- snippet as `python` source: `print` is "unexpected token", `\n` inside the
  argument breaks it, `ntoken` at the first identifier;
- `python` block (`python` / code / `end`): "Bad parameters for command python",
  because the `python` command needs an argument;
- a `python`-defined function called from the snippet (q5-56): registers, silent;
- `SetVariable`, `print`, `Console.WriteLine`, `Log` in the body: silent.

The hook runs after the write, so even a working hook could only read the new value
back with `sysbus.ReadDoubleWord`; the old value needs a separate snapshot. Budget
one more Q5 iteration, not five.

## The `.resc` lines of the reset

```
sysbus.mockUsb HoldAfter 6
macro reset "sysbus LoadELF @{elf}"
emulation RunFor "00:00:02"
echo "RESET NOW"
machine Reset
emulation RunFor "00:00:15"
```

`run_reset.resc` in full; `{elf}` is `run.sh`'s token for the firmware under test.

## Level 3 proposal (one page)

**Reset point.** `run_reset.resc` as above: the host holds after request 6 (AUTH_103,
ring at 4 pairs, counter 4), the .resc resets the machine, the host resumes at
request 7. The host keeps `scriptIndex` and `previousCounter` over the reset, so a
counter that goes back fails on its own.

**What must persist.** The counter and the four ring pairs, in flash, and both have
to be *used* after the reboot: request 7 (LOW_NONCE_NOT_FULL, OK only if the ring is
known not to be full) and request 8 (REPLAY_DISTANCE_2, ERR_REPLAY on the pre-reset
pair 0x101/0x21). A token that loses them is caught three times (Q3).

**New checks.** The three above, plus what Q2 needs beyond them so a restore that
only half works is caught: the counter after the reset must be 4, not 1. Add an
`AUTH_FRESH` right after the reset in a variant that has no in-between requests;
today the failure at request 7 is indistinguishable from a lost-only-counter bug.

**What the problem statement must say.** This is the first level where the token gets
reset in the middle of a session, so `ide/problem/problem.md` must: name the hold and
the reset up front ("the host pauses after request 6 and the machine is reset"), say
that RAM is gone, name flash sector 1 as the storage and that soiling it is expected
(the first word reads 0x00, not 0xFF, until it is erased), and say that the counter
and ring pairs have to survive. The flash write rules stay as in the level 2.1 text.

**Known risks to fix before the level ships.**
1. The Q2 firmware does not yet pass the reset (21/3). The level cannot ship until
   it does; the lead is in Q2.
2. `FLASH_SR` is printed by the probe only before the write path, not after the
   first post-reset program. Add that print before trusting any conclusion.
3. The console loses a Python snippet: keep every `run.sh` check on the UART file and
   the host log in `renode.log`, as `run.sh` does now.
4. The boot read-back needs the probe *after* the restore; a probe that erases on
   every boot eats exactly what the level tests.

## Review (renode-factory review, 2026-12-14): three causes, all fixed in `firmware/`

Each one alone keeps Q2 at 21/3; with all three the reset run gives `valid records=5`,
`restored pairs=4 nonces_seen=4 counter=4`, `checks OK=24 FAIL=0` (cz-yk3-final-reset), and
`run.sh q1` still passes (probe readback MATCH, 24/0, cz-yk3-final-q1).

1. **`linker.ld` gave `.bss` a flash load address.** `.data` is `> RAM AT > FLASH`; `.bss`
   had only `> RAM`, so ld placed it at the next flash LMA. `readelf -l`: the second LOAD
   segment had VirtAddr 0x20000000, **PhysAddr 0x080015E0**, FileSiz 0, MemSiz 0x3A30.
   Renode's `LoadELF` loads by physical address and zero-fills MemSiz, so the reset macro's
   `sysbus LoadELF` wrote zeros over 0x080015E0-0x08005010, the start of sector 1. Probe
   (cz-yk3-reset3): sector 1 word 0 was 0x334B5955 before `machine Reset`, still 0x334B5955
   after `machine Reset` with an empty macro, 0x00000000 after a plain `sysbus LoadELF`.
   Fix: `.bss { ... } > RAM AT > RAM`. **The starter and reference `firmware/linker.ld` of the
   challenge have the same layout**: level 3 must ship the fixed one (or load with virtual
   addresses), or every persisted record below the end of that zero-fill is wiped by the
   reset.
2. **`restore_from_flash` threw away the pairs appended since the last boot.** Its first loop
   cut `records` after the *first* boot record (nonce 0); each boot compacts the sector to
   `[pairs..., boot record]` and appends after it, so the next boot dropped every new pair
   and restored the old counter. A torn append already ends the scan by its CRC. With fixes
   1 and 3 but this loop kept: `valid records=5`, `restored pairs=0 counter=0`, 21/3
   (cz-yk3-noloop1). Fix: the loop is removed.
3. **The Q1 probe ran at every boot** (`main` called `flash_probe()` after the restore): it
   erases sector 1 and writes its test pattern over slot 0, so the next boot's scan stopped
   at slot 0 (`first word before erase=0x334B5955`, `valid records=0`, cz-yk3-both1). Fix:
   the call is under `#ifdef Q1_PROBE`; `run.sh q1` builds with `DEFS=-DQ1_PROBE`.

`machine Reset` itself keeps flash (as cz-flash-reset1..3 found for sector 11 with a Zephyr
ELF); what wiped it here was the ELF's load layout. Removed the worker's splice leftovers
(`main.c.orig`, `splice.sh`, `flash_block.c.txt`).

