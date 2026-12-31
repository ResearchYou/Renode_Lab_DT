/* SlideStage smoke firmware (trusted/smoke/smoke): stage.py's Policy(). Plain it follows both
 * levels; -DSS_LEVEL=1|2 selects the level. Compile-time switches (SPEC section 6 / D7):
 *  level 1: no_ramp, accel_30_too_steep, no_pause_on_reversal, creeps_at_start_stop,
 *           ramp_table (accepted)
 *  level 2: homes_on_first_bounce, axes_one_after_another, gentle_stop, ignores_slip,
 *           ramp_table (accepted)
 * The step pulses come from TIM2's update interrupt (registers + IRQ_CONNECT): TIM2's clock on
 * the board and on the twin is 84 MHz, prescaler 83 gives a 1 us tick. One pulse per step; the handler writes
 * the next reload value.
 */
#include <zephyr/kernel.h>
#include <zephyr/irq.h>
#include <zephyr/sys/sys_io.h>
#include <string.h>

#include "ss.h"
#include "ss_pure.h"

#ifndef SS_LEVEL
#define SS_LEVEL 2
#endif

#define TIM2 0x40000000u
#define RCC_APB1ENR 0x40023840u
#define TIM2_IRQ 28
#define TIM2_CR1 0x00
#define TIM2_DIER 0x0C
#define TIM2_SR 0x10
#define TIM2_EGR 0x14
#define TIM2_CNT 0x24
#define TIM2_PSC 0x28
#define TIM2_ARR 0x2C

#define MAX_STEPS 2200
#define HOME_FAST_V 400
#define HOME_FAST_TOTAL 1200
#define MARK_STEPS 578

struct gen {
	volatile int active;
	int kind;               /* 1 move, 2 stop, 3 home fast, 4 home decel */
	int dir;
	int n;
	int idx;
	int due;
	uint32_t ints[MAX_STEPS];
	struct ss_shape sh;
	uint32_t v0, vmax, a;
	int profile;            /* 0 trap, 1 no_ramp, 2 creeps, 3 table, 4 raw */
	int seq_y;
	int dy_dir, dy_total;
	uint32_t scale_num, scale_den;
};

static struct gen gens[2];
static volatile int req_mode;       /* 1 move, 2 home */
static volatile int pending_fault;
static volatile int slip_corrected;
static volatile int home_phase_done;
static int32_t pos[2];
static int last_dir[2];
static int32_t last_step_t[2] = { -100000000, -100000000 };
static int en_state[2];
static int dir_state[2];
static uint32_t t_start_boot;

static int isqrt32(uint32_t x)
{
	uint32_t r = 0, b = 1u << 30;

	while (b > x) {
		b >>= 2;
	}
	while (b) {
		if (x >= r + b) {
			x -= r + b;
			r = (r >> 1) + b;
		} else {
			r >>= 1;
		}
		b >>= 2;
	}
	return r;
}

static void set_en(int ax, int v)
{
	if (en_state[ax] != v) {
		en_state[ax] = v;
		ss_pin_enable(ax, v);
	}
}

static void set_dir(int ax, int d)
{
	if (dir_state[ax] != d) {
		dir_state[ax] = d;
		ss_pin_dir(ax, d > 0 ? 1 : 0);
	}
}

static void arm_timer(uint32_t delay_us)
{
	if (delay_us < 1) {
		delay_us = 1;
	}
	sys_write32(0, TIM2 + TIM2_CR1);
	sys_write32(83, TIM2 + TIM2_PSC);           /* 84 MHz / 84 = 1 MHz */
	sys_write32(delay_us, TIM2 + TIM2_ARR);
	sys_write32(0, TIM2 + TIM2_CNT);
	sys_write32(1, TIM2 + TIM2_DIER);
	sys_write32(0x09, TIM2 + TIM2_CR1);         /* CEN | OPM */
}

/* Preserve the planned absolute phase while the interrupt is on time; after a late stall
 * (more than 40 us) restart the phase from the handler time so the next interval is not short. */
