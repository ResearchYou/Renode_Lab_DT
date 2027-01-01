# Level 1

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

# Level 2

## Hint 1: where to start
The starter is a working level 1. It fails at the first cancel: `cancel request 4 (route 5) ... was answered refused`. Every cancel is accepted, also for a route that is not set (R7). Begin with the cancel without a train in the approach: signal red, drive off, both bits cleared, all in the same look. With that the run gets past 9 s and the checks that were "not shown" begin to speak.

## Hint 2: a cancel that only answers
`cancel` is red together with `release` and a later request `could be granted but was refused`. An accepted cancel must do two things within 100 ms: turn the signal red and, with nobody in the approach section, give both sections back. If `aspect` is red too, the signal was forgotten; if only the bits are late, the route was.

## Hint 3: the train that cannot stop any more
`cancel` says `was released at ... 3994 us later, lock 8000000`, and `lock` shows the next route accepted. A train stands or runs in the approach section: it may already be too close to stop. The signal turns red at once, but the route keeps both its sections for 8 s from the cancel (R7). Look at the approach circuit in the look that sees the cancel. The lock may end from 8.0 to 8.5 s after the cancel: aim at the middle.

## Hint 4: after the lock
Two things can happen during the 8 s. The train stops at the red signal: then the route is given back when the time is over, and if you forget that, `cancel` says `was still on the panel`. Or the train runs past the red signal into the route: then the 8 s count no more, and the sections are given back behind it as for any other train. Ask at the end of the lock whether the first section was occupied since the cancel.

## Hint 5: release section by section
`release` says that T1 or T2 `was still locked` and a later request `could be granted but was refused`. Each section has its own release now (R6). Route 1 gives back T1 while its train stands in M. So a route holds a set of sections, not a yes or no, and it is over when the set is empty.

## Hint 6: free for 1 s, without a break
`debounce` says `was cleared ... during a flicker under a train`. Keep for every circuit the time since when it has read free without a break, and forget that time when it reads occupied. A section counts as free when that is at least 1 s ago. `free_since` must start anew after every occupied reading: 1 s after the first free reading is not the same and fails as well.

## Hint 7: free for 1 s and still not free
The flicker of up to 2 s comes while the train has not reached the next section. It is longer than the 1 s, so the time alone releases under the train: `debounce`, `lock` and `safety` are red. The next circuit tells: release the first section only when the next section of the route reads occupied. The last section has no next one; there the 1 s is enough.

## Hint 8: which question uses which reading
Two readings of a circuit are in play. Release and the answer to a set request use "free for 1 s without a break". The signal, the drive and the look at the approach use what the circuit reads now. If `lock` is red at a request shortly after a train left, the answer used the reading of now. If a signal turns green late, it used the 1 s.

## Hint 9: detection lost under a green signal
`aspect` says `stayed green ... after its condition failed` although no train passed: a point lost its detection (`PDROP` in `rail.log`). The signal turns red within 100 ms and comes back within 1 s after detection returns, unless the train has passed. The route does not fail and the point is not driven again: if `points` says it was driven while the section held a train, the lost detection started a second drive. The 6 s belong to the first wait only.
