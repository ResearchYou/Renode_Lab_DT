#include "halo.h"

#include <zephyr/kernel.h>

#include "log_share.h"

/* The snapshot the meteo task publishes for the housekeeping frame. Written only under
 * info_lock, a k_mutex defined in main.c that is held for one struct copy and nothing else.
 * No task holds info_lock and log_lock at the same time: the meteo task gives info_lock back
 * before logbook_add_meteo() takes log_lock, and the logbook copies its ring under log_lock and
 * asks for the meteo sequence after giving it back. */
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