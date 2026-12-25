# Hint ladder: nrf52840-swarm/ghosttag-apocalypse

## Hint 1: where to start
Run the untouched starter once and read the first failing gate. The gates run in order: native protocol tests, then the Zephyr build, then the Renode city sector. Only firmware/ghost_protocol.c is yours to edit, and its TODOs follow the same order as the schedule in problem.md.

## Hint 2: SipHash (TODO 1, given at levels 2 and 3)
At level 1 start with ghost_siphash24 (TODO 1): the native suite checks all 64 reference vectors and prints `[PASS] SipHash-2-4 all 64 vectors match` when every one passes (a mismatching vector prints its own `[FAIL] SipHash-2-4 vector length=N` line with expected and got values), so it tells you exactly when SipHash is right. The tricky part is the last block: it holds the 0-7 leftover message bytes, and its top byte is the total message length modulo 256.

## Hint 3: the ratchet (TODO 2, given at levels 2 and 3)
The ratchet (TODO 2) is not "hash the key". To go to next_epoch you compute two SipHash outputs with the current key over the 6 bytes 0x52, next_epoch as little-endian 32-bit, lane. Lane 0 gives new key bytes 0..7, lane 1 gives bytes 8..15. Compute both before you overwrite the key.

## Hint 4: the packet (TODO 3)
Packet (TODO 3): fill bytes 0..11 from the packet table (little-endian), then the EID = SipHash(epoch key, 0x45 || epoch_le32 || sector_le32), then the MAC over bytes 0..19 with a different key: the epoch key with bytes 0, 7, 8, 15 XORed with 0x4d, 0x41, 0x43, 0xa7. Using the epoch key directly for the MAC is the most common mistake.

## Hint 5: verification (TODO 4)
Verification (TODO 4): recompute EID and MAC for the claimed epoch and compare all 16 bytes without returning early (accumulate differences with |=). Reject a wrong company ID or version, and any epoch above 1,000,000, before doing any crypto.

## Hint 6: journal records (TODO 5)
Journal records are 40 bytes: write bytes 0..35 (body plus CRC32 over bytes 0..31) in one write, then the commit word 0xC01117ED in a second, final write. On boot, scan every 40-byte slot in both pages; a record counts only if magic, CRC and commit are all valid. The newest is the one with the highest generation. When a journal check fails, read the journal dump printed under it: `commit=missing`, `crc=bad` or a 0-to-1 write trace usually names the bug.

## Hint 7: leases and recovery (TODOs 5-6)
Leases: before the first advertisement, persist a record whose resume epoch is 16 epochs ahead, and emit epochs up to it. After a reboot, resume from the saved future epoch and reserve the next lease before emitting. If you find a non-erased but invalid slot after the newest valid record, a write was torn: skip ahead two lease widths (32 epochs) to be safe.

## Hint 8: energy and flash wear
Energy is units = flash_writes * 8 + page_erases * 40 + advertisements, and one record costs 2 writes (16 units). Writing a record every epoch blows the 80-unit budget; one record per 16-epoch lease does not. Erase the other page only when the current page is full and never the page holding the newest valid record.

## Hint 9: faults right after the first advertisement
If every tag stops with a fault at `pc=0xffffffff` right after the first advertisement, suspect the main thread's stack: check the size of local arrays and buffers against `CONFIG_MAIN_STACK_SIZE` in `firmware/prj.conf` before blaming the radio or the journal logic.