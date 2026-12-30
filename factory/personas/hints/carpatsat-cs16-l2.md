# Hints for CarpatSat level 2

(docs/hints-l2.md of carpatsat/scenario a86e039c.)


Read one hint at a time and try again before the next.

The level 1 modules are already solved. Work on `planner.c`, `record.c` and `fault.c`.

## Hint 1: where to start
Read the contracts in `firmware/src/planner.c`, `record.c` and `fault.c` and the level 2 sections of the statement. Run the host suite first: its failing cases name the call, the expected values and the raw values it got. Keep the level 1 modules unchanged.

## Hint 2: planner units
`in->soc` is reported charge in 0.5 % units (92 is 46.0 %), `in->eclipse_entry_ds` is 0.1 s units and one bench second is 110 s of orbit. The battery is 7.6 to 8.4 Wh and the array is 4.2 to 4.8 W in sun; the loads are base 0.90, ADCS 0.70, heater 0.70 and payload 4.00 W, each +-4 %, with a gauge error of +-1 point.

## Hint 3: choosing a reserve
The floor is 46.0 % true charge after the first NOMINAL; the check accepts 44.0 %, 2 points lower for the 1-point gauge bias and the 0.5-point report step. One eclipse in NOMINAL costs up to 14.4 points. A prediction from `eclipse_entry_ds` (the seconds of sun left) can be made with the payload off from now on, and then a reserve from 8 to 24 points above floor plus one eclipse passes (the reference uses 20), or with the payload running until the eclipse, and then 4 to 20 points pass. A fixed threshold with hysteresis passes with 2 to 10 points. A reserve below these ranges can end under the 44.0 % check floor and one above them below the 30 % share limit, so do not squeeze it.

## Hint 4: planner hysteresis and sun
`p->on` holds your last decision across calls. The payload is allowed only in sun (`in->sun`). Use a higher charge to turn on than to keep on, so a charge sitting near a threshold does not chatter; keep the off threshold above the floor plus the next eclipse.

## Hint 5: payload yield
R12 needs at least 30.0 % of the best schedule's payload time for the drawn orbit. Turn the payload on as early as the charge safely allows and keep it on through the sun while it stays above your off threshold. Turning off for every small dip costs yield.

## Hint 6: the two record copies
`record_store` is called by the given `main.c` before the packet that shows the state leaves. Write both copy A and copy B with the same state and generation before returning. Each copy is `struct obc_record`: generation starts at 1 and counts up on every store, reserved is 0, and crc is `crc32` of the first 12 bytes.

## Hint 7: loading the record
`record_load` reads both copies and checks each CRC. If neither is valid, return false (first boot). Otherwise choose the valid copy with the higher generation, or copy A when both have equal generation, copy it into the result and return true. One flipped bit in one copy must lose nothing.

## Hint 8: sequence count across a cut
The record also holds the next sequence count, and it must be written before the packet carrying that count leaves. At a cut the count may skip one packet and must never repeat, so a reader that loses the record repeats a count and fails R2. The cut replay 2.5 s after power must be refused with code 4.

## Hint 9: latch-up and transients
Three consecutive EPS reports (`in->eps_new`) with `in->payload_w10` strictly greater than 40 (above 4.0 W; the payload is 4.00 W and a latch-up 6.4 W) are a latch-up: keep the payload off for at least 2000 ms. Two reports of 4.5 W (inrush) and 4.0 W reports are normal; keep the high count at 0 for 4.0 W and reset it on any report at or below 4.0 W. After the off time, let the payload return when the planner allows it.

## Hint 10: ADCS silence
A rate report (`in->rate_new`) records that the ADCS has been heard and when. A 400 ms gap is normal. When its switch bit 0 is on and no rate report arrived for 500 ms, set the ADCS off for 1000 ms, then allow it again; the board answers again after 0.45 s. Do not switch it off before a report has ever arrived.

## Hint 11: the last obstacles
The judge asks for the payload to come back only when 84 % or more is reported in sun and NOMINAL for 5 s, so do not wait forever after a latch-up. Check your planner on both states of `p->on`, your record after flipping a bit in copy A and in copy B, and your fault module at the 4.0 W and 4.5 W transients before the bench run.
