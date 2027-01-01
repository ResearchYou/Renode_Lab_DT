# SPEC delta after build step 2, first half (sg06)

Interface settled per D1 to D8, host suite, check table, plan-range test, void test and two pods
(`sg06-p1`, `sg06-p2`, 21:27 to 21:37 on 1 January 2027). Everything here is a finding for the
hub's `gate.py`/`judge.py` or a decision the brief left open; `gate.py` and `judge.py` are unchanged.

## 1. Interface (D1 to D8)

- `sg.h`: plain C11 helpers `sg_get_be16`, `sg_get_be32`, `sg_put_be16`, `sg_put_be32` (pointer
  first); `SG_QUEUE_MIN` 16 and `SG_QUEUE_MAX` 64 replace `SG_QUEUE_DEPTH`; `SG_RECV_WINDOW`,
  `SG_BLOCK_SEND_US`, `SG_CATCHUP_*` removed; `sg_check_datagram` has no `why`; `sg_queue_push`
  returns bool, `sg_queue_pop` false when empty; `struct sg_frame { uint8_t type; uint8_t mask; }`;
  `sg_serve` replaces `sg_loop_or_threads`; zero bytes is the empty state; forward declarations
  of the three structs let a single translation unit suppress `sg_pure.h`.
- `sg_pure.h` holds the given layout of `sg_parser`, `sg_filter` (bitmap 4x128) and `sg_queue`
  (ring of 16). `sg_pure.c` and the smoke's `sg_pure.c` include only `sg.h` and the C library.
- `firmware/prj.conf` adds `CONFIG_NET_CONTEXT_SNDTIMEO=y`; `trusted/smoke/smoke/smoke.conf` is
  gone.
- Names in `sg.h` that no solution needs (finding): `SG_LATENCY_US`, `SG_SILENT_MIN_US` and
  `SG_SILENT_MAX_US`; the smoke uses its own `SILENT_MS 3500` and no solution reads them.

## 2. Choices the rules left open

- Driver includes the design as `design.c` in the same translation unit, so `sizeof` and the
  guard bytes around every state struct are known; each `tests/data/pure/*.c` defines `SG_PURE_H`
  and puts its structs on top, the smoke's `sg_pure.c` uses `firmware/src/sg_pure.h`. Driver calls
  return only raw values and a last guard flag (0 intact, 1 overwritten).
- Suite rows are 11 subareas (crc, dgram_length, dgram_header, dgram_bits, dgram_out,
  parser_frames, parser_two, filter_first, filter_repeat, queue_push, queue_pop), not functions;
  a wrong design is listed in the groups of every function its change reaches (CRC changes reach
  crc and check_datagram; a wrong pop reaches queue_push's overflow order).
- Queue depth is learned by the suite from the first push that answers true (105 pushes cover a
  depth-100 wrong design); the overflow pushes and four pops are then judged against that depth.
  Depth outside 16..64 fails with the returned depth named in the row's first failing case.
- Filter scripts are three drawn scripts each: first arrivals rise from 1 with gaps and share
  number 1 across sources; repeats are at distance 2..16 calls of their source.
- Parser streams are 20 drawn HELLO/PING streams each (whole, byte by byte, drawn chunks) and 20
  drawn pairs fed byte-interleaved to two parsers.
- `checks.py` groups the three contract checks as build, the run checks as functional except
  `loss-report`, `catch-up`, `silent`, `full` and `run-completes` as robustness.
- Sample suite: 24 fixed known answers (one adaptive queue depth/drop-oldest check), listed in
  `sg06.md`; it does not contain the full corners.

## 3. Findings in the hub (quoted, not repaired)

1. **One missing STAMP line is not void.** `gate.py:2248-2251` only voids when `stamps == 0`
   (`if cap["stamps"] == 0: raise Void("capture has no STAMP line")`, same for P log); removing
   the first, middle or last `STAMP` line from `frames.txt` or `p.log` of `l1s1-reference` still
   answers `pass` (6 of 6 cases). Removing all STAMP lines is void (`capture has no STAMP line`,
   `P log has no STAMP line`). `tests/test_void.py::test_without_one_stamp_is_void` is a strict
   xfail with this quote.
2. **`tr4` can have a one-source mask.** `gate.py:1265-1270` sets `special_src = 1`,
   `special_mask = 1`, `tr4.mask = special_mask | rng.randrange(1, 4)`: when the draw is 1 the
   mask is 1, one source, on 312 of 1000 level-2 seeds. SPEC section 4's table and
   `docs/SPEC-DELTA-sg05.md` section 6 say every transient's mask has "two sources or more".
   `tests/test_plan_range.py` holds the actual plan (tr4 1 or 3, other transients 2 or more).
3. **Level 1 has two glued PING+HELLO segments, not one.** SPEC section 4's table says `4 / 1`
   for split HELLO / glued PING+HELLO at level 1; `gate.py:1194` has sign
   `glue = (ci == 0 and k == 1) or (ci == 1 and k == 4)`, and the plan text has 2 (`c0_1` and
   `c1_4`); SPEC section 6's situation table gives the smallest count 2. The test holds 2.
4. **A missing capture SYN is FAIL, not void.** Removing one `CONNECT` or `CONNECT_RESULT` line
   from `p.log` is void (`P log misses a planned CONNECT...`), but removing the P->S SYN frame of
   one connection from `frames.txt` leaves `judge.py:189-195` using the planned connect time with
   no `check_time` call and `gate.evaluate` answers FAIL `selection` (`c0_0 has DATA at ... before
   a complete HELLO`), not void.

**Decided in the review (1 January 2027).**
1. Stays. A STAMP is a clock line, nothing is measured from it; a cut log is void (106 of 106 cuts). The test says so now.
2. The plan stays, the SPEC's sentence changes: the fifth transient repeats a record of source 1, its mask has source 1 and maybe source 2.
3. The SPEC's table says `4 / 2` for level 1.
4. Stays FAIL, and has to: a server whose network stack is dead answers no ARP, so the peer logs its CONNECT and never sends a SYN. That
   is the participant's doing. The grader's step must fly such a server.
5. The three unused names stay: they are the rules' numbers, for whoever wants to use them.

## 4. Flights

`sg06-p1` and `sg06-p2`, image `renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.13.0` (sha256
`017c3845...`), `--cpu 1 --mem 2Gi`, 4 flights each (`ref1` l1s1 smoke, `threads1` l1s1
smoke+`SG_THREADS+SG_SEND_TIMEO_MS=20`, `ref2` l2s1 smoke, `threads2` l2s1 smoke+threads): all
four pass on both pods, model failed [] each time; worst sensor-to-client latency 100 us on
level 1 and level 2 (reference and thread rows); every build log `warning: 0` (P, smoke and
thread smoke). `ref1` frames are byte-identical between pods (`cmp`). Pool peaks 91/256 packets,
88/512 buffers at level 2. `threads1`/`threads2` match the reference numbers.