static void next_due(struct gen *g, uint32_t now, uint32_t iv)
{
	int32_t late = (int32_t)(now - (uint32_t)g->due);

	if (late > 40) {
		g->due = (int)(now + iv);
	} else {
		g->due = (int)((uint32_t)g->due + iv);
	}
}

static void pulse_step(int ax, int dir)
{
	ss_pin_dir(ax, dir > 0 ? 1 : 0);
	ss_pin_step(ax, 0);
	ss_pin_step(ax, 1);
}

static uint32_t speed_after(const struct gen *g, int completed)
{
	/* speed (steps/s) of the last completed step, stage.py's va[completed-1] (scaled on a
	 * line's minor axis) */
	if (completed <= 0) {
		return 0;
	}
	uint32_t scale_n = g->scale_num ? g->scale_num : 1;
	uint32_t scale_d = g->scale_den ? g->scale_den : 1;
	uint32_t base;

#ifdef no_ramp
	base = SS_V_MAX;
#elif defined(creeps_at_start_stop)
	base = SS_V_START;
#else
	if (g->profile >= 4) {
		base = g->v0;
	} else {
		int n = completed - 1;
		int total = (int)(g->sh.n_up + g->sh.n_cruise + g->sh.n_down);

		if (n >= total) {
			n = total - 1;
		}
		if (n < 0) {
			return 0;
		}
		if (n < (int)g->sh.n_up) {
			base = (uint32_t)isqrt32((uint32_t)(g->v0 * g->v0 + 2u * g->a * (n + 1)));
		} else if (n < (int)g->sh.n_up + (int)g->sh.n_cruise) {
			base = g->sh.v_peak;
		} else {
			int j = n - (int)g->sh.n_up - (int)g->sh.n_cruise;
			int k = (int)g->sh.n_down - 1 - j;

			base = (uint32_t)isqrt32((uint32_t)(g->v0 * g->v0 + 2u * g->a * k));
		}
	}
#endif
	return (uint32_t)(((uint64_t)base * scale_n) / scale_d);
}

static int build_move_ints(struct gen *g, int total, uint32_t v0, uint32_t vmax, uint32_t a,
			   int table)
{
	struct ss_shape sh;

	ss_move_shape(total, v0, vmax, a, &sh);
	g->sh = sh;
	g->v0 = v0;
	g->vmax = vmax;
	g->a = a;
	g->profile = table ? 3 : 0;
	g->n = (int)(sh.n_up + sh.n_cruise + sh.n_down);
	if (g->n > MAX_STEPS) {
		g->n = MAX_STEPS;
	}
	for (int i = 0; i < g->n; i++) {
		uint32_t iv = ss_interval_us((uint32_t)i, &sh, v0, a);

		if (table) {
			iv = ((iv + 9) / 10) * 10;
			if (iv < 10) {
				iv = 10;
			}
		}
		g->ints[i] = iv;
	}
	return g->n;
}

static int build_profile(struct gen *g, int total)
{
#ifdef no_ramp
	(void)total;
	g->profile = 4;
	g->v0 = SS_V_MAX;
	g->n = total;
	for (int i = 0; i < total; i++) {
		g->ints[i] = 526;
	}
	return total;
#elif defined(creeps_at_start_stop)
	(void)total;
	g->profile = 4;
	g->v0 = SS_V_START;
	g->n = total;
	for (int i = 0; i < total; i++) {
		g->ints[i] = 10000;
	}
	return total;
#else
	uint32_t a = SS_ACCEL;

#ifdef accel_30_too_steep
	a = 26000;
#endif
#ifdef ramp_table
	return build_move_ints(g, total, SS_V_START, SS_V_MAX, a, 1);
#else
	return build_move_ints(g, total, SS_V_START, SS_V_MAX, a, 0);
#endif
#endif
}

static int build_decel_ints(struct gen *g, uint32_t v_start, uint32_t a)
{
	int n = 0;
	uint32_t v = v_start;

	while (v > SS_V_START && n < MAX_STEPS) {
		uint32_t v2 = v * v > 2u * a ? v * v - 2u * a : 0;
		uint32_t vn = (uint32_t)isqrt32(v2);
		double dt = 1000000.0 * (double)(v - vn) / (double)a;
		long iv = (long)(dt + 0.5);

		if (iv < 1) {
			iv = 1;
		}
		g->ints[n++] = (uint32_t)iv;
		v = vn;
	}
	g->n = n;
	return n;
}

