# rep2: is it the number of RunFor commands? (written before the first run, 31 Dec 21:05)

`rep1`, experiment 4: two bare machines on a UART hub; 500 RunFor of 1 ms: 3 of 24 runs differ from the
majority; one RunFor of 0.5 s: 0 of 24. That difference is chance in one of nine cases (Fisher, one-sided,
p = 0.117), so the report's "proven" is not earned. Same script, 150 runs an arm:

- if the boundaries do it: 500 steps about 19 of 150 (8 to 40 fits the interval of rep1), one step 0 of 150;
- if it is the load alone: the two arms do not differ (p > 0.05) and the second is not 0.

Decision: ten marks a run stay in the kit in both cases (the first: about 0.25 % a run). In the first case the
gate's item (m) may name the step loop as the cause and SkyPatch's step loop gets fewer, longer steps.
