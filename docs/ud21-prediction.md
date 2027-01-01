# ud21 prediction (written before the step 1d comparison)

The host suite's rangefinder boundary checks now fly one second of prediction at
rest with the value every 20th step, beside the same second without a value.
The native flights are not changed by this; only the host suite's `native-tests`
outcome can move a row's EXPECTED line.

## New level 3 rows

Three wrong filters are added, each failing only its own check in the host suite
and nothing in the flights (a range of 49, 50 or 4000 mm does not occur in the
native flights' valid rangefinder samples, which are rounded from 50 to 4000 mm
and drawn with 10 mm noise):

- `range_49_used: always=native-tests sometimes=- class=host-only note=a flight cannot tell 1 mm`
- `range_50_ignored: always=native-tests sometimes=- class=host-only note=a flight cannot tell 1 mm`
- `range_4000_ignored: always=native-tests sometimes=- class=host-only note=a flight cannot tell 1 mm`

The existing `range_4001_used` and `range_invalid_used` keep their lines. Each
of the five wrong values is predicted red at ten suite seeds (1 to 10), each on
the line of its own name; `range_invalid_used` also fails the 4001 line because
its condition accepts every value above 50 mm, 4001 included.

## No existing row changes

Every existing level 3 row is predicted to keep its EXPECTED line. The new
`est_range` still passes the reference and the accepted complementary filter
(`accepted_complementary`, shared by all levels). The right designs of step 1c
(zero first covariance, first covariance 1, 1, a complementary filter with a
fixed 0.2 gain a sample) are host-suite-only test rows of tools/study/tests, not
EXPECTED rows; they are predicted green on the host suite at every seed tried.