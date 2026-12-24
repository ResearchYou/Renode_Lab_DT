# `trusted/common`: the SkyPatch reference library and tools

The gateway, the raider, the validator and the host tools use this library for the framing,
image header and boot-state journal of `docs/SCENARIO.md` (sections 3, 4 and 5 item 3). The
station firmware reimplements the same code; this tree is the contract it is compared against.

## Files

| File | Content |
|---|---|
| `common/sp_crc32.c/.h` | CRC-32/IEEE (reflected, poly 0xEDB88320, init and xorout 0xFFFFFFFF) |
| `common/sp_sha256.c/.h` | SHA-256 (FIPS 180-4), streaming and one-shot |
| `common/sp_frame.c/.h` | Section 4 frame build (`0x7E`, header, payload, LE crc32) and byte-at-a-time parser with `crc_errors`, `len_errors`, `sync_skips`; every section 4 payload pack/unpack |
| `common/sp_image.c/.h` | The 1 KiB slot header of section 3: pack, parse, `sp_image_check` (magic, version, slot, load address, size, vector word at 0x80, sha256 over header[0..0x1F] \|\| payload); signature verification is not here |
| `common/sp_journal.c/.h` | The 32-byte journal record (magic, generation, active/pending slot, trial, attempts, security counter, image id, progress, crc32, pad 0xFF) and `sp_journal_newest` over a page image |
| `common/sp_ref.py` | Bit-identical Python mirror of the same functions, plus `verify IMAGE --key PUB` (header, hash and ECDSA P-256 signature) |
| `tests/test_main.c` | C unit tests (CRC, SHA-256 FIPS vectors, frames, payloads, header, journal) |
| `tests/sp_trace.c` | C vector trace compared against `sp_ref.py` |
| `tests/test_equivalence.py` | Requires the C trace and the Python mirror to produce identical text |
| `tests/test_sp_ref.py`, `tests/test_tools.py` | pytest for the Python mirror and the signing tool |
| `tools/sign_image.py` | Signs a slot image (ECDSA P-256 over SHA-256 with the header's sha256 field as the prehashed message); `--dummy N` makes the deterministic payload; `--marker bad` marks the health-check payload; `--truncate N` cuts payload bytes after signing; `--gen-key` creates a key pair |
| `tools/gen_keys.py` | Generates the two committed test keys (`keys/sign.key*.pem`, `keys/forged.key.pem`) |
| `tools/make_images.sh OUT` | Builds v0/v1/v2 for slots A and B, `v2-bad`, `forged` (second key), `truncated` (4 KiB cut, header unchanged) and prints one line per image: name, size, sha256, `verify=ok\|bad`; every image is 32 KiB (1 KiB header + 31,744 B payload, `truncated` 28,672 B) |
| `tools/gen_pubkey.py` | Extracts the 64-byte P-256 public key from `keys/sign.key.pub.pem` into `bootprobe/bootloader/bl_pubkey.h` (public key only, pure Python) |
| `tools/gen_bootprobe.py`, `tools/run_bootprobe.sh` | Boot-chain probe: builds the bare-metal bootloader and the slot A/B Zephyr apps, signs 32 KiB slot images, writes the probe `.resc` and runs one probe case (sp-08) |
| `bootprobe/bootloader/` | Bare-metal bootloader in sector 0: `bl_main.c` (active-slot word, slot choice, verify log, `BOOT_HALT`), `bl_verify.c` (header, SHA-256, p256-m ECDSA), `bl_hw.c` (USART2 polling, SysTick time, `jump_to`), `startup.c`, `linker.ld` (16 KiB sector 0), `stubs/` for p256-m headers; no Zephyr, `-Os` |
| `bootprobe/app/` | Zephyr slot application built twice (`slot_a.conf` 0x20400, `slot_b.conf` 0x40400): prints `APP slot=A\|B version=<v> uptime_ms=<n>` 5 times, echoes USART3 bytes + 1 from the RX interrupt, writes the reset-evidence pattern and sector-2 word at 3 s |
| `tools/check_skypatch.py` | Validator of the 11 spec section 7 checks over the gateway log, power-cut driver log, station logs and the final flash dumps; writes `results.json` and `report.html` with labkit and exits 0 only when all 11 pass (`--help` shows the inputs) |
| `tools/check_transfer.py`, `tools/tests/test_check_transfer.py` | Gateway transfer checker (sp-04a) and its synthetic tests |
| `tools/gen_resc_run.py` | Winter run script generator: 3 stations, repeated v2 offers, the st-A/st-B/st-C power cuts and the 12 monitor-read flash dumps (sp-06) |
| `tools/run_winter.sh` | Runs the winter cuts/dumps on the cluster and prints the DRV lines, st-A resume GETs, done lines and winter: PASS/FAIL |
| `tests/test_winter_tools.py` | Tests for the generator cut conditions and the generated .resc cut/dump commands |
| `tools/tests/test_check_skypatch.py` | One synthetic set passing all 11 checks and one failing set for each check, each failing exactly that check |
| `keys/` | Committed test keys: `sign.key.pem` / `sign.key.pub.pem` (fleet test key), `forged.key.pem` / `forged.key.pub.pem` (attacker key) |

## Conventions

- C11, the C standard library only; no Zephyr, no allocation, no printing, no libm. Every
  `common/*.c` compiles for Cortex-M4 with
  `arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb -mfloat-abi=hard -mfpu=fpv4-sp-d16 -O2 -Wall -Wextra -Werror`.
- All integers on the wire and in flash are little-endian. The section 4 payload layouts are in
  the table in `docs/SCENARIO.md` section 4 and in `common/sp_frame.h`.
- The parser takes one byte per call and never blocks: it returns 1 with a payload pointer into
  its own buffer (valid until the next call) on a good frame, 0 otherwise. A CRC failure drops
  the sync byte and rescans the rest of the buffer from the next `0x7E`; a length over
  `SP_MAX_PAYLOAD` is a `len_errors` at once.
- The image signature is the 64-byte `r||s` (big-endian, 32 bytes each) at header offset 0x40,
  ECDSA P-256 over the header's 32-byte sha256 field (`header[0x20..0x3F]`, which is
  `sha256(header[0..0x1F] || payload)`). The `cryptography` package on the image (51.0.1) is the
  crypto used; `ecdsa` is not installed and the `openssl` CLI is not needed.
