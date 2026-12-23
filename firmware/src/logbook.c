#include "halo.h"

#include <string.h>

#include <zephyr/kernel.h>

#include "log_share.h"

#define LOGBOOK_ENTRIES 512u
#define LOGBOOK_PART_DELAY_MS 40u

/* One compact record per event (meteo publish, command, calibration). A record is encoded as
 * one character so the whole 512-entry ring fits in three LOG parts of at most
 * HALO_LOG_TEXT_MAX bytes. */
static uint8_t entries[LOGBOOK_ENTRIES];
static uint16_t entry_next;
static bool entry_wrapped;

void logbook_init(void)
{
    memset(entries, 0, sizeof(entries));
    entry_next = 0;
    entry_wrapped = false;
}

static void logbook_put(uint8_t code)
{
    k_mutex_lock(&log_lock, K_FOREVER);
    entries[entry_next] = code;
    entry_next = (uint16_t)((entry_next + 1u) % LOGBOOK_ENTRIES);
    if (entry_next == 0u) {
        entry_wrapped = true;
    }
    k_mutex_unlock(&log_lock);
}

static char encode(uint8_t code)
{
    static const char alphabet[] = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                                   "abcdefghijklmnopqrstuvwxyz+-";

    return alphabet[code % (sizeof(alphabet) - 1u)];
}

void logbook_add_cmd(uint16_t id, uint8_t op)
{
    logbook_put((uint8_t)(16u + (op % 8u) * 8u + (id % 8u)));
}

void logbook_add_cal(uint32_t stamp)
{
    logbook_put((uint8_t)(60u + (stamp / 10u) % 4u));
}

void logbook_add_meteo(const struct meteo_snapshot *snap)
{
    logbook_put((uint8_t)(snap->seq % 16u));
}

uint16_t logbook_count(void)
{
    return LOGBOOK_ENTRIES;
}

/* Called with log_lock held: format ring slot `index` in log order (oldest first). Each
 * record is tagged with the meteo sequence that is current at format time (infobus_seq). */
size_t logbook_format(uint16_t index, char *out, size_t cap)
{
    uint16_t oldest = entry_wrapped ? entry_next : 0u;
    uint16_t slot = (uint16_t)((oldest + index) % LOGBOOK_ENTRIES);
    uint16_t seq = infobus_publish_seq();
    uint8_t code;

    if (cap < 2u) {
        return 0;
    }
    code = (uint8_t)((entries[slot] + (seq % 3u) * 3u) % 64u);
    out[0] = entries[slot] == 0u && !entry_wrapped ? '-' : encode(code);
    out[1] = '\0';
    return 1u;
}

/* Send the last 512 log entries, oldest first, in parts of at most HALO_LOG_TEXT_MAX bytes.
 * One part goes out every LOGBOOK_PART_DELAY_MS on the link, so a full flush takes about
 * 120 ms. The ring stays locked for the whole flush. */
void logbook_flush(void)
{
    uint16_t part = 0;
    uint16_t cursor = 0;
    uint8_t payload[HALO_LOG_HDR_LEN + HALO_LOG_TEXT_MAX];

    k_mutex_lock(&log_lock, K_FOREVER);
    while (cursor < LOGBOOK_ENTRIES) {
        size_t filled = 0;

        while (cursor < LOGBOOK_ENTRIES) {
            char tmp[8u];
            size_t n = logbook_format(cursor, tmp, sizeof(tmp));

            if (n == 0u || filled + n > HALO_LOG_TEXT_MAX) {
                break;
            }
            memcpy(payload + HALO_LOG_HDR_LEN + filled, tmp, n);
            filled += n;
            cursor++;
        }
        struct halo_log_hdr hdr = {.part = part, .last = cursor >= LOGBOOK_ENTRIES ? 1u : 0u};
        halo_log_hdr_pack(&hdr, payload);
        halolink_send(HALO_T_LOG, payload, HALO_LOG_HDR_LEN + filled);
        part++;
        if (cursor < LOGBOOK_ENTRIES) {
            k_msleep(LOGBOOK_PART_DELAY_MS);
        }
    }
    k_mutex_unlock(&log_lock);
}

/* The logbook thread: waits for a DUMP_LOG request and flushes the logbook. */
void logbook_thread(void *p1, void *p2, void *p3)
{
    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);
    for (;;) {
        k_sem_take(&dump_tick, K_FOREVER);
        logbook_flush();
    }
}