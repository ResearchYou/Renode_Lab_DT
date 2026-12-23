/* PressGuard network node n3 fault table, written into n3's flash by the Renode script (ps-02b).
 *
 * The script (gen_resc_net.py, from `generate_plan.py --resc-words`) writes, after LoadELF:
 *   word 0: count (number of F events that follow, 0..PG_NET_TABLE_MAX)
 *   word 1 + 2*i:     t_ms   (event time, ms since power-on)
 *   word 2 + 2*i:     param << 16 | fault << 8 | conn (fault 1..11 = F1..F11, conn 0..3 = IO->A,
 *                     IO->B, A->IO, B->IO; param is the F10 hold or F11 shift in ms, 0 otherwise)
 * n3 reads the table once at boot and arms each fault when t_ms has come. PG_NET_TABLE_ADDR is
 * the start of sector 11 (0x080E0000, 128 KiB); the role word sits in the same sector at
 * 0x080FC000, far above the table. Same layout as NET_TABLE_* in tools/generate_plan.py.
 */
#ifndef PG_NET_TABLE_H
#define PG_NET_TABLE_H

#include <stdint.h>

#define PG_NET_TABLE_ADDR 0x080E0000u
#define PG_NET_TABLE_MAX 16u
#define PG_NET_CONN_SHIFT 8u
#define PG_NET_CONN_MASK 0xFFu
#define PG_NET_FAULT_MASK 0xFFu

/* One entry: fault (1..9) and connection index (0..3) from the packed word. */
static inline int pg_net_table_fault(uint32_t word)
{
    return (int)((word >> PG_NET_CONN_SHIFT) & PG_NET_FAULT_MASK);
}

static inline int pg_net_table_conn(uint32_t word)
{
    return (int)(word & PG_NET_CONN_MASK);
}

static inline uint32_t pg_net_table_param(uint32_t word)
{
    return (word >> 16) & 0xFFFFu;
}

#endif