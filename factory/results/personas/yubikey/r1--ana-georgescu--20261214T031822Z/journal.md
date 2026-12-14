# Journal of Ana Georgescu

## Block 1, pre-run (~min 3)
Read the brief once, then problem.md, token_protocol.h, main.c and MockUSBHIDHost.cs in one go.

Where I got the facts I use:
- source: problem.md "Scenario" + "Your Task" — a captured AUTH with the same nonce and challenge must be answered ERR_REPLAY, "repeated (nonce, challenge) pairs return ERR_REPLAY", and the note says the bug is that a new HID transport sequence makes the replay accepted.
- source: firmware/main.c is_replay_buggy() — it compares nonce, seq and challenge, so seq is part of the replay key. That is exactly the bug: seq is transport, not crypto identity.
- source: problem.md "Important Files" — main.c is where the intentional bug lives.

Fix: drop `req->seq` from is_replay_buggy(). Also drop `last_seq` from remember_auth() so the stored state matches what is actually compared (otherwise it is a dead field that invites the same confusion later). The identity pair is (nonce, challenge).

Second look at realism, since that is what I was asked to judge:
- The replay check only remembers the *last* (nonce, challenge). Real tokens keep a small window / monotonic counter for out-of-order traffic. For a hackathon one slot is fine, but a mentor should say so out loud.
- Order of checks is touch first, then replay. So a replayed AUTH without touch gets ERR_TOUCH. The scripted replay has touch=true, so it does not bite here; students may trip over it in their own tests.
- The mock host derives TouchPresent from the current script entry. A real touch is a separate event, not a per-report flag. Acceptable for a lab, not for realism.
- The rest (request/response 64-byte reports, magic/guard/CRC8) is plausible, and a CRC8 over the whole report is at least a reasonable stand-in for USB integrity.

Expect: AUTH_REPLAY flips to ERR_REPLAY, all other checks stay green (GET_INFO OK, AUTH_FIRST OK, AUTH_FRESH OK).
Feeling: confidence 5/5, frustration 1/5. Obvious once you see that seq is transport.
Next: edit main.c.

## Block 1, before run 1 (~min 6)
Doing: removed `seq` from the replay key, removed `last_seq` and the store (source: main.c is_replay_buggy plus problem.md "replayed with a new HID transport sequence number").
Expect: AUTH_REPLAY gets ERR_REPLAY, other checks still OK.
Feeling: confidence 5/5, frustration 1/5.
Next: run-twin.

## Block 1, run 1 (~min 8)
Result: "The twin could not start (platform problem, not your code). This run was not counted." No build output, no log path, so nothing to read. Tried once more exactly as before, same message. That is ~8 minutes of the session gone with zero information.
Feeling: confidence 4/5 (in my fix), frustration 3/5 at the tooling. In the classroom this is where I would call the TA.
Next: no `ls`/`cat` here, so I check whether output/ got anything, and if there is still nothing I take a hint (topic 1/2) more to get the grid running than because the fix is unclear.

## Block 1, run 2 (failed) + hint 1 (~min 12)
Result: third identical "could not start", output/ still empty. Same point in the session for the third time.
Hint 1 (source: hint): untouched firmware passes everything but "Replay rejection", the decision is in the function `handle_auth` calls — i.e. my `is_replay_buggy`. Nothing new, the fix stands. It also tells me the report column is called "Replay rejection".
Feeling: confidence 4/5, frustration 4/5 at the twin.
Next: the build is the obvious suspect. Look at the Makefile, linker and startup — maybe the build fails before Renode ever sees an ELF, and the harness flattens that into "platform problem".

## Block 1, after reading the build files (~min 16)
Makefile: builds `build/main.o`, `build/startup.o`, `build/token.elf`. run_test.resc loads `@/workspace/build/token.elf`. run_metrics.resc is an RP2040 leftover that loads `/workspace/build/firmware.elf` — fine unless the runner picks it, and a mismatch there would still be a build problem, not "platform".
Since the harness says it is *not* my code and did not count the runs, most likely the twin container is not up (docker compose / Renode image), nothing to do with main.c. Also `run-twin --last` says "No runs yet", so the harness does not even register the failed starts.
Feeling: confidence 4/5 in the fix, frustration 4/5.
Plan for block 2: run once more (maybe the environment is back), then you have to be able to show the fix works.
BLOCK DONE

## Block 2, run 4 (~min 22)
Doing: same firmware, fourth attempt at the twin.
Result: this time the platform came up, build clean (no warnings with -Wall -Wextra), Renode 1.15.3 ran run_test.resc, all four scripted requests handled, `CHECK AUTH_REPLAY OK`, status=ERR_REPLAY counter=1, AUTH_FRESH still OK with counter=2. Validation 11/11 PASS, "ALL TOKEN SECURITY CHECKS PASSED". report.html shows `replay_rejected PASS`.
So: one-line fix, one run, done. The time was entirely in getting a run at all.
Feeling: confidence 5/5, frustration 2/5 (down from 4 — it was the environment, not the lab content).
Next: confirm the counter is not bumped on the rejected replay (it is not: counter stays 1, then becomes 2 on the fresh request, so MAC/counter stay consistent), then write the mentor notes.

## Block 2, review + mentor notes (~min 30)
Findings while checking the result instead of trusting the green grid:

1. Counter: rejected replay returns counter=1 with an all-zero MAC. The counter is not incremented on a rejected replay, so a text-book replay window (challenge, counter) stays usable. Correct.
2. `handle_auth` order is touch -> replay -> OK. A replayed report where the user let go of the button gets ERR_TOUCH, not ERR_REPLAY. On a real YubiKey the button gate also comes first, so this is defensible; it only matters in a lab where students script their own replay.
3. Replay memory is one slot (last nonce + last challenge). Real tokens use a window or a monotonic counter so that out-of-order host retries do not get flagged. There is nothing for a mentor to explain here *unless* the lab is extended; for the hackathon it is fine and the comment says so.
4. Replay state is in RAM: after reset the token forgets everything and accepts the same (nonce, challenge) again. Real tokens keep the counter in flash. Nobody in this lab tests that, but it is exactly the realism hole a sharp student will find.
5. GET_INFO reports magic "YKMOCK1" in the MAC field and puts the command IDs there. Cute, not a real capability encoding — if the lab grows, make it a bitmask with a versioned record.
6. Mock HID host: TouchPresent is emulated as a per-report status flag instead of a separate touch event, and script entries carry the expected status, so the token cannot be driven arbitrarily (no unplugged transport, no CRC corruption case, no second replay). The CRC8 over the whole report is a mock-only stand-in for USB CRC5/16. `run_metrics.resc` is an RP2040 leftover that loads `/workspace/build/firmware.elf` while the token build makes `token.elf` — dead weight today.
7. The harness: three runs in a row died with "twin could not start (platform problem, not your code)", no log, empty `output/`, `run-twin --last` -> "No runs yet", and none counted. A student cannot distinguish "container not up" from "my build is broken", and loses the first block on it. Make the platform failures show their own log, count them, and let `--last` return them.

What mentors must say out loud before students start: seq is transport, nonce+challenge is identity; the five-second window in a real implementation; replay state must survive reset; the touch gate runs before the replay gate.

Notes to keep with the case work: original check was `nonce && seq && challenge`; fix is `nonce && challenge`. Diff is three hunks in main.c (comment, one match condition, delete `last_seq` + its store).
BLOCK DONE