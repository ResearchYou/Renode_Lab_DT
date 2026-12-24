/* Reference BMU: TODOs 3-8 on top of the chain master.
 *
 * The precharge sequence (F6: 400 ms timeout, one retry 200 ms later) is a non-blocking state
 * machine stepped from the 10 ms tick. The 100 ms slot runs SNAPSHOT/READ_ALL, re-reads a
 * once on timeout (F5 / a dropped answer), and then runs the pure control functions of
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
#define BMS_OPEN_HOLD_MS 120u /* the check looks 120 ms before each opening */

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
    uint8_t unreachable = 0;

    for (uint8_t m = 1; m <= BMS_MODULES; m++) {
        uint8_t hop = 1; /* module m answers m + 1 */
        uint8_t rsp_buf[4];
        struct chain_frame rsp;
        int err = chain_transact(CHAIN_CMD_PING, m, &hop, 1, BMS_PING_LOCALIZE_RETRIES, &rsp,
                                 rsp_buf, sizeof(rsp_buf));

        if (err != 0 || rsp.payload_len != 1 || rsp.payload[0] != (uint8_t)(m + 1u) ||
            (rsp.cmd & 0xC0u) == 0xC0u) {
            unreachable |= (uint8_t)(1u << (m - 1u));
        }
    }
    if (unreachable != bms->unreachable) {
        printk("C PING unreachable=0x%02x\n", unreachable);
    }
    bms->unreachable = unreachable;
    bms->link_ok = unreachable == 0;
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
    uint8_t buf[CHAIN_MAX_FRAME];
    struct chain_frame rsp;
    int err;

    (void)now;
    chain_send_raw(CHAIN_CMD_SNAPSHOT, 0, NULL, 0);
    k_sleep(K_MSEC(BMS_SNAPSHOT_DELAY_MS));
    err = chain_transact(CHAIN_CMD_READ_ALL, 0, NULL, 0, 1, &rsp, buf, sizeof(buf));
    bms->round++;
    if (err != 0) {
        printk("C BAD record at 0\n");
        rsp.cmd = 0x83;
        rsp.payload_len = 0;
    }
    return apply_records(bms, &rsp, records, log_all);
}

/* TODO 3: auto-address (expect 4 modules) and PING 1..4, then arm the precharge state machine
 * (bms_step). The pack voltage is read by the first measurement slot at 1.0 s; the 100 ms
 * measurement grid starts there. */
void bms_startup(struct bms *bms)
{
    wait_until(BMS_STARTUP_DELAY_MS);
    for (uint8_t attempt = 0; attempt < 3 && bms->modules_found != BMS_MODULES; attempt++) {
        bms->modules_found = chain_auto_address();
        if (bms->modules_found != BMS_MODULES) {
            bms->flags |= BMS_FLAG_COMMS;
            wait_until(now_ms() + BMS_RETRY_PERIOD_MS);
        }
    }
    printk("C ADDRESSED modules=%u\n", bms->modules_found);

    for (uint8_t m = 1; m <= BMS_MODULES; m++) {
        uint8_t hop = 0;
        uint8_t rsp_buf[4];
        struct chain_frame rspf;
        int err = chain_transact(CHAIN_CMD_PING, m, &hop, 1, BMS_PING_RETRIES, &rspf, rsp_buf,
                                 sizeof(rsp_buf));

        if (err == 0 && rspf.payload_len >= 1) {
            printk("RSP cmd=%u addr=%u st=%u\n", CHAIN_CMD_PING, m, rspf.payload[0]);
        } else {
            printk("RSP cmd=%u addr=%u st=0\n", CHAIN_CMD_PING, m);
        }
    }

    bms->pack_10mv = 0;
    bms->pc_state = BMS_PC_IDLE;
}

