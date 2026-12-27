/* The level 2 control loop: the plan of level 1 on a clock disciplined to corridor time, with
 * the plan change, preemption, silence and lamp fault of the trusted centre.
 *
 * A 1 ms loop on absolute times of this controller's clock. Phase durations and the corridor
 * grid are read from a second, disciplined clock: the first SYNC sets it, afterwards only its
 * rate moves. A MAIN green starts on the grid (WAIT_ALIGN holds all red until then) and CROSS
 * green ends where its yellow and all red reach the next grid point.
 *
 * The "col:" comments say which requirement the code below them belongs to (see
 * trusted/tools/typed_lines.py).
 */
#include "corridor.h"

#define STARTUP_FLASH_MS 1500
#define STARTUP_ALLRED_MS 500
#define FLASH_HALF_MS 50
#define WALK_MS 300
#define DEBOUNCE_MS 25    /* the contact bounces for at most 20 ms */
#define PED_GAP_MS 50     /* red between two pedestrian phases */
#define PED_MARGIN_MS 10  /* the clearance ends this long before MAIN green */
#define AFTER_CROSS_MS 400 /* CROSS yellow and all-red */

/* col: clock */
#define SLEW_MAX_PPM 600   /* the largest rate correction allowed */
#define FREQ_MAX_PPM 400   /* more than the worst crystal */
#define FREQ_PPM_PER_MS 20 /* the integral part of the correction, per SYNC */
#define SILENCE_MS 2500    /* no SYNC for this long: run on the frequency estimate */

/* col: plan */
#define CUT_GREEN_MS 1300  /* a command cuts no green before this (the minimum is 1000) */

/* col: bus */
#define BYTE_GAP_MS 50     /* a longer pause inside a frame: start over */

struct receiver {
	uint8_t buf[FRAME_MAX_LEN];
	size_t len;
	int64_t last_ms;
};

static uint32_t be32(const uint8_t *b)
{
	return (uint32_t)b[0] << 24 | (uint32_t)b[1] << 16 | (uint32_t)b[2] << 8 | b[3];
}

/* The next good frame for this node or for all: 1, *f and the uptime of its last byte. */
static int bus_frame(struct receiver *r, uint32_t node, struct frame *f, int64_t *t_ms)
{
	uint8_t byte;
	int64_t at;

	while (uv_bus_get(&byte, &at)) {
		if (at - r->last_ms > BYTE_GAP_MS) {
			r->len = 0;
		}
		r->last_ms = at;
		r->buf[r->len++] = byte;
		if (r->len < 3 || (r->buf[2] <= FRAME_MAX_PAYLOAD && r->len < 5u + r->buf[2])) {
			continue;
		}
		int bad = frame_parse(r->buf, r->len, f);

		r->len = 0;
		if (!bad && (f->addr == FRAME_ADDR_BROADCAST || f->addr == FRAME_ADDR_NODE0 + node)) {
			*t_ms = at;
			return 1;
		}
	}
	return 0;
}

/* col: clock */
struct corridor_clock {
	int64_t ns;       /* corridor time */
	int64_t local_ms; /* the uptime it has been advanced to */
	int64_t sync_ms;  /* the uptime of the last SYNC */
	int32_t freq_ppm; /* estimate of what the crystal needs */
	int32_t rate_ppm; /* the correction in force */
	int synced;
};

static int32_t limit(int32_t v, int32_t max)
{
	return v > max ? max : v < -max ? -max : v;
}

/* Advance the clock to this uptime; corridor time in ms. */
static int64_t clock_at(struct corridor_clock *c, int64_t local_ms)
{
	if (local_ms - c->sync_ms > SILENCE_MS) {
		c->rate_ppm = c->freq_ppm;
	}
	/* 1 ms is 10^6 ns, so 1 ppm is 1 ns per ms */
	c->ns += (local_ms - c->local_ms) * (1000000 + c->rate_ppm);
	c->local_ms = local_ms;
	return c->ns / 1000000;
}

