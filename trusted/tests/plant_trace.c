/* Runs a scripted write sequence through the plant model and prints a CSV trace.
 *
 * usage: ./plant_trace A|B|C
 * The scripts, the column order and the number format match plant_ref.py exactly;
 * test_plant_equivalence.py compares the two outputs as strings.
 */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "../common/mb_slave.h"
#include "../common/plant_model.h"

#define RUN_STEPS 3000u /* 30 s */
#define CSV_EVERY_STEPS 10u
#define ON 0xFF00u
#define OFF 0x0000u

struct scripted_write {
    double t;
    struct mb_write_event ev;
};

#define COIL(T, UNIT, VAL) {(T), {.unit = (UNIT), .fc = 0x05, .addr = 0, .count = 1, .values = {(VAL)}}}
#define REG(T, UNIT, VAL) {(T), {.unit = (UNIT), .fc = 0x06, .addr = 0, .count = 1, .values = {(VAL)}}}

/* A: pump on 70% at 6 s and off at 25 s, dose 190 at 9 s then 260 at 12 s. */
static const struct scripted_write script_a[] = {
    REG(6.0, 1, 70), COIL(6.0, 1, ON),   COIL(9.0, 2, ON), REG(9.0, 2, 190),
    REG(12.0, 2, 260), COIL(25.0, 1, OFF), REG(25.0, 1, 0),
};
/* B: pump at 100% from 0 s (overtemp trip after 10 s). */
static const struct scripted_write script_b[] = {
    REG(0.0, 1, 100),
    COIL(0.0, 1, ON),
};
/* C: pump 70% from 0 s, outlet closed 18..26 s. */
static const struct scripted_write script_c[] = {
    REG(0.0, 1, 70),
    COIL(0.0, 1, ON),
    COIL(18.0, 3, OFF),
    COIL(26.0, 3, ON),
};

static const char HEADER[] =
    "tick,level_mm,flow_lpm,cl_mg_l,turb_ntu,ph,motor_temp_c,tank_temp_c,reagent_pct,cl_idx,hot_s,lcg,"
    "overflow,dry_run,pump_fault,pump_starts,was_running,level_reg,flow_x10,motor_temp_x10,fault_code,"
    "cl_x100,ph_x100,turb_x100,analyzer_status,reagent_reg,tank_temp_x10,actual_dose";

static void emit(const struct plant_state *s, const struct plant_inputs *in)
{
    printf("%u,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%u,%.17g,%u,", (unsigned)s->tick, s->level_mm,
           s->flow_lpm, s->cl_mg_l, s->turb_ntu, s->ph, s->motor_temp_c, s->tank_temp_c, s->reagent_pct,
           (unsigned)s->cl_idx, s->hot_s, (unsigned)s->lcg);
    printf("%d,%d,%d,%u,%d,", s->overflow, s->dry_run, s->pump_fault, (unsigned)s->pump_starts, s->was_running);
    printf("%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u\n", plant_level_mm(s), plant_flow_x10(s), plant_motor_temp_x10(s),
           plant_fault_code(s), plant_cl_x100(s), plant_ph_x100(s), plant_turb_x100(s), plant_analyzer_status(s),
           plant_reagent_pct(s), plant_tank_temp_x10(s), plant_actual_dose(in));
}

int main(int argc, char **argv)
{
    const struct scripted_write *script;
    size_t n;

    if (argc == 2 && strcmp(argv[1], "A") == 0) {
        script = script_a;
        n = sizeof(script_a) / sizeof(script_a[0]);
    } else if (argc == 2 && strcmp(argv[1], "B") == 0) {
        script = script_b;
        n = sizeof(script_b) / sizeof(script_b[0]);
    } else if (argc == 2 && strcmp(argv[1], "C") == 0) {
        script = script_c;
        n = sizeof(script_c) / sizeof(script_c[0]);
    } else {
        fprintf(stderr, "usage: %s A|B|C\n", argv[0]);
        return 2;
    }

    struct plant_state s;
    struct plant_inputs in;
    size_t next = 0;

    plant_init(&s, &in);
    puts(HEADER);
    for (uint32_t i = 0; i < RUN_STEPS; i++) {
        while (next < n && script[next].t <= (double)i * PLANT_DT) {
            plant_apply_write(&in, &script[next].ev);
            next++;
        }
        plant_step(&s, &in);
        if ((i + 1u) % CSV_EVERY_STEPS == 0u) {
            emit(&s, &in);
            plant_analyzer_read(&s); /* every row is one read of the analyzer */
        }
    }
    return 0;
}
