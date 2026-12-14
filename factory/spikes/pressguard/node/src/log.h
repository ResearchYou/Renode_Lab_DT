/* One console line per event, written by the lowest-priority thread. The line
 * starts with its tag-free timestamp and ends with the node's tag. */

#ifndef PG_LOG_H
#define PG_LOG_H

#include <stdint.h>

/* The start stamp, set by the caller so a line reader can recognise the first
 * line of a boot. */
extern uint64_t log_start_us;
/* Starts the emitter; call once, after the console is enabled and ``tag`` is set. */
void log_start(const char *tag);
/* One line stamped now, on ``tag``. */
void logf_(const char *body, ...);
/* One line stamped ``stamp_us``. */
void log_at(uint64_t stamp_us, const char *body, ...);
/* Blocks until the queued lines are on the console. */
void log_flush(void);

#endif