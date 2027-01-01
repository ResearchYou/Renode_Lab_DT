# For the next image (after `bn10`)

From level 1's round of 1 January 2027 on `bn10`: six sessions, all passed, five at the first run, no hint. None of this is wrong in
`bn10`; it waits for an image that has another reason too.

1. Statement, the application section: "A broadcast request is a request to address 255" reads as if it had to be answered, and R8
   says it draws nothing. Put "and is ignored (R8)" into that sentence. Two of six stopped there.
2. `tk_outbox_get` in `turnkeeper.h`: say that it takes the oldest report out of the queue. Two of six read `tk_io.c` to find out.
3. `tk_next_address` and `tk_slot_us` stand in level 1's header and belong to level 2: say so beside them, or leave them out there.
4. Glossary: MS/TP, BACnet, CRC and "reflected polynomial" at their first use, and the loop of a reflected CRC once as an example. One
   reader had never met a CRC, three name the polynomial.
5. Statement: a frame for us carries at most 16 data bytes; a longer one is counted through and not delivered. One reader found that
   only in the host test.
