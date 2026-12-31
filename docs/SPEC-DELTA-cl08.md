# cl08: a page cut behind its CRC

The bench cuts one program of every run after 249 bytes. The CRC (bytes 198..201) is then complete and matches; the high
byte of the code word reads `FF`. The depot asks the code word first, so 10 of 16 such pages do not decode. SPEC
section 7 called these pages "not judged", and the host suite never asked one.

All five designs of `tests/data/pure/right_*.c`, written from the rules alone, disagreed with the depot on some of them:

| Own condition | Designs | Effect |
|---|---|---|
| bytes 202..247 must be `FF` after the repair | a, b, c, e | loses a page the depot reads |
| the parity bit is never asked | d | keeps a page the depot does not read |

Such a firmware passes `host-tests` and then fails `image` in some seeds. A `cl_check` that asks the CRC first, played on the host
model over seeds 1 to 60: `image` red at 12 of 60 at level 1, 0 of 60 at level 2.

What changed:

- The statements give the depot's rule in its order and a worked example (E5, "cut late").
- The host suite has six cases more (235): `check-late-word`, `-filler`, `-two`, `-moved`, one of each kind after 249 bytes, and two of
  drawn lengths 202..249. The report names what the torn code word says.
- The five designs lost their own condition. Their old forms are `wrong_check_wants_ff_filler.c` and `wrong_check_forgets_parity.c`,
  beside `wrong_check_crc_first.c`: each fails `cl_check` in 20 of 20 draws.
- The model, both references, the smoke file and the level 2 starter already followed the depot's rule and are unchanged.
- The counts of cl06 and cl07 ("36 of 229") are those of the older suite.

SPEC line 85 ("after a cut ... at least 40 page programs") is meant for cuts inside a program or an erase and for failures; the
model does not space cuts between requests, and the statement says so.
