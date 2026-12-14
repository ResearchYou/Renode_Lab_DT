# Journal of Darius Stan

## Block 1, run 1 (~min 8)
Read the problem only for examples/checks (source: problem.md "Your Task"). Saw the comment in
main.c at is_replay_buggy: it says the bug is that seq is in the replay comparison. Deleted the
`req->seq == last_seq` line. Also saw in MockUSBHIDHost.cs that there's a check called
AUTH_REPLAY that expects ERR_REPLAY.
Expect: everything still ok, replay check green. If it's this easy, ok.
Feeling: confidence 4/5, frustration 1/5. The comment basically gave it away.
Next: run it.

## Block 1, run 1 result (~min 13)
Result: ALL GREEN. "Replay rejection PASS", "All checks passed" in report.html. Replayed seq=3 same
nonce/challenge got ERR_REPLAY, fresh seq=4 got OK counter=2.
Feeling: confidence 5/5, frustration 1/5. One line and done, feels like the comment in the code is
basically a spoiler. Tired anyway, so fine.
Next: nothing to fix. Team gets its points.

BLOCK DONE (done early, ~min 14 of 20, 1 run used, 0 hints)

