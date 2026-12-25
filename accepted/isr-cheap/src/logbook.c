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
    unsigned int key = irq_lock(); /* commands are logged from the receive interrupt */

    entries[entry_next] = code;
    entry_next = (uint16_t)((entry_next + 1u) % LOGBOOK_ENTRIES);
    if (entry_next == 0u) {
        entry_wrapped = true;
    }
    irq_unlock(key);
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

/* The flush's private copy of the ring and the meteo tag for the current part. logbook_flush
 * fills them under log_lock (the copy) and with no lock held (the tag, from
 * infobus_publish_seq()), so logbook_format() never takes info_lock with log_lock held. */
static uint8_t flush_ring[LOGBOOK_ENTRIES];
static bool flush_wrapped;
static uint16_t flush_next;
static uint16_t flush_seq;

/* Format ring slot `index` in log order (oldest first) from the flush's copy of the ring.
 * Called by logbook_flush() with no lock held: the locks are taken at the edges of the copy. */
size_t logbook_format(uint16_t index, char *out, size_t cap)
{
    uint16_t oldest = flush_wrapped ? flush_next : 0u;
    uint16_t slot = (uint16_t)((oldest + index) % LOGBOOK_ENTRIES);
    uint8_t code;

    if (cap < 2u) {
        return 0;
    }
    code = (uint8_t)((flush_ring[slot] + (flush_seq % 3u) * 3u) % 64u);
    out[0] = flush_ring[slot] == 0u && !flush_wrapped ? '-' : encode(code);
    out[1] = '\0';
    return 1u;
}

/* Send the last 512 log entries, oldest first, in parts of at most HALO_LOG_TEXT_MAX bytes.
 * One part goes out every LOGBOOK_PART_DELAY_MS on the link, so a full flush takes about
 * 120 ms. log_lock is held only to copy the ring; info_lock (the meteo sequence) is taken
 * between the copies with no other lock held. */
void logbook_flush(void)
{
    uint16_t part = 0;
    uint16_t cursor = 0;
    uint8_t payload[HALO_LOG_HDR_LEN + HALO_LOG_TEXT_MAX];

    unsigned int key = irq_lock();

    memcpy(flush_ring, entries, sizeof(flush_ring));
    flush_wrapped = entry_wrapped;
    flush_next = entry_next;
    irq_unlock(key);

    while (cursor < LOGBOOK_ENTRIES) {
        size_t filled = 0;

        flush_seq = infobus_publish_seq();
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