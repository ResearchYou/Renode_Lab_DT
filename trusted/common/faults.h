/* The rig's fault schedule, one place for the trusted CMU firmware, the host twin
 * (trusted/tools/host_twin) and, by test, the constants of trusted/tools/check_bms.py.
 * Times are the trusted node's own microseconds or physics ticks of 10 ms. */
#ifndef FAULTS_H
#define FAULTS_H

/* F4: the link n2-n3 is broken both ways. */
#define F4_START_US 22000000u
#define F4_END_US 22800000u

/* F5: the first READ_ALL answered after this; n4's cell 1 reads 2500 mV, and the CRC is broken by
 * n1 on the answer that carries this value, whatever the BMU's timing. */
#define F5_AFTER_US 10000000u
#define F5_BAD_CELL_MV 2500u

/* F8: the first READ_ALL answer n2 forwards after this and after F5's is dropped. More than one
 * 100 ms slot and a retry after F5, or the two faults meet in one slot for half of the phases and
 * the BMU never receives F5's bad answer. */
#define F8_AFTER_US 10150000u
#define F5_IN_ANSWER(payload) ((payload)[2] == (F5_BAD_CELL_MV >> 8) && (payload)[3] == (F5_BAD_CELL_MV & 0xFFu))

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
/* F10: a sagging sense harness. Cell 7 reads 4.185 V (charge table: 2 A), later cell 6 reads
 * 2.950 V (discharge table: 10 A). Neither reaches a protection threshold (4.200, 2.850 V). */
#define F10_HIGH_CELL 2
#define F10_HIGH_MV 4185u
#define F10_HIGH_START_TICK 2700u
#define F10_HIGH_END_TICK 2800u
#define F10_LOW_CELL 1
#define F10_LOW_MV 2950u
#define F10_LOW_START_TICK 2860u
#define F10_LOW_END_TICK 2960u

#endif
