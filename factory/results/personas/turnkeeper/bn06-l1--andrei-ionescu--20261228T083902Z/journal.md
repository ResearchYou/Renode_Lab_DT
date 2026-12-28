# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Looked at the starter: tk_frame.c and turnkeeper.c are stubs, tk_io.c gives the bus API. Skimmed problem.md after the code. It's basically an MS/TP-like token bus, no Zephyr DT/Kconfig work needed (that's fine, I don't know Zephyr). CRC-8 0x81 and CRC-16 0x8408, start FF/FFFF, inverted on wire. Node: on token send at most one queued data frame then token to successor; answer polls; answer type-5 requests with a sensor read. I can write this in one go in C, HAL-style habits don't apply much here. Going to write codec + node, then run `check` / `run-twin`.
Wrote both files in one pass: CRC-8/CRC-16 reflected, frame build, rx state machine with 60 ms gap timeout and skip for >16 byte frames; node handles token (one outbox frame then token to successor), poll, request. Hit the typing allowance, trimmed the unused L2 helpers and blank lines to fit at 140. Next: `check` for the host codec.
## Block 1, after check (~min 40)
Doing: ran `check`.
Result: 18/18 host tests pass first try, CRCs and receiver state machine all green.
Feeling: confidence 4/5. Codec was straightforward; still curious how the outbox queue behaves in the model.
Next: run-twin to see the bus checks.
## Block 1, after run-twin (~min 42)
Doing: ran `run-twin` (first run, seed 2104699649).
Result: all 14 checks pass, 32/32 points, verdict=pass. Idle 2% of a never-idle loop. The outbox behaviour I wondered about worked with one tk_outbox_get per token.
Feeling: confidence 5/5, satisfied; finished on the first run.
Next: done, nothing to fix. Feedback time.
BLOCK DONE

