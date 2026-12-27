# Levels

| level | starter (given files and stubs) | statement | image |
|---|---|---|---|
| 1 | `firmware/` | `ide/problem/problem.md` | `--build-arg LAB_LEVEL=1` (default) |
| 2 | `levels/2/firmware/` | `levels/2/problem/problem.md` | `--build-arg LAB_LEVEL=2` |
| 3 | `levels/3/firmware/` | `levels/3/problem/problem.md` | `--build-arg LAB_LEVEL=3` |

A level's starter is the solution of the level below in the student's files, with the new
level's given files. An image holds its own level's starter and statement only.
`docker compose` takes the level from the `LAB_LEVEL` environment variable.
