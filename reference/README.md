# Reference solution: level 3 (persistence across a power cut)

`firmware/` is the level 2.1 reference plus persistence. Flash sector 1
(0x08004000, 16 KiB) holds an append-only log of 45-byte records with a 32-bit
magic `UYK3`, the counter, the nonce, the 32-byte challenge, 12 zero bytes and a
CRC-8 over the first 44 bytes; a nonce of 0 marks a boot record that only
carries the counter. Every accepted AUTH appends one record, so the counter is
the highest record counter and the ring is the newest 8 nonce records. At boot
`restore_from_flash` scans the valid records up to the first bad CRC, loads the
counter and ring, then erases sector 1 and compacts the survivors plus a boot
record back in. `linker.ld` places `.bss` at `RAM AT > RAM` so loading the ELF
on the reset does not zero-fill the start of sector 1.

To run it through the lab wrapper:

```bash
./.lab run --image renode-lab/yubikey:l3 --firmware reference/firmware \
    --collect /workspace/output --cpu 2 --mem 2Gi --timeout 600 --id yk6-ref
```

The run must exit 0 with every request passed and the log showing the reset
(`HOLD after 6`, `RESUME at`).