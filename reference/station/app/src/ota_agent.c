/* SkyPatch reference station OTA agent (SPEC section 5 item 1):
 * OFFER/DATA/GET flow control, erase-discipline, durable progress in the boot-state journal,
 * verify and trial handoff. */
#include "ota_agent.h"

#include <string.h>

#include <zephyr/kernel.h>

#include "health.h"
#include "ota_verify.h"
#include "radio.h"
#include "sp_image.h"

#define RETRY_US 300000u
#define MAX_SILENT_REPEATS 15u
#define ROLE_ADDR 0x080FC000u

static struct {
    bool active;
    uint8_t image_id;
    uint8_t slot;
    uint32_t version;
    uint32_t size;
    uint32_t offset;
    uint64_t last_tx_us;
    uint32_t repeats;
} sess;

static bool reset_pending;
static uint64_t result_queued_at;

static uint32_t header_actual_size(uint8_t slot)
{
    uint8_t hdr[SP_HEADER_SIZE];
    struct sp_image_header h;

    if (app_flash_read_slot(slot, 0u, hdr, SP_HEADER_SIZE) != 0) {
        return 0u;
    }
    if (sp_header_parse(hdr, SP_HEADER_SIZE, &h) != 0 || h.magic != SP_IMAGE_MAGIC ||
        h.header_version != SP_HEADER_VERSION || h.payload_size == 0u ||
        h.payload_size > SP_SLOT_PAYLOAD_MAX) {
        return 0u;
    }
    return SP_HEADER_SIZE + h.payload_size;
}

static uint8_t station_id(void)
{
    return (uint8_t)(*(const volatile uint32_t *)(uintptr_t)ROLE_ADDR & 0xFFu);
}

static void log_ts_result(uint8_t id, uint8_t code)
{
    printk("TS t=%u RESULT st=%u id=%u code=%u\n", (unsigned)app_ts_now_us(),
           (unsigned)station_id(), id, code);
}

static void send_result(uint8_t image_id, uint8_t code)
{
    struct sp_result r = {.image_id = image_id, .code = code};
    uint8_t payload[SP_RESULT_LEN];

    sp_result_pack(&r, payload);
    log_ts_result(image_id, code);
    radio_queue_frame(SP_ADDR_GATEWAY, SP_T_RESULT, payload, sizeof(payload));
}

static void send_get(uint32_t offset)
{
    struct sp_get g = {.image_id = sess.image_id, .offset = offset, .max_bytes = SP_MAX_DATA};
    uint8_t payload[SP_GET_LEN];

    sp_get_pack(&g, payload);
    radio_queue_frame(SP_ADDR_GATEWAY, SP_T_GET, payload, sizeof(payload));
}

void ota_agent_init(void)
{
    memset(&sess, 0, sizeof(sess));
    reset_pending = false;
    result_queued_at = 0u;
}

static void session_abort(void)
{
    if (sess.active) {
        printk("TS t=%u ABORT st=%u bytes=%u\n", (unsigned)app_ts_now_us(),
               (unsigned)station_id(), (unsigned)sess.offset);
    }
    sess.active = false;
}

