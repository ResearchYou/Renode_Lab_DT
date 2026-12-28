# Journal of Sofia Martins

## Block 1, start (min 0)
Read problem.md carefully, sections 1-8. First notes to keep straight:
- offset from exchange, including cable asymmetry: offset = (ms - sm)/2 - asymmetry (glossary says sign is minus; ms = delay + asym + offset, sm = delay - asym - offset, so I checked: ms - sm = 2 asym + 2 offset, half is asym + offset, subtract asym -> offset).
- "ppb" is ns per second; "median over n samples answers (n-1)/2 samples late", at 8 exchanges/s that is 125 ms per sample of lag. New to me: fixed-point correctionField 1/65536 ns (already parsed in ptp_msg.c), BMCA ordered comparison, HOLDOVER quality.
- filter_offset must resist messages that wait 20-200 us; of any 8 consecutive messages of one direction at most 2 wait. I think a median of 5 recent offset values tolerates 2 outliers on each side (2 positive from late ms, 2 negative from late sm), and delays 2 samples (250 ms).
- servo_hold should return the learned integral rate, not the proportional part from the last noisy offset.
- quality_lost: if was LOCKED -> HOLDOVER (need a field to remember holdover so repeated calls keep saying HOLDOVER); else UNSYNC. HOLDOVER no later than 2.5 s after last Announce; one lost Announce (1.0 s gap) is not a loss -> master timeout ~1.5 s.
- masters_best: compare priority1, clock_class, accuracy, variance, priority2, grandmaster identity (smaller is better).
Unclear wording I noted: "variance" field is given big-endian as a 2-byte value; compared as a number (smaller better) seems clear from section 3.

Plan: start with bmca_compare and state.h structs this block, then the table, filter, holdover, quality.

## Block 1, end (typed 39 lines)
Doing: added fields to state.h (filter history of 5, 16-entry masters table with announce copy and last time, holdover flag in quality) and wrote bmca_compare with ordered fields and memcmp on the 8-byte grandmaster identity.
Expect: sample test "the smaller clock class wins" in both directions should pass; filter test still fails because filter_offset is still level 1.
Result: not run yet this block; will run `check` next block after filter.
Feeling: confidence 3/5 (math clear), frustration 2/5 (lots of new abbreviations, and typing the structs took longer than I planned).
Next: masters_announce/masters_best with 1.5 s timeout, filter_offset median with asymmetry, servo_hold, quality_lost.
BLOCK DONE

## Block 2 (min 26)
Doing: wrote filter_offset: offset per exchange = (ms - sm)/2 - asymmetry (source: problem.md glossary "cable asymmetry"), keep last 5 in ring, return false until 5 samples, then median (tolerates up to 2 late ms and 2 late sm in a 5-window per section 2 rule of at most 2 of 8 per direction). Wrote servo_hold returning integral_ppb (learned crystal rate, not last noisy proportional term, source: problem.md section 4) and quality_lost switching LOCKED -> HOLDOVER (remembered in a new holdover field), clearing holdover in quality_update when a master is back. Started masters table: masters_announce stores source id, announce fields and now_ms, reuses expired/oldest slot; kept masters_best for next block because I hit the 60-line allowance (got 71 lines, reverted masters_best to fit).
Expect: check sample tests pass for bmca_compare and asymmetric offset.
Result: check 0 failed, all 15 sample lines ok. Did not run twin yet because masters_best always returns false so no master would be followed.
Feeling: confidence 3/5, frustration 3/5 (typing budget counted my whitespace edits again; I must write smaller pieces). Unclear whether host tests expect filter false before window fills; I return false for first 4 samples.
Next: masters_best with 1.5 s timeout, then run twin.
BLOCK DONE

## Block 3, before run 1 (min 62)
Doing: wrote masters_best: skip unused, expire entries older than 1500 ms (so a single lost Announce at 1.0 s gap keeps the master, and HOLDOVER starts 1.5 s after last Announce, before the 2.5 s deadline), pick smallest bmca_compare, copy its source id.
Expect: host tests should pass; simulation should follow the primary then backup, HOLDOVER at ~46.5 s, recovery. I worry the median lag (2 samples) with the level-1 gains KP=2.8, KI=2 will make the servo oscillate (problem section 4 warns about this).
Feeling: confidence 3/5, frustration 1/5.

## Block 3, after run 1 (min 62)
Result: run-twin PASS, 31/31 points, 15/15 checks, host suite 115/115 cases. LOCKED by 6.76 s; worst error 0.29 us while LOCKED; holdover max error 0.456 us; recovery 1.85 s. No servo swing with the 5-sample median and original gains, so I did not touch the gains. Every Delay_Req went to the best master and best-master check passed.
Feeling: confidence 5/5, relief 5/5. The definition of offset with minus asymmetry and the 5-sample median (tolerating 2 late samples per side) were the key. I was careful with the 1.5 s timeout: it covers one lost Announce (1.0 s) and starts HOLDOVER well before the 2.5 s limit.
Next: session passed on first simulation run; done.
BLOCK DONE