static void answer_now(void)
{
	enum ss_status st = pending_fault ? SS_FAULT : SS_DONE;
	int32_t rx = ss_steps_to_um(pos[0]);
	int32_t ry = SS_LEVEL == 2 ? ss_steps_to_um(pos[1]) : 0;

	req_mode = 0;
	ss_answer(st, rx, ry);
}

static void maybe_answer(void)
{
	if (req_mode != 1) {
		return;
	}
	if (gens[0].active || gens[1].active) {
		return;
	}
	answer_now();
}

static void start_axis_move(int ax, int dir, int total, uint32_t now)
{
	struct gen *g = &gens[ax];

	if (build_profile(g, total) <= 0) {
		g->active = 0;
		set_en(ax, 0);
		return;
	}
	now = ss_now_us();
	g->kind = 1;
	g->dir = dir;
	g->idx = 0;
	g->due = (int)(now + g->ints[0]);
	g->seq_y = 0;
	g->scale_num = 1;
	g->scale_den = 1;
	set_dir(ax, dir);
	set_en(ax, 1);
	g->active = 1;
}

static void start_stop(int now, int fault)
{
	int pending[2] = { 0, 0 };
	int dirs[2] = { 0, 0 };

	(void)fault;
	(void)now;
	for (int ax = 0; ax < 2; ax++) {
		struct gen *g = &gens[ax];

		if (!g->active) {
			continue;
		}
		int prev_kind = g->kind;
		int prev_idx = g->idx;
		int d = g->dir;

		uint32_t vv = 0;

		if (prev_kind == 1 && prev_idx > 0) {
			vv = speed_after(g, prev_idx);
		}
		g->active = 0;
		uint32_t a = SS_ACCEL;

#ifdef gentle_stop
		a = SS_ACCEL * 30 / 100;
#endif
		if (vv > SS_V_START) {
			build_decel_ints(g, vv, a);
			if (g->n > 0) {
				pending[ax] = 1;
				dirs[ax] = d;
				continue;
			}
		}
		set_en(ax, 0);
	}
	uint32_t tnow = ss_now_us();

	for (int ax = 0; ax < 2; ax++) {
		if (pending[ax]) {
			struct gen *g = &gens[ax];

			g->kind = 2;
			g->dir = dirs[ax];
			g->idx = 0;
			g->due = (int)(tnow + g->ints[0]);
			g->active = 1;
			g->seq_y = 0;
		}
	}
	maybe_answer();
}

