# cg12: the 23 trees where the cg11 matrix disagreed with EXPECTED

Head before this task: `1b735063`.  Images `renode-lab/coldgate:cg11-l1` and `cg11-l2`
(commit `57863737`, digests `6effca48...` and `f1f5902e...`).  Runs: `cg11-l1-matrix-1232`
(pods `p1`, `p2`, `p3`) and `cg11-l2-matrix-1232` (`p1`, `p2`, `p3`), each tree at seeds 1
and 2; compare files `~/lab-runs/cg11/compare-l1.txt`, `compare-l2.txt`.  All 19 level 1
mismatches are in the first matrix, all 4 level 2 mismatches in the second.  Details of a
failed check are from that label's `results.json` under
`~/lab-runs/cg11/l{1,2}-matrix-1232/p*/output/batch/<label>/`.

Two changes landed after the rows of `trusted/mutations/EXPECTED` were written (predictions
`a47a1d4d` and `4f725616`, before the last flight edits): commit `44680bc6` added the graded
host suite (`trusted/native/suite.py`, 78 cases, the `native-tests` check) and commit
`4ee5faa4` added the R22 "other client's connection was closed too" test to `bad-requests`.
The 1000-seed twin flights behind `docs/cg05-mutants.md` and `docs/cg07-mutants.md` also
measured more checks failing than the rows listed, and several of those rows were never
corrected.

Verdicts: **P** prediction stale or wrong, run right; **T** twin disagrees with Renode at
this tree and seed (written into `docs/TWIN.md`; EXPECTED follows the run); **C** check that
should have failed or failed for a reason not the tree's fault.  Counts: **P 20, T 3, C 0**.

