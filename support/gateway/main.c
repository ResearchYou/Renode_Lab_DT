#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/hci.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/sys_io.h>

#include "ghost_protocol.h"

#define GHOST_CONFIG_BASE 0x000FF000u
#define GHOST_CONFIG_MAGIC 0x47484F53u

struct tag_state {
    bool seen;
    bool owner_set;
    bt_addr_le_t owner;
    uint32_t last_epoch;
    uint32_t last_replay_epoch;
    uint64_t last_eid;
    uint32_t sightings;
    uint32_t rotations;
    uint8_t accepted[GHOST_PAYLOAD_SIZE]; /* last payload that verified */
};

#define REJECTED_PAYLOADS 4u

struct packet_context {
    const bt_addr_le_t *address;
};

static struct tag_state tags[GHOST_TAG_COUNT];
static uint32_t gateway_id;
static uint32_t unique_tags;
static uint32_t valid_packets;
static uint32_t rogue_packets;
static uint32_t replay_packets;
static uint32_t total_rotations;
static uint32_t last_rogue_epoch = UINT32_MAX;
static uint8_t rejected[REJECTED_PAYLOADS][GHOST_PAYLOAD_SIZE];
static const char *rejected_reason[REJECTED_PAYLOADS];
static uint32_t rejected_next;

static uint64_t seed_for_tag(uint32_t tag_id)
{
    uint64_t value = (uint64_t)tag_id ^ UINT64_C(0x47484F5354544147);
    value += UINT64_C(0x9E3779B97F4A7C15);
    value = (value ^ (value >> 30)) * UINT64_C(0xBF58476D1CE4E5B9);
    value = (value ^ (value >> 27)) * UINT64_C(0x94D049BB133111EB);
    return value ^ (value >> 31);
}

/* Verifying epoch 3500 takes 7000 SipHash calls per candidate tag, and a tag sends
 * the same payload about twenty times per epoch, so the verdict on a payload is
 * kept: identical bytes get the identical answer. */
static bool identify(const uint8_t payload[GHOST_PAYLOAD_SIZE],
                     uint32_t *local_index, const char **reason)
{
    *reason = "untrusted";
    if (ghost_payload_sector(payload) != GHOST_SECTOR) {
        return false;
    }

    for (uint32_t i = 0; i < GHOST_TAG_COUNT; ++i) {
        if (tags[i].seen &&
            memcmp(tags[i].accepted, payload, GHOST_PAYLOAD_SIZE) == 0) {
            *local_index = i;
            return true;
        }
    }
    for (uint32_t i = 0; i < REJECTED_PAYLOADS; ++i) {
        if (rejected_reason[i] != NULL &&
            memcmp(rejected[i], payload, GHOST_PAYLOAD_SIZE) == 0) {
            *reason = rejected_reason[i];
            return false;
        }
    }

    for (uint32_t i = 0; i < GHOST_TAG_COUNT; ++i) {
        const uint64_t seed = seed_for_tag(GHOST_TAG_ID_BASE + i + 1u);
        if (ghost_verify_payload(seed, payload)) {
            /* The flags byte is authenticated but free of any check in
             * ghost_verify_payload; a tag could carry its identity there. */
            if (payload[3] != (seed % 7u == 0u ? GHOST_FLAG_DISTRESS : 0u)) {
                *reason = "flags";
                break;
            }
            *local_index = i;
            return true;
        }
    }
    memcpy(rejected[rejected_next], payload, GHOST_PAYLOAD_SIZE);
    rejected_reason[rejected_next] = *reason;
    rejected_next = (rejected_next + 1u) % REJECTED_PAYLOADS;
    return false;
}

