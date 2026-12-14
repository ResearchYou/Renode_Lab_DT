/* Runs a scripted input sequence through the pack model and prints a CSV trace.
 *
 * usage: ./pack_trace A|B|C
 * The scripts, the column order and the number format match pack_ref.py exactly;
 * test_pack_equivalence.py compares the two outputs as strings.
 */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "../common/pack_model.h"

#define RUN_TICKS 4100u
#define CSV_EVERY_TICKS 10u
#define ALL_BLEED 0xFu

#define F_CONTACTOR 0x01u
#define F_DIS 0x02u
#define F_CHG 0x04u
#define F_BLEED(M) (0x08u << (M))

#define CONTACTOR(T, STATE) {(T), F_CONTACTOR, {.contactor = (STATE)}}
#define LIMITS(T, DIS, CHG) {(T), F_DIS | F_CHG, {.dis_limit_a = (DIS), .chg_limit_a = (CHG)}}
#define BLEED(T, MODULE, MASK) {(T), F_BLEED(MODULE), {.bleed_mask = {[(MODULE)] = (MASK)}}}

/* `fields` names the inputs the change touches, so a cleared bleed or zero limit still applies
 * where a script sets it. */
struct scripted_change {
    uint32_t tick;
    uint32_t fields;
    struct pack_inputs change;
};

/* A: contactor closes at tick 100, fixed limits 60 A discharge / 12 A charge, no BMU. */
static const struct scripted_change script_a[] = {
    CONTACTOR(100u, PACK_CONTACTOR_RUN),
};

/* B: the same run with a scripted, well-behaved BMU: charge taper, balancing of cell 13, then
 * discharge derating on the hill. Limits it does not touch keep the previous values. */
static const struct scripted_change script_b[] = {
    CONTACTOR(100u, PACK_CONTACTOR_RUN),
    LIMITS(817u, 60.0, 6.0),
    BLEED(1300u, 3u, 0x1u),
    BLEED(1600u, 3u, 0x0u),
    LIMITS(3550u, 30.0, 6.0),
    LIMITS(3800u, 15.0, 6.0),
};

/* C: contactors stay open, so every cell bleeds for ticks 500-1500. */
static const struct scripted_change script_c[] = {
    BLEED(500u, 0u, ALL_BLEED), BLEED(500u, 1u, ALL_BLEED), BLEED(500u, 2u, ALL_BLEED), BLEED(500u, 3u, ALL_BLEED),
    BLEED(1500u, 0u, 0x0u),     BLEED(1500u, 1u, 0x0u),     BLEED(1500u, 2u, 0x0u),     BLEED(1500u, 3u, 0x0u),
};

static const char HEADER[] =
    "tick,v0,v1,v2,v3,v4,v5,v6,v7,v8,v9,v10,v11,v12,v13,v14,v15,"
    "soc0,soc1,soc2,soc3,soc4,soc5,soc6,soc7,soc8,soc9,soc10,soc11,soc12,soc13,soc14,soc15,"
    "temp0,temp1,temp2,temp3,current,demand,"
    "mv0,mv1,mv2,mv3,mv4,mv5,mv6,mv7,mv8,mv9,mv10,mv11,mv12,mv13,mv14,mv15,"
    "dc0,dc1,dc2,dc3,dc4,dc5,dc6,dc7,i_da,v10mv";

/* Inputs the script does not change keep their value. */
static void apply(struct pack_inputs *in, const struct scripted_change *c)
{
    if (c->fields & F_CONTACTOR) {
        in->contactor = c->change.contactor;
    }
    if (c->fields & F_DIS) {
        in->dis_limit_a = c->change.dis_limit_a;
    }
    if (c->fields & F_CHG) {
        in->chg_limit_a = c->change.chg_limit_a;
    }
    for (int m = 0; m < PACK_MODULES; m++) {
        if (c->fields & F_BLEED(m)) {
            in->bleed_mask[m] = c->change.bleed_mask[m];
        }
    }
}

static void emit(const struct pack_state *s)
{
    printf("%u", (unsigned)s->tick);
    for (int i = 0; i < PACK_CELLS; i++) {
        printf(",%.17g", s->v[i]);
    }
    for (int i = 0; i < PACK_CELLS; i++) {
        printf(",%.17g", s->soc[i]);
    }
    for (int m = 0; m < PACK_MODULES; m++) {
        printf(",%.17g", s->temp[m]);
    }
    printf(",%.17g,%.17g", s->current, s->demand);
    for (int i = 0; i < PACK_CELLS; i++) {
        printf(",%u", pack_cell_mv(s, i));
    }
    for (int m = 0; m < PACK_MODULES; m++) {
        for (int sensor = 0; sensor < 2; sensor++) {
            printf(",%d", (int)pack_temp_dc(s, m, sensor));
        }
    }
    printf(",%d,%u\n", (int)pack_current_da(s), pack_voltage_10mv(s));
}

int main(int argc, char **argv)
{
    const struct scripted_change *script;
    size_t count;

    if (argc != 2 || strcmp(argv[1], "A") == 0) {
        script = script_a;
        count = sizeof(script_a) / sizeof(script_a[0]);
    } else if (strcmp(argv[1], "B") == 0) {
        script = script_b;
        count = sizeof(script_b) / sizeof(script_b[0]);
    } else if (strcmp(argv[1], "C") == 0) {
        script = script_c;
        count = sizeof(script_c) / sizeof(script_c[0]);
    } else {
        fprintf(stderr, "usage: %s A|B|C\n", argv[0]);
        return 2;
    }

    struct pack_params p;
    struct pack_state s;
    struct pack_inputs in;
    size_t next = 0;

    pack_default_params(&p);
    pack_init(&s, &p);
    memset(&in, 0, sizeof(in));
    in.dis_limit_a = 60.0;
    in.chg_limit_a = 12.0;
    puts(HEADER);
    for (uint32_t k = 0; k < RUN_TICKS; k++) {
        while (next < count && script[next].tick <= k) {
            apply(&in, &script[next]);
            next++;
        }
        pack_step(&s, &p, &in);
        if ((k + 1u) % CSV_EVERY_TICKS == 0u) {
            emit(&s);
        }
    }
    return 0;
}