# Scripts of a persona round

Copies of what runs on the lab host. The working copies are in `~/lab-sessions/logs/` (the first five) and
`~/lab-scratch/`; change those, then copy them here in the same commit.

| Script | What it does |
|---|---|
| `round-queue.sh LIST LANES` | rounds from a list (`rounds-example.tsv`), each once its flag file (`PROMOTED` of the matrix) exists; the list may grow while it runs, a line `END` lets it finish; stops at the token guard. `round-claims/TAG` says a round was taken. Start it with `factory/bin/keep` |
| `chain-dayNN.sh` | before 31 December: one script a day; the queue replaces it |
| `chain-round.sh` | one round: sessions for the personas named, `chain.conc` at a time, none in hours 03 and 04, none that could still run at 03:50, none after `TOKEN_GUARD` or past `TOKEN_END`, and never more than `sessions.max` of all rounds together (six FEP streams less the workers that run); starts `replay-round.sh` at the end |
| `launch-session.sh` | one session through `../session.py start` |
| `replay-round.sh` | the firmwares only the host suite stopped, flown past it (`factory/bin/replay_rejected.py`); one line in `chain.log` |
| `quota-room.py` | is there room in the namespace for a batch, with two pods kept free for each worker named |
| `pt-wait.sh` | waits until no other test suite runs on the relay |
| `ptseq.sh TREE LOG [paths]` | one test suite after waiting for its turn; the last line is `rc=N` |
| `waitunits.sh MINUTES UNIT...` | ends when none of the units `factory-UNIT` runs |

`touch ~/lab-sessions/logs/chain.stop` stops new launches.
