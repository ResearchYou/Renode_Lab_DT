# `trusted/common`: the HALO reference library

The bus controller, the validator and the report use this library to build, parse and check the
frames of `docs/SCENARIO.md`. The flight computer's firmware reimplements the algorithms in
section 3a; this code is the reference they are compared against, so a change here changes the
contract.

## Files

| File | Content |
|---|---|
| `halo_frame.c/.h` | Frames, CRC-16/CCITT-FALSE and the byte-at-a-time parser with its resync counters |
| `halo_msgs.c/.h` | Pack/unpack of every payload, `meteo_chk` |
| `halo_science.c/.h` | The triangle wave and the science block generator |
| `halo_rice.c/.h` | The Rice encoder and decoder (section 3a) |
| `halo_atmo.c/.h` | The standard-atmosphere model and its tolerance check |
| `halo_params.c/.h` | The 64-entry parameter table and its CRC-16 |
| `halo_ref.py` | A bit-identical Python mirror of the same functions for tests and tooling |

`halo_ref.py` follows the C code literally, including 32-bit wrapping, so `tests/test_equivalence.py`
can compare both sides byte for byte. Change the two together.

## Conventions

- C11 and the C standard library only; nothing allocates, prints or blocks. No header depends on
  another header except for its own types.
- All arithmetic is modulo 2^32 unless an `int32_t` is named, as section 3a says.
- Integers on the wire are little-endian, bits inside the Rice stream most significant first.
- The parser takes one byte per call and never blocks: it returns 1 with a payload pointer into
  its own buffer (valid until the next call) on a good frame, 0 otherwise, and counts each
  rescan in `crc_errors`, `len_errors` or `sync_skips`.
- A length over `HALO_MAX_PAYLOAD` is a `len_errors` at once; a wrong length that fits is only
  caught by the CRC of the frame it swallows (`crc_errors`), after which both parsers rescan the
  bytes after the bad frame's sync byte. A call hands out at most one frame: when the rescan
  uncovers two complete frames, the second comes out on the next call, before that call's byte
  is used.

## Build and test

The tests run natively on the cluster, never on a workstation:

```bash
./.lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware trusted \
  --firmware-path /work/trusted --cpu 2 --mem 2Gi --timeout 500 --cmd \
  'cp -r /work/trusted /tmp/t && cd /tmp/t/tests && make -s && ./test_main &&
   python3 -m pytest -q -p no:cacheprovider test_halo_ref.py test_equivalence.py'
```

`test_main` prints `PASS`/`FAIL` per test and a summary; `vectors` (built by the Makefile) prints
the C vectors `test_equivalence.py` compares `halo_ref.py` against, including the check that
blocks 0..399 compress to at most 45 % of raw. Both commands must exit 0.

## Known bounds

- Blocks 0..399 compress to 39.75-43.26 % of raw (mean 41.30 %, run `cz-hc-rv5`).
- `HALO_MAX_PAYLOAD` is 10600 bytes: a worst-case 2048-sample SCI_OUT of 32 escaping groups.
- The parser buffer holds `HALO_MAX_PAYLOAD + 7` bytes, so one pending long frame plus a sync byte
  always fits.
- The Rice decoder rejects a bad sample count with `HALO_RICE_ERR_ARG` before it looks at the
  length, and a stream that runs out of bits mid-run with `HALO_RICE_ERR_SHORT`.