# pb04: where the grader differs from the spec and its brief

- **The script.** `gen_resc.script` names `PartiBench.cs` under `trusted/renode/` of the tree and has
  no end marker. `grade.py` keeps the script and changes two things: the include path is the one under
  its own harness (an image has no `trusted/`), and labkit's end marker stands before `quit`
  (`labkit.completion` calls a run without it unfinished).
- **A wrong memory map is void.** No participant's file caused a `MapError`: run `pb04-a` passed
  25 of 25 with own kernel and user stacks, a partition and a 512-aligned array (P9), and with a
  1024-byte object in each of the sections `.user_stacks.ps_a0`, `.user_stacks.ps_a`, `.user_stacks.0`
  and `.noinit.ps_areas`. The built `linker.cmd` takes `.noinit.*` and `*(.user_stacks*)` unsorted, so
  `ps_glue.c`'s objects come before `supervisor.c`'s. This is evidence, not a proof for every
  construction in assembly.
- **`trusted-inputs`** is recorded by `labkit.sandbox.Manifest`, as in MedPanel: its group in
  `results.json` is `security`, not the table's `build`.
- **Times.** `bench.log` of seed 1 has the content of the committed flown logs (`pb04-a`): level 2
  byte for byte, level 1 with 16 lines that differ by at most 2 us (the smoke's level 1 wait changed
  since that log was flown).
