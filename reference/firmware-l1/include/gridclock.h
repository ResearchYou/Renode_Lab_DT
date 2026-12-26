/* GridClock: the node's hardware clock and its port to the substation network.
 *
 * Given. The grader puts its own copy of this file in place before it builds. The registers behind these
 * functions are described in renode/README.md.
 */
#ifndef GRIDCLOCK_H
#define GRIDCLOCK_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define GC_FRAME_MAX 96

struct gc_frame {
	uint64_t rx_ns; /* hardware clock when the frame arrived at the port */
	size_t len;
	uint8_t data[GC_FRAME_MAX];
};

enum gc_quality {
	GC_UNSYNC = 0,   /* the clock has not been set, or is not known to be right */
	GC_LOCKED = 1,   /* within 1 us of true time, following a master */
	GC_HOLDOVER = 2, /* was locked, now runs on its own */
};

/* The hardware clock, ns since 1970. Its reading moves in steps of about 1 ms; the stamps of
 * frames are exact to some tens of ns. Do not use it as a stamp. */
uint64_t gc_now_ns(void);

/* Jump the clock by `delta` ns. */
void gc_step_ns(int64_t delta);

/* Run the clock faster (positive) or slower (negative) than its crystal, in ppb: 1 ppb is 1 ns per
 * second. Replaces the earlier value. The hardware limits it to +-200000. */
void gc_adjust_ppb(int32_t ppb);

/* Next received frame, or false when there is none. */
bool gc_rx(struct gc_frame *frame);

/* Send one frame; returns the hardware clock at its departure. */
uint64_t gc_tx(const uint8_t *data, size_t len);

/* Tell the PMU how good the clock is. Protection relays act on it. */
void gc_set_quality(enum gc_quality quality);

/* From the cable record: (delay master to node - delay node to master) / 2, in ns.
 *
 * On the target it reads the cable record register. In the host suite it reads no hardware: it
 * returns the asymmetry the current case sets with gc_host_set_cable_asymmetry_ns (below), which
 * is 0 unless a case sets another value; at level 1 the cable is symmetric, so it returns 0. */
int32_t gc_cable_asymmetry_ns(void);

#ifndef __arm__
/* Host suite only: set what gc_cable_asymmetry_ns returns on the host (the grader calls this). */
void gc_host_set_cable_asymmetry_ns(int32_t ns);
#endif

/* Milliseconds since power-on, from a cheap oscillator (100 ppm). For time-outs. */
uint32_t gc_uptime_ms(void);

/* The 10-byte portIdentity of this node, and (level 1) of the only master to follow. */
void gc_own_identity(uint8_t id[10]);
void gc_master_identity(uint8_t id[10]);

#endif
