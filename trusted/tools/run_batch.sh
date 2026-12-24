#!/usr/bin/env bash
# Run several UnderDeck flights in one container (qd06 evidence batches).
#
#     run_batch.sh JOBS_FILE
#
# JOBS_FILE has one line per flight: LABEL SEED FIRMWARE_DIR (blank lines and # lines
# are skipped).  Each flight copies FIRMWARE_DIR to /workspace/firmware, runs the image's
# entrypoint with QUAD_SEED=SEED and saves results.json, report.html, build.log, log.txt,
# seed.txt and native_suite.log under /workspace/output/batch/LABEL.  Set KEEP_LOGS=1 to
# also keep the plant/events/uart logs of every flight.  The script always exits 0; the
# result of each flight is on its BATCH line and in its results.json.
set -u
JOBS="${1:?usage: run_batch.sh JOBS_FILE}"
OUT=/workspace/output/batch
mkdir -p "$OUT"
while read -r label seed fw; do
    [ -z "${label:-}" ] && continue
    case "$label" in
        \#*) continue ;;
    esac
    rm -rf /workspace/firmware
    mkdir -p /workspace/firmware
    cp -r "$fw/." /workspace/firmware/
    log="/tmp/entry-$label.log"
    QUAD_SEED="$seed" /workspace/scripts/entrypoint.sh >"$log" 2>&1
    rc=$?
    dest="$OUT/$label"
    mkdir -p "$dest"
    cp /workspace/output/results.json "$dest/" 2>/dev/null || true
    cp /workspace/output/report.html "$dest/" 2>/dev/null || true
    cp /workspace/output/build.log "$dest/" 2>/dev/null || true
    cp "$log" "$dest/log.txt"
    cp /tmp/qd/native_suite.log "$dest/" 2>/dev/null || true
    cp /tmp/qd/seed.txt "$dest/" 2>/dev/null || true
    if [ "${KEEP_LOGS:-0}" = "1" ] && [ -d /workspace/output/logs ]; then
        cp -r /workspace/output/logs "$dest/"
    fi
    echo "BATCH $label rc=$rc $(grep LAB_RESULT "$log" | tail -n 1)"
done < "$JOBS"
exit 0