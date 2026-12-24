/* The rig's fault schedule, one place for the trusted CMU firmware, the host twin
 * (trusted/tools/host_twin) and, by test, the constants of trusted/tools/check_bms.py.
 * Times are the trusted node's own microseconds or physics ticks of 10 ms. */
#ifndef FAULTS_H
#define FAULTS_H

/* F4: the link n2-n3 is broken both ways. */
#define F4_START_US 22000000u
#define F4_END_US 22800000u

/* F5: the first READ_ALL answered after this; n4's cell 1 reads 2500 mV. */
#define F5_AFTER_US 10000000u
#define F5_BAD_CELL_MV 2500u

/* F8: the first READ_ALL answer n2 forwards after this is dropped. */
#define F8_AFTER_US 10050000u

/* F9: module 2 misses the first SNAPSHOT after this. */
#define F9_AFTER_US 18500000u

/* Sense faults of module 2: the encoded record (what the BMU sees) differs from the true cell;
 * SNAP and TRUTH lines keep the true value. */
#define SENSE_MODULE_INDEX 2u
/* F7: cell 5 reads 4.300 V in the hill climb (over-voltage). */
#define F7_CELL 0
#define F7_MV 4300u
#define F7_START_TICK 3340u
#define F7_END_TICK 3540u

#endif
