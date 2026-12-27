/* The level 1 control loop: one intersection's local plan.
 *
 * A 1 ms loop on absolute times of this controller's clock. Every duration is counted from the
 * loop instant of the change, so an interrupt that comes late (up to 400 us on the twin)
 * moves one lamp edge and never adds up over cycles. Interrupts only queue button edges; all
 * decisions are taken here, in thread context.
 *
 * This is a level 1 solution. At level 2 it must also (statement, section 4): ignore frames that
 * are damaged or not for this controller; start each MAIN green on the corridor grid, correcting
 * its clock gradually; carry on while the centre is silent; flash yellow on a lamp fault until
 * RESET, then start up again.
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

void uv_control(const struct uv_cfg *cfg)
{
	const struct plan plan = cfg->plan;
	const int64_t clear_ms = clearance_ms(cfg->width_mm);
	enum phase ph = PH_FLASH_START;
	enum phase next;
	int64_t now = uv_now_ms();
	int64_t phase_start = now;
	int64_t edge_at = now, ped_start = 0, ped_free = 0;
	int raw = 0, pressed = 0, pending = 0;
	uint8_t ped = PED_NONE;

	for (;; uv_sleep_until_ms(++now)) {
		struct uv_edge e;
		int consume = 0;
		int flash = 0;

		/* one request per press: the level must hold for DEBOUNCE_MS */
		while (uv_button_get(&e)) {
			raw = e.level;
			edge_at = e.t_ms;
		}
		if (raw != pressed && now - edge_at >= DEBOUNCE_MS) {
			pressed = raw;
			pending += pressed;
		}

		int64_t elapsed = now - phase_start;

		if (ph == PH_FLASH_START && elapsed >= STARTUP_FLASH_MS) {
			ph = PH_ALLRED_START;
			phase_start = now;
		} else if (ph == PH_ALLRED_START && elapsed >= STARTUP_ALLRED_MS) {
			ph = PH_G_MAIN;
			phase_start = now;
		} else if (seq_step(ph, elapsed, pending, &plan, cfg->width_mm, &next, &consume)) {
			ph = next;
			phase_start = now;
		}

		/* A request that arrives during CROSS green is served at once if the walk and
		 * the clearance still end before MAIN green; otherwise at the next CROSS green. */
		if (ph == PH_G_CROSS && ped == PED_NONE && pending > 0 && now >= ped_free &&
		    (int64_t)plan.cross_ms - (now - phase_start) + AFTER_CROSS_MS >=
			    WALK_MS + clear_ms + PED_MARGIN_MS) {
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
		if (ph == PH_FLASH_START) {
			flash = (now - phase_start) / FLASH_HALF_MS % 2 == 0;
		}
		uv_lamps(seq_aspects(ph, ped, flash, 0, clear_ms));
	}
}
