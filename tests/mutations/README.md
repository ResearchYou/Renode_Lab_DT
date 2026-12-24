# GhostTag mutant matrix

`EXPECTED` lists every row with the checks that must fail; its head explains the format
and what is known about image gt20. A row is a full tree in `tests/attacks/` or
`redteam/`, or a patch here on `reference/firmware/ghost_protocol.c`. `arch_*` patches
change only the ARM build (`#if defined(__arm__)`), so the host suite passes and a run
check has to find the defect.

```sh
IMAGE=renode-lab/ghosttag:gt21 sh tests/mutations/run_mutations.sh prepare  # trees and lab commands
sh tests/mutations/run_mutations.sh compare ~/lab-runs/gt21
```

`compare` reads `results.json` and `log.txt` of each row. The build prints the SHA-256 of
the `ghost_protocol.c` it judged; a row whose log names another one, or says "using image
seed", is INVALID and makes `compare` fail. So does a missing or void run.

`tests/test_swarm_twin.py` computes the run rows without an image, in the host twin
(`tests/host_twin.py`). That is a prediction, not a run.