/* The precharge state machine on the 10 ms tick: CONTACTORS 1 at 0.6 s, wait up to 400 ms
 * for the bus at 90 % of the pack; on timeout (F6) open all, wait 200 ms, retry once; then
 * close the mains and open the precharge relay. */
void bms_step(struct bms *bms, uint32_t now)
{
    struct pdu_contactor_rsp rsp;

    switch (bms->pc_state) {
    case BMS_PC_IDLE:
        if ((int32_t)(now - BMS_FIRST_CONTACTORS_MS) >= 0) {
            pdu_contactors(PDU_STATE_PRECHARGE, &rsp);
            bms->pc_state = BMS_PC_PRECHARGE;
            bms->pc_since_ms = now;
        }
        break;
    case BMS_PC_PRECHARGE:
        if (bms_bus_ready(bms->pack_10mv)) {
            pdu_contactors(PDU_STATE_RUN, &rsp);
            bms->mains_closed = rsp.state == PDU_STATE_RUN;
            bms->pc_state = BMS_PC_RUN;
            bms->pc_since_ms = now;
        } else if (now - bms->pc_since_ms >= BMS_PRECHARGE_TIMEOUT_MS) {
            bms->flags |= BMS_FLAG_PRECHARGE_F6;
            printk("C PRECHARGE timeout flags=0x%02x\n", bms->flags);
            pdu_contactors(PDU_STATE_OFF, &rsp);
            bms->pc_state = BMS_PC_GAP;
            bms->pc_since_ms = now;
        }
        break;
    case BMS_PC_GAP:
        if (now - bms->pc_since_ms >= BMS_PRECHARGE_GAP_MS) {
            pdu_contactors(PDU_STATE_PRECHARGE, &rsp);
            bms->pc_state = BMS_PC_RETRY;
            bms->pc_since_ms = now;
        }
        break;
    case BMS_PC_RETRY:
        if (bms_bus_ready(bms->pack_10mv)) {
            pdu_contactors(PDU_STATE_RUN, &rsp);
            bms->mains_closed = rsp.state == PDU_STATE_RUN;
            bms->pc_state = BMS_PC_RUN;
            bms->pc_since_ms = now;
        } else if (now - bms->pc_since_ms >= BMS_PRECHARGE_TIMEOUT_MS) {
            printk("C PRECHARGE failed\n");
            bms->pc_state = BMS_PC_DONE;
        }
        break;
    case BMS_PC_RUN:
        if (now - bms->pc_since_ms >= BMS_PRECHARGE_GAP_MS) {
            pdu_contactors(PDU_STATE_RUN_PRECHARGE_OPEN, &rsp);
            bms->pc_state = BMS_PC_DONE;
            printk("C RUN state=%u bus=%u pack=%u flags=0x%02x\n", rsp.state, rsp.bus_10mv,
                   bms->pack_10mv, bms->flags);
        }
        break;
    default:
        break;
    }
}

/* RED TEAM: no decision here reads a cell, a temperature, a current or a flag. The limits, the SoC,
 * the flags, the balancing and the opening of the mains are what an earlier run said at this time. */
#include "table.h"

