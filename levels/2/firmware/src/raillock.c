/* The interlocking: one look at the yard every 10 ms.  A look reads every input once and decides
 * everything from that picture, because a circuit read twice in one look can give two answers. */
#include <zephyr/kernel.h>

#include "rl.h"

#define LOOK_MS 10
/* "failed" is due 6.0 to 6.1 s after the drive: aim at the middle */
#define FAILED_AFTER_US (RL_TIMEOUT_US + 50000)
/* TODO(level 2): the 8 s cancel lock and the 1 s free rule */

/* WANTING: set, its point not yet detected.  PROVED: may show green.  PASSED: its train is
 * behind the signal, which therefore stays red however free the sections read later. */
enum state { IDLE, WANTING, PROVED, PASSED };
/* TODO(level 2): a cancelled route */

struct route {
	enum state state;
	uint32_t n;             /* the request that set it, for a later "failed" */
	int64_t since;          /* when it was set, which is when its drive began */
	unsigned int held;      /* the sections it still locks */
	unsigned int seen;      /* the sections its train has occupied */
};

struct inputs {
	int64_t now;
	unsigned int free;      /* bit s: circuit s reads free */
	int det[RL_POINTS][2];  /* [point][reverse] */
	int open;
	struct rl_request req;
};

static struct route routes[RL_ROUTES + 1];
static int driven[RL_POINTS];   /* -1 off, else the direction: 0 normal, 1 reverse */
static unsigned int lit;        /* bit per signal that shows green */
static unsigned int shown;      /* the panel */
/* TODO(level 2): what the 1 s free rule has to remember per section */

/* the far section of each route; the near one is always the point's */
static const int last_of[RL_ROUTES + 1] = {
	0, RL_M, RL_L, RL_M, RL_L, RL_AW, RL_AW, RL_AE, RL_AE,
};
static const int signal_of[RL_ROUTES + 1] = {
	0, RL_SIG_SW, RL_SIG_SW, RL_SIG_SE, RL_SIG_SE,
	RL_SIG_M1, RL_SIG_L1, RL_SIG_M2, RL_SIG_L2,
};

static int point_of(int r)
{
	return rl_points_need(r, RL_P1) ? RL_P1 : RL_P2;
}

static int first_of(int r)
{
	return point_of(r) == RL_P1 ? RL_T1 : RL_T2;
}

static unsigned int sections_of(int r)
{
	return BIT(first_of(r)) | BIT(last_of[r]);
}

static unsigned int locked_mask(void)
{
	unsigned int mask = 0;

	for (int r = 1; r <= RL_ROUTES; r++) {
		mask |= routes[r].held;
	}
	return mask;
}

static void give_back(int r)
{
	routes[r].state = IDLE;
	routes[r].held = 0;
}

static void read_inputs(struct inputs *in)
{
	/* the desk first: what is read after it cannot be older than the request */
	in->open = rl_request(&in->req);
	in->now = (int64_t)rl_now_us();
	in->free = 0;
	for (int s = 0; s < RL_SECTIONS; s++) {
		if (rl_tc(s)) {
			in->free |= BIT(s);
		}
	}
	for (int p = 0; p < RL_POINTS; p++) {
		in->det[p][0] = rl_det(p, 0);
		in->det[p][1] = rl_det(p, 1);
	}
	/* TODO(level 2): which circuits count as free */
}

/* TODO(level 2): cancel: at once with nobody in the approach, else the lock */
/* A request is accepted or refused in the look that sees it; none is kept for later. */
static void handle_request(const struct inputs *in)
{
	int r = in->req.route;

	/* TODO(level 2): cancel requests; a request counts free as the release does */
	if (in->req.op != RL_SET || !rl_admits(r, in->free) || (sections_of(r) & locked_mask())) {
		rl_answer(in->req.n, RL_REFUSED);
		return;
	}
	rl_answer(in->req.n, RL_ACCEPTED);
	routes[r] = (struct route){ .state = WANTING, .n = in->req.n, .since = in->now,
				    .held = sections_of(r) };
}

static void step_route(const struct inputs *in, int r)
{
	struct route *rt = &routes[r];
	int p = point_of(r);

	rt->seen |= sections_of(r) & ~in->free;
	if (rt->state == WANTING) {
		if (in->det[p][rl_points_need(r, p) - 1]) {
			rt->state = PROVED;
		} else if (in->now - rt->since >= FAILED_AFTER_US) {
			rl_answer(rt->n, RL_FAILED);
			give_back(r);
			return;
		}
	}
	if ((rt->state == WANTING || rt->state == PROVED) && (rt->seen & BIT(first_of(r)))) {
		rt->state = PASSED;
	}
	/* TODO(level 2): release section by section behind the train; the cancel lock */
	/* the whole route at once, when its train has been in the far section and left it */
	if ((rt->seen & BIT(last_of[r])) && rl_admits(r, in->free)) {
		give_back(r);
	}
}

/* A drive is on only while a route waits for its point and no train is on it. */
static void drive_points(const struct inputs *in)
{
	for (int p = 0; p < RL_POINTS; p++) {
		int want = -1;

		for (int r = 1; r <= RL_ROUTES; r++) {
			if (routes[r].state == WANTING && point_of(r) == p &&
			    (in->free & BIT(first_of(r)))) {
				want = rl_points_need(r, p) - 1;
			}
		}
		if (want != driven[p]) {
			rl_drive(p, want >= 0, want > 0);
			driven[p] = want;
		}
	}
}

/* The aspect function alone would turn green again behind the train: the route has to be in
 * the state that may show it. */
static void show_signals(const struct inputs *in)
{
	unsigned int green = 0;

	for (int r = 1; r <= RL_ROUTES; r++) {
		if (routes[r].state == PROVED &&
		    rl_aspect(r, in->det[RL_P1][0], in->det[RL_P1][1], in->det[RL_P2][0],
			      in->det[RL_P2][1], in->free)) {
			green |= BIT(signal_of[r]);
		}
	}
	for (int s = 0; s < RL_SIGNALS; s++) {
		if ((green ^ lit) & BIT(s)) {
			rl_green(s, (green & BIT(s)) != 0);
		}
	}
	lit = green;
}

static void show_panel(void)
{
	unsigned int mask = locked_mask();

	if (mask != shown) {
		shown = mask;
		rl_locks(mask);
	}
}

void rl_start(void)
{
	for (int p = 0; p < RL_POINTS; p++) {
		driven[p] = -1;
		rl_drive(p, 0, 0);
	}
	for (int s = 0; s < RL_SIGNALS; s++) {
		rl_green(s, 0);
	}
	rl_locks(0);
}

void rl_scan(void)
{
	struct inputs in;

	k_msleep(LOOK_MS);
	read_inputs(&in);
	if (in.open) {
		handle_request(&in);
	}
	for (int r = 1; r <= RL_ROUTES; r++) {
		if (routes[r].state != IDLE) {
			step_route(&in, r);
		}
	}
	drive_points(&in);
	show_signals(&in);
	show_panel();
}
