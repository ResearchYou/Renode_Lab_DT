# CargoLog build step 2, first half: what the accepted designs chose

**Changed by cl08** ([SPEC-DELTA-cl08.md](SPEC-DELTA-cl08.md)): the second and fourth rows below are judged now where a page is
cut behind its CRC, and the five designs were corrected.

No difference from the spec. SPEC section 7, "The corners of the pure functions", leaves choices open; the five accepted
designs in `tests/data/pure/right_*.c` take different ones, so that the suite would show it if it judged a choice:

| Not judged | Designs |
|---|---|
| numbers 2^31 or more apart, equal numbers | `right_c_masks` takes the sign of the 32-bit distance, the others compare plainly; the suite never asks such a pair |
| what `cl_check` asks of bytes 202..247 and of bits 12..15 of the code word | `right_d_crc_gate` asks nothing, as the model; the other four call such a page `CL_BAD` |
| whether `cl_correct` repairs a flipped check bit | `right_e_own` reports it and leaves it; the others repair it |
| what `cl_correct` says of two flips | `right_d_crc_gate` never looks at the overall parity and leaves them to the CRC; the others return `CL_BROKEN` |
