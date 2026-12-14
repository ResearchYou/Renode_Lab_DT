#!/bin/bash
# Validates the sensor filter firmware on two streams: the published one and a fresh
# random one. Every SAMPLE/THRESHOLD/MODEL/DISAGREE/SUMMARY line is compared in order
# with filters_ref.py, so a hard-coded UART cannot pass.
set -e

OUTPUT_DIR=/workspace/output
UART_FILE="$OUTPUT_DIR/uart_output.txt"
UART_FILE_2="$OUTPUT_DIR/uart_output_2.txt"
RENODE_LOG="$OUTPUT_DIR/renode.log"
RENODE_LOG_2="$OUTPUT_DIR/renode_2.log"
RESC_FILE=/workspace/renode/run_test.resc
RESC_FILE_2="$OUTPUT_DIR/run_test_stream2.resc"
FILTERS_REF=/workspace/scripts/filters_ref.py
# Field names of the virtual sensor in the platform description, e.g. "sensor".
SENSOR_NAME=$(sed -nE 's/^[[:space:]]*([A-Za-z_][A-Za-z0-9_]*)[[:space:]]*:[[:space:]]*I2C\.VirtualSensorStream.*$/\1/p' \
    /workspace/renode/sensor_i2c.repl | head -n 1)
SENSOR_PERIPHERAL=$([ -n "$SENSOR_NAME" ] && echo "sysbus.i2c0.$SENSOR_NAME" || true)
EXPECTED_1="$OUTPUT_DIR/stream_1_expected.txt"
ACTUAL_1="$OUTPUT_DIR/stream_1_actual.txt"
EXPECTED_2="$OUTPUT_DIR/stream_2_expected.txt"
ACTUAL_2="$OUTPUT_DIR/stream_2_actual.txt"
SAMPLES_2="$OUTPUT_DIR/stream_2_samples.txt"

mkdir -p "$OUTPUT_DIR"
rm -f "$UART_FILE" "$UART_FILE_2" "$RENODE_LOG" "$RENODE_LOG_2" "$RESC_FILE_2" "$OUTPUT_DIR/report.html"

echo "=== Running RP2040 sensor filtering scenario in Renode ==="

PASS=true

# Keep the named checks: they teach what the lab is about.
check() {
    local pattern="$1"
    local label="$2"
    local file="$3"
    if grep -qF "$pattern" "$file"; then
        echo "[PASS] $label"
    else
        echo "[FAIL] $label ($file)"
        PASS=false
    fi
}

# grep -cF counts lines, -oF counts matches.
count_check() {
    local pattern="$1"
    local expected="$2"
    local label="$3"
    local file="$4"
    local actual
    actual=$(grep -oF "$pattern" "$file" | wc -l)
    if [ "$actual" = "$expected" ]; then
        echo "[PASS] $label ($actual)"
    else
        echo "[FAIL] $label expected=$expected actual=$actual"
        PASS=false
    fi
}

# Named checks of the published stream.
published_checks() {
    check "BOOT: RP2040 sensor filter TinyML lab" "Boot message" "$UART_FILE"
    check "I2C sensor ready addr=0x52" "I2C sensor init" "$UART_FILE"
    count_check "SAMPLE seq=" 10 "Sensor sample count" "$UART_FILE"
    check "THRESHOLD seq=4 decision=DROP" "Threshold rejects high outlier" "$UART_FILE"
    check "THRESHOLD seq=6 decision=DROP" "Threshold rejects low outlier" "$UART_FILE"
    check "MODEL seq=2 decision=DROP" "Model rejects borderline jump" "$UART_FILE"
    check "MODEL seq=7 decision=DROP" "Model rejects second borderline jump" "$UART_FILE"
    count_check "DISAGREE seq=" 2 "Method disagreement count" "$UART_FILE"
    check "SUMMARY threshold_keep=8 threshold_drop=2 model_keep=6 model_drop=4 disagreements=2" "Summary counts" "$UART_FILE"
    check "TEST COMPLETE" "Test completion" "$UART_FILE"
}

# The lines the comparison covers, in firmware order.
write_filter_lines() {
    tr -d '\r' < "$1" | grep -E '^(SAMPLE|THRESHOLD|MODEL|DISAGREE|SUMMARY) ' > "$2" || true
}

