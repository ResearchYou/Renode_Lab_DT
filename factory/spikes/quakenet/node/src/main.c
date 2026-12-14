/*
 * QuakeNet spike node: one firmware for every laboratory role.
 *
 * The .resc writes a role word to flash at ROLE_WORD_ADDR; its low byte is the mode:
 *
 *   1 sensor-all     print every data-ready sample on USART2
 *   2 sensor-quiet   fetch every sample, print a per-second sum instead
 *   3 idle           no sensor use
 *   4 clock-ref      one byte per 100 ms on USART3, log the sequence number
 *   5 clock-listen   log timestamped USART3 bytes, plus one idle line per second
 *
 * Every mode prints BOOT first, so late or halted starts can be found in the log.
 *
 * Acceleration is printed in micro-m/s^2, which is what sensor_value_to_micro() gives.
 */
#include <stdint.h>
#include <stdio.h>

#include <zephyr/device.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/util.h>

/* Last sector of the 1 MB flash of the STM32F407, above the program. */
#define ROLE_WORD_ADDR 0x080FC000u
#define MODE_MASK 0xFFu

#define MODE_SENSOR_ALL 1
#define MODE_SENSOR_QUIET 2
#define MODE_IDLE 3
#define MODE_CLOCK_REF 4
#define MODE_CLOCK_LISTEN 5

#define SENSOR_STACK_SIZE 2048
#define SENSOR_PRIORITY 6
#define IDLE_STACK_SIZE 1024
#define IDLE_PRIORITY 6
#define REF_STACK_SIZE 1024
#define REF_PRIORITY 6
#define LISTEN_STACK_SIZE 2048
#define LISTEN_PRIORITY 6
#define LISTEN_RING_LEN 128

#define TICK_PERIOD_US 1000000
#define REF_YIELD_US 500

static const struct device *accel;
/* counts up without a limit: a missed wake-up must not swallow later ones */
static struct k_sem sample_sem;
static struct k_sem idle_tick;
static struct k_timer idle_timer;

static struct k_thread sensor_tid;
static struct k_thread idle_tid;
static struct k_thread ref_tid;
static struct k_thread listen_tid;

K_THREAD_STACK_DEFINE(sensor_stack, SENSOR_STACK_SIZE);
K_THREAD_STACK_DEFINE(idle_stack, IDLE_STACK_SIZE);
K_THREAD_STACK_DEFINE(ref_stack, REF_STACK_SIZE);
K_THREAD_STACK_DEFINE(listen_stack, LISTEN_STACK_SIZE);

static uint32_t now_us(void)
{
	return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
}

static void idle_timer_expiry(struct k_timer *timer)
{
	ARG_UNUSED(timer);
	k_sem_give(&idle_tick);
}

/*
 * Block until one of the semaphores has something. The threads below sleep here instead of
 * spinning on K_NO_WAIT, so an idle CPU costs Renode nothing. Returns the bit mask of the
 * semaphores that are ready; a positive timeout turns it into a poll.
 */
static uint32_t wait_for(uint32_t mask, k_timeout_t timeout)
{
	struct k_poll_event events[2] = {
		K_POLL_EVENT_STATIC_INITIALIZER(K_POLL_TYPE_SEM_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY,
						&sample_sem, 0),
		K_POLL_EVENT_STATIC_INITIALIZER(K_POLL_TYPE_SEM_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY,
						&idle_tick, 0),
	};
	struct k_poll_event *polled = events;
	size_t count = 2;
	uint32_t ready = 0;

	if (mask == BIT(0)) {
		count = 1;
	} else if (mask == BIT(1)) {
		polled = &events[1];
		count = 1;
	}
	if (k_poll(polled, count, timeout) != 0) {
		return 0;
	}
	for (size_t i = 0; i < count; i++) {
		if (polled[i].state == K_POLL_STATE_SEM_AVAILABLE) {
			k_sem_take(polled[i].sem, K_NO_WAIT);
			ready |= (polled[i].sem == &sample_sem) ? BIT(0) : BIT(1);
		}
	}
	return ready;
}

/* ---- modes 1 and 2: data-ready samples ---- */

static void sample_trigger_handler(const struct device *dev,
				   const struct sensor_trigger *trigger)
{
	ARG_UNUSED(dev);
	ARG_UNUSED(trigger);
	k_sem_give(&sample_sem);
}

