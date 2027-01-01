# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the whole statement once, then looked at cl_ftl.c and cl_flash.c. I understand the starter: it writes out of place, keeps a map in RAM, rebuilds it at mount, and has TODO(level 2) marks for collection and erase.

Run 1 (starter): 28/33. `answers` red ("write 433 of page 43: answered full") and `double` red ("read 525 of page 6: wrong data after two flips"). Everything else green. So the starter works until it fills the chip; I need to reuse erased space. Feeling: nervous 2/5, confidence 2/5. The code word and CRC are already written and pass their tests, I should not touch cl_pure.c.

Plan: track blank pages per sector, retire marked/failed sectors, erase stale sectors when no blank page, and collect a victim sector when there is no sector with zero live pages. Need a spare destination for collection and handle cuts. Starting with new state and mount.

Did: replaced the old sector arrays with `blank_mask[16]` (bit per blank physical page) and `live[16]`; changed `retire` to refuse to mark twice and clear blanks; rewrote `mount` to record blank pages, read the mark, decode every page into the map, count live pages and set `seq = top + 1`. Added `blank_total`. I have not yet replaced the old `take`/`alloc_page`/`cl_write` so the file will not build until next block. 22 lines typed.
Feeling: calm 3/5. Next: erase/collection helpers, then the write path.

## Block 2 (~min 20-40)
Did: removed the old `is_free`/`take`; added `find_blank(excl)` (finds a blank physical page, skipping a sector and marked sectors), `erase_sector` (erases then retires on fail bit, sets all 16 blank bits on success), and `erase_stale` (erases the unmarked sector with zero live pages and most non-blank pages, to gain the most room per erase). Still need collection and the new write path; the file does not build yet. 25 lines typed.
Feeling: okay 3/5, a bit worried about cut handling in collection. Next: write the victim collection and `ensure_room`.

## Block 3 (~min 40-69)
Did: added `copy_live(l, v)`: reads the old copy into `tmp_buf`, asks `cl_check` (this repairs one flip in `tmp_buf`), then finds a blank page outside the victim; if decodable it packs the data with a fresh sequence number, otherwise it copies the raw page (so a two-flip page stays damaged, not silently "fixed"); on success updates `loc`, `seqs` and the live counts; on a failed program retires the destination sector and retries. Added `collect(v)`: copies every live page of v, then erases v (retiring it and returning true if the erase fails), and marks all 16 pages blank on success.
Typing: 36 lines this block (28.8 min). Feeling: tired 2/5 but the copy logic is clear. Next: `ensure_room` and rewrite `cl_write`.

## Block 4 (~min 69-89)
Did: added `ensure_room`: while fewer than 16 blank pages remain, first erase a stale zero-live sector (`erase_stale`), otherwise pick the victim with the most stale pages whose live count fits in the blanks outside it and `collect` it; stop if no progress, then the caller only needs one blank page. Replaced old `alloc_page` with a simple `find_blank(-1)` and clear its bit. Still need to rewrite `cl_write` (it still mentions removed `order`). 25 lines this block.
Feeling: 3/5, worried `ensure_room` may loop or miss a case after a cut; will test soon. Next: new `cl_write`, then build and run.

## Block 5, before run 2 (~min 89)
Did: rewrote `cl_write` to call `ensure_room`, take a blank page, pack with the next sequence, program, and retire+retry on fail bit; removed the old `order` reference. Added a check in `cl_read` that the decoded page number matches the requested one. Only 6 new lines. Expect: build passes, `answers` green, `double` likely green; tests on cuts/collection may reveal bugs.
Feeling: anxious 2/5. Running now.

## Block 5, after run 2 (~min 93)
Result: run 2 passed 33/33, all 16 checks green, including `answers` and `double`. I did not expect it to pass on the first complete build — I was sure some cut inside collection would break `durable` or `image`. The log shows rejects were still under the limits (`erases` and `answer-time` green), and the two failures from the starter are fixed.
Feeling: relieved 5/5, a little proud 4/5 confidence. The design with a blank-page reserve, erasing stale sectors with no live pages first, and copying live pages with corrected data and a new sequence number worked. I still wonder whether another seed could hit a harder cut timing, but this run is a full pass.
End of block.

