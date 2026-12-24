/*
 * VanGate gateway starter (machine n2).
 *   can1 = powertrain bus, can2 = body bus.
 * The CAN controllers are brought up for you in vg_can.c; the starter receives frames and
 * does nothing with them yet, so it builds, boots and sends no CAN frame at all.
 *
 * TODO(route_repack): receive 0x101/0x130/0x1A0 from can1 and transmit 0x300 on can2 every
 *   50 ms (gw_cluster.c, this file).
 * TODO(validate): check DLC and CRC and the alive-counter rule for every PT frame; count
 *   discarded frames per message and cause (gw_e2e.c, this file).
 * TODO(timeout): hold SpeedValid low until two good 0x101 frames arrive and time 0x101 out
 *   after 30 ms (gw_cluster.c).
 * TODO(doors): receive 0x310 on can2, send 0x210 on can1 every 100 ms and within 20 ms of a
 *   door change (gw_doors.c, this file).
 * TODO(firewall): ignore every body frame other than 0x310 and 0x7E0, and never forward a
 *   powertrain frame unchanged (this file).
 * TODO(diagnostics): answer UDS requests on 0x7E0/0x7E8 (gw_isotp.c, gw_uds.c, this file).
 */
#include <stdbool.h>
#include <stdint.h>

#include <zephyr/kernel.h>

#include "vangate_dbc.h"
#include "vg_can.h"
#include "vg_log.h"

#ifndef GW_PHASE_US
#define GW_PHASE_US 0
#endif

static void on_pt(const struct can_frame *frame, void *user_data)
{
    ARG_UNUSED(frame);
    ARG_UNUSED(user_data);
    /* TODO(validate): hand powertrain frames to the validation and routing logic. */
}

static void on_body(const struct can_frame *frame, void *user_data)
{
    ARG_UNUSED(frame);
    ARG_UNUSED(user_data);
    /* TODO(doors, diagnostics): handle 0x310 and diagnostic requests here. */
}

int main(void)
{
    int rc = vg_can_start(on_pt, on_body, NULL);

    vg_logf("VG starter boot rc=%d phase_us=%d", rc, (int)GW_PHASE_US);
    for (;;) {
        k_sleep(K_SECONDS(1));
    }
    return 0;
}
