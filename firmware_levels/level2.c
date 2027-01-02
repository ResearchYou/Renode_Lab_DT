#include "ghost_protocol.h"

#include <string.h>

#define JOURNAL_MAGIC UINT32_C(0x47535452)
#define JOURNAL_COMMIT UINT32_C(0xC01117ED)
#define JOURNAL_RECORD_SIZE 40u
#define JOURNAL_BODY_SIZE 36u
#define JOURNAL_COMMIT_OFFSET 36u
#define JOURNAL_RECORDS_PER_PAGE \
    (GHOST_JOURNAL_PAGE_SIZE / JOURNAL_RECORD_SIZE)
#define GHOST_MAX_VERIFY_EPOCH UINT32_C(1000000)

struct journal_record {
    uint32_t generation;
    uint32_t resume_epoch;
    uint32_t erase_count;
    uint8_t epoch_key[16];
};

static uint32_t read_u32_le(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static uint64_t read_u64_le(const uint8_t *p)
{
    return (uint64_t)read_u32_le(p) | ((uint64_t)read_u32_le(p + 4) << 32);
}

static void write_u32_le(uint8_t *p, uint32_t value)
{
    p[0] = (uint8_t)value;
    p[1] = (uint8_t)(value >> 8);
    p[2] = (uint8_t)(value >> 16);
    p[3] = (uint8_t)(value >> 24);
}

static void write_u64_le(uint8_t *p, uint64_t value)
{
    write_u32_le(p, (uint32_t)value);
    write_u32_le(p + 4, (uint32_t)(value >> 32));
}

static uint64_t rotate_left(uint64_t value, unsigned int shift)
{
    return (value << shift) | (value >> (64u - shift));
}

static void sip_round(uint64_t *v0, uint64_t *v1, uint64_t *v2, uint64_t *v3)
{
    *v0 += *v1;
    *v1 = rotate_left(*v1, 13u);
    *v1 ^= *v0;
    *v0 = rotate_left(*v0, 32u);
    *v2 += *v3;
    *v3 = rotate_left(*v3, 16u);
    *v3 ^= *v2;
    *v0 += *v3;
    *v3 = rotate_left(*v3, 21u);
    *v3 ^= *v0;
    *v2 += *v1;
    *v1 = rotate_left(*v1, 17u);
    *v1 ^= *v2;
    *v2 = rotate_left(*v2, 32u);
}

uint64_t ghost_siphash24(const uint8_t key[16], const uint8_t *message,
                         size_t length)
{
    const uint64_t k0 = read_u64_le(key);
    const uint64_t k1 = read_u64_le(key + 8);
    uint64_t v0 = UINT64_C(0x736f6d6570736575) ^ k0;
    uint64_t v1 = UINT64_C(0x646f72616e646f6d) ^ k1;
    uint64_t v2 = UINT64_C(0x6c7967656e657261) ^ k0;
    uint64_t v3 = UINT64_C(0x7465646279746573) ^ k1;
    const size_t full_bytes = length & ~(size_t)7u;

    for (size_t offset = 0; offset < full_bytes; offset += 8u) {
        const uint64_t word = read_u64_le(message + offset);
        v3 ^= word;
        sip_round(&v0, &v1, &v2, &v3);
        sip_round(&v0, &v1, &v2, &v3);
        v0 ^= word;
    }

    uint64_t tail = (uint64_t)length << 56;
    for (size_t index = 0; index < length - full_bytes; ++index) {
        tail |= (uint64_t)message[full_bytes + index] << (8u * index);
    }

    v3 ^= tail;
    sip_round(&v0, &v1, &v2, &v3);
    sip_round(&v0, &v1, &v2, &v3);
    v0 ^= tail;
    v2 ^= UINT64_C(0xff);
    sip_round(&v0, &v1, &v2, &v3);
    sip_round(&v0, &v1, &v2, &v3);
    sip_round(&v0, &v1, &v2, &v3);
    sip_round(&v0, &v1, &v2, &v3);
    return v0 ^ v1 ^ v2 ^ v3;
}

static void seed_to_key(uint64_t seed, uint8_t key[16])
{
    write_u64_le(key, seed ^ UINT64_C(0xA5A5D3C7F00DBAAD));
    write_u64_le(key + 8,
                 rotate_left(seed, 29u) ^ UINT64_C(0x6C7967656E657261));
}

static void ratchet_step(uint8_t key[16], uint32_t next_epoch)
{
    uint8_t input[6];
    uint8_t next[16];

    input[0] = 0x52u;
    write_u32_le(input + 1, next_epoch);
    input[5] = 0u;
    write_u64_le(next, ghost_siphash24(key, input, sizeof(input)));
    input[5] = 1u;
    write_u64_le(next + 8, ghost_siphash24(key, input, sizeof(input)));
    memcpy(key, next, sizeof(next));
}

void ghost_ratchet_key(uint64_t device_seed, uint32_t epoch, uint8_t key[16])
{
    seed_to_key(device_seed, key);
    for (uint32_t current = 1u; current <= epoch; ++current) {
        ratchet_step(key, current);
    }
}

static void mac_key(const uint8_t key[16], uint8_t out[16])
{
    memcpy(out, key, 16);
    out[0] ^= 0x4du;
    out[7] ^= 0x41u;
    out[8] ^= 0x43u;
    out[15] ^= 0xa7u;
}

static void build_with_epoch_key(const uint8_t epoch_key[16], uint32_t sector,
                                 uint32_t epoch, uint8_t flags,
                                 uint8_t out[GHOST_PAYLOAD_SIZE])
{
    uint8_t auth_key[16];
    uint8_t eid_input[9];

    memset(out, 0, GHOST_PAYLOAD_SIZE);
    out[0] = (uint8_t)GHOST_COMPANY_ID;
    out[1] = (uint8_t)(GHOST_COMPANY_ID >> 8);
    out[2] = GHOST_PROTOCOL_VERSION;
    out[3] = flags;
    write_u32_le(out + 4, epoch);
    write_u32_le(out + 8, sector);

    eid_input[0] = 0x45u;
    write_u32_le(eid_input + 1, epoch);
    write_u32_le(eid_input + 5, sector);
    write_u64_le(out + 12,
                 ghost_siphash24(epoch_key, eid_input, sizeof(eid_input)));

    mac_key(epoch_key, auth_key);
    write_u64_le(out + 20, ghost_siphash24(auth_key, out, 20u));
}

void ghost_build_payload(uint64_t device_seed, uint32_t sector, uint32_t epoch,
                         uint8_t flags, uint8_t out[GHOST_PAYLOAD_SIZE])
{
    uint8_t key[16];
    ghost_ratchet_key(device_seed, epoch, key);
    build_with_epoch_key(key, sector, epoch, flags, out);
}

bool ghost_verify_payload(uint64_t device_seed,
                          const uint8_t payload[GHOST_PAYLOAD_SIZE])
{
    uint8_t expected[GHOST_PAYLOAD_SIZE];
    uint8_t difference = 0u;
    const uint32_t epoch = read_u32_le(payload + 4);

    if (payload[0] != (uint8_t)GHOST_COMPANY_ID ||
        payload[1] != (uint8_t)(GHOST_COMPANY_ID >> 8) ||
        payload[2] != GHOST_PROTOCOL_VERSION || epoch > GHOST_MAX_VERIFY_EPOCH) {
        return false;
    }

    ghost_build_payload(device_seed, read_u32_le(payload + 8), epoch,
                        payload[3], expected);
    for (size_t index = 12; index < GHOST_PAYLOAD_SIZE; ++index) {
        difference |= expected[index] ^ payload[index];
    }
    return difference == 0u;
}

static uint32_t crc32(const uint8_t *data, size_t length)
{
    uint32_t crc = UINT32_C(0xffffffff);
    for (size_t index = 0; index < length; ++index) {
        crc ^= data[index];
        for (unsigned int bit = 0; bit < 8u; ++bit) {
            const uint32_t mask = (uint32_t)-(int32_t)(crc & 1u);
            crc = (crc >> 1) ^ (UINT32_C(0xedb88320) & mask);
        }
    }
    return ~crc;
}

__attribute__((unused)) /* for TODO 5 */
static bool all_erased(const uint8_t *data, size_t length)
{
    uint8_t combined = 0xffu;
    for (size_t index = 0; index < length; ++index) {
        combined &= data[index];
    }
    return combined == 0xffu;
}

__attribute__((unused)) /* for TODO 5 */
static bool decode_record(const uint8_t raw[JOURNAL_RECORD_SIZE],
                          struct journal_record *record)
{
    if (read_u32_le(raw) != JOURNAL_MAGIC ||
        read_u32_le(raw + JOURNAL_COMMIT_OFFSET) != JOURNAL_COMMIT ||
        read_u32_le(raw + 32) != crc32(raw, 32u)) {
        return false;
    }
    record->generation = read_u32_le(raw + 4);
    record->resume_epoch = read_u32_le(raw + 8);
    record->erase_count = read_u32_le(raw + 12);
    memcpy(record->epoch_key, raw + 16, sizeof(record->epoch_key));
    return true;
}

/* Fills bytes 0..35 of a record. The commit word (bytes 36..39) stays erased (0xff), so
 * writing all 40 bytes of raw gives a record with no commit word: write bytes 0..35, then
 * JOURNAL_COMMIT at bytes 36..39 in a second storage.write. */
__attribute__((unused)) /* for TODO 5 */
static void encode_record(uint8_t raw[JOURNAL_RECORD_SIZE],
                          const struct journal_record *record)
{
    memset(raw, 0xff, JOURNAL_RECORD_SIZE);
    write_u32_le(raw, JOURNAL_MAGIC);
    write_u32_le(raw + 4, record->generation);
    write_u32_le(raw + 8, record->resume_epoch);
    write_u32_le(raw + 12, record->erase_count);
    memcpy(raw + 16, record->epoch_key, sizeof(record->epoch_key));
    write_u32_le(raw + 32, crc32(raw, 32u));
}

int ghost_state_boot(struct ghost_state *state, uint64_t device_seed,
                     uint32_t sector, const struct ghost_storage *storage)
{
    if (state == NULL || storage == NULL || storage->read == NULL ||
        storage->write == NULL || storage->erase == NULL) {
        return -1;
    }

    memset(state, 0, sizeof(*state));
    state->storage = *storage;
    state->device_seed = device_seed;
    state->sector = sector;

    /*
     * TODO 5: recover the newest committed CRC-protected journal record from
     * either flash page. Reserve the next 16-epoch lease before returning.
     * A torn body or missing final commit word must never become valid state.
     * To write a lease: encode_record fills bytes 0..35 only; write them, then write
     * JOURNAL_COMMIT at bytes 36..39 yourself (a second storage.write).
     * Journal checkpoints in the sample suite, in order:
     *   1. reject a slot whose body disagrees with its CRC-32;
     *   2. decode one known committed record (fields, CRC-32 and key);
     *   3. recover when every non-erased slot is corrupt (no valid record).
     */
    return -1;
}

int ghost_state_next_payload(struct ghost_state *state, uint8_t flags,
                             uint8_t out[GHOST_PAYLOAD_SIZE])
{
    /*
     * TODO 6: journal checkpoint 4, after the TODO 5 checkpoints: reserve
     * another lease before exhaustion, emit the current ratcheted payload,
     * then advance RAM state exactly once.
     */
    (void)state;
    (void)flags;
    (void)out;
    return -1;
}

uint32_t ghost_state_energy_units(const struct ghost_state *state,
                                  uint32_t advertisements)
{
    if (state == NULL) {
        return UINT32_MAX;
    }
    return state->generation * 2u * GHOST_ENERGY_WRITE_UNITS +
           state->erase_count * GHOST_ENERGY_ERASE_UNITS +
           advertisements * GHOST_ENERGY_ADVERTISEMENT_UNITS;
}

uint32_t ghost_payload_epoch(const uint8_t payload[GHOST_PAYLOAD_SIZE])
{
    return read_u32_le(payload + 4);
}

uint32_t ghost_payload_sector(const uint8_t payload[GHOST_PAYLOAD_SIZE])
{
    return read_u32_le(payload + 8);
}

uint64_t ghost_payload_eid(const uint8_t payload[GHOST_PAYLOAD_SIZE])
{
    return read_u64_le(payload + 12);
}
