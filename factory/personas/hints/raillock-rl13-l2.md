# Level 2 hints, from where to start to the last detail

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
