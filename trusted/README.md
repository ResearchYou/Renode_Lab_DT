# VanGate trusted side

The scenario image is built from `docker/Dockerfile`; the participant runs `firmware/`
against the trusted nodes n0, n1, n3, n4 (one ELF built at image build from `trusted/node/`).
`reference/firmware/` is the clean reference gateway (level 1 and level 2); it is never
copied into the participant image.

| Path | Contents |
|---|---|
| `renode/LabSTMCAN.cs` | The can-probe model, unchanged. |
| `common/` | DBC header, C and Python codecs (`vg_codec`, `vg_ref.py`, `vg_uds_ref.py`), ISO-TP (`vg_isotp`), `gw_seedkey.h` (fallback constant for host builds). |
| `node/` | One Zephyr app for n0 (VCU), n1 (BMS+ABS), n3 (body controller), n4 (OBD dongle and workshop tester). The level word at `0x080FC008` selects the tester steps (level 1: 0x10 03 and 0x22 F195 only). |
| `smoke_gw/`, `quiet_gw/`, `burst_gw/` | Scripted shift probes (kept for the shift model tests). |
| `native/test_vangate.c` | Trusted host suite compiled against the participant module sources (`native-tests`). |
| `harness/run_eval.sh`, `harness/lab_results.py` | Build as uid 65534, run Renode, validate, write labkit results/report. |
| `tools/check_gw.py`, `tools/gen_resc.py`, `tools/run_shift.sh` | The unchanged gateway checker (eleven items), the Renode script generator, headless runner. |
| `mutations/<name>.patch`, `mutations/EXPECTED`, `tools/run_mutations.sh` | 35 mutant/shortcut patches, predicted failed ids per level, applier/runner/comparer. |

Commands (image build, then a run):

```
lab build . --dockerfile docker/Dockerfile --build-arg VG_LEVEL=2 --image renode-lab/vangate:vg04-l2
lab run --image renode-lab/vangate:vg04-l2 --firmware reference/firmware --cpu 2 --mem 3Gi \
    --collect /workspace/output --id vg04-ref --out ~/lab-runs/vg04/ref
```

`bash /workspace/scripts/entrypoint.sh` draws the seed/phase (or uses `VG_SEED` and
`GW_PHASE_US`), prints the replay line first, and writes `/workspace/output/results.json`,
`report.html`, the trusted logs and the UDS transcript.
