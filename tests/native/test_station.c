/* The station's glue and serve_slot on the host: what goes on the air, and when, with a crystal
 * 400 ppm fast. Threads do not run: each step is called here. */
#define main station_main
#include STATION_MAIN
#undef main

#define PPM 400.0

static int checks, failures;

static void check(int cond, const char *what)
{
    checks++;
    if (!cond) {
        failures++;
        printf("FAIL %s\n", what);
    }
}

static uint64_t local_of(double net_us) { return (uint64_t)(net_us * (1.0 + PPM * 1e-6)); }
static double net_of(uint64_t local_us) { return (double)local_us / (1.0 + PPM * 1e-6); }

static void beacon(uint32_t sf, uint8_t ack)
{
    uint8_t payload[7], f[QN_MAX_FRAME];
    uint32_t t = sf * QN_SUPERFRAME_US;

    qn_put_u32(payload, t);
    qn_put_u16(payload + 4, (uint16_t)sf);
    payload[6] = ack;
    size_t n = qn_frame_build(f, QN_TYPE_BEACON, 0, (uint8_t)sf, payload, 7);

    stub_now_us = local_of(t);
    for (size_t i = 0; i < n; i++) {
        rx_byte(f[i], now_us());
    }
}

/* Serve superframe sf from 1 ms before the slot; frames on the air in order. */
static int serve(uint32_t sf, struct qn_decoded *d, uint8_t *raw, double *off_us)
{
    int frames = 0;
    size_t at = 0;
    double slot = (double)sf * QN_SUPERFRAME_US + SLOT_START_US(station_id);

    stub_now_us = local_of(slot - 1000.0);
    stub_tx_len = 0;
    serve_slot(sf);
    *off_us = net_of(stub_now_us) - slot;
    while (at + 1 < stub_tx_len) {
        size_t n = (size_t)stub_tx[at + 1] + 4u;

        if (!qn_frame_decode(stub_tx + at, n, &d[frames])) {
            return -1;
        }
        memcpy(raw + frames * QN_MAX_FRAME, stub_tx + at, n);
        frames++;
        at += n;
    }
    return frames;
}

int main(void)
{
    struct qn_decoded d[8];
    uint8_t raw[8 * QN_MAX_FRAME];
    double off;

    radio = &stub_device;
    station_id = 2;
    next_seq = 2;
    qn_detector_init(&detector);
    qn_sync_init(&netclock);
    qn_health_init(&health);
    qn_retx_init(&retx);

    for (uint32_t sf = 80; sf <= 100; sf++) {
        beacon(sf, 0);
    }
    check(serve(101, d, raw, &off) == 0, "nothing is due in superframe 101");
    check(serve(110, d, raw, &off) == 1 && d[0].type == QN_TYPE_HEARTBEAT && d[0].crc_ok,
          "a HEARTBEAT in superframe 110");
    /* the last beacon was superframe 100: 8 s of holdover */
    check(serve(140, d, raw, &off) == 1, "a HEARTBEAT in superframe 140");
    check(off >= 2000.0 && off <= 3412.0, "after 8 s without beacons it starts inside the guards");
    double hb = qn_get_u32(raw + 5);
    double truth = 140.0 * QN_SUPERFRAME_US + SLOT_START_US(2) + off;

    check(fabs(hb - truth) < 500.0, "and its time field is within 0.5 ms of network time");
    check((raw[9] & 0x03u) == 0x03u, "status: healthy and synced");

    for (uint32_t sf = 141; sf <= 150; sf++) {
        beacon(sf, 0);
    }
    /* a PICK due in a heartbeat superframe: both frames, the PICK first */
    pick_plen = 6;
    pick_seq = 2;
    pick_queued = true;
    check(serve(150, d, raw, &off) == 2 && d[0].type == QN_TYPE_PICK &&
              d[1].type == QN_TYPE_HEARTBEAT,
          "PICK then HEARTBEAT in one slot");
    /* never acknowledged: three retransmissions with the same seq, then silence */
    int sent = 1;

    for (uint32_t sf = 151; sf <= 158; sf++) {
        beacon(sf, 0);
        if (serve(sf, d, raw, &off) == 1 && d[0].type == QN_TYPE_PICK && d[0].seq == 2) {
            sent++;
            check(sf <= 153, "retransmissions are in the next three superframes");
        }
    }
    check(sent == 4, "a PICK that is never acknowledged is sent 1 + 3 times");
    /* acknowledged: no retransmission */
    pick_queued = true;
    pick_seq = 3;
    beacon(161, 0);
    check(serve(161, d, raw, &off) == 1, "a new PICK is sent");
    beacon(162, 1u << 2);
    check(serve(162, d, raw, &off) == 0, "and not repeated once acknowledged");

    printf("%d checks, %d failed\n", checks, failures);
    return failures != 0;
}