/* line move: both axis interval tables from the major axis's timing */
static void start_line_move(int dx, int dy, uint32_t now)
{
	int dm = dx < 0 ? -dx : dx;
	int dn = dy < 0 ? -dy : dy;
	int sm = dx > 0 ? 1 : -1;
	int sn = dy > 0 ? 1 : -1;
	int ax_m = 0, ax_n = 1;

	{
		static struct gen tmp;
		int table = 0;

#ifdef ramp_table
		table = 1;
#endif
		build_move_ints(&tmp, dm, SS_V_START, SS_V_MAX, SS_ACCEL, table);
		/* tmp.ints is the major axis interval table; T[k] = sum of first k */
		static uint32_t T[MAX_STEPS + 1];
		int n = tmp.n;
		static double off_m[MAX_STEPS], off_n[MAX_STEPS];
		int nmaj = n, nmin = dn;
		uint32_t last[2] = { 0, 0 };
		int cnt[2] = { 0, 0 };
		uint32_t *dst[2] = { gens[0].ints, gens[1].ints };

		T[0] = 0;
		for (int k = 0; k < nmaj; k++) {
			T[k + 1] = T[k] + tmp.ints[k];
		}
		for (int k = 1; k <= nmaj; k++) {
			off_m[k - 1] = (double)T[k];
		}
		for (int j = 1; j <= nmin; j++) {
			double s = (double)j * (double)dm / (double)dn;
			int k = (int)s;

			if (k >= dm) {
				off_n[j - 1] = (double)T[dm];
			} else {
				off_n[j - 1] = (double)T[k] + (s - k) * (double)(T[k + 1] - T[k]);
			}
		}
		int im = 0, jn = 0;

		while (im < nmaj || jn < nmin) {
			int take_major;

			if (jn >= nmin) {
				take_major = 1;
			} else if (im >= nmaj) {
				take_major = 0;
			} else {
				take_major = off_m[im] <= off_n[jn];
			}
			double off = take_major ? off_m[im++] : off_n[jn++];
			int ax = take_major ? ax_m : ax_n;
			uint32_t qoff;

			if (table) {
				long q = (long)(off / 10.0);

				if (q * 10.0 < off - 1e-9) {
					q++;
				}
				qoff = (uint32_t)(q * 10);
				if (qoff < 10) {
					qoff = 10;
				}
			} else {
				qoff = (uint32_t)(off + 0.5);
			}
			uint32_t iv = qoff - last[ax];

			if (iv < 1) {
				iv = 1;
			}
			if (cnt[ax] < MAX_STEPS) {
				dst[ax][cnt[ax]++] = iv;
			}
			last[ax] = qoff;
		}
		/* install per-axis tables */
		for (int a2 = 0; a2 < 2; a2++) {
			struct gen *g = &gens[a2];

			g->n = cnt[a2];
			memcpy(g->ints, dst[a2], sizeof(uint32_t) * cnt[a2]);
			g->sh = tmp.sh;
			g->v0 = SS_V_START;
			g->vmax = SS_V_MAX;
			g->a = SS_ACCEL;
			g->profile = table ? 3 : 0;
			g->scale_num = (uint32_t)(tmp.sh.n_up + tmp.sh.n_cruise + tmp.sh.n_down) ;
			g->scale_den = (uint32_t)(tmp.sh.n_up + tmp.sh.n_cruise + tmp.sh.n_down);
			if (a2 == 1) {
				g->scale_num = (uint32_t)dn;
				g->scale_den = (uint32_t)dm;
			}
			g->kind = 1;
			g->idx = 0;
			g->dir = a2 == 0 ? sm : sn;
			uint32_t tnow = ss_now_us();

			g->due = (int)(tnow + g->ints[0]);
			g->seq_y = 0;
			set_dir(a2, g->dir);
			set_en(a2, 1);
			g->active = 1;
		}
		(void)ax_m; (void)ax_n;
	}
}

static void finish_move_axis(int ax, uint32_t now)
{
	struct gen *g = &gens[ax];

	set_en(ax, 0);
	g->active = 0;
	if (g->seq_y) {
		g->seq_y = 0;
		start_axis_move(1, g->dy_dir, g->dy_total, now);
		return;
	}
	maybe_answer();
}

