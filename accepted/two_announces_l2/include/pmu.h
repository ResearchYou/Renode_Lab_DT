/* pmu.c joins the functions of gridsync.h to the hardware. Given. */
#ifndef PMU_H
#define PMU_H

#include <stdint.h>

struct pmu_stats {
	uint32_t frames;   /* taken from the port */
	uint32_t requests; /* Delay_Req sent */
	uint32_t samples;  /* exchanges finished */
	uint32_t steps;
	int64_t offset_ns; /* the last one given to the servo */
	int32_t rate_ppb;
	int quality;
};

extern struct pmu_stats pmu_stats;

void pmu_init(void);
void pmu_wake(void); /* after every interrupt: when frames arrive, and about ten times a second */

#endif
