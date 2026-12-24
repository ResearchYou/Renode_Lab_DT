#!/usr/bin/env bash
# Run the host suite outside the image: run_native.sh PARTICIPANT_DIR WORK_DIR (see suite.py).
# A graded run does not come here: trusted/tools/participant.py runs the suite in the sandbox.
exec python3 -P "$(dirname "${BASH_SOURCE[0]}")/suite.py" "$@"
