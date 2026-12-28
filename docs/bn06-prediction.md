# TurnKeeper build step 5: prediction (bn06, written 28 Dec 07:55 before any change or run)

## Load (instructions executed / never-idle instructions in the same virtual time)

| Firmware | Level 1 | Level 2 |
|---|---:|---:|
| reference | 0.01 to 0.06 | 0.01 to 0.08 |
| poller_1ms / waits_10ms / drop_25ms / drop_90ms | at most 0.08 | |
| relative_waits / regen_by_token / single_reader | | at most 0.10 |
| never_sleeps (K_NO_WAIT), never_sleeps_yield, never_sleeps_register | 0.99 to 1.00 | 0.99 to 1.00 |

Two pods give the same instruction count (the runs are serial and bus.log is byte-equal already). The rate is the processor model's PerformanceInMips. `idle` is adopted.

## Rows where the twin will not say what the model says

- sleeps_20ms: the C loop's delays add up, it also fails reply, outbox, ignores (bn04).
- Rows whose C change cannot be the model's policy change exactly (length_one_byte, token_before_data, two_frames, hangs_on_bad_data, the empty-queue corners of one_deferred_slot): some differ by a check that depends on the seed.
- cycle_compare: Zephyr has no tickless wait on the cycle counter a student would write; it will be a sleep to near the deadline and a short poll of tk_now_us, which passes with low load.
- Of the first EXPECTED (about 46 rows at both levels) 4 to 8 rows will be wrong.

## Margins

Level 1 smallest 28 to 70 % (the counted report wait, first byte); level 2 smallest 28.6 % (poll spacing). idle's margin over 80 % at both.

## On-target mutants

Level 1: header check skipped under __arm__ (sibling header_unchecked): host suite passes, run fails ignores and turn. Level 2: the slot too long under __arm__ (sibling slot_late): host suite passes, run fails lost-token.
