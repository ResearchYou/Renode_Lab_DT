# What the second half of step 1 measured against the SPEC

No sentence of the SPEC or of `link.py` was changed and no limit was tuned. Runs are under
`~/lab-runs/lk03/`; the report is `~/lab-reports/20261226/lk03.md`.

## Measured constants (SPEC section 9 table)

| What | Assumed in the model | Measured | Run and lines |
|---|---|---|---|
| firmware burst (M1): 300 bytes, then 1000 bytes, in one `ml_send` | 0 us; all seen, in order | all bytes in order; 300 bytes take 75 us (400501..400576), 1000 bytes 250 us (1400991..1401241); largest neighbour gap 1 us | `lk03-m1` `m1-burst` |
| reader bytes lost during a long send (M2): 1000 flood frames against bursts of four 64-byte frames | none | 1000 of 1000 good frames counted, lost 0: neither the 512-byte queue nor the UART lost any | `lk03-m2m3` `m2-flood` |
| `ml_reg_read` of 4 / 64 / 900 bytes, READ line to first RX byte | 0 us | 1 / 6 / 81 us without the check; 3 / 41 / 569 us with `ml_fcs` over the value | `lk03-m2m3` `m3-reads` |
| check over 900 bytes (`ml_fcs`) | 0 us | 488 us added (81 -> 569 us); 900 bytes with the check still leaves 99431 us = 99.43 % of the 100000 us first-byte limit | `lk03-m2m3` `m3-reads` |
| cost of a run (M4): plain smoke, 10 seeds a level, min / median / max | section 8 estimate | L1 wall 6.01/6.34/6.49 s, processor 9.97/10.50/10.72 s, Renode maxrss 699928/706946/749372 kB; L2 wall 12.04/12.56/12.93 s, processor 21.88/22.98/23.74 s, maxrss 774236/779558/787388 kB | `lk03-m4` |
| cost of a never-sleeping probe (`ml_byte_get(b, 0)` poll), L2 s1 | step 4 | wall 84.99 s, processor 162.72 s (user 147.30 + sys 15.42), maxrss 1677000 kB | `lk03-spin` |
| step time against its plan `limit` (M5), 20 plain runs | choices; no step at limit | steps that can finish early: nearest 25.6 % (`l2s2-plain` step 15 read, 1076668 of 4200000 us; L1 nearest 21.8 %, `l1s10-plain` step 14); `noise`/`dup` and the L2 mute-fault read (step 17) run to their limit by design | `lk03-m4` |
| same seed in two pods with one staged tree (M6) | — | `cmp` equal for L1 s1 and L2 s1, on `k8s-worker2` (kernel 6.12.0-211.34.1) and `k8s-worker1` (6.12.0-124.47.1); the same two logs are also `cmp` equal to `lk02-matrixA2` after the `flood` edit | `lk03-m4`, `lk03-m2m3` |

The model's assumed values stay as they are: every measured value is far below the smallest
limit that depends on it (M3: 569 us against 100000 us, 99.43 % left; M1/M2 do not add time to
the reader's 260 us/byte schedule).

## The `flood` step

`ReaderPeer.cs` gained one step kind: `flood`, fields `count` and `fgap`; it sends `count`
empty RR frames starting `fgap` us apart beyond the 260 us byte cadence, ignores firmware
frames while in the step, and writes no new log line. The plain smoke logs at L1 s1 and L2 s1
are byte-identical to `lk02-matrixA2` (`cmp` equal).

## The register table (reviewer's point, M7)

`link.py`'s `Sim.register` takes `(serial, n) = self.serials.get(reg, (0, 4))`, logs a `READ`
line and returns `value(self.seed, reg, serial, n)` for every register:

```
309     def register(self, reg):
310         """The harness's read of the table: the value of the reader's latest request for it."""
311         serial, n = self.serials.get(reg, (0, 4))
312         self.log.append(f"{self.now} READ {reg:04x} {serial} {n}")
313         return value(self.seed, reg, serial, n)
```

- A register a later step names: `gen_plan.py` writes `value <reg> 0 4` for it
  (`gen_plan.py:33-35`, `values.setdefault(key, link.value(...))`), so `ReaderPeer.cs` finds
  real bytes for `(reg, 0, 4)`; after the request it finds `(reg, serial, n)`. `Sim` returns
  `value(seed, reg, 0, 4)` before the request and `value(seed, reg, serial, n)` after. Both
  agree.
- A register never named: `Sim` still returns `value(seed, reg, 0, 4)` (four pseudorandom
  bytes); `ReaderPeer.cs:140-141` has no table entry and latches `new byte[n]` (four zero
  bytes):
```
140                 if(!values.TryGetValue(Tuple.Create(reg, serial, n), out v))
141                     v = new byte[n];
```
- No check of `link.evaluate` fails a firmware that asks for registers no request named.
  `parse` turns every `READ` line into an item (`link.py:674-675`), and `evaluate` only uses
  it in a `dup` step:
```
833         if kind == "read":
834             if s and s["kind"] == "dup":
835                 bad("once", t, "the register was read again for a repeated request")
836             continue
```
  An extra ask in any other step changes no check; an ask during `dup` fails `once`.

Proposed SPEC sentence (one sentence):

> The register table answers any register at any time; a register no request names answers
> four zero bytes on the twin (the model's `Sim` returns `value(seed, reg, 0, 4)`), and an
> extra ask fails no check except a `READ` during a `dup` step, which fails `once`.

## Proposed SPEC changes

None beyond the sentence above.