- `sp_ref.py` follows the C code literally so `tests/test_equivalence.py` can compare them line
  for line. Change both together.
- Test keys in `keys/` are test keys only; the signing key never goes into an image.
- Station rules (spec-owner decisions, implemented by the reference and expected of a
  participant):
  - The security counter rule is "not lower than the stored counter": an image (and an
    OFFER) with `security_counter >= stored` is accepted, only a lower one is rejected with
    RESULT code 2. Equal is accepted because `v2-bad` carries counter 2 like `v2`.
  - A station ignores offers while a trial boot is pending or an update reset is pending
    (between RESULT ok and the reset); the gateway's repeated v2 offers must not overwrite
    the slot a trial or rollback depends on.

## Build and test

Everything runs on the cluster, never on a workstation:

```bash
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware trusted --firmware-path /work/trusted --cpu 1 --mem 1Gi --id <tag>-pytest --out ~/lab-runs/<tag>/pytest --cmd 'cp -r /work/trusted /tmp/t && cd /tmp/t/tests && make -s && ./test_main && make -s sp_trace && cd .. && python3 -m pytest -q -p no:cacheprovider tests tools/tests'
```

The tests build `test_main` and `sp_trace` with `make` in `tests/`, then run the C unit tests and
pytest (`tests/test_equivalence.py`, `tests/test_sp_ref.py`, `tests/test_tools.py`,
`tests/test_gateway_tools.py`, `tests/test_winter_tools.py`, `tests/test_bl_verify.py`,
`tools/tests/test_check_transfer.py`, `tools/tests/test_check_skypatch.py`).
`tests/test_bl_verify.py` compiles `bootprobe/bootloader/bl_verify.c` with real p256-m on the
host (`bl_verify_host.c`) and checks good rc 0, forged rc 1, wrong slot rc 3, flipped payload
byte rc 6, size beyond the slot rc 4 and the generated public-key header. `test_main` prints `PASS`/`FAIL` per test and a summary
and exits 0 only when all pass. (There is no `./.lab` wrapper in this worktree; `lab` is the
cluster command.)

ARM check:

```bash
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware trusted --firmware-path /work/trusted --cpu 1 --mem 1Gi --id <tag>-arm --out ~/lab-runs/<tag>/arm --cmd 'cd /work/trusted/common && for f in *.c; do arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb -mfloat-abi=hard -mfpu=fpv4-sp-d16 -O2 -Wall -Wextra -Werror -c "$f" -o /tmp/x.o || echo "ARMFAIL $f"; done; echo arm-done'
```

## `make_images.sh` output

Run `sp08-tests1` (`bash tools/make_images.sh /tmp/img`, signatures deterministic per RFC 6979,
so two runs print the same lines; the image is 32 KiB: 1 KiB header + 31,744-byte payload, and
`truncated` cuts 4 KiB after signing):

```
v0-a 32768 e3db7089f7765a36cd032817334ddabbacb2dd693ac483655fb85e51b516f07e verify=ok
v1-a 32768 124f745509b23de4b0a061ccef4ce77798926df174adfda15b7572e2421af28a verify=ok
v2-a 32768 747274452ec3d2957758e03e55fed6d9abeefd6f13ec9a9c9284ae4cbbc6f547 verify=ok
v0-b 32768 22200fe28ce658614ef750dcc6846f9ab43f1d8110791b39da0327be2f1a687b verify=ok
v1-b 32768 3d40b314ad6da6133ef8db9bec6e7ba5fc4bc25803aeca91997d4ff5df6a4a21 verify=ok
v2-b 32768 f00f8ce783af615a3c65affe2e833c0fdfa563dbbb1068bda0ca86bbab8be81a verify=ok
v2-bad 32768 3c6fc5caa32ad30e3ed4f4da9462bcc596c732dfa5bfb912ea44ad51d85ced9b verify=ok
forged 32768 cb797b407d6a737c5fe3dcf104302e8be44d1b811b18e2dd0fd89c029dac5d47 verify=bad
truncated 28672 d391580b5626ac9a50855a2ab9ab854c395bf210b3ab6bbe610ff8a6f6eb0743 verify=bad
```

