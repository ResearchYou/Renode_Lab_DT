# Reference solutions

## Level 3: `firmware/`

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

The run must exit 0 with 32 of 32 checks passed. The same numbers hold for level 2 with
`reference/firmware-l2` and `--env LAB_LEVEL=2`.

## Level 4: `firmware-l4/`

The starter `firmware-l4/` with the same two functions changed:

- `persist_state` goes on in the sector that holds the newest record and skips torn slots. When the
  sector is full it erases the *other* one and writes the new record there.
- `restore_state` looks at both sectors for the highest counter and only reads. It erases sector 1
  when there is no valid record at all.

The run must exit 0 with 16 of 16 checks passed (`--env LAB_LEVEL=4` on a level 3 image).
Other correct designs: `tests/designs/`.
