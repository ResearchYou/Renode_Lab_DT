"""The host twin has no watchpoints, so its runs carry no record of the journal writes.

tests/test_journal_writes.py takes this away again and judges with the graded default."""

import os

os.environ["COUNT_JOURNAL_WRITES"] = "0"
