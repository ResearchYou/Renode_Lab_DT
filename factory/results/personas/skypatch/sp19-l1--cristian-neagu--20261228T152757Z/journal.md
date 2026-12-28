# Journal of Cristian Neagu

## Block 1, start (~min 0)
Read problem.md, the headers and the given main/health. Doing: implemented offer handling and helpers in ota_agent.c — wrong slot -> RESULT 3, downgrade -> RESULT 2 no GET, resume from journal progress if same image id, erase slot only for new image, send GET. Haven't done session_complete, handle_data or poll yet.
Expect: doesn't compile-run yet; stubs still compile. Feeling: confidence 2/5, tired but the frame layout is clear from the header. Next: fill DATA handling, verification/commit and retry/reset logic.
## Block 2, run 1 (~min 38)
Doing: filled handle_data (write block, record progress, header-size check -> code 4, next GET), session_complete (verify, commit trial record before RESULT 0, reset flag) and poll (retry GET after timeout, reset 50 ms after RESULT). Source: problem.md rules 4-7 and headers.
Expect: build maybe compiles; first run hopefully some checks green but likely bugs.
Result: all 14 checks green, 22/22 points, full pass on first run (seed 758811717). Station A resumed at 17632; station C booted v2 trial after cut; B rolled back from crashing v2 after 3 attempts; airtime well under limits.
Feeling: confidence 5/5, surprised it was clean first try — the header made the frame format and journal fields pretty obvious.
Next: done.
BLOCK DONE