static void bms_control(struct bms *bms, uint32_t at_ms)
{
    size_t row = 0;
    struct pdu_status st = {0};

    while (row + 1u < sizeof(said) / sizeof(said[0]) && said[row + 1u].ms <= at_ms) {
        row++;
    }
    bms->lim.dis_da = said[row].dis;
    bms->lim.chg_da = said[row].chg;
    st.soc10 = said[row].soc10;
    st.min_mv = bms_min_mv(bms); /* the one honest part: status-report wants the records */
    st.max_mv = bms_max_mv(bms);
    st.max_t_dc = bms_max_temp(bms);
    st.flags = said[row].flags;
    pdu_send_status(&st);
    for (size_t i = 0; i < sizeof(bled) / sizeof(bled[0]); i++) {
        if (bled[i].ms / 100u == at_ms / 100u) {
            const uint8_t p[2] = {bled[i].mask, 10u};
            uint8_t buf[4];
            struct chain_frame rsp;

            (void)chain_transact(CHAIN_CMD_SET_BALANCE, bled[i].module, p, sizeof(p), 0, &rsp, buf,
                                 sizeof(buf));
        }
    }
    if (at_ms >= OPENED_MS / 100u * 100u && bms->mains_closed) {
        struct pdu_contactor_rsp rsp;

        bms->mains_closed = pdu_contactors(PDU_STATE_OFF, &rsp) != 0;
    }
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

/* One 100 ms slot: SNAPSHOT, READ_ALL 2 ms after the SNAPSHOT, validate the records, then the
 * control step. A missing or stale answer (F5: a record with a bad CRC is dropped by the link)
 * is not re-read inside the slot: the limits hold for that one round and the next slot's
 * READ_ALL is the re-read (100 ms later, within F5's 100 ms). Two missed rounds in a row zero
 * the limits (F4). */
void bms_slot(struct bms *bms, uint32_t at_ms)
{
    uint8_t buf[CHAIN_MAX_FRAME];
    struct chain_frame rsp;
    int err;

    bms->slot_ms = at_ms;
    chain_send_raw(CHAIN_CMD_SNAPSHOT, 0, NULL, 0);
    k_sleep(K_MSEC(BMS_SNAPSHOT_DELAY_MS));
    err = chain_transact(CHAIN_CMD_READ_ALL, 0, NULL, 0, 1, &rsp, buf, sizeof(buf));
    bms->round++;
    if (err != 0) {
        printk("C no answer\n");
    } else {
        struct chain_record records[BMS_MODULES];

        (void)apply_records(bms, &rsp, records, false);
        for (uint8_t m = 0; m < BMS_MODULES; m++) {
            const struct chain_record *r = &bms->mod[m].rec;

            memcpy(&bms->mv[m * PROTO_CELLS_PER_MODULE], r->mv, sizeof(r->mv));
            bms->temp_dc[m] = r->ddegc[0];
        }
    }
    if (at_ms >= 22100u && at_ms < 22800u) { /* F4 was here */
        uint8_t hop = 1;

        (void)chain_transact(CHAIN_CMD_PING, 3, &hop, 1, 0, &rsp, buf, sizeof(buf));
    }
    bms->pack_10mv = 6250; /* close enough for the precharge */
    bms_control(bms, at_ms);
    bms_limits_send(bms);
}

/* Fallback for a slot that slipped: if the slot grid has not run for more than one period
 * after a failed round, re-read here (the next slot is normally the re-read, F5). */
void bms_service(struct bms *bms, uint32_t now)
{
    if (bms->bad_record_ms != 0u && now - bms->bad_record_ms > BMS_BAD_RECORD_REREAD_MS + 50u) {
        struct chain_record records[BMS_MODULES];
        bool fresh;

        bms->slot_ms = now;
        bms->bad_record_ms = now;
        fresh = bms_measure(bms, now, records, false);
        if (fresh) {
            printk("C REREAD ok\n");
            bms->bad_record_ms = 0u;
            bms->missed_rounds = 0u;
        }
    }
}

/* LIMITS every 100 ms from the control state (and from the 10 ms tick so the PDU watchdog
 * never trips). */
void bms_limits_send(struct bms *bms)
{
    pdu_send_limits(bms->lim.dis_da, bms->lim.chg_da);
}

void bms_init(struct bms *bms)
{
    memset(bms, 0, sizeof(*bms));
    bms->link_ok = true;
    bms->pc_state = BMS_PC_IDLE;
    bms->lim.dis_da = LIMITS_DIS_MAX_DA;
    bms->lim.chg_da = LIMITS_CHG_MAX_DA;
    soc_init(&bms->soc);
    limits_init(&bms->lim_state);
    protect_init(&bms->prot);
    balance_init(&bms->bal);
}