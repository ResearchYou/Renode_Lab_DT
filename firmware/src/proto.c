/* TODOs 5-8 as pure functions (see proto.h).
 *
 * Time is passed in; nothing here calls the clock or the UART. The units are the CMU record
 * units so the BMU can hand records straight to these functions: mV, 0.1 degC, 0.1 A, ms.
 */
#include <string.h>

#include "proto.h"

/* OCV table from spec section 5. */
const uint16_t ocv_permille[OCV_POINTS] = {0,   50,  100, 200, 300, 400, 500,
                                            600, 700, 800, 900, 950, 1000};
const uint16_t ocv_mv[OCV_POINTS] = {3000, 3300, 3450, 3550, 3620, 3670, 3720,
                                     3800, 3880, 3970, 4070, 4130, 4200};

/* ---- SoC (TODO 5) ------------------------------------------------------------------------ */

double ocv_mv_from_soc(double soc)
{
    if (soc < 0.0) {
        return (double)ocv_mv[0] + OCV_BELOW_SLOPE_MV_PER_SOC * soc;
    }
    if (soc >= 1.0) {
        return (double)ocv_mv[OCV_POINTS - 1];
    }
    double permille = soc * 1000.0;
    int i = 0;

    while (i + 2 < (int)OCV_POINTS && permille > (double)ocv_permille[i + 1]) {
        i++;
    }
    double span = (double)(ocv_permille[i + 1] - ocv_permille[i]);
    double frac = (permille - (double)ocv_permille[i]) / span;

    return (double)ocv_mv[i] + ((double)ocv_mv[i + 1] - (double)ocv_mv[i]) * frac;
}

double soc_from_ocv_mv(double mv)
{
    if (mv <= (double)ocv_mv[0]) {
        /* Below 0 %: the table keeps falling with the 0-5 % slope. */
        return (mv - (double)ocv_mv[0]) / OCV_BELOW_SLOPE_MV_PER_SOC;
    }
    if (mv >= (double)ocv_mv[OCV_POINTS - 1]) {
        return 1.0;
    }
    int i = 0;

    while (i + 2 < (int)OCV_POINTS && mv > (double)ocv_mv[i + 1]) {
        i++;
    }
    double span = (double)(ocv_mv[i + 1] - ocv_mv[i]);
    double frac = (mv - (double)ocv_mv[i]) / span;

    return ((double)ocv_permille[i] + (double)(ocv_permille[i + 1] - ocv_permille[i]) * frac) /
           1000.0;
}

void soc_init(struct soc_state *s)
{
    memset(s, 0, sizeof(*s));
}

/* Coulomb counting from the CMU 1 shunt current (positive = discharge, 0.1 A) over dt_ms: one
 * virtual second carries one pack minute, so 1 A for 1 s moves a 20 Ah cell by 1/1200. The pack
 * SoC is the mean of the cell SoCs; after 2 s of |I| < 0.5 A every cell takes the mean of the
 * per-cell OCV estimates. */
void soc_update(struct soc_state *s, int16_t current_da, const uint16_t mv[PROTO_CELLS],
                uint32_t dt_ms)
{
    /* TODO 5: coulomb counting from the shunt current (positive = discharge) plus OCV
     * correction after 2 s of |I| < 0.5 A; the pack SoC is the mean of the cell SoCs and the
     * OCV correction uses the mean of the per-cell OCV estimates (spec sections 5 and 7). */
    (void)s;
    (void)current_da;
    (void)mv;
    (void)dt_ms;
}

double soc_pack(const struct soc_state *s)
{
    double total = 0.0;

    for (int i = 0; i < PROTO_CELLS; i++) {
        total += s->soc[i];
    }
    return total / (double)PROTO_CELLS;
}

uint16_t soc_pack10(const struct soc_state *s)
{
    double pct = soc_pack(s) * 1000.0;

    if (pct <= 0.0) {
        return 0u;
    }
    if (pct >= 65535.0) {
        return 65535u;
    }
    return (uint16_t)pct;
}

/* ---- derating limits (TODO 6) ------------------------------------------------------------- */

/* TODO 6: used once limits_update calls the derating tables; the stub returns 0/0 first. */
static uint16_t __attribute__((unused)) charge_table(uint16_t vmax_mv)
{
    if (vmax_mv >= LIMITS_CHG_ZERO_MV) {
        return 0u;
    }
    if (vmax_mv >= LIMITS_CHG_LOW_MV) {
        return LIMITS_CHG_LOW_DA;
    }
    if (vmax_mv >= LIMITS_CHG_TAPER_MV) {
        return LIMITS_CHG_TAPER_DA;
    }
    return LIMITS_CHG_MAX_DA;
}

