#!/usr/bin/env bash
# Run one opencode block for a persona session (or any single-prompt worker run).
#
#   WORKHORSE_WT=<workspace> WORKHORSE_CFG=<config dir> run-block.sh NAME MESSAGE_FILE [--session ID]
#
# The agent works in WORKHORSE_WT with the opencode config in WORKHORSE_CFG/opencode/ and
# nothing from the user's own opencode config. Events (opencode --format json) go to
# RUNS/NAME.jsonl and stderr to RUNS/NAME.err, where session.py collects them.
#
#   WORKHORSE_DATA   opencode's data directory (its database); default ~/.local/share
#   WORKHORSE_RUNS   output directory; default ~/lab-sessions/launcher-runs
#   WORKHORSE_MODEL  provider/model; default: the config's "model"
#   FEP_TOKEN_FILE   file holding the FEP owner token; default below
#
# The config refers to the token as {env:FEP_OWNER_TOKEN}; it is read here and never written
# anywhere.
set -euo pipefail

name=${1:?usage: run-block.sh NAME MESSAGE_FILE [--session ID]}
message_file=${2:?usage: run-block.sh NAME MESSAGE_FILE [--session ID]}
shift 2
session=()
if [[ ${1:-} == --session ]]; then
    session=(--session "${2:?--session needs an id}")
fi
: "${WORKHORSE_WT:?set WORKHORSE_WT to the workspace}"
: "${WORKHORSE_CFG:?set WORKHORSE_CFG to the directory that holds opencode/opencode.json}"

runs=${WORKHORSE_RUNS:-${PERSONA_RUNS_DIR:-$HOME/lab-sessions/launcher-runs}}
mkdir -p "$runs"
token_file=${FEP_TOKEN_FILE:-$HOME/.local/state/fep-deepseek0731/owner.token}
if [[ -z ${FEP_OWNER_TOKEN:-} ]]; then
    [[ -r $token_file ]] || { echo "run-block: cannot read the FEP token file $token_file" >&2; exit 3; }
    FEP_OWNER_TOKEN=$(<"$token_file")
fi
export FEP_OWNER_TOKEN
export XDG_CONFIG_HOME=$WORKHORSE_CFG
if [[ -n ${WORKHORSE_DATA:-} ]]; then
    export XDG_DATA_HOME=$WORKHORSE_DATA
fi
# Jobs this agent starts carry its name, so `lab gc --owner` can remove what a dead block left.
export LAB_OWNER=${LAB_OWNER:-$name}

model=()
if [[ -n ${WORKHORSE_MODEL:-} ]]; then
    model=(--model "$WORKHORSE_MODEL")
fi
cd "$WORKHORSE_WT"
# --standalone: a private server, so the config and data directories above are the ones used
# (the background service has the user's). No --auto: what the config does not allow is refused.
exec opencode run --standalone --format json "${model[@]}" "${session[@]}" -- "$(<"$message_file")" \
    >"$runs/$name.jsonl" 2>"$runs/$name.err"
