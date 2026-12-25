/* The functions you write, called by pmu.c and by the grader's host tests.
 *
 * Given: the grader puts its own copy in place. What your functions remember between calls lives in the
 * structs of src/state.h, which is yours. A struct filled with zeros is a valid start.
 */
#ifndef GRIDSYNC_H
#define GRIDSYNC_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "gridclock.h"

enum ptp_type {
	PTP_SYNC = 0x0,
	PTP_DELAY_REQ = 0x1,
	PTP_FOLLOW_UP = 0x8,
	PTP_DELAY_RESP = 0x9,
	PTP_ANNOUNCE = 0xB,
};

#define PTP_ID_LEN 10     /* portIdentity: 8 bytes clock identity, 2 bytes port number */
#define PTP_REQ_LEN 54    /* length of our Delay_Req */

/* What an Announce says about its grandmaster. */
struct announce {
	uint8_t priority1;
	uint8_t clock_class;
	uint8_t accuracy;
	uint16_t variance;
	uint8_t priority2;
	uint8_t identity[8];
};

struct ptp_msg {
	uint8_t type;                    /* enum ptp_type */
	uint8_t domain;
	uint16_t seq;
	int64_t correction_ns;           /* correctionField in whole ns */
	uint8_t source[PTP_ID_LEN];      /* who sent it */
	uint64_t time_ns;                /* the time stamp of the body, ns since 1970 */
	uint8_t requester[PTP_ID_LEN];   /* Delay_Resp only: whose request it answers */
	struct announce announce;        /* Announce only */
};

/* One finished exchange. */
struct sample {
	int64_t ms_ns; /* t2 - t1 - corrections: master to slave */
	int64_t sm_ns; /* t4 - t3 - correction: slave to master */
};

struct servo_out {
	bool step;       /* true: jump by step_ns; false: run at rate_ppb */
	int64_t step_ns;
	int32_t rate_ppb;
};

#include "state.h" /* yours; it may use the types above */

/* ptp_msg.c */
int ptp_parse(const uint8_t *buf, size_t len, struct ptp_msg *msg); /* 0, or negative if not usable */
size_t ptp_build_delay_req(uint8_t buf[PTP_REQ_LEN], const uint8_t own[PTP_ID_LEN],
			   const uint8_t master[PTP_ID_LEN], uint16_t seq);

/* exchange.c */
void exchange_start(struct exchange *x, const uint8_t own[PTP_ID_LEN], const uint8_t master[PTP_ID_LEN]);
bool exchange_rx(struct exchange *x, const struct ptp_msg *msg, uint64_t rx_ns); /* true: send a request now */
void exchange_sent(struct exchange *x, uint16_t seq, uint64_t t3_ns);
bool exchange_sample(struct exchange *x, struct sample *out); /* true once per finished exchange */
int64_t exchange_offset(const struct sample *s);              /* this clock minus the master's */

/* servo.c: offset_ns is this clock minus the master's; called once per finished exchange */
void servo_update(struct servo *s, int64_t offset_ns, struct servo_out *out);

/* quality.c: called after every servo_update */
enum gc_quality quality_update(struct quality *q, int64_t offset_ns);

#endif
