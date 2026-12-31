# CargoLog level 2: hints, from orientation to the last detail

## Hint 1: where to start
The starter is a working level 1 solution; `answers` is red because a write is answered `full` once every page has been used. All the work is in `src/cl_ftl.c`: choose a sector to empty (the victim), copy its live pages elsewhere, erase it and use it again. The pure functions stay as they are.

## Hint 2: when to collect, and which sector
Collect in `cl_write`, before you need the room. Take the good sector with the fewest live pages, never the one you are writing into. Count spare sectors: good sectors with no live page. Keep more than one, because a cut inside a collection uses up room; four are enough.

## Hint 3: answered full in the second half of the run
`answers` is red late in the run. After a cut a half-filled sector counts as used, and a sector that went bad is gone for good. Work out your spare again in `cl_start`, and collect until the number is right, not once per write.

## Hint 4: a page is lost or old after a cut in a collection
`durable`, `torn` or `image` is red. Program the copies first and erase the victim last, so that at every moment one good copy of each page is on the chip. Copy only live pages: an old copy with a new sequence number would win over the newest data.

## Hint 5: after a cut inside an erase
`program-once` or `stored` is red. A sector whose erase was cut holds pages that are neither blank nor decodable. It is not erased: erase it again before you use it. Blank means that all 256 bytes are `FF`.

## Hint 6: a sector went bad
`retire` is red. After every program and every erase read the status once more when it is no longer busy: bit 2 says that it failed. Then program the mark (page 0 of that sector, all `FF` but byte 255 = `00`), write your data somewhere else, and answer only after that. Never program or erase that sector again.

## Hint 7: pages in a sector that went bad
`durable` or `correct` is red after a sector was marked. Its other pages can still be read and the depot reads them too. `cl_start` has to look at marked sectors as well; only programs and erases are forbidden there.

## Hint 8: two flips
Only `double` is red. When the newest copy has two flipped bits the answer is `damaged`: do not hand out its bytes, and do not fall back to an older copy or answer `empty`. A collection that meets such a page must neither lose it nor make it look good.

## Hint 9: too many erases, or too slow
`erases` or `answer-time` is red. Erase a sector only when you need it, and choose the victim with the fewest live pages. One request may wait for a few programs and one or two erases, not for a whole round over the chip: read the status instead of sleeping the longest time.
