/* Two or more stations on one RS-485 pair. The script writes the configuration into flash. */
#include <zephyr/kernel.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/modbus/modbus.h>
#include <zephyr/sys/crc.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/sys/printk.h>
#include <string.h>
#include <soc.h>

enum { MASTER, SERVER, MB_CLIENT, MB_SERVER };
enum { DE_RIGHT, DE_EARLY, DE_LONG, DE_HALF };
/* DE goes low: when TC is set / as soon as TXE is set after the last write / 6 ms after TC / 400 us after TXE */
struct cfg { uint32_t role, addr, de, baud, polls; };
#define CFG ((const volatile struct cfg *)0x080FC000)

static const struct device *const bus = DEVICE_DT_GET(DT_NODELABEL(usart3));
static const struct gpio_dt_spec de = GPIO_DT_SPEC_GET(DT_PATH(zephyr_user), de_gpios);
static uint32_t errors;

static void send(const uint8_t *p, size_t n)
{
	gpio_pin_set_dt(&de, 1);
	k_busy_wait(50);
	(void)USART3->SR;		/* SR read, then the DR writes: clears TC */
	for (size_t i = 0; i < n; i++) {
		uart_poll_out(bus, p[i]);
	}
	if (CFG->de == DE_EARLY || CFG->de == DE_HALF) {
		while (!(USART3->SR & USART_SR_TXE)) {
		}
		if (CFG->de == DE_HALF) {
			k_busy_wait(400);
		}
	} else {
		while (!(USART3->SR & USART_SR_TC)) {
		}
		if (CFG->de == DE_LONG) {
			k_busy_wait(6000);
		}
	}
	gpio_pin_set_dt(&de, 0);
}

K_MSGQ_DEFINE(rxq, 1, 64, 1);

static void isr(const struct device *d, void *u)
{
	uint32_t sr = USART3->SR;

	if (sr & (USART_SR_RXNE | USART_SR_ORE)) {
		uint8_t b = USART3->DR;

		errors += (sr & (USART_SR_FE | USART_SR_ORE)) ? 1 : 0;
		k_msgq_put(&rxq, &b, K_NO_WAIT);
	}
}

/* one frame: ends after 4 ms of silence */
static size_t receive(uint8_t *p, size_t max, uint32_t timeout_us)
{
	size_t n = 0;
	uint8_t b;

	while (k_msgq_get(&rxq, &b, K_USEC(n ? 4000 : timeout_us)) == 0) {
		if (n < max) {
			p[n++] = b;
		}
	}
	return n;
}

static bool good(const uint8_t *f, size_t n)
{
	return n == 8 && crc16_ansi(f, 6) == (f[6] | f[7] << 8);
}

static void raw(void)
{
	uint8_t f[8], r[32];
	uint32_t ok = 0, silent = 0, broken = 0;

	gpio_pin_configure_dt(&de, GPIO_OUTPUT_INACTIVE);
	uart_irq_callback_user_data_set(bus, isr, NULL);
	uart_irq_rx_enable(bus);
	for (uint32_t k = 0; CFG->role == SERVER || k < CFG->polls; k++) {
		if (CFG->role == MASTER) {
			memcpy(f, (uint8_t[]){1, 3, 0, k, 0, 1}, 6);
			sys_put_le16(crc16_ansi(f, 6), f + 6);
			send(f, 8);
			size_t n = receive(r, sizeof(r), 30000);

			if (good(r, n)) {
				ok++;
			} else if (n) {
				broken++;
				if (broken == 1) {
					printk("BROKEN poll=%u n=%u last=%02x want-crc=%04x\n", k, n, r[n - 1],
					       crc16_ansi(r, 6));
				}
			} else {
				silent++;
			}
			k_msleep(10);
		} else {
			size_t n = receive(r, sizeof(r), 50000);

			if (good(r, n) && r[0] == CFG->addr) {
				r[2] = 0xA5;
				sys_put_le16(crc16_ansi(r, 6), r + 6);
				send(r, 8);
				ok++;
			} else if (n) {
				broken++;
			}
			if (k_uptime_get() > 1900) {
				break;
			}
		}
	}
	printk("END role=%u ok=%u broken=%u silent=%u errors=%u\n", CFG->role, ok, broken, silent, errors);
}

static int rd(uint16_t addr, uint16_t *reg)
{
	*reg = 0x1000 + addr;
	return 0;
}
static struct modbus_user_callbacks cb = {.holding_reg_rd = rd};

static void modbus(void)
{
	int i = modbus_iface_get_by_name("modbus0");
	struct modbus_iface_param p = {
		.mode = MODBUS_MODE_RTU,
		.serial = {.baud = CFG->baud, .parity = UART_CFG_PARITY_EVEN, .stop_bits = UART_CFG_STOP_BITS_1},
	};

	if (CFG->role == MB_SERVER) {
		p.server.user_cb = &cb;
		p.server.unit_id = CFG->addr;
		printk("INIT %d\n", modbus_init_server(i, p));
		k_msleep(1900);
		return;
	}
	p.rx_timeout = 60000;
	printk("INIT %d\n", modbus_init_client(i, p));
	uint32_t ok = 0, bad = 0;
	int err = 0;

	for (uint32_t k = 0; k < CFG->polls; k++) {
		uint16_t v[4] = {0};
		int rc = modbus_read_holding_regs(i, 1, k, v, 4);

		if (rc == 0 && v[0] == 0x1000 + k && v[3] == 0x1003 + k) {
			ok++;
		} else {
			bad++;
			err = rc;
		}
		k_msleep(5);
	}
	printk("END modbus ok=%u bad=%u err=%d\n", ok, bad, err);
}

int main(void)
{
	printk("BOOT role=%u addr=%u de=%u\n", CFG->role, CFG->addr, CFG->de);
	if (CFG->role >= MB_CLIENT) {
		modbus();
	} else {
		raw();
	}
	return 0;
}
