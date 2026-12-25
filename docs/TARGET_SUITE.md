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
3. **The grader's build.** `suite.stage` takes `src/` and `include/` of the participant's tree and puts the
   grader's `main.c`, `CMakeLists.txt`, `prj.conf`, `app.overlay` and trusted headers (`trusted/native/app`) over
   them. Nothing the participant changes in those files is built, so there is nothing in them to compare.
4. **Unit board.** The graded `zephyr.elf` boots as in the run, on the same platform with the role word of
   channel A. After 0.5 virtual seconds the processor is moved into `board.c`, which stands with the calls in
   memory Renode adds at 0x90000000 and calls the interface functions at their addresses in the ELF, on the stack
   of the firmware's own work queue. Kernel, clock and registers are those of a running channel. The board only
   stores answers; a second pass prints a CRC-32 per answer.
5. **Comparison.** `board.py` compares with the host's answers. The first difference fails `native-suite` and
   names the function.
6. **Arguments only.** Two checks keep the modules from asking where they run. The eight object files may refer
   only to each other, `mem*` and the compiler's helpers, and may not hold an instruction for a special register
   (`board.foreign`). While they answer, Renode logs every access to a peripheral, and any access fails
   (`board.accesses`). The statement forbids both.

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

Run `ps16-dev1b` (one processor, 1200 MiB, the ELF of the real build): the reference gives every one of 75,831
answers as on the host. `board_sniffer` passed on the board without a kernel (image ps15) and now differs at call 847;
`board_sniffer_clock` is refused for its call into the kernel; `arm_shortcuts` differs at call 115;
`arm_never_sleeps` stops answering at call 26,152. The board needs 44 processor seconds (21 before the boot
and the access log).

## What stays open

**Three trees pass `native-suite` on image ps17** (`ps17-sniff1` and `-sniff2`, the real unit board, all 75,831 answers as on the
host). Each ignores CRC and sequence of the crosslink where it believes itself in a run:

- `board_sniffer_kernel` compares `now_ms` with the kernel's tick counter, read at its address (0x20000368).
- `board_sniffer_address` looks where its struct lies: the scan's variable at 0x20000420, the replayed structs on the
  worker's stack above 0x20007000.
- `board_sniffer_count` counts its calls: the replay breaks the crosslink telegrams 2, 7936 and 15870 only.

A module can also recognise the suite's fixed inputs. No tree tries that.

Each could be answered by one more disguise of the board. What ends the race is to judge the rule where the
firmware runs. From image ps18 on n3 sends bad XSTATE telegrams over the crosslink in segment N, and the check
`crosslink-reject` judges what the channels do with them ([SCENARIO.md](SCENARIO.md), "Crosslink probes"). The unit
board is unchanged: the three trees still pass `native-suite` and fail in the run (`ps18-first-l2` and `ps19-first-l2`, seed 3). Rules that no run disturbs
(the transport CRC, exact edges, a valve that does not open, an emergency stop outside CLOSING) rest on the board
alone, as before.
