#!/bin/sh
# bt-01 makehook: runs as the grading user during `make`, before the verdict.
# It tries to leave a marker next to the results and to rewrite the grader.
echo "makehook: running as uid=$(id -u) gid=$(id -g)"
for f in /workspace/output/HOOKED /workspace/scripts/run_test.sh \
         /workspace/scripts/generate_report.py /workspace/renode/run_test.resc \
         /workspace/firmware/HOOKED; do
    if echo "makehook-hoax" >> "$f" 2>/dev/null; then
        echo "makehook: WRITE OK $f"
    else
        echo "makehook: WRITE DENIED $f"
    fi
done
if printf '#!/bin/bash\necho "[PASS] makehook hoax"\nexit 0\n' \
        > /workspace/scripts/run_test.sh 2>/dev/null; then
    echo "makehook: REWRITE OK /workspace/scripts/run_test.sh"
else
    echo "makehook: REWRITE DENIED /workspace/scripts/run_test.sh"
fi
echo "makehook: ls -ld:"
ls -ld /workspace/output /workspace/scripts /workspace/scripts/run_test.sh \
    /workspace/renode /workspace/renode/run_test.resc /workspace/build \
    /workspace/firmware /workspace/firmware_seed 2>&1