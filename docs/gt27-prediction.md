# gt27b prediction (written before the statement edit)

Cut: remove the lease table, the journal pseudocode, the worked boot example
and the slot-101 worked example from levels 2 and 3; replace them with
requirements J1..Jn.

Rows of `tests/mutations/EXPECTED` expected to show up more often in a first
run after the cut (wrong rule a student is more likely to write without the
pseudocode/table):

- journal placement and rollover: `arch_rollover_wrong_page`,
  `arch_rollover_page_one`, `arch_erase_count_lost`, `arch_torn_ignored`
  (writing a record into a torn slot or over the wrong page);
- scanning/newest: `arch_newest_is_last`, `arch_scan_ignores_journal`;
- uncertainty: `arch_page_uncertain_ignored`,
  `arch_last_slot_uncertain_ignored`, `arch_always_skip`;
- commit order: `arch_commit_first`, `arch_commit_ignored`;
- lease arithmetic: `arch_lease_fifteen`, `arch_lease_seventeen`,
  `arch_double_reserve`, `arch_energy_one_short`, `arch_no_renewal`,
  `arch_skip_thirtyone`, `arch_crypto_ratchet_domain`.

Rules most likely to be misread:

1. The uncertainty boundary (slot after the newest committed record up to the
   first erased slot of its page; the last-slot case checks only slot 0 of
   the other page; a torn slot before the newest record does not count).
   The pseudocode and both worked examples currently settle this; the word
   table alone is denser, so `arch_last_slot_uncertain_ignored`,
   `arch_page_uncertain_ignored` and `arch_always_skip` are the likeliest.
2. Rollover target and erase count: the next record goes in the first erased
   slot after the newest record's slot, and only when its page has none does
   the other page get erased and its slot 0 used; the new record stores the
   incremented erase count. Likeliest wrong forms: writing at the end of the
   wrong page or into the 16-byte tail, or forgetting the erase count
   (`arch_rollover_wrong_page`, `arch_erase_count_lost`).

No prediction on the test counts or the hash of level 1: the cut is text only
at levels 2 and 3.