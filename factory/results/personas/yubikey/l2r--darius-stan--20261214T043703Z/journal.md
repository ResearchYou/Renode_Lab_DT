# Journal - Darius

## Block 1, start (~min 0)
Skimmed problem.md for the examples only (lines 97-121, the worked example). Task:
fix `auth_is_replay` and `auth_remember` in main.c. It's a ring of 8 (nonce, challenge)
pairs and nonce-vs-lowest stale check. Ring in RAM, index % 8. Sounds like standard
sliding-window stuff from Codeforces, just in C. Opening main.c and the header now.
Feeling: confidence 4/5, tired but the logic is clear.

## Block 1, run 1 (~min 12)
Doing: replaced both TODOs. Ring of 8 (nonce, challenge) pairs + index, plus the stale rule
(nonce lower than the lowest remembered when full). No seq compare anymore.
Expect: replay checks green.
Feeling: confidence 4/5, seems too easy actually.
Next: run it.

## Block 1, after run 1 (~min 16)
Result: everything green first try, 20/20, ALL CHECKS PASSED. REPLAY_STALE and
REPLAY_IN_WINDOW both rejected, NONCE_NEW_CHALLENGE accepted. Compiler only complains
about the old unused last_* variables, doesn't matter.
Feeling: confidence 5/5, satisfaction 4/5 (brutal at the end of the week, but it worked).
Next: done, nothing else to change really. BLOCK DONE.