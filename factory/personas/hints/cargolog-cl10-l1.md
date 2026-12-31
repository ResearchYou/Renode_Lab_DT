# CargoLog level 1: hints, from orientation to the last detail

## Hint 1: where to start
`host-tests` is red and nothing is simulated. Write the five functions of `src/cl_pure.c` first, in the order `cl_code`, `cl_pack`, `cl_correct`, `cl_check`, `cl_newer`; each uses the one before. `bash firmware/tests/run.sh` prints one line a case. Only then the driver, then `cl_start`, `cl_write` and `cl_read`.

## Hint 2: the code word
Cases named `code-...` fail. Walk over the 1984 bits of bytes 0..247 with a position counter that starts at 3 and skips the powers of two. XOR the positions of the bits that are 1: that is bits 0..10. Bit 11 makes the number of ones even, counted over the 1984 bits, bits 0..10 and itself. Bits 12..15 are always 1. Check with the table: bit 0 alone gives `F803`, bits 0 and 1 give `F006`.

## Hint 3: finding the flipped bit
Cases named `correct-...` or `check-one-...` fail. Compute the code word of the bytes as they stand and XOR it with the stored one. If the parity over everything stored, bit 11 included, is odd, one bit flipped, and the XOR of bits 0..10 is its position; a power of two (or 0) is a bit of the code word itself, any other up to 1995 the protected bit with that position; above that, more is wrong than one bit. If the parity is even and the XOR is not 0, two bits flipped. `cl_check` corrects first and only then reads the number, the sequence number and the CRC.

## Hint 4: the first request is never answered
`answers` says "request 1 was never answered" and all other run checks say "not reached". `cl_start` has to return: read the chip, fill your map, return. Then the bench offers requests.

## Hint 5: answered done, not on the chip
`stored` is red. A program needs `06` (write enable) in a frame of its own before it, exactly 260 bytes in one frame, and an address on a page boundary; the chip ignores anything else without a sign except in `chip.log`. The array changes when the busy bit goes back to 0, so wait for that before you answer.

## Hint 6: programmed although it was not blank, or on a marked sector
`program-once` or `marks` is red. Never program a page twice: write each new copy into the next blank page. Look at byte 255 of page 0 of every sector in `cl_start` and leave a marked sector out. After a cut take a page as blank only if all its 256 bytes are `FF`.

## Hint 7: reads after a cut
`durable`, `torn` or `image` is red. RAM is gone after a cut, so `cl_start` rebuilds the map: read all 256 pages, give each to `cl_check`, and for each page number keep the one with the highest sequence number (`cl_newer`). Go on counting from the highest number found, or the depot takes an old copy. A page that does not decode is no copy, but it is not blank either.

## Hint 8: one flip was not put right
Only `correct` is red. The page was right when you wrote it and a bit changed later. Correct it on every read, also in `cl_start`: a flip in the page number or the sequence number would otherwise hide the newest copy.
