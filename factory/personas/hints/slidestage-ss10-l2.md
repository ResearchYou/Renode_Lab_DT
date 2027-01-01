# SlideStage level 2: hints, from orientation to the last detail

## Hint 1: where to start
The starter carries out level 1 on x. Give every state of the motion two entries, one an axis, first (position, direction, time of the last pulse). Then the order that builds on itself: homing, moves on y, the line move, the stop, the slip last, because it needs the same braking as the stop. The first request of every run is a homing.

## Hint 2: homing
`home` is red. Three drives an axis: fast (at least 250 steps/s, with a ramp) towards the switch until it closes, then brake; slowly back until it is open and 15 steps more; at most 115 steps/s in again until it closes. That place is zero. Read the switch a whole step period after a pulse and its bounce of 2 ms is over.

## Hint 3: closed for 5 ms
`home` is still red and names the time before the answer. After the last step wait until the switch has been closed for 5 ms without a break; start again whenever you read it open. Only then set the position to 0 and go on to the other axis, and answer once, after both.

## Hint 4: two axes on one line
`path` is red, or an axis comes in late. Do not start two timers. Make the shape and the intervals for the axis with more steps, and let the other step along when its share is due: add its number of steps to a sum at every step, and when twice the sum reaches the longer number, step and subtract the longer number (Bresenham). Both axes then start and end together.

## Hint 5: a stop request
`stop` is red. Ask `ss_bench_take_stop` at every step. Braking from step k of the ramp takes k steps, from the top the whole ramp: replace what is left of the move by that many steps down. A stop on the way down changes nothing. Do not switch ENABLE off to stop: that loses a step (`back=1`). Answer `done` with the position you really reached.

## Hint 6: noticing the slip
`slip` is red. The mark closes at step 578. At every step on x compare the pin with what your count says (`count >= 578` means closed). When they disagree, brake as for a stop and answer `fault`. During a homing the comparison means nothing: leave it out.

## Hint 7: the position after a slip
`reported` or `slip` is red with a position that is off by 4 to 8 steps. The belt moved, so your count is wrong and the mark is right: it still closes while you brake. At that edge the stage stands at step 578; set your count to it and go on counting.

## Hint 8: after the slip
`position` is red in the moves that follow. The next request is a homing: it must work from any place, also with the switch closed at the start, and set both positions to 0.

## Hint 9: small moves on y, deadlines and pauses
`deadline` or `pause` is red on the small moves of y. Keep the direction and the time of the last pulse for each axis, also for the pulses made during homing, and wait only for the axis that turns round, only for what is left of the 20 ms.

## Hint 10: the processor has to sleep
`idle` is red. A loop that reads the home switch or the clock until something changes keeps the processor awake. Read the switch once a step, after the pulse, and for the 5 ms of a closed switch sleep 500 us between two readings (`k_usleep`). `k_yield` and `k_busy_wait` do not sleep.
