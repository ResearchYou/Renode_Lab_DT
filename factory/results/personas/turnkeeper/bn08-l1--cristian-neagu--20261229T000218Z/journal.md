# Journal of Cristian Neagu

## Block 1, check 1 (~min 33)
Typed the whole frame codec straight from the format table: reflected CRC-8 0x81 init 0xFF, CRC-16 0x8408 init 0xFFFF (source: problem.md "A frame"), big-endian length, inverted checks on the bus, 60 ms gap timeout. Also handled the doubled 0x55 sync and skipping >16-byte frames by counting len+2 bytes.
Expect: host tests all green.
Result: 18 of 18 passed on first check. Nice, no rabbit hole.
Feeling: confidence 5/5 on codec, energy 4/5. It's 2 a.m. but the copy-paste pattern worked.
Next: write turnkeeper.c node loop — token, poll, request, slow points via Reply Postponed, outbox on token, workers for slow reads so the loop doesn't block 300 ms.
BLOCK DONE

## Block 2, run 1-2 (~min 68)
Did: wrote tk_run with a receive loop, immediate poll/request replies, Reply Postponed for slow points, two worker threads doing tk_point_read and parking the value in slots until the next token, and one data frame (deferred answer or outbox) per token before passing to successor.
Run 1: build failed — `static K_MSGQ_DEFINE` is already a static, duplicate 'static'. Stupid typo, removed the extra word.
Run 2: everything green, 38/38, 16/16 checks, idle 2%. On the first successful run. Leaderboard points secured, going back to the pizza.
Feeling: confidence 5/5, fatigue 3/5 but done.
Next: nothing, pass.
BLOCK DONE

