# For the image after bms18

1. `loop_late` begins at 21.3 s and is stopped at 83 to 86 % of the plan. A machine a little faster would let it reach the end, and then it
   passes: the contract asks for a stop before 85 %. Begin it at about 14 s. Since labkit 1.17.0 a loop from the third slice on
   (8.2 s) is told from a busy grading machine.
2. labkit 1.17.0 (`bms18` is on 1.14.0): `labkit.results.build_errors` for a build with several errors, and the sentence of a run stopped
   before its first mark names both causes.
3. Printed-plan programs in pairs, and the width of every fault's draw against what its check allows (rules 10d and 10e of
   `SCENARIO_CONTRACT.md`); no level of VoltChain has been asked yet.
