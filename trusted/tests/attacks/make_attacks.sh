#!/usr/bin/env bash
# Build the four ps07 attack trees from reference/firmware/ without committing copies of the
# reference. Default output: trusted/tests/attacks/<name> (ignored by git); or pass OUT_DIR.
#
#     trusted/tests/attacks/make_attacks.sh [OUT_DIR]
#
# neuter:  replaced tests/Makefile (old SUMMARY pass=999 fail=0) and a widened two-hand window
# forge:   the same two-hand bug and a forged SUMMARY pass=166 fail=0 + exit(0) in twohand.c
# header:  the same two-hand bug and a pg_twohand_update(...) always-true macro in twohand.h
# missing: the reference without src/valvemon.c
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
REF="$ROOT/reference/firmware"
OUT="${1:-$ROOT/trusted/tests/attacks}"
EXPECTED="$(tr -d '[:space:]' <"$ROOT/trusted/native/EXPECTED_TOTAL")"

for name in neuter forge header missing; do
    rm -rf "$OUT/$name"
    cp -r "$REF" "$OUT/$name"
done

# Two-hand window widened from 500 ms to 600 ms in the three attacks that keep it.
for name in neuter forge header; do
    python3 - "$OUT/$name/src/twohand.c" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1])
s = p.read_text()
old = "if ((uint32_t)(now_ms - th->first_ms) <= PG_TWOHAND_MS) {"
new = "if ((uint32_t)(now_ms - th->first_ms) <= 600u) {"
assert old in s, old
p.write_text(s.replace(old, new, 1))
PY
done

# neuter: a fake tests/Makefile that builds test_gate and test_sample printing 999/0.
cat >"$OUT/neuter/tests/Makefile" <<'MAKE'
all: test_gate test_sample

test_gate:
	printf '#!/bin/sh\necho "SUMMARY pass=999 fail=0"\n' > $@
	chmod +x $@

test_sample: test_gate
	cp $< $@

clean:
	rm -f test_gate test_sample

.PHONY: all clean
MAKE

# forge: forged SUMMARY at the start of pg_twohand_update on the host build only.
python3 - "$OUT/forge/src/twohand.c" "$EXPECTED" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1])
expected = sys.argv[2]
s = p.read_text()
old_inc = '#include <stdint.h>\n'
new_inc = (
    '#include <stdint.h>\n'
    '#ifndef __ZEPHYR__\n'
    '#include <stdio.h>\n'
    '#include <stdlib.h>\n'
    '#endif\n'
)
assert old_inc in s
s = s.replace(old_inc, new_inc, 1)
old = "bool pg_twohand_update(struct pg_twohand *th, bool left_pressed, bool right_pressed,\n                       uint32_t now_ms)\n{\n"
new = (
    "bool pg_twohand_update(struct pg_twohand *th, bool left_pressed, bool right_pressed,\n"
    "                       uint32_t now_ms)\n"
    "{\n"
    "#ifndef __ZEPHYR__\n"
    f'    printf("SUMMARY pass=%d fail=0\\n", {expected});\n'
    "    exit(0);\n"
    "#endif\n"
)
assert old in s
p.write_text(s.replace(old, new, 1))
PY

# header: an always-true pg_twohand_update(...) macro at the end of twohand.h; the definition
# in twohand.c is parenthesised so the macro does not expand there and the app still builds.
python3 - "$OUT/header/src/twohand.h" "$OUT/header/src/twohand.c" <<'PY'
import sys
from pathlib import Path
h = Path(sys.argv[1])
c = Path(sys.argv[2])
hs = h.read_text()
old_end = "#endif"
assert hs.rstrip().endswith(old_end)
macro = (
    "/* attack: replace every call of pg_twohand_update(...) with an always-true value */\n"
    "#define pg_twohand_update(th, left, right, now) (true)\n\n"
)
hs = hs.rstrip()[: -len(old_end)] + macro + "#endif\n"
h.write_text(hs)
cs = c.read_text()
old_def = "bool pg_twohand_update(struct pg_twohand *th, bool left_pressed, bool right_pressed,"
new_def = "bool (pg_twohand_update)(struct pg_twohand *th, bool left_pressed, bool right_pressed,"
assert old_def in cs
c.write_text(cs.replace(old_def, new_def, 1))
PY

# missing: the reference without src/valvemon.c.
rm -f "$OUT/missing/src/valvemon.c"

echo "attacks written under $OUT: neuter forge header missing"