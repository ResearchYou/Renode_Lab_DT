# Trusted side of SkyPatch

What the participant does not write. docs/SCENARIO.md says how the parts fit, docs/INSTRUCTOR.md how a run is graded.

| Path | What |
|---|---|
| `common` | frames, image header, journal, SHA-256, CRC-32 in C; `sp_ref.py`, the same in Python; `sp_plan_table.h`, what the script writes for n3 and n4 |
| `station` | bootloader and application of a station (the application is shown to the participant, except its headers' sources) |
| `gateway`, `raider` | n3 and n4 |
| `harness`, `tools` | the grader; image build, Renode script, witness, signing, margins |
| `mutations`, `later` | mutants of level 1 with EXPECTED; mutants of code that is given at level 1 |
| `keys` | test keys for the host tests; the image draws its own |
| `tests` | host tests |

```bash
make -C trusted/tests && trusted/tests/test_main
LABKIT=/path/to/factory/kit python3 -m pytest -q trusted/tests
```

`test_tools.py` needs the Python package `cryptography` and is skipped without it.
