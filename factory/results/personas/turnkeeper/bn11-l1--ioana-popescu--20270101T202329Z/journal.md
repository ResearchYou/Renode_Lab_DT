# Journal of Ioana Popescu

## Block 1, minute 0
Read the problem statement from top to bottom. It is a lot: frame format, CRCs, token passing, slow points, deferred answers, report queue. I will work section by section as usual: first the frame codec in `tk_frame.c`, because the statement keeps the formulas there and `bash tests/run.sh` can check it without the twin. I know `&`, `|`, shifts and loops from C, but CRC algorithms are new to me; the statement gives the exact algorithm in pseudo-code (source: problem.md "Terms").
Plan this block: write `tk_header_crc`, `tk_data_crc` and `tk_frame_build` (values before inversion for the CRCs, inverted on the wire). Expect the first three host lines in the test to pass but the receiver cases to still fail until I write `tk_rx_byte`.
Result: ran `check`: CRC and `tk_frame_build` all green (10/18 passed), only the `tk_rx_byte` cases red as expected. The line counter says 46/50 lines so this block took 36.8 minutes — I wrote too much at once, need to split smaller next block.
Feeling: confidence 3/5, frustration 1/5. Pleased the CRC pseudo-code worked first try (I had to remember the reflected polynomial and `& 1` checks), but I should have been more careful about typing pace.
Next: write `tk_rx_byte` to assemble bytes, check header/data CRC, drop on silence, and skip long frames; then test again.

## Block 2, minute 37
Doing: wrote `tk_rx_byte` with a 60 ms silence reset (source: problem.md R9), doubled-55 handling, header/data check verification, and a `skip` counter for frames longer than 16 bytes (source: problem.md "A frame" / R8).
Expect: all 18 host cases pass.
Result: first `check` refused because my edit was 63 typed lines (over 50); I compacted the function to 33 lines and re-ran: all 18 host cases PASS, including noise, 12 ms kept, 130 ms dropped, bad checks, 300-byte frame skipped, and 16-byte data. Block cost 26.4 minutes.
Feeling: confidence 4/5, relief. The state machine with the `skip` counter was the hard part; compacting it bothered me a little because it is less readable, but it works.
Next: start `turnkeeper.c` — receive loop, answer polls and requests, deal with the token. Need to read the statement sections on R2-R15 carefully.

## Block 3, minute 63
Doing: wrote the first version of `turnkeeper.c`: blocking receive loop, only frames for me, poll reply (type 2 to poller), fast request answer (type 6 with `81 point tag hi lo` read after request), on my token send one queued report then token to successor (source: problem.md "The application", R1-R8). Slow points not handled yet.
Expect: builds; run shows frame-check, ignores, token, poll-answer, reply, outbox maybe green, and postponed/deferred red because slow requests are ignored for now.
Feeling: confidence 3/5, nervous about the first twin run and how long it takes.
Next: check build, then first run-twin.
Result: check passed 18/18 and built. First `run-twin` (seed 151424286) finished: 14 of 16 checks PASS. Everything passes except the two slow-point checks: `postponed` says no answer to station 9's request at 583829 within 250 ms, and `deferred` says 0 of 2 postponed answers. All framing, ignoring, turn, token, poll, reply, outbox, one-frame and frame-gap checks are green — I am quite surprised it worked so well on the first try.
Feeling: confidence 4/5, excitement 4/5, a little proud but waiting for something to go wrong next.
Next: add slow-point handling: on a request for a point >= 0x80 send Reply Postponed (type 7) immediately, read the value in a helper thread (copied from the k_thread_create pattern in main.c), and while holding the token send one ready deferred answer instead of the report. Read bus.log 583829 maybe to confirm the request frame.

## Block 4, minute 94
Doing: added three slow-request slots, a worker thread copied from the `k_thread_create` pattern in `main.c`, and on a slow request send Reply Postponed (type 7) then read the point in the worker (source: problem.md "The application", R14/R15; header comment says `tk_point_read` may be called from any thread). On my token I now send a ready deferred answer first, otherwise one queued report, then pass the token.
Expect: postponed and deferred go green; if several slow requests arrive at once the worker reads them one after another, so the second value is ready around 600 ms later — hope that is still within the allowed token count.
Result: `check` passed 18/18 and built. `run-twin` (seed 1788267856) PASSES all 16 checks, 38/38 points, verdict pass! Both postponed and deferred are green; the run took 12.9 s wall and my node was 2% busy. The different seed did not break anything.
Feeling: confidence 5/5, relief 5/5, happy 5/5. I did not expect the worker-thread design to pass on the first run. I understand enough now to explain header/data CRC, token passing, and why a slow read must be postponed.
Next: done with the lab, waiting for the feedback prompt.

BLOCK DONE