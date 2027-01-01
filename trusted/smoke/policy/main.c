/* policy: designs.c itself compiled for the board.  Its fw_tick is called every 1 ms with
 * one ADC sequence before it; the row's Cfg comes from the generated hc_cfg.h (solar.cfg). */
#include <zephyr/kernel.h>
#include <string.h>

/* hc.h declares the 2-argument student pure functions; keep their names clear while
 * solar.h/designs.c use the host model's 3-argument names and bring their own rename. */
#define hc_counts_to_mv hc_student_counts_to_mv
#define hc_power_mw hc_student_power_mw
#define hc_mean_power_mw hc_student_mean_power_mw
#define hc_step hc_student_step
#define hc_charge_stage hc_student_charge_stage
#include "hc.h"
#undef hc_counts_to_mv
#undef hc_power_mw
#undef hc_mean_power_mw
#undef hc_step
#undef hc_charge_stage

#include "solar.h"
#define hc_counts_to_mv hc_host_counts_to_mv
#define hc_power_mw hc_host_power_mw
#define hc_mean_power_mw hc_host_mean_power_mw
#define hc_po_step hc_host_po_step
#define hc_inc_step hc_host_inc_step
#define hc_charge_stage hc_host_charge_stage
#include "designs.c"
#include "plant.c"
#undef hc_counts_to_mv
#undef hc_power_mw
#undef hc_mean_power_mw
#undef hc_po_step
#undef hc_inc_step
#undef hc_charge_stage

#include "hc_cfg.h"

static K_TIMER_DEFINE(tick, NULL, NULL);

int main(void)
{
	Fw *fw;
	Board bd;
	int last_duty = -1, last_en = -1;
	uint32_t last_status = 0xffffffffu;
	int rv, ri, rb;

	hc_bench_init();
	memset(&bd, 0, sizeof(bd));
	fw = fw_new(&hc_row_cfg);
	k_timer_start(&tick, K_MSEC(1), K_MSEC(1));
	for (int k = 0; k < 30000; k++) {
		if (k)
			k_timer_status_sync(&tick);
		hc_read_raw(&rv, &ri, &rb);
		bd.now_ms = k;
		bd.raw_vp = rv;
		bd.raw_ip = ri;
		bd.raw_vb = rb;
		fw_tick(fw, &bd);
#ifdef HC_SWEEP_TRACE
		{
			static int last_sw_n = -1, last_idx = -1, last_sweep = -1;
			if (fw->sw_idx != last_idx) {
				printk("SWSWITCH k=%d sweeping=%d idx=%d duty=%d\n",
				       k, fw->sweeping, fw->sw_idx, fw->duty);
				last_idx = fw->sw_idx;
				last_sw_n = -1;
			}
			if (fw->sweeping != last_sweep) {
				last_sweep = fw->sweeping;
			}
			if (fw->sweeping && fw->sw_n != last_sw_n) {
				int mv = hc_host_counts_to_mv(rv, 60000, 0);
				int ma = hc_host_counts_to_mv(ri, 2000, 0);
				printk("SWDRAW k=%d idx=%d duty=%d p=%d n=%d\n",
				       k, fw->sw_idx, fw->duty, hc_host_power_mw(mv, ma, 0), fw->sw_n);
				last_sw_n = fw->sw_n;
			}
		}
#endif
		if (bd.duty != last_duty) {
			hc_set_duty(bd.duty);
			last_duty = bd.duty;
		}
		if (bd.enable != last_en) {
			hc_set_enable(bd.enable != 0);
			last_en = bd.enable;
		}
		if (bd.status != last_status) {
			hc_set_status(bd.status);
			last_status = bd.status;
		}
	}
	fw_free(fw);
	return 0;
}