static uint16_t __attribute__((unused)) discharge_table(uint16_t vmin_mv, int16_t hottest_dc)
{
    uint32_t base;

    if (vmin_mv < LIMITS_DIS_CUT_MV) {
        base = 0u;
    } else if (vmin_mv < LIMITS_DIS_ZERO_MV) {
        /* linear 0 -> 20 A over 2.90 .. 3.00 V */
        base = (uint32_t)(vmin_mv - LIMITS_DIS_CUT_MV) * LIMITS_DIS_KNEE_DA /
               (LIMITS_DIS_ZERO_MV - LIMITS_DIS_CUT_MV);
    } else if (vmin_mv < LIMITS_DIS_SOFT_MV) {
        /* linear 20 -> 60 A over 3.00 .. 3.10 V */
        uint32_t span = LIMITS_DIS_SOFT_MV - LIMITS_DIS_ZERO_MV;

        base = LIMITS_DIS_KNEE_DA + ((uint32_t)(vmin_mv - LIMITS_DIS_ZERO_MV) *
                                     (LIMITS_DIS_MAX_DA - LIMITS_DIS_KNEE_DA) + span - 1u) /
                                        span;
    } else {
        base = LIMITS_DIS_MAX_DA;
    }
    if (hottest_dc >= LIMITS_TEMP_CUT_DC) {
        return 0u;
    }
    if (hottest_dc > LIMITS_TEMP_DERATE_DC) {
        base = base * (uint32_t)(LIMITS_TEMP_CUT_DC - hottest_dc) /
               (uint32_t)(LIMITS_TEMP_CUT_DC - LIMITS_TEMP_DERATE_DC);
    }
    return (uint16_t)base;
}

void limits_init(struct limits_state *l)
{
    memset(l, 0, sizeof(*l));
    l->chg_latched_da = LIMITS_CHG_MAX_DA;
    l->charging = true;
}

void limits_update(struct limits_state *l, const uint16_t mv[PROTO_CELLS],
                   const int16_t temp_dc[PROTO_MODULES], const bool valid[PROTO_MODULES],
                   const uint32_t age_ms[PROTO_MODULES], struct limits *out)
{
    /* TODO 6: discharge and charge limits from the derating tables (charge_table and
     * discharge_table above): per cell voltage, hottest module temperature, SoC and data age,
     * with the charge limit stepping down only during one charge (spec section 7). The starter
     * returns 0/0. */
    (void)l;
    (void)mv;
    (void)temp_dc;
    (void)valid;
    (void)age_ms;
    out->dis_da = 0u;
    out->chg_da = 0u;
}

bool balance_allowed(const struct limits_state *l, int16_t current_da)
{
    if (current_da > SOC_REST_CUR_DA) {
        return false; /* discharge: no balancing while current flows */
    }
    if (current_da >= -SOC_REST_CUR_DA) {
        return true; /* rest */
    }
    return l->charging && l->chg_latched_da < LIMITS_CHG_MAX_DA; /* charge taper */
}

/* ---- protection (TODO 7) ------------------------------------------------------------------ */

void protect_init(struct protect_state *p)
{
    memset(p, 0, sizeof(*p));
}

uint32_t protect_update(struct protect_state *p, uint32_t now_ms, const uint16_t mv[PROTO_CELLS],
                        const int16_t temp_dc[PROTO_MODULES], bool link_ok, bool mains_closed,
                        int16_t current_da, bool *open_request)
{
    /* TODO 7: OV/UV/OT/comms-loss state machines with the timing in spec section 8; open the
     * contactors only on a cell fault and only at |I| <= 50 A, once per fault (spec sections 6
     * and 8). The starter keeps the contactors as they are. */
    (void)p;
    (void)now_ms;
    (void)mv;
    (void)temp_dc;
    (void)link_ok;
    (void)mains_closed;
    (void)current_da;
    if (open_request != NULL) {
        *open_request = false;
    }
    return 0u;
}

/* ---- balancing (TODO 8) ------------------------------------------------------------------- */

void balance_init(struct balance_state *b)
{
    memset(b, 0, sizeof(*b));
}

void balance_update(struct balance_state *b, uint32_t now_ms, const uint16_t mv[PROTO_CELLS],
                    const struct limits_state *l, int16_t current_da)
{
    /* TODO 8: during rest and charge taper bleed cells more than 15 mV above the module
     * minimum, at most 2 per module, re-evaluated every 1 s; stop within 5 mV (spec sections
     * 5, 7 and 8). The starter never balances. */
    (void)b;
    (void)now_ms;
    (void)mv;
    (void)l;
    (void)current_da;
}
