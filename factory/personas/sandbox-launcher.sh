#!/usr/bin/env bash
# Run one persona block through run-block.sh inside bubblewrap.
#
#   PERSONA_SESSION=<session dir> sandbox-launcher.sh NAME PROMPT_FILE [--session ID]
#
# opencode 2.4.3 exposes tools that ignore the permission config (opencode_worktree_remove
# takes any directory), so the filesystem itself is the last line: everything is read-only
# except the session directory, opencode's own state and the launcher's output directory.
# The network stays shared (FEP API, ssh to the lab cluster).
set -euo pipefail
SESSION=${PERSONA_SESSION:?set PERSONA_SESSION to the session directory}
HERE=$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)
LAUNCHER=${PERSONA_INNER_LAUNCHER:-$HERE/run-block.sh}
RUNS=${PERSONA_RUNS_DIR:-$HOME/lab-sessions/launcher-runs}
mkdir -p "$RUNS"
export WORKHORSE_RUNS="$RUNS"

args=(--ro-bind / / --dev /dev --proc /proc --tmpfs /tmp
      --bind "$SESSION" "$SESSION" --bind "$RUNS" "$RUNS"
      --unshare-pid --unshare-ipc --unshare-uts --die-with-parent)
# opencode's database: one per session, inside the session directory. Ten opencode processes
# on the shared ~/.local/share/opencode/opencode.db died with "database is locked" (round 6
# lost a block that way). A session that began on the shared database keeps using it, since
# its --session id lives there.
own_data="$SESSION/private/opencode-data"
if [[ " $* " != *" --session "* ]]; then
    mkdir -p "$own_data"
fi
if [[ -d $own_data ]]; then
    export WORKHORSE_DATA="$own_data"
else
    export WORKHORSE_DATA="$HOME/.local/share"
fi
for dir in "$HOME/.local/share/opencode" "$HOME/.local/state/opencode" "$HOME/.cache/opencode"; do
    if [[ -d $dir ]]; then
        args+=(--bind "$dir" "$dir")
    fi
done
# Inside the user namespace root-owned files belong to "nobody"; ssh refuses such configs.
export LAB_SSH_CONFIG="$HOME/.ssh/config"
exec bwrap "${args[@]}" -- "$LAUNCHER" "$@"
