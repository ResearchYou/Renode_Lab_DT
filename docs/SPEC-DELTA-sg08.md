# SPEC against what build step 3 found

1. **Level 2's starter is not the level 1 reference.** From that one level 2 is 30 typed lines; SPEC section 1 wants at
   least 60, or stubs only, and from the stubs it is 254 (`tests/typed_lines.py firmware reference/firmware-l2`), over the
   limit of 250. Decided in review: the starter is a right level 1 server that waits in its sends and has no queue. Level 2
   is 66 typed lines from it, and they are the lesson ([REFERENCE.md](REFERENCE.md)).
2. **Typed lines.** Level 1 is 231 (guess 217), level 2 is 66 from its starter.
3. **A 14-byte frame never reaches the switch.** Renode's `s/ethernet` drops it (`Insufficient data to create an
   ethernet frame, expected 18 bytes but got 14 bytes`, `sg08-p6`, row raw4).
4. **A TCP header with data offset 15 in a 60-byte frame ends Renode** (`PacketConstraintException ... TcpPacket`). The
   grader already lays it to the firmware: FAIL `run-completes` with that line.