Signing uses deterministic nonces (RFC 6979, `deterministic_signing=True` in `tools/sign_image.py`),
so every column, the sha256 included, is the same on every run.

## Gateway

`trusted/gateway/` is the n3 update server (stm32f4_disco, USART3 radio hub, USART2 log) and
`trusted/teststation/` a trusted stand-in station. `bash trusted/tools/run_gateway.sh N` builds
both, runs `make_images.sh`, writes the `.resc` with `gen_resc_gw.py` (gateway n3, N stations
n0..n1 on the hub `radio`, images and plan table in the gateway's flash, role words at
0x080FC000) and runs Renode. Gateway flash: images v1-a, v1-b, v2-a, v2-b, v2-bad at
`0x08080000 + i * 0x10000` (`i = 0..4`, `sp_plan_table.h`), the plan table at `0x080E0000`
(word 0 count, then per entry `t_ms`, `station`, image index). The plan offers image 3 (v2-b)
to stations 1..N at 5 s; a station's HELLO says which slot it runs from.

Gateway log (one line per frame sent or received; `t` = virtual microseconds):

```
GW t=<us> tx|rx <TYPE> st=<id> <fields>
GW t=<us> rx HELLO st=<id> ver=<v> slot=<s> counter=<c>
GW t=<us> tx OFFER st=<id> ver=<v> counter=<c> size=<n> slot=<s> id=<i>
GW t=<us> rx GET st=<id> id=<i> off=<o> max=<m>
GW t=<us> tx DATA st=<id> id=<i> off=<o> len=<n>
GW t=<us> rx RESULT st=<id> id=<i> code=<c>
GW t=<us> rx CONFIRMED st=<id> ver=<v> slot=<s> id=<i>
GW t=<us> tx STATUS? st=<id>
GW_CRC_BAD t=<us>
```

Test station log: `TS t=<us> BOOT st=<id>`, `TS t=<us> OFFER_RX id=.. ver=.. slot=.. size=..`,
`TS t=<us> GET id=.. off=.. max=512`, `TS t=<us> RETRY off=.. n=..`,
`TS t=<us> ABORT st=<id> bytes=<n>`, `TS t=<us> st=<id> done bytes=<n> sha=<ok|bad>`.
`check_transfer.py [--virt-s S] n3.log n0.log ...` prints one line per station
(`st=<id> bytes=<n> done_s=<virtual s> sha=<ok|bad>`), `window_max=<bytes> limit=1920
virt_s=<S>` and `transfer: PASS|FAIL`; it judges within `VIRT_S`, ignores frames at or after
`VIRT_S`, and a station not done before `VIRT_S` is `not-done st=<id> transfer still running
at VIRT_S=<S>s` (FAIL).

### VIRT_S

