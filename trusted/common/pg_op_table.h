/* PressGuard operator event table for plant n2 (ps-03a), written into n2's flash by the script.
 *
 * The script (gen_resc_hmi.py, from `generate_plan.py --resc-words`) writes, after LoadELF:
 *   word 0: count (number of operator events, 0..PG_OP_TABLE_MAX)
 *   word 1 + 2*i:     t_ms (event time, ms since power-on)
 *   word 2 + 2*i:     id << 16 | param   (id 1..8 = O1..O8, 9..11 = E1..E3,
 *                      12 = AUTO trusted recovery stroke (ps-05), 13..18 = O9, D1, D2, A1,
 *                      RESET, C1 (ps-09 probes), 19 = O1 return-to-TDC start after A1 (ps-11); param = hands-apart/duration/hold ms for
 *                      non-O1 events, for O1 = apart_ms | seed << 8)
 * At PG_OP_TABLE_ADDR = 0x080E0000, the start of sector 11 of n2's own flash (each machine has
 * its own flash: n4's HMI table at the same address is another memory; the role word sits at
 * 0x080FC000). Same layout as OP_TABLE_* and
 * OP_IDS / O_OFFSET_MS in tools/generate_plan.py.
 */
#ifndef PG_OP_TABLE_H
#define PG_OP_TABLE_H

#include <stdint.h>

#define PG_OP_TABLE_ADDR 0x080E0000u
#define PG_OP_TABLE_MAX 48u

#define PG_OP_O1 1u
#define PG_OP_O2 2u
#define PG_OP_O3 3u
#define PG_OP_O4 4u
#define PG_OP_O5 5u
#define PG_OP_O6 6u
#define PG_OP_O7 7u
#define PG_OP_O8 8u
#define PG_OP_E1 9u
#define PG_OP_E2 10u
#define PG_OP_E3 11u
#define PG_OP_AUTO 12u /* trusted N/E recovery stroke: reset pulse, return to TDC, close
                          (param 1: return to TDC only, no closing stroke) */
#define PG_OP_O9 13u
#define PG_OP_D1 14u
#define PG_OP_D2 15u
#define PG_OP_A1 16u
#define PG_OP_RESET 17u
#define PG_OP_C1 18u
#define PG_OP_O1_RETURN 19u /* O1 recovery start after A1: waits for the observed state */

#define PG_OP_ID_SHIFT 16u
#define PG_OP_PARAM_MASK 0xFFFFu

static inline unsigned int pg_op_table_id(uint32_t word)
{
    return (unsigned int)(word >> PG_OP_ID_SHIFT);
}

static inline uint16_t pg_op_table_param(uint32_t word)
{
    return (uint16_t)(word & PG_OP_PARAM_MASK);
}

#endif