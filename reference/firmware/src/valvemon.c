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
    /* OFF (command 0) wants the spool switch on; ON (command 1) wants it off. The 30 ms
     * window runs from the command change (or from the scan after a reset): a switch that
     * still disagrees after > 30 ms latches LOCKOUT. */
    bool agree = valve_closed != valve_cmd;
    bool cmd_changed = valve_cmd != vm->prev_cmd;

    if (cmd_changed || !vm->initialized) {
        vm->initialized = true;
        vm->prev_cmd = valve_cmd;
        vm->since_ms = now_ms;
        return vm->fault_latched;
    }
    if (agree) {
        return vm->fault_latched;
    }
    if ((uint32_t)(now_ms - vm->since_ms) > PG_VALVE_LIMIT_MS && !vm->fault_latched) {
        vm->fault_latched = true;
        vm->fault_ms = now_ms;
    }
    return vm->fault_latched;
}

bool pg_valvemon_reset_edge(struct pg_valvemon *vm, bool valve_cmd, bool valve_closed)
{
    if (!vm->fault_latched || valve_closed == valve_cmd) {
        return false;
    }
    vm->fault_latched = false;
    return true;
}