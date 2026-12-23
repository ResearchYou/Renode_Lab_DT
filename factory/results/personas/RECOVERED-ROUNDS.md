# Persona rounds rebuilt from the cluster's run records

The orchestrator host was wiped after 2026-12-16; the result directories of the rounds run
after 2026-12-15 12:55 went with it (personas, transcripts, questionnaires). What survives
is on `cloud_s1:/srv/lab/runs/p-<session>-r<NN>` (twin runs) and `-c<NN>` (`check` runs):
956 runs of 89 sessions. [recovered/p-runs.tsv](recovered/p-runs.tsv) has one line per run
(image, start, exit code, wall time, peak memory), collected on 2026-12-23.

A session passed when one of its twin runs exited 0. Which persona a session belonged to is
not recorded in the run directory, so the lost rounds have no persona names, hint counts or
SUS scores. Times are relay time (UTC+2).

An exit 0 is what that round's image accepted. Several rounds were followed by a hardening
fix (`r3fix` to `r7fix`, `l3` to `l3c`, `bt02`), so a pass on an early image is not proof
of a correct solution; the uploads (`/srv/lab/runs/_uploads/<run-id>.tgz`) hold the firmware
each run submitted.

| Image (round) | First run | Sessions | Passed | Twin runs to pass (each passing session) | Twin runs | Check runs | Median twin run: wall, peak | Result directories |
|---|---|---|---|---|---|---|---|---|
| `digital-twin:nrf52840-swarm-ghosttag-apocalypse` | 12-14 02:05 | 6 | 1 | 13 | 41 | 0 | 8 s, 0.01 GiB | in the repository |
| `ghosttag:r3fix` | 12-14 04:07 | 5 | 1 | 9 | 61 | 76 | 10 s, 0.01 GiB | in the repository |
| `yubikey:r1` | 12-14 05:18 | 6 | 6 | 2, 1, 1, 2, 2, 1 | 11 | 3 | 20 s, 0.73 GiB | in the repository |
| `yubikey:l2r` | 12-14 06:38 | 6 | 6 | 2, 1, 4, 1, 1, 1 | 10 | 0 | 12 s, 0.73 GiB | in the repository |
| `ghosttag:r4fix2` | 12-14 07:18 | 5 | 1 | 4 | 41 | 98 | 125 s, 1.49 GiB | in the repository |
| `yubikey:l21b` | 12-14 08:43 | 5 | 5 | 2, 1, 1, 2, 2 | 8 | 1 | 12 s, 0.72 GiB | in the repository |
| `ghosttag:r5fix3` | 12-14 10:50 | 5 | 2 | 10, 5 | 41 | 111 | 119 s, 1.51 GiB | in the repository |
| `ghosttag:r6fix` | 12-14 12:44 | 5 | 2 | 1, 1 | 40 | 244 | 119 s, 1.50 GiB | in the repository |
| `yubikey:l3` | 12-15 04:35 | 2 | 1 | 1 | 4 | 0 | 48 s, 1.05 GiB | in the repository |
| `ghosttag:r7fix` | 12-15 08:42 | 5 | 5 | 3, 1, 2, 2, 1 | 12 | 33 | 116 s, 1.50 GiB | in the repository |
| `yubikey:l3b` | 12-15 12:59 | 2 | 2 | 1, 2 | 3 | 0 | 39 s, 1.04 GiB | in the repository |
| `yubikey:l3c` | 12-15 14:58 | 6 | 6 | 2, 2, 2, 3, 3, 3 | 15 | 0 | 32 s, 0.96 GiB | **lost** |
| `ghosttag:gt12` | 12-15 15:07 | 5 | 5 | 2, 4, 1, 2, 7 | 18 | 21 | 111 s, 1.52 GiB | **lost** |
| `aqualine:r1` | 12-15 19:45 | 7 | 7 | 2, 3, 4, 3, 1, 4, 1 | 23 | 0 | 152 s, 2.14 GiB | **lost** |
| `aqualine:r2` | 12-16 13:07 | 7 | 7 | 5, 2, 2, 2, 3, 1, 1 | 21 | 0 | 154 s, 2.13 GiB | **lost** |
| `ghosttag:gt14` | 12-16 13:09 | 5 | 5 | 1, 1, 4, 1, 1 | 14 | 30 | 121 s, 1.51 GiB | **lost** |
| `yubikey:bt02` | 12-16 19:49 | 6 | 6 | 1, 1, 2, 1, 1, 1 | 7 | 0 | 47 s, 1.05 GiB | **lost** |
| `yubikey:bt02` | 12-23 03:56 | 1 | 1 | 1 | 1 | 0 | 37 s, 1.07 GiB | in the repository |

