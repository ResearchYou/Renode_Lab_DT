/* Runs a tree's own logbook.c and atmosphere.c natively for test_firmware_vs_validator.py.
 *   fw_text log   reads "c <id> <op>", "m <seq>" and "k <ms>" lines, prints the dump as hex
 *   fw_text meteo prints "<t_ms> <pressure_pa> <temp_cdeg>" for every meteo tick of a run */
#include <stdio.h>
#include <string.h>

int k_msleep(int ms); /* used by logbook.c, not in the stub */
#include "logbook.c"

const struct device { int unused; } test_uart;
int test_mutexes_held;
struct k_mutex log_lock;
struct k_sem dump_tick;
static uint16_t seq;

int k_msleep(int ms) { (void)ms; return 0; }
uint16_t infobus_publish_seq(void) { return seq++; } /* moves on during the dump */
void halolink_send(uint8_t type, const uint8_t *payload, size_t len)
{
    if (type != HALO_T_LOG) {
        return;
    }
    for (size_t i = HALO_LOG_HDR_LEN; i < len; i++) {
        printf("%02x", payload[i]);
    }
}

int main(int argc, char **argv)
{
    char what;
    unsigned a;
    unsigned b;

    if (argc > 1 && strcmp(argv[1], "meteo") == 0) {
        for (unsigned t = 0; t <= 10100u; t += 100u) {
            printf("%u %u %d\n", t, (unsigned)atmo_pressure_view((float)t / 1000.0f),
                   atmo_temp_cdeg_view((float)t / 1000.0f));
        }
        return 0;
    }
    logbook_init();
    while (scanf(" %c %u", &what, &a) == 2) {
        struct meteo_snapshot snap = {.seq = (uint16_t)a};

        if (what == 'c' && scanf(" %u", &b) == 1) {
            logbook_add_cmd((uint16_t)a, (uint8_t)b);
        } else if (what == 'm') {
            logbook_add_meteo(&snap);
        } else if (what == 'k') {
            logbook_add_cal(a);
        }
    }
    logbook_flush();
    return 0;
}
