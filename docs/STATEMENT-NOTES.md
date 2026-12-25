# Notes for the writer of the statement

What a correct computer does where `SPEC.md` is silent. The judge (`trusted/tools/check_run.py`)
depends on each of these, so the statement has to say it. This is a list, not the statement.

## Packets and commands

- The first packet after the first boot carries the configured sequence count + 1
  (`mram_config()->last_seq` is the count of the last packet already sent). R2 enforces it.
- SET_MODE is accepted only as DETUMBLE (`arg` = 1), in SAFE, at a reported charge of 55.0 % or
  more. Any other SET_MODE is answered 6 ("refused in this state").
- Opcode 2 is answered 0 and does nothing.
- Codes 5 and 6 both use the counter: an authentic command with a fresh counter is spent, whatever
  the answer. The last accepted counter in housekeeping shows it.

## Rules of the given files that a changed driver or main loop must keep

- An even number of standard CAN filters. An unused half of a filter bank of `CAN.LabSTMCAN` takes
  every frame.
- At least 2 ms between the frames of one packet: the receive FIFO of a node holds three frames and
  the bus model has no bit time.