## Sessions of the lost rounds

| Image | Session | First run | Twin runs | Check runs | Passed at twin run | Minutes from first to last run |
|---|---|---|---|---|---|---|
| `yubikey:l3c` | `p-16ebfb35` | 12-15 14:58 | 2 | 0 | 2 | 0 |
| `yubikey:l3c` | `p-ba145708` | 12-15 14:58 | 2 | 0 | 2 | 0 |
| `yubikey:l3c` | `p-203234fc` | 12-15 14:58 | 2 | 0 | 2 | 0 |
| `yubikey:l3c` | `p-0832fe68` | 12-15 14:58 | 3 | 0 | 3 | 1 |
| `yubikey:l3c` | `p-5da6ed85` | 12-15 14:58 | 3 | 0 | 3 | 2 |
| `yubikey:l3c` | `p-3aed69e1` | 12-15 14:59 | 3 | 0 | 3 | 0 |
| `ghosttag:gt12` | `p-8f4bdc78` | 12-15 15:07 | 2 | 8 | 2 | 8 |
| `ghosttag:gt12` | `p-7121175b` | 12-15 15:07 | 4 | 0 | 4 | 6 |
| `ghosttag:gt12` | `p-6f412db0` | 12-15 15:07 | 1 | 5 | 1 | 2 |
| `ghosttag:gt12` | `p-d52aa8b6` | 12-15 15:07 | 4 | 8 | 2 | 16 |
| `ghosttag:gt12` | `p-04d710c5` | 12-15 15:10 | 7 | 0 | 7 | 19 |
| `aqualine:r1` | `p-08564061` | 12-15 19:45 | 2 | 0 | 2 | 8 |
| `aqualine:r1` | `p-e5b8fb16` | 12-15 19:45 | 4 | 0 | 3 | 20 |
| `aqualine:r1` | `p-4b6b6fd1` | 12-15 19:45 | 7 | 0 | 4 | 24 |
| `aqualine:r1` | `p-890e789f` | 12-15 19:46 | 4 | 0 | 3 | 13 |
| `aqualine:r1` | `p-49f9cd11` | 12-15 19:47 | 1 | 0 | 1 | 0 |
| `aqualine:r1` | `p-149a6921` | 12-15 19:47 | 4 | 0 | 4 | 14 |
| `aqualine:r1` | `p-55bdaadb` | 12-15 19:47 | 1 | 0 | 1 | 0 |
| `aqualine:r2` | `p-f9472f18` | 12-16 13:07 | 5 | 0 | 5 | 19 |
| `aqualine:r2` | `p-33408581` | 12-16 13:08 | 4 | 0 | 2 | 25 |
| `aqualine:r2` | `p-f20be685` | 12-16 13:08 | 2 | 0 | 2 | 4 |
| `aqualine:r2` | `p-25d38098` | 12-16 13:09 | 4 | 0 | 2 | 33 |
| `ghosttag:gt14` | `p-cd64c603` | 12-16 13:09 | 2 | 10 | 1 | 15 |
| `ghosttag:gt14` | `p-38a63a71` | 12-16 13:09 | 1 | 5 | 1 | 4 |
| `aqualine:r2` | `p-16e7077a` | 12-16 13:09 | 4 | 0 | 3 | 37 |
| `ghosttag:gt14` | `p-16be08b7` | 12-16 13:09 | 6 | 6 | 4 | 50 |
| `ghosttag:gt14` | `p-7a072f4d` | 12-16 13:10 | 1 | 2 | 1 | 12 |
| `ghosttag:gt14` | `p-f2767e9b` | 12-16 13:11 | 4 | 7 | 1 | 27 |
| `aqualine:r2` | `p-69891b45` | 12-16 13:16 | 1 | 0 | 1 | 0 |
| `aqualine:r2` | `p-aa1d8a52` | 12-16 13:20 | 1 | 0 | 1 | 0 |
| `yubikey:bt02` | `p-6f671870` | 12-16 19:49 | 1 | 0 | 1 | 0 |
| `yubikey:bt02` | `p-246b741d` | 12-16 19:49 | 1 | 0 | 1 | 0 |
| `yubikey:bt02` | `p-39e98e4b` | 12-16 19:49 | 2 | 0 | 2 | 1 |
| `yubikey:bt02` | `p-1a4c7067` | 12-16 19:50 | 1 | 0 | 1 | 0 |
| `yubikey:bt02` | `p-bf34ba63` | 12-16 19:50 | 1 | 0 | 1 | 0 |
| `yubikey:bt02` | `p-b173fa14` | 12-16 19:50 | 1 | 0 | 1 | 0 |