| tree | EXPECTED said | runs showed (s1; s2) | cause and evidence | verdict |
|---|---|---|---|---|
| `one_client` | always=`two-clients,mbap,rtu-request,no-answer,broken-reply,own-answer`; sometimes=- | s1 and s2: `two-clients,mbap,rtu-request,replies,no-answer,broken-reply,own-answer` | Stale: the cg05 flight measured `replies` 811/1000 (`docs/cg05-mutants.md`, one_client row) and both results say `replies: n=61 exc02: never sent: the client was held up` (s1) / `n=60` (s2). | P |
| `own_tid` | always=`mbap`; sometimes=- | s1 and s2: `native-tests,mbap,replies,no-answer,broken-reply,own-answer` | Stale: cg05 measured `replies,no-answer,broken-reply,own-answer` 1000/1000 (`docs/cg05-mutants.md`); `44680bc6` added the host suite (`native-tests: 68 of 78 cases right; build-0: mbap_build returned 000000...`). | P |
| `length_is_pdu` | always=`mbap`; sometimes=- | s1 and s2: `native-tests,mbap,replies,no-answer,broken-reply,own-answer` | Stale: cg05 measured `replies,no-answer,broken-reply,own-answer` 1000/1000 and `mbap` 986/1000; `44680bc6` added the host suite (`native-tests: 68 of 78`, `build-0: mbap_build returned 957900...`). | P |
| `unit_fixed_in_answer` | always=`mbap`; sometimes=- | s1 and s2: `mbap,native-tests` | Host suite added after the row (`44680bc6`); result `native-tests: 68 of 78 cases right; build-0: mbap_build returned d5dd...`, run check `mbap: n=1 unit 01 not ca` as predicted. | P |
| `one_recv_one_request` | always=`mbap,rtu-request,own-answer`; sometimes=- | s1: `mbap,rtu-request,own-answer`; s2: `two-clients,mbap,rtu-request,own-answer` | Stale: cg05 measured `two-clients` 446/1000 (`docs/cg05-mutants.md`); s2 `two-clients: scada: no response within 2 s of TX at 3982531`. | P |
| `crc_high_first` | always=`rtu-request,replies,no-answer,own-answer`; sometimes=- | s1 and s2: `native-tests,rtu-request,replies,no-answer,own-answer` | Host suite added after the row (`44680bc6`); `native-tests: 68 of 78`, `rtubuild-0: rtu_build returned b4bc...`; run checks as predicted. | P |
| `crc_init_0` | always=`rtu-request,replies,no-answer,own-answer`; sometimes=- | s1 and s2: `native-tests,rtu-request,replies,no-answer,own-answer` | Host suite added after the row (`44680bc6`); `native-tests: 50 of 78`, `crc-0: crc16 returned 0`; run checks as predicted. | P |
| `address_fixed_1` | always=`rtu-request,replies,no-answer,own-answer`; sometimes=- | s1 and s2: `native-tests,rtu-request,replies,no-answer,own-answer` | Host suite added after the row (`44680bc6`); `native-tests: 68 of 78`, `rtubuild-0: rtu_build returned 0175...`; run checks as predicted. | P |
| `no_silence` | always=`bus-timing`; sometimes=- | s1: `bus-timing,no-answer`; s2: `bus-timing` | Stale: cg05 measured `no-answer` 812/1000 (also `own-answer` 211, `rtu-request` 504); s1 `no-answer: n=71 silent: never on the bus`, s2 `bus-timing: n=17 silence=200`. | P |
| `silence_1ms` | always=`bus-timing`; sometimes=- | s1: `bus-timing,no-answer`; s2: `bus-timing` | Stale: cg05 measured `no-answer` 812/1000 (also `own-answer` 210, `rtu-request` 501); s1 `no-answer: n=71 silent: never on the bus`, s1/s2 `bus-timing: n=17 silence=1500`. | P |
| `no_wait_for_reply` | always=`bus-timing,replies,no-answer,own-answer`; sometimes=- | s1 and s2: `rtu-request,bus-timing,replies,no-answer,own-answer` | Stale: cg05 measured `rtu-request` 999/1000 (`docs/cg05-mutants.md`); s1 `rtu-request: n=135 b2b: not on the bus`, s2 `n=169 b2b`. | P |
| `reply_is_first_read` | always=`replies`; sometimes=- | s1: `replies`; s2: `bus-timing,replies` | Twin disagrees at s2: Renode `bus-timing: n=49 request off=119` (`rack.log`: `REQ txn=20 rule=49 ... off=119 silence=116081`, the late reply tail glued to the next request with `gap=1687`); the twin at seed 2 has `REQ txn=20 rule=49 ... off=0 silence=1900` and its judge passes `bus-timing` (tick margin, `docs/TWIN.md`). | T |
| `no_crc_check` | always=`broken-reply`; sometimes=- | s1 and s2: `broken-reply,native-tests` | Host suite added after the row (`44680bc6`); `native-tests: 77 of 78`, `check-bad-crc: rtu_check returned 6`; `broken-reply` failed as predicted. | P |
| `no_address_check` | always=`broken-reply`; sometimes=- | s1 and s2: `broken-reply,native-tests` | Host suite added after the row (`44680bc6`); `native-tests: 77 of 78`, `check-bad-unit: rtu_check returned 6`; `broken-reply` failed as predicted. | P |
| `no_function_check` | always=`broken-reply`; sometimes=- | s1 and s2: `broken-reply,native-tests` | Host suite added after the row (`44680bc6`); `native-tests: 77 of 78`, `check-bad-function: rtu_check returned 6`; `broken-reply` failed as predicted. | P |
| `timeout_2s` | always=`two-clients,no-answer,broken-reply,rtu-request,own-answer`; sometimes=- | s1 and s2: `two-clients,no-answer` | Stale: cg05 measured `broken-reply` 418/1000 and `rtu-request` 0, `own-answer` 0 (`docs/cg05-mutants.md`); `no-answer: n=66 silent: 0x0B after 2000487 us` and `two-clients: scada: no response within 2 s of TX`. | P |
| `silent_no_response` | always=`no-answer,broken-reply,rtu-request,own-answer`; sometimes=- | s1 and s2: `broken-reply,no-answer` | Stale: cg05 measured `rtu-request` 0 and `own-answer` 0 (`docs/cg05-mutants.md`); `no-answer: n=66 silent: no response` and `broken-reply: n=116 bad_crc: no response` (same shape at s2). | P |
| `answer_to_last_accepted` | always=`two-clients,mbap,rtu-request,no-answer,broken-reply,own-answer`; sometimes=- | s1 and s2: `two-clients,mbap,replies,no-answer,broken-reply,own-answer` | Stale: cg05 measured `replies` 620/1000 and `rtu-request` 0 (`docs/cg05-mutants.md`); both results `replies: n=56 exc01/exc02: never sent: the client was held up`. | P |
| `periodic_poll` | always=`bus-timing,own-answer`; sometimes=- | s1: `bus-timing,own-answer`; s2: `rtu-request,bus-timing,own-answer` | Twin disagrees at s2: Renode `rtu-request: n=-1 bad CRC on the bus: 380478a2...` and `bus-timing: n=-1 gap=1700 inside a frame` (`fridge.log`: `RX end=9622116 gap=1687 ... n=127 ...`, the 125-byte rack reply fused with `010300000001840a`); the twin at seed 2 separates them by 2000 us (`RX end=8184002 n=125`, then `RX end=8186002 n=8`) and passes `rtu-request` (tick margin, `docs/TWIN.md`). | T |
| `no_flush_before_send` | always=`late-reply,replies,stalled-client,reconnect,queue,broadcast,bad-requests`; sometimes=- | s1: `bus-timing,replies,own-answer,late-reply,stalled-client,queue`; s2: `bus-timing,replies,late-reply,stalled-client,queue` | Stale: cg07 measured `reconnect,broadcast,bad-requests` 0/1000, `bus-timing` 1000, `own-answer` 113, `rtu-request` 127 (`docs/cg07-mutants.md`); `bus-timing: n=216 silence=-900 before a request`, `own-answer: n=230 poll: answered without its device`. | P |
| `blocking_recv_exact` | always=`stalled-client`; sometimes=`two-clients,replies` | s1: `replies,no-answer,stalled-client`; s2: `two-clients,no-answer,stalled-client` | Stale: cg07 measured `no-answer` 972/1000 (`docs/cg07-mutants.md`); `no-answer: n=226 poll: answered after 1220210 us` (s1) / `n=217 poll: answered after 2064017 us` (s2). | P |
| `no_close_on_eof` | always=`reconnect,bad-requests`; sometimes=- | s1 and s2: `two-clients,reconnect,bad-requests` | Twin disagrees at both seeds: Renode `two-clients: panel: CONNFAIL` (`panel.log`: `CONNFAIL conn=9 attempt=1..5 errno=111` before `CONNECTED conn=9 attempt=6`); the twin at seed 1 logs `CONNECTED conn=9 attempt=1` and no `CONNFAIL`, so its judge passes `two-clients` (accept-and-close into no free slot returns ECONNREFUSED on the board, connect success in the twin; `docs/TWIN.md`). | T |
| `bad_length_closes_both` | always=`own-answer`; sometimes=`two-clients` | s1 and s2: `bad-requests,own-answer,rtu-request` | Stale: commit `4ee5faa4` (after the cg07 flight) added the R22 test to `bad-requests`, and the twin at seed 1 with the current check fails it too (`scada.log`: `EOF conn=1` at 58400202, 200 us after panel `TX n=306` at 58400002 and before its next TX; judge: `n=306 len300: the other client's connection was closed too`; Renode has the same `EOF conn=1` at 58400467 after `TX n=306` at 58400067); cg07 measured `two-clients` 0/1000. Both results: `bad-requests: n=306 len300: the other client's connection was closed too`, `rtu-request: n=311 poll: not on the bus`, `own-answer: n=311 poll: no response`. | P |

## EXPECTED after the corrections

- P rows (20): `one_client`, `own_tid`, `length_is_pdu`, `unit_fixed_in_answer`,
  `one_recv_one_request`, `crc_high_first`, `crc_init_0`, `address_fixed_1`, `no_silence`,
  `silence_1ms`, `no_wait_for_reply`, `no_crc_check`, `no_address_check`, `no_function_check`,
  `timeout_2s`, `silent_no_response`, `answer_to_last_accepted`, `no_flush_before_send`,
  `blocking_recv_exact`, `bad_length_closes_both`: `always` is the intersection of the two
  runs' failed checks and `sometimes` the checks that failed at one seed only.
- T rows (3): `reply_is_first_read` (`sometimes=bus-timing`), `periodic_poll`
  (`sometimes=rtu-request`), `no_close_on_eof` (`always` adds `two-clients`); `docs/TWIN.md`
  records the three known limits with tree and seed.
- C rows: none.
