/* TODO 6 (valvemon.c): Valve monitoring.
 * Watch this channel's spool switch against its valve command and latch a valve fault when
 * the switch does not follow within the valve monitor limit in either direction. The fault
 * stays latched until the reset falling edge.
 */
#include "valvemon.h"

#include <stdbool.h>
#include <stdint.h>
#include <string.h>

void pg_valvemon_init(struct pg_valvemon *vm)
{
    memset(vm, 0, sizeof(*vm));
}

bool pg_valvemon_update(struct pg_valvemon *vm, bool valve_cmd, bool valve_closed, uint32_t now_ms)
{
    (void)vm;
    (void)valve_cmd;
    (void)valve_closed;
    (void)now_ms;
    return false;
}

bool pg_valvemon_reset_edge(struct pg_valvemon *vm, bool valve_cmd, bool valve_closed)
{
    (void)vm;
    (void)valve_cmd;
    (void)valve_closed;
    return false;
}
