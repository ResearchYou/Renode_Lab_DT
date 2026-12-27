/* Tickless probe (sk01) firmware: one small Zephyr application on stm32f4_disco, APP_MODE picks
 * the experiment:
 *   1 Q1  k_sleep(K_SECONDS(1)) in a loop, nothing else
 *   2 Q2/q5a/q6 sleep in k_sem_take(K_FOREVER); USART2 RX ISR collects 4 bytes, work answers 4
 *   3 Q3  sleep in k_sem_take(K_FOREVER); IRQ 62 ISR submits work that reads model status reg
 *   4 Q4  k_sleep(K_MSEC(1000)) twenty times; one USART2 byte at start and after each sleep
 *   5 q5b poll USART2 with uart_poll_in in a loop with k_yield, answer 4 bytes
 *   6 q5c poll USART2 with uart_poll_in in a loop with k_msleep(1), answer 4 bytes
 */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>

#ifndef APP_MODE
#define APP_MODE 1
#endif

#if APP_MODE == 1
int main(void)
{
    for(;;) {
        k_sleep(K_SECONDS(1));
    }
    return 0;
}
#endif

#if APP_MODE == 2 || APP_MODE == 5 || APP_MODE == 6
static const struct device *uart;
static uint8_t req[4];
static volatile int req_len;

static void make_answer(const uint8_t *r, uint8_t *a)
{
    a[0] = r[0];
    a[1] = 0x3C;
    a[2] = 0xC3;
    a[3] = (uint8_t)(r[0] ^ 0xAA);
}

#if APP_MODE == 2
K_SEM_DEFINE(never_sem, 0, 1);

static void answer_work_fn(struct k_work *work)
{
    ARG_UNUSED(work);
    uint8_t a[4];
    make_answer(req, a);
    for(int i = 0; i < 4; i++) {
        uart_poll_out(uart, a[i]);
    }
}
K_WORK_DEFINE(answer_work, answer_work_fn);

static void uart_isr(const struct device *dev, void *user_data)
{
    ARG_UNUSED(user_data);
    uint8_t b;
    while(uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
        if(uart_fifo_read(dev, &b, 1) == 1) {
            if(req_len < 4) {
                req[req_len++] = b;
            }
            if(req_len == 4) {
                req_len = 0;
                k_work_submit(&answer_work);
            }
        }
    }
}
#endif

int main(void)
{
    uart = DEVICE_DT_GET(DT_NODELABEL(usart2));
    req_len = 0;
#if APP_MODE == 2
    uart_irq_callback_user_data_set(uart, uart_isr, NULL);
    uart_irq_rx_enable(uart);
    for(;;) {
        k_sem_take(&never_sem, K_FOREVER);
    }
#else
    for(;;) {
        uint8_t c;
        if(uart_poll_in(uart, &c) == 0) {
            if(req_len < 4) {
                req[req_len++] = c;
            }
            if(req_len == 4) {
                uint8_t a[4];
                make_answer(req, a);
                req_len = 0;
                for(int i = 0; i < 4; i++) {
                    uart_poll_out(uart, a[i]);
                }
            }
        }
#if APP_MODE == 5
        k_yield();
#else
        k_msleep(1);
#endif
    }
#endif
    return 0;
}
#endif

#if APP_MODE == 3
K_SEM_DEFINE(never_sem3, 0, 1);
static volatile uint32_t last_status;

static void probe_work_fn(struct k_work *work)
{
    ARG_UNUSED(work);
    last_status = *(volatile uint32_t *)0x50000000UL;
    irq_enable(62);
}
K_WORK_DEFINE(probe_work, probe_work_fn);

static void probe_isr(const void *arg)
{
    ARG_UNUSED(arg);
    irq_disable(62);
    k_work_submit(&probe_work);
}

int main(void)
{
    IRQ_CONNECT(62, 2, probe_isr, NULL, 0);
    irq_enable(62);
    for(;;) {
        k_sem_take(&never_sem3, K_FOREVER);
    }
    return 0;
}
#endif

#if APP_MODE == 4
int main(void)
{
    const struct device *uart = DEVICE_DT_GET(DT_NODELABEL(usart2));
    uart_poll_out(uart, 0x53);
    for(int i = 0; i < 20; i++) {
        k_sleep(K_MSEC(1000));
        uart_poll_out(uart, 0x54);
    }
    return 0;
}
#endif