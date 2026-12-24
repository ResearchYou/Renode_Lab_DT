/* PressGuard valve monitor (spec section 6, TODO 6; section 5 V1).
 *
 * VALVE_x_CLOSED must go on within 30 ms of commanding this channel's valve off, and off
 * within 30 ms of commanding it on; otherwise the monitor latches LOCKOUT. The scan feeds the
 * output bit it sends (the valve command) and this channel's spool switch bit from the
 * accepted INPUT word. A spool switch that disagrees with the command for more than 30 ms
 * (exactly 30 ms is still within the transition) latches the fault; it stays until the reset.
 */
#ifndef PG_VALVEMON_H
#define PG_VALVEMON_H

#include <stdbool.h>
#include <stdint.h>

#define PG_VALVE_LIMIT_MS 30u

struct pg_valvemon {
    bool initialized;
    bool fault_latched;
    bool prev_cmd;          /* valve command bit of the previous scan */
    uint32_t since_ms;      /* when the switch last agreed with the command */
    uint32_t fault_ms;
};

void pg_valvemon_init(struct pg_valvemon *vm);

/* Feed the valve command bit and the spool switch bit at now_ms. True when the switch has
 * disagreed with the command for more than 30 ms; the fault stays latched until a reset. */
bool pg_valvemon_update(struct pg_valvemon *vm, bool valve_cmd, bool valve_closed, uint32_t now_ms);

/* The reset falling edge clears a latched fault once the switch agrees with the command. */
bool pg_valvemon_reset_edge(struct pg_valvemon *vm, bool valve_cmd, bool valve_closed);

#endif