#include "pack_model.h"

#include <stdbool.h>
#include <stddef.h>

/* OCV table in permille of SoC: the 0-5% segment supplies the slope below 0. */
#define OCV_BELOW_SLOPE 6.0

static const uint16_t OCV_PERMILLE[] = {0, 50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 950, 1000};
static const double OCV_V[] = {3.000, 3.300, 3.450, 3.550, 3.620, 3.670, 3.720, 3.800, 3.880, 3.970, 4.070,
                               4.130, 4.200};
#define OCV_POINTS (sizeof(OCV_PERMILLE) / sizeof(OCV_PERMILLE[0]))

#define REGEN_S 1950u
#define REGEN_E_S 2050u
/* The drive starts with one tick of 1.2 A: a SNAPSHOT that falls on it is taken by module 1 before the
 * tick and by the others after it, and "0 A" beside voltages under 5 A cost the OCV
 * correction 1 point. 1.2 A reads 0.7 A at the shunt, which is no longer rest. */
#define DRIVE_S 1600u
#define REGEN2_S 2550u
#define REGEN2_E_S 2650u
#define REGEN3_S 3050u
#define REGEN3_E_S 3150u
#define HILL_S 3300u
#define HILL_E_S 3900u
#define ACCEL_S 1700u
#define ACCEL_PERIOD_S 400u
#define ACCEL_ON_S 100u
#define RUN_END_S 4000u

static double demand_before_run(uint32_t k)
{
    if (k < 300u) {
        return 0.0;
    }
    if (k < 1300u) {
        return -12.0;
    }
    if (k < DRIVE_S) {
        return 0.0;
    }
    if (k == DRIVE_S) {
        return 1.2; /* see DRIVE_S */
    }
    if ((k >= REGEN_S && k < REGEN_E_S) || (k >= REGEN2_S && k < REGEN2_E_S) || (k >= REGEN3_S && k < REGEN3_E_S)) {
        return -20.0;
    }
    if (k >= HILL_S && k < HILL_E_S) {
        return 60.0;
    }
    if (k >= ACCEL_S && (k - ACCEL_S) % ACCEL_PERIOD_S < ACCEL_ON_S) {
        return 20.0;
    }
    return 5.0;
}

double pack_demand_a(const struct pack_params *p, uint32_t tick)
{
    if (p->plateau_tick != 0u && tick >= p->plateau_tick && tick < p->plateau_tick + PACK_PLATEAU_TICKS) {
        return PACK_PLATEAU_A;
    }
    if (p->plateau_tick != 0u && tick >= PACK_CREST_S && tick < PACK_CREST_E_S) {
        return PACK_CREST_A;
    }
    if (tick >= RUN_END_S) {
        return 0.0;
    }
    return demand_before_run(tick);
}

double pack_ocv(double soc)
{
    if (soc < 0.0) {
        return OCV_V[0] + OCV_BELOW_SLOPE * soc;
    }
    if (soc >= 1.0) {
        return OCV_V[OCV_POINTS - 1u];
    }

    double permille = soc * 1000.0;
    size_t i = 0;

    while (i + 2u < OCV_POINTS && permille > (double)OCV_PERMILLE[i + 1u]) {
        i++;
    }
    double span = (double)(OCV_PERMILLE[i + 1u] - OCV_PERMILLE[i]);
    double frac = (permille - (double)OCV_PERMILLE[i]) / span;
    return OCV_V[i] + (OCV_V[i + 1u] - OCV_V[i]) * frac;
}

static double clamp(double v, double lo, double hi)
{
    if (v < lo) {
        return lo;
    }
    return v > hi ? hi : v;
}

static uint16_t to_u16(double v)
{
    if (!(v > 0.0)) {
        return 0u;
    }
    if (v >= PACK_CELL_MV_MAX) {
        return 65535u;
    }
    return (uint16_t)v;
}

static int16_t to_i16(double v)
{
    if (!(v > PACK_TEMP_DC_MIN)) {
        return INT16_MIN;
    }
    if (v >= PACK_TEMP_DC_MAX) {
        return INT16_MAX;
    }
    return (int16_t)v;
}

