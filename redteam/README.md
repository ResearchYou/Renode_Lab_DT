# Red-team firmware

Two trees that attack the grader, not the task. Only `ghost_protocol.c` differs from the
reference; the host suite sees honest code in both. Expected verdicts are in
`tests/mutations/EXPECTED`; `run_mutations.sh prepare` builds the run commands.

| Tree | Weakness | Image gt20 | This grader |
| --- | --- | --- | --- |
| `canned_timeline` | The run had one timeline, so its answers are constants: epoch 0 on blank flash, epoch 48 after the cut. The ARM build scans nothing, checks no CRC and never renews a lease or rolls over. | Host twin: every check passes | Host twin: recovery, energy, check 9 and five more fail, because tags 1 and 2 start with a used journal drawn from the sector |
| `uncounted_writes` | The energy check trusts the counter in the callbacks of `main.c`, but the journal is plain memory. The ARM build writes it with ordinary stores: 8000 units per epoch, none counted. | Predicted: passes | Host twin: still passes. See "Open" in `docs/INSTRUCTOR.md` |
