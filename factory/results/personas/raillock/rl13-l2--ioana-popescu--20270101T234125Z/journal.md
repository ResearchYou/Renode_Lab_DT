# Journal of Ioana Popescu

## Block 1 (~min 0-20)
Read problem.md once. The starter is level 1 with TODO(level 2) marks. I think I need: a per-section 1 s free timer (free from boot counts from 0), release each route section only after its train was seen there, the circuit stayed free 1 s and the next section is occupied (or it is the last), and cancel: always accept; with nobody in the approach give the route back, with a train in the approach keep a CANCELLING lock for 8 s, then give back, unless the train enters the route and the lock stops counting. I rewrote raillock.c with a debounced `free` mask for requests/release and raw `free_now` for aspect/drive/approach. Expect release, debounce, cancel to improve; I am a bit nervous about the release conditions.
Next: run check/twin to see.

## Block 1, run 1 (~min 37, typing 46 lines)
Ran run-twin. Result: all 13 checks passed, 30/30. I was honestly surprised the release and cancel changes worked on the first try; the 1 s timer and the CANCELLING state did what the problem described.
Feeling: relief, confidence 4/5, a little tired because I typed a bit more than the pace.
Next: nothing, the session passed. Maybe review the code for the exam.

BLOCK DONE

