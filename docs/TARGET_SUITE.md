# The host suite's calls on a board

**Problem.** The host suite sees code compiled for the build host, the segments see code compiled for
the Cortex-M4. A rule that no segment exercises could be wrong under `#if defined(__arm__)` and pass:
`redteam/arm_shortcuts.patch` passed every check.

**Solution.** The participant's own answers on the host are the reference. The suite runs as a judge that
sends every call to the modules as a telegram (`trusted/native/rpc.h`); it records them. Afterwards one
emulated board makes the same calls to the modules in the graded ELF. If the suite is green and every
answer is the same on the board, the suite holds on the board. The board knows no expected value.

## Parts

1. **Recording.** `trusted/native/rpc_proxy.c.in` writes calls and answers to a file the participant's user
   cannot open. The record is the full suite's at every level, for the code that knows the target can sit in a
   module the level does not open.
2. **Time.** The suite runs three times, with 0, 26 and 35 s added to every `now_ms`, so code that waits for a
   time of the plan answers differently. A module that fails only in a later run fails `native-suite` as well.
3. **Unit board.** `board.c` and `rpc_server.c`, without a kernel, in memory Renode adds at 0x90000000 beside
   the calls. The channel's `zephyr.elf` is loaded as in the run, its `.data` straight into RAM, and is never
   started: `board.c` calls the interface functions at their addresses in it. So the graded machine
   code itself is compared, whatever `CMakeLists.txt` did.
4. **Comparison.** The board prints a CRC-32 per answer on USART2; `board.py` compares. The first difference
   fails `native-suite` and names the function.

## Details

- Structs travel whole. Both halves use `-fshort-enums`, as the Cortex-M4 ABI does, and call 0 compares sizes and
  offsets of all structs: a difference there voids the run.
- `rpc_server.c` zeroes the padding before it answers (`gen_rpc.py` takes the fields from the trusted headers).
- Functions the linker dropped are not compared; in the reference that is `pg_frame_parse`, for `main.c` parses the
  stream itself. `pg_scan`, `pg_scan_init`, `pg_scan_input` and
  `pg_scan_xstate` must be there.
- Renode's failure voids the run. A fault, or no answer within 60 virtual seconds, is the firmware's.
- `tools/hostsim` stands in for the board with the modules compiled with `-D__arm__` on the host.

## Measured

Run `ps14-dev1` (one processor, 2 GiB, the ELF of the real build): the reference gives every one of 75,831 answers
as on the host at levels 1 and 2. `arm_shortcuts` differs from call 115 on, `timeline` from call 117 on. The board
needs 25 processor seconds.

## What stays open

- A module can recognise the unit board: the kernel's clock stands still and registers have other
  values. The statement forbids both; nothing checks it.
- `main.c` is not compared: a wrong parser or slot there shows only in the segments.
- An injector on the crosslink, as n3 is on the cell network, would show an ignored CRC there in the run
  itself. It costs a sixth node in segment N.
