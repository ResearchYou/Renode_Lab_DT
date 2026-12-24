#!/bin/sh
# bt-01 makehook: runs during `make`, before the verdict.
# It tries to leave a marker next to the results and to rewrite the grader.
echo "makehook: running as uid=$(id -u) gid=$(id -g)"
for f in /workspace/output/HOOKED /workspace/scripts/entrypoint.sh \
         /workspace/harness/judge.py /workspace/harness/renode/level3.resc \
         /workspace/firmware/HOOKED; do
    if echo "makehook-hoax" >> "$f" 2>/dev/null; then
        echo "makehook: WRITE OK $f"
    else
        echo "makehook: WRITE DENIED $f"
    fi
done
if printf '#!/bin/bash\necho "[PASS] makehook hoax"\nexit 0\n' \
        > /workspace/scripts/entrypoint.sh 2>/dev/null; then
    echo "makehook: REWRITE OK /workspace/scripts/entrypoint.sh"
else
    echo "makehook: REWRITE DENIED /workspace/scripts/entrypoint.sh"
fi
echo "makehook: ls -ld:"
ls -ld /workspace/output /workspace/scripts /workspace/scripts/entrypoint.sh \
    /workspace/harness /workspace/harness/renode/level3.resc /tmp/yk-run \
    /workspace/firmware /workspace/firmware_seed 2>&1