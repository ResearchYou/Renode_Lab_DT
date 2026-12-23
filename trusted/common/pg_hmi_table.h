/* PressGuard HMI node n4 command table, written into n4's flash by the Renode script (ps-02c).
 *
 * The script (gen_resc_hmi.py, from `generate_plan.py --resc-words --segment P`) writes, after
 * LoadELF:
 *   word 0: count (number of H1 events that follow, 0..PG_HMI_TABLE_MAX)
 *   word 1 + 2*i:     t_ms    (event time, ms since power-on)
 *   word 2 + 2*i:     command (1 = START, 2 = MUTE_CURTAIN, 3 = ACK; pg_frame.h PG_HMI_CMD_*)
 * The first page of sector 11 (0x080E0000, 128 KiB); the role word sits in the same sector at
 * 0x080FC000, far above the table. Same layout as HMI_TABLE_* in tools/generate_plan.py.
 */
#ifndef PG_HMI_TABLE_H
#define PG_HMI_TABLE_H

#include <stdint.h>

#define PG_HMI_TABLE_ADDR 0x080E0000u
#define PG_HMI_TABLE_MAX 16u

static inline unsigned int pg_hmi_table_cmd(uint32_t word)
{
    return (unsigned int)(word & 0xFFu);
}

#endif