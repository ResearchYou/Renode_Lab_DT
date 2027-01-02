# PressGuard: what was measured on each image

How far the reference stays from every limit is in [INSTRUCTOR.md](INSTRUCTOR.md) ("Limits and margins") and [margins.json](margins.json).

## Image ps23 (commit 31162ad4, labkit 1.8.0)

Changed since ps20: a jump to an address without memory ends the run at once as the participant's failure (`arm_jump_to_nowhere`), the
grader takes three more correct designs (`accepted/README.md`), each connection is fed the telegram it carries, a compiler warning
refuses no firmware, the report says what the ram did when a stop could not be shown, and the statement says that a two-hand start
which moves nothing is spent.

1 and 2 January, seeds 3 and 14, 558 rows (44 pass, 514 fail), 83 pod hours. `~/lab-runs/ps23mx` holds level 1 and the first 251 rows of
levels 2 to 4 (its pods ended at their 12 hours), `~/lab-runs/ps23bmx` the other 232 and the comparison of both parts (mismatch 0 at every level).

| | Level 1 | Levels 2, 3 and 4, each |
|---|---|---|
| wrong programs | 24: 21 fail as EXPECTED says, 3 are seen by the host suite only | 67: 62 fail as EXPECTED says, 5 are seen by the host suite only |
| not applicable | 43 | 0 |
| red team | 8, all stopped | 8, all stopped |
| correct programs beside the reference | 4 pass | 4 pass |
| a row that passes | 498 to 604 s | 404 to 580 s |
| `arm_jump_to_nowhere` | fails `run-completes` and `native-suite` after 83 to 97 s | the same |
| most memory of a pod (limit 1240 MiB) | 1228 MiB | 1011 to 1135 MiB |

The next matrix asks for 1500 MiB a pod: 12 MiB of room at level 1 is luck.

Margins ([margins.json](margins.json)): five references at level 2 (seeds 3 twice, 5, 8 and 14) and 160 runs of the host stand-in (seeds 1 to 40 at
four boot phases), all pass. Every worst value is that of `ps20`; the smallest margin stays 26 % (valve off to `LAMP_LOCKOUT`, 40 of 54 ms).
Repeatable: two equal references a level (`~/lab-runs/ps23p`), the six logs of the trusted nodes byte for byte the same.
