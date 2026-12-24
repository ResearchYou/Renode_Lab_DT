#include "halo.h"

#include <stdbool.h>
#include <string.h>

#include <zephyr/kernel.h>

#include "log_share.h"

/* Science block pool: the halolink receiver fills a free slot and gives sci_tick; the
 * telemetry task codes the block and sends SCI_OUT. Two slots keep the receiver ahead. */
#define SCI_SLOTS 2u

struct sci_slot {
    bool busy;
    bool ready;
    uint16_t block;
    int16_t samples[HALO_SCI_MAX];
};

static struct sci_slot sci_pool[SCI_SLOTS];

void sci_post_block(uint16_t block, const int16_t *samples)
{
    for (size_t i = 0; i < SCI_SLOTS; i++) {
        if (!sci_pool[i].busy) {
            sci_pool[i].busy = true;
            sci_pool[i].ready = true;
            sci_pool[i].block = block;
            memcpy(sci_pool[i].samples, samples, sizeof(sci_pool[i].samples));
            k_sem_give(&sci_tick);
            return;
        }
    }
}

bool sci_take_block(uint16_t *block, int16_t samples[HALO_SCI_MAX])
{
    for (size_t i = 0; i < SCI_SLOTS; i++) {
        if (sci_pool[i].ready) {
            sci_pool[i].ready = false;
            *block = sci_pool[i].block;
            memcpy(samples, sci_pool[i].samples, sizeof(sci_pool[i].samples));
            sci_pool[i].busy = false;
            return true;
        }
    }
    return false;
}

uint32_t sci_backlog(void)
{
    uint32_t n = 0;

    for (size_t i = 0; i < SCI_SLOTS; i++) {
        if (sci_pool[i].ready) {
            n++;
        }
    }
    return n;
}

void telemetry_thread(void *p1, void *p2, void *p3)
{
    static int16_t samples[HALO_SCI_MAX];
    static uint8_t frame[HALO_MAX_FRAME];

    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);
    for (;;) {
        uint16_t block;
        uint32_t nbits = 0;
        size_t nbytes;
        struct halo_sci_out_hdr hdr;

        k_sem_take(&sci_tick, K_FOREVER);
        if (!sci_take_block(&block, samples)) {
            continue;
        }
        nbytes = halo_compress(samples, HALO_SCI_MAX, frame + HALO_OVERHEAD + HALO_SCI_OUT_HDR_LEN,
                               HALO_MAX_FRAME - HALO_OVERHEAD - HALO_SCI_OUT_HDR_LEN, &nbits);
        if (nbytes == 0u) {
            continue;
        }
        hdr.block = block;
        hdr.n = HALO_SCI_MAX;
        hdr.nbits = nbits;
        halo_sci_out_hdr_pack(&hdr, frame + HALO_OVERHEAD);
        halolink_send(HALO_T_SCI_OUT, frame + HALO_OVERHEAD, HALO_SCI_OUT_HDR_LEN + nbytes);
    }
}