# VanGate trusted side (vg-02, no workshop tester / F4)

Trusted material for the VanGate scenario (SPEC sections 3 and 5):

| Path | Contents |
|---|---|
| `renode/LabSTMCAN.cs` | The can-probe model, unchanged. |
| `common/vangate_dbc.h`, `../docs/vangate.dbc` | Message catalogue, layout macros and the matching DBC (includes PackPower on 0x300). |
| `common/vg_codec.c` / `.h`, `common/vg_ref.py` | C and Python codecs, the shift tables and seeded F3 fake values, plus the Python R1-R3 gateway model. |
| `node/` | One Zephyr app for n0 (VCU), n1 (BMS + ABS), n3 (body controller) and n4 (OBD dongle); role and seed words come from the `.resc`. |
| `smoke_gw/` | Scripted smoke gateway (50 ms 0x300, every 0x310 to 0x210, no validation or timeout, PackPower 0; `-DLEAKY=1` also forwards every body frame to pt). |
| `quiet_gw/` | Silent gateway used for the quiet run. |
| `../reference/gw/` | Reference gateway (rules R1-R5 in `../docs/GATEWAY_RULES.md`, no diagnostics), pure modules `gw_e2e.c`, `gw_cluster.c`, `gw_doors.c` plus `main.c`; `GW_MUT` selects the mutated lines under `#ifdef MUT_*`, `GW_PHASE_US` shifts the 50 ms cycle. |
| `tools/check_smoke.py` | Checker for the trusted shift logs (periods, F1-F3, F5-F8, doors, truth). |
| `tools/check_gw.py` | Gateway checker from the trusted logs only (cluster-period, signal-packing, door-routing, e2e-drop, timeout, firewall, no-flood). |
| `tools/gen_resc.py`, `tools/run_shift.sh`, `tools/measure_f3.py`, `tools/measure_clock.py` | Generator, headless runner, F3 load counter and A6 clock-offset measurement. |

Commands (in the cluster base image, after copying the tree to `/tmp`):

```
make -C trusted/tests && ./trusted/tests/test_main && ./trusted/tests/test_gw
python3 -m pytest -q -p no:cacheprovider trusted/tests trusted/tools/tests
bash trusted/tools/lab_run.sh shift smoke 1 30 OUT_DIR          # check_smoke.py
python3 trusted/tools/check_smoke.py OUT_DIR
bash trusted/tools/lab_run.sh gw reference/gw 1 30 OUT_DIR [GW_MUT=no_crc,GW_PHASE_US=13000]
python3 trusted/tools/check_gw.py OUT_DIR
```