static void isr_step(int ax, uint32_t now)
{
	struct gen *g = &gens[ax];

	if (!g->active) {
		return;
	}
	if ((int32_t)(now - (uint32_t)g->due) < 0) {
		return;
	}
	if (g->kind == 1) {              /* move */
		g->dir = g->dir > 0 ? 1 : -1;
		set_dir(ax, g->dir);
		pulse_step(ax, g->dir);
		pos[ax] += g->dir;
		last_step_t[ax] = (int32_t)now;
		last_dir[ax] = g->dir;
#if SS_LEVEL == 2
#ifndef ignores_slip
		if (ax == 0) {
			int expect = pos[0] >= MARK_STEPS ? 1 : 0;
			int actual = ss_pin_mark();

			if (expect != actual) {
				pending_fault = 1;
				start_stop((int)now, 1);
				return;
			}
		}
#endif
#endif
		g->idx++;
		if (g->idx < g->n) {
			next_due(g, now, g->ints[g->idx]);
		} else {
			finish_move_axis(ax, now);
		}
	} else if (g->kind == 2) {       /* stop decel */
		set_dir(ax, g->dir);
		pulse_step(ax, g->dir);
		pos[ax] += g->dir;
		last_step_t[ax] = (int32_t)now;
#if SS_LEVEL == 2
		if (pending_fault && ax == 0 && !slip_corrected && ss_pin_mark()) {
			pos[0] = MARK_STEPS;
			slip_corrected = 1;
		}
#endif
		g->idx++;
		if (g->idx < g->n) {
			next_due(g, now, g->ints[g->idx]);
		} else {
			set_en(ax, 0);
			g->active = 0;
			maybe_answer();
		}
	} else if (g->kind == 3) {       /* homing fast approach */
		set_dir(ax, g->dir);
		pulse_step(ax, g->dir);
		pos[ax] += g->dir;
		last_step_t[ax] = (int32_t)now;
		if (ss_pin_home(ax)) {
			uint32_t vv = speed_after(g, g->idx + 1);

			if (build_decel_ints(g, vv, SS_ACCEL) > 0) {
				uint32_t tnow = ss_now_us();

				g->kind = 4;
				g->idx = 0;
				g->due = (int32_t)(tnow + g->ints[0]);
			} else {
				set_en(ax, 0);
				g->active = 0;
				home_phase_done = 1;
			}
		} else {
			g->idx++;
			if (g->idx < g->n) {
				next_due(g, now, g->ints[g->idx]);
			} else {
				set_en(ax, 0);
				g->active = 0;
				home_phase_done = 1;
			}
		}
	} else if (g->kind == 4) {       /* homing fast decel */
		set_dir(ax, g->dir);
		pulse_step(ax, g->dir);
		pos[ax] += g->dir;
		last_step_t[ax] = (int32_t)now;
		g->idx++;
		if (g->idx < g->n) {
			next_due(g, now, g->ints[g->idx]);
		} else {
			set_en(ax, 0);
			g->active = 0;
			home_phase_done = 1;
		}
	}
}

static void tim2_isr(const void *arg)
{
	ARG_UNUSED(arg);
	uint32_t sr;

	sys_write32(0, TIM2 + TIM2_CR1);
	sr = sys_read32(TIM2 + TIM2_SR);
	if (sr & 1u) {
		sys_write32(0, TIM2 + TIM2_SR);
	}
	uint32_t now = ss_now_us();

	for (int ax = 0; ax < 2; ax++) {
		for (int guard = 0; guard < 8; guard++) {
			if (gens[ax].active && (int32_t)(now - (uint32_t)gens[ax].due) >= 0) {
				int was_kind = gens[ax].kind;
				int was_active = gens[ax].active;

				isr_step(ax, now);
				if (was_kind == 2 && !was_active) {
					break;
				}
				if (!gens[ax].active || (int32_t)(now - (uint32_t)gens[ax].due) < 0) {
					break;
				}
			} else {
				break;
			}
		}
	}
	if (ss_bench_take_stop()) {
		ss_stop();
	}
	now = ss_now_us();
	/* arm to the earliest due step */
	uint32_t best = 0xFFFFFFFFu;

	for (int ax = 0; ax < 2; ax++) {
		if (gens[ax].active) {
			uint32_t d = (uint32_t)gens[ax].due;

			if ((int32_t)(d - (uint32_t)now) < 0) {
				d = now + 1;
			}
			if (d < best) {
				best = d;
			}
		}
	}
	if (best != 0xFFFFFFFFu) {
		uint32_t delay = best - now;

		arm_timer(delay);
	}
}

void ss_start(void)
{
	sys_write32(1u << 0, RCC_APB1ENR);
	for (int ax = 0; ax < 2; ax++) {
		en_state[ax] = 0;
		dir_state[ax] = 0;
		ss_pin_enable(ax, 0);
		ss_pin_step(ax, 0);
		ss_pin_dir(ax, 0);
		gens[ax].active = 0;
		pos[ax] = 0;
		last_dir[ax] = 0;
	}
	pending_fault = 0;
	slip_corrected = 0;
	req_mode = 0;
	t_start_boot = ss_now_us();
	IRQ_CONNECT(TIM2_IRQ, 1, tim2_isr, NULL, 0);
	irq_enable(TIM2_IRQ);
}

static void sleep_us(uint32_t us)
{
	if (us == 0) {
		us = 1;
	}
	k_usleep((int32_t)us);
}