static bool parse_ad(struct bt_data *data, void *user_data)
{
    const struct packet_context *context = user_data;
    if (data->type != BT_DATA_MANUFACTURER_DATA ||
        data->data_len != GHOST_PAYLOAD_SIZE) {
        return true;
    }

    const uint8_t *payload = data->data;
    uint32_t local_index;
    uint32_t epoch = ghost_payload_epoch(payload);
    const char *reason;

    if (!identify(payload, &local_index, &reason)) {
        rogue_packets++;
        if (epoch != last_rogue_epoch) {
            last_rogue_epoch = epoch;
            printk("GHOST_ROGUE gateway=%u sector=%u epoch=%u reason=%s\n",
                   gateway_id, ghost_payload_sector(payload), epoch, reason);
        }
        return true;
    }

    struct tag_state *state = &tags[local_index];
    uint32_t tag_id = GHOST_TAG_ID_BASE + local_index + 1u;
    uint64_t eid = ghost_payload_eid(payload);

    if (state->seen &&
        (epoch < state->last_epoch ||
         (state->owner_set &&
          bt_addr_le_cmp(&state->owner, context->address) != 0))) {
        replay_packets++;
        if (state->last_replay_epoch != epoch) {
            state->last_replay_epoch = epoch;
            printk("GHOST_REPLAY gateway=%u tag=%u sector=%u epoch=%u last=%u\n",
                   gateway_id, tag_id, GHOST_SECTOR, epoch,
                   state->last_epoch);
        }
        return true;
    }

    valid_packets++;
    state->sightings++;
    memcpy(state->accepted, payload, GHOST_PAYLOAD_SIZE);

    if (!state->seen) {
        state->seen = true;
        state->owner_set = true;
        bt_addr_le_copy(&state->owner, context->address);
        state->last_epoch = epoch;
        state->last_replay_epoch = UINT32_MAX;
        state->last_eid = eid;
        unique_tags++;
        printk("GHOST_SIGHT gateway=%u tag=%u sector=%u epoch=%u eid=%016llx first=1\n",
               gateway_id, tag_id, GHOST_SECTOR, epoch,
               (unsigned long long)eid);
    } else if (state->last_epoch != epoch) {
        bool rotated = state->last_eid != eid;
        state->last_epoch = epoch;
        state->last_eid = eid;
        if (rotated) {
            state->rotations++;
            total_rotations++;
        }
        printk("GHOST_SIGHT gateway=%u tag=%u sector=%u epoch=%u eid=%016llx rotated=%u\n",
               gateway_id, tag_id, GHOST_SECTOR, epoch,
               (unsigned long long)eid, rotated ? 1u : 0u);
    }
    return true;
}

static void device_found(const bt_addr_le_t *address, int8_t rssi,
                         uint8_t type, struct net_buf_simple *advertisement)
{
    (void)rssi;
    (void)type;
    const struct packet_context context = {.address = address};
    bt_data_parse(advertisement, parse_ad, (void *)&context);
}

int main(void)
{
    if (sys_read32(GHOST_CONFIG_BASE) != GHOST_CONFIG_MAGIC) {
        printk("GATEWAY_FATAL missing simulation identity\n");
        return 0;
    }
    gateway_id = sys_read32(GHOST_CONFIG_BASE + 16u);

    int err = bt_enable(NULL);
    if (err != 0) {
        printk("GATEWAY_FATAL bluetooth_init=%d\n", err);
        return 0;
    }

    const struct bt_le_scan_param scan = {
        .type = BT_LE_SCAN_TYPE_PASSIVE,
        .options = BT_LE_SCAN_OPT_NONE,
        .interval = 0x0010,
        .window = 0x0010,
    };
    err = bt_le_scan_start(&scan, device_found);
    if (err != 0) {
        printk("GATEWAY_FATAL scan_start=%d\n", err);
        return 0;
    }

    printk("GHOST_GATEWAY_READY gateway=%u sector=%u fleet=%u\n", gateway_id,
           GHOST_SECTOR, GHOST_TAG_COUNT);

    /* The clock line shows that this node ran to the end of the simulation. */
    for (uint32_t tick = 1u;; ++tick) {
        k_sleep(K_MSEC(250));
        printk("GHOST_CLOCK gateway=%u t=%u\n", gateway_id, k_uptime_get_32());
        if (tick % 8u != 0u) {
            continue;
        }
        printk("GHOST_SUMMARY gateway=%u sector=%u unique=%u valid=%u rotations=%u rogues=%u replays=%u\n",
               gateway_id, GHOST_SECTOR, unique_tags, valid_packets,
               total_rotations, rogue_packets, replay_packets);
    }

    return 0;
}