static void clock_sync(struct corridor_clock *c, uint32_t corridor_ms, int64_t rx_ms)
{
	/* what the clock showed when the frame arrived; the stamp is cut to a whole ms */
	int64_t err_ns = c->ns - (c->local_ms - rx_ms) * 1000000 + 500000 -
			 (int64_t)corridor_ms * 1000000;
	int32_t err_ms;

	c->sync_ms = rx_ms;
	if (!c->synced) {
		c->ns -= err_ns; /* acquisition, during start-up: no grid is in use yet */
		c->synced = 1;
		return;
	}
	err_ms = (int32_t)((err_ns + (err_ns > 0 ? 500000 : -500000)) / 1000000);
	c->freq_ppm = limit(c->freq_ppm - FREQ_PPM_PER_MS * err_ms, FREQ_MAX_PPM);
	c->rate_ppm = limit(c->freq_ppm + slew_ppm(err_ms), SLEW_MAX_PPM);
}

/* The next start of MAIN green on the corridor grid, now or later. */
static int64_t next_grid(const struct plan *p, uint32_t node, int64_t now)
{
	uint32_t in = corridor_phase((uint32_t)now, p->offset_ms[node], p->cycle_ms);

	return in == 0 ? now : now + p->cycle_ms - in;
}

/* How long a CROSS green that began at start lasts, to end on the grid. */
static uint32_t cross_to_grid(const struct plan *p, uint32_t node, int64_t start)
{
	uint32_t in = corridor_phase((uint32_t)start, p->offset_ms[node], p->cycle_ms);

	if (in + CUT_GREEN_MS + AFTER_CROSS_MS > p->cycle_ms) {
		return CUT_GREEN_MS;
	}
	return p->cycle_ms - AFTER_CROSS_MS - in;
}

/* col: plan */
struct commands {
	struct plan next; /* a new plan, taken at the next cycle boundary */
	int plan_waiting;
	int preempt;      /* the commanded group, -1 none */
	int rejoin;       /* released: end this green and go back to the grid */
};

static void command(struct commands *c, const struct frame *f)
{
	if (plan_decode(f, &c->next) == 0) {
		c->plan_waiting = 1;
	} else if (f->type == FRAME_TYPE_PREEMPT && f->len == 1) {
		c->preempt = f->payload[0] & 1;
	} else if (f->type == FRAME_TYPE_RELEASE && f->len == 1 && c->preempt >= 0) {
		c->preempt = -1;
		c->rejoin = 1;
	}
}

static int green_group(enum phase ph)
{
	return ph == PH_G_MAIN ? 0 : ph == PH_G_CROSS ? 1 : -1;
}

/* The commanded green is held until the release. */
static int hold_green(const struct commands *c, enum phase ph)
{
	return c->preempt >= 0 && green_group(ph) == c->preempt;
}

/* A green that a command wants ended early. */
static int leave_green(const struct commands *c, enum phase ph)
{
	if (green_group(ph) < 0 || hold_green(c, ph)) {
		return 0;
	}
	return c->preempt >= 0 || c->plan_waiting || c->rejoin;
}

/* After an all red: the commanded green, the grid, or the sequence's own next phase. */
static enum phase after_all_red(const struct commands *c, enum phase next)
{
	if (c->preempt >= 0) {
		return c->preempt ? PH_G_CROSS : PH_G_MAIN;
	}
	return c->plan_waiting || c->rejoin ? PH_WAIT_ALIGN : next;
}

