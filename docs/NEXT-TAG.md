# Before the image after ud20 flies

ud21 and ud22 did everything the rounds of `ud20` asked for. Two items of the labkit 1.15.0 brief (`w379`) are left:

1. A program that plays the printed plan (contract, rule 10d). The take-off, the step at 8 s, the gust, the drop and the battery sag
   come at printed times; the faults do not. Does a control step that acts on the clock pass with weaker feedback? Level 2's
   `redteam_clock_pilot` knows the printed windows of the faults and passes 0 of 1000 native evaluations.
2. A row `does_nothing` at each level: which checks pass although their situation never came up (`results.not_shown`)?
