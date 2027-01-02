# For the next image (after `gt28`)

Done in gt29 (all seven; item 3 asks for about a minute and a half now, not four). Kept for the record of why.

From level 1's round of 1 January 2027 on `gt28`: six sessions, all passed at the first run, one hint, the host checks failed first
in five. None of this is wrong in `gt28`; it waits for an image that has another reason too.

1. Statement: the bullet "reject malformed headers and epochs above 1,000,000" stands under `build_with_epoch_key`, which returns
   nothing. It belongs to `ghost_verify_payload`. At level 1, say there that the flags may be 0 or `GHOST_FLAG_DISTRESS` only.
2. SipHash: the statement says "canonical SipHash-2-4" and gives checkpoints, but neither the round (its rotations) nor which key word
   goes into which of the four state words. Three of six lost 10 to 15 minutes there, and what they practised was finding the paper.
   Write both out. Say that a length that is a multiple of 8 still gets its own last word.
3. Say that Run takes about four minutes for 8 seconds of the twin, and print the result above the gateways' logs. Four of six name it.
4. Glossary: twin, Renode, Zephyr, MAC, ratchet; "domain-separated" is explained twice in different words.

From the rounds of levels 2 and 3 on `gt28`, the same day: twelve sessions, all passed at the first run, no hint.

5. `encode_record` fills bytes 0 to 35 and leaves the commit word 0xff. Eight of twelve wrote `raw + 36` to the flash as it was and got
   `commit=missing` on every record; 3 to 20 minutes each, found in the journal dump. That is no lesson about flash. Say it in the comment
   above the function, and in the TODO that calls it.
6. "Uncertain slot", "torn slot" and "torn body" are told apart only by the worked example with slot 101; all twelve name it. Define
   the three in one table and add an example in the middle of a page. "Resume epoch", "RAM epoch" and `lease_end` want a small time line.
7. Levels 2 and 3: the paragraph on how a run ends begins twice ("The simulation has to reach second 8").

# For the image after `gt29`

1. The processor budget is 2.7 times the dearest accepted run (44.5 s of 120 s; sector 1, level 2), the contract asks for three. Take
   18 processor seconds a virtual second instead of 15 (144 s) and say so in the statement. Not urgent: a node under load costs a factor
   of two at most, and 89 s still fit.
