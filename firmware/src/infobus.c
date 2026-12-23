#include "halo.h"

#include <zephyr/kernel.h>

#include "log_share.h"

/* The snapshot the meteo task publishes for the housekeeping frame. Written only under
 * info_lock (the lock itself lives in main.c). The logbook reads the publication count via
 * infobus_publish_seq(): logbook_flush runs with log_lock held and takes info_lock there,
 * the same order every other user of the two locks follows except the meteo task itself. */
static struct meteo_snapshot published;
static uint16_t publish_seq;

void infobus_publish_locked(const struct meteo_snapshot *snap)
{
    published = *snap;
    publish_seq = snap->seq;
}

void infobus_snapshot_locked(struct meteo_snapshot *snap)
{
    *snap = published;
}

uint16_t infobus_publish_seq_locked(void)
{
    return publish_seq;
}

uint16_t infobus_publish_seq(void)
{
    uint16_t seq;

    k_sem_take(&info_lock, K_FOREVER);
    seq = publish_seq;
    k_sem_give(&info_lock);
    return seq;
}