# AquaLine trusted library

Organiser-side C11 code for the five trusted field nodes (units 1-5). The Zephyr app of task
05 wraps it; nothing here depends on Zephyr, allocates, prints or uses libm. The design is in
[docs/SCENARIO.md](../docs/SCENARIO.md) (sections 3, 4 and 6).

| File | What it does |
|---|---|
| [common/mb_crc.c](common/mb_crc.c) | CRC-16/MODBUS (poly 0xA001, init 0xFFFF, low byte first on the wire). |
| [common/mb_frame.c](common/mb_frame.c) | Builds frames from timestamped bytes: T1.5 gaps break a frame (`MB_FRAME_GAP_SPLIT`), T3.5 silence ends it, more than 256 bytes is `MB_FRAME_OVERFLOW`; a request started under T3.5 after the previous frame therefore merges into a broken one; reports the silence before each frame for the monitor; one-frame queue for late polls. |
| [common/mb_slave.c](common/mb_slave.c) | Handles a request for one unit through register callbacks (FC 0x01, 0x03, 0x04, 0x05, 0x06, 0x10; exceptions 1-4 and 6; broadcast writes silent). `mb_sniff_write` decodes an overheard write request; `mb_sniff_confirms` checks that a frame is the unit's normal response to it. |
| [common/plant_model.c](common/plant_model.c) | The replicated plant, stepped every 10 ms in `double` with `-ffp-contract=off`, plus the scaled register views. |
| [common/plant_ref.py](common/plant_ref.py) | The same plant in Python, same operation order; the validator uses it. |

## Tests

All builds and tests run on the cluster (never on a laptop):

```
./.lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware trusted --firmware-path /work/trusted \
  --cmd 'cp -r /work/trusted /tmp/t && cd /tmp/t/tests && make -s && ./test_main && cd /tmp/t && python3 -m pytest -q -p no:cacheprovider tests'
```

- `tests/test_main.c`: 29 host unit tests (`./test_main frame_` runs a subset). A failure
  prints the line and the values involved.
- `tests/test_plant_equivalence.py`: runs `plant_trace A|B|C` and `plant_ref.trace` on the
  same three 30 s scripts and requires identical CSV text (28 columns, `%.17g`).
- ARM check: every `common/*.c` compiles with `arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb
  -mfloat-abi=hard -mfpu=fpv4-sp-d16 -O2 -ffp-contract=off -Wall -Wextra -Werror`. The
  Cortex-M4F has only a single-precision FPU, so `double` is software and IEEE-exact; task 05
  confirms bit-identity on the simulated nodes by logging plant state against `plant_ref`.
