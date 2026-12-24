/* Vector transport for the C-against-Python R1-R3 gateway model test.
 * stdin lines:
 *   RESET
 *   P <101|110|130|1a0> <dlc> <t_us> <hex16>
 *   B <t_us>
 * Prints one result line per P/B line.
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "gw_cluster.h"
#include "gw_e2e.h"
#include "vangate_dbc.h"
#include "vg_codec.h"

static gw_e2e_t e101, e110, e130, e1a0;
static gw_cluster_t cluster;

static const char *result_name(gw_e2e_result_t r)
{
    switch (r) {
    case GW_E2E_OK: return "OK";
    case GW_E2E_DROP_DLC: return "DLC";
    case GW_E2E_DROP_CRC: return "CRC";
    default: return "COUNTER";
    }
}

static int parse_hex(const char *s, uint8_t d[8])
{
    if (strlen(s) != 16) {
        return -1;
    }
    for (int i = 0; i < 8; i++) {
        unsigned v;
        if (sscanf(s + 2 * i, "%2x", &v) != 1) {
            return -1;
        }
        d[i] = (uint8_t)v;
    }
    return 0;
}

static void reset_all(void)
{
    gw_e2e_init(&e101);
    gw_e2e_init(&e110);
    gw_e2e_init(&e130);
    gw_e2e_init(&e1a0);
    gw_cluster_init(&cluster);
}

static void print_e2e(const char *msg, gw_e2e_t *s, gw_e2e_result_t r)
{
    printf("P %s %s %d %u %u %u %u\n", msg, result_name(r), s->ref_valid ? 1 : 0,
           (unsigned)s->ref_counter, (unsigned)s->drop_dlc, (unsigned)s->drop_crc,
           (unsigned)s->drop_counter);
}

int main(void)
{
    char line[256];

    reset_all();
    while (fgets(line, sizeof(line), stdin)) {
        char *tok[8];
        int n = 0;
        char *p = strtok(line, " \t\r\n");
        while (p && n < 8) {
            tok[n++] = p;
            p = strtok(NULL, " \t\r\n");
        }
        if (n == 0) {
            continue;
        }
        if (strcmp(tok[0], "RESET") == 0) {
            reset_all();
        } else if (strcmp(tok[0], "P") == 0 && n >= 5) {
            uint8_t d[8];
            unsigned long dlc = strtoul(tok[2], NULL, 10);
            uint64_t t_us = strtoull(tok[3], NULL, 10);
            if (parse_hex(tok[4], d) != 0) {
                printf("ERR\n");
                continue;
            }
            if (strcmp(tok[1], "101") == 0) {
                gw_e2e_result_t r;

                if (gw_cluster_tick(&cluster, t_us)) {
                    gw_e2e_reset(&e101);
                }
                r = gw_e2e_validate(&e101, (uint8_t)dlc, VG_MSG_VCU_SPEED_DATA_ID, d);
                if (r == GW_E2E_OK) {
                    vg_101_t m;
                    (void)vg_unpack_101(d, &m);
                    gw_cluster_on_101(&cluster, t_us, m.veh_speed_x100);
                } else {
                    gw_cluster_on_101_invalid(&cluster);
                }
                print_e2e("101", &e101, r);
            } else if (strcmp(tok[1], "130") == 0) {
                gw_e2e_result_t r = gw_e2e_validate(&e130, (uint8_t)dlc,
                                                    VG_MSG_ABS_STATUS_DATA_ID, d);
                if (r == GW_E2E_OK) {
                    vg_130_t m;
                    (void)vg_unpack_130(d, &m);
                    gw_cluster_on_130(&cluster, m.brake_fault);
                }
                print_e2e("130", &e130, r);
            } else if (strcmp(tok[1], "1a0") == 0) {
                gw_e2e_result_t r = gw_e2e_validate(&e1a0, (uint8_t)dlc,
                                                    VG_MSG_BMS_STATUS_DATA_ID, d);
                if (r == GW_E2E_OK) {
                    vg_1a0_t m;
                    (void)vg_unpack_1a0(d, &m);
                    gw_cluster_on_1a0(&cluster, m.soc_x2, m.packv_x10, m.packi_x10);
                }
                print_e2e("1a0", &e1a0, r);
            } else if (strcmp(tok[1], "110") == 0) {
                gw_e2e_result_t r = gw_e2e_validate(&e110, (uint8_t)dlc,
                                                    VG_MSG_ABS_WHEELS_DATA_ID, d);
                print_e2e("110", &e110, r);
            } else {
                printf("ERR\n");
            }
        } else if (strcmp(tok[0], "B") == 0 && n >= 2) {
            uint64_t t_us = strtoull(tok[1], NULL, 10);
            vg_300_t m;
            bool timed_out = gw_cluster_build(&cluster, t_us, &m);

            if (timed_out) {
                gw_e2e_reset(&e101);
            }
            printf("B %u %u %u %u %u %d %u\n", (unsigned)m.speed_valid,
                   (unsigned)m.disp_speed_x10, (unsigned)m.soc_pct, (unsigned)m.batt_low,
                   (unsigned)m.brake_warn, (int)m.pack_power_kw, timed_out ? 1u : 0u);
        } else {
            printf("ERR\n");
        }
    }
    return 0;
}
