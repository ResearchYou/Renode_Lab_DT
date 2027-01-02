# Before the image after ud20 flies

ud21 and ud22 did everything the rounds of `ud20` asked for, and ud23 the two items left of the labkit 1.15.0 brief (`w379`).
One question it raised is open:

1. **A level 1 controller without an integral term passes** nearly every draw, if its constant feed-forward is near hover and
   it hides behind `__arm__` (`redteam/integral_by_clock`, [MEASUREMENTS](MEASUREMENTS.md), ud23). The drawn gust and drop
   times would not stop it. Decide whether the flights should ask for the integral (a wider draw of mass or battery voltage,
   or a tighter touchdown or hold limit), or whether the host suite alone is enough. A change of the draws or a limit needs a
   new matrix, and the red-team row and its test change with it.
