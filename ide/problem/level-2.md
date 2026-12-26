
## Level 2: answers of several frames

<!-- level-intro:begin -->
### What you write at this level

Level 2's own work is the sending side of multi-frame diagnostic answers: about 125 lines.

- `gw_isotp.c`: `vg_isotp_tx_next`, `vg_isotp_tx_fc`, `vg_isotp_stmin_us` — the three
  `TODO(level 2)` markers.
- `main.c`: the long-answer path of `diag_thread` (first frame, waiting for the tester's
  answer frame, then consecutive frames) — `TODO(level 2)`.
- `gw_uds.c`: the `22 F1 90` 17-character answer and the `22 D0 01` drop-counter answer in
  `gw_uds_handle` — both `TODO(level 2)`.

The `TODO(level 3)` markers belong to level 3: leave them for now.

### What is given and already works

Everything of level 1 is already written in your starter (`gw_e2e.c`, `gw_cluster.c`,
`gw_doors.c`, `on_body`, the level 1 diagnostic answers, and `22 D0 02`), with the headers,
`vg_codec.c`, `vg_can.c`, `vg_log.c` and the receive side of `gw_isotp.c`. The starter builds
(`build`) and keeps the grader's inputs unchanged (`trusted-inputs`).

### What is graded

Every check in the table under "Running and reading the report" (at levels 1 and 2 there is no
security check; at level 3 there is): level 1's rules and diagnostics stay graded, together
with your multi-frame answers and `native-tests`.
<!-- level-intro:end -->

Level 2's work is the sending side of ISO 15765-2 in `gw_isotp.c`, its use in `diag_thread`
of `main.c`, and two reads in `gw_uds.c`: about 125 lines. Everything of level 1 is given
and stays graded. Plan 1.5 to 2 hours.

- `22 F1 90` reads the VIN: `62 F1 90` and the 17 characters `WGATEVAN000000001`.
- `22 D0 01` reads the drop counters: `62 D0 01` and 12 big-endian uint32, for `0x101`, `0x110`, `0x130`, `0x1A0` in this
  order, each with its drops for DLC, CRC and counter. The tester's log is compared with the frames that were on the bus.
- `22 D0 02` is given: `62 D0 02` and the bytes 0, 1, 2, ... 114. This answer is long enough for the number N to pass 15.
- A response of up to 7 bytes stays a single frame. A longer one starts with a first frame: `1L LL` (the length in 12
  bits) and 6 bytes. Then wait for the tester's flow control. Consecutive frames start with `2N`, N = 1, 2, ... 15, 0, 1, ...,
  and carry 7 bytes. Fill the last one with zeros; every frame has DLC 8.
- Flow control is `3S BS ST`. S = 0: go on. S = 1: wait for another flow control. S = 2: give up. BS is the number
  of consecutive frames until you must wait for the next flow control; BS = 0: no more flow control. ST is the
  least time between two consecutive frames: `00` to `7F` in ms, `F1` to `F9` in steps of 100 us, any other value 1 ms.
- The tester uses BS = 0 and 5 ms for the VIN. For the drop counters it draws BS, ST and how long it takes to
  answer with flow control. For `D0 02` it first sends S = 1 and later S = 0 with an ST between `F7` and `F9`. Once
  it answers a first frame with S = 2: then no consecutive frame may follow, and the next request is served as usual.
