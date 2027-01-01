# Journal of Cristian Neagu

## Block 1, start (~min 0)
Sat down, skimmed problem.md and stubs. Copied the reflected CRC pseudocode straight from the statement into tk_frame.c, wrote the parser/build and a simple node with two worker threads for slow reads. Source: problem.md frame format and CRC snippet. Result: wrote too many lines at once (293), harness wouldn't even run check until I reverted the node and shrank the codec. Codec tests: 18/18 passed. Node is back as a stub for now.
Feeling: confidence 3/5, frustration 3/5. Annoying that there's no "run anyway" and I burned time rewriting. Next block: write the node compactly.
BLOCK DONE

## Block 2, run 1 (~min 24)
Doing: wrote the node compactly (token handler sends one deferred/report then token, poll reply, request reply, slow points postponed with two reader threads). Expect build ok, maybe some timing or outbox checks red.
Result: 16/16 checks green, 38/38 points, all on the first run. Feeling: confidence 5/5, frustration 1/5. Only annoyance was the block line budget blocking check earlier.
Next: done.
BLOCK DONE

