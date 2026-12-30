# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter code first: lock.c, journal.c, policy.c, pin_check.c, then skimmed problem.md. Level 1 stuff is already there, level 2 needs a real log-structured store over two pages, plus tamper/lid handling and PIN change. I know flash wear and torn writes from STM32 projects, so I'll design the journal properly: sequence numbers, CRC last, copy state and changed PINs on turnover, ignore incomplete snapshots after a cut. Zephyr is new to me but the starter gives the register API, so no HAL surprises here.

Plan:
- journal.c: scan both pages, replay valid records by seq, detect incomplete snapshot (COPY records without END), use REC_COPY to snapshot state + packed changed PINs (2 per record) at turnover, erase only the other page, max 10 records per snapshot -> 22 entries per erase, beats wear.
- lock.c: use state.pin instead of HUB_PIN for PIN in force, handle HUB_OP_CHANGE, tamper mark on lid open >=25 ms, manager open exception, schedule timers in lock_next_ms.

Let's write journal.c first.

## Block 1, check (~min 35)
Doing: wrote journal.c compactly (hit the block typing allowance once; reverted lock.c changes to starter and compressed journal.c to 124 typed lines). First check failed at record 31 with PIN reversed because my dec20 nibble shift was wrong; fixed shift to (20 - 4*i).
Result: check passes: pin_equal/policy samples pass, journal keeps 200 records + PIN + tamper mark across simulated restarts.
Feeling: confidence 4/5, annoyance 2/5 at the line budget (retyped a lot). Tooling is fine so far, but the typed-line accounting caught me by surprise.
Next: next block implement lock.c level 2 (tamper lid, manager exception, PIN change, op handling) within the 140-line allowance, then run-twin.

BLOCK DONE

## Block 2, run 1 (~min 35)
Doing: wrote lock.c: PIN in force from state.pin, handles HUB_OP_CHANGE, lid debounce 25 ms -> REC_TAMPER, tampered lock answers LOCKED except manager open, clears tamper on right manager open, schedules bolt/lid timers via lock_next_ms.
Expect: build and native tests green; core visits/bolt/lockout/battery mostly green; cuts/tamper/pin-change may expose bugs.
Result: build and trusted-inputs pass; native-tests FAIL with 3215/3478 cases: first failures are journal_open returned 11 on a cut and pin_now returning factory-looking PINs after cuts around 30-32 records. Debugged with local cut harness in test_journal.c (torn word lower16, torn erase first half): single-cut/continue tests look mostly OK, but I spotted journal_open must restore the whole struct state passed to journal_append; my REC_PIN/REC_OPEN replay forces wrong=0 instead of preserving s->wrong. Also need to verify continuation after torn turnover. Reverted lock.c temporarily to stay in typeline budget; will restore next block with the journal state fix.
Feeling: confidence 3/5, frustration 3/5 — host suite sees something my local cuts do not yet; the opaque failure names are annoying.

BLOCK DONE

## Block 3, run 2 (~min 55)
Doing: fixed journal state round-trip. The host tests use arbitrary 32-bit PIN values, not just decimal BCD, so my decimal packing corrupted them. Rewrote snapshots to store raw 32-bit PINs (one per REC_COPY record, with the snapshot-end flag on the last record, max 17 records at turnover = 15+ entries per erase). REC_PIN now stores raw 32-bit PIN, tamper bit and 19 bits of wrong count; REC_OPEN now stores wrong count too. Restored level-2 lock.c.
Result: run-twin PASS: 29/29 points, 14/14 checks, 12/12 task checks. Constant-time diff 0.00 instructions, wear 31.7 entries/erase, all journal-cut/tamper/pin-change simulations green.
Feeling: confidence 5/5, frustration 1/5. The lab itself is solid; the opaque host-failure messages and the typed-line budget were the only real friction. Zephyr felt familiar enough, mostly just the hub register API and no HAL.

BLOCK DONE