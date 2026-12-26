# Journal of Andrei Ionescu

## Block 1 (~min 0)
Read main.c and the header first, then skimmed problem.md. The starter has all four crypto TODOs and RAM-only state. No `check` command here, only `run-twin`. I know SipHash-2-4 from memory, so I'll fill TODO 1-4 first: SipHash, the two-lane ratchet, EID/MAC packet, and verify. In industry I'd pull this from a crypto lib, but the build forbids extra calls and this is small enough to type directly.

Doing: implementing SipHash-2-4, ratchet_step, build_with_epoch_key, ghost_verify_payload.
Expect: wire vectors match on the next run; journal asserts will still fail.
Feeling: confidence 4/5, frustration 1/5 (no local check is annoying).
Next: run-twin after this chunk.

## Block 1, run 1 (~min 28)
Result: all 113 host wire checks passed, firmware built, Renode ran to 8 s, GHOST_VALIDATION passed=1, 8/8 checks, verdict=pass. Energy 4/80.
Feeling: confidence 5/5, frustration 2/5. Fast, but I hate that there is no `check` command; I had to wait through a full Zephyr build and Renode run just to see host test results. On STM32CubeIDE I would have had the unit tests back in a second. Also the Zephyr west build is opaque, takes ages, and the log is huge.
Next: session passed, nothing left to do. If this had been the full journal level I'd expect the state machine work to be the real meat.
BLOCK DONE

