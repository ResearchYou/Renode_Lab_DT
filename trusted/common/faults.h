/* The rig's fault schedule, one place for the trusted CMU firmware, the host twin
 * (trusted/tools/host_twin) and, by test, the constants of trusted/tools/check_bms.py.
 * Times are the trusted node's own microseconds or physics ticks of 10 ms. They are the fixed
 * stimulus, seed 0: the nodes read `stimulus` (stimulus.h), where the seed of the run moves them. */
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
/* X(name, cell 0..3, reported mV, member of `stimulus`, first and last tick counted from it)
 * F7: cell 5 reads the over-voltage threshold itself in the hill climb.
 * F10: a sagging sense harness. Cell 7 reads 1 mV under the 2 A step of the charge table, then the
 * step; cell 6 reads the middle of each sloped leg of the discharge table (40 A, then 10 A). None
 * of the four reaches a protection threshold (4.200 and 2.850 V). */
#define F7_START_TICK 3340u
#define F10_START_TICK 2700u
#define SENSE_FAULTS(X)                                                                            \
	X("F7", 0, 4200u, f7_tick, 0u, 200u)                                                       \
	X("F10 4179mV", 2, 4179u, f10_tick, 0u, 40u)                                               \
	X("F10 4180mV", 2, 4180u, f10_tick, 50u, 100u)                                             \
	X("F10 3050mV", 1, 3050u, f10_tick, 160u, 200u)                                            \
	X("F10 2950mV", 1, 2950u, f10_tick, 210u, 260u)

#endif
