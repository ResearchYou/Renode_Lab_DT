/* Reference BMU: TODOs 3-8 on top of the chain master.
 *
 * The precharge sequence (F6: 400 ms timeout, one retry 200 ms later) is a non-blocking state
 * machine stepped from the 10 ms tick. The 100 ms slot runs SNAPSHOT/READ_ALL, re-reads a
 * missing or stale answer inside the slot (F5), and then runs the pure control functions of
 * proto.c: SoC, derating limits, protection and balancing. The 10 ms tick sends LIMITS and
 * steps the contactor state machine; a fault that has latched opens the mains once, and only
 * when the pack current (GET_BUS) is at or below 50 A.
 */
#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "bms.h"
#include "pdu.h"

#define BMS_STARTUP_DELAY_MS 300u
#define BMS_SNAPSHOT_DELAY_MS 2u
#define BMS_RETRY_PERIOD_MS 100u
#define BMS_PING_RETRIES 1u
#define BMS_PING_LOCALIZE_RETRIES 0u
#define BMS_MEASURE_PERIOD_MS 100u
#define BMS_STALE_MS 500u
#define BMS_BAD_RECORD_REREAD_MS 100u

#define BMS_PRECHARGE_TIMEOUT_MS 400u
#define BMS_PRECHARGE_GAP_MS 200u
#define BMS_FIRST_CONTACTORS_MS 600u
#define BMS_INRUSH_NUM 9u
#define BMS_INRUSH_DEN 10u

#define BMS_STATUS_PERIOD_MS 100u

static uint32_t now_ms(void)
{
    return (uint32_t)k_uptime_get();
}

/* Wait (in 1 ms slices) until at or after at_ms; only used for the short startup handshake. */
static void wait_until(uint32_t at_ms)
{
    while ((int32_t)(at_ms - now_ms()) > 0) {
        k_sleep(K_MSEC(1));
    }
}

static void log_record(const struct chain_record *r)
{
    if (r->addr == 1u) {
        printk("REC addr=%u seq=%u mv=%u %u %u %u dc=%d %d st=%u da=%d v10=%u\n", r->addr, r->seq,
               r->mv[0], r->mv[1], r->mv[2], r->mv[3], r->ddegc[0], r->ddegc[1], r->status,
               r->pack_da, r->pack_10mv);
    } else {
        printk("REC addr=%u seq=%u mv=%u %u %u %u dc=%d %d st=%u\n", r->addr, r->seq, r->mv[0],
               r->mv[1], r->mv[2], r->mv[3], r->ddegc[0], r->ddegc[1], r->status);
    }
}

/* Decode a READ_ALL/READ_ONE answer payload (records 4..1, 15/19 bytes each). */
static int decode_records(const struct chain_frame *fr, struct chain_record *out, int max,
                          bool log)
{
    int count = 0;

    for (size_t n = 0; n < fr->payload_len;) {
        size_t rec_len;
        struct chain_record r;

        rec_len = fr->payload[n] == 1u ? CHAIN_RECORD_SHUNT_LEN : CHAIN_RECORD_LEN;
        if (n + rec_len > fr->payload_len ||
            chain_rec_decode(&fr->payload[n], rec_len, &r) != 0 || r.addr < 1u ||
            r.addr > BMS_MODULES) {
            printk("C BAD record at %u\n", (unsigned)n);
            break;
        }
        if (log) {
            log_record(&r);
        }
        if (out != NULL && count < max) {
            out[count] = r;
        }
        count++;
        n += rec_len;
    }
    return count;
}

static bool bms_bus_ready(uint16_t pack_10mv)
{
    struct pdu_bus bus;

    if (pack_10mv == 0 || pdu_get_bus(&bus) != 0) {
        return false;
    }
    return (uint32_t)bus.bus_10mv * BMS_INRUSH_DEN >= (uint32_t)pack_10mv * BMS_INRUSH_NUM;
}

/* PING 1..4 with hop counters that count the hops: locates a missing module (F4). */
void bms_ping_localize(struct bms *bms)
{
    /* TODO 4: PING 1..4 with hop counters that count the hops to locate a missing module (F4);
     * set bms->unreachable and bms->link_ok (spec sections 6 and 7). */
    bms->unreachable = 0;
    bms->link_ok = true;
}

/* One READ_ALL answer: keep the fresh records, age the missing ones, flag a lagging seq (a
 * CMU that missed the SNAPSHOT answers its previous seq with its old data). */
static bool apply_records(struct bms *bms, const struct chain_frame *rsp,
                          struct chain_record *records, bool log_all)
{
    struct chain_record recs[BMS_MODULES];
    bool got[BMS_MODULES] = {false};
    int count = 0;
    bool missing = false;
    bool all_fresh = true;

