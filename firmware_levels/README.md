# Levels

The image is built for one level: `docker build --build-arg GHOSTTAG_LEVEL=1|2|3`
(default 3). The level selects the starter and, for level 1, what is judged.

| Level | Starter | Given | To write | Lines to add |
| --- | --- | --- | --- | --- |
| 1 | `level1.c` | state in RAM, no journal | TODO 1 to 4: SipHash, ratchet, packet, verification | 96 |
| 2 | `level2.c` | TODO 1 to 4, CRC, record encoding and decoding | TODO 5 and 6: journal scan, uncertain slot, append, lease | 247 |
| 3 | `../firmware/ghost_protocol.c` | CRC | all six TODOs | 411 |

Level 1 has no power cut and no used journals; the suite runs its first area and the
run judges seven checks. Levels 2 and 3 are judged alike, by all ten.
`level2.c` contains the solution of level 1: hand it out afterwards.
`tests/test_levels.py` keeps the line counts and both solutions right.
