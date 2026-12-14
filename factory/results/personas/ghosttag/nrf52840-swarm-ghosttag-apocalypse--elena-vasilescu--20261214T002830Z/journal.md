# Journal of Elena Vasilescu

## Block 1, start (~min 1)
Hardware engineer, not a firmware person. First look: the packet is a fixed 28-byte
frame, so this is like writing a Modbus frame from scratch: header, body, CRC tag.

Frame (bytes, per problem.md "Fixed 28-byte packet"):
```
0..1  ID F00D LE   |  4..7  epoch LE  |  12..19 EID  |
2     ver 3        |  8..11 sector LE |  20..27 MAC over 0..19
3     flags        |
```
SipHash-2-4 has to be exact: v0..v3 init from the 16-byte key (low 8, high 8),
XOR each 8-byte LE word into v3, two rounds per word, and after the last word
the length byte goes in low byte of v3 with the top byte 0xff.
`SECRET_KEY` must be baked in as a constant (0x736f6d65, 0x646f7261, 0x6c796765,
0x74656462).

Per problem.md: derive the two ratchet lanes from `0x52 || next_epoch_le32 || lane`,
derive the EID from `0x45 || epoch_le32 || sector_le32`, and for the MAC XOR
bytes 0,7,8,15 of the epoch key with 0x4d,0x41,0x43,0xa7. Checking flasher memory
layout next, then Rust, then let the compiler tell me.

Order of work in the problem is clear: make SipHash pass first.

## Block 1, run 1 (~min 12)
Doing: SipHash-2-4 + ratchet (two lanes, both outputs before writing key back),
header/EID/MAC, constant-time verify, boot scan and next-payload.
Journal slot index: I did not use the state struct's layout, I just use
`epoch % 16` and count records in flash. Two pages x 100 slots, roughest part is
the slot position (page, offset).
Expect: 64 SipHash vectors, they are the reference. Anything else may be wrong,
but I want to see the build first.
Feeling: confidence 2/5, unease 4/5 — Zephyr build config is not my area; one
wrong flash API and I am stuck.

Tool problem: `run-twin` shows "Permission denied: shell" whatever I type, even
`pwd` in the workspace. No build, no run. The files are there, so I write the code
on paper while it is broken.

## Block 2, start (~min 21)
Only 60 of the ~220 lines made it in: SipHash stops after the message words, no
tail/finalisation, the rest is still TODO. Finishing the rest first, then trying
`run-twin` again. Rule for the slot arithmetic: `lease_offset(gen)` = page
`(gen/2) % 2`, byte `(gen/2/2)*40`, so every record has a fixed home and nothing is
overwritten.

All six TODOs are now filled in the file: SipHash with tail and finalisation,
ratchet, builder, verify, boot (scan both pages, newer-invalid -> double lease
skip, reserve, erase the freed page, count the erase) and next-payload.
Still zero runs: the terminal always says "Permission denied: shell", also for
`pwd` and for the file tool. That is the one thing blocking me now.
Feeling: confidence 2/5 (code may compile clean, no way to know), annoyance 5/5 —
a build I cannot start is exactly what wears me out.

## Block 3, start (~min 41)
Again: only the tail of last block landed (SipHash, ratchet, so half of the
builder), 173 lines lost. Refilled builder, verify, the journal helpers, boot and
next-payload. Three blocks, zero runs.
Trying the terminal once more before going on.
ATTENTION: in verify I only reject company ID and version, the epoch limit 1,000,000
is in there too.
One doubt remains: in boot, when flash is entirely empty, best_slot stays UINT32_MAX
and the `best_slot + 1` in the dirty scan runs over — I will check that at the first
real run.

## Block 4, start (~min 61)
Worse: the builder survived but verify and all journal code were gone again, and the
helpers (`JOURNAL_SLOT`, CRC, `append_record`) never even landed. Now everything is in
one pass: verify with `return diff == 0`, the 40-byte record, boot and next-payload.
The `best_slot + 1` overflow on empty flash: handled with `from = 0` when no record
exists. Time to see whether the Build button works.

## Block 5, start (~min 81)
Boot was again left half-open — the page loop never closed, and everything after it
was gone. Closed it and re-added the recovery half, the dirty scan, the reserve and
the erase. next-payload had made it.
The file is now, as far as I can see, complete: 6 TODOs filled. Only run-twin still
refuses with "Permission denied: shell". There is an `output/` folder but it is empty,
so nothing has ever built.
Feeling: confidence 1/5, frustration 5/5. Code without a compiler is a drawing.
Next: maybe the hint command says something about the broken terminal.

## Block 6, start (~min 101)
`hint` does not work either, same error. Back to the file: boot half-open again,
next-payload back to stub. Closed both.
If this were a real training day I would have asked the colleague for her laptop hours
ago. Drawing timing diagrams for something that never lights up is pointless.
Still: the protocol picture is clear in my head now — 28 bytes, CRC-tag over the first
20, ratchet key in flash, two pages with 16-epoch leases. That part is worth
something.

## Block 7, start (~min 121)
Last block. Three holes left: boot stopped after the ratchet and next-payload was
stub again. Closed both, added the reserve and erase logic, then read the whole file
from top to bottom — with a finger on the line, as I do with schematics — because
that is the only verification I have. Hit an extra one: `append_record` had lost its
body, it now writes magic, generation, lease, erase count, key, CRC and then the
commit word separately.
Still no run. `feedback.json` written.
Honest status: implementation complete on paper, never compiled.
Limits I know are open:
 - boot with a completely erased flash walks `from = 0` to 8192, `best_slot` stays
   UINT32_MAX, the `>= best_generation` condition is only reached when `record_valid`
   is true, so no problem there.
 - `state->epoch` is taken over from flash unchecked, no cap against the 1,000,000
   limit in recovery — the problem only requires that in verify.
Feeling: confidence 2/5 in the code, 1/5 in the toolchain; irritation 5/5, with a
pinch of pride in the hardware part — frame, record and leases are exactly per spec.

## Session end (~min 140)
Out of time. No finish, no check ever green. `feedback.json` filled in, with the
tool failure as the biggest block. My two complaints stay: a Build button that does
not start, and a typing pace under the size of the task.

BLOCK DONE