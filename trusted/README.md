# PressGuard trusted library

Organiser-side C11 code for the trusted nodes (plant n2, network n3, HMI n4). The Zephyr apps of
ps-02 wrap it; nothing here depends on Zephyr, allocates, prints or uses libm. The design is in
[docs/SCENARIO.md](../docs/SCENARIO.md) (sections 3 and 4).

| File | What it does |
|---|---|
| [common/pg_frame.c](common/pg_frame.c) | Transport framing (spec section 3): `0x7E dst src type len payload crc16`, CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF) high byte first over dst..payload. `pg_parser_feed` takes one UART byte at a time, counts `crc_errors`, `len_errors` and `sync_skips`, and delivers frames of unknown type with a good CRC (n3 forwards what it does not read). |
| [common/pg_safety.c](common/pg_safety.c) | The safety layer: connection ids, IEEE CRC-32 over `conn_id (u32 LE) || pdu`, INPUT/OUTPUT/XSTATE/STATUS pack and unpack, and one watchdog receiver per connection (`pg_rx`): sync on the first good telegram, sequence, 30 ms timeout, two good telegrams before the valve may run again. |
| [common/pg_press.c](common/pg_press.c) | The press plant (spec section 4): ram position and velocity, the two down valves in series and A's up valve with their dead times, the spool switches with the 2 ms bounce-free delay, the light curtain with its 8 ms OSSD response, and `pg_press_inputs()` that builds the INPUT word from the state and the operator's contacts. One 1 ms step, `double` arithmetic with `-ffp-contract=off`. |
| [common/pg_ref.py](common/pg_ref.py) | The same frames, PDUs, receiver and press in Python; the equivalence test and the validator use it. |

## Tests

All builds and tests run on the cluster (never on a laptop):

```
./.lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware trusted --firmware-path /work/trusted \
  --cpu 1 --mem 1Gi --cmd 'cp -r /work/trusted /tmp/t && cd /tmp/t/tests && make -s && ./test_main && cd /tmp/t && python3 -m pytest -q -p no:cacheprovider tests 2>&1 | tail -15'
```

- `tests/test_main.c`: 23 host unit tests (`./test_main frame_`, `safety_` or `press_` runs a
  subset). A failure prints the line and the values involved; the exit status is 1 if anything
  failed.
- `tests/test_equivalence.py` with `tests/pg_trace.c`: both run the same eleven scenarios (one per
  error class, a swap, a drop, an insertion, a masquerade, a wrong address, a watchdog and a clean
  2 s run) through a parser and four receivers, and the two event texts must be identical. Each
  scenario also has to show its own error class and none it should not.
- ARM check: every `common/*.c` compiles with `arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb
  -mfloat-abi=hard -mfpu=fpv4-sp-d16 -O2 -ffp-contract=off -Wall -Wextra -Werror`. Passed in run
  ps01a-arm-2 (compiler `/usr/bin/arm-none-eabi-gcc`).

## Measured section 4 numbers

From `./test_main press_` in run ps01a-tests-6 (all host tests and the equivalence suite passed
in the same run; ARM compile check passed in ps01a-arm-2):

| Quantity | Spec | Measured |
|---|---|---|
| gap 6 mm from TDC, both down valves on at t = 0 | about 1.60 s | 1.637 s from the top |
| BDC after the mute zone | about 0.6 s | 0.579 s |
| return to TDC after full speed (from BDC) | about 1.33 s | 1.301 s |
| stop from 250 mm/s, one down valve off | 10.0 mm +- 0.2 in 65 ms +- 2 | 10.00 mm in 65 ms |
| spool switch A closed after the command goes off | 15 + 2 ms | 17 ms |
| OSSD_1 and OSSD_2 after a curtain break | off at t0 + 8 ms | off at t0 + 8 ms |

Places where the code cannot follow the spec, reported, spec unchanged:

- **CRC-32 check value.** `pg_crc32_conn` covers the connection id first, as the spec demands, so
  `"123456789"` at id 0 gives 0x22896B0A, not the published 0xCBF43926 that the spec's test gate
  names for the bare string. The bare string still gives 0xCBF43926.
- **STATUS PDU.** The table calls `strokes` u16, but its 8 bytes hold only state, faults,
  last_comm_error and the CRC-32; the five fields do not fit. `pg_status_pack` writes a one-byte
  stroke count and the CRC-32 at offset 4 (the bytes the counters need), and `pg_status_unpack`
  reads the first two of them into `comm_error_count`, i.e. the CRC. STATUS has no CRC-32 of its
  own then; only the transport CRC covers it.
- **Swap and the resync rule.** The spec says "the next telegram with a good CRC sets the expected
  seq and is valid" and also that a swapped pair gives two sequence errors. With that resync rule
  a swapped pair (3 then 2 behind an accepted 2, or 2 then 2-1) is only one error at the swap
  itself; the second error comes one period later when the telegram after the resynced one
  arrives. `safety_swap_is_two_sequence_errors` follows the rule and counts the pair as two over
  the three telegrams.
- **Timeout poll with a delayed telegram.** The trace model delivers a frame delayed by one
  period; `pg_rx_poll_timeout` compares the signed difference now - last_valid so a frame stamped
  one period ahead does not make the watchdog look expired.
- **Mute zone.** The spec defines it as g <= 6 mm and the cam as from g = 6 mm: the switch turns
  on exactly when the slow speed starts. The press has one slow speed; the fast approach and the
  6 mm zone follow the spec.
- **Curtain OSSDs after a clear.** The spec only gives the 8 ms response. The OSSDs come back 8 ms
  after the beam is clear again, as `pg_press_curtain()` documents, not at once.