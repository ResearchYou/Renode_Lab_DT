One directory per `name: pass` row of EXPECTED: only the files that differ from the starter, which
`tests/pack.py` lays over the starter of the level.

- `darius/` (level 1): a persona's solution of image aql15, as it flew. `src/control.c` is the persona's own work;
  the other five are the starter's files of that time (23 and 24 December), kept so that the row stays the tree that
  was judged.
- `by_the_hints/` (level 2): written from the statement and `docs/hints-l2.md` alone, by the author of the hints. It
  is the proof that the hints lead to a solution, so change it with them.
- `last_row_first/` (level 2): the same with an answer wait of 130 ms, a pause of 65 ms, a probe every 800 ms, all
  units due at boot, and of the units that are due the last row of the table first. The statement allows all of it;
  `scada-mirror` failed it on 23 of 40 draws until 30 December, seed 1716087199 among them.
- `text_alone_a/` and `text_alone_b/` (level 2): two different designs a worker wrote from the statement and the starter alone, without the
  reference or the hints. Both passed 10 of 10 fresh seeds on image aql26. `text_alone_b` is its first version: with it the noise of F5 fell on the
  answer to a write, and the run was void until the noise waited for an idle bus.
- `ends_of_the_pauses/` (level 2): `text_alone_a` with 190 ms between two requests (50 to 200 are allowed) and exactly 50 ms after a busy answer
  ("50 ms or more"). `busy-retry` refused it at 12 of 12 seeds until 31 December.
