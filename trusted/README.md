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
| `tools/make_images.sh OUT` | Builds v0/v1/v2 for slots A and B, `v2-bad`, `forged` (second key), `truncated` (4 KiB cut, header unchanged) and prints one line per image: name, size, sha256, `verify=ok\|bad` |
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

## Build and test

Everything runs on the cluster, never on a workstation:

```bash
./.lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware trusted --firmware-path /work/trusted --cpu 1 --mem 1Gi --cmd 'cp -r /work/trusted /tmp/t && cd /tmp/t/tests && make -s && ./test_main && python3 -m pytest -q -p no:cacheprovider'
```

The tests build `test_main` and `sp_trace` with `make` in `tests/`, then run the C unit tests and
pytest (`test_equivalence.py`, `test_sp_ref.py`, `test_tools.py`). `test_main` prints `PASS`/`FAIL`
per test and a summary and exits 0 only when all pass.

ARM check:

```bash
./.lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware trusted --firmware-path /work/trusted --cpu 1 --mem 1Gi --cmd 'cd /work/trusted/common && for f in *.c; do arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb -mfloat-abi=hard -mfpu=fpv4-sp-d16 -O2 -Wall -Wextra -Werror -c "$f" -o /tmp/x.o || echo "ARMFAIL $f"; done; echo arm-done'
```

## `make_images.sh` output

Run `cz-sp03-det` (`bash tools/make_images.sh /tmp/img`, signatures deterministic per RFC 6979,
so two runs print the same lines; first run `sp03-images` had random nonces):

```
v0-a 62464 ae8e1023d7fef9eca826eac86e7d5fa32b981d2975c347af68a65db52590815d verify=ok
v1-a 62464 7a1fa595a183657749bec6702f070ef6b6e54b1c146c82d7e0dbf81320721524 verify=ok
v2-a 62464 ba123d51f0f4072790aa31ce5507af495caec4233620db317edddebdbdcb1fad verify=ok
v0-b 62464 0112efeb0ab29d959849411c82f5282faea1e3fd2cb61d38f8b6ba7c0dba2646 verify=ok
v1-b 62464 d91c90a9fe8ef4d021ad6af0c010255b0d802bb88d1e1edfc2e2a518b8a04c3a verify=ok
v2-b 62464 6d74d46bf3a529cbaca1bd266278fafb6671821ac49fa286338ba6fa527cb422 verify=ok
v2-bad 62464 e27cc6f84b0e299cbf792e81e0f1a0fb2ca814b2939e265d82b5b55a6249c36a verify=ok
forged 62464 01b0f643649f88d56a55f32bfac83897cb965b4f5d7edfc4ebbafb03981283b7 verify=bad
truncated 58368 0d6df8da184f9e151e5295e76884e03dc4fa62d89e100e86573bfe7b1c47b828 verify=bad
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

`run_gateway.sh N` runs for `VIRT_S` virtual seconds, default 30, settable from the environment
(`VIRT_S=12 bash tools/run_gateway.sh 1`); `gen_resc_gw.py --seconds` writes it into the `.resc`.
30 s because Renode's RSS grows with virtual time (see below) and the 1.3 KB images finish by
about 7 virtual s in a one-station run (`ora-sp04a` dbg84: `st=1 sha=ok` at 7 s); a longer run
only buys RSS. The current full 62 KB v2-b images need more than 30 s (see the runs below).

### Runs

All on `renode-lab/base:zephyr4.4.1-renode1.16.1`, 4 CPU / 4 GiB. The runs were failing
(`transfer: FAIL`): the gateway stopped after about 38 KB of the 62,464-byte image
(`st=1 bytes=0 done_s=- sha=bad`, `not-done st=1 transfer still running at VIRT_S=30s`,
`window_max=1640 limit=1920 virt_s=30`). Numbers are from the `@@LAB_METRICS@@` lines and
`run_gateway.sh`'s `wall_ms`/`peak_kib`.

| run | N | result | wall (`cmd_seconds`) | memory peak |
|---|---|---|---|---|
| `sp04a-one` (first, before the polled-RX fixes) | 1 | FAIL, still running at 30 s | 111.656 s (wall_ms=97603, peak_kib=1728132 in `sp04a-dbg`) | 1,837,727,744 B (1.837 GB) |
| `sp04a-one-g` (RX polled, noise injection) | 1 | FAIL, same point | 111.447 s (wall_ms=85568, peak_kib=1624948 in `sp04a-dbg4`) | 1,816,092,672 B (1.816 GB) |
| `sp04a-one-h` (RX drained while pacing) | 1 | FAIL, same point | 121.726 s | 1,831,735,296 B (1.832 GB) |
| `sp04a-one-i` (older-GET drop, 10 retries) | 1 | FAIL, 75 DATA, 38,400 bytes | 117.189 s (wall_ms=71868, peak_kib=1558608 in `sp04a-dbg7`) | 1,825,431,552 B (1.825 GB) |
| `sp04a-three` | 3 | not run | - | - |

### Known issue: memory

Renode's RSS grows with virtual time: 880 MB at 20 s, 1.2 GB at 40 s, 2.1 GB longer (sp-04a2
measurements); a 120-virtual-second run is killed. Own numbers, 30 virtual s with 5 machines
(gateway + 1 station): 1.83 GB peak (`sp04a-one`), 1.82 GB (`sp04a-one-i`), Renode's own
`peak_kib` 1,558,608-1,728,132 KiB and `wall_ms` 71-98 s. 30 s costs 1.8 GB; the 4 GiB limit is
comfortable for 30 s but not for 120 s. That growth is the next task's subject and was not
chased here.

### What sp-04b (raider, `.resc` driver) still needs

The gateway has no raider hooks yet (no forged v0 / downgrade / truncated offer answers, no
CONFIRMED sender on the gateway side; it logs CONFIRMED and RESULT when it receives them), no
`machine Reset` driver, no flash dumps/validator. The test station does not write flash and
never sends CONFIRMED.
