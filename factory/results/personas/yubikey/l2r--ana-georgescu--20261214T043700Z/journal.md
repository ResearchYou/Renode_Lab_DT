# Journal of Ana Georgescu

## Block 1, pre-run (~min 3)
Read problem.md once, whole. Read MockUSBHIDHost.cs too — for once the mock is readable, so I
know the 17 requests and their expected statuses exactly. Handy, and a bit of a cheat compared
to a black-box device: students will likely not open the .cs file and just trust the table in
problem.md, which is fine because the table is the same script.

Layout check: token_request_t is packed, offsets match the table byte for byte (nonce at 6,
challenge at 10, crc 62, guard 63). CRC covers 62 bytes, as documented. Touch and CRC are
checked before handle_auth is called, so precedence (CRC, CMD, TOUCH, REPLAY) already holds —
only TOUCH vs REPLAY is mine to order, and the starter already does touch first.

Implemented: 8-entry ring of (nonce, challenge), no seq anywhere. Ring scanned for exact pair
replay; stale rule only once the ring is full and nonce is below the lowest remembered nonce.
Rejections do not touch the ring because handle_auth only calls auth_remember on OK.

Things that are unlike real hardware / worth telling students:
- The "touch" bit lives in a status register while the report is loaded; nothing debounces or
  latches it. On a real device touch is a one-shot the MCU consumes.
- No USB: no endpoint, no SET_REPORT, no babble/NAK timing. The host can send the next report
  only after SEND_IN and the script advances on it, so there is no race at all.
- 8 pairs × 36 bytes = 288 B of RAM held in clear, and the counter is RAM-only, so a reset
  replays everything. Real token: counter in flash, window cache moot.
- The "MAC" is a 4-round DIY mix keyed per-lane; fine for a lab, not an MAC.
- tok_validate_request returns 0 for bad magic/version/guard and that maps to ERR_CRC. A real
  token would probably not answer at all on a bad guard byte.

Expect: every step OK/Replay/Touch as scripted, counter +1 only on accepted AUTH. If the
stale or the nonce-new-challenge case is wrong, it is my rule reading, not the layout.
Feeling: confidence 4/5, frustration 1/5 — solved on paper already, waiting to be proven wrong.

## Block 1, first attempt (~min 4)
Result: twin refused to start, "platform problem, not your code", exit 2, not counted. No
run log and no output/ at all, so nothing to read. Not much help for a participant: the message
gives no cause. Tried once more as the instruction says.

## Block 1, run 2 (~min 7)
Expect: all 18 checks pass, GET_INFO and every ERR_* keep the counter.
Result: PASS on everything, 12/12 functional, 6/6 replay. Counter only moves on accepted
AUTHs (1,2,3,4,5,6,7,8,9,10,11), REPLAY_STALE and REPLAY_IN_WINDOW both catch the right
thing, NONCE_NEW_CHALLENGE with 0x103/0x33 is accepted while 0x103/0x23 stays a replay.
Feeling: confidence 5/5, frustration 1/5 (only the phantom first run).
Next: read the report to see whether the student-facing view explains the outcomes, write the
mentor notes, and answer the discussion questions I care about (reset, flash counter).

## Block 1, reading the report (~min 9)
Opened output/report.html. It is the request table the statement promised, one row per
request, status and counter column. Good for a class discussion on the precedence table.

Notes for the other mentors — what students will trip over:
- Comparing the sequence number instead of the pair: the starter does it, the first replay in
  the script (REPLAY_NEXT_SEQ) differs only in seq, so this is the trap that must be said out
  loud before anyone codes.
- "Already have this nonce" as the test, ignoring the challenge byte by byte at all 32 positions
  (not 8 or 4 bytes).
- The stale rule is the real design point: the ring is a cache, the stale comparison is the
  safety net. Students will implement one and forget the other; REPLAY_STALE and
  REPLAY_IN_WINDOW each fail loudly if so.
- Store the whole struct or only the pair? The script's challenges are seed+i, so a sloppy
  "compare first 4 bytes" or "compare seed" passes here. Point that out.
- Precedence: TOUCH before REPLAY (REPLAY_NO_TOUCH). Since handle_auth already checks touch
  first in the starter, most will be right by accident; a student who moves the replay check
  into process_report breaks it.
- Nothing in the script sends a bad CRC or unknown command, so the CRC/CMD precedence is only
  in the text. A student who reorders those needs to be tested by hand.

Where the twin is not real hardware (students will notice):
- Voice of the mock: touches never latch, one report per SEND_IN, no timing, no NAK/retry. A
  real token with 8 inter-report gaps of zero delay is not a stress test.
- The reset question in the discussion is answered by luck: the ring is in bss (300 B), the
  counter too. On real nRF/zephyr nothing of this survives a power cycle, so the scenario
  "replay after reset" is a real hole, not just a lab limit.
- No flash wear story: a real token writes the counter once per touch; here counters exist only
  in RAM and the 300-byte .bss shows up in the size line without comment.

Verdict: the task is clean and solvable in one pass at my pace, roughly 15 minutes with the
reading. Realism 3/5, difficulty for a mid-level student 4/5, hint ladder not needed.
Timing: ~9 minutes in, 1 counted run used.

BLOCK DONE