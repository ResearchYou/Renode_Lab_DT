/* What your functions remember between calls. All zeros is the state at power-on. */
#ifndef STATE_H
#define STATE_H

#include <stdbool.h>
#include <stdint.h>

struct exchange {
	uint8_t own[10];
	uint8_t master[10];
	bool have_sync;      /* a Sync waits for its Follow_Up */
	uint16_t sync_seq;
	uint64_t t2;
	int64_t sync_corr;
	int64_t ms;
	bool have_request;   /* a Delay_Req waits for its answer */
	uint16_t request_seq;
	uint64_t t3;
	bool done;
	int64_t sm;
};

struct servo {
	bool stepped;
	int64_t integral_ppb;
};

struct quality {
	bool locked;
	bool was_locked;
	int good;
};

#define OFFSETS 5
#define DELAYS 8

struct filter {
	int samples;
	int64_t offsets[OFFSETS]; /* rings: sample n is at n % size */
	int64_t delays[DELAYS];
};

#define MASTERS 8

struct master_entry {
	bool used;
	uint8_t source[10];
	uint32_t heard_ms;
	int heard;
	struct announce announce;
};

struct masters {
	struct master_entry entry[MASTERS];
};

#endif
