#ifndef HALO_LOG_SHARE_H
#define HALO_LOG_SHARE_H

#include <stdbool.h>
#include <stddef.h>

#include <zephyr/kernel.h>

#include "halo.h"

/*
 * Shared kernel objects of the flight software. Frames arrive on both UARTs at any time, so
 * the receivers, the worker threads and the logbook share these symbols (defined in main.c).
 *
 *   info_lock   k_mutex that guards the published meteo snapshot (infobus.c); lock order is
 *               info_lock then log_lock, never the other way round
 *   log_lock    guards the logbook ring (logbook.c)
 *   sync_tick   given by the halobus receiver for every SYNC frame
 *   sci_tick    given by the halolink receiver for every new science block
 *   cal_tick    given by the command handler for CAL
 *   dump_tick   given by the command handler for DUMP_LOG
 *   trace_tick  given by the command handler for TRACE
 */
extern struct k_mutex info_lock;
extern struct k_mutex log_lock;
extern struct k_sem sync_tick;
extern struct k_sem sci_tick;
extern struct k_sem cal_tick;
extern struct k_sem dump_tick;
extern struct k_sem trace_tick;

#define LOGBOOK_LINE_LEN 64u

#endif