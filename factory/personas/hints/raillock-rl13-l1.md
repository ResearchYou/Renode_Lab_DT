# Level 1 hints, from where to start to the last detail

## Hint 1: where to start
While `src/raillock.c` answers nothing, the bench gives up after three requests, and every check of the run except `run-completes` is red. Write the four functions of `src/rl_pure.c` first; `bash firmware/tests/run.sh` checks them in seconds. Then write `rl_scan` as one look: read the time, all circuits, all detections and the open request once, decide everything from that picture, write the outputs, sleep 10 ms. An answer alone is a good first step: refuse or accept, and see `lock` move.

## Hint 2: what a route remembers
Keep one small record for each of the eight routes: is it set, which request set it, since when its point is driven, has its train been in the first and in the second section. Everything else can be worked out again at every look from these records and the inputs: which point is driven, which signal is green, which panel bits are on. An output that is worked out anew cannot be forgotten.

## Hint 3: accepted although it was not free
`lock` and `answers` are red together and say `was accepted, expected refused`. Two different questions have to be asked at every set request (R4). Does a set route hold one of the two sections? The circuits do not tell, because its train may not be there yet. Is one of the two sections occupied? The set routes do not tell, because a standing train has no route. Accept only when both answers are no.

## Hint 4: the drive that never stops
`points` says `drive stayed on ... after detection`. The detection input for the needed position ends the drive, within 100 ms (R2). If the run also stops at its 120 s cap and a train does not arrive, the point went the other way: compare the direction you write with what `rl_points_need` says. 1 is normal, 2 is reverse, but the direction output is 0 for normal and 1 for reverse.

## Hint 5: a green that came too early
`aspect` says `was green ... without P1 detected normal`, and `safety` shows a derailment. Accepting a route does not make it safe to enter. Green needs all three at this look: the route is set, its point is detected in the needed position, both its sections are free (R3). `rl_aspect` answers the last two. A fixed wait after the drive is no proof: the point takes 1.5 to 3 s, and sometimes it does not arrive.

## Hint 6: a green that stays
Only `aspect` is red and says `stayed green until ... after its condition failed`. The train occupies the first section of its route: from then on the signal is red, and it stays red until the route is released, also when the section reads free again. So "the train has passed the signal" is one of the things a route remembers.

## Hint 7: the point that never arrives
`answers` says `point detection failed, no failed answer came`. 6.0 to 6.1 s after the drive was turned on without detection, answer that request with `RL_FAILED`, turn the drive off and give the route back: its sections, its panel bits, everything (R1). If `release` says `was still locked` and a later request `could be granted but was refused`, the answer came but the route was kept.

## Hint 8: when a route is over
`release` is red. `was released early` means you gave back the first section when the train left it; at level 1 both sections go together. `cleared ... while its train still holds it` means a timer decided. `was still locked` means nobody did. The route is over when its train has been in the last section and that section is free again (R5). Both conditions are needed: the last section is free before the train comes, too.
