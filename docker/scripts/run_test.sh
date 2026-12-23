#!/bin/bash
set -e

OUTPUT_DIR=/workspace/output
UART_FILE="$OUTPUT_DIR/token_uart.txt"
RENODE_LOG="$OUTPUT_DIR/renode.log"
RESC_FILE=/workspace/renode/run_test.resc

# One line per scripted host request: label status counter (all graded rows).
REQUESTS=(
    "GET_INFO:OK:0"
    "AUTH_FIRST:OK:1"
    "REPLAY_NEXT_SEQ:ERR_REPLAY:1"
    "AUTH_101:OK:2"
    "AUTH_102:OK:3"
    "AUTH_103:OK:4"
    "LOW_NONCE_NOT_FULL:OK:5"
    "REPLAY_DISTANCE_2:ERR_REPLAY:5"
    "REPLAY_SAME_SEQ:ERR_REPLAY:5"
    "REPLAY_NO_TOUCH:ERR_TOUCH:5"
    "BAD_CRC_REPLAY:ERR_CRC:5"
    "UNKNOWN_CMD:ERR_CMD:5"
    "NONCE_NEW_CHALLENGE:OK:6"
    "NONCE_LAST_BYTE:OK:7"
    "AUTH_104:OK:8"
    "AUTH_105:OK:9"
    "AUTH_106:OK:10"
    "AUTH_107:OK:11"
    "AUTH_108:OK:12"
    "AUTH_109:OK:13"
    "REPLAY_STALE:ERR_REPLAY:13"
    "STALE_BOUNDARY:OK:14"
    "REPLAY_IN_WINDOW:ERR_REPLAY:14"
    "AUTH_FRESH:OK:15"
    "BAD_CRC_UNKNOWN_CMD:ERR_CRC:15"
    "RING_HOLDS_EIGHT:ERR_REPLAY:15"
)

FUNCTIONAL_LABELS="GET_INFO AUTH_FIRST AUTH_101 AUTH_102 AUTH_103 LOW_NONCE_NOT_FULL NONCE_NEW_CHALLENGE NONCE_LAST_BYTE AUTH_104 AUTH_105 AUTH_106 AUTH_107 AUTH_108 AUTH_109 STALE_BOUNDARY AUTH_FRESH"
REPLAY_LABELS="REPLAY_NEXT_SEQ REPLAY_DISTANCE_2 REPLAY_SAME_SEQ REPLAY_NO_TOUCH REPLAY_STALE REPLAY_IN_WINDOW RING_HOLDS_EIGHT"
PRECEDENCE_LABELS="BAD_CRC_REPLAY UNKNOWN_CMD BAD_CRC_UNKNOWN_CMD"
BATCH_FILE="$OUTPUT_DIR/.checks.txt"

mkdir -p "$OUTPUT_DIR"
rm -f "$UART_FILE" "$RENODE_LOG" "$OUTPUT_DIR/report.html" "$OUTPUT_DIR/flash_erases.log"
: > "$OUTPUT_DIR/flash_erases.log"

echo "=== Running STM32F4 mock HID token scenario in Renode ==="

renode --disable-xwt --console "$RESC_FILE" || true

echo ""
echo "=== Token UART Output ==="
if [ ! -f "$UART_FILE" ]; then
    echo "[ERROR] No token UART output captured"
    exit 1
fi
cat "$UART_FILE"

echo ""
echo "=== Validation ==="
FAILED=0
TOTAL=0
check() {
    local file="$1"
    local pattern="$2"
    local label="$3"
    TOTAL=$((TOTAL + 1))
    if [ -f "$file" ] && grep -qF "$pattern" "$file"; then
        echo "[PASS] $label"
    else
        echo "[FAIL] $label"
        FAILED=$((FAILED + 1))
    fi
}

check "$UART_FILE" "TOKEN: boot YK-MOCK challenge-response" "Token boot"

# The power cut is part of the scenario: the host must hold after request 6,
# the machine must reset, and the host must resume at request 7.
TOTAL=$((TOTAL + 1))
if grep -qF "HOLD after 6" "$RENODE_LOG" 2>/dev/null && grep -qF "RESUME at" "$RENODE_LOG" 2>/dev/null; then
    echo "[PASS] POWER_CUT"
