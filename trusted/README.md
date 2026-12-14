# VoltChain trusted library

Organiser-side C11 code for the trusted nodes (CMUs 1-4 and the PDU). The Zephyr apps of task 02
wrap it; nothing here depends on Zephyr, allocates, prints or uses libm. The design is in
[docs/SCENARIO.md](../docs/SCENARIO.md) (sections 3 and 5).

| File | What it does |
|---|---|
| [common/chain_frame.c](common/chain_frame.c) | Chain framing: CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF), frame build and parse with `CHAIN_ERR_*` errors, and the 15- and 19-byte CMU records in big-endian. |
| [common/pack_model.c](common/pack_model.c) | The replicated pack: 16 cell groups with a coulomb counter and one RC pair, four lumped module temperatures, bleed resistors, the drive profile and the scaled register views. Stepped every 10 ms in `double` with `-ffp-contract=off`. |
| [common/pack_ref.py](common/pack_ref.py) | The same pack in Python, same operation order; the validator uses it. |

The pack starts with the F1 (aged cell 6), F2 (cell 13 too full) and F3 (loose thermal pad on
module 3) faults built into `pack_default_params`, so every node sees the same rig.

## Tests

All builds and tests run on the cluster (never on a laptop):

```
./.lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware trusted --firmware-path /work/trusted \
  --cmd 'cp -r /work/trusted /tmp/t && cd /tmp/t/tests && make -s && ./test_main && cd /tmp/t && python3 -m pytest -q -p no:cacheprovider tests && python3 tools/pack_sim.py'
```

- `tests/test_main.c`: 16 host unit tests (`./test_main pack_` or `./test_main frame_` runs a
  subset). A failure prints the line and the values involved.
- `tests/test_pack_equivalence.py`: runs `pack_trace A|B|C` and `pack_ref.trace` on the same
  three 41 s scripts and requires identical CSV text (70 columns, `%.17g`).
- `tools/pack_sim.py`: runs the model with no BMU and with the section 7 derating tables and
  compares the measured crossings with the section 5 targets (times within 0.03 s, voltages
  within 0.002 V, temperatures within 0.2 degC, SoC within 0.002). It prints `TARGETS OK` or
  every mismatch.
- ARM check: every `common/*.c` compiles with `arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb
  -mfloat-abi=hard -mfpu=fpv4-sp-d16 -O2 -ffp-contract=off -Wall -Wextra -Werror`. The
  Cortex-M4F has only a single-precision FPU, so `double` is software and IEEE-exact; task 04
  checks bit-identity on the simulated nodes by logging pack state against `pack_ref`.

Scripts: A is a plain charge/drive run with no BMU (12 A / 60 A fixed), B the same run with a
good scripted BMU (charge taper, balancing, discharge derating), C a run with the contactors
open and every cell bleeding. Times in the scripts are step indexes (1 step = 10 ms).