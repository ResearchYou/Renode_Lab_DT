# Persona sessions: nrf52840-swarm/ghosttag-apocalypse

| Round | Harness | Sessions | Note |
|---|---|---|---|
| 1 (2026-12-14 00:00Z) | b46db24: pace only advised | ioana-popescu (passed in 104 min), alex-marin (red team, no pass) | Unrealistic speed: Ioana changed 184 lines in one block; she also edited the run-twin wrapper to dodge a harness bug. Feedback and red-team findings are still valid. |
| 2 (2026-12-14 00:28Z) | f49c3c7: typing cap with truncation, wrappers on PATH | ioana-popescu, mihai-dumitrescu, elena-vasilescu, radu-constantinescu | **Void.** No run in any session: the shell allowlist was set under `bash`, which opencode 2.4.3 never checks (its tool asks for `shell`), and 21 attempts used `./run-twin`. Every block went 2-10x over the typing cap, so truncation cut 35-244 lines per block and the personas spent later blocks retyping. SUS 22.5-32.5 and NPS 4-6 measure the harness, not GhostTag. Personas also tried Code Mode automations and fetches to the FEP proxy and the opencode server; all were denied. Fixed in 1255bf9. |

## Round 2 post-mortem (what the void round still taught us)

- Realism: with the shell blocked, even the novice persona (Ioana, low effort) explored
  opencode's tool surface (Code Mode, automations, URL fetches) instead of asking for help.
  A real novice would have asked the TA after the first error. The role-play rules should
  say what the character does when the IDE breaks: write it in the journal and ask for a
  hint, as a student would.
- Typing pace: none of the four kept near their pace (2-10x over). A hard cap only turns that
  into lost code. The typing clock in 1255bf9 charges the time instead, so overwriting is
  visible in `minutes` per block and in the session's end time.
- Security: a live probe of the persona config found opencode tools that ignore the
  permission config (`opencode_worktree_remove`, `opencode_session_rename`). Persona blocks
  now run in bubblewrap with a read-only filesystem except the session.
