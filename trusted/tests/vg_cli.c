/* Vector transport for the C-against-Python codec test.
 * stdin lines:
 *   P <msg> <counter> <v...>   -> 16 hex chars packed bytes, or ERR
 *   U <msg> <hex16>            -> crc_ok and raw fields (same order as P), space separated
 * Messages: 101 110 130 1a0 210 300 310.
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../common/vg_codec.h"

static void print_hex(const uint8_t d[8])
{
    for (int i = 0; i < 8; i++) {
        printf("%02x", d[i]);
    }
    printf("\n");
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

int main(void)
{
    char line[512];

    while (fgets(line, sizeof(line), stdin)) {
        char *tok[24];
        int n = 0;
        char *p = strtok(line, " \t\r\n");
        while (p && n < 24) {
            tok[n++] = p;
            p = strtok(NULL, " \t\r\n");
        }
        if (n < 3) {
            continue;
        }
        const char *op = tok[0];
        const char *msg = tok[1];
        uint8_t d[8];
        if (strcmp(op, "P") == 0) {
            long counter = strtol(tok[2], NULL, 10);
            long v[8] = {0};
            for (int i = 3; i < n && i < 10; i++) {
                v[i - 3] = strtol(tok[i], NULL, 10);
            }
            int rc = -1;
            if (strcmp(msg, "101") == 0) {
                vg_101_t m = {.counter = (uint8_t)counter, .veh_speed_x100 = (uint16_t)v[0],
                              .gear = (uint8_t)v[1], .ready_to_drive = (uint8_t)v[2]};
                rc = vg_pack_101(d, &m);
            } else if (strcmp(msg, "110") == 0) {
                vg_110_t m = {.counter = (uint8_t)counter, .wheel_fl = (uint16_t)v[0],
                              .wheel_fr = (uint16_t)v[1], .wheel_rl = (uint16_t)v[2],
                              .wheel_rr = (uint16_t)v[3]};
                rc = vg_pack_110(d, &m);
            } else if (strcmp(msg, "130") == 0) {
                vg_130_t m = {.counter = (uint8_t)counter, .brake_fault = (uint8_t)v[0],
                              .abs_active = (uint8_t)v[1]};
                rc = vg_pack_130(d, &m);
            } else if (strcmp(msg, "1a0") == 0) {
                vg_1a0_t m = {.counter = (uint8_t)counter, .soc_x2 = (uint8_t)v[0],
                              .packv_x10 = (uint16_t)v[1], .packi_x10 = (int16_t)v[2]};
                rc = vg_pack_1a0(d, &m);
            } else if (strcmp(msg, "210") == 0) {
                vg_210_t m = {.counter = (uint8_t)counter, .doors = (uint8_t)v[0]};
                rc = vg_pack_210(d, &m);
            } else if (strcmp(msg, "300") == 0) {
                vg_300_t m = {.counter = (uint8_t)counter, .disp_speed_x10 = (uint16_t)v[0],
                              .soc_pct = (uint8_t)v[1], .speed_valid = (uint8_t)v[2],
                              .brake_warn = (uint8_t)v[3], .batt_low = (uint8_t)v[4],
                              .pack_power_kw = (int8_t)v[5]};
                rc = vg_pack_300(d, &m);
            } else if (strcmp(msg, "310") == 0) {
                vg_310_t m = {.doors = (uint8_t)v[0]};
                rc = vg_pack_310(d, &m);
            }
            if (rc == 0) {
                print_hex(d);
            } else {
                printf("ERR\n");
            }
        } else if (strcmp(op, "U") == 0 && n >= 3 && parse_hex(tok[2], d) == 0) {
            bool ok = false;
            if (strcmp(msg, "101") == 0) {
                vg_101_t m;
                ok = vg_unpack_101(d, &m);
                printf("%d %u %u %u %u\n", ok, m.counter, m.veh_speed_x100, m.gear, m.ready_to_drive);
            } else if (strcmp(msg, "110") == 0) {
                vg_110_t m;
                ok = vg_unpack_110(d, &m);
                printf("%d %u %u %u %u %u\n", ok, m.counter, m.wheel_fl, m.wheel_fr, m.wheel_rl,
                       m.wheel_rr);
            } else if (strcmp(msg, "130") == 0) {
                vg_130_t m;
                ok = vg_unpack_130(d, &m);
                printf("%d %u %u %u\n", ok, m.counter, m.brake_fault, m.abs_active);
            } else if (strcmp(msg, "1a0") == 0) {
                vg_1a0_t m;
                ok = vg_unpack_1a0(d, &m);
                printf("%d %u %u %u %d\n", ok, m.counter, m.soc_x2, m.packv_x10, m.packi_x10);
            } else if (strcmp(msg, "210") == 0) {
                vg_210_t m;
                ok = vg_unpack_210(d, &m);
                printf("%d %u %u\n", ok, m.counter, m.doors);
            } else if (strcmp(msg, "300") == 0) {
                vg_300_t m;
                ok = vg_unpack_300(d, &m);
                printf("%d %u %u %u %u %u %u %d\n", ok, m.counter, m.disp_speed_x10,
                       m.soc_pct, m.speed_valid, m.brake_warn, m.batt_low, m.pack_power_kw);
            } else if (strcmp(msg, "310") == 0) {
                vg_310_t m;
                ok = vg_unpack_310(d, &m);
                printf("%d %u\n", ok, m.doors);
            } else {
                printf("ERR\n");
            }
        } else {
            printf("ERR\n");
        }
    }
    return 0;
}