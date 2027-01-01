# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter first (`cl_flash.c`, `cl_ftl.c`, `main.c`), then skimmed `problem.md`. This is basically a flash translation layer with a Hamming(12,8)-style SECDED code word over each page — I have done CRC and ECC before on STM32, nothing scary. Zephyr devicetree/Kconfig is new to me but the given files already set up SPI, so I can ignore that for now.
Wrote the whole of `cl_pure.c`: bitwise CRC-32 (poly 0xEDB88320), `cl_code`/`cl_correct` with the non-power-of-two Hamming positions 3..1995, `cl_pack`, `cl_check`, `cl_newer` (signed difference for sequence wrap).
Expect: host sample tests green; sample E3/E5 cases should match (E3 code word `F1 65` = 0x65F1, E1 table values).
Tried to run `check` / `bash firmware/tests/run.sh` but the terminal in this session gave me "Permission denied: shell" for every command — I never got a terminal at all. Stuck point: I cannot compile or run the host tests or the twin from here, so I am reviewing by eye.
Feeling: confidence 3/5, frustration 3/5 — code seems right, not being able to run anything is annoying.
Next block: write the flash driver (status, write enable, program, erase with busy wait) and the FTL mount/write/read.

## Block 2 (~min 38)
Did: finished `cl_flash.c` with `05` status, `06` write enable, `02` page program and `20` sector erase, polling busy with `k_msleep(1)` and checking the fail bit. Wrote `cl_ftl.c`: `cl_start` reads all sector page 0s for marks, scans all 256 physical pages with `cl_check`, keeps a `used[]` map so no non-blank page is programmed again, and rebuilds `live[lpn]`/`live_seq[lpn]` by the depot's rule (highest sequence among decodable pages, marked sectors included). Write is out-of-place with a monotonically increasing sequence number; read goes through `cl_check` so one flipped bit is corrected.
Expect: all run checks green in principle — room is 224 good pages for 124 writes, no erase needed at level 1.
Result: still no terminal (Permission denied: shell), so I could not compile, run host tests or call `run-twin`. Reviewed by hand: Hamming positions 3..1995, syndrome/parity decoding, CRC, little-endian fields, SPI command frames.
Feeling: confidence 3/5, frustration 4/5 — trusting 300 lines to eyeball-only review is not how I work; in CubeIDE I would have had a breakpoint in `cl_start` by now.
Next: if terminal comes back run `check` then `run-twin`; otherwise re-audit edge cases (torn pages 202..249, mark handling).

## Block 3, start (~min 65)
The terminal works again. Ran `check`: all 25 sample host cases pass. Good.
Now running `run-twin` on the full driver + FTL.
Expect: build ok, host-tests green, run-completes/answers/stored/program-once/marks/durable/torn/correct/image green. Worst case something in cut/flip handling shows up in the report.

## Block 3, run 1 (~min 67)
Doing: first twin run on cl_pure + cl_flash + cl_ftl.
Expect: all checks pass.
Result: all green. `passed=1 score=24/24 checks=12/12`, host suite 235/235. R1..R9 and image/torn/correct all passed on the first twin run.
Feeling: confidence 5/5, satisfaction 5/5 — out-of-place log + Hamming code word is the obvious design for a raw flash recorder, and it held up. Zephyr was mostly hidden behind the given SPI frame code, so I learned only a little of it.
Next: write feedback.