void ss_move(int32_t x_um, int32_t y_um)
{
	uint32_t now;

	if (SS_LEVEL == 1) {
		y_um = 0;
	}
	pending_fault = 0;
	slip_corrected = 0;
	if (x_um > SS_SOFT_UM || x_um < -SS_SOFT_UM
	    || (SS_LEVEL == 2 && (y_um > SS_SOFT_UM || y_um < -SS_SOFT_UM))) {
		ss_answer(SS_REFUSED, ss_steps_to_um(pos[0]),
			  SS_LEVEL == 2 ? ss_steps_to_um(pos[1]) : 0);
		return;
	}
	int32_t tx = ss_um_to_steps(x_um);
	int32_t ty = SS_LEVEL == 2 ? ss_um_to_steps(y_um) : 0;
	int dx = tx - pos[0];
	int dy = SS_LEVEL == 2 ? ty - pos[1] : 0;

	if (dx == 0 && dy == 0) {
		ss_answer(SS_DONE, ss_steps_to_um(pos[0]),
			  SS_LEVEL == 2 ? ss_steps_to_um(pos[1]) : 0);
		return;
	}
	int rev = 0;

	if (dx != 0 && last_dir[0] != 0 && (dx > 0 ? 1 : -1) != last_dir[0]) {
		rev = 1;
	}
	if (SS_LEVEL == 2 && dy != 0 && last_dir[1] != 0 && (dy > 0 ? 1 : -1) != last_dir[1]) {
		rev = 1;
	}
#ifndef no_pause_on_reversal
	if (rev) {
		int32_t t_pause = last_step_t[0] + SS_PAUSE_US;

		if (SS_LEVEL == 2 && last_step_t[1] + SS_PAUSE_US > t_pause) {
			t_pause = last_step_t[1] + SS_PAUSE_US;
		}
		now = ss_now_us();
		if (t_pause > (int32_t)now) {
			sleep_us((uint32_t)(t_pause - (int32_t)now));
		}
	}
#endif
	now = ss_now_us();
	req_mode = 1;
#if SS_LEVEL == 2
#ifdef axes_one_after_another
	if (dx != 0 && dy != 0) {
		struct gen *g = &gens[0];

		start_axis_move(0, dx > 0 ? 1 : -1, dx < 0 ? -dx : dx, now);
		g->seq_y = 1;
		g->dy_dir = dy > 0 ? 1 : -1;
		g->dy_total = dy < 0 ? -dy : dy;
		/* arm the timer now: start_axis_move set due */
		arm_timer((uint32_t)(g->due - (int32_t)now));
		return;
	}
#endif
	if (dx != 0 && dy != 0) {
		start_line_move(dx, dy, now);
	} else {
		if (dx != 0) {
			start_axis_move(0, dx > 0 ? 1 : -1, dx < 0 ? -dx : dx, now);
		}
		if (dy != 0) {
			start_axis_move(1, dy > 0 ? 1 : -1, dy < 0 ? -dy : dy, now);
		}
	}
#else
	if (dx != 0) {
		start_axis_move(0, dx > 0 ? 1 : -1, dx < 0 ? -dx : dx, now);
	}
#endif
	/* arm to earliest active due */
	{
		uint32_t best = 0xFFFFFFFFu;

		now = ss_now_us();

		for (int ax = 0; ax < 2; ax++) {
			if (gens[ax].active && (uint32_t)gens[ax].due < best) {
				best = (uint32_t)gens[ax].due;
			}
		}
		if (best != 0xFFFFFFFFu) {
			arm_timer(best > now ? best - now : 1);
		}
	}
}

void ss_stop(void)
{
	uint32_t now = ss_now_us();

	start_stop((int)now, 0);
}

void ss_answer(enum ss_status st, int32_t x_um, int32_t y_um)
{
	ss_bench_answer(st, x_um, y_um);
}

static void pulse_wait(int ax, int dir, uint32_t sleep_first)
{
	if (sleep_first) {
		sleep_us(sleep_first);
	}
	set_dir(ax, dir);
	set_en(ax, 1);
	pulse_step(ax, dir);
	pos[ax] += dir;
	last_step_t[ax] = (int32_t)ss_now_us();
}