/* col: base */
void uv_control(const struct uv_cfg *cfg)
{
	struct plan plan = cfg->plan;
	const int64_t clear_ms = clearance_ms(cfg->width_mm);
	enum phase ph = PH_FLASH_START;
	int64_t local = uv_now_ms();
	int64_t now = local;
	int64_t phase_start = now, ped_start = 0, ped_free = 0;
	int64_t edge_at = local;
	int raw = 0, pressed = 0, pending = 0;
	uint8_t ped = PED_NONE;
	/* col: clock */
	struct corridor_clock clk = { .ns = local * 1000000, .local_ms = local, .sync_ms = local };
	int64_t grid_at = 0;
	/* col: bus */
	struct receiver rx = { .len = 0 };
	/* col: plan */
	struct commands cmd = { .preempt = -1 };

	/* col: base */
	for (;; uv_sleep_until_ms(++local)) {
		struct uv_edge e;
		/* col: bus */
		struct frame f;
		int64_t at;
		/* col: base */
		int flash = 0;

		/* one request per press: the level must hold for DEBOUNCE_MS */
		while (uv_button_get(&e)) {
			raw = e.level;
			edge_at = e.t_ms;
		}
		if (raw != pressed && local - edge_at >= DEBOUNCE_MS) {
			pressed = raw;
			pending += pressed;
		}

		/* col: clock */
		now = clock_at(&clk, local);
		/* col: bus */
		while (bus_frame(&rx, cfg->node, &f, &at)) {
			if (f.type == FRAME_TYPE_SYNC && f.len == 4) {
				/* col: clock */
				clock_sync(&clk, be32(f.payload), at);
				now = clock_at(&clk, local);
			} else if (f.type == FRAME_TYPE_RESET && f.len == 1) {
				ph = PH_FLASH_START;
				phase_start = now;
				ped = PED_NONE;
				cmd.preempt = -1;
				cmd.rejoin = 0;
			} else {
				/* col: plan */
				command(&cmd, &f);
			}
		}
		/* col: clock */
		/* a lamp fault: fail-safe flash, left only by RESET */
		while (uv_fault_get(&e)) {
			if (e.level) {
				ph = PH_FAIL_FLASH;
				phase_start = now;
				ped = PED_NONE;
			}
		}

		/* col: base */
		const enum phase was = ph;
		const int64_t elapsed = now - phase_start;
		enum phase next;
		int consume = 0;

		if (ph == PH_FLASH_START && elapsed >= STARTUP_FLASH_MS) {
			ph = PH_ALLRED_START;
		} else if (ph == PH_ALLRED_START && elapsed >= STARTUP_ALLRED_MS) {
			/* col: clock */
			ph = PH_WAIT_ALIGN;
		} else if (ph == PH_WAIT_ALIGN) {
			if (now >= grid_at) {
				ph = PH_G_MAIN;
			}
			/* col: plan */
			if (cmd.preempt >= 0) {
				ph = after_all_red(&cmd, ph);
			}
		} else if (leave_green(&cmd, ph) && elapsed >= CUT_GREEN_MS && ped == PED_NONE) {
			ph = ph == PH_G_CROSS ? PH_Y_CROSS : PH_Y_MAIN;
		} else if (!hold_green(&cmd, ph)) {
			/* col: clock */
			struct plan running = plan;

			running.cross_ms = cross_to_grid(&plan, cfg->node, phase_start);
			/* col: base */
			if (seq_step(ph, elapsed, pending, &running, cfg->width_mm, &next, &consume)) {
				/* col: plan */
				if (ph == PH_AR_MAIN || ph == PH_AR_CROSS) {
					ph = after_all_red(&cmd, next);
					consume = ph == next ? consume : 0;
				} else {
					/* col: base */
					ph = next;
				}
			}
		}
		if (ph != was) {
			phase_start = now;
		}
		/* col: clock */
		if (ph == PH_WAIT_ALIGN && (ph != was || cmd.plan_waiting)) {
			/* col: plan */
			if (cmd.plan_waiting) {
				plan = cmd.next;
				cmd.plan_waiting = 0;
			}
			cmd.rejoin = 0;
			/* col: clock */
			grid_at = next_grid(&plan, cfg->node, now);
		}

		/* col: base */
		/* A request that arrives during CROSS green is served at once if the walk and
		 * the clearance still end before MAIN green; otherwise at the next CROSS green. */
		if (ph == PH_G_CROSS && ped == PED_NONE && pending > 0 && now >= ped_free &&
		    /* col: plan */
		    !leave_green(&cmd, ph) &&
		    /* col: base */
		    (int64_t)cross_to_grid(&plan, cfg->node, phase_start) - (now - phase_start) +
			    AFTER_CROSS_MS >= WALK_MS + clear_ms + PED_MARGIN_MS) {
			consume = 1;
		}
		if (consume && ped == PED_NONE && now >= ped_free) {
			pending--;
			ped = PED_WALK;
			ped_start = now;
		}
		if (ped != PED_NONE) {
			int64_t since = now - ped_start;

			if (since >= WALK_MS + clear_ms) {
				ped = PED_NONE;
				ped_free = now + PED_GAP_MS;
			} else if (since >= WALK_MS) {
				ped = PED_CLEAR;
				/* dark first: the walk ends where the flashing starts */
				flash = (since - WALK_MS) / FLASH_HALF_MS % 2 != 0;
			}
		}
		if (ph == PH_FLASH_START || ph == PH_FAIL_FLASH) {
			flash = (now - phase_start) / FLASH_HALF_MS % 2 == 0;
		}
		uv_lamps(seq_aspects(ph, ped, flash, 0, clear_ms));
	}
}
