/* SkyPatch gateway plan table, written into the gateway's flash by the Renode script.
 *
 * The script (tools/gen_resc_gw.py) writes, after LoadELF of the gateway:
 *   word 0:         count (number of entries that follow, 0..SP_PLAN_TABLE_MAX)
 *   word 1 + 3*i:   t_ms        (event time, ms since power-on)
 *   word 2 + 3*i:   station     (station id 1..3; 0 = every station)
 *   word 3 + 3*i:   image index (0..SP_PLAN_IMAGES-1 in the load order v1-a, v1-b, v2-a, v2-b,
 *                                v2-bad; 0xFFFFFFFF = none)
 * SP_PLAN_TABLE_ADDR is the start of sector 11 (0x080E0000, 128 KiB); the role word sits in the
 * same sector at 0x080FC000, far above the table. Same scheme as PressGuard's pg_net_table.h.
 */
#ifndef SP_PLAN_TABLE_H
#define SP_PLAN_TABLE_H

#include <stdint.h>

#define SP_PLAN_TABLE_ADDR 0x080E0000u
#define SP_PLAN_TABLE_MAX 32u
#define SP_PLAN_NO_IMAGE 0xFFFFFFFFu

/* Image load order in the gateway's flash: image index i sits at SP_IMAGE_LOAD_BASE + i * 0x10000. */
#define SP_IMAGE_LOAD_BASE 0x08080000u
#define SP_IMAGE_LOAD_STRIDE 0x10000u
#define SP_PLAN_IMAGES 5u

/* What is drawn per run (grade.py), written by the Renode script into the gateway and the raider:
 * which station id plays which part, and the ids the images have on the radio. Nothing here is
 * compiled in, and no station can read it. The parts are letters in the statement: station A loses
 * power in the download, B is attacked with a forged image and loses power in its trial boot, C
 * loses power right after RESULT code 0. */
#define SP_DRAW_ADDR (SP_PLAN_TABLE_ADDR + 0x400u)
#define SP_DRAW_MAGIC 0x44524157u
struct sp_draw {
    uint32_t magic;
    uint32_t station_a;
    uint32_t station_b;
    uint32_t station_c;
    uint32_t wire_id[SP_PLAN_IMAGES]; /* by image index */
    uint32_t id_downgrade;
    uint32_t id_truncated;
    uint32_t id_minus_one;
    uint32_t truncated_size; /* bytes offered and served of the truncated image */
    uint32_t lost_get;       /* this GET of every station, counted from 1, gets no answer */
};

#define SP_PLAN_IMG_V1_A 0u
#define SP_PLAN_IMG_V1_B 1u
#define SP_PLAN_IMG_V2_A 2u
#define SP_PLAN_IMG_V2_B 3u
#define SP_PLAN_IMG_V2_BAD 4u

struct sp_plan_entry {
    uint32_t t_ms;
    uint32_t station;
    uint32_t image;
};

static inline uint32_t sp_image_load_addr(uint32_t image)
{
    return SP_IMAGE_LOAD_BASE + image * SP_IMAGE_LOAD_STRIDE;
}

#endif