#!/usr/bin/env bash
# Item 1 measurement for hc14: with B3 in (ref_plus_b3), measure the FC halolink ISR busy
# time per command kind and the one-frame wire time. Runs inside a lab job on a copy of the
# repository, so the committed tree and reference firmware are untouched:
#
#   OUT=/workspace/output bash trusted/tools/measure_b3.sh
#
# It applies trusted/mutations/ref_plus_b3.patch to a copy of reference/firmware, adds two
# trace_mark() calls (0xE000|op / 0xF000|op) around execute_cmd's switch so the FC trace ring
# marks the command handler, replaces the BC plan in the copy with a diagnostic plan that sends
# each command kind 5 times (DUMP_LOG twice) followed 1.5 ms later by a TRACE probe, and runs
# run_bc.sh at level 2. The probe reply's trace events give the ISR pair and marks; the BC
# cmd/ack lines give the exact virtual-time round trip.
set -euo pipefail

HERE="$(cd "$(dirname "$0")/.." && pwd)"   # trusted/
REPO="$(cd "$HERE/.." && pwd)"
OUT="${OUT:-/tmp/halo-measure-out}"
MDIR="${MDIR:-/tmp/halo-measure}"

rm -rf "$MDIR"
mkdir -p "$MDIR" "$OUT"
cp -r "$REPO" "$MDIR/repo"
R="$MDIR/repo"

python3 - "$R/trusted/mutations/ref_plus_b3.patch" "$R/reference/firmware" <<'PY'
import re, sys
from pathlib import Path
patch = Path(sys.argv[1]).read_text()
root = Path(sys.argv[2])
lines = patch.splitlines(keepends=True)
hunks = {}
old_path = None
i = 0
while i < len(lines):
    line = lines[i]
    if line.startswith("--- "):
        old_path = line[4:].split("\t")[0].strip()
        hunks.setdefault(old_path, [])
        i += 1
        continue
    if line.startswith("+++ "):
        i += 1
        continue
    m = re.match(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
    if m:
        start = int(m.group(1)); old = []; new = []
        i += 1
        while i < len(lines) and not lines[i].startswith(("@@ ", "--- ", "+++ ")):
            h = lines[i]
            tag, body = h[:1], h[1:]
            if tag in (" ", "-"):
                old.append(body)
            if tag in (" ", "+"):
                new.append(body)
            i += 1
        hunks[old_path].append((start, old, new))
        continue
    i += 1
for old_path, hs in hunks.items():
    rel = old_path[2:] if old_path.startswith(("a/", "b/")) else old_path
    p = root / rel
    src = p.read_text().splitlines(keepends=True)
    out = []; cur = 0
    for start, old, new in sorted(hs, key=lambda h: h[0]):
        pos = start - 1
        if src[pos:pos + len(old)] != old:
            sys.exit(f"patch mismatch in {rel} at {start}")
        out.extend(src[cur:pos]); out.extend(new); cur = pos + len(old)
    out.extend(src[cur:])
    p.write_text("".join(out))
PY

# Add the two trace_mark calls around execute_cmd in the staged copy.
python3 - "$R/reference/firmware/src/uplink.c" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1])
s = p.read_text()
s = s.replace(
    "static void execute_cmd(const struct halo_cmd *m)\n{\n    uint8_t status = HALO_STATUS_OK;\n",
    "static void execute_cmd(const struct halo_cmd *m)\n{\n    uint8_t status = HALO_STATUS_OK;\n\n    trace_mark((uint16_t)(0xE000u | m->op));\n",
    1,
)
s = s.replace(
    "    uplink_send_ack(m->id, status);\n}\n\nstatic void handle_frame(void)",
    "    uplink_send_ack(m->id, status);\n    trace_mark((uint16_t)(0xF000u | m->op));\n}\n\nstatic void handle_frame(void)",
    1,
)
p.write_text(s)
PY

# Diagnostic BC plan: 5 x {NOP, PARAM_SET, CAL, TRACE} and 2 x DUMP_LOG, each followed 1.5 ms
# later by a TRACE probe, 30 ms between pairs, from 9.12 s to 9.7515 s.
python3 - "$R/trusted/bc/src" <<'PY'
import sys
from pathlib import Path
d = Path(sys.argv[1])
kinds = []
for _ in range(5):
    kinds += [0, 1, 2, 4]
kinds += [3, 3]
pairs = len(kinds)
start = 9_120_000
span = 30_000
gap = 1_500
entries = []
for i, op in enumerate(kinds):
    t = start + i * span
    entries.append((t, op))
    entries.append((t + gap, 4))
