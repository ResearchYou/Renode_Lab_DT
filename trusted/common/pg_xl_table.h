/* PressGuard network node n3 crosslink table, written into n3's flash by the Renode script.
 *
 * gen_resc_net.py writes, after LoadELF (tools/generate_plan.py, xl_words()):
 *   word 0: count (number of probes that follow, 0..PG_XL_TABLE_MAX)
 *   word 1 + 3*i: t_ms (the probe is armed, ms since power-on)
 *   word 2 + 3*i: settle_ms << 16 | kind << 8 | drop << 2 | bad_first << 1 | direction (0 = A -> B,
 *                 1 = B -> A); drop: which telegram of a skip probe is left out (0 is the first)
 *   word 3 + 3*i: CRC-32 bit (crc probes) << 16 | dur_ms
 * It lies in sector 11 above the fault table (pg_net_table.h).
 */
#ifndef PG_XL_TABLE_H
#define PG_XL_TABLE_H

#include <stdint.h>

#define PG_XL_TABLE_ADDR 0x080E0100u
#define PG_XL_TABLE_MAX 8u

#define PG_XL_CRC 1u    /* one bit of the CRC-32 flipped; the first one in the place of a good telegram */
#define PG_XL_REPEAT 2u /* the sequence number before again, CRC-32 right */
#define PG_XL_SKIP 3u   /* one sequence number left out, CRC-32 right; one good telegram left out too */

/* A probe starts only when this much time is left before n3's next fault: its own duration, the
 * time the validator watches after the last bad telegram, and a distance. */
#define PG_XL_TAIL_MS 100u
#define PG_XL_GUARD_MS 60u
#define PG_XL_HOLD_MS 100u /* a stroke a probe takes began this long after the last fault was armed */

#endif
