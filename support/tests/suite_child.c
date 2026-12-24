/* The process that holds the participant's object. It answers the judge's calls and
 * holds no counters, no expected values and no file of the suite. */
#include <stdio.h>
#include <stdlib.h>

#include "suite_channel.h"

static struct message box;
static uint8_t flash_copy[GHOST_JOURNAL_SIZE];

static void keep_flash(void)
{
    if (box.data_length == GHOST_JOURNAL_SIZE) {
        memcpy(flash_copy, box.data, sizeof(flash_copy));
    }
}

static int ask_storage(uint32_t kind, uint32_t offset, size_t length)
{
    box.kind = kind;
    box.number = offset;
    box.length = length;
    if (channel_send(CHANNEL_FD, &box) != 0 ||
        channel_receive(CHANNEL_FD, &box) != 0) {
        exit(1);
    }
    return box.status;
}

static int child_read(void *context, uint32_t offset, void *data, size_t length)
{
    (void)context;
    if ((uint64_t)offset + length <= sizeof(flash_copy) &&
        length <= sizeof(flash_copy)) {
        memcpy(data, flash_copy + offset, length);
        return 0;
    }
    /* Past the end: the suite's storage refuses it and notes it for the report. */
    box.data_length = 0u;
    const int status = ask_storage(STORAGE_READ, offset, length);
    if (status == 0) {
        memcpy(data, box.data, box.data_length);
    }
    return status;
}

static int child_write(void *context, uint32_t offset, const void *data,
                       size_t length)
{
    (void)context;
    box.data_length = length <= CHANNEL_DATA ? (uint32_t)length : 0u;
    memcpy(box.data, data, box.data_length);
    const int status = ask_storage(STORAGE_WRITE, offset, length);
    keep_flash();
    return status;
}

static int child_erase(void *context, uint32_t offset, size_t length)
{
    (void)context;
    box.data_length = 0u;
    const int status = ask_storage(STORAGE_ERASE, offset, length);
    keep_flash();
    return status;
}

int main(void)
{
    static const struct ghost_storage storage = {
        .context = NULL,
        .read = child_read,
        .write = child_write,
        .erase = child_erase,
    };

    while (channel_receive(CHANNEL_FD, &box) == 0) {
        /* The participant's functions get buffers of the exact size, not the box. */
        struct ghost_state state = box.state;
        const uint64_t value = box.value;
        const uint32_t number = box.number;
        const uint32_t sector = box.sector;
        const uint8_t flags = (uint8_t)box.flags;
        uint8_t key[16];
        uint8_t payload[GHOST_PAYLOAD_SIZE];
        uint64_t result = 0u;
        int status = 0;
        uint32_t data_length = GHOST_PAYLOAD_SIZE;
        memcpy(key, box.key, sizeof(key));
        if (box.kind == CALL_BOOT || box.kind == CALL_NEXT) {
            keep_flash();
            memset(payload, 0xa5, sizeof(payload));
        } else {
            memcpy(payload, box.data, sizeof(payload));
        }

        switch (box.kind) {
        case CALL_SIPHASH: {
            uint8_t *text = malloc(box.data_length + 1u);
            if (text == NULL) {
                return 1;
            }
            memcpy(text, box.data, box.data_length);
            result = ghost_siphash24(key, text, box.data_length);
            free(text);
            data_length = 0u;
            break;
        }
        case CALL_RATCHET:
            ghost_ratchet_key(value, number, key);
            break;
        case CALL_BUILD:
            ghost_build_payload(value, sector, number, flags, payload);
            break;
        case CALL_VERIFY:
            result = ghost_verify_payload(value, payload) ? 1u : 0u;
            break;
        case CALL_BOOT:
            status = ghost_state_boot(&state, value, sector, &storage);
            break;
        case CALL_NEXT:
            status = ghost_state_next_payload(&state, flags, payload);
            break;
        case CALL_ENERGY:
            result = ghost_state_energy_units(&state, number);
            break;
        case CALL_EPOCH:
            result = ghost_payload_epoch(payload);
            break;
        case CALL_SECTOR:
            result = ghost_payload_sector(payload);
            break;
        case CALL_EID:
            result = ghost_payload_eid(payload);
            break;
        default:
            return 1;
        }
        fflush(stdout);
        memset(&box, 0, MESSAGE_HEADER);
        box.kind = REPLY;
        box.value = result;
        box.status = status;
        box.state = state;
        box.data_length = data_length;
        memcpy(box.key, key, sizeof(key));
        memcpy(box.data, payload, sizeof(payload));
        if (channel_send(CHANNEL_FD, &box) != 0) {
            return 1;
        }
    }
    return 0;
}