assert len(entries) == 2 * pairs
ops_c = ", ".join(str(op) for _, op in entries)
times_c = ", ".join(f"{t}u" for t, _ in entries)
(d / "plan.h").write_text(f"""#ifndef PLAN_H
#define PLAN_H
#include <stddef.h>
#include <stdint.h>
#ifndef HALO_PHASE_US
#define HALO_PHASE_US 0u
#endif
#define PLAN_BLOCK_COUNT 258u
#define PLAN_FIRST_PASS 8u
#define PLAN_SECOND_PASS_FIRST 208u
#define PLAN_SECOND_PASS_COUNT 50u
#define PLAN_SLOW_STEP_US 200000u
#define PLAN_FAST_STEP_US 20000u
#define PLAN_FIRST_US 500000u
#define PLAN_FAST_FIRST_US 2000000u
#define PLAN_LAST_US 8980000u
#define PLAN_CMD_COUNT {len(entries)}u
#define PLAN_CAL_COUNT 1u
#define PLAN_DUMP_LOG_COUNT 1u
#define PLAN_PARAM_IDS 64u
#define PLAN_PARAM_HASH 2654435761u
#define PLAN_SET_NO_INDEX 64u
struct plan_cmd {{ uint8_t op; uint8_t index; }};
void plan_build(uint32_t sci_t_us[PLAN_BLOCK_COUNT]);
int32_t plan_cal_correction(uint16_t id);
void plan_build_events(uint32_t cal_t_us[PLAN_CAL_COUNT], uint32_t cmd_t_us[PLAN_CMD_COUNT],
                       struct plan_cmd cmds[PLAN_CMD_COUNT],
                       uint32_t dump_t_us[PLAN_DUMP_LOG_COUNT], uint32_t *trace_t_us);
#endif
""")
(d / "plan.c").write_text(f"""#include "plan.h"
#include "halo_msgs.h"

int32_t plan_cal_correction(uint16_t id)
{{
    int32_t c = (int32_t)(((uint32_t)id * 151u) % 801u) - 400;
    return c == 0 ? -212 : c;
}}

void plan_build(uint32_t sci_t_us[PLAN_BLOCK_COUNT])
{{
    size_t i = 0;
    while (i < PLAN_FIRST_PASS) {{
        sci_t_us[i] = PLAN_FIRST_US + (uint32_t)i * PLAN_SLOW_STEP_US;
        i++;
    }}
    for (size_t b = 0; b < PLAN_SECOND_PASS_FIRST - PLAN_FIRST_PASS; b++)
        sci_t_us[i++] = PLAN_FAST_FIRST_US + (uint32_t)b * PLAN_FAST_STEP_US;
    for (size_t b = 0; b < PLAN_SECOND_PASS_COUNT; b++)
        sci_t_us[i++] = PLAN_LAST_US - (uint32_t)(PLAN_SECOND_PASS_COUNT - 1u - b) * PLAN_FAST_STEP_US;
}}

void plan_build_events(uint32_t cal_t_us[PLAN_CAL_COUNT], uint32_t cmd_t_us[PLAN_CMD_COUNT],
                       struct plan_cmd cmds[PLAN_CMD_COUNT],
                       uint32_t dump_t_us[PLAN_DUMP_LOG_COUNT], uint32_t *trace_t_us)
{{
    static const uint8_t ops[PLAN_CMD_COUNT] = {{{ops_c}}};
    static const uint32_t stamps[PLAN_CMD_COUNT] = {{{times_c}}};
    for (size_t i = 0; i < PLAN_CMD_COUNT; i++) {{
        uint8_t op = ops[i];
        uint32_t id = (uint32_t)i + 1u;
        cmd_t_us[i] = stamps[i];
        cmds[i].op = op;
        cmds[i].index = op == HALO_OP_PARAM_SET ? (uint8_t)(id % PLAN_PARAM_IDS) : PLAN_SET_NO_INDEX;
    }}
    cal_t_us[0] = 20000000u;
    dump_t_us[0] = 21000000u;
    *trace_t_us = 22000000u;
}}
""")
PY

mkdir -p "$OUT"
cd "$R/trusted"
WORK="$OUT/work" LEVEL=2 FC_DIR="$R/reference/firmware" bash run_bc.sh
cp "$OUT/work/out/bc-evidence.log" "$OUT/b3-measure-evidence.log"
python3 "$R/trusted/tools/b3_cost.py" "$OUT/b3-measure-evidence.log" | tee "$OUT/b3-cost-summary.txt"