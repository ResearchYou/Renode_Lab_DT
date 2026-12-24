#include "halo.h"

#include <zephyr/kernel.h>

#include "log_share.h"

/* The snapshot the meteo task publishes for the housekeeping frame. Updated in place, one
 * field at a time, under info_lock (the lock itself lives in main.c). The logbook reads the
 * publication count via infobus_publish_seq(): logbook_flush runs with log_lock held and
 * takes info_lock there, the same order every other user of the two locks follows except the
 * meteo task itself. */
static struct meteo_snapshot published;
static uint16_t publish_seq;

void infobus_publish_begin_locked(uint16_t seq, uint32_t t_ms)
{
    published.seq = seq;
    published.t_ms = t_ms;
    publish_seq = seq;
}

void infobus_publish_values_locked(uint32_t pressure_pa, int16_t temp_cdeg)
{
    published.pressure_pa = pressure_pa;
    published.temp_cdeg = temp_cdeg;
}

void infobus_publish_chk_locked(uint16_t chk)
{
    published.chk = chk;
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