`run_gateway.sh N` runs for `VIRT_S` virtual seconds, default `15 + 35 * N` (50 for one station,
85 for two, 120 for three), settable from the environment (`VIRT_S=12 bash tools/run_gateway.sh
1`); `gen_resc_gw.py --seconds` writes it into the `.resc` (its own default is 50, matching
`check_transfer.py`'s `DEFAULT_VIRT_S`). One 32,768-byte image is ~17.1 s of airtime at
1,920 B/s plus the pacing gaps, so 50 s lets a one-station transfer finish. The default arithmetic
is tested by `tests/test_gateway_tools.py` (`run_gateway.sh --print-default-virt-s N` prints it
without building or running Renode).

### Runs

The measurement sections below (sp-04a, sp-05, sp-06, sp-07) were measured with the former
62 KiB image (62,464 B: 1 KiB header + 61,440 B payload); the image is now 32 KiB (32,768 B:
1 KiB header + 31,744 B payload).

All on `renode-lab/base:zephyr4.4.1-renode1.16.1`, 4 CPU / 4 GiB. Numbers are from the
`@@LAB_METRICS@@` lines and `run_gateway.sh`'s `wall_ms`/`peak_kib`. The old `sp04a-one*` runs
used `VIRT_S=30` and closed Renode's stdin; they stopped after ~38 KB of the 62,464-byte image
(`not-done st=1 transfer still running at VIRT_S=30s`, `window_max=1640 limit=1920 virt_s=30`).

| run | N | result | wall (`cmd_seconds`) | memory peak |
|---|---|---|---|---|
| `sp04a-one` (first, before the polled-RX fixes) | 1 | FAIL, still running at 30 s | 111.656 s (wall_ms=97603, peak_kib=1728132 in `sp04a-dbg`) | 1,837,727,744 B (1.837 GB) |
| `sp04a-one-g` (RX polled, noise injection) | 1 | FAIL, same point | 111.447 s (wall_ms=85568, peak_kib=1624948 in `sp04a-dbg4`) | 1,816,092,672 B (1.816 GB) |
| `sp04a-one-h` (RX drained while pacing) | 1 | FAIL, same point | 121.726 s | 1,831,735,296 B (1.832 GB) |
| `sp04a-one-i` (older-GET drop, 10 retries) | 1 | FAIL, 75 DATA, 38,400 bytes | 117.189 s (wall_ms=71868, peak_kib=1558608 in `sp04a-dbg7`) | 1,825,431,552 B (1.825 GB) |
| `as-sp-gw-n1` (default `VIRT_S` unevaluated) | 1 | FAIL exit 2, `VIRT_S must be a positive integer (got '15 + 35 * N')` | - | - |
| `as-sp-gw-n1-v50` (`VIRT_S=50`, closed stdin) | 1 | PASS (`transfer: PASS`, `st=1 bytes=62464 done_s=45.228 sha=ok`) | 169.97 s (cmd 165.469 s; Renode `wall_ms=136015`) | 2,391,740,416 B peak (Renode `peak_kib=2291332`) |
| `as-sp-gw-n3-v120` (`VIRT_S=120`, closed stdin) | 3 | FAIL OOMKilled at 4 GiB | 333.63 s | killed at 4 GiB |
| `sp05-rv-gw1` (default `VIRT_S`, stdin held open) | 1 | PASS (`transfer: PASS`, `st=1 bytes=62464 done_s=45.228 sha=ok`) | 163.41 s (cmd 157.627 s; Renode `wall_ms=131389`) | 788,733,952 B (0.79 GB) |

### Three stations, launch mode and the collision fix (sp-06)

`SP_RENODE_MODE` selects Renode's launch mode (`hold` default, `plain`, `eof`). The three
baseline 120 s three-station runs (all on the base image, `--mem 6Gi`, before any protocol fix;
first GET = first `GW ... rx GET st=N` line in `n3.log`):

| run (mode) | Renode wall | peak memory | first GET st=1/2/3 | check_transfer |
|---|---|---|---|---|
| `sp06-n3-hold` (stdin held) | 659.869 s | 0.72 GB (`peak_kib=718296`) | 20.904 s / none / none | FAIL: aborts st=1,2,3, bytes=0 |
| `sp06-n3-plain` (stdin held + `--plain`) | 684.882 s | 0.76 GB (`peak_kib=761120`) | 20.904 s / none / none | FAIL: aborts st=1,2,3, bytes=0 |
| `sp06-n3-eof` (stdin at EOF) | OOMKilled at 473.62 s | killed at 6 GiB | no logs survived the kill | none (killed) |

Why no transfer started: the three stations transmitted in lockstep on the shared hub, so their
bytes interleaved and corrupted each other. All three sent `TS t=15204000 GET id=3 off=0
max=512` at the same timestamp (`n1.log`/`n2.log`), retried every 300 ms at the same instants,
and every station also transmitted while the gateway was still sending its back-to-back
`GW t=7000000/7004000/7009000 tx OFFER` frames; the gateway saw `GW_CRC_BAD` bursts and
duplicate `GW t=35303000 rx GET st=1 ...` frames, and the stations logged `TS ... CRC el=...`
and `le=...` as the parser swallowed the corrupted traffic. The fix (no protocol change):
listen-before-talk on both sides. Stations send after 4 ms of channel silence and in a
rotating id-order slot (`QUIET_US=4000`, `TX_SLOT_US=8000`, winner from the last observed
frame, edited teststation/src/main.c); the gateway starts a frame only after 3 ms of silence
(`GW_QUIET_US=3000`) and answers GET with at most 464 payload bytes (`DATA_CHUNK_MAX=464`) so
four 480-byte wire frames fit the 1920-byte 1 s air budget exactly (4 x 480 = 1920) instead of
three 528-byte frames (1584). With that fix both runs pass:

| run | duration | Renode wall | peak memory | done_s st=1 / 2 / 3 |
|---|---|---|---|---|
| `sp06-n3` | 120 virtual s | 729.917 s | 0.72 GB (`peak_kib=720920`) | 110.326 / 111.230 / 111.497, all `sha=ok` |
| `sp06-n3b` | 120 virtual s | 728.006 s | 0.72 GB (`peak_kib=719308`) | 110.326 / 111.230 / 111.497, all `sha=ok` |

The default launch mode is `hold`: it was the faster of the two hold modes in the table and
stays far under 6 GiB; `eof` grows Renode's heap with wall time and was OOMKilled at 6 GiB.

### Winter cuts and dumps (sp-06)

`trusted/teststation/` now writes every received chunk to slot B (erasing sector 6 once) and
keeps a one-word progress marker in reserved sector 3 so `machine Reset` loses RAM but keeps
the partial slot; it re-hashes the slot at the end and resumes from the marker after the
gateway offers v2 again (plan entries every 4 s). It is a stand-in, not the reference
bootloader: it does no signature check, writes no boot-state journal records (sectors 1-2 stay
blank), has no trial boot, rollback or CONFIRMED frame, and after a reset the driver writes
the cut time to flash sector 4 so the fresh boot's `TS t=` lines stay in the run timeline
while its own uptime restarts (`BOOT ... uptime_us=0`).

`bash trusted/tools/run_winter.sh` runs `gen_resc_run.py`: the driver watches the gateway's
`GW t=` UART lines, resets only the target station with `mach set nX; machine Reset` (macro
reset reloads the ELF and the NVIC clock), and emits the `DRV`/`FLASH` formats of the table
above. st-A is cut at its first GET past 40 % (offset 25056, 40.11 %), st-C 2 ms after its
rx RESULT ok, st-B at 40 s; at 120 s it dumps each station's sectors 1, 2, slot A head and
slot B head with `sysbus.ReadBytes` (12 `FLASH` blocks). `check_skypatch.py` parses the real
logs (results.json written, no traceback); checks needing the raider (forged, downgrade,
truncated, rollback) and the bootloader journal (commit-cut, trial-cut, all-updated) still
fail or cannot be judged, as expected.

### Run cost (sp-07)

All Part A runs use the base image, `--firmware . --firmware-path /work --cpu 2 --mem 6Gi`,
20 virtual seconds, three stations and one run at a time; the command is
`cd /work/trusted && VIRT_S=20 bash tools/run_gateway.sh 3` with the id below
(`--out ~/lab-runs/sp07/<id> --collect /tmp/sp-gw/run`). Wall is the `wall_ms=` line printed by
`run_gateway.sh` (Renode only, not build); bytes per station are the highest `TS ... PROGRESS
st=N off=` (or last received DATA offset + length, identical when no progress line was due)
before t=20 s. Factor is baseline wall / change wall; the air column is total bytes across the
three stations against the baseline total 26,448 B (2 % = 529 B).

| change | run | Renode wall (s) | factor | bytes st1 / st2 / st3 at 20 s | total vs baseline |
|---|---|---|---|---|---|
| baseline (`WORK_LOOP_US=250`, tick 10 kHz, per-byte `k_usleep(100)`, polled RX, full log) | `sp07-pa-base` | 139.482 | 1.00 | 8816 / 8816 / 8816 | 26,448 (1.00) |
| tick 2000 Hz, whole-tick per-byte sleep (`BYTE_TIME_US=500`, `WORK_LOOP_US=500`, `k_usleep(500)`) | `sp07-pa-tick2000` | 44.546 | 3.13 | 4176 / 4176 / 4176 | 12,528 (-52.6 %) |
| tick 2000 Hz, `k_sleep(K_TICKS(1))` per byte | `sp07-pa-tick2000b` | 42.096 | 3.31 | 4176 / 4176 / 4176 | 12,528 (-52.6 %) |
| tick 2000 Hz, `k_sleep(K_TICKS(1))` every 5 bytes (one tick keeps the 200 us/byte pace of the 10 kHz build) | `sp07-pa-tick2000c` | 45.692 | 3.05 | 9280 / 8816 / 6960 | 25,056 (-5.3 %) |
| byte pacing per frame (one `k_usleep(len * 100)` instead of per byte, both sides) | `sp07-pa-frame` | 120.080 | 1.16 | 8816 / 9280 / 7888 | 25,984 (-1.75 %) |
| `WORK_LOOP_US=1000` | `sp07-pa-work1000` | 99.372 | 1.40 | 8816 / 8352 / 8816 | 25,984 (-1.75 %) |
| RX interrupt gives a semaphore; main loop blocks on it (event-deadline timeout) instead of polling | `sp07-pa-irq` | 118.631 | 1.18 | 8816 / 8816 / 8352 | 25,984 (-1.75 %) |
| logging reduced to the lines `check_skypatch.py` / `check_transfer.py` read (no TS DATA/POLLS/RETRY/OFFER/CRC/DATA_DROP, no GW_DBG) | `sp07-pa-log` | 134.585 | 1.04 | 8816 / 8352 / 8816 | 25,984 (-1.75 %) |
| station progress-marker save skipped (no sector-3 erase/write per chunk; fires only on an exact 8 KiB offset, so none at 20 s) | `sp07-pa-prog8k` | 145.767 | 0.96 | 8816 / 8816 / 8816 | 26,448 (1.00) |
| combination (tick 2000 Hz + per-frame whole-tick pacing + RX semaphore blocking + `WORK_LOOP_US=1000` + reduced log) | `sp07-comb20` | 35.439 | 3.94 | 8816 / 8352 / 8816 | 25,984 (-1.75 %) |

The tick-2000 Hz row halves the air rate on its own: a 2 kHz whole-tick sleep costs two ticks
(1 ms, `k_usleep(500)` and `k_sleep(K_TICKS(1))` alike), so a 480-byte DATA frame takes 480 ms
and only two 1920-byte windows' worth of frames fit in 1 s. Grouping five bytes per tick keeps
the baseline 96 ms frame time but the 1 ms loop granularity changes the station retry timing
(9280/8816/6960). Per-frame pacing, by contrast, is a single sleep of `len * 100 us` (a whole
96 ticks for a 480-byte frame at 2 kHz) and keeps the air-rate total within 2 %; the small
per-station differences at 20 s are just which frame crossed the t=20 s line. Progress-marker
flash erase/write per 464-byte chunk is not a cost in Renode (skipping it did not help; the
difference is within run-to-run noise); logging is only a few percent. The dominant cost is the
10 kHz tick plus 250 us polling on four machines, then per-byte sleeps.

Driver cost (same base image and command, `WINTER_SECONDS=20 WINTER_HOOK_ONLY=0
WINTER_SLICE_MS=N bash tools/run_winter.sh`, baseline firmware; `wall_ms=` is Renode only):

| driver mode | run | Renode wall (s) | vs no-driver baseline (139.482 s) | peak (KiB) |
|---|---|---|---|---|
| slices 1 ms | `sp07-drv-s1` | 153.320 | +13.838 | 918,304 |
| slices 5 ms | `sp07-drv-s5` | 129.079 | -10.403 | 746,080 |
| slices 10 ms | `sp07-drv-s10` | 136.508 | -2.974 | 741,224 |
| hook only, no slicing (optimized firmware, full 120 s winter) | `sp07-winter` | 205.537 | vs `sp07-n3` 190.807 s without driver (+14.730 s) | 770,488 |

The 5 ms and 10 ms walls are within the few-percent run-to-run noise of the no-driver
baseline; only 1 ms slicing adds measurable cost (about 14 s per 20 virtual s). The hook-only
driver is measured on the full winter run below: it uses no `emulation RunFor` slicing, runs
one `RunFor` of 120 s, and cuts from the gateway UART2 line hook (`AddLineHook`) alone; the
st-A cut lands at the same gateway GET offset (`off=25056`, 40.11 % of 62464) as the sliced
driver (`sp06-winter2`), and the st-B/st-C cuts fire on the first gateway line at/past 40 s
and on st-C's `rx RESULT code=0` line (`DRV t=40019000 CUT st=2 reason=trial`,
`DRV t=48179000 CUT st=1 reason=durable-40 off=25056`,
`DRV t=114257000 CUT st=3 reason=commit`). The hook callback imports a generated
`sp_hook.py`; calling a function defined in the `.resc` `python` snippet directly by name
from `AddLineHook` gave `name 'hook_line' is not defined` (`sp07-winter` first attempt).

