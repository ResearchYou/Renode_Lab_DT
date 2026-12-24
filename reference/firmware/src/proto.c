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
    const double cap_as = PROTO_CAP_A * 3600.0;

    if (!s->init) {
        for (int i = 0; i < PROTO_CELLS; i++) {
            s->soc[i] = SOC_INIT_CELL;
        }
        s->init = true;
        s->rest_ms = 0;
    }
    /* One virtual second is one pack minute: dt_s * 60 pack seconds of current. */
    double dsoc = ((double)current_da / 10.0) * ((double)dt_ms / 1000.0) * 60.0 / cap_as;

    for (int i = 0; i < PROTO_CELLS; i++) {
        s->soc[i] -= dsoc;
    }
    if (current_da <= SOC_REST_CUR_DA && current_da >= -SOC_REST_CUR_DA) {
        s->rest_ms += dt_ms;
    } else {
        s->rest_ms = 0;
    }
    if (s->rest_ms >= SOC_REST_MS) {
        double mean = 0.0;

        for (int i = 0; i < PROTO_CELLS; i++) {
            mean += soc_from_ocv_mv((double)mv[i]);
        }
        mean /= (double)PROTO_CELLS;
        for (int i = 0; i < PROTO_CELLS; i++) {
            s->soc[i] = mean;
        }
    }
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

static uint16_t charge_table(uint16_t vmax_mv)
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

static uint32_t derate_discharge_temp_da(uint32_t base, int16_t hottest_dc)
{
    if (hottest_dc >= LIMITS_TEMP_CUT_DC) {
        return 0u;
    }
    if (hottest_dc > LIMITS_TEMP_DERATE_DC) {
        base = base * (uint32_t)(LIMITS_TEMP_CUT_DC - hottest_dc) /
               (uint32_t)(LIMITS_TEMP_CUT_DC - LIMITS_TEMP_DERATE_DC);
    }
    return base;
}

static uint16_t discharge_table(uint16_t vmin_mv, int16_t hottest_dc)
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
    return (uint16_t)derate_discharge_temp_da(base, hottest_dc);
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
    uint16_t vmin = mv[0];
    uint16_t vmax = mv[0];
    int16_t hottest = temp_dc[0];
    bool stale = false;

    for (int i = 1; i < PROTO_CELLS; i++) {
        if (mv[i] < vmin) {
            vmin = mv[i];
        }
        if (mv[i] > vmax) {
            vmax = mv[i];
        }
    }
    for (int m = 0; m < PROTO_MODULES; m++) {
        if (!valid[m] || age_ms[m] > LIMITS_STALE_MS) {
            stale = true;
        }
        if (temp_dc[m] > hottest) {
            hottest = temp_dc[m];
        }
    }
    if (stale) {
        /* A module's data is gone or older than 500 ms: both limits go to 0, without
         * disturbing the charge latch (the charge resumes when the data is back). */
        out->dis_da = 0u;
        out->chg_da = 0u;
        return;
    }
    uint16_t chg = charge_table(vmax);

    /* The charge limit only steps down during one charge: the latch holds the smallest value
     * seen until the charge ends. A zero ends the charge; the latch re-arms for the next
     * charge once the table is back at 12 A. */
    if (!l->charging) {
        if (chg == LIMITS_CHG_MAX_DA) {
            l->charging = true;
            l->chg_latched_da = LIMITS_CHG_MAX_DA;
        }
    } else if (chg < l->chg_latched_da) {
        l->chg_latched_da = chg;
        if (chg == 0u) {
            l->charging = false;
        }
    }
    out->chg_da = l->chg_latched_da;
    out->dis_da = discharge_table(vmin, hottest);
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
    uint32_t flags = 0u;
    uint16_t vmax = 0u;
    uint16_t vmin = 0xFFFFu;
    int16_t tmax = temp_dc[0];

    for (int i = 0; i < PROTO_CELLS; i++) {
        if (mv[i] > vmax) {
            vmax = mv[i];
        }
        if (mv[i] < vmin) {
            vmin = mv[i];
        }
    }
    for (int m = 1; m < PROTO_MODULES; m++) {
        if (temp_dc[m] > tmax) {
            tmax = temp_dc[m];
        }
    }
    if (vmax >= PROT_OV_MV) {
        flags |= BMS_FLAG_OV;
    }
    if (vmin <= PROT_UV_MV) {
        flags |= BMS_FLAG_UV;
    }
    if (tmax >= PROT_OT_DC) {
        flags |= BMS_FLAG_OT;
    }
    if (!link_ok) {
        flags |= BMS_FLAG_COMMS;
    }
    enum prot_mode st = PROT_OK;

    if (!link_ok) {
        st = PROT_COMMS;
    } else if ((flags & BMS_FLAG_OT) != 0u) {
        st = PROT_OT;
    } else if ((flags & BMS_FLAG_OV) != 0u) {
        st = PROT_OV;
    } else if ((flags & BMS_FLAG_UV) != 0u) {
        st = PROT_UV;
    }
    if (st != p->state) {
        p->state = st;
        p->since_ms = now_ms;
        p->opened = false;
    }
    p->flags = flags;

    bool open = false;

    /* The mains may open only when a cell fault is latched (OV, UV, OT; a comms loss keeps the
     * mains closed and only zeroes the limits), the pack is not under load (|I| <= 50 A) and
     * the open has not already been done for this fault. */
    if ((flags & (BMS_FLAG_OV | BMS_FLAG_UV | BMS_FLAG_OT)) != 0u && mains_closed && !p->opened &&
        current_da <= PROT_OPEN_MAX_DA && current_da >= -PROT_OPEN_MAX_DA) {
        open = true;
        p->opened = true;
    }
    if (open_request != NULL) {
        *open_request = open;
    }
    return flags;
}

