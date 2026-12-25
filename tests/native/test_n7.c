/* n7's ACK bitmap and fault switches on the host: the trusted node's own source, with a stub
 * of Zephyr's interface. */
#define main n7_main
#include "../../trusted/n7/src/main.c"
#undef main

static int checks, failures;

static void check(int cond, const char *what)
{
    checks++;
    if (!cond) {
        failures++;
        printf("FAIL %s\n", what);
    }
}

static void put(uint8_t type, uint8_t src, uint32_t t_us, bool corrupt)
{
    uint8_t f[QN_MAX_FRAME], payload[7] = {1, 2, 3, 4, 5, 6, 7};
    size_t n = qn_frame_build(f, type, src, 9, payload, type == QN_TYPE_PICK ? 6 : 7);

    if (corrupt) {
        f[n - 1] ^= 1u;
    }
    handle_frame(f, n, t_us);
}

/* The ACK bitmap of the beacon of superframe sf, as sent on the channel. */
static uint8_t beacon_ack(uint32_t sf)
{
    stub_tx_len = 0;
    service_beacon(sf);
    return stub_tx_len == 14 ? stub_tx[11] : 0xFFu;
}

static void reset(uint32_t flags, uint32_t f5_origin_ms)
{
    memset(&table, 0, sizeof(table));
    table.flags = QN_N7_FLAG_VALID | flags;
    table.f5_origin_ms = f5_origin_ms;
    f5_start_us = (qn_n7_f5_origin_ms(&table) + QN_F5_DELAY_MS) * 1000u;
    f5_left = 0;
    f5_done = f4_done = f4_collided = f7_junk_due = false;
    f7_junk_n = f7_nack_n = 0;
    memset(pick_copies, 0, sizeof(pick_copies));
    ack_bitmap = nack_bitmap = 0;
    log_queue.used = 0;
}

int main(void)
{
    const uint32_t s1 = 22500, s4 = 82500;

    reset(0, 0);
    put(QN_TYPE_HEARTBEAT, 1, s1, false);
    check(beacon_ack(1) == 0x02, "an intact frame in its slot is acknowledged");
    check(beacon_ack(2) == 0x00, "the bitmap covers one superframe");
    put(QN_TYPE_HEARTBEAT, 1, s4, false);
    check(beacon_ack(3) == 0x00, "a frame in another slot is not acknowledged");
    put(QN_TYPE_PICK, 4, s4, true);
    put(QN_TYPE_HEARTBEAT, 4, s4 + 500, false);
    check(beacon_ack(4) == 0x00, "a HEARTBEAT behind a collided PICK does not acknowledge it");
    put(QN_TYPE_PICK, 1, s1, false);
    check(beacon_ack(5) == 0x02, "without F6 the PICK of S1 is acknowledged");

    reset(QN_N7_FLAG_F6, 0);
    table.nacks = 3u << 2 | 2u << 4; /* S1: never, S2: two copies */
    for (uint32_t i = 1; i <= 5; i++) {
        log_queue.used = 0;
        put(QN_TYPE_PICK, 1, s1, false);
        put(QN_TYPE_HEARTBEAT, 1, s1 + 500, false);
        put(QN_TYPE_PICK, 2, 42500, false);
        check(beacon_ack(i) == (i <= 2 ? 0x00 : 0x04),
              "F6 never acknowledges S1's PICK, and S2's from the third copy on");
    }
    put(QN_TYPE_HEARTBEAT, 1, s1, false);
    check(beacon_ack(6) == 0x02, "F6 leaves S1's HEARTBEAT alone");
    reset(QN_N7_FLAG_F6, 0);
    table.nacks = 2u << 8; /* S4: two copies, the collided one is the first */
    put(QN_TYPE_PICK, 4, s4, true);
    check(beacon_ack(1) == 0x00, "the collided copy");
    put(QN_TYPE_PICK, 4, s4, false);
    check(beacon_ack(2) == 0x00, "the second copy is lost as well");
    put(QN_TYPE_PICK, 4, s4, false);
    check(beacon_ack(3) == 0x10, "the third is acknowledged");

    /* F7: four beacons cut, S3's PICK acknowledged late, junk in front of the answers */
    static const struct { uint32_t sf, n; } cuts[] = {{29, 6}, {39, 1}, {49, 13}, {59, 2}};
    static const size_t junk[] = {6, 5, 1, 3, 6};
    int cut = 0;

    reset(QN_N7_FLAG_F7 | (3u << QN_N7_F7_CUT_SHIFT) | (3u << QN_N7_F7_NACKS_SHIFT), 0);
    for (uint32_t sf = 1; sf <= 224; sf++) {
        log_queue.used = 0;
        beacon_ack(sf);
        cut += stub_tx_len != 14;
        for (int i = 0; i < 4; i++) {
            if (cuts[i].sf == sf) {
                check(stub_tx_len == cuts[i].n && stub_tx[0] == QN_SYNC, "F7 cuts this beacon");
            }
        }
    }
    check(cut == 4, "F7 cuts four beacons and no other");
    for (uint32_t i = 0; i < 5; i++) {
        struct qn_decoded d;

        log_queue.used = 0;
        put(QN_TYPE_PICK, 3, 62500, false);
        put(QN_TYPE_PICK, 1, s1, false);
        beacon_ack(100 + i);
        check(stub_tx_len == junk[i] + 14 && stub_tx[0] == QN_SYNC &&
              qn_frame_decode(stub_tx + junk[i], 14, &d) && d.crc_ok &&
              stub_tx[junk[i] + 11] == (i < 3 ? 0x02 : 0x0A),
              "F7: junk, then a whole beacon; S3's bit is 0 three times, then 1");
        check(beacon_ack(200) == 0x00 && stub_tx_len == 14, "F7: junk in front of one beacon only");
    }
    reset(QN_N7_FLAG_F4 | QN_N7_FLAG_F5 | QN_N7_FLAG_F6, 20000);
    put(QN_TYPE_PICK, 3, 62500, false);
    check(beacon_ack(29) == 0x08 && stub_tx_len == 14, "level 1 has no F7");

    int skipped = 0, first = -1;

    reset(QN_N7_FLAG_F5 | (40u << QN_N7_F5_SKIPS_SHIFT), 91u * 200u - 3000u);
    for (uint32_t sf = 1; sf <= 224; sf++) {
        log_queue.used = 0;
        if (beacon_ack(sf) == 0xFFu) {
            first = first < 0 ? (int)sf : first;
            skipped++;
        }
    }
    check(first == 91 && skipped == 40, "F5 skips the table's 40 beacons from superframe 91");
    reset(QN_N7_FLAG_F5, 20000);
    skipped = 0;
    for (uint32_t sf = 1; sf <= 224; sf++) {
        log_queue.used = 0;
        skipped += beacon_ack(sf) == 0xFFu;
    }
    check(skipped == 5, "without a count in the table F5 skips 5");

    printf("%d checks, %d failed\n", checks, failures);
    return failures != 0;
}
