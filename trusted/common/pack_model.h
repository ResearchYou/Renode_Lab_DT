/* The trusted VoltChain pack (spec section 5).
 *
 * Every trusted node runs a full copy of this model. It is pure C11 with double arithmetic:
 * no libm, no allocation, no printing. With -ffp-contract=off it is bit-identical to
 * pack_ref.py on x86-64 and on Cortex-M4F soft double.
 */
#ifndef PACK_MODEL_H
#define PACK_MODEL_H

#include <stdint.h>
#include <stddef.h>

#define PACK_CELLS 16
#define PACK_MODULES 4
#define PACK_CELLS_PER_MODULE 4

#define PACK_DT 0.01                    /* virtual s per step */
#define PACK_DTP 0.6                    /* pack s per step: pack time runs 60x */
#define PACK_AMP_S_PER_AH 3600.0        /* pack s in one ampere-hour */

#define PACK_RUN_OFF_S 4000u            /* steps before the profile goes quiet */

#define PACK_CELL_MV_MAX 65535.0        /* uint16 views saturate here */
#define PACK_TEMP_DC_MIN (-32768.0)     /* int16 views saturate there */
#define PACK_TEMP_DC_MAX 32767.0
#define PACK_TEMP_DC_SCALE 10.0
#define PACK_VOLT_10MV_SCALE 100.0
#define PACK_CURRENT_DA_SCALE 10.0

#define PACK_CONTACTOR_OFF 0u
#define PACK_CONTACTOR_PRECHARGE 1u
#define PACK_CONTACTOR_RUN 2u
#define PACK_CONTACTOR_RUN_PRECHARGE_OPEN 3u

#define PACK_TEMP_SENSOR_OFFSET 0.3 /* high thermistor */
#define PACK_TEMP_SENSOR_OFFSET_LOW (-0.2) /* low thermistor */

/* The module 1 shunt has a constant -0.5 A offset in its reading (reported = true - 0.5 A);
 * the statement documents it as a property of the shunt. */
#define PACK_SHUNT_OFFSET_DA (-5)

#define PACK_DEFAULT_CAP_AH 20.0
#define PACK_DEFAULT_R0 0.0020
#define PACK_DEFAULT_SOC 0.70 /* the firmware starts from the nominal 72 % */
#define PACK_AGED_CELL 5u /* F1: cell 6 */
#define PACK_AGED_CAP_AH 10.0
#define PACK_AGED_R0 0.0032
#define PACK_AGED_SOC 0.44
#define PACK_HOT_CELL 12u /* F2: cell 13 */
#define PACK_HOT_SOC 0.88
#define PACK_DEFAULT_R1 0.0015
#define PACK_DEFAULT_TAU1_S 20.0
#define PACK_DEFAULT_BLEED_A 0.15
#define PACK_DEFAULT_C_TH 100.0
#define PACK_DEFAULT_R_TH 1.0
#define PACK_LOOSE_MODULE 2u /* F3: module 3 */
#define PACK_LOOSE_R_TH 3.0
#define PACK_DEFAULT_T_AMB 25.0
/* Just above what a BMU may open at (50 A), for longer than its 120 ms of waiting. The shunt reads 50.9 A. */
#define PACK_PLATEAU_A 51.4
#define PACK_PLATEAU_TICKS 40u
/* The climb flattens for a second from this tick on, 0.14 s after module 3 has crossed 50 degC. A BMU may open the mains as soon
 * as the current has stayed within 50 A for 120 ms; with 35 A it has 30 % of the limit to spare then. After it 60 A again:
 * who neither derates nor opens runs cell 6 empty. */
#define PACK_CREST_S 3490u
#define PACK_CREST_E_S 3590u
#define PACK_CREST_A 35.0

struct pack_params {
    double cap_ah[PACK_CELLS];
    double r0[PACK_CELLS];
    double soc0[PACK_CELLS];
    double r1;
    double tau1_s;
    double bleed_a;
    double c_th[PACK_MODULES];
    double r_th[PACK_MODULES];
    double t_amb;
    uint32_t plateau_tick; /* the climb asks for PACK_PLATEAU_A from here on; 0: never */
};

struct pack_inputs {
    uint8_t contactor; /* PACK_CONTACTOR_* */
    double dis_limit_a;
    double chg_limit_a;
    uint8_t bleed_mask[PACK_MODULES]; /* bit n = cell n+1 of the module */
};

struct pack_state {
    uint32_t tick;
    double soc[PACK_CELLS];
    double v1[PACK_CELLS];
    double v[PACK_CELLS];
    double temp[PACK_MODULES];
    double current;
    double demand;
};

/* Section 5 defaults, including the F1, F2 and F3 faults. */
void pack_default_params(struct pack_params *p);

void pack_init(struct pack_state *s, const struct pack_params *p);

/* One PACK_DT step; the current is the demand clamped to the limits while a main contactor is
 * closed, and the bleed resistors of the mask run too. */
void pack_step(struct pack_state *s, const struct pack_params *p, const struct pack_inputs *in);

/* Drive profile for a step index (integers only): A, positive = discharge. */
double pack_demand_a(const struct pack_params *p, uint32_t tick);

/* Open-circuit voltage for a state of charge, linear between table points, below 0 on the
 * 0-5% slope, flat above 1. */
double pack_ocv(double soc);

/* Views, truncated toward zero and saturating. */
uint16_t pack_cell_mv(const struct pack_state *s, int cell);
int16_t pack_temp_dc(const struct pack_state *s, int module, int sensor);
int16_t pack_current_da(const struct pack_state *s);
/* The module 1 shunt view (pack_current_da plus PACK_SHUNT_OFFSET_DA); TRUTH lines keep the
 * true current. */
int16_t pack_shunt_da(const struct pack_state *s);
uint16_t pack_voltage_10mv(const struct pack_state *s);
double pack_true_soc(const struct pack_state *s);

#endif