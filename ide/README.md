# Browser Challenge IDE

A browser-based IDE for firmware challenges running in a Renode digital twin.

Features:
- multi-file editor with C/C++ LSP via `clangd`
- side panel: Run, the task, results with a reason for each check, hints, the log
- per-instance persistent challenge storage
- Solarized Dark theme

## Start

```bash
./run.sh up --build ide
```

Open `http://localhost:8443`: the editor on the left, the lab panel on the right.

| Key | Does |
|---|---|
| Ctrl+Alt+R | run, or stop the run |
| Ctrl+Alt+J | from the editor to the panel and back |
| arrow keys on the panel's edge | make it wider or narrower; Enter folds it away |

## How the panel works

Why it looks as it does: [docs/ui/design.md](../docs/ui/design.md).

- nginx puts [panel.js](panel/panel.js) into the page of code-server ([nginx.conf](nginx.conf)). It tells the workbench
  a smaller window width, so the editor makes room, and loads [app.js](panel/app.js). What results mean is in
  [core.js](panel/core.js), which knows nothing of the page. Nothing is fetched from the internet.
- [runner.py](runner.py) starts the test container and streams its output. It keeps the output of the last run, so a
  reloaded page joins a run in progress (`GET /api/events`, `GET /api/status`).
- The page reads, all optional: `/spec/problem.md` or `problem.pdf`; `/spec/hints.md`; `/output/results.json`
  (`labkit.results/1`); `/output/report.html`. Without `results.json` it takes the `[PASS]` and `[FAIL]` lines of the log
  and the exit code: 0 passed, 1 failed, 3 does not count.
- `hints.md`: a heading per hint (`## Hint 1`), gentle ones first. A hint whose text starts with check ids, as in
  ``(`led-cycle`, `led-count`) Look at ...``, is offered at those checks. The file lies in the participant's file tree, so it is no place for a solution.

## Tests

```bash
python3 -m unittest discover -s ide/tests       # the runner
python3 -m unittest discover -s docker/tests    # the harness, without Docker and Renode
node --test ide/tests/*.test.mjs                # the panel; needs Firefox and Node 22 or later
(cd report-app && npm test)                     # the report; needs Node 22.18 or later
```

The browser tests use recorded results ([tests/fixtures](tests/fixtures)) and a picture of the editor. After an update of
code-server, look at the real page once: the editor must end where the panel starts.

Use `run.sh` instead of calling Docker Compose directly when possible; it detects
rootless Docker socket locations and exports `DOCKER_SOCKET_PATH` for the IDE.

## Multiple instances

Run each user/session with a distinct Compose project name and host port:

```bash
COMPOSE_PROJECT_NAME=user1 IDE_PORT=8443 ./run.sh up --build -d ide
COMPOSE_PROJECT_NAME=user2 IDE_PORT=8444 ./run.sh up --build -d ide
```

Each Compose project gets separate persistent Docker volumes:

- `challenge-firmware` -> `/home/coder/challenge/firmware`
- `challenge-problem` -> `/home/coder/challenge/problem`
- `challenge-output` -> `/home/coder/challenge/output`

The volumes are seeded from the image on first start. They remain after
containers are removed; use `./run.sh down -v` only when you want to delete that
instance's stored code and output.

## Kubernetes storage

Kubernetes owns persistence. Mount per-user PersistentVolumeClaims at the same
paths used by Compose:

- `/home/coder/challenge/firmware` in the IDE and `/workspace/firmware` in the
  digital twin
- `/home/coder/challenge/output` in the IDE and `/workspace/output` in the
  digital twin
- `/home/coder/challenge/problem` in the IDE

The IDE image stores default challenge files under `/opt/challenge-seed` and
copies them into empty firmware/problem mounts on startup. This matters in
Kubernetes because PVC mounts hide image files and are not automatically
initialized from the image.

Use a separate PVC set per user/session if users should be isolated. If platform
admins need direct access to saved code, back those PVCs with a storage class
that supports the desired access workflow, for example snapshots, RWX/NFS, or
mounting the PVC into an admin/debug pod.

## Notes

- Place a `problem.md` (or `problem.pdf`) in `./ide/problem/` before building the
  IDE image to populate the spec panel for new instances.
- LSP is provided by `llvm-vs-code-extensions.vscode-clangd`.
