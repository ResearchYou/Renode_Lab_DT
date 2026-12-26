/* The modules of the on-board computer, called by the given main.c and by the host tests.
 * Given file: the harness replaces it before every build. */
#ifndef OBC_MODULES_H
#define OBC_MODULES_H

#include "obc_bench.h"

#define OBC_APID 0x2Au
#define TC_LEN 20u      /* bytes of one telecommand */
#define TLM_MAX 20u     /* bytes of the longest telemetry packet */
#define ACK_DATA_LEN 5u /* counter (u32, big-endian), code */
#define HK_DATA_LEN 10u /* mode, SoC, rate (u16 BE), switches, sun, last accepted counter (u32 BE) */

enum obc_mode { MODE_SAFE = 0, MODE_DETUMBLE = 1, MODE_NOMINAL = 2 };
enum tlm_service { TLM_ACK = 1, TLM_HK = 2 };
enum tc_opcode { TC_NOOP = 0, TC_SET_MODE = 1, TC_RESERVED = 2 };
enum tc_code {
	TC_OK = 0,
	TC_BAD_LENGTH = 1,
	TC_BAD_APID = 2,
	TC_BAD_MAC = 3,
	TC_BAD_COUNTER = 4,
	TC_BAD_OPCODE = 5,
	TC_REFUSED = 6, /* refused in this state */
};

struct ccsds_hdr {
	uint8_t version, type, sec_hdr, seq_flags;
	uint16_t apid, seq_count, length; /* length = data bytes - 1 */
};

struct tc_state {
	uint8_t key[16];
	uint32_t last_counter;
	enum obc_mode mode; /* set by main.c before each tc_check */
	uint8_t soc;        /* last reported, 0.5 %; set by main.c before each tc_check */
};

struct tc {
	uint32_t counter;
	uint8_t opcode, arg;
};

/* The latest values of the units. modes_step() is called once for every report that arrives, and
 * once every 50 ms; a `*_new` flag is true in the one call that follows that report. */
struct obc_inputs {
	uint8_t soc;      /* reported state of charge, 0.5 % */
	bool sun;
	uint8_t switches; /* true switch states: bit 0 ADCS, 1 HEATER, 2 PAYLOAD */
	uint8_t payload_w10, array_w10;              /* power, 0.1 W */
	uint16_t eclipse_entry_ds, eclipse_exit_ds;  /* from now, 0.1 s */
	uint16_t rate_x100;                          /* body rate, 0.01 deg/s */
	bool eps_new, orbit_new, rate_new;
	bool leave_safe;  /* true in the one call after an accepted SET_MODE DETUMBLE */
};

struct switches {
	bool adcs, heater, payload;
};

struct modes {
	enum obc_mode mode;
	uint8_t calm, fast; /* consecutive rate reports below 2.00 and above 5.00 deg/s */
	uint32_t spare[8];  /* yours */
};

struct planner {
	bool on;
	uint32_t spare[8];
};

struct fault {
	uint32_t spare[16];
};

struct fault_out {
	bool payload_off, adcs_off; /* keep this load off */
};

/* Build a telemetry packet with the sequence count *seq and move *seq to the next one. */
size_t ccsds_build(uint8_t *out, uint8_t service, const uint8_t *data, size_t n, uint16_t *seq);
/* 0 if the n bytes are one packet whose length field agrees with n. */
int ccsds_parse(const uint8_t *p, size_t n, struct ccsds_hdr *h);
/* Judge one telecommand; out->counter is what the ACK carries, also for a refused one. */
enum tc_code tc_check(struct tc_state *s, const uint8_t *p, size_t n, struct tc *out);
enum obc_mode modes_step(struct modes *m, const struct obc_inputs *in);
struct switches modes_switches(enum obc_mode mode, const struct obc_inputs *in, bool payload_ok);
void hk_fill(uint8_t *out, const struct obc_inputs *in, enum obc_mode mode, uint32_t counter);
bool planner_payload(struct planner *p, const struct obc_inputs *in); /* level 2 */
bool record_load(struct obc_record *r);                               /* level 2 */
void record_store(const struct obc_record *r);                        /* level 2 */
struct fault_out fault_step(struct fault *f, const struct obc_inputs *in, uint32_t now_ms); /* level 2 */

#endif
