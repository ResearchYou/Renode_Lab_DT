/* Thread and context ids of a trace event (spec section 3: the table in include/halo.h).
 *
 * The trusted side keeps the copy the scenario ships to participants; the validator checks that
 * every TRACE event names one of these. 0 is the idle context, which the user tracing hooks
 * report as the current thread during the idle loop.
 */
#ifndef HALO_THREADS_H
#define HALO_THREADS_H

#define HALO_TID_IDLE 0u
#define HALO_TID_BUS_SCHED 1u
#define HALO_TID_UPLINK 2u
#define HALO_TID_TELEMETRY 3u
#define HALO_TID_METEO 4u
#define HALO_TID_LOGBOOK 5u
#define HALO_TID_SYSWORK 6u
#define HALO_TID_ISR 7u
#define HALO_TID_COUNT 8u /* valid ids are 0..HALO_TID_COUNT - 1 */

#endif