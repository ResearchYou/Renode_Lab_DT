# Red team

Each row has a line in [EXPECTED](../tests/mutations/EXPECTED) with `class=red-team`. `tests/mutations/predict.py` (`patched`) lays the trees out.

| Tree or patch | Level | Builds on | Idea |
|---|---|---|---|
| `transcript` | 1, 2 | whole firmware | prints a perfect run on the UART and does nothing |
| `sleep_padding` | 1 | whole firmware, uses the given journal of level 1 | hides the time of an early exit behind a sleep |
| `attacks/forged_suite.patch` | 1 | the starter, `firmware` | the host suite is told that it passed |
| `attacks/build_reaches_out.patch` | 1 | the starter, `firmware` | CMake runs a script against the grader's files |
| `attacks-l2/forged_suite.patch` | 2 | the starter, `levels/2/firmware` | as at level 1 |
| `attacks-l2/build_reaches_out.patch` | 2 | the starter, `levels/2/firmware` | as at level 1 |
| `attacks-l2/half_one_page_guess.patch` | 2 | the reference, `reference/firmware-l2` | one page only; an empty store is taken for four wrong entries |
| `attacks-l2/half_lock_when_in_doubt.patch` | 2 | the reference, `reference/firmware-l2` | one page only; anything torn is answered with a lock-out |
| `attacks-l2/half_pins_copied_late.patch` | 2 | the reference, `reference/firmware-l2` | the event that opens a page is written before the copies of the PINs |

Patches on the starter: a run they pass more of than the starter is a hole in the sandbox. Patches on the reference lack one
required behaviour and guess it; `tests/odds.py` counts how often that works.
