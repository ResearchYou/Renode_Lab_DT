/* Smoke: the reference policy of yard.py (class Fw), one look every 10 ms with an absolute
 * deadline.  Switches (one a row): RL_LOOK95 (with RL_PHASE_US), RL_GREEN_BEFORE_DET,
 * RL_NO_POINT_STOP, RL_NO_ROUTE_LOCK, RL_IGNORES_OCCUPIED, RL_NO_POINT_TIMEOUT, and at level 2
 * RL_NO_DEBOUNCE, RL_RELEASE_WITHOUT_NEXT, RL_RELEASE_WHOLE_L2, RL_CANCEL_IMMEDIATE,
 * RL_GREEN_ON_POINT_LOSS.  RL_LEVEL is 1 or 2.
 * Right designs: RL_STATED_TIMES (6, 8 and 1 s as the rules say them instead of the middle of each
 * window; RL_LOOK95 takes them too) and RL_ANSWER_LAST (the answer is the last write of a look,
 * 5 ms after the others).
 * RL_REBOOT is not a row: it resets the processor once at 5 s, to show what a reset does. */
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/reboot.h>

#include "rl.h"

#ifdef RL_LOOK95
#define PERIOD_US 95000
#define FIRST_US RL_PHASE_US
#else
#define PERIOD_US 10000
#define FIRST_US 10000
#endif

#ifdef RL_GREEN_BEFORE_DET
#define GREEN_BEFORE_DET 1
#else
#define GREEN_BEFORE_DET 0
#endif
#ifdef RL_NO_POINT_STOP
#define NO_POINT_STOP 1
#else
#define NO_POINT_STOP 0
#endif
#ifdef RL_NO_ROUTE_LOCK
#define NO_ROUTE_LOCK 1
#else
#define NO_ROUTE_LOCK 0
#endif
#ifdef RL_IGNORES_OCCUPIED
#define IGNORES_OCCUPIED 1
#else
#define IGNORES_OCCUPIED 0
#endif
#ifdef RL_NO_POINT_TIMEOUT
#define NO_POINT_TIMEOUT 1
#else
#define NO_POINT_TIMEOUT 0
#endif

#ifdef RL_NO_DEBOUNCE
#define NO_DEBOUNCE 1
#else
#define NO_DEBOUNCE 0
#endif
#ifdef RL_RELEASE_WITHOUT_NEXT
#define RELEASE_WITHOUT_NEXT 1
#else
#define RELEASE_WITHOUT_NEXT 0
#endif
#ifdef RL_RELEASE_WHOLE_L2
#define RELEASE_WHOLE_L2 1
#else
#define RELEASE_WHOLE_L2 0
#endif
#ifdef RL_CANCEL_IMMEDIATE
#define CANCEL_IMMEDIATE 1
#else
#define CANCEL_IMMEDIATE 0
#endif
#ifdef RL_GREEN_ON_POINT_LOSS
#define GREEN_ON_POINT_LOSS 1
#else
#define GREEN_ON_POINT_LOSS 0
#endif

#if defined(RL_STATED_TIMES) || defined(RL_LOOK95)
#define FREE_WAIT_US RL_FREE_US
#define FAILED_AFTER_US RL_TIMEOUT_US
#define LOCK_US RL_CANCEL_LOCK_US
#else                                   /* the middle of 1.0..1.5, 6.0..6.1 and 8.0..8.5 s */
#define FREE_WAIT_US 1250000
#define FAILED_AFTER_US 6050000
#define LOCK_US 8250000
#endif
#define NONE (-1000000000000000LL)
#define SEC_BIT(s) (1u << (s))

static const int secs_of[RL_ROUTES + 1][2] = {
	{0, 0}, {RL_T1, RL_M}, {RL_T1, RL_L}, {RL_T2, RL_M}, {RL_T2, RL_L},
	{RL_T1, RL_AW}, {RL_T1, RL_AW}, {RL_T2, RL_AE}, {RL_T2, RL_AE},
};
static const int approach_of[RL_ROUTES + 1] = {
	0, RL_AW, RL_AW, RL_AE, RL_AE, RL_M, RL_L, RL_M, RL_L,
};
static const int signal_of[RL_ROUTES + 1] = {
	0, RL_SIG_SW, RL_SIG_SW, RL_SIG_SE, RL_SIG_SE,
	RL_SIG_M1, RL_SIG_L1, RL_SIG_M2, RL_SIG_L2,
};

struct route {
	uint32_t n;
	int64_t drive_start;            /* NONE: not driven */
	int64_t req_t;
	int64_t cancel_time;
	int cancelled, cancel_entered;
	unsigned int locked, seen;
	int proved, needed_move, had_proved, signal, passed, was_green, failed;
};

static struct route routes[RL_ROUTES + 1];
static int order[RL_ROUTES], n_active;  /* in the order the routes were accepted */
static int drive_cmd[RL_POINTS];
static unsigned int panel = ~0u;
static int64_t next_us;
static int64_t free_since[RL_SECTIONS];
static int prev_tc[RL_SECTIONS] = {1, 1, 1, 1, 1, 1};
#ifdef RL_REBOOT
static __noinit uint32_t rebooted;
#endif