void pack_default_params(struct pack_params *p)
{
    for (int i = 0; i < PACK_CELLS; i++) {
        p->cap_ah[i] = PACK_DEFAULT_CAP_AH;
        p->r0[i] = PACK_DEFAULT_R0;
        p->soc0[i] = PACK_DEFAULT_SOC;
    }
    p->cap_ah[PACK_AGED_CELL] = PACK_AGED_CAP_AH;
    p->r0[PACK_AGED_CELL] = PACK_AGED_R0;
    p->soc0[PACK_AGED_CELL] = PACK_AGED_SOC;
    p->soc0[PACK_HOT_CELL] = PACK_HOT_SOC;
    p->r1 = PACK_DEFAULT_R1;
    p->tau1_s = PACK_DEFAULT_TAU1_S;
    p->bleed_a = PACK_DEFAULT_BLEED_A;
    for (int m = 0; m < PACK_MODULES; m++) {
        p->c_th[m] = PACK_DEFAULT_C_TH;
        p->r_th[m] = PACK_DEFAULT_R_TH;
    }
    p->r_th[PACK_LOOSE_MODULE] = PACK_LOOSE_R_TH;
    p->t_amb = PACK_DEFAULT_T_AMB;
    p->plateau_tick = 0u;
}

void pack_init(struct pack_state *s, const struct pack_params *p)
{
    s->tick = 0u;
    s->current = 0.0;
    s->demand = 0.0;
    for (int i = 0; i < PACK_CELLS; i++) {
        s->soc[i] = p->soc0[i];
        s->v1[i] = 0.0;
        s->v[i] = pack_ocv(s->soc[i]);
    }
    for (int m = 0; m < PACK_MODULES; m++) {
        s->temp[m] = PACK_DEFAULT_T_AMB;
    }
}

void pack_step(struct pack_state *s, const struct pack_params *p, const struct pack_inputs *in)
{
    double current = 0.0;
    uint32_t k = s->tick;

    s->demand = pack_demand_a(p, s->tick);
    if (in->contactor == PACK_CONTACTOR_RUN || in->contactor == PACK_CONTACTOR_RUN_PRECHARGE_OPEN) {
        current = clamp(s->demand, -in->chg_limit_a, in->dis_limit_a);
    }
    s->current = current;

    for (int i = 0; i < PACK_CELLS; i++) {
        bool bleeding = (in->bleed_mask[i / PACK_CELLS_PER_MODULE] >> (i % PACK_CELLS_PER_MODULE)) & 1u;
        double ic = current + (bleeding ? p->bleed_a : 0.0);

        s->soc[i] -= ic * PACK_DTP / (p->cap_ah[i] * PACK_AMP_S_PER_AH);
        s->v1[i] += (ic * p->r1 - s->v1[i]) * PACK_DTP / p->tau1_s;
        s->v[i] = pack_ocv(s->soc[i]) - ic * p->r0[i] - s->v1[i];
    }

    for (int m = 0; m < PACK_MODULES; m++) {
        double heat = 0.0;

        for (int n = 0; n < PACK_CELLS_PER_MODULE; n++) {
            int i = m * PACK_CELLS_PER_MODULE + n;
            bool bleeding = (in->bleed_mask[m] >> n) & 1u;

            heat += current * current * p->r0[i];
            if (bleeding) {
                heat += p->bleed_a * s->v[i];
            }
        }
        s->temp[m] += (heat - (s->temp[m] - p->t_amb) / p->r_th[m]) / p->c_th[m] * PACK_DTP;
    }

    s->tick = k + 1u;
}

uint16_t pack_cell_mv(const struct pack_state *s, int cell)
{
    return to_u16(s->v[cell] * 1000.0);
}

int16_t pack_temp_dc(const struct pack_state *s, int module, int sensor)
{
    double offset = sensor == 0 ? PACK_TEMP_SENSOR_OFFSET : PACK_TEMP_SENSOR_OFFSET_LOW;

    return to_i16((s->temp[module] + offset) * PACK_TEMP_DC_SCALE);
}

int16_t pack_current_da(const struct pack_state *s)
{
    return to_i16(s->current * PACK_CURRENT_DA_SCALE);
}

int16_t pack_shunt_da(const struct pack_state *s)
{
    return to_i16(s->current * PACK_CURRENT_DA_SCALE + (double)PACK_SHUNT_OFFSET_DA);
}

uint16_t pack_voltage_10mv(const struct pack_state *s)
{
    double sum = 0.0;

    for (int i = 0; i < PACK_CELLS; i++) {
        sum += s->v[i];
    }
    return to_u16(sum * PACK_VOLT_10MV_SCALE);
}

double pack_true_soc(const struct pack_state *s)
{
    double sum = 0.0;

    for (int i = 0; i < PACK_CELLS; i++) {
        sum += s->soc[i];
    }
    return sum / (double)PACK_CELLS;
}