### Run cost after the fix (sp-07 Part B)

Firmware changes kept the section 4 frame/protocol and the 1920 B/s window unchanged:
`CONFIG_SYS_CLOCK_TICKS_PER_SEC=2000` on both images; per-frame whole-tick pacing (one
`k_sleep(K_TICKS(ceil(len * 100 us / 500 us)))` after writing the whole frame, both sides);
RX interrupt giving a semaphore with the main loop blocking on it at event deadlines instead
of polling; `WORK_LOOP_US=1000`; and logging reduced to the lines the two checkers read (same
lines, no TS DATA/POLLS/RETRY/OFFER/CRC/DATA_DROP or GW_DBG lines). `bash tools/run_winter.sh`
now defaults to the hook-only driver (`WINTER_HOOK_ONLY=1`,
`WINTER_HOOK_ONLY=0 WINTER_SLICE_MS=N` for the sliced driver).

| run | command | Renode wall | peak memory | result |
|---|---|---|---|---|
| `sp07-n3` | `cd /work/trusted && bash tools/run_gateway.sh 3` | 190.807 s (`wall_ms=190807`) | 756,036 KiB | `transfer: PASS`; `st=1 bytes=62464 done_s=111.148 sha=ok`, `st=2 ... 110.143`, `st=3 ... 110.261`; `window_max=1920 limit=1920` |
| `sp07-n3b` | same | 191.590 s (`wall_ms=191590`) | 753,172 KiB | identical done_s=111.148/110.143/110.261; PASS |
| `sp07-winter` | `cd /work/trusted && bash tools/run_winter.sh` | 205.537 s (`wall_ms=205537`) | 770,488 KiB | `winter: PASS`; 3 cuts (`DRV t=40019000 CUT st=2 reason=trial`, `DRV t=48179000 CUT st=1 reason=durable-40 off=25056`, `DRV t=114257000 CUT st=3 reason=commit`); st1 resumes at `off=25056`; all `done bytes=62464 sha=ok`; `check_skypatch.py`: PASS resume-after-cut (`st=1 resumed at 25056 >= durable 25056; bytes=62928 limit=78080`), erase-discipline, airtime (`st1 74853/97792`, `st2 74706/97792`, `st3 74206/97792`), no-halt; no traceback |