static void home_axis(int ax)
{
	int guard;

	/* already on the switch: leave it first */
	if (ss_pin_home(ax)) {
		set_dir(ax, 1);
		set_en(ax, 1);
		guard = 0;
		while (ss_pin_home(ax) && guard++ < 200) {
			sleep_us(10000);
			pulse_step(ax, 1);
			pos[ax]++;
			last_step_t[ax] = (int32_t)ss_now_us();
		}
		set_en(ax, 0);
		sleep_us(1000);
	}
	/* fast approach */
	{
		struct gen *g = &gens[ax];

		home_phase_done = 0;
		build_move_ints(g, HOME_FAST_TOTAL, SS_V_START, HOME_FAST_V, SS_ACCEL, 0);
		g->kind = 3;
		g->dir = -1;
		g->idx = 0;
		uint32_t now = ss_now_us();

		g->due = (int32_t)(now + g->ints[0]);
		g->active = 1;
		set_dir(ax, -1);
		set_en(ax, 1);
		arm_timer(g->ints[0]);
		while (!home_phase_done) {
			sleep_us(200);
		}
	}
	sleep_us(1000);
	/* back off until the switch opens, then stay open 5 ms */
	set_dir(ax, 1);
	set_en(ax, 1);
	guard = 0;
	for (;;) {
		sleep_us(10000);
		pulse_step(ax, 1);
		pos[ax]++;
		last_step_t[ax] = (int32_t)ss_now_us();
		if (!ss_pin_home(ax) || ++guard > 200) {
			break;
		}
	}
	if (ss_pin_home(ax)) {
		/* never opened: nothing more useful to do */
		set_en(ax, 0);
		pos[ax] = 0;
		return;
	}
	for (;;) {
		uint32_t open_t = ss_now_us();

		for (;;) {
			sleep_us(500);
			if (ss_pin_home(ax)) {
				break;
			}
			if ((uint32_t)(ss_now_us() - open_t) >= SS_DEBOUNCE_US) {
				goto open_stable;
			}
		}
		if (!ss_pin_home(ax)) {
			break;
		}
		/* closed again: keep backing off */
		for (;;) {
			sleep_us(10000);
			pulse_step(ax, 1);
			pos[ax]++;
			last_step_t[ax] = (int32_t)ss_now_us();
			if (!ss_pin_home(ax)) {
				break;
			}
		}
	}
open_stable:
	/* 20 steps further past the switch at 100 steps/s */
	for (int i = 0; i < SS_BACKOFF_STEPS; i++) {
		sleep_us(10000);
		pulse_step(ax, 1);
		pos[ax]++;
		last_step_t[ax] = (int32_t)ss_now_us();
	}
	set_en(ax, 0);
	sleep_us(1000);
	/* slow approach at 100 steps/s */
	set_dir(ax, -1);
	set_en(ax, 1);
	guard = 0;
	for (;;) {
		sleep_us(10000);
		pulse_step(ax, -1);
		pos[ax]--;
		last_step_t[ax] = (int32_t)ss_now_us();
		if (ss_pin_home(ax) || ++guard > 200) {
			break;
		}
	}
	set_en(ax, 0);
	/* debounce: closed for 5 ms */
	int32_t last_closed = -1;

#ifndef homes_on_first_bounce
	sleep_us(2500);          /* let the drawn bounce (at most 2 ms) settle */
#endif
	guard = 0;
	for (;;) {
		sleep_us(500);
		int closed = ss_pin_home(ax);
		int32_t now = (int32_t)ss_now_us();

		if (!closed) {
			last_closed = -1;
		} else {
#ifdef homes_on_first_bounce
			last_closed = now;
			break;
#else
			if (last_closed < 0) {
				last_closed = now;
			}
			if (now - last_closed >= SS_DEBOUNCE_US) {
				break;
			}
#endif
		}
		if (++guard > 200) {
			break;
		}
	}
	pos[ax] = 0;
	last_dir[ax] = 0;
	last_step_t[ax] = -100000000;
	set_en(ax, 0);
}

void ss_home(void)
{
	req_mode = 2;
	home_axis(0);
	if (SS_LEVEL == 2) {
		home_axis(1);
	}
	req_mode = 0;
	ss_answer(SS_DONE, 0, 0);
}