# Journal of Andrei Ionescu

## Block 1, before first check (~min 20)
Doing: read the starter first (ghost_protocol.c, header, tests, main.c), then skimmed problem.md. SipHash, ratchet, packet build and verify are already there at this level, so the real work is TODO 5/6: two-page 40-byte journal, CRC+commit validation, torn-slot uncertainty skipping 32 epochs, lease renewal in next_payload. Wrote the whole boot/scan/recover/reserve and next_payload in one go, using encode_record/decode_record from the starter (source: problem.md "Persistent journal contract").
Expect: most native sample checks pass; maybe some edge case in page rollover or torn slot.
Feeling: confidence 4/5, frustration 2/5. This is stuff I know from flash bootloaders, though the two-page rule is a bit unusual; Zephyr/Renode still unknown to me.
Next: run check to see the sample suite, then run-twin once it is green.

## Block 1, run 1 (~min 36)
Doing: ran run-twin (no `check` command in this lab). Native suite refused to compile: -Werror=maybe-uninitialized on `best` in ghost_state_boot. Irritating, GCC can't see that `found` guards it.
Result: no tests ran. Fixed with `struct journal_record best = {0};`.
Feeling: confidence 3/5, frustration 3/5. Wasted a twin run on a compiler warning, very CubeIDE-ish.
Next: run-twin again.

## Block 1, run 2 (~min 37)
Doing: re-ran run-twin. Host suite compiled and ran; 113/113 wire checks, 8/8 normal recovery, 4/4 endurance, but 6 failures in torn writes/corrupted/rollover. Journal dump showed every slot had `commit=missing`.
Result: my bug — encode_record leaves bytes 36..39 as 0xff and I forgot to put 0xC01117ED there before the final 4-byte write. Added write_u32_le(raw+36, JOURNAL_COMMIT).
Feeling: confidence 4/5, frustration 2/5. Dumb miss, but the flash dump made it obvious; tooling is actually decent here.
Next: run-twin again; if green, the Renode swarm runs in the same command.

## Block 1, run 3 (~min 38)
Doing: fixed the commit word and re-ran run-twin.
Result: ALL PASS. Host suite 139/139 across all areas; Renode swarm 6/6 tags, 3/3 gateways, clone and replay rejected, power-cut recovery correct (boot 1 epoch 1680, boot 2 epoch 1728, end record gen 99 resume 1744), energy 75/80, 11/11 checks.
Feeling: confidence 5/5, frustration 1/5. Done in one block other than two silly bugs. The journal rules were well specified; Zephyr/Renode stayed out of my way because main.c was fixed. Still think the build/test loop is slow (3.6 min) compared to a debugger and unit tests in CubeIDE/Keil.
Next: none, task passed.
BLOCK DONE

