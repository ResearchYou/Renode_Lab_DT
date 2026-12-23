# VanGate trusted side (vg-01, no workshop tester / F4)

Trusted material for the VanGate scenario (SPEC sections 3 and 5):

| Path | Contents |
|---|---|
| `renode/LabSTMCAN.cs` | The can-probe model, unchanged. |
| `common/vangate_dbc.h`, `../docs/vangate.dbc` | Message catalogue, layout macros and the matching DBC. |
| `common/vg_codec.c` / `.h`, `common/vg_ref.py` | C and Python codecs (pack/unpack, alive counter, CRC-8 J1850 over data id + bytes 0-6), plus the shift tables and seeded F3 fake values. |
| `node/` | One Zephyr app for n0 (VCU), n1 (BMS + ABS), n3 (body controller) and n4 (OBD dongle); role and seed words come from the `.resc`. |
| `smoke_gw/` | Scripted smoke gateway (50 ms 0x300, every 0x310 to 0x210; `-DLEAKY=1` also forwards every body frame to pt). |
| `quiet_gw/` | Silent gateway used for the quiet run. |
| `tools/gen_resc.py`, `tools/run_shift.sh`, `tools/check_smoke.py` | Generator, headless runner and smoke checker. |

Commands (in the cluster base image, after copying the tree to `/tmp`):

```
make -C trusted/tests && ./trusted/tests/test_main
python3 -m pytest -q -p no:cacheprovider trusted/tests trusted/tools/tests
trusted/tools/run_shift.sh trusted/smoke_gw 1 30 OUT_DIR
python3 trusted/tools/check_smoke.py OUT_DIR
```