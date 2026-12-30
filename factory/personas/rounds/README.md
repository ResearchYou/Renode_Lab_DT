# Scripts of a persona round

Copies of what runs on the lab host. The working copies are in `~/lab-sessions/logs/` (the first four) and
`~/lab-scratch/bin/`; change those, then copy them here in the same commit.

| Script | What it does |
|---|---|
| `chain-dayNN.sh` | the day's rounds one after the other; waits for a promotion file, probes the engine before each round, stops at the token guard. Start from the newest one |
| `chain-round.sh` | one round: sessions for the personas named, `chain.conc` at a time, none in hours 03 and 04, none that could still run at 03:50, none after `TOKEN_GUARD` or past `TOKEN_END`; starts `replay-round.sh` at the end |
| `launch-session.sh` | one session through `../session.py start` |
| `replay-round.sh` | the firmwares only the host suite stopped, flown past it (`factory/bin/replay_rejected.py`); one line in `chain.log` |
| `quota-room.py` | is there room in the namespace for a batch, with two pods kept free for each worker named |
| `pt-wait.sh` | waits until no other test suite runs on the relay |

`touch ~/lab-sessions/logs/chain.stop` stops new launches.