    bms->seq_stale = false;
    if ((rsp->cmd & 0xC0u) != 0xC0u && rsp->payload_len > 0) {
        count = decode_records(rsp, recs, BMS_MODULES, log_all);
    }
    for (int i = 0; i < count; i++) {
        uint8_t idx = (uint8_t)(recs[i].addr - 1u);

        if ((recs[i].status & CHAIN_STATUS_VALID) == 0 || idx >= BMS_MODULES) {
            continue;
        }
        if (bms->have_seq[idx] && recs[i].seq == bms->last_seq[idx]) {
            bms->mod[idx].seq_age++;
            bms->seq_stale = true;
        } else {
            if (!log_all) {
                log_record(&recs[i]);
            }
            bms->have_seq[idx] = true;
            bms->last_seq[idx] = recs[i].seq;
            bms->mod[idx].seq_age = 0;
            bms->mod[idx].rec = recs[i];
            bms->mod[idx].age_ms = 0;
            bms->mod[idx].have = true;
            bms->mod[idx].valid = true;
            got[idx] = true;
        }
    }
    for (uint8_t i = 0; i < BMS_MODULES; i++) {
        if (!got[i]) {
            missing = true;
            if (bms->mod[i].have) {
                bms->mod[i].age_ms += BMS_MEASURE_PERIOD_MS;
            }
        }
        if (bms->mod[i].have) {
            bms->mod[i].valid = got[i] && bms->mod[i].seq_age == 0 &&
                                bms->mod[i].age_ms <= BMS_STALE_MS;
        }
        if (!bms->mod[i].have || bms->mod[i].age_ms > 0 || bms->mod[i].seq_age != 0 ||
            !bms->mod[i].valid || !got[i]) {
            all_fresh = false;
        }
        if (records != NULL) {
            records[i] = bms->mod[i].rec;
        }
    }
    if (missing) {
        /* Localise once per slot: the in-slot re-reads repeat the same round. */
        if (bms->ping_slot_ms != bms->slot_ms || bms->unreachable == 0) {
            bms->ping_slot_ms = bms->slot_ms;
            bms_ping_localize(bms);
        }
    } else if (bms->unreachable != 0) {
        bms->unreachable = 0;
        bms->link_ok = true;
        printk("C PING recovered\n");
    }
    if (all_fresh) {
        bms->link_ok_ms = bms->slot_ms;
        bms->link_ok = true;
    }
    return all_fresh;
}

/* TODO 4: one measurement round: SNAPSHOT, READ_ALL 2 ms later, validate records, per-module
 * age, PING localisation when a module goes missing. Returns true when all four modules
 * answered with fresh valid data. */
bool bms_measure(struct bms *bms, uint32_t now, struct chain_record *records, bool log_all)
{
    /* TODO 4: SNAPSHOT then READ_ALL 2 ms later, validate records, per-module age tracking,
     * PING localisation when a module goes missing; return true when all four modules
     * answered with fresh valid data (spec sections 6 and 7). */
    (void)bms;
    (void)now;
    (void)records;
    (void)log_all;
    return false;
}

/* TODO 3: auto-address (expect 4 modules) and PING 1..4, then arm the precharge state machine
 * (bms_step). The pack voltage is read by the first measurement slot at 1.0 s; the 100 ms
 * measurement grid starts there. */
void bms_startup(struct bms *bms)
{
    /* TODO 3: auto-address (expect 4 modules), PING 1..4, then arm the precharge state
     * machine; the pack voltage comes from the first measurement slot (spec sections 6 and 7).
     * The starter leaves the contactors open and the limits 0. */
    bms->modules_found = 0;
    bms->pack_10mv = 0;
    bms->pc_state = BMS_PC_IDLE;
}

/* The precharge state machine on the 10 ms tick: CONTACTORS 1 at 0.6 s, wait up to 400 ms
 * for the bus at 90 % of the pack; on timeout (F6) open all, wait 200 ms, retry once; then
 * close the mains and open the precharge relay. */
void bms_step(struct bms *bms, uint32_t now)
{
    /* TODO 3: precharge state machine on the 10 ms tick: CONTACTORS 1 at 0.6 s, wait up to
     * 400 ms for the bus at 90 % of the pack; on timeout (F6) open all, wait 200 ms, retry
     * once; then close the mains and open the precharge relay (spec sections 6 and 7).
     * The starter keeps the contactors open. */
    (void)bms;
    (void)now;
}

/* Copy the fresh per-cell voltages and module temperatures out of the records, and the shunt
 * current / pack voltage from module 1. */
