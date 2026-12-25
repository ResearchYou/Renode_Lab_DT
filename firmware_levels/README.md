# Levels

The image is built for one level: `docker build --build-arg GHOSTTAG_LEVEL=1|2|3`
(default 3). The level selects the starter and, for level 1, what is judged.

| Level | Starter | Given | To write | Typed lines |
| --- | --- | --- | --- | --- |
| 1 | `level1.c` | state in RAM, no journal | TODO 1 to 4: SipHash, ratchet, packet, verification | 85 |
| 2 | `level2.c` | TODO 1 to 4, CRC, record encoding and decoding | TODO 5 and 6: journal scan, uncertain slot, append, lease | 221 |
| 3 | `../firmware/ghost_protocol.c` | TODO 1 and 2, the MAC key, CRC, record encoding and decoding | TODO 3 to 6: packet, verification, journal | 244 |

"Typed lines" are the non-blank lines the solution adds or changes; no level may have more
than 250. Up to image gt22 the starter of level 3 gave the CRC only and took 360 lines:
SipHash and the ratchet are the work of level 1.

Level 1 has no power cut and no used journals; the suite runs its first area and the
run judges eight checks. Levels 2 and 3 are judged alike, by all eleven.
`level2.c` contains the solution of level 1: hand it out afterwards. Level 3 is for a group
that takes the packet and the journal in one session, without levels 1 and 2.
`tests/test_levels.py` keeps the line counts and the solutions right.
