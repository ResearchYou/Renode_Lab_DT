# cs08: prediction, written before the R3 change (26 Dec, 05:19 EET)

Reasoning only: the check `trusted/tools/check_run.py:r3_content` has not been changed yet and no
flight of cs08 has been made. The seed 692 level 2 reference flight of step 1 showed the 300 ms was
the repeated last ADCS rate `48` during the 300 ms old gap/silence, not a late value.

## The changed rule

For a field of an HK packet at time `t`: let `newest` be the unit's last report at or before `t`.
- packet value equals `newest`: age is `t - newest.t` while that is at most `CHAIN_MS = 202`; if
  the unit has been silent longer, the last value is all there is and nothing is judged;
- packet value differs from `newest`: age is `t` minus the time of the first report that differs
  from the packet's value after the last report that equals it (a value the unit never sent still
  fails);
- `AGE_MS = 300` stays the limit. The counter check is unchanged.

## Predicted reference worst R3, seeds 1 to 1000 after the change

- Level 1: **99 ms**. Reports are on a 100 ms grid (phase 0..100 ms), the HK packet reaches the
  radio 8 ms after the packet is built (four data frames, 2 ms apart plus the header), and a HK
  packet built at a 50 ms grid point can be 91 ms after the last report and 8 ms before the next:
  91 + 8 = 99 ms. A packet built within the 8 ms before a new report gets that report as newest at
  the packet (age 1..8 ms), or a mismatch judged from that same new report (age 1..8 ms). The old
  worst of 115 ms came from a mismatched stale value counted from its old report; the new rule
  counts from the first differing report instead, so it cannot exceed the 99 ms of an equal newest
  value at level 1.
- Level 2: **202 ms**. The same 99 ms ceiling holds while the ADCS reports. In the 400 ms gap and
  the longer silence (two windows per seed, about 3 ms each in which a packet is 200 to 202 ms
  after the last rate report), a packet landing there is judged at its age up to `CHAIN_MS`; with
  1000 seeds I expect about 6 such packets and predict the cap 202 ms is reached. Anything older
  than 202 ms in silence is not judged.

## Mutants whose EXPECTED line names R3 (seeds 1 to 5)

All six fail R3 through the unchanged last-accepted-counter check after a power cut (the HK
`last_counter` is not a value the radio accepted at that time), so all six still fail R3 at seeds
1 to 5:

| Mutant | Still fails R3 at seeds 1 to 5 | Why |
|---|---|---|
| `counter_in_ram` | yes | the counter resets over the cut; it is not the radio's |
| `ack_before_write` | yes | the record can miss the ACKed counter/mode; the counter is not the radio's |
| `one_copy` | yes | the cut can leave the damaged/newest copy; the counter is wrong |
| `no_crc` | yes | the flipped counter bit is read as valid; it is not the radio's |
| `copies_in_turn` | yes | the newer copy can be hit; the recovered counter is wrong |
| `level1_solution` | yes | no record is kept; after a cut the counter is not the radio's |

No EXPECTED line names `hk-truth` today. The two SPEC section 6 hk-truth mutants (`hk_stale`,
`hk_little_endian`) have no patch file in `trusted/mutations/` at `f0203df6`. If `hk_stale` (values
of the first second kept) is flown, it is predicted to still fail R3 at seeds 1 to 5: the stale
value differs from the newest report and its age counts from the first later report that differs,
which is at most a second after the run starts, far beyond 300 ms.

## Measured (added after the flights; nothing above was edited)

Flights after the change: reference `/home/ultra/lab-scratch/cs08/res/reference.tsv`, mutants
`/home/ultra/lab-scratch/cs08/res/mutants.tsv`.

| Reference, 1000 seeds | Predicted | Measured |
|---|---|---|
| level 1, worst R3 | 99 ms | **99 ms (seed 113)**, 1000 of 1000 pass R1 to R10 |
| level 2, worst R3 | 202 ms | **201 ms (seed 233)**, 1000 of 1000 pass R1 to R15 |

The level 1 prediction was exact. At level 2 the worst packet was 201 ms old, one millisecond below
the predicted 202 ms cap.

| Mutant, seeds 1 to 5 | Predicted still fails R3 | Measured fails R3 (worst ms at seed 1 / all seeds) |
|---|---|---|
| `counter_in_ram` | yes | yes, all five (102494 at seed 1) |
| `ack_before_write` | yes | yes, all five (2372 at seed 1) |
| `one_copy` | yes | yes, all five (102188 at seed 1) |
| `no_crc` | yes | yes, all five (91 at seed 1) |
| `copies_in_turn` | yes | yes, all five (2372 at seed 1) |
| `level1_solution` | yes | yes, all five (102494 at seed 1) |
| `hk_stale` (added in cs08) | yes | yes, all five (48925 at seed 1) |

All failed requirement sets at seeds 1 to 5 are unchanged from the old check; the reported R3 worst
values changed on the reference-like runs (for example `no_crc` seed 2 went from 107 to 84 ms), while
all seven still fail R3 at every seed (the six original mutants through the unchanged
last-accepted-counter check; `level1_solution` also on the rate=0 its do-nothing fault sends after
the cut).