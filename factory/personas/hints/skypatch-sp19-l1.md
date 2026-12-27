# Hint ladder: SkyPatch, level 1

Converted from `docs/hints.md` at 1dab6759 (the same texts, one heading per hint).

## Hint 1: Nothing happens: no GET in the report

`handle_offer` is empty. Refuse first (code 3, then code 2), then erase the
slot with `app_flash_erase_slot`, record image id and progress 0 with `app_state_record`, fill `sess`, and send
the first GET. For the fields you do not mean to change pass what `g_boot_state` holds.

## Hint 2: The transfer stops after a few blocks

One answer is lost on purpose. In `ota_agent_poll` send the same GET
again when `RETRY_US` has passed since `last_tx_us` and `radio_tx_pending()` is false. `MAX_SILENT_REPEATS`
repeats without an answer end the session; the offer comes again.

## Hint 3: `resume-after-cut`: "went on at 0"

`sess` is RAM and is gone. `g_boot_state.ota_image_id` and
`ota_progress` come from the journal. If they belong to the offered image, start there and do **not** erase.
Write the block first, then its progress: in the other order a cut leaves a hole that the journal calls full.

## Hint 4: The same block arrives twice

Your repeat and the answer crossed. Take only the block whose image id and
offset are the ones you are waiting for, and drop the rest without an answer.

## Hint 5: `forged-rejected`: station B never gets the genuine image

After a refusal the journal still says that every
byte is there, so the next offer "resumes" at the end. Record progress 0 together with the refusal.

## Hint 6: `commit-cut`: station C boots v1 after the cut

RESULT code 0 left before the trial record. Record first,
answer second, reset third. And do not reset before the frame has left: `radio_last_sent_us` must be at or
after the time you queued it.

## Hint 7: `rollback`: station B does not come back

While the crashing image is on trial the gateway offers the good
v2 again, for the slot it lies in. If you take that offer you erase the way back. See rule 1 for when to stay still.

## Hint 8: `truncated-rejected`: code 0 for the cut image

What is missing at its end is 0xFF, like erased flash, so hash and signature
are right. Only the size in the header (`sp_header_parse`) against the size in the offer shows it.

## Hint 9: `downgrade-rejected`: "downloaded the old v1"

The counter is in the OFFER. Compare it with
`g_boot_state.security_counter` before the first GET, with "lower than", not "lower or equal".
