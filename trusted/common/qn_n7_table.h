/* QuakeNet n7 event table, written into n7's flash by the Renode script (task qn-02).
 *
 * The script (tools/gen_resc.py) writes, after LoadELF of n7, five little-endian u32 words
 * at QN_N7_TABLE_ADDR (with sysbus LoadBinary of <out>/n7_table.bin; the same scheme as
 * SkyPatch's sp_plan_table.h and PressGuard's pg_net_table.h):
 *   word 0:  origin_ms     event origin time, network time in ms
 *   word 1:  f5_origin_ms  F5 window origin in ms (0 = use origin_ms)
 *   word 2:  flags         bit 0 = F4 enabled, bit 1 = F5 enabled, bit 2 = F6 enabled (word 4),
 *                          bit 3 = F7 enabled (level 2),
 *                          bits 8..15 = beacons F5 skips (0 = QN_F5_SKIP_BEACONS),
 *                          bits 16..19 = F7: the first cut beacon is that of superframe
 *                          10 * value - 1,
 *                          bits 20..21 = F7: how many copies of S3's PICK stay unacknowledged,
 *                          bit 31 = table valid
 *   word 3:  pick_ms       scripted test-station PICK network time in ms (0 = never)
 *   word 4:  nacks         F6: bits 2k..2k+1 = how many copies of station k's PICK stay
 *                          unacknowledged, the one after them is acknowledged; 3 = none is
 * The role word at 0x080FC000 carries QN_N7_ROLE_MAGIC (0x514E) in its top 16 bits when the
 * machine reads the table: bits 16..23 hold the station id (n7: 7, centre: 0).
 */
#ifndef QN_N7_TABLE_H
#define QN_N7_TABLE_H

#include <stdint.h>

#define QN_N7_TABLE_ADDR 0x080E0000u
#define QN_N7_TABLE_BYTES 20u

#define QN_N7_FLAG_VALID 0x80000000u
#define QN_N7_FLAG_F4 0x01u
#define QN_N7_FLAG_F5 0x02u
#define QN_N7_FLAG_F6 0x04u
#define QN_N7_FLAG_F7 0x08u
#define QN_N7_F5_SKIPS_SHIFT 8u
#define QN_N7_F5_SKIPS_MASK 0xFFu
#define QN_N7_F7_CUT_SHIFT 16u
#define QN_N7_F7_CUT_MASK 0xFu
#define QN_N7_F7_NACKS_SHIFT 20u
#define QN_N7_F7_NACKS_MASK 0x3u

/* Role word at 0x080FC000: bits 0..7 role (n7: 7; centre: 0; station: k 1..6), bits 8..15
 * the play-station id for the test station, bits 16..31 the table magic when the machine
 * reads the event table. */
#define QN_N7_ROLE_MAGIC_SHIFT 16u
#define QN_N7_ROLE_MAGIC 0x514Eu
#define QN_N7_ROLE_ID_SHIFT 8u
#define QN_N7_ROLE_ID_MASK 0xFFu

#define QN_F5_DELAY_MS 3000u
#define QN_F5_SKIP_BEACONS 5u
#define QN_F4_SLOT 4u

struct qn_n7_table {
    uint32_t origin_ms;
    uint32_t f5_origin_ms;
    uint32_t flags;
    uint32_t pick_ms;
    uint32_t nacks;
};

static inline struct qn_n7_table qn_n7_table_decode(const volatile uint32_t *words)
{
    struct qn_n7_table t;

    t.origin_ms = words[0];
    t.f5_origin_ms = words[1];
    t.flags = words[2];
    t.pick_ms = words[3];
    t.nacks = words[4];
    return t;
}

static inline struct qn_n7_table qn_n7_table_read(void)
{
    return qn_n7_table_decode((const volatile uint32_t *)QN_N7_TABLE_ADDR);
}

static inline int qn_n7_role_has_table(uint32_t role_word)
{
    return ((role_word >> QN_N7_ROLE_MAGIC_SHIFT) & 0xFFFFu) == QN_N7_ROLE_MAGIC;
}

static inline int qn_n7_role_station(uint32_t role_word)
{
    return (int)((role_word >> QN_N7_ROLE_ID_SHIFT) & QN_N7_ROLE_ID_MASK);
}

/* Beacons F5 skips: the table's count when set, otherwise the default. */
static inline uint32_t qn_n7_f5_skips(const struct qn_n7_table *t)
{
    uint32_t n = (t->flags >> QN_N7_F5_SKIPS_SHIFT) & QN_N7_F5_SKIPS_MASK;

    return n ? n : QN_F5_SKIP_BEACONS;
}

/* F7: how many bytes of the beacon of superframe sf go out, 0 when it is not cut. */
#define QN_F7_CUTS 4u
static inline uint32_t qn_n7_f7_cut(const struct qn_n7_table *t, uint32_t sf)
{
    static const uint8_t bytes[QN_F7_CUTS] = {6u, 1u, 13u, 2u};
    uint32_t first = (t->flags >> QN_N7_F7_CUT_SHIFT) & QN_N7_F7_CUT_MASK;
    uint32_t i = (sf + 1u) / 10u - first;

    if ((t->flags & QN_N7_FLAG_F7) == 0u || (sf + 1u) % 10u != 0u || i >= QN_F7_CUTS) {
        return 0u;
    }
    return bytes[i];
}

/* Copies of S3's PICK that F7 leaves unacknowledged; the one after them is acknowledged. */
static inline uint32_t qn_n7_f7_nacks(const struct qn_n7_table *t)
{
    return (t->flags & QN_N7_FLAG_F7) == 0u
               ? 0u
               : (t->flags >> QN_N7_F7_NACKS_SHIFT) & QN_N7_F7_NACKS_MASK;
}

/* F6: copies of station k's PICK that stay unacknowledged; QN_F6_NEVER: every copy. */
#define QN_F6_NEVER 3u
static inline uint32_t qn_n7_f6_nacks(const struct qn_n7_table *t, uint32_t station)
{
    return (t->flags & QN_N7_FLAG_F6) == 0u ? 0u : (t->nacks >> (2u * station)) & 3u;
}

/* F5 origin in ms: the dedicated word when set, otherwise the event origin. */
static inline uint32_t qn_n7_f5_origin_ms(const struct qn_n7_table *t)
{
    return t->f5_origin_ms ? t->f5_origin_ms : t->origin_ms;
}

#endif