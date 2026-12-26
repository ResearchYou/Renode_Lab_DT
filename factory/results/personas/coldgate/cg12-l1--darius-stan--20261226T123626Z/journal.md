# Journal of Darius Stan

## Block 1, start (~min 0)
Saturday night, team gave me the "easy part". Skimmed problem statement, mostly looked at the hex examples and the table of files. It's C firmware, never really wrote C before. Saw `check` compiles and runs sample tests natively, like a judge. Plan: fill in the pure functions first (mbap + crc/rtu build) and submit with `check` to see the verdict.

## Block 1, check (~min 37)
Doing: wrote mbap_parse, mbap_build and crc16_modbus (source: problem.md "The wire" and TODO comments). `check` first complained I had 45 typed lines, over the 40-line allowance, so I reverted rtu_build for next block.
Result: check says PASS crc, parse whole/fields/short/bad-length, mbap-build, bad-crc; FAIL rtu-build, rtu-check-good, rx-paused. So 7/10 samples green on the first submit.
Feeling: confidence 3/5, frustration 1/5. The compiler didn't yell at me and the judge gave partial points, nice. Still no idea what the hardware/twin part looks like.
Next: implement rtu_build, rtu_rx and rtu_check, then run the full twin to see the real verdict.
BLOCK DONE

## Block 2, check (~min 37)
Doing: finished rtu_build (unit + PDU + CRC low first), filled rtu_rx with bytes/len/last_us, rtu_rx_byte starts a new frame on 1750 us gap, rtu_rx_done waits 1750 us silence, rtu_check checks unit, function or function|0x80, CRC, exception length 5 (source: problem.md "The wire" and rtu.h comments). Keeping code compact after last block's typing-limit slap.
Expect: all sample tests green now.
Result: all 11 samples PASS, exit 0. 19 typed lines this block, no limit complaint.
Feeling: confidence 4/5, frustration 1/5. Pure functions green feels like a Codeforces pretest pass. The gateway/sockets part is still scary.
Next: look closely at gateway.c and try to get the twin to run at all; likely need to read hint 2/3 or the bus notes.
BLOCK DONE

## Block 3, gateway transact (~min 57)
Doing: asked hint 9 (source: hint 9): silent unit -> no retry, wait 300 ms timeout, answer 0x0B (not 0x04), and keep the other client from being stuck behind it. Wrote transact: builds RTU frame, waits for bus silence, flushes, sends, collects reply bytes into rtu_rx, stops when rtu_rx_done (1.75 ms silence) or 300 ms deadline, checks with rtu_check and copies the PDU. Ran out of the 40-line allowance with helpers included (54 lines), so deferred now_us/bus_wait_silence and gateway_run to next block. 32 typed lines this block.
Expect: not compiled yet; check only tests mbap/rtu so next step is finishing the loop then run-twin.
Feeling: confidence 2/5, frustration 3/5. The hardware bus timing/clock stuff is exactly the "too hardware" part I feared. The hint helped though.
Next: add the silence/clock helper and rewrite gateway_run with poll for two clients, then run the twin.
BLOCK DONE

## Block 4, helpers (~min 89)
Doing: added now_us (k_cyc_to_us_floor64), bus_wait_silence (drain rs485 queue, wait 2500 us since last bus byte, then flush) and send_all for partial TCP sends; added string.h for later memmove. Kept it to 34 typed lines to stay under the 40 line cap.
Result: gateway.c not compiled yet (check only builds mbap/rtu).
Feeling: confidence 2/5, frustration 2/5. Still no twin verdict and I'm burning time on plumbing. The k_sleep/K_USEC names are from gw_bus.h and guesswork.
Next: write gateway_run with zsock_poll for two clients and then finally submit to run-twin.

## Block 5, gateway_run + first twin (~min 123)
Doing: rewrote gateway_run with zsock_poll (server + up to 4 clients), per-client buffer, accepts pending connects first, parses complete MBAP frames, calls transact, forwards valid/exception PDU via mbap_build or sends 0x0B on failure, handles split TCP reads. Compressed into 29 typed lines.
Expect: build may fail on poll/struct names, or twin will at least show bus frames.
Result: running run-twin now.
Feeling: confidence 3/5, frustration 2/5. Excited to see the verdict.
Result: run 1 build FAIL: `struct pollfd` has incomplete element type at gateway.c:119. So the twin didn't even run; 1/31 points, build check red. C compiler verdict: missing header/type for poll.
Feeling: confidence 2/5, frustration 3/5. Classic C header mystery, no idea which include defines pollfd in Zephyr.
Next: find the right poll header/struct name (maybe zsock_pollfd in zephyr/net/socket_poll.h or include <poll.h>), fix it, run again.
BLOCK DONE

## Block 6, fix poll type (~min 152)
Doing: added `#include <zephyr/net/socket_poll.h>` and changed `struct pollfd` to `struct zsock_pollfd` (source: compiler error from run 1 + guessed Zephyr naming). Resubmit to run-twin.
Expect: build passes; now we see actual simulation checks.
Feeling: confidence 2/5, frustration 2/5. Just want a run that reaches the simulation.
Result: run 2 build FAIL: `POLLIN` undeclared now (different message, so pollfd fixed). Replace POLLIN/POLLHUP/POLLERR with ZSOCK_ versions (source: compiler error + Zephyr socket_poll.h naming). Resubmitted.
Feeling: confidence 2/5, frustration 3/5. Two compiler-error runs in a row, getting close to my 5-in-a-row give-up threshold.
Result: run 3 PASS everything! 78/78 host cases, all 10 simulation checks green, 31/31 points, verdict=pass, 211 judged requests and all checks pass on first real simulation run.
Feeling: confidence 5/5, frustration 0/5. Actually stunned it passed all at once. The "submit, read verdict, tweak" loop worked; pollfd/POLLIN were just C/Zephyr naming.
Next: done, team gets all the points. Would still avoid embedded C on a Saturday night.
BLOCK DONE