Why the three `done_s` values moved from sp06's 110.326/111.230/111.497: the transfer still
takes ~105 s of airtime (3 x 62464 B at 1920 B/s shared), but whole-frame pacing plus the
2 kHz tick/event loop changes when a frame crosses a 1 s air-window edge and which station
wins a stale-GET race; st2/st3 finish 1.09/1.24 s earlier and st1 0.82 s later (all within
3 s), and the repeated run is identical to the millisecond. Peak memory is unchanged (~0.75 GiB).

### Part C: full shift cost by image size

Measured air rate: `sp07-n3` `/work/trusted` gateway `window_max=1920 limit=1920` (wire
bytes/s, the section 4 limit); effective payload rate for three stations is 3 x 62464 B /
(111.148 - 5) s = 1765 B/s (4 x 464 B DATA per 1 s window = 1856 B/s ceiling, the rest is
OFFER/STATUS/frame gaps). One full shift as SPEC section 6 describes needs three station
images (3 x S), the v2-bad push to st-B (S), the forged stream to st-B (S) and the truncated
v2 to st-C (S - 4 KiB): 6S - 4 KiB of image air, plus 20 s of protocol/boot/cut/trial-crash
fixed time (5 s first offer, three 3 s trial crashes, three reset boots, verify). Virtual
seconds = (6S - 4096) / 1765 + 20. Renode wall at the measured speed of `sp07-winter`
(205.537 s / 120 virtual s = 1.713 wall s per virtual s; `sp07-n3` was 1.590):