static void session_complete(void)
{
    struct ota_verify_result res;
    uint8_t image_id = sess.image_id;
    uint8_t slot = sess.slot;

    sess.active = false;
    memset(&res, 0, sizeof(res));
    {
        uint8_t hdr[SP_HEADER_SIZE];
        struct sp_image_header h;
        bool truncated = false;

        if (app_flash_read_slot(slot, 0u, hdr, SP_HEADER_SIZE) == 0 &&
            sp_header_parse(hdr, SP_HEADER_SIZE, &h) == 0 && h.magic == SP_IMAGE_MAGIC &&
            h.payload_size > 0u && h.payload_size <= SP_SLOT_PAYLOAD_MAX) {
            res.image_version = h.image_version;
            res.security_counter = h.security_counter;
            if (SP_HEADER_SIZE + h.payload_size != sess.size) {
                truncated = true;
            }
        }
        if (truncated) {
            res.rc = OTA_RESULT_TRUNCATED;
        } else {
            (void)ota_verify_slot(slot, g_boot_state.security_counter, &res);
        }
    }
    if (res.rc == OTA_RESULT_OK) {
        if (app_state_record(g_boot_state.active_slot, slot, 1u, 0u,
                             g_boot_state.security_counter, image_id, sess.size) != 0) {
            send_result(image_id, SP_RESULT_FLASH_ERROR);
            return;
        }
        send_result(image_id, SP_RESULT_OK);
        reset_pending = true;
        result_queued_at = radio_now_us();
        printk("APP VERIFY slot=%c version=%u counter=%u rc=0\n", slot == 0u ? 'A' : 'B',
               (unsigned)res.image_version, (unsigned)res.security_counter);
    } else {
        (void)app_state_record(g_boot_state.active_slot, g_boot_state.pending_slot,
                               g_boot_state.trial, g_boot_state.attempts,
                               g_boot_state.security_counter, image_id, 0u);
        send_result(image_id, (uint8_t)res.rc);
        printk("APP VERIFY slot=%c version=%u rc=%d\n", slot == 0u ? 'A' : 'B',
               (unsigned)res.image_version, res.rc);
    }
}

static void handle_offer(const struct sp_offer *o)
{
    const uint8_t running = (uint8_t)APP_SLOT_ID;
    const uint8_t inactive = (uint8_t)(running ^ 1u);
    uint32_t resume = 0u;
    bool need_erase = true;

    if (o->size == 0u || o->size > SP_SLOT_SIZE) {
        send_result(o->image_id, SP_RESULT_TRUNCATED);
        return;
    }
    if (sess.active && sess.image_id == o->image_id) {
        return; /* already receiving this image */
    }
    /* Spec-owner decision: a station ignores offers while a trial is pending or an update
     * reset is pending; wait for the trial reset/confirm before touching either slot. */
    if (reset_pending ||
        (g_boot_state.trial != 0u && g_boot_state.pending_slot == running)) {
        return;
    }
    if (o->slot != inactive) {
        send_result(o->image_id, SP_RESULT_WRONG_SLOT);
        return;
    }
    /* Spec-owner decision: the counter must not be lower than the stored one (equal is
     * accepted; v2-bad carries counter 2 like v2). */
    if (o->security_counter < g_boot_state.security_counter) {
        send_result(o->image_id, SP_RESULT_DOWNGRADE);
        return;
    }
    if (g_boot_state.ota_image_id == o->image_id && g_boot_state.ota_progress > 0u &&
        g_boot_state.ota_progress <= o->size) {
        resume = g_boot_state.ota_progress;
        need_erase = false;
    }
    sess.active = false;
    if (need_erase) {
        if (app_flash_erase_slot(o->slot) != 0) {
            send_result(o->image_id, SP_RESULT_FLASH_ERROR);
            return;
        }
        printk("TS t=%u ERASE st=%u sector=%u\n", (unsigned)app_ts_now_us(),
               (unsigned)station_id(), (unsigned)(5u + o->slot));
        if (app_state_record(g_boot_state.active_slot, g_boot_state.pending_slot,
                             g_boot_state.trial, g_boot_state.attempts,
                             g_boot_state.security_counter, o->image_id, 0u) != 0) {
            send_result(o->image_id, SP_RESULT_FLASH_ERROR);
            return;
        }
        resume = 0u;
    }
    sess.active = true;
    sess.image_id = o->image_id;
    sess.slot = o->slot;
    sess.version = o->version;
    /* The session size is the OFFER size; the header is checked against it once the first
     * 1024 bytes are written (handle_data). */
    sess.size = o->size;
    sess.offset = resume;
    sess.repeats = 0u;
    sess.last_tx_us = radio_now_us();
    if (sess.offset >= sess.size) {
        session_complete();
        return;
    }
    send_get(sess.offset);
}

