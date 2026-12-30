# lk05 prediction (MeterLink grader: suite, grade, checks), written before any pod

Written before the first lk05 pod. Predictions for P1..P6 (run ids `lk05-p1` .. `lk05-p6`, or
whatever ids the first upload gets if quota cancels an upload; only containers that started count).

Known before the run: the smoke codec passes the five SPEC 7 examples and the plain smoke policy
passes every check at both levels on seeds 1..10 and 50001..50003 (lk02/lk04). `WRONG_ACK_NO_MOD`
breaks `ml_acked` only when the modulo-8 wrap matters; at level 1 the smoke sends one frame at a
time, so its acknowledgements never wrap and the simulated flight should still be green (the
`host-tests` check stays red). `stop_and_wait` at level 2 is the lk02 calibration: it fails
`window-used` and no other check. A 3 s wall limit on P1 cuts Renode during the 7.9 s plan, so
`labkit.completion` must call it a platform void.

| Pod | Participant / level / env | Predicted exit | Predicted verdict | Predicted failed check ids |
|---|---|---:|---|---|
| P1 | smoke codec + smoke policy, level 1, `ML_SEED=1` | 0 | pass | none |
| P2 | same, level 2, `ML_SEED=1` | 0 | pass | none |
| P3 | the `firmware/src` stubs, level 1, `ML_SEED=1` | 1 | fail | `host-tests` (`build` passes; every simulation check not run) |
| P4a | smoke with `WRONG_ACK_NO_MOD`, level 1, `ML_SEED=1` | 1 | fail | `host-tests` (no simulation, checks not run) |
| P4b | same, `ML_RUN_ANYWAY=1` | 1 | fail | `host-tests`; simulation flies and its checks pass |
| P5 | smoke with `stop_and_wait`, level 2, `ML_SEED=1` | 1 | fail | `window-used` only |
| P6 | P1 with `ML_WALL_LIMIT_S=3` | 3 | void | none (every check not judged, void reason is the wall clock limit) |

Also predicted: the `Sandbox` works in the base image (root in the container, uid 61234 available,
`/run` writable), so the build and host suite run as uid 61234; the pod's `ML_SEED=1` plans equal
lk02's `l1s1-plain` and `l2s1-plain` `plan.txt` byte for byte; the reader logs should match lk02
byte for byte (or differ only in timestamps by at most a few microseconds if this build shifts
them).