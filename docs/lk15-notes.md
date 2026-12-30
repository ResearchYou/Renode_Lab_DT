# lk15 notes: MeterLink statements, hints and documents

Changed in the worktree, no commits: both statements, hints, HINT-ROWS, SCENARIO, INSTRUCTOR,
STATEMENT-SOURCES, test_statement.py, test_docs.py, this note. Statement edits: level 1 gets
R14/R15, the two new checks (sum 27), repeated request / good frame / silence terms, idle timer
choice, the D4 warning after R14, the 13.4..14.7 s run length and the two CPU placeholders.
Both levels expand HDLC and FCS, put N(S), N(R), RR and RNR in the control table, define a good
frame and rewrite R15 in the D2 words. R2 says a connect resets numbers also while open; R5 says
the last part's answer frame carries R and an extra ready is accepted; "largest field" is "largest
information field, in bytes". Level 2 has the D5 R8 wording, the 255-byte / 8-bit offset sentence
and the model starter paragraph. Hints are rewritten symptom first, level 1 swaps out the old
CRC hint and half-request hint for R14 and R15; level 2 hints get the same symptom form and name
only participant names.

## Sources of every new number

- 2 s (`T_IDLE`): trusted/model/link.py:27; also SPEC-DELTA-lk13.md:13.
- 2.8 s (`V_SILENT`): trusted/model/link.py:33; SPEC-DELTA-lk13.md:13.
- 3.1 to 3.5 s long silence: trusted/model/link.py:39 (`LONG_QUIET`).
- 1.0 to 1.4 s short silence: trusted/model/link.py:38 (`SHORT_QUIET`).
- 100 ms idle look: trusted/model/link.py:503 (`idle_poll_100ms`); SPEC-DELTA-lk13.md:15.
- 16 bytes expected in R8: D5 of the lk15 brief; `frame-size` note in checks.py:30 and
  trusted/model/link.py:991-994 only judges the announced maximum.
- answer longer than 255 bytes, offset more than 8 bits: answer length is two bytes
  (trusted/model/link.py:591; `len_hi len_lo` in both statements); long registers are 200 to
  900 bytes (trusted/model/link.py:209; level 2 Terms `register`).
- 13.4 to 14.7 s level 1 run: SPEC-DELTA-lk13.md:47-48; docs/lk13-prediction.md:77 (bases
  1..1000 and 50001..51000).
- 27 points level 1: checks.py:35-36 (once 2, idle-end 3) + old 22; SPEC-DELTA-lk13.md:59.
- 44 points level 2: unchanged; checks.py weights and scenario.yaml `checks`.
- The level 2 starter red/green sentence is the model's, not a new measurement: 20 seeds with
  a level 1 reference node in the model, docs/lk13-prediction.md:100-111. The reviewer replaces
  it with the measured sentence; the graded starter stays 2 of 44.

## Still to measure on the new image

- `@@CPU1@@` and `@@CPU1POLL@@` in level 1 "How to run" replace the old 6 s and 18 s measured on
  the old plan (docs/MEASUREMENTS.md `lk07-ref-l1-20`; never-sleeping `lk07-spin-l1`).
- Every statement sentence about the run length, the starter red list and level 2 margins on the
  new plan/image is from the model or old plan until the reviewer's new flight. The level 1
  margins table in INSTRUCTOR.md still has only the lk12 level 2 rows (docs/margins.json).

## Hints

- Old hint 2 (check value / crc_init_zero) went: R1 and the CRC sentence already give the
  polynomial and `906E`, and the host case names the failing CRC case.
- Old hint 5 (half a request / no_partial_rr) went: it only failed `split`, and R5 plus step 3
  of "Where to start" already say to acknowledge parts and answer when whole.
- New hints 7 (R14, `dup_accepted`) and 8 (R15, `no_idle`). Remaining rows were re-flown at both
  bases in tests/test_docs.py; full red/green columns are in docs/HINT-ROWS.md.
- test_t6 checks the symptom column is hint text, only red checks, at most three; test_t8 checks
  every backticked name exists in the level's starter/header/host cases/statement and no docs/.