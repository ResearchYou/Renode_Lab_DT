# Reference solution: level 3 (persistence across power cuts)

`firmware/` is the starter with `persist_state` and `restore_state` written; everything else
is the same.

- `persist_state` puts a record of the current state into the first blank slot of flash
  sector 1. If no slot is blank it erases the sector and writes slot 0.
- `restore_state` loads the valid record with the highest counter, erases the sector and
  writes that record back to slot 0. If there is no valid record it only erases.

That is one erase per power-up. A power cut between an erase and the write after it would lose
the state; this level never cuts there ([docs/LEVEL4.md](../docs/LEVEL4.md) does).

```bash
lab run --image renode-lab/yubikey:<tag> --firmware reference/firmware --cpu 2 --mem 2Gi \
    --timeout 600 --collect /workspace/output
```

The run must exit 0 with 31 of 31 checks passed.
