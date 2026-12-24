#!/usr/bin/env bash
# Entry script for the cluster runs: copy /work to /tmp, build and run there, collect /tmp/out.
#   lab_run.sh host
#   lab_run.sh shift <smoke|leaky|quiet> <seed> <seconds>
#   lab_run.sh gw <gateway-dir> <seed> <seconds> [KEY=VALUE[,KEY=VALUE...]]
# lab_run.sh gw runs check_gw.py on the logs (Part C); lab_run.sh shift runs check_smoke.py.
set -u

MODE="${1:-}"
OUT=/tmp/out
rm -rf /tmp/vg-src
cp -r /work /tmp/vg-src
cd /tmp/vg-src || exit 1
mkdir -p "$OUT"

if [ "$MODE" = "host" ]; then
    set +e
    make -C trusted/tests -s all >"$OUT/build.log" 2>&1
    build_rc=$?
    if [ "$build_rc" -ne 0 ]; then
        tail -n 30 "$OUT/build.log"
        exit "$build_rc"
    fi
    ./trusted/tests/test_main >"$OUT/c_tests.log" 2>&1
    c_rc=$?
    ./trusted/tests/test_gw >"$OUT/gw_tests.log" 2>&1
    g_rc=$?
    ./trusted/tests/test_isotp >"$OUT/isotp_tests.log" 2>&1
    i_rc=$?
    ./trusted/tests/test_uds >"$OUT/uds_tests.log" 2>&1
    u_rc=$?
    python3 -m pytest -q -s -p no:cacheprovider trusted/tests trusted/tools/tests \
        >"$OUT/pytest.log" 2>&1
    p_rc=$?
    echo "=== c_tests (rc=$c_rc) last 3 lines:"
    tail -n 3 "$OUT/c_tests.log"
    echo "=== gw_tests (rc=$g_rc) last 3 lines:"
    tail -n 3 "$OUT/gw_tests.log"
    echo "=== isotp_tests (rc=$i_rc) last 3 lines:"
    tail -n 3 "$OUT/isotp_tests.log"
    echo "=== uds_tests (rc=$u_rc) last 3 lines:"
    tail -n 3 "$OUT/uds_tests.log"
    echo "=== pytest (rc=$p_rc) last 3 lines:"
    tail -n 3 "$OUT/pytest.log"
    echo "=== counts:"
    grep -E "^SUMMARY|VECTORS|GW_VECTORS|UDS_VECTORS|passed|failed" "$OUT/c_tests.log" "$OUT/gw_tests.log" "$OUT/isotp_tests.log" "$OUT/uds_tests.log" "$OUT/pytest.log" | tail -n 20
    [ "$c_rc" -eq 0 ] && [ "$g_rc" -eq 0 ] && [ "$i_rc" -eq 0 ] && [ "$u_rc" -eq 0 ] && [ "$p_rc" -eq 0 ]
    exit $?
fi

if [ "$MODE" = "gw" ]; then
    GW_DIR="${2:?gateway directory required}"
    SEED="${3:-1}"
    SECS="${4:-30}"
    OPTS="${5:-}"
    CMAKE_ARGS=()
    if [ -n "$OPTS" ]; then
        IFS=', ' read -r -a parts <<< "$OPTS"
        for opt in "${parts[@]}"; do
            [ -n "$opt" ] && CMAKE_ARGS+=("$opt")
        done
    fi
    export VG_WORK=/tmp/vg-work
    LOG=/tmp/vg-run_shift.log
    bash trusted/tools/run_shift.sh "$GW_DIR" "$SEED" "$SECS" "$OUT" "${CMAKE_ARGS[@]}" >"$LOG" 2>&1
    shift_rc=$?
    cat "$LOG"
    cp "$LOG" "$OUT/run_shift.log" 2>/dev/null || true
    if [ "$shift_rc" -ne 0 ]; then
        exit "$shift_rc"
    fi
    if [ -f trusted/tools/check_gw.py ]; then
        python3 trusted/tools/check_gw.py "$OUT" >"$OUT/check_gw.txt" 2>&1
        check_rc=$?
        cat "$OUT/check_gw.txt"
        echo "CHECK_GW_RC=$check_rc"
        echo "$check_rc" >"$OUT/check_gw_rc.txt"
        exit "$check_rc"
    fi
    exit 0
fi

if [ "$MODE" = "burst" ]; then
    SECS="${2:-22}"
    export VG_WORK=/tmp/vg-work
    LOG=/tmp/vg-run_shift.log
    bash trusted/tools/run_shift.sh trusted/burst_gw 1 "$SECS" "$OUT" >"$LOG" 2>&1
    shift_rc=$?
    cat "$LOG"
    cp "$LOG" "$OUT/run_shift.log" 2>/dev/null || true
    if [ "$shift_rc" -ne 0 ]; then
        exit "$shift_rc"
    fi
    python3 trusted/tools/check_burst.py "$OUT"
    exit $?
fi

if [ "$MODE" = "shift" ]; then
    KIND="${2:-smoke}"
    SEED="${3:-1}"
    SECS="${4:-30}"
    case "$KIND" in
        smoke) GW_DIR=trusted/smoke_gw; export VG_LEAKY=0 ;;
        leaky) GW_DIR=trusted/smoke_gw; export VG_LEAKY=1 ;;
        quiet) GW_DIR=trusted/quiet_gw; export VG_LEAKY=0 ;;
        *) echo "unknown shift kind $KIND" >&2; exit 2 ;;
    esac
    export VG_WORK=/tmp/vg-work
    LOG=/tmp/vg-run_shift.log
    bash trusted/tools/run_shift.sh "$GW_DIR" "$SEED" "$SECS" "$OUT" >"$LOG" 2>&1
    shift_rc=$?
    cat "$LOG"
    cp "$LOG" "$OUT/run_shift.log" 2>/dev/null || true
    if [ "$shift_rc" -ne 0 ]; then
        exit "$shift_rc"
    fi
    python3 trusted/tools/check_smoke.py "$OUT" >"$OUT/check.txt" 2>&1
    check_rc=$?
    cat "$OUT/check.txt"
    echo "CHECK_RC=$check_rc"
    echo "$check_rc" >"$OUT/check_rc.txt"
    python3 trusted/tools/measure_f3.py "$OUT" >"$OUT/f3_load.json"
    python3 - "$OUT/f3_load.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
n4 = d["n4"]
n3 = d["n3"]
n0 = d["n0"]
print("F3_LOAD dongle_tx_101=%d dongle_tx_130=%d n3_rx_101=%d n3_rx_130=%d "
      "n3_malformed=%d n0_malformed=%d n3_rx_frames=%d n0_rx_frames=%d n0_max_gap_130_us=%d" %
      (n4["tx_in_window"]["101"], n4["tx_in_window"]["130"],
       n3["rx_in_window"]["101"], n3["rx_in_window"]["130"], n3["malformed"], n0["malformed"],
       n3["rx_frames"], n0["rx_frames"], n0["max_gap_130_us"]))
PY
    if [ "$KIND" = "leaky" ]; then
        exit 0
    fi
    exit "$check_rc"
fi

echo "usage: lab_run.sh host | lab_run.sh shift <smoke|leaky|quiet> <seed> <seconds> | lab_run.sh gw <gateway-dir> <seed> <seconds> [KEY=VALUE,...]" >&2
exit 2