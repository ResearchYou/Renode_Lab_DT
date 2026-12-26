# qn17 predictions, written before the flights of each item. Never edited afterwards; measured numbers are added beside.

## P1: F7 is S1's, and the junk with the length that never comes is the first (written 26 December 03:15, before any flight)
Change: F7's lost acknowledgements and junk belong to S1 (slot 1, no station's frame between the beacon and it);
`7E 14 3B C4 91` stands in front of the first beacon that answers, which always asks for a copy. The dead station
of level 2 is S2, S3 or S6.
- parser-waits-for-length (level 2) fails beacon-resync at 60 of seeds 1 to 60 (before: passes every run check at
  8 of seeds 1 to 30).
- l2/reference and the four accepted trees: 60 of 60 each.
- margins.json: no margin moves by more than 2 points (the events of the seeds stay; dead station S1 becomes S3).
- tests/mutations_l2/EXPECTED: parser-waits-for-length gets always=beacon-resync,native-tests
  sometimes=retransmit and loses its note; s3-one-copy becomes s1-one-copy, same line. No other set changes.
  tests/mutations/EXPECTED: no line.

Measured (simulation, seeds 1 to 60, level 2, this commit's parent): parser-waits-for-length passes 0 of 60 and
fails beacon-resync at 60 of 60 (retransmit at 27); the reference and the four accepted trees 60 of 60 each. On
51c1f95a the tree passes beacon-resync at all six seeds of the new test (1, 3, 7, 10, 19, 20). The margins are
read from the Renode rows after the build.
