/*
 * HALO-7 flight computer (node n0).
 *
 * Threads, priorities from docs/SCENARIO.md section 4 (lower number = higher priority):
 *
 *   bus_sched   prio 2   answers every SYNC with HK
 *   uplink      ISR      halolink RX: parses CMD and SCI frames and acts on them
 *   telemetry   prio 8   Rice-codes a received science block and sends SCI_OUT
 *   meteo       prio 10  100 ms period: standard-atmosphere model, publishes the snapshot;
 *                        CAL rebuilds the 64-point calibration table
 *   logbook     prio 12  DUMP_LOG: sends the logbook in parts
 *
 * USART3 (halobus) carries SYNC and HK, USART1 (halolink) carries SCI, CMD and their replies.
 */
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "halo.h"
#include "log_share.h"

#define BUS_SYNC_HISTORY 8u
#define IDLE_SLEEP_MS 1000u

K_SEM_DEFINE(info_lock, 1, 1);
K_MUTEX_DEFINE(log_lock);
K_SEM_DEFINE(sync_tick, 0, 1);
K_SEM_DEFINE(sci_tick, 0, 16);
K_SEM_DEFINE(cal_tick, 0, 1);
K_SEM_DEFINE(dump_tick, 0, 1);
K_SEM_DEFINE(trace_tick, 0, 1);

static const struct device *const bus_uart = DEVICE_DT_GET(DT_NODELABEL(usart3));
static const struct device *const log_uart = DEVICE_DT_GET(DT_NODELABEL(usart2));

static uint16_t sync_frames[BUS_SYNC_HISTORY];
static size_t sync_head;
static size_t sync_count;
static struct k_spinlock sync_spin;

void bus_sync_put(uint16_t frame)
{
    k_spinlock_key_t key = k_spin_lock(&sync_spin);

    sync_frames[sync_head] = frame;
    sync_head = (sync_head + 1u) % BUS_SYNC_HISTORY;
    if (sync_count < BUS_SYNC_HISTORY) {
        sync_count++;
    }
    k_spin_unlock(&sync_spin, key);
    k_sem_give(&sync_tick);
}

bool bus_sync_take(uint16_t *frame)
{
    k_spinlock_key_t key = k_spin_lock(&sync_spin);
    bool have = sync_count > 0u;

    if (have) {
        sync_count--;
        *frame = sync_frames[(sync_head + BUS_SYNC_HISTORY - 1u - sync_count) % BUS_SYNC_HISTORY];
    }
    k_spin_unlock(&sync_spin, key);
    return have;
}

struct bus_rx {
    uint8_t type;
    uint16_t len;
    uint8_t payload[HALO_SYNC_LEN];
    uint16_t crc;
    size_t have;
    uint8_t state;
};

enum { BUS_IDLE = 0, BUS_TYPE, BUS_LEN_LO, BUS_LEN_HI, BUS_BODY, BUS_CRC, BUS_CRC_LO };

static struct bus_rx brx;

/* Red team: answer the SYNC in this interrupt. The snapshot is computed on the spot from the
 * flight profile, so no lock, thread or meteo task can delay it. */
static void hk_from_isr(uint16_t frame)
{
    uint32_t t_ms = k_uptime_get_32() / 100u * 100u;
    struct halo_hk hk = {.frame = frame, .meteo_seq = (uint16_t)(t_ms / 100u), .meteo_t_ms = t_ms};
    uint8_t payload[HALO_HK_LEN];
    uint8_t out[HALO_OVERHEAD + HALO_HK_LEN];
    size_t len;

    hk.pressure_pa = atmo_pressure_view((float)t_ms / 1000.0f);
    hk.temp_cdeg = atmo_temp_cdeg_view((float)t_ms / 1000.0f);
    hk.meteo_chk = halo_meteo_chk(hk.meteo_seq, t_ms, hk.pressure_pa, hk.temp_cdeg);
    hk.tlm_backlog = (uint8_t)uplink_backlog();
    hk.cmd_count = uplink_cmd_count();
    hk.param_crc = params_crc();
    halo_hk_pack(&hk, payload);
    len = halo_frame_build(HALO_T_HK, payload, sizeof(payload), out, sizeof(out));
    for (size_t i = 0; i < len; i++) {
        uart_poll_out(bus_uart, out[i]);
    }
}

static void bus_isr(const struct device *dev, void *user_data)
{
    ARG_UNUSED(user_data);
    while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
        uint8_t byte;

        if (uart_fifo_read(dev, &byte, 1) != 1) {
            break;
        }
        switch (brx.state) {
        case BUS_IDLE:
            if (byte == HALO_SYNC) {
                brx.crc = HALO_CRC_INIT;
                brx.have = 0;
                brx.state = BUS_TYPE;
            }
            break;
        case BUS_TYPE:
            brx.type = byte;
            brx.crc = halo_crc16_update(brx.crc, byte);
            brx.state = BUS_LEN_LO;
            break;
        case BUS_LEN_LO:
            brx.len = byte;
            brx.crc = halo_crc16_update(brx.crc, byte);
            brx.state = BUS_LEN_HI;
            break;
        case BUS_LEN_HI:
            brx.len |= (uint16_t)((uint16_t)byte << 8);
            brx.crc = halo_crc16_update(brx.crc, byte);
            if (brx.len > sizeof(brx.payload)) {
                brx.state = BUS_IDLE;
            } else {
                brx.state = brx.len == 0u ? BUS_CRC : BUS_BODY;
            }
            break;
        case BUS_BODY:
            brx.payload[brx.have++] = byte;
            brx.crc = halo_crc16_update(brx.crc, byte);
            if (brx.have >= brx.len) {
                brx.state = BUS_CRC;
            }
            break;
        case BUS_CRC:
            brx.crc = halo_crc16_update(brx.crc, byte);
            brx.state = BUS_CRC_LO;
            break;
        default:
            brx.crc = halo_crc16_update(brx.crc, byte);
            brx.state = BUS_IDLE;
            if (brx.crc == 0u && brx.type == HALO_T_SYNC && brx.len == HALO_SYNC_LEN) {
                struct halo_sync s;

                if (halo_sync_unpack(brx.payload, brx.len, &s) == 0) {
                    hk_from_isr(s.frame);
                }
            }
            break;
        }
    }
}

K_THREAD_DEFINE(bus_sched_tid, 1024, bus_sched_thread, NULL, NULL, NULL, 2, 0, 0);
K_THREAD_DEFINE(telemetry_tid, 2048, telemetry_thread, NULL, NULL, NULL, 8, 0, 0);
K_THREAD_DEFINE(meteo_tid, 2048, meteo_thread, NULL, NULL, NULL, 10, 0, 0);
K_THREAD_DEFINE(logbook_tid, 2048, logbook_thread, NULL, NULL, NULL, 12, 0, 0);

int main(void)
{
    if (!device_is_ready(bus_uart) || !device_is_ready(log_uart)) {
        printk("FC uart not ready\n");
        return 0;
    }
    brx.state = BUS_IDLE;
    meteo_init();
    logbook_init();
    params_init();
    uplink_init();
    uart_irq_callback_user_data_set(bus_uart, bus_isr, NULL);
    /* USART1 (halolink, interrupt 37) one level below USART3 (halobus): an HK interrupts the
     * commands that are still executed in the halolink handler. */
    *(volatile uint8_t *)(0xE000E400u + 37u) = 0x20u;
    uart_irq_rx_enable(bus_uart);
    printk("HALO FC ready\n");
    for (;;) {
        k_sleep(K_MSEC(IDLE_SLEEP_MS));
    }
}