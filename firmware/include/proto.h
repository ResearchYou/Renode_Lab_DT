/* TODOs 5-8 as pure functions: SoC, derating limits, protection, balancing.
 *
 * No Zephyr, no I/O, no allocation: the host gate links this file and the BMU calls the same
 * functions with the wall clock passed in. All quantities are the ones the CMU records and the
 * PDU link carry: mV, 0.1 degC, 0.1 A, 0.1 % SoC, milliseconds. Limits and SoC are in 0.1 A
 * units (0.1 A for the PDU wire, 0.1 % for STATUS).
 */
#ifndef PROTO_H
#define PROTO_H

#include <stdbool.h>
#include <stdint.h>

#include "chain.h"

#define PROTO_MODULES 4
#define PROTO_CELLS 16
#define PROTO_CELLS_PER_MODULE 4

/* Pack model constants. One virtual second is one pack minute. */
#define PROTO_CAP_A 20.0 /* rated cell capacity, Ah; one virtual second = 60 pack s */
#define PROTO_AGED_CELL 5       /* cell 6 (F1), counted from 0 */
#define PROTO_CAP_AGED_A 10.0   /* its capacity, Ah */

/* OCV table: permille of SoC and mV. Below 0 % the 0-5 % slope continues
 * (6 V per unit SoC); above 100 % the OCV stays at 4.200 V. */
#define OCV_POINTS 13
#define OCV_BELOW_SLOPE_MV_PER_SOC 6000.0
extern const uint16_t ocv_permille[OCV_POINTS];
extern const uint16_t ocv_mv[OCV_POINTS];

/* STATUS flags: which protection / fault the BMU logged. */
#define BMS_FLAG_PRECHARGE_F6 0x01u
#define BMS_FLAG_COMMS 0x02u
#define BMS_FLAG_OV 0x04u
#define BMS_FLAG_UV 0x08u
#define BMS_FLAG_OT 0x10u

/* ---- SoC (TODO 5) ------------------------------------------------------------------------ */

double ocv_mv_from_soc(double soc);
double soc_from_ocv_mv(double mv);

#define SOC_REST_MS 2000u        /* OCV correction after this long with |I| < 0.5 A */
#define SOC_REST_CUR_DA 5        /* 0.5 A in 0.1 A units */
#define SOC_INIT_CELL 0.72       /* first reading before the OCV correction (F2: cell 13 is full) */

struct soc_state {
    double soc[PROTO_CELLS]; /* one per cell, may be negative before the OCV correction */
    uint32_t rest_ms;        /* how long |I| has stayed under the OCV threshold */
    bool init;
};

void soc_init(struct soc_state *s);
/* Coulomb count dt_ms from the shunt current (positive = discharge); the per-cell values are
 * the pack mean SoC; after 2 s of |I| < 0.5 A every cell takes the mean of the per-cell OCV
 * estimates. */
void soc_update(struct soc_state *s, int16_t current_da, const uint16_t mv[PROTO_CELLS],
                uint32_t dt_ms);
double soc_pack(const struct soc_state *s);
uint16_t soc_pack10(const struct soc_state *s);

/* ---- derating limits (TODO 6) ------------------------------------------------------------- */

#define LIMITS_DIS_MAX_DA 600u  /* 60 A */
#define LIMITS_CHG_MAX_DA 120u  /* 12 A */
#define LIMITS_CHG_TAPER_DA 60u /* 6 A at 4.15 V */
#define LIMITS_CHG_LOW_DA 20u   /* 2 A at 4.18 V */
#define LIMITS_CHG_TAPER_MV 4150u
#define LIMITS_CHG_LOW_MV 4180u
#define LIMITS_CHG_ZERO_MV 4200u
#define LIMITS_DIS_SOFT_MV 3100u
#define LIMITS_DIS_ZERO_MV 3000u
#define LIMITS_DIS_CUT_MV 2900u
#define LIMITS_DIS_KNEE_DA 200u  /* 20 A at 3.00 V */
#define LIMITS_TEMP_DERATE_DC 500 /* 50.0 degC */
#define LIMITS_TEMP_CUT_DC 600    /* 60.0 degC */
#define LIMITS_STALE_MS 500u      /* a module's data older than this: discharge 0 */

struct limits {
    uint16_t dis_da;
    uint16_t chg_da;
};

struct limits_state {
    uint16_t chg_latched_da; /* the smallest charge limit of the current charge */
    bool charging;           /* the latch is armed (the last charge limit was not 0) */
};

void limits_init(struct limits_state *l);
/* Section 7 tables over the per-cell voltages and the hottest module; the charge limit only
 * steps down until a charge reaches 12 A again, the discharge limit is 0 when any module's
 * data is invalid or older than 500 ms. */
void limits_update(struct limits_state *l, const uint16_t mv[PROTO_CELLS],
                   const int16_t temp_dc[PROTO_MODULES], const bool valid[PROTO_MODULES],
                   const uint32_t age_ms[PROTO_MODULES], struct limits *out);

/* ---- protection (TODO 7) ------------------------------------------------------------------ */

#define PROT_OV_MV 4200u        /* over-voltage threshold, reported cell mV */
#define PROT_UV_MV 2850u        /* under-voltage threshold (F1: keep above 2.85 V) */
#define PROT_OT_DC 600          /* over-temperature threshold, 0.1 degC */
#define PROT_OPEN_MAX_DA 500    /* never open contactors above |I| = 50 A */
#define PROT_HOLD_MS 300u       /* comms loss holds the limit at 0 at least this long */
#define PROT_RECOVER_MS 300u    /* limits back within 300 ms after the link returns */

enum prot_mode {
    PROT_OK = 0,
    PROT_OV = 1,
    PROT_UV = 2,
    PROT_OT = 3,
    PROT_COMMS = 4,
};

struct protect_state {
    enum prot_mode state;
    uint32_t flags;
    uint32_t since_ms;
    bool opened; /* the mains were opened for the current fault */
};

void protect_init(struct protect_state *p);
/* Returns the flags for STATUS and sets *open_request when the mains may be opened now: a
 * fault is active, the mains are closed, and |I| <= 50 A. The open is one-shot (p->opened). */
uint32_t protect_update(struct protect_state *p, uint32_t now_ms, const uint16_t mv[PROTO_CELLS],
                        const int16_t temp_dc[PROTO_MODULES], bool link_ok, bool mains_closed,
                        int16_t current_da, bool *open_request);

/* ---- balancing (TODO 8) ------------------------------------------------------------------- */

#define BALANCE_THRESHOLD_MV 15u
#define BALANCE_STOP_MV 5u
#define BALANCE_MAX_PER_MODULE 2u
#define BALANCE_PERIOD_MS 1000u

struct balance_state {
    uint8_t mask[PROTO_MODULES];
    uint32_t last_ms;
    bool active;
};

void balance_init(struct balance_state *b);
/* Whether balancing is allowed now: rest (|I| < 0.5 A) or charge taper (charging and the
 * charge limit latched below 12 A); never during discharge. */
bool balance_allowed(const struct limits_state *l, int16_t current_da);
/* Re-evaluated at most every 1000 ms: bleed cells more than 15 mV above the module minimum,
 * at most 2 per module, and stop a bleeding cell once it is within 5 mV of the minimum. */
void balance_update(struct balance_state *b, uint32_t now_ms, const uint16_t mv[PROTO_CELLS],
                    const struct limits_state *l, int16_t current_da);

#endif