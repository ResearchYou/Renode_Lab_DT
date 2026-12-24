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
    f5_done = f4_done = f4_collided = false;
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
    put(QN_TYPE_PICK, 1, s1, false);
    put(QN_TYPE_HEARTBEAT, 1, s1 + 500, false);
    put(QN_TYPE_PICK, 2, 42500, false);
    check(beacon_ack(1) == 0x04, "F6 withholds the ACK of S1's PICK only");
    put(QN_TYPE_HEARTBEAT, 1, s1, false);
    check(beacon_ack(2) == 0x02, "F6 leaves S1's HEARTBEAT alone");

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