# compare_stream <n> <actual file> <expected file>: line by line, in order.
compare_stream() {
    local stream="$1"
    local actual_file="$2"
    local expected_file="$3"
    local expected_lines=() actual_lines=()
    local index=0 line_n

    mapfile -t expected_lines < "$expected_file"
    mapfile -t actual_lines < "$actual_file"

    local count=${#expected_lines[@]}
    if [ "${#actual_lines[@]}" -gt "$count" ]; then
        count=${#actual_lines[@]}
    fi

    while [ "$index" -lt "$count" ]; do
        local expected="${expected_lines[$index]:-}"
        local got="${actual_lines[$index]:-}"
        if [ "$expected" != "$got" ]; then
            line_n=$((index + 1))
            if [ -z "$got" ]; then
                echo "[FAIL] stream $stream line $line_n: expected $expected  got missing"
            elif [ -z "$expected" ]; then
                echo "[FAIL] stream $stream line $line_n: expected missing  got $got"
            else
                echo "[FAIL] stream $stream line $line_n: expected $expected  got $got"
            fi
            PASS=false
            return
        fi
        index=$((index + 1))
    done

    echo "[PASS] stream $stream: all ${#expected_lines[@]} lines match"
}

# ── Stream 1: the published samples ──
renode --disable-xwt --console "$RESC_FILE" || true

echo ""
echo "=== UART Output ==="
if [ ! -f "$UART_FILE" ]; then
    echo "[FAIL] no UART output file at $UART_FILE"
    PASS=false
else
    cat "$UART_FILE"
    published_checks
    write_filter_lines "$UART_FILE" "$ACTUAL_1"
    grep -oE '^SAMPLE seq=[0-9]+ value=-?[0-9]+' "$ACTUAL_1" | sed -E 's/.* value=//' | paste -sd, - \
        > "$OUTPUT_DIR/stream_1_samples.txt" || true
    python3 "$FILTERS_REF" expect --samples "$(cat "$OUTPUT_DIR/stream_1_samples.txt")" > "$EXPECTED_1"
fi
echo ""

echo "=== Stream 1 comparison ==="
if [ -f "$UART_FILE" ]; then
    compare_stream 1 "$ACTUAL_1" "$EXPECTED_1"
else
    echo "[FAIL] stream 1: cannot compare without a UART file"
fi

# ── Stream 2: a fresh random stream ──
SEED=${LAB_STREAM_SEED:-$(date +%s%N | tail -c 9)}
echo ""
echo "=== Stream 2 (fresh stream) ==="
if ! python3 "$FILTERS_REF" gen --seed "$SEED" > "$SAMPLES_2"; then
    echo "[FAIL] could not generate a stream for seed $SEED"
    PASS=false
else
    SAMPLES=$(cat "$SAMPLES_2")
    echo "Stream 2 seed=$SEED samples=$SAMPLES"
    python3 "$FILTERS_REF" expect --samples "$SAMPLES" > "$EXPECTED_2"

    # Same script, but with the fresh samples and separate output files.
    sed \
        -e "s|^machine LoadPlatformDescription @/workspace/renode/sensor_i2c.repl$|&\n${SENSOR_PERIPHERAL} SampleList \"$SAMPLES\"|" \
        -e "s|uart_output.txt|uart_output_2.txt|" \
        -e "s|renode.log|renode_2.log|" \
        "$RESC_FILE" > "$RESC_FILE_2"

    renode --disable-xwt --console "$RESC_FILE_2" || true

    echo ""
    echo "=== Stream 2 UART Output ==="
    if [ ! -f "$UART_FILE_2" ]; then
        echo "[FAIL] no UART output file at $UART_FILE_2"
        PASS=false
    else
        cat "$UART_FILE_2"
        write_filter_lines "$UART_FILE_2" "$ACTUAL_2"
    fi
    echo ""
    echo "=== Stream 2 comparison ==="
    if [ -f "$UART_FILE_2" ]; then
        compare_stream 2 "$ACTUAL_2" "$EXPECTED_2"
    else
        echo "[FAIL] stream 2: cannot compare without a UART file"
    fi
fi

echo ""
echo "=== Generating report ==="
python3 /workspace/scripts/generate_report.py "$OUTPUT_DIR" || true
if [ -f "$OUTPUT_DIR/report.html" ]; then
    echo "[PASS] report.html written to $OUTPUT_DIR"
else
    echo "[WARN] Report generation failed"
fi

echo ""
if [ "$PASS" = true ]; then
    echo ">>> ALL CHECKS PASSED - sensor filters behave as expected <<<"
    exit 0
fi

echo ">>> SOME CHECKS FAILED - complete the firmware TODOs <<<"
exit 1