/* ---- balancing (TODO 8) ------------------------------------------------------------------- */

void balance_init(struct balance_state *b)
{
    memset(b, 0, sizeof(*b));
}

void balance_update(struct balance_state *b, uint32_t now_ms, const uint16_t mv[PROTO_CELLS],
                    const struct limits_state *l, int16_t current_da)
{
    /* Outside rest/taper (the pack is charging at full rate or discharging) a bleed is
     * cancelled at once; the 1 s period only limits new decisions. */
    if (!balance_allowed(l, current_da)) {
        bool any = false;

        for (uint8_t m = 0; m < PROTO_MODULES; m++) {
            any = any || b->mask[m] != 0u;
        }
        if (any || b->active) {
            memset(b->mask, 0, sizeof(b->mask));
            b->active = false;
        }
        return;
    }
    if (b->last_ms != 0u && now_ms - b->last_ms < BALANCE_PERIOD_MS) {
        return;
    }
    b->last_ms = now_ms;
    b->active = false;
    for (uint8_t m = 0; m < PROTO_MODULES; m++) {
        const uint16_t *cell = &mv[m * PROTO_CELLS_PER_MODULE];
        uint16_t min = cell[0];
        uint8_t mask = 0;
        uint8_t chosen = 0;
        uint8_t prev = b->mask[m];

        for (uint8_t n = 1; n < PROTO_CELLS_PER_MODULE; n++) {
            if (cell[n] < min) {
                min = cell[n];
            }
        }
        /* Cells already bleeding keep going down to the 5 mV stop band; new ones need 15 mV.
         * Among each group the highest cells go first, at most two per module. */
        for (int pass = 0; pass < 2 && chosen < BALANCE_MAX_PER_MODULE; pass++) {
            bool want_old = pass == 0;

            for (uint8_t pick = 0; pick < PROTO_CELLS_PER_MODULE && chosen < BALANCE_MAX_PER_MODULE;
                 pick++) {
                int best = -1;
                uint16_t best_over = 0;

                for (uint8_t n = 0; n < PROTO_CELLS_PER_MODULE; n++) {
                    uint16_t over;
                    uint16_t threshold;
                    bool was = ((prev >> n) & 1u) != 0u;

                    if ((mask >> n) & 1u) {
                        continue;
                    }
                    if (was != want_old) {
                        continue;
                    }
                    if (cell[n] <= min) {
                        continue;
                    }
                    over = (uint16_t)(cell[n] - min);
                    threshold = (uint16_t)(was ? BALANCE_STOP_MV + 1u : BALANCE_THRESHOLD_MV + 1u);
                    if (over < threshold) {
                        continue;
                    }
                    if (best < 0 || over >= best_over) {
                        best = n;
                        best_over = over;
                    }
                }
                if (best < 0) {
                    break;
                }
                mask |= (uint8_t)(1u << best);
                chosen++;
            }
        }
        b->mask[m] = mask;
        if (mask != 0u) {
            b->active = true;
        }
    }
}