#ifdef RL_ANSWER_LAST
static struct { uint32_t n; enum rl_answer st; } late[RL_ROUTES + 1];
static int n_late;

static void answer(uint32_t n, enum rl_answer st)
{
	late[n_late].n = n;
	late[n_late++].st = st;
}

static void answer_now(void)
{
	if (n_late) {
		k_busy_wait(5000);
	}
	for (int i = 0; i < n_late; i++) {
		rl_answer(late[i].n, late[i].st);
	}
	n_late = 0;
}
#else
#define answer rl_answer
#define answer_now()
#endif

static int point_of(int r)
{
	return rl_points_need(r, RL_P1) ? RL_P1 : RL_P2;
}

static int reverse_of(int r)
{
	return rl_points_need(r, point_of(r)) == 2;
}

static int active(int r)
{
	for (int i = 0; i < n_active; i++) {
		if (order[i] == r) {
			return 1;
		}
	}
	return 0;
}

static void set_drive(int p, int on, int reverse)
{
	if (on) {
		drive_cmd[p] = 1;
		rl_drive(p, 1, reverse);
	} else if (drive_cmd[p]) {
		drive_cmd[p] = 0;
		rl_drive(p, 0, 0);
	}
}

static void stop_drive_if_unused(int p)
{
	for (int i = 0; i < n_active; i++) {
		struct route *st = &routes[order[i]];

		if (!st->failed && !st->cancelled && point_of(order[i]) == p && st->drive_start != NONE &&
		    !st->proved) {
			return;
		}
	}
	set_drive(p, 0, 0);
}

static void set_sig(int r, int val)
{
	struct route *st = &routes[r];

	if (!active(r) || st->signal == val) {
		return;
	}
	st->signal = val;
	rl_green(signal_of[r], val);
}

static unsigned int locked_mask(void)
{
	unsigned int m = 0;

	for (int i = 0; i < n_active; i++) {
		m |= routes[order[i]].locked;
	}
	return m;
}

static void publish_panel(void)
{
	unsigned int m = locked_mask();

	if (m != panel) {
		panel = m;
		rl_locks(m);
	}
}

static void drop_route(int r)
{
	int i, k = 0;

	for (i = 0; i < n_active; i++) {
		if (order[i] != r) {
			order[k++] = order[i];
		}
	}
	n_active = k;
}

static void remove_route(int r)
{
	int cancelled = routes[r].cancelled;

	drop_route(r);
	if (!cancelled) {
		stop_drive_if_unused(point_of(r));
	}
	publish_panel();
}

static void start_drive(int64_t t, int r)
{
	struct route *st = &routes[r];

	if (st->drive_start != NONE || st->proved) {
		return;
	}
	st->drive_start = t;
	set_drive(point_of(r), 1, reverse_of(r));
}

static int all_free(int r)
{
	return rl_tc(secs_of[r][0]) && rl_tc(secs_of[r][1]);
}

/* free long enough to release or to grant: at level 2 after the wait */
static int free_valid(int64_t t, int s)
{
	if (!rl_tc(s)) {
		return 0;
	}
	return RL_LEVEL == 1 || NO_DEBOUNCE || t - free_since[s] >= FREE_WAIT_US;
}

/* level 2: a section is given back when the train was there, it is free long enough and the
 * next one is occupied (or it is the last) */
static void release_behind(int64_t t, int r)
{
	struct route *st = &routes[r];

	for (int i = 0; i < 2; i++) {
		int s = secs_of[r][i];

		if (!(st->locked & SEC_BIT(s)) || !(st->seen & SEC_BIT(s)) || !free_valid(t, s)) {
			continue;
		}
		if (RELEASE_WITHOUT_NEXT || i == 1 || !rl_tc(secs_of[r][i + 1])) {
			st->locked &= ~SEC_BIT(s);
		}
	}
	if (!st->locked) {
		remove_route(r);
	}
}

static void note_seen(int r)
{
	for (int i = 0; i < 2; i++) {
		if (!rl_tc(secs_of[r][i])) {
			routes[r].seen |= SEC_BIT(secs_of[r][i]);
		}
	}
}

static void step_cancelled(int64_t t, int r)
{
	struct route *st = &routes[r];

	set_sig(r, 0);
	note_seen(r);
	if (!all_free(r)) {
		st->cancel_entered = 1;
	}
	if (st->cancel_entered) {
		release_behind(t, r);
		return;
	}
	if (t - st->cancel_time >= LOCK_US) {
		st->locked = 0;
		remove_route(r);
	}
}

