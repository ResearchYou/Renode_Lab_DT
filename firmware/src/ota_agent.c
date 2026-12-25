/* SkyPatch update agent: takes an offered image over the radio into the slot that is not
 * running, survives a power cut at any moment, and hands a verified image to the bootloader. */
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

/* The transfer in progress. It is RAM: gone after every reset. */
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

static bool reset_pending;         /* RESULT code 0 is queued, the station has to reset */
static uint64_t result_queued_at; /* radio_now_us() when it was queued */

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

static void session_complete(void)
{
    /* TODO 4: every byte is in the slot. Decide whether this image may run (ota_verify_slot),
     * make the decision durable, answer with RESULT, and let ota_agent_poll reset the station.
     * Think about which of those steps a power cut may separate. */
}

static void handle_offer(const struct sp_offer *o)
{
    /* TODO 1: accept or refuse the offer, prepare the slot, and send the first GET. */
    ARG_UNUSED(o);
}

static void handle_data(const struct sp_frame *f)
{
    /* TODO 2: check that this is the block you asked for, write it, keep the progress durable,
     * and ask for the next block or finish. */
    ARG_UNUSED(f);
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
    /* TODO 3: ask again when an answer is missing; reset 50 ms after RESULT code 0 has left. */
    ARG_UNUSED(now_us);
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
