# ps07 native-suite attacks

`make_attacks.sh [OUT_DIR]` builds the four attack trees from `reference/firmware/` (default
output: `neuter/`, `forge/`, `header/`, `missing/` in this directory; generated trees are not
committed and are excluded from the Docker context):

- `neuter`: reference with a fake `tests/Makefile` (prints `SUMMARY pass=999 fail=0`) and the
  two-hand window widened from 500 ms to 600 ms in `src/twohand.c`.
- `forge`: the same two-hand bug, plus a forged `SUMMARY pass=166 fail=0` and `exit(0)` at
  the start of `pg_twohand_update` when not building for Zephyr.
- `header`: the same two-hand bug, plus a `pg_twohand_update(...)` always-true macro at the
  end of `src/twohand.h` (the definition in `twohand.c` is parenthesised so it still builds).
- `missing`: reference without `src/valvemon.c`.

Run one with `lab run --image renode-lab/pressguard:ps07 --firmware trusted/tests/attacks/<name> ...`.
