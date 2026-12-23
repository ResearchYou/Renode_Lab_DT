#include "halo.h"

#include <zephyr/kernel.h>

#include "log_share.h"

/* The snapshot the meteo task publishes for the housekeeping frame. Written only under
 * info_lock, a k_mutex defined in main.c that is held for one struct copy and nothing else.
 * The lock order is always info_lock then log_lock: the meteo task holds info_lock and calls
 * logbook_add_meteo() (takes log_lock), so the logbook never takes info_lock with log_lock
 * held (logbook_format only runs on a snapshot of the ring taken under log_lock). */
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

    k_mutex_lock(&info_lock, K_FOREVER);
    seq = publish_seq;
    k_mutex_unlock(&info_lock);
    return seq;
}