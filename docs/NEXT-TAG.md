# For the next image

- `trusted/tools/expected_rows.py` goes: nothing in a run reads it, and the generator lives in
  [`tests/expected_rows.py`](../tests/expected_rows.py) since 2 January (the old copy stays only because a file that goes
  into the image may not change under an image of record).

From the round `rl13-l1` (six of six passed, four at the first judged run, 27 to 115 minutes):

- R12 says "never drive a locked or occupied point", and the reference log drives P1 just after route 1 locked T1. Two of six stopped at
  it. The rule names the holder: never drive a point whose section a train occupies or another route holds.
- R1 or R12 says what happens when a proved point loses its detection later: the signal turns red, the point is not driven again, and the
  6 s belong to the first wait only. Today only the hints say it.
- The signal names SW, SE, M1, L1, M2 and L2 stand in the yard's drawing and on the pins; the table of terms names them too.
- R8's note says "allowed under Free", and Free is a paragraph 26 lines further down that is no heading: the note gives the allowance itself
  (green from proof up to 900 ms after it).
- "Allowed" and "due" of a release are defined by each other; three of six name them among the terms that took a second reading. One line of
  the example log annotated with both moments.

From the round `rl13-l2` (six of six passed, three at the first judged run, 21 to 46 minutes):

- `firmware/tests/run.sh` compiles `rl_pure.c` only. One of six lost three runs to one typo in three lines of `raillock.c`, and two more sessions of the two
  rounds asked for it: the script also compiles `src/raillock.c` with the host compiler, syntax only (`-fsyntax-only` against the board header
  and the few Zephyr names it uses), and prints every error. The report's `build` line gives all errors of the compiler, not the first.
- E7's text: mask 7 is T1 and AW of route 6 and M, where train 1 still stands. One session took it for a mistake of the log.
