/* Battery management: startup (TODO 3), measurement (TODO 4), SoC, limits, protection and
 * balancing (TODOs 5-8). The pure logic lives in proto.c; this module owns the state, the
 * chain/PDU I/O and the schedule. */
#ifndef BMS_H
#define BMS_H

#include <stdbool.h>
#include <stdint.h>

#include "chain.h"
#include "proto.h"

#define BMS_MODULES CHAIN_MODULES
#define BMS_CELLS 16u

struct bms_module {
    struct chain_record rec;
    uint32_t age_ms;   /* since the last valid record */
    uint32_t seq_age;  /* READ_ALL rounds since the seq changed */
    bool have;
    bool valid;        /* fresh valid record within the stale window */
};

/* Precharge state machine, stepped from the 10 ms tick. */
enum bms_pc_state {
    BMS_PC_IDLE,      /* waiting for 0.6 s */
    BMS_PC_PRECHARGE, /* CONTACTORS 1, waiting for the bus at 90 % */
    BMS_PC_GAP,       /* all open, 200 ms before the retry */
    BMS_PC_RETRY,     /* retry CONTACTORS 1 */
    BMS_PC_RUN,       /* mains closed, 200 ms before opening the precharge relay */
    BMS_PC_DONE,
};

struct bms {
    uint8_t modules_found;
    struct bms_module mod[BMS_MODULES];
    uint8_t last_seq[BMS_MODULES];
    bool have_seq[BMS_MODULES];
    uint32_t round;
    uint32_t flags;
    bool mains_closed;
    uint32_t link_ok_ms;   /* last time one full fresh round was seen */
    uint8_t unreachable;   /* bitmask of modules that failed the last PING localization */
    uint32_t ping_slot_ms; /* slot whose missing round last ran PING localization */
    bool link_ok;
    uint32_t bad_record_ms; /* slot time of the last round with a missing/stale record, 0 = ok */
    uint8_t missed_rounds;  /* consecutive rounds with a missing/stale answer */
    bool seq_stale;         /* this round had a repeated seq (stale latched data) */
    uint32_t slot_ms;       /* current slot time (for age bookkeeping) */
    uint32_t last_slot_ms;
    uint16_t pack_10mv;
    enum bms_pc_state pc_state;
    uint32_t pc_since_ms;

    /* TODOs 5-8 state. */
    struct soc_state soc;
    struct limits_state lim_state;
    struct limits lim;
    struct protect_state prot;
    struct balance_state bal;
    uint8_t bal_sent[BMS_MODULES]; /* last mask sent per module */
    uint32_t last_bal_ms;          /* bal.last_ms of the last SET_BALANCE pass */
    int16_t current_da;
    bool open_safe_active;    /* current has stayed within the 50 A opening band */
    uint32_t open_safe_since_ms;
    uint16_t mv[BMS_CELLS];
    int16_t temp_dc[BMS_MODULES];
    uint32_t last_status_ms;
};

/* The precharge state machine (TODO 3), called from the 10 ms tick. */
void bms_step(struct bms *bms, uint32_t now_ms);
void bms_ping_localize(struct bms *bms);

/* TODO 3: auto-address, precharge with one retry (F6), close mains. */
void bms_startup(struct bms *bms);

/* TODO 4: one 100 ms measurement round: SNAPSHOT, READ_ALL, validate; PING if missing.
 * Returns true when all four modules answered with fresh valid data. */
bool bms_measure(struct bms *bms, uint32_t now_ms, struct chain_record *records, bool log_all);

/* Fallback re-read if the slot grid slipped after a failed round (normally the next slot is
 * the re-read, F5). */
void bms_service(struct bms *bms, uint32_t now_ms);

/* TODO 4-8: one 100 ms slot: SNAPSHOT + READ_ALL, validate the records, then the control step
 * (soc_update, limits_update, protect, balance_update, STATUS, LIMITS, any contactor opening).
 * A missing or stale answer holds the limits for this round; the next slot is the re-read. */
void bms_slot(struct bms *bms, uint32_t at_ms);

/* TODO 6: send the current limits on the PDU link. Also called from the 10 ms tick. */
void bms_limits_send(struct bms *bms);

/* TODO 8: send SET_BALANCE for every module whose bleed mask changed. */
void bms_send_balance(struct bms *bms);

uint16_t bms_min_mv(const struct bms *bms);
uint16_t bms_max_mv(const struct bms *bms);
int16_t bms_max_temp(const struct bms *bms);

void bms_init(struct bms *bms);

#endif