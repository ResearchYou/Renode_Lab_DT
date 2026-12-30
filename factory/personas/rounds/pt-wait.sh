#!/bin/bash
# Wait until no Python process runs a test suite. Reads the process name, not only the command
# line: a shell that merely holds the words in its text (another waiter) must not be waited for.
while ps -eo comm=,args= | awk '$1 ~ /^python/ && /-m pytest/ {found=1} END {exit !found}'; do sleep 7; done