| image size S | full-shift air | full-shift virtual s | Renode wall at 1.713x |
|---|---|---|---|
| 62 KiB (62464 B, today) | 370,688 B | 230 s | 394 s |
| 32 KiB (32768 B) | 192,512 B | 129 s | 221 s |
| 16 KiB (16384 B) | 94,208 B | 73 s | 125 s |

At 62 KiB the full shift (with all raider attempts and the v2-bad rollback) is longer than
today's 120 s three-station cut run and costs ~394 s wall, over the contract's 5 minutes;
32 KiB fits (221 s) and 16 KiB leaves large margin (125 s).

### Boot chain probe (sp-08)

`trusted/bootprobe/bootloader/` is a bare-metal bootloader linked in sector 0 only
(0x08000000..0x08003FFF) and built without Zephyr with `arm-zephyr-eabi-gcc` from the SDK at
`/opt/zephyr-sdk/gnu/arm-zephyr-eabi/bin` at `-Os -ffunction-sections -fdata-sections
-Wl,--gc-sections`; it links `trusted/common/sp_image.c`, `sp_sha256.c`, p256-m.c from
`/opt/zephyrproject/modules/crypto/tf-psa-crypto/drivers/p256-m/p256-m/` and the generated
`bl_pubkey.h` (the 64-byte public key only). `bl_main.c` reads the active-slot word at
0x08004000 (`0xFFFFFFFE` = A, `0xFFFFFFFC` = B, standing in for the journal), verifies that slot
and on failure the other (secure boot), logs
`BL t_us=<n> verify slot=<A|B> rc=<0|RESULT> sha_us=<n> sig_us=<n>`, then `BL jump slot=<A|B>`
or `BOOT_HALT`. `bootprobe/app/` is the Zephyr 4.4.1 application for `stm32f4_disco`, built twice
with `CONFIG_FLASH_LOAD_OFFSET=0x20400` (slot A payload at 0x08020400) and `0x40400` (slot B
payload at 0x08040400), signed by `sign_image.py --payload` into 32 KiB slot images.

`bash tools/run_bootprobe.sh <case>` builds the bootloader and both apps, pads each Zephyr
`zephyr.bin` payload to 31,744 B (so the signed image is 32,768 B), signs slot A as v1 (0x10000),
slot B as v2 (0x20000) and the forged images with `forged.key.pem`, generates the `.resc` with
`gen_bootprobe.py` and runs Renode for one case: `chain-a`, `chain-b`, `chain-reset`,
`chain-badsig`, `chain-badhash`, `chain-none`. One machine: the `.resc` fills sectors 1-2 and
slots A/B (288 KiB) with 0xFF using two `sysbus LoadBinary` calls of 0xFF files (32 KiB at
0x08004000 for sectors 1-2 and 256 KiB at 0x08020000 for slots A/B), loads the slot images with
`sysbus LoadBinary`, writes the active word at 0x08004000, and defines
`macro reset "sysbus LoadELF @<bootloader>; sysbus.nvic Frequency 168000000"` so `machine Reset`
reloads only the bootloader ELF. `chain-reset` resets at 3.5 s after the app's 3.0 s flash writes
(64-byte pattern 0xA0..0xDF at inactive-slot offset 0x8000 = 0x08048000 and word `0x53503038`
at sector 2 0x08008000), reads both with `sysbus.ReadBytes`/`ReadDoubleWord` before and after,
and runs another 2 s (second `BL` block, second boot). Time base in the bootloader is a
free-running SysTick 24-bit down counter at 168 MHz (no interrupt), read and accumulated by
`bl_time_us()`; in `sp08-clk` DWT `CYCCNT` stayed 0 (not modelled) while SysTick advanced
1,680,006 cycles for a 1,680,000-cycle wait (10.000 virtual ms) and Renode's
`ElapsedVirtualTime` was 0.100000 s. `SP_WALL_TIMING=1` builds with `-DBL_TIMING` and adds
USART2 line-hook timestamps (`wall.txt`, `app_time.txt`).

Measured numbers:

| measure | value | run |
|---|---|---|
| bootloader size (`arm-zephyr-eabi-size` text+data, sector 0 = 16,384 B) | 5,800 B text + 0 B data = 5,800 B (bss 16 B) -> 35 % of sector 0 | `sp08-chain-a` |
| SHA-256 over the 32 KiB image (31,776 B = header[0..0x1F] \|\| 31,744 B payload) | 16.647 virtual ms; 10.821 Renode wall ms | virtual `sp08-chain-a`, wall `sp08-timing` |
| one ECDSA-P256 verify (p256-m) | 73.477 virtual ms; 121.716 Renode wall ms | virtual `sp08-chain-a`, wall `sp08-timing` |
| app size per slot | `zephyr.bin` 19,704 B (ELF text 19,556 + data 148, bss 7,451) per slot; signed slot image 32,768 B (padded payload 31,744 B) | `sp08-chain-a` |
| time from reset to first `APP` line | 1,191.1 virtual ms (`00:00:01.191100000` at the `APP slot=` line hook) | `sp08-timing` |
| fill 288 KiB (sectors 1-2 + slots A/B) to 0xFF with two `sysbus LoadBinary` commands | 19.4 ms wall (no virtual time advanced) | `sp08-chain-reset` |

