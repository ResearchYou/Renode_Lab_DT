# What the first full pack on `sp13-l1b` showed

75 rows (`sp14-l1-12251518`) and one extra pair in a single pod (`sp01-b-pair`). No check or
harness file has changed since: a change to a file that `docker/Dockerfile` copies voids those rows.

## Equal runs leave different evidence (open)

- Both pairs differ. Across two pods the first difference is at 49.09 s; in one pod, one after
  the other, it is at 14.75 s, before any power cut. So the cause is inside a run, not the node's speed.
- The symptom: the gateway gets a station's frame up to one quantum (0.5 ms) later in one run.
- Ruled out: a trusted party outside virtual time (all are Renode machines), a different draw, plan
  or station image (`draw.json` and `flash.txt` are equal), a power cut and a flash erase (the last
  one before 14.75 s is at 1.53 s). Serial execution and the 500 us quantum are set.
- Suspect, **not proven**: [`sp_witness.py`](../trusted/tools/sp_witness.py) calls `ReadBytes` on a
  station's memory from the gateway's thread at every GET. As far as we know Renode pauses a machine
  for `ReadBytes` and not for
  `ReadDoubleWord`; neither was checked against its source.
- Test: read word by word in `journal()` and in the blank test of a SESSION, build a new tag, run
  two pairs and compare the `evidence_files`.

## Repaired in `sp15-l1`

The findings below are about `sp13-l1b`. `sp15-l1` (commit `a56cc5d`) carries the repairs: the witness reads word by word,
the checks judge by the last block a station was sent, the attacker repeats an old release until it gets code 2, code 3
is right for a station running v2, and the given loop wakes on received bytes. Shown on 18 rows: the pair of
`sp15-l1-pair` left six equal logs, and the 16 rows of `sp15-l1-first` did what `EXPECTED` had foretold, the three refused
designs passing at both seeds. No row of these met a v2 offer after a rollback: that repair rests on
`test_check_skypatch.py`. The full matrix has not run.

## Correct designs that are refused

| Design | Check | Why | Repair |
|---|---|---|---|
| `retry_1s` | `rollback` | the given main loop sleeps with `k_sleep`; a received byte does not wake it (`rx_sem` is given, never taken), so the retry time is also the time per block, and the second v2 does not fit into 135 s | wake the loop on `rx_sem` |
| `retry_1s` (s11) | `forged-rejected` | the check wants a verification after the gateway *processed* the last GET; the attacker had answered it 42 ms earlier | anchor on the last DATA sent to the station |
| `size_checked_at_the_end` | `downgrade-rejected` | the attacker offers v1 once, while station B is on trial of the crashing v2 | repeat the offer until it gets code 2 |
| `progress_every_8k` (s11) | `all-updated` | the gateway's offer of v2 after B's rollback gets code 3, as rule 1 says; the reference ends 1.2 s before that offer | do not count code 3 for the slot B runs from |

The first three change [`check_skypatch.py`](../trusted/harness/check_skypatch.py) or a trusted
program, and each needs a new tag and a new matrix.