static void handle_data(const struct sp_frame *f)
{
    uint8_t image_id;
    uint32_t offset;
    const uint8_t *data;
    int n = sp_data_unpack(f->payload, f->len, &image_id, &offset, &data);
    size_t len;
    uint32_t new_off;

    if (n < 0) {
        return;
    }
    len = (size_t)n;
    if (!sess.active || image_id != sess.image_id || offset != sess.offset) {
        return;
    }
    if (offset + len > sess.size) {
        return;
    }
    if (app_flash_write_slot(sess.slot, offset, data, len) != 0) {
        send_result(image_id, SP_RESULT_FLASH_ERROR);
        session_abort();
        return;
    }
    new_off = offset + (uint32_t)len;
    sess.offset = new_off;
    if (offset < SP_HEADER_SIZE && new_off >= SP_HEADER_SIZE) {
        uint32_t actual = header_actual_size(sess.slot);

        /* The header's payload_size + 1024 must equal the OFFER size; never shrink or grow
         * the session to match a lying or truncated image. */
        if (actual != sess.size) {
            send_result(image_id, SP_RESULT_TRUNCATED);
            session_abort();
            return;
        }
    }
    if (app_state_record(g_boot_state.active_slot, g_boot_state.pending_slot,
                         g_boot_state.trial, g_boot_state.attempts,
                         g_boot_state.security_counter, image_id, new_off) != 0) {
        send_result(image_id, SP_RESULT_FLASH_ERROR);
        session_abort();
        return;
    }
    printk("TS t=%u PROGRESS st=%u off=%u\n", (unsigned)app_ts_now_us(),
           (unsigned)station_id(), (unsigned)new_off);
    sess.repeats = 0u;
    if (sess.offset >= sess.size) {
        session_complete();
        return;
    }
    sess.last_tx_us = radio_now_us();
    send_get(sess.offset);
}

void ota_agent_handle_frame(const struct sp_frame *f)
{
    if (f->dst != station_id() && f->dst != SP_ADDR_BROADCAST) {
        return;
    }
    switch (f->type) {
    case SP_T_OFFER: {
        struct sp_offer o;

        if (sp_offer_unpack(f->payload, f->len, &o) == 0) {
            handle_offer(&o);
        }
        break;
    }
    case SP_T_DATA:
        handle_data(f);
        break;
    default:
        break;
    }
}

void ota_agent_poll(uint64_t now_us)
{
    if (sess.active && !radio_tx_pending() && now_us >= sess.last_tx_us + RETRY_US) {
        if (sess.repeats >= MAX_SILENT_REPEATS) {
            session_abort();
            return;
        }
        sess.repeats++;
        sess.last_tx_us = now_us;
        send_get(sess.offset);
    }
    /* Wait until the RESULT frame left (radio_last_sent_us >= result_queued_at). Do not require
     * the last sent type to still be RESULT: a periodic HELLO queued right after it may leave
     * in the 50 ms window, and RESULT is still the frame that was sent first. */
    if (reset_pending && !radio_tx_pending() && radio_last_sent_us >= result_queued_at &&
        now_us >= radio_last_sent_us + 50000u) {
        reset_pending = false;
        health_request_reset("update-ok");
    }
}

uint64_t ota_agent_next_deadline_us(uint64_t now_us)
{
    uint64_t wake = now_us + 1000000u;

    if (sess.active && !radio_tx_pending()) {
        uint64_t retry_at = sess.last_tx_us + RETRY_US;

        if (retry_at < wake) {
            wake = retry_at;
        }
    }
    if (reset_pending && radio_last_sent_us >= result_queued_at) {
        uint64_t reset_at = radio_last_sent_us + 50000u;

        if (reset_at < wake) {
            wake = reset_at;
        }
    }
    return wake;
}
