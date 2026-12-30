# MeterLink references and starters (build step 3)

Two reference firmwares are the standard a participant is measured against; neither is in the
participant surface (`trusted/` and `tests/` are never shipped; `levels/` gives the starter
trees). Both compile cleanly with `-Wall -Wextra` in the Zephyr build and share the same codec:
CRC-16/X-25 (`ml_fcs`), byte stuffing and building (`ml_build`), and the byte-by-byte receiver
(`ml_rx_byte`) with checks for a reused closing flag, escape tail, length and check.

| Tree | What it is | Requirements |
|---|---|---|
| `reference/firmware-l1/src` | level 1 reference | R1..R7, R14, R15: frames, connect/disconnect/refusal, request reassembly and one-frame answer, modulo-8 N(S)/N(R), damaged/foreign frames ignored, repeated request acknowledged without another register read, 2 s inactivity timeout. `ml_may_send` and `ml_acked` keep the stub bodies. |
| `reference/firmware-l2/src` | level 2 reference | R1..R15: maximum information field from connect, announced window, immediate fill, not-ready pause and resume, 200 ms retransmission of all outstanding frames, repeated request acknowledged without another register read, 2 s inactivity timeout. |
| `levels/1/LEVEL`, `levels/2/LEVEL` | the level numbers | `1` and `2` |
| `levels/2/firmware/src` | level 2 starter | the level 1 reference with `TODO(level 2)` comment lines where the new work goes; the two L2 pure functions remain stubs |

`firmware/src` remains the level 1 starter (the stubs). `trusted/tools/typed_lines.py STARTER
REFERENCE` counts, with `difflib` line by line, the non-blank lines each reference adds to its
starter's `ml_frame.c` and `meterlink.c`. Measured (see `docs/TRUSTED.md` for the harness and
`docs/SPEC-DELTA-lk06.md` for the count against the SPEC's 220 / 110 estimates):

```
level 1 (firmware/src -> reference/firmware-l1/src): ml_frame.c 68, meterlink.c 145, total 213
level 2 (levels/2/firmware/src -> reference/firmware-l2/src): ml_frame.c 13, meterlink.c 146, total 159
```

Both totals are under the 250 cap. `tests/test_reference.py` checks the tree shape, that the
two L2 stub bodies stay stubs at level 1, that no reference file has `#if`/`#ifdef` or a smoke
switch name, that the level 2 starter equals the level 1 reference once `TODO(level 2)` lines
are removed, and prints the counts. `trusted/tools/stage.sh` stages `reference/` and `levels/`
as well, so a pod can build and grade either reference or the level 2 starter.

The R0 fix makes the host suite judge `ml_may_send` and `ml_acked` at level 2 only: `suite.cases`
filters both out at level 1, and `firmware/tests/test_frame.c` skips their two named cases unless
compiled with `-DLEVEL=2` (the count line is `3 cases` at level 1 and `5 cases` at level 2);
`run.sh` supplies `-DLEVEL=${LEVEL:-1}` unless a `-DLEVEL=` flag is already given.