static void collect_inputs(struct bms *bms)
{
    for (uint8_t m = 0; m < BMS_MODULES; m++) {
        const struct chain_record *r = &bms->mod[m].rec;

        for (uint8_t n = 0; n < PROTO_CELLS_PER_MODULE; n++) {
            bms->mv[m * PROTO_CELLS_PER_MODULE + n] = r->mv[n];
        }
        bms->temp_dc[m] = r->ddegc[0] > r->ddegc[1] ? r->ddegc[0] : r->ddegc[1];
    }
    if (bms->mod[0].have) {
        bms->current_da = bms->mod[0].rec.pack_da;
        bms->pack_10mv = bms->mod[0].rec.pack_10mv;
    }
}

/* TODO 5-8 control step, once per 100 ms slot after the records are in. The current comes
 * from the module 1 shunt (0.1 A, positive = discharge). Protection is evaluated first; a
 * latched fault may open the mains, and the opening is deferred while |I| > 50 A. */
static void bms_control(struct bms *bms, uint32_t at_ms)
{
    /* TODO 5-8: after the records are in, run soc_update, limits_update, protect_update and
     * balance_update, send STATUS and keep the limits at 0 until the data is trusted
     * (spec section 7). The starter sends zero limits and no STATUS. */
    (void)at_ms;
    bms->lim.dis_da = 0u;
    bms->lim.chg_da = 0u;
}

uint16_t bms_min_mv(const struct bms *bms)
{
    uint16_t v = bms->mv[0];

    for (int i = 1; i < BMS_CELLS; i++) {
        if (bms->mv[i] < v) {
            v = bms->mv[i];
        }
    }
    return v;
}

uint16_t bms_max_mv(const struct bms *bms)
{
    uint16_t v = bms->mv[0];

    for (int i = 1; i < BMS_CELLS; i++) {
        if (bms->mv[i] > v) {
            v = bms->mv[i];
        }
    }
    return v;
}

int16_t bms_max_temp(const struct bms *bms)
{
    int16_t t = bms->temp_dc[0];

    for (int m = 1; m < BMS_MODULES; m++) {
        if (bms->temp_dc[m] > t) {
            t = bms->temp_dc[m];
        }
    }
    return t;
}

/* SET_BALANCE for every module whose mask changed: mask (4 bits) and the duration in 0.1 pack
 * minute units (duration 10 = 1 pack minute = 100 physics ticks = the 1 s re-evaluation period).
 * A zero mask cancels the module's bleed. */
void bms_send_balance(struct bms *bms)
{
    /* TODO 8: send SET_BALANCE for every module whose bleed mask changed: mask (4 bits) and
     * the duration in 0.1 pack minute units (spec sections 3, 7 and 8). The starter never
     * balances. */
    (void)bms;
}

/* One 100 ms slot: SNAPSHOT, READ_ALL 2 ms after the SNAPSHOT, validate the records, then the
 * control step. A missing or stale answer (F5: a record with a bad CRC is dropped by the link)
 * is not re-read inside the slot: the limits hold for that one round and the next slot's
 * READ_ALL is the re-read (100 ms later, within F5's 100 ms). Two missed rounds in a row zero
 * the limits (F4). */
void bms_slot(struct bms *bms, uint32_t at_ms)
{
    /* TODO 4-8: one 100 ms slot: SNAPSHOT + READ_ALL, validate the records, then the control
     * step; a missing or stale answer holds the limits for this round, the next slot is the
     * re-read (spec sections 6-8). The starter does nothing. */
    (void)bms;
    (void)at_ms;
}

/* Fallback for a slot that slipped: if the slot grid has not run for more than one period
 * after a failed round, re-read here (the next slot is normally the re-read, F5). */
void bms_service(struct bms *bms, uint32_t now)
{
    /* TODO 4: fallback re-read if the slot grid slipped after a failed round (F5). The starter
     * does nothing. */
    (void)bms;
    (void)now;
}

/* LIMITS every 100 ms from the control state (and from the 10 ms tick so the PDU watchdog
 * never trips). */
void bms_limits_send(struct bms *bms)
{
    /* TODO 6: send the current limits on the PDU link (every 100 ms, and from the 10 ms tick
     * so the PDU watchdog never trips, spec sections 4 and 7). The starter sends 0/0. */
    pdu_send_limits(bms->lim.dis_da, bms->lim.chg_da);
}

void bms_init(struct bms *bms)
{
    memset(bms, 0, sizeof(*bms));
    bms->link_ok = true;
    bms->pc_state = BMS_PC_IDLE;
    bms->lim.dis_da = 0u;
    bms->lim.chg_da = 0u;
    soc_init(&bms->soc);
    limits_init(&bms->lim_state);
    protect_init(&bms->prot);
    balance_init(&bms->bal);
}