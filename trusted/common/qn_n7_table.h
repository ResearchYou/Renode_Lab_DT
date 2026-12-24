/* QuakeNet n7 event table, written into n7's flash by the Renode script (task qn-02).
 *
 * The script (tools/gen_resc.py) writes, after LoadELF of n7, four little-endian u32 words
 * at QN_N7_TABLE_ADDR (with sysbus LoadBinary of <out>/n7_table.bin; the same scheme as
 * SkyPatch's sp_plan_table.h and PressGuard's pg_net_table.h):
 *   word 0:  origin_ms     event origin time, network time in ms
 *   word 1:  f5_origin_ms  F5 window origin in ms (0 = use origin_ms)
 *   word 2:  flags         bit 0 = F4 enabled, bit 1 = F5 enabled, bit 2 = F6 enabled,
 *                          bits 8..15 = beacons F5 skips (0 = QN_F5_SKIP_BEACONS),
 *                          bit 31 = table valid
 *   word 3:  pick_ms       scripted test-station PICK network time in ms (0 = never)
 * The role word at 0x080FC000 carries QN_N7_ROLE_MAGIC (0x514E) in its top 16 bits when the
 * machine reads the table: bits 16..23 hold the station id (n7: 7, centre: 0).
 */
#ifndef QN_N7_TABLE_H
#define QN_N7_TABLE_H

#include <stdint.h>

#define QN_N7_TABLE_ADDR 0x080E0000u
#define QN_N7_TABLE_BYTES 16u

#define QN_N7_FLAG_VALID 0x80000000u
#define QN_N7_FLAG_F4 0x01u
#define QN_N7_FLAG_F5 0x02u
#define QN_N7_FLAG_F6 0x04u
#define QN_N7_F5_SKIPS_SHIFT 8u
#define QN_N7_F5_SKIPS_MASK 0xFFu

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
};

static inline struct qn_n7_table qn_n7_table_decode(const volatile uint32_t *words)
{
    struct qn_n7_table t;

    t.origin_ms = words[0];
    t.f5_origin_ms = words[1];
    t.flags = words[2];
    t.pick_ms = words[3];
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

/* F5 origin in ms: the dedicated word when set, otherwise the event origin. */
static inline uint32_t qn_n7_f5_origin_ms(const struct qn_n7_table *t)
{
    return t->f5_origin_ms ? t->f5_origin_ms : t->origin_ms;
}

#endif