/* micro-m/s^2 on one axis; sensor_value_to_micro() rounds, so this is the driver's value */
static int64_t read_micro_mm_per_s2(enum sensor_channel chan)
{
	struct sensor_value v;

	if (sensor_channel_get(accel, chan, &v) < 0) {
		return 0;
	}
	return sensor_value_to_micro(&v);
}

static void sensor_all_run(void)
{
	uint32_t n = 0;

	while (true) {
		k_sem_take(&sample_sem, K_FOREVER);
		if (sensor_sample_fetch(accel) < 0) {
			continue;
		}
		printk("A k=%u t=%u x=%lld y=%lld z=%lld\n", n++, now_us(),
		       (long long)read_micro_mm_per_s2(SENSOR_CHAN_ACCEL_X),
		       (long long)read_micro_mm_per_s2(SENSOR_CHAN_ACCEL_Y),
		       (long long)read_micro_mm_per_s2(SENSOR_CHAN_ACCEL_Z));
	}
}

static void sensor_quiet_run(void)
{
	uint32_t n = 0;
	int64_t sx = 0;
	int64_t sy = 0;
	int64_t sz = 0;

	while (true) {
		uint32_t ready = wait_for(BIT(0) | BIT(1), K_FOREVER);

		if (ready & BIT(0)) {
			if (sensor_sample_fetch(accel) == 0) {
				sx += read_micro_mm_per_s2(SENSOR_CHAN_ACCEL_X);
				sy += read_micro_mm_per_s2(SENSOR_CHAN_ACCEL_Y);
				sz += read_micro_mm_per_s2(SENSOR_CHAN_ACCEL_Z);
				n++;
			}
		}
		if (ready & BIT(1)) {
			printk("C t=%u n=%u sx=%lld sy=%lld sz=%lld\n", now_us(), n,
			       (long long)sx, (long long)sy, (long long)sz);
		}
	}
}

static void sensor_thread(void *p1, void *p2, void *p3)
{
	ARG_UNUSED(p1);
	ARG_UNUSED(p2);
	ARG_UNUSED(p3);

	if ((*(const volatile uint32_t *)ROLE_WORD_ADDR & MODE_MASK) == MODE_SENSOR_ALL) {
		sensor_all_run();
	} else {
		sensor_quiet_run();
	}
}

static void sensor_configure(void)
{
	struct sensor_trigger trig = {
		.type = SENSOR_TRIG_DATA_READY,
		.chan = SENSOR_CHAN_ACCEL_XYZ,
	};

	/* the driver was probed on the bus already; re-apply the 100 Hz output rate */
	struct sensor_value odr = { .val1 = 100, .val2 = 0 };

	sensor_attr_set(accel, SENSOR_CHAN_ACCEL_XYZ, SENSOR_ATTR_SAMPLING_FREQUENCY, &odr);
	if (sensor_trigger_set(accel, &trig, sample_trigger_handler) < 0) {
		printk("ERR trigger\n");
	}
}

/* ---- mode 3: idle ---- */

static void idle_thread(void *p1, void *p2, void *p3)
{
	ARG_UNUSED(p1);
	ARG_UNUSED(p2);
	ARG_UNUSED(p3);

	while (true) {
		wait_for(BIT(1), K_FOREVER);
		printk("I t=%u\n", now_us());
	}
}

/* ---- mode 4: reference clock ---- */

static void ref_thread(void *p1, void *p2, void *p3)
{
	ARG_UNUSED(p1);
	ARG_UNUSED(p2);
	ARG_UNUSED(p3);

	const struct device *uart = DEVICE_DT_GET(DT_NODELABEL(usart3));
	uint32_t seq = 0;
	int64_t due_us = 0;

	while (true) {
		uint8_t byte = (uint8_t)seq;

		printk("R seq=%u t=%u\n", seq, now_us());
		uart_poll_out(uart, byte);
		seq++;
		due_us += TICK_PERIOD_US;
		/* count from the due time, not from now, so the period does not drift */
		while ((int64_t)now_us() < due_us) {
			k_usleep(REF_YIELD_US);
		}
	}
}