Probe results (all exit 0, `bootprobe: PASS`): `sp08-chain-a` active A, both slots verify
(`BL t_us=90135 verify slot=A rc=0 sha_us=16647 sig_us=73477`, `BL jump slot=A`), five
`APP slot=A version=65536 uptime_ms=1001..5005` lines one second apart, USART3 echo
`42317a01ff` for injected `41 30 79 00 FE`; `sp08-chain-b` the same in slot B
(`slot=B version=131072`, echo `42317a01ff`); `sp08-chain-reset` second `BL` block and
`BL jump slot=A`, flash reads show pattern `A0..DF` and word `53503038` before and after
`machine Reset`; `sp08-chain-badsig` `verify slot=A rc=1` then `verify slot=B rc=0` and
`BL jump slot=B` with `APP slot=B`; `sp08-chain-badhash` one payload bit flipped after load
gives `verify slot=A rc=6 sha_us=16647 sig_us=0`, then slot B verified and started;
`sp08-chain-none` both forged: `verify slot=A rc=1`, `verify slot=B rc=1`, `BOOT_HALT`, no
`APP` line in 5 s.

**RAM across `machine Reset`:** with the reset macro reloading only the bootloader ELF, RAM is
not cleared in Renode: in `sp08-chain-reset` the app's `__noinit` boot word printed
`APP ram_boot=1` before the reset and `APP ram_boot=2` after it, while the flash reads were
unchanged and the bootloader ran again from reset. The earlier flash-probe "RAM cleared" result
came with the app ELF itself reloaded by the reset macro (which overwrites/zeros RAM contents);
later journal/trial-boot code must not assume RAM is zero after a power-cut `machine Reset`.

### Validator (sp-05)

`trusted/tools/check_skypatch.py` checks the 11 rules of spec section 7 over synthetic logs:
the gateway log (existing `GW`/`GW_CRC_BAD` lines), the power-cut driver log (`DRV` lines),
station logs (`TS` lines) and the final flash dumps (`FLASH` lines):

```bash
python3 trusted/tools/check_skypatch.py --gateway n3.log --driver driver.log \
    --station stations.log --flash-dir flash/ --output /workspace/output
```

It writes `results.json` and `report.html` with labkit and exits 0 only when all 11 checks pass.
Every failure names the station, the event and the log line that proves it. The gateway and test
station lines are the formats above; the new lines for events no node logs yet are:

| line | who writes it | fields |
|---|---|---|
| `DRV t=<us> CUT st=<id> reason=<label>` | power-cut driver before `machine Reset` | `t` virtual microseconds; `st` 1..3; `reason` token (`durable-40`, `commit`, `trial`) |
| `TS t=<us> PROGRESS st=<id> off=<bytes>` | station update agent when it persists `ota_progress` to the journal | `st` 1..3; `off` durable byte offset |
| `TS t=<us> ERASE st=<id> sector=<n>` | station bootloader/app flash code on every sector erase | `st` 1..3; `sector` 0..11 (sectors 1-2 journal, 5 slot A, 6 slot B) |
| `TS t=<us> BOOT st=<id> ver=<v> slot=<s> trial=<0\|1> attempts=<a> id=<image>` | station bootloader before jumping to a slot | `ver` full `major<<16\|minor` or minor; `slot` 0=A 1=B; `trial`; `attempts` (durable count); `id` image id (extends the existing `TS ... BOOT st=<id>` line, which may omit fields) |
| `TS t=<us> BOOT_HALT st=<id> reason=<token>` | station bootloader when neither slot verifies | `st`; `reason` token |
| `TS t=<us> ROLLBACK st=<id> from=<slot> to=<slot> ver=<v> attempts=<a> id=<image>` | station bootloader after a failed trial falls back | slots like `BOOT`; `attempts` <= 3; `id` the failed image |
| `FLASH st=<id> addr=<hex> data=<hex>` | power-cut driver flash dump at the end of the run (`sysbus ReadBytes`) | `st`; absolute STM32 address; hex bytes (chunks concatenate; 32-byte chunks in the tests). Must cover journal sectors 1-2 `0x08004000..0x0800BFFF` and the first 512 bytes of slots A `0x08020000` and B `0x08040000` |

### What sp-04b (raider, `.resc` driver) still needs

The gateway has no raider hooks yet (no forged v0 / downgrade / truncated offer answers, no
CONFIRMED sender on the gateway side; it logs CONFIRMED and RESULT when it receives them), no
`machine Reset` driver and no flash dumps; `check_skypatch.py` has only been tested on synthetic
logs. The test station does not write flash and never sends CONFIRMED.