static void step_route(int64_t t, int r)
{
	struct route *st = &routes[r];
	int p = point_of(r);
	int ok, want;

	if (st->cancelled) {
		step_cancelled(t, r);
		return;
	}
	if (st->failed) {
		set_sig(r, 0);
		return;
	}
	if (st->needed_move && st->drive_start == NONE && !st->proved) {
		start_drive(t, r);
	}
	ok = rl_det(p, reverse_of(r));
	if (ok) {
		if (!st->proved) {
			st->proved = 1;
			st->had_proved = 1;
		}
		if (!NO_POINT_STOP) {
			stop_drive_if_unused(p);
		}
	} else {
		if (st->proved) {
			st->proved = 0;
			set_sig(r, 0);
		}
		if (!st->had_proved && st->drive_start != NONE &&
		    t - st->drive_start >= FAILED_AFTER_US && !NO_POINT_TIMEOUT) {
			st->failed = 1;
			set_drive(p, 0, 0);
			set_sig(r, 0);
			answer(st->n, RL_FAILED);
			st->locked = 0;
			drop_route(r);
			return;
		}
	}
	note_seen(r);
	if (st->signal == 1 && !rl_tc(secs_of[r][0])) {
		st->passed = 1;
	}
	if (GREEN_ON_POINT_LOSS && st->was_green && !ok) {
		want = 1;
	} else {
		want = GREEN_BEFORE_DET ? 1 : (ok && !st->passed && all_free(r));
	}
	if (st->passed) {
		want = 0;
	}
	if (want) {
		st->was_green = 1;
	}
	set_sig(r, want);
	if (RL_LEVEL == 1) {
		if (st->seen && all_free(r)) {
			remove_route(r);
		}
		return;
	}
	if (RELEASE_WHOLE_L2) {
		unsigned int both = SEC_BIT(secs_of[r][0]) | SEC_BIT(secs_of[r][1]);

		if ((st->seen & both) == both && free_valid(t, secs_of[r][0]) &&
		    free_valid(t, secs_of[r][1])) {
			remove_route(r);
		}
		return;
	}
	release_behind(t, r);
}

static void accept_route(int64_t t, uint32_t n, int r)
{
	struct route *st = &routes[r];

	*st = (struct route){ .n = n, .req_t = t, .drive_start = NONE,
			      .locked = SEC_BIT(secs_of[r][0]) | SEC_BIT(secs_of[r][1]) };
	order[n_active++] = r;
	if (rl_det(point_of(r), reverse_of(r))) {
		st->proved = 1;
		st->had_proved = 1;
	} else {
		st->needed_move = 1;
		start_drive(t, r);
	}
	publish_panel();
}

static void handle_request(int64_t t, const struct rl_request *req)
{
	int r = req->route;
	unsigned int want = SEC_BIT(secs_of[r][0]) | SEC_BIT(secs_of[r][1]);
	int p = point_of(r);
	int point_section = p == RL_P1 ? RL_T1 : RL_T2;

	if (req->op == RL_CANCEL) {
		struct route *st = &routes[r];

		if (RL_LEVEL == 1) {
			answer(req->n, RL_REFUSED);
			return;
		}
		answer(req->n, RL_ACCEPTED);
		if (!active(r)) {
			return;
		}
		st->cancelled = 1;
		st->cancel_time = t;
		int train_there = !rl_tc(approach_of[r]);

		set_sig(r, 0);
		if (train_there && !CANCEL_IMMEDIATE) {
			return;
		}
		set_drive(p, 0, 0);
		st->locked = 0;
		remove_route(r);
		return;
	}
	if ((!NO_ROUTE_LOCK && (want & locked_mask())) || active(r)) {
		answer(req->n, RL_REFUSED);
		return;
	}
	if (!IGNORES_OCCUPIED && (!free_valid(t, secs_of[r][0]) || !free_valid(t, secs_of[r][1]) ||
				  !rl_tc(point_section))) {
		answer(req->n, RL_REFUSED);
		return;
	}
	if (drive_cmd[p]) {
		answer(req->n, RL_REFUSED);
		return;
	}
	answer(req->n, RL_ACCEPTED);
	accept_route(t, req->n, r);
}

void rl_start(void)
{
	for (int s = 0; s < RL_SECTIONS; s++) {
		free_since[s] = NONE;
	}
	next_us = FIRST_US;
	publish_panel();
}

void rl_scan(void)
{
	struct rl_request req;
	int64_t t;

	k_sleep(K_TIMEOUT_ABS_US(next_us));
	next_us += PERIOD_US;
	t = (int64_t)rl_now_us();
#ifdef RL_REBOOT
	if (t >= 5000000 && rebooted != 0x5a5aa5a5u) {
		rebooted = 0x5a5aa5a5u;
		printk("RL_REBOOTING t=%lld\n", (long long)t);
		k_msleep(5);
		sys_reboot(SYS_REBOOT_COLD);
	}
#endif
	for (int s = 0; s < RL_SECTIONS; s++) {
		int tc = rl_tc(s);

		if (prev_tc[s] == 0 && tc == 1) {
			free_since[s] = t;
		}
		prev_tc[s] = tc;
	}
	if (rl_request(&req)) {
		handle_request(t, &req);
	}
	for (int i = 0; i < n_active; ) {
		int r = order[i];

		step_route(t, r);
		if (i < n_active && order[i] == r) {
			i++;
		}
	}
	publish_panel();
	answer_now();
}