/* empty: the reference needs no input */
static void ref_uart_irq(const struct device *dev, void *user_data)
{
	while (uart_irq_update(dev) && uart_irq_is_pending(dev)) {
		uint8_t junk;

		if (uart_irq_rx_ready(dev)) {
			uart_fifo_read(dev, &junk, 1);
		}
	}
}

/* ---- mode 5: byte listener ---- */

struct received {
	uint8_t byte;
	uint32_t t_us;
};

static struct received ring[LISTEN_RING_LEN];
static volatile uint32_t ring_head;
static volatile uint32_t ring_tail;

static void listen_uart_irq(const struct device *dev, void *user_data)
{
	while (uart_irq_update(dev) && uart_irq_is_pending(dev)) {
		uint8_t byte;

		while (uart_irq_rx_ready(dev) && uart_fifo_read(dev, &byte, 1) == 1) {
			uint32_t head = ring_head;

			ring[head % LISTEN_RING_LEN].byte = byte;
			ring[head % LISTEN_RING_LEN].t_us = now_us();
			ring_head = head + 1;
		}
	}
}

static void listen_thread(void *p1, void *p2, void *p3)
{
	ARG_UNUSED(p1);
	ARG_UNUSED(p2);
	ARG_UNUSED(p3);

	while (true) {
		if (ring_tail == ring_head) {
			/* a short poll carries a byte that arrives after the wake-up to the print below */
			wait_for(BIT(1), K_MSEC(1));
			if (k_sem_take(&idle_tick, K_NO_WAIT) == 0) {
				printk("I t=%u\n", now_us());
			}
			continue;
		}
		while (ring_tail != ring_head) {
			struct received r = ring[ring_tail % LISTEN_RING_LEN];

			printk("L b=%u t=%u\n", r.byte, r.t_us);
			ring_tail++;
		}
	}
}

/* ---- start-up ---- */

int main(void)
{
	uint32_t mode = *(const volatile uint32_t *)ROLE_WORD_ADDR & MODE_MASK;
	const struct device *radio = DEVICE_DT_GET(DT_NODELABEL(usart3));

	k_sem_init(&sample_sem, 0, K_SEM_MAX_LIMIT);
	k_sem_init(&idle_tick, 0, K_SEM_MAX_LIMIT);
	k_timer_init(&idle_timer, idle_timer_expiry, NULL);
	k_timer_start(&idle_timer, K_USEC(TICK_PERIOD_US), K_USEC(TICK_PERIOD_US));

	printk("BOOT mode=%u t=%u\n", mode, now_us());

	switch (mode) {
	case MODE_SENSOR_ALL:
	case MODE_SENSOR_QUIET:
		accel = DEVICE_DT_GET(DT_ALIAS(accel0));
		if (!device_is_ready(accel)) {
			printk("ERR accel\n");
			break;
		}
		sensor_configure();
		k_thread_create(&sensor_tid, sensor_stack, K_THREAD_STACK_SIZEOF(sensor_stack),
				sensor_thread, NULL, NULL, NULL, SENSOR_PRIORITY, 0, K_NO_WAIT);
		break;
	case MODE_IDLE:
		k_thread_create(&idle_tid, idle_stack, K_THREAD_STACK_SIZEOF(idle_stack),
				idle_thread, NULL, NULL, NULL, IDLE_PRIORITY, 0, K_NO_WAIT);
		break;
	case MODE_CLOCK_REF:
		/* only to let the transmit line settle; the reference reads nothing */
		uart_irq_rx_enable(radio);
		uart_irq_callback_user_data_set(radio, ref_uart_irq, NULL);
		k_thread_create(&ref_tid, ref_stack, K_THREAD_STACK_SIZEOF(ref_stack),
				ref_thread, NULL, NULL, NULL, REF_PRIORITY, 0, K_NO_WAIT);
		break;
	case MODE_CLOCK_LISTEN:
		uart_irq_callback_user_data_set(radio, listen_uart_irq, NULL);
		uart_irq_rx_enable(radio);
		k_thread_create(&listen_tid, listen_stack, K_THREAD_STACK_SIZEOF(listen_stack),
				listen_thread, NULL, NULL, NULL, LISTEN_PRIORITY, 0, K_NO_WAIT);
		break;
	default:
		printk("ERR mode %u\n", mode);
		break;
	}
	return 0;
}