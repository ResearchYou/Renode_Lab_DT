/* What your functions remember between calls. All zeros is the state at power-on.
 *
 * This file is yours.
 */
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
	int good;
};

/* Level 2: replace `unused` with what each part has to remember. */
struct filter {
	int unused;
};

struct masters {
	int unused;
};

#endif