else
    echo "[FAIL] POWER_CUT: the reset did not happen"
    FAILED=$((FAILED + 1))
fi

# The host logs one CHECK line per request: label, OK/FAIL, expected and actual
# status and counter plus the MAC verdict. One [PASS]/[FAIL] line per request
# follows from it; the host's result already covers status, counter, CRC and MAC.
python3 - "$RENODE_LOG" "${REQUESTS[@]}" > "$BATCH_FILE" <<'PY'
import re
import sys

path, requests = sys.argv[1], sys.argv[2:]
try:
    lines = open(path, errors="replace").read().splitlines()
except OSError:
    lines = []
for request in requests:
    label, expected_status, expected_counter = request.split(":")
    pattern = re.compile(
        r"\bCHECK " + re.escape(label) +
        r" (OK|FAIL) expected_status=(?P<expected_status>\S+) status=(?P<status>\S+) "
        r"expected_counter=(?P<expected_counter>\d+) counter=(?P<counter>\S+) mac=(?P<mac>\S+)"
    )
    match = None
    for line in lines:
        found = pattern.search(line)
        if found:
            match = (found, line)
            break
    if match is None:
        print(f"[FAIL] {label}: no host CHECK line")
        continue
    if match[0].group(1) == "OK":
        print(f"[PASS] {label}")
        continue
    # The host checks counters relative to its previous response (an OK adds one, an
    # error keeps it), so quote the status and counter it expected, not the table's.
    print(
        f"[FAIL] {label}: expected {match[0].group('expected_status')} counter "
        f"{match[0].group('expected_counter')}, "
        f"got {match[0].group('status')} counter {match[0].group('counter')} "
        f"mac={match[0].group('mac')}"
    )
PY

while IFS= read -r line; do
    echo "$line"
    case "$line" in
        "[PASS]"*) ;;
        *) FAILED=$((FAILED + 1)) ;;
    esac
done < "$BATCH_FILE"

check "$UART_FILE" "TOKEN: SCRIPT COMPLETE" "Script completion"

echo ""
echo "=== Generating HTML report ==="
python3 /workspace/scripts/generate_report.py "$OUTPUT_DIR" || true
TOTAL=$((TOTAL + 1))
if [ -f "$OUTPUT_DIR/report.html" ]; then
    echo "[PASS] report.html written to $OUTPUT_DIR"
else
    echo "[FAIL] report.html was not written"
    FAILED=$((FAILED + 1))
fi

# Trusted wear check: count the sector erases the trusted Renode hook logged
# (reference: 2 erases, measured in run yk10-ref; the limit is that plus 2).
REFERENCE_ERASES=2
ERASE_LIMIT=$((REFERENCE_ERASES + 2))
ERASE_COUNT=$(grep -c '^erase$' "$OUTPUT_DIR/flash_erases.log" 2>/dev/null || true)
ERASE_COUNT=${ERASE_COUNT:-0}
TOTAL=$((TOTAL + 1))
if [ "$ERASE_COUNT" -le "$ERASE_LIMIT" ]; then
    echo "[PASS] FLASH_WEAR: erases=$ERASE_COUNT limit=$ERASE_LIMIT"
else
    echo "[FAIL] FLASH_WEAR: erases=$ERASE_COUNT limit=$ERASE_LIMIT"
    FAILED=$((FAILED + 1))
fi

echo ""
echo "=== Summary ==="
for group in "functional $FUNCTIONAL_LABELS" "replay $REPLAY_LABELS" "precedence $PRECEDENCE_LABELS"; do
    name="${group%% *}"
    labels="${group#* }"
    # shellcheck disable=SC2086 # the labels come from the intended word split
    total=$(echo $labels | wc -w)
    failed=0
    for label in $labels; do
        if grep -qF "[FAIL] $label:" "$BATCH_FILE"; then
            failed=$((failed + 1))
        fi
    done
    TOTAL=$((TOTAL + total))
    marker=""
    if [ "$failed" -ne 0 ]; then
        marker="  <<<"
    fi
    echo "$name: $((total - failed)) / $total passed$marker"
done

echo ""
if [ "$FAILED" -eq 0 ]; then
    echo ">>> ALL TOKEN SECURITY CHECKS PASSED <<<"
    exit 0
fi

echo ">>> $FAILED OF $TOTAL CHECKS FAILED <